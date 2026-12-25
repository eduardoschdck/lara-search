import datetime as dt

import pytest

from lara_search.nucleo import indice, visao
from lara_search.nucleo.documento import ErroLeitura
from lara_search.nucleo.indice import Filtro, buscar
from lara_search.nucleo.leitores import ler
from lara_search.tela import textos

from .conftest import indexar
from .gerar_ficticios import CPF, gerar_novos, odf, ppt_antigo, pptx


@pytest.fixture(scope="module")
def novos(tmp_path_factory):
    raiz = tmp_path_factory.mktemp("novos")
    gerar_novos(raiz)
    con = indice.abrir(raiz / "indice.db")
    indexar(con, raiz)
    yield con
    con.close()


@pytest.mark.parametrize("q, nome, local, rotulo", [
    ("hermínia slide", "Apresentação.pptx", "Slide 2", "PowerPoint"),
    ("matrícula 55444", "Apresentação.pptx", "Slide 2", "PowerPoint"),  # nas anotações
    ("loteamento", "Apresentação.pptx", "Slide 1", "PowerPoint"),
    ("leocádia", "Reunião antiga.ppt", "", "PowerPoint"),
    ("comprovação de endereço", "Reunião antiga.ppt", "", "PowerPoint"),
    ("ambrósio livre", "Contrato livre.odt", "", "Texto do LibreOffice"),
    ("matrícula 77888", "Contrato livre.odt", "", "Texto do LibreOffice"),
    ("jacira", "Contrato livre.odt", "", "Texto do LibreOffice"),
    ("teodora", "Clientes livres.ods", 'Aba "Lista", célula A2', "Planilha do LibreOffice"),
    ("filomena", "Slides livres.odp", "Slide 2", "Apresentação do LibreOffice"),
    ("conceição", "Anotações.txt", "", "Texto simples"),
    ("5555-0199", "Anotações.txt", "", "Texto simples"),
])
def test_acha_nos_formatos_novos(novos, q, nome, local, rotulo):
    total, achados = buscar(novos, q)
    assert [(r.nome, r.local, textos.tipo(r)) for r in achados] == [(nome, local, rotulo)] and total == 1


def test_sem_erros_e_sem_o_que_nao_e_da_pessoa(novos):
    assert indice.resumo(novos)["erros"] == 0
    assert buscar(novos, "apagado")[0] == 0 and buscar(novos, "clique para editar")[0] == 0
    assert buscar(novos, CPF)[0] == 2 and buscar(novos, "a", Filtro(tipo="slides"))[0] >= 1


def test_data_de_criacao(novos):
    datas = dict(map(tuple, novos.execute("SELECT nome, criado FROM arquivos WHERE NOT criado_aprox")))
    assert dt.datetime.fromtimestamp(datas["Apresentação.pptx"]).date() == dt.date(2022, 4, 5)
    assert {"Contrato livre.odt", "Clientes livres.ods", "Slides livres.odp"} <= set(datas)
    assert dt.datetime.fromtimestamp(datas["Clientes livres.ods"]).date() == dt.date(2021, 2, 3)


def test_ver_mostra_so_o_slide(novos):
    id_ = novos.execute("SELECT id FROM arquivos WHERE nome = 'Apresentação.pptx'").fetchone()[0]
    f = visao.guardada(novos, id_, "hermínia")
    a, b = f.trecho(f.ocorrencias[0])
    assert "Hermínia" in f.texto[a:b] and "Loteamento" not in f.texto[a:b] and f.descrever(f.ocorrencias[0]) == "Slide 2"


def _motivo(caminho):
    with pytest.raises(ErroLeitura) as e:
        ler(str(caminho))
    return e.value.motivo


def test_senha_e_danificados(tmp_path):
    odf(tmp_path / "a.odt", "text", "<text:p>x</text:p>", senha=True)
    odf(tmp_path / "a.ods", "spreadsheet", "", senha=True)
    assert _motivo(tmp_path / "a.odt") == _motivo(tmp_path / "a.ods") == "senha"
    for n in ("b.pptx", "b.odt", "b.odp", "b.ods", "b.ppt"):
        (tmp_path / n).write_bytes(b"PK\x03\x04 quebrado")
        assert _motivo(tmp_path / n) == "corrompido", n
    ppt_antigo(tmp_path / "c.ppt", ["x"], senha=True)  # conteúdo embaralhado não vira texto nem trava
    try:
        assert len(ler(str(tmp_path / "c.ppt")).texto) < 5000
    except ErroLeitura:
        pass


def test_texto_simples(tmp_path):
    f = tmp_path / "a.txt"
    for dados in ("João Ação".encode("utf-8"), "João Ação".encode("utf-8-sig"), "João Ação".encode("cp1252"), "João Ação".encode("utf-16")):
        f.write_bytes(dados)
        assert ler(str(f)).texto.strip() == "João Ação"
    f.write_bytes(b"MZ\0\0\1\2")
    assert _motivo(f) == "corrompido"
    f.write_bytes(b" \r\n ")
    assert _motivo(f) == "vazio"


def test_pptx_com_slide_faltando(tmp_path):
    import zipfile

    pptx(tmp_path / "a.pptx", [["Um"], ["Dois"]])
    with zipfile.ZipFile(tmp_path / "a.pptx") as z, zipfile.ZipFile(tmp_path / "b.pptx", "w") as w:
        for n in z.namelist():
            if n != "ppt/slides/slide1.xml":
                w.writestr(n, z.read(n))
    d = ler(str(tmp_path / "b.pptx"))
    assert d.parcial and "Um" in d.texto
