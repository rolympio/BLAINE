"""Torre simulada, para testar sem o equipamento.

Reproduz o comportamento observado nas capturas: polls 0x18 respondem "8" enquanto mede
e "0" quando termina; 0x17 devolve o tempo em ms com 8 dígitos; torre desligada não responde.
"""

from typing import Iterable, List, Optional


class TorreSimulada:
    def __init__(
        self,
        tempos_ms: Iterable[int] = (74758,),
        polls_por_medicao: int = 5,
        ligada: bool = True,
        nao_pronta: bool = False,
        polls_verificacao: int = 2,
    ):
        self.tempos_ms: List[int] = list(tempos_ms)
        self.polls_por_medicao = polls_por_medicao
        self.ligada = ligada
        self.nao_pronta = nao_pronta
        self.polls_verificacao = polls_verificacao
        self.enviados: List[bytes] = []
        self._fila: List[bytes] = []
        self._ocupada_por = 0
        self._ultimo_tempo: Optional[int] = None
        self._indice = 0

    # interface tipo pyserial
    def reset_input_buffer(self) -> None:
        self._fila.clear()

    def write(self, dados: bytes) -> int:
        for b in dados:
            self._processar(bytes([b]))
        return len(dados)

    def read_until(self, terminador: bytes = b"\r") -> bytes:
        if not self._fila:
            return b""  # timeout: a torre não respondeu
        return self._fila.pop(0)

    # comportamento da torre
    def _responder(self, texto: str) -> None:
        self._fila.append(texto.encode("ascii") + b"\r")

    def _processar(self, cmd: bytes) -> None:
        self.enviados.append(cmd)
        if not self.ligada:
            return
        if cmd == b"\x01":
            self._ocupada_por = self.polls_verificacao
        elif cmd == b"\x05":
            if self.nao_pronta:
                self._responder("3")
                return
            self._ocupada_por = self.polls_por_medicao
            self._ultimo_tempo = self.tempos_ms[self._indice % len(self.tempos_ms)]
            self._indice += 1
        elif cmd == b"\x18":
            if self._ocupada_por > 0:
                self._ocupada_por -= 1
                self._responder("8")
            else:
                self._responder("0")
        elif cmd == b"\x17":
            self._responder("%08d" % (self._ultimo_tempo or 0))
        # 0x07 não tem resposta
