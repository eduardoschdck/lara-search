"""Usado só no desenvolvimento."""

import os
import plistlib
import subprocess
from pathlib import Path


def pasta_dados() -> Path:
    p = Path(os.environ.get("LARA_SEARCH_DADOS") or Path.home() / "Library/Application Support/Lara Search")
    p.mkdir(parents=True, exist_ok=True)
    p.chmod(0o700)
    return p


def baixa_prioridade():
    os.nice(15)


def discos() -> list[dict]:
    """O disco do sistema e as outras partições internas. Externos e imagens .dmg ficam de fora."""
    achados = [{"id": "sistema", "raiz": "/", "nome": "Macintosh HD"}]
    for p in sorted(Path("/Volumes").iterdir()):
        if p.is_symlink() or not p.is_mount():
            continue
        r = subprocess.run(["diskutil", "info", "-plist", str(p)], capture_output=True)
        if r.returncode:
            continue
        d = plistlib.loads(r.stdout)
        if d.get("RemovableMediaOrExternalDevice") is False and d.get("BusProtocol") != "Disk Image":
            achados.append({"id": d.get("VolumeUUID") or str(p), "raiz": str(p), "nome": p.name})
    return achados


def externos() -> list[dict]:
    """Pen drives, cartões e HDs externos ligados agora."""
    achados = []
    for p in sorted(Path("/Volumes").iterdir()):
        if p.is_symlink() or not p.is_mount():
            continue
        r = subprocess.run(["diskutil", "info", "-plist", str(p)], capture_output=True)
        if r.returncode:
            continue
        d = plistlib.loads(r.stdout)
        if d.get("RemovableMediaOrExternalDevice") and d.get("BusProtocol") != "Disk Image":
            achados.append({
                "id": d.get("VolumeUUID") or f"{p.name}-{d.get('TotalSize', 0)}", "raiz": str(p), "nome": p.name,
                "fat": d.get("FilesystemType") == "msdos",
            })
    return achados


def sinal_discos():
    """Muda quando um disco é ligado ou retirado. Barato, para perguntar o tempo todo."""
    try:
        return tuple(sorted(os.listdir("/Volumes")))
    except OSError:
        return ()


def meus_lugares() -> list[str]:
    p = Path.home() / "Library/Application Support/Google Earth"
    return [str(p)] if p.is_dir() else []


def abrir_mapa(arquivo: str) -> bool:
    """Falso se não houver programa de mapas instalado."""
    return abrir_arquivo(arquivo)


def pastas_ignoradas(raizes: list[str]) -> tuple[set[str], set[str]]:
    """Caminhos completos e nomes de pasta que não são percorridos."""
    sistema = "System Library Applications private usr bin sbin opt cores dev Volumes Network".split()
    return {f"/{n}" for n in sistema} | {str(Path.home() / "Library")}, {"node_modules", "myplaces.backup.kml"}


def so_na_nuvem(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_flags", 0) & 0x40000000)  # SF_DATALESS


def abrir_arquivo(caminho: str) -> bool:
    return subprocess.run(["open", caminho], capture_output=True).returncode == 0


def mostrar_na_pasta(caminho: str) -> bool:
    return subprocess.run(["open", "-R", caminho], capture_output=True).returncode == 0


def preparar_programa():
    pass


def permitir_frente():
    pass


def na_bateria() -> bool:
    try:
        return "Battery Power" in subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False


def pode_iniciar_junto() -> bool:
    return False


def inicia_junto() -> bool:
    return False


def definir_inicio(ligar: bool) -> bool:
    return False
