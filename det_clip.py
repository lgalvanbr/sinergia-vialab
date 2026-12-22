"""Detecciones cuadro a cuadro de un clip para el video comparativo (modelos tipo YOLO).

Uso: det_clip.py <video> <inicio_s> <dur_s> <modelo...>   -> bench/clip/<modelo>.json {frame: [[x1,y1,x2,y2,clase,conf]]}
"""
import json
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

KEEP = {0: "persona", 1: "bicicleta", 2: "carro", 3: "moto", 5: "bus", 7: "camion"}
video, t0, dur = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
out = Path(__file__).with_name("bench") / "clip"
out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[4:]:
    model = YOLO(f"{name}.pt")
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 20
    f0, n = int(t0 * fps), int(dur * fps)
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    res = {}
    for i in range(n):
        ok, im = cap.read()
        if not ok:
            break
        b = model.predict(im, imgsz=1280, conf=0.25, classes=list(KEEP), half=True, verbose=False)[0].boxes
        res[f0 + i] = [[*map(lambda v: round(float(v), 1), bb), KEEP[int(k)], round(float(c), 3)]
                       for bb, c, k in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist())]
    json.dump({"video": video.name, "f0": f0, "n": n, "fps": fps, "cajas": res}, open(out / f"{name}.json", "w"))
    print(name, len(res), "cuadros")
