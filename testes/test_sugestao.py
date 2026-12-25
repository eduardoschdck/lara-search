import pytest

from lara_search.nucleo import indice
from lara_search.nucleo.documento import Documento
from lara_search.nucleo.indice import Filtro
from lara_search.nucleo.sugestao import sugerir

TEXTOS = {
    "Contrato de Luiz Souza, casado": 8, "Recibo de Thiago Pereira": 6, "Procuração de José Gonçalves": 7,
    "Ata assinada por Luis Sousa": 1, "Escritura de Benedita Xavier": 1, "Declaração de Philipe Cristiano": 4,
    "Matrícula 12.345, CPF 123.456.789-09, telefone (48) 99999-1234": 3, "Bendita seja a paz": 1,
}


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    c = indice.abrir(tmp_path_factory.mktemp("s") / "i.db")
    i = 0
    for texto, vezes in TEXTOS.items():
        for _ in range(vezes):
            i += 1
            c.execute("INSERT INTO arquivos (id, caminho, nome, pasta, tipo, tamanho, modificado, criado, criado_sistema) "
                      "VALUES (?, ?, ?, '/', ?, 1, ?, 1, 1)", (i, f"/{i}", f"arq{i}.pdf", "pdf" if i % 2 else "word", i))
            d = Documento()
            d.juntar(texto)
            indice.gravar_leitura(c, i, f"arq{i}.pdf", d.preparar())
    c.commit()
    c.execute("PRAGMA query_only = ON")  # como a tela abre
    yield c
    c.close()


def textos(con, q, **f):
    return [t for t, _ in sugerir(con, q, Filtro(**f))]


@pytest.mark.parametrize("q, esperado", [
    ("luis souza", "Luiz Souza"), ("luis sousa", "Luiz Souza"), ("tiago", "Thiago"), ("tiago pereira", "Thiago Pereira"),
    ("pereria", "Pereira"), ("perera", "Pereira"), ("gonsalves", "Gonçalves"), ("jose goncalvez", "José Gonçalves"),
    ("felipe cristiano", "Philipe Cristiano"), ("contrto", "Contrato"), ("escritrua", "Escritura"),
])
def test_sugere_grafia_que_existe(con, q, esperado):
    assert esperado in textos(con, q)


def test_diz_quantos_arquivos(con):
    assert dict(sugerir(con, "luis sousa", Filtro()))["Luiz Souza"] == 8
    assert dict(sugerir(con, "luis sousa", Filtro(tipo="pdf")))["Luiz Souza"] == 4  # respeita os filtros


@pytest.mark.parametrize("q", ["123.456.789-08", "12.346", "matrícula 12346", "(48) 99999-1235", "99999 1235", "cpf 123.456", "luis 12345",
                               "11.222.333/0001-81", "12.ABC.345/01DE-35", '"luis souza"', "", "   ", "de", "zzzzzz", "xq"])
def test_nao_sugere(con, q):
    assert sugerir(con, q, Filtro()) == []


def test_palavra_certa_e_rara_nao_vira_outra(con):
    assert textos(con, "benedita") == [] and textos(con, "xavier") == []


def test_nunca_repete_o_que_foi_digitado(con):
    for q in ("luis sousa", "luiz souza", "thiago"):
        assert q not in [t.lower() for t in textos(con, q)] and len(textos(con, q)) <= 3


def test_desiste_quando_a_busca_mudou(con):
    assert sugerir(con, "luis sousa", Filtro(), desistir=lambda: True) == []
