"""Ponto de entrada do Lara Search."""

import multiprocessing
import sys
import time
from pathlib import Path


def principal():
    if sys.argv[1:2] == ["--autoteste"]:
        from .autoteste import executar

        return executar(sys.argv[2:])

    from PySide6.QtCore import QLibraryInfo, QLocale, QLockFile, QTranslator
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .nucleo import indice, registro
    from .nucleo.indexador import Indexador
    from .plataforma import pasta_dados, permitir_frente, preparar_programa
    from .tela.estilo import aplicar
    from .tela.janela import PEDIDO_MOSTRAR, Janela

    escondido = "--escondido" in sys.argv[1:]  # iniciado junto com o Windows
    pasta = pasta_dados()
    registro.configurar(pasta)
    preparar_programa()
    app = QApplication(sys.argv)
    app.setApplicationName("Lara Search")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "tela" / "icone.png")))
    QLocale.setDefault(QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil))
    tradutor = QTranslator(app)
    if tradutor.load("qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(tradutor)
    aplicar(app)

    trava = QLockFile(str(pasta / "aberto.lock"))
    trava.setStaleLockTime(0)
    pedido = pasta / PEDIDO_MOSTRAR
    if not trava.tryLock(200):
        if escondido:
            return 0
        # Pede à janela que já existe para aparecer.
        permitir_frente()
        try:
            pedido.touch()
            for _ in range(50):
                time.sleep(0.1)
                if not pedido.exists():
                    return 0
        except OSError:
            pass
        caixa = QMessageBox(QMessageBox.Icon.Information, "Lara Search", "O Lara Search já está aberto.")
        caixa.addButton("Entendi", QMessageBox.ButtonRole.AcceptRole)
        caixa.exec()
        return 0

    pedido.unlink(missing_ok=True)
    banco = pasta / "indice.db"
    indice.abrir(banco).close()
    janela = Janela(banco, Indexador(pasta), escondido)
    app.commitDataRequest.connect(lambda _: setattr(janela, "_de_verdade", True))  # o computador está desligando
    if not escondido:
        janela.show()
    return app.exec()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(principal())
