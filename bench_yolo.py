"""Corre detectores tipo YOLO sobre los cuadros de prueba y guarda cajas + tiempo por cuadro.

Modelos: yolo11x (actual), yolo26x, yolo11x_mosaico (imagen completa + 6 recortes ampliados, fusión con NMS).
Salida: bench/det_<modelo>.json = {"tiempo_ms": ..., "cajas": {img: [[x1,y1,x2,y2,clase,conf], ...]}}
"""
import json
import sys
import time
from pathlib import Path

import cv2
import torch
from torchvision.ops import batched_nms
from ultralytics import YOLO

KEEP = {0: "persona", 1: "bicicleta", 2: "carro", 3: "moto", 5: "bus", 7: "camion"}
CONF = 0.25
B = Path(__file__).with_name("bench")
meta = json.load(open(B / "frames.json"))


def pred(model, im, imgsz):
    r = model.predict(im, imgsz=imgsz, conf=CONF, classes=list(KEEP), half=True, verbose=False)[0].boxes
    return r.xyxy.cpu(), r.conf.cpu(), r.cls.cpu().int()


def mosaico(model, im):
    H, W = im.shape[:2]
    bx, cf, cl = [*pred(model, im, 1280)]
    xs, ys = [0, 427, 853], [0, 300]  # 3x2 recortes de 640x420 con solape
    for x0 in xs:
        for y0 in ys:
            tile = im[y0:y0 + 420, x0:x0 + 640]
            b, c, k = pred(model, tile, 1280)  # el recorte se amplía ~2x dentro de la red
            if len(b):
                b = b + torch.tensor([x0, y0, x0, y0])
                bx, cf, cl = torch.cat([bx, b]), torch.cat([cf, c]), torch.cat([cl, k])
    keep = batched_nms(bx.float(), cf.float(), cl, 0.5)
    return bx[keep], cf[keep], cl[keep]


for name in sys.argv[1:]:
    model = YOLO({"yolo11x": "yolo11x.pt", "yolo26x": "yolo26x.pt", "yolo11x_mosaico": "yolo11x.pt"}[name])
    out, ts = {}, []
    for i, m in enumerate(meta):
        im = cv2.imread(str(B / "frames" / m["img"]))
        torch.cuda.synchronize()
        t = time.perf_counter()
        b, c, k = mosaico(model, im) if name.endswith("mosaico") else pred(model, im, 1280)
        torch.cuda.synchronize()
        if i >= 3:  # descarta calentamiento
            ts.append((time.perf_counter() - t) * 1000)
        out[m["img"]] = [[*map(lambda v: round(float(v), 1), bb), KEEP[int(kk)], round(float(cc), 3)] for bb, cc, kk in zip(b, c, k)]
    json.dump({"modelo": name, "tiempo_ms": round(sum(ts) / len(ts), 1), "cajas": out}, open(B / f"det_{name}.json", "w"))
    print(name, f"{sum(ts) / len(ts):.1f} ms/cuadro", sum(len(v) for v in out.values()), "cajas")
