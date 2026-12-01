@echo off
setlocal EnableExtensions
title PelletLab Blaine - Compilar versao Windows 11
rem ---------------------------------------------------------------------------
rem  Compila o PelletLab Blaine (Windows 10/11 x64), roda os testes e o autoteste
rem  do executavel e cria o ZIP portatil em dist\.
rem  Uso:  COMPILAR_WIN11.bat            (requer Python 3.12 x64 via "py -3.12")
rem  Variavel opcional: BLAINE_VENV_BUILD = pasta do ambiente virtual de build
rem ---------------------------------------------------------------------------
set "RAIZ=%~dp0"
cd /d "%RAIZ%"
if not defined BLAINE_VENV_BUILD set "BLAINE_VENV_BUILD=%LOCALAPPDATA%\PelletLabBlaine\venv-build"
py -3.12 --version >nul 2>&1
if errorlevel 1 (echo AUSENTE: Python 3.12 x64 ^(instale em python.org^). & exit /b 1)
if not exist "%BLAINE_VENV_BUILD%\Scripts\python.exe" py -3.12 -m venv "%BLAINE_VENV_BUILD%" || exit /b 1
set "PY=%BLAINE_VENV_BUILD%\Scripts\python.exe"
"%PY%" -m pip install --upgrade pip >nul
"%PY%" -m pip install -r requirements.txt pywebview pyinstaller pytest || exit /b 1
echo === Testes ===
"%PY%" -m pytest -q || (echo FALHA nos testes. & exit /b 1)
echo === Compilando ===
"%PY%" -m PyInstaller --noconfirm --clean --distpath dist --workpath build empacotamento\pelletlab_blaine.spec || exit /b 1
echo === Autoteste do executavel ===
"dist\PelletLabBlaine\PelletLabBlaine.exe" --teste-abertura > dist\autoteste.txt 2>&1
type dist\autoteste.txt
findstr /c:"teste-abertura OK" dist\autoteste.txt >nul || (echo FALHA no autoteste. & exit /b 1)
for /f "usebackq delims=" %%V in (`"%PY%" -c "import blaine; print(blaine.__version__)"`) do set "VERSAO=%%V"
powershell -NoProfile -Command "Compress-Archive -Force -Path dist\PelletLabBlaine -DestinationPath dist\PelletLabBlaine_%VERSAO%_win11.zip"
echo.
echo PRONTO: dist\PelletLabBlaine\PelletLabBlaine.exe
echo ZIP:    dist\PelletLabBlaine_%VERSAO%_win11.zip
exit /b 0
