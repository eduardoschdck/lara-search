"""Usado só no desenvolvimento."""

import os
import subprocess
from pathlib import Path


def pasta_dados() -> Path:
    p = Path(os.environ.get("LARA_SEARCH_DADOS") or Path.home() / "Library/Application Support/Lara Search")
    p.mkdir(parents=True, exist_ok=True)
    p.chmod(0o700)
    return p


def baixa_prioridade():
    os.nice(15)


def abrir_arquivo(caminho: str) -> bool:
    return subprocess.run(["open", caminho], capture_output=True).returncode == 0


def mostrar_na_pasta(caminho: str) -> bool:
    return subprocess.run(["open", "-R", caminho], capture_output=True).returncode == 0


def preparar_programa():
    pass
