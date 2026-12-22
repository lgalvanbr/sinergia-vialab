"""Paso 1 del clasificador de buses: recortes + geometría por track de bus.

Para cada track con clase_yolo == 'bus' (contado, o no contado con >= MIN_N cuadros) elige hasta K cuadros
(caja grande, buena confianza, sin tocar el borde de la imagen, separados >= MIN_SEP cuadros) y guarda el recorte
con un margen pequeño. Además calcula, sobre todos los cuadros válidos del track, una "longitud aparente"
normalizada por perspectiva usando los carros como regla: un carro mide ~4.4 m, así que
    long_m ≈ 4.4 * ancho_caja_bus / ancho_caja_carro_esperado(x, y_base)
donde ancho_caja_carro_esperado es un ajuste polinómico (grado 2) del log-ancho de las cajas de carros contados.

Salida: runs/20230908_v2/buses/crops/<video>/<track>_<k>.jpg y runs/20230908_v2/buses/tracks_bus.parquet
Uso: .venv/bin/python buses_extraer.py [--run runs/20230908_v2] [--videos /datos/20230908] [-j 6]
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

K = 5
MIN_SEP = 12
MIN_N = 8
MIN_W = 90       # px de ancho mínimo para que un recorte sirva
BORDE = 4        # px: caja a menos de esto del borde = truncada
W, H = 1280, 720
CARRO_M = 4.4


def poly(x, y):
    x, y = x / W, y / H
    return np.stack([np.ones_like(x), x, y, x * y, x * x, y * y], 1)


def ajustar_regla(run, act):
    """Ajusta log(ancho caja carro) ~ poly2(x_centro, y_base) por calzada."""
    carros = act[(act.clase_yolo == "carro") & act.contable & (act.n >= 15)]
    coefs = {}
    frames = []
    for v, g in carros.groupby("video"):
        tr = pd.read_parquet(run / "tracks" / f"{v}.parquet", columns=["track_id", "x1", "y1", "x2", "y2"])
        tr = tr[tr.track_id.isin(g.track_id)].merge(g[["track_id", "calzada"]], on="track_id")
        frames.append(tr.sample(min(len(tr), 6000), random_state=0))
    tr = pd.concat(frames)
    tr = tr[(tr.x1 > BORDE) & (tr.x2 < W - BORDE) & (tr.y1 > BORDE) & (tr.y2 < H - BORDE)]
    for cz, g in tr.groupby("calzada"):
        X = poly(((g.x1 + g.x2) / 2).values, g.y2.values)
        y = np.log((g.x2 - g.x1).values)
        c, *_ = np.linalg.lstsq(X, y, rcond=None)
        for _ in range(2):  # recorte robusto de atípicos (oclusiones, cajas partidas)
            r = y - X @ c
            ok = np.abs(r) < 2.5 * np.std(r)
            c, *_ = np.linalg.lstsq(X[ok], y[ok], rcond=None)
        coefs[cz] = c
        print(f"regla carros {cz}: n={len(g)} sd_resid={np.std(y - X @ c):.3f}")
    return coefs


def procesar_video(args):
    run, vdir, video, tracks, coefs, out = args
    tr = pd.read_parquet(run / "tracks" / f"{video}.parquet")
    tr = tr[tr.track_id.isin(tracks.track_id)].merge(tracks[["track_id", "calzada"]], on="track_id")
    tr["w"], tr["h"] = tr.x2 - tr.x1, tr.y2 - tr.y1
    tr["borde"] = (tr.x1 < BORDE) | (tr.x2 > W - BORDE) | (tr.y1 < BORDE) | (tr.y2 > H - BORDE)
    tr["xc"] = (tr.x1 + tr.x2) / 2
    filas, plan = [], {}
    for tid, g in tr.groupby("track_id"):
        cz = g.calzada.iloc[0]
        c = coefs.get(cz if cz in coefs else "cercana")
        ok = g[~g.borde]
        geo = dict(video=video, track_id=tid, n_frames=len(g), frac_borde=float(g.borde.mean()))
        if len(ok):
            wref = np.exp(poly(ok.xc.values, ok.y2.values) @ c)
            lm = CARRO_M * ok.w.values / wref
            big = ok.w.values >= np.quantile(ok.w.values, 0.5)  # la mitad con cajas más grandes
            geo.update(long_m=float(np.median(lm[big])), long_m_p90=float(np.quantile(lm, 0.9)),
                       aspecto=float(np.median((ok.w / ok.h).values[big])),
                       ancho_px_max=float(ok.w.max()), alto_px_max=float(ok.h.max()),
                       y_base_med=float(ok.y2.median()), x_med=float(ok.xc.median()))
        filas.append(geo)
        cand = ok[ok.w >= MIN_W].copy()
        cand["score"] = cand.w * cand.h * cand.conf
        chosen = []
        for r in cand.sort_values("score", ascending=False).itertuples():
            if all(abs(r.frame - q.frame) >= MIN_SEP for q in chosen):
                chosen.append(r)
            if len(chosen) == K:
                break
        for k, r in enumerate(sorted(chosen, key=lambda r: r.frame)):
            plan.setdefault(r.frame, []).append((tid, k, (r.x1, r.y1, r.x2, r.y2)))
    od = out / video
    od.mkdir(parents=True, exist_ok=True)
    src = next(vdir.glob(f"{video}*.mp4"))
    cap = cv2.VideoCapture(str(src))
    f, last, n = -1, max(plan) if plan else -1, 0
    while f < last:
        ok, im = cap.read()
        if not ok:
            break
        f += 1
        for tid, k, (x1, y1, x2, y2) in plan.get(f, []):
            pw, ph = 0.06 * (x2 - x1), 0.06 * (y2 - y1)
            X1, Y1 = max(0, int(x1 - pw)), max(0, int(y1 - ph))
            X2, Y2 = min(W, int(x2 + pw)), min(H, int(y2 + ph))
            cv2.imwrite(str(od / f"{tid}_{k}.jpg"), im[Y1:Y2, X1:X2], [cv2.IMWRITE_JPEG_QUALITY, 92])
            n += 1
    geo = pd.DataFrame(filas)
    nk = pd.Series({tid: len([1 for v in plan.values() for t, _, _ in v if t == tid]) for tid in geo.track_id})
    geo["n_recortes"] = geo.track_id.map(nk).fillna(0).astype(int)
    print(video, len(geo), "tracks", n, "recortes", flush=True)
    return geo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, default=Path("runs/20230908_v2"))
    ap.add_argument("--videos", type=Path, default=Path("/datos/20230908"))
    ap.add_argument("-j", type=int, default=6)
    a = ap.parse_args()
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    coefs = ajustar_regla(a.run, act)
    bus = act[(act.clase_yolo == "bus") & (act.contable | (act.n >= MIN_N))]
    out = a.run / "buses" / "crops"
    jobs = [(a.run, a.videos, v, g, coefs, out) for v, g in bus.groupby("video")]
    with ProcessPoolExecutor(a.j) as ex:
        geo = pd.concat(list(ex.map(procesar_video, jobs)))
    geo = geo.merge(bus[["video", "track_id", "contable", "calzada", "sentido", "t_cruce", "t_ini", "n", "vel_kmh"]],
                    on=["video", "track_id"])
    geo.to_parquet(a.run / "buses" / "tracks_bus.parquet")
    print(len(geo), "tracks de bus;", (geo.n_recortes > 0).sum(), "con recortes;", geo.n_recortes.sum(), "recortes")


if __name__ == "__main__":
    main()
