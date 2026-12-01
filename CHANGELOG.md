# Histórico de versões

## 0.5.5
- Materiais da literatura (41): minerais de minério de ferro, rochas e produtos típicos, ganga, aditivos da pelotização
  e referências do Blaine, com densidade, faixa e referência (Handbook of Mineralogy, ASTM C204/NIST SRM 114).
  Ficam separados dos materiais do laboratório, que nunca são sobrescritos. Aviso ao usar: densidade de mineral
  puro não é a da amostra; para laudo, use a medida em picnômetro.

## 0.5.4 — 01/12/2026
- PDF e CSV com o mesmo nome da pasta (`<data_hora>_reg<nº>_<amostra>` e `<data_hora>_serie<nº>_<nome>`),
  sem caracteres inválidos no Windows. "Gerar PDF" grava na pasta do ensaio.

## 0.5.3
- Relatório combinado paginado em A4: gráficos divididos por página na mesma escala, com "(continuação)";
  tabelas repetem o cabeçalho; assinaturas inteiras na última página. Testado com 5, 20 e 60 amostras.

## 0.5.2
- Multi teste: medições suspeitas (aviso da medição, recusada, Blaine a mais de 10 % da mediana da série,
  tempos com CV acima de 2 %) são avaliadas pelo operador ao encerrar: manter, retirar ou repetir.
  Decisão, quem avaliou e quando vão para o PDF e o CSV; suspeitos marcados com (*) e em laranja.

## 0.5.1
- Encerrar a série gera na hora o relatório combinado (PDF + CSV) na pasta da série, com índice e atalhos
  para as pastas individuais.

## 0.5.0
- Multi teste: séries de amostras medidas em sequência; relatório combinado com estatística e gráficos;
  seleção de testes no Histórico para juntar num relatório; filtro por série.
- Nome da amostra obrigatório; a numeração continua a do WinBlaine.

## 0.4.1
- Cada análise salva em pasta própria com PDF e CSV; botões para abrir a pasta.
- Driver CP210x obrigatório no instalador (copiado do Windows ou do zip da Silicon Labs).

## 0.4.0
- Relatório PDF no padrão do MicroscopiaAI (logo, cabeçalho do laboratório), aba Relatório, barra de título
  azul, cópia de segurança e restauração, instalador Inno Setup com o driver CP210x.
- Primeira abertura importa materiais e histórico do WinBlaine e usa a calibração de fábrica da tela do app antigo.

## 0.3.0
- Interface: medição, calibração em aba própria, histórico classificável, equipamentos com driver por modelo,
  detecção automática da porta, exportação Excel/CSV.

## 0.2.0
- Núcleo em Python: cálculo com paridade ao WinBlaine, protocolo da torre, simulador e leitura do histórico antigo.
