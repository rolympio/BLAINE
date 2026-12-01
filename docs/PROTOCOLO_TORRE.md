# Protocolo serial da torre PC-Blaine Star (versão 0, decodificado da captura de 30/11/2026)

Fonte: `COM3 Monitoring Session.spm` (Eltima Serial Port Monitor), 17:43 a 18:10, cerca de 253 mil pacotes. Conferido contra `resultado de análise do winblaine.txt`.

Legenda de confiança: [Certo] visto na captura, [Provável] inferência forte, [Suposição] precisa confirmar.

## 1. Configuração da porta [Certo]

- 9600 baud, 8 bits, sem paridade, 1 stop bit (8N1).
- Sem controle de fluxo; DTR e RTS ficam desligados.
- Timeouts de leitura usados pelo app: total = 100 ms/byte + 1000 ms.
- O app **abre e fecha a porta a cada operação**: não mantém a COM aberta.

## 2. Comandos (1 byte enviado pelo PC) [Certo]

| Byte | Resposta da torre | Uso observado |
|---|---|---|
| `0x01` | `0\r` após ~1,8 s | Enviado ao abrir telas/conectar. [Provável] "verificar torre / pronta". |
| `0x05` | nenhuma | Inicia uma medição (ou teste de torre). |
| `0x18` | `8\r` = ocupada, `0\r` = terminou (`3\r` visto como resposta a `0x05`: não pronta) | Consulta de estado, repetida em laço (~70 vezes por segundo) enquanto mede. |
| `0x17` | `NNNNNNNN\r` (8 dígitos) | Lê o tempo medido, em **milissegundos**. Ex.: `00074758` = 74,758 s. |
| `0x07` | nenhuma | Enviado logo após ler o tempo. [Provável] reset/confirmação do fim. |

Respostas são texto ASCII terminado em CR (`\r`).

## 3. Sequência de uma medição [Certo]

```
abre COM3 (9600 8N1)
-> 0x05                      inicia
-> 0x18  <- "8\r"            repete enquanto ocupada (~136 s numa medição normal)
-> 0x18  <- "0\r"            terminou
-> 0x17  <- "00074758\r"     tempo = 74,758 s
fecha COM3
abre COM3
-> 0x07                      finaliza
fecha COM3
```

O relatório mostrou `Time1 = 074,75`: o app **trunca** para 2 casas (não arredonda). [Provável]

## 4. O que aconteceu na sessão [Certo]

| Início (min:s) | Operação | Tempo lido |
|---|---|---|
| 00:52 | Teste de torre | 2,396 s |
| 06:08 | Teste de torre | 2,425 s |
| 10:14 | Medição iniciada e **cancelada** após 21 s | (nada) |
| 11:50 | Medição iniciada e **cancelada** após 6 s | (nada) |
| 12:17 | Medição iniciada, terminou em só 12 s | 74,308 s |
| 12:59 | Medição | 74,687 s |
| 15:15 | Medição (= análise do relatório) | 74,758 s |
| 17:31 | Medição iniciada; a captura acabou antes da leitura | (nada) |

**Achado importante [Provável]:** cancelar no app antigo apenas fecha a porta. Não envia nenhum comando de parada, e a torre continua medindo. A medição de 12:17 terminou em 12 s porque a torre já estava rodando desde 10:14 (10:14 + ~135 s = 12:29). Isso é um defeito do app antigo; o app novo deve tratar o cancelamento de forma explícita.

## 5. Cálculo [Provável]

Conferido com os dados do relatório:

- Massa da amostra: `m = ρ · V · (1 − e)` = 5,18 × 7,95 × 0,5002 = **20,6 g** (bate exatamente).
- Superfície específica pela fórmula EN 196-6 / ASTM C204:
  `S = K · √(e³) · √t / (ρ · (1 − e) · √(0,1·η))`, com η = viscosidade do ar na temperatura do ensaio (Pa·s).
  Com K = 2,05164, e = 0,4998, t = 74,758 s, ρ = 5,18 e η(24 °C) ≈ 1,83 a 1,85 × 10⁻⁵ Pa·s, o resultado fica entre 1779 e 1787 cm²/g. O relatório mostra **1780**.
- Constante do aparelho (calibração): `K = S₀ · ρ₀ · (1 − e₀) · √(0,1·η₀) / (√(e₀³) · √t₀)`.

Falta confirmar a tabela exata de viscosidade × temperatura que o app usa, e se ele arredonda ou trunca o resultado final.


## 5b. Torre desligada (captura de 01/12/2026, 08:27 a 08:29 de Brasília) [Certo]

- O adaptador abre normalmente (COM3, 9600 8N1). O app envia `0x01` e depois `0x18` em laço.
- Sem a torre, cada leitura espera o timeout completo (~1,2 s) e volta vazia. O app **repete para sempre**: foram 41 tentativas (49 s) até fechar.
- Ao medir (`0x05`), mesmo comportamento: 52 consultas vazias (63 s), tela parada em "Measuring (Time 1)" 0,00 s, **nenhuma mensagem de erro**.
- **Stop Action não envia nenhum comando**: só fecha a porta. Isso confirma o achado do cancelamento (seção 4).

### Regras para o app novo
1. Torre "não responde" = **3 consultas seguidas sem resposta** (~3,6 s). Mostrar: "A torre não responde. Verifique se está ligada e se o cabo serial está conectado." Em operação normal a torre responde dezenas de vezes por segundo, então 3 silêncios seguidos não acontecem por acaso. [Provável]
2. Na primeira verificação (`0x01`), tolerar até **5 s**: na captura normal a primeira resposta levou 1,8 s. [Certo]
3. Limite total de uma medição: configurável, padrão **1800 s**, igual ao `TowerTimeout` do patch de registro. [Suposição: a unidade do patch não foi confirmada]
4. Adaptador ausente (COM some): mensagem própria, "Adaptador USB/serial não encontrado em COMx".
5. Cancelar deve avisar que a torre pode continuar o ciclo e oferecer a espera até ela ficar pronta (`0x18` -> `0`), já que não existe comando de parada conhecido.

## 5c. Calibração com padrão de 3500 cm²/g (captura de 01/12/2026, 08:31 a 09:00 de Brasília) [Certo]

- 08:31: dois `0x05` responderam **`3\r`** na hora, e a medição não começou. É um código de estado novo. [Suposição] Indica torre não pronta (líquido fora do nível inicial ou ciclo anterior ainda em andamento).
- 08:33: `0x01` e depois três medições de 0,078, 0,076 e 0,076 s, seguidas de `0x07`. [Suposição] Teste rápido sem amostra ou disparo em vazio.
- 08:53 a 09:00: três medições seguidas (Number of Measurements = 3), **sem fechar a porta entre elas**: `0x05` -> poll -> `0x17` -> `0x05`... e `0x07` só no final.
  - Tempos: **74,631 s, 75,065 s e 75,092 s** (média 74,929 s; cada ciclo dura ~136 s).
- **Resultado do app:** Device Constant = **2,04740**, Calib. Temperature 22,0 °C. O app **descarta a primeira medição (Time 0)** e usa a média das demais (75,0785 s). [Certo]
- Com η do ar pela tabela ASTM C204 (η[poise] = 0,0001719 + 0,0000005·T) a 22 °C, a fórmula dá **K = 2,04728** (diferença de 0,006%). [Provável] Fórmula de K confirmada.
- Previsão anterior, feita sem saber a temperatura: pela fórmula da seção 5, com ρ₀ = 2,65, e₀ = 0,5 e t̄ = 74,929 s: K ≈ 2,039 (20 °C), 2,050 (24 °C), 2,056 (25 °C). Falta conferir com a constante que o app mostrou e a temperatura digitada.

## 5d. Fórmula do Blaine confirmada (análises de 01/12/2026 a 18, 20 e 22 °C, mais a de 30/11 a 24 °C) [Certo]

`S = K · √(e³) · √t̄ / (ρ · (1 − e) · √(0,1·η(T)))`, com:
- e = 1 − m / (ρ · V) (ex.: 1 − 20,6 / (5,18 × 7,95) = 0,49977)
- t̄ = média dos tempos, **descartando Time 0**, com os tempos truncados em 2 casas
- η(T) [Pa·s] = (0,0001719 + 0,0000005 · T[°C]) × 0,1 (tabela ASTM C204)
- **Resultado final arredondado para a dezena** (cm²/g)

| T (°C) | K | Tempos (s) | Fórmula | Arredondado | App |
|---|---|---|---|---|---|
| 18 | 2,0474 | 75,06 / 75,09 | 1798,4 | 1800 | **1800** |
| 20 | 2,0474 | 75,05 / 75,03 | 1793,0 | 1790 | **1790** |
| 22 | 2,0474 | 74,94 / 75,00 | 1787,3 | 1790 | **1790** |
| 24 | 2,05164 | 74,75 | 1783,5 | 1780 | **1780** |

4 de 4 conferem. A diferença de "1784 vs 1780" era o arredondamento para a dezena.

## 6. Pendências menores (não bloqueiam a etapa 2)

1. e-Correction ligada: só se o laboratório usa.
2. Significado exato da resposta `3` ao `0x05`.
3. Balança e impressão serial, se usadas.

## 7. Arquivos de histórico do app antigo (.mb1, .mb2, .mb3) [Certo]

- Uma extensão por faixa de medição: `.mb1` (Range 1), `.mb2` (Range 2), `.mb3` (Range 3).
- Texto puro, separador `;`, vírgula decimal, linhas terminadas em CR.
- Linha 1 (calibração): `K; data; nº cilindro; volume; diâmetro; densidade padrão; S padrão; porosidade padrão; temp. calibração;`
- Cada análise: `1; nº; data; nome; observação; tipo; densidade; massa; ds; porosidade; temp; Time1; Time2; Blaine; flag;`
- Os tipos de cimento (PZ-HS, PZ, EPZ, HOZ, TRZ, Dreibi, TrHoz, Quarzsand) e as calibrações por faixa ficam no registro, em `HKCU\Software\ZEB\WinBlaine\Cements` e `...\Calibration\`.
- Leitor: `blaine/legado.py`.

## 8. Validação que o app antigo não faz [Certo]

Em 01/12/2026 o app antigo aceitou Time 1 = 74,93 s e Time 2 = 0,15 s, fez a média (37,54 s) e publicou 1260 cm²/g sem aviso. O registro foi gravado no .mb3. O app novo recusa tempos abaixo de 5 s e repetições que diferem mais de 1% (`calculo.problemas_nos_tempos`).

## 9. Testes do código 3 (01/12/2026, 09:44 a 09:51 de Brasília) [Certo]

- Cilindro vazio, medição direta: a torre **mede**, com tempos de 0,072 a 0,074 s. Não responde "3".
- Tower Test três vezes seguidas: `0x01` -> `0` em ~2 s, sem "3".
- Com amostra, medição direta: 74,457 s e 74,926 s; a 3ª medição terminou **exatamente 60 s** após o início, com 0,152 s (é o registro de 1260 cm²/g).
- O código "3" das 08:31 **não se repetiu**. [Suposição] Não é cilindro vazio; pode ser líquido do manômetro fora do nível ou ciclo anterior ainda ativo.

## 10. Histórico real do laboratório (importado em 01/12/2026) [Certo]

- 1268 análises em 65 arquivos `.mb1/.mb2/.mb3`, de 14/06/2021 a 13/11/2026; 144 tipos cadastrados no registro.
- O PC legado grava com Windows em inglês: separador `,`, ponto decimal, data mm/dd/aaaa. O leitor detecta os dois formatos.
- **Distância residual (ds)** decodificada: `V_leito = V + A·ds` na porosidade e correção de altura `sqrt(L0 / (L0 + ds))` no resultado, com `L0 = V / A`.
- Com isso, das 1174 análises sem problema de tempo, **1145 (97,5%) batem exatamente** e as outras 29 diferem uma dezena (arredondamento dos tempos gravados com 2 casas). Uma (141222.mb3 nº 8) difere 40 cm²/g; provavelmente foi medida com outra calibração.
- 94 registros suspeitos: 84 com tempos abaixo de 5 s e 9 com repetições que diferem mais de 1%.
- Importador: `python -m blaine.importar <pasta> <saida.csv>`.

## 11. Medição sem o recipiente [Certo]

Confirmado pelo operador: a 3ª medição de 01/12 às 09:51 (Brasília) foi feita **sem o recipiente na torre**. A torre encerrou o ciclo após exatamente 60 s e devolveu 0,152 s. O app novo já recusa esse tempo (abaixo de 5 s) e o aviso cita "cilindro vazio ou sem recipiente".
