"""Transforma texto em termos de busca.

O mesmo código é usado ao gravar o índice e ao interpretar o que foi digitado.
É isso que faz "123.456.789-09" e "12345678909" serem equivalentes.
"""

import re
import unicodedata
from typing import NamedTuple

ROTULOS_MATRICULA = frozenset({"matricula", "matriculas", "matr", "mat"})
PREFIXO_MATRICULA = "matx"  # termo interno: número perto da palavra "matrícula"


class Termo(NamedTuple):
    texto: str
    inicio: int
    fim: int


class _Dobra(dict):
    """Mapa de letra para letra simples. Sempre 1 para 1, para preservar as posições."""

    def __missing__(self, codigo):
        c = chr(codigo)
        if c in "‐‑‒–—―−":
            r = "-"
        elif c in "ºª°":
            r = " "
        else:
            base = [x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x)]
            r = base[0].lower()[:1] if base else " "
        self[codigo] = r
        return r


_dobra = _Dobra()
_INVISIVEIS = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff\x00"))


def limpar(texto: str) -> str:
    """Prepara o texto extraído: junta acentos soltos e tira caracteres invisíveis."""
    return unicodedata.normalize("NFC", texto.translate(_INVISIVEIS))


def dobrar(texto: str) -> str:
    """Sem acentos e sem maiúsculas, com o mesmo comprimento do original."""
    return texto.translate(_dobra)


# Quebra de linha só é aceita dentro de um número quando há pontuação junto.
_PONTO = r"(?:\s?\.\s?|[ ]{0,2})"
_TRACO = r"(?:\s?[-./]\s?|[ ]{0,2})"
_BARRA = r"(?:\s?/\s?|[ ]{0,2})"
_TERMOS = re.compile(
    rf"""
    (?P<rotulo>(?:cpf|cnpj|cgc|matricula|matr|mat)(?=\d))
  | (?P<cnpj>[0-9a-z]{{2}}{_PONTO}[0-9a-z]{{3}}{_PONTO}[0-9a-z]{{3}}{_BARRA}[0-9a-z]{{4}}{_TRACO}\d{{2}}(?![0-9a-z]))
  | (?P<cpf>\d{{3}}{_PONTO}\d{{3}}{_PONTO}\d{{3}}{_TRACO}\d{{2}}(?![0-9a-z])(?!\.\d))
  | (?P<rg>\d{{1,2}}\.\d{{3}}\.\d{{3}}-[\dx](?![0-9a-z]))
  | (?P<valor>(?:\d{{1,3}}(?:\.\d{{3}})+|\d{{3,}}),\d{{2}}(?!\d)(?!\.\d))
  | (?P<milhar>\d{{1,3}}(?:\.\d{{3}})+(?!\d)(?!\.\d))
  | (?P<palavra>[0-9a-z]+)
    """,
    re.VERBOSE,
)
_PALAVRA = re.compile(r"[0-9a-z]+")
_NAO_ALFANUM = re.compile(r"[^0-9a-z]+")


def cpf_valido(d: str) -> bool:
    if len(d) != 11 or not d.isdigit() or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (soma * 10 % 11) % 10 != int(d[n]):
            return False
    return True


def cnpj_valido(d: str) -> bool:
    """Vale para o CNPJ numérico e para o alfanumérico (valor da letra = ASCII - 48)."""
    d = d.upper()
    if len(d) != 14 or not d[12:].isdigit() or d == d[0] * 14:
        return False
    if not all(c.isdigit() or "A" <= c <= "Z" for c in d[:12]):
        return False
    for n in (12, 13):
        pesos = ([5, 4, 3, 2] if n == 12 else [6, 5, 4, 3, 2]) + [9, 8, 7, 6, 5, 4, 3, 2]
        resto = sum((ord(c) - 48) * p for c, p in zip(d[:n], pesos)) % 11
        if (0 if resto < 2 else 11 - resto) != int(d[n]):
            return False
    return True


def separar(dobrado: str) -> tuple[list[Termo], list[str]]:
    """Devolve os termos na ordem do texto e termos extras (sem posição)."""
    termos: list[Termo] = []
    extras: list[str] = []
    junta = termos.append
    pos = 0
    while m := _TERMOS.search(dobrado, pos):
        grupo = m.lastgroup
        ini, pos = m.span()
        trecho = m.group()
        if grupo == "palavra":
            junta(Termo(trecho, ini, pos))
        elif grupo == "rotulo":
            inteiro = _PALAVRA.match(dobrado, ini)
            if cnpj_valido(inteiro.group()):  # CNPJ alfanumérico que começa com "MAT", por exemplo
                pos = inteiro.end()
                trecho = inteiro.group()
            junta(Termo(trecho, ini, pos))
        elif grupo == "valor":
            # Dinheiro não pode se confundir com matrícula: 12.345,00 vira "12345v00".
            junta(Termo(trecho.replace(".", "").replace(",", "v"), ini, pos))
        elif grupo in ("rg", "milhar"):
            junta(Termo(_NAO_ALFANUM.sub("", trecho), ini, pos))
        else:
            junto = _NAO_ALFANUM.sub("", trecho)
            pontuado = any(c in trecho for c in "./-")
            if grupo == "cnpj" and not junto.isdigit() and junto != trecho:
                aceita = "/" in trecho or trecho.count(".") >= 2 or (
                    any(c.isdigit() for c in junto[:12]) and cnpj_valido(junto)
                )
            else:
                aceita = True
            if aceita:
                junta(Termo(junto, ini, pos))
                if not pontuado and junto != trecho:
                    extras.extend(_PALAVRA.findall(trecho))
            else:
                for p in _PALAVRA.finditer(dobrado, ini, pos):
                    junta(Termo(p.group(), p.start(), p.end()))
    return termos, extras


def eh_numero_curto(t: str) -> bool:
    """Número que pode ser matrícula (não CPF, CNPJ ou celular)."""
    return t.isdigit() and len(t) <= 9


def marcas_matricula(termos: list[Termo]) -> set[str]:
    """Números que aparecem perto de "matrícula", "matr." ou "mat."."""
    marcas = set()
    for i, t in enumerate(termos):
        if t.texto in ROTULOS_MATRICULA:
            for v in termos[max(0, i - 2) : i + 9]:
                if eh_numero_curto(v.texto):
                    marcas.add(PREFIXO_MATRICULA + v.texto)
    return marcas


def zeros_perdidos(digitos: str) -> list[str]:
    """CPF/CNPJ possíveis para um número de planilha que perdeu zeros à esquerda."""
    achados = []
    if digitos.isdigit():
        if 7 <= len(digitos) < 11 and cpf_valido(digitos.zfill(11)):
            achados.append(digitos.zfill(11))
        if 9 <= len(digitos) < 14 and cnpj_valido(digitos.zfill(14)):
            achados.append(digitos.zfill(14))
    return achados
