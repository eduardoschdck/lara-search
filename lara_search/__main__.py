"""Ponto de entrada do Lara Search."""

import multiprocessing
import sys
from pathlib import Path


def principal():
    if sys.argv[1:2] == ["--autoteste"]:
        from .autoteste import executar

        return executar(sys.argv[2:])

    from PySide6.QtCore import QLibraryInfo, QLocale, QLockFile, QTranslator
    from PySide6.QtGui import QColor, QIcon, QPalette
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .nucleo import indice, registro
    from .nucleo.indexador import Indexador
    from .plataforma import pasta_dados, preparar_programa
    from .tela.estilo import ESTILO
    from .tela.janela import Janela

    pasta = pasta_dados()
    registro.configurar(pasta)
    preparar_programa()
    app = QApplication(sys.argv)
    app.setApplicationName("Lara Search")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "tela" / "icone.png")))
    app.setStyle("Fusion")
    QLocale.setDefault(QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil))
    tradutor = QTranslator(app)
    if tradutor.load("qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(tradutor)
    cores = QPalette()  # sempre claro, igual no Mac e no Windows
    for papel, cor in (
        ("Window", "#f4f6f8"), ("Base", "#ffffff"), ("AlternateBase", "#f4f6f8"), ("Button", "#ffffff"),
        ("Text", "#1f2933"), ("WindowText", "#1f2933"), ("ButtonText", "#1f2933"),
        ("PlaceholderText", "#6b7785"), ("Highlight", "#1d5fa8"), ("HighlightedText", "#ffffff"),
    ):
        cores.setColor(getattr(QPalette.ColorRole, papel), QColor(cor))
    app.setPalette(cores)
    app.setStyleSheet(ESTILO)

    trava = QLockFile(str(pasta / "aberto.lock"))
    trava.setStaleLockTime(0)
    if not trava.tryLock(200):
        caixa = QMessageBox(QMessageBox.Icon.Information, "Lara Search", "O Lara Search já está aberto.")
        caixa.addButton("Entendi", QMessageBox.ButtonRole.AcceptRole)
        caixa.exec()
        return 0

    banco = pasta / "indice.db"
    indice.abrir(banco).close()
    janela = Janela(banco, Indexador(pasta))
    janela.show()
    return app.exec()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(principal())
