"""Traslada a una corrida nueva (v3) todo lo que está indexado por track_id de la corrida vieja (v2).

Emparejamiento: para cada track viejo se toman sus cuadros (uno de cada 5) y, en cada uno, el track nuevo con
mayor IoU (>= 0,5). Gana el track nuevo con más votos si cubre al menos 3 cuadros y el 30 % de los muestreados.
Varios tracks viejos (fragmentos) pueden caer en el mismo track nuevo.

Traslada: decisiones humanas de casos borde (hub/revision/validaciones.json -> <nuevo>/validaciones_v3.json),
fichas del VLM (ficha/), clases finas del VLM (vlm/) y clasificador de buses (buses/predicciones.csv).
Salida adicional: <nuevo>/migracion/mapa_tracks.csv y resumen.json. No modifica la corrida vieja ni el sitio.
Uso: migrar_v3.py runs/20230908_v2 runs/20230908_v3 --validaciones resultados/hub/revision/validaciones.json
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd


def iou_mat(a, b):
    ix = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = ix * iy
    ar = lambda m: (m[:, 2] - m[:, 0]) * (m[:, 3] - m[:, 1])  # noqa: E731
    return inter / (ar(a)[:, None] + ar(b)[None, :] - inter + 1e-9)


def mapa_video(old_t, new_t, paso=5):
    old_t = old_t[old_t.frame % paso == 0]
    nb = {f: g for f, g in new_t[new_t.frame % paso == 0].groupby("frame")}
    votos, n = {}, Counter()
    for f, g in old_t.groupby("frame"):
        n.update(g.track_id.tolist())
        h = nb.get(f)
        if h is None:
            continue
        m = iou_mat(g[["x1", "y1", "x2", "y2"]].values, h[["x1", "y1", "x2", "y2"]].values)
        j = m.argmax(1)
        ok = m[np.arange(len(g)), j] >= 0.5
        for tid, nid in zip(g.track_id.values[ok], h.track_id.values[j[ok]]):
            votos.setdefault(int(tid), Counter())[int(nid)] += 1
    out = {}
    for tid, c in votos.items():
        nid, k = c.most_common(1)[0]
        if k >= 3 and k >= 0.3 * n[tid]:
            out[tid] = (nid, k, n[tid])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("viejo", type=Path)
    ap.add_argument("nuevo", type=Path)
    ap.add_argument("--validaciones", type=Path, required=True)
    a = ap.parse_args()
    mig = a.nuevo / "migracion"
    mig.mkdir(exist_ok=True)
    M, filas = {}, []
    for f in sorted((a.viejo / "tracks").glob("*.parquet")):
        nf = a.nuevo / "tracks" / f.name
        if not nf.exists():
            continue
        cols = ["frame", "track_id", "x1", "y1", "x2", "y2"]
        m = mapa_video(pd.read_parquet(f, columns=cols), pd.read_parquet(nf, columns=cols))
        for tid, (nid, k, n) in m.items():
            M[(f.stem, tid)] = nid
            filas.append({"video": f.stem, "track_v2": tid, "track_v3": nid, "votos": k, "cuadros_muestreados": n})
    pd.DataFrame(filas).to_csv(mig / "mapa_tracks.csv", index=False)
    R = {"tracks_emparejados": len(M)}

    # decisiones humanas
    val = json.loads(a.validaciones.read_text())
    nv, perdidas = {}, []
    for k, d in val.items():
        v, t = k.split("|")
        nid = M.get((v, int(t)))
        if nid is None:
            perdidas.append(k)
            continue
        nv[f"{v}|{nid}"] = {**d, "clave_v2": k}
    (a.nuevo / "validaciones_v3.json").write_text(json.dumps(nv, ensure_ascii=False, indent=1))
    R["validaciones"] = {"v2": len(val), "trasladadas": len(nv), "sin_pareja": perdidas}

    # jsonl por video (ficha, vlm): cambiar track_id y conservar el viejo
    for sub in ("ficha", "vlm"):
        src = a.viejo / sub
        if not src.exists():
            continue
        dst = a.nuevo / sub
        dst.mkdir(exist_ok=True)
        tot = ok = 0
        for f in sorted(src.glob("*.jsonl")):
            recs = []
            for r in map(json.loads, f.open()):
                tot += 1
                if "error" in r:
                    continue
                nid = M.get((r["video"] if "video" in r else f.stem, int(r["track_id"])))
                if nid is not None:
                    ok += 1
                    recs.append({**r, "track_id": nid, "track_id_v2": r["track_id"]})
            (dst / f.name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs))
        R[sub] = {"v2": tot, "trasladadas": ok}

    # clasificador de buses
    pb = a.viejo / "buses" / "predicciones.csv"
    if pb.exists():
        p = pd.read_csv(pb)
        p["track_id_v2"] = p.track_id
        p["track_id"] = [M.get((v, int(t))) for v, t in zip(p.video, p.track_id)]
        p = p[p.track_id.notna()].astype({"track_id": int}).sort_values("confianza", ascending=False).drop_duplicates(["video", "track_id"])
        (a.nuevo / "buses").mkdir(exist_ok=True)
        p.to_csv(a.nuevo / "buses" / "predicciones.csv", index=False)
        R["buses"] = {"v2": int(len(pd.read_csv(pb))), "trasladadas": int(len(p))}
    (mig / "resumen.json").write_text(json.dumps(R, ensure_ascii=False, indent=1))
    print(json.dumps({k: (v if k != "validaciones" else {**v, "sin_pareja": len(v["sin_pareja"])}) for k, v in R.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
