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


def _achaveis(texto):
    """Tudo que a busca consegue encontrar neste texto."""
    termos, extras = separar(dobrar(texto))
    return {t.texto for t in termos} | set(extras)


@pytest.mark.parametrize("texto, palavras", [
    ("Pago no mes dez/2024 15 parcelas", "pago no mes dez 2024 15 parcelas"),
    ("Lote 10 123.456/2024 12 folhas", "lote 10 123456 2024 12 folhas"),
    ("Ata do dia ada/2024-15 lida", "ata do dia ada 2024 15 lida"),
    ("Processo 100.200 300/15 arquivado", "processo 100200 300 15 arquivado"),
    ("Vence em setembro/2024 15 parcelas", "vence em setembro 2024 15 parcelas"),
    ("Protocolo 12345678/2024-15 aberto", "protocolo 12345678 2024 15 aberto"),
    ("Protocolo 123456789/24 aberto", "protocolo 123456789 24 aberto"),
    ("Livro 12 ABC 345 01DE 35 folha", "livro 12 abc 345 01de 35 folha"),
])
def test_texto_comum_nao_vira_documento(texto, palavras):
    assert set(palavras.split()) <= _achaveis(texto)


def test_palavras_do_texto_comum_continuam_vizinhas():
    termos, _ = separar(dobrar("Pago no mes dez/2024 15 parcelas"))
    assert [t.texto for t in termos] == ["pago", "no", "mes", "dez", "2024", "15", "parcelas"]


@pytest.mark.parametrize("texto, canonico", [
    ("11.222.333/0001-81", "11222333000181"), ("11 222 333 0001 81", "11222333000181"),
    ("11.222.333 / 0001 - 81", "11222333000181"), ("11222333/0001-81", "11222333000181"),
    ("12.ABC.345/01DE-35", "12abc34501de35"), ("12 ABC 345 01DE 35", "12abc34501de35"),
    ("11.222.333/0001-99", "11222333000199"),  # dígito errado, mas escrito como CNPJ
    ("123.456.789-09", "12345678909"), ("123 456 789 09", "12345678909"), ("123.456.789-00", "12345678900"),
])
def test_documentos_de_verdade_continuam_valendo(texto, canonico):
    assert canonico in _achaveis(f"Fulano {texto} fim") and {"fulano", "fim"} <= _achaveis(f"Fulano {texto} fim")
