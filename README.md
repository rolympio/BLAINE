# PelletLab Blaine

Substituto moderno do WinBlaine (PC-Blaine Star for Windows, ZEB) para Windows 10/11,
usado na Planta Piloto de Pelotização.

## Estado

- **Etapa 1 (concluída):** protocolo serial da torre decodificado e fórmula do Blaine confirmada contra o app antigo. Ver [docs/PROTOCOLO_TORRE.md](docs/PROTOCOLO_TORRE.md).
- **Etapa 2 (concluída):** núcleo em Python (`blaine/`): cálculo, comunicação com a torre e simulador, com testes de paridade.
- **Etapa 3 (em andamento):** interface (mesma stack do MicroscopiaAI): medição, calibração, histórico, equipamentos, relatório PDF e Excel/CSV.
- **Multi teste (0.5.0):** séries de amostras medidas em sequência e relatório combinado (tela, PDF e CSV) com estatística e gráficos; também a partir de testes marcados no Histórico.
- Etapa 4: comparação de históricos e multi-porosidade.

## Abrir o programa (sem compilar)

```
py -m pip install -r requirements.txt pywebview
py -m blaine.desktop               # janela própria (WebView2)
py -m blaine.desktop --navegador   # no navegador padrão
```

Banco de dados, logs e exportações ficam em `%LOCALAPPDATA%\PelletLabBlaine`.
Sem torre conectada, escolha a porta "Simulador" na aba Equipamento e materiais.

## Compilar o executável

`COMPILAR_WIN11.bat` cria o ambiente de build, roda os testes, gera `dist\PelletLabBlaine\PelletLabBlaine.exe`,
faz o autoteste (`--teste-abertura`) e o ZIP portátil.

## Organização

- `blaine/calculo.py`, `protocolo.py`, `simulador.py`: núcleo (etapa 2).
- `blaine/equipamentos.py`: um driver por modelo de Blaine; para integrar outro equipamento antigo, captura-se o protocolo e registra-se um novo driver.
- `blaine/banco.py`: SQLite (equipamentos, calibrações por equipamento e faixa, análises com rastreabilidade, materiais).
- `blaine/servico.py`: detecção da porta, verificação, medição e calibração em segundo plano.
- `blaine/servidor.py` + `blaine/web/index.html`: API local com token e interface.
- `blaine/ensaios.py`: pasta de cada ensaio (PDF + CSV). `blaine/relatorio_multi.py`: relatório combinado com gráficos.
- `blaine/exportar.py`: Excel e CSV. `blaine/desktop.py`: janela e autoteste.

## Testes

```
pip install -r requirements.txt pytest
python -m pytest
```
