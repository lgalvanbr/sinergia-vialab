"""Compara líneas de conteo candidatas sobre los tracks ya procesados.

Por línea: cruces, sospechas de doble conteo (mismo tipo, misma franja, <1 s y <30 px sobre la línea)
y cruces frágiles (track con <10 cuadros a algún lado de la línea: típico de oclusión o corte de ID).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analyze import mark_riders, side

RUN = Path(sys.argv[1])
SC = json.loads(Path(sys.argv[2]).read_text())
CAND = json.loads(Path(sys.argv[3]).read_text())

df = pd.concat([pd.read_parquet(p) for p in sorted((RUN / "tracks").glob("*.parquet"))], ignore_index=True)
df["cx"] = (df.x1 + df.x2) / 2
gx, gy = df.cx.values, df.y2.values
above = sum((gy < np.interp(gx, *np.array(s["pts"]).T)).astype(int) for s in SC["separators"])
df["calzada"] = np.array(SC["zones"])[above]
riders = mark_riders(df)
key = ["video", "track_id"]
df = df.set_index(key)
df = df[~df.index.isin(riders.index) & (df.clase != "persona")].reset_index()


def crossings(a, b):
    a, b = np.array(a, float), np.array(b, float)
    d = df[["video", "track_id", "frame", "clase", "calzada", "cx", "y2"]].copy()
    d["s"] = side(d[["cx", "y2"]].values, a, b)
    u = (b - a) / np.linalg.norm(b - a)
    d["pos"] = (d[["cx", "y2"]].values - a) @ u          # posición a lo largo de la línea
    L = np.linalg.norm(b - a)
    d = d.sort_values(key + ["frame"])
    prev = d.groupby(key).s.shift()
    cr = d[(prev.notna()) & (prev != d.s) & d.pos.between(0, L)]
    cr = cr.groupby(key).first()
    nb = d.merge(cr[["frame"]].rename(columns={"frame": "fc"}).reset_index(), on=key)
    bef = nb[nb.frame < nb.fc].groupby(key).size()
    aft = nb[nb.frame >= nb.fc].groupby(key).size()
    cr["fragil"] = (bef.reindex(cr.index).fillna(0) < 10) | (aft.reindex(cr.index).fillna(0) < 10)
    cr = cr.reset_index()
    dup = 0
    for (_, cl, cz), g in cr.groupby(["video", "clase", "calzada"]):
        g = g.sort_values("frame")
        f, p = g.frame.values, g.pos.values
        for i in range(1, len(g)):
            if f[i] - f[i - 1] < 20 and abs(p[i] - p[i - 1]) < 30:
                dup += 1
    return cr, dup


res = {}
for name, segs in CAND.items():
    parts = [crossings(*s) for s in segs]
    allc = pd.concat([p[0] for p in parts])
    union = allc.drop_duplicates(key)
    only = {i: len(set(map(tuple, p[0][key].values)) - set().union(*[set(map(tuple, q[0][key].values)) for j, q in enumerate(parts) if j != i])) for i, p in enumerate(parts)} if len(parts) > 1 else {}
    res[name] = {"cruces": len(union), "dobles_sosp": sum(p[1] for p in parts) if len(parts) == 1 else None,
                 "fragiles_%": round(100 * union.fragil.mean(), 1),
                 "por_franja": union.calzada.value_counts().to_dict(),
                 "por_clase": union.clase.value_counts().to_dict(), "solo_en_una_linea": only}
    print(name, json.dumps(res[name], ensure_ascii=False))
