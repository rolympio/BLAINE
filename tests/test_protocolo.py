import pytest

from blaine.protocolo import (
    MedicaoCancelada,
    Torre,
    TorreNaoPronta,
    TorreNaoResponde,
)
from blaine.simulador import TorreSimulada


def test_verificar_torre_ligada():
    sim = TorreSimulada()
    Torre(sim).verificar()
    assert sim.enviados[0] == b"\x01"


def test_medicao_simples_segue_a_sequencia_capturada():
    sim = TorreSimulada(tempos_ms=[74758])
    tempos = Torre(sim).medir(1)
    assert tempos == [74758]
    assert sim.enviados[0] == b"\x05"
    assert set(sim.enviados[1:-2]) == {b"\x18"}
    assert sim.enviados[-2:] == [b"\x17", b"\x07"]


def test_tres_medicoes_finaliza_so_no_fim():
    sim = TorreSimulada(tempos_ms=[74631, 75065, 75092])
    vistos = []
    tempos = Torre(sim).medir(3, ao_medir=lambda i, ms: vistos.append((i, ms)))
    assert tempos == [74631, 75065, 75092]
    assert vistos == [(0, 74631), (1, 75065), (2, 75092)]
    assert sim.enviados.count(b"\x05") == 3
    assert sim.enviados.count(b"\x07") == 1
    assert sim.enviados[-1] == b"\x07"


def test_torre_desligada_gera_aviso_em_vez_de_laco_infinito():
    sim = TorreSimulada(ligada=False)
    with pytest.raises(TorreNaoResponde, match="não responde"):
        Torre(sim).medir(1)
    assert sim.enviados.count(b"\x18") == Torre.SILENCIOS_PARA_ERRO


def test_torre_nao_pronta_codigo_3():
    sim = TorreSimulada(nao_pronta=True)
    with pytest.raises(TorreNaoPronta):
        Torre(sim).medir(1)


def test_cancelar_avisa_que_a_torre_continua():
    sim = TorreSimulada(polls_por_medicao=100)
    with pytest.raises(MedicaoCancelada, match="continuar"):
        Torre(sim).medir(1, cancelar=lambda: True)
