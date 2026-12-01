"""Teste de bancada do núcleo, sem interface gráfica.

Exemplo (torre real em COM3, 3 medições, mesmos dados da análise de 01/12/2026):
    python -m blaine --porta COM3 --medicoes 3 --constante 2.0474 --densidade 5.18 --massa 20.6 --volume 7.95 --temperatura 22

Sem --porta, usa a torre simulada.
"""

import argparse
import sys

from . import calculo
from .protocolo import ErroTorre, Torre, abrir_porta
from .simulador import TorreSimulada


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="blaine")
    p.add_argument("--porta", help="ex.: COM3 (omita para usar o simulador)")
    p.add_argument("--medicoes", type=int, default=3)
    p.add_argument("--constante", type=float, required=True)
    p.add_argument("--densidade", type=float, required=True)
    p.add_argument("--massa", type=float, required=True)
    p.add_argument("--volume", type=float, required=True)
    p.add_argument("--temperatura", type=float, required=True)
    a = p.parse_args(argv)

    porta = abrir_porta(a.porta) if a.porta else TorreSimulada(tempos_ms=[74631, 75065, 75092])
    try:
        torre = Torre(porta)
        torre.verificar()
        print("Torre pronta. Medindo...")
        tempos_ms = torre.medir(
            a.medicoes, ao_medir=lambda i, ms: print(f"  Time {i}: {calculo.tempo_de_ms(ms):.2f} s")
        )
    except ErroTorre as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    finally:
        if hasattr(porta, "close"):
            porta.close()

    tempos = [calculo.tempo_de_ms(ms) for ms in tempos_ms]
    e = calculo.porosidade(a.massa, a.densidade, a.volume)
    s = calculo.superficie_especifica(a.constante, e, a.densidade, tempos, a.temperatura)
    print(f"Porosidade: {e:.4f}")
    print(f"Tempo médio (sem Time 0): {calculo.media_tempos(tempos):.2f} s")
    print(f"Superfície específica: {calculo.arredondar_blaine(s)} cm²/g  (bruto {s:.1f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
