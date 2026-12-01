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


# --- configuração do WinBlaine no registro (HKCU\Software\ZEB\WinBlaine) -------------------
# Calibration\1..3: DeviceConstant, Date (TDateTime do Delphi), CylinderNumber (dword),
# CylinderVolume, CylinderDiameter, Density, SpecificSurface, Porosity, Temperature (double).
# Cements\N: Name (texto) e Density (double).
CHAVE_WINBLAINE = r"Software\ZEB\WinBlaine"
_CAMPOS_CAL = {
    "DeviceConstant": "constante", "CylinderVolume": "volume_cm3", "CylinderDiameter": "diametro_mm",
    "Density": "densidade_padrao", "SpecificSurface": "superficie_padrao", "Porosity": "porosidade_padrao",
    "Temperature": "temperatura_c",
}


def _data_delphi(dias: float) -> str:
    from datetime import date, timedelta
    return (date(1899, 12, 30) + timedelta(days=int(dias))).isoformat()


def _montar_config(chaves: dict) -> dict:
    """`chaves`: {'Calibration\\\\1': {nome: valor}, 'Cements\\\\0': {...}} com valores já decodificados."""
    calibracoes, materiais = {}, []
    for chave, valores in chaves.items():
        partes = chave.split("\\")
        if len(partes) == 2 and partes[0] == "Calibration" and partes[1].isdigit():
            if "DeviceConstant" not in valores:
                continue
            c = {destino: float(valores[origem]) for origem, destino in _CAMPOS_CAL.items() if origem in valores}
            c["cilindro"] = str(int(valores.get("CylinderNumber", 0))) if valores.get("CylinderNumber") else ""
            c["data"] = _data_delphi(valores["Date"]) if valores.get("Date") else "1900-01-01"
            calibracoes[int(partes[1])] = c
        elif len(partes) == 2 and partes[0] == "Cements" and partes[1].isdigit():
            nome = str(valores.get("Name") or "").strip()
            if nome and valores.get("Density"):
                materiais.append((nome, float(valores["Density"])))
    return {"calibracoes": calibracoes, "materiais": materiais}


def ler_registro_reg(caminho: str) -> dict:
    """Lê um arquivo .reg exportado do WinBlaine (regedit, UTF-16 ou ANSI)."""
    import struct

    with open(caminho, "rb") as f:
        bruto = f.read()
    texto = bruto.decode("utf-16") if bruto[:2] in (b"\xff\xfe", b"\xfe\xff") else bruto.decode("latin-1")
    texto = texto.replace("\\\r\n  ", "").replace("\\\n  ", "")
    chaves, atual = {}, None
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith("[") and linha.endswith("]"):
            caminho_chave = linha[1:-1]
            marca = "\\ZEB\\WinBlaine\\"
            atual = caminho_chave.split(marca, 1)[1] if marca in caminho_chave else None
            if atual is not None:
                chaves.setdefault(atual, {})
        elif atual is not None and linha.startswith('"') and "=" in linha:
            nome, valor = linha.split("=", 1)
            nome = nome.strip('"')
            if valor.startswith("hex:"):
                dados = bytes(int(x, 16) for x in valor[4:].split(",") if x)
                chaves[atual][nome] = struct.unpack("<d", dados)[0] if len(dados) == 8 else None
            elif valor.startswith("dword:"):
                chaves[atual][nome] = int(valor[6:], 16)
            elif valor.startswith('"'):
                chaves[atual][nome] = valor[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return _montar_config(chaves)


def ler_registro_windows() -> dict:
    """Lê a configuração do WinBlaine instalado neste PC. Vazio se não houver (ou fora do Windows)."""
    try:
        import struct
        import winreg
    except ImportError:
        return {"calibracoes": {}, "materiais": []}
    chaves = {}

    def ler(sub: str):
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_WINBLAINE + "\\" + sub)
        except OSError:
            return
        valores, i = {}, 0
        while True:
            try:
                nome, valor, tipo = winreg.EnumValue(k, i)
            except OSError:
                break
            if tipo == winreg.REG_BINARY and len(valor) == 8:
                valor = struct.unpack("<d", valor)[0]
            valores[nome] = valor
            i += 1
        sub_i = 0
        filhos = []
        while True:
            try:
                filhos.append(winreg.EnumKey(k, sub_i))
            except OSError:
                break
            sub_i += 1
        winreg.CloseKey(k)
        chaves[sub] = valores
        for f in filhos:
            ler(sub + "\\" + f)

    ler("Calibration")
    ler("Cements")
    return _montar_config(chaves)
