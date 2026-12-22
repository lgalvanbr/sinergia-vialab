"""RF-DETR Large sobre los cuadros de prueba (mismo formato de salida que bench_yolo.py)."""
import json
import time
from pathlib import Path

import torch
from PIL import Image
from rfdetr import RFDETRLarge
from rfdetr.assets.coco_classes import COCO_CLASSES

MAP = {"person": "persona", "bicycle": "bicicleta", "car": "carro", "motorcycle": "moto", "bus": "bus", "truck": "camion"}
B = Path(__file__).with_name("bench")
meta = json.load(open(B / "frames.json"))
model = RFDETRLarge()
try:
    model.optimize_for_inference()
except Exception as e:  # noqa: BLE001 - la optimización es opcional
    print("sin optimización:", e)
out, ts = {}, []
for i, m in enumerate(meta):
    im = Image.open(B / "frames" / m["img"]).convert("RGB")
    torch.cuda.synchronize()
    t = time.perf_counter()
    d = model.predict(im, threshold=0.25)
    torch.cuda.synchronize()
    if i >= 3:
        ts.append((time.perf_counter() - t) * 1000)
    rows = []
    for (x1, y1, x2, y2), c, k in zip(d.xyxy, d.confidence, d.class_id):
        n = MAP.get(COCO_CLASSES.get(int(k), "") if isinstance(COCO_CLASSES, dict) else COCO_CLASSES[int(k)])
        if n:
            rows.append([round(float(x1), 1), round(float(y1), 1), round(float(x2), 1), round(float(y2), 1), n, round(float(c), 3)])
    out[m["img"]] = rows
json.dump({"modelo": "rfdetr_large", "tiempo_ms": round(sum(ts) / len(ts), 1), "cajas": out}, open(B / "det_rfdetr_large.json", "w"))
print("rfdetr_large", f"{sum(ts) / len(ts):.1f} ms/cuadro", sum(len(v) for v in out.values()), "cajas")
