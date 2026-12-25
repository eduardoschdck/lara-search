"""O que a pessoa já respondeu. Fica na pasta do índice e não tem nada dos documentos."""

import json
from pathlib import Path


def ler(pasta: Path) -> dict:
    try:
        p = json.loads((pasta / "preferencias.json").read_text("utf-8"))
        return p if isinstance(p, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar(pasta: Path, **novas):
    try:
        (pasta / "preferencias.json").write_text(json.dumps(ler(pasta) | novas), "utf-8")
    except OSError:
        pass
