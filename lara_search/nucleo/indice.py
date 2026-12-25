"""Banco do índice (SQLite) e busca."""

import json
import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .consulta import Consulta, interpretar
from .documento import VERSAO_LEITOR, Mapa, abrir_texto
from .normalizar import dobrar, limpar, separar
from .trecho import achar, montar

VERSAO_BANCO = 2
TEMPORARIOS = ("em_uso", "sumiu", "nuvem")  # motivos que podem se resolver sozinhos
TIPOS = {
    ".docx": "word", ".docm": "word", ".doc": "word",
    ".xlsx": "excel", ".xlsm": "excel", ".xlsb": "excel", ".xls": "excel",
    ".pdf": "pdf",
    ".kml": "mapa", ".kmz": "mapa",
    ".pptx": "slides", ".pptm": "slides", ".ppsx": "slides", ".ppt": "slides", ".pps": "slides", ".odp": "slides",
    ".odt": "word", ".ods": "excel",
    ".txt": "texto",
    ".jpg": "foto", ".jpeg": "foto", ".png": "foto",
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
    estado TEXT NOT NULL DEFAULT 'novo',   -- novo, ok, erro, ocr, foto (fora da busca)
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


# O que cada versão do banco acrescentou à anterior.
_MUDANCAS = {
    2: """
CREATE TABLE ocr (id INTEGER, pagina INTEGER, texto TEXT, PRIMARY KEY (id, pagina));  -- sem texto: falta ler
CREATE INDEX ocr_falta ON ocr (id, pagina) WHERE texto IS NULL;
CREATE TABLE vencimentos (id INTEGER, data TEXT, calculada INTEGER, trecho TEXT);
CREATE INDEX venc_id ON vencimentos (id);
CREATE INDEX venc_data ON vencimentos (data);
""",
}


def _ordem_nome(nome: str) -> str:
    """Ordem alfabética como a do Windows: sem acentos e com "2" antes de "10"."""
    return re.sub(r"\d+", lambda m: m[0].zfill(12), dobrar(nome))


def abrir(caminho: Path, leitura=False) -> sqlite3.Connection:
    con = sqlite3.connect(caminho, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.create_function("ordem_nome", 1, _ordem_nome, deterministic=True)
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    con.execute("PRAGMA cache_size = -65536")
    versao = con.execute("PRAGMA user_version").fetchone()[0]
    if versao < VERSAO_BANCO and not leitura:
        passos = ([_ESQUEMA] if versao == 0 else []) + [_MUDANCAS[v] for v in range(max(versao, 1) + 1, VERSAO_BANCO + 1)]
        con.executescript(f"BEGIN IMMEDIATE; {' '.join(passos)} PRAGMA user_version = {VERSAO_BANCO}; COMMIT;")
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


def gravar_nome(con, id_, nome):
    """Deixa o arquivo novo ser achado pelo nome antes mesmo de ser lido."""
    con.execute("INSERT INTO busca (rowid, nome, texto, extras) VALUES (?, ?, '', '')", (id_, _termos_nome(nome)))


def gravar_leitura(con, id_, nome, dados: dict):
    """Grava o conteúdo lido, trocando o anterior. Quem chama faz o commit."""
    con.execute("DELETE FROM busca WHERE rowid = ?", (id_,))
    con.execute(
        "INSERT INTO busca (rowid, nome, texto, extras) VALUES (?, ?, ?, ?)",
        (id_, _termos_nome(nome), dados["termos"], dados["extras"]),
    )
    con.execute("INSERT OR REPLACE INTO conteudo VALUES (?, ?, ?)", (id_, dados["texto"], dados["mapa"]))
    sem_texto = dados["paginas_sem_texto"]
    con.executemany("INSERT OR IGNORE INTO ocr (id, pagina) VALUES (?, ?)", [(id_, p) for p in sem_texto])
    falta = con.execute("SELECT 1 FROM ocr WHERE id = ? AND texto IS NULL LIMIT 1", (id_,)).fetchone()
    estado, motivo = "ok", "parcial" if dados["parcial"] else None
    if sem_texto and dados["vazio"]:
        estado, motivo = ("ocr", None) if falta else ("erro", "ilegivel")
    con.execute("DELETE FROM vencimentos WHERE id = ?", (id_,))
    con.executemany("INSERT INTO vencimentos VALUES (?, ?, ?, ?)", [(id_, *v) for v in dados["vencimentos"]])
    con.execute(
        """UPDATE arquivos SET pendente = 0, estado = ?, motivo = ?, paginas_ocr = ?, versao_leitor = ?,
           criado = coalesce(?, criado_sistema), criado_aprox = ? WHERE id = ?""",
        (
            estado,
            motivo,
            json.dumps(sem_texto) if sem_texto else None,
            VERSAO_LEITOR,
            dados["criado"],
            dados["criado"] is None,
            id_,
        ),
    )


def gravar_erro(con, id_, nome, motivo: str):
    """O arquivo não lido continua podendo ser achado pelo nome.

    Se o motivo é temporário, o que já tinha sido lido fica como está, à espera de nova tentativa.
    """
    if motivo in TEMPORARIOS and con.execute("SELECT 1 FROM conteudo WHERE id = ?", (id_,)).fetchone():
        con.execute("UPDATE arquivos SET pendente = 0, motivo = ? WHERE id = ?", (motivo, id_))
        return
    con.execute("DELETE FROM busca WHERE rowid = ?", (id_,))
    for tabela in ("conteudo", "ocr", "vencimentos"):
        con.execute(f"DELETE FROM {tabela} WHERE id = ?", (id_,))
    gravar_nome(con, id_, nome)
    con.execute(
        """UPDATE arquivos SET pendente = 0, estado = 'erro', motivo = ?, paginas_ocr = NULL, versao_leitor = ?,
           criado = criado_sistema, criado_aprox = 1 WHERE id = ?""",
        (motivo, VERSAO_LEITOR, id_),
    )


def apagar(con, ids):
    ids = [(i,) for i in ids]
    con.executemany("DELETE FROM busca WHERE rowid = ?", ids)
    for tabela in ("conteudo", "ocr", "vencimentos", "arquivos"):
        con.executemany(f"DELETE FROM {tabela} WHERE id = ?", ids)


def dentro_de(pastas, coluna="caminho") -> tuple[str, list[str]]:
    """Condição para os arquivos destas pastas. Usa o índice da coluna, por isso não é LIKE."""
    bases = [os.path.join(p, "") for p in pastas]
    return " OR ".join([f"({coluna} >= ? AND {coluna} < ?)"] * len(bases)) or "0", [x for b in bases for x in (b, b[:-1] + chr(ord(b[-1]) + 1))]


def esquecer(con, pasta: str):
    """Tira do índice tudo desta pasta, sem deixar o texto nas sobras do banco."""
    cond, args = dentro_de([pasta])
    ids = [r[0] for r in con.execute(f"SELECT id FROM arquivos WHERE {cond}", args)]
    if not ids:
        return
    con.commit()
    con.execute("PRAGMA secure_delete = ON")
    apagar(con, ids)
    con.execute("INSERT INTO busca (busca) VALUES ('optimize')")
    con.commit()
    con.execute("PRAGMA secure_delete = OFF")
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()


def paginas_lidas(con, id_) -> dict[int, str]:
    return dict(map(tuple, con.execute("SELECT pagina, texto FROM ocr WHERE id = ? AND texto <> ''", (id_,))))


def foto_na_fila(con, id_, mudou=True):
    """Só entra na busca depois de lida, e se for de um documento. Até lá, ninguém a vê."""
    lida = None if mudou else con.execute("SELECT texto FROM ocr WHERE id = ? AND texto IS NOT NULL", (id_,)).fetchone()
    if lida is None:
        con.execute("INSERT OR REPLACE INTO ocr VALUES (?, 1, NULL)", (id_,))
    con.execute(
        """UPDATE arquivos SET pendente = ?, versao_leitor = ?, motivo = NULL,
           estado = CASE WHEN estado = 'ok' THEN 'ok' ELSE 'foto' END WHERE id = ?""",
        (bool(lida and lida[0]), VERSAO_LEITOR, id_),
    )


def adiar_foto(con, id_, motivo: str):
    """Não deu para ler agora (em uso, na nuvem). Sai da fila, sem aparecer como arquivo não lido."""
    con.execute("DELETE FROM ocr WHERE id = ? AND texto IS NULL", (id_,))
    con.execute("UPDATE arquivos SET pendente = 0, motivo = ? WHERE id = ?", (motivo, id_))


def gravar_foto(con, id_, texto: str):
    con.execute("UPDATE ocr SET texto = ? WHERE id = ?", (texto, id_))
    if texto:
        con.execute("UPDATE arquivos SET pendente = 1 WHERE id = ?", (id_,))
        return
    con.execute("DELETE FROM busca WHERE rowid = ?", (id_,))
    for tabela in ("conteudo", "vencimentos"):
        con.execute(f"DELETE FROM {tabela} WHERE id = ?", (id_,))
    con.execute("UPDATE arquivos SET pendente = 0, estado = 'foto', motivo = NULL WHERE id = ?", (id_,))


def gravar_pagina(con, id_, pagina: int, texto: str):
    """Quando a última página fica pronta, o arquivo volta para a fila e junta tudo."""
    con.execute("UPDATE ocr SET texto = ? WHERE id = ? AND pagina = ?", (texto, id_, pagina))
    if not con.execute("SELECT 1 FROM ocr WHERE id = ? AND texto IS NULL LIMIT 1", (id_,)).fetchone():
        con.execute("UPDATE arquivos SET pendente = 1 WHERE id = ?", (id_,))


def resumo(con, fora=()) -> dict:
    """"fora" são os pen drives desligados: o que falta ler deles não conta como trabalho por fazer."""
    dentro, args = dentro_de(fora)
    ocr = con.execute(
        f"""SELECT count(*) FROM ocr WHERE texto IS NULL
            {f'AND id NOT IN (SELECT id FROM arquivos WHERE {dentro})' if fora else ''}""", args).fetchone()[0]
    r = con.execute(
        f"""SELECT coalesce(sum(estado <> 'foto' OR pendente), 0) total, coalesce(sum(pendente AND NOT ({dentro})), 0) pendentes,
           coalesce(sum(estado = 'erro' AND NOT pendente), 0) erros,
           coalesce(sum(estado = 'ocr' AND NOT pendente), 0) escaneados FROM arquivos""", args
    ).fetchone()
    paginas = con.execute("SELECT count(*) FROM ocr").fetchone()[0] if ocr else 0
    return dict(r) | {"paginas": paginas, "paginas_faltam": ocr}


@dataclass
class Filtro:
    campo_data: str = "modificado"  # ou "criado"
    de: float | None = None
    ate: float | None = None  # não incluído
    tipo: str | None = None
    ordem: str = "relevancia"  # relevancia, recentes, antigos, nome_az, nome_za
    nome: str = ""  # palavras que precisam estar no nome do arquivo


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
    escaneado: bool = False  # o trecho veio do OCR
    lugar: tuple | None = None  # nos mapas: (número do item, nome, latitude, longitude)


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
    consulta, no_nome = interpretar(digitado), interpretar(filtro.nome)
    if consulta.vazia and no_nome.vazia:
        return 0, iter(())
    pergunta = " AND ".join(
        ([f"({consulta.todas()})"] if not consulta.vazia else [])
        + ([f"(nome : ({no_nome.todas()}))"] if not no_nome.vazia else [])
    )
    campo, cond, args = _condicoes(filtro)
    base = f"FROM busca JOIN arquivos a ON a.id = busca.rowid WHERE busca MATCH ?{cond}"
    total = con.execute(f"SELECT count(*) {base}", [pergunta, *args]).fetchone()[0]
    if not total:
        return 0, iter(())
    if filtro.ordem == "relevancia":
        nivel, args_nivel = _nivel(consulta)
        ordem = f"{nivel}, bm25(busca, 4.0, 1.0, 1.0), a.modificado DESC, a.id"
    elif filtro.ordem in ("nome_az", "nome_za"):
        sentido = "ASC" if filtro.ordem == "nome_az" else "DESC"
        ordem, args_nivel = f"ordem_nome(a.nome) {sentido}, a.modificado DESC, a.id", []
    else:
        ordem, args_nivel = f"{campo} {'DESC' if filtro.ordem == 'recentes' else 'ASC'}, a.id", []
    linhas = con.execute(
        f"SELECT a.* {base} ORDER BY {ordem} LIMIT ? OFFSET ?",
        [pergunta, *args, *args_nivel, limite, pular],
    ).fetchall()
    return total, (resultado(con, r, consulta) for r in linhas)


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


def resultado(con, r, consulta) -> Resultado:
    trecho, local, escaneado, lugar = [], "", False, None
    c = None
    if not consulta.vazia:
        c = con.execute("SELECT texto, mapa FROM conteudo WHERE id = ?", (r["id"],)).fetchone()
    if c:
        texto = abrir_texto(c["texto"])
        trecho, pos = montar(texto, consulta)
        if pos is not None:
            mapa = Mapa(c["mapa"])
            local = mapa.descrever(pos)
            if mapa.unidade == "pagina" and r["paginas_ocr"]:
                escaneado = mapa.onde(pos)[0] in json.loads(r["paginas_ocr"])
            elif mapa.unidade == "item":
                n = mapa.onde(pos)[0]
                a, b = mapa.bloco(pos, len(texto))
                # Se o item tem tudo que foi pedido, o trecho não mostra os vizinhos.
                if len({p for _, _, p in achar(dobrar(texto[a:b]), consulta)}) == len(consulta.partes):
                    trecho = montar(texto[a:b], consulta)[0]
                nome, _, lat, lon = mapa.abas[n]
                lugar = (n, nome, lat, lon) if lat is not None else None
    return Resultado(
        r["id"], r["caminho"], r["nome"], r["pasta"], r["tipo"], r["modificado"], r["criado"],
        bool(r["criado_aprox"]), r["estado"], r["motivo"], trecho, local, escaneado, lugar,
    )


@dataclass
class Vencimento:
    data: str  # AAAA-MM-DD
    calculada: bool
    trecho: str
    arquivo: int
    caminho: str
    nome: str
    pasta: str


def vencimentos(con, de: str | None = None, ate: str | None = None, ids: list[int] | None = None, limite=2000) -> list[Vencimento]:
    """Datas de vencimento, das mais antigas para as mais distantes. "ate" está incluída."""
    cond, args = "1", []
    if de:
        cond += " AND v.data >= ?"
        args.append(de)
    if ate:
        cond += " AND v.data <= ?"
        args.append(ate)
    if ids is not None:
        cond += f" AND v.id IN ({','.join('?' * len(ids))})"
        args += ids
    return [
        Vencimento(r["data"], bool(r["calculada"]), r["trecho"], r["id"], r["caminho"], r["nome"], r["pasta"])
        for r in con.execute(
            f"""SELECT v.data, v.calculada, v.trecho, a.id, a.caminho, a.nome, a.pasta FROM vencimentos v
                JOIN arquivos a ON a.id = v.id WHERE {cond} ORDER BY v.data, a.nome LIMIT ?""", [*args, limite])
    ]


def quantos_vencem(con, de: str, ate: str) -> int:
    return con.execute("SELECT count(*) FROM vencimentos WHERE data BETWEEN ? AND ?", (de, ate)).fetchone()[0]
