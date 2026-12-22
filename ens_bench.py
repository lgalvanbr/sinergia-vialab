"""Ajuste y evaluación de la fusión en los 308 cuadros de bench.

La referencia se construye SOLO con los modelos originales (bench/det_*.json de bench_eval.py, sin el
ensamble, para no inflar el consenso): objeto real = visto por >=2 modelos. El ensamble se empareja contra
esos objetos (IoU >= 0.45, sin importar la clase). Se reporta recall y las cajas del ensamble que no son
objeto real: 'pendiente' (coincide con un objeto de un solo modelo, sin revisar) o 'nuevo' (no lo vio nadie).
Uso: ens_bench.py [--sweep] [--write cfg]   (escribe bench/det_ensamble.json con la config final)
"""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as MPath

from ens_common import CFG, CLASES, fuse

V = Path(__file__).parent
B = V / "bench"
RAW = V / "runs/20230908_v3/bench_raw"
MODELOS = ["yolo11x", "yolo26x", "rfdetr_large", "yolo11x_mosaico", "locateanything"]
sc = json.loads((V / "scenes/20230908_v2.json").read_text())
roi = MPath(sc["roi"])
meta = json.load(open(B / "frames.json"))
raw = {k: json.load(open(RAW / f"{k}.json")) for k in ("yolo", "rf")}
O = pd.read_csv(B / "objetos.csv")  # objetos de bench_eval.py (5 modelos originales)


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


def run(cfg, srcs=(0, 1, 2)):
    out = {}
    for m in meta:
        d = np.array(raw["yolo"]["det"][m["img"]] + raw["rf"]["det"][m["img"]], np.float32).reshape(-1, 7)
        f = fuse(d, srcs=srcs, **cfg)
        out[m["img"]] = [[*map(lambda v: round(float(v), 1), r[:4]), CLASES[int(r[5])], round(float(r[4]), 3)] for r in f]
    return out


# los duplicados de un mismo modelo (p. ej. RF-DETR da 'car' y 'truck' sobre el mismo bus) crean dos
# objetos en objetos.csv; se agrupan los objetos de un cuadro con IoU >= 0.7 en un solo actor físico
O["actor"] = O.obj
for img, g in O.groupby("img"):
    bx = g[["x1", "y1", "x2", "y2"]].values
    lab = list(g.obj)
    for i in range(len(g)):
        for j in range(i):
            if iou(bx[i], bx[j]) >= 0.7:
                old, new = lab[i], lab[j]
                lab = [new if v == old else v for v in lab]
    O.loc[g.index, "actor"] = lab
O["real"] = O.groupby("actor").real.transform("max")
OBJ = {img: g for img, g in O.groupby("img")}


def evaluate(cajas):
    hit = set()
    pend = nuevo = 0
    nuevos = []
    for img, bx in cajas.items():
        g = OBJ.get(img)
        objs = g[["x1", "y1", "x2", "y2"]].values if g is not None else np.zeros((0, 4))
        used = set()
        for b in sorted(bx, key=lambda r: -r[5]):
            if not roi.contains_point(((b[0] + b[2]) / 2, b[3])):
                continue
            best, bi = 0, None
            for k, o in enumerate(objs):
                if k in used:
                    continue
                v = iou(b, o)
                if v > best:
                    best, bi = v, k
            if best >= 0.45:
                used.add(bi)
                r = g.iloc[bi]
                hit.add(r.obj)
                if not r.real:
                    pend += 1
                    nuevos.append((img, b, "pendiente"))
            else:
                nuevo += 1
                nuevos.append((img, b, "nuevo"))
    act_hit = set(O[O.obj.isin(hit)].actor)
    R = O[O.real].drop_duplicates("actor").assign(det=lambda d: d.actor.isin(act_hit))
    rec = lambda d: round(100 * d.det.mean(), 1)  # noqa: E731
    return dict(recall=rec(R), motos=rec(R[R.clase == "moto"]), personas=rec(R[R.clase == "persona"]),
                carros=rec(R[R.clase == "carro"]), bus_cam=rec(R[R.clase.isin(["bus", "camion"])]),
                lejana=rec(R[R.zona == "lejana"]), pequenos=rec(R[R.area < 1600]),
                pendientes=pend, nuevos=nuevo, cajas=sum(len(v) for v in cajas.values())), nuevos


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweep", action="store_true")
    a = ap.parse_args()
    rows = []
    for m in MODELOS:  # detectores individuales del bench original, con el mismo evaluador
        d = json.load(open(B / f"det_{m}.json"))
        rows.append({"cfg": "modelo " + m, "ms": d["tiempo_ms"], **evaluate(d["cajas"])[0]})
    # referencias: cada fuente sola con el mismo umbral que el bench original
    for name, srcs, cfg in [("solo_yolo_full", (0,), dict(CFG, solo_min=(0.25, 1, 1), fused_min=0.25)),
                            ("yolo_full+mosaico", (0, 1), dict(CFG, solo_min=(0.25, 0.25, 1), fused_min=0.25)),
                            ("solo_rf", (2,), dict(CFG, solo_min=(1, 1, 0.25), fused_min=0.25))]:
        rows.append({"cfg": name, **evaluate(run(cfg, srcs))[0]})
    if a.sweep:
        for sm1, sm2, fm, io in itertools.product([0.3, 0.4, 0.5], [0.35, 0.45, 0.55], [0.2, 0.25, 0.3], [0.5, 0.6]):
            cfg = dict(CFG, solo_min=(0.25, sm1, sm2), fused_min=fm, iou=io)
            rows.append({"cfg": f"solo_mos={sm1} solo_rf={sm2} fused={fm} iou={io}", **evaluate(run(cfg))[0]})
    cajas = run(CFG)
    r, nuevos = evaluate(cajas)
    rows.append({"cfg": "FINAL " + json.dumps(CFG), **r})
    T = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    print(T.to_string(index=False))
    T.to_csv(V / "runs/20230908_v3/bench_barrido.csv", index=False)
    json.dump({"modelo": "ensamble", "config": CFG,
               "tiempo_ms": raw["yolo"]["tiempo_ms"] + raw["rf"]["tiempo_ms"], "cajas": cajas},
              open(B / "det_ensamble.json", "w"))
    json.dump(nuevos, open(V / "runs/20230908_v3/bench_nuevos.json", "w"))
