; Instalador do PelletLab Blaine (Inno Setup 6). Gerado por COMPILAR_WIN11.bat.
; Pede administrador para instalar o driver USB/serial CP210x (Silicon Labs) junto com o programa.
; A desinstalação remove o programa; NÃO remove dados (banco, relatórios, cópias e logs ficam em
; %LOCALAPPDATA%\PelletLabBlaine) nem o driver.

#ifndef Versao
  #define Versao "0.0.0"
#endif
#ifndef Origem
  #define Origem "..\dist\PelletLabBlaine"
#endif
#ifndef SaidaDir
  #define SaidaDir "..\dist\instalador"
#endif

#if FileExists(AddBackslash(SourcePath) + "driver\CP210x\silabser.inf")
  #define TemDriver
#endif
#if DirExists(AddBackslash(SourcePath) + "..\recursos\legado")
  #define TemLegado
#endif
#if FileExists(AddBackslash(SourcePath) + "..\recursos\logo_vale.png")
  #define TemLogo
#endif

[Setup]
AppId={{B7E2C4A1-5D3F-4E8B-9A61-2C7F0D4E9B13}
AppName=PelletLab Blaine
AppVersion={#Versao}
AppVerName=PelletLab Blaine {#Versao}
AppPublisher=Planta Piloto de Pelotização
DefaultDirName={autopf}\PelletLab Blaine
DefaultGroupName=PelletLab Blaine
DisableProgramGroupPage=yes
PrivilegesRequired=admin
OutputDir={#SaidaDir}
OutputBaseFilename=PelletLabBlaine-Setup-{#Versao}
SetupIconFile=..\blaine\recursos\pelletlab.ico
UninstallDisplayIcon={app}\PelletLabBlaine.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=PelletLab Blaine {#Versao}
CloseApplications=yes
SetupLogging=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
#ifdef TemDriver
Name: "driver"; Description: "Instalar o driver USB/serial da torre (Silicon Labs CP210x)"; GroupDescription: "Torre Blaine:"
#endif
Name: "atalho_area"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "{#Origem}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef TemLogo
Source: "..\recursos\logo_vale.png"; DestDir: "{app}\recursos"; Flags: ignoreversion
#endif
#ifdef TemLegado
Source: "..\recursos\legado\*"; DestDir: "{app}\recursos\legado"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif
#ifdef TemDriver
Source: "driver\CP210x\*"; DestDir: "{app}\driver\CP210x"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif

[Icons]
Name: "{group}\PelletLab Blaine"; Filename: "{app}\PelletLabBlaine.exe"; WorkingDir: "{app}"
Name: "{group}\Desinstalar PelletLab Blaine"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PelletLab Blaine"; Filename: "{app}\PelletLabBlaine.exe"; WorkingDir: "{app}"; Tasks: atalho_area

[Run]
#ifdef TemDriver
Filename: "{sys}\pnputil.exe"; Parameters: "/add-driver ""{app}\driver\CP210x\silabser.inf"" /install"; StatusMsg: "Instalando o driver USB/serial CP210x..."; Flags: runhidden waituntilterminated; Tasks: driver
#endif
Filename: "{app}\PelletLabBlaine.exe"; Description: "Abrir o PelletLab Blaine"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent runasoriginaluser
