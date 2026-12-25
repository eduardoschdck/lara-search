"""O que a janela "Ver" mostra: trechos, linhas de planilha e a imagem da página do PDF.

O arquivo original só é aberto no processo separado (servir), e só para leitura.
"""

import os
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from .consulta import interpretar
from .documento import ErroLeitura, Mapa, abrir_texto, letra_coluna
from .normalizar import dobrar
from .trecho import achar, montar

TEMPO_LIMITE = 20.0
MAX_PIXELS = 16_000_000
_ANTES, _DEPOIS = 1500, 3000  # letras em volta do que foi encontrado
_LINHAS, _COLUNAS = 8, 12
_JUNTO = 40  # palavras diferentes a esta distância contam como um achado só


def _agrupar(achados, mesmo_lugar=lambda a, b: True) -> list[tuple[int, int]]:
    """"João" e "Silva" lado a lado são uma ocorrência, e não duas."""
    grupos, partes = [], set()
    for ini, fim, parte in achados:
        if grupos:
            a, b = grupos[-1]
            if ini < b:  # o mesmo pedaço, achado de dois jeitos
                grupos[-1] = (a, max(b, fim))
                partes.add(parte)
                continue
            if parte not in partes and ini - b <= _JUNTO and mesmo_lugar(a, ini):
                grupos[-1] = (a, fim)
                partes.add(parte)
                continue
        grupos.append((ini, fim))
        partes = {parte}
    return grupos


@dataclass
class Tabela:
    aba: str
    titulos: list[str]
    linhas: list[tuple[int, list[str]]]  # (número da linha, células)
    atual: tuple[int, int] | None  # (número da linha, posição da coluna)
    marcadas: set[tuple[int, int]]


class Fonte:
    """O texto de um arquivo com o que foi encontrado nele."""

    def __init__(self, texto: str, mapa: Mapa, digitado: str):
        self.texto, self.mapa = texto, mapa
        dobrado = dobrar(texto)
        consulta = interpretar(digitado).para(dobrado)
        com_parte = [] if consulta.vazia else achar(dobrado, consulta)
        self.achados = [(a, b) for a, b, _ in com_parte]
        lugar = (lambda a, b: mapa.onde(a) == mapa.onde(b)) if mapa.unidade else (lambda a, b: True)
        self.ocorrencias = _agrupar(com_parte, lugar)
        self._inicios = [a for a, _ in self.achados]
        pos = montar(texto, consulta)[1] if self.achados else None
        self.primeira = max(0, bisect_right([a for a, _ in self.ocorrencias], pos) - 1) if pos is not None else 0

    def lugar(self, ocorrencia) -> tuple | None:
        return self.mapa.onde(ocorrencia[0] if ocorrencia else 0)

    def descrever(self, ocorrencia) -> str:
        return self.mapa.descrever(ocorrencia[0]) if ocorrencia else ""

    def trecho(self, ocorrencia) -> tuple[int, int]:
        """Começo e fim do pedaço a mostrar, sem cortar linha no meio quando dá."""
        ini, fim = ocorrencia or (0, 0)
        a, b = max(0, ini - _ANTES), min(len(self.texto), fim + _DEPOIS)
        if self.mapa.unidade in ("pagina", "slide", "item") and (limites := self._limites(ini)):
            a, b = max(a, limites[0]), min(b, limites[1])
        if a and self.texto[a - 1] != "\n" and 0 <= (n := self.texto.find("\n", a, ini)):
            a = n + 1
        if b < len(self.texto) and (n := self.texto.rfind("\n", fim, b)) > 0:
            b = n
        return a, b

    def _limites(self, pos) -> tuple[int, int] | None:
        if self.mapa.unidade == "item":
            return self.mapa.bloco(pos, len(self.texto))
        inicios = self.mapa.inicios
        if not inicios:
            return None
        i = bisect_right(inicios, pos)
        return inicios[max(0, i - 1)], inicios[i] if i < len(inicios) else len(self.texto)

    def marcas(self, a: int, b: int) -> list[tuple[int, int]]:
        i = bisect_left(self._inicios, a)
        j = bisect_left(self._inicios, b)
        return self.achados[i:j]

    def numero_na_pagina(self, n: int) -> int:
        """Entre as ocorrências da mesma página, qual é a de número "n"."""
        pagina = self.lugar(self.ocorrencias[n])[0]
        return sum(self.lugar(o)[0] == pagina for o in self.ocorrencias[max(0, n - 3000) : n])

    # ---------- planilhas ----------

    def _linhas(self, aba: int, de: int, ate: int) -> dict[int, dict[int, tuple[str, int, int]]]:
        """{linha: {coluna: (texto, início, fim)}}"""
        m = self.mapa
        i = bisect_left(m.a, aba)
        f = bisect_right(m.a, aba)
        i, f = bisect_left(m.b, de, i, f), bisect_right(m.b, ate, i, f)
        saida: dict = {}
        for k in range(i, f):
            ini = m.inicios[k]
            fim = m.inicios[k + 1] if k + 1 < len(m.inicios) else len(self.texto)
            saida.setdefault(m.b[k], {})[m.c[k]] = (self.texto[ini:fim].removesuffix(" | "), ini, fim)
        return saida

    def tabela(self, ocorrencia) -> Tabela | None:
        """As linhas em volta da célula, com o título das colunas."""
        if not self.mapa.inicios:
            return None
        aba, linha, coluna = self.lugar(ocorrencia)
        perto = self._linhas(aba, linha - _LINHAS, linha + _LINHAS)
        colunas = sorted({c for l in perto.values() for c in l})
        meio = colunas.index(coluna)
        comeco = max(0, min(meio - _COLUNAS // 2, len(colunas) - _COLUNAS))
        colunas = colunas[comeco : comeco + _COLUNAS]
        n_titulo, titulos = self._titulos(aba, linha)
        marcadas = {
            (n, colunas.index(c)) for n, l in perto.items() for c, (_, a, b) in l.items() if c in colunas and self.marcas(a, b)
        }
        return Tabela(
            self.mapa.abas[aba],
            [titulos.get(c, ("",))[0] or letra_coluna(c) for c in colunas],
            [(n, [l.get(c, ("",))[0] for c in colunas]) for n, l in sorted(perto.items()) if n != n_titulo],
            (linha, colunas.index(coluna)) if ocorrencia and linha != n_titulo else None,
            {m for m in marcadas if m[0] != n_titulo},
        )

    def _titulos(self, aba, linha) -> tuple[int | None, dict]:
        """A linha de títulos costuma ser a primeira só com palavras, em pelo menos duas colunas."""
        for n, celulas in sorted(self._linhas(aba, 0, min(linha - 1, 30)).items()):
            valores = [c[0] for c in celulas.values()]
            if len(valores) >= 2 and all(len(v) <= 40 and not re.search(r"\d{3}", v) and re.search(r"[^\W\d]", v) for v in valores):
                return n, celulas
        return None, {}


def abrir(texto: bytes, mapa: bytes, digitado: str) -> Fonte:
    return Fonte(abrir_texto(texto), Mapa(mapa), digitado)


def guardada(con, id_: int, digitado: str) -> Fonte | None:
    """O texto da última leitura. None se o arquivo nunca foi lido."""
    c = con.execute("SELECT texto, mapa FROM conteudo WHERE id = ?", (id_,)).fetchone()
    return abrir(c["texto"], c["mapa"], digitado) if c else None


# ---------- processo separado ----------


def desenhar_pagina(caminho: str, numero: int, digitado: str, largura: int) -> dict:
    """A imagem da página e, para cada ocorrência, os retângulos (x, y, largura, altura) na imagem."""
    import ctypes

    import pypdfium2 as pdfium
    import pypdfium2.raw as cru

    try:
        pdf = pdfium.PdfDocument(caminho)
    except pdfium.PdfiumError as e:
        raise ErroLeitura("senha" if getattr(e, "err_code", None) == 4 else "corrompido") from None
    try:
        if not 1 <= numero <= len(pdf):
            raise ErroLeitura("mudou")
        pagina = pdf[numero - 1]
        w, h = pagina.get_size()
        escala = min(largura / max(w, 1.0), (MAX_PIXELS / max(1.0, w * h)) ** 0.5)
        imagem = pagina.render(scale=escala, rev_byteorder=False, prefer_bgrx=False)
        texto_pagina = pagina.get_textpage()
        bruto = texto_pagina.get_text_range()
        # As mesmas limpezas da leitura, guardando de onde veio cada letra.
        fora = {i for m in re.finditer(r"[\ufffe\x02]\s*|\r(?=\n)", bruto) for i in range(*m.span())}
        onde = [i for i in range(len(bruto)) if i not in fora]
        dobrado = dobrar("".join(bruto[i] for i in onde))
        consulta = interpretar(digitado).para(dobrado)
        achados = [] if consulta.vazia else achar(dobrado, consulta)

        def retangulos(a, b):
            saida = []
            ini, fim = onde[a], onde[b - 1] + 1
            for k in range(texto_pagina.count_rects(ini, fim - ini)):
                e, base, d, topo = texto_pagina.get_rect(k)
                pontos = []
                for x, y in ((e, topo), (d, base)):
                    px, py = ctypes.c_int(), ctypes.c_int()
                    cru.FPDF_PageToDevice(pagina, 0, 0, imagem.width, imagem.height, 0, x, y, px, py)
                    pontos.append((px.value, py.value))
                (x1, y1), (x2, y2) = pontos
                saida.append((min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)))
            return saida

        marcas = []
        for a, b in _agrupar(achados):
            dentro = [(x, y) for x, y, _ in achados if a <= x < b]
            marcas.append([r for x, y in dentro for r in retangulos(x, y)])
        return {
            "largura": imagem.width, "altura": imagem.height, "passo": imagem.stride, "dados": bytes(imagem.buffer),
            "marcas": marcas, "canais": imagem.n_channels,
        }
    finally:
        pdf.close()


def servir(canal):
    """Lê o original quando a pessoa pede para ver. Se travar, a tela encerra este processo."""
    from . import fotos
    from .leitor import _esta_na_nuvem
    from .leitores import ler

    while True:
        try:
            modo, caminho, extra = canal.recv()
        except (EOFError, OSError, KeyboardInterrupt):
            return
        try:
            if not os.path.exists(caminho):
                resposta = ("erro", "sumiu")
            elif _esta_na_nuvem(caminho):  # abrir forçaria o download
                resposta = ("erro", "nuvem")
            elif modo == "pagina" and caminho.lower().endswith(fotos.EXTENSOES):
                resposta = ("ok", fotos.desenhar(caminho, extra[2]))
            elif modo == "pagina":
                resposta = ("ok", desenhar_pagina(caminho, *extra))
            else:
                dados = ler(caminho, {}).preparar()
                resposta = ("ok", {"texto": dados["texto"], "mapa": dados["mapa"]})
        except ErroLeitura as e:
            resposta = ("erro", e.motivo)
        except MemoryError:
            resposta = ("erro", "grande")
        except PermissionError:
            resposta = ("erro", "em_uso")
        except Exception:
            resposta = ("erro", "corrompido")
        try:
            canal.send(resposta)
        except (OSError, KeyboardInterrupt):
            return
