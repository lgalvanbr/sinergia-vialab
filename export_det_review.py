"""Muestra de objetos que detectó UN SOLO modelo, para que una persona diga si son reales o falsos.

Toma hasta N por modelo (al azar, semilla fija) de bench/objetos.csv con n_modelos == 1 y sin revisión.
Para cada uno guarda un recorte con contexto (la caja dibujada) en <hub>/revision/det_img/.
"""
import json
import sys
from pathlib import Path

import cv2
import pandas as pd

B = Path(__file__).with_name("bench")
hub = Path(sys.argv[1])
N = int(sys.argv[2]) if len(sys.argv) > 2 else 40
MODELOS = ["yolo11x", "yolo26x", "rfdetr_large", "yolo11x_mosaico", "locateanything"]
O = pd.read_csv(B / "objetos.csv")
P = O[(O.n_modelos == 1) & O.revision.isna()]
(hub / "revision" / "det_img").mkdir(parents=True, exist_ok=True)
items = []
for m in MODELOS:
    if m not in P:
        continue
    s = P[P[m] == True]  # noqa: E712 - columnas booleanas leídas de CSV
    for r in s.sample(min(N, len(s)), random_state=0).itertuples():
        im = cv2.imread(str(B / "frames" / r.img))
        w, h = r.x2 - r.x1, r.y2 - r.y1
        pad = max(60, 1.5 * max(w, h))
        X1, Y1 = int(max(0, r.x1 - pad)), int(max(0, r.y1 - pad))
        X2, Y2 = int(min(im.shape[1], r.x2 + pad)), int(min(im.shape[0], r.y2 + pad))
        cv2.rectangle(im, (int(r.x1), int(r.y1)), (int(r.x2), int(r.y2)), (255, 0, 255), 2)
        crop = im[Y1:Y2, X1:X2]
        crop = cv2.resize(crop, None, fx=max(1, 320 / crop.shape[1]), fy=max(1, 320 / crop.shape[1]), interpolation=cv2.INTER_CUBIC)
        name = r.obj.replace("#", "_").replace(".jpg", "") + ".jpg"
        cv2.imwrite(str(hub / "revision" / "det_img" / name), crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
        items.append({"key": r.obj, "modelo": m, "clase": r.clase, "zona": r.zona, "img": f"revision/det_img/{name}"})
json.dump(items, open(hub / "revision" / "det_items.json", "w"), ensure_ascii=False)
print(len(items), "objetos para revisar", pd.Series([i["modelo"] for i in items]).value_counts().to_dict())
