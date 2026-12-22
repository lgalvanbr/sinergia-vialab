"""Acuerdo entre juegos de líneas A (analysis/) y B (analysis_B/) de una corrida, por clase YOLO.
Un actor contado en A 'está en B' si alguno de sus tracks (rep + fragmentos unidos) pertenece a un actor
contado en B. Uso: ens_ab.py <run> [<run> ...]"""
import sys
from pathlib import Path

import pandas as pd


def sets(path):
    d = pd.read_parquet(path)
    d["key"] = d.video + "|" + d.track_id.astype(str)
    d["rk"] = d.rep.fillna(d.key)
    c = d[d.contable]
    mem = d[d.rk.isin(c.rk)].groupby("rk").key.apply(set)
    return c.set_index("rk"), mem


for run in sys.argv[1:]:
    r = Path(run)
    A, ma = sets(r / "analysis/actores.parquet")
    B, mb = sets(r / "analysis_B/actores.parquet")
    inv_b = {k: rk for rk, s in mb.items() for k in s}
    inv_a = {k: rk for rk, s in ma.items() for k in s}
    A["en_B"] = [any(k in inv_b for k in ma[rk]) for rk in A.index]
    B["en_A"] = [any(k in inv_a for k in mb[rk]) for rk in B.index]
    T = pd.DataFrame({"n_A": A.clase_yolo.value_counts(), "n_B": B.clase_yolo.value_counts(),
                      "%A_tambien_en_B": (100 * A.groupby("clase_yolo").en_B.mean()).round(1),
                      "%B_tambien_en_A": (100 * B.groupby("clase_yolo").en_A.mean()).round(1),
                      "solo_B": B[~B.en_A].clase_yolo.value_counts()}).fillna(0)
    T.loc["total"] = [len(A), len(B), round(100 * A.en_B.mean(), 1), round(100 * B.en_A.mean(), 1), int((~B.en_A).sum())]
    T["A+soloB"] = T.n_A + T.solo_B
    print("==", run)
    print(T.to_string())
    T.to_csv(r / "acuerdo_lineas_AB.csv")
