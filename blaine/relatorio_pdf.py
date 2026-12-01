"""Relatório PDF de uma análise, no padrão visual dos relatórios do MicroscopiaAI.

A4, logotipo da Vale e duas linhas de cabeçalho do laboratório, faixas de título cinza,
tabelas com células verdes alternadas e rodapé com versão, registro e hash dos dados.
O logotipo não fica no repositório: o programa procura logo_vale.png (ver caminho_logo()).
"""

import hashlib
import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

from . import __version__
from .banco import Banco, pasta_dados

CABECALHO_1 = "Diretoria de Pelotização - Gerência Enga. Processo e Sustentabilidade - Planta Piloto da Pelotização"
CABECALHO_2 = "Laboratório de Ensaios Físicos - Superfície Específica Blaine"
CINZA_FAIXA = (140, 140, 140)
VERDE_CELULA = (204, 255, 204)
NOME_LOGO = "logo_vale.png"


def _logo_do_microscopiaai() -> Optional[str]:
    """O MicroscopiaAI instalado (ou compilado) leva o logo_vale.png: reaproveita o mesmo arquivo."""
    import glob

    bases = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "MicroscopiaAI Studio"),
             os.path.join(os.environ.get("ProgramFiles", ""), "MicroscopiaAI Studio"),
             r"D:\AI\MicroscopiaAI", r"D:\Projetos\MicroscopiaAI"]
    for base in bases:
        if base and os.path.isdir(base):
            for padrao in ("**/recursos/" + NOME_LOGO, "**/" + NOME_LOGO):
                achados = glob.glob(os.path.join(base, padrao), recursive=True)
                if achados:
                    return achados[0]
    return None


def caminho_logo(config: Optional[Dict[str, str]] = None, procurar: bool = False) -> Optional[str]:
    """Logotipo: caminho configurado, pasta de dados, pasta do executável ou pasta do pacote.

    Com `procurar`, se não achar, copia o logo do MicroscopiaAI para a pasta de dados.
    """
    candidatos = []
    if config and config.get("logo"):
        candidatos.append(config["logo"])
    candidatos.append(os.path.join(pasta_dados(), "recursos", NOME_LOGO))
    if getattr(sys, "frozen", False):
        candidatos.append(os.path.join(os.path.dirname(sys.executable), "recursos", NOME_LOGO))
        candidatos.append(os.path.join(getattr(sys, "_MEIPASS", ""), "recursos", NOME_LOGO))
    candidatos.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "recursos", NOME_LOGO))
    candidatos.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "recursos", NOME_LOGO))
    achado = next((c for c in candidatos if c and os.path.isfile(c)), None)
    if achado or not procurar:
        return achado
    origem = _logo_do_microscopiaai()
    if not origem:
        return None
    import shutil
    destino = os.path.join(pasta_dados(), "recursos", NOME_LOGO)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    shutil.copyfile(origem, destino)
    return destino


def _fontes():
    """Arial do Windows (acentos, ², ³, ρ); DejaVu no Linux; Helvetica como último recurso."""
    pares = [
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    windir = os.environ.get("WINDIR")
    if windir:
        pares.insert(0, (os.path.join(windir, "Fonts", "arial.ttf"), os.path.join(windir, "Fonts", "arialbd.ttf")))
    for normal, negrito in pares:
        if os.path.isfile(normal) and os.path.isfile(negrito):
            return normal, negrito
    return None


def _n(v, casas=2, sufixo=""):
    if v is None or v == "":
        return "—"
    texto = "{:,.{c}f}".format(float(v), c=casas).replace(",", "X").replace(".", ",").replace("X", ".")
    return texto + sufixo


def _data(iso: str) -> str:
    if not iso:
        return ""
    d = iso[:10].split("-")
    resto = iso[11:19] if len(iso) > 10 else ""
    return ("%s/%s/%s %s" % (d[2], d[1], d[0], resto)).strip()


def hash_dados(a: Dict[str, Any]) -> str:
    """sha256 dos dados que definem o resultado, para conferir se o relatório corresponde ao registro."""
    chaves = ["id", "data", "faixa", "numero", "nome", "densidade", "massa_g", "distancia_residual_mm",
              "porosidade", "temperatura_c", "tempos", "tempos_ms", "constante", "blaine", "calibracao_id"]
    texto = json.dumps({k: a.get(k) for k in chaves}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def gerar(banco: Banco, analise_id: int, destino: Optional[str] = None) -> str:
    from fpdf import FPDF

    a = banco.analise(analise_id)
    if not a:
        raise ValueError("Análise %s não encontrada." % analise_id)
    cfg = banco.config()
    cal = a.get("calibracao")
    legado = a.get("origem") == "legado"
    tempos: List[Optional[float]] = list(a.get("tempos") or [])
    if legado and len(tempos) > 1:
        tempos = [None] + tempos  # o app antigo não guardava o Time 0
    tempos_ms = list(a.get("tempos_ms") or [])
    validos = [t for t in (tempos[1:] if len(tempos) > 1 else tempos) if t is not None]
    media = sum(validos) / len(validos) if validos else None
    sha = hash_dados(a)
    gerado = datetime.now()

    pdf = FPDF(format="A4", unit="mm")
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_margins(14, 12, 14)
    fontes = _fontes()
    if fontes:
        pdf.add_font("Base", "", fontes[0])
        pdf.add_font("Base", "B", fontes[1])
        familia = "Base"
    else:
        familia = "Helvetica"

    def texto(t: str) -> str:
        return t if fontes else t.replace("ρ", "rho").replace("—", "-").encode("latin-1", "replace").decode("latin-1")

    logo = caminho_logo(cfg)
    rodape = "PelletLab Blaine %s · registro nº %s · dados sha256 %s… · gerado em %s" % (
        __version__, a["id"], sha[:16], gerado.strftime("%d/%m/%Y %H:%M"))

    def cabecalho():
        if logo and cfg.get("usar_logo", "1") != "0":
            pdf.image(logo, x=14, y=9, h=11)
        pdf.set_font(familia, "", 8.6)
        pdf.set_xy(52, 10)
        pdf.cell(144, 4.4, texto(cfg.get("cabecalho_1") or CABECALHO_1), align="C")
        pdf.set_xy(52, 14.6)
        pdf.cell(144, 4.4, texto(cfg.get("cabecalho_2") or CABECALHO_2), align="C")
        pdf.set_draw_color(85, 85, 85)
        pdf.set_line_width(0.2)
        pdf.line(14, 22, 196, 22)
        pdf.set_y(25)

    def faixa(titulo: str):
        pdf.ln(2)
        pdf.set_fill_color(*CINZA_FAIXA)
        pdf.set_text_color(0, 0, 0)
        pdf.set_font(familia, "B", 8.6)
        pdf.cell(0, 5, texto(titulo), align="C", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

    def tabela_kv(pares: List[tuple], colunas: int = 2):
        """Pares (rótulo, valor) em `colunas` blocos lado a lado, com verde alternado nas linhas."""
        pares = [p for p in pares if p[1] not in (None, "")]
        largura = 182.0 / colunas
        linhas = (len(pares) + colunas - 1) // colunas
        pdf.set_draw_color(160, 160, 160)
        for i in range(linhas):
            verde = i % 2 == 0
            for c in range(colunas):
                k = c * linhas + i
                rot, val = pares[k] if k < len(pares) else ("", "")
                pdf.set_fill_color(*(VERDE_CELULA if verde else (255, 255, 255)))
                pdf.set_font(familia, "", 8.2)
                pdf.cell(largura * 0.45, 5.2, texto(rot), border=1, fill=True)
                pdf.set_font(familia, "B", 8.2)
                pdf.cell(largura * 0.55, 5.2, texto(str(val)), border=1, fill=True, align="R")
            pdf.ln(5.2)

    def tabela(cab: List[str], corpo: List[List[str]], larguras: List[float]):
        pdf.set_draw_color(160, 160, 160)
        pdf.set_font(familia, "B", 8.2)
        pdf.set_fill_color(225, 225, 225)
        for t, w in zip(cab, larguras):
            pdf.cell(w, 5.2, texto(t), border=1, fill=True, align="C")
        pdf.ln(5.2)
        pdf.set_font(familia, "", 8.2)
        for i, linha in enumerate(corpo):
            pdf.set_fill_color(*(VERDE_CELULA if i % 2 == 0 else (255, 255, 255)))
            for t, w in zip(linha, larguras):
                pdf.cell(w, 5.2, texto(t), border=1, fill=True, align="C")
            pdf.ln(5.2)

    pdf.set_creator("PelletLab Blaine %s" % __version__)
    pdf.set_title("Relatório Blaine - %s" % (a.get("nome") or "amostra"))
    pdf.add_page()
    cabecalho()

    faixa("RELATÓRIO DE SUPERFÍCIE ESPECÍFICA - MÉTODO BLAINE (PERMEABILIDADE AO AR)")
    tabela_kv([
        ("Amostra / lote", a.get("nome") or "—"), ("Material", a.get("tipo") or "—"),
        ("Observação", a.get("observacao")), ("Data da análise", _data(a.get("data"))),
        ("Registrado em", _data(a.get("criado_em"))), ("Operador", a.get("operador")),
        ("Equipamento", a.get("equipamento")), ("Nº de série", a.get("serie_torre")),
        ("Faixa (cilindro)", a.get("faixa")), ("Registro nº", "%s (faixa %s, nº %s)" % (a["id"], a["faixa"], a["numero"])),
    ])

    faixa("RESULTADO")
    recusado = a.get("blaine") is None
    pdf.set_font(familia, "B", 22)
    pdf.cell(0, 12, texto("Medição recusada" if recusado else "%s cm²/g" % _n(a["blaine"], 0)), align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(familia, "", 8.2)
    sub = "Superfície específica Blaine, arredondada para a dezena (valor calculado %s cm²/g)" % _n(a.get("blaine_bruto"), 1)
    pdf.cell(0, 4.5, texto(sub), align="C", new_x="LMARGIN", new_y="NEXT")

    faixa("DADOS DA AMOSTRA")
    tabela_kv([
        ("Densidade", _n(a.get("densidade"), 3, " g/cm³")), ("Massa", _n(a.get("massa_g"), 3, " g")),
        ("Distância residual", _n(a.get("distancia_residual_mm") or 0, 2, " mm")),
        ("Porosidade do leito (e)", _n(a.get("porosidade"), 4)),
        ("Temperatura", _n(a.get("temperatura_c"), 1, " °C")), ("Fonte da temperatura", a.get("fonte_temperatura")),
        ("Tempo médio (sem Time 0)", _n(media, 2, " s")), ("Constante do aparelho K", _n(a.get("constante"), 5)),
    ])

    faixa("TEMPOS DE PASSAGEM")
    corpo = []
    for i, t in enumerate(tempos):
        situacao = "descartado (Time 0)" if len(tempos) > 1 and i == 0 else "usado na média"
        corpo.append(["Time %d" % i, "não registrado" if t is None else _n(t, 2, " s"),
                      str(tempos_ms[i]) if i < len(tempos_ms) else "—", situacao])
    tabela(["Medição", "Tempo", "Leitura da torre (ms)", "Situação"], corpo, [30, 45, 55, 52])

    faixa("CALIBRAÇÃO UTILIZADA")
    if cal:
        tabela_kv([
            ("Data da calibração", _data(cal.get("data"))), ("Origem", cal.get("origem")),
            ("Constante K", _n(cal.get("constante"), 5)), ("Cilindro nº", cal.get("cilindro")),
            ("Volume do leito", _n(cal.get("volume_cm3"), 3, " cm³")), ("Diâmetro", _n(cal.get("diametro_mm"), 2, " mm")),
            ("Superfície do padrão", _n(cal.get("superficie_padrao"), 0, " cm²/g")),
            ("Densidade do padrão", _n(cal.get("densidade_padrao"), 3, " g/cm³")),
            ("Porosidade do padrão", _n(cal.get("porosidade_padrao"), 3)), ("Lote do padrão", cal.get("lote_padrao")),
            ("Temperatura da calibração", _n(cal.get("temperatura_c"), 1, " °C")),
        ])
    else:
        tabela_kv([("Constante K", _n(a.get("constante"), 5)), ("Calibração", "registro não encontrado")])

    avisos = [x for x in (a.get("avisos") or "").split(" | ") if x]
    if avisos:
        faixa("AVISOS")
        pdf.set_font(familia, "", 8.2)
        for x in avisos:
            pdf.multi_cell(0, 4.4, texto("• " + x), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)
    pdf.set_font(familia, "", 7.2)
    pdf.set_text_color(80, 80, 80)
    pdf.multi_cell(0, 3.6, texto(
        "Método: cálculo idêntico ao PC-Blaine Star (ZEB). S = K·√(e³)·√t / (ρ·(1−e)·√(0,1·η)), com viscosidade do ar "
        "pela tabela ASTM C204, Time 0 descartado com 2 ou mais medições, tempos truncados em 0,01 s e correção de "
        "altura do leito pela distância residual. Resultado arredondado para a dezena de cm²/g."
        + (" Análise importada do WinBlaine (%s)." % a.get("arquivo_origem") if legado else "")),
        new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    if pdf.get_y() < 245:
        pdf.set_y(252)
    else:
        pdf.ln(8)
    pdf.set_font(familia, "", 8.2)
    y = pdf.get_y()
    pdf.line(24, y, 94, y)
    pdf.line(116, y, 186, y)
    pdf.set_xy(24, y + 1)
    pdf.cell(70, 4, texto("Operador: %s" % (a.get("operador") or "")), align="C")
    pdf.set_xy(116, y + 1)
    pdf.cell(70, 4, texto("Revisão / aprovação"), align="C")

    total = pdf.pages_count
    pdf.set_auto_page_break(False)
    for p in range(1, total + 1):
        pdf.page = p
        pdf.set_y(-11)
        pdf.set_font(familia, "", 6)
        pdf.set_text_color(102, 102, 102)
        pdf.cell(0, 4, texto("%s · página %d/%d" % (rodape, p, total)), align="C")

    if not destino:
        pasta = os.path.join(pasta_dados(), "relatorios")
        os.makedirs(pasta, exist_ok=True)
        nome = "".join(c if c.isalnum() or c in "-_" else "_" for c in (a.get("nome") or "amostra"))[:40]
        destino = os.path.join(pasta, "Blaine_%s_reg%s_%s.pdf" % (nome, a["id"], gerado.strftime("%Y%m%d_%H%M%S")))
    pdf.output(destino)
    return destino
