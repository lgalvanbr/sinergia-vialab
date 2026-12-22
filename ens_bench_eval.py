# COPIA de bench_eval.py con el ensamble agregado; escribe en runs/20230908_v3 y no publica en resultados.
"""Compara detectores sobre los cuadros de prueba: qué encuentra cada uno y qué se le escapa.

1. Une las cajas de todos los modelos que caen sobre el mismo objeto (IoU >= 0.45, sin importar la clase).
2. Objeto con >= 2 modelos = real por consenso. Objeto con 1 solo modelo = pendiente de revisión humana
   (hub/revision/detecciones.json: 'real' | 'falso' | 'no_se'). Con revisión, mandan las decisiones humanas.
3. Recall de cada modelo = objetos reales que encontró / objetos reales; por clase y por zona (cercana/lejana).
Solo cuenta lo que tiene su punto de apoyo dentro de la zona de recolección de la escena.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as MPath

B = Path(__file__).with_name("bench")
OUTD = Path(__file__).parent / "runs/20230908_v3"
MODELOS = ["yolo11x", "yolo26x", "rfdetr_large", "yolo11x_mosaico", "locateanything", "ensamble"]
sc = json.loads((Path(__file__).with_name("scenes") / "20230908_v2.json").read_text())
roi = MPath(sc["roi"])
cerca = MPath(sc["zona_medicion"])  # desde la línea lejana hacia la cámara
hum_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
hum = json.loads(hum_path.read_text()) if hum_path and hum_path.exists() else {}

det = {m: json.load(open(B / f"det_{m}.json")) for m in MODELOS if (B / f"det_{m}.json").exists()}
meta = json.load(open(B / "frames.json"))


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


objs = []
for m in meta:
    img = m["img"]
    grupos = []  # cada grupo: {modelo: caja}
    for mod, d in det.items():
        for bx in d["cajas"].get(img, []):
            gx, gy = (bx[0] + bx[2]) / 2, bx[3]
            if not roi.contains_point((gx, gy)) or bx[4] in ("?",):
                continue
            best, bi = 0, None
            for k, g in enumerate(grupos):
                if mod in g:
                    continue
                v = max(iou(bx, o) for o in g.values())
                if v > best:
                    best, bi = v, k
            if best >= 0.45:
                grupos[bi][mod] = bx
            else:
                grupos.append({mod: bx})
    for k, g in enumerate(grupos):
        ref = next(iter(g.values()))
        clases = pd.Series([b[4] for b in g.values()]).value_counts()
        x1, y1, x2, y2 = np.median([b[:4] for b in g.values()], axis=0)
        objs.append({"img": img, "obj": f"{img}#{k}", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "clase": clases.index[0],
                     "n_modelos": len(g), "zona": "cercana" if cerca.contains_point(((x1 + x2) / 2, y2)) else "lejana",
                     "area": (x2 - x1) * (y2 - y1), **{mod: (mod in g) for mod in det}})
O = pd.DataFrame(objs)
O["revision"] = O.obj.map(lambda k: hum.get(k, {}).get("estado"))
O["real"] = np.where(O.revision.notna(), O.revision == "real", O.n_modelos >= 2)
O["pendiente"] = (O.n_modelos == 1) & O.revision.isna()
O.to_csv(OUTD / "objetos_con_ensamble.csv", index=False)

R = O[O.real]
rows = []
for mod in det:
    def rec(df):
        return round(100 * df[mod].mean(), 1) if len(df) else None
    fp = O[(O.n_modelos == 1) & O[mod] & (O.revision == "falso")]
    sing = O[(O.n_modelos == 1) & O[mod]]
    rows.append({"modelo": mod, "ms_por_cuadro": det[mod]["tiempo_ms"], "recall_total_%": rec(R),
                 "recall_motos_%": rec(R[R.clase == "moto"]), "recall_personas_%": rec(R[R.clase == "persona"]),
                 "recall_carros_%": rec(R[R.clase == "carro"]), "recall_bus_camion_%": rec(R[R.clase.isin(["bus", "camion"])]),
                 "recall_cercana_%": rec(R[R.zona == "cercana"]), "recall_lejana_%": rec(R[R.zona == "lejana"]),
                 "recall_pequenos_%": rec(R[R.area < 40 * 40]),
                 "hallazgos_unicos": len(sing), "unicos_falsos_revisados": len(fp)})
T = pd.DataFrame(rows).sort_values("recall_total_%", ascending=False)
T.to_csv(OUTD / "comparacion_con_ensamble.csv", index=False)
json.dump({"cuadros": len(meta), "reales": int(len(R)), "pendientes": int(O.pendiente.sum()), "modelos": list(det)},
          open(OUTD / "comparacion_meta_con_ensamble.json", "w"))
pub = Path("/nonexistent_no_publicar")
if pub.exists():
    import shutil
    for f in ("comparacion.csv", "comparacion_meta.json"):
        shutil.copy(B / f, pub / f)
print(f"objetos en zona: {len(O)} | reales (consenso o revisados): {len(R)} | pendientes de revisión: {int(O.pendiente.sum())}")
print(T.to_string(index=False))
