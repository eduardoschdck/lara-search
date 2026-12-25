"""Pen drives e HDs externos: a pergunta ao conectar e a lista em "Onde procurar"."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import textos
from .cartao import rotulo


class PerguntaExterno(QDialog):
    """Nada é lido antes do "Sim". Fechar sem responder deixa a pergunta para a próxima vez."""

    respondeu = Signal(str, bool, str)

    def __init__(self, pai, e: dict):
        super().__init__(pai, windowTitle="Lara Search")
        self.id = e["id"]
        self._nome = e["nome"]
        self.setMinimumWidth(500)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(12)
        v.addWidget(rotulo("Incluir este pen drive ou HD externo na busca?", "nome"))
        linha = QHBoxLayout()
        linha.addWidget(QLabel("Nome:"))
        self.nome = QLineEdit(e["nome"], maxLength=40)
        self.nome.setAccessibleName("Nome para reconhecer este pen drive")
        linha.addWidget(self.nome, 1)
        v.addLayout(linha)
        v.addWidget(rotulo("Escolha um nome fácil de reconhecer, como \"Pen drive azul\". Nada é gravado nele.", "detalhe"))
        v.addWidget(rotulo("O texto dos documentos ficará guardado neste computador, mesmo depois de retirar. "
                           "Se ele for de outra pessoa, escolha \"Não\"."))
        b = QHBoxLayout()
        b.addStretch()
        self.sim, self.nao = QPushButton("Sim, incluir", objectName="principal"), QPushButton("Não")
        self.sim.clicked.connect(lambda: self._responder(True))
        self.nao.clicked.connect(lambda: self._responder(False))
        for w in (self.sim, self.nao):
            w.setAutoDefault(False)
            b.addWidget(w)
        v.addLayout(b)

    def _responder(self, incluir):
        self.respondeu.emit(self.id, incluir, self.nome.text().strip() or self._nome)
        self.accept()


class JanelaExternos(QDialog):
    responder = Signal(str, bool, str)

    def __init__(self, pai):
        super().__init__(pai, windowTitle="Pen drives e HDs externos")
        self.resize(640, 420)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        v.addWidget(rotulo("Os incluídos continuam na busca mesmo depois de retirados. Tirar da busca não apaga nada deles.", "detalhe"))
        self._rolagem = QScrollArea(widgetResizable=True)
        self._rolagem.setFrameShape(QScrollArea.Shape.NoFrame)
        v.addWidget(self._rolagem, 1)
        fechar = QPushButton("Fechar")
        fechar.setAutoDefault(False)
        fechar.clicked.connect(self.accept)
        v.addWidget(fechar, alignment=Qt.AlignmentFlag.AlignRight)
        self._mostrado = None

    def atualizar(self, estado: list[dict]):
        if estado == self._mostrado:
            return  # não mexe na tela enquanto a pessoa lê
        self._mostrado = [dict(e) for e in estado]
        pagina = QWidget(objectName="lista")
        v = QVBoxLayout(pagina)
        v.setContentsMargins(0, 0, 0, 0)
        if not estado:
            v.addWidget(rotulo("Nenhum por enquanto. Conecte um pen drive ou HD externo, e ele aparece aqui.", "detalhe"))
        for e in estado:
            linha = QFrame(objectName="cartao")
            h = QHBoxLayout(linha)
            h.setContentsMargins(16, 12, 16, 12)
            t = QVBoxLayout()
            t.addWidget(rotulo(e["nome"], "nome"))
            t.addWidget(rotulo(textos.externo(e), "detalhe"))
            h.addLayout(t, 1)
            b = QPushButton("Tirar da busca" if e["incluir"] else "Incluir na busca")
            b.setAutoDefault(False)
            b.setAccessibleName(f"{b.text()}: {e['nome']}")
            b.clicked.connect(lambda _=False, x=e: self._clicou(x))
            h.addWidget(b)
            v.addWidget(linha)
        v.addStretch()
        self._rolagem.setWidget(pagina)

    def _clicou(self, e):
        if e["incluir"]:
            if self._confirmar(e):
                self.responder.emit(e["id"], False, e["nome"])
            return
        p = PerguntaExterno(self, e)
        p.respondeu.connect(self.responder)
        p.exec()
        p.deleteLater()

    def _confirmar(self, e) -> bool:
        caixa = QMessageBox(QMessageBox.Icon.Question, "Lara Search", f"Tirar \"{e['nome']}\" da busca?", parent=self)
        caixa.setInformativeText("O Lara Search apaga só o que guardou para a busca. Os arquivos dele não são tocados.\n\n"
                                 "Para incluir de novo, será preciso conectar e esperar a leitura.")
        sim = caixa.addButton("Tirar da busca", QMessageBox.ButtonRole.AcceptRole)
        caixa.setDefaultButton(caixa.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
        caixa.exec()
        return caixa.clickedButton() is sim
