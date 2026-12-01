"""Relatório combinado (multi teste): várias amostras num relatório só, com estatística e gráficos.

As amostras vêm de uma série medida no modo multi teste ou de uma seleção feita no Histórico.
O PDF segue o mesmo desenho do relatório individual (logo, cabeçalho do laboratório, faixas cinza,
células verdes) e desenha os gráficos com primitivas do fpdf2, sem matplotlib.
"""

import csv
import hashlib
import json
import math
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from . import __version__
from .banco import Banco
from .exportar import COLUNAS, _valor
from .relatorio_pdf import CABECALHO_1, CABECALHO_2, CINZA_FAIXA, VERDE_CELULA, _data, _fontes, _n, caminho_logo

AZUL = (31, 111, 232)
AZUL_CLARO = (127, 178, 255)
AMBAR = (232, 160, 32)
VERMELHO = (200, 60, 60)
CINZA_GRADE = (215, 215, 215)


# --- dados ----------------------------------------------------------------------
def tempos_validos(a: Dict[str, Any]) -> List[float]:
    """Tempos usados na média: sem o Time 0 quando há 2 ou mais (o app antigo já não guardava o Time 0)."""
    t = [x for x in (a.get("tempos") or []) if x is not None]
    if a.get("origem") == "legado" or len(t) < 2:
        return t
    return t[1:]


def _media_dp(v: List[float]) -> Tuple[Optional[float], Optional[float]]:
    if not v:
        return None, None
    m = sum(v) / len(v)
    if len(v) < 2:
        return m, None
    return m, math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def resumo_amostra(a: Dict[str, Any]) -> Dict[str, Any]:
    v = tempos_validos(a)
    m, dp = _media_dp(v)
    return {"tempo_medio_s": m, "tempo_dp_s": dp, "tempo_cv_pct": (100 * dp / m) if m and dp is not None else None,
            "n_tempos": len(v)}


def estatisticas(analises: List[Dict[str, Any]]) -> Dict[str, Any]:
    validas = [a for a in analises if a.get("blaine") is not None]
    valores = [float(a["blaine"]) for a in validas]
    m, dp = _media_dp(valores)
    e = {"amostras": len(analises), "validas": len(validas), "recusadas": len(analises) - len(validas),
         "media": m, "dp": dp, "cv_pct": (100 * dp / m) if m and dp is not None else None,
         "minimo": None, "maximo": None, "amplitude": None, "amostra_min": "", "amostra_max": ""}
    if validas:
        amin = min(validas, key=lambda a: a["blaine"])
        amax = max(validas, key=lambda a: a["blaine"])
        e.update(minimo=amin["blaine"], maximo=amax["blaine"], amplitude=amax["blaine"] - amin["blaine"],
                 amostra_min=amin.get("nome") or "registro %s" % amin["id"],
                 amostra_max=amax.get("nome") or "registro %s" % amax["id"])
    datas = sorted(a.get("data") or "" for a in analises if a.get("data"))
    e["data_inicio"], e["data_fim"] = (datas[0], datas[-1]) if datas else ("", "")
    e["equipamentos"] = sorted({a.get("equipamento") or "" for a in analises} - {""})
    e["operadores"] = sorted({a.get("operador") or "" for a in analises} - {""})
    e["faixas"] = sorted({a.get("faixa") for a in analises if a.get("faixa")})
    return e


def por_material(analises: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grupos: Dict[str, List[Dict[str, Any]]] = {}
    for a in analises:
        grupos.setdefault(a.get("tipo") or "(sem material)", []).append(a)
    saida = []
    for tipo, lista in grupos.items():
        v = [float(a["blaine"]) for a in lista if a.get("blaine") is not None]
        m, dp = _media_dp(v)
        saida.append({"material": tipo, "n": len(lista), "media": m, "dp": dp,
                      "cv_pct": (100 * dp / m) if m and dp is not None else None,
                      "minimo": min(v) if v else None, "maximo": max(v) if v else None})
    return sorted(saida, key=lambda g: g["material"])


LIMITE_DESVIO_MEDIANA = 0.10  # Blaine a mais de 10 % da mediana da série
LIMITE_CV_TEMPOS = 2.0        # repetições de tempo com CV acima de 2 %
DECISOES = {"manter": "mantida", "retirar": "retirada", "repetir": "retirada para repetir"}


def suspeitas(analises: List[Dict[str, Any]]) -> Dict[int, List[str]]:
    """Motivos de suspeita de cada análise do conjunto (avisos da medição, recusa, valor fora do conjunto)."""
    validos = sorted(float(a["blaine"]) for a in analises if a.get("blaine") is not None)
    mediana = None
    if len(validos) >= 3:
        k = len(validos) // 2
        mediana = validos[k] if len(validos) % 2 else (validos[k - 1] + validos[k]) / 2
    saida: Dict[int, List[str]] = {}
    for a in analises:
        m = [x for x in (a.get("avisos") or "").split(" | ") if x]
        if a.get("blaine") is None:
            m.append("medição recusada (sem resultado)")
        elif mediana:
            desvio = (a["blaine"] - mediana) / mediana
            if abs(desvio) > LIMITE_DESVIO_MEDIANA:
                m.append("Blaine %s difere %+.0f%% da mediana da série (%s)" % (
                    _n(a["blaine"], 0), 100 * desvio, _n(mediana, 0)))
        cv = resumo_amostra(a)["tempo_cv_pct"]
        if cv is not None and cv > LIMITE_CV_TEMPOS:
            m.append("tempos das repetições com CV de %s%%" % _n(cv, 2))
        if m:
            saida[a["id"]] = m
    return saida


def montar(banco: Banco, ids: Optional[List[int]] = None, serie_id: Optional[int] = None,
           titulo: str = "", observacao: str = "") -> Dict[str, Any]:
    """Dados do relatório combinado (a interface desenha a prévia com eles)."""
    serie = banco.serie(int(serie_id)) if serie_id else None
    if serie:
        analises = banco.analises_por_ids([a["id"] for a in serie["analises"]])
        titulo = titulo or serie["nome"]
        observacao = observacao or serie.get("observacao") or ""
    else:
        analises = banco.analises_por_ids(ids or [])
    if not analises:
        raise ValueError("Nenhuma análise para o relatório combinado. Meça amostras na série ou marque testes no Histórico.")
    retiradas = [a for a in analises if (a.get("avaliacao") or "").startswith("retirada")]
    analises = [a for a in analises if a not in retiradas]
    if not analises:
        raise ValueError("Todas as amostras foram retiradas pelo operador: não há o que relatar.")
    motivos = suspeitas(analises)
    for a in analises + retiradas:
        a.update(resumo_amostra(a))
        a["suspeita"] = motivos.get(a["id"]) or ([a["avaliacao_motivo"]] if a.get("avaliacao_motivo") else [])
    return {"titulo": titulo or "Relatório combinado (%d amostras)" % len(analises), "observacao": observacao,
            "retiradas": retiradas,
            "serie": {k: serie[k] for k in ("id", "nome", "observacao", "criado_em", "encerrada_em")} if serie else None,
            "analises": analises, "estatisticas": estatisticas(analises), "por_material": por_material(analises)}


def hash_conjunto(dados: Dict[str, Any]) -> str:
    chaves = ["id", "data", "nome", "densidade", "massa_g", "porosidade", "temperatura_c", "tempos", "constante", "blaine"]
    texto = json.dumps([{k: a.get(k) for k in chaves} for a in dados["analises"]], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _rotulo(a: Dict[str, Any], i: int) -> str:
    return "%d. %s%s" % (i + 1, a.get("nome") or "registro %s" % a["id"], " (*)" if a.get("suspeita") else "")


def _passo_bonito(intervalo: float, divisoes: int = 5) -> float:
    if intervalo <= 0:
        return 1.0
    bruto = intervalo / divisoes
    base = 10 ** math.floor(math.log10(bruto))
    for f in (1, 2, 2.5, 5, 10):
        if bruto <= f * base:
            return f * base
    return 10 * base


# --- PDF ---------------------------------------------------------------------------
def gerar_pdf(banco: Banco, dados: Dict[str, Any], destino: str) -> str:
    from fpdf import FPDF

    cfg = banco.config()
    fontes = _fontes()
    familia = "Base" if fontes else "Helvetica"
    logo = caminho_logo(cfg)
    usar_logo = logo and cfg.get("usar_logo", "1") != "0"
    gerado = datetime.now()
    sha = hash_conjunto(dados)
    analises = dados["analises"]
    est = dados["estatisticas"]
    serie = dados.get("serie")
    rodape = "PelletLab Blaine %s · %s · %d amostras · dados sha256 %s… · gerado em %s" % (
        __version__, "série nº %s" % serie["id"] if serie else "seleção do histórico", len(analises), sha[:16],
        gerado.strftime("%d/%m/%Y %H:%M"))

    def texto(t: Any) -> str:
        t = str(t)
        return t if fontes else t.replace("ρ", "rho").replace("—", "-").replace("σ", "dp").encode(
            "latin-1", "replace").decode("latin-1")

    class Doc(FPDF):
        def header(self):
            if usar_logo:
                self.image(logo, x=14, y=9, h=11)
            self.set_font(familia, "", 8.6)
            self.set_text_color(0, 0, 0)
            self.set_xy(52, 10)
            self.cell(144, 4.4, texto(cfg.get("cabecalho_1") or CABECALHO_1), align="C")
            self.set_xy(52, 14.6)
            self.cell(144, 4.4, texto(cfg.get("cabecalho_2") or CABECALHO_2), align="C")
            self.set_draw_color(85, 85, 85)
            self.set_line_width(0.2)
            self.line(14, 22, 196, 22)
            self.set_y(25)

        def footer(self):
            self.set_y(-11)
            self.set_font(familia, "", 6)
            self.set_text_color(102, 102, 102)
            self.cell(0, 4, texto("%s · página %d/{nb}" % (rodape, self.page_no())), align="C")
            self.set_text_color(0, 0, 0)

    pdf = Doc(format="A4", unit="mm")
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_margins(14, 12, 14)
    if fontes:
        pdf.add_font("Base", "", fontes[0])
        pdf.add_font("Base", "B", fontes[1])
    pdf.set_creator("PelletLab Blaine %s" % __version__)
    pdf.set_title(texto("Relatório Blaine combinado - %s" % dados["titulo"]))
    pdf.add_page()

    def garantir(altura: float):
        if pdf.get_y() + altura > pdf.h - 18:
            pdf.add_page()

    def faixa(titulo: str, altura_seguinte: float = 12):
        garantir(9 + altura_seguinte)
        pdf.ln(2)
        pdf.set_fill_color(*CINZA_FAIXA)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font(familia, "B", 8.6)
        pdf.cell(0, 5, texto(titulo), align="C", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    def tabela_kv(pares: List[tuple], colunas: int = 2):
        pares = [p for p in pares if p[1] not in (None, "")]
        largura = 182.0 / colunas
        linhas = (len(pares) + colunas - 1) // colunas
        pdf.set_draw_color(160, 160, 160)
        for i in range(linhas):
            for c in range(colunas):
                k = c * linhas + i
                rot, val = pares[k] if k < len(pares) else ("", "")
                pdf.set_fill_color(*(VERDE_CELULA if i % 2 == 0 else (255, 255, 255)))
                pdf.set_font(familia, "", 8.2)
                pdf.cell(largura * 0.42, 5.2, texto(rot), border=1, fill=True)
                pdf.set_font(familia, "B", 8.2)
                pdf.cell(largura * 0.58, 5.2, texto(val), border=1, fill=True, align="R")
            pdf.ln(5.2)

    def cortar(t: str, largura: float) -> str:
        t = texto(t)
        while t and pdf.get_string_width(t) > largura - 1.5:
            t = t[:-2] + "…" if fontes else t[:-2] + "."
            if len(t) <= 2:
                break
        return t

    def tabela(cab: List[str], corpo: List[List[str]], larguras: List[float], alinhar: List[str], destaque=None):
        def cabecalho():
            pdf.set_draw_color(160, 160, 160)
            pdf.set_font(familia, "B", 7.4)
            pdf.set_fill_color(225, 225, 225)
            for t, w in zip(cab, larguras):
                pdf.cell(w, 5, texto(t), border=1, fill=True, align="C")
            pdf.ln(5)
        cabecalho()
        for i, linha in enumerate(corpo):
            if pdf.get_y() + 5 > pdf.h - 18:
                pdf.add_page()
                cabecalho()
            pdf.set_fill_color(*(VERDE_CELULA if i % 2 == 0 else (255, 255, 255)))
            for j, (t, w, al) in enumerate(zip(linha, larguras, alinhar)):
                pdf.set_font(familia, "B" if destaque is not None and j == destaque else "", 7.4)
                pdf.cell(w, 5, cortar(t, w), border=1, fill=True, align=al)
            pdf.ln(5)

    # cabeçalho do relatório
    faixa("RELATÓRIO COMBINADO DE SUPERFÍCIE ESPECÍFICA - MÉTODO BLAINE (%d AMOSTRAS)" % len(analises))
    periodo = _data(est["data_inicio"])[:10]
    if est["data_fim"] and est["data_fim"] != est["data_inicio"]:
        periodo += " a " + _data(est["data_fim"])[:10]
    tabela_kv([
        ("Série / título", dados["titulo"]), ("Observação", dados.get("observacao")),
        ("Origem", "modo multi teste (série nº %s)" % serie["id"] if serie else "seleção no histórico"),
        ("Período das análises", periodo), ("Equipamento", ", ".join(est["equipamentos"])),
        ("Operador(es)", ", ".join(est["operadores"])), ("Faixa(s)", ", ".join(str(f) for f in est["faixas"])),
        ("Gerado em", gerado.strftime("%d/%m/%Y %H:%M")),
    ])

    faixa("RESUMO ESTATÍSTICO (BLAINE, cm²/g)", 30)
    tabela_kv([
        ("Amostras", "%d (%d válidas%s)" % (est["amostras"], est["validas"],
                                           ", %d recusadas" % est["recusadas"] if est["recusadas"] else "")),
        ("Média", _n(est["media"], 0, " cm²/g")), ("Desvio padrão", _n(est["dp"], 0, " cm²/g")),
        ("Coeficiente de variação", _n(est["cv_pct"], 2, " %")),
        ("Mínimo", "%s (%s)" % (_n(est["minimo"], 0), est["amostra_min"]) if est["minimo"] is not None else "—"),
        ("Máximo", "%s (%s)" % (_n(est["maximo"], 0), est["amostra_max"]) if est["maximo"] is not None else "—"),
        ("Amplitude", _n(est["amplitude"], 0, " cm²/g")),
    ])

    # Gráficos paginados em A4: cada página recebe só as linhas que cabem nela (mesma escala em todas as partes),
    # o cabeçalho da faixa se repete com "(continuação)" e nenhuma linha fica cortada entre páginas.
    passo_linha = 6.0 if len(analises) <= 25 else 4.8
    rot_w, x0 = 52.0, 14.0 + 52.0

    def partes(titulo: str, rodape_mm: float):
        """Divide as amostras em blocos que cabem no espaço restante de cada página."""
        i, primeira = 0, True
        while i < len(analises):
            disponivel = pdf.h - 18 - (pdf.get_y() + 9) - rodape_mm
            linhas = int(disponivel // passo_linha)
            if linhas < min(5, len(analises) - i):
                pdf.add_page()
                continue
            faixa(titulo + ("" if primeira else " (continuação)"), 0)
            yield i, analises[i:i + linhas]
            i += linhas
            primeira = False

    def eixo(y0: float, alt_area: float, x_de, inicio: float, fim: float, passo: float, sufixo: str, casas: int, largura: float):
        pdf.set_font(familia, "", 6.6)
        v = inicio
        while v <= fim + 1e-9:
            x = x_de(v)
            pdf.set_draw_color(*CINZA_GRADE)
            pdf.line(x, y0, x, y0 + alt_area)
            pdf.set_text_color(90, 90, 90)
            pdf.set_xy(x - 10, y0 + alt_area + 0.8)
            pdf.cell(20, 3, texto(_n(v, casas) + sufixo), align="C")
            v += passo
        pdf.set_draw_color(120, 120, 120)
        pdf.line(x0, y0, x0, y0 + alt_area)

    # gráfico 1: barras horizontais com o Blaine de cada amostra e a média
    w = 182.0 - rot_w - 16
    vals = [a["blaine"] for a in analises if a.get("blaine") is not None]
    topo = max(vals) if vals else 1
    passo = _passo_bonito(topo * 1.08)
    escala_max = passo * math.ceil(topo * 1.08 / passo)
    pdf.set_line_width(0.15)
    for ini, bloco in partes("GRÁFICO 1 - SUPERFÍCIE ESPECÍFICA BLAINE POR AMOSTRA", 10):
        y0 = pdf.get_y() + 1
        alt_area = len(bloco) * passo_linha
        eixo(y0, alt_area, lambda v: x0 + w * v / escala_max, 0.0, escala_max, passo, "", 0, w)
        for k, a in enumerate(bloco):
            i = ini + k
            y = y0 + k * passo_linha
            pdf.set_text_color(0, 0, 0)
            pdf.set_font(familia, "", 7.2)
            pdf.set_xy(14, y + (passo_linha - 3.6) / 2)
            pdf.cell(rot_w - 2, 3.6, cortar(_rotulo(a, i), rot_w - 2), align="R")
            if a.get("blaine") is None:
                pdf.set_text_color(*VERMELHO)
                pdf.set_xy(x0 + 1, y + (passo_linha - 3.6) / 2)
                pdf.cell(40, 3.6, texto("medição recusada"))
                continue
            bw = w * a["blaine"] / escala_max
            pdf.set_fill_color(*(AMBAR if a.get("suspeita") else AZUL))
            pdf.rect(x0, y + passo_linha * 0.18, bw, passo_linha * 0.64, style="F")
            pdf.set_font(familia, "B", 7)
            pdf.set_xy(x0 + bw + 1, y + (passo_linha - 3.6) / 2)
            pdf.cell(16, 3.6, texto(_n(a["blaine"], 0)))
        if est["media"] is not None:
            xm = x0 + w * est["media"] / escala_max
            pdf.set_draw_color(*VERMELHO)
            pdf.set_line_width(0.35)
            pdf.set_dash_pattern(dash=1.2, gap=0.9)
            pdf.line(xm, y0 - 1, xm, y0 + alt_area)
            pdf.set_dash_pattern()
            pdf.set_line_width(0.15)
            pdf.set_text_color(*VERMELHO)
            pdf.set_font(familia, "B", 6.6)
            pdf.set_xy(xm - 20, y0 + alt_area + 3.6)
            pdf.cell(40, 3, texto("média %s" % _n(est["media"], 0)), align="C")
        pdf.set_text_color(0, 0, 0)
        pdf.set_y(y0 + alt_area + 8)

    # gráfico 2: dispersão dos tempos de passagem de cada amostra
    todos = [t for a in analises for t in (a.get("tempos") or []) if t is not None]
    if todos:
        tmin, tmax = min(todos), max(todos)
        folga = max(0.5, (tmax - tmin) * 0.08)
        passo = _passo_bonito(tmax - tmin + 2 * folga)
        inicio = max(0.0, passo * math.floor((tmin - folga) / passo))
        fim = passo * math.ceil((tmax + folga) / passo)
        w2 = 182.0 - rot_w - 22

        def xt(t):
            return x0 + w2 * (t - inicio) / (fim - inicio)
        for ini, bloco in partes("GRÁFICO 2 - TEMPOS DE PASSAGEM POR AMOSTRA (REPETIÇÕES)", 12):
            y0 = pdf.get_y() + 1
            alt_area = len(bloco) * passo_linha
            eixo(y0, alt_area, xt, inicio, fim, passo, " s", 1 if passo < 1 else 0, w2)
            for k, a in enumerate(bloco):
                i = ini + k
                y = y0 + k * passo_linha + passo_linha / 2
                pdf.set_text_color(0, 0, 0)
                pdf.set_font(familia, "", 7.2)
                pdf.set_xy(14, y - 1.8)
                pdf.cell(rot_w - 2, 3.6, cortar(_rotulo(a, i), rot_w - 2), align="R")
                pdf.set_draw_color(*CINZA_GRADE)
                pdf.line(x0, y, x0 + w2, y)
                tempos = [t for t in (a.get("tempos") or []) if t is not None]
                descarta = a.get("origem") != "legado" and len(tempos) > 1
                for j, t in enumerate(tempos):
                    if descarta and j == 0:
                        pdf.set_draw_color(150, 150, 150)
                        pdf.ellipse(xt(t) - 0.9, y - 0.9, 1.8, 1.8, style="D")
                    else:
                        pdf.set_fill_color(*AZUL)
                        pdf.ellipse(xt(t) - 0.9, y - 0.9, 1.8, 1.8, style="F")
                if a.get("tempo_medio_s"):
                    pdf.set_draw_color(*VERMELHO)
                    pdf.set_line_width(0.4)
                    pdf.line(xt(a["tempo_medio_s"]), y - 1.8, xt(a["tempo_medio_s"]), y + 1.8)
                    pdf.set_line_width(0.15)
                pdf.set_font(familia, "", 6.4)
                pdf.set_text_color(70, 70, 70)
                pdf.set_xy(x0 + w2 + 1, y - 1.6)
                cv = a.get("tempo_cv_pct")
                pdf.cell(21, 3.2, texto("CV %s" % _n(cv, 2, "%") if cv is not None else ""))
            pdf.set_y(y0 + alt_area + 5)
            pdf.set_font(familia, "", 6.6)
            pdf.set_text_color(80, 80, 80)
            pdf.cell(0, 3.4, texto("● tempo usado na média   ○ Time 0 descartado   | média da amostra   "
                                   "CV = coeficiente de variação dos tempos usados"), align="C",
                     new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(0, 0, 0)

    # tabela de resultados
    faixa("RESULTADOS POR AMOSTRA", 20)
    corpo = []
    for i, a in enumerate(analises):
        corpo.append([str(i + 1), (a.get("nome") or "—") + (" (*)" if a.get("suspeita") else ""), a.get("tipo") or "", _data(a.get("data"))[:10],
                      "%s/%s" % (a.get("faixa"), a.get("numero")), _n(a.get("densidade"), 3), _n(a.get("massa_g"), 3),
                      _n(a.get("porosidade"), 4), _n(a.get("temperatura_c"), 1), _n(a.get("tempo_medio_s"), 2),
                      _n(a.get("tempo_cv_pct"), 2), "recusada" if a.get("blaine") is None else _n(a["blaine"], 0)])
    tabela(["#", "Amostra", "Material", "Data", "F/Nº", "ρ (g/cm³)", "m (g)", "e", "T (°C)", "t méd. (s)", "CV t %",
            "Blaine"], corpo, [6, 31, 20, 17, 11, 14, 13, 13, 10, 15, 12, 20],
           ["C", "L", "L", "C", "C", "R", "R", "R", "R", "R", "R", "R"], destaque=11)

    grupos = dados.get("por_material") or []
    if len(grupos) > 1:
        faixa("POR MATERIAL", 6 + 5 * len(grupos))
        tabela(["Material", "Amostras", "Média", "Desvio padrão", "CV (%)", "Mínimo", "Máximo"],
               [[g["material"], str(g["n"]), _n(g["media"], 0), _n(g["dp"], 0), _n(g["cv_pct"], 2),
                 _n(g["minimo"], 0), _n(g["maximo"], 0)] for g in grupos],
               [46, 20, 24, 24, 20, 24, 24], ["L", "C", "R", "R", "R", "R", "R"])

    marcadas = [(_rotulo(a, i), a) for i, a in enumerate(analises) if a.get("suspeita")]
    marcadas += [("retirada: %s" % (a.get("nome") or "registro %s" % a["id"]), a) for a in dados.get("retiradas") or []]
    if marcadas:
        faixa("MEDIÇÕES SUSPEITAS E AVALIAÇÃO DO OPERADOR", 16)
        tabela(["Amostra", "Motivo da suspeita", "Decisão do operador", "Avaliado por", "Em"],
               [[r, "; ".join(a.get("suspeita") or []) or "—", a.get("avaliacao") or "não avaliada",
                 a.get("avaliacao_por") or "—", _data(a.get("avaliacao_em"))[:16] or "—"] for r, a in marcadas],
               [32, 68, 30, 24, 28], ["L", "L", "C", "C", "C"])
        pdf.set_font(familia, "", 6.6)
        pdf.set_text_color(80, 80, 80)
        pdf.multi_cell(0, 3.4, texto(
            "(*) medição suspeita: aviso da própria medição, medição recusada, Blaine a mais de %d%% da mediana da série "
            "ou tempos das repetições com CV acima de %s%%. Barras em laranja no gráfico 1. Amostras retiradas pelo operador "
            "não entram na estatística." % (round(100 * LIMITE_DESVIO_MEDIANA), _n(LIMITE_CV_TEMPOS, 0))),
            new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)

    garantir(30)
    pdf.ln(3)
    pdf.set_font(familia, "", 7)
    pdf.set_text_color(80, 80, 80)
    pdf.multi_cell(0, 3.5, texto(
        "Método: cálculo idêntico ao PC-Blaine Star (ZEB), viscosidade do ar pela tabela ASTM C204, Time 0 descartado com "
        "2 ou mais medições e resultado arredondado para a dezena de cm²/g. Estatística sobre as medições válidas "
        "(desvio padrão amostral, n−1). Cada amostra mantém o próprio relatório individual com a calibração utilizada."),
        new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    garantir(24)  # assinaturas sempre inteiras, na última página
    pdf.ln(14)
    pdf.set_font(familia, "", 8.2)
    y = pdf.get_y()
    pdf.set_draw_color(85, 85, 85)
    pdf.line(24, y, 94, y)
    pdf.line(116, y, 186, y)
    pdf.set_xy(24, y + 1)
    pdf.cell(70, 4, texto("Operador: %s" % ", ".join(est["operadores"])), align="C")
    pdf.set_xy(116, y + 1)
    pdf.cell(70, 4, texto("Revisão / aprovação"), align="C")
    pdf.output(destino)
    return destino


# --- pasta do relatório combinado -------------------------------------------------
def salvar(banco: Banco, dados: Dict[str, Any]) -> Dict[str, str]:
    """Grava PDF e CSV do relatório combinado numa pasta própria, junto às pastas dos ensaios."""
    import glob

    from .ensaios import _limpo, pasta_do_ensaio, pasta_ensaios

    agora = datetime.now()
    serie = dados.get("serie")
    marca = "serie%d_%s" % (serie["id"], _limpo(serie["nome"])) if serie else "combinado_%damostras_%s" % (
        len(dados["analises"]), _limpo(dados["titulo"], 30))
    base = pasta_ensaios(banco.config())
    existente = sorted(glob.glob(os.path.join(glob.escape(base), "*", "*_serie%d_*" % serie["id"]))) if serie else []
    pasta = existente[-1] if existente else os.path.join(base, agora.strftime("%Y-%m"), "%s_%s" % (agora.strftime("%Y%m%d_%H%M%S"), marca))
    os.makedirs(pasta, exist_ok=True)
    # referência às pastas individuais (que continuam onde estão): índice em texto e atalhos do Windows
    atalhos = os.path.join(pasta, "Ensaios individuais")
    os.makedirs(atalhos, exist_ok=True)
    linhas_indice = ["Relatório combinado: %s" % dados["titulo"], "Gerado em %s" % agora.strftime("%d/%m/%Y %H:%M"), ""]
    for i, a in enumerate(dados["analises"]):
        individual = pasta_do_ensaio(banco, a["id"])
        rot = "%02d_%s_reg%d" % (i + 1, _limpo(a.get("nome")), a["id"])
        linhas_indice.append("%d. %s (registro %d, Blaine %s): %s" % (
            i + 1, a.get("nome") or "—", a["id"], a.get("blaine") if a.get("blaine") is not None else "recusada",
            individual or "sem pasta individual (análise importada ou anterior à 0.4.1)"))
        if individual:
            with open(os.path.join(atalhos, rot + ".url"), "w", encoding="utf-8") as f:
                f.write("[InternetShortcut]\nURL=file:///%s\n" % individual.replace("\\", "/"))
    with open(os.path.join(pasta, "Ensaios individuais.txt"), "w", encoding="utf-8-sig") as f:
        f.write("\n".join(linhas_indice) + "\n")
    nome = os.path.basename(pasta)  # mesmo nome da pasta: data_hora_serie<nº>_<nome>
    pdf = gerar_pdf(banco, dados, os.path.join(pasta, nome + ".pdf"))
    caminho_csv = os.path.join(pasta, nome + ".csv")
    est = dados["estatisticas"]
    with open(caminho_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Relatório combinado", dados["titulo"]])
        w.writerow([])
        w.writerow(["#"] + [t for _, t in COLUNAS] + ["Tempo médio (s)", "CV dos tempos (%)", "Suspeita", "Avaliação do operador",
                                                       "Avaliado por", "Avaliado em", "No relatório"])
        for i, a in enumerate(dados["analises"] + (dados.get("retiradas") or [])):
            extra = [_valor({"x": a.get("tempo_medio_s")}, "x", True), _valor({"x": a.get("tempo_cv_pct")}, "x", True),
                     "; ".join(a.get("suspeita") or []), a.get("avaliacao") or ("não avaliada" if a.get("suspeita") else ""),
                     a.get("avaliacao_por") or "", a.get("avaliacao_em") or "",
                     "não (retirada)" if i >= len(dados["analises"]) else "sim"]
            w.writerow([i + 1] + [_valor(a, c, True) for c, _ in COLUNAS] + extra)
        w.writerow([])
        br = lambda v, c=0: "" if v is None else ("%.*f" % (c, v)).replace(".", ",")  # noqa: E731
        for rot, val in (("Amostras", est["amostras"]), ("Válidas", est["validas"]), ("Média (cm²/g)", br(est["media"], 1)),
                         ("Desvio padrão (cm²/g)", br(est["dp"], 1)), ("CV (%)", br(est["cv_pct"], 2)),
                         ("Mínimo", br(est["minimo"])), ("Máximo", br(est["maximo"])), ("Amplitude", br(est["amplitude"]))):
            w.writerow([rot, val])
    return {"pasta": pasta, "pdf": pdf, "csv": caminho_csv}
