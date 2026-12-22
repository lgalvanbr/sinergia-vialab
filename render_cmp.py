"""Video comparativo de un detector sobre el clip, resaltando lo que el detector actual (YOLO11x) no encuentra.

Uso: render_cmp.py <modelo> <out.mp4> [--base yolo11x]
Lee bench/clip/<modelo>.json (si el modelo no corrió en todos los cuadros, mantiene su último resultado).
"""
import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from matplotlib.path import Path as MPath

COL = {"persona": (80, 220, 80), "bicicleta": (255, 220, 0), "carro": (214, 120, 42), "moto": (52, 104, 235),
       "bus": (0, 161, 237), "camion": (164, 123, 232), "patineta": (214, 80, 98), "triciclo": (0, 200, 200)}
NOMBRE = {"yolo11x": "YOLO11x (actual)", "yolo26x": "YOLO26x", "locateanything": "NVIDIA LocateAnything-3B",
          "rfdetr_large": "RF-DETR Large", "yolo11x_mosaico": "YOLO11x + mosaico"}
HL = (255, 0, 255)


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("modelo")
    ap.add_argument("out", type=Path)
    ap.add_argument("--base", default="yolo11x")
    a = ap.parse_args()
    B = Path(__file__).with_name("bench")
    D = json.load(open(B / "clip" / f"{a.modelo}.json"))
    base = json.load(open(B / "clip" / f"{a.base}.json"))["cajas"]
    bench = {}
    p = B / f"det_{a.modelo}.json"
    if p.exists():
        bench = json.load(open(p))
    ms = bench.get("tiempo_ms")
    sc = json.loads((Path(__file__).with_name("scenes") / "20230908_v2.json").read_text())
    roi = MPath(sc["roi"])
    shade = np.zeros((720, 1280), np.uint8)
    cv2.fillPoly(shade, [np.array(sc["roi"], np.int32)], 255)

    src = next(Path("/datos/20230908").glob(D["video"].split("[")[0] + "[[]*.mp4"))
    cap = cv2.VideoCapture(str(src))
    cap.set(cv2.CAP_PROP_POS_FRAMES, D["f0"])
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1280x720",
                           "-r", str(D["fps"]), "-i", "-", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "27",
                           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(a.out)], stdin=subprocess.PIPE)
    last, extra_tot, n_frames_model = [], 0, 0
    for i in range(D["n"]):
        ok, im = cap.read()
        if not ok:
            break
        f = D["f0"] + i
        cur = D["cajas"].get(str(f))
        if cur is not None:
            last = cur
            n_frames_model += 1
        boxes = [b for b in last if roi.contains_point(((b[0] + b[2]) / 2, b[3]))]
        bb = [b for b in base.get(str(f), []) if roi.contains_point(((b[0] + b[2]) / 2, b[3]))]
        im[shade == 0] = (im[shade == 0] * 0.5).astype(np.uint8)
        extra = 0
        for b in boxes:
            nuevo = a.modelo != a.base and not any(iou(b, o) >= 0.3 for o in bb)
            c = HL if nuevo else COL.get(b[4], (255, 255, 255))
            cv2.rectangle(im, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), c, 3 if nuevo else 2)
            lab = ("+ " if nuevo else "") + b[4]
            cv2.putText(im, lab, (int(b[0]), int(b[1]) - 4), 0, 0.45, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(im, lab, (int(b[0]), int(b[1]) - 4), 0, 0.45, c, 1, cv2.LINE_AA)
            extra += nuevo
        if cur is not None:
            extra_tot += extra
        cv2.rectangle(im, (0, 0), (1280, 44), (20, 20, 20), -1)
        hdr = f"{NOMBRE.get(a.modelo, a.modelo)}   {len(boxes)} objetos en zona"
        if ms:
            hdr += f"   {ms / 1000:.2f} s/cuadro" if ms >= 1000 else f"   {ms:.0f} ms/cuadro"
        cv2.putText(im, hdr, (12, 29), 0, 0.75, (255, 255, 255), 2, cv2.LINE_AA)
        if a.modelo != a.base:
            cv2.putText(im, f"magenta = no lo vio YOLO11x  (acum. {extra_tot})", (800, 29), 0, 0.55, HL, 2, cv2.LINE_AA)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    ff.wait()
    print("ok", a.out, "cuadros con resultado del modelo:", n_frames_model)


if __name__ == "__main__":
    main()
