import hashlib
import os
import time

import pytest

from lara_search.nucleo import indice, registro
from lara_search.nucleo.indexador import Indexador, processar, varrer
from lara_search.nucleo.indice import buscar
from lara_search.nucleo.leitor import Leitor

from .conftest import indexar
from .gerar_ficticios import gerar, word


@pytest.fixture
def con(tmp_path):
    c = indice.abrir(tmp_path / "i.db")
    yield c
    c.close()


def pendentes(con):
    return con.execute("SELECT count(*) FROM arquivos WHERE pendente").fetchone()[0]


def test_so_processa_o_que_mudou(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    word(docs / "b.docx", ["Bernardino"])
    indexar(con, docs)
    varrer(con, str(docs))
    assert pendentes(con) == 0
    word(docs / "a.docx", ["Adalberto mudou"])
    (docs / "b.docx").unlink()
    varrer(con, str(docs))
    assert pendentes(con) == 1
    indexar(con, docs)
    assert buscar(con, "adalberto")[0] == 1
    assert buscar(con, "anacleto")[0] == 0 and buscar(con, "bernardino")[0] == 0


def test_retoma_de_onde_parou(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    for i in range(6):
        word(docs / f"{i}.docx", ["Retomada"])
    varrer(con, str(docs))
    l = Leitor()
    vezes = iter(range(100))
    processar(con, [l], lambda: next(vezes) >= 3)
    l.encerrar()
    assert 0 < pendentes(con) < 6
    indexar(con, docs)
    assert buscar(con, "retomada")[0] == 6


def test_pasta_fora_do_ar_nao_apaga_o_indice(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    word(docs / "a.docx", ["Anacleto"])
    indexar(con, docs)
    docs.rename(tmp_path / "outra")
    assert not varrer(con, str(docs))
    assert buscar(con, "anacleto")[0] == 1


@pytest.mark.skipif(os.name == "nt", reason="permissões do Mac")
def test_subpasta_sem_acesso_preserva_o_indice(con, tmp_path):
    sub = tmp_path / "docs" / "sub"
    sub.mkdir(parents=True)
    word(sub / "a.docx", ["Anacleto"])
    indexar(con, tmp_path / "docs")
    sub.chmod(0)
    try:
        varrer(con, str(tmp_path / "docs"))
    finally:
        sub.chmod(0o700)
    assert buscar(con, "anacleto")[0] == 1


def _servir_com_defeito(canal):
    while True:
        caminho = os.path.basename(canal.recv())
        if "trava" in caminho:
            time.sleep(60)
        if "cai" in caminho:
            os._exit(1)
        canal.send(("erro", "vazio"))


def test_leitor_que_trava_ou_cai_nao_para_a_fila(con, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    for n in ("trava", "cai", "normal"):
        (docs / f"{n}.pdf").write_bytes(b"x")
    varrer(con, str(docs))
    l = Leitor(tempo_limite=3, servir=_servir_com_defeito)
    processar(con, [l])
    l.encerrar()
    assert dict(map(tuple, con.execute("SELECT nome, motivo FROM arquivos"))) == {"trava.pdf": "tempo", "cai.pdf": "travou", "normal.pdf": "vazio"}


def test_nunca_altera_os_arquivos(con, tmp_path):
    docs = tmp_path / "docs"
    gerar(docs)

    def foto():
        return {p: (hashlib.sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns) for p in docs.rglob("*") if p.is_file()}

    antes = foto()
    indexar(con, docs)
    assert foto() == antes


def test_registro_sem_dados_pessoais(tmp_path):
    registro.configurar(tmp_path)
    try:
        raise ValueError("João Silva 123.456.789-09")
    except ValueError as e:
        registro.excecao("teste", e)
    texto = (tmp_path / "registro.txt").read_text("utf-8")
    registro._arquivo = None
    assert "ValueError" in texto and "João" not in texto and "123" not in texto


def test_processo_completo(tmp_path):
    docs, dados = tmp_path / "docs", tmp_path / "dados"
    dados.mkdir()
    gerar(docs)
    indice.abrir(dados / "indice.db").close()
    ix = Indexador(dados)
    try:
        ix.escolher_pasta(str(docs))
        fim = time.time() + 60
        while time.time() < fim and not (ix.conferir()["fase"] == "pronto" and ix.andamento["total"]):
            time.sleep(0.1)
        assert ix.andamento["fase"] == "pronto" and ix.andamento["pendentes"] == 0 and ix.andamento["erros"] == 6
        con = indice.abrir(dados / "indice.db", leitura=True)
        assert buscar(con, "12345678909")[0] == 5
        con.close()
    finally:
        ix.encerrar()
    log = (dados / "registro.txt").read_text("utf-8")
    assert "motivo=senha" in log and "docx" not in log and "João" not in log
