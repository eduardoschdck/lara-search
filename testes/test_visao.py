import hashlib
import os
import time

import pytest

from lara_search.nucleo import indice, visao
from lara_search.nucleo.documento import Documento
from lara_search.nucleo.leitor import Leitor


def fonte(base, nome, q):
    id_ = base.execute("SELECT id FROM arquivos WHERE nome = ?", (nome,)).fetchone()[0]
    return visao.guardada(base, id_, q)


def caminho(base, nome):
    return base.execute("SELECT caminho FROM arquivos WHERE nome = ?", (nome,)).fetchone()[0]


def _doc(texto, q):
    d = Documento()
    d.juntar(texto)
    p = d.preparar()
    return visao.abrir(p["texto"], p["mapa"], q)


def test_ocorrencias_em_ordem():
    f = _doc("João Silva comprou. " + "x " * 300 + "Vendeu João da Silva. " + "y " * 300 + "Só João.", "joão silva")
    assert [f.texto[a:b] for a, b in f.ocorrencias] == ["João Silva", "João da Silva", "João"]
    assert f.primeira == 0


def test_comeca_pela_mesma_que_o_resultado_mostra():
    f = _doc("João sozinho. " + "x " * 300 + "João Silva", "joão silva")
    assert f.ocorrencias[f.primeira] == (f.texto.rindex("João"), len(f.texto) - 1)


def test_sem_ocorrencia_mostra_o_comeco():
    f = _doc("Texto qualquer", "")
    assert f.ocorrencias == [] and f.trecho(None) == (0, len(f.texto))


def test_trecho_com_contexto():
    f = _doc("linha\n" * 5000 + "Fulano\n" + "linha\n" * 5000, "fulano")
    a, b = f.trecho(f.ocorrencias[0])
    assert a < f.ocorrencias[0][0] < b and 1000 < b - a < 10000 and f.texto[a - 1] == "\n"


def test_tabela_com_titulos(base):
    f = fonte(base, "Imóveis.xlsx", "12345")
    t = f.tabela(f.ocorrencias[0])
    assert t.titulos[:2] == ["Matrícula", "Bairro"] and t.aba == "Lista"
    linhas = {n: celulas for n, celulas in t.linhas}
    assert linhas[40][:2] == ["12345", "Centro"] and 32 in linhas and 1 not in linhas
    assert t.atual == (40, 0) and (40, 0) in t.marcadas


def test_tabela_sem_titulo_usa_a_letra():
    d = Documento(unidade="celula", abas=["A"])
    for i in range(1, 4):
        for j in (2, 3):
            d.juntar(f"{i}{j}77", 0, i, j, " | ")
    p = d.preparar()
    f = visao.abrir(p["texto"], p["mapa"], "2277")
    assert f.tabela(f.ocorrencias[0]).titulos == ["B", "C"]


def test_pagina_do_pdf_com_marcas(base):
    f = fonte(base, "Escritura.pdf", "outorgante")
    assert f.lugar(f.ocorrencias[0])[0] == 3
    p = visao.desenhar_pagina(caminho(base, "Escritura.pdf"), 3, "outorgante", 800)
    assert p["largura"] == 800 and len(p["dados"]) == p["passo"] * p["altura"]
    assert len(p["marcas"]) == 1
    x, y, w, h = p["marcas"][0][0]
    assert 0 < x < 800 and 0 < y < p["altura"] and w > 20 and h > 5
    # Dentro da marca há letra escura; logo ao lado do papel, não.
    escuros = [c for lin in range(int(y), int(y + h)) for c in p["dados"][lin * p["passo"] + int(x) * 3 : lin * p["passo"] + int(x + w) * 3] if c < 100]
    assert escuros


def test_pagina_gigante_nao_estoura_a_memoria(base, monkeypatch):
    monkeypatch.setattr(visao, "MAX_PIXELS", 10_000)
    p = visao.desenhar_pagina(caminho(base, "Escritura.pdf"), 1, "x", 5000)
    assert p["largura"] * p["altura"] <= 11_000


def _pedir(pedido, servir=visao.servir, limite=20):
    l = Leitor(limite, servir)
    try:
        l.pedir(1, pedido)
        while (r := l.receber()) is None:
            time.sleep(0.02)
        return r
    finally:
        l.encerrar()


def test_processo_separado_nao_altera_o_arquivo(base):
    c = caminho(base, "Contrato de compra.docx")
    antes = hashlib.sha256(open(c, "rb").read()).digest(), os.stat(c).st_mtime_ns
    estado, dados = _pedir(("ler", c, None))
    assert estado == "ok" and visao.abrir(dados["texto"], dados["mapa"], "benedita").ocorrencias
    assert _pedir(("pagina", caminho(base, "Escritura.pdf"), (1, "x", 300)))[0] == "ok"
    assert (hashlib.sha256(open(c, "rb").read()).digest(), os.stat(c).st_mtime_ns) == antes


def test_original_indisponivel(base, tmp_path):
    assert _pedir(("ler", str(tmp_path / "nada.docx"), None)) == ("erro", "sumiu")
    assert _pedir(("ler", caminho(base, "Com senha.docx"), None)) == ("erro", "senha")
    assert _pedir(("pagina", caminho(base, "Danificado.pdf"), (1, "x", 300))) == ("erro", "corrompido")


def _servir_que_trava(canal):
    canal.recv()
    time.sleep(60)


def test_original_que_trava_tem_tempo_limite():
    assert _pedir(("ler", "x", None), _servir_que_trava, 1) == ("erro", "tempo")
