"""Exporta un dataset etiquetado de actores viales de Bogotá para entrenar modelos propios.

Etiqueta por actor con prioridad:  oro = revisión humana  >  plata = IA (ficha técnica o clase fina)  >  bronce = YOLO.
Salida (<out>/):
  recortes/<clase>/<video>_<track>_<k>.jpg   clasificación (formato ImageFolder)
  deteccion_yolo/{images,labels}/ + data.yaml cuadros completos cada --cada-s s con todas las cajas (autoetiquetado)
  etiquetas.csv                               una fila por actor con clase, fuente, confianza y ficha técnica
  meta/                                       escena, validaciones, fichas crudas
"""
import argparse
import json
import shutil
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from analyze import in_roi

CLASES = ["peaton", "conductor", "ciclista", "bicicleta_electrica", "patineta_electrica", "patineta_o_skate",
          "moto_combustion", "moto_electrica", "bicitaxi_o_carga", "carro_particular", "taxi", "camioneta_suv",
          "camioneta_pickup", "van", "buseta", "bus_sitp", "bus_sitp_electrico", "bus_transmilenio", "bus_especial",
          "camion_liviano", "camion_mediano", "camion_pesado", "vendedor_o_carreta", "carro", "moto", "bus", "camion", "otro"]
FICHA2 = {"automovil": "carro_particular", "taxi": "taxi", "camioneta_suv": "camioneta_suv", "pickup": "camioneta_pickup",
          "van_furgon": "van", "microbus_buseta": "buseta", "bus_articulado_transmilenio": "bus_transmilenio",
          "bus_intermunicipal_o_especial": "bus_especial", "camion_liviano": "camion_liviano",
          "camion_mediano": "camion_mediano", "camion_pesado_o_volqueta": "camion_pesado",
          "bicicleta": "ciclista", "bicicleta_electrica": "bicicleta_electrica", "patineta_electrica": "patineta_electrica",
          "bicitaxi_o_triciclo": "bicitaxi_o_carga"}
VLM2 = {"bicicleta": "ciclista", "carro_particular": "carro_particular", "taxi": "taxi", "camioneta_suv": "camioneta_suv", "bus_sitp": "bus_sitp",
        "bus_transmilenio": "bus_transmilenio", "buseta_o_microbus": "buseta", "camion": "camion"}
YOLO2 = {"persona": "peaton", "bicicleta": "ciclista", "moto": "moto", "carro": "carro", "bus": "bus", "camion": "camion"}


def etiqueta(r, ficha, val):
    """(clase, fuente, confianza) del actor."""
    h = val.get(f"{r.video}|{r.track_id}")
    if h and h["estado"] in ("correcto", "incorrecto"):
        c = r.vlm_clase if h["estado"] == "correcto" else h.get("clase_real")
        if c:
            return {"moto_combustion": "moto_combustion"}.get(c, VLM2.get(c, c)), "oro_humano", 1.0
    f = ficha.get((r.video, r.track_id))
    if f and f.get("tipo"):
        t = f["tipo"]
        if t.startswith("moto"):
            # regla de la revisión humana: eléctrica solo si una persona la confirmó (ya cubierto arriba)
            return "moto_combustion", "plata_ia_ficha", float(f.get("c_comb") or f.get("conf_combustible") or 0.5)
        if t == "bus_urbano_sitp":
            c = "bus_sitp_electrico" if f.get("combustible") == "electrico" else "bus_sitp"
        else:
            c = FICHA2.get(t)
        if c:
            return c, "plata_ia_ficha", float(f.get("c_tipo") or f.get("conf_tipo") or 0.5)
    if isinstance(r.vlm_clase, str) and r.vlm_clase and pd.notna(r.vlm_confianza) and r.vlm_confianza >= 0.5:
        c = r.vlm_clase
        if c == "moto_electrica":
            c = "moto_combustion"
        return VLM2.get(c, c), "plata_ia_clase", float(r.vlm_confianza)
    return YOLO2.get(r.clase_yolo, "otro"), "bronce_yolo", float(r.conf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument("--validaciones", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cada-s", type=float, default=2.0)
    a = ap.parse_args()
    out = a.out
    if (out / "recortes").exists():  # las etiquetas mejoran entre corridas: reconstruir para no dejar copias viejas
        shutil.rmtree(out / "recortes")
    for d in ("recortes", "deteccion_yolo/images", "deteccion_yolo/labels", "meta"):
        (out / d).mkdir(parents=True, exist_ok=True)
    sc = json.loads((a.run / "scene.json").read_text())
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    val = json.loads(a.validaciones.read_text()) if a.validaciones.exists() else {}
    ficha = {}
    for f in sorted((a.run / "ficha").glob("*.jsonl")):
        for r in map(json.loads, f.open()):
            if "error" not in r:
                ficha[(r["video"], r["track_id"])] = r

    # ---- etiquetas por actor: contados + peatones (>= 1 s) + conductores
    sel = act[act.contable | ((act.clase_final == "peaton") & (act.n >= 20)) | act.es_conductor].copy()
    rows = []
    for r in sel.itertuples():
        if r.es_conductor:
            c, src, cf = "conductor", "bronce_yolo", float(r.conf)
        else:
            c, src, cf = etiqueta(r, ficha, val)
        f = ficha.get((r.video, r.track_id), {})
        rows.append({"video": r.video, "track_id": r.track_id, "t_ini": r.t_ini, "t_cruce": r.t_cruce,
                     "calzada": r.calzada, "sentido": r.sentido, "vel_kmh": r.vel_kmh, "clase_yolo": r.clase_yolo,
                     "clase_bogota": c, "fuente_etiqueta": src, "confianza": round(cf, 3), "contado": bool(r.contable),
                     "validacion_lineas": r.validacion, "marca": f.get("marca"), "modelo": f.get("modelo"),
                     "anio_min": f.get("anio_min"), "anio_max": f.get("anio_max"), "combustible": f.get("combustible"),
                     "norma": f.get("norma") or f.get("norma_emisiones"), "cilindraje_cc": f.get("cilindraje_cc")})
    lab = pd.DataFrame(rows)

    # ---- recortes por clase (multi-recorte si existe; si no, el mejor recorte del seguimiento)
    paths = []
    for r in lab.itertuples():
        srcs = sorted((a.run / "crops_multi" / r.video).glob(f"{r.track_id}_*.jpg")) or \
            sorted((a.run / "crops" / r.video).glob(f"{r.track_id}_f*.jpg"))
        dst_dir = out / "recortes" / r.clase_bogota
        dst_dir.mkdir(exist_ok=True)
        ps = []
        for k, s in enumerate(srcs[:3]):
            d = dst_dir / f"{r.video}_{r.track_id}_{k}.jpg"
            if not d.exists():
                shutil.copy(s, d)
            ps.append(str(d.relative_to(out)))
        paths.append(";".join(ps))
    lab["recortes"] = paths
    lab.to_csv(out / "etiquetas.csv", index=False)

    # ---- detección: cuadros completos con todas las cajas dentro de la zona (autoetiquetado)
    cls_of = {(r.video, r.track_id): r.clase_bogota for r in lab.itertuples()}
    yolo_map = {"persona": "peaton", "bicicleta": "ciclista", "moto": "moto", "carro": "carro", "bus": "bus", "camion": "camion"}
    cid = {c: i for i, c in enumerate(CLASES)}
    nframes = 0
    for vid in sorted(a.videos.glob("*.mp4")):
        stem = vid.stem.split("[")[0]
        tr = pd.read_parquet(a.run / "tracks" / f"{stem}.parquet")
        tr = tr[in_roi(tr, sc)]
        step = int(round(a.cada_s * sc["fps"]))
        want = set(range(0, int(tr.frame.max()) + 1, step))
        byf = dict(tuple(tr[tr.frame.isin(want)].groupby("frame")))
        cap = cv2.VideoCapture(str(vid))
        f = -1
        while True:
            ok, im = cap.read()
            if not ok:
                break
            f += 1
            if f not in want:
                continue
            g = byf.get(f)
            name = f"{stem}_f{f:05d}"
            H, W = im.shape[:2]
            lines = []
            if g is not None:
                for r in g.itertuples():
                    c = cls_of.get((stem, r.track_id)) or yolo_map.get(r.clase, "otro")
                    cx, cy = (r.x1 + r.x2) / 2 / W, (r.y1 + r.y2) / 2 / H
                    lines.append(f"{cid[c]} {cx:.5f} {cy:.5f} {(r.x2 - r.x1) / W:.5f} {(r.y2 - r.y1) / H:.5f}")
            cv2.imwrite(str(out / "deteccion_yolo/images" / f"{name}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 90])
            (out / "deteccion_yolo/labels" / f"{name}.txt").write_text("\n".join(lines))
            nframes += 1
    (out / "deteccion_yolo/data.yaml").write_text(
        "# Autoetiquetado (seguimiento + IA + revisión humana). Revisar antes de entrenar.\n"
        f"path: .\ntrain: images\nval: images\nnames:\n" + "".join(f"  {i}: {c}\n" for i, c in enumerate(CLASES)))

    # ---- metadatos
    shutil.copy(a.run / "scene.json", out / "meta" / "escena.json")
    if a.validaciones.exists():
        shutil.copy(a.validaciones, out / "meta" / "validaciones_humanas.json")
    with open(out / "meta" / "fichas_ia.jsonl", "w") as fo:
        for r in ficha.values():
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    resumen = lab.groupby(["clase_bogota", "fuente_etiqueta"]).size().unstack(fill_value=0)
    resumen["total"] = resumen.sum(axis=1)
    resumen.sort_values("total", ascending=False).to_csv(out / "resumen_clases.csv")
    print(f"{len(lab)} actores etiquetados, {sum(len(p.split(';')) for p in paths if p)} recortes, {nframes} cuadros de detección")
    print(resumen.sort_values("total", ascending=False).to_string())


if __name__ == "__main__":
    main()
