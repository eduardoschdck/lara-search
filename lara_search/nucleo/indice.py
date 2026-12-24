"""Banco do índice (SQLite) e busca."""

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .consulta import Consulta, interpretar
from .documento import VERSAO_LEITOR, abrir_texto, localizar
from .normalizar import dobrar, limpar, separar
from .trecho import montar

VERSAO_BANCO = 1
TIPOS = {
    ".docx": "word", ".docm": "word", ".doc": "word",
    ".xlsx": "excel", ".xlsm": "excel", ".xlsb": "excel", ".xls": "excel",
    ".pdf": "pdf",
}

_ESQUEMA = """
CREATE TABLE config (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE arquivos (
    id INTEGER PRIMARY KEY,
    caminho TEXT NOT NULL UNIQUE,
    nome TEXT NOT NULL,
    pasta TEXT NOT NULL,
    tipo TEXT NOT NULL,
    tamanho INTEGER NOT NULL,
    modificado REAL NOT NULL,
    criado REAL NOT NULL,
    criado_aprox INTEGER NOT NULL DEFAULT 1,
    criado_sistema REAL NOT NULL,
    pendente INTEGER NOT NULL DEFAULT 1,
    estado TEXT NOT NULL DEFAULT 'novo',   -- novo, ok, erro, ocr
    motivo TEXT,
    paginas_ocr TEXT,
    versao_leitor INTEGER NOT NULL DEFAULT 0,
    varredura INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX arq_pendente ON arquivos (modificado DESC) WHERE pendente = 1;
CREATE INDEX arq_estado ON arquivos (estado);
CREATE TABLE conteudo (id INTEGER PRIMARY KEY, texto BLOB NOT NULL, mapa BLOB NOT NULL);
CREATE VIRTUAL TABLE busca USING fts5 (
    nome, texto, extras, content='', contentless_delete=1,
    tokenize='ascii', prefix='2 3 4'
);
"""


def abrir(caminho: Path, leitura=False) -> sqlite3.Connection:
    con = sqlite3.connect(caminho, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    con.execute("PRAGMA cache_size = -65536")
    versao = con.execute("PRAGMA user_version").fetchone()[0]
    if versao == 0 and not leitura:
        con.executescript(f"BEGIN; {_ESQUEMA} PRAGMA user_version = {VERSAO_BANCO}; COMMIT;")
    if leitura:
        con.execute("PRAGMA query_only = ON")
    return con


def ler_config(con, chave, padrao=None):
    r = con.execute("SELECT valor FROM config WHERE chave = ?", (chave,)).fetchone()
    return json.loads(r[0]) if r else padrao


def gravar_config(con, chave, valor):
    con.execute("INSERT OR REPLACE INTO config VALUES (?, ?)", (chave, json.dumps(valor)))
    con.commit()


def _termos_nome(nome: str) -> str:
    termos, extras = separar(dobrar(limpar(nome)))
    return " ".join([t.texto for t in termos] + extras)


def gravar_leitura(con, id_, nome, dados: dict):
    """Grava o conteúdo lido, trocando o anterior. Quem chama faz o commit."""
    con.execute("DELETE FROM busca WHERE rowid = ?", (id_,))
    con.execute(
        "INSERT INTO busca (rowid, nome, texto, extras) VALUES (?, ?, ?, ?)",
        (id_, _termos_nome(nome), dados["termos"], dados["extras"]),
    )
    con.execute("INSERT OR REPLACE INTO conteudo VALUES (?, ?, ?)", (id_, dados["texto"], dados["mapa"]))
    sem_texto = dados["paginas_sem_texto"]
    con.execute(
        """UPDATE arquivos SET pendente = 0, estado = ?, motivo = ?, paginas_ocr = ?, versao_leitor = ?,
           criado = coalesce(?, criado_sistema), criado_aprox = ? WHERE id = ?""",
        (
            "ocr" if sem_texto and dados["vazio"] else "ok",
            "parcial" if dados["parcial"] else None,
            json.dumps(sem_texto) if sem_texto else None,
            VERSAO_LEITOR,
            dados["criado"],
            dados["criado"] is None,
            id_,
        ),
    )


def gravar_erro(con, id_, nome, motivo: str):
    """O arquivo não lido continua podendo ser achado pelo nome."""
    con.execute("DELETE FROM busca WHERE rowid = ?", (id_,))
    con.execute("DELETE FROM conteudo WHERE id = ?", (id_,))
    con.execute("INSERT INTO busca (rowid, nome, texto, extras) VALUES (?, ?, '', '')", (id_, _termos_nome(nome)))
    con.execute(
        """UPDATE arquivos SET pendente = 0, estado = 'erro', motivo = ?, paginas_ocr = NULL, versao_leitor = ?,
           criado = criado_sistema, criado_aprox = 1 WHERE id = ?""",
        (motivo, VERSAO_LEITOR, id_),
    )


def apagar(con, ids):
    ids = [(i,) for i in ids]
    con.executemany("DELETE FROM busca WHERE rowid = ?", ids)
    con.executemany("DELETE FROM conteudo WHERE id = ?", ids)
    con.executemany("DELETE FROM arquivos WHERE id = ?", ids)


def resumo(con) -> dict:
    r = con.execute(
        """SELECT count(*) total, coalesce(sum(pendente), 0) pendentes,
           coalesce(sum(estado = 'erro' AND NOT pendente), 0) erros,
           coalesce(sum(estado = 'ocr' AND NOT pendente), 0) escaneados FROM arquivos"""
    ).fetchone()
    return dict(r)


@dataclass
class Filtro:
    campo_data: str = "modificado"  # ou "criado"
    de: float | None = None
    ate: float | None = None  # não incluído
    tipo: str | None = None
    ordem: str = "relevancia"  # relevancia, recentes, antigos


@dataclass
class Resultado:
    id: int
    caminho: str
    nome: str
    pasta: str
    tipo: str
    modificado: float
    criado: float
    criado_aprox: bool
    estado: str
    motivo: str | None
    trecho: list[tuple[str, bool]]
    local: str


def _condicoes(f: Filtro):
    campo = {"modificado": "a.modificado", "criado": "a.criado"}[f.campo_data]
    sql, args = "", []
    if f.de is not None:
        sql += f" AND {campo} >= ?"
        args.append(f.de)
    if f.ate is not None:
        sql += f" AND {campo} < ?"
        args.append(f.ate)
    if f.tipo:
        sql += " AND a.tipo = ?"
        args.append(f.tipo)
    return campo, sql, args


def buscar(con, digitado: str, filtro: Filtro | None = None, limite=30, pular=0) -> tuple[int, list[Resultado]]:
    total, resultados = buscar_aos_poucos(con, digitado, filtro, limite, pular)
    return total, list(resultados)


def buscar_aos_poucos(con, digitado: str, filtro: Filtro | None = None, limite=30, pular=0):
    """O total sai na hora. Os resultados vêm um a um, pois montar trechos de textos enormes demora."""
    filtro = filtro or Filtro()
    consulta = interpretar(digitado)
    if consulta.vazia:
        return 0, iter(())
    campo, cond, args = _condicoes(filtro)
    base = f"FROM busca JOIN arquivos a ON a.id = busca.rowid WHERE busca MATCH ?{cond}"
    total = con.execute(f"SELECT count(*) {base}", [consulta.todas(), *args]).fetchone()[0]
    if not total:
        return 0, iter(())
    if filtro.ordem == "relevancia":
        nivel, args_nivel = _nivel(consulta)
        ordem = f"{nivel}, bm25(busca, 4.0, 1.0, 1.0), a.modificado DESC, a.id"
    else:
        ordem, args_nivel = f"{campo} {'DESC' if filtro.ordem == 'recentes' else 'ASC'}, a.id", []
    linhas = con.execute(
        f"SELECT a.* {base} ORDER BY {ordem} LIMIT ? OFFSET ?",
        [consulta.todas(), *args, *args_nivel, limite, pular],
    ).fetchall()
    return total, (_resultado(con, r, consulta) for r in linhas)


def _nivel(consulta: Consulta):
    """Quanto menor, mais acima na lista."""
    dentro = "a.id IN (SELECT rowid FROM busca WHERE busca MATCH ?)"
    partes, args = [], []
    if juntas := consulta.juntas():
        partes.append(f"CASE WHEN {dentro} THEN 0 WHEN {dentro} THEN 1 ELSE 2 END")
        args += juntas
    if m := consulta.matricula():
        partes.append(f"CASE WHEN {dentro} THEN 0 ELSE 1 END")
        args.append(m)
    return " + ".join(partes) or "NULL", args


def _resultado(con, r, consulta) -> Resultado:
    trecho, local = [], ""
    c = con.execute("SELECT texto, mapa FROM conteudo WHERE id = ?", (r["id"],)).fetchone()
    if c:
        trecho, pos = montar(abrir_texto(c["texto"]), consulta)
        if pos is not None:
            local = localizar(c["mapa"], pos)
    return Resultado(
        r["id"], r["caminho"], r["nome"], r["pasta"], r["tipo"], r["modificado"], r["criado"],
        bool(r["criado_aprox"]), r["estado"], r["motivo"], trecho, local,
    )
