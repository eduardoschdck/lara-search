"""Um resultado da busca na tela."""

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..nucleo.indice import Resultado
from . import textos
from .estilo import CORES


def _rotulo(texto, nome="", rico=False):
    r = QLabel(texto)
    r.setObjectName(nome)
    r.setWordWrap(True)
    r.setTextFormat(Qt.TextFormat.RichText if rico else Qt.TextFormat.PlainText)
    r.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return r


class Cartao(QFrame):
    abrir = Signal(str)
    mostrar = Signal(str)

    def __init__(self, r: Resultado, pasta_base: str):
        super().__init__()
        self.setObjectName("cartao")
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(4)
        v.addWidget(_rotulo(r.nome, "nome"))
        onde = [textos.TIPOS.get(r.tipo, r.tipo), _pasta(r.pasta, pasta_base)]
        if r.local:
            onde.append(r.local)
        v.addWidget(_rotulo("  ·  ".join(onde), "detalhe"))
        criado = f"Criado em {textos.data(r.criado)}" + (" (aproximada)" if r.criado_aprox else "")
        datas = _rotulo(f"Modificado em {textos.data(r.modificado)}  ·  {criado}", "detalhe")
        if r.criado_aprox:
            datas.setToolTip("Este arquivo não guarda a data em que foi criado.\nA data do computador muda quando ele é copiado.")
        v.addWidget(datas)
        if r.trecho:
            v.addWidget(_rotulo(_destacar(r.trecho), "trecho", rico=True))
        elif r.estado in ("ok", "novo"):
            v.addWidget(_rotulo("Encontrado no nome do arquivo.", "trecho"))
        if aviso := _aviso(r):
            v.addWidget(_rotulo(aviso, "aviso"))
        botoes = QHBoxLayout()
        botoes.setContentsMargins(0, 6, 0, 0)
        for texto, sinal in (("Abrir", self.abrir), ("Mostrar na pasta", self.mostrar)):
            b = QPushButton(texto)
            b.setAccessibleName(f"{texto}: {r.nome}")
            b.clicked.connect(lambda _=False, s=sinal: s.emit(r.caminho))
            botoes.addWidget(b)
        botoes.addStretch()
        v.addLayout(botoes)


def _pasta(pasta: str, base: str) -> str:
    """Mostra a pasta a partir da escolhida: "Documentos › Contratos"."""
    base = base.rstrip("/\\")
    corte = max(base.rfind("/"), base.rfind("\\")) + 1
    curto = pasta[corte:] if base and pasta.startswith(base) else pasta
    return " › ".join(p for p in curto.replace("\\", "/").split("/") if p)


def _destacar(trecho) -> str:
    return "".join(
        f'<span style="background-color:{CORES["DESTAQUE"]}">{html.escape(t)}</span>' if d else html.escape(t) for t, d in trecho
    )


def _aviso(r: Resultado) -> str:
    if r.estado == "erro":
        return f"Encontrado pelo nome. O conteúdo não pôde ser lido: {textos.MOTIVOS.get(r.motivo, 'erro').lower()}."
    if r.estado == "ocr":
        return "Encontrado pelo nome. É um documento escaneado, e o texto dele ainda não foi lido."
    if r.motivo == "parcial":
        return "Só uma parte deste arquivo pôde ser lida."
    return ""
