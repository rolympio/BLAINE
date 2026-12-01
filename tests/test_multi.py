import os

from blaine import relatorio_multi
from blaine.banco import Banco
from blaine.servidor import rotear


def _a(b, nome, blaine, tempos, tipo="PF"):
    return b.salvar_analise({"equipamento_id": 1, "faixa": 3, "data": "2026-12-01", "nome": nome, "tipo": tipo,
                             "densidade": 5.18, "massa_g": 20.6, "porosidade": 0.5, "temperatura_c": 22.0,
                             "tempos": tempos, "tempos_ms": [int(t * 1000) for t in tempos], "blaine": blaine,
                             "blaine_bruto": blaine, "constante": 2.0474, "origem": "medida",
                             "serie_id": (b.serie_ativa() or {}).get("id")})


def test_serie_recebe_amostras_e_encerra(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    b = Banco(str(tmp_path / "b.db"))
    _a(b, "fora", 1500, [70.0, 71.0, 71.2])
    s = b.iniciar_serie("Campanha 1")
    _a(b, "PF-01", 1780, [74.6, 75.0, 75.1])
    _a(b, "PF-02", 1820, [76.0, 76.4, 76.6], tipo="PF moído")
    assert [a["nome"] for a in b.serie(s["id"])["analises"]] == ["PF-01", "PF-02"]
    assert b.encerrar_serie(s["id"])["encerrada_em"]
    assert b.serie_ativa() is None
    assert b.analises(serie_id=s["id"])["total"] == 2


def test_relatorio_combinado_estatistica_pdf_csv(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    b = Banco(str(tmp_path / "b.db"))
    ids = [_a(b, "A", 1780, [74.6, 75.0, 75.2]), _a(b, "B", 1820, [76.0, 76.4, 76.6], tipo="X"),
           _a(b, "C", None, [3.0, 3.1, 3.2])]
    d = relatorio_multi.montar(b, ids=ids[::-1])
    assert [a["nome"] for a in d["analises"]] == ["C", "B", "A"]  # ordem da seleção
    e = d["estatisticas"]
    assert (e["amostras"], e["validas"], e["recusadas"]) == (3, 2, 1)
    assert e["media"] == 1800 and e["amplitude"] == 40 and round(e["dp"], 1) == 28.3
    assert abs(d["analises"][2]["tempo_medio_s"] - 75.1) < 1e-9  # Time 0 descartado
    r = relatorio_multi.salvar(b, d)
    assert os.path.getsize(r["pdf"]) > 3000 and os.path.isfile(r["csv"])


def test_api_selecao_e_serie(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    b = Banco(str(tmp_path / "b.db"))

    class Est:
        banco, servico = b, None
    s = rotear(Est, "POST", "/api/serie/iniciar", {}, {"nome": "Lote 7"})
    _a(b, "L7-1", 1700, [70.0, 70.2, 70.4])
    d = rotear(Est, "POST", "/api/relatorio/multi", {}, {"serie_id": s["id"]})
    assert d["titulo"] == "Lote 7" and len(d["analises"]) == 1
    assert rotear(Est, "GET", "/api/series", {}, {})["series"][0]["n"] == 1


def test_encerrar_serie_gera_pasta_com_pdf_csv_e_referencias(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    from blaine.ensaios import salvar_ensaio
    b = Banco(str(tmp_path / "b.db"))

    class Est:
        banco, servico = b, None
    s = rotear(Est, "POST", "/api/serie/iniciar", {}, {"nome": "Moagem 3"})
    ids = [_a(b, "M3-%d" % i, 1700 + 10 * i, [70.0, 70.2, 70.4]) for i in (1, 2)]
    individuais = [salvar_ensaio(b, i)["pasta"] for i in ids]
    r = rotear(Est, "POST", "/api/serie/encerrar", {}, {"id": s["id"]})["relatorio"]
    assert os.path.isfile(r["pdf"]) and os.path.isfile(r["csv"])
    indice = open(os.path.join(r["pasta"], "Ensaios individuais.txt"), encoding="utf-8-sig").read()
    assert all(p in indice for p in individuais)
    assert len(os.listdir(os.path.join(r["pasta"], "Ensaios individuais"))) == 2
    assert all(os.path.isdir(p) for p in individuais)  # pastas individuais continuam onde estão
    # gerar de novo o relatório da série reaproveita a mesma pasta
    from blaine import relatorio_multi
    assert relatorio_multi.salvar(b, relatorio_multi.montar(b, serie_id=s["id"]))["pasta"] == r["pasta"]


def test_suspeitos_exigem_avaliacao_do_operador(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    b = Banco(str(tmp_path / "b.db"))

    class Est:
        banco, servico = b, None
    s = rotear(Est, "POST", "/api/serie/iniciar", {}, {"nome": "Lote S"})
    ok1 = _a(b, "S-1", 1700, [70.0, 70.2, 70.4])
    _a(b, "S-2", 1710, [70.0, 70.2, 70.4])
    fora = _a(b, "S-3", 2100, [70.0, 70.2, 70.4])
    r = rotear(Est, "POST", "/api/serie/encerrar", {}, {"id": s["id"]})
    assert [x["id"] for x in r["avaliar"]] == [fora] and "mediana" in r["avaliar"][0]["motivos"][0]
    assert b.serie_ativa()  # não encerrou sem avaliação
    # repetir: continua aberta e a amostra sai do relatório
    r = rotear(Est, "POST", "/api/serie/encerrar", {}, {"id": s["id"], "confirmado_por": "Operador",
                                                         "decisoes": [{"id": fora, "decisao": "repetir"}]})
    assert r["repetir"][0]["id"] == fora and b.serie_ativa()
    novo = _a(b, "S-3", 2050, [70.0, 70.2, 70.4])
    r = rotear(Est, "POST", "/api/serie/encerrar", {}, {"id": s["id"]})
    assert [x["id"] for x in r["avaliar"]] == [novo]
    r = rotear(Est, "POST", "/api/serie/encerrar", {}, {"id": s["id"], "confirmado_por": "Operador",
                                                         "decisoes": [{"id": novo, "decisao": "manter"}]})
    assert r["relatorio"] and not b.serie_ativa()
    texto = open(r["relatorio"]["csv"], encoding="utf-8-sig").read()
    assert "mantida" in texto and "retirada para repetir" in texto and "Operador" in texto
    from blaine import relatorio_multi
    d = relatorio_multi.montar(b, serie_id=s["id"])
    assert [a["id"] for a in d["analises"]] == [ok1, ok1 + 1, novo] and d["retiradas"][0]["id"] == fora


def test_relatorio_com_60_amostras_pagina_em_a4(tmp_path, monkeypatch):
    monkeypatch.setenv("BLAINE_DADOS", str(tmp_path))
    b = Banco(str(tmp_path / "b.db"))
    ids = [_a(b, "Amostra %02d" % i, 1700 + i, [70.0 + i * 0.1, 70.2 + i * 0.1, 70.3 + i * 0.1]) for i in range(60)]
    r = relatorio_multi.salvar(b, relatorio_multi.montar(b, ids=ids))
    import re
    paginas = len(re.findall(rb"/Type\s*/Page[^s]", open(r["pdf"], "rb").read()))
    assert 3 <= paginas <= 8  # gráficos e tabela quebram em páginas A4, sem sair da folha
