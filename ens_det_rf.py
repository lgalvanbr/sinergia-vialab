"""Detecciones crudas RF-DETR Large (fp32, umbral 0.15) de todos los cuadros de uno o varios videos.
Uso: .venv_rf/bin/python ens_det_rf.py <video.mp4>... --out runs/20230908_v3/det_rf [--batch 4]
Salida: <out>/<stem>.npz con d = (n, 8) [frame, x1, y1, x2, y2, conf, cls6, src=2]. Reanudable por video.
"""
import argparse
import queue
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from rfdetr import RFDETRLarge
from rfdetr.assets.coco_classes import COCO_CLASSES

from ens_common import RF2C

ap = argparse.ArgumentParser()
ap.add_argument("videos", type=Path, nargs="+")
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--batch", type=int, default=4)
a = ap.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
model = RFDETRLarge()
items = COCO_CLASSES.items() if isinstance(COCO_CLASSES, dict) else enumerate(COCO_CLASSES)
LUT = {int(k): RF2C[v] for k, v in items if v in RF2C}

for video in a.videos:
    stem = video.stem.split("[")[0]
    dst = a.out / f"{stem}.npz"
    if dst.exists():
        print(stem, "ya existe", flush=True)
        continue
    q = queue.Queue(maxsize=32)

    def reader(video=video, q=q):
        cap = cv2.VideoCapture(str(video))
        f = 0
        while True:
            ok, im = cap.read()
            if not ok:
                break
            q.put((f, im[:, :, ::-1].copy()))
            f += 1
        q.put(None)

    threading.Thread(target=reader, daemon=True).start()
    rows, t0, n, done = [], time.time(), 0, False
    while not done:
        fr, ims = [], []
        while len(ims) < a.batch:
            it = q.get()
            if it is None:
                done = True
                break
            fr.append(it[0])
            ims.append(it[1])
        if not ims:
            break
        res = model.predict(ims, threshold=0.15, include_source_image=False)
        res = res if isinstance(res, list) else [res]
        for f, d in zip(fr, res):
            k = np.array([LUT.get(int(c), -1) for c in d.class_id])
            m = k >= 0
            if m.any():
                rows.append(np.c_[np.full(m.sum(), f), d.xyxy[m], d.confidence[m], k[m], np.full(m.sum(), 2)])
        n += len(ims)
    D = np.concatenate(rows).astype(np.float32) if rows else np.zeros((0, 8), np.float32)
    tmp = a.out / f"{stem}.tmp.npz"
    np.savez_compressed(tmp, d=D, frames=n, segundos=time.time() - t0)
    tmp.rename(dst)
    print(f"{stem}: {n} cuadros en {time.time() - t0:.0f} s ({n / (time.time() - t0):.1f} c/s), {len(D)} cajas", flush=True)
