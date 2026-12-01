"""Comunicação com a torre PC-Blaine Star pela porta serial.

Protocolo decodificado das capturas de 30/11 e 01/12/2026 (docs/PROTOCOLO_TORRE.md):
9600 baud 8N1, comandos de 1 byte, respostas ASCII terminadas em CR.
"""

import time
from typing import Callable, List, Optional

CMD_VERIFICAR = b"\x01"
CMD_INICIAR = b"\x05"
CMD_FINALIZAR = b"\x07"
CMD_LER_TEMPO = b"\x17"
CMD_ESTADO = b"\x18"

ESTADO_PRONTA = "0"
ESTADO_NAO_PRONTA = "3"
ESTADO_OCUPADA = "8"

CONFIG_PORTA = dict(baudrate=9600, bytesize=8, parity="N", stopbits=1, timeout=1.2, write_timeout=1.0)


class ErroTorre(Exception):
    """Erro de comunicação com a torre."""


class AdaptadorAusente(ErroTorre):
    pass


class TorreNaoResponde(ErroTorre):
    pass


class TorreNaoPronta(ErroTorre):
    pass


class MedicaoCancelada(ErroTorre):
    pass


class TempoEsgotado(ErroTorre):
    pass


def abrir_porta(nome: str):
    """Abre a COM real com a configuração do app antigo (requer pyserial)."""
    import serial  # importado aqui para os testes não dependerem de pyserial

    try:
        porta = serial.Serial(nome, **CONFIG_PORTA)
    except serial.SerialException as exc:
        raise AdaptadorAusente(f"Adaptador USB/serial não encontrado ou ocupado em {nome}") from exc
    porta.dtr = False
    porta.rts = False
    return porta


class Torre:
    """Cliente da torre. `porta` precisa ter write(), read_until() e reset_input_buffer()."""

    SILENCIOS_PARA_ERRO = 3          # consultas seguidas sem resposta
    LIMITE_VERIFICACAO_S = 5.0       # a 1a resposta ao 0x01 levou 1,8 s na captura
    LIMITE_MEDICAO_S = 1800.0        # igual ao TowerTimeout do patch de registro

    def __init__(self, porta, relogio: Callable[[], float] = time.monotonic):
        self.porta = porta
        self.relogio = relogio

    # --- comandos básicos -------------------------------------------------
    def _enviar(self, cmd: bytes) -> None:
        self.porta.write(cmd)

    def _ler_resposta(self) -> Optional[str]:
        dados = self.porta.read_until(b"\r")
        if not dados:
            return None
        return dados.rstrip(b"\r").decode("ascii", errors="replace")

    def consultar_estado(self) -> Optional[str]:
        self._enviar(CMD_ESTADO)
        return self._ler_resposta()

    def ler_tempo_ms(self) -> int:
        self._enviar(CMD_LER_TEMPO)
        resposta = self._ler_resposta()
        if resposta is None or not resposta.isdigit():
            raise TorreNaoResponde(f"Resposta inválida ao ler o tempo: {resposta!r}")
        return int(resposta)

    def finalizar(self) -> None:
        self._enviar(CMD_FINALIZAR)

    # --- operações --------------------------------------------------------
    def _aguardar_pronta(self, limite_s: float, cancelar: Optional[Callable[[], bool]] = None) -> None:
        inicio = self.relogio()
        silencios = 0
        while True:
            if cancelar is not None and cancelar():
                raise MedicaoCancelada(
                    "Medição cancelada. A torre pode continuar o ciclo até terminar."
                )
            estado = self.consultar_estado()
            if estado is None:
                silencios += 1
                if silencios >= self.SILENCIOS_PARA_ERRO:
                    raise TorreNaoResponde(
                        "A torre não responde. Verifique se está ligada e se o cabo serial está conectado."
                    )
            else:
                silencios = 0
                if estado == ESTADO_PRONTA:
                    return
                if estado == ESTADO_NAO_PRONTA:
                    raise TorreNaoPronta("A torre informou que não está pronta (código 3).")
            if self.relogio() - inicio > limite_s:
                raise TempoEsgotado(f"A medição passou do limite de {limite_s:.0f} s.")

    def verificar(self) -> None:
        """Equivale ao 0x01 que o app antigo envia ao conectar."""
        self.porta.reset_input_buffer()
        self._enviar(CMD_VERIFICAR)
        self._aguardar_pronta(self.LIMITE_VERIFICACAO_S)

    def iniciar(self) -> None:
        self._enviar(CMD_INICIAR)

    def medir(
        self,
        quantidade: int = 1,
        ao_medir: Optional[Callable[[int, int], None]] = None,
        cancelar: Optional[Callable[[], bool]] = None,
    ) -> List[int]:
        """Executa `quantidade` medições seguidas e devolve os tempos em ms.

        Sequência da captura: (0x05, polls 0x18, 0x17) x N, depois 0x07.
        """
        if quantidade < 1:
            raise ValueError("quantidade deve ser >= 1")
        tempos: List[int] = []
        for i in range(quantidade):
            self.iniciar()
            self._aguardar_pronta(self.LIMITE_MEDICAO_S, cancelar)
            ms = self.ler_tempo_ms()
            tempos.append(ms)
            if ao_medir is not None:
                ao_medir(i, ms)
        self.finalizar()
        return tempos
