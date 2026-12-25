"""Escolhe o pedaço do texto a mostrar e o que destacar nele."""

import re

from .consulta import Consulta
from .normalizar import dobrar, telefones

_ANTES, _DEPOIS = 70, 110
_MAX_ACHADOS = 3000
_ROTULO = re.compile(r"(?<![a-z])(?:matriculas?|matr|mat)(?![a-z])")


def _padrao(parte) -> re.Pattern:
    pedacos = []
    for t in parte.termos:
        if t[0].isdigit() or (len(t) == 14 and t[-2:].isdigit()):
            if "v" in t and t.replace("v", "").isdigit():
                t = t.replace("v", ",")
            sem_zeros = t.lstrip("0") if len(t) in (11, 14) else t
            zeros = f"0{{0,{len(t) - len(sem_zeros)}}}" if sem_zeros != t else ""
            zeros = r"[\s./-]{0,3}".join(["0?"] * (len(t) - len(sem_zeros))) + r"[\s./-]{0,3}" if zeros else ""
            corpo = r"[\s./-]{0,3}".join(map(re.escape, sem_zeros)) if len(t) > 3 else re.escape(t)
            pedacos.append(rf"(?<!\d)(?<!\d\.){zeros}{corpo}(?!\d)(?!\.\d)")
        else:
            pedacos.append(rf"(?<![0-9a-z]){re.escape(t)}(?![0-9a-z])")
    if parte.comeco:
        return re.compile(rf"(?<![0-9a-z]){re.escape(parte.termos[0])}[0-9a-z]*")
    return re.compile(r"[^0-9a-z]+".join(pedacos))


def achar(texto_dobrado: str, consulta: Consulta) -> list[tuple[int, int, int]]:
    """(início, fim, número da parte), em ordem de posição."""
    achados = []
    for i, parte in enumerate(consulta.partes):
        for n, m in enumerate(_padrao(parte).finditer(texto_dobrado)):
            if n >= _MAX_ACHADOS:
                break
            ini = m.start()
            while ini < m.end() and not texto_dobrado[ini].isalnum():
                ini += 1
            achados.append((ini, m.end(), i))
        if parte.telefone:
            ddd, numero = parte.telefone
            achados += [
                (t.inicio + (texto_dobrado[t.inicio] in "(+"), t.fim, i)
                for t in telefones(texto_dobrado) if t.numero == numero and (not ddd or t.ddd in ("", ddd))
            ][:_MAX_ACHADOS]
    achados.sort()
    return achados


def _melhor(achados, texto_dobrado, consulta):
    """O menor intervalo com o maior número de partes diferentes."""
    if consulta.matricula():
        for a in achados:
            if consulta.partes[a[2]].numero and _ROTULO.search(texto_dobrado, max(0, a[0] - 60), a[1] + 20):
                return [a]
    melhor, nota = [achados[0]], (-1, 0)
    ultimo = {}
    for a in achados:
        ultimo[a[2]] = a
        perto = [x for x in ultimo.values() if a[1] - x[0] <= _DEPOIS + _ANTES]
        atual = (len(perto), min(x[0] for x in perto) - a[1])
        if atual > nota:
            nota, melhor = atual, sorted(perto)
    return melhor


def montar(texto: str, consulta: Consulta) -> tuple[list[tuple[str, bool]], int | None]:
    """Pedaços (texto, destacado) e a posição principal, ou None se nada foi achado."""
    dobrado = dobrar(texto)
    consulta = consulta.para(dobrado)
    achados = achar(dobrado, consulta)
    if not achados:
        return [], None
    escolhidos = _melhor(achados, dobrado, consulta)
    janelas = [_janela(texto, escolhidos[0][0], escolhidos[-1][1])]
    vistos = {a[2] for a in escolhidos}
    for a in achados:  # partes que ficaram longe ganham um trecho próprio
        if a[2] not in vistos and len(janelas) < 3:
            vistos.add(a[2])
            janelas.append(_janela(texto, a[0], a[1]))
    saida: list[tuple[str, bool]] = []
    for ini, fim in janelas:
        if saida or ini > 0:
            saida.append((" … " if saida else "…", False))
        pos = ini
        for a, b, _ in achados:
            if a < pos or b > fim:
                continue
            saida.append((texto[pos:a], False))
            saida.append((texto[a:b], True))
            pos = b
        saida.append((texto[pos:fim], False))
    if texto[janelas[-1][1] :].strip(" |\n"):
        saida.append(("…", False))
    return [(re.sub(r"\s+", " ", t), d) for t, d in saida if t], escolhidos[0][0]


def _janela(texto, ini, fim):
    a, b = max(0, ini - _ANTES), min(len(texto), fim + _DEPOIS)
    while 0 < a < ini and not texto[a - 1].isspace():
        a += 1
    while fim < b < len(texto) and not texto[b].isspace():
        b -= 1
    return a, b
