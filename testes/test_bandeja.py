import os
import subprocess
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from lara_search.tela import bandeja, preferencias
from lara_search.tela.janela import PEDIDO_MOSTRAR

from .test_tela import _acoes, janela  # noqa: F401


@pytest.fixture
def windows(monkeypatch):
    """Finge o programa instalado no Windows."""
    estado = {"ligado": False, "respostas": [], "perguntas": []}

    def definir(ligar):
        estado["ligado"] = ligar
        return True

    monkeypatch.setattr(bandeja, "pode_iniciar_junto", lambda: True)
    monkeypatch.setattr(bandeja, "inicia_junto", lambda: estado["ligado"])
    monkeypatch.setattr(bandeja, "definir_inicio", definir)
    monkeypatch.setattr(bandeja.QSystemTrayIcon, "isVisible", lambda self: not getattr(self, "escondido", False))
    monkeypatch.setattr(bandeja.QSystemTrayIcon, "hide", lambda self: setattr(self, "escondido", True))
    monkeypatch.setattr(bandeja.QSystemTrayIcon, "show", lambda self: setattr(self, "escondido", False))
    clicado = {}

    def exec_(caixa):
        estado["perguntas"].append(caixa.text() + caixa.informativeText())
        resposta = estado["respostas"].pop(0)
        clicado["b"] = next(b for b in caixa.findChildren(QPushButton) if b.text() == resposta)

    monkeypatch.setattr(QMessageBox, "exec", exec_)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: clicado["b"])
    yield estado
    QApplication.setQuitOnLastWindowClosed(True)


def test_pergunta_uma_vez_e_aceita(windows, janela):  # noqa: F811
    windows["respostas"] = ["Sim, abrir sozinho"]
    janela.esperar(lambda: windows["perguntas"])
    assert "Fechar de verdade" in windows["perguntas"][0] and windows["ligado"] and janela.bandeja.ativa
    janela.bandeja.perguntar()
    janela._ajustar_mais()
    assert len(windows["perguntas"]) == 1 and janela.inicio.isChecked() and janela.fechar_mesmo.isVisible()
    # O X explica na primeira vez e esconde.
    windows["respostas"] = ["Entendi"]
    janela.close()
    assert not janela.isVisible() and janela._relogio.isActive() and len(windows["perguntas"]) == 2
    # Clicar no ícone do programa de novo mostra a janela que já existe.
    pedido = janela._banco.parent / PEDIDO_MOSTRAR
    pedido.touch()
    janela.esperar(janela.isVisible)
    assert not pedido.exists()
    janela.close()
    assert not janela.isVisible() and len(windows["perguntas"]) == 2  # não explica de novo
    janela.fechar_de_verdade()
    assert not janela._relogio.isActive() and not janela.bandeja.ativa


def test_nao_quis(windows, janela):  # noqa: F811
    windows["respostas"] = ["Não"]
    janela.esperar(lambda: windows["perguntas"])
    assert not windows["ligado"] and not janela.bandeja.ativa
    assert preferencias.ler(janela._banco.parent) == {"perguntou_inicio": True}
    # Muda de ideia no botão Mais, e volta atrás.
    janela.inicio.trigger()
    assert windows["ligado"] and janela.bandeja.ativa
    janela.inicio.trigger()
    assert not windows["ligado"] and not janela.bandeja.ativa
    janela.close()
    assert not janela._relogio.isActive()  # sem o ícone, o X fecha de verdade


def test_primeiro_x_pode_fechar_de_verdade(windows, janela):  # noqa: F811
    windows["respostas"] = ["Sim, abrir sozinho", "Fechar de verdade"]
    janela.esperar(lambda: windows["perguntas"])
    janela.close()
    assert not janela._relogio.isActive()


def test_no_mac_a_opcao_nao_aparece(janela):  # noqa: F811
    assert not janela.inicio.isVisible() and not janela.fechar_mesmo.isVisible()


def test_preferencias_danificadas(tmp_path):
    (tmp_path / "preferencias.json").write_text("[1", "utf-8")
    assert preferencias.ler(tmp_path) == {}
    preferencias.gravar(tmp_path, a=True)
    preferencias.gravar(tmp_path, b=1)
    assert preferencias.ler(tmp_path) == {"a": True, "b": 1}


def test_segunda_abertura_chama_a_primeira(tmp_path):
    from PySide6.QtCore import QLockFile

    trava = QLockFile(str(tmp_path / "aberto.lock"))
    assert trava.tryLock(0)
    p = subprocess.Popen([sys.executable, "-m", "lara_search"], env={**os.environ, "LARA_SEARCH_DADOS": str(tmp_path)})
    pedido = tmp_path / PEDIDO_MOSTRAR
    fim = time.time() + 30
    while time.time() < fim and not pedido.exists():
        time.sleep(0.02)
    pedido.unlink()  # é o que a janela aberta faz
    assert p.wait(15) == 0
    # Iniciado junto com o Windows, com o programa já aberto: não faz nada.
    assert subprocess.run([sys.executable, "-m", "lara_search", "--escondido"], env={**os.environ, "LARA_SEARCH_DADOS": str(tmp_path)}, timeout=30).returncode == 0
    assert not pedido.exists()
