import os

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from lara_search.nucleo import externos, indice
from lara_search.nucleo.externos import como_discos
from lara_search.tela import externos as tela, textos
from lara_search.tela.cartao import Cartao

from .test_bandeja import windows  # noqa: F401
from .test_tela import _acoes, _botao, _IndexadorFalso, janela  # noqa: F401

AZUL = {"id": "AZUL", "nome": "KINGSTON", "incluir": None, "raiz": "/Volumes/KINGSTON", "arquivos": 0}


@pytest.fixture
def pen(janela, tmp_path):  # noqa: F811
    """Muda o que o indexador conta sobre os pen drives, e guarda as respostas."""
    respostas = []
    janela._indexador.externo = lambda *a: respostas.append(a)

    def mudar(*lista, **mais):
        lista = [dict(e) for e in lista]
        janela._indexador.andamento = {
            **_IndexadorFalso.andamento, "discos": _IndexadorFalso.andamento["discos"] + como_discos(lista), "externos": lista, **mais}
        janela._andamento()
        return next(iter(janela.findChildren(tela.PerguntaExterno)), None)

    mudar.respostas = respostas
    return mudar


def _limpar():
    QApplication.sendPostedEvents(None, 52)  # DeferredDelete


def test_pergunta_ao_conectar(pen):
    p = pen(AZUL)
    assert p.isVisible() and p.nome.text() == "KINGSTON"
    p.nome.setText("  Pen drive azul ")
    p.sim.click()
    _limpar()
    assert pen.respostas == [("AZUL", True, "Pen drive azul")]
    assert pen({**AZUL, "nome": "Pen drive azul", "incluir": True}) is None


def test_nao_e_fechar_sem_responder(pen):
    p = pen(AZUL)
    p.reject()  # fechou no X: não pergunta de novo enquanto ele estiver ligado
    _limpar()
    assert pen.respostas == [] and pen(AZUL) is None
    pen()
    p = pen(AZUL)  # conectou de novo
    p.nome.clear()
    p.nao.click()
    assert pen.respostas == [("AZUL", False, "KINGSTON")]


def test_escondido_so_avisa(windows, pen, janela, monkeypatch):  # noqa: F811
    avisos = []
    monkeypatch.setattr("lara_search.tela.bandeja.QSystemTrayIcon.showMessage", lambda self, *a: avisos.append(a))
    windows["respostas"] = ["Sim, abrir sozinho", "Entendi"]
    janela.esperar(lambda: windows["perguntas"])
    janela.close()
    assert pen(AZUL) is None and pen(AZUL) is None and len(avisos) == 1
    janela.mostrar_janela()
    assert pen(AZUL) is not None
    janela._de_verdade = True


def test_resultado_em_pen_drive_desconectado(pen, janela, tmp_path, monkeypatch):  # noqa: F811
    pasta = tmp_path / "E" / "Contratos"
    pasta.mkdir(parents=True)
    (pasta / "0.pdf").write_bytes(b"x")
    caminho = os.sep.join(("*AZUL", "Contratos", "0.pdf"))
    con = indice.abrir(janela._banco)
    con.execute("UPDATE arquivos SET caminho = ?, pasta = ? WHERE id = 1", (caminho, os.path.dirname(caminho)))
    con.commit()
    con.close()
    avisos = []
    monkeypatch.setattr(janela, "_avisar", avisos.append)
    sim = {**AZUL, "nome": "Pen drive azul", "incluir": True, "arquivos": 1}
    pen({**sim, "raiz": None})
    janela.campo.setText("fulano")
    janela.tipo.setCurrentIndex(1)
    janela.procurar()
    janela.esperar(lambda: janela.cartoes() == 1)
    c = janela.lista.findChildren(Cartao)[0]
    assert c._onde.text() == "Onde está: Pen drive azul › Contratos (não está conectado)" and "*" not in c._onde.toolTip()
    QApplication.clipboard().clear()
    for b in ("Abrir", "Copiar arquivo"):
        _botao(c, b).click()
    colado = QApplication.clipboard().mimeData()
    assert len(avisos) == 2 and all('"Pen drive azul"' in a and "Conecte" in a for a in avisos) and not (colado and colado.hasUrls())
    _botao(c, "Ver").click()
    v = janela._janela_ver
    janela.esperar(v.aviso.isVisible)
    assert "Conecte" in v.aviso.text() and "Fulano" in v.texto.toPlainText() and v._leitor is None
    v.close()
    pen({**sim, "raiz": str(tmp_path / "E")})  # conectou: o resultado na tela muda sozinho
    assert c._onde.text() == "Onde está: Pen drive azul › Contratos"
    _botao(c, "Copiar arquivo").click()
    assert QApplication.clipboard().mimeData().urls()[0].toLocalFile() == str(pasta / "0.pdf").replace("\\", "/")


def test_lista_e_tirar_da_busca(pen, janela, monkeypatch):  # noqa: F811
    sim = {**AZUL, "nome": "Pen drive azul", "incluir": True, "arquivos": 1200, "raiz": None}
    nao = {**AZUL, "id": "HD", "nome": "HD velho", "incluir": False}
    clicar = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: clicar.append(next(b for b in self.findChildren(QPushButton) if b.text() == escolha[0])))
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: clicar[-1])

    def usar(j):
        textos_ = [r.text() for r in j.findChildren(tela.QLabel)]
        assert "Não está conectado  ·  1.200 arquivos na busca" in textos_ and "Conectado  ·  Fora da busca" in textos_
        escolha[0] = "Cancelar"
        _botao(j, "Tirar da busca").click()
        assert pen.respostas == []
        escolha[0] = "Tirar da busca"
        _botao(j, "Tirar da busca").click()
        assert pen.respostas == [("AZUL", False, "Pen drive azul")]
        pen(nao)
        assert not any(b.text() == "Tirar da busca" for b in j._rolagem.widget().findChildren(QPushButton))
        feito.append(1)

    escolha, feito = ["Cancelar"], []
    monkeypatch.setattr(tela.JanelaExternos, "exec", usar)
    pen(sim, nao)
    _acoes(janela.onde_procurar)["Pen drives e HDs externos…"].trigger()
    assert feito


def test_textos_do_rodape_e_progresso():
    sim = {**AZUL, "nome": "Azul", "incluir": True}
    a = {**_IndexadorFalso.andamento, "externos": [sim], "discos": _IndexadorFalso.andamento["discos"] + como_discos([sim, {**AZUL, "id": "X"}])}
    assert textos.onde_procura(a) == "Procura em: Dados (D:) e Azul"
    assert textos.onde_procura({**a, "pasta": "/docs"}) == "Só nesta pasta: Dados (D:) › docs. Também em: Azul"
    assert textos.lendo_agora({**a, "onde": os.sep.join(("*AZUL", "Contratos"))}) == "Agora em: Azul › Contratos. Espere terminar para retirar."
    assert externos.real("*AZUL", {"AZUL": "/x"}) == os.path.join("/x", "")
