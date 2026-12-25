"""Janela com tudo que há sobre um CPF, um CNPJ ou uma matrícula."""

import datetime as dt

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import textos
from .balao import Balao
from .cartao import Cartao, rotulo


class JanelaFicha(QDialog):
    ver = Signal(object)
    abrir = Signal(str)
    mostrar = Signal(str)
    copiar = Signal(str)
    mapa = Signal(object)
    outra = Signal(object)  # pediu a ficha de outro número

    def __init__(self, pai, alvo):
        super().__init__(pai, windowTitle=f"Ficha: {alvo.titulo}")
        self.alvo = alvo
        self.resize(860, 720)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.rolagem = QScrollArea(widgetResizable=True)
        self.rolagem.setFrameShape(QScrollArea.Shape.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rolagem.setWidget(QLabel("Juntando os documentos…", objectName="mensagem", alignment=Qt.AlignmentFlag.AlignCenter))
        v.addWidget(self.rolagem, 1)
        rodape = QWidget(objectName="rodape")
        r = QHBoxLayout(rodape)
        r.setContentsMargins(20, 10, 20, 10)
        r.addWidget(rotulo("Reunido automaticamente do texto dos arquivos. Confira sempre no documento.", "detalhe"), 1)
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.accept)
        r.addWidget(fechar)
        v.addWidget(rodape)
        self.balao = Balao(self)

    def falhou(self):
        self.rolagem.widget().setText("Não foi possível montar a ficha. Tente de novo em alguns instantes.")

    def preencher(self, f, discos, lendo: bool):
        pagina = QWidget(objectName="lista")
        v = QVBoxLayout(pagina)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(10)
        v.addWidget(rotulo(f.alvo.titulo, "titulo"))
        resumo = textos.encontrados(f.total, not lendo)
        if f.especies:
            resumo += ": " + ", ".join(f"{n} {textos.especie(e, n)}" for e, n in f.especies)
        v.addWidget(rotulo(resumo, "detalhe"))

        if f.nomes:
            v.addWidget(rotulo("Nomes que aparecem perto", "secao"))
            v.addWidget(rotulo("\n".join(f"{n}  ({textos.em_arquivos(q)})" for n, q in f.nomes)))
        if f.outros:
            v.addWidget(rotulo("Também aparecem nestes arquivos (clique para ver a ficha)", "secao"))
            grade = QGridLayout()
            grade.setSpacing(8)
            for i, (alvo, q) in enumerate(f.outros):
                b = QPushButton(f"{alvo.titulo}  ({textos.em_arquivos(q)})")
                b.clicked.connect(lambda _=False, a=alvo: self.outra.emit(a))
                grade.addWidget(b, i // 2, i % 2)
            v.addLayout(grade)
        if f.vencimentos:
            hoje = dt.date.today()
            v.addWidget(rotulo("Vencimentos", "secao"))
            linhas = [f"{textos.dia(x.data)} ({textos.falta(x.data, hoje)}): {x.nome}" + (" (data calculada)" if x.calculada else "")
                      for x in f.vencimentos[:10]]
            v.addWidget(rotulo("\n".join(linhas)))

        ano = None
        for d in f.documentos:
            deste = textos.ano(d.modificado if d.criado_aprox else d.criado)
            if deste != ano:
                ano = deste
                v.addWidget(rotulo(str(ano), "secao"))
            c = Cartao(d, discos)
            c.ver.connect(self.ver)
            c.abrir.connect(self.abrir)
            c.mostrar.connect(self.mostrar)
            c.copiar.connect(self.copiar)
            c.mapa.connect(self.mapa)
            v.addWidget(c)
        if not f.completa:
            v.addWidget(rotulo(f"Mostrando os {len(f.documentos)} mais recentes de {textos.numero(f.total)}.", "detalhe"))
        v.addStretch()
        self.rolagem.setWidget(pagina)
