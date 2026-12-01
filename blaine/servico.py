"""Operações da torre em segundo plano (detecção da porta, verificação, medição, calibração).

Cada operação vira um "trabalho" consultado pela interface (/api/trabalho?id=...).
Como o app antigo, a porta só fica aberta durante a operação.
"""

import json
import logging
import threading
import time
import uuid
from datetime import date
from typing import Any, Callable, Dict, List, Optional

from . import __version__, calculo
from .banco import Banco
from .equipamentos import driver
from .protocolo import AdaptadorAusente, ErroTorre, Torre
from .simulador import TorreSimulada

LOG = logging.getLogger("pelletlab_blaine")

SIMULADOR = "SIMULADOR"

# Adaptadores USB/serial comuns (VID): Silicon Labs CP210x, FTDI, Prolific, WCH CH340
FABRICANTES_ADAPTADOR = {0x10C4: "Silicon Labs CP210x", 0x0403: "FTDI", 0x067B: "Prolific", 0x1A86: "WCH CH340"}


class TorreSimuladaLenta(TorreSimulada):
    """Simulador com o ritmo da torre real, para a interface mostrar o progresso."""

    def __init__(self, *args, atraso_s: float = 0.25, **kwargs):
        super().__init__(*args, **kwargs)
        self.atraso_s = atraso_s

    def read_until(self, terminador: bytes = b"\r") -> bytes:
        time.sleep(self.atraso_s)
        return super().read_until(terminador)

    def close(self) -> None:
        pass


def listar_portas() -> List[Dict[str, Any]]:
    """Portas COM do Windows (sem o limite COM1-6 do app antigo), adaptadores USB/serial primeiro."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    portas = []
    for p in list_ports.comports():
        fabricante = FABRICANTES_ADAPTADOR.get(p.vid or -1, "")
        portas.append({
            "nome": p.device,
            "descricao": p.description or "",
            "adaptador": fabricante,
            "usb": p.vid is not None,
        })
    portas.sort(key=lambda p: (not p["adaptador"], not p["usb"], _numero_com(p["nome"])))
    return portas


def _numero_com(nome: str) -> int:
    digitos = "".join(c for c in nome if c.isdigit())
    return int(digitos) if digitos else 9999


class Trabalho:
    def __init__(self, tipo: str):
        self.id = uuid.uuid4().hex[:12]
        self.tipo = tipo
        self.estado = "rodando"          # rodando | concluido | erro | cancelado
        self.mensagem = ""
        self.tempos: List[float] = []
        self.tempos_ms: List[int] = []
        self.total = 0
        self.resultado: Optional[Dict[str, Any]] = None
        self.cancelar = threading.Event()
        self.inicio = time.time()

    def json(self) -> Dict[str, Any]:
        return {
            "id": self.id, "tipo": self.tipo, "estado": self.estado, "mensagem": self.mensagem,
            "tempos": self.tempos, "total": self.total, "resultado": self.resultado,
            "decorrido_s": round(time.time() - self.inicio, 1),
        }


class Servico:
    def __init__(self, banco: Banco, abrir: Optional[Callable[[str], Any]] = None, atraso_simulador: float = 0.25):
        self.banco = banco
        self._abrir_real = abrir          # só nos testes: substitui a abertura da porta real
        self.atraso_simulador = atraso_simulador
        self.trabalhos: Dict[str, Trabalho] = {}
        self._ocupada = threading.Lock()   # uma operação de equipamento por vez

    # --- equipamento e porta ------------------------------------------------
    def _com_equipamento(self, eq: Dict[str, Any], nome: str, acao: Callable[[Any], Any]):
        if nome == SIMULADOR:
            tempos = json.loads(self.banco.config().get("tempos_simulador") or "[74631]")
            conexao, aparelho = None, Torre(TorreSimuladaLenta(tempos_ms=tempos, atraso_s=self.atraso_simulador))
        else:
            drv = driver(eq["modelo"], self._abrir_real)
            conexao = drv.abrir(nome)
            aparelho = drv.conectar(conexao)
        try:
            return acao(aparelho)
        finally:
            if conexao is not None and hasattr(conexao, "close"):
                conexao.close()

    def _rodar(self, tipo: str, corpo: Callable[[Trabalho], None]) -> Trabalho:
        if not self._ocupada.acquire(blocking=False):
            raise ErroTorre("A torre já está em uso por outra operação. Aguarde ou cancele.")
        t = Trabalho(tipo)
        self.trabalhos[t.id] = t

        def executar():
            try:
                corpo(t)
                if t.estado == "rodando":
                    t.estado = "concluido"
            except ErroTorre as exc:
                t.estado = "cancelado" if t.cancelar.is_set() else "erro"
                t.mensagem = str(exc)
            except Exception as exc:  # noqa: BLE001 - erro inesperado vai para a interface e o log
                t.estado = "erro"
                t.mensagem = "Erro inesperado: %s" % exc
            finally:
                self._ocupada.release()

        threading.Thread(target=executar, daemon=True).start()
        return t

    def detectar_porta(self) -> Trabalho:
        """Procura a torre: última porta usada, depois adaptadores USB/serial, depois as demais."""

        eq = self.banco.equipamento()
        de_outros = {e["porta"] for e in self.banco.equipamentos() if e["id"] != eq["id"]}

        def corpo(t: Trabalho):
            ultima = eq["porta"]
            nomes = [p["nome"] for p in listar_portas() if p["nome"] not in de_outros]
            if ultima in nomes:
                nomes.remove(ultima)
                nomes.insert(0, ultima)
            t.total = len(nomes)
            testadas = []
            for nome in nomes:
                if t.cancelar.is_set():
                    raise ErroTorre("Busca cancelada.")
                t.mensagem = "Testando %s..." % nome
                try:
                    self._com_equipamento(eq, nome, lambda torre: torre.verificar())
                except ErroTorre as exc:
                    testadas.append("%s: %s" % (nome, exc))
                    continue
                self.banco.definir_porta(eq["id"], nome)
                t.resultado = {"porta": nome, "testadas": testadas, "equipamento": eq["nome"]}
                t.mensagem = "%s encontrada em %s." % (eq["nome"], nome)
                return
            if not nomes:
                raise AdaptadorAusente("Nenhuma porta COM encontrada. Conecte o adaptador USB/serial.")
            raise ErroTorre("%s não respondeu em nenhuma porta (%s). Verifique se está ligada."
                            % (eq["nome"], ", ".join(nomes)))

        return self._rodar("detectar", corpo)

    def verificar(self, porta: Optional[str] = None) -> Trabalho:
        eq = self.banco.equipamento()
        nome = porta or eq["porta"]

        def corpo(t: Trabalho):
            t.mensagem = "Verificando %s em %s..." % (eq["nome"], nome)
            self._com_equipamento(eq, nome, lambda torre: torre.verificar())
            t.resultado = {"porta": nome}
            t.mensagem = "%s pronta em %s." % (eq["nome"], "simulador" if nome == SIMULADOR else nome)

        return self._rodar("verificar", corpo)

    # --- medição --------------------------------------------------------------
    def _medir(self, t: Trabalho, quantidade: int) -> List[float]:
        eq = self.banco.equipamento()
        t.total = quantidade

        def ao_medir(i: int, ms: int):
            t.tempos_ms.append(ms)
            t.tempos.append(calculo.tempo_de_ms(ms))
            t.mensagem = "Time %d: %.2f s" % (i, t.tempos[-1])

        def acao(torre: Torre):
            torre.verificar()
            t.mensagem = "Medindo (Time 0 de %d)..." % (quantidade - 1) if quantidade > 1 else "Medindo..."
            torre.medir(quantidade, ao_medir=ao_medir, cancelar=t.cancelar.is_set)

        self._com_equipamento(eq, eq["porta"], acao)
        return list(t.tempos)

    def medir_analise(self, dados: Dict[str, Any]) -> Trabalho:
        p = preparar_analise(self.banco, dados)

        def corpo(t: Trabalho):
            tempos = self._medir(t, p["medicoes"])
            resultado = calcular_analise(p, tempos)
            resultado.update(rastreio(self.banco, t))
            serie = self.banco.serie_ativa()  # modo multi teste: a amostra entra na série aberta
            resultado["serie_id"] = serie["id"] if serie else None
            resultado["id"] = self.banco.salvar_analise(resultado)
            try:  # pasta do ensaio com PDF e CSV, como no MicroscopiaAI
                from .ensaios import salvar_ensaio
                resultado["ensaio"] = salvar_ensaio(self.banco, resultado["id"])
            except Exception as e:  # noqa: BLE001 - a análise já está salva no banco
                LOG.exception("falha ao gravar a pasta do ensaio")
                resultado["ensaio_erro"] = str(e)
            t.resultado = resultado
            t.mensagem = "Análise concluída."

        return self._rodar("analise", corpo)

    def medir_calibracao(self, dados: Dict[str, Any]) -> Trabalho:
        p = preparar_calibracao(dados)

        def corpo(t: Trabalho):
            tempos = self._medir(t, p["medicoes"])
            t.resultado = calcular_calibracao(p, tempos)
            t.resultado.update(rastreio(self.banco, t))
            t.mensagem = "Calibração medida. Confira e salve."

        return self._rodar("calibracao", corpo)

    def cancelar(self, id_: str) -> Dict[str, Any]:
        t = self.trabalhos.get(id_)
        if not t:
            raise KeyError(id_)
        t.cancelar.set()
        return t.json()


def rastreio(banco: Banco, t: Trabalho) -> Dict[str, Any]:
    """Dados de rastreabilidade gravados com a análise e impressos no relatório."""
    cfg, eq = banco.config(), banco.equipamento()
    return {"operador": cfg.get("operador", ""), "porta": eq["porta"], "equipamento_id": eq["id"],
            "equipamento": eq["nome"], "serie_torre": eq["serie"], "versao_app": __version__,
            "tempos_ms": list(t.tempos_ms), "fonte_temperatura": "digitada"}


# --- cálculos (sem torre, testáveis) ------------------------------------------
def _num(dados: Dict[str, Any], chave: str, nome: str, minimo: float = None, maximo: float = None) -> float:
    try:
        v = float(str(dados.get(chave, "")).replace(",", "."))
    except ValueError:
        raise ValueError("Informe %s." % nome)
    if (minimo is not None and v < minimo) or (maximo is not None and v > maximo):
        raise ValueError("%s fora da faixa (%s a %s)." % (nome.capitalize(), minimo, maximo))
    return v


def preparar_analise(banco: Banco, dados: Dict[str, Any]) -> Dict[str, Any]:
    faixa = int(dados.get("faixa") or 1)
    cal = banco.calibracao_ativa(faixa)
    if not cal:
        raise ValueError("A faixa %d não tem calibração. Calibre ou importe o histórico antes." % faixa)
    if not str(dados.get("nome") or "").strip():
        raise ValueError("Informe o nome / lote da amostra. Sem nome, a análise fica difícil de achar no histórico.")
    p = {
        "faixa": faixa, "calibracao": cal,
        "nome": str(dados.get("nome") or "").strip(), "observacao": str(dados.get("observacao") or "").strip(),
        "tipo": str(dados.get("tipo") or "").strip(),
        "densidade": _num(dados, "densidade", "a densidade", 0.5, 25),
        "massa_g": _num(dados, "massa_g", "a massa", 0.1, 200),
        "distancia_residual_mm": _num(dados, "distancia_residual_mm", "a distância residual", 0, 50)
        if str(dados.get("distancia_residual_mm") or "").strip() else 0.0,
        "temperatura_c": _num(dados, "temperatura_c", "a temperatura", 0, 50),
        "medicoes": int(dados.get("medicoes") or 3),
    }
    if not 1 <= p["medicoes"] <= 10:
        raise ValueError("Número de medições deve ser de 1 a 10.")
    p["porosidade"] = calculo.porosidade(p["massa_g"], p["densidade"], cal["volume_cm3"],
                                         p["distancia_residual_mm"], cal["diametro_mm"])
    if not 0.3 < p["porosidade"] < 0.8:
        raise ValueError("Porosidade calculada %.3f fora do normal (0,30 a 0,80). Confira massa, densidade e volume."
                         % p["porosidade"])
    return p


def calcular_analise(p: Dict[str, Any], tempos: List[float]) -> Dict[str, Any]:
    cal = p["calibracao"]
    fator = calculo.fator_distancia_residual(cal["volume_cm3"], cal["diametro_mm"], p["distancia_residual_mm"])
    avisos = calculo.problemas_nos_tempos(tempos)
    bruto = calculo.superficie_especifica(cal["constante"], p["porosidade"], p["densidade"], tempos,
                                          p["temperatura_c"], fator)
    return {
        "faixa": p["faixa"], "data": date.today().isoformat(), "nome": p["nome"], "observacao": p["observacao"],
        "tipo": p["tipo"], "densidade": p["densidade"], "massa_g": p["massa_g"],
        "distancia_residual_mm": p["distancia_residual_mm"], "porosidade": round(p["porosidade"], 4),
        "temperatura_c": p["temperatura_c"], "tempos": tempos,
        "tempo_medio_s": round(calculo.media_tempos(tempos), 2),
        "blaine": None if avisos else calculo.arredondar_blaine(bruto),
        "blaine_bruto": round(bruto, 1), "constante": cal["constante"], "calibracao_id": cal["id"],
        "avisos": avisos,
    }


def preparar_calibracao(dados: Dict[str, Any]) -> Dict[str, Any]:
    p = {
        "faixa": int(dados.get("faixa") or 1),
        "cilindro": str(dados.get("cilindro") or "").strip(),
        "lote_padrao": str(dados.get("lote_padrao") or "").strip(),
        "volume_cm3": _num(dados, "volume_cm3", "o volume do leito", 0.5, 50),
        "diametro_mm": _num(dados, "diametro_mm", "o diâmetro do cilindro", 5, 50),
        "densidade_padrao": _num(dados, "densidade_padrao", "a densidade do padrão", 0.5, 25),
        "superficie_padrao": _num(dados, "superficie_padrao", "a superfície do padrão", 50, 20000),
        "porosidade_padrao": _num(dados, "porosidade_padrao", "a porosidade do padrão", 0.3, 0.8),
        "temperatura_c": _num(dados, "temperatura_c", "a temperatura", 0, 50),
        "medicoes": int(dados.get("medicoes") or 3),
    }
    p["massa_padrao_g"] = round(calculo.massa_para_porosidade(p["densidade_padrao"], p["volume_cm3"],
                                                              p["porosidade_padrao"]), 3)
    return p


def calcular_calibracao(p: Dict[str, Any], tempos: List[float]) -> Dict[str, Any]:
    avisos = calculo.problemas_nos_tempos(tempos)
    k = calculo.constante_aparelho(p["superficie_padrao"], p["densidade_padrao"], p["porosidade_padrao"],
                                   tempos, p["temperatura_c"])
    r = {k_: v for k_, v in p.items() if k_ != "medicoes"}
    r.update(data=date.today().isoformat(), tempos=tempos, tempo_medio_s=round(calculo.media_tempos(tempos), 2),
             constante=round(k, 5), avisos=avisos)
    return r
