"""Compara conteos v2 vs v3 y arma hojas de contacto de actores que solo cuenta una de las corridas.

Emparejamiento de actores contables: mismo video, calzada, sentido y grupo (auto/moto/bici), |t_cruce| <= 1.0 s
(voraz por cercanía en el tiempo). Sin pareja = actor que solo cuenta esa corrida.
Hojas: un cuadro del video en el momento del cruce, con el actor en rojo y los demás actores contables de la
MISMA corrida en amarillo (para ver duplicados), más el recorte.
Uso: ens_compare.py --v2 runs/20230908_v3/base_v2 --v3 runs/20230908_v3 --out runs/20230908_v3/comparacion
"""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

VIDS = Path("/datos/20230908")
ap = argparse.ArgumentParser()
ap.add_argument("--v2", type=Path, required=True)
ap.add_argument("--v3", type=Path, required=True)
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--tol", type=float, default=1.0)
ap.add_argument("--n", type=int, default=60)
ap.add_argument("--hoja-de", type=Path, help="parquet de ens_diag.py: solo arma hoja de los actores con --razon")
ap.add_argument("--razon", default="contable")
a = ap.parse_args()
a.out.mkdir(parents=True, exist_ok=True)


def load(run):
    act = pd.read_parquet(run / "analysis/actores.parquet")
    return act[act.contable].copy()


A = {"v2": load(a.v2), "v3": load(a.v3)}
for k, d in A.items():
    d["run"] = k

# --- tablas
res = {}
for k, d in A.items():
    res[k] = {"total": len(d), "por_clase": d.clase_yolo.value_counts().to_dict(),
              "por_calzada": d.calzada.value_counts().to_dict(),
              "por_validacion": d.validacion.value_counts().to_dict(),
              "por_calzada_clase": {f"{c}|{s}": n for (c, s), n in d.groupby(["calzada", "clase_yolo"]).size().items()},
              "por_video": d.video.value_counts().sort_index().to_dict(),
              "fragmentos_unidos": None}

# --- emparejamiento
m2, m3 = set(), set()
pairs = []
key = ["video", "calzada", "sentido", "grupo"]
for kk, g3 in A["v3"].groupby(key):
    g2 = A["v2"]
    g2 = g2[(g2.video == kk[0]) & (g2.calzada == kk[1]) & (g2.sentido == kk[2]) & (g2.grupo == kk[3])]
    if not len(g2):
        continue
    t3 = g3.t_cruce.values.astype("datetime64[ms]").astype(np.int64) / 1000
    t2 = g2.t_cruce.values.astype("datetime64[ms]").astype(np.int64) / 1000
    D = np.abs(t3[:, None] - t2[None, :])
    cand = np.argwhere(D <= a.tol)
    cand = cand[np.argsort(D[cand[:, 0], cand[:, 1]])]
    u3, u2 = set(), set()
    for i, j in cand:
        if i in u3 or j in u2:
            continue
        u3.add(i)
        u2.add(j)
        pairs.append((g3.index[i], g2.index[j]))
    m3 |= {g3.index[i] for i in u3}
    m2 |= {g2.index[j] for j in u2}
only3 = A["v3"].loc[~A["v3"].index.isin(m3)]
only2 = A["v2"].loc[~A["v2"].index.isin(m2)]
res["emparejados"] = len(pairs)
res["solo_v3"] = {"total": len(only3), "por_clase": only3.clase_yolo.value_counts().to_dict(),
                  "por_validacion": only3.validacion.value_counts().to_dict()}
res["solo_v2"] = {"total": len(only2), "por_clase": only2.clase_yolo.value_counts().to_dict(),
                  "por_validacion": only2.validacion.value_counts().to_dict()}
# posibles duplicados dentro de v3 y v2: dos contables del mismo grupo/calzada/sentido a < 0.3 s
for k, d in A.items():
    n = 0
    for _, g in d.groupby(key):
        t = np.sort(g.t_cruce.values.astype("datetime64[ms]").astype(np.int64) / 1000)
        n += int((np.diff(t) < 0.3).sum())
    res[k]["pares_a_menos_de_0.3s"] = n
json.dump(res, open(a.out / "comparacion.json", "w"), indent=1, default=str)
pd.concat([only3.assign(solo="v3"), only2.assign(solo="v2")]).reset_index(drop=True).to_parquet(a.out / "solo_una_corrida.parquet")
print(json.dumps({k: v for k, v in res.items() if k in ("emparejados", "solo_v3", "solo_v2")}, indent=1, default=str))
print("v2", res["v2"]["total"], res["v2"]["por_clase"], "\nv3", res["v3"]["total"], res["v3"]["por_clase"])

# --- hojas de contacto
TR = {}


def tracks(run, video):
    if (run, video) not in TR:
        TR[(run, video)] = pd.read_parquet((a.v2 if run == "v2" else a.v3) / "tracks" / f"{video}.parquet")
    return TR[(run, video)]


def frame(video, f):
    p = next(VIDS.glob(f"{video}*.mp4"))
    c = cv2.VideoCapture(str(p))
    c.set(cv2.CAP_PROP_POS_FRAMES, f)
    ok, im = c.read()
    return im


def sheet(df, run, name, n, seed=0, cols=6):
    allc = A[run]
    idx = list(df.index)
    random.Random(seed).shuffle(idx)
    tiles = []
    S = 300
    for i in idx[:n]:
        r = df.loc[i]
        tr = tracks(run, r.video)
        mine = tr[tr.track_id == r.track_id]
        f = int(mine.iloc[(mine.t - r.t_ini).abs().argsort()].frame.iloc[0]) if pd.isna(r.t_cruce) else \
            int(mine.iloc[(mine.t - r.t_cruce).abs().argsort()].frame.iloc[0])
        im = frame(r.video, f)
        if im is None:
            continue
        fr = tr[tr.frame == f]
        cont = set(allc[allc.video == r.video].track_id)
        for o in fr.itertuples():
            if o.track_id == r.track_id:
                continue
            col = (0, 255, 255) if o.track_id in cont else (160, 160, 160)
            cv2.rectangle(im, (int(o.x1), int(o.y1)), (int(o.x2), int(o.y2)), col, 1)
        b = mine[mine.frame == f].iloc[0]
        cv2.rectangle(im, (int(b.x1), int(b.y1)), (int(b.x2), int(b.y2)), (0, 0, 255), 2)
        cx, cy = (b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2
        h = max(b.x2 - b.x1, b.y2 - b.y1) * 3 + 60
        X1, Y1 = int(max(0, cx - h / 2)), int(max(0, cy - h / 2))
        X2, Y2 = int(min(1280, cx + h / 2)), int(min(720, cy + h / 2))
        c = cv2.resize(im[Y1:Y2, X1:X2], (S, S))
        txt = f"{r.video[:5]} id{r.track_id} {r.clase_yolo} {r.calzada[:4]} {str(r.validacion)[:9]}"
        cv2.rectangle(c, (0, S - 16), (S, S), (0, 0, 0), -1)
        cv2.putText(c, txt, (3, S - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        tiles.append(c)
    if not tiles:
        return
    while len(tiles) % cols:
        tiles.append(np.zeros((S, S, 3), np.uint8))
    img = np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)])
    cv2.imwrite(str(a.out / name), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    print("hoja", a.out / name, len(tiles))


if a.hoja_de:
    h = pd.read_parquet(a.hoja_de)
    h = h[h.razon.fillna("").str.startswith(a.razon)]
    run = h.solo.iloc[0]
    sheet(h.set_index(pd.RangeIndex(len(h))), run, a.hoja_de.stem + "_" + a.razon.split()[0] + ".jpg", a.n, seed=3)
    raise SystemExit
sheet(only3[only3.grupo == "moto"], "v3", "solo_v3_motos.jpg", a.n)
sheet(only3[only3.grupo != "moto"], "v3", "solo_v3_otros.jpg", a.n, seed=1)
sheet(only2, "v2", "solo_v2.jpg", a.n, seed=2)
