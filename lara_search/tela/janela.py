"""Janela principal."""

import datetime as dt
import os
import time

from PySide6.QtCore import QDate, QObject, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..nucleo import indice, registro
from ..nucleo.consulta import interpretar
from ..nucleo.indice import Filtro
from ..plataforma import abrir_arquivo, mostrar_na_pasta
from . import textos
from .cartao import Cartao

POR_VEZ = 30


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

    def __init__(self, banco):
        super().__init__()
        self._banco = banco
        self._con = None
        self.atual = 0  # último pedido da tela; os anteriores são abandonados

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
        except Exception as e:
            registro.excecao("busca", e)
            self.falhou.emit(pedido)


class Janela(QMainWindow):
    _pedir = Signal(int, str, object, int)

    def __init__(self, banco, indexador):
        super().__init__()
        self._banco, self._indexador = banco, indexador
        self._pedido = self._mostrados = 0
        self._ultima = None
        self._estado_atual = indexador.andamento
        self.setWindowTitle("Lara Search")
        self.resize(980, 760)
        self.setMinimumSize(720, 520)
        self._montar()

        self._linha = QThread(self)
        self._buscador = _Buscador(banco)
        self._buscador.moveToThread(self._linha)
        self._pedir.connect(self._buscador.buscar)
        self._buscador.pronto.connect(self._chegou)
        self._buscador.falhou.connect(self._falhou)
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
        linha = QHBoxLayout()
        self.campo = QLineEdit(placeholderText="Digite um nome, CPF, CNPJ, matrícula ou outra palavra")
        self.campo.setAccessibleName("O que procurar")
        self.campo.setClearButtonEnabled(True)
        self.campo.returnPressed.connect(self.procurar)
        botao = QPushButton("Buscar", objectName="principal")
        botao.clicked.connect(self.procurar)
        linha.addWidget(self.campo, 1)
        linha.addWidget(botao)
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
            [("Todos os tipos", None), ("Word", "word"), ("Excel", "excel"), ("PDF", "pdf")], "Tipo de arquivo")
        self.limpar = QPushButton("Limpar filtros")
        for w in (self.campo_data, self.quando, self.ano, self.de, self.ate_rotulo, self.ate, self.tipo, self.limpar):
            filtros.addWidget(w)
        filtros.addStretch()
        t.addLayout(filtros)
        v.addWidget(topo)

        barra = QWidget(objectName="barra")
        b = QHBoxLayout(barra)
        b.setContentsMargins(20, 10, 20, 10)
        self.total = QLabel("", objectName="total")
        self.ordem = self._combo(
            [("Mais relevantes primeiro", "relevancia"), ("Mais recentes primeiro", "recentes"),
             ("Mais antigos primeiro", "antigos")], "Ordem")
        b.addWidget(self.total)
        b.addStretch()
        b.addWidget(self.ordem)
        self.barra = barra
        v.addWidget(barra)

        self.rolagem = QScrollArea(widgetResizable=True)
        self.rolagem.setFrameShape(QScrollArea.Shape.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        v.addWidget(self.rolagem, 1)

        rodape = QWidget(objectName="rodape")
        r = QHBoxLayout(rodape)
        r.setContentsMargins(20, 10, 20, 10)
        self.estado = QLabel("")
        self.onde = _UmaLinha("detalhe")
        textos_rodape = QVBoxLayout()
        textos_rodape.setSpacing(2)
        textos_rodape.addWidget(self.estado)
        textos_rodape.addWidget(self.onde)
        self.nao_lidos = QPushButton("")
        self.nao_lidos.clicked.connect(self._mostrar_nao_lidos)
        self.atualizar = QPushButton("Atualizar agora")
        self.atualizar.clicked.connect(self._indexador.atualizar)
        escolher = QPushButton("Onde procurar")
        menu = QMenu(escolher)
        menu.addAction("No computador inteiro", self._computador_inteiro)
        menu.addAction("Só em uma pasta…", self._escolher_pasta)
        escolher.setMenu(menu)
        r.addLayout(textos_rodape, 1)
        for w in (self.nao_lidos, self.atualizar, escolher):
            r.addWidget(w)
        v.addWidget(rodape)

        self.quando.currentIndexChanged.connect(self._ajustar_datas)
        self.limpar.clicked.connect(self._limpar_filtros)
        for c in (self.campo_data, self.quando, self.ano, self.tipo, self.ordem):
            c.currentIndexChanged.connect(self._refazer)
        self.de.dateChanged.connect(self._refazer)
        self.ate.dateChanged.connect(self._refazer)
        self._ajustar_datas()
        self._mensagem("Digite o que procura e clique em Buscar.")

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
        return Filtro(self.campo_data.currentData(), de, ate, self.tipo.currentData(), self.ordem.currentData())

    def _novo_pedido(self):
        self._pedido += 1
        self._buscador.atual = self._pedido

    def procurar(self):
        texto = self.campo.text().strip()
        if interpretar(texto).vazia:
            self._ultima = None
            self._novo_pedido()
            self._mensagem("Digite o que procura e clique em Buscar.")
            return
        self._ultima = (texto, self._filtro())
        self._novo_pedido()
        self.total.setText("Buscando…")
        self.barra.show()
        self._pedir.emit(self._pedido, *self._ultima, 0)

    def _refazer(self):
        """Mudou um filtro: repete a última busca feita."""
        if self._ultima:
            self._ultima = (self._ultima[0], self._filtro())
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
        if not total:
            f = self._ultima[1]
            dica = "Confira se está escrito certo ou tente só uma parte do nome."
            if f.de or f.ate or f.tipo:
                dica = 'Há filtros ligados. Clique em "Limpar filtros" para procurar em tudo.'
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
            c.abrir.connect(self._abrir)
            c.mostrar.connect(self._mostrar)
            self._itens.insertWidget(self._itens.count() - 2, c)
        self._mostrados += len(lista)
        self.mais.setEnabled(True)
        self.mais.setVisible(fim and self._mostrados < total)

    @Slot(int)
    def _falhou(self, pedido):
        if pedido == self._pedido:
            self._mensagem("Não foi possível fazer esta busca. Tente de novo em alguns instantes.")

    def _mensagem(self, texto, barra=False):
        r = QLabel(texto, objectName="mensagem", alignment=Qt.AlignmentFlag.AlignCenter)
        r.setWordWrap(True)
        self.rolagem.setWidget(r)
        self.barra.setVisible(barra)

    # ---------- arquivos ----------

    def _abrir(self, caminho):
        if self._existe(caminho) and not abrir_arquivo(caminho):
            self._avisar("Não foi possível abrir este arquivo. Talvez falte o programa que abre esse tipo.")

    def _mostrar(self, caminho):
        if self._existe(caminho):
            mostrar_na_pasta(caminho)

    def _existe(self, caminho) -> bool:
        if os.path.exists(caminho):
            return True
        self._avisar("Este arquivo não está mais no lugar. Ele pode ter sido movido ou apagado.")
        return False

    def _avisar(self, texto):
        caixa = QMessageBox(QMessageBox.Icon.Information, "Lara Search", texto, parent=self)
        caixa.addButton("Entendi", QMessageBox.ButtonRole.AcceptRole)
        caixa.exec()

    # ---------- rodapé ----------

    def _andamento(self):
        a = self._estado_atual = self._indexador.conferir()
        self.estado.setText(textos.andamento(a))
        self.onde.mostrar(textos.onde_procura(a))
        n = a["erros"] + a["escaneados"]
        self.nao_lidos.setVisible(n > 0)
        self.nao_lidos.setText(f"Não lidos: {textos.numero(n)}")
        self.atualizar.setEnabled(a["fase"] != "procurando")

    def _terminou(self) -> bool:
        return self._estado_atual["fase"] not in ("procurando", "lendo")

    def _computador_inteiro(self):
        self._indexador.escolher_lugar(None)

    def _escolher_pasta(self):
        atual = self._estado_atual["pasta"]
        p = QFileDialog.getExistingDirectory(self, "Escolha a pasta em que o Lara Search vai procurar", atual or "")
        if p and (atual or self._confirmar_so_pasta()):
            self._indexador.escolher_lugar(os.path.normpath(p))

    def _confirmar_so_pasta(self) -> bool:
        caixa = QMessageBox(
            QMessageBox.Icon.Question, "Lara Search",
            "A busca vai mostrar só os arquivos desta pasta.\n\nSeus arquivos não são alterados. Para voltar ao "
            "computador inteiro, ele terá de ser lido de novo, e isso pode demorar.", parent=self)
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
            motivo = "Escaneado: aguardando a leitura de imagens" if r["estado"] == "ocr" else textos.MOTIVOS.get(r["motivo"], "Erro")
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

    def closeEvent(self, evento):
        self._relogio.stop()
        self.hide()
        self._novo_pedido()  # abandona a busca em andamento
        self._linha.quit()
        self._linha.wait(5000)
        self._indexador.encerrar()
        super().closeEvent(evento)
