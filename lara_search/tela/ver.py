"""Janela que mostra o documento sem abrir o programa dele."""

import os

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QStackedWidget, QTableWidget, QTableWidgetItem, QTextEdit,
    QVBoxLayout, QWidget,
)

from ..nucleo import visao
from ..nucleo.leitor import Leitor
from . import textos
from .cartao import rotulo
from .estilo import CORES


class JanelaVer(QDialog):
    abrir = Signal(str)
    preparar = Signal(object)  # None: o texto guardado; senão, o que foi lido agora do original

    def __init__(self, pai, r, digitado, caminho="", conecte="", servir=visao.servir, tempo_limite=visao.TEMPO_LIMITE):
        super().__init__(pai, windowTitle=f"Ver: {textos.nome_arquivo(r.nome)}")
        """"caminho" vazio: usa o do resultado. None: o pen drive não está ligado, e "conecte" explica."""
        self.r, self.digitado = r, digitado
        self._caminho = r.caminho if caminho == "" else caminho
        self._conecte = conecte
        self._leitor_serve = self._caminho is not None  # falso se a página do PDF não puder ser mostrada
        self._servir, self._limite = servir, tempo_limite
        self._leitor = None
        self._fila = None  # próximo pedido ao processo separado; só o último interessa
        self._pagina = None  # (número da página, imagem) que está na tela
        self.fonte, self.n = None, 0
        self._montar()
        self._relogio = QTimer(self)
        self._relogio.timeout.connect(self._conferir)

    def _montar(self):
        self.resize(900, 720)
        self.setMinimumSize(560, 420)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        topo = QWidget(objectName="topo")
        t = QVBoxLayout(topo)
        t.setContentsMargins(20, 14, 20, 12)
        t.setSpacing(4)
        t.addWidget(rotulo(textos.nome_arquivo(self.r.nome), "nome"))
        self.onde = rotulo("", "detalhe")
        t.addWidget(self.onde)
        self.aviso = rotulo("", "aviso")
        self.aviso.hide()
        t.addWidget(self.aviso)
        v.addWidget(topo)

        self.espera = QLabel("Preparando…", objectName="mensagem", alignment=Qt.AlignmentFlag.AlignCenter)
        self.espera.setWordWrap(True)
        self.texto = QTextEdit(readOnly=True)
        self.texto.setAccessibleName("Texto do documento")
        self.tabela = QTableWidget()
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setAccessibleName("Linhas da planilha")
        self.folha = QScrollArea(alignment=Qt.AlignmentFlag.AlignHCenter)
        self.imagem = QLabel()
        self.folha.setWidget(self.imagem)
        self.texto_escaneado = QTextEdit(readOnly=True)
        self.texto_escaneado.setMaximumHeight(170)
        self.rotulo_escaneado = rotulo(f"Texto reconhecido nesta {'foto' if self.r.tipo == 'foto' else 'página'} (pode ter falhas):", "detalhe")
        pagina = QWidget()
        p = QVBoxLayout(pagina)
        p.setContentsMargins(0, 0, 0, 0)
        p.addWidget(self.folha, 1)
        self.rotulo_escaneado.setContentsMargins(16, 8, 16, 4)
        p.addWidget(self.rotulo_escaneado)
        p.addWidget(self.texto_escaneado)
        self.pagina = pagina
        self.meio = QStackedWidget()
        for campo in (self.texto, self.texto_escaneado):
            campo.document().setDocumentMargin(16)
        for w in (self.espera, self.texto, self.tabela, pagina):
            self.meio.addWidget(w)
        v.addWidget(self.meio, 1)

        rodape = QWidget(objectName="rodape")
        b = QHBoxLayout(rodape)
        b.setContentsMargins(20, 10, 20, 10)
        self.anterior, self.proximo = QPushButton("Anterior"), QPushButton("Próximo")
        self.anterior.clicked.connect(lambda: self._ir(-1))
        self.proximo.clicked.connect(lambda: self._ir(1))
        self.contador = QLabel("")
        abrir = QPushButton("Abrir")
        abrir.clicked.connect(lambda: self.abrir.emit(self.r.caminho))
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.accept)
        for w in (self.anterior, self.proximo, abrir, fechar):
            w.setAutoDefault(False)  # Enter não abre o documento sem querer
        for w in (self.anterior, self.contador, self.proximo):
            b.addWidget(w)
            w.hide()
        b.addStretch()
        b.addWidget(abrir)
        b.addWidget(fechar)
        v.addWidget(rodape)

    def comecar(self):
        self.preparar.emit(None)

    # ---------- conteúdo ----------

    def receber(self, fonte, original: bool):
        """Primeiro chega o texto guardado; depois, se der, o do original."""
        if fonte is not None:
            antes = self.fonte
            self.fonte = fonte
            # Ao trocar pelo original, a pessoa continua no lugar em que estava.
            self.n = min(self.n, max(0, len(fonte.ocorrencias) - 1)) if antes else fonte.primeira
            self._mostrar()
        if original:
            self.aviso.hide()
        elif self._caminho is None:
            self._sem_original(self._conecte)
        elif self.r.tipo in ("pdf", "foto"):
            if fonte is None:
                self._pedir_pagina(1)
        else:
            self._pedir(("ler", self._caminho, None))

    def _ir(self, passo):
        self.n = max(0, min(len(self.fonte.ocorrencias) - 1, self.n + passo))
        self._mostrar()

    def _atual(self):
        return self.fonte.ocorrencias[self.n] if self.fonte and self.fonte.ocorrencias else None

    def _mostrar(self):
        total, atual = len(self.fonte.ocorrencias), self._atual()
        for w in (self.anterior, self.contador, self.proximo):
            w.setVisible(total > 0)
        self.contador.setText(f"{textos.numero(self.n + 1)} de {textos.numero(total)}")
        self.anterior.setEnabled(self.n > 0)
        self.proximo.setEnabled(self.n < total - 1)
        self.onde.setText(self.fonte.descrever(atual) or textos.tipo(self.r) if total else "A busca não aparece no texto. Este é o começo do documento.")
        if self.r.tipo in ("pdf", "foto") and self._leitor_serve:
            self._pedir_pagina(self.fonte.lugar(atual)[0] if self.fonte.lugar(atual) else 1)
        elif self.r.tipo == "excel" and self.fonte.mapa.unidade == "celula" and (t := self.fonte.tabela(atual)):
            self._mostrar_tabela(t)
        else:
            self._mostrar_texto(self.texto, atual)
            self.meio.setCurrentWidget(self.texto)

    def _mostrar_texto(self, campo, atual):
        a, b = self.fonte.trecho(atual)
        pedaco = self.fonte.texto[a:b]
        campo.setPlainText(pedaco)

        def unidades(n):  # o Qt conta alguns símbolos como duas letras
            return len(pedaco[:n].encode("utf-16-le", "replace")) // 2

        marcas = []
        for ini, fim in self.fonte.marcas(a, b):
            s = QTextEdit.ExtraSelection()
            s.cursor = QTextCursor(campo.document())
            s.cursor.setPosition(unidades(ini - a))
            s.cursor.setPosition(unidades(min(fim, b) - a), QTextCursor.MoveMode.KeepAnchor)
            s.format = QTextCharFormat()
            s.format.setBackground(QColor(CORES["DESTAQUE"]))
            if atual and atual[0] <= ini < atual[1]:
                s.format.setBackground(QColor(CORES["VERDE"]))
                s.format.setForeground(QColor("#ffffff"))
            marcas.append(s)
        campo.setExtraSelections(marcas)
        if atual:
            c = QTextCursor(campo.document())
            c.setPosition(unidades(atual[0] - a))
            campo.setTextCursor(c)
            QTimer.singleShot(0, campo, lambda: self._centralizar(campo))

    @staticmethod
    def _centralizar(campo):
        barra = campo.verticalScrollBar()
        barra.setValue(barra.value() + campo.cursorRect().center().y() - campo.viewport().height() // 2)

    def _mostrar_tabela(self, t):
        q = self.tabela
        q.clear()
        q.setRowCount(len(t.linhas))
        q.setColumnCount(len(t.titulos))
        q.setHorizontalHeaderLabels(t.titulos)
        q.setVerticalHeaderLabels([str(n) for n, _ in t.linhas])
        centro = None
        for i, (n, celulas) in enumerate(t.linhas):
            for j, valor in enumerate(celulas):
                item = QTableWidgetItem(valor)
                item.setToolTip(valor[:500])
                if (n, j) in t.marcadas:
                    item.setBackground(QColor(CORES["DESTAQUE"]))
                if (n, j) == t.atual:
                    item.setBackground(QColor(CORES["VERDE"]))
                    item.setForeground(QColor("#ffffff"))
                    centro = item
                q.setItem(i, j, item)
        q.resizeColumnsToContents()
        for j in range(q.columnCount()):
            q.setColumnWidth(j, max(70, min(300, q.columnWidth(j))))
        self.meio.setCurrentWidget(q)
        if centro:
            q.scrollToItem(centro, QAbstractItemView.ScrollHint.PositionAtCenter)

    # ---------- original, em processo separado ----------

    def _pedir_pagina(self, numero):
        if self._pagina and self._pagina[0] == numero:
            self._pintar()
            return
        if self._pagina is None:
            self.meio.setCurrentWidget(self.espera)
        largura = max(400, self.width() - 60)
        self._pedir(("pagina", self._caminho, (numero, self.digitado, round(largura * self.devicePixelRatioF()))))

    def _pedir(self, pedido):
        self._fila = pedido
        if self._leitor is None:
            self._leitor = Leitor(self._limite, self._servir)
        self._relogio.start(50)
        self._conferir()

    def _conferir(self):
        if self._leitor.tarefa:
            pedido = self._leitor.tarefa
            resposta = self._leitor.receber()
            if resposta is None:
                return
            if self._fila is None:  # se já há outro pedido, este não interessa mais
                self._chegou(pedido, *resposta)
        if self._fila is not None:
            pedido, self._fila = self._fila, None
            self._leitor.pedir(pedido, pedido)
        elif not self._leitor.tarefa:
            self._relogio.stop()

    def _chegou(self, pedido, estado, dados):
        if estado == "erro":
            self._sem_original(dados)
        elif pedido[0] == "ler":
            self.preparar.emit(dados)
        else:
            formato = QImage.Format.Format_BGR888 if dados["canais"] == 3 else QImage.Format.Format_RGB32
            if dados["canais"] == 1:
                formato = QImage.Format.Format_Grayscale8
            img = QImage(dados["dados"], dados["largura"], dados["altura"], dados["passo"], formato).copy()
            self._pagina = (pedido[2][0], img, dados["marcas"])
            self._conferir_mudanca()
            self._pintar()

    def _conferir_mudanca(self):
        try:
            mudou = abs(os.stat(self._caminho).st_mtime - self.r.modificado) > 2
        except OSError:
            mudou = False
        if mudou:
            self._avisar("Este arquivo mudou depois da última leitura. A imagem pode não ser a mesma.")

    def _sem_original(self, motivo):
        porque = self._conecte if self._caminho is None else textos.motivo_original(motivo)
        if self.fonte is None:
            self.espera.setText(f"Não foi possível mostrar este documento. {porque}")
            self.meio.setCurrentWidget(self.espera)
            return
        self._avisar(f"Este é o texto guardado na última leitura, e pode estar desatualizado. {porque}")
        if self.r.tipo in ("pdf", "foto"):
            self._leitor_serve = False
            self._mostrar()

    def _avisar(self, texto):
        self.aviso.setText(texto)
        self.aviso.show()

    def _pintar(self):
        numero, img, marcas = self._pagina
        atual = self._atual()
        qual = self.fonte.numero_na_pagina(self.n) if atual else -1
        mapa = QPixmap.fromImage(img)
        p = QPainter(mapa)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)  # a letra continua legível
        foco = None
        for i, retangulos in enumerate(marcas):
            for x, y, w, h in retangulos:
                area = QRectF(x - 2, y - 2, w + 4, h + 4)
                p.fillRect(area, QColor(CORES["DESTAQUE"]))
                if i == qual:
                    foco = foco.united(area) if foco else area
        if foco:
            p.setPen(QPen(QColor(CORES["VERDE"]), 3))
            p.drawRect(foco.adjusted(-3, -3, 3, 3))
        p.end()
        escala = self.devicePixelRatioF()
        mapa.setDevicePixelRatio(escala)
        self.imagem.setPixmap(mapa)
        self.imagem.resize(mapa.deviceIndependentSize().toSize())
        self.imagem.setAccessibleName("Foto" if self.r.tipo == "foto" else f"Imagem da página {numero}")
        # Nos escaneados não se sabe em que ponto da imagem está a palavra: o texto vai embaixo.
        so_no_texto = atual is not None and foco is None
        self.rotulo_escaneado.setVisible(so_no_texto)
        self.texto_escaneado.setVisible(so_no_texto)
        self.meio.setCurrentWidget(self.pagina)
        if so_no_texto:
            self._mostrar_texto(self.texto_escaneado, atual)
        if foco:
            c = foco.center() / escala
            QTimer.singleShot(0, self.folha, lambda: self.folha.ensureVisible(round(c.x()), round(c.y()), 200, self.folha.height() // 3))
        else:
            self.folha.verticalScrollBar().setValue(0)

    def done(self, resultado):
        self._relogio.stop()
        if self._leitor:
            self._leitor.encerrar()
            self._leitor = None
        super().done(resultado)
