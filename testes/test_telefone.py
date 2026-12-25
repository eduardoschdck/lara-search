import pytest

from lara_search.nucleo import indice
from lara_search.nucleo.documento import Documento
from lara_search.nucleo.indice import buscar

CELULAR = ["(48) 99999-1234", "48 99999-1234", "48999991234", "(48)99999-1234", "48 9 9999 1234", "48.99999.1234", "+55 48 99999-1234",
           "+55 (48) 99999-1234", "5548999991234", "(048) 99999-1234", "0xx48 99999-1234", "(48) 9.9999-1234"]
SEM_DDD = ["99999-1234", "99999 1234", "999991234", "9 9999-1234"]
FIXO = ["(48) 3222-1234", "48 3222 1234", "4832221234", "(48)3222.1234"]
FIXO_SEM_DDD = ["3222-1234", "3222 1234", "32221234"]


def _gravar(con, id_, texto, nome=None):
    nome = nome or f"arq{id_}.pdf"
    con.execute("INSERT INTO arquivos (id, caminho, nome, pasta, tipo, tamanho, modificado, criado, criado_sistema) "
                "VALUES (?, ?, ?, '/', 'pdf', 1, 1, 1, 1)", (id_, f"/{id_}", nome))
    d = Documento()
    d.juntar(texto)
    indice.gravar_leitura(con, id_, nome, d.preparar())


@pytest.fixture
def con(tmp_path):
    c = indice.abrir(tmp_path / "i.db")
    yield c
    c.close()


@pytest.fixture(scope="module")
def cheio(tmp_path_factory):
    """Um arquivo por jeito de escrever, e outros parecidos que não podem aparecer."""
    c = indice.abrir(tmp_path_factory.mktemp("tel") / "i.db")
    for i, t in enumerate(CELULAR + SEM_DDD, 1):
        _gravar(c, i, f"Fulano Fictício, telefone {t}, casado")
    for i, t in enumerate(FIXO + FIXO_SEM_DDD, 101):
        _gravar(c, i, f"Fulano Fictício, telefone {t}, casado")
    _gravar(c, 201, "Outro DDD: (47) 99999-1234 e (47) 3222-1234")
    _gravar(c, 202, "Quase igual: (48) 99999-1235 e (48) 3222-1235")
    yield c
    c.close()


def ids(con, q):
    return {r.id for r in buscar(con, q, limite=100)[1]}


TODOS_CELULAR = set(range(1, len(CELULAR + SEM_DDD) + 1))
TODOS_FIXO = set(range(101, 101 + len(FIXO + FIXO_SEM_DDD)))


@pytest.mark.parametrize("q", CELULAR)
def test_celular_com_ddd_acha_todos_os_jeitos(cheio, q):
    assert ids(cheio, q) == TODOS_CELULAR


@pytest.mark.parametrize("q", SEM_DDD)
def test_celular_sem_ddd_acha_qualquer_ddd(cheio, q):
    assert ids(cheio, q) == TODOS_CELULAR | {201}


@pytest.mark.parametrize("q", FIXO)
def test_fixo_com_ddd(cheio, q):
    assert ids(cheio, q) == TODOS_FIXO


@pytest.mark.parametrize("q", FIXO_SEM_DDD)
def test_fixo_sem_ddd(cheio, q):
    assert ids(cheio, q) == TODOS_FIXO | {201}


@pytest.mark.parametrize("q", ["(48) 99999-1234", "99999-1234", "48999991234"])
def test_destaca_o_telefone_em_todos(cheio, q):
    for r in buscar(cheio, q, limite=100)[1]:
        achado = "".join(c for t, d in r.trecho if d for c in t if c.isdigit())
        assert achado.endswith("999991234"), (r.id, r.trecho)


def test_junto_com_outras_palavras(cheio):
    assert ids(cheio, "fulano (48) 99999-1234") == TODOS_CELULAR
    assert ids(cheio, "beltrano 99999-1234") == set()


def test_telefones_separados_por_barra(con):
    _gravar(con, 1, "Contato: 3222-1234/3222-5678")
    _gravar(con, 2, "Tel:(48)3222-5678 / 99999-1234")
    assert ids(con, "3222-1234") == {1} and ids(con, "(48) 3222-5678") == {1, 2} and ids(con, "48 99999 1234") == {2}


def test_0800(con):
    _gravar(con, 1, "Ligue 0800 123 4567")
    _gravar(con, 2, "Ligue 0800-123-4567")
    _gravar(con, 3, "Ligue 08001234567")
    for q in ("0800 123 4567", "0800-1234567", "08001234567"):
        assert ids(con, q) == {1, 2, 3}, q


def test_no_nome_do_arquivo(con):
    _gravar(con, 1, "x", "Recado 48999991234.pdf")
    assert ids(con, "(48) 99999-1234") == {1}


def test_dois_numeros_soltos_continuam_valendo(con):
    """"5000 6000" também pode ser duas matrículas, e não um telefone."""
    _gravar(con, 1, "Matrícula 5000. " + "Texto sem importância. " * 30 + "Matrícula 6000.")
    assert ids(con, "5000 6000") == {1} and ids(con, "matrícula 5000 6000") == {1}
    r = buscar(con, "5000 6000")[1][0]
    assert [t for t, d in r.trecho if d] == ["5000", "6000"]


def test_cpf_e_matricula_nao_viram_telefone(con):
    _gravar(con, 1, "CPF 489.999.912-34")
    _gravar(con, 2, "Matrícula 32.221, livro 1234")
    assert ids(con, "(48) 99999-1234") == set() and ids(con, "3222-1234") == set()
    assert ids(con, "489.999.912-34") == {1}


def test_a_palavra_tel_nao_acha_todo_telefone(con):
    _gravar(con, 1, "Fale no (48) 99999-1234")
    assert ids(con, "tel") == set() and ids(con, "telefone") == set()


def test_cpf_que_comeca_com_zero_nao_e_telefone(con):
    _gravar(con, 1, "Telefone (12) 3456-7890")
    _gravar(con, 2, "CPF 012.345.678-90")
    assert ids(con, "01234567890") == {2} and ids(con, "012.345.678-90") == {2}


def test_com_a_palavra_telefone(cheio):
    assert ids(cheio, "tel. (48) 99999-1234") == TODOS_CELULAR


def test_numero_de_outra_linha_nao_e_o_ddd(con):
    _gravar(con, 1, "Itens: 47\n99999-1234")
    assert ids(con, "(48) 99999-1234") == {1}
