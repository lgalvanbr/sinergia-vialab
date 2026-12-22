"""Paso 2: rasgos interpretables por track de bus (color de carrocería + forma + ficha VLM).

Color: en cada recorte se toma la zona central de la caja (evita esquinas con cielo/árboles/asfalto), se descartan
píxeles oscuros o grises medios (vidrios, llantas, sombras, asfalto) y se agrupan los restantes con k-means (k=4) en
Lab. Cada centro se nombra por tono/saturación/brillo (rojo, naranja, amarillo, verde, azul, morado, blanco, gris).
Las fracciones por nombre se promedian entre los recortes del track. color_1 = color dominante (de la carrocería),
color_2 = segundo color con >= 8 % (p. ej. 'lima': acento amarillo-verde poco saturado del frente de los buses
nuevos, que no cuenta como librea). Reglas anti-vidrio: azul-cian poco saturado (tono < 106 y S < 110) = reflejo del
parabrisas -> gris.

Forma: longitud aparente normalizada por perspectiva (buses_extraer.py) reescalada por calzada para que la mediana
de los buses de tamaño padrón sea 12 m (sesgo de la regla de carros por la altura del bus), y relación de aspecto.

Ficha: última línea sin error de ficha/*.jsonl (modelo de visión qwen): tipo, marca, modelo, combustible, confianzas.

Salida: runs/20230908_v2/buses/rasgos.parquet
"""
import argparse
import glob
import json
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans

COLORES = ["rojo", "naranja", "amarillo", "lima", "verde", "azul", "morado", "blanco", "gris"]


def nombrar(hsv):
    h, s, v = hsv  # OpenCV: h 0-180, s/v 0-255
    if s < 45:
        return "blanco" if v >= 150 else "gris"
    if v < 60:
        return "gris"
    if h < 7 or h >= 165:
        return "rojo"
    if h < 19:
        return "naranja"
    if h < 36:
        # amarillo de librea es muy saturado; el amarillo-verde poco saturado es el acento lima del frente/parachoques
        return "amarillo" if s >= 95 else "lima"
    if h < 88:
        return "verde"
    if h < 132:
        # el parabrisas refleja un azul-cian poco saturado (tono ~95-105): no es carrocería
        return "azul" if (h >= 106 or s >= 110) else "gris"
    return "morado"


def color_recorte(path, rng):
    im = cv2.imread(str(path))
    if im is None:
        return None
    h, w = im.shape[:2]
    # quitar el margen del recorte (6 %) y quedarse con la franja central de la carrocería
    roi = im[int(0.22 * h):int(0.82 * h), int(0.15 * w):int(0.85 * w)]
    roi = cv2.resize(roi, (96, int(96 * roi.shape[0] / max(roi.shape[1], 1)) or 1), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(float)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(float)
    s, v = hsv[:, 1], hsv[:, 2]
    keep = (v >= 55) & ~((s < 45) & (v < 150))  # fuera vidrios/llantas/sombra y asfalto gris
    if keep.sum() < 60:
        return {"frac_util": float(keep.mean())}
    X = lab[keep]
    km = KMeans(4, n_init=2, random_state=0).fit(X)
    out = {c: 0.0 for c in COLORES}
    for k in range(4):
        m = km.labels_ == k
        med = np.median(hsv[keep][m], axis=0)
        out[nombrar(med)] += m.sum() / len(X)
    out["frac_util"] = float(keep.mean())
    return out


def leer_ficha(run):
    rows = {}
    for f in sorted(glob.glob(str(run / "ficha" / "*.jsonl"))):
        for line in open(f):
            d = json.loads(line)
            if "error" in d:
                continue
            rows[(d["video"], d["track_id"])] = d
    f = pd.DataFrame(rows.values())
    f = f[["video", "track_id", "tipo", "servicio", "marca", "modelo", "combustible", "norma_emisiones", "norma",
           "c_tipo", "c_modelo", "c_comb", "conf_tipo", "conf_marca_modelo", "conf_combustible", "pistas"]]
    f["c_tipo"] = f.c_tipo.fillna(f.conf_tipo)
    f["c_modelo"] = f.c_modelo.fillna(f.conf_marca_modelo)
    f["c_comb"] = f.c_comb.fillna(f.conf_combustible)
    f = f.drop(columns=["conf_tipo", "conf_marca_modelo", "conf_combustible"])
    return f.add_prefix("f_").rename(columns={"f_video": "video", "f_track_id": "track_id"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, default=Path("runs/20230908_v2"))
    a = ap.parse_args()
    base = a.run / "buses"
    geo = pd.read_parquet(base / "tracks_bus.parquet")
    rng = np.random.default_rng(0)
    filas = []
    for r in geo.itertuples():
        fr = [c for c in (color_recorte(p, rng) for p in sorted((base / "crops" / r.video).glob(f"{r.track_id}_*.jpg")))
              if c and "rojo" in c]
        d = {"video": r.video, "track_id": r.track_id, "n_color": len(fr)}
        if fr:
            m = pd.DataFrame(fr).mean()
            d.update({f"p_{c}": float(m[c]) for c in COLORES})
            cro = sorted(((m[c], c) for c in COLORES if c not in ("gris", "lima")), reverse=True)
            croma = [(p, c) for p, c in cro if c != "blanco"]
            # dominante: el cromático mayor si cubre >= 25 % de la carrocería útil; si no, blanco/gris
            if croma and croma[0][0] >= 0.25:
                d["color_1"] = croma[0][1]
            elif m["lima"] >= 0.25 and (not croma or croma[0][0] < 0.12):
                d["color_1"] = "amarillo"  # amarillo apagado (sombra/vista frontal)
            elif m["blanco"] >= 0.30:
                d["color_1"] = "blanco"
            elif croma and croma[0][0] >= 0.12:
                d["color_1"] = croma[0][1]
            else:
                d["color_1"] = "gris"
            seg = [c for p, c in cro + [(m["lima"], "lima")] if c != d["color_1"] and p >= 0.08]
            d["color_2"] = seg[0] if seg else ""
        filas.append(d)
    col = pd.DataFrame(filas)
    df = geo.merge(col, on=["video", "track_id"], how="left").merge(leer_ficha(a.run), on=["video", "track_id"], how="left")
    # reescalar longitud por calzada: mediana de buses padrón (ficha sitp/troncal, 7-15 m aparentes) -> 12 m
    for cz in df.calzada.dropna().unique():
        m = (df.calzada == cz) & df.f_tipo.isin(["bus_urbano_sitp", "bus_articulado_transmilenio"]) & df.long_m.between(7, 15)
        k = 12.0 / df.loc[m, "long_m"].median() if m.sum() >= 10 else 12.0 / df.loc[df.long_m.between(7, 15), "long_m"].median()
        df.loc[df.calzada == cz, "long_est_m"] = df.loc[df.calzada == cz, "long_m"] * k
    df.to_parquet(base / "rasgos.parquet")
    print(df.color_1.value_counts(dropna=False).to_dict())
    print(pd.crosstab(df.f_tipo.fillna("(sin ficha)"), df.color_1.fillna("?")))
    print(df.long_est_m.describe())


if __name__ == "__main__":
    main()
