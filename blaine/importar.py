"""Importa o histórico do app antigo (.mb1/.mb2/.mb3), recalcula e marca registros suspeitos.

Uso:
    python -m blaine.importar <pasta_com_arquivos_mb> <saida.csv>
"""

import csv
import glob
import os
import sys
from typing import Iterable, List, Tuple

from . import calculo, legado

COLUNAS = [
    "arquivo", "numero", "data", "nome", "observacao", "tipo", "densidade", "massa_g",
    "distancia_residual_mm", "porosidade", "temperatura_c", "time1_s", "time2_s",
    "blaine_app", "blaine_recalculado", "diferenca", "constante", "data_calibracao",
    "suspeito", "motivo",
]


def arquivos(pasta: str) -> List[str]:
    padrao = os.path.join(pasta, "**", "*.mb*")
    return sorted(f for f in glob.glob(padrao, recursive=True) if os.path.isfile(f))


def analisar(caminho: str, base: str) -> Iterable[dict]:
    arq = legado.ler_arquivo(caminho)
    c = arq.calibracao
    for r in arq.registros:
        tempos = [0.0, r.tempo1_s, r.tempo2_s] if r.tempo2_s else [r.tempo1_s]
        motivos = calculo.problemas_nos_tempos(tempos) if r.tempo1_s else ["sem tempo medido"]
        recalculado = None
        if r.tempo1_s and 0 < r.porosidade < 1:
            fator = calculo.fator_distancia_residual(c.volume_cm3, c.diametro_mm, r.distancia_residual_mm)
            s = calculo.superficie_especifica(c.constante, r.porosidade, r.densidade, tempos, r.temperatura_c, fator)
            recalculado = calculo.arredondar_blaine(s)
            if not motivos and abs(recalculado - r.blaine) > 10:
                motivos.append("resultado gravado difere do recálculo")
        yield {
            "arquivo": os.path.relpath(caminho, base), "numero": r.numero, "data": r.data,
            "nome": r.nome, "observacao": r.observacao, "tipo": r.tipo, "densidade": r.densidade,
            "massa_g": r.massa_g, "distancia_residual_mm": r.distancia_residual_mm,
            "porosidade": r.porosidade, "temperatura_c": r.temperatura_c, "time1_s": r.tempo1_s,
            "time2_s": r.tempo2_s, "blaine_app": r.blaine, "blaine_recalculado": recalculado,
            "diferenca": None if recalculado is None else recalculado - r.blaine,
            "constante": c.constante, "data_calibracao": c.data,
            "suspeito": "SIM" if motivos else "", "motivo": " | ".join(motivos),
        }


def importar(pasta: str) -> Tuple[List[dict], List[Tuple[str, str]]]:
    linhas, erros = [], []
    for f in arquivos(pasta):
        try:
            linhas.extend(analisar(f, pasta))
        except Exception as exc:  # arquivo corrompido não deve parar a importação
            erros.append((f, repr(exc)))
    return linhas, erros


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__)
        return 1
    linhas, erros = importar(argv[0])
    with open(argv[1], "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS, delimiter=";")
        w.writeheader()
        for l in linhas:
            w.writerow({k: (str(v).replace(".", ",") if isinstance(v, float) else v) for k, v in l.items()})
    suspeitos = sum(1 for l in linhas if l["suspeito"])
    print(f"{len(linhas)} registros, {suspeitos} suspeitos, {len(erros)} arquivos com erro")
    for f, e in erros:
        print(f"  ERRO {f}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
