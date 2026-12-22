"""Cajas del seguimiento por segmento de 5 min, para el conteo por clic de la página de evaluadores.

El navegador cruza cada clic con la caja que contiene el punto en ese instante y así detecta si la persona
ya contó ese mismo actor (anti-doble conteo). Los fragmentos unidos en el análisis comparten el id de su
representante (columna 'rep' de actores.parquet). Las cajas no se muestran al evaluador (no sesgan el conteo).
Salida: resultados/evaluacion/cajas/seg_HHMM.json = {"fps", "paso", "f": {cuadro: [[id, x1, y1, x2, y2, clase], ...]}}
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from analyze import mark_riders

CLASES = {"carro": 0, "moto": 1, "bus": 2, "camion": 3, "bicicleta": 4, "persona": 5}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path, default=Path("/datos/20230908/resultados/evaluacion/cajas"))
    ap.add_argument("--paso", type=int, default=4, help="cada cuántos cuadros (20 fps -> 4 = 5 por segundo)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    rep = {(r.video, r.track_id): int(str(r.rep).split("|")[-1]) if pd.notna(r.rep) else int(r.track_id) for r in act.itertuples()}
    for f in sorted((a.run / "tracks").glob("*.parquet")):
        t = pd.read_parquet(f)
        video = f.stem
        # conductor de moto/bici -> mismo id que su vehículo (un clic sobre la persona cuenta como la moto)
        riders = mark_riders(t.assign(cx=(t.x1 + t.x2) / 2))
        montado = {tid: int(v) for (_, tid), v in riders.veh.items()}
        cls_tid = t.groupby("track_id").clase.first()
        t = t[(t.frame % a.paso == 0) & t.clase.isin(list(CLASES))]
        base = [montado.get(k, k) for k in t.track_id]
        t = t.assign(id=[rep.get((video, k), k) for k in base],
                     c=[CLASES.get(cls_tid.get(b), CLASES[c]) if b != k else CLASES[c] for b, k, c in zip(base, t.track_id, t.clase)])
        out = {}
        for fr, g in t.groupby("frame"):
            out[int(fr)] = [[int(i), int(x1), int(y1), int(x2), int(y2), int(c)]
                            for i, x1, y1, x2, y2, c in zip(g.id, g.x1, g.y1, g.x2, g.y2, g.c)]
        seg = "seg_" + video[:5].replace(".", "")
        (a.out / f"{seg}.json").write_text(json.dumps({"fps": 20, "paso": a.paso, "clases": list(CLASES), "f": out},
                                                     separators=(",", ":")))
    print(f"{len(list(a.out.glob('*.json')))} segmentos -> {a.out}")


if __name__ == "__main__":
    main()
