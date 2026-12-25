"""Tudo que é específico do Windows. Testado no GitHub Actions (Windows Server) e no computador de teste."""

import ctypes
import os
import struct
import subprocess
import sys
import winreg
from pathlib import Path

_SEM_JANELA = 0x08000000
_mutex = None
_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"
_INICIO_APROVADO = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
_NOME_INICIO = "LaraSearch"  # o desinstalador apaga este mesmo nome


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


def _barramento(k, volume: str) -> int | None:
    """Como o disco está ligado (7 = USB). None se não houver um disco de verdade por trás."""
    k.CreateFileW.restype = ctypes.c_void_p
    # Acesso 0: só pergunta sobre o disco, não lê nem grava. Dispensa administrador.
    alca = k.CreateFileW(ctypes.c_wchar_p(volume.rstrip("\\")), 0, 3, None, 3, 0, None)
    if alca in (None, ctypes.c_void_p(-1).value):
        return None
    try:
        saida, n = ctypes.create_string_buffer(1024), ctypes.c_uint32()
        pergunta = ctypes.create_string_buffer(12)

        def perguntar(codigo, entrada):
            return k.DeviceIoControl(
                ctypes.c_void_p(alca), ctypes.c_uint32(codigo), entrada, len(entrada) if entrada else 0,
                saida, len(saida), ctypes.byref(n), None,
            )

        if perguntar(0x2D1400, pergunta) and n.value >= 32:  # IOCTL_STORAGE_QUERY_PROPERTY
            return struct.unpack_from("<I", saida.raw, 28)[0]
        # Volumes que juntam vários discos não respondem à anterior, mas têm extensões em disco.
        # Discos inventados por programas (Google Drive, por exemplo) não têm.
        if perguntar(0x560000, None):  # IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS
            return 0
        return None
    finally:
        k.CloseHandle(ctypes.c_void_p(alca))


def _volumes(k):
    """Todas as partições: (identificação, lugares em que aparecem)."""
    k.FindFirstVolumeW.restype = ctypes.c_void_p
    nome = ctypes.create_unicode_buffer(260)
    busca = k.FindFirstVolumeW(nome, 260)
    if busca in (None, ctypes.c_void_p(-1).value):
        return
    try:
        while True:
            lugares, n = ctypes.create_unicode_buffer(4096), ctypes.c_uint32()
            if k.GetVolumePathNamesForVolumeNameW(nome, lugares, 4096, ctypes.byref(n)):
                yield nome.value, [l for l in lugares[: n.value].split("\0") if l]
            if not k.FindNextVolumeW(ctypes.c_void_p(busca), nome, 260):
                return
    finally:
        k.FindVolumeClose(ctypes.c_void_p(busca))


def discos() -> list[dict]:
    """Discos e partições internos que aparecem no Windows. USB, rede e discos virtuais ficam de fora."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    sistema = os.environ.get("SystemDrive", "C:") + "\\"
    achados = []
    for volume, lugares in _volumes(k):
        if not lugares:
            continue  # partição sem letra: recuperação, inicialização
        # Com letra e pasta ao mesmo tempo, vale a letra.
        raiz = min(lugares, key=len)
        eh_sistema = raiz.lower() == sistema.lower()
        if not eh_sistema:
            if k.GetDriveTypeW(ctypes.c_wchar_p(volume)) != 3:  # DRIVE_FIXED
                continue
            if _barramento(k, volume) in (None, 4, 7):  # 4 = FireWire, 7 = USB
                continue
        rotulo = ctypes.create_unicode_buffer(261)
        k.GetVolumeInformationW(ctypes.c_wchar_p(volume), rotulo, 261, None, None, None, None, 0)
        nome = rotulo.value or "Disco local"
        if len(raiz) == 3:
            nome += f" ({raiz[:2]})"
        achados.append({"id": volume, "raiz": raiz, "nome": nome})
    if not any(d["raiz"].lower() == sistema.lower() for d in achados):
        achados.append({"id": "sistema", "raiz": sistema, "nome": f"Disco local ({sistema[:2]})"})
    return sorted(achados, key=lambda d: (d["raiz"].lower() != sistema.lower(), d["raiz"].lower()))


def _ficha_do_volume(k, raiz: str) -> tuple[str, int, str] | None:
    """(nome, número de série, formato). None se estiver vazio ou bloqueado com senha."""
    nome, formato = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
    serie = ctypes.c_uint32()
    if not k.GetVolumeInformationW(ctypes.c_wchar_p(raiz), nome, 261, ctypes.byref(serie), None, None, formato, 261):
        return None
    return nome.value, serie.value, formato.value


def externos() -> list[dict]:
    """Pen drives, cartões e HDs externos ligados agora."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.SetErrorMode(1)  # sem a janela "não há disco na unidade"
    sistema = os.environ.get("SystemDrive", "C:").lower() + "\\"
    achados = []
    for volume, lugares in _volumes(k):
        if not lugares:
            continue
        raiz = min(lugares, key=len)
        if raiz.lower() in (sistema, "a:\\", "b:\\"):
            continue
        tipo, barramento = k.GetDriveTypeW(ctypes.c_wchar_p(volume)), _barramento(k, volume)
        # 2 = removível. HDs externos aparecem como fixos (3), mas ligados por FireWire (4) ou USB (7).
        if barramento is None or not (tipo == 2 or (tipo == 3 and barramento in (4, 7))):
            continue
        ficha = _ficha_do_volume(k, volume)
        if ficha is None:
            continue
        nome, serie, formato = ficha
        tamanho = ctypes.c_uint64()
        k.GetDiskFreeSpaceExW(ctypes.c_wchar_p(volume), None, ctypes.byref(tamanho), None)
        achados.append({
            # O número de série é do próprio pen drive e só muda se ele for formatado.
            "id": f"{serie:08X}-{tamanho.value >> 20}" if serie else volume.strip("\\?").replace("\\", ""),
            "raiz": raiz, "nome": nome or ("Pen drive" if tipo == 2 else "HD externo"), "fat": formato.upper() in ("FAT", "FAT32"),
        })
    return sorted(achados, key=lambda d: d["raiz"].lower())


def sinal_discos():
    """Muda quando um disco é ligado ou retirado. Barato, e não acorda HDs que estão em descanso."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.SetErrorMode(1)
    letras = k.GetLogicalDrives()
    sinal = [letras]
    for i in range(2, 26):  # leitores de cartão têm letra mesmo vazios: aí vale o cartão
        raiz = f"{chr(65 + i)}:\\"
        if letras >> i & 1 and k.GetDriveTypeW(ctypes.c_wchar_p(raiz)) == 2:
            sinal.append((raiz, _ficha_do_volume(k, raiz)))
    return tuple(sinal)


def meus_lugares() -> list[str]:
    """Pasta do "Meus lugares" do Google Earth."""
    p = Path.home() / "AppData" / "LocalLow" / "Google" / "GoogleEarth"
    return [str(p)] if p.is_dir() else []


def abrir_mapa(arquivo: str) -> bool:
    """Falso se não houver programa associado a KML. Sem isto, o Windows perguntaria qual programa usar."""
    programa, n = ctypes.create_unicode_buffer(1024), ctypes.c_uint32(1024)
    r = ctypes.WinDLL("shlwapi").AssocQueryStringW(
        0, 2, ctypes.c_wchar_p(os.path.splitext(arquivo)[1]), None, programa, ctypes.byref(n)  # 2 = ASSOCSTR_EXECUTABLE
    )
    if r != 0 or os.path.basename(programa.value).lower() in ("", "openwith.exe", "rundll32.exe"):
        return False
    return abrir_arquivo(arquivo)


def pastas_ignoradas(raizes: list[str]) -> tuple[set[str], set[str]]:
    """Caminhos completos e nomes de pasta que não são percorridos. Tudo em minúsculas."""
    variaveis = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "TEMP", "TMP")
    caminhos = {os.environ[v] for v in variaveis if os.environ.get(v)}
    sistema = os.environ.get("SystemDrive", "C:") + "\\"
    for n in ("Recovery", "PerfLogs", "MSOCache", "Config.Msi", "$WinREAgent", "$Windows.~BT", "$Windows.~WS"):
        caminhos.add(os.path.join(sistema, n))
    for raiz in raizes:
        caminhos |= {os.path.join(raiz, n) for n in ("Program Files", "Program Files (x86)", "Windows.old")}
        if os.path.isdir(os.path.join(raiz, "Windows", "System32")):
            caminhos.add(os.path.join(raiz, "Windows"))
    nomes = {"appdata", "$recycle.bin", "system volume information", "node_modules", "myplaces.backup.kml"}
    return {os.path.normcase(os.path.normpath(c)) for c in caminhos}, nomes


def so_na_nuvem(st: os.stat_result) -> bool:
    """OneDrive e parecidos: abrir o arquivo forçaria o download."""
    # OFFLINE, RECALL_ON_OPEN e RECALL_ON_DATA_ACCESS
    return bool(getattr(st, "st_file_attributes", 0) & (0x1000 | 0x40000 | 0x400000))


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


def permitir_frente():
    """Quem foi clicado agora deixa a janela que já existia vir para a frente."""
    ctypes.WinDLL("user32").AllowSetForegroundWindow(ctypes.c_uint32(0xFFFFFFFF))


def na_bateria() -> bool:
    estado = ctypes.create_string_buffer(12)
    # Primeiro byte: 0 = bateria, 1 = tomada, 255 = não se sabe.
    return bool(ctypes.WinDLL("kernel32").GetSystemPowerStatus(estado)) and estado.raw[0] == 0


def pode_iniciar_junto() -> bool:
    return bool(getattr(sys, "frozen", False))  # só o programa instalado


def _ler_registro(chave: str):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave) as k:
            return winreg.QueryValueEx(k, _NOME_INICIO)[0]
    except OSError:
        return None


def inicia_junto() -> bool:
    if not _ler_registro(_INICIO):
        return False
    aprovado = _ler_registro(_INICIO_APROVADO)
    # Ímpar: a pessoa desligou no Gerenciador de Tarefas ou nas Configurações.
    return not (isinstance(aprovado, bytes) and aprovado and aprovado[0] & 1)


def definir_inicio(ligar: bool) -> bool:
    try:
        if ligar:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _INICIO) as k:
                winreg.SetValueEx(k, _NOME_INICIO, 0, winreg.REG_SZ, f'"{sys.executable}" --escondido')
        for chave in (_INICIO_APROVADO,) if ligar else (_INICIO, _INICIO_APROVADO):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave, 0, winreg.KEY_SET_VALUE) as k:
                    winreg.DeleteValue(k, _NOME_INICIO)
            except FileNotFoundError:
                pass
        return True
    except OSError:
        return False
