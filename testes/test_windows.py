"""Só roda no Windows (no GitHub Actions)."""

import ctypes
import subprocess
import sys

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
