"""Um resultado da busca na tela."""

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout

from ..nucleo.indice import TEMPORARIOS, Resultado
from . import textos
from .estilo import CORES


def rotulo(texto, nome="", rico=False):
    r = QLabel(texto)
    r.setObjectName(nome)
    r.setWordWrap(True)
    r.setTextFormat(Qt.TextFormat.RichText if rico else Qt.TextFormat.PlainText)
    r.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return r


class Cartao(QFrame):
    ver = Signal(object)
    abrir = Signal(str)
    mostrar = Signal(str)
    copiar = Signal(str)
    mapa = Signal(object)

    def __init__(self, r: Resultado, discos: list[dict]):
        super().__init__()
        self.setObjectName("cartao")
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(4)
        v.addWidget(rotulo(textos.nome_arquivo(r.nome), "nome"))
        onde = [textos.TIPOS.get(r.tipo, r.tipo)]
        if r.local:
            onde.append(r.local)
        if r.escaneado:
            onde.append("documento escaneado")
        v.addWidget(rotulo("  ·  ".join(onde), "detalhe"))
        self._pasta = r.pasta
        self._onde = rotulo("", "onde")
        self.situar(discos)
        if not r.caminho.startswith("*"):  # nos pen drives, só a identificação interna
            self._onde.setToolTip(r.caminho)
        v.addWidget(self._onde)
        criado = f"Criado em {textos.data(r.criado)}" + (" (aproximada)" if r.criado_aprox else "")
        datas = rotulo(f"Modificado em {textos.data(r.modificado)}  ·  {criado}", "detalhe")
        if r.criado_aprox:
            datas.setToolTip("Este arquivo não guarda a data em que foi criado.\nA data do computador muda quando ele é copiado.")
        v.addWidget(datas)
        if r.trecho:
            v.addWidget(rotulo(_destacar(r.trecho), "trecho", rico=True))
        elif r.estado in ("ok", "novo"):
            v.addWidget(rotulo("Encontrado no nome do arquivo.", "trecho"))
        if aviso := _aviso(r):
            v.addWidget(rotulo(aviso, "aviso"))
        botoes = QHBoxLayout()
        botoes.setContentsMargins(0, 6, 0, 0)
        ver = QPushButton("Ver")
        ver.setAccessibleName(f"Ver sem abrir: {r.nome}")
        ver.clicked.connect(lambda: self.ver.emit(r))
        botoes.addWidget(ver)
        for texto, sinal in (("Abrir", self.abrir), ("Copiar arquivo", self.copiar)):
            b = QPushButton(texto)
            b.setAccessibleName(f"{texto}: {r.nome}")
            b.clicked.connect(lambda _=False, s=sinal: s.emit(r.caminho))
            botoes.addWidget(b)
        mais = QPushButton("Mais")
        mais.setAccessibleName(f"Mais opções: {r.nome}")
        menu = QMenu(mais)
        menu.addAction("Mostrar na pasta", lambda: self.mostrar.emit(r.caminho))
        if r.lugar:
            menu.addAction("Ver no mapa", lambda: self.mapa.emit(r))
        mais.setMenu(menu)
        botoes.addWidget(mais)
        botoes.addStretch()
        v.addLayout(botoes)

    def situar(self, discos: list[dict]):
        """Chamado de novo quando um pen drive é conectado ou retirado."""
        self._onde.setText(f"Onde está: {textos.lugar(self._pasta, discos)}")


def _destacar(trecho) -> str:
    return "".join(
        f'<span style="background-color:{CORES["DESTAQUE"]}">{html.escape(t)}</span>' if d else html.escape(t) for t, d in trecho
    )


def _aviso(r: Resultado) -> str:
    if r.estado == "ok" and r.motivo in TEMPORARIOS:
        motivo = textos.MOTIVOS[r.motivo]
        return (f"O texto é da última leitura e pode estar desatualizado. Motivo: {motivo[0].lower()}{motivo[1:]}. "
                "O Lara Search vai tentar ler de novo.")
    if r.estado == "erro":
        motivo = textos.MOTIVOS.get(r.motivo, "Erro")
        return f"Encontrado pelo nome. O conteúdo não pôde ser lido: {motivo[0].lower()}{motivo[1:]}."
    if r.estado == "ocr":
        return "Encontrado pelo nome. É um documento escaneado, e o texto dele ainda está na fila para ser lido."
    if r.estado == "novo":
        return "O conteúdo deste arquivo ainda não foi lido."
    if r.motivo == "parcial":
        return "Só uma parte deste arquivo pôde ser lida."
    return ""
