"""Cálculo de superfície específica Blaine, idêntico ao PC-Blaine Star (WinBlaine).

Conferido contra o app antigo em 01/12/2026 (ver docs/PROTOCOLO_TORRE.md, seções 5c e 5d):
- constante do aparelho K a partir da calibração com padrão;
- viscosidade do ar pela tabela ASTM C204;
- primeira medição (Time 0) descartada quando há mais de uma;
- tempos truncados em 2 casas decimais;
- distância residual (ds): aumenta o volume do leito e corrige a altura por sqrt(L0 / (L0 + ds));
- resultado final arredondado para a dezena de cm²/g.
"""

import math
from typing import Optional, Sequence


def viscosidade_ar(temperatura_c: float) -> float:
    """Viscosidade dinâmica do ar em Pa·s (tabela ASTM C204, linear em °C)."""
    poise = 0.0001719 + 0.0000005 * temperatura_c
    return poise * 0.1


def area_cilindro_cm2(diametro_mm: float) -> float:
    return math.pi * (diametro_mm / 20.0) ** 2


def porosidade(
    massa_g: float,
    densidade: float,
    volume_cm3: float,
    distancia_residual_mm: float = 0.0,
    diametro_mm: Optional[float] = None,
) -> float:
    """Porosidade do leito: e = 1 - m / (rho * V_leito).

    Com distância residual (êmbolo que não desce até o fim), o leito fica mais alto:
    V_leito = V + A * ds. Confirmado em 1172 registros do histórico do app antigo.
    """
    volume = volume_cm3
    if distancia_residual_mm:
        if diametro_mm is None:
            raise ValueError("diametro_mm é obrigatório quando há distância residual")
        volume += area_cilindro_cm2(diametro_mm) * distancia_residual_mm / 10.0
    return 1.0 - massa_g / (densidade * volume)


def fator_distancia_residual(volume_cm3: float, diametro_mm: float, distancia_residual_mm: float) -> float:
    """Correção de altura do leito: sqrt(L0 / (L0 + ds)), com L0 = V / A (Kozeny: S ~ sqrt(t / L))."""
    if not distancia_residual_mm:
        return 1.0
    l0 = volume_cm3 / area_cilindro_cm2(diametro_mm)
    return math.sqrt(l0 / (l0 + distancia_residual_mm / 10.0))


def massa_para_porosidade(densidade: float, volume_cm3: float, porosidade_alvo: float) -> float:
    """Massa de amostra para atingir a porosidade desejada: m = rho * V * (1 - e)."""
    return densidade * volume_cm3 * (1.0 - porosidade_alvo)


def truncar_tempo(segundos: float) -> float:
    """Trunca para 2 casas decimais, como o app antigo (74,758 s -> 74,75 s)."""
    return math.floor(round(segundos * 100, 6)) / 100.0


def tempo_de_ms(ms: int) -> float:
    """Converte a resposta da torre (milissegundos) no tempo usado no cálculo."""
    return truncar_tempo(ms / 1000.0)


def tempos_validos(tempos: Sequence[float]) -> list:
    """Descarta o Time 0 quando há mais de uma medição."""
    tempos = list(tempos)
    if not tempos:
        raise ValueError("nenhum tempo medido")
    return tempos[1:] if len(tempos) > 1 else tempos


def media_tempos(tempos: Sequence[float]) -> float:
    validos = tempos_validos(tempos)
    return sum(validos) / len(validos)


def _fator_leito(porosidade_e: float, densidade: float) -> float:
    return math.sqrt(porosidade_e ** 3) / (densidade * (1.0 - porosidade_e))


def constante_aparelho(
    superficie_padrao: float,
    densidade_padrao: float,
    porosidade_padrao: float,
    tempos: Sequence[float],
    temperatura_c: float,
) -> float:
    """K = S0 * rho0 * (1 - e0) * sqrt(0,1 * eta) / (sqrt(e0^3) * sqrt(t))."""
    t = media_tempos(tempos)
    eta = viscosidade_ar(temperatura_c)
    return superficie_padrao * math.sqrt(0.1 * eta) / (_fator_leito(porosidade_padrao, densidade_padrao) * math.sqrt(t))


def superficie_especifica(
    constante: float,
    porosidade_e: float,
    densidade: float,
    tempos: Sequence[float],
    temperatura_c: float,
    fator_altura: float = 1.0,
) -> float:
    """S = K * sqrt(e^3) * sqrt(t) / (rho * (1 - e) * sqrt(0,1 * eta)) * fator_altura, sem arredondar.

    `fator_altura` vem de fator_distancia_residual() quando o êmbolo não desce até o fim.
    """
    t = media_tempos(tempos)
    eta = viscosidade_ar(temperatura_c)
    return constante * _fator_leito(porosidade_e, densidade) * math.sqrt(t) / math.sqrt(0.1 * eta) * fator_altura


def arredondar_blaine(valor: float) -> int:
    """Arredonda para a dezena de cm²/g (meio para cima), como o relatório antigo."""
    return int(math.floor(valor / 10.0 + 0.5) * 10)


TEMPO_MINIMO_S = 5.0          # abaixo disso a medição é de cilindro vazio ou disparo em falso
TOLERANCIA_REPETICAO = 0.01   # 1%: nas capturas, repetições variaram no máximo 0,6%


def problemas_nos_tempos(
    tempos: Sequence[float],
    tempo_minimo: float = TEMPO_MINIMO_S,
    tolerancia: float = TOLERANCIA_REPETICAO,
) -> list:
    """Lista os problemas dos tempos válidos (sem Time 0). Lista vazia = medição aceitável.

    O app antigo aceitou 74,93 s e 0,15 s e publicou 1260 cm²/g sem aviso; o novo recusa.
    """
    validos = tempos_validos(tempos)
    problemas = []
    for i, t in enumerate(validos, start=1 if len(tempos) > 1 else 0):
        if t < tempo_minimo:
            problemas.append(f"Time {i} = {t:.2f} s está abaixo de {tempo_minimo:.0f} s (cilindro vazio ou sem recipiente?)")
    if len(validos) > 1:
        media = sum(validos) / len(validos)
        dispersao = (max(validos) - min(validos)) / media if media else float("inf")
        if dispersao > tolerancia:
            problemas.append(
                f"Os tempos diferem {dispersao * 100:.1f}% entre si (limite {tolerancia * 100:.0f}%). Repita a medição."
            )
    return problemas
