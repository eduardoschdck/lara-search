"""Texto para a pessoa enviar a quem cuida do computador.

Só números e códigos. Nunca nomes de arquivos, pastas, discos, buscas ou conteúdo.
"""

import datetime as dt
import os
import platform
import re
import sqlite3
from collections import Counter
from pathlib import Path

from .. import VERSAO
from . import indice
from .documento import VERSAO_LEITOR

_TIPOS = {"word": "Word", "excel": "Excel", "pdf": "PDF", "mapa": "Mapas", "slides": "Apresentações", "texto": "Texto simples", "foto": "Fotos de documentos"}
_MOTIVOS = {
    "senha": "Protegido por senha", "corrompido": "Danificado ou em formato desconhecido", "vazio": "Vazio",
    "em_uso": "Em uso ou sem permissão", "sumiu": "Fora do lugar na hora da leitura", "nuvem": "Só na nuvem", "grande": "Grande demais",
    "tempo": "Demorou demais", "ilegivel": "Escaneado sem texto reconhecido", "travou": "Falha durante a leitura", "parcial": "Lido só em parte",
}
# Do registro só passa o que tem exatamente este formato. Qualquer outra linha é ignorada.
_ERRO = re.compile(r"(\d{4}-\d\d-\d\d) \d\d:\d\d:\d\d (erro:[a-z_]+) ([A-Za-z]+) ((?:\w+\.py:\d+(?: < )?)+)", re.ASCII)
_EVENTO = re.compile(r"(\d{4}-\d\d-\d\d) \d\d:\d\d:\d\d (indexador_religado) (codigo=-?\w+)", re.ASCII)


def _tempo(s: float) -> str:
    if s < 60:
        return f"{s:.1f} s".replace(".", ",")
    m, s = divmod(round(s), 60)
    h, m = divmod(m, 60)
    return f"{h} h {m} min" if h else f"{m} min {s} s"


def _tamanho(n: int) -> str:
    return f"{n / 1e6:.1f} MB".replace(".", ",")


def _erros(pasta: Path) -> list[str]:
    contagem, ultimo = Counter(), {}
    for nome in ("registro.antigo.txt", "registro.txt"):
        try:
            linhas = (pasta / nome).read_text("utf-8", "replace").splitlines()
        except OSError:
            continue
        for linha in linhas:
            if m := _ERRO.fullmatch(linha.strip()) or _EVENTO.fullmatch(linha.strip()):
                chave = " ".join(m.groups()[1:])
                contagem[chave] += 1
                ultimo[chave] = m[1]
    return [f"  {n} {'vez' if n == 1 else 'vezes'}: {c} (última em {dt.date.fromisoformat(ultimo[c]):%d.%m.%Y})" for c, n in contagem.most_common(30)]


def montar(con, pasta: Path) -> str:
    r = indice.resumo(con)
    tipos = dict(map(tuple, con.execute("SELECT tipo, count(*) FROM arquivos WHERE estado <> 'foto' GROUP BY tipo")))
    motivos = con.execute(
        "SELECT motivo, count(*) n FROM arquivos WHERE motivo IS NOT NULL AND estado <> 'foto' AND NOT pendente GROUP BY motivo ORDER BY n DESC").fetchall()
    conta = "SELECT count(*), coalesce(sum(o.texto IS NULL), 0) FROM ocr o JOIN arquivos a ON a.id = o.id WHERE a.tipo"
    paginas, fotos = con.execute(f"{conta} <> 'foto'").fetchone(), con.execute(f"{conta} = 'foto'").fetchone()
    tempos = indice.ler_config(con, "tempos") or {}
    tamanho = sum(os.path.getsize(p) for n in ("indice.db", "indice.db-wal") if (p := pasta / n).exists())
    linhas = [
        "Diagnóstico do Lara Search",
        f"Feito em: {dt.datetime.now():%d.%m.%Y %H:%M}",
        "",
        f"Versão: {VERSAO} (leitor {VERSAO_LEITOR}, banco {indice.VERSAO_BANCO})",
        f"Sistema: {platform.system()} {platform.release()} ({platform.version().split(':')[0]}), {platform.machine()}",
        f"Processadores: {os.cpu_count()}",
        f"SQLite: {sqlite3.sqlite_version}",
        "",
        f"Arquivos na busca: {r['total']}",
        *(f"  {_TIPOS.get(t, 'Outros')}: {n}" for t, n in sorted(tipos.items())),
        f"Ainda por ler: {r['pendentes']}",
        f"Páginas escaneadas: {paginas[0]} (faltam {paginas[1]})",
        f"Fotos conferidas: {fotos[0] - fotos[1]} (faltam {fotos[1]})",
        f"Tamanho do índice: {_tamanho(tamanho)}",
        f"Procura em: {'só uma pasta' if indice.ler_config(con, 'lugar') else 'computador inteiro'}",
        f"Discos internos: {len(indice.ler_config(con, 'discos', []))}",
        f"Pen drives e HDs externos na busca: {sum(bool(e['incluir']) for e in indice.ler_config(con, 'externos', []))}",
        "",
        "Motivos de não leitura:",
        *([f"  {_MOTIVOS.get(m, 'Outro')}: {n}" for m, n in motivos] or ["  nenhum"]),
        "",
        "Tempos:",
    ]
    if "conferencia" in tempos:
        linhas.append(f"  Última conferência dos discos: {_tempo(tempos['conferencia'])}")
    if "leitura" in tempos:
        linhas.append(f"  Última leitura: {_tempo(tempos['leitura'])} ({tempos.get('lidos', 0)} arquivos)")
    if len(tempos) == 0:
        linhas.append("  ainda não medidos")
    return "\n".join([*linhas, "", "Erros do programa:", *(_erros(pasta) or ["  nenhum"]), ""])
