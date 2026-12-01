# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: gera dist\PelletLabBlaine\PelletLabBlaine.exe (pasta, sem console)
import os

RAIZ = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(SPECPATH, "iniciar.py")],
    pathex=[RAIZ],
    datas=[(os.path.join(RAIZ, "blaine", "web"), os.path.join("blaine", "web")),
           (os.path.join(RAIZ, "blaine", "recursos", "pelletlab.ico"), os.path.join("blaine", "recursos"))],
    hiddenimports=["serial.tools.list_ports", "webview.platforms.edgechromium", "openpyxl", "fpdf"],
    excludes=["tkinter", "matplotlib", "numpy"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PelletLabBlaine", console=False,
          icon=os.path.join(RAIZ, "blaine", "recursos", "pelletlab.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="PelletLabBlaine")
