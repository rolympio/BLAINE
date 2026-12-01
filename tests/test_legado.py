import os

from blaine import calculo, legado

DADOS = os.path.join(os.path.dirname(__file__), "dados")


def test_le_arquivo_do_app_antigo():
    arq = legado.ler_arquivo(os.path.join(DADOS, "teste01.mb3"))
    assert arq.calibracao.constante == 2.05164
    assert arq.calibracao.volume_cm3 == 7.95
    r = arq.registros[0]
    assert (r.numero, r.nome, r.densidade, r.massa_g, r.tempo1_s, r.blaine) == (1, "Operador", 5.18, 20.6, 74.75, 1780)
    assert r.data == "2026-11-30"


def test_recalcula_o_historico_igual_ao_app_antigo():
    arq = legado.ler_arquivo(os.path.join(DADOS, "teste01.mb3"))
    r = arq.registros[0]
    tempos = [t for t in (r.tempo1_s, r.tempo2_s) if t]
    s = calculo.superficie_especifica(arq.calibracao.constante, r.porosidade, r.densidade, tempos, r.temperatura_c)
    assert calculo.arredondar_blaine(s) == r.blaine


def test_le_arquivo_gravado_com_windows_em_ingles():
    arq = legado.ler_arquivo(os.path.join(DADOS, "legado_en_us.mb1"))
    assert arq.calibracao.constante == 2.02449
    assert arq.calibracao.data == "2022-07-08"
    r = arq.registros[0]
    assert (r.data, r.tipo, r.densidade, r.tempo1_s, r.tempo2_s, r.blaine) == ("2022-07-08", "Quarzsand", 2.65, 75.92, 76.01, 3520)


def test_importar_pasta(tmp_path):
    from blaine import importar

    linhas, erros = importar.importar(DADOS)
    assert erros == []
    assert len(linhas) == 2
    assert all(l["diferenca"] == 0 for l in linhas)
    assert not any(l["suspeito"] for l in linhas)
