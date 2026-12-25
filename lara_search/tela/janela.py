"""Janela principal."""

import datetime as dt
import os
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QDate, QMimeData, QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDateEdit, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..nucleo import diagnostico, externos, ficha, indice, mapas, registro, sugestao, visao
from ..nucleo.consulta import incompleto, interpretar
from ..nucleo.indice import Filtro
from ..plataforma import abrir_arquivo, abrir_mapa, mostrar_na_pasta
from . import textos
from .ajuda import JanelaAjuda
from .balao import Balao
from .bandeja import Bandeja
from .cartao import Cartao
from .ficha import JanelaFicha
from .externos import JanelaExternos, PerguntaExterno
from .ver import JanelaVer
from .vencimentos import PERIODOS, JanelaVencimentos, intervalo

POR_VEZ = 30
PEDIDO_MOSTRAR = "mostrar"  # arquivo vazio criado por quem tenta abrir o programa de novo


class _UmaLinha(QLabel):
    """Texto de uma linha só. Se não couber, encurta no meio e mostra inteiro ao passar o mouse."""

    def __init__(self, nome=""):
        super().__init__(objectName=nome)
        self._inteiro = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def mostrar(self, texto):
        self._inteiro = texto
        self.setToolTip(texto)
        self._encurtar()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._encurtar()

    def _encurtar(self):
        self.setText(self.fontMetrics().elidedText(self._inteiro, Qt.TextElideMode.ElideMiddle, self.width()))


class _Buscador(QObject):
    """Faz a busca fora da tela, para a janela nunca parar."""

    pronto = Signal(int, int, list, bool, bool)  # pedido, total, resultados, continuação, fim
    falhou = Signal(int)
    ha_ficha = Signal(int, object, int)  # pedido, de quem, quantos arquivos
    ha_sugestao = Signal(int, list)  # pedido, [(texto, quantos arquivos)]
    visao_pronta = Signal(object, object, bool)  # janela, conteúdo (ou None), se veio do original
    ficha_pronta = Signal(object, object)  # de quem, ficha (ou None se falhou)

    def __init__(self, banco):
        super().__init__()
        self._banco = banco
        self._con = None
        self.atual = 0  # último pedido da tela; os anteriores são abandonados
        self.ficha_atual = None

    @Slot(int, str, object, int)
    def buscar(self, pedido, texto, filtro, pular):
        if pedido != self.atual:
            return
        try:
            if self._con is None:
                self._con = indice.abrir(self._banco, leitura=True)
            total, resultados = indice.buscar_aos_poucos(self._con, texto, filtro, POR_VEZ, pular)
            lote, continua, desde = [], pular > 0, time.monotonic()
            for r in resultados:
                if pedido != self.atual:
                    return
                lote.append(r)
                if time.monotonic() - desde > 0.25:
                    self.pronto.emit(pedido, total, lote, continua, False)
                    lote, continua, desde = [], True, time.monotonic()
            self.pronto.emit(pedido, total, lote, continua, True)
            if not pular and (alvo := ficha.identificar(texto)) and (n := ficha.quantos(self._con, alvo)):
                self.ha_ficha.emit(pedido, alvo, n)
            # Só depois de entregar os resultados, para a busca nunca esperar por isto.
            if not pular and texto and total <= sugestao.POUCOS:
                if achadas := sugestao.sugerir(self._con, texto, filtro, lambda: pedido != self.atual):
                    self.ha_sugestao.emit(pedido, achadas)
        except Exception as e:
            registro.excecao("busca", e)
            self.falhou.emit(pedido)

    @Slot(object, object)
    def preparar_visao(self, janela, dados):
        fonte = None
        try:
            if self._con is None:
                self._con = indice.abrir(self._banco, leitura=True)
            if dados is None:
                fonte = visao.guardada(self._con, janela.r.id, janela.digitado)
            else:
                fonte = visao.abrir(dados["texto"], dados["mapa"], janela.digitado)
        except Exception as e:
            registro.excecao("ver", e)
        self.visao_pronta.emit(janela, fonte, dados is not None)

    @Slot(object)
    def montar_ficha(self, alvo):
        try:
            if self._con is None:
                self._con = indice.abrir(self._banco, leitura=True)
            f = ficha.montar(self._con, alvo, lambda: self.ficha_atual != alvo)
            self.ficha_pronta.emit(alvo, f)
        except Exception as e:
            registro.excecao("ficha", e)
            self.ficha_pronta.emit(alvo, None)


class Janela(QMainWindow):
    _pedir = Signal(int, str, object, int)
    _pedir_ficha = Signal(object)
    _pedir_visao = Signal(object, object)

    def __init__(self, banco, indexador, escondido=False):
        super().__init__()
        self._de_verdade = False  # pediu para fechar o programa, e não só a janela
        self._banco, self._indexador = banco, indexador
        self._pedido = self._mostrados = 0
        self._ultima = None
        self._estado_atual = indexador.andamento
        self._avisar_fim = False  # houve leitura desde o último aviso de conclusão
        self.setWindowTitle("Lara Search")
        self.resize(980, 760)
        self.bandeja = Bandeja(self, Path(banco).parent, escondido)
        self.setMinimumSize(720, 520)
        self._montar()

        self._linha = QThread(self)
        self._buscador = _Buscador(banco)
        self._buscador.moveToThread(self._linha)
        self._pedir.connect(self._buscador.buscar)
        self._buscador.pronto.connect(self._chegou)
        self._buscador.falhou.connect(self._falhou)
        self._buscador.ha_ficha.connect(self._ha_ficha)
        self._buscador.ha_sugestao.connect(self._ha_sugestao)
        self._pedir_ficha.connect(self._buscador.montar_ficha)
        self._buscador.ficha_pronta.connect(self._ficha_pronta)
        self._pedir_visao.connect(self._buscador.preparar_visao)
        self._buscador.visao_pronta.connect(self._visao_pronta)
        self._janela_ficha = self._janela_ver = self._janela_externos = None
        self._perguntados: set[str] = set()  # pen drives já mostrados desde que foram conectados
        self._ligados = None
        self._linha.start()

        self._relogio = QTimer(self)
        self._relogio.timeout.connect(self._andamento)
        self._relogio.start(1000)
        self._andamento()

    # ---------- montagem ----------

    def _combo(self, itens, nome):
        c = QComboBox()
        c.setAccessibleName(nome)
        for texto, valor in itens:
            c.addItem(texto, valor)
        return c

    def _montar(self):
        centro = QWidget()
        self.setCentralWidget(centro)
        v = QVBoxLayout(centro)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        topo = QWidget(objectName="topo")
        t = QVBoxLayout(topo)
        t.setContentsMargins(20, 18, 20, 14)
        t.setSpacing(12)
        linha = QGridLayout()
        linha.setHorizontalSpacing(12)
        linha.setVerticalSpacing(8)
        self.campo = QLineEdit(placeholderText="Digite um nome, CPF, CNPJ, matrícula ou outra palavra")
        self.campo.setAccessibleName("O que procurar")
        self.campo.setClearButtonEnabled(True)
        self.campo.returnPressed.connect(self.procurar)
        botao = QPushButton("Buscar", objectName="principal")
        botao.clicked.connect(self.procurar)
        self.nome = QLineEdit(placeholderText="Opcional: pode deixar em branco", objectName="menor")
        self.nome.setAccessibleName("Nome do arquivo, opcional")
        self.nome.setClearButtonEnabled(True)
        self.nome.returnPressed.connect(self.procurar)
        linha.addWidget(QLabel("O que procurar"), 0, 0)
        linha.addWidget(self.campo, 0, 1)
        linha.addWidget(botao, 0, 2)
        linha.addWidget(QLabel("Nome do arquivo"), 1, 0)
        linha.addWidget(self.nome, 1, 1)
        self.vencimentos = QPushButton("Vencimentos")
        self.vencimentos.clicked.connect(self._mostrar_vencimentos)
        self._contagem = None
        linha.addWidget(self.vencimentos, 1, 2)
        linha.setColumnStretch(1, 1)
        t.addLayout(linha)

        filtros = QHBoxLayout()
        filtros.setSpacing(8)
        self.campo_data = self._combo([("Modificado em", "modificado"), ("Criado em", "criado")], "Qual data usar")
        self.quando = self._combo(
            [("Qualquer data", ""), ("Últimos 30 dias", "30dias"), ("Este ano", "este_ano"),
             ("Escolher o ano", "ano"), ("Escolher o intervalo", "intervalo")], "Período")
        ano = dt.date.today().year
        self.ano = self._combo([(str(a), a) for a in range(ano, 1989, -1)], "Ano")
        hoje = QDate.currentDate()
        self.de, self.ate = QDateEdit(hoje.addYears(-1)), QDateEdit(hoje)
        for d, nome in ((self.de, "Data inicial"), (self.ate, "Data final")):
            d.setCalendarPopup(True)
            d.setDisplayFormat("dd/MM/yyyy")
            d.setAccessibleName(nome)
        self.ate_rotulo = QLabel("até")
        self.tipo = self._combo(
            [("Todos os tipos", None), ("Word", "word"), ("Excel", "excel"), ("PDF", "pdf"), ("PowerPoint", "slides"), ("Texto simples", "texto"), ("Mapas", "mapa"), ("Fotos", "foto")], "Tipo de arquivo")
        self.limpar = QPushButton("Limpar filtros")
        for w in (self.campo_data, self.quando, self.ano, self.de, self.ate_rotulo, self.ate, self.tipo, self.limpar):
            filtros.addWidget(w)
        filtros.addStretch()
        t.addLayout(filtros)
        v.addWidget(topo)

        self._montar_progresso(v)

        barra = QWidget(objectName="barra")
        b = QHBoxLayout(barra)
        b.setContentsMargins(20, 10, 20, 10)
        self.total = QLabel("", objectName="total")
        self.ordem = self._combo(
            [("Mais relevantes primeiro", "relevancia"), ("Mais recentes primeiro", "recentes"),
             ("Mais antigos primeiro", "antigos"), ("Nome, de A a Z", "nome_az"), ("Nome, de Z a A", "nome_za")], "Ordem")
        b.addWidget(self.total)
        self.botao_ficha = QPushButton("", objectName="destaque")
        self.botao_ficha.clicked.connect(lambda: self._abrir_ficha(self._alvo))
        self.botao_ficha.hide()
        b.addSpacing(12)
        b.addWidget(self.botao_ficha)
        b.addStretch()
        b.addWidget(self.ordem)
        self.barra = barra
        v.addWidget(barra)

        self.sugestoes = QWidget()
        self._linha_sugestoes = QHBoxLayout(self.sugestoes)
        self._linha_sugestoes.setContentsMargins(20, 0, 20, 10)
        self.sugestoes.hide()
        v.addWidget(self.sugestoes)

        self.numero_incompleto = QLabel("", objectName="aviso")
        self.numero_incompleto.setWordWrap(True)
        faixa = QHBoxLayout()
        faixa.setContentsMargins(20, 0, 20, 0)
        faixa.addWidget(self.numero_incompleto)
        self.numero_incompleto.hide()
        v.addLayout(faixa)

        self.rolagem = QScrollArea(widgetResizable=True)
        self.rolagem.setFrameShape(QScrollArea.Shape.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v.addWidget(self.rolagem, 1)

        rodape = QWidget(objectName="rodape")
        r = QHBoxLayout(rodape)
        r.setContentsMargins(20, 10, 20, 10)
        self.estado = _UmaLinha()
        self.onde = _UmaLinha("detalhe")
        textos_rodape = QVBoxLayout()
        textos_rodape.setSpacing(2)
        textos_rodape.addWidget(self.estado)
        textos_rodape.addWidget(self.onde)
        escolher = QPushButton("Onde procurar")
        menu = QMenu(escolher)
        menu.addAction("No computador inteiro", self._computador_inteiro)
        menu.addAction("Só em uma pasta…", self._escolher_pasta)
        menu.addSeparator()
        menu.addAction("Pen drives e HDs externos…", self._mostrar_externos)
        self.onde_procurar = escolher
        escolher.setMenu(menu)
        r.addLayout(textos_rodape, 1)
        mais = self.mais_opcoes = QPushButton("Mais")
        mais.setAccessibleName("Mais opções do programa")
        menu = QMenu(mais)
        self.atualizar = menu.addAction("Atualizar agora", self._atualizar_agora)
        self.nao_lidos = menu.addAction("Arquivos não lidos", self._mostrar_nao_lidos)
        self.inicio = menu.addAction("Iniciar com o Windows")
        self.inicio.setCheckable(True)
        self.inicio.triggered.connect(self.bandeja.mudar)
        menu.addAction("Preciso de ajuda", self._ajuda)
        self.fechar_mesmo = menu.addAction("Fechar de verdade", self.fechar_de_verdade)
        menu.aboutToShow.connect(self._ajustar_mais)
        self._ajustar_mais()
        mais.setMenu(menu)
        for w in (escolher, mais):
            r.addWidget(w)
        v.addWidget(rodape)

        self.quando.currentIndexChanged.connect(self._ajustar_datas)
        self.limpar.clicked.connect(self._limpar_filtros)
        for c in (self.campo_data, self.quando, self.ano, self.tipo, self.ordem):
            c.currentIndexChanged.connect(self._refazer)
        self.de.dateChanged.connect(self._refazer)
        self.ate.dateChanged.connect(self._refazer)
        self._ajustar_datas()
        self.balao = Balao(self)
        self._mensagem("Digite o que procura e clique em Buscar.")

    def _montar_progresso(self, v):
        """Faixa abaixo dos filtros: barra enquanto lê e, no fim, o aviso de conclusão."""
        self.progresso = QWidget(objectName="progresso")
        p = QVBoxLayout(self.progresso)
        p.setContentsMargins(20, 10, 20, 10)
        p.setSpacing(5)
        self.fase = QLabel("", objectName="fase")
        self.barra_progresso = QProgressBar(textVisible=False)
        self.barra_progresso.setAccessibleName("Progresso da leitura dos arquivos")
        self.lendo = _UmaLinha("detalhe")
        for w in (self.fase, self.barra_progresso, self.lendo):
            p.addWidget(w)
        v.addWidget(self.progresso)

        self.concluido = QWidget(objectName="concluido")
        c = QHBoxLayout(self.concluido)
        c.setContentsMargins(20, 10, 20, 10)
        self.texto_concluido = QLabel("")
        self.de_novo = QPushButton("Buscar de novo")
        self.de_novo.clicked.connect(self._buscar_de_novo)
        fechar = QPushButton("Fechar aviso")
        fechar.clicked.connect(self.concluido.hide)
        c.addWidget(self.texto_concluido, 1)
        c.addWidget(self.de_novo)
        c.addWidget(fechar)
        self.concluido.hide()
        v.addWidget(self.concluido)

    def _ajustar_datas(self):
        q = self.quando.currentData()
        self.ano.setVisible(q == "ano")
        for w in (self.de, self.ate_rotulo, self.ate):
            w.setVisible(q == "intervalo")

    def _limpar_filtros(self):
        controles = (self.campo_data, self.quando, self.tipo)
        for c in controles:
            c.blockSignals(True)
            c.setCurrentIndex(0)
            c.blockSignals(False)
        self._ajustar_datas()
        self._refazer()

    # ---------- busca ----------

    def _filtro(self) -> Filtro:
        de, ate = textos.periodo(
            self.quando.currentData(), dt.date.today(), self.ano.currentData(),
            self.de.date().toPython(), self.ate.date().toPython())
        return Filtro(self.campo_data.currentData(), de, ate, self.tipo.currentData(), self.ordem.currentData(),
            self.nome.text().strip())

    def _novo_pedido(self):
        self.sugestoes.hide()
        self._pedido += 1
        self._buscador.atual = self._pedido

    def procurar(self):
        texto = self.campo.text().strip()
        if interpretar(texto).vazia and interpretar(self.nome.text()).vazia:
            self._ultima = None
            self._novo_pedido()
            self._mensagem("Digite o que procura e clique em Buscar.")
            return
        self._ultima = (texto, self._filtro())
        self._novo_pedido()
        self.total.setText("Buscando…")
        self.botao_ficha.hide()
        self.barra.show()
        self._pedir.emit(self._pedido, *self._ultima, 0)

    def _refazer(self):
        """Mudou um filtro: repete a última busca feita."""
        if self._ultima:
            texto, antes = self._ultima
            self._ultima = (texto, replace(self._filtro(), nome=antes.nome))
            self._novo_pedido()
            self._pedir.emit(self._pedido, *self._ultima, 0)

    def _mais(self):
        if self._ultima:
            self.mais.setEnabled(False)
            self._novo_pedido()
            self._pedir.emit(self._pedido, *self._ultima, self._mostrados)

    @Slot(int, int, list, bool, bool)
    def _chegou(self, pedido, total, lista, continua, fim):
        if pedido != self._pedido:
            return  # resposta de uma busca que já foi trocada
        self.total.setText(textos.encontrados(total, self._terminou()))
        self.barra.show()
        falta = incompleto(self._ultima[0])
        certo = falta is not None and falta[0] != "talvez"
        self.numero_incompleto.setText(textos.numero_incompleto(*falta) if certo else "")
        self.numero_incompleto.setVisible(certo and total > 0)
        if not total:
            f = self._ultima[1]
            dica = "Confira se está escrito certo ou tente só uma parte do nome."
            if certo:
                dica = textos.numero_incompleto(*falta)
            elif f.de or f.ate or f.tipo:
                dica = 'Há filtros ligados. Clique em "Limpar filtros" para procurar em tudo.'
            elif f.nome and self._ultima[0]:
                dica = "Nenhum arquivo tem as duas coisas. Tente deixar o nome do arquivo em branco."
            elif falta:
                dica = textos.numero_incompleto(*falta)
            elif not self._terminou():
                dica = "O computador ainda está sendo lido. Tente de novo mais tarde."
            self._mensagem(dica, barra=True)
            return
        if not continua:
            self.lista = QWidget(objectName="lista")
            self._itens = QVBoxLayout(self.lista)
            self._itens.setContentsMargins(20, 4, 20, 16)
            self._itens.setSpacing(10)
            self._itens.addStretch()
            self.mais = QPushButton("Mostrar mais resultados")
            self.mais.clicked.connect(self._mais)
            self._itens.insertWidget(0, self.mais, alignment=Qt.AlignmentFlag.AlignHCenter)
            self.rolagem.setWidget(self.lista)
            self._mostrados = 0
        for r in lista:
            c = Cartao(r, self._estado_atual["discos"])
            c.ver.connect(lambda r, q=self._ultima[0]: self._ver(r, q))
            c.abrir.connect(self._abrir)
            c.mostrar.connect(self._mostrar)
            c.copiar.connect(self._copiar)
            c.mapa.connect(self._ver_no_mapa)
            self._itens.insertWidget(self._itens.count() - 2, c)
        self._mostrados += len(lista)
        self.mais.setEnabled(True)
        self.mais.setVisible(fim and self._mostrados < total)

    @Slot(int, list)
    def _ha_sugestao(self, pedido, achadas):
        if pedido != self._pedido:
            return
        while item := self._linha_sugestoes.takeAt(0):
            if w := item.widget():
                w.setParent(None)
                w.deleteLater()
        self._linha_sugestoes.addWidget(QLabel("Você quis dizer:"))
        for texto, n in achadas:
            b = QPushButton(textos.sugestao(texto, n))
            b.clicked.connect(lambda _=False, t=texto: self._usar_sugestao(t))
            self._linha_sugestoes.addWidget(b)
        self._linha_sugestoes.addStretch()
        self.sugestoes.show()

    def _usar_sugestao(self, texto):
        self.campo.setText(texto)
        self.procurar()

    @Slot(int)
    def _falhou(self, pedido):
        if pedido == self._pedido:
            self._mensagem("Não foi possível fazer esta busca. Tente de novo em alguns instantes.")

    # ---------- ficha ----------

    @Slot(int, object, int)
    def _ha_ficha(self, pedido, alvo, n):
        if pedido == self._pedido:
            self._alvo = alvo
            self.botao_ficha.setText(f"Ver ficha: {alvo.titulo}")
            self.botao_ficha.setToolTip(f"Junta tudo que há sobre este número, {textos.em_arquivos(n)}")
            self.botao_ficha.show()

    def _abrir_ficha(self, alvo):
        if self._janela_ficha is not None:
            self._janela_ficha.close()
        j = self._janela_ficha = JanelaFicha(self, alvo)
        j.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        j.ver.connect(lambda r: self._ver(r, alvo.numero))
        j.abrir.connect(self._abrir)
        j.mostrar.connect(self._mostrar)
        j.copiar.connect(self._copiar)
        j.mapa.connect(self._ver_no_mapa)
        j.outra.connect(self._abrir_ficha)
        j.finished.connect(lambda _, esta=j: self._fechou_ficha(esta))
        self._buscador.ficha_atual = alvo
        self._pedir_ficha.emit(alvo)
        j.open()

    def _fechou_ficha(self, j):
        if self._janela_ficha is j:
            self._janela_ficha = self._buscador.ficha_atual = None

    @Slot(object, object)
    def _ficha_pronta(self, alvo, f):
        j = self._janela_ficha
        if j is None or j.alvo != alvo:
            return
        if f is None:
            j.falhou()
        else:
            j.preencher(f, self._estado_atual["discos"], not self._terminou())

    # ---------- ver antes de abrir ----------

    def _ver(self, r, digitado):
        if self._janela_ver is not None:
            self._janela_ver.close()
        j = self._janela_ver = JanelaVer(
            self._janela_ficha or self, r, digitado, self._real(r.caminho), self._conecte(r.caminho))
        j.abrir.connect(self._abrir)
        j.preparar.connect(lambda dados: self._pedir_visao.emit(j, dados))
        j.finished.connect(lambda: self._fechou_ver(j))
        j.open()
        j.comecar()

    def _fechou_ver(self, j):
        if self._janela_ver is j:
            self._janela_ver = None
        j.deleteLater()

    @Slot(object, object, bool)
    def _visao_pronta(self, j, fonte, original):
        if j is self._janela_ver:
            j.receber(fonte, original)

    # ---------- vencimentos ----------

    def _mostrar_vencimentos(self):
        d = JanelaVencimentos(self, self._banco, self._estado_atual["discos"])
        d.abrir.connect(self._abrir)
        d.mostrar.connect(self._mostrar)
        d.exec()
        d.deleteLater()

    def _contar_vencimentos(self, a):
        """Só conta de novo quando algo mudou no índice ou virou o dia."""
        agora = (a["total"], a["pendentes"], a["paginas_faltam"], dt.date.today())
        if agora == self._contagem:
            return
        self._contagem = agora
        con = indice.abrir(self._banco, leitura=True)
        n = indice.quantos_vencem(con, *intervalo(PERIODOS[0], dt.date.today()))
        con.close()
        self.vencimentos.setText(f"Vencimentos ({textos.numero(n)})" if n else "Vencimentos")
        self.vencimentos.setToolTip("Datas de vencimento achadas nos documentos. O número é o que vence em 30 dias.")

    def _mensagem(self, texto, barra=False):
        r = QLabel(texto, objectName="mensagem", alignment=Qt.AlignmentFlag.AlignCenter)
        r.setWordWrap(True)
        self.rolagem.setWidget(r)
        self.barra.setVisible(barra)
        self.numero_incompleto.hide()

    # ---------- arquivos ----------

    def _abrir(self, caminho):
        if (caminho := self._existe(caminho)) and not abrir_arquivo(caminho):
            self._avisar("Não foi possível abrir este arquivo. Talvez falte o programa que abre esse tipo.")

    def _mostrar(self, caminho):
        if caminho := self._existe(caminho):
            mostrar_na_pasta(caminho)

    def _copiar(self, caminho):
        """Copia o próprio arquivo, como o "Copiar" do Windows. O original não é aberto nem alterado."""
        if caminho := self._existe(caminho):
            dados = QMimeData()
            dados.setUrls([QUrl.fromLocalFile(caminho)])
            QApplication.clipboard().setMimeData(dados)
            (self._janela_ficha or self).balao.mostrar("Copiado. Agora cole onde quiser")

    def _ver_no_mapa(self, r):
        n, nome, lat, lon = r.lugar
        # Uma cópia só com este item, na pasta protegida do índice. O arquivo da pessoa não é tocado.
        copia = Path(self._banco).parent / "ver no mapa.kml"
        try:
            copia.write_text(mapas.recortar(self._real(r.caminho) or "", n, nome, (lat, lon)), "utf-8")
            abriu = abrir_mapa(str(copia))
        except OSError:
            abriu = False
        if not abriu:  # sem programa de mapas: só a coordenada vai para o navegador
            QDesktopServices.openUrl(QUrl(f"https://www.google.com/maps/search/?api=1&query={lat},{lon}"))

    def _existe(self, caminho) -> str | None:
        """O caminho de verdade, ou None depois de explicar por que não dá para abrir."""
        real = self._real(caminho)
        if real is None:
            self._avisar(self._conecte(caminho))
            return None
        if os.path.exists(real):
            return real
        self._avisar("Este arquivo não está mais no lugar. Ele pode ter sido movido ou apagado.")
        return None

    def _avisar(self, texto):
        caixa = QMessageBox(QMessageBox.Icon.Information, "Lara Search", texto, parent=self)
        caixa.addButton("Entendi", QMessageBox.ButtonRole.AcceptRole)
        caixa.exec()

    # ---------- rodapé ----------

    def _ajustar_mais(self):
        self.inicio.setVisible(self.bandeja.disponivel)
        self.inicio.setChecked(self.bandeja.ligada)
        self.fechar_mesmo.setVisible(self.bandeja.ativa)

    def mostrar_janela(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def showEvent(self, evento):
        super().showEvent(evento)
        QTimer.singleShot(300, self, self.bandeja.perguntar)

    def fechar_de_verdade(self):
        self._de_verdade = True
        self.close()

    def _andamento(self):
        pedido = Path(self._banco).parent / PEDIDO_MOSTRAR
        if pedido.exists():  # clicaram no ícone com o programa já aberto
            pedido.unlink(missing_ok=True)
            self.mostrar_janela()
        a = self._estado_atual = self._indexador.conferir()
        self.estado.mostrar(textos.rodape(a))
        self.onde.mostrar(textos.onde_procura(a))
        self._mostrar_progresso(a)
        self._contar_vencimentos(a)
        n = a["erros"] + a["escaneados"]
        self.nao_lidos.setVisible(n > 0)
        self.nao_lidos.setText(f"Arquivos não lidos ({textos.numero(n)})")
        self.atualizar.setEnabled(a["fase"] != "procurando")
        self._conferir_externos(a)

    # ---------- pen drives e HDs externos ----------

    def _conferir_externos(self, a):
        lista = a.get("externos", [])
        ligados = {e["id"]: e["raiz"] for e in lista if e["raiz"]}
        if ligados != self._ligados:
            self._ligados = ligados
            for onde in (self, self._janela_ficha):
                for c in onde.findChildren(Cartao) if onde else ():
                    c.situar(a["discos"])
        if self._janela_externos is not None:
            self._janela_externos.atualizar(lista)
        self._perguntados &= set(ligados)
        novo = next((e for e in lista if e["incluir"] is None and e["id"] not in self._perguntados), None)
        if novo is None or QApplication.activeModalWidget() is not None:
            return
        if self.isVisible():
            self._perguntados.add(novo["id"])
            p = PerguntaExterno(self, novo)
            p.respondeu.connect(self._responder_externo)
            p.finished.connect(p.deleteLater)
            p.open()
        elif self.bandeja.ativa and self._avisado != novo["id"]:
            self._avisado = novo["id"]
            self.bandeja.avisar("Pen drive ou HD externo novo. Clique aqui para incluir os documentos dele na busca.")

    _avisado = None

    def _responder_externo(self, id_, incluir, nome):
        if incluir:
            self._avisar_fim = True
        self._indexador.externo(id_, incluir, nome)

    def _mostrar_externos(self):
        j = self._janela_externos = JanelaExternos(self)
        j.atualizar(self._estado_atual.get("externos", []))
        j.responder.connect(self._responder_externo)
        j.exec()
        self._janela_externos = None
        j.deleteLater()

    def _real(self, caminho) -> str | None:
        """O caminho para abrir agora. None se está em um pen drive que não está ligado."""
        return externos.real(caminho, {e["id"]: e["raiz"] for e in self._estado_atual.get("externos", []) if e["raiz"]})

    def _conecte(self, caminho) -> str:
        id_ = externos.dono(caminho)
        nome = next((e["nome"] for e in self._estado_atual.get("externos", []) if e["id"] == id_), "o pen drive")
        return f'Este arquivo está em "{nome}", que não está conectado. Conecte para abrir.'

    # ---------- andamento ----------

    def _mostrar_progresso(self, a):
        trabalhando = textos.trabalhando(a)
        self.progresso.setVisible(trabalhando)
        if trabalhando:
            self.concluido.hide()
            self.fase.setText(textos.progresso(a))
            self.lendo.mostrar(textos.lendo_agora(a))
            quanto = textos.porcentagem(a)
            # Sem total conhecido, a barra fica indo e voltando.
            self.barra_progresso.setRange(0, 0 if quanto is None else 100)
            if quanto is not None:
                self.barra_progresso.setValue(quanto)
                self._avisar_fim = True
        elif a["fase"] == "pronto" and self._avisar_fim:
            self._avisar_fim = False
            self.texto_concluido.setText(textos.concluido(a))
            self.de_novo.setVisible(self._ultima is not None)
            self.concluido.show()
            QApplication.alert(self)  # chama a atenção na barra de tarefas se a janela estiver atrás

    def _buscar_de_novo(self):
        self.concluido.hide()
        self._refazer()

    def _atualizar_agora(self):
        self._avisar_fim = True  # foi pedido: avisa o fim mesmo sem nada novo
        self._indexador.atualizar()

    def _terminou(self) -> bool:
        return not textos.trabalhando(self._estado_atual)

    def _computador_inteiro(self):
        self._avisar_fim = True
        self._indexador.escolher_lugar(None)

    def _escolher_pasta(self):
        atual = self._estado_atual["pasta"]
        p = QFileDialog.getExistingDirectory(self, "Escolha a pasta em que o Lara Search vai procurar", self._real(atual or "") or "")
        if p and (atual or self._confirmar_so_pasta()):
            self._avisar_fim = True
            self._indexador.escolher_lugar(os.path.normpath(p))

    def _confirmar_so_pasta(self) -> bool:
        caixa = QMessageBox(
            QMessageBox.Icon.Question, "Lara Search",
            "A busca vai mostrar só os arquivos desta pasta.\n\nSeus arquivos não são alterados. Para voltar ao "
            "computador inteiro, ele terá de ser lido de novo, e isso pode demorar. Os pen drives incluídos continuam na busca.", parent=self)
        sim = caixa.addButton("Procurar só nesta pasta", QMessageBox.ButtonRole.AcceptRole)
        caixa.setDefaultButton(caixa.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
        caixa.exec()
        return caixa.clickedButton() is sim

    def _mostrar_nao_lidos(self):
        con = indice.abrir(self._banco, leitura=True)
        linhas = con.execute(
            """SELECT nome, pasta, estado, motivo FROM arquivos WHERE estado IN ('erro', 'ocr') AND NOT pendente
               ORDER BY estado, motivo, nome LIMIT 5000""").fetchall()
        con.close()
        d = QDialog(self, windowTitle="Arquivos não lidos")
        d.resize(860, 480)
        v = QVBoxLayout(d)
        tabela = QTableWidget(len(linhas), 3)
        tabela.setHorizontalHeaderLabels(["Arquivo", "Motivo", "Onde está"])
        tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        tabela.verticalHeader().hide()
        for i, r in enumerate(linhas):
            motivo = "Escaneado: ainda na fila para ser lido" if r["estado"] == "ocr" else textos.MOTIVOS.get(r["motivo"], "Erro")
            for j, t in enumerate((r["nome"], motivo, textos.lugar(r["pasta"], self._estado_atual["discos"]))):
                tabela.setItem(i, j, QTableWidgetItem(t))
        tabela.setColumnWidth(0, 250)
        tabela.setColumnWidth(1, 330)
        tabela.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        v.addWidget(tabela)
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(d.accept)
        v.addWidget(fechar, alignment=Qt.AlignmentFlag.AlignRight)
        d.exec()

    def _ajuda(self):
        con = indice.abrir(self._banco, leitura=True)
        texto = diagnostico.montar(con, Path(self._banco).parent)
        con.close()
        d = JanelaAjuda(self, texto)
        d.exec()
        d.deleteLater()

    def closeEvent(self, evento):
        if not self._de_verdade and self.bandeja.ativa and self.bandeja.pode_esconder():
            evento.ignore()
            if self._janela_ver is not None:
                self._janela_ver.close()
            self.hide()
            return
        self._de_verdade = True
        self._relogio.stop()
        if self._janela_ver is not None:
            self._janela_ver.close()
        self.hide()
        self._novo_pedido()  # abandona a busca em andamento
        self._buscador.ficha_atual = None
        self._linha.quit()
        self._linha.wait(5000)
        self._indexador.encerrar()
        super().closeEvent(evento)
        if self.bandeja.ativa:
            self.bandeja.esconder_icone()
            QApplication.quit()
