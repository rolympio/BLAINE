"""Pasta de cada ensaio: ao terminar uma análise, o app grava o PDF e o CSV do teste
numa pasta própria (como o MicroscopiaAI), em Documentos\\PelletLab Blaine\\Ensaios\\AAAA-MM\\."""

import csv
import glob
import os
from datetime import datetime
from typing import Any, Dict, Optional

from .banco import Banco
from .exportar import COLUNAS, _valor


def pasta_ensaios(config: Optional[Dict[str, str]] = None) -> str:
    escolhida = ((config or {}).get("pasta_ensaios") or "").strip()
    if escolhida:
        return escolhida
    if os.environ.get("BLAINE_ENSAIOS"):
        return os.environ["BLAINE_ENSAIOS"]
    documentos = os.path.join(os.path.expanduser("~"), "Documents")
    if os.name == "nt":
        try:  # pasta Documentos real (pode estar no OneDrive ou em outro disco)
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                documentos = buf.value
        except Exception:  # noqa: BLE001
            pass
    return os.path.join(documentos, "PelletLab Blaine", "Ensaios")


def _limpo(texto: str, tamanho: int = 40) -> str:
    t = "".join(c if c.isalnum() or c in "-_" else "_" for c in (texto or "amostra").strip())
    return t.strip("_")[:tamanho] or "amostra"


def pasta_do_ensaio(banco: Banco, analise_id: int) -> Optional[str]:
    """Pasta já criada para a análise, se existir."""
    base = pasta_ensaios(banco.config())
    achados = sorted(glob.glob(os.path.join(glob.escape(base), "*", "*_reg%d_*" % int(analise_id))))
    return achados[-1] if achados else None


def salvar_ensaio(banco: Banco, analise_id: int) -> Dict[str, str]:
    """Cria (ou atualiza) a pasta do ensaio com o PDF e o CSV. Devolve os caminhos."""
    from . import relatorio_pdf

    a = banco.analise(int(analise_id))
    if not a:
        raise KeyError("análise %s" % analise_id)
    pasta = pasta_do_ensaio(banco, a["id"])
    if not pasta:
        quando = a.get("criado_em") or datetime.now().isoformat()
        try:
            instante = datetime.fromisoformat(quando[:19])
        except ValueError:
            instante = datetime.now()
        pasta = os.path.join(pasta_ensaios(banco.config()), instante.strftime("%Y-%m"),
                             "%s_reg%d_%s" % (instante.strftime("%Y%m%d_%H%M%S"), a["id"], _limpo(a.get("nome"))))
    os.makedirs(pasta, exist_ok=True)
    nome = os.path.basename(pasta)  # o arquivo leva o mesmo nome da pasta: data_hora_reg<nº>_<amostra>
    pdf = relatorio_pdf.gerar(banco, a["id"], os.path.join(pasta, nome + ".pdf"))
    caminho_csv = os.path.join(pasta, nome + ".csv")
    with open(caminho_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([t for _, t in COLUNAS])
        w.writerow([_valor(a, c, True) for c, _ in COLUNAS])
        w.writerow([])
        w.writerow(["Medição", "Tempo (s)", "Leitura da torre (ms)", "Situação"])
        tempos = a.get("tempos") or []
        brutos = a.get("tempos_ms") or []
        for i, t in enumerate(tempos):
            situacao = "descartado (Time 0)" if len(tempos) > 1 and i == 0 and a.get("origem") != "legado" else "usado na média"
            w.writerow(["Time %d" % i, ("%.2f" % t).replace(".", ","), brutos[i] if i < len(brutos) else "", situacao])
    return {"pasta": pasta, "pdf": pdf, "csv": caminho_csv}
