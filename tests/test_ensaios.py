import csv
import os

from blaine.banco import Banco
from blaine.ensaios import pasta_do_ensaio, salvar_ensaio


def _analise(banco):
    return banco.salvar_analise({
        "equipamento_id": 1, "faixa": 3, "data": "2026-12-01", "nome": "PF moído/1", "tipo": "Pellet feed",
        "densidade": 5.18, "massa_g": 20.6, "porosidade": 0.5, "temperatura_c": 22.0, "tempos": [74.63, 75.06, 75.09],
        "tempos_ms": [74631, 75065, 75092], "blaine": 1780, "blaine_bruto": 1781.2, "constante": 2.0474,
        "operador": "teste", "origem": "torre"})


def test_ensaio_grava_pdf_e_csv_na_pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv("BLAINE_ENSAIOS", str(tmp_path / "ensaios"))
    b = Banco(str(tmp_path / "b.db"))
    b.semear_primeira_vez() if hasattr(b, "semear_primeira_vez") else None
    id_ = _analise(b)
    r = salvar_ensaio(b, id_)
    assert r["pasta"].startswith(str(tmp_path / "ensaios"))
    assert os.path.isfile(r["pdf"]) and os.path.getsize(r["pdf"]) > 1000
    linhas = list(csv.reader(open(r["csv"], encoding="utf-8-sig"), delimiter=";"))
    assert "1780" in linhas[1] and any(l and l[0] == "Time 0" for l in linhas)
    assert pasta_do_ensaio(b, id_) == r["pasta"]
    assert salvar_ensaio(b, id_)["pasta"] == r["pasta"]  # regravar usa a mesma pasta


def test_arquivos_tem_o_nome_da_pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path / "dados"))
    b = Banco(str(tmp_path / "b.db"))
    id_ = _analise(b)
    r = salvar_ensaio(b, id_)
    base = os.path.basename(r["pasta"])
    assert os.path.basename(r["pdf"]) == base + ".pdf" and os.path.basename(r["csv"]) == base + ".csv"
    assert base.endswith("_reg%d_PF_moído_1" % id_) and not any(c in base for c in '<>:"/\\|?*')
