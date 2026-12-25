"""Ícone perto do relógio e início junto com o Windows."""

from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from ..plataforma import definir_inicio, inicia_junto, pode_iniciar_junto
from . import preferencias

COMO_FECHAR = 'Para fechar de verdade, clique no ícone do Lara Search perto do relógio e escolha "Fechar de verdade".'


class Bandeja(QObject):
    def __init__(self, janela, pasta: Path, escondido=False):
        super().__init__(janela)
        self._janela, self._pasta = janela, pasta
        self._icone = None
        self._perguntando = False
        if escondido or self.ligada:
            self._mostrar_icone()

    @property
    def disponivel(self) -> bool:
        return pode_iniciar_junto()

    @property
    def ligada(self) -> bool:
        return pode_iniciar_junto() and inicia_junto()

    @property
    def ativa(self) -> bool:
        """Há um ícone perto do relógio? Sem ele, o X não pode esconder a janela."""
        return self._icone is not None and self._icone.isVisible()

    def _mostrar_icone(self):
        if self._icone is None:
            self._icone = QSystemTrayIcon(QApplication.windowIcon(), self)
            self._icone.setToolTip("Lara Search")
            self._menu = QMenu()
            self._menu.addAction("Abrir o Lara Search", self._janela.mostrar_janela)
            self._menu.addAction("Fechar de verdade", self._janela.fechar_de_verdade)
            self._icone.setContextMenu(self._menu)
            self._icone.activated.connect(self._clicou)
            self._icone.messageClicked.connect(self._janela.mostrar_janela)
        self._icone.show()
        QApplication.setQuitOnLastWindowClosed(False)

    def _clicou(self, como):
        if como != QSystemTrayIcon.ActivationReason.Context:
            self._janela.mostrar_janela()

    def avisar(self, texto: str):
        """Com a janela escondida, um aviso do próprio Windows. Clicar nele abre a janela."""
        self._icone.showMessage("Lara Search", texto, QSystemTrayIcon.MessageIcon.Information)

    def esconder_icone(self):
        if self._icone is not None:
            self._icone.hide()
        QApplication.setQuitOnLastWindowClosed(True)

    def mudar(self, ligar: bool) -> bool:
        if not definir_inicio(ligar):
            self._janela._avisar("Não foi possível mudar esta opção agora. Tente de novo mais tarde.")
            return False
        if ligar:
            self._mostrar_icone()
        else:
            self.esconder_icone()
        return True

    def perguntar(self):
        """Uma única vez. Depois, a opção fica no botão "Mais"."""
        if not self._janela.isVisible():  # fechou logo depois de abrir
            return
        if self._perguntando or not self.disponivel or self.ligada or preferencias.ler(self._pasta).get("perguntou_inicio"):
            return
        self._perguntando = True
        caixa = QMessageBox(
            QMessageBox.Icon.Question, "Lara Search", "Quer que o Lara Search abra sozinho quando o computador ligar?", parent=self._janela)
        caixa.setInformativeText(
            "Ele fica quieto perto do relógio e mantém a busca em dia. O X da janela só vai escondê-la.\n\n"
            f'{COMO_FECHAR}\n\nVocê pode mudar isso depois, no botão "Mais".')
        sim = caixa.addButton("Sim, abrir sozinho", QMessageBox.ButtonRole.AcceptRole)
        nao = caixa.addButton("Não", QMessageBox.ButtonRole.RejectRole)
        caixa.setDefaultButton(nao)
        caixa.exec()
        preferencias.gravar(self._pasta, perguntou_inicio=True)
        self._perguntando = False
        if caixa.clickedButton() is sim:
            self.mudar(True)

    def pode_esconder(self) -> bool:
        """Chamado no X. Na primeira vez, explica. Devolve False se a pessoa preferir fechar de verdade."""
        if preferencias.ler(self._pasta).get("explicou_x"):
            return True
        caixa = QMessageBox(QMessageBox.Icon.Information, "Lara Search", "O Lara Search vai continuar aberto perto do relógio.", parent=self._janela)
        caixa.setInformativeText(f"Assim a busca fica sempre em dia.\n\n{COMO_FECHAR}")
        entendi = caixa.addButton("Entendi", QMessageBox.ButtonRole.AcceptRole)
        fechar = caixa.addButton("Fechar de verdade", QMessageBox.ButtonRole.DestructiveRole)
        caixa.setDefaultButton(entendi)
        caixa.setEscapeButton(entendi)
        caixa.exec()
        preferencias.gravar(self._pasta, explicou_x=True)
        return caixa.clickedButton() is not fechar
