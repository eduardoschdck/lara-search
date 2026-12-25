import re

import pytest

from lara_search import VERSAO
from lara_search.nucleo import diagnostico, indice, registro

from .conftest import indexar
from .gerar_ficticios import gerar


@pytest.fixture(scope="module")
def texto_e_nomes(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("Pasta Secreta")
    gerar(pasta / "docs")
    con = indice.abrir(pasta / "indice.db")
    indexar(con, pasta / "docs")
    indice.gravar_config(con, "discos", [{"id": "X", "raiz": str(pasta), "nome": "Disco do Fulano"}])
    indice.gravar_config(con, "externos", [{"id": "AB12-77", "nome": "Pen do Fulano", "incluir": True}, {"id": "9", "nome": "x", "incluir": False}])
    indice.gravar_config(con, "lugar", str(pasta / "docs"))
    indice.gravar_config(con, "tempos", {"conferencia": 1.234, "leitura": 75.0, "lidos": 27})
    registro.configurar(pasta)
    try:
        raise ValueError("João Silva 123.456.789-09")
    except ValueError as e:
        registro.excecao("busca", e)
        registro.excecao("busca", e)
    registro.anotar("nao_lido", "arquivo=3 motivo=senha")
    registro._arquivo = None
    with open(pasta / "registro.txt", "a", encoding="utf-8") as f:  # uma linha que não deveria existir
        f.write("2026-01-01 10:00:00 erro:busca João Silva C:\\Users\\jose\\Contrato.docx\nlixo Fulano\n")
    texto = diagnostico.montar(con, pasta)
    nomes = [r[0] for r in con.execute("SELECT nome FROM arquivos UNION SELECT pasta FROM arquivos UNION SELECT caminho FROM arquivos")]
    con.close()
    return texto, nomes, pasta


def test_tem_o_que_ajuda(texto_e_nomes):
    t = texto_e_nomes[0]
    for parte in (f"Versão: {VERSAO}", "Sistema:", "Arquivos na busca: 27", "Protegido por senha: 2", "Tamanho do índice:",
                  "Última conferência dos discos: 1,2 s", "Última leitura: 1 min 15 s (27 arquivos)", "Procura em: só uma pasta", "Discos internos: 1", "externos na busca: 1"):
        assert parte in t, parte
    assert re.search(r"2 vezes: erro:busca ValueError test_diagnostico\.py:\d+", t)


def test_nao_tem_nada_pessoal(texto_e_nomes):
    t, nomes, pasta = texto_e_nomes
    for n in [*nomes, "João", "Silva", "123.456", "Fulano", "AB12", "jose", "Contrato", "Secreta", "docs", str(pasta), "arquivo=", ":\\", "/"]:
        assert n not in t, n


def test_indice_vazio(tmp_path):
    con = indice.abrir(tmp_path / "indice.db")
    assert "Arquivos na busca: 0" in diagnostico.montar(con, tmp_path)
    con.close()
