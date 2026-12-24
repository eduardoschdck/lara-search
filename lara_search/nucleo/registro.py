"""Registro de erros sem dados pessoais: só códigos, nunca mensagens, nomes ou conteúdo."""

import datetime as dt
import sys
import traceback
from pathlib import Path

_arquivo: Path | None = None


def configurar(pasta: Path):
    global _arquivo
    _arquivo = pasta / "registro.txt"
    sys.excepthook = lambda tipo, erro, tb: excecao("geral", erro)


def anotar(codigo: str, detalhe: str = ""):
    if _arquivo is None:
        return
    try:
        if _arquivo.exists() and _arquivo.stat().st_size > 2_000_000:
            _arquivo.replace(_arquivo.with_suffix(".antigo.txt"))
        with open(_arquivo, "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {codigo} {detalhe}\n")
    except OSError:
        pass


def excecao(onde: str, erro: BaseException):
    """Tipo do erro e lugar no código. O texto do erro é omitido: pode citar conteúdo."""
    passos = traceback.extract_tb(erro.__traceback__)[-4:]
    lugar = " < ".join(f"{Path(p.filename).name}:{p.lineno}" for p in reversed(passos))
    anotar(f"erro:{onde}", f"{type(erro).__name__} {lugar}")
