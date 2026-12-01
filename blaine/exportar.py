"""Exportação do histórico para CSV (Excel pt-BR) e XLSX, com os campos de rastreabilidade."""

import csv
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from .banco import Banco, pasta_dados

COLUNAS = [
    ("data", "Data"), ("criado_em", "Registrado em"), ("equipamento", "Equipamento"), ("faixa", "Faixa"), ("numero", "Nº"),
    ("nome", "Nome / lote"), ("observacao", "Observação"), ("tipo", "Material"),
    ("densidade", "Densidade (g/cm³)"), ("massa_g", "Massa (g)"), ("distancia_residual_mm", "Dist. residual (mm)"),
    ("porosidade", "Porosidade"), ("temperatura_c", "Temperatura (°C)"), ("fonte_temperatura", "Fonte da temperatura"),
    ("tempos", "Tempos (s)"), ("tempos_ms", "Tempos brutos da torre (ms)"), ("blaine", "Blaine (cm²/g)"),
    ("blaine_bruto", "Blaine sem arredondar"), ("constante", "Constante K"), ("calibracao_id", "Calibração (id)"),
    ("avisos", "Avisos"), ("operador", "Operador"), ("porta", "Porta"), ("serie_torre", "Nº de série da torre"), ("versao_app", "Versão do app"),
    ("origem", "Origem"), ("arquivo_origem", "Arquivo do app antigo"),
]


def _valor(a: Dict[str, Any], chave: str, decimal_virgula: bool):
    v = a.get(chave)
    if chave in ("tempos", "tempos_ms"):
        v = "; ".join(("%.2f" % x if chave == "tempos" else str(x)) for x in (v or []))
        return v.replace(".", ",") if decimal_virgula else v
    if v is None:
        return ""
    if isinstance(v, float) and decimal_virgula:
        return str(v).replace(".", ",")
    return v


def _destino(extensao: str) -> str:
    pasta = os.path.join(pasta_dados(), "exportacoes")
    os.makedirs(pasta, exist_ok=True)
    return os.path.join(pasta, "pelletlab_blaine_%s.%s" % (datetime.now().strftime("%Y%m%d_%H%M%S"), extensao))


def exportar(banco: Banco, formato: str = "xlsx", filtros: Optional[Dict[str, Any]] = None,
             destino: Optional[str] = None) -> str:
    filtros = dict(filtros or {})
    filtros["limite"] = 10 ** 7
    linhas: List[Dict[str, Any]] = banco.analises(**filtros)["analises"]
    if formato == "csv":
        destino = destino or _destino("csv")
        with open(destino, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow([t for _, t in COLUNAS])
            for a in linhas:
                w.writerow([_valor(a, c, True) for c, _ in COLUNAS])
        return destino
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    destino = destino or _destino("xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "Análises"
    ws.append([t for _, t in COLUNAS])
    for cel in ws[1]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="1F6FE8")
    aviso = PatternFill("solid", fgColor="FFF1D6")
    for a in linhas:
        ws.append([_valor(a, c, False) for c, _ in COLUNAS])
        if a.get("avisos"):
            for cel in ws[ws.max_row]:
                cel.fill = aviso
    for i, (c, t) in enumerate(COLUNAS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(10, min(40, len(t) + 4))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    cal = wb.create_sheet("Calibrações")
    campos = ["id", "equipamento_id", "faixa", "data", "cilindro", "constante", "volume_cm3", "diametro_mm", "superficie_padrao",
              "densidade_padrao", "porosidade_padrao", "massa_padrao_g", "temperatura_c", "tempos", "tempos_ms",
              "lote_padrao", "serie_torre", "operador", "porta", "versao_app", "origem", "criado_em"]
    cal.append(campos)
    for cel in cal[1]:
        cel.font = Font(bold=True)
    for e in banco.equipamentos():
        for c in banco.calibracoes(equipamento_id=e["id"]):
            cal.append([_valor(c, k, False) for k in campos])
    info = wb.create_sheet("Sobre")
    from . import __version__
    info.append(["Gerado por", "PelletLab Blaine %s" % __version__])
    info.append(["Gerado em", datetime.now().strftime("%d/%m/%Y %H:%M:%S")])
    info.append(["Filtros", ", ".join("%s=%s" % kv for kv in filtros.items() if kv[0] != "limite" and kv[1])])
    info.append(["Linhas", len(linhas)])
    wb.save(destino)
    return destino
