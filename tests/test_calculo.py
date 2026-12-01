"""Paridade com o app antigo: números reais das análises de 30/11 e 01/12/2026."""

import pytest

from blaine import calculo

VOLUME = 7.95
DENSIDADE_MINERIO = 5.18
MASSA = 20.6


def test_massa_e_porosidade():
    e = calculo.porosidade(MASSA, DENSIDADE_MINERIO, VOLUME)
    assert round(e, 4) == 0.4998
    assert round(calculo.massa_para_porosidade(DENSIDADE_MINERIO, VOLUME, 0.5), 1) == 20.6


def test_truncamento_do_tempo():
    assert calculo.tempo_de_ms(74758) == 74.75
    assert calculo.tempo_de_ms(75092) == 75.09
    assert calculo.tempo_de_ms(75000) == 75.00


def test_descarta_time0():
    assert calculo.tempos_validos([74.63, 75.06, 75.09]) == [75.06, 75.09]
    assert calculo.tempos_validos([74.75]) == [74.75]


def test_constante_da_calibracao_de_01_12():
    # App mostrou 2,04740 (padrão 3500 cm²/g, rho 2,65, e 0,50, 22 °C)
    tempos = [calculo.tempo_de_ms(ms) for ms in (74631, 75065, 75092)]
    k = calculo.constante_aparelho(3500, 2.65, 0.5, tempos, 22.0)
    assert k == pytest.approx(2.04740, rel=2e-4)


@pytest.mark.parametrize(
    "constante, tempos, temperatura, esperado",
    [
        (2.0474, [0.0, 75.06, 75.09], 18.0, 1800),
        (2.0474, [0.0, 75.05, 75.03], 20.0, 1790),
        (2.0474, [0.0, 74.94, 75.00], 22.0, 1790),
        (2.05164, [74.75], 24.0, 1780),
    ],
)
def test_blaine_igual_ao_app_antigo(constante, tempos, temperatura, esperado):
    e = calculo.porosidade(MASSA, DENSIDADE_MINERIO, VOLUME)
    s = calculo.superficie_especifica(constante, e, DENSIDADE_MINERIO, tempos, temperatura)
    assert calculo.arredondar_blaine(s) == esperado


def test_arredondamento_meio_para_cima():
    assert calculo.arredondar_blaine(1785.0) == 1790
    assert calculo.arredondar_blaine(1784.9) == 1780


def test_rejeita_medicao_que_o_app_antigo_aceitou():
    # Print de 01/12: Time1 74,93 s e Time2 0,15 s viraram 1260 cm²/g sem aviso
    problemas = calculo.problemas_nos_tempos([74.46, 74.93, 0.15])
    assert any("abaixo" in p for p in problemas)
    assert any("diferem" in p for p in problemas)


def test_aceita_repeticoes_normais():
    assert calculo.problemas_nos_tempos([74.63, 75.06, 75.09]) == []
    assert calculo.problemas_nos_tempos([74.75]) == []


def test_distancia_residual_igual_ao_app_antigo():
    # Registro real do histórico (28/04/2023): K 2,05096, cilindro 7,95 cm³ / 18,5 mm,
    # rho 2,11, 8,4 g, ds 13,54 mm, 23 °C, tempos 17,32 / 17,34 s -> app gravou e = 0,6565 e 3830 cm²/g
    e = calculo.porosidade(8.4, 2.11, 7.95, distancia_residual_mm=13.54, diametro_mm=18.5)
    assert round(e, 4) == 0.6565
    fator = calculo.fator_distancia_residual(7.95, 18.5, 13.54)
    s = calculo.superficie_especifica(2.05096, e, 2.11, [0.0, 17.32, 17.34], 23.0, fator_altura=fator)
    assert calculo.arredondar_blaine(s) == 3830


def test_sem_distancia_residual_nao_muda_nada():
    assert calculo.fator_distancia_residual(7.95, 18.5, 0.0) == 1.0
