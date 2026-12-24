"""Tudo que é específico do Windows. Testado no GitHub Actions (Windows Server) e no computador de teste."""

import ctypes
import os
import subprocess
from pathlib import Path

_SEM_JANELA = 0x08000000
_mutex = None


def pasta_dados() -> Path:
    p = Path(os.environ.get("LARA_SEARCH_DADOS") or Path(os.environ["LOCALAPPDATA"]) / "Lara Search")
    p.mkdir(parents=True, exist_ok=True)
    marca = p / ".protegida"
    if not marca.exists() and _proteger(p):
        marca.touch()
    return p


def _proteger(pasta: Path) -> bool:
    """Deixa a pasta do índice só para o usuário atual (e para o próprio Windows)."""
    sistema = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    try:
        quem = subprocess.run(
            [sistema / "whoami.exe", "/user", "/fo", "csv", "/nh"],
            capture_output=True, creationflags=_SEM_JANELA, timeout=20,
        ).stdout
        sid = quem.decode("ascii", "ignore").strip().rsplit(",", 1)[-1].strip('"')
        if not sid.startswith("S-1-"):
            return False
        passos = (
            ["/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F", "/grant:r", "*S-1-5-18:(OI)(CI)F"],
            # Regras gravadas direto na pasta não saem com /inheritance:r:
            # Administradores, direitos do proprietário, Usuários, Todos e Usuários autenticados.
            ["/remove", "*S-1-5-32-544", "*S-1-3-4", "*S-1-5-32-545", "*S-1-1-0", "*S-1-5-11"],
        )
        return all(
            subprocess.run(
                [sistema / "icacls.exe", str(pasta), *passo],
                capture_output=True, creationflags=_SEM_JANELA, timeout=20,
            ).returncode == 0
            for passo in passos
        )
    except (OSError, subprocess.SubprocessError):
        return False


def baixa_prioridade():
    """Processador e disco em prioridade mínima.

    Não usa PROCESS_MODE_BACKGROUND_BEGIN porque ele também limita muito a memória do processo.
    """
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = ctypes.c_void_p
    eu = ctypes.c_void_p(k.GetCurrentProcess())
    if not k.SetPriorityClass(eu, ctypes.c_uint32(0x40)):  # IDLE_PRIORITY_CLASS
        raise ctypes.WinError(ctypes.get_last_error())
    disco = ctypes.c_uint32(1)  # prioridade baixa de leitura e gravação
    ctypes.WinDLL("ntdll").NtSetInformationProcess(eu, 33, ctypes.byref(disco), 4)


def preparar_programa():
    """Ícone próprio na barra de tarefas e aviso ao instalador de que o programa está aberto."""
    global _mutex
    ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p("LaraSearch"))
    k = ctypes.WinDLL("kernel32")
    k.CreateMutexW.restype = ctypes.c_void_p
    _mutex = k.CreateMutexW(None, False, ctypes.c_wchar_p("LaraSearchAberto"))


def abrir_arquivo(caminho: str) -> bool:
    try:
        os.startfile(caminho)
        return True
    except OSError:
        return False


def mostrar_na_pasta(caminho: str) -> bool:
    subprocess.Popen(f'explorer /select,"{os.path.normpath(caminho)}"')
    return True
