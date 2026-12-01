# BLAINE

Substituto moderno do WinBlaine (PC-Blaine Star for Windows, ZEB) para Windows 10/11.

## Estado

- **Etapa 1 (concluída):** protocolo serial da torre decodificado e fórmula do Blaine confirmada contra o app antigo. Ver [docs/PROTOCOLO_TORRE.md](docs/PROTOCOLO_TORRE.md).
- **Etapa 2 (em andamento):** núcleo em Python (`blaine/`): cálculo, comunicação com a torre e simulador, com testes de paridade.
- Etapa 3: interface (mesma stack do MicroscopiaAI).
- Etapa 4: relatório ampliado e gráficos.

## Testes

```
pip install -r requirements.txt pytest
python -m pytest
```
