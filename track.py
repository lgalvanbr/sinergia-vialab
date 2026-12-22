"""Detección + seguimiento de actores viales en un video.

Salida por video:
  tracks/<stem>.parquet  -> una fila por detección (frame, tiempo absoluto, id, clase, caja)
  crops/<stem>/<id>.jpg  -> mejor recorte de cada track (para clasificación fina con VLM)
"""
import argparse
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from ultralytics import YOLO

COCO_KEEP = {0: "persona", 1: "bicicleta", 2: "carro", 3: "moto", 5: "bus", 7: "camion"}
MIN_FRAMES_CROP = 8  # tracks más cortos no se guardan como recorte


def start_time(video: Path, day: str) -> datetime:
    hh, mm, ss = re.match(r"(\d\d)\.(\d\d)\.(\d\d)-", video.name).groups()
    return datetime.strptime(f"{day} {hh}:{mm}:{ss}", "%Y%m%d %H:%M:%S")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--day", required=True, help="YYYYMMDD")
    ap.add_argument("--model", default="yolo11x.pt")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.2)
    ap.add_argument("--tracker", default=str(Path(__file__).with_name("botsort_vial.yaml")))
    ap.add_argument("--scene", type=Path, help="si trae 'roi', se enmascara todo lo de afuera")
    a = ap.parse_args()

    stem = a.video.stem.split("[")[0]
    (a.out / "tracks").mkdir(parents=True, exist_ok=True)
    crop_dir = a.out / "crops" / stem
    crop_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(a.video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 20.0
    cap.release()
    t0 = start_time(a.video, a.day)

    model = YOLO(a.model)
    mask = None
    if a.scene:
        roi = json.loads(a.scene.read_text()).get("roi")
        if roi:
            mask = np.zeros((720, 1280), np.uint8)
            cv2.fillPoly(mask, [np.array(roi, np.int32)], 255)
    rows, best, nframes = [], {}, {}
    cap = cv2.VideoCapture(str(a.video))
    f = -1
    while True:
        ok, img = cap.read()
        if not ok:
            break
        f += 1
        inp = img
        if mask is not None:
            inp = img.copy()
            inp[mask == 0] = 114  # gris neutro: YOLO no ve nada fuera de la zona
        r = model.track(inp, persist=True, tracker=a.tracker, imgsz=a.imgsz, conf=a.conf,
                        classes=list(COCO_KEEP), half=True, verbose=False)[0]
        b = r.boxes
        if b.id is None:
            continue
        H, W = img.shape[:2]
        for (x1, y1, x2, y2), tid, c, p in zip(b.xyxy.tolist(), b.id.int().tolist(),
                                               b.cls.int().tolist(), b.conf.tolist()):
            rows.append((f, tid, c, p, x1, y1, x2, y2))
            nframes[tid] = nframes.get(tid, 0) + 1
            score = (x2 - x1) * (y2 - y1) * p
            if score > best.get(tid, (0,))[0]:
                pw, ph = 0.15 * (x2 - x1), 0.15 * (y2 - y1)
                X1, Y1 = max(0, int(x1 - pw)), max(0, int(y1 - ph))
                X2, Y2 = min(W, int(x2 + pw)), min(H, int(y2 + ph))
                best[tid] = (score, img[Y1:Y2, X1:X2].copy(), f)

    df = pd.DataFrame(rows, columns=["frame", "track_id", "cls", "conf", "x1", "y1", "x2", "y2"])
    df["clase"] = df["cls"].map(COCO_KEEP)
    df["t"] = [t0 + timedelta(seconds=f / fps) for f in df["frame"]]
    df["video"] = stem
    df.to_parquet(a.out / "tracks" / f"{stem}.parquet", index=False)

    for tid, (_, crop, f) in best.items():
        if nframes[tid] >= MIN_FRAMES_CROP and crop.size:
            cv2.imwrite(str(crop_dir / f"{tid}_f{f}.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"{stem}: {f + 1} frames, {df.track_id.nunique()} tracks", flush=True)


if __name__ == "__main__":
    main()
