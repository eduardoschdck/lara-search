"""Janela "Preciso de ajuda": mostra o diagnóstico antes de salvar. Nada é enviado."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout

from .balao import Balao
from .cartao import rotulo

NOME = "Diagnóstico do Lara Search.txt"


class JanelaAjuda(QDialog):
    def __init__(self, pai, texto):
        super().__init__(pai, windowTitle="Preciso de ajuda")
        self.resize(720, 640)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(12)
        v.addWidget(rotulo("Salve este texto e envie a quem cuida do seu computador, por e-mail ou WhatsApp.", "nome"))
        v.addWidget(rotulo("Ele só tem números e códigos. Não tem nomes de arquivos ou de pastas, nem o que você buscou, nem o que está "
                           "escrito nos documentos. O Lara Search não envia nada pela internet.", "detalhe"))
        self.texto = QPlainTextEdit(texto, readOnly=True)
        self.texto.setAccessibleName("Texto do diagnóstico")
        v.addWidget(self.texto, 1)
        b = QHBoxLayout()
        b.addStretch()
        self.salvar = QPushButton("Salvar arquivo", objectName="principal")
        self.salvar.clicked.connect(self._salvar)
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.accept)
        b.addWidget(self.salvar)
        b.addWidget(fechar)
        v.addLayout(b)
        self.balao = Balao(self)

    def _salvar(self):
        mesa = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
        caminho, _ = QFileDialog.getSaveFileName(self, "Onde salvar", str(Path(mesa) / NOME), "Texto (*.txt)")
        if not caminho:
            return
        try:
            Path(caminho).write_text(self.texto.toPlainText(), "utf-8")
            self.balao.mostrar("Salvo. Agora envie este arquivo a quem ajuda você")
        except OSError:
            self.balao.mostrar("Não foi possível salvar aqui. Escolha outra pasta")
