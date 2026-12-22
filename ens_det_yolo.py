"""Detecciones crudas YOLO11x (imagen completa + mosaico 3x2) de todos los cuadros de un video.
Uso: .venv/bin/python ens_det_yolo.py <video.mp4> --out runs/20230908_v3/det_yolo [--batch 2] [--max-frames N]
Salida: <out>/<stem>.npz con d = (n, 8) [frame, x1, y1, x2, y2, conf, cls6, src]. Reanudable: si existe, no hace nada.
"""
import argparse
import queue
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

from ens_common import yolo_raw

ap = argparse.ArgumentParser()
ap.add_argument("video", type=Path)
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--batch", type=int, default=2)
ap.add_argument("--max-frames", type=int)
ap.add_argument("--mosaico-cada", type=int, default=2, help="mosaico solo en cuadros f %% k == 0")
a = ap.parse_args()
stem = a.video.stem.split("[")[0]
dst = a.out / f"{stem}.npz"
if dst.exists() and not a.max_frames:
    print(stem, "ya existe")
    raise SystemExit
a.out.mkdir(parents=True, exist_ok=True)
model = YOLO(str(Path(__file__).with_name("yolo11x.pt")))

q = queue.Queue(maxsize=32)


def reader():
    cap = cv2.VideoCapture(str(a.video))
    f = 0
    while a.max_frames is None or f < a.max_frames:
        ok, im = cap.read()
        if not ok:
            break
        q.put((f, im))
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
    for f, d in zip(fr, yolo_raw(model, ims, mosaico=[f % a.mosaico_cada == 0 for f in fr])):
        rows.append(np.c_[np.full(len(d), f), d])
    n += len(ims)
    if n % 1000 < a.batch:
        print(f"{stem} {n} cuadros {n / (time.time() - t0):.1f} c/s", flush=True)
D = np.concatenate(rows).astype(np.float32) if rows else np.zeros((0, 8), np.float32)
tmp = a.out / f"{stem}.tmp.npz"
np.savez_compressed(tmp, d=D, frames=n, segundos=time.time() - t0, mosaico_cada=a.mosaico_cada)
tmp.rename(dst if not a.max_frames else a.out / f"{stem}.prueba.npz")
print(f"{stem}: {n} cuadros en {time.time() - t0:.0f} s ({n / (time.time() - t0):.1f} c/s), {len(D)} cajas", flush=True)
