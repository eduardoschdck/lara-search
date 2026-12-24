import pytest

from lara_search.nucleo import indice
from lara_search.nucleo.indexador import processar, varrer
from lara_search.nucleo.leitor import Leitor

from .gerar_ficticios import gerar


def indexar(con, raiz):
    assert varrer(con, [str(raiz)])
    leitores = [Leitor()]
    try:
        processar(con, leitores)
    finally:
        for l in leitores:
            l.encerrar()


@pytest.fixture(scope="session")
def base(tmp_path_factory):
    """Índice com todos os arquivos fictícios. Só para consulta."""
    pasta = tmp_path_factory.mktemp("lara")
    gerar(pasta / "docs")
    con = indice.abrir(pasta / "indice.db")
    indexar(con, pasta / "docs")
    yield con
    con.close()
