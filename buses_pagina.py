"""Paso 5: datos de la galería de buses para el sitio (resultados/buses/).

- Copia recortes reducidos (ancho máx. 320 px) a resultados/buses/recortes/<video>/<track>_<k>.jpg
- Escribe resultados/buses/datos.json (buses + taxonomía + métricas) y copia site/buses/index.html
- Crea resultados/buses/revision/ para que POST /buses/api/validacion guarde las etiquetas humanas (archivo "buses").
"""
import json
import shutil
from pathlib import Path

import cv2
import pandas as pd

RUN = Path("runs/20230908_v2")
BASE = RUN / "buses"
RES = Path("/datos/20230908/resultados/buses")
SITE = Path("site/buses/index.html")


def nz(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    return v


def main():
    (RES / "revision").mkdir(parents=True, exist_ok=True)
    pr = pd.read_csv(BASE / "predicciones.csv")
    et = pd.read_parquet(BASE / "etiquetas_debiles.parquet").set_index("key")
    tax = json.load(open(BASE / "taxonomia.json"))
    met = {}
    for tag in ("modelo_servicio", "modelo_servicio_oro", "modelo_fino"):
        f = BASE / tag / "metricas.json"
        if f.exists():
            met[tag] = json.load(open(f))
    fino = {}
    f = BASE / "modelo_fino" / "pred_todos.parquet"
    if f.exists():
        fino = pd.read_parquet(f).set_index("key")[["pred", "conf"]].to_dict("index")
    buses = []
    for r in pr.itertuples():
        key = f"{r.video}_{r.track_id}"
        imgs = []
        for p in sorted((BASE / "crops" / r.video).glob(f"{r.track_id}_*.jpg")):
            dst = RES / "recortes" / r.video / p.name
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                im = cv2.imread(str(p))
                h, w = im.shape[:2]
                if w > 320:
                    im = cv2.resize(im, (320, int(h * 320 / w)), interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(dst), im, [cv2.IMWRITE_JPEG_QUALITY, 85])
            imgs.append(f"recortes/{r.video}/{p.name}")
        e = et.loc[key]
        fi = fino.get(key, {})
        buses.append(dict(
            key=key, video=r.video, track=int(r.track_id), contado=bool(r.contable), calzada=nz(r.calzada),
            sentido=nz(r.sentido), t=nz(str(r.t_cruce)[11:19]) if isinstance(r.t_cruce, str) else None,
            clase=r.clase, conf=round(float(r.confianza), 3), fuente=r.fuente,
            debil=r.clase_debil, conf_debil=float(r.conf_debil), regla=e.regla,
            modelo=nz(r.pred_modelo), conf_modelo=nz(r.conf_modelo), oof=nz(r.pred_oof),
            color1=nz(r.color_1), color2=nz(r.color_2), forma=nz(r.forma),
            largo=None if pd.isna(r.long_est_m) else round(float(r.long_est_m), 1),
            electrico=bool(r.electrico_candidato),
            ficha=None if pd.isna(r.f_tipo) else dict(tipo=r.f_tipo, marca=nz(r.f_marca), modelo=nz(r.f_modelo),
                                                     comb=nz(r.f_combustible)),
            fino=fi.get("pred"), conf_fino=round(fi["conf"], 3) if fi else None,
            imgs=imgs))
    json.dump(dict(taxonomia=tax["taxonomia"], catalogo=tax["catalogo_flota"], metricas=met, buses=buses),
              open(RES / "datos.json", "w"), ensure_ascii=False, separators=(",", ":"))
    shutil.copy(SITE, RES / "index.html")
    print(len(buses), "buses ->", RES)


if __name__ == "__main__":
    main()
