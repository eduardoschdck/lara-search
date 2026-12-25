"""PowerPoint (novo e antigo) e LibreOffice. O conteúdo é lido direto do arquivo, sem abrir outro programa."""

import posixpath
import re
import struct
import zipfile

import olefile
from defusedxml.ElementTree import fromstring, iterparse

from .documento import Documento, ErroLeitura

MAX_XML = 600_000_000
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_T = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
_DRAW = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"


def _conferir_tamanho(z):
    if sum(i.file_size for i in z.infolist() if i.filename.endswith(".xml")) > MAX_XML:
        raise ErroLeitura("grande")


# ---------- PowerPoint novo ----------


def _relacoes(z, parte: str) -> dict[str, str]:
    pasta, nome = posixpath.split(parte)
    try:
        raiz = fromstring(z.read(f"{pasta}/_rels/{nome}.rels"))
    except KeyError:
        return {}
    return {
        r.get("Id"): posixpath.normpath(posixpath.join(pasta, r.get("Target", ""))).lstrip("/") if not r.get("Target", "").startswith("/")
        else r.get("Target").lstrip("/")
        for r in raiz.iter(_REL + "Relationship") if r.get("TargetMode") != "External"
    }


def _texto_slide(f) -> str:
    saida, ignorar = [], 0
    for evento, el in iterparse(f, events=("start", "end")):
        if el.tag == _FALLBACK:
            ignorar += 1 if evento == "start" else -1
        elif evento == "end" and not ignorar:
            if el.tag == _A + "t":
                saida.append(el.text or "")
            elif el.tag in (_A + "p", _A + "br"):
                saida.append("\n")
            elif el.tag == _A + "tab":
                saida.append(" ")
    return "".join(saida)


def ler_pptx(caminho, criado) -> Documento:
    with zipfile.ZipFile(caminho) as z:
        _conferir_tamanho(z)
        nomes = set(z.namelist())
        if "ppt/presentation.xml" not in nomes:
            raise ErroLeitura("corrompido")
        relacoes = _relacoes(z, "ppt/presentation.xml")
        # A ordem em que a pessoa vê, que pode ser outra depois de mover os slides.
        slides = [relacoes.get(s.get(_R + "id")) for s in fromstring(z.read("ppt/presentation.xml")).iter(_P + "sldId")]
        doc = Documento(criado=criado(z), unidade="slide")
        for n, slide in enumerate(slides, 1):
            if slide not in nomes:
                doc.parcial = True
                continue
            # Anotações e diagramas ficam em partes separadas.
            partes = [slide, *(p for p in _relacoes(z, slide).values() if re.search(r"/(notesSlides/|diagrams/data)[^/]*\.xml$", p) and p in nomes)]
            textos = []
            for parte in partes:
                with z.open(parte) as f:
                    textos.append(_texto_slide(f).strip())
            if not doc.juntar("\n".join(t for t in textos if t), n):
                break
        return doc


# ---------- PowerPoint antigo ----------

_MODELO, _LETRAS16, _LETRAS8 = 0x03F8, 0x0FA0, 0x0FA8


def ler_ppt(caminho, criado) -> Documento:
    """PowerPoint 97-2003. O número do slide não é conhecido, só o texto."""
    with olefile.OleFileIO(caminho) as ole:
        if not ole.exists("PowerPoint Document"):
            raise ErroLeitura("corrompido")
        if ole.exists("Current User"):
            atual = ole.openstream("Current User").read()
            if len(atual) >= 16 and struct.unpack_from("<I", atual, 12)[0] == 0xF3D1C4DF:
                raise ErroLeitura("senha")
        dados = ole.openstream("PowerPoint Document").read()
    textos: dict[str, None] = {}  # o arquivo repete o mesmo texto em mais de um lugar
    pilha = [(0, len(dados))]
    while pilha:
        pos, fim = pilha.pop()
        while pos + 8 <= fim:
            marca, tipo, tamanho = struct.unpack_from("<HHI", dados, pos)
            ini, prox = pos + 8, pos + 8 + tamanho
            if prox > fim:
                break
            if tipo == _LETRAS16:
                textos[dados[ini:prox].decode("utf-16-le", "replace")] = None
            elif tipo == _LETRAS8:
                textos[dados[ini:prox].decode("latin-1")] = None
            elif marca & 0xF == 0xF and tipo != _MODELO:  # caixa com outros registros dentro
                pilha.append((prox, fim))
                pilha.append((ini, prox))
                break
            pos = prox
    doc = Documento(criado=criado)
    doc.juntar(re.sub(r"[\x00-\x08\x0b-\x1f]", "\n", "\n".join(textos)))
    return doc


# ---------- LibreOffice ----------


def eh_odf(z) -> bool:
    try:
        return z.read("mimetype")[:60].startswith(b"application/vnd.oasis.opendocument")
    except KeyError:
        return False


def conferir_senha(z):
    try:
        if b"encryption-data" in z.read("META-INF/manifest.xml"):
            raise ErroLeitura("senha")
    except KeyError:
        pass


def criado_odf(z) -> str | None:
    try:
        m = re.search(rb"<meta:creation-date>([^<]{10,40})<", z.read("meta.xml")[:1_000_000])
        return m[1].decode("ascii") if m else None
    except (KeyError, UnicodeDecodeError):
        return None


def _paragrafo(el, saida):
    saida.append(el.text or "")
    for filho in el:
        if filho.tag == _T + "s":
            saida.append(" " * min(100, int(filho.get(_T + "c", 1))))
        elif filho.tag == _T + "tab":
            saida.append("\t")
        elif filho.tag == _T + "line-break":
            saida.append("\n")
        elif filho.tag in (_T + "p", _T + "h"):  # caixa de texto ou nota dentro do parágrafo
            saida.append("\n")
            _paragrafo(filho, saida)
            saida.append("\n")
        else:
            _paragrafo(filho, saida)
        saida.append(filho.tail or "")


def _textos_odf(f, por_slide=False):
    """Devolve o texto todo ou, nas apresentações, o de cada slide."""
    saida, dentro, apagado = [], 0, 0
    for evento, el in iterparse(f, events=("start", "end")):
        if el.tag == _T + "tracked-changes":  # o que foi apagado, guardado pelo controle de alterações
            apagado += 1 if evento == "start" else -1
        elif el.tag in (_T + "p", _T + "h"):
            dentro += 1 if evento == "start" else -1
            if evento == "end" and not dentro:
                if not apagado:
                    _paragrafo(el, saida)
                    saida.append("\n")
                el.clear()
        elif por_slide and evento == "end" and el.tag == _DRAW + "page":
            yield "".join(saida)
            saida.clear()
            el.clear()
    if not por_slide:
        yield "".join(saida)


def ler_odf(caminho, data, slides: bool) -> Documento:
    with zipfile.ZipFile(caminho) as z:
        if not eh_odf(z):
            raise ErroLeitura("corrompido")
        _conferir_tamanho(z)
        conferir_senha(z)
        doc = Documento(criado=data(criado_odf(z)), unidade="slide" if slides else "")
        with z.open("content.xml") as f:
            for n, texto in enumerate(_textos_odf(f, slides), 1):
                if not doc.juntar(texto.strip() if slides else texto, n if slides else 0):
                    return doc
        if not slides and "styles.xml" in z.namelist():  # cabeçalhos e rodapés
            with z.open("styles.xml") as f:
                for texto in _textos_odf(f):
                    doc.juntar(texto)
        return doc
