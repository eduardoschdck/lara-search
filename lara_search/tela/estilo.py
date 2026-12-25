"""Cores e aparência. A paleta vem do ícone (empacotar/lara-search-icone.webp)."""

import re

from PySide6.QtGui import QColor, QPalette

CORES = {
    "VERDE_ICONE": "#21ac6c",  # verde principal do ícone
    "VERDE": "#117a52",  # base do "L": botões e foco (branco por cima fica legível)
    "VERDE_ESCURO": "#0d6141",  # sombra do "L"
    "DESTAQUE": "#b5ecb0",  # brilho da lupa, suavizado: marca o termo encontrado
    "VERDE_CLARO": "#e2f4ea",
    "FUNDO": "#f2f8f5",
    "LINHA": "#d3e4db",
    "BORDA": "#8fb3a2",
    "TEXTO": "#16302a",
    "TEXTO_SUAVE": "#48625a",
}

_MODELO = """
* { font-size: 15px; color: @TEXTO; }
QMainWindow, QDialog, QMessageBox { background: @FUNDO; }
QWidget#topo { background: #ffffff; border-bottom: 1px solid @LINHA; }
QWidget#rodape { background: #ffffff; border-top: 1px solid @LINHA; }
QWidget#progresso { background: @VERDE_CLARO; border-bottom: 1px solid @LINHA; }
QWidget#concluido { background: @VERDE; }
QWidget#concluido QLabel { color: #ffffff; font-weight: 600; }
QLabel#fase { font-weight: 600; }
QProgressBar { background: #ffffff; border: 1px solid @BORDA; border-radius: 6px; min-height: 12px; max-height: 12px; }
QProgressBar::chunk { background: @VERDE_ICONE; border-radius: 5px; }
QScrollArea, QWidget#lista { background: @FUNDO; }
QLabel#total { font-size: 17px; font-weight: 600; }
QLabel#mensagem { background: @FUNDO; color: @TEXTO_SUAVE; font-size: 17px; padding: 40px; }
QFrame#cartao { background: #ffffff; border: 1px solid @LINHA; border-radius: 8px; }
QLabel#nome { font-size: 17px; font-weight: 600; }
QLabel#titulo { font-size: 22px; font-weight: 600; }
QLabel#secao { font-size: 16px; font-weight: 600; color: @VERDE_ESCURO; padding-top: 8px; }
QLabel#detalhe { color: @TEXTO_SUAVE; font-size: 14px; }
QLabel#onde { color: @VERDE_ESCURO; font-size: 14px; }
QLabel#trecho { padding: 4px 0; }
QLabel#balao { background: @VERDE_ESCURO; color: #ffffff; font-size: 16px; font-weight: 600; border-radius: 8px; padding: 12px 22px; }
QLabel#aviso { background: @VERDE_CLARO; color: @VERDE_ESCURO; border-left: 4px solid @VERDE_ICONE; padding: 6px 10px; font-size: 14px; }
QLineEdit { background: #ffffff; border: 1px solid @BORDA; border-radius: 6px; padding: 9px 12px; font-size: 18px; }
QLineEdit#menor { font-size: 15px; padding: 6px 12px; }
QLineEdit:focus { border: 2px solid @VERDE; padding: 8px 11px; }
QLineEdit#menor:focus { padding: 5px 11px; }
QPushButton { background: #ffffff; color: @VERDE_ESCURO; border: 1px solid @BORDA; border-radius: 6px; padding: 7px 16px; }
QPushButton:hover { background: @VERDE_CLARO; border-color: @VERDE; }
QPushButton:focus { border: 2px solid @VERDE; padding: 6px 15px; }
QPushButton:disabled { color: @BORDA; border-color: @LINHA; }
QPushButton#destaque { background: @VERDE_CLARO; border-color: @VERDE; font-weight: 600; }
QPushButton#principal { background: @VERDE; border-color: @VERDE; color: #ffffff; font-size: 17px; font-weight: 600; padding: 9px 28px; }
QPushButton#principal:hover { background: @VERDE_ESCURO; }
QMenu { background: #ffffff; border: 1px solid @BORDA; padding: 4px; }
QMenu::item { padding: 8px 24px 8px 14px; }
QMenu::item:selected { background: @VERDE_CLARO; color: @VERDE_ESCURO; }
QComboBox, QDateEdit { min-height: 30px; }
QTableWidget { background: #ffffff; }
QToolTip { background: #ffffff; color: @TEXTO; border: 1px solid @BORDA; }
"""

ESTILO = re.sub(r"@([A-Z_]+)", lambda m: CORES[m[1]], _MODELO)


def aplicar(app):
    app.setStyle("Fusion")
    c = QPalette()  # sempre claro, igual no Mac e no Windows
    for papel, cor in (
        ("Window", "FUNDO"), ("Base", None), ("AlternateBase", "FUNDO"), ("Button", None),
        ("Text", "TEXTO"), ("WindowText", "TEXTO"), ("ButtonText", "TEXTO"),
        ("PlaceholderText", "TEXTO_SUAVE"), ("Highlight", "VERDE"), ("HighlightedText", None),
        ("Link", "VERDE"), ("Accent", "VERDE"),
    ):
        c.setColor(getattr(QPalette.ColorRole, papel), QColor(CORES[cor] if cor else "#ffffff"))
    app.setPalette(c)
    app.setStyleSheet(ESTILO)
