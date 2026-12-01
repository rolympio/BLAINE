@echo off
setlocal EnableExtensions
title PelletLab Blaine - Compilar e gerar instalador (Windows 11)
rem ---------------------------------------------------------------------------
rem  Gera dist\instalador\PelletLabBlaine-Setup-<versao>.exe, pronto para levar a outro PC.
rem  1. ambiente de build (Python 3.12 x64 via "py -3.12"), testes
rem  2. PyInstaller + autoteste do executavel (--teste-abertura)
rem  3. driver CP210x (obrigatorio): copiado do DriverStore deste PC, ou do zip da silabs.com em Downloads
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
"%PY%" -c "import blaine; print(blaine.__version__)" > dist\versao.txt
set /p VERSAO=<dist\versao.txt
if not defined VERSAO (echo FALHA ao ler a versao. & exit /b 1)
echo Versao: %VERSAO%

echo === 3/5 Driver CP210x ===
if exist "empacotamento\driver\CP210x\silabser.inf" goto driver_ok
if not exist "empacotamento\driver" mkdir "empacotamento\driver"
rem 1o: o driver que ja esta instalado neste PC (o adaptador da torre funciona aqui). O DriverStore e legivel sem admin.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d = Get-ChildItem \"$env:WINDIR\System32\DriverStore\FileRepository\" -Directory -Filter 'silabser.inf_*' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; if ($d -and (Test-Path (Join-Path $d.FullName 'silabser.inf'))) { New-Item -ItemType Directory -Force 'empacotamento\driver\CP210x' | Out-Null; Copy-Item -Recurse -Force (Join-Path $d.FullName '*') 'empacotamento\driver\CP210x'; Write-Output ('Driver copiado do Windows: ' + $d.Name) }"
if exist "empacotamento\driver\CP210x\silabser.inf" goto driver_ok
rem 2o: zip baixado pelo navegador (a silabs.com costuma recusar download por script)
set "ZIPDRV="
if exist "empacotamento\driver\CP210x_Universal_Windows_Driver.zip" set "ZIPDRV=empacotamento\driver\CP210x_Universal_Windows_Driver.zip"
if not defined ZIPDRV for /f "delims=" %%Z in ('dir /b /o-d "%USERPROFILE%\Downloads\CP210x_Universal_Windows_Driver*.zip" 2^>nul') do if not defined ZIPDRV set "ZIPDRV=%USERPROFILE%\Downloads\%%Z"
if defined ZIPDRV copy /y "%ZIPDRV%" "empacotamento\driver\cp210x.zip" >nul
if defined ZIPDRV echo Usando o driver baixado: %ZIPDRV%
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; if (-not (Test-Path 'empacotamento\driver\cp210x.zip')) { try { Invoke-WebRequest -UseBasicParsing 'https://www.silabs.com/documents/public/software/CP210x_Universal_Windows_Driver.zip' -OutFile 'empacotamento\driver\cp210x.zip' } catch { exit 1 } }; Expand-Archive -Force 'empacotamento\driver\cp210x.zip' 'empacotamento\driver\extraido'; $inf = Get-ChildItem 'empacotamento\driver\extraido' -Recurse -Filter silabser.inf | Select-Object -First 1; if (-not $inf) { exit 1 }; New-Item -ItemType Directory -Force 'empacotamento\driver\CP210x' | Out-Null; Copy-Item -Recurse -Force (Join-Path $inf.DirectoryName '*') 'empacotamento\driver\CP210x'"
if not exist "empacotamento\driver\CP210x\silabser.inf" (
  echo FALHA: driver CP210x nao encontrado. O driver de comunicacao e obrigatorio no instalador.
  echo        Ligue o adaptador da torre neste PC uma vez ^(o Windows instala o driver^) ou baixe
  echo        CP210x_Universal_Windows_Driver.zip em silabs.com pelo navegador ^(fica em Downloads^) e rode de novo.
  exit /b 1
)
:driver_ok
dir /b "empacotamento\driver\CP210x\*.cat" >nul 2>&1 || (echo FALHA: driver CP210x sem o arquivo .cat de assinatura. & exit /b 1)
echo Driver CP210x incluido.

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
if not defined ISCC if exist "%LOCALAPPDATA%\MicroscopiaAI\compilacao-dupla\runtimes\InnoSetup\ISCC.exe" set "ISCC=%LOCALAPPDATA%\MicroscopiaAI\compilacao-dupla\runtimes\InnoSetup\ISCC.exe"
if not defined ISCC for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
if not defined ISCC (
  powershell -NoProfile -Command "$k='HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1','HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1'; foreach($c in $k){ $l=(Get-ItemProperty $c -ErrorAction SilentlyContinue).InstallLocation; if($l -and (Test-Path (Join-Path $l 'ISCC.exe'))){ Join-Path $l 'ISCC.exe'; break } }" > dist\iscc.txt
  set /p ISCC=<dist\iscc.txt
)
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
