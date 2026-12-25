import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from lara_search.nucleo import indice
from lara_search.nucleo.documento import Documento
from lara_search.tela import textos
from lara_search.tela.cartao import Cartao
from lara_search.tela.janela import POR_VEZ, Janela


class _IndexadorFalso:
    andamento = {"fase": "pronto", "pasta": None, "onde": "", "discos": [{"id": "1", "raiz": "/", "nome": "Dados (D:)"}], "total": 40, "pendentes": 0, "erros": 0, "escaneados": 0,
                 "paginas": 0, "paginas_faltam": 0}

    def conferir(self):
        return self.andamento

    def atualizar(self):
        pass

    def encerrar(self):
        pass


@pytest.fixture
def janela(tmp_path):
    app = QApplication.instance() or QApplication([])
    con = indice.abrir(tmp_path / "i.db")
    for i in range(40):
        con.execute("INSERT INTO arquivos (id, caminho, nome, pasta, tipo, tamanho, modificado, criado, criado_sistema) "
                    "VALUES (?, ?, ?, '/x', ?, 1, ?, 0, 0)", (i + 1, f"/x/{i}", f"{i}.pdf", "pdf" if i else "word", i))
        d = Documento()
        d.juntar("Fulano <b>Fictício</b>")
        indice.gravar_leitura(con, i + 1, f"{i}.pdf", d.preparar())
    con.commit()
    con.close()
    j = Janela(tmp_path / "i.db", _IndexadorFalso())
    j.show()

    def esperar(condicao):
        fim = time.time() + 10
        while time.time() < fim and not condicao():
            app.processEvents()
            time.sleep(0.01)
        assert condicao()

    j.esperar = esperar
    j.cartoes = lambda: len(j.rolagem.widget().findChildren(Cartao))
    yield j
    j.close()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_busca_mostrar_mais_e_filtro(janela):
    janela.campo.setText("fulano")
    janela.procurar()
    janela.esperar(lambda: janela.cartoes() == POR_VEZ)
    assert janela.total.text() == "40 arquivos encontrados"
    janela.esperar(janela.mais.isVisible)
    janela.mais.click()
    janela.esperar(lambda: janela.cartoes() == 40 and not janela.mais.isVisible())
    janela.tipo.setCurrentIndex(1)
    janela.esperar(lambda: janela.total.text() == "1 arquivo encontrado")
    janela.limpar.click()
    janela.esperar(lambda: janela.total.text() == "40 arquivos encontrados")


def test_so_vale_a_ultima_busca(janela):
    for q in ("fulano", "ninguem", "fulano", "inexistente"):
        janela.campo.setText(q)
        janela.procurar()
    janela.esperar(lambda: janela.total.text() == "Nenhum arquivo encontrado")
    assert not hasattr(janela, "lista") or janela.cartoes() == 0


DISCOS = [
    {"id": "1", "raiz": "C:\\", "nome": "Disco local (C:)"}, {"id": "2", "raiz": "D:\\", "nome": "Dados (D:)"},
    {"id": "3", "raiz": "C:\\Fotos\\", "nome": "Fotos"},
]


@pytest.mark.parametrize("pasta, esperado", [
    ("D:\\Contratos\\2024", "Dados (D:) › Contratos › 2024"),
    ("D:\\", "Dados (D:)"),
    ("C:\\Fotos\\Praia", "Fotos › Praia"),
    ("C:\\Users\\jose\\Documents\\Casa", "Disco local (C:) › Usuários › jose › Documentos › Casa"),
    ("C:\\Users\\jose\\OneDrive\\Desktop", "Disco local (C:) › Usuários › jose › OneDrive › Área de Trabalho"),
    ("E:\\Outro", "E: › Outro"),
])
def test_onde_esta(pasta, esperado):
    assert textos.lugar(pasta, DISCOS) == esperado


def test_mostra_onde_esta_lendo(janela):
    from PySide6.QtWidgets import QLabel

    a = {**_IndexadorFalso.andamento, "fase": "lendo", "pendentes": 10, "onde": "/Contratos/Casa"}
    janela._indexador.andamento = {**a, "fase": "procurando"}
    janela._andamento()
    assert janela.progresso.isVisible() and janela.barra_progresso.maximum() == 0  # ainda sem total
    janela._indexador.andamento = a
    janela._andamento()
    assert janela.fase.text() == "Ainda lendo os arquivos: 30 de 40 (75%)" and janela.barra_progresso.value() == 75
    assert janela.lendo.toolTip() == "Agora em: Dados (D:) › Contratos › Casa"
    assert not janela.concluido.isVisible()
    janela.campo.setText("fulano")
    janela.procurar()
    janela.esperar(lambda: janela.cartoes() == POR_VEZ)
    assert janela.total.text() == "40 arquivos encontrados até agora"
    assert "Onde está: Dados (D:) › x" in [r.text() for r in janela.lista.findChildren(QLabel)]
    janela._indexador.andamento = {**a, "fase": "pronto", "pendentes": 0}
    janela._andamento()
    assert not janela.progresso.isVisible() and janela.concluido.isVisible() and janela.de_novo.isVisible()
    assert janela.texto_concluido.text() == "Pronto! A leitura terminou. 40 arquivos na busca."
    assert janela.onde.toolTip() == "Procura em: Dados (D:)"
    janela.de_novo.click()
    janela.esperar(lambda: janela.total.text() == "40 arquivos encontrados")
    janela._andamento()
    assert not janela.concluido.isVisible()  # avisa uma vez só


def test_sem_nada_novo_nao_avisa(janela):
    janela._andamento()
    assert not janela.progresso.isVisible() and not janela.concluido.isVisible()
    janela.atualizar.trigger()
    janela._andamento()
    assert janela.concluido.isVisible()


def test_nome_do_arquivo_e_ordem(janela):
    janela.nome.setText("7")
    janela.procurar()  # só o nome, com o outro campo em branco
    janela.esperar(lambda: janela.total.text() == "1 arquivo encontrado")
    janela.nome.setText("")
    janela.campo.setText("fulano")
    janela.ordem.setCurrentIndex(janela.ordem.findData("nome_za"))
    janela.procurar()
    janela.esperar(lambda: janela.total.text() == "40 arquivos encontrados" and janela.cartoes() == POR_VEZ)
    janela.campo.setText("")
    janela.procurar()
    assert janela._ultima is None


@pytest.fixture
def janela_cheia(janela, base, tmp_path_factory):
    """A janela com o índice dos arquivos fictícios."""
    janela._banco = janela._buscador._banco = tmp_path_factory.mktemp("cheia") / "i.db"
    import sqlite3

    destino = sqlite3.connect(janela._banco)
    base.backup(destino)
    destino.close()
    janela._contagem = None
    janela._andamento()
    return janela


def test_ficha_na_tela(janela_cheia):
    from PySide6.QtWidgets import QLabel, QPushButton

    j = janela_cheia
    j.campo.setText("joão")
    j.procurar()
    j.esperar(lambda: "encontrado" in j.total.text())
    assert not j.botao_ficha.isVisible()
    j.campo.setText("123.456.789-09")
    j.procurar()
    j.esperar(j.botao_ficha.isVisible)
    assert j.botao_ficha.text() == "Ver ficha: CPF 123.456.789-09"
    j.botao_ficha.click()
    f = j._janela_ficha
    j.esperar(lambda: len(f.findChildren(Cartao)) == 8)
    assert any(r.text().startswith("João Pereira da Silva") for r in f.findChildren(QLabel))
    next(b for b in f.findChildren(QPushButton) if b.text().startswith("Matrícula 12.345")).click()
    j.esperar(lambda: j._janela_ficha is not f and len(j._janela_ficha.findChildren(Cartao)) == 6)
    j._janela_ficha.close()
    assert j._janela_ficha is None


def test_ver_no_mapa(janela_cheia, monkeypatch):
    from lara_search.tela import janela as modulo

    abertos, enderecos = [], []
    monkeypatch.setattr(modulo, "abrir_mapa", lambda p: abertos.append(open(p, encoding="utf-8").read()) or len(abertos) == 1)
    monkeypatch.setattr(modulo.QDesktopServices, "openUrl", lambda u: enderecos.append(u.toString()))
    con = indice.abrir(janela_cheia._banco, leitura=True)
    r = next(r for r in indice.buscar(con, "sitio pereira")[1])
    con.close()
    janela_cheia._ver_no_mapa(r)
    assert "Polygon" in abertos[0] and not enderecos
    janela_cheia._ver_no_mapa(r)  # sem programa instalado: só a coordenada, sem nome nem matrícula
    assert enderecos == ["https://www.google.com/maps/search/?api=1&query=-27.55,-48.45"]


def test_vencimentos_na_tela(janela_cheia):
    from lara_search.tela.vencimentos import JanelaVencimentos

    assert janela_cheia.vencimentos.text() == "Vencimentos (2)"
    d = JanelaVencimentos(janela_cheia, janela_cheia._banco, [])
    assert d.tabela.rowCount() == 2 and d.tabela.item(0, 1).text() == "faltam 5 dias"
    assert d.tabela.item(1, 1).text() == "faltam 10 dias (calculada)"
    abertos = []
    d.abrir.connect(abertos.append)
    d._dos_arquivos[0].click()
    assert abertos and abertos[0].endswith("Seguros.xlsx")
    d.periodo.setCurrentIndex(3)
    assert d.tabela.rowCount() == 0 and not d._dos_arquivos[0].isEnabled()
    d.periodo.setCurrentIndex(5)
    assert d.tabela.rowCount() == 4
    d.close()


def test_progresso_dos_escaneados():
    a = {"fase": "lendo", "total": 10, "pendentes": 0, "paginas": 200, "paginas_faltam": 150, "onde": ""}
    assert textos.trabalhando(a) and textos.porcentagem(a) == 25
    assert textos.progresso(a).startswith("Lendo os documentos escaneados e as fotos: 50 de 200 (25%)")


@pytest.mark.parametrize("motivo", ["em_uso", "sumiu", "nuvem"])
def test_avisa_que_o_texto_pode_estar_desatualizado(janela, motivo):
    from PySide6.QtWidgets import QLabel

    con = indice.abrir(janela._banco)
    indice.gravar_erro(con, 1, "0.pdf", motivo)
    con.commit()
    con.close()
    janela.campo.setText("fulano")
    janela.tipo.setCurrentIndex(1)
    janela.procurar()
    janela.esperar(lambda: janela.total.text() == "1 arquivo encontrado" and janela.cartoes() == 1)
    avisos = [r.text() for r in janela.lista.findChildren(QLabel) if r.objectName() == "aviso"]
    assert len(avisos) == 1 and "pode estar desatualizado" in avisos[0] and "tentar" in avisos[0]


def _mensagem(j):
    r = j.rolagem.widget()
    return r.text() if r.objectName() == "mensagem" else ""


def test_explica_o_cpf_incompleto(janela_cheia):
    j = janela_cheia
    j.campo.setText("123.456.789")
    j.procurar()
    j.esperar(lambda: j.total.text() == "Nenhum arquivo encontrado")
    assert "O CPF tem 11 números, e foram digitados 9" in _mensagem(j) and "número inteiro" in _mensagem(j)
    j.campo.setText("cnpj 11.222.333")
    j.tipo.setCurrentIndex(1)  # nem com filtro ligado a explicação some
    j.procurar()
    j.esperar(lambda: "CNPJ tem 14" in _mensagem(j))
    j.tipo.setCurrentIndex(0)
    j.campo.setText("1234567")  # pode ser CPF, CNPJ ou outro número qualquer
    j.procurar()
    j.esperar(lambda: "Se for um CPF" in _mensagem(j))
    assert "número inteiro" in _mensagem(j)
    j.campo.setText("zzzz")
    j.procurar()
    j.esperar(lambda: "escrito certo" in _mensagem(j))


def test_avisa_mesmo_quando_ha_resultados(janela_cheia):
    j = janela_cheia
    j.campo.setText("cpf 12345")  # acha a matrícula 12.345
    j.procurar()
    j.esperar(lambda: j.cartoes() > 0)
    assert j.numero_incompleto.isVisible() and "O CPF tem 11 números, e foram digitados 5" in j.numero_incompleto.text()
    j.campo.setText("joão")
    j.procurar()
    j.esperar(lambda: j.cartoes() > 0 and not j.numero_incompleto.isVisible())


def _botao(raiz, texto):
    from PySide6.QtWidgets import QPushButton

    return next(b for b in raiz.findChildren(QPushButton) if b.text() == texto)


def _acoes(botao):
    return {a.text(): a for a in botao.menu().actions() if a.isVisible()}


def test_copiar_arquivo(janela, tmp_path):
    original = tmp_path / "Recibo fictício 1ª via.docx"
    original.write_bytes(b"conteudo")
    antes = original.stat().st_mtime_ns
    con = indice.abrir(janela._banco)
    con.execute("UPDATE arquivos SET caminho = ? WHERE id = 1", (str(original),))
    con.commit()
    con.close()
    janela.campo.setText("fulano")
    janela.tipo.setCurrentIndex(1)
    janela.procurar()
    janela.esperar(lambda: janela.total.text() == "1 arquivo encontrado" and janela.cartoes() == 1)
    _botao(janela.lista, "Copiar arquivo").click()
    dados = QApplication.clipboard().mimeData()
    assert [os.path.normpath(u.toLocalFile()) for u in dados.urls()] == [str(original)]
    assert janela.balao.isVisible() and janela.balao.text() == "Copiado. Agora cole onde quiser"
    assert original.read_bytes() == b"conteudo" and original.stat().st_mtime_ns == antes


def test_copiar_arquivo_que_sumiu(janela, monkeypatch):
    avisos = []
    monkeypatch.setattr(janela, "_avisar", avisos.append)
    QApplication.clipboard().setText("antes")
    janela._copiar("/nao/existe.docx")
    assert "não está mais no lugar" in avisos[0] and QApplication.clipboard().text() == "antes" and not janela.balao.isVisible()


def test_botoes_do_resultado(janela_cheia):
    from PySide6.QtWidgets import QPushButton

    j = janela_cheia

    def botoes(c):
        return [b.text() for b in c.findChildren(QPushButton)]

    j.campo.setText("sitio pereira")
    j.procurar()
    j.esperar(lambda: j.cartoes() > 0)
    assert botoes(j.lista.findChildren(Cartao)[0]) == ["Ver", "Abrir", "Copiar arquivo", "Mostrar na pasta", "Ver no mapa"]
    j.campo.setText("benedita")
    j.procurar()
    j.esperar(lambda: j.total.text() == "1 arquivo encontrado" and j.cartoes() == 1)
    c = j.lista.findChildren(Cartao)[0]
    assert botoes(c) == ["Ver", "Abrir", "Copiar arquivo", "Mostrar na pasta"]
    pedidos = []
    c.mostrar.disconnect()
    c.mostrar.connect(pedidos.append)
    _botao(c, "Mostrar na pasta").click()
    assert len(pedidos) == 1


def test_voce_quis_dizer(janela):
    con = indice.abrir(janela._banco)
    for i, t in ((1, "Luis Sousa"), (2, "Luiz Souza"), (3, "Luiz Souza")):
        d = Documento()
        d.juntar(t)
        indice.gravar_leitura(con, i, f"{i}.pdf", d.preparar())
    con.commit()
    con.close()
    janela.campo.setText("luis sousa")
    janela.procurar()
    janela.esperar(janela.sugestoes.isVisible)
    assert janela.total.text() == "1 arquivo encontrado" and janela.cartoes() == 1  # as sugestões não entram na lista
    _botao(janela.sugestoes, "Luiz Souza (2 arquivos)").click()
    assert janela.campo.text() == "Luiz Souza" and not janela.sugestoes.isVisible()
    janela.esperar(lambda: janela.total.text() == "2 arquivos encontrados")
    janela.campo.setText("fulano")  # muitos resultados: não incomoda
    janela.procurar()
    janela.esperar(lambda: janela.cartoes() == POR_VEZ)
    assert not janela.sugestoes.isVisible()
    janela.campo.setText("fulamo")  # nenhum resultado
    janela.procurar()
    janela.esperar(janela.sugestoes.isVisible)
    assert janela.total.text() == "Nenhum arquivo encontrado"


def _ver(j, q, nome):
    j.campo.setText(q)
    j.procurar()
    j.esperar(lambda: j.cartoes() > 0 and any(r.text() == nome for r in j.lista.findChildren(_QLabel()) if r.objectName() == "nome"))
    c = next(c for c in j.lista.findChildren(Cartao) if any(r.text() == nome for r in c.findChildren(_QLabel())))
    _botao(c, "Ver").click()
    return j._janela_ver


def _QLabel():
    from PySide6.QtWidgets import QLabel

    return QLabel


def test_ver_word(janela_cheia):
    v = _ver(janela_cheia, "benedita", "Contrato de compra.docx")
    janela_cheia.esperar(lambda: v.fonte is not None and v._leitor and not v._leitor.tarefa and not v._relogio.isActive())
    assert v.meio.currentWidget() is v.texto and "Benedita" in v.texto.toPlainText() and not v.aviso.isVisible()
    s = [m.cursor.selectedText() for m in v.texto.extraSelections()]
    assert "Benedita" in s
    v.close()
    assert janela_cheia._janela_ver is None


def test_ver_planilha_com_anterior_e_proximo(janela_cheia):
    v = _ver(janela_cheia, "123.456.789-09", "Clientes.xlsx")
    janela_cheia.esperar(lambda: v.fonte is not None and v.meio.currentWidget() is v.tabela)
    total = len(v.fonte.ocorrencias)
    assert v.contador.text() == f"{v.n + 1} de {total}" and v.onde.text().startswith("Aba ")
    while v.proximo.isEnabled():
        v.proximo.click()
    assert v.contador.text() == f"{total} de {total}"
    v.close()


def test_ver_pdf_mostra_a_pagina(janela_cheia):
    v = _ver(janela_cheia, "outorgante", "Escritura.pdf")
    janela_cheia.esperar(lambda: v.meio.currentWidget() is v.pagina)
    assert v._pagina[0] == 3 and v.onde.text() == "Página 3" and v._pagina[2] and not v.texto_escaneado.isVisible()
    assert not v.imagem.pixmap().isNull()
    v.close()


def test_ver_escaneado_mostra_a_imagem_e_o_texto(janela_cheia):
    v = _ver(janela_cheia, "osvaldo escaneado", "Documento escaneado.pdf")
    janela_cheia.esperar(lambda: v.meio.currentWidget() is v.pagina)
    assert v.texto_escaneado.isVisible() and "Osvaldo" in v.texto_escaneado.toPlainText()
    v.close()


def test_ver_sem_o_original_usa_o_texto_guardado(janela_cheia):
    con = indice.abrir(janela_cheia._banco)
    con.execute("UPDATE arquivos SET caminho = '/sumiu/' || nome")
    con.commit()
    con.close()
    v = _ver(janela_cheia, "outorgante", "Escritura.pdf")
    janela_cheia.esperar(v.aviso.isVisible)
    assert "texto guardado" in v.aviso.text() and "não está mais no lugar" in v.aviso.text()
    assert v.meio.currentWidget() is v.texto and "outorgante" in v.texto.toPlainText().lower()
    v.close()
    v = _ver(janela_cheia, "senha", "Com senha.docx")  # nunca foi lido
    janela_cheia.esperar(lambda: "Não foi possível" in v.espera.text())
    v.close()


def _servir_que_trava(canal):
    canal.recv()
    time.sleep(60)


def test_ver_original_que_trava(janela_cheia):
    from lara_search.tela.ver import JanelaVer

    con = indice.abrir(janela_cheia._banco, leitura=True)
    r = indice.buscar(con, "outorgante")[1][0]
    con.close()
    v = janela_cheia._janela_ver = JanelaVer(janela_cheia, r, "outorgante", servir=_servir_que_trava, tempo_limite=1)
    v.preparar.connect(lambda dados: janela_cheia._pedir_visao.emit(v, dados))
    v.finished.connect(lambda: janela_cheia._fechou_ver(v))
    v.open()
    v.comecar()
    janela_cheia.esperar(v.aviso.isVisible)
    assert "demorou demais" in v.aviso.text() and v.texto.toPlainText()
    v.close()


def test_ver_pela_ficha(janela_cheia):
    j = janela_cheia
    j.campo.setText("123.456.789-09")
    j.procurar()
    j.esperar(j.botao_ficha.isVisible)
    j.botao_ficha.click()
    j.esperar(lambda: j._janela_ficha.findChildren(Cartao))
    _botao(j._janela_ficha.findChildren(Cartao)[0], "Ver").click()
    v = j._janela_ver
    j.esperar(lambda: v.fonte is not None)
    assert v.parent() is j._janela_ficha and v.fonte.ocorrencias
    v.close()
    j._janela_ficha.close()


def test_preciso_de_ajuda(janela, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from lara_search.tela import ajuda, janela as modulo

    abertas = []
    monkeypatch.setattr(ajuda.JanelaAjuda, "exec", lambda self: abertas.append(self))
    monkeypatch.setattr(ajuda.JanelaAjuda, "deleteLater", lambda self: None)
    assert list(_acoes(janela.mais_opcoes))[:1] == ["Atualizar agora"]
    _acoes(janela.mais_opcoes)["Preciso de ajuda"].trigger()
    d = abertas[0]
    assert "Arquivos na busca: 40" in d.texto.toPlainText() and "fulano" not in d.texto.toPlainText().lower()
    destino = tmp_path / "saida.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: ("", ""))
    d.salvar.click()
    assert not destino.exists()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(destino), ""))
    d.salvar.click()
    assert destino.read_text("utf-8") == d.texto.toPlainText()
    d.close()


def test_nao_lidos_fica_no_mais(janela):
    assert not janela.nao_lidos.isVisible()
    janela._indexador.andamento = {**_IndexadorFalso.andamento, "erros": 7}
    janela._andamento()
    assert "Arquivos não lidos (7)" in _acoes(janela.mais_opcoes)
