"""Extrae hasta K recortes por actor contado (momentos distintos de su paso) para la ficha técnica con VLM.

Elige los cuadros con caja más grande y buena confianza, separados al menos 0.5 s entre sí.
Salida: <run>/crops_multi/<video>/<track>_<k>.jpg
"""
import argparse
from pathlib import Path

import cv2
import pandas as pd

K = 3
MIN_SEP = 10  # cuadros (0.5 s a 20 fps)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("video", type=Path)
    a = ap.parse_args()
    stem = a.video.stem.split("[")[0]
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    keep = set(act[(act.video == stem) & act.contable].track_id)
    tr = pd.read_parquet(a.run / "tracks" / f"{stem}.parquet")
    tr = tr[tr.track_id.isin(keep)].copy()
    tr["score"] = (tr.x2 - tr.x1) * (tr.y2 - tr.y1) * tr.conf
    out = a.run / "crops_multi" / stem
    out.mkdir(parents=True, exist_ok=True)

    plan = {}  # frame -> [(track, k, caja)]
    for tid, g in tr.groupby("track_id"):
        chosen = []
        for r in g.sort_values("score", ascending=False).itertuples():
            if all(abs(r.frame - c.frame) >= MIN_SEP for c in chosen):
                chosen.append(r)
            if len(chosen) == K:
                break
        for k, r in enumerate(sorted(chosen, key=lambda r: r.frame)):
            if not (out / f"{tid}_{k}.jpg").exists():
                plan.setdefault(r.frame, []).append((tid, k, (r.x1, r.y1, r.x2, r.y2)))

    cap = cv2.VideoCapture(str(a.video))
    f, last = -1, max(plan) if plan else -1
    while f < last:
        ok, im = cap.read()
        if not ok:
            break
        f += 1
        for tid, k, (x1, y1, x2, y2) in plan.get(f, []):
            pw, ph = 0.15 * (x2 - x1), 0.15 * (y2 - y1)
            X1, Y1 = max(0, int(x1 - pw)), max(0, int(y1 - ph))
            X2, Y2 = min(im.shape[1], int(x2 + pw)), min(im.shape[0], int(y2 + ph))
            cv2.imwrite(str(out / f"{tid}_{k}.jpg"), im[Y1:Y2, X1:X2], [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(stem, sum(len(v) for v in plan.values()), "recortes")


if __name__ == "__main__":
    main()
