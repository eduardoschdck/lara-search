"""Acha datas de vencimento no texto. São sugestões: a pessoa confere no documento.

Só aceita data com uma palavra de vencimento junto. Um prazo ("válida por 30 dias") só vira
data quando o documento diz claramente quando começou.
"""

import calendar
import datetime as dt
import re

from .normalizar import dobrar

MAX_POR_ARQUIVO = 300
_MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
_DATA = rf"(?:(\d{{1,2}})\s?[/.-]\s?(\d{{1,2}})\s?[/.-]\s?(\d{{4}}|\d{{2}})(?!\d)|(\d{{1,2}})\s?[o ]?\s?de\s+({'|'.join(_MESES)})\s+de\s+(\d{{4}}))"
_FIM = re.compile(
    r"(?<![a-z])(?:"
    r"valid[ao]s?\s+ate|validade(?:\s+ate)?|(?:data\s+d[eo]\s+)?vencimento|vence(?:ra)?(?:\s+em)?|vencivel\s+em|"
    r"vigencia\s+ate|vigente\s+ate|vigora(?:ra)?\s+ate|expira(?:ra)?\s+em|"
    r"(?:termino|encerramento|termo\s+final)(?:\s+(?:em|previsto\s+para|d[ao]\s+(?:contrato|vigencia|locacao)))?"
    rf")\s*(?:[:|–-]|\bem\b|\bno\s+dia\b|\bo?\s*dia\b)?\s*(?:[:|])?\s*(?:o\s+)?(?:dia\s+)?{_DATA}"
)
_PRAZO = re.compile(
    r"(?<![a-z])(?:valid[ao]s?|validade|vigencia|vigorara|prazo\s+(?:de\s+)?(?:locacao|vigencia|validade|do\s+contrato|da\s+locacao))"
    r"[^.;\n\d]{0,40}?(\d{1,4})\s*(?:\([^)\n]{1,40}\)\s*)?(dias?|mes(?:es)?|anos?)(?![a-z])"
)
_COMECO = re.compile(
    r"(?<![a-z])(?:emitid[ao]s?(?:\s+(?:em|no\s+dia|as\s+[\d:h]+\s+d[eo]\s+dia))|expedid[ao]s?\s+em|data\s+d[ae]\s+(?:emissao|expedicao)|emissao|"
    r"(?:com\s+)?inicio(?:\s+(?:em|d[ao]\s+(?:contrato|vigencia|locacao)))?|iniciando(?:-se)?(?:\s+em)?|a\s+(?:partir|contar)\s+de)"
    rf"\s*[:|]?\s*(?:o\s+)?(?:dia\s+)?{_DATA}"
)


def ler_data(grupos) -> dt.date | None:
    d, m, a, d2, mes, a2 = grupos
    try:
        if d2:
            data = dt.date(int(a2), _MESES.index(mes) + 1, int(d2))
        else:
            ano = int(a)
            data = dt.date(ano + 2000 if ano < 100 else ano, int(m), int(d))
    except ValueError:
        return None
    return data if 1990 <= data.year <= 2100 else None


def somar(d: dt.date, n: int, unidade: str) -> dt.date | None:
    try:
        if unidade.startswith("dia"):
            return d + dt.timedelta(days=n)
        meses = d.month - 1 + n * (12 if unidade.startswith("ano") else 1)
        ano, mes = d.year + meses // 12, meses % 12 + 1
        return dt.date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))
    except (ValueError, OverflowError):
        return None


def achar(texto: str) -> list[tuple[str, bool, int]]:
    """(data ISO, calculada, posição no texto)."""
    dobrado = dobrar(texto)
    achados: dict[str, tuple[bool, int]] = {}
    for m in _FIM.finditer(dobrado):
        if data := ler_data(m.groups()):
            achados.setdefault(data.isoformat(), (False, m.start()))
            if len(achados) >= MAX_POR_ARQUIVO:
                break
    if not achados:
        prazos, comecos = list(_PRAZO.finditer(dobrado)), list(_COMECO.finditer(dobrado))
        inicios = {d for m in comecos if (d := ler_data(m.groups()))}
        # Com dois começos ou dois prazos diferentes não dá para saber qual vale.
        duracoes = {(int(m[1]), m[2][:3]) for m in prazos}
        if len(inicios) == 1 and len(duracoes) == 1:
            n, unidade = duracoes.pop()
            if n and (fim := somar(inicios.pop(), n, unidade)) and fim.year <= 2100:
                achados[fim.isoformat()] = (True, prazos[0].start())
    return [(d, c, p) for d, (c, p) in achados.items()]


def trecho(texto: str, pos: int, limite=150) -> str:
    ini = max(0, pos - 40)
    while 0 < ini < pos and not texto[ini - 1].isspace():
        ini += 1
    return re.sub(r"\s+", " ", texto[ini : ini + limite]).strip(" |")
