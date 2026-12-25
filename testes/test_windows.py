"""Só roda no Windows (no GitHub Actions)."""

import ctypes
import os
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")


def test_pasta_do_indice_so_para_o_usuario(tmp_path, monkeypatch):
    from lara_search.plataforma import pasta_dados

    monkeypatch.setenv("LARA_SEARCH_DADOS", str(tmp_path / "Lara Ção"))
    p = pasta_dados()
    assert (p / ".protegida").exists()
    (p / "teste.txt").write_text("x")
    for alvo in (p, p / "teste.txt"):  # o que é criado dentro herda a proteção
        regras = subprocess.run(["icacls", str(alvo)], capture_output=True, text=True, errors="replace").stdout
        linhas = [l.strip() for l in regras.replace(str(alvo), "").splitlines() if ":(" in l]
        assert len(linhas) == 2 and all("(F)" in l for l in linhas), linhas


def test_prioridade_minima():
    codigo = (
        "import ctypes; from lara_search.plataforma import baixa_prioridade; baixa_prioridade();"
        "k = ctypes.WinDLL('kernel32'); k.GetCurrentProcess.restype = ctypes.c_void_p;"
        "print(k.GetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess())))"
    )
    assert subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True).stdout.strip() == "64"


def test_arquivo_aberto_com_exclusividade(tmp_path):
    from lara_search.nucleo.documento import ErroLeitura
    from lara_search.nucleo.leitores import ler

    f = tmp_path / "a.docx"
    f.write_bytes(b"PK teste")
    k = ctypes.WinDLL("kernel32")
    k.CreateFileW.restype = ctypes.c_void_p
    alca = k.CreateFileW(ctypes.c_wchar_p(str(f)), 0x80000000, 0, None, 3, 0, None)
    try:
        with pytest.raises(ErroLeitura) as e:
            ler(str(f))
        assert e.value.motivo == "em_uso"
    finally:
        k.CloseHandle(ctypes.c_void_p(alca))


def test_disco_do_sistema_e_pastas_ignoradas():
    from lara_search.plataforma import discos, pastas_ignoradas

    lista = discos()
    assert lista[0]["raiz"].lower() == os.environ["SystemDrive"].lower() + "\\" and lista[0]["nome"].endswith("(C:)")
    caminhos, nomes = pastas_ignoradas([d["raiz"] for d in lista])
    assert {r"c:\windows", r"c:\program files", r"c:\programdata"} <= caminhos and "appdata" in nomes


@pytest.mark.skipif(not os.environ.get("GITHUB_ACTIONS"), reason="cria um disco: só no GitHub Actions")
def test_le_um_disco_com_duas_particoes(tmp_path):
    """Uma partição com letra e outra que aparece como pasta."""
    from lara_search.nucleo import indice
    from lara_search.nucleo.indexador import varrer
    from lara_search.plataforma import discos

    from .gerar_ficticios import word

    disco, pasta = tmp_path / "disco.vhd", tmp_path / "montada"
    pasta.mkdir()

    def diskpart(*passos):
        (tmp_path / "passos.diskpart").write_text("\n".join(passos))
        r = subprocess.run(["diskpart", "/s", str(tmp_path / "passos.diskpart")], capture_output=True, text=True, errors="replace")
        assert r.returncode == 0, r.stdout

    diskpart(
        f'create vdisk file="{disco}" maximum=120', "attach vdisk",
        "create partition primary size=50", "format fs=ntfs quick label=Trabalho", "assign letter=T",
        "create partition primary", "format fs=ntfs quick label=Antigos", f'assign mount="{pasta}"',
    )
    try:
        novos = {d["nome"]: d["raiz"] for d in discos() if d["nome"] in ("Trabalho (T:)", "Antigos")}
        assert set(novos) == {"Trabalho (T:)", "Antigos"}, discos()
        for r in novos.values():
            word(os.path.join(r, "a.docx"), ["Anacleto"])
        con = indice.abrir(tmp_path / "i.db")
        # A pasta montada também fica dentro de outra raiz: não pode repetir nem apagar.
        for _ in range(2):
            assert varrer(con, [str(tmp_path), *novos.values()])
            assert indice.resumo(con)["total"] == 2
        con.close()
    finally:
        diskpart(f'select vdisk file="{disco}"', "detach vdisk")


@pytest.mark.skipif(not os.environ.get("GITHUB_ACTIONS"), reason="cria um disco: só no GitHub Actions")
def test_disco_externo_que_troca_de_letra(tmp_path, monkeypatch):
    """Um disco virtual que se diz USB."""
    from lara_search.nucleo import indice
    from lara_search.nucleo.externos import Externos
    from lara_search.nucleo.indexador import varrer
    from lara_search.plataforma import discos, sinal_discos, windows

    from .gerar_ficticios import word

    disco = tmp_path / "externo.vhd"
    normal = windows._barramento
    monkeypatch.setattr(windows, "_barramento", lambda k, volume: 7 if normal(k, volume) == 15 else normal(k, volume))

    def diskpart(*passos):
        (tmp_path / "passos.diskpart").write_text("\n".join(passos))
        r = subprocess.run(["diskpart", "/s", str(tmp_path / "passos.diskpart")], capture_output=True, text=True, errors="replace")
        assert r.returncode == 0, r.stdout

    def esperar(ext, raiz):
        fim = time.time() + 20
        while time.time() < fim and raiz not in [d["raiz"] for d in ext.ligados.values()]:
            ext.atualizar()
            time.sleep(0.3)
        assert raiz in [d["raiz"] for d in ext.ligados.values()], ext.ligados

    vazio = sinal_discos()
    diskpart(f'create vdisk file="{disco}" maximum=120', "attach vdisk", "create partition primary", "format fs=exfat quick label=AZUL", "assign letter=T")
    con = indice.abrir(tmp_path / "i.db")
    try:
        ext = Externos(con)
        esperar(ext, "T:\\")
        assert sinal_discos() != vazio and "T:\\" not in [d["raiz"] for d in discos()]
        id_, d = next((i, d) for i, d in ext.ligados.items() if d["raiz"] == "T:\\")
        assert d["nome"] == "AZUL" and not d["fat"]
        os.mkdir("T:\\Contratos")
        word("T:\\Contratos\\a.docx", ["Anacleto"])
        ext.responder(id_, True, "Azul")
        assert varrer(con, ext.raizes(), ext=ext)
        antes = [tuple(r) for r in con.execute("SELECT id, caminho, modificado FROM arquivos")]
        assert antes[0][1] == f"*{id_}\\Contratos\\a.docx"
        con.execute("UPDATE arquivos SET pendente = 0, versao_leitor = 3")
        diskpart(f'select vdisk file="{disco}"', "detach vdisk")
        ext.atualizar()
        assert ext.fora() == [f"*{id_}"] and ext.real(antes[0][1]) is None
        diskpart(f'select vdisk file="{disco}"', "attach vdisk", "select partition 1", "remove all noerr", "assign letter=R")
        esperar(ext, "R:\\")
        assert ext.real(antes[0][1]) == "R:\\Contratos\\a.docx" and os.path.exists(ext.real(antes[0][1]))
        assert varrer(con, ext.raizes(), ext=ext)
        assert [tuple(r) for r in con.execute("SELECT id, caminho, modificado FROM arquivos")] == antes
        assert indice.resumo(con)["pendentes"] == 0
    finally:
        con.close()
        diskpart(f'select vdisk file="{disco}"', "detach vdisk noerr")


def test_arquivo_so_na_nuvem_nao_e_aberto(tmp_path):
    from lara_search.nucleo.leitor import Leitor

    from .gerar_ficticios import word

    f = tmp_path / "a.docx"
    word(f, ["Anacleto"])
    assert ctypes.WinDLL("kernel32").SetFileAttributesW(ctypes.c_wchar_p(str(f)), 0x1000)  # OFFLINE
    l = Leitor()
    try:
        l.pedir(1, ("ler", str(f), {}))
        while (r := l.receber()) is None:
            time.sleep(0.05)
    finally:
        l.encerrar()
    assert r == ("erro", "nuvem")


def test_ocr_em_pasta_com_acento(tmp_path):
    """O programa pode estar em C:\\Users\\José, e o Tesseract não aceita acento no caminho."""
    import shutil

    from lara_search.nucleo import ocr

    from .gerar_ficticios import escaneado

    pasta = tmp_path / "José Ção"
    shutil.copytree(ocr.PASTA_IDIOMA, pasta / "ocr")
    escaneado(pasta / "a.pdf", "Contrato de Anacleto")
    codigo = (
        "import sys; from pathlib import Path; from lara_search.nucleo import ocr;"
        "ocr.PASTA_IDIOMA = Path(sys.argv[1]); print('Anacleto' in ocr.ler_pagina(sys.argv[2], 1))"
    )
    r = subprocess.run([sys.executable, "-c", codigo, str(pasta / "ocr"), str(pasta / "a.pdf")], capture_output=True, text=True)
    assert r.stdout.strip() == "True", r.stderr[-500:]


def test_sem_programa_de_mapas_nao_pergunta(tmp_path):
    """No GitHub não há Google Earth: tem de responder que não abriu, sem a janela "Abrir com"."""
    from lara_search.plataforma import abrir_mapa

    (tmp_path / "a.kml").write_text("<kml/>")
    assert abrir_mapa(str(tmp_path / "a.kml")) is False


def test_iniciar_com_o_windows(monkeypatch):
    import winreg

    from lara_search.plataforma import windows

    base = r"Software\LaraSearchTeste"
    monkeypatch.setattr(windows, "_INICIO", base + r"\Run")
    monkeypatch.setattr(windows, "_INICIO_APROVADO", base + r"\Aprovado")
    try:
        assert not windows.inicia_junto() and windows.definir_inicio(False)  # desligar o que não existe não é erro
        assert windows.definir_inicio(True) and windows.inicia_junto()
        assert windows._ler_registro(base + r"\Run").endswith('.exe" --escondido')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\Aprovado") as k:  # desligado no Gerenciador de Tarefas
            winreg.SetValueEx(k, "LaraSearch", 0, winreg.REG_BINARY, b"\x03" + bytes(11))
        assert not windows.inicia_junto()
        assert windows.definir_inicio(True) and windows.inicia_junto()
        assert windows.definir_inicio(False) and not windows.inicia_junto()
    finally:
        for nome in (r"\Run", r"\Aprovado", ""):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, base + nome)
            except OSError:
                pass


def test_bateria():
    from lara_search.plataforma import na_bateria

    assert na_bateria() in (True, False)
