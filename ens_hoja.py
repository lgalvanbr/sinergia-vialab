"""Hoja de contacto: recortes con contexto y la caja dibujada. Entrada: JSON [[img|ruta, caja, etiqueta], ...]
Uso: ens_hoja.py items.json salida.jpg [--n 120] [--cols 12]"""
import argparse
import json
import random
from pathlib import Path

import cv2
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("items", type=Path)
ap.add_argument("out", type=Path)
ap.add_argument("--n", type=int, default=120)
ap.add_argument("--cols", type=int, default=12)
ap.add_argument("--frames", type=Path, default=Path(__file__).with_name("bench") / "frames")
ap.add_argument("--seed", type=int, default=0)
a = ap.parse_args()
it = json.load(open(a.items))
random.Random(a.seed).shuffle(it)
it = it[:a.n]
S = 160
tiles = []
for img, b, lab in it:
    im = cv2.imread(str(a.frames / img)) if not str(img).startswith("/") else cv2.imread(img)
    x1, y1, x2, y2 = map(float, b[:4])
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    h = max(x2 - x1, y2 - y1) * 2.2 + 30
    X1, Y1 = int(max(0, cx - h / 2)), int(max(0, cy - h / 2))
    X2, Y2 = int(min(im.shape[1], cx + h / 2)), int(min(im.shape[0], cy + h / 2))
    c = im[Y1:Y2, X1:X2].copy()
    cv2.rectangle(c, (int(x1 - X1), int(y1 - Y1)), (int(x2 - X1), int(y2 - Y1)), (0, 0, 255), 1)
    c = cv2.resize(c, (S, S))
    txt = f"{b[4] if isinstance(b[4], str) else ''} {b[5] if len(b) > 5 else ''} {lab}"[:28]
    cv2.rectangle(c, (0, S - 14), (S, S), (0, 0, 0), -1)
    cv2.putText(c, txt, (2, S - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (255, 255, 255), 1)
    tiles.append(c)
while len(tiles) % a.cols:
    tiles.append(np.zeros((S, S, 3), np.uint8))
rows = [np.hstack(tiles[i:i + a.cols]) for i in range(0, len(tiles), a.cols)]
cv2.imwrite(str(a.out), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
print(a.out, len(it))
