"""Traslada clasificaciones VLM de una corrida anterior a los IDs de una corrida nueva.

Cada recorte viejo se llama <track>_f<frame>.jpg: se toma la caja vieja en ese cuadro y se asigna
al track nuevo con mayor IoU en el mismo cuadro (IoU >= 0.5).
"""
import json
import sys
from pathlib import Path

import pandas as pd

OLD, NEW = Path(sys.argv[1]), Path(sys.argv[2])
(NEW / "vlm").mkdir(exist_ok=True)


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


tot = ok = 0
for f in sorted((OLD / "vlm").glob("*.jsonl")):
    video = f.stem
    newp = NEW / "tracks" / f"{video}.parquet"
    if not newp.exists():
        continue
    old_t = pd.read_parquet(OLD / "tracks" / f"{video}.parquet").set_index(["track_id", "frame"])
    new_t = pd.read_parquet(newp)
    new_by_f = dict(tuple(new_t.groupby("frame")))
    out = []
    for rec in map(json.loads, f.open()):
        tot += 1
        fr = int(rec["crop"].split("_f")[1].split(".")[0])
        try:
            ob = old_t.loc[(rec["track_id"], fr), ["x1", "y1", "x2", "y2"]].values
        except KeyError:
            continue
        cand = new_by_f.get(fr)
        if cand is None:
            continue
        scores = [(iou(ob, r[["x1", "y1", "x2", "y2"]].values), r.track_id) for _, r in cand.iterrows()]
        best = max(scores)
        if best[0] >= 0.5:
            ok += 1
            out.append({**rec, "track_id": int(best[1]), "track_id_v1": rec["track_id"]})
    with (NEW / "vlm" / f"{video}.jsonl").open("a") as fo:
        for r in out:
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"trasladadas {ok}/{tot} clasificaciones")
