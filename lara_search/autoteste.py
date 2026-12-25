"""Confere o programa já empacotado, sem abrir janela.

LaraSearch --autoteste PASTA_DE_ARQUIVOS RESULTADO.json TERMO...
Grava só contagens, nunca conteúdo. Usa a pasta de dados em LARA_SEARCH_DADOS.
"""

import json
import sqlite3
import time


def executar(args: list[str]) -> int:
    from . import VERSAO
    from .nucleo import indice
    from .nucleo.indexador import Indexador
    from .plataforma import pasta_dados

    docs, saida, *termos = args
    dados = pasta_dados()
    banco = dados / "indice.db"
    con = indice.abrir(banco)
    antes = indice.resumo(con)["total"]
    indice.gravar_config(con, "tempos", {})  # para contar só o que for lido agora
    con.close()
    ix = Indexador(dados, docs)
    try:
        fim = time.time() + 180
        while time.time() < fim:
            a = ix.conferir()
            if a["fase"] == "pronto" and a["pasta"] == docs:
                break
            time.sleep(0.2)
        con = indice.abrir(banco, leitura=True)
        r = {
            "versao": VERSAO, "sqlite": sqlite3.sqlite_version, "fase": ix.andamento["fase"], "total_antes": antes,
            **indice.resumo(con), "buscas": [indice.buscar(con, t)[0] for t in termos],
            "vencimentos": len(indice.vencimentos(con)), "lidos": (indice.ler_config(con, "tempos") or {}).get("lidos", 0),
        }
        con.close()
    finally:
        ix.encerrar()
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(r, f)
    return 0 if r["fase"] == "pronto" else 1
