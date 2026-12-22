"""Exporta los datos del hub (hub/data.json) a partir de analysis/ y tracks/."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analyze import in_roi

CATS = ["carro", "moto", "moto_electrica", "bus", "camion", "bicicleta", "patineta", "otro"]
CAT_MAP = {"carro": "carro", "carro_particular": "carro", "taxi": "carro", "camioneta_suv": "carro",
           "moto": "moto", "moto_combustion": "moto", "moto_electrica": "moto_electrica",
           "bus": "bus", "bus_sitp": "bus", "bus_transmilenio": "bus", "buseta_o_microbus": "bus",
           "camion": "camion", "ciclista": "bicicleta", "bicicleta": "bicicleta", "bicicleta_electrica": "bicicleta",
           "patineta_electrica": "patineta", "patineta_o_skate": "patineta"}
ZONES = ["cercana", "central", "lejana"]
SENT = ["hacia_camara", "alejandose"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path, help="carpeta del hub (por defecto <run>/hub)")
    a = ap.parse_args()
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    t0 = act.t_ini.min().floor("min")
    sec = lambda s: ((s - t0).dt.total_seconds()).round(2)

    c = act[act.contable].copy()
    c["cat"] = c.clase_final.map(CAT_MAP).fillna("otro")
    ev = np.c_[sec(c.t_cruce), c.calzada.map(ZONES.index), c.sentido.map(SENT.index),
               c.cat.map(CATS.index), c.vel_kmh.round(1).fillna(-1)]
    ped = act[(act.clase_final == "peaton") & (act.n >= 20)]

    sc = json.loads((a.run / "scene.json").read_text())
    df = pd.concat([pd.read_parquet(p, columns=["t", "clase", "x1", "x2", "y2"])
                    for p in sorted((a.run / "tracks").glob("*.parquet"))])
    df = df[df.clase.isin(["carro", "moto", "bus", "camion", "bicicleta"])]
    df = df[in_roi(df, sc)]
    # zona con la misma regla que analyze.py
    gx, gy = ((df.x1 + df.x2) / 2).values, df.y2.values
    above = sum((gy < np.interp(gx, *np.array(s["pts"]).T)).astype(int) for s in sc["separators"])
    df["z"] = above
    dens = (df.assign(s=sec(df.t).astype(int)).groupby(["s", "z", "t"]).size()
            .groupby(["s", "z"]).mean().unstack(fill_value=0).reindex(columns=range(3), fill_value=0))
    full = pd.RangeIndex(0, int(dens.index.max()) + 1)
    dens = dens.reindex(full).fillna(0).round(2)

    marcas = (c[c.vlm_marca.notna() & ~c.vlm_marca.isin(["desconocida", "Desconocida"])]
              .groupby(["cat", "vlm_marca"]).size().rename("n").reset_index()
              .sort_values("n", ascending=False).head(40))
    finas = act[act.contable].groupby(act.clase_final).size().sort_values(ascending=False)

    data = {"t0": t0.isoformat(), "cats": CATS, "zones": ZONES, "sentidos": SENT,
            "videos": [{"file": "dia_completo.mp4", "step": 1}, {"file": "timelapse_x10.mp4", "step": 10}],
            "events": ev.tolist(), "peatones": sec(ped.t_ini).tolist(),
            "density": dens.values.T.tolist(),
            "marcas": marcas.to_dict("records"), "clases_finas": finas.to_dict(),
            "n_vlm": int(act.vlm_clase.notna().sum())}
    out = (a.out or a.run / "hub") / "data.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(out, f"{len(ev)} eventos, {len(ped)} peatones, {len(dens)} s de densidad")


if __name__ == "__main__":
    main()
