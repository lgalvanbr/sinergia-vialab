"""Autocalibración del término de perspectiva de cada regla (marcas de carril).

La regla 1D s = (a t + b) / (c t + 1) se ajusta a pocas marcas en un tramo corto; fuera de él, un error en c
hace que un vehículo a velocidad constante parezca acelerar o frenar según su sentido. Se elige c de modo que
la aceleración mediana de carros y motos (sin buses: frenan en el paradero) sea ~0, reajustando a y b a las
marcas medidas para no mover la escala donde sí hay referencia. Escribe 'c_fijo' en la escena.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analyze import KEY, Ruler, in_roi

run, scene_path = Path(sys.argv[1]), Path(sys.argv[2])
sc = json.loads(scene_path.read_text())
vp = sc.get("vp_transversal")
act = pd.read_parquet(run / "analysis" / "actores.parquet")
ok = act[act.contable & act.clase_yolo.isin(["carro", "moto"]) & (act.validacion == "validado_3_lineas")]
df = pd.concat([pd.read_parquet(p) for p in sorted((run / "tracks").glob("*.parquet"))], ignore_index=True)
df = df[in_roi(df, sc)]
df["cx"] = (df.x1 + df.x2) / 2


def accels(ruler, sub):
    out = []
    for _, g in sub.groupby(KEY):
        if len(g) < 30:
            continue
        t = g.frame.values / sc["fps"]
        s = ruler(g[["cx", "y2"]].values)
        c2, c1, _ = np.polyfit(t - t[0], s, 2)
        out.append(2 * c2 * (np.sign(c1) or 1))
    return np.array(out)


for cz, cfg in sc["carriageways"].items():
    ids = ok[ok.calzada == cz].set_index(KEY).index
    if len(ids) < 50:
        print(cz, "pocos vehículos para calibrar, se deja igual")
        continue
    ids = ids[np.random.default_rng(0).permutation(len(ids))[:500]]
    sub = df.set_index(KEY)
    sub = sub[sub.index.isin(ids)].reset_index()
    sub = sub[sub.cx.between(*cfg["speed_zone_x"])].sort_values(KEY + ["frame"])
    base = Ruler(cfg["dash_starts"], cfg["dash_period_m"], vp)
    P = np.array(cfg["dash_starts"], float)
    tdash = base.param(P)
    sdash = np.arange(len(P)) * cfg["dash_period_m"]

    def ruler_c(c):
        r = Ruler(cfg["dash_starts"], cfg["dash_period_m"], vp)
        A = np.c_[tdash, np.ones_like(tdash)]
        r.a, r.b = np.linalg.lstsq(A, sdash * (c * tdash + 1), rcond=None)[0]
        r.c = c
        return r

    c0 = base.c
    grid = c0 + np.linspace(-1, 1, 81) * max(abs(c0), 1e-3) * 1.5
    best = None
    for c in grid:
        try:
            med = float(np.median(accels(ruler_c(c), sub)))
        except (np.linalg.LinAlgError, ValueError):
            continue
        if best is None or abs(med) < abs(best[1]):
            best = (c, med)
    med0 = float(np.median(accels(base, sub)))
    cfg["c_fijo"] = float(best[0])
    cfg["_c_fijo"] = f"autocalibrado: a mediana carros/motos {med0:+.2f} -> {best[1]:+.2f} m/s² (c {c0:.3e} -> {best[0]:.3e})"
    print(cz, cfg["_c_fijo"])

scene_path.write_text(json.dumps(sc, indent=1, ensure_ascii=False))
