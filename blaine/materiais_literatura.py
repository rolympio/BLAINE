"""Materiais da literatura: densidades de minerais puros e materiais de referência.

Servem de ponto de partida quando o laboratório não tem a densidade medida. A densidade de um mineral
puro NÃO é a densidade real da amostra (que depende do teor e da ganga): para laudo, use a densidade
medida em picnômetro. Os materiais do laboratório nunca são sobrescritos por esta lista.

Valores: densidade (g/cm³) e faixa citadas nas referências. HoM = Handbook of Mineralogy
(Anthony, Bideaux, Bladh, Nichols; Mineralogical Society of America); Webmineral e Mindat para conferência.
"""

VERSAO = "1"

HOM = "Handbook of Mineralogy (MSA); Webmineral/Mindat"
TIPICO = "literatura técnica de mineração e siderurgia (valor típico)"

# (nome, densidade, faixa, grupo, referência, observação)
MATERIAIS = [
    # minerais de minério de ferro
    ("Hematita (Fe2O3)", 5.26, "5,04–5,30", "Minério de ferro", HOM, "Principal mineral do minério brasileiro."),
    ("Martita (hematita pseudomórfica)", 5.20, "5,00–5,30", "Minério de ferro", HOM,
     "Hematita formada pela oxidação da magnetita; porosa, densidade aparente pode ser menor."),
    ("Hematita especular (especularita)", 5.26, "5,10–5,30", "Minério de ferro", HOM, ""),
    ("Magnetita (Fe3O4)", 5.18, "5,17–5,18", "Minério de ferro", HOM, ""),
    ("Goethita (FeO(OH))", 4.28, "3,30–4,30", "Minério de ferro", HOM, "Valores baixos em goethita terrosa/porosa."),
    ("Limonita (FeO(OH)·nH2O)", 3.60, "2,70–4,30", "Minério de ferro", "Mindat (mistura de oxi-hidróxidos)",
     "Não é mineral único: mistura de goethita, lepidocrocita e água."),
    ("Lepidocrocita (γ-FeO(OH))", 4.09, "4,05–4,13", "Minério de ferro", HOM, ""),
    ("Siderita (FeCO3)", 3.96, "3,70–3,96", "Minério de ferro", HOM, ""),
    ("Ilmenita (FeTiO3)", 4.72, "4,70–4,79", "Minério de ferro", HOM, ""),
    ("Pirita (FeS2)", 5.01, "4,95–5,10", "Minério de ferro", HOM, "Contaminante (enxofre)."),
    ("Wustita (FeO)", 5.88, "5,70–5,90", "Minério de ferro", HOM, "Fase de pelotas e sínter reduzidos."),
    # rochas e produtos típicos (dependem fortemente do teor)
    ("Itabirito friável (típico)", 3.80, "3,00–4,50", "Rochas e produtos", TIPICO,
     "Hematita + quartzo: densidade sobe com o teor de Fe. Prefira a medida."),
    ("Itabirito compacto (típico)", 3.90, "3,30–4,50", "Rochas e produtos", TIPICO, "Depende do teor de Fe."),
    ("Jaspilito / BIF (típico)", 3.70, "3,20–4,30", "Rochas e produtos", TIPICO, "Formação ferrífera bandada."),
    ("Pellet feed hematítico (típico, ~65% Fe)", 5.00, "4,80–5,20", "Rochas e produtos", TIPICO,
     "Aproximação pelo teor de hematita; use a densidade medida do lote."),
    ("Pellet feed magnetítico (típico)", 4.95, "4,70–5,10", "Rochas e produtos", TIPICO, ""),
    ("Sinter feed (típico)", 4.70, "4,20–5,00", "Rochas e produtos", TIPICO, ""),
    # ganga e minerais associados
    ("Quartzo (SiO2)", 2.65, "2,65–2,66", "Ganga e minerais associados", HOM, ""),
    ("Caulinita", 2.63, "2,61–2,68", "Ganga e minerais associados", HOM, ""),
    ("Gibbsita (Al(OH)3)", 2.40, "2,38–2,42", "Ganga e minerais associados", HOM, ""),
    ("Muscovita", 2.82, "2,77–2,88", "Ganga e minerais associados", HOM, ""),
    ("Talco", 2.75, "2,58–2,83", "Ganga e minerais associados", HOM, ""),
    ("Apatita", 3.19, "3,10–3,25", "Ganga e minerais associados", HOM, "Fonte de fósforo."),
    ("Pirolusita (MnO2)", 5.06, "4,40–5,06", "Ganga e minerais associados", HOM, "Minério de manganês."),
    ("Cromita", 4.79, "4,50–4,80", "Ganga e minerais associados", HOM, ""),
    # aditivos e insumos da pelotização
    ("Bentonita (aglomerante)", 2.50, "2,30–2,80", "Aditivos e insumos", TIPICO, "Varia com o tipo (sódica/cálcica) e a umidade."),
    ("Calcário calcítico / calcita (CaCO3)", 2.71, "2,71", "Aditivos e insumos", HOM, ""),
    ("Dolomita (CaMg(CO3)2)", 2.85, "2,84–2,86", "Aditivos e insumos", HOM, ""),
    ("Magnesita (MgCO3)", 3.00, "2,98–3,02", "Aditivos e insumos", HOM, ""),
    ("Cal virgem (CaO)", 3.35, "3,25–3,38", "Aditivos e insumos", HOM, "Reage com a umidade do ar."),
    ("Cal hidratada (Ca(OH)2)", 2.24, "2,23–2,24", "Aditivos e insumos", HOM, ""),
    ("Olivina (forsterita)", 3.27, "3,21–3,33", "Aditivos e insumos", HOM, "Fonte de MgO."),
    ("Serpentinito (típico)", 2.60, "2,50–2,70", "Aditivos e insumos", TIPICO, ""),
    ("Carvão antracito", 1.60, "1,40–1,80", "Aditivos e insumos", TIPICO, "Densidade real; varia com as cinzas."),
    ("Coque metalúrgico (moinha)", 1.95, "1,80–2,10", "Aditivos e insumos", TIPICO, "Densidade real."),
    ("Carvão vegetal", 1.45, "1,30–1,60", "Aditivos e insumos", TIPICO, "Densidade real (não aparente)."),
    # materiais de referência do método Blaine
    ("Cimento Portland (padrão Blaine)", 3.15, "3,10–3,20", "Referência do Blaine",
     "ASTM C204 / NIST SRM 114", "Densidade usual do cimento de referência; confira o certificado do lote."),
    ("Escória granulada de alto-forno", 2.90, "2,85–2,95", "Referência do Blaine", TIPICO, ""),
    ("Cinza volante", 2.30, "1,90–2,80", "Referência do Blaine", TIPICO, ""),
    ("Gipsita (CaSO4·2H2O)", 2.31, "2,30–2,33", "Referência do Blaine", HOM, ""),
]
