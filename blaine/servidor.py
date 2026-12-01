"""Servidor local (127.0.0.1) que liga a interface web ao núcleo, no mesmo modelo do MicroscopiaAI.

Toda rota /api exige o cabeçalho X-Token com o token da sessão.
"""

import json
import logging
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from . import __version__
from .banco import PADRAO_FABRICA, Banco, pasta_dados
from .equipamentos import listar_modelos
from .ensaios import pasta_do_ensaio, pasta_ensaios, salvar_ensaio
from .exportar import exportar
from .protocolo import ErroTorre
from .servico import SIMULADOR, Servico, listar_portas

LOG = logging.getLogger("pelletlab_blaine")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
NOME_APP = "PelletLab Blaine"


class Estado:
    def __init__(self, banco: Banco, servico: Servico, token: str):
        self.banco = banco
        self.servico = servico
        self.token = token


def _logo(b: Banco) -> str:
    from .relatorio_pdf import caminho_logo
    return caminho_logo(b.config()) or ""


def filtros_historico(q: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "texto": q.get("texto", ""), "faixa": int(q["faixa"]) if q.get("faixa") else None,
        "so_suspeitas": q.get("suspeitas") in ("1", 1, True), "ordem": q.get("ordem", "data"),
        "decrescente": q.get("dec", "1") in ("1", 1, True), "desde": q.get("desde", ""), "ate": q.get("ate", ""),
        "material": q.get("material", ""),
        "equipamento_id": int(q["equipamento"]) if q.get("equipamento") else None,
        "serie_id": int(q["serie"]) if q.get("serie") else None,
    }


def rotear(est: Estado, metodo: str, rota: str, consulta: Dict[str, str], corpo: Dict[str, Any]) -> Any:
    b, s = est.banco, est.servico
    if metodo == "GET":
        if rota == "/api/estado":
            faixas = {str(f): b.calibracao_ativa(f) for f in (1, 2, 3)}
            return {"app": NOME_APP, "versao": __version__, "config": b.config(), "materiais": b.materiais(),
                    "calibracoes": faixas, "pasta_dados": pasta_dados(), "equipamento": b.equipamento(),
                    "equipamentos": b.equipamentos(), "modelos": listar_modelos(),
                    "padrao_fabrica": PADRAO_FABRICA, "logo": _logo(b),
                    "pasta_ensaios": pasta_ensaios(b.config()), "serie_ativa": b.serie_ativa()}
        if rota == "/api/portas":
            return {"portas": listar_portas(), "simulador": SIMULADOR}
        if rota == "/api/trabalho":
            t = s.trabalhos.get(consulta.get("id", ""))
            if not t:
                raise KeyError("trabalho")
            return t.json()
        if rota == "/api/analises":
            return b.analises(limite=int(consulta.get("limite", 500)), deslocamento=int(consulta.get("deslocamento", 0)),
                              **filtros_historico(consulta))
        if rota == "/api/analise":
            a = b.analise(int(consulta.get("id", 0)))
            if not a:
                raise KeyError("análise")
            return a
        if rota == "/api/series":
            return {"series": b.series()}
        if rota == "/api/serie":
            s_ = b.serie(int(consulta.get("id", 0)))
            if not s_:
                raise KeyError("série")
            return s_
        if rota == "/api/calibracoes":
            return {"calibracoes": b.calibracoes()}
    if metodo == "POST":
        if rota == "/api/config":
            return b.salvar_config(corpo)
        if rota == "/api/equipamento":
            id_ = b.salvar_equipamento(corpo)
            if corpo.get("ativar"):
                b.salvar_config({"equipamento_id": id_})
            return {"id": id_}
        if rota == "/api/equipamento/ativar":
            b.salvar_config({"equipamento_id": int(corpo.get("id"))})
            return {"equipamento": b.equipamento()}
        if rota == "/api/porta":
            b.definir_porta(b.equipamento()["id"], str(corpo.get("porta") or SIMULADOR))
            return {"equipamento": b.equipamento()}
        if rota == "/api/material":
            b.salvar_material(corpo.get("nome"), float(str(corpo.get("densidade")).replace(",", ".")))
            return {"materiais": b.materiais()}
        if rota == "/api/material/excluir":
            b.excluir_material(corpo.get("nome"))
            return {"materiais": b.materiais()}
        if rota == "/api/detectar":
            return s.detectar_porta().json()
        if rota == "/api/verificar":
            return s.verificar(corpo.get("porta")).json()
        if rota == "/api/medir":
            return s.medir_analise(corpo).json()
        if rota == "/api/calibrar":
            return s.medir_calibracao(corpo).json()
        if rota == "/api/calibracao/salvar":
            dados = dict(corpo)
            dados.pop("avisos", None)
            dados.pop("tempo_medio_s", None)
            return {"id": b.salvar_calibracao(dados)}
        if rota == "/api/cancelar":
            return s.cancelar(corpo.get("id", ""))
        if rota == "/api/analise/excluir":
            b.excluir_analise(int(corpo.get("id")))
            return {"ok": True}
        if rota == "/api/importar":
            return b.importar_legado(str(corpo.get("pasta") or "").strip().strip('"'))
        if rota == "/api/importar-winblaine":
            from . import legado
            arquivo = str(corpo.get("arquivo") or "").strip().strip('"')
            if arquivo:
                if not os.path.isfile(arquivo):
                    raise ValueError("Arquivo não encontrado: %s" % arquivo)
                cfg, origem = legado.ler_registro_reg(arquivo), "arquivo .reg do WinBlaine"
            else:
                cfg, origem = legado.ler_registro_windows(), "registro WinBlaine"
                if not cfg["calibracoes"] and not cfg["materiais"]:
                    raise ValueError("O WinBlaine não está configurado neste PC. Use um arquivo .reg exportado do PC antigo.")
            return b.importar_config_winblaine(cfg, origem)
        if rota == "/api/relatorio/pdf":
            caminho = salvar_ensaio(b, int(corpo.get("id")))["pdf"]  # na pasta do ensaio, com o nome da pasta
            if corpo.get("abrir") and hasattr(os, "startfile"):
                os.startfile(caminho)  # noqa: S606 - abre o PDF no leitor padrão
            return {"arquivo": caminho}
        if rota == "/api/logo":
            import shutil
            from . import relatorio_pdf
            origem = str(corpo.get("arquivo") or "").strip().strip('"')
            if not os.path.isfile(origem) or not origem.lower().endswith((".png", ".jpg", ".jpeg")):
                raise ValueError("Escolha uma imagem PNG ou JPG.")
            pasta = os.path.join(pasta_dados(), "recursos")
            os.makedirs(pasta, exist_ok=True)
            shutil.copyfile(origem, os.path.join(pasta, relatorio_pdf.NOME_LOGO))
            return {"logo": relatorio_pdf.caminho_logo(b.config())}
        if rota == "/api/copia":
            return {"arquivo": b.copia_de_seguranca()}
        if rota == "/api/restaurar":
            return b.restaurar(str(corpo.get("arquivo") or "").strip().strip('"'))
        if rota == "/api/exportar":
            formato = "csv" if corpo.get("formato") == "csv" else "xlsx"
            return {"arquivo": exportar(b, formato, filtros_historico(corpo.get("filtros") or {}))}
        if rota == "/api/serie/iniciar":
            return b.iniciar_serie(str(corpo.get("nome") or ""), str(corpo.get("observacao") or ""),
                                   b.config().get("operador", ""))
        if rota == "/api/serie/encerrar":
            from . import relatorio_multi
            id_ = int(corpo.get("id"))
            atual = b.serie(id_)
            if not atual:
                raise KeyError("série")
            pendentes = [a for a in atual["analises"] if not a.get("avaliacao")]
            motivos = relatorio_multi.suspeitas(pendentes)
            decisoes = {int(d["id"]): d.get("decisao") for d in corpo.get("decisoes") or []}
            if motivos:
                faltam = [i for i in motivos if decisoes.get(i) not in relatorio_multi.DECISOES]
                por = str(corpo.get("confirmado_por") or "").strip()
                if faltam or not por:
                    return {"avaliar": [dict(id=a["id"], nome=a["nome"], blaine=a["blaine"], tipo=a["tipo"], motivos=motivos[a["id"]])
                                        for a in pendentes if a["id"] in motivos]}
                for i in motivos:
                    b.avaliar_analise(i, relatorio_multi.DECISOES[decisoes[i]], por, "; ".join(motivos[i]))
                repetir = [i for i in motivos if decisoes[i] == "repetir"]
                if repetir:  # a série continua aberta para medir de novo
                    return {"repetir": [b.analise(i) for i in repetir], "serie": b.serie(id_)}
            serie = b.encerrar_serie(id_)
            if serie and serie["analises"]:  # gera na hora o relatório combinado e a pasta da série
                try:
                    serie["relatorio"] = relatorio_multi.salvar(b, relatorio_multi.montar(b, serie_id=serie["id"]))
                except Exception as e:  # noqa: BLE001 - a série já está encerrada; o relatório pode ser refeito
                    LOG.exception("falha no relatório da série")
                    serie["relatorio_erro"] = str(e)
            return serie
        if rota == "/api/relatorio/multi":
            from . import relatorio_multi
            return relatorio_multi.montar(b, corpo.get("ids"), corpo.get("serie_id"), str(corpo.get("titulo") or ""),
                                          str(corpo.get("observacao") or ""))
        if rota == "/api/relatorio/multi/pdf":
            from . import relatorio_multi
            dados = relatorio_multi.montar(b, corpo.get("ids"), corpo.get("serie_id"), str(corpo.get("titulo") or ""),
                                           str(corpo.get("observacao") or ""))
            r = relatorio_multi.salvar(b, dados)
            if corpo.get("abrir") and hasattr(os, "startfile"):
                os.startfile(r["pdf"])  # noqa: S606 - abre o PDF no leitor padrão
            return r
        if rota == "/api/ensaio/salvar":
            return salvar_ensaio(b, int(corpo.get("id")))
        if rota == "/api/ensaio/abrir":
            if corpo.get("id"):
                pasta = pasta_do_ensaio(b, int(corpo["id"])) or salvar_ensaio(b, int(corpo["id"]))["pasta"]
            else:
                pasta = pasta_ensaios(b.config())
                os.makedirs(pasta, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(pasta)  # noqa: S606 - pasta local do próprio app
            return {"pasta": pasta}
        if rota == "/api/abrir-arquivo":
            alvo = str(corpo.get("arquivo") or "")
            if not (os.path.isfile(alvo) and alvo.lower().endswith((".pdf", ".csv"))):
                raise ValueError("Arquivo não encontrado.")
            if hasattr(os, "startfile"):
                os.startfile(alvo)  # noqa: S606 - relatório gerado pelo próprio app
            return {"ok": True}
        if rota == "/api/abrir-pasta":
            alvo = corpo.get("pasta") or pasta_dados()
            if hasattr(os, "startfile") and os.path.isdir(alvo):
                os.startfile(alvo)  # noqa: S606 - pasta local do próprio app
            return {"ok": True}
    raise LookupError(rota)


class Manipulador(BaseHTTPRequestHandler):
    est: Estado = None  # definido em criar_servidor
    server_version = "PelletLabBlaine"

    def log_message(self, formato, *args):  # silencia o log padrão no console
        LOG.debug("http " + formato, *args)

    def _responder(self, codigo: int, dados: bytes, tipo: str) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(dados)

    def _json(self, codigo: int, obj: Any) -> None:
        self._responder(codigo, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _api(self, metodo: str) -> None:
        url = urlparse(self.path)
        if not secrets.compare_digest(self.headers.get("X-Token", ""), self.est.token):
            return self._json(403, {"erro": "Sessão inválida. Feche e abra o programa novamente."})
        consulta = {k: v[-1] for k, v in parse_qs(url.query).items()}
        corpo = {}
        if metodo == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            if n:
                corpo = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        try:
            self._json(200, rotear(self.est, metodo, url.path, consulta, corpo))
        except LookupError as exc:
            self._json(404, {"erro": "Não encontrado: %s" % exc})
        except (ValueError, ErroTorre) as exc:
            self._json(400, {"erro": str(exc)})
        except Exception as exc:  # noqa: BLE001
            LOG.exception("erro na rota %s", url.path)
            self._json(500, {"erro": "Erro interno: %s" % exc})

    def do_GET(self):  # noqa: N802
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            return self._api("GET")
        if url.path == "/logo.png":
            from .relatorio_pdf import caminho_logo
            logo = caminho_logo(self.est.banco.config())
            if not logo:
                return self._responder(404, b"sem logo", "text/plain")
            with open(logo, "rb") as f:
                return self._responder(200, f.read(), "image/jpeg" if logo.lower().endswith((".jpg", ".jpeg")) else "image/png")
        nome = "index.html" if url.path in ("/", "/index.html") else url.path.lstrip("/")
        caminho = os.path.normpath(os.path.join(WEB, nome))
        if not caminho.startswith(WEB) or not os.path.isfile(caminho):
            return self._responder(404, b"nao encontrado", "text/plain")
        tipos = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
                 ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}
        with open(caminho, "rb") as f:
            self._responder(200, f.read(), tipos.get(os.path.splitext(caminho)[1], "application/octet-stream"))

    def do_POST(self):  # noqa: N802
        if urlparse(self.path).path.startswith("/api/"):
            return self._api("POST")
        self._responder(404, b"nao encontrado", "text/plain")


def criar_servidor(porta: int = 0, banco: Optional[Banco] = None, servico: Optional[Servico] = None
                   ) -> Tuple[ThreadingHTTPServer, str]:
    banco = banco or Banco()
    servico = servico or Servico(banco)
    token = secrets.token_urlsafe(24)
    manip = type("ManipuladorSessao", (Manipulador,), {"est": Estado(banco, servico, token)})
    srv = ThreadingHTTPServer(("127.0.0.1", porta), manip)
    srv.daemon_threads = True
    return srv, token
