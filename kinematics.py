"""Cinemática por vehículo para análisis de emisiones: velocidad, aceleración, VSP y modo de operación (MOVES).

Para cada actor contado: s(t) en metros a lo largo de su franja (regla de marcas de carril + punto de fuga),
suavizado y remuestreado a 1 Hz. De ahí v, a, VSP y opMode.

VSP (kW/t), fórmula para vehículos livianos (Jiménez-Palacios 1999), pendiente 0:
    VSP = v (1.1 a + 0.132) + 0.000302 v^3          v en m/s, a en m/s²
Para buses y camiones se usa la potencia de tracción escalada de MOVES (STP) con coeficientes de bus/camión
pesado de MOVES; se reporta en la misma columna (kW/t) con la marca 'vsp_formula'.

Modos de operación MOVES (opMode) por velocidad (mph), VSP y aceleración:
    0 frenado (a <= -2 mph/s) · 1 ralentí (v < 1 mph) · 11-16 v 1-25 mph · 21-30 v 25-50 mph · 33-40 v > 50 mph

Salidas: <run>/analysis/cinematica_1s.parquet (actor x segundo) y cinematica.parquet (resumen por actor).
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analyze import KEY, Ruler, in_roi

MPH = 2.23694
A_MAX = 4.0  # m/s²: cota física para tráfico urbano; por encima es ruido de la caja
# MOVES: A [kW·s/m], B [kW·s²/m²], C [kW·s³/m³], masa m [t], f escala  (transit bus, single-unit/combination truck)
HD = {"bus": (1.0944, 0.0, 0.003587, 16.556, 17.1), "camion": (1.0, 0.0, 0.0030, 12.0, 17.1)}


def vsp(v, a, cls):
    if cls in HD:
        A, B, C, m, f = HD[cls]
        return (A * v + B * v ** 2 + C * v ** 3 + m * v * a) / f, "STP_MOVES"
    return v * (1.1 * a + 0.132) + 0.000302 * v ** 3, "VSP_LDV"


def opmode(v_mph, vsp_kw, a_mphs):
    if a_mphs <= -2:
        return 0
    if v_mph < 1:
        return 1
    if v_mph < 25:
        edges, base = [0, 3, 6, 9, 12], 11
    elif v_mph < 50:
        edges, base = [0, 3, 6, 9, 12, 18, 24, 30], 21
    else:
        edges, base = [6, 12, 18, 24, 30], 33
    if vsp_kw < edges[0]:
        return base
    i = int(np.searchsorted(edges, vsp_kw, side="right"))
    return base + min(i, len(edges) if base != 21 else 9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    a = ap.parse_args()
    sc = json.loads((a.run / "scene.json").read_text())
    vp = sc.get("vp_transversal")
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet").set_index(KEY)
    cnt = act[act.contable]
    df = pd.concat([pd.read_parquet(p) for p in sorted((a.run / "tracks").glob("*.parquet"))], ignore_index=True)
    df = df[in_roi(df, sc)]
    df = df.set_index(KEY)
    df = df[df.index.isin(cnt.index)].reset_index()
    df["cx"] = (df.x1 + df.x2) / 2

    rows, summ = [], []
    for cz, cfg in sc["carriageways"].items():
        ruler = Ruler(cfg["dash_starts"], cfg["dash_period_m"], vp, cfg.get("c_fijo"))
        ids = cnt[cnt.calzada == cz].index
        sub = df.set_index(KEY)
        sub = sub[sub.index.isin(ids)].reset_index()
        sub = sub[sub.cx.between(*cfg["speed_zone_x"])]
        sub["s"] = ruler(sub[["cx", "y2"]].values)
        for k, g in sub.groupby(KEY):
            if len(g) < 20:  # < 1 s dentro de la zona calibrada
                continue
            g = g.sort_values("frame")
            t = g.frame.values / sc["fps"]
            s = g.s.values
            # movimiento uniformemente acelerado en la ventana (~2-5 s): s = s0 + v0 t + a t²/2, con rechazo de atípicos
            tt = t - t[0]
            m = np.ones(len(tt), bool)
            for _ in range(2):
                c2, c1, c0 = np.polyfit(tt[m], s[m], 2)
                res = s - (c2 * tt ** 2 + c1 * tt + c0)
                sd = np.std(res[m]) or 1e-6
                m = np.abs(res) < 2.5 * sd
            sign = np.sign(c1 + c2 * tt.mean()) or 1.0  # sentido del avance en la regla
            aa_const = float(np.clip(2 * c2 * sign, -A_MAX, A_MAX))
            secs = np.arange(np.ceil(t[0]), np.floor(t[-1]) + 1)
            if len(secs) < 2:
                continue
            vs = np.clip(sign * (c1 + 2 * c2 * (secs - t[0])), 0, None)
            acc = np.full(len(vs), aa_const)
            cls = cnt.at[k, "clase_yolo"]
            t0 = g.t.iloc[0] - pd.Timedelta(seconds=t[0])
            for tc, v, aa in zip(secs, vs, acc):
                p, form = vsp(v, aa, cls)
                rows.append((k[0], k[1], t0 + pd.Timedelta(seconds=float(tc)), cz, cls, v * 3.6, aa, p,
                             opmode(v * MPH, p, aa * MPH), form))
            summ.append((k[0], k[1], len(secs), float(np.mean(vs) * 3.6), float(np.max(np.abs(acc))),
                         float(np.mean(np.clip(acc, 0, None))), float(np.mean([vsp(v, aa, cls)[0] for v, aa in zip(vs, acc)])),
                         float(np.mean(vs * 3.6 < 2))))
    c1 = pd.DataFrame(rows, columns=["video", "track_id", "t", "calzada", "clase_yolo", "v_kmh", "a_ms2", "vsp_kwt",
                                     "opmode", "vsp_formula"])
    c1.to_parquet(a.run / "analysis" / "cinematica_1s.parquet", index=False)
    sm = pd.DataFrame(summ, columns=["video", "track_id", "seg_en_zona", "v_media_kmh", "a_abs_max", "a_pos_media",
                                     "vsp_medio", "frac_ralenti"])
    sm.to_parquet(a.run / "analysis" / "cinematica.parquet", index=False)
    print(f"{len(sm)} vehículos con cinemática, {len(c1)} vehículo-segundos")
    print(c1.groupby("clase_yolo")[["v_kmh", "a_ms2", "vsp_kwt"]].describe().round(2).T.to_string())
    print("opMode (%):", (c1.opmode.value_counts(normalize=True) * 100).round(1).sort_index().to_dict())


if __name__ == "__main__":
    main()
