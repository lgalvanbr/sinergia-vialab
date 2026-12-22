"""Datos del Hub 2.0 (flota, emisiones, cinemática, galería) -> <hub2>/data2.json + miniaturas."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

POL = ["NOx", "PM2.5", "CO", "NMVOC", "CO2"]


def grupo(r):
    if r.clase_yolo == "bus":
        return "bus_electrico" if r.get("categoria") == "cero_escape" else "bus"
    if r.clase_yolo == "moto":
        return "moto_electrica" if r.get("categoria") == "cero_escape" else "moto"
    return r.clase_yolo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    out = a.out
    (out / "img").mkdir(parents=True, exist_ok=True)
    an = a.run / "analysis"
    e = pd.read_parquet(an / "emisiones_vehiculos.parquet")
    act = pd.read_parquet(an / "actores.parquet")
    t0 = act.t_ini.min().floor("min")
    e["grupo"] = [grupo(r) for _, r in e.iterrows()]
    e["s"] = (e.t_cruce - t0).dt.total_seconds().round(1)
    e["anio"] = e[["anio_min", "anio_max"]].mean(axis=1).round() if "anio_min" in e else np.nan

    # miniaturas (solo vehículos con ficha): 1er recorte, lado mayor 160 px
    imgs = {}
    for r in e[e.ficha].itertuples():
        src = next(iter(sorted((a.run / "crops_multi" / r.video).glob(f"{r.track_id}_*.jpg"))), None)
        if src is None:
            continue
        name = f"{r.video}_{r.track_id}.jpg"
        dst = out / "img" / name
        if not dst.exists():
            im = cv2.imread(str(src))
            s = 160 / max(im.shape[:2])
            cv2.imwrite(str(dst), cv2.resize(im, None, fx=min(1, s), fy=min(1, s), interpolation=cv2.INTER_AREA),
                        [cv2.IMWRITE_JPEG_QUALITY, 82])
        imgs[(r.video, r.track_id)] = f"img/{name}"

    cols = ["s", "calzada", "sentido", "clase_yolo", "grupo", "tipo", "combustible", "marca", "modelo", "anio",
            "norma_vlm", "categoria", "tecnologia", "origen_norma", "vel_kmh", "imputado", "ficha"] + POL
    for c in cols:
        if c not in e:
            e[c] = np.nan
    veh = []
    for r in e.itertuples():
        d = {c: getattr(r, c.replace(".", "_")) if c != "PM2.5" else getattr(r, "_" + str(e.columns.get_loc("PM2.5") + 1))
             for c in cols}
        d = {k: (None if (isinstance(v, float) and np.isnan(v)) else (v.item() if hasattr(v, "item") else v)) for k, v in d.items()}
        d["img"] = imgs.get((r.video, r.track_id))
        veh.append(d)

    # cinemática: opMode por clase y VSP
    k1 = pd.read_parquet(an / "cinematica_1s.parquet")
    k1 = k1[k1.clase_yolo.isin(["carro", "moto", "bus", "camion"])]
    opm = (k1.groupby(["clase_yolo", "opmode"]).size().unstack(fill_value=0))
    vsp_bins = np.arange(-20, 42, 2)
    vh = {c: np.histogram(g.vsp_kwt.clip(-20, 40), bins=vsp_bins)[0].tolist() for c, g in k1.groupby("clase_yolo")}
    ks = pd.read_parquet(an / "cinematica.parquet").merge(act[["video", "track_id", "clase_yolo"]], on=["video", "track_id"])
    ral = ks.groupby("clase_yolo").frac_ralenti.mean().round(3).to_dict()

    meta = json.loads((Path(__file__).with_name("ref") / "factores_emision_eea2023.json").read_text())
    data = {"t0": t0.isoformat(), "dur_s": int((act.t_fin.max() - t0).total_seconds()), "pol": POL,
            "ef_fuente": meta["fuente"], "ef_url": meta["url"], "vehiculos": veh,
            "opmode": {c: {int(k): int(v) for k, v in row.items() if v} for c, row in opm.iterrows()},
            "vsp_bins": vsp_bins.tolist(), "vsp_hist": vh, "ralenti": ral,
            "n_ficha": int(e.ficha.sum()), "n_veh": len(e)}
    (out / "data2.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(veh)} vehículos ({data['n_ficha']} con ficha), {len(imgs)} miniaturas -> {out}")


if __name__ == "__main__":
    main()
