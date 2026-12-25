"""Lê páginas escaneadas com o Tesseract, sem internet. Uma página por vez."""

import os
import re
from pathlib import Path

from .normalizar import cnpj_valido, cpf_valido

PASTA_IDIOMA = Path(__file__).resolve().parent.parent / "ocr"
PONTOS = 300  # por polegada
MAX_PIXELS = 40_000_000
CONFIANCA_MINIMA = 50  # abaixo disso a página pode estar deitada ou de cabeça para baixo
_api = None


def _motor():
    global _api
    if _api is None:
        # Cada leitor usa um núcleo só, para não pesar no computador.
        os.environ["OMP_THREAD_LIMIT"] = "1"
        # O Tesseract não abre pastas com acento no Windows (C:\Users\José). Por isso, caminho relativo.
        os.chdir(PASTA_IDIOMA)
        import tesserocr

        _api = tesserocr.PyTessBaseAPI(path="./", lang="por")
    return _api


def ler_imagem(dados: bytes, largura: int, altura: int, canais: int, passo: int, pontos: int) -> tuple[str, list, int]:
    """O texto, as palavras com a confiança de cada uma e a confiança geral (de 0 a 100)."""
    api = _motor()
    api.SetImageBytes(dados, largura, altura, canais, passo)
    api.SetSourceResolution(pontos)
    texto = api.GetUTF8Text()
    palavras = list(zip(texto.split(), api.AllWordConfidences()))
    confianca = api.MeanTextConf()
    api.Clear()
    return texto, palavras, confianca


def ler_pagina(caminho: str, numero: int) -> str:
    """"numero" começa em 1."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(caminho)
    try:
        pagina = pdf[numero - 1]
        largura, altura = pagina.get_size()
        escala = min(PONTOS / 72, (MAX_PIXELS / max(1.0, largura * altura)) ** 0.5)
        melhor, nota = "", -100
        for giro in (0, 90, 270, 180):
            imagem = pagina.render(scale=escala, grayscale=True, rotation=giro)
            dados = bytes(imagem.buffer)
            texto, _, confianca = ler_imagem(dados, imagem.width, imagem.height, imagem.n_channels, imagem.stride, round(escala * 72))
            if confianca > nota + 15:  # na dúvida, fica como a folha está
                melhor, nota = texto, confianca
            # Página em branco não tem o que girar.
            if nota >= CONFIANCA_MINIMA or (giro == 0 and _em_branco(dados)):
                break
        return corrigir_numeros(melhor.strip())
    finally:
        pdf.close()


# Letras e sinais que o OCR costuma pôr no lugar de um número.
_TROCAS = str.maketrans("OoQDlI|!iZzSsBG/?", "00001111122558677")
_D = r"[0-9OoQDlI|!iZzSsBG/?]"
_PONTO, _TRACO = r"\s?[.,:]\s?", r"\s?[-–—~.]\s?"
_CPF = re.compile(rf"(?<!\w)({_D}{{3}}){_PONTO}({_D}{{3}}){_PONTO}({_D}{{3}}){_TRACO}({_D}{{2}})(?!\w)")
_CNPJ = re.compile(rf"(?<!\w)({_D}{{2}}){_PONTO}({_D}{{3}}){_PONTO}({_D}{{3}})\s?[/7lI|]\s?({_D}{{4}}){_TRACO}({_D}{{2}})(?!\w)")


_MILHAR = re.compile(r"(?<![\d.,])(\d{1,3})(?:,|\. )(\d{3})(?![\d.,]\d)(?!\d)")  # "12,345" é 12.345


def corrigir_numeros(texto: str) -> str:
    """"123.456./89-09" vira "123.456.789-09". Só troca se os dígitos verificadores conferirem."""

    def trocar(m, sinais, valido):
        partes = [g.translate(_TROCAS) for g in m.groups()]
        if not valido("".join(partes)):
            return m[0]
        return "".join(p + s for p, s in zip(partes, (*sinais, "")))

    texto = _MILHAR.sub(r"\1.\2", texto)
    texto = _CNPJ.sub(lambda m: trocar(m, "../-", cnpj_valido), texto)
    return _CPF.sub(lambda m: trocar(m, "..-", cpf_valido), texto)


def _em_branco(dados: bytes) -> bool:
    escuros = len(dados) - len(dados.translate(None, bytes(range(128))))
    return escuros < len(dados) / 5000
