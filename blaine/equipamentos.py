"""Modelos de equipamento Blaine suportados (um "driver" por modelo).

Cada driver sabe abrir a porta, verificar se o equipamento responde e medir tempos de passagem.
Para integrar outro Blaine antigo: capturar o protocolo (como em docs/PROTOCOLO_TORRE.md),
escrever uma classe com a mesma interface de `Torre` (verificar, medir) e registrá-la em MODELOS.
"""

from typing import Any, Callable, Dict, List, Optional

from .protocolo import Torre, abrir_porta


class Driver:
    modelo = ""            # identificador gravado no banco
    nome = ""              # nome mostrado na interface
    fabricante = ""

    def abrir(self, porta: str) -> Any:
        raise NotImplementedError

    def conectar(self, conexao: Any) -> Any:
        """Devolve um objeto com verificar() e medir(quantidade, ao_medir, cancelar) -> [ms]."""
        raise NotImplementedError


class DriverPCBlaineStar(Driver):
    modelo = "pc-blaine-star"
    nome = "PC-Blaine Star (ZEB)"
    fabricante = "ZEB / Acil Weber"

    def __init__(self, abrir: Callable[[str], Any] = abrir_porta):
        self._abrir = abrir

    def abrir(self, porta: str) -> Any:
        return self._abrir(porta)

    def conectar(self, conexao: Any) -> Torre:
        return Torre(conexao)


MODELOS: Dict[str, Callable[..., Driver]] = {DriverPCBlaineStar.modelo: DriverPCBlaineStar}
MODELO_PADRAO = DriverPCBlaineStar.modelo


def listar_modelos() -> List[Dict[str, str]]:
    return [{"modelo": m, "nome": c.nome, "fabricante": c.fabricante} for m, c in MODELOS.items()]


def driver(modelo: str, abrir: Optional[Callable[[str], Any]] = None) -> Driver:
    if modelo not in MODELOS:
        raise ValueError("Modelo de equipamento não suportado: %s" % modelo)
    return MODELOS[modelo](abrir) if abrir else MODELOS[modelo]()
