# Uso: pyinstaller --noconfirm empacotar/lara.spec
import sys
from pathlib import Path

raiz = Path(SPECPATH).parent
sys.path.insert(0, str(raiz))
from lara_search import VERSAO

versao = None
if sys.platform == "win32":
    from PyInstaller.utils.win32 import versioninfo as v

    numeros = tuple(int(n) for n in VERSAO.split(".")) + (0,)
    versao = v.VSVersionInfo(
        ffi=v.FixedFileInfo(filevers=numeros, prodvers=numeros),
        kids=[
            v.StringFileInfo([v.StringTable("041604B0", [
                v.StringStruct("FileDescription", "Lara Search"),
                v.StringStruct("ProductName", "Lara Search"),
                v.StringStruct("FileVersion", VERSAO),
                v.StringStruct("ProductVersion", VERSAO),
            ])]),
            v.VarFileInfo([v.VarStruct("Translation", [0x0416, 0x04B0])]),
        ],
    )

a = Analysis(
    [str(raiz / "empacotar" / "iniciar.py")],
    pathex=[str(raiz)],
    datas=[
        (str(raiz / "lara_search/tela/icone.png"), "lara_search/tela"),
        (str(raiz / "lara_search/ocr/por.traineddata"), "lara_search/ocr"),
    ],
    hiddenimports=["tesserocr"],
    excludes=["tkinter", "PIL", "lxml", "numpy", "pytest", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick"],
)
exe = EXE(
    PYZ(a.pure), a.scripts, exclude_binaries=True, name="LaraSearch",
    console=False, upx=False, icon=str(raiz / "empacotar/icone.ico") if sys.platform == "win32" else None, version=versao,
)
pasta = COLLECT(exe, a.binaries, a.datas, upx=False, name="LaraSearch")

if sys.platform == "darwin":  # só para o desenvolvedor testar no Mac
    BUNDLE(
        pasta,
        name="Lara Search.app",
        icon=str(raiz / "empacotar/icone.icns"),
        bundle_identifier="br.larasearch.app",
        version=VERSAO,
        info_plist={
            "CFBundleDevelopmentRegion": "pt_BR",
            "CFBundleLocalizations": ["pt_BR"],
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": True,
            "NSDocumentsFolderUsageDescription": "Para ler os documentos da pasta que você escolher.",
            "NSDesktopFolderUsageDescription": "Para ler os documentos da pasta que você escolher.",
            "NSDownloadsFolderUsageDescription": "Para ler os documentos da pasta que você escolher.",
            "NSRemovableVolumesUsageDescription": "Para ler os documentos do pen drive que você escolher.",
        },
    )
