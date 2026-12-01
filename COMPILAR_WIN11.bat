@echo off
setlocal EnableExtensions
title PelletLab Blaine - Compilar e gerar instalador (Windows 11)
rem ---------------------------------------------------------------------------
rem  Gera dist\instalador\PelletLabBlaine-Setup-<versao>.exe, pronto para levar a outro PC.
rem  1. ambiente de build (Python 3.12 x64 via "py -3.12"), testes
rem  2. PyInstaller + autoteste do executavel (--teste-abertura)
rem  3. driver CP210x da Silicon Labs (baixado uma vez para empacotamento\driver\CP210x)
rem  4. logotipo (recursos\logo_vale.png, BLAINE_LOGO ou o do MicroscopiaAI) e ..\legado (materiais e historico)
rem  5. Inno Setup 6 (instalado pelo winget se faltar) -> instalador
rem  Variaveis opcionais: BLAINE_VENV_BUILD, BLAINE_LOGO (caminho do logo_vale.png)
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

echo === 1/5 Testes ===
"%PY%" -m pytest -q || (echo FALHA nos testes. & exit /b 1)

echo === 2/5 Executavel ===
"%PY%" -m PyInstaller --noconfirm --clean --distpath dist --workpath build empacotamento\pelletlab_blaine.spec || exit /b 1
"dist\PelletLabBlaine\PelletLabBlaine.exe" --teste-abertura > dist\autoteste.txt 2>&1
type dist\autoteste.txt
findstr /c:"teste-abertura OK" dist\autoteste.txt >nul || (echo FALHA no autoteste. & exit /b 1)
for /f "usebackq delims=" %%V in (`"%PY%" -c "import blaine; print(blaine.__version__)"`) do set "VERSAO=%%V"

echo === 3/5 Driver CP210x ===
if exist "empacotamento\driver\CP210x\silabser.inf" goto driver_ok
if not exist "empacotamento\driver" mkdir "empacotamento\driver"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing 'https://www.silabs.com/documents/public/software/CP210x_Universal_Windows_Driver.zip' -OutFile 'empacotamento\driver\cp210x.zip'; Expand-Archive -Force 'empacotamento\driver\cp210x.zip' 'empacotamento\driver\extraido'; $inf = Get-ChildItem 'empacotamento\driver\extraido' -Recurse -Filter silabser.inf | Select-Object -First 1; if (-not $inf) { exit 1 }; New-Item -ItemType Directory -Force 'empacotamento\driver\CP210x' | Out-Null; Copy-Item -Recurse -Force (Join-Path $inf.DirectoryName '*') 'empacotamento\driver\CP210x'"
if not exist "empacotamento\driver\CP210x\silabser.inf" (
  echo AVISO: driver CP210x nao baixado. O instalador sai SEM o driver.
  echo        Baixe CP210x_Universal_Windows_Driver.zip em silabs.com e extraia em empacotamento\driver\CP210x
)
:driver_ok

echo === 4/5 Logotipo ===
if not exist "recursos" mkdir "recursos"
if defined BLAINE_LOGO if exist "%BLAINE_LOGO%" copy /y "%BLAINE_LOGO%" "recursos\logo_vale.png" >nul
if not exist "recursos\logo_vale.png" if exist "D:\Projetos\MicroscopiaAI\engine\v0.4\recursos\logo_vale.png" copy /y "D:\Projetos\MicroscopiaAI\engine\v0.4\recursos\logo_vale.png" "recursos\logo_vale.png" >nul
if not exist "recursos\logo_vale.png" (
  echo AVISO: logo_vale.png nao encontrado. Copie-o para recursos\logo_vale.png ou defina BLAINE_LOGO.
  echo        Sem ele, o instalador sai sem logotipo ^(da para escolher depois no programa^).
)

echo === Dados do WinBlaine (materiais e historico) ===
if exist "..\legado" (
  if not exist "recursos\legado" mkdir "recursos\legado"
  copy /y "..\legado\*.reg" "recursos\legado\" >nul 2>&1
  if exist "..\legado\Resultados Blaine" xcopy /e /i /y /q "..\legado\Resultados Blaine" "recursos\legado\Resultados Blaine" >nul
  echo Incluidos: ..\legado ^(materiais do .reg e historico .mb^)
) else (
  echo AVISO: pasta ..\legado nao encontrada: o instalador sai sem materiais e historico do WinBlaine.
)

echo === 5/5 Instalador ===
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo Inno Setup 6 ausente: instalando pelo winget...
  winget install -e --id JRSoftware.InnoSetup --accept-source-agreements --accept-package-agreements
  if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
  if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
)
if not defined ISCC (echo AUSENTE: Inno Setup 6 ^(jrsoftware.org^). & exit /b 1)
"%ISCC%" /Qp /DVersao=%VERSAO% empacotamento\instalador.iss || exit /b 1
powershell -NoProfile -Command "Compress-Archive -Force -Path dist\PelletLabBlaine -DestinationPath dist\PelletLabBlaine_%VERSAO%_portatil.zip"
echo.
echo PRONTO
echo   Instalador: dist\instalador\PelletLabBlaine-Setup-%VERSAO%.exe
echo   Portatil:   dist\PelletLabBlaine_%VERSAO%_portatil.zip
exit /b 0
