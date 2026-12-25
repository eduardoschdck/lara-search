"""Transforma texto em termos de busca.

O mesmo código é usado ao gravar o índice e ao interpretar o que foi digitado.
É isso que faz "123.456.789-09" e "12345678909" serem equivalentes.
"""

import re
import unicodedata
from typing import NamedTuple

ROTULOS_MATRICULA = frozenset({"matricula", "matriculas", "matr", "mat"})
PREFIXO_MATRICULA = "matx"  # termo interno: número perto da palavra "matrícula"
PREFIXO_TELEFONE = "xtel"  # termo interno: telefone sem pontuação, com e sem DDD
PREFIXO_SEM_DDD = "xtels"  # termo interno: telefone escrito sem DDD


class Termo(NamedTuple):
    texto: str
    inicio: int
    fim: int


class Telefone(NamedTuple):
    inicio: int
    fim: int
    ddd: str  # vazio quando não foi escrito
    numero: str  # 8 ou 9 algarismos, ou o 0800 inteiro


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
_ROTULO = r"(?P<rotulo>(?:cpf|cnpj|cgc|matricula|matr|mat)(?=\d))"
_CNPJ = (
    rf"(?P<cnpj>[0-9a-z]{{2}}{_PONTO}[0-9a-z]{{3}}{_PONTO}[0-9a-z]{{3}}{_BARRA}[0-9a-z]{{4}}{_TRACO}\d{{2}}(?![0-9a-z]))"
)
_CPF = rf"(?P<cpf>\d{{3}}{_PONTO}\d{{3}}{_PONTO}\d{{3}}{_TRACO}\d{{2}}(?![0-9a-z])(?!\.\d))"
_COMUNS = r"""(?P<rg>\d{1,2}\.\d{3}\.\d{3}-[\dx](?![0-9a-z]))
  | (?P<valor>(?:\d{1,3}(?:\.\d{3})+|\d{3,}),\d{2}(?!\d)(?!\.\d))
  | (?P<milhar>\d{1,3}(?:\.\d{3})+(?!\d)(?!\.\d))
  | (?P<palavra>[0-9a-z]+)"""


def _juntar_padroes(*padroes):
    return re.compile("|".join(padroes), re.VERBOSE)


# Quando o que parecia CNPJ ou CPF não é, o mesmo lugar é lido pelo padrão seguinte.
_TERMOS = _juntar_padroes(_ROTULO, _CNPJ, _CPF, _COMUNS)
_SEM_CNPJ = _juntar_padroes(_ROTULO, _CPF, _COMUNS)
_SEM_DOCUMENTO = _juntar_padroes(_ROTULO, _COMUNS)
# Escrito com a pontuação própria de CNPJ (11.222.333/0001-81) ou de CPF (123.456.789-09).
_PONTUADO = re.compile(r"\w+\s?\.\s?\w+\s?\.\s?\w+(?:\s?/\s?\w+\s?[-./]\s?|\s?[-.]\s?)\d\d")
_PALAVRA = re.compile(r"[0-9a-z]+")
_NAO_ALFANUM = re.compile(r"[^0-9a-z]+")


# Não aceita quebra de linha: numa tabela, o número de baixo é de outra pessoa.
_TELEFONE = re.compile(
    r"""(?:(?<![0-9a-z])|(?<=tel)|(?<=cel)|(?<=fone))(?<![0-9][.,-])
    (?:(?P<gratis>0[38]00[ .-]{0,3}\d{3}[ .-]?\d{4})
      |(?:
         (?:(?:\+|00)?55[ .-]{0,2})?                        # Brasil
         (?:\([ ]?)?(?:0[ -]?(?:(?:xx|\*\*|\d\d)[ -]?)?)?       # 0, 0xx ou operadora
         (?P<ddd>[1-9][1-9])[ ]?\)?[ .-]{0,3}
       )?
       (?P<a>9[ .-]?\d{4}|[2-9]\d{3})[ .-]{0,3}(?P<b>\d{4})
    )(?![0-9a-z])(?![.,-]\d)""",
    re.VERBOSE,
)


def telefones(dobrado: str) -> list[Telefone]:
    """O que tem formato de telefone. Pode ser outro número: serve só para somar resultados."""
    return [
        Telefone(*m.span(), m["ddd"] or "", _NAO_ALFANUM.sub("", m["gratis"] or m["a"] + m["b"]))
        for m in _TELEFONE.finditer(dobrado)
    ]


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


def _parece_documento(grupo: str, trecho: str, junto: str) -> bool:
    """Texto comum também cai no formato: "no mês dez/2024 15", "10 123.456/2024 12"."""
    if junto == trecho or _PONTUADO.fullmatch(trecho):
        return True
    if grupo == "cpf":
        return cpf_valido(junto) or not any(c in trecho for c in "./-")
    if junto.isdigit():
        return cnpj_valido(junto) or not any(c in trecho for c in "./-")
    return any(c.isdigit() for c in junto[:8]) and cnpj_valido(junto)


def _simples(m: re.Match) -> str:
    if m.lastgroup == "valor":
        # Dinheiro não pode se confundir com matrícula: 12.345,00 vira "12345v00".
        return m.group().replace(".", "").replace(",", "v")
    return _NAO_ALFANUM.sub("", m.group())


def separar(dobrado: str) -> tuple[list[Termo], list[str]]:
    """Devolve os termos na ordem do texto e termos extras (sem posição)."""
    termos: list[Termo] = []
    extras: list[str] = []
    junta = termos.append
    pos = 0
    while m := _TERMOS.search(dobrado, pos):
        if m.lastgroup == "cnpj" and not _parece_documento("cnpj", m.group(), _simples(m)):
            m = _SEM_CNPJ.match(dobrado, m.start())
        if m.lastgroup == "cpf" and not _parece_documento("cpf", m.group(), _simples(m)):
            m = _SEM_DOCUMENTO.match(dobrado, m.start())
        ini, pos = m.span()
        texto = _simples(m)
        if m.lastgroup == "rotulo":
            inteiro = _PALAVRA.match(dobrado, ini)
            if cnpj_valido(inteiro.group()):  # CNPJ alfanumérico que começa com "MAT", por exemplo
                pos = inteiro.end()
                texto = inteiro.group()
        elif m.lastgroup in ("cnpj", "cpf"):
            trecho = m.group()
            if texto != trecho and not (texto.isdigit() and _PONTUADO.fullmatch(trecho)):
                # Pode ser coincidência: os pedaços também continuam encontráveis.
                extras.extend(map(_simples, _SEM_DOCUMENTO.finditer(trecho)))
        junta(Termo(texto, ini, pos))
    for t in telefones(dobrado):
        if t.ddd:
            extras += (PREFIXO_TELEFONE + t.numero, PREFIXO_TELEFONE + t.ddd + t.numero)
        elif t.fim - t.inicio > len(t.numero):  # escrito tudo junto, o próprio número já é um termo
            extras += (PREFIXO_TELEFONE + t.numero, PREFIXO_SEM_DDD + t.numero)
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
