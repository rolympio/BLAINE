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
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler

from . import __version__
from .banco import Banco, pasta_dados
from .servidor import NOME_APP, criar_servidor

LOG = logging.getLogger("pelletlab_blaine")
TITULO_JANELA = "%s %s" % (NOME_APP, __version__)
ICONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recursos", "pelletlab.ico")
COR_BARRA = "#0e1a31"        # mesma cor do topo da interface (.topo), como no MicroscopiaAI
COR_TEXTO_BARRA = "#e6edf7"
COR_BORDA_BARRA = "#22365a"


def _janela_deste_processo(titulo: str) -> int:
    """Janela visível deste processo com o título (outra instância aberta não é afetada)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    pid_atual, achados = os.getpid(), []
    tipo_enum = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visitar(h, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == pid_atual and user32.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(h, buf, 256)
            if buf.value == titulo:
                achados.append(h)
        return True

    user32.EnumWindows(tipo_enum(visitar), 0)
    return achados[0] if achados else 0


def _icone_janela(hwnd) -> None:
    import ctypes

    if not os.path.isfile(ICONE):
        return
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = ctypes.c_void_p
    user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    user32.SendMessageW.restype = ctypes.c_void_p
    user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    for tipo, mx, my in ((1, 11, 12), (0, 49, 50)):  # ICON_BIG (SM_CXICON) e ICON_SMALL (SM_CXSMICON)
        h = user32.LoadImageW(None, ICONE, 1, user32.GetSystemMetrics(mx), user32.GetSystemMetrics(my), 0x10)
        if h:
            user32.SendMessageW(hwnd, 0x80, ctypes.c_void_p(tipo), ctypes.c_void_p(h))


def _barra_de_titulo(titulo: str) -> None:
    """Barra de título nativa na cor do app (Windows 11: DWMWA_CAPTION_COLOR; Windows 10: modo escuro)."""
    if not sys.platform.startswith("win"):
        return
    import ctypes

    try:
        dwm = ctypes.windll.dwmapi
        hwnd = 0
        for _ in range(50):
            hwnd = _janela_deste_processo(titulo)
            if hwnd:
                break
            time.sleep(0.1)
        if not hwnd:
            LOG.warning("barra de título: janela não encontrada")
            return
        _icone_janela(hwnd)

        def cor(h):
            return ctypes.c_int(int(h[1:3], 16) | (int(h[3:5], 16) << 8) | (int(h[5:7], 16) << 16))

        def ajustar(atributo, valor):
            v = valor if isinstance(valor, ctypes.c_int) else ctypes.c_int(valor)
            return dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(v), ctypes.sizeof(v))

        res = dict(modo_escuro=ajustar(20, 1), cor_barra=ajustar(35, cor(COR_BARRA)),
                   cor_texto=ajustar(36, cor(COR_TEXTO_BARRA)), cor_borda=ajustar(34, cor(COR_BORDA_BARRA)))
        LOG.info("barra de título: %s", {k: hex(v & 0xFFFFFFFF) for k, v in res.items()})
    except Exception:  # noqa: BLE001 - cosmético: nunca impede abrir
        LOG.exception("barra de título")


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
    try:
        resumo = banco.migrar_legado(pastas_legado())
        if resumo:
            LOG.info("migração do WinBlaine: %s", resumo)
    except Exception:  # noqa: BLE001
        LOG.exception("falha na migração do WinBlaine")
    try:
        from .relatorio_pdf import caminho_logo
        LOG.info("logotipo do relatório: %s", caminho_logo(banco.config(), procurar=True))
    except Exception:  # noqa: BLE001
        LOG.exception("falha ao procurar o logotipo")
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


def pastas_legado():
    """Onde procurar os dados do WinBlaine na primeira abertura (instalador, pasta de dados, projeto)."""
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pastas = [os.path.join(pasta_dados(), "recursos", "legado")]
    if getattr(sys, "frozen", False):
        pastas.append(os.path.join(os.path.dirname(sys.executable), "recursos", "legado"))
    pastas += [os.path.join(raiz, "recursos", "legado"), os.path.join(os.path.dirname(raiz), "legado")]
    return pastas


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

    def _abrir(self, tipos):
        import webview

        r = self._janela.create_file_dialog(webview.OPEN_DIALOG, file_types=tipos) if self._janela else None
        return r[0] if r else ""

    def escolher_imagem(self):
        return self._abrir(("Imagens (*.png;*.jpg;*.jpeg)",))

    def escolher_copia(self):
        return self._abrir(("Cópia do PelletLab Blaine (*.db)", "Todos os arquivos (*.*)"))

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
            LOG.info("dados iniciais do WinBlaine gravados: %s", resumo)
    except Exception:  # noqa: BLE001 - não impede abrir o programa
        LOG.exception("falha ao gravar os dados iniciais")
    try:
        resumo = banco.migrar_legado(pastas_legado())
        if resumo:
            LOG.info("migração do WinBlaine: %s", resumo)
    except Exception:  # noqa: BLE001
        LOG.exception("falha na migração do WinBlaine")
    try:
        from .relatorio_pdf import caminho_logo
        LOG.info("logotipo do relatório: %s", caminho_logo(banco.config(), procurar=True))
    except Exception:  # noqa: BLE001
        LOG.exception("falha ao procurar o logotipo")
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
                # o pywebview redefine o ícone ao mostrar a janela: cor e ícone vão depois do evento 'shown'
                api._janela.events.shown += lambda *_: threading.Thread(
                    target=_barra_de_titulo, args=(TITULO_JANELA,), daemon=True).start()
                webview.start(private_mode=True, icon=ICONE if os.path.isfile(ICONE) else None)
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
