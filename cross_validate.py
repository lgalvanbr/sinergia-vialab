"""Validación cruzada entre dos juegos de líneas de conteo independientes (A y B).

Empareja los actores contados por cada juego:
  1. mismo seguimiento: algún fragmento (track) del actor A es fragmento del actor B;
  2. si no, por tiempo: misma franja, sentido y grupo, con el desfase típico A-B (de los pares del paso 1)
     y tolerancia de 1.5 s, uno a uno.
Resultado: ambos / solo A (B lo perdió) / solo B (A lo perdió) y el conteo combinado sin duplicados.
Salidas en <run>/cruce_AB/: pares.csv, resumen.csv, serie_1min.csv, hojas de contacto de los no emparejados.
"""
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

run = Path(sys.argv[1])
A = pd.read_parquet(run / "analysis" / "actores.parquet")
B = pd.read_parquet(run / "analysis_B" / "actores.parquet")
out = run / "cruce_AB"
out.mkdir(exist_ok=True)
GR = {"carro": "auto", "bus": "auto", "camion": "auto", "moto": "moto", "bicicleta": "bici", "persona": "persona"}


def actores(df):
    df = df.copy()
    df["key"] = df.video + "|" + df.track_id.astype(str)
    df["rep_key"] = df.rep.fillna(df.key)
    frag = df.groupby("rep_key").key.apply(set)
    c = df[df.contable].copy()
    c["frags"] = c.key.map(lambda k: frag.get(k, {k}))
    c["grupo"] = c.clase_yolo.map(GR)
    return c.reset_index(drop=True)


a, b = actores(A), actores(B)
# 1) mismo seguimiento
b_by_frag = {f: i for i, fs in enumerate(b.frags) for f in fs}
pairs, used_b = [], set()
for i, fs in enumerate(a.frags):
    js = {b_by_frag[f] for f in fs if f in b_by_frag} - used_b
    if js:
        j = min(js)
        pairs.append((i, j, "mismo_seguimiento"))
        used_b.add(j)
used_a = {p[0] for p in pairs}
# desfase típico B - A por franja/sentido
d = pd.DataFrame([(a.at[i, "calzada"], a.at[i, "sentido"], (b.at[j, "t_cruce"] - a.at[i, "t_cruce"]).total_seconds())
                  for i, j, _ in pairs], columns=["calzada", "sentido", "lag"])
lag = d.groupby(["calzada", "sentido"]).lag.median()
# 2) por tiempo
TOL = 1.5
ra, rb = a[~a.index.isin(used_a)], b[~b.index.isin(used_b)]
cand = []
for (cz, se, gr), ga in ra.groupby(["calzada", "sentido", "grupo"]):
    gb = rb[(rb.calzada == cz) & (rb.sentido == se) & (rb.grupo == gr)]
    if gb.empty:
        continue
    L = lag.get((cz, se), 0.0)
    for i, r in ga.iterrows():
        err = ((gb.t_cruce - r.t_cruce).dt.total_seconds() - L).abs()
        for j in gb.index[err <= TOL]:
            cand.append((err[j], i, j))
for e, i, j in sorted(cand):
    if i not in used_a and j not in used_b:
        pairs.append((i, j, "por_tiempo"))
        used_a.add(i), used_b.add(j)

P = pd.DataFrame([{"key_A": a.at[i, "key"], "key_B": b.at[j, "key"], "como": como, "calzada": a.at[i, "calzada"],
                   "clase_A": a.at[i, "clase_final"], "clase_B": b.at[j, "clase_final"], "t_A": a.at[i, "t_cruce"],
                   "t_B": b.at[j, "t_cruce"]} for i, j, como in pairs])
solo_a, solo_b = a[~a.index.isin(used_a)], b[~b.index.isin(used_b)]
P.to_csv(out / "pares.csv", index=False)
solo_a[["key", "t_cruce", "calzada", "sentido", "clase_final", "validacion"]].to_csv(out / "solo_A.csv", index=False)
solo_b[["key", "t_cruce", "calzada", "sentido", "clase_final", "validacion"]].to_csv(out / "solo_B.csv", index=False)

# resumen por grupo de clase
def g(c):
    c = str(c)
    return ("moto" if c.startswith("moto") else "bicicleta" if c in ("ciclista", "bicicleta_electrica") else
            "bus" if c.startswith("bus") else c if c in ("carro", "camion", "patineta_electrica") else "otro")
rows = []
for nombre, sel_a, sel_b in [("total", None, None)] + [(k, k, k) for k in ["carro", "moto", "bus", "camion", "bicicleta", "patineta_electrica"]]:
    fa = (lambda df: df) if sel_a is None else (lambda df, k=sel_a: df[df.clase_final.map(g) == k])
    n_a, n_b = len(fa(a)), len(fa(b))
    amb = len(P) if sel_a is None else int((P.clase_A.map(g) == sel_a).sum())
    sa, sb = len(fa(solo_a)), len(fa(solo_b))
    rows.append({"clase": nombre, "juego_A": n_a, "juego_B": n_b, "dif_B_vs_A_%": round(100 * (n_b - n_a) / max(n_a, 1), 1),
                 "en_ambos": amb, "solo_A": sa, "solo_B": sb, "combinado": amb + sa + sb,
                 "acuerdo_%": round(100 * amb / max(amb + sa + sb, 1), 1),
                 "A_pierde_%": round(100 * sb / max(amb + sa + sb, 1), 1), "B_pierde_%": round(100 * sa / max(amb + sa + sb, 1), 1)})
R = pd.DataFrame(rows)
R.to_csv(out / "resumen.csv", index=False)
print(R.to_string(index=False))
print("\npares:", P.como.value_counts().to_dict(), "| clase distinta entre juegos:", int((P.clase_A != P.clase_B).sum()))
print("solo A por franja:", solo_a.calzada.value_counts().to_dict(), "| solo B por franja:", solo_b.calzada.value_counts().to_dict())

# serie por minuto: A, B, combinado
t0 = min(a.t_cruce.min(), b.t_cruce.min()).floor("min")
s = pd.DataFrame({"A": a.groupby(a.t_cruce.dt.floor("min")).size(), "B": b.groupby(b.t_cruce.dt.floor("min")).size()}).fillna(0)
s["combinado"] = s.A + solo_b.groupby(solo_b.t_cruce.dt.floor("min")).size().reindex(s.index).fillna(0)
s.to_csv(out / "serie_1min.csv")
r = np.corrcoef(s.A, s.B)[0, 1]
print(f"\ncorrelación A vs B por minuto: r = {r:.3f}; diferencia media |A-B| = {np.mean(np.abs(s.A - s.B)):.1f} actores/min")

# hojas de contacto de no emparejados (muestra) para revisar a ojo
def hoja(df, nombre, n=40):
    tiles = []
    for r in df.sample(min(n, len(df)), random_state=0).itertuples():
        vid, tid = r.key.split("|")
        p = next(iter(sorted((run / "crops" / vid).glob(f"{tid}_f*.jpg"))), None)
        if p is None:
            continue
        im = cv2.imread(str(p))
        im = cv2.resize(im, (128, 128))
        cv2.putText(im, f"{r.clase_final[:12]}", (2, 12), 0, 0.35, (0, 0, 0), 3)
        cv2.putText(im, f"{r.clase_final[:12]}", (2, 12), 0, 0.35, (0, 255, 255), 1)
        cv2.putText(im, f"{pd.Timestamp(r.t_cruce):%H:%M:%S} {r.calzada[:4]}", (2, 124), 0, 0.33, (255, 255, 255), 1)
        tiles.append(im)
    if tiles:
        while len(tiles) % 8:
            tiles.append(np.zeros_like(tiles[0]))
        grid = np.vstack([np.hstack(tiles[i:i + 8]) for i in range(0, len(tiles), 8)])
        cv2.imwrite(str(out / f"muestra_{nombre}.jpg"), grid)
hoja(solo_b, "solo_B_A_los_perdio")
hoja(solo_a, "solo_A_B_los_perdio")
