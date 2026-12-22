"""LocateAnything-3B sobre el clip comparativo, cada --cada cuadros (es mucho más lento que un detector).

Uso: det_clip_la.py <video> <inicio_s> <dur_s> --cada N  -> bench/clip/locateanything.json
"""
import argparse
import json
from pathlib import Path

import cv2
from PIL import Image

from bench_la import CATS, MODEL, Worker, parse

ap = argparse.ArgumentParser()
ap.add_argument("video", type=Path)
ap.add_argument("t0", type=float)
ap.add_argument("dur", type=float)
ap.add_argument("--cada", type=int, default=1)
a = ap.parse_args()
out = Path(__file__).with_name("bench") / "clip"
w = Worker(MODEL)
cap = cv2.VideoCapture(str(a.video))
fps = cap.get(cv2.CAP_PROP_FPS) or 20
f0, n = int(a.t0 * fps), int(a.dur * fps)
cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
res = {}
for i in range(n):
    ok, im = cap.read()
    if not ok:
        break
    if i % a.cada:
        continue
    pil = Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    res[f0 + i] = parse(w.detect(pil, CATS), *pil.size)
    if i % (a.cada * 50) == 0:
        print(i, "/", n, flush=True)
        json.dump({"video": a.video.name, "f0": f0, "n": n, "fps": fps, "cada": a.cada, "cajas": res}, open(out / "locateanything.json", "w"))
json.dump({"video": a.video.name, "f0": f0, "n": n, "fps": fps, "cada": a.cada, "cajas": res}, open(out / "locateanything.json", "w"))
print("listo", len(res), "cuadros procesados")
