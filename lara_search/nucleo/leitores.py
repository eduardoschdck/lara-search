"""Extrai o texto de cada formato. Sempre abre só para leitura."""

import datetime as dt
import re
import struct
import time
import zipfile
from html.parser import HTMLParser
from pathlib import Path

import olefile
import pypdfium2 as pdfium
import python_calamine as calamine
from defusedxml.ElementTree import iterparse, fromstring

from . import fotos
from .apresentacoes import conferir_senha, criado_odf, eh_odf, ler_odf, ler_ppt, ler_pptx
from .documento import Documento, ErroLeitura
from .mapas import ler_mapa
from .normalizar import zeros_perdidos
from .vencimentos import MAX_POR_ARQUIVO

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_MAX_XML = 600_000_000  # proteção contra arquivos compactados maliciosos
_MAX_TXT = 20_000_000  # maior que isso é registro de programa, e não documento
_SLIDES = (".pptx", ".pptm", ".ppsx", ".ppt", ".pps")
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def ler(caminho: str, escaneadas: dict[int, str] | None = None) -> Documento:
    """Lê um arquivo. Problemas conhecidos viram ErroLeitura com um código.

    "escaneadas" é o texto das páginas que o OCR já leu.
    """
    ext = Path(caminho).suffix.lower()
    if ext in fotos.EXTENSOES:  # o texto já foi reconhecido; não precisa abrir a foto de novo
        return fotos.ler((escaneadas or {}).get(1, ""))
    try:
        with open(caminho, "rb") as f:
            inicio = f.read(1024)
        if not inicio:
            raise ErroLeitura("vazio")
        if ext == ".pdf":
            return _pdf(caminho, escaneadas or {})
        if ext in (".kml", ".kmz"):
            return ler_mapa(caminho)
        if ext == ".txt":
            return _txt(caminho)
        if ext in (".odt", ".odp"):
            return ler_odf(caminho, _data_iso, ext == ".odp")
        ole = inicio.startswith(_OLE)
        if ole and _ole_com_senha(caminho):
            raise ErroLeitura("senha")
        if ext in (".doc", ".docx", ".docm"):
            if ole:
                return _doc(caminho)
            if inicio.startswith(b"PK"):
                return _docx(caminho)
        elif ext in _SLIDES:
            if ole:
                return ler_ppt(caminho, _criado_ole(caminho))
            if inicio.startswith(b"PK"):
                return ler_pptx(caminho, _criado_ooxml)
        elif ole or inicio.startswith(b"PK"):
            return _excel(caminho, ole)
        # Arquivos .doc e .xls que por dentro são RTF ou página da internet.
        if ext in (".doc", ".xls"):
            if inicio.lstrip().startswith(b"{\\rtf"):
                return _so_texto(_rtf(Path(caminho).read_bytes()))
            if b"<" in inicio and re.search(rb"<(html|table|!doctype|\?xml|meta|head)", inicio, re.I):
                return _so_texto(_html(Path(caminho).read_bytes()))
        raise ErroLeitura("corrompido")
    except ErroLeitura:
        raise
    except FileNotFoundError:
        raise ErroLeitura("sumiu") from None
    except PermissionError:
        raise ErroLeitura("em_uso") from None
    except MemoryError:
        raise ErroLeitura("grande") from None
    except OSError as e:
        if getattr(e, "winerror", None) in (32, 33):
            raise ErroLeitura("em_uso") from None
        raise ErroLeitura("corrompido") from None
    except Exception:
        # A mensagem original pode citar o conteúdo, por isso é descartada.
        raise ErroLeitura("corrompido") from None


def _data_plausivel(d) -> float | None:
    try:
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        t = d.timestamp()
        # 1980 e 1601 são datas de preenchimento, não datas reais.
        return t if d.year > 1980 and t < time.time() + 86400 else None
    except (AttributeError, ValueError, OverflowError, OSError):
        return None


def _data_iso(texto: str | None) -> float | None:
    try:
        return _data_plausivel(dt.datetime.fromisoformat(texto[:26]))
    except (TypeError, ValueError):
        return None


def _txt(caminho) -> Documento:
    if Path(caminho).stat().st_size > _MAX_TXT:
        raise ErroLeitura("grande")
    dados = Path(caminho).read_bytes()
    if dados[:2] in (b"\xff\xfe", b"\xfe\xff"):
        texto = dados.decode("utf-16", "replace")
    elif b"\0" in dados[:8192]:  # não é texto, apesar do nome
        raise ErroLeitura("corrompido")
    else:
        try:
            texto = dados.decode("utf-8-sig")
        except UnicodeDecodeError:  # Bloco de Notas de Windows antigos
            texto = dados.decode("cp1252", "replace")
    if not texto.strip():
        raise ErroLeitura("vazio")
    doc = Documento()
    doc.juntar(texto.replace("\r\n", "\n"))
    return doc


def _so_texto(texto: str) -> Documento:
    doc = Documento()
    if not texto.strip():
        raise ErroLeitura("corrompido")
    doc.juntar(texto)
    return doc


# ---------- Word e Excel novos ----------


def _criado_ooxml(z: zipfile.ZipFile) -> float | None:
    try:
        info = z.getinfo("docProps/core.xml")
        if info.file_size > 1_000_000:
            return None
        no = fromstring(z.read(info)).find("{http://purl.org/dc/terms/}created")
        return _data_plausivel(dt.datetime.fromisoformat(no.text.strip()))
    except Exception:
        return None


_PARTES_WORD = re.compile(r"word/(document\d*|header\d*|footer\d*|footnotes|endnotes|comments)\.xml$")


def _docx(caminho) -> Documento:
    with zipfile.ZipFile(caminho) as z:
        partes = [i for i in z.infolist() if _PARTES_WORD.match(i.filename)]
        if not any("document" in i.filename for i in partes):
            raise ErroLeitura("corrompido")
        if sum(i.file_size for i in partes) > _MAX_XML:
            raise ErroLeitura("grande")
        doc = Documento(criado=_criado_ooxml(z))
        partes.sort(key=lambda i: "document" not in i.filename)
        for parte in partes:
            with z.open(parte) as f:
                doc.juntar(_texto_word(f))
        return doc


def _texto_word(f) -> str:
    saida, ignorar = [], 0
    for evento, el in iterparse(f, events=("start", "end")):
        tag = el.tag
        if tag == _MC + "Fallback":  # cópia da caixa de texto para programas antigos
            ignorar += 1 if evento == "start" else -1
        elif evento == "start":
            if tag == _W + "txbxContent" and not ignorar:
                saida.append("\n")
        elif ignorar:
            pass
        elif tag == _W + "t":
            saida.append(el.text or "")
        elif tag in (_W + "tab", _W + "ptab"):
            saida.append("\t")
        elif tag == _W + "noBreakHyphen":
            saida.append("-")
        elif tag in (_W + "p", _W + "br", _W + "cr"):
            saida.append("\n")
        if evento == "end" and tag in (_W + "p", _W + "tbl"):
            el.clear()
    return "".join(saida)


# ---------- Excel ----------


def _excel(caminho, ole) -> Documento:
    if ole:
        criado = _criado_ole(caminho)
    else:
        with zipfile.ZipFile(caminho) as z:
            if sum(i.file_size for i in z.infolist() if i.filename.endswith((".xml", ".bin"))) > _MAX_XML:
                raise ErroLeitura("grande")
            if eh_odf(z):
                conferir_senha(z)
                criado = _data_iso(criado_odf(z))
            else:
                criado = _criado_ooxml(z)
    doc = Documento(criado=criado, unidade="celula")
    try:
        livro = calamine.CalamineWorkbook.from_path(caminho)
    except calamine.PasswordError:
        raise ErroLeitura("senha") from None
    falhas = 0
    for info in livro.sheets_metadata:
        if info.typ != calamine.SheetTypeEnum.WorkSheet:
            continue
        try:
            aba = livro.get_sheet_by_name(info.name)
        except calamine.CalamineError:
            falhas += 1
            continue
        doc.abas.append(info.name)
        if aba.start is not None and not _ler_aba(doc, aba, len(doc.abas) - 1):
            break
    if falhas:
        if not doc.abas:
            raise ErroLeitura("corrompido")
        doc.parcial = True
    return doc


def _ler_aba(doc, aba, n_aba) -> bool:
    primeira = aba.start[1]
    colunas_matricula: set[int] = set()
    colunas_fim: set[int] = set()
    for i, linha in enumerate(aba.iter_rows(), 1):
        for j, valor in enumerate(linha, primeira + 1):
            if valor == "" or valor is None:
                continue
            texto = _celula(valor)
            if not texto.strip():
                continue
            if i <= 15 and isinstance(valor, str) and len(valor) < 40 and re.search(r"\bmatr", valor, re.I):
                colunas_matricula.add(j)
            if i <= 15 and isinstance(valor, str) and len(valor) < 40 and re.search(r"\b(vencimento|vence|validade)\b", valor, re.I):
                colunas_fim.add(j)
            if j in colunas_fim and isinstance(valor, dt.date) and 1990 <= valor.year <= 2100:
                dia = f"{valor:%Y-%m-%d}"
                if dia in doc.datas or len(doc.datas) < MAX_POR_ARQUIVO:
                    doc.datas.setdefault(dia, " | ".join(t for v in linha if v not in ("", None) and (t := _celula(v)))[:150])
            solto = texto.strip()
            if solto.isdigit():
                doc.extras.update(zeros_perdidos(solto))
            if j in colunas_matricula:
                numero = solto.replace(".", "")
                if numero.isdigit() and len(numero) <= 9:
                    doc.extras.add("matx" + numero)
            # A barra separa as células, para números vizinhos não se juntarem.
            if not doc.juntar(texto, n_aba, i, j, " | "):
                return False
    return True


def _celula(v) -> str:
    if isinstance(v, bool):
        return "verdadeiro" if v else "falso"
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.10g}".replace(".", ",") if abs(v) < 1e9 else f"{v:.2f}".replace(".", ",")
    if isinstance(v, dt.datetime):
        return v.strftime("%d/%m/%Y" if v.time() == dt.time() else "%d/%m/%Y %H:%M")
    if isinstance(v, dt.date):
        return v.strftime("%d/%m/%Y")
    return str(v)


# ---------- Formatos antigos (OLE) ----------


def _criado_ole(caminho) -> float | None:
    try:
        with olefile.OleFileIO(caminho) as ole:
            return _data_plausivel(ole.get_metadata().create_time)
    except Exception:
        return None


def _ole_com_senha(caminho) -> bool:
    try:
        with olefile.OleFileIO(caminho) as ole:
            return ole.exists("EncryptedPackage") or ole.exists("EncryptionInfo")
    except Exception:
        raise ErroLeitura("corrompido") from None


def _doc(caminho) -> Documento:
    """Word 97-2003 (e 95): monta o texto pela tabela de pedaços do arquivo."""
    with olefile.OleFileIO(caminho) as ole:
        if not ole.exists("WordDocument"):
            raise ErroLeitura("corrompido")
        w = ole.openstream("WordDocument").read()
        ident, versao = struct.unpack_from("<HH", w, 0)
        marcas = struct.unpack_from("<H", w, 0x0A)[0]
        if marcas & 0x0100:
            raise ErroLeitura("senha")
        if ident == 0xA5DC or versao < 0xC0:  # Word 6 e 95
            ini, fim = struct.unpack_from("<II", w, 0x18)
            bruto = w[ini:fim].decode("cp1252", "replace")
        elif ident == 0xA5EC:
            tabela = ole.openstream("1Table" if marcas & 0x0200 else "0Table").read()
            fc, tam = struct.unpack_from("<II", w, 0x01A2)
            bruto = _pedacos_doc(w, tabela[fc : fc + tam])
        else:
            raise ErroLeitura("corrompido")
    doc = Documento(criado=_criado_ole(caminho))
    doc.juntar(_limpar_doc(bruto))
    return doc


def _pedacos_doc(w: bytes, clx: bytes) -> str:
    pos = 0
    while pos < len(clx) and clx[pos] == 1:  # formatação, não interessa
        pos += 3 + struct.unpack_from("<H", clx, pos + 1)[0]
    if pos >= len(clx) or clx[pos] != 2:
        raise ErroLeitura("corrompido")
    tam = struct.unpack_from("<I", clx, pos + 1)[0]
    plc = clx[pos + 5 : pos + 5 + tam]
    n = (len(plc) - 4) // 12
    limites = struct.unpack_from(f"<{n + 1}I", plc, 0)
    saida = []
    for i in range(n):
        fc = struct.unpack_from("<I", plc, 4 * (n + 1) + 8 * i + 2)[0]
        letras = limites[i + 1] - limites[i]
        if letras < 0:
            raise ErroLeitura("corrompido")
        if fc & 0x40000000:
            ini = (fc & 0x3FFFFFFF) // 2
            saida.append(w[ini : ini + letras].decode("cp1252", "replace"))
        else:
            saida.append(w[fc : fc + 2 * letras].decode("utf-16-le", "replace"))
    return "".join(saida)


def _limpar_doc(s: str) -> str:
    # Campos: \x13 instrução \x14 resultado \x15. Só o resultado aparece para a pessoa.
    saida, pilha = [], []
    for c in s:
        if c == "\x13":
            pilha.append(True)
        elif c == "\x14":
            if pilha:
                pilha[-1] = False
        elif c == "\x15":
            if pilha:
                pilha.pop()
        elif not any(pilha):
            saida.append(c)
    s = "".join(saida)
    s = s.replace("\x1e", "-").replace("\x1f", "").replace("\t", " ")
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "\n", s)


# ---------- PDF ----------


def _tem_imagem_grande(pagina) -> bool:
    """Página escaneada que só tem por cima um carimbo ou a assinatura digital em texto."""
    largura, altura = pagina.get_size()
    for obj in pagina.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
        e, b, d, c = obj.get_bounds()
        if (d - e) * (c - b) > largura * altura / 2:
            return True
    return False


def _pdf(caminho, escaneadas) -> Documento:
    try:
        pdf = pdfium.PdfDocument(caminho)
    except pdfium.PdfiumError as e:
        raise ErroLeitura("senha" if getattr(e, "err_code", None) == 4 else "corrompido") from None
    try:
        doc = Documento(criado=_data_pdf(pdf), unidade="pagina")
        falhas = 0
        for n in range(len(pdf)):
            try:
                pagina = pdf[n]
                pagina_texto = pagina.get_textpage()
                texto = pagina_texto.get_text_range()
                pagina_texto.close()
                letras = sum(c.isalnum() for c in texto)
                escaneada = letras < 5 or (letras < 400 and _tem_imagem_grande(pagina))
                pagina.close()
            except pdfium.PdfiumError:
                falhas += 1
                continue
            # O pdfium marca assim a palavra dividida no fim da linha.
            texto = re.sub(r"[\ufffe\x02]\s*", "", texto).replace("\r\n", "\n")
            if escaneada:
                doc.paginas_sem_texto.append(n + 1)
                texto = "\n".join(t for t in (texto.strip(), escaneadas.get(n + 1, "")) if t)
            if not doc.juntar(texto, n + 1):
                break
        if falhas:
            if falhas == len(pdf):
                raise ErroLeitura("corrompido")
            doc.parcial = True
        return doc
    finally:
        pdf.close()


def _data_pdf(pdf) -> float | None:
    try:
        s = pdf.get_metadata_dict().get("CreationDate", "")
        m = re.match(r"(?:D:)?(\d{4})(\d\d)?(\d\d)?(\d\d)?(\d\d)?(\d\d)?\s*(?:([+-])(\d\d)'?(\d\d)?|Z)?", s)
        ano, mes, dia, h, mi, seg, sinal, fh, fm = m.groups()
        d = dt.datetime(int(ano), int(mes or 1), int(dia or 1), int(h or 0), int(mi or 0), int(seg or 0))
        if sinal:
            fuso = dt.timedelta(hours=int(fh), minutes=int(fm or 0))
            d = d.replace(tzinfo=dt.timezone(fuso if sinal == "+" else -fuso))
        elif "Z" not in s:
            d = d.astimezone()  # sem fuso gravado: considera a hora local
        return _data_plausivel(d)
    except Exception:
        return None


# ---------- RTF e HTML disfarçados ----------

_RTF = re.compile(r"\\([a-z]{1,32})(-?\d{1,10})?[ ]?|\\'([0-9a-f]{2})|\\([^a-z])|([{}])|[\r\n]+|([^\\{}\r\n]+)", re.I)
_RTF_IGNORAR = frozenset(
    "fonttbl colortbl stylesheet info pict object themedata datastore latentstyles listtable "
    "listoverridetable rsidtbl generator xmlnstbl fldinst".split()
)


def _rtf(dados: bytes) -> str:
    saida, pilha, ignorar, pular = [], [], False, 0
    unicode_pula = 1
    for m in _RTF.finditer(dados.decode("latin-1")):
        palavra, num, hexa, sinal, chave, solto = m.groups()
        if chave == "{":
            pilha.append((ignorar, unicode_pula))
        elif chave == "}":
            if pilha:
                ignorar, unicode_pula = pilha.pop()
        elif sinal == "*":
            ignorar = True
        elif palavra in _RTF_IGNORAR:
            ignorar = True
        elif ignorar:
            continue
        elif palavra == "uc":
            unicode_pula = int(num or 1)
        elif palavra == "u" and num:
            saida.append(chr(int(num) % 65536))
            pular = unicode_pula
        elif palavra in ("par", "line", "cell", "row", "sect", "page"):
            saida.append("\n")
        elif palavra == "tab" or sinal == "~":
            saida.append(" ")
        elif sinal in ("{", "}", "\\"):
            saida.append(sinal)
        elif sinal == "_":
            saida.append("-")
        elif hexa:
            if pular:
                pular -= 1
            else:
                saida.append(bytes.fromhex(hexa).decode("cp1252", "replace"))
        elif solto:
            saida.append(solto[pular:])
            pular = 0
    return "".join(saida)


class _TextoHtml(HTMLParser):
    def __init__(self):
        super().__init__()
        self.saida, self.ignorar = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignorar += 1
        elif tag in ("td", "th"):
            self.saida.append(" | ")
        elif tag in ("br", "p", "tr", "div", "li", "h1", "h2", "h3"):
            self.saida.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.ignorar:
            self.ignorar -= 1

    def handle_data(self, dados):
        if not self.ignorar:
            self.saida.append(dados)


def texto_html(texto: str) -> str:
    p = _TextoHtml()
    p.feed(texto)
    p.close()
    return "".join(p.saida)


def _html(dados: bytes) -> str:
    try:
        texto = dados.decode("utf-16" if dados[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        texto = dados.decode("cp1252", "replace")
    return texto_html(texto)
