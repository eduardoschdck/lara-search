"""Lista das datas de vencimento achadas nos documentos."""

import datetime as dt

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout

from ..nucleo import indice
from . import textos
from .cartao import rotulo

# (texto, dias para trás, dias para a frente)
PERIODOS = (
    ("Vencem nos próximos 30 dias", 0, 30), ("Vencem nos próximos 90 dias", 0, 90), ("Vencem em até 1 ano", 0, 365),
    ("Venceram nos últimos 30 dias", 30, -1), ("Venceram no último ano", 365, -1), ("Todas as datas", None, None),
)


def intervalo(periodo, hoje: dt.date) -> tuple[str | None, str | None]:
    _, atras, frente = periodo
    if atras is None:
        return None, None
    return (hoje - dt.timedelta(days=atras)).isoformat(), (hoje + dt.timedelta(days=frente)).isoformat()


class JanelaVencimentos(QDialog):
    abrir = Signal(str)
    mostrar = Signal(str)

    def __init__(self, pai, banco, discos):
        super().__init__(pai, windowTitle="Vencimentos")
        self._banco, self._discos = banco, discos
        self.resize(980, 560)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.setSpacing(10)
        self.periodo = QComboBox()
        self.periodo.setAccessibleName("Período")
        for p in PERIODOS:
            self.periodo.addItem(p[0], p)
        topo = QHBoxLayout()
        self.total = rotulo("", "total")
        topo.addWidget(self.total, 1)
        topo.addWidget(self.periodo)
        v.addLayout(topo)
        v.addWidget(rotulo(
            "Datas achadas automaticamente no texto. Podem faltar datas ou haver enganos: confira sempre no documento.", "aviso"))
        self.tabela = QTableWidget(0, 5)
        self.tabela.setHorizontalHeaderLabels(["Data", "Situação", "Arquivo", "Trecho do documento", "Onde está"])
        self.tabela.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabela.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tabela.verticalHeader().hide()
        for i, largura in enumerate((100, 215, 200)):
            self.tabela.setColumnWidth(i, largura)
        for i in (3, 4):
            self.tabela.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        v.addWidget(self.tabela, 1)
        botoes = QHBoxLayout()
        self._dos_arquivos = []
        for texto, sinal in (("Abrir", self.abrir), ("Mostrar na pasta", self.mostrar)):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, s=sinal: s.emit(self._linhas[self.tabela.currentRow()].caminho))
            self._dos_arquivos.append(b)
            botoes.addWidget(b)
        botoes.addStretch()
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.accept)
        botoes.addWidget(fechar)
        v.addLayout(botoes)
        self.tabela.itemSelectionChanged.connect(self._selecionou)
        self.periodo.currentIndexChanged.connect(self.carregar)
        self.carregar()

    def carregar(self):
        hoje = dt.date.today()
        de, ate = intervalo(self.periodo.currentData(), hoje)
        con = indice.abrir(self._banco, leitura=True)
        try:
            self._linhas = indice.vencimentos(con, de, ate)
        finally:
            con.close()
        n = len(self._linhas)
        self.total.setText("Nenhuma data neste período" if not n else "1 data" if n == 1 else f"{textos.numero(n)} datas")
        self.tabela.setRowCount(n)
        for i, x in enumerate(self._linhas):
            situacao = textos.falta(x.data, hoje) + (" (calculada)" if x.calculada else "")
            for j, t in enumerate((textos.dia(x.data), situacao, x.nome, x.trecho, textos.lugar(x.pasta, self._discos))):
                item = QTableWidgetItem(t)
                item.setToolTip(t)
                self.tabela.setItem(i, j, item)
        self.tabela.clearSelection()
        if n:
            self.tabela.selectRow(0)
        self._selecionou()

    def _selecionou(self):
        for b in self._dos_arquivos:
            b.setEnabled(bool(self._linhas) and self.tabela.currentRow() >= 0)
