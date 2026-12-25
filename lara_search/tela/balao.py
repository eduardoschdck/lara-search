"""Aviso curto que aparece sobre a janela e some sozinho."""

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QLabel

TEMPO = 4000  # milésimos de segundo


class Balao(QLabel):
    def __init__(self, janela):
        super().__init__(janela, objectName="balao", alignment=Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._relogio = QTimer(self, singleShot=True)
        self._relogio.timeout.connect(self.hide)
        janela.installEventFilter(self)
        self.hide()

    def mostrar(self, texto):
        self.setText(texto)
        self.setAccessibleName(texto)
        self._posicionar()
        self.show()
        self.raise_()
        self._relogio.start(TEMPO)

    def eventFilter(self, _, evento):
        if evento.type() == QEvent.Type.Resize and self.isVisible():
            self._posicionar()
        return False

    def _posicionar(self):
        self.adjustSize()
        j = self.parentWidget()
        self.move((j.width() - self.width()) // 2, j.height() - self.height() - 90)
