import datetime as dt

import pytest

from lara_search.nucleo import fotos, indice, visao
from lara_search.nucleo.documento import ErroLeitura
from lara_search.nucleo.indexador import repetir_temporarios, varrer
from lara_search.nucleo.indice import Filtro, buscar
from lara_search.nucleo.leitores import ler
from lara_search.tela import textos

from .conftest import indexar
from .gerar_ficticios import CPF, data_arquivo, escaneado, foto, gerar_novos, odf, ppt_antigo, pptx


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
    assert buscar(novos, CPF)[0] == 3 and buscar(novos, "a", Filtro(tipo="slides"))[0] >= 1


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


# ---------- fotos ----------


@pytest.mark.parametrize("q, nome", [
    ("marilda retratada", "IMG_0001.jpg"), ("gumercindo fotografado", "IMG_0002.jpg"), ("matrícula 33222", "IMG_0003.png")])
def test_acha_fotos_de_documentos(novos, q, nome):
    total, (r,) = buscar(novos, q)
    assert (total, r.nome, r.tipo, textos.tipo(r), r.local, r.estado) == (1, nome, "foto", "Foto", "", "ok") and r.trecho


def test_foto_de_familia_nao_aparece_em_lugar_nenhum(novos):
    from lara_search.nucleo import diagnostico

    assert buscar(novos, "praia")[0] == 0 and buscar(novos, "", Filtro(nome="família"))[0] == 0
    linha = novos.execute("SELECT * FROM arquivos WHERE nome LIKE 'Fam%'").fetchone()
    assert (linha["estado"], linha["pendente"], linha["motivo"]) == ("foto", 0, None)
    r = indice.resumo(novos)
    assert (r["total"], r["erros"], r["escaneados"], r["paginas_faltam"], r["pendentes"]) == (9, 0, 0, 0, 0)
    from pathlib import Path
    d = diagnostico.montar(novos, Path("."))
    assert "Fotos conferidas: 4 (faltam 0)" in d and "Fotos de documentos: 3" in d and "Páginas escaneadas: 0" in d


@pytest.fixture
def album(tmp_path):
    raiz = tmp_path / "fotos"
    raiz.mkdir()
    con = indice.abrir(tmp_path / "indice.db")
    yield con, raiz
    con.close()


def test_conferir_de_novo_nao_rele_fotos(album):
    con, raiz = album
    foto(raiz / "a.jpg", ["RECIBO", "Recebi de Fulana Fictícia o valor combinado"])
    foto(raiz / "b.jpg", [])
    indexar(con, raiz)
    assert buscar(con, "fulana")[0] == 1
    assert varrer(con, [str(raiz)]) and indice.resumo(con)["paginas_faltam"] == 0 and indice.resumo(con)["pendentes"] == 0
    # Versão nova do leitor: aproveita o texto já reconhecido, sem olhar as fotos de novo.
    con.execute("UPDATE arquivos SET versao_leitor = 1")
    varrer(con, [str(raiz)])
    assert indice.resumo(con)["paginas_faltam"] == 0 and indice.resumo(con)["pendentes"] == 1
    indexar(con, raiz)
    assert buscar(con, "fulana")[0] == 1


def test_foto_trocada(album):
    con, raiz = album
    foto(raiz / "a.jpg", ["RECIBO", "Recebi de Fulana Fictícia o valor combinado"])
    indexar(con, raiz)
    foto(raiz / "a.jpg", [])
    data_arquivo(raiz / "a.jpg", 2020, 1, 1)
    varrer(con, [str(raiz)])
    assert buscar(con, "fulana")[0] == 1  # até a nova leitura, vale a anterior
    indexar(con, raiz)
    assert buscar(con, "fulana")[0] == 0 and indice.resumo(con)["total"] == 0
    foto(raiz / "a.jpg", ["CONTRATO", "Contratante Beltrana Fictícia", "valor combinado"])
    indexar(con, raiz)
    assert buscar(con, "beltrana")[0] == 1


def test_fotos_ruins_nao_viram_erro(album):
    con, raiz = album
    (raiz / "a.jpg").write_bytes(b"isto nao e foto")
    (raiz / "b.png").write_bytes(b"")
    foto(raiz / "icone.png", [], tamanho=(64, 64))
    indexar(con, raiz)
    assert {k: indice.resumo(con)[k] for k in ("total", "erros", "pendentes", "paginas_faltam")} == {
        "total": 0, "erros": 0, "pendentes": 0, "paginas_faltam": 0}


def test_foto_na_nuvem_espera_sem_aparecer(album):
    con, raiz = album
    foto(raiz / "a.jpg", ["RECIBO", "Recebi de Fulana Fictícia o valor combinado"])
    varrer(con, [str(raiz)])
    id_ = con.execute("SELECT id FROM arquivos").fetchone()[0]
    indice.adiar_foto(con, id_, "nuvem")
    r = indice.resumo(con)
    assert (r["total"], r["erros"], r["paginas_faltam"]) == (0, 0, 0)
    assert repetir_temporarios(con) == 1 and indice.resumo(con)["paginas_faltam"] == 1  # voltou para o computador
    indexar(con, raiz)
    assert buscar(con, "fulana")[0] == 1


def test_foto_deitada_e_de_cabeca_para_baixo(tmp_path):
    from PIL import Image

    linhas = ["CONTRATO DE LOCAÇÃO", "Locadora: Zuleica Fictícia Prado", "O imóvel fica na Rua das Flores, no centro.", "Prazo de doze meses, com aluguel mensal."]
    foto(tmp_path / "a.png", linhas)
    for giro in (90, 180, 270):
        with Image.open(tmp_path / "a.png") as img:
            img.rotate(giro, expand=True).save(tmp_path / f"{giro}.png")
        assert "Zuleica" in fotos.reconhecer(str(tmp_path / f"{giro}.png")), giro


def test_ver_foto(tmp_path):
    foto(tmp_path / "em pé.jpg", ["RECIBO"], exif=6)
    antes = (tmp_path / "em pé.jpg").read_bytes()
    d = fotos.desenhar(str(tmp_path / "em pé.jpg"), 800)
    assert (d["largura"], d["altura"], d["marcas"]) == (800, 600, [])  # já na posição certa
    assert (tmp_path / "em pé.jpg").read_bytes() == antes


def test_fotos_ficam_por_ultimo(album):
    from lara_search.nucleo.indexador import _proximas

    con, raiz = album
    escaneado(raiz / "a.pdf", "Texto")
    foto(raiz / "b.jpg", [])
    data_arquivo(raiz / "a.pdf", 2001, 1, 1)
    varrer(con, [str(raiz)])
    assert [t[0] for t in _proximas(con, set(), set())] == ["ler"]
    id_pdf = con.execute("SELECT id FROM arquivos WHERE tipo = 'pdf'").fetchone()[0]
    con.execute("UPDATE arquivos SET pendente = 0")
    con.execute("INSERT INTO ocr (id, pagina) VALUES (?, 1)", (id_pdf,))
    fila = _proximas(con, set(), set())
    assert len(fila) == 2 and fila[0][1] == id_pdf
