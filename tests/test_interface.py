import json
import os
import threading
import time
import urllib.error
import urllib.request

import pytest

from blaine import servico as sv
from blaine.banco import Banco
from blaine.servico import Servico
from blaine.servidor import criar_servidor

DADOS = os.path.join(os.path.dirname(__file__), "dados")
CAL = dict(faixa=1, data="2026-12-01", cilindro="1", volume_cm3=7.95, diametro_mm=12.7, densidade_padrao=3.15,
           superficie_padrao=3500, porosidade_padrao=0.5, temperatura_c=22, constante=2.0474, origem="medida")


@pytest.fixture
def banco(tmp_path):
    b = Banco(str(tmp_path / "t.db"))
    yield b
    b.fechar()


@pytest.fixture
def app(banco, tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    srv, token = criar_servidor(0, banco, Servico(banco, atraso_simulador=0))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]

    def chamar(metodo, rota, corpo=None, token_=token):
        req = urllib.request.Request(base + rota, method=metodo, headers={"X-Token": token_},
                                     data=json.dumps(corpo).encode() if corpo is not None else None)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    yield chamar
    srv.shutdown()
    srv.server_close()


def esperar(chamar, id_):
    for _ in range(200):
        _, t = chamar("GET", "/api/trabalho?id=" + id_)
        if t["estado"] != "rodando":
            return t
        time.sleep(0.02)
    raise AssertionError("trabalho não terminou")


def test_api_exige_token(app):
    codigo, dados = app("GET", "/api/estado", token_="errado")
    assert codigo == 403


def test_pagina_tem_nome_do_app(app):
    codigo, estado = app("GET", "/api/estado")
    assert codigo == 200 and estado["app"] == "PelletLab Blaine"


def test_medicao_simulada_grava_com_rastreabilidade(app, banco):
    banco.salvar_calibracao(CAL)
    banco.salvar_config({"operador": "Operador"})
    codigo, t = app("POST", "/api/medir", {"faixa": 1, "nome": "PF-01", "tipo": "Pellet feed", "densidade": "3,15",
                                           "massa_g": "12,52", "temperatura_c": "22", "medicoes": 3})
    assert codigo == 200, t
    t = esperar(app, t["id"])
    assert t["estado"] == "concluido", t
    r = t["resultado"]
    assert r["tempos"] == [74.63, 75.06, 75.09]
    assert r["blaine"] is not None and r["avisos"] == []
    _, a = app("GET", "/api/analise?id=%d" % r["id"])
    assert a["operador"] == "Operador" and a["porta"] == "SIMULADOR" and a["tempos_ms"] == [74631, 75065, 75092]
    assert a["calibracao"]["constante"] == 2.0474 and a["versao_app"]


def test_medicao_sem_calibracao_e_recusada(app):
    codigo, dados = app("POST", "/api/medir", {"faixa": 2, "densidade": "5,18", "massa_g": "20,6", "temperatura_c": 22})
    assert codigo == 400 and "calibração" in dados["erro"]


def test_tempos_curtos_nao_publicam_resultado(banco):
    banco.salvar_calibracao(CAL)
    p = sv.preparar_analise(banco, {"faixa": 1, "nome": "curto", "densidade": 3.15, "massa_g": 12.52, "temperatura_c": 22})
    r = sv.calcular_analise(p, [74.93, 0.15])
    assert r["blaine"] is None and r["avisos"]


def test_calibracao_reproduz_a_constante(app):
    _, t = app("POST", "/api/calibrar", {"faixa": 1, "volume_cm3": 7.95, "diametro_mm": 12.7, "superficie_padrao": 3500,
                                         "densidade_padrao": 3.15, "porosidade_padrao": 0.5, "temperatura_c": 22,
                                         "lote_padrao": "L-1", "medicoes": 3})
    t = esperar(app, t["id"])
    assert t["estado"] == "concluido", t
    codigo, salvo = app("POST", "/api/calibracao/salvar", t["resultado"])
    assert codigo == 200
    _, est = app("GET", "/api/estado")
    assert est["calibracoes"]["1"]["lote_padrao"] == "L-1"
    assert est["calibracoes"]["1"]["massa_padrao_g"] == pytest.approx(12.521, abs=0.001)


def test_detectar_porta_acha_a_torre(banco, monkeypatch):
    monkeypatch.setattr(sv, "listar_portas", lambda: [{"nome": "COM7"}, {"nome": "COM9"}])

    def abrir(nome):
        return sv.TorreSimuladaLenta(atraso_s=0, ligada=(nome == "COM9"))

    s = Servico(banco, abrir=abrir, atraso_simulador=0)
    t = s.detectar_porta()
    for _ in range(500):
        if t.estado != "rodando":
            break
        time.sleep(0.02)
    assert t.estado == "concluido", t.mensagem
    assert banco.equipamento()["porta"] == "COM9"


def test_detectar_nao_testa_porta_de_outro_equipamento(banco, monkeypatch):
    monkeypatch.setattr(sv, "listar_portas", lambda: [{"nome": "COM7"}, {"nome": "COM9"}])
    banco.salvar_equipamento({"nome": "Blaine 2", "modelo": "pc-blaine-star", "porta": "COM9"})
    abertas = []

    def abrir(nome):
        abertas.append(nome)
        return sv.TorreSimuladaLenta(atraso_s=0, ligada=False)

    t = Servico(banco, abrir=abrir, atraso_simulador=0).detectar_porta()
    for _ in range(500):
        if t.estado != "rodando":
            break
        time.sleep(0.02)
    assert t.estado == "erro" and abertas == ["COM7"]


def test_analise_registra_equipamento(banco):
    banco.salvar_calibracao(CAL)
    novo = banco.salvar_equipamento({"nome": "Blaine 2", "modelo": "pc-blaine-star"})
    assert banco.calibracao_ativa(1, novo) is None  # calibração é por equipamento
    id_ = banco.salvar_analise(dict(faixa=1, data="2026-12-01", densidade=5.18, massa_g=20.6, porosidade=0.5,
                                    temperatura_c=22, tempos=[6.5], constante=2.0, blaine=530))
    assert banco.analise(id_)["equipamento"] == "Torre PC-Blaine Star"


def test_importar_legado_nao_duplica_e_ordena(banco):
    r1 = banco.importar_legado(DADOS)
    r2 = banco.importar_legado(DADOS)
    assert r1["importadas"] > 0 and r2["importadas"] == 0 and r2["repetidas"] == r1["importadas"]
    por_dens = banco.analises(ordem="densidade", decrescente=False)["analises"]
    assert [a["densidade"] for a in por_dens] == sorted(a["densidade"] for a in por_dens)
    assert banco.materiais()


def test_exportar_xlsx_e_csv(banco, tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    from blaine.exportar import exportar
    banco.importar_legado(DADOS)
    x = exportar(banco, "xlsx")
    c = exportar(banco, "csv")
    from openpyxl import load_workbook
    wb = load_workbook(x)
    assert wb.sheetnames == ["Análises", "Calibrações", "Sobre"]
    assert wb["Análises"].max_row > 1
    with open(c, encoding="utf-8-sig") as f:
        assert f.readline().startswith("Data;")


def test_api_da_janela_nao_expoe_objetos_ao_pywebview():
    # o pywebview percorre os atributos públicos do js_api; a janela exposta ali travou a interface
    from blaine.desktop import ApiJanela

    api = ApiJanela()
    api._janela = object()
    publicos = [n for n in dir(api) if not n.startswith("_")]
    assert all(callable(getattr(api, n)) for n in publicos)


REG = r'''Windows Registry Editor Version 5.00

[HKEY_CURRENT_USER\Software\ZEB\WinBlaine\Calibration\1]
"DeviceConstant"=hex:fe,48,11,19,56,31,00,40
"Date"=hex:00,00,00,00,c0,a7,e5,40
"CylinderNumber"=dword:00000175
"CylinderVolume"=hex:cd,cc,cc,cc,cc,cc,1f,40
"CylinderDiameter"=hex:00,00,00,00,00,00,f0,3f
"Density"=hex:33,33,33,33,33,33,05,40
"SpecificSurface"=hex:00,00,00,00,00,58,ab,40
"Porosity"=hex:00,00,00,00,00,00,e0,3f
"Temperature"=hex:00,00,00,00,00,00,34,40

[HKEY_CURRENT_USER\Software\ZEB\WinBlaine\Calibration\3]
"DeviceConstant"=hex:5b,42,3e,e8,d9,6c,00,40
"Date"=hex:00,00,00,00,a0,9c,e6,40
"CylinderNumber"=dword:00000175
"CylinderVolume"=hex:cd,cc,cc,cc,cc,cc,1f,40
"CylinderDiameter"=hex:00,00,00,00,00,80,32,40
"Density"=hex:33,33,33,33,33,33,05,40
"SpecificSurface"=hex:00,00,00,00,00,58,ab,40
"Porosity"=hex:00,00,00,00,00,00,e0,3f
"Temperature"=hex:00,00,00,00,00,00,36,40

[HKEY_CURRENT_USER\Software\ZEB\WinBlaine\Cements\0]
"Name"="Material A"
"Density"=hex:c3,f5,28,5c,8f,c2,09,40
'''


def test_importa_configuracao_do_winblaine(banco, tmp_path):
    from blaine import legado

    arq = tmp_path / "zeb.reg"
    arq.write_bytes(b"\xff\xfe" + REG.replace("\n", "\r\n").encode("utf-16-le"))
    cfg = legado.ler_registro_reg(str(arq))
    assert cfg["calibracoes"][1]["cilindro"] == "373" and cfg["calibracoes"][1]["data"] == "2021-06-03"
    assert cfg["calibracoes"][3]["constante"] == pytest.approx(2.05315, abs=1e-5)
    r1 = banco.importar_config_winblaine(cfg)
    r2 = banco.importar_config_winblaine(cfg)
    assert (r1["calibracoes"], r1["materiais"]) == (2, 1) and (r2["calibracoes"], r2["materiais"]) == (0, 0)
    c1 = banco.calibracao_ativa(1)
    assert c1["volume_cm3"] == pytest.approx(7.95) and c1["diametro_mm"] == pytest.approx(18.5)  # 1,0 mm corrigido
    assert any("diâmetro" in a for a in r1["avisos"])
    assert banco.materiais()[0]["densidade"] == pytest.approx(3.22)


def test_primeira_abertura_traz_a_tela_do_winblaine(banco):
    from blaine import calculo
    from blaine.banco import CALIBRACAO_INICIAL

    assert banco.semear_primeira_vez() == {"calibracoes": 1}
    assert banco.semear_primeira_vez() is None  # só na primeira vez
    c = banco.calibracao_ativa(3)
    assert (c["cilindro"], c["volume_cm3"], c["diametro_mm"], c["constante"]) == ("373", 7.95, 18.5, 2.0474)
    assert banco.config()["faixa"] == "3"
    k = calculo.constante_aparelho(3500, 2.65, 0.50, CALIBRACAO_INICIAL["tempos"], 22.0)
    assert k == pytest.approx(2.04740, rel=2e-4)  # mesma tolerância do teste de paridade (2,04733)


def test_relatorio_pdf_e_logo(app, banco, tmp_path):
    from blaine import relatorio_pdf

    banco.semear_primeira_vez()
    p = sv.preparar_analise(banco, {"faixa": 3, "nome": "PF", "densidade": 5.18, "massa_g": 20.6, "temperatura_c": 22})
    id_ = banco.salvar_analise(sv.calcular_analise(p, [6.50, 6.53, 6.55]))
    caminho = relatorio_pdf.gerar(banco, id_, str(tmp_path / "r.pdf"))
    with open(caminho, "rb") as f:
        assert f.read(5) == b"%PDF-"
    from PIL import Image
    Image.new("RGB", (120, 40), "blue").save(tmp_path / "logo.png")
    codigo, r = app("POST", "/api/logo", {"arquivo": str(tmp_path / "logo.png")})
    assert codigo == 200 and r["logo"].endswith("logo_vale.png")
    codigo, r = app("POST", "/api/relatorio/pdf", {"id": id_})
    assert codigo == 200 and os.path.isfile(r["arquivo"])


def test_copia_de_seguranca_e_restauracao(banco, tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    banco.importar_legado(DADOS)
    n = banco.analises()["total"]
    copia = banco.copia_de_seguranca(str(tmp_path / "copia.db"))
    outro = Banco(str(tmp_path / "novo.db"))
    assert outro.analises()["total"] == 0
    r = outro.restaurar(copia)
    assert r["analises"] == n and outro.analises()["total"] == n
    with pytest.raises(ValueError):
        (tmp_path / "x.db").write_bytes(b"")
        outro.restaurar(str(tmp_path / "x.db"))
    outro.fechar()


def test_migracao_traz_materiais_e_historico_sem_calibracao_do_reg(banco, tmp_path):
    import shutil

    pasta = tmp_path / "legado"
    pasta.mkdir()
    (pasta / "zeb.reg").write_bytes(b"\xff\xfe" + REG.replace("\n", "\r\n").encode("utf-16-le"))
    shutil.copy(os.path.join(DADOS, "teste01.mb3"), pasta / "teste01.mb3")
    banco.semear_primeira_vez()
    r = banco.migrar_legado([str(tmp_path / "nao_existe"), str(pasta)])
    assert r["materiais"] == 1 and r["historico"]["importadas"] > 0
    assert banco.calibracao_ativa(3)["constante"] == 2.0474  # o .reg não traz calibração
    assert banco.migrar_legado([str(pasta)]) is None


def test_materiais_da_literatura_sem_sobrescrever_o_laboratorio(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    from blaine.banco import Banco
    from blaine import materiais_literatura as lit
    b = Banco(str(tmp_path / "b.db"))
    b.salvar_material("Hematita (Fe2O3)", 5.10)  # o laboratório mediu e cadastrou com o mesmo nome
    b2 = Banco(str(tmp_path / "b.db"))  # reabrir não duplica nem sobrescreve
    mats = {m["nome"]: m for m in b2.materiais()}
    assert mats["Hematita (Fe2O3)"]["densidade"] == 5.10 and mats["Hematita (Fe2O3)"]["origem"] == "laboratório"
    assert mats["Magnetita (Fe3O4)"]["origem"] == "literatura" and mats["Magnetita (Fe3O4)"]["referencia"]
    assert sum(1 for m in mats.values() if m["origem"] == "literatura") == len(lit.MATERIAIS) - 1
    assert all(0.5 < d < 25 for _, d, *_ in lit.MATERIAIS)
