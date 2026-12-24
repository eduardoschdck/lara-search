import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from lara_search.nucleo import indice
from lara_search.nucleo.documento import Documento
from lara_search.tela import textos
from lara_search.tela.cartao import Cartao
from lara_search.tela.janela import POR_VEZ, Janela


class _IndexadorFalso:
    andamento = {"fase": "pronto", "pasta": None, "onde": "", "discos": [{"id": "1", "raiz": "/", "nome": "Dados (D:)"}], "total": 40, "pendentes": 0, "erros": 0, "escaneados": 0}

    def conferir(self):
        return self.andamento

    def atualizar(self):
        pass

    def encerrar(self):
        pass


@pytest.fixture
def janela(tmp_path):
    app = QApplication.instance() or QApplication([])
    con = indice.abrir(tmp_path / "i.db")
    for i in range(40):
        con.execute("INSERT INTO arquivos (id, caminho, nome, pasta, tipo, tamanho, modificado, criado, criado_sistema) "
                    "VALUES (?, ?, ?, '/x', ?, 1, ?, 0, 0)", (i + 1, f"/x/{i}", f"{i}.pdf", "pdf" if i else "word", i))
        d = Documento()
        d.juntar("Fulano <b>Fictício</b>")
        indice.gravar_leitura(con, i + 1, f"{i}.pdf", d.preparar())
    con.commit()
    con.close()
    j = Janela(tmp_path / "i.db", _IndexadorFalso())
    j.show()

    def esperar(condicao):
        fim = time.time() + 10
        while time.time() < fim and not condicao():
            app.processEvents()
            time.sleep(0.01)
        assert condicao()

    j.esperar = esperar
    j.cartoes = lambda: len(j.rolagem.widget().findChildren(Cartao))
    yield j
    j.close()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_busca_mostrar_mais_e_filtro(janela):
    janela.campo.setText("fulano")
    janela.procurar()
    janela.esperar(lambda: janela.cartoes() == POR_VEZ)
    assert janela.total.text() == "40 arquivos encontrados"
    janela.esperar(janela.mais.isVisible)
    janela.mais.click()
    janela.esperar(lambda: janela.cartoes() == 40 and not janela.mais.isVisible())
    janela.tipo.setCurrentIndex(1)
    janela.esperar(lambda: janela.total.text() == "1 arquivo encontrado")
    janela.limpar.click()
    janela.esperar(lambda: janela.total.text() == "40 arquivos encontrados")


def test_so_vale_a_ultima_busca(janela):
    for q in ("fulano", "ninguem", "fulano", "inexistente"):
        janela.campo.setText(q)
        janela.procurar()
    janela.esperar(lambda: janela.total.text() == "Nenhum arquivo encontrado")
    assert not hasattr(janela, "lista") or janela.cartoes() == 0


DISCOS = [
    {"id": "1", "raiz": "C:\\", "nome": "Disco local (C:)"}, {"id": "2", "raiz": "D:\\", "nome": "Dados (D:)"},
    {"id": "3", "raiz": "C:\\Fotos\\", "nome": "Fotos"},
]


@pytest.mark.parametrize("pasta, esperado", [
    ("D:\\Contratos\\2024", "Dados (D:) › Contratos › 2024"),
    ("D:\\", "Dados (D:)"),
    ("C:\\Fotos\\Praia", "Fotos › Praia"),
    ("C:\\Users\\jose\\Documents\\Casa", "Disco local (C:) › Usuários › jose › Documentos › Casa"),
    ("C:\\Users\\jose\\OneDrive\\Desktop", "Disco local (C:) › Usuários › jose › OneDrive › Área de Trabalho"),
    ("E:\\Outro", "E: › Outro"),
])
def test_onde_esta(pasta, esperado):
    assert textos.lugar(pasta, DISCOS) == esperado


def test_mostra_onde_esta_lendo(janela):
    from PySide6.QtWidgets import QLabel

    a = {**_IndexadorFalso.andamento, "fase": "lendo", "pendentes": 10, "onde": "/Contratos/Casa"}
    janela._indexador.andamento = {**a, "fase": "procurando"}
    janela._andamento()
    assert janela.progresso.isVisible() and janela.barra_progresso.maximum() == 0  # ainda sem total
    janela._indexador.andamento = a
    janela._andamento()
    assert janela.fase.text() == "Ainda lendo os arquivos: 30 de 40 (75%)" and janela.barra_progresso.value() == 75
    assert janela.lendo.toolTip() == "Agora em: Dados (D:) › Contratos › Casa"
    assert not janela.concluido.isVisible()
    janela.campo.setText("fulano")
    janela.procurar()
    janela.esperar(lambda: janela.cartoes() == POR_VEZ)
    assert janela.total.text() == "40 arquivos encontrados até agora"
    assert "Onde está: Dados (D:) › x" in [r.text() for r in janela.lista.findChildren(QLabel)]
    janela._indexador.andamento = {**a, "fase": "pronto", "pendentes": 0}
    janela._andamento()
    assert not janela.progresso.isVisible() and janela.concluido.isVisible() and janela.de_novo.isVisible()
    assert janela.texto_concluido.text() == "Pronto! A leitura terminou. 40 arquivos na busca."
    assert janela.onde.toolTip() == "Procura em: Dados (D:)"
    janela.de_novo.click()
    janela.esperar(lambda: janela.total.text() == "40 arquivos encontrados")
    janela._andamento()
    assert not janela.concluido.isVisible()  # avisa uma vez só


def test_sem_nada_novo_nao_avisa(janela):
    janela._andamento()
    assert not janela.progresso.isVisible() and not janela.concluido.isVisible()
    janela.atualizar.click()
    janela._andamento()
    assert janela.concluido.isVisible()


def test_nome_do_arquivo_e_ordem(janela):
    janela.nome.setText("7")
    janela.procurar()  # só o nome, com o outro campo em branco
    janela.esperar(lambda: janela.total.text() == "1 arquivo encontrado")
    janela.nome.setText("")
    janela.campo.setText("fulano")
    janela.ordem.setCurrentIndex(janela.ordem.findData("nome_za"))
    janela.procurar()
    janela.esperar(lambda: janela.total.text() == "40 arquivos encontrados" and janela.cartoes() == POR_VEZ)
    janela.campo.setText("")
    janela.procurar()
    assert janela._ultima is None
