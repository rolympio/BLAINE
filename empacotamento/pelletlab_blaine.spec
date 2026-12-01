# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: gera dist\PelletLabBlaine\PelletLabBlaine.exe (pasta, sem console)
import os

RAIZ = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(SPECPATH, "iniciar.py")],
    pathex=[RAIZ],
    datas=[(os.path.join(RAIZ, "blaine", "web"), os.path.join("blaine", "web"))],
    hiddenimports=["serial.tools.list_ports", "webview.platforms.edgechromium", "openpyxl"],
    excludes=["tkinter", "matplotlib", "numpy", "PIL"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PelletLabBlaine", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="PelletLabBlaine")
