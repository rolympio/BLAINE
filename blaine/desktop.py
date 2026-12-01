"""Abre o PelletLab Blaine numa janela própria (WebView2), como o MicroscopiaAI Studio.

Uso:
    py -m blaine.desktop                  abre a janela
    py -m blaine.desktop --navegador      abre no navegador padrão
    py -m blaine.desktop --teste-abertura sobe o servidor, confere a API e sai (usado no build)
"""

import json
import logging
import os
import sys
import threading
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler

from . import __version__
from .banco import Banco, pasta_dados
from .servidor import NOME_APP, criar_servidor

LOG = logging.getLogger("pelletlab_blaine")
TITULO_JANELA = "%s %s" % (NOME_APP, __version__)


def configurar_log() -> str:
    pasta = os.path.join(pasta_dados(), "logs")
    os.makedirs(pasta, exist_ok=True)
    arquivo = os.path.join(pasta, "pelletlab_blaine.log")
    h = RotatingFileHandler(arquivo, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(h)
    LOG.setLevel(logging.INFO)
    return arquivo


def teste_abertura() -> int:
    """Autoteste do executável: servidor, banco e página respondem."""
    import tempfile

    pasta = tempfile.mkdtemp(prefix="pelletlab_teste_")
    banco = Banco(os.path.join(pasta, "teste.db"))
    srv, token = criar_servidor(0, banco)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    try:
        pagina = urllib.request.urlopen(base + "/").read().decode("utf-8")
        assert NOME_APP in pagina, "página sem o nome do app"
        req = urllib.request.Request(base + "/api/estado", headers={"X-Token": token})
        estado = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
        assert estado["app"] == NOME_APP
        print("teste-abertura OK: %s %s" % (estado["app"], estado["versao"]))
        return 0
    except Exception as exc:  # noqa: BLE001
        print("teste-abertura FALHOU: %s" % exc)
        return 1
    finally:
        srv.shutdown()
        srv.server_close()
        banco.fechar()


class ApiJanela:
    """Funções chamadas pela página via window.pywebview.api (só na janela própria).

    Atenção: o pywebview percorre todos os atributos públicos deste objeto para expô-los ao
    JavaScript. Guardar a janela num atributo público (sem "_") faz ele percorrer o objeto da
    janela inteiro e trava a interface ("Não está respondendo"), visto em 01/12/2026.
    """

    def __init__(self):
        self._janela = None

    def escolher_pasta(self):
        import webview

        r = self._janela.create_file_dialog(webview.FOLDER_DIALOG) if self._janela else None
        return r[0] if r else ""

    def escolher_reg(self):
        import webview

        tipos = ("Registro do Windows (*.reg)", "Todos os arquivos (*.*)")
        r = self._janela.create_file_dialog(webview.OPEN_DIALOG, file_types=tipos) if self._janela else None
        return r[0] if r else ""


def abrir(navegador: bool = False) -> int:
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PelletLab.Blaine")
        except Exception:  # noqa: BLE001
            pass
    LOG.info("iniciando %s", TITULO_JANELA)
    banco = Banco()
    try:
        resumo = banco.semear_primeira_vez()
        if resumo:
            LOG.info("configuração do WinBlaine importada: %s", resumo)
    except Exception:  # noqa: BLE001 - não impede abrir o programa
        LOG.exception("falha ao ler o registro do WinBlaine")
    srv, token = criar_servidor(0, banco)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/?t=%s" % (srv.server_address[1], token)
    try:
        if not navegador:
            try:
                import webview  # pywebview
            except ImportError:
                LOG.warning("pywebview ausente: abrindo no navegador")
                navegador = True
        if not navegador:
            try:
                api = ApiJanela()
                api._janela = webview.create_window(TITULO_JANELA, url, js_api=api, width=1440, height=900,
                                                   min_size=(1100, 700), background_color="#0b1220")
                webview.start(private_mode=True)
                return 0
            except Exception:  # noqa: BLE001 - WebView2 ausente: usa o navegador
                LOG.exception("janela WebView2 falhou: abrindo no navegador")
        webbrowser.open(url)
        print("%s aberto no navegador: %s" % (NOME_APP, url))
        input("Deixe esta janela aberta. Pressione Enter para encerrar.\n")
        return 0
    finally:
        srv.shutdown()
        srv.server_close()
        LOG.info("encerrado")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--teste-abertura" in argv:
        return teste_abertura()
    configurar_log()
    return abrir(navegador="--navegador" in argv)


if __name__ == "__main__":
    sys.exit(main())
