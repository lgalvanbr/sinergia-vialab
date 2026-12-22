"""Posibles dobles conteos: pares de actores CONTABLES del mismo video y familia (auto / dos ruedas) cuyos tracks
coexisten >= 5 cuadros con IoU medio >= 0.4 (dos IDs sobre el mismo vehículo). Uso: ens_dups.py <run>..."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

FAM = {"carro": "auto", "bus": "auto", "camion": "auto", "moto": "dos", "bicicleta": "dos"}
for run in map(Path, sys.argv[1:]):
    act = pd.read_parquet(run / "analysis/actores.parquet")
    c = act[act.contable]
    tot, pares = 0, []
    for v, g in c.groupby("video"):
        tr = pd.read_parquet(run / "tracks" / f"{v}.parquet")
        tr = tr[tr.track_id.isin(g.track_id)]
        fam = g.set_index("track_id").clase_yolo.map(FAM)
        tr = tr.assign(fam=tr.track_id.map(fam))
        m = tr.merge(tr, on=["frame", "fam"], suffixes=("", "_b"))
        m = m[m.track_id < m.track_id_b]
        ix = (np.minimum(m.x2, m.x2_b) - np.maximum(m.x1, m.x1_b)).clip(0)
        iy = (np.minimum(m.y2, m.y2_b) - np.maximum(m.y1, m.y1_b)).clip(0)
        i = ix * iy
        m = m.assign(iou=i / ((m.x2 - m.x1) * (m.y2 - m.y1) + (m.x2_b - m.x1_b) * (m.y2_b - m.y1_b) - i))
        s = m.groupby(["track_id", "track_id_b"]).iou.agg(["size", "mean"])
        s = s[(s["size"] >= 5) & (s["mean"] >= 0.4)]
        pares += [(v, a, b) for a, b in s.index]
    print(run, "contables", len(c), "| pares sospechosos de duplicado:", len(pares), f"({100 * len(pares) / len(c):.1f} %)")
    pd.DataFrame(pares, columns=["video", "a", "b"]).to_csv(run / "pares_duplicado.csv", index=False)
