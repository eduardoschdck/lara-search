"""Escaneados, mapas, vencimentos e ficha."""

import datetime as dt
import shutil
import sqlite3
import time
import zipfile

import pytest

from lara_search.nucleo import ficha, indice, mapas, vencimentos
from lara_search.nucleo.ficha import Alvo
from lara_search.nucleo.indexador import processar, varrer
from lara_search.nucleo.indice import Filtro, buscar
from lara_search.nucleo.leitor import Leitor
from lara_search.nucleo.ocr import corrigir_numeros

from .conftest import indexar
from .gerar_ficticios import KML, data_arquivo, escaneado, pdf, vencimento_ficticio, word


@pytest.fixture
def con(tmp_path):
    c = indice.abrir(tmp_path / "i.db")
    yield c
    c.close()


def achado(con, q, nome):
    return next(r for r in buscar(con, q, limite=100)[1] if r.nome == nome)


# ---------- escaneados ----------


def test_escaneado_diz_a_pagina(base):
    r = achado(base, "12345678909", "Documento escaneado.pdf")
    assert r.local == "Página 2" and r.escaneado and r.estado == "ok"
    assert not achado(base, "12345678909", "Escritura.pdf").escaneado


@pytest.mark.parametrize("giro", [90, 180, 270])
def test_escaneado_deitado(con, tmp_path, giro):
    (tmp_path / "docs").mkdir()
    escaneado(tmp_path / "docs" / "a.pdf", "Contrato de Anacleto Bernardino\nImóvel situado na Rua das Flores\nDocumento assinado por todos", giro=giro)
    indexar(con, tmp_path / "docs")
    assert buscar(con, "anacleto bernardino")[0] == 1


def test_carimbo_de_texto_nao_esconde_a_imagem(con, tmp_path):
    from pypdf import PdfReader, PdfWriter

    docs = tmp_path / "docs"
    docs.mkdir()
    escaneado(tmp_path / "imagem.pdf", "\n\n\n\n\n\nContrato de Anacleto Bernardino")
    pdf(tmp_path / "carimbo.pdf", [["Assinado digitalmente por Quiteria"]])
    w = PdfWriter(clone_from=PdfReader(tmp_path / "imagem.pdf"))
    w.pages[0].merge_page(PdfReader(tmp_path / "carimbo.pdf").pages[0])
    w.write(docs / "a.pdf")
    indexar(con, docs)
    assert buscar(con, "anacleto")[0] == 1 and buscar(con, "quiteria")[0] == 1


def test_escaneado_fica_por_ultimo_e_retoma(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    escaneado(docs / "livro.pdf", "Pagina de Anacleto", "Pagina de Bernardino", "Pagina de Clotilde")
    word(docs / "velho.docx", ["Eulália"])
    data_arquivo(docs / "velho.docx", 2001, 1, 1)
    varrer(con, [str(docs)])
    leitor = Leitor()
    try:
        # Desliga depois da primeira página.
        processar(con, [leitor], lambda: con.execute("SELECT 1 FROM ocr WHERE texto <> ''").fetchone() is not None)
        assert indice.resumo(con)["pendentes"] == 0 and 0 < indice.resumo(con)["paginas_faltam"] < 3
        assert buscar(con, "eulalia")[0] == 1 and buscar(con, "bernardino")[0] == 0
        prontas = con.execute("SELECT count(*) FROM ocr WHERE texto <> ''").fetchone()[0]
        lidas = []
        pedir = leitor.pedir
        leitor.pedir = lambda tarefa, pedido: (lidas.append(tarefa[0]), pedir(tarefa, pedido))
        varrer(con, [str(docs)])
        processar(con, [leitor])
    finally:
        leitor.encerrar()
    assert lidas.count("ocr") <= 3 - prontas  # não relê o que já estava pronto
    assert buscar(con, "anacleto")[0] == buscar(con, "clotilde")[0] == 1


def test_escaneado_que_sumiu_nao_prende_a_fila(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    escaneado(docs / "a.pdf", "Anacleto")
    varrer(con, [str(docs)])
    leitor = Leitor()
    desde = time.time()
    try:
        processar(con, [leitor], lambda: indice.resumo(con)["paginas_faltam"] == 1)
        (docs / "a.pdf").unlink()
        processar(con, [leitor])
    finally:
        leitor.encerrar()
    assert time.time() - desde < 30


@pytest.mark.parametrize("lido, certo", [
    ("CPF 123.456./89-09", "CPF 123.456.789-09"), ("CPF l23.4S6.789-O9", "CPF 123.456.789-09"),
    ("CNPJ 11.222.333/0OO1-81", "CNPJ 11.222.333/0001-81"),
    ("CPF 123.456.789-00", "CPF 123.456.789-00"),  # dígito não confere: deixa como está
    ("matrícula 12,345 do", "matrícula 12.345 do"), ("R$ 12.345,00", "R$ 12.345,00"), ("R$ 1.500,00 e 2,5", "R$ 1.500,00 e 2,5"),
])
def test_corrige_numeros_do_ocr(lido, certo):
    assert corrigir_numeros(lido) == certo


# ---------- mapas ----------


def test_mapa_mostra_o_item(base):
    r = achado(base, "sítio pereira", "Terrenos.kml")
    assert r.tipo == "mapa" and r.local == 'Item "Matrícula 12.345", pasta Terrenos › Clientes'
    assert r.lugar == (0, "Matrícula 12.345", -27.55, -48.45)
    assert "<b>" not in "".join(t for t, _ in r.trecho) and "Chácara" not in "".join(t for t, _ in r.trecho)
    assert achado(base, "eulalia", "Terrenos.kml").lugar is None  # anotação sem coordenada
    assert buscar(base, "chacara", Filtro(tipo="mapa"))[0] == 2


def test_recorta_so_o_item(tmp_path):
    f = tmp_path / "a.kml"
    f.write_text(KML, "utf-8")
    um = mapas.recortar(str(f), 0, "Matrícula 12.345", (-27.55, -48.45))
    (tmp_path / "um.kml").write_text(um, "utf-8")
    itens = list(mapas.lugares(str(tmp_path / "um.kml")))
    assert len(itens) == 1 and "Polygon" in um and "Pereira" not in um and itens[0].ponto == (-27.55, -48.45)
    f.unlink()  # disco desligado: vai só o ponto
    assert "<coordinates>-48.45,-27.55,0" in mapas.recortar(str(f), 0, "A & B <x>", (-27.55, -48.45))


def test_mapas_estragados(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.kml").write_text("<kml><Placemark>", "utf-8")
    (docs / "b.kmz").write_bytes(b"PK\x03\x04 estragado")
    with zipfile.ZipFile(docs / "c.kmz", "w") as z:
        z.writestr("foto.png", b"x")
    (docs / "d.kml").write_text('<!DOCTYPE k [<!ENTITY a "x">]><kml><Placemark><name>&a;</name></Placemark></kml>', "utf-8")
    indexar(con, docs)
    assert {r[0] for r in con.execute("SELECT motivo FROM arquivos")} == {"corrompido"}


# ---------- vencimentos ----------


@pytest.mark.parametrize("texto, esperado", [
    ("Válida até 31/12/2026.", [("2026-12-31", False)]),
    ("VENCIMENTO: 05.03.27", [("2027-03-05", False)]),
    ("com vigência até o dia 1º de março de 2027", [("2027-03-01", False)]),
    ("Emitida em 10/01/2026, com validade de 90 (noventa) dias.", [("2026-04-10", True)]),
    ("prazo de locação de 12 meses, com início em 31/01/2027", [("2028-01-31", True)]),
    ("válida por 30 dias", []),  # não diz quando começou
    ("Nascido em 31/12/1980. Pagamento em 10/10/2026.", []),
    ("validade de 30 dias. Emitida em 01/01/2026. Emitida em 05/05/2026.", []),  # dois começos: não adivinha
    ("vencimento 31/02/2026", []),
])
def test_acha_vencimento(texto, esperado):
    assert [(d, c) for d, c, _ in vencimentos.achar(texto)] == esperado


def test_vencimentos_do_indice(base):
    todos = {(v.nome, v.data, v.calculada) for v in indice.vencimentos(base)}
    assert todos == {
        ("Certidão com prazo.pdf", vencimento_ficticio(10).isoformat(), True),
        ("Contrato de aluguel.docx", vencimento_ficticio(60).isoformat(), False),
        ("Seguros.xlsx", vencimento_ficticio(5).isoformat(), False),
        ("Seguros.xlsx", vencimento_ficticio(-400).isoformat(), False),
    }
    hoje = dt.date.today()
    perto = indice.vencimentos(base, hoje.isoformat(), (hoje + dt.timedelta(30)).isoformat())
    assert [v.nome for v in perto] == ["Seguros.xlsx", "Certidão com prazo.pdf"]
    assert "Eulália" in perto[0].trecho and "Gumercindo" not in perto[0].trecho


# ---------- ficha ----------


@pytest.mark.parametrize("q, alvo", [
    ("123.456.789-09", Alvo("cpf", "12345678909")), ("cpf 12345678909", Alvo("cpf", "12345678909")),
    ("11.222.333/0001-81", Alvo("cnpj", "11222333000181")), ("matrícula 12.345", Alvo("matricula", "12345")),
    ("12345", Alvo("matricula", "12345")), ("joão silva", None), ("48999990000", None), ("", None),
])
def test_identifica_de_quem_e_a_ficha(q, alvo):
    assert ficha.identificar(q) == alvo


def test_ficha_do_cpf(base):
    f = ficha.montar(base, ficha.identificar("123.456.789-09"))
    assert f.total == 8 == len(f.documentos) and f.completa
    assert f.nomes[0][0] == "João Pereira da Silva"
    assert (Alvo("matricula", "12345"), 4) in f.outros
    assert "Célia Prado" not in [n for n, _ in f.nomes]  # linha vizinha da planilha
    datas = [d.modificado if d.criado_aprox else d.criado for d in f.documentos]
    assert datas == sorted(datas, reverse=True)


def test_ficha_da_matricula_liga_documento_e_mapa(base):
    f = ficha.montar(base, ficha.identificar("matrícula 12.345"))
    nomes = {d.nome for d in f.documentos}
    assert {"Escritura.pdf", "Terrenos.kml", "Imóveis.xlsx", "Documento escaneado.pdf"} <= nomes
    assert "Protocolo.pdf" not in nomes and "Fazendas.kmz" not in nomes
    assert next(d for d in f.documentos if d.nome == "Terrenos.kml").lugar


# ---------- atualização do índice antigo ----------


def test_indice_da_versao_anterior_continua_valendo(tmp_path):
    b = tmp_path / "i.db"
    antigo = sqlite3.connect(b)
    antigo.executescript(indice._ESQUEMA + "PRAGMA user_version = 1;")
    antigo.execute("INSERT INTO arquivos (caminho, nome, pasta, tipo, tamanho, modificado, criado, criado_sistema) VALUES ('/a.pdf','a.pdf','/','pdf',1,1,1,1)")
    antigo.commit()
    antigo.close()
    for _ in range(2):
        con = indice.abrir(b)
        assert indice.resumo(con)["total"] == 1 and indice.resumo(con)["paginas"] == 0
        con.close()


def test_arquivo_que_mudou_perde_as_paginas_antigas(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    escaneado(docs / "a.pdf", "Contrato de Anacleto")
    indexar(con, docs)
    escaneado(docs / "a.pdf", "Contrato de Bernardino Clotilde")
    indexar(con, docs)
    assert buscar(con, "anacleto")[0] == 0 and buscar(con, "bernardino")[0] == 1
    shutil.rmtree(docs)
    docs.mkdir()
    varrer(con, [str(docs)])
    assert con.execute("SELECT count(*) FROM ocr").fetchone()[0] == 0
