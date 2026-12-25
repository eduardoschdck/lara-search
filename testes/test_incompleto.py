import pytest

from lara_search.nucleo.consulta import incompleto


@pytest.mark.parametrize("q, tipo, n", [
    ("123.456.789", "cpf", 9), ("123.456.789-0", "cpf", 10), ("123.456.789-", "cpf", 9), ("CPF 123.456", "cpf", 6),
    ("cpf: 1234567890", "cpf", 10), ("cpf 123 456 789", "cpf", 9), ("maria cpf 12345", "cpf", 5), ("cpf 123.456.789-091", "cpf", 12),
    ("11.222.333/0001", "cnpj", 12), ("11.222.333/0001-8", "cnpj", 13), ("11.222.333/", "cnpj", 8), ("cnpj 11.222.333", "cnpj", 8),
    ("12.ABC.345/01DE", "cnpj", 12), ("CNPJ nº 12.ABC.345", "cnpj", 8), ("cnpj 1122233300018", "cnpj", 13),
])
def test_com_certeza_incompleto(q, tipo, n):
    assert incompleto(q) == (tipo, n)


@pytest.mark.parametrize("q", ["1234567890", "123456789", "11.222.333", "1122233300018", "joao 1234567"])
def test_talvez_incompleto(q):
    assert incompleto(q)[0] == "talvez"


@pytest.mark.parametrize("q", [
    "", "joão silva", "123.456.789-09", "12345678909", "cpf 123 456 789 09", "11.222.333/0001-81", "cnpj 12ABC34501DE35",
    "cpf 123.456.789-09 joao", "12.345", "12345", "matrícula 123.456", "matrícula 1234567", "12/03/2024", "2024", "cpf", "cnpj da empresa",
    "cpf do joão 2024", "(48) 99999-1234", "48 3222-1234", "0800 123 4567", '"123.456.789"', "12.345,00", "cpf 01234567890",
])
def test_nao_incomoda_a_toa(q):
    assert incompleto(q) is None
