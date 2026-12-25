"""Grafias parecidas com o que foi digitado, entre as palavras que existem no índice.

Só sugere: nunca mistura resultados. Não vale para números, em que uma troca seria outra pessoa.
"""

import re
import time
from itertools import product

from . import indice
from .consulta import interpretar
from .normalizar import dobrar, limpar

POUCOS = 5  # com mais resultados do que isso, não sugere
MAXIMO = 3
TEMPO = 2.0  # segundos
_POR_PALAVRA = 5
_LIGACOES = frozenset({"de", "da", "do", "das", "dos", "e"})
# Letras que abrem o mesmo som: "Cezar" e "Sezar", "Felipe" e "Philipe".
_COMECOS = {"s": "scz", "c": "csk", "z": "zs", "k": "kcq", "q": "qk", "f": "fp", "p": "pf", "i": "iyh", "y": "yi", "v": "vw", "w": "wv", "g": "gj",
            "j": "jg", "h": "haeiou", "a": "ah", "e": "eh", "o": "oh", "u": "uhw"}
_SONS = [(re.compile(a), b) for a, b in (
    (r"ph", "f"), (r"th", "t"), (r"ch(?=[rl])", "c"), (r"sch|sh", "x"), (r"^h", ""), (r"c(?=[ei])", "s"), (r"qu(?=[ei])|k|q", "c"), (r"g(?=[ei])", "j"),
    (r"y", "i"), (r"w", "v"), (r"z", "s"), (r"(.)\1", r"\1"), (r"n(?=[pb])|n$", "m"),
)]


def _som(p: str) -> str:
    for padrao, por in _SONS:
        p = padrao.sub(por, p)
    return p


def _distancia(a: str, b: str, limite: int) -> int:
    """Letras trocadas, faltando, sobrando ou invertidas. Acima do limite, devolve limite + 1."""
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    antes, linha = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nova = [i]
        for j, y in enumerate(b, 1):
            v = min(linha[j] + 1, nova[-1] + 1, linha[j - 1] + (x != y))
            if antes and j > 1 and x == b[j - 2] and a[i - 2] == y:
                v = min(v, antes[j - 2] + 1)
            nova.append(v)
        if min(nova) > limite:
            return limite + 1
        antes, linha = linha, nova
    return linha[-1]


def _parecidas(con, palavra: str, parar) -> list[tuple[float, str]]:
    """(diferença, palavra do índice), das mais parecidas e comuns para as menos."""
    limite = 1 if len(palavra) < 6 else 2
    som = _som(palavra)
    quantos = con.execute("SELECT doc FROM temp.palavras WHERE term = ?", (palavra,)).fetchone()
    quantos = quantos[0] if quantos else 0
    achadas = []

    def procurar(onde, args):
        cursor = con.execute(
            f"""SELECT term, doc FROM temp.palavras WHERE {onde} length(term) BETWEEN ? AND ?
                AND term NOT GLOB '*[^a-z]*'""", [*args, max(3, len(palavra) - 2), len(palavra) + 2])
        while linhas := cursor.fetchmany(1000):
            if parar():
                return
            for termo, n in linhas:
                if termo == palavra:
                    continue
                outro = _som(termo)
                mesmo_som = outro == som
                d = 0.5 if mesmo_som else _distancia(palavra, termo, limite)
                if d > 1:
                    d = min(d, 0.5 + _distancia(som, outro, 1))  # "Felipe" e "Philipe"
                if d > limite:
                    continue
                # Se a palavra digitada existe, só vale o mesmo som ou uma letra de diferença de uma muito mais comum.
                if quantos and not mesmo_som and (d > 1 or n < 10 * quantos):
                    continue
                achadas.append((d, -n, termo))

    for letra in _COMECOS.get(palavra[0], palavra[0]):
        procurar("term >= ? AND term < ? AND", (letra, letra + "{"))
    if not achadas and not quantos:
        procurar("", ())
    return [(d, t) for d, _, t in sorted(achadas)[:_POR_PALAVRA]]


def sugerir(con, digitado: str, filtro, desistir=lambda: False) -> list[tuple[str, int]]:
    """Até 3 grafias que têm resultado, com o número de arquivos de cada uma."""
    texto = dobrar(limpar(digitado))
    if re.search(r'[0-9"“”„«»]', texto) or interpretar(digitado).vazia:
        return []
    fim = time.monotonic() + TEMPO

    def parar():
        return desistir() or time.monotonic() > fim

    if parar():
        return []
    # A tela abre o banco só para leitura. Isto cria um atalho na memória, não no índice.
    leitura = con.execute("PRAGMA query_only").fetchone()[0]
    con.execute("PRAGMA query_only = OFF")
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.palavras USING fts5vocab(main, busca, row)")
    con.execute(f"PRAGMA query_only = {leitura}")

    pedacos = re.split(r"([a-z]+)", texto)
    onde, opcoes, pos = [], [], 0
    for i, p in enumerate(pedacos):
        original = digitado[pos : pos + len(p)] if len(texto) == len(digitado) else p
        pos += len(p)
        onde.append(original)
        if i % 2 and len(p) >= 3 and p not in _LIGACOES and len(opcoes) < 6:
            opcoes.append((i, [(0, None), *_parecidas(con, p, parar)]))
    combinacoes = []
    for escolha in product(*(o for _, o in opcoes)):
        trocas = {i: t for (i, _), (_, t) in zip(opcoes, escolha) if t}
        if trocas:
            combinacoes.append((sum(d for d, _ in escolha), trocas))
        if len(combinacoes) > 5000:
            break
    combinacoes.sort(key=lambda c: c[0])
    achadas = []
    for d, trocas in combinacoes[:40]:
        if parar():
            break
        nova = "".join(trocas.get(i, p) for i, p in enumerate(onde))
        n, resultados = indice.buscar_aos_poucos(con, nova, filtro, limite=1)
        if n:
            achadas.append((d, -n, trocas, resultados))
    if desistir():
        return []
    # Muito parecidas primeiro; entre elas, as que acham mais arquivos.
    achadas.sort(key=lambda a: (round(a[0]) > 1, a[1], a[0]))
    saida = []
    for _, n, trocas, resultados in achadas[:MAXIMO]:
        escritas = _como_no_documento(next(resultados, None))
        partes = [escritas.get(trocas[i], trocas[i].capitalize()) if i in trocas else escritas.get(dobrar(p), p) for i, p in enumerate(onde)]
        saida.append(("".join(partes).strip(), -n))
    return saida


def _como_no_documento(r) -> dict[str, str]:
    """Com os acentos e as maiúsculas do documento: "goncalves" aparece como "Gonçalves"."""
    if r is None:
        return {}
    return {dobrar(t): t.capitalize() if t.isupper() or t.islower() else t for t, destacado in r.trecho if destacado}
