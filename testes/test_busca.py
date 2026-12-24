import datetime as dt

import pytest

from lara_search.nucleo import indice
from lara_search.nucleo.indice import Filtro, buscar
from lara_search.tela.textos import periodo


def nomes(con, q, **f):
    return [r.nome for r in buscar(con, q, Filtro(**f), limite=100)[1]]


def um(con, q, nome):
    return next(r for r in buscar(con, q, limite=100)[1] if r.nome == nome)


def destaque(r):
    return [t for t, d in r.trecho if d]


COM_CPF = {"Contrato de compra.docx", "Recibo sem pontos.docx", "Procuração antiga.doc", "Clientes.xlsx", "Escritura.pdf",
           "Documento escaneado.pdf", "Terrenos.kml", "Fazendas.kmz"}


@pytest.mark.parametrize("q", ["123.456.789-09", "12345678909", "123 456 789 09", "CPF 123.456.789-09"])
def test_cpf_em_todos_os_formatos(base, q):
    assert set(nomes(base, q)) == COM_CPF


@pytest.mark.parametrize("q", ["012.345.678-90", "01234567890"])
def test_cpf_sem_zero_no_excel(base, q):
    assert set(nomes(base, q)) == {"Clientes.xlsx", "Cadastro antigo.xls"}
    r = um(base, q, "Clientes.xlsx")
    assert r.local == 'Aba "2023", célula C15' and destaque(r) == ["1234567890"]


def test_cpf_pela_metade_nao_traz_nada(base):
    assert nomes(base, "123.456.789") == []


@pytest.mark.parametrize("q", ["11.222.333/0001-81", "11222333000181", "12.ABC.345/01DE-35", "12abc34501de35"])
def test_cnpj(base, q):
    assert set(nomes(base, q)) == {"Contrato social.docx", "Clientes.xlsx"}


@pytest.mark.parametrize("q", ["12345", "12.345"])
def test_matricula(base, q):
    achados = nomes(base, q)
    assert set(achados) == {"Escritura.pdf", "Certidão.pdf", "Imóveis.xlsx", "Procuração antiga.doc", "Protocolo.pdf",
                            "Documento escaneado.pdf", "Terrenos.kml"}
    assert achados[-1] == "Protocolo.pdf"  # o único sem a palavra "matrícula" por perto


def test_matricula_com_rotulo_aceita_abreviacao(base):
    assert "Certidão.pdf" in nomes(base, "matrícula 12.345") and "Protocolo.pdf" not in nomes(base, "matrícula 12345")


@pytest.mark.parametrize("q", ["joão silva", "JOAO SILVA", "João da Silva", "joã silv", "silva joão"])
def test_nome_juntos_antes(base, q):
    achados = nomes(base, q)
    assert set(achados) == {"Contrato de compra.docx", "Recibo sem pontos.docx", "Ata de reunião.docx", "Clientes.xlsx", "Escritura.pdf",
                            "Terrenos.kml"}
    assert achados[-1] == "Ata de reunião.docx"  # nome e sobrenome em partes distantes


def test_nomes_distantes_mostram_os_dois_trechos(base):
    assert destaque(um(base, "joão silva", "Ata de reunião.docx")) == ["João", "Silva"]


def test_aspas(base):
    assert set(nomes(base, '"joão silva"')) == {"Clientes.xlsx"}
    assert nomes(base, '"joão silv"') == []
    assert set(nomes(base, "“João Pereira”")) == {"Contrato de compra.docx", "Escritura.pdf", "Terrenos.kml"}


def test_todas_as_palavras(base):
    assert nomes(base, "joão inexistente") == []


@pytest.mark.parametrize("q,nome", [("Horizonte", "Contrato de compra.docx"), ("benedita", "Contrato de compra.docx"),
                                    ("goncalves", "Contrato de compra.docx"), ("araujo", "Procuração antiga.doc"),
                                    ("araujo", "Cadastro antigo.xls"), ("quiteria", "Página salva.xls")])
def test_cabecalho_rodape_tabela_e_antigos(base, q, nome):
    assert nome in nomes(base, q)


def test_local(base):
    assert um(base, "outorgante", "Escritura.pdf").local == "Página 3"
    assert um(base, "João Silva", "Clientes.xlsx").local == 'Aba "2023", célula B14'
    assert um(base, "araújo", "Cadastro antigo.xls").local == 'Aba "Dados", célula C5'


def test_data_interna_e_aproximada(base):
    r = um(base, "Raimunda", "Declaração copiada.docx")
    assert dt.date.fromtimestamp(r.criado) == dt.date(2015, 3, 20) and not r.criado_aprox
    assert um(base, "quiteria", "Página salva.xls").criado_aprox


def test_filtro_por_criado_usa_data_interna(base):
    de, ate = periodo("ano", dt.date.today(), 2015)
    assert nomes(base, "raimunda", campo_data="criado", de=de, ate=ate) == ["Declaração copiada.docx"]
    assert nomes(base, "raimunda", campo_data="modificado", de=de, ate=ate) == []


def test_filtro_modificado_tipo_e_ordem(base):
    de, ate = periodo("ano", dt.date.today(), 2018)  # 31/12 entra
    assert nomes(base, "12345", de=de, ate=ate) == ["Certidão.pdf"]
    dia = dt.date(2019, 11, 20)
    de, ate = periodo("intervalo", dia, de=dia, ate=dia)
    assert nomes(base, "12345", de=de, ate=ate) == ["Escritura.pdf"]
    assert set(nomes(base, "12345678909", tipo="word")) == {"Contrato de compra.docx", "Recibo sem pontos.docx", "Procuração antiga.doc"}
    assert nomes(base, "joão pereira", ordem="recentes") == ["Terrenos.kml", "Contrato de compra.docx", "Escritura.pdf"]
    assert nomes(base, "joão pereira", ordem="antigos") == ["Escritura.pdf", "Contrato de compra.docx", "Terrenos.kml"]


def test_arquivos_nao_lidos(base):
    motivos = {r[0]: (r[1], r[2]) for r in base.execute("SELECT nome, estado, motivo FROM arquivos WHERE estado <> 'ok'")}
    assert motivos == {
        "Danificado.docx": ("erro", "corrompido"), "Danificado.xls": ("erro", "corrompido"), "Danificado.pdf": ("erro", "corrompido"),
        "Vazio.pdf": ("erro", "vazio"), "Com senha.pdf": ("erro", "senha"), "Com senha.docx": ("erro", "senha"),
        "Folha em branco.pdf": ("erro", "ilegivel"),
    }


def test_nao_lido_e_achado_pelo_nome(base):
    assert "Com senha.pdf" in nomes(base, "senha")


@pytest.mark.parametrize("q", ["", "   ", '"', '""', "...", "*", "AND", "NEAR(", "a OR b", "'; DROP TABLE arquivos", "joão*", "(", "-x", "nome:x"])
def test_texto_estranho_nao_quebra(base, q):
    buscar(base, q)


def test_total_e_paginas(base):
    total, p1 = buscar(base, "12345678909", limite=2)
    _, p2 = buscar(base, "12345678909", limite=10, pular=2)
    assert total == 8 and len(p1) == 2 and len(p2) == 6 and not {r.id for r in p1} & {r.id for r in p2}


def test_nome_do_arquivo(base):
    assert set(nomes(base, "", nome="contrato")) == {"Contrato de compra.docx", "Contrato social.docx", "Contrato de aluguel.docx"}
    assert nomes(base, "joao silva", nome="contr compra") == ["Contrato de compra.docx"]
    assert nomes(base, "", nome="procuracao .doc") == ["Procuração antiga.doc"]
    assert nomes(base, "", nome="silva") == []  # está no conteúdo, não no nome
    assert nomes(base, "", nome="") == [] and nomes(base, "", nome='"') == []


def test_ordem_alfabetica(tmp_path):
    con = indice.abrir(tmp_path / "i.db")
    certo = ["Água.pdf", "ata 2.pdf", "Ata 10.pdf", "Zebra.pdf"]
    for i, n in enumerate(certo[::-1], 1):
        con.execute("INSERT INTO arquivos (id, caminho, nome, pasta, tipo, tamanho, modificado, criado, criado_sistema) "
                    "VALUES (?, ?, ?, '/', 'pdf', 1, 1, 1, 1)", (i, n, n))
        indice.gravar_nome(con, i, n)
    assert nomes(con, "pdf", ordem="nome_az") == certo
    assert nomes(con, "pdf", ordem="nome_za") == certo[::-1]
    con.close()
