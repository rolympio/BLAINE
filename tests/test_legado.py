import os

from blaine import calculo, legado

DADOS = os.path.join(os.path.dirname(__file__), "dados")


def test_le_arquivo_do_app_antigo():
    arq = legado.ler_arquivo(os.path.join(DADOS, "teste01.mb3"))
    assert arq.calibracao.constante == 2.05164
    assert arq.calibracao.volume_cm3 == 7.95
    r = arq.registros[0]
    assert (r.numero, r.nome, r.densidade, r.massa_g, r.tempo1_s, r.blaine) == (1, "Ricardo", 5.18, 20.6, 74.75, 1780)


def test_recalcula_o_historico_igual_ao_app_antigo():
    arq = legado.ler_arquivo(os.path.join(DADOS, "teste01.mb3"))
    r = arq.registros[0]
    tempos = [t for t in (r.tempo1_s, r.tempo2_s) if t]
    s = calculo.superficie_especifica(arq.calibracao.constante, r.porosidade, r.densidade, tempos, r.temperatura_c)
    assert calculo.arredondar_blaine(s) == r.blaine
