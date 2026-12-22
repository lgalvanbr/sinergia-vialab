"""Detecciones crudas (conf baja) de cada fuente sobre los 308 cuadros de bench, para ajustar la fusión.
Uso: .venv/bin/python ens_bench_raw.py yolo   |   .venv_rf/bin/python ens_bench_raw.py rf
Salida: runs/20230908_v3/bench_raw/<fuente>.json = {"tiempo_ms": .., "det": {img: [[x1,y1,x2,y2,conf,cls6,src],..]}}
"""
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch

from ens_common import RF2C, yolo_raw

V = Path(__file__).parent
B = V / "bench"
OUT = V / "runs/20230908_v3/bench_raw"
meta = json.load(open(B / "frames.json"))
which = sys.argv[1]

if which == "yolo":
    from ultralytics import YOLO
    model = YOLO(str(V / "yolo11x.pt"))
    run = lambda im: yolo_raw(model, [im])[0]  # noqa: E731
else:
    from rfdetr import RFDETRLarge
    from rfdetr.assets.coco_classes import COCO_CLASSES
    model = RFDETRLarge()
    try:
        model.optimize_for_inference()
    except Exception as e:  # noqa: BLE001
        print("sin optimización:", e)

    def run(im):
        d = model.predict(im[:, :, ::-1].copy(), threshold=0.15, include_source_image=False)
        rows = []
        for (x1, y1, x2, y2), c, k in zip(d.xyxy, d.confidence, d.class_id):
            n = COCO_CLASSES.get(int(k)) if isinstance(COCO_CLASSES, dict) else COCO_CLASSES[int(k)]
            if n in RF2C:
                rows.append([x1, y1, x2, y2, c, RF2C[n], 2])
        return np.array(rows, np.float32).reshape(-1, 7)

out, ts = {}, []
for i, m in enumerate(meta):
    im = cv2.imread(str(B / "frames" / m["img"]))
    torch.cuda.synchronize()
    t = time.perf_counter()
    d = run(im)
    torch.cuda.synchronize()
    if i >= 3:
        ts.append((time.perf_counter() - t) * 1000)
    out[m["img"]] = np.round(d.astype(float), 3).tolist()
json.dump({"tiempo_ms": round(float(np.mean(ts)), 1), "det": out}, open(OUT / f"{which}.json", "w"))
print(which, f"{np.mean(ts):.1f} ms/cuadro", sum(len(v) for v in out.values()), "cajas")
