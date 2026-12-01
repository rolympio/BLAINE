"""Leitura dos arquivos de histórico do app antigo (.mb1, .mb2, .mb3 = Range 1, 2, 3).

Formato (decodificado em 01/12/2026): texto, linhas terminadas em CR. O separador segue a
configuração regional do Windows onde o arquivo foi gravado:
- pt-BR: separador ';', vírgula decimal, data dd/mm/aaaa;
- en-US (PC legado do laboratório): separador ',', ponto decimal, data mm/dd/aaaa.
Linha 1 (calibração): K; data; nº cilindro; volume cm³; diâmetro mm; densidade padrão; S padrão; porosidade padrão; temp. calibração;
Demais linhas: 1; nº registro; data; nome; observação; tipo; densidade; massa g; ds mm; porosidade; temp °C; Time1; Time2; Blaine; flag;
"""

from dataclasses import dataclass
from typing import List, Optional


def _num(texto: str) -> Optional[float]:
    texto = texto.strip()
    return float(texto.replace(",", ".")) if texto else None


def _data_iso(texto: str, formato_us: bool) -> str:
    partes = texto.strip().split("/")
    if len(partes) != 3:
        return texto
    if formato_us:
        mes, dia, ano = partes
    else:
        dia, mes, ano = partes
    return f"{ano}-{int(mes):02d}-{int(dia):02d}"


@dataclass
class Calibracao:
    constante: float
    data: str               # aaaa-mm-dd
    cilindro: str
    volume_cm3: float
    diametro_mm: float
    densidade_padrao: float
    superficie_padrao: float
    porosidade_padrao: float
    temperatura_c: float


@dataclass
class Registro:
    numero: int
    data: str               # aaaa-mm-dd
    nome: str
    observacao: str
    tipo: str
    densidade: float
    massa_g: float
    distancia_residual_mm: float
    porosidade: float
    temperatura_c: float
    tempo1_s: float
    tempo2_s: float
    blaine: int
    marcador: str


@dataclass
class ArquivoLegado:
    calibracao: Calibracao
    registros: List[Registro]


def ler_arquivo(caminho: str, codificacao: str = "latin-1") -> ArquivoLegado:
    with open(caminho, "rb") as f:
        texto = f.read().decode(codificacao)
    linhas = [l for l in texto.replace("\r\n", "\r").replace("\n", "\r").split("\r") if l.strip()]
    if not linhas:
        raise ValueError(f"{caminho}: arquivo vazio")
    sep = ";" if ";" in linhas[0] else ","
    us = sep == ","
    c = linhas[0].split(sep)
    calibracao = Calibracao(
        constante=_num(c[0]), data=_data_iso(c[1], us), cilindro=c[2].lstrip("0") or "0",
        volume_cm3=_num(c[3]), diametro_mm=_num(c[4]), densidade_padrao=_num(c[5]),
        superficie_padrao=_num(c[6]), porosidade_padrao=_num(c[7]), temperatura_c=_num(c[8]),
    )
    registros = []
    for linha in linhas[1:]:
        r = linha.rstrip(sep).split(sep)
        if len(r) > 15:  # vírgula dentro do nome/observação (arquivo en-US): junta o excesso na observação
            extra = len(r) - 15
            r = r[:4] + [sep.join(r[4:5 + extra])] + r[5 + extra:]
        if len(r) < 15:
            continue
        registros.append(Registro(
            numero=int(r[1]), data=_data_iso(r[2], us), nome=r[3], observacao=r[4], tipo=r[5],
            densidade=_num(r[6]), massa_g=_num(r[7]), distancia_residual_mm=_num(r[8]),
            porosidade=_num(r[9]), temperatura_c=_num(r[10]), tempo1_s=_num(r[11]),
            tempo2_s=_num(r[12]), blaine=int(r[13]), marcador=r[14],
        ))
    return ArquivoLegado(calibracao, registros)
