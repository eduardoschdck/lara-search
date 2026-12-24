"""Mede leitura e busca com muitos arquivos fictícios.

Uso: python -m testes.medir_volume PASTA_TEMPORARIA [QUANTIDADE]
"""

import io
import itertools
import random
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import openpyxl
from reportlab.pdfgen import canvas

from lara_search.nucleo import indice
from lara_search.nucleo.indexador import LEITORES, processar, varrer
from lara_search.nucleo.indice import Filtro, buscar
from lara_search.nucleo.leitor import Leitor

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
SILABAS = "ba ca do fe gui jo la ma ne pi ro sa ti vo zé ção".split()
_r = random.Random(1)
PALAVRAS = ["".join(_r.choices(SILABAS, k=_r.randint(1, 4))) for _ in range(30000)]
PESOS = list(itertools.accumulate(1 / (i + 5) for i in range(len(PALAVRAS))))


def _texto(r, i):
    p = r.choices(PALAVRAS, cum_weights=PESOS, k=400)
    for nome in ("João", "Silva"):
        if r.random() < 0.3:
            p[r.randrange(400)] = nome
    if i % 100 == 0:
        p[10:10] = ["João", "Pereira", "da", "Silva"]
    if i % 10000 == 0:
        p[50:50] = ["CPF", "123.456.789-09", "matrícula", "12.345"]
    return [" ".join(p[k : k + 12]) for k in range(0, len(p), 12)]


def criar(args):
    raiz, ini, fim = args
    mem = io.BytesIO()
    openpyxl.Workbook().save(mem)
    with zipfile.ZipFile(mem) as z:
        modelo = {n: z.read(n) for n in z.namelist() if "sheet1.xml" not in n or "rels" in n}
    for i in range(ini, fim):
        r = random.Random(i)
        linhas = _texto(r, i)
        pasta = raiz / f"{i // 500:03}"
        pasta.mkdir(parents=True, exist_ok=True)
        if i % 5 < 3:
            corpo = "".join(f"<w:p><w:r><w:t>{l}</w:t></w:r></w:p>" for l in linhas)
            with zipfile.ZipFile(pasta / f"{i}.docx", "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("word/document.xml", f"<w:document {W}><w:body>{corpo}</w:body></w:document>")
        elif i % 5 == 3:
            corpo = "".join(f'<row r="{n}"><c r="A{n}" t="inlineStr"><is><t>{l}</t></is></c></row>' for n, l in enumerate(linhas, 1))
            with zipfile.ZipFile(pasta / f"{i}.xlsx", "w", zipfile.ZIP_DEFLATED) as z:
                for n, d in modelo.items():
                    z.writestr(n, d)
                z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{corpo}</sheetData></worksheet>')
        else:
            c = canvas.Canvas(str(pasta / f"{i}.pdf"))
            for n, l in enumerate(linhas):
                c.drawString(40, 800 - 18 * n, l)
            c.save()


def principal(base: Path, n: int):
    docs = base / "docs"
    t = time.time()
    if not docs.exists():
        with ProcessPoolExecutor(4) as ex:
            list(ex.map(criar, [(docs, i, min(i + 1000, n)) for i in range(0, n, 1000)]))
    print(f"criar {n} arquivos: {time.time() - t:.0f} s", flush=True)
    banco = base / "indice.db"
    con = indice.abrir(banco)
    t = time.time()
    varrer(con, [str(docs)])
    print(f"primeira varredura: {time.time() - t:.1f} s", flush=True)
    leitores = [Leitor() for _ in range(LEITORES)]
    t = time.time()
    processar(con, leitores)
    s = time.time() - t
    for l in leitores:
        l.encerrar()
    print(f"leitura com {LEITORES} leitores: {s:.0f} s ({n / s:.0f} arquivos/s)  {indice.resumo(con)}", flush=True)
    t = time.time()
    varrer(con, [str(docs)])
    print(f"varredura sem mudanças: {time.time() - t:.1f} s, pendentes {indice.resumo(con)['pendentes']}")
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    print(f"índice: {banco.stat().st_size / 1e6:.0f} MB")
    ano = Filtro("criado", de=time.time() - 86400, tipo="word")
    for q, f in (("João Silva", None), ("João Silva", ano), ("João Silva", Filtro(ordem="recentes")), ('"João Pereira"', None),
                 ("123.456.789-09", None), ("12.345", None), ("jo", None), ("a", None), ("ba ca do fe", None)):
        con = indice.abrir(banco, leitura=True)
        tempos = []
        for _ in range(3):
            t = time.time()
            total, _l = buscar(con, q, f)
            tempos.append(round((time.time() - t) * 1000))
        con.close()
        print(f"{q!r:20} {'com filtro' if f else '':10} {total:6} arquivos  {tempos} ms")


if __name__ == "__main__":
    principal(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 50000)
