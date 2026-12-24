import pytest

from lara_search.nucleo.normalizar import cnpj_valido, cpf_valido, dobrar, separar, zeros_perdidos


def termos(s):
    return [t.texto for t in separar(dobrar(s))[0]]


@pytest.mark.parametrize("s", ["123.456.789-09", "12345678909", "123 456 789 09", "123.456.789/09", "123.456.789 - 09",
                               "123.456.\n789-09", "CPF123.456.789-09", "cpf12345678909", "123.456.789–09"])
def test_cpf(s):
    assert "12345678909" in termos(s)


@pytest.mark.parametrize("s", ["12.ABC.345/01DE-35", "12ABC34501DE35", "12.abc.345/01de-35", "12 ABC 345 01DE 35"])
def test_cnpj_letras(s):
    assert termos(s) == ["12abc34501de35"]


@pytest.mark.parametrize("s", ["11.222.333/0001-81", "11222333000181", "11 222 333 0001 81"])
def test_cnpj(s):
    assert termos(s) == ["11222333000181"]


@pytest.mark.parametrize("s", ["12.345", "12345", "nº12.345", "mat.12345", "12.345.", "12.345, 7", "12.345/2020", "12.345ha"])
def test_matricula(s):
    assert "12345" in termos(s)


@pytest.mark.parametrize("s", ["112.345", "123456", "1.012.345", "12.345,00", "12345,67", "12.345.678", "12345678909"])
def test_nao_e_a_matricula(s):
    assert "12345" not in termos(s)


def test_lista_de_matriculas():
    assert termos("12.345,12.346 e 12347") == ["12345", "12346", "e", "12347"]


def test_dobrar_preserva_tamanho():
    s = "João Ççã ß ﬁm nº 1ª – İ"
    assert len(dobrar(s)) == len(s)


def test_acento_solto_igual_ao_junto():
    from lara_search.nucleo.normalizar import limpar
    assert dobrar(limpar("Joa\u0303o")) == "joao"


def test_digitos_verificadores():
    assert cpf_valido("12345678909") and not cpf_valido("12345678900") and not cpf_valido("1" * 11)
    assert cnpj_valido("12ABC34501DE35") and cnpj_valido("11222333000181") and not cnpj_valido("11222333000182")


def test_zeros_perdidos():
    assert zeros_perdidos("1234567890") == ["01234567890"]
    assert zeros_perdidos("1234567891") == []
