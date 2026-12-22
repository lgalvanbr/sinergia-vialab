"""Seguimiento sobre detecciones del ensamble v3 (YOLO11x completo + mosaico + RF-DETR Large, fusionadas).

Lee las detecciones crudas precalculadas (ens_det_yolo.py / ens_det_rf.py), las fusiona por cuadro con
ens_common.fuse (CFG) y las sigue con BoT-SORT de ultralytics alimentado con cajas externas.
Salida con EXACTAMENTE el formato de track.py:
  tracks/<stem>.parquet  -> frame, track_id, cls (COCO), conf, x1, y1, x2, y2, clase, t, video
  crops/<stem>/<id>_f<frame>.jpg -> mejor recorte de cada track con >= 8 cuadros
Uso: .venv/bin/python track_ens.py <video.mp4> --out runs/20230908_v3 --day 20230908
"""
import argparse
import queue
import threading
import time
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from ultralytics.trackers.bot_sort import BOTSORT
from ultralytics.utils import YAML, IterableSimpleNamespace

from ens_common import CFG, CLASES, FAMILIA, fuse
from track import COCO_KEEP, MIN_FRAMES_CROP, start_time

C2COCO = {v: k for k, v in COCO_KEEP.items()}  # nombre -> id COCO
CLS6_COCO = np.array([C2COCO[c] for c in CLASES])


class Dets:
    """Objeto tipo Boxes (numpy) que aceptan los trackers de ultralytics."""

    def __init__(self, a):
        self.a = a  # (n, 6) x1 y1 x2 y2 conf cls_coco

    def __len__(self):
        return len(self.a)

    def __getitem__(self, i):
        return Dets(self.a[i])

    @property
    def xyxy(self):
        return self.a[:, :4]

    @property
    def xywh(self):
        x1, y1, x2, y2 = self.a[:, :4].T
        return np.c_[(x1 + x2) / 2, (y1 + y2) / 2, x2 - x1, y2 - y1]

    @property
    def conf(self):
        return self.a[:, 4]

    @property
    def cls(self):
        return self.a[:, 5]


def load(path):
    z = np.load(path)
    d = z["d"]
    order = np.argsort(d[:, 0], kind="stable")
    d = d[order]
    fr = d[:, 0].astype(int)
    starts = np.searchsorted(fr, np.arange(int(z["frames"]) + 1))
    return d[:, 1:], starts, int(z["frames"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--day", required=True, help="YYYYMMDD")
    ap.add_argument("--tracker", default=str(Path(__file__).with_name("ens_botsort.yaml")))
    ap.add_argument("--fuentes", default="0,1,2", help="0=YOLO completo, 1=mosaico, 2=RF-DETR")
    ap.add_argument("--solo-min", help="umbral para cajas de una sola fuente, p. ej. 0.2,1,1 (ablación)")
    ap.add_argument("--det", type=Path, help="carpeta con det_yolo/ y det_rf/ (por defecto --out)")
    a = ap.parse_args()
    cfg_f = dict(CFG)
    if a.solo_min:
        cfg_f["solo_min"] = tuple(float(v) for v in a.solo_min.split(","))
        cfg_f["fused_min"] = min(cfg_f["fused_min"], min(cfg_f["solo_min"]))
    stem = a.video.stem.split("[")[0]
    dst = a.out / "tracks" / f"{stem}.parquet"
    if dst.exists():
        print(stem, "ya existe")
        return
    t_start = time.time()
    (a.out / "tracks").mkdir(parents=True, exist_ok=True)
    crop_dir = a.out / "crops" / stem
    crop_dir.mkdir(parents=True, exist_ok=True)
    srcs = tuple(int(s) for s in a.fuentes.split(","))

    det_dir = a.det or a.out
    Y, ys, ny = load(det_dir / "det_yolo" / f"{stem}.npz")
    R, rs, nr = load(det_dir / "det_rf" / f"{stem}.npz")
    cap = cv2.VideoCapture(str(a.video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 20.0
    cap.release()
    t0 = start_time(a.video, a.day)
    cfg = IterableSimpleNamespace(**YAML.load(a.tracker))
    # un tracker por familia de clase (4 ruedas / dos ruedas / persona): sin ReID, el emparejamiento por IoU de
    # ultralytics no mira la clase y la caja del conductor (persona) se confunde con la de su moto
    trackers = [BOTSORT(args=cfg) for _ in range(3)]
    gid = {}  # (familia, id local) -> id global

    q = queue.Queue(maxsize=64)

    def reader():
        c = cv2.VideoCapture(str(a.video))
        while True:
            ok, im = c.read()
            if not ok:
                break
            q.put(im)
        q.put(None)

    threading.Thread(target=reader, daemon=True).start()
    rows, best, nframes = [], {}, {}
    nfus = []
    f = -1
    while True:
        img = q.get()
        if img is None:
            break
        f += 1
        raw = np.concatenate([Y[ys[f]:ys[f + 1]] if f < ny else np.zeros((0, 7), np.float32),
                              R[rs[f]:rs[f + 1]] if f < nr else np.zeros((0, 7), np.float32)])
        fu = fuse(raw, srcs=srcs, **cfg_f)
        nfus.append(len(fu))
        det = np.c_[fu[:, :5], CLS6_COCO[fu[:, 5].astype(int)]].astype(np.float32)
        fam = FAMILIA[fu[:, 5].astype(int)]
        out = []
        for k in range(3):
            for r in trackers[k].update(Dets(det[fam == k]), img):
                r = r.copy()
                r[4] = gid.setdefault((k, int(r[4])), len(gid) + 1)
                out.append(r)
        if not len(out):
            continue
        H, W = img.shape[:2]
        for x1, y1, x2, y2, tid, p, c, _ in out:
            tid, c = int(tid), int(c)
            x1, y1, x2, y2 = max(0.0, x1), max(0.0, y1), min(float(W), x2), min(float(H), y2)
            x1, y1, x2, y2 = float(x1), float(y1), float(x2), float(y2)
            rows.append((f, tid, c, float(p), x1, y1, x2, y2))
            nframes[tid] = nframes.get(tid, 0) + 1
            score = (x2 - x1) * (y2 - y1) * p
            if score > best.get(tid, (0,))[0]:
                pw, ph = 0.15 * (x2 - x1), 0.15 * (y2 - y1)
                X1, Y1 = max(0, int(x1 - pw)), max(0, int(y1 - ph))
                X2, Y2 = min(W, int(x2 + pw)), min(H, int(y2 + ph))
                best[tid] = (score, img[Y1:Y2, X1:X2].copy(), f)

    df = pd.DataFrame(rows, columns=["frame", "track_id", "cls", "conf", "x1", "y1", "x2", "y2"])
    df["clase"] = df["cls"].map(COCO_KEEP)
    df["t"] = [t0 + timedelta(seconds=fr / fps) for fr in df["frame"]]
    df["video"] = stem
    tmp = dst.with_suffix(".tmp")
    for tid, (_, crop, fr) in best.items():
        if nframes[tid] >= MIN_FRAMES_CROP and crop.size:
            cv2.imwrite(str(crop_dir / f"{tid}_f{fr}.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
    df.to_parquet(tmp, index=False)
    tmp.rename(dst)
    print(f"{stem}: {f + 1} frames, {df.track_id.nunique()} tracks, {np.mean(nfus):.1f} cajas fusionadas/cuadro, "
          f"{time.time() - t_start:.0f} s", flush=True)


if __name__ == "__main__":
    main()
