import hashlib
import os
import shutil
import time
from types import SimpleNamespace

import pytest

from lara_search.nucleo import externos, indexador, indice, registro
from lara_search.nucleo.externos import Externos, mesma_data
from lara_search.nucleo.indexador import processar, repetir_temporarios, varrer
from lara_search.nucleo.indice import buscar
from lara_search.nucleo.leitor import Leitor

from .gerar_ficticios import word


@pytest.fixture
def con(tmp_path):
    c = indice.abrir(tmp_path / "i.db")
    yield c
    c.close()


@pytest.fixture
def usb(monkeypatch):
    """Pen drives de mentira: a lista do que está ligado."""
    ligados = []
    monkeypatch.setattr(externos, "_procurar", lambda: list(ligados))
    monkeypatch.setattr(externos, "sinal_discos", lambda: tuple(d["raiz"] + d["id"] for d in ligados))
    return ligados


def pen(id_, raiz, nome="Pen", fat=False):
    return {"id": id_, "raiz": str(raiz), "nome": nome, "fat": fat}


def tudo(con, ext, *internos):
    """Uma conferência completa, como a do indexador."""
    ext.atualizar()
    ok = varrer(con, [*map(str, internos), *ext.raizes()], ausentes=ext.fora(), ext=ext)
    ler(con, ext)
    return ok


def ler(con, ext, servir=None):
    leitor = Leitor(20, servir) if servir else Leitor()
    try:
        processar(con, [leitor], ext=ext)
    finally:
        leitor.encerrar()


def caminhos(con):
    return {r[0] for r in con.execute("SELECT caminho FROM arquivos")}


def test_muda_de_letra_e_volta(con, tmp_path, usb):
    pc, e, f = tmp_path / "pc", tmp_path / "E", tmp_path / "F"
    word(_pasta(pc) / "casa.docx", ["Anacleto"])
    word(_pasta(e / "Contratos") / "azul.docx", ["Bernardino"])
    usb.append(pen("AZUL", e))
    ext = Externos(con)
    assert tudo(con, ext, pc) and buscar(con, "bernardino")[0] == 0  # sem resposta, não lê nada
    ext.responder("AZUL", True, "Pen drive azul")
    assert tudo(con, ext, pc)
    r = buscar(con, "bernardino")[1][0]
    assert r.caminho == os.sep.join(("*AZUL", "Contratos", "azul.docx")) and r.pasta == os.sep.join(("*AZUL", "Contratos"))
    assert ext.real(r.caminho) == str(e / "Contratos" / "azul.docx")
    ids = {r[0] for r in con.execute("SELECT id FROM arquivos")}

    usb.clear()  # retirado: continua na busca
    assert tudo(con, ext, pc) and buscar(con, "bernardino")[0] == 1 and ext.real(r.caminho) is None
    assert [(d["nome"], d["raiz"], d["arquivos"]) for d in ext.estado()] == [("Pen drive azul", None, 1)]

    e.rename(f)  # volta em outra letra, sem reler
    usb.append(pen("AZUL", f))
    ext.atualizar()
    assert ext.a_conferir == {"AZUL"}
    assert varrer(con, [str(f)], ext=ext, so=["*AZUL"]) and indice.resumo(con)["pendentes"] == 0
    assert {r[0] for r in con.execute("SELECT id FROM arquivos")} == ids and buscar(con, "anacleto")[0] == 1
    assert ext.real(r.caminho) == str(f / "Contratos" / "azul.docx")


def _pasta(p):
    p.mkdir(parents=True, exist_ok=True)
    return p


def test_dois_na_mesma_letra_nao_se_misturam(con, tmp_path, usb):
    e = _pasta(tmp_path / "E")
    ext = Externos(con)
    word(e / "a.docx", ["Anacleto"])
    usb.append(pen("UM", e))
    ext.responder("UM", True, "Um")
    ext.responder("DOIS", True, "Dois")
    tudo(con, ext)
    shutil.rmtree(e)
    word(_pasta(e) / "a.docx", ["Bernardino"])
    usb[:] = [pen("DOIS", e)]
    tudo(con, ext)
    assert buscar(con, "anacleto")[1][0].caminho.startswith("*UM") and buscar(con, "bernardino")[1][0].caminho.startswith("*DOIS")


def test_apagado_do_pen_drive_sai_da_busca(con, tmp_path, usb):
    e = _pasta(tmp_path / "E")
    word(e / "a.docx", ["Anacleto"])
    word(e / "b.docx", ["Bernardino"])
    usb.append(pen("UM", e))
    ext = Externos(con)
    ext.responder("UM", True, "Um")
    tudo(con, ext)
    (e / "a.docx").unlink()
    ext.atualizar()
    assert varrer(con, [str(e)], ext=ext, so=["*UM"])
    assert buscar(con, "anacleto")[0] == 0 and buscar(con, "bernardino")[0] == 1


def test_retirado_durante_a_varredura_nao_apaga(con, tmp_path, usb):
    pc, e = _pasta(tmp_path / "pc"), _pasta(tmp_path / "E")
    word(e / "a.docx", ["Anacleto"])
    usb.append(pen("UM", e))
    ext = Externos(con)
    ext.responder("UM", True, "Um")
    tudo(con, ext, pc)
    (e / "a.docx").rename(tmp_path / "guardado.docx")  # a pasta fica vazia, como em uma leitura cortada
    usb.clear()
    assert not varrer(con, [str(pc), str(e)], ext=ext)
    assert ext.novidade and buscar(con, "anacleto")[0] == 1


def _servir_pen_drive_retirado(canal):
    while True:
        try:
            _, caminho, _ = canal.recv()
        except (EOFError, OSError):
            return
        raiz = os.path.dirname(caminho)
        if os.path.exists(raiz):
            os.rename(raiz, raiz + "-retirado")
        canal.send(("erro", "corrompido"))


def test_retirado_durante_a_leitura_continua_na_fila(con, tmp_path, usb):
    e = _pasta(tmp_path / "E")
    word(e / "a.docx", ["Anacleto"])
    word(e / "b.docx", ["Bernardino"])
    usb.append(pen("UM", e))
    ext = Externos(con)
    ext.responder("UM", True, "Um")
    ext.atualizar()
    varrer(con, [str(e)], ext=ext)
    ler(con, ext, _servir_pen_drive_retirado)
    assert [tuple(r) for r in con.execute("SELECT pendente, motivo FROM arquivos")] == [(1, None)] * 2
    usb.clear()
    ext.atualizar()
    # Desligado, não conta como trabalho por fazer nem trava a leitura.
    assert indice.resumo(con)["pendentes"] == 2 and indice.resumo(con, ext.fora())["pendentes"] == 0
    ler(con, ext)
    assert repetir_temporarios(con, ext) == 0
    os.rename(f"{e}-retirado", e)
    usb.append(pen("UM", e))
    ext.atualizar()
    ler(con, ext)
    assert buscar(con, "anacleto")[0] == buscar(con, "bernardino")[0] == 1


def test_tirar_da_busca_nao_deixa_texto_nem_toca_no_pen_drive(con, tmp_path, usb):
    pc, e = _pasta(tmp_path / "pc"), _pasta(tmp_path / "E")
    word(pc / "casa.docx", ["Anacleto"])
    word(e / "sigiloso.docx", ["Bernardinopolis"])
    antes = hashlib.sha256((e / "sigiloso.docx").read_bytes()).digest(), (e / "sigiloso.docx").stat().st_mtime_ns
    usb.append(pen("UM", e))
    ext = Externos(con)
    ext.responder("UM", True, "Um")
    tudo(con, ext, pc)
    ext.responder("UM", False, "Um")
    assert buscar(con, "bernardinopolis")[0] == 0 and buscar(con, "anacleto")[0] == 1 and len(caminhos(con)) == 1
    for f in tmp_path.glob("i.db*"):
        assert b"bernardinop" not in f.read_bytes().lower() and b"sigiloso" not in f.read_bytes().lower(), f.name
    tudo(con, ext, pc)
    assert len(caminhos(con)) == 1 and Externos(con).conhecidos["UM"]["incluir"] is False
    assert (hashlib.sha256((e / "sigiloso.docx").read_bytes()).digest(), (e / "sigiloso.docx").stat().st_mtime_ns) == antes
    assert os.listdir(e) == ["sigiloso.docx"]


def test_fuso_horario_do_fat(con, tmp_path, usb):
    assert mesma_data(1000.0, 1000.0 + 3600, True) and mesma_data(1000.0, 1000.0 - 3 * 3600 + 2, True)
    assert not mesma_data(1000.0, 1000.0 + 3600, False) and not mesma_data(1000.0, 1000.0 + 1800, True)
    assert not mesma_data(1000.0, 1000.0 + 30 * 3600, True)
    e = _pasta(tmp_path / "E")
    word(e / "a.docx", ["Anacleto"])
    usb.append(pen("UM", e, fat=True))
    ext = Externos(con)
    ext.responder("UM", True, "Um")
    tudo(con, ext)
    m = (e / "a.docx").stat().st_mtime + 3600
    os.utime(e / "a.docx", (m, m))
    varrer(con, [str(e)], ext=ext)
    assert indice.resumo(con)["pendentes"] == 0 and buscar(con, "anacleto")[1][0].modificado == (e / "a.docx").stat().st_mtime


def test_pasta_escolhida_dentro_de_um_pen_drive(con, tmp_path, usb):
    """Até a 0.6.0, ela ficava guardada com a letra."""
    docs = _pasta(tmp_path / "E" / "Docs")
    word(docs / "a.docx", ["Anacleto"])
    varrer(con, [str(docs)])
    ler(con, None)
    indice.gravar_config(con, "lugar", str(docs))
    usb.append(pen("UM", tmp_path / "E"))
    ext = Externos(con)
    ext.atualizar()
    lugar = ext.adotar(str(docs))
    assert lugar == os.sep.join(("*UM", "Docs")) == indice.ler_config(con, "lugar") and ext.adotar(lugar) == lugar
    assert varrer(con, [ext.real(lugar)], ext=ext) and indice.resumo(con)["pendentes"] == 0
    assert buscar(con, "anacleto")[1][0].pasta == lugar


def test_processo_completo(tmp_path, usb, monkeypatch):
    """Liga o programa, conecta, responde, retira e conecta de novo, sem percorrer o computador outra vez."""
    pc, e, dados = _pasta(tmp_path / "pc"), _pasta(tmp_path / "E"), _pasta(tmp_path / "dados")
    word(pc / "casa.docx", ["Anacleto"])
    word(e / "a.docx", ["Bernardino"])
    monkeypatch.setattr(indexador, "discos", lambda: [{"id": "1", "raiz": str(pc), "nome": "Disco"}])
    monkeypatch.setattr(indexador, "meus_lugares", lambda: [])
    monkeypatch.setattr(externos, "_CONFERIR", 0)
    monkeypatch.setattr("lara_search.plataforma.baixa_prioridade", lambda: None)
    monkeypatch.setattr(indexador.mp, "parent_process", lambda: SimpleNamespace(is_alive=lambda: True))
    varridas = []
    original = indexador.varrer
    monkeypatch.setattr(indexador, "varrer", lambda con, raizes, *a: varridas.append(list(raizes)) or original(con, raizes, *a))

    def situacao(a):
        return [(d["incluir"], d["raiz"] is not None, d["arquivos"]) for d in a["externos"]]

    passos = [  # (o que esperar, o que fazer então)
        (lambda a: a["total"] == 1 and not a["externos"], lambda: usb.append(pen("UM", e))),
        (lambda a: situacao(a) == [(None, True, 0)], lambda: ("externo", "UM", True, "Azul")),
        (lambda a: situacao(a) == [(True, True, 1)] and a["discos"][-1]["nome"] == "Azul", usb.clear),
        (lambda a: situacao(a) == [(True, False, 1)] and a["total"] == 2 and a["discos"][-1]["fora"], lambda: usb.append(pen("UM", e))),
        (lambda a: situacao(a) == [(True, True, 1)], lambda: ("externo", "UM", False, "Azul")),
        (lambda a: situacao(a) == [(False, True, 0)] and a["total"] == 1, lambda: ("sair",)),
    ]
    fila = []

    class Canal:
        fim = time.time() + 40

        def send(self, a):
            if passos and a["fase"] == "pronto" and passos[0][0](a):
                r = passos.pop(0)[1]()
                if isinstance(r, tuple):
                    fila.append(r)

        def poll(self, tempo=0):
            if not fila and time.time() > self.fim:
                fila.append(("sair",))
            if tempo and not fila:
                time.sleep(0.02)
            return bool(fila)

        def recv(self):
            return fila.pop(0)

    indexador._rodar(str(dados), Canal(), None)
    registro._arquivo = None
    assert not passos
    assert varridas[0] == [str(pc)] and all(v == [str(e)] for v in varridas[1:]) and len(varridas) == 3
