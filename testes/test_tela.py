import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from lara_search.nucleo import indice
from lara_search.nucleo.documento import Documento
from lara_search.tela.cartao import Cartao
from lara_search.tela.janela import POR_VEZ, Janela


class _IndexadorFalso:
    andamento = {"fase": "pronto", "pasta": "/x", "total": 40, "pendentes": 0, "erros": 0, "escaneados": 0}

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
