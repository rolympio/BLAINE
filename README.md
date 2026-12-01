# PelletLab Blaine

Substituto moderno do WinBlaine (PC-Blaine Star for Windows, ZEB) para Windows 10/11, usado na
Planta Piloto de Pelotização para medir a superfície específica Blaine (método de permeabilidade ao ar)
de minério de ferro e pellet feed.

Mesma tecnologia do MicroscopiaAI: núcleo em Python, interface web numa janela própria (WebView2) e
executável gerado com PyInstaller, distribuído por um instalador Inno Setup que já instala o driver
USB/serial CP210x da torre.

Versão atual: **0.5.5** (ver [CHANGELOG.md](CHANGELOG.md)).

## O que o programa faz

- **Medição:** comunica com a torre PC-Blaine Star (9600 8N1, protocolo em [docs/PROTOCOLO_TORRE.md](docs/PROTOCOLO_TORRE.md)),
  mostra os tempos ao vivo e calcula o Blaine com a mesma fórmula do app antigo (paridade testada).
  A porta COM é detectada sozinha, sem o limite COM1–COM6 do WinBlaine.
- **Calibração** em aba própria: mede o padrão, calcula a constante K e só salva quando confirmada.
- **Histórico** classificável e filtrável (data, nome, densidade, material, período, série, avisos),
  com exportação Excel/CSV e importação dos arquivos do WinBlaine (.mb1/.mb2/.mb3) sem duplicar.
- **Pasta de cada ensaio:** toda análise concluída é salva em
  `Documentos\PelletLab Blaine\Ensaios\AAAA-MM\<data_hora>_reg<nº>_<amostra>\`, com PDF e CSV de mesmo nome.
- **Multi teste:** uma série de amostras medidas em sequência. Ao encerrar, o operador avalia as medições
  suspeitas (manter, retirar ou repetir; fica registrado quem e quando) e o programa gera o relatório
  combinado (PDF + CSV) na pasta da série, com estatística, gráfico do Blaine por amostra e da dispersão dos
  tempos, paginado em A4. Também é possível marcar testes no Histórico e juntá-los num relatório único.
- **Rastreabilidade no relatório:** operador, equipamento, porta, versão, calibração usada, fonte da
  temperatura, tempos brutos da torre e hash dos dados.
- **Vários equipamentos:** um driver por modelo (`blaine/equipamentos.py`), com calibrações e histórico
  por equipamento, para integrar um segundo Blaine mais antigo.

## Instalar em outro computador

Rode `PelletLabBlaine-Setup-<versão>.exe` (pede administrador por causa do driver). A opção
"Instalar o driver USB/serial da torre (Silicon Labs CP210x)" já vem marcada. Como o executável não é
assinado, o SmartScreen pode avisar: "Mais informações" → "Executar assim mesmo".

Dados (banco, logs, cópias de segurança) ficam em `%LOCALAPPDATA%\PelletLabBlaine`; os ensaios, em
`Documentos\PelletLab Blaine\Ensaios` (a pasta pode ser trocada em Equipamento e materiais).
Cada computador tem o seu próprio banco.

## Compilar o instalador

No Windows 11, com Python 3.12 (`py -3.12`):

```
COMPILAR_WIN11.bat
```

O script cria o ambiente de build, roda os testes, gera o executável com PyInstaller e faz o autoteste
(`--teste-abertura`). Em seguida, copia o driver CP210x já instalado no Windows ou usa o
`CP210x_Universal_Windows_Driver*.zip` da pasta Downloads: sem o driver, o build para. Por fim, gera
`dist\instalador\PelletLabBlaine-Setup-<versão>.exe` (Inno Setup 6, instalado pelo winget se faltar) e o ZIP portátil.

O logotipo e os dados do laboratório **não ficam no repositório** (ele é público): o build procura
`recursos\logo_vale.png` (ou `BLAINE_LOGO`) e a pasta `..\legado` com o `.reg` e os resultados do WinBlaine.

## Rodar sem compilar

```
py -m pip install -r requirements.txt pywebview
py -m blaine.desktop               # janela própria (WebView2)
py -m blaine.desktop --navegador   # no navegador padrão
```

Sem torre conectada, escolha a porta "Simulador" em Equipamento e materiais.

## Organização

- `blaine/calculo.py`, `protocolo.py`, `simulador.py`: núcleo (cálculo, protocolo da torre, simulador).
- `blaine/equipamentos.py`: um driver por modelo de Blaine.
- `blaine/banco.py`: SQLite (equipamentos, calibrações por equipamento e faixa, análises com rastreabilidade,
  materiais, séries do multi teste e avaliação dos suspeitos).
- `blaine/servico.py`: detecção da porta, verificação, medição e calibração em segundo plano.
- `blaine/servidor.py` + `blaine/web/index.html`: API local com token e interface.
- `blaine/relatorio_pdf.py`: relatório individual. `blaine/relatorio_multi.py`: relatório combinado com gráficos.
- `blaine/ensaios.py`: pasta de cada ensaio. `blaine/exportar.py`: Excel e CSV.
- `blaine/legado.py`, `blaine/importar.py`: leitura do registro e dos arquivos do WinBlaine.
- `blaine/desktop.py`: janela, barra de título e autoteste. `empacotamento/`: PyInstaller e Inno Setup.

## Próximos passos

Comparação entre históricos, medição em várias porosidades, termômetro da torre integrado e o driver do
segundo Blaine.

## Testes

```
py -m pip install -r requirements.txt pytest
py -m pytest
```
