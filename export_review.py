"""Genera las imágenes y el índice para revisar a mano los casos borde (incremental).

Por actor: recorte del mejor cuadro + cuadro completo con su caja marcada (hora, franja, clase).
Salida: <hub>/revision/img/*.jpg y <hub>/revision/items.json
"""
import argparse
import json
import shutil
from pathlib import Path

import cv2
import pandas as pd

BORDE = ["patineta_electrica", "patineta_o_skate", "moto_electrica", "bicicleta_electrica",
         "bicitaxi_o_carga", "vendedor_o_carreta", "otro"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--videos", type=Path, required=True)
    ap.add_argument("--hub", type=Path, required=True)
    ap.add_argument("--clases", default=",".join(BORDE))
    a = ap.parse_args()
    out = a.hub / "revision"
    (out / "img").mkdir(parents=True, exist_ok=True)

    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    # se revisa lo que la IA puso en una clase borde, aunque luego una validación humana lo cambie
    sel = act[act.contable & act.vlm_clase.isin(a.clases.split(","))].sort_values("t_cruce")
    items = []
    for video, g in sel.groupby("video"):
        tr = pd.read_parquet(a.run / "tracks" / f"{video}.parquet").set_index(["track_id", "frame"])
        src = next(a.videos.glob(f"{video}[[]*.mp4"))
        cap = None
        for r in g.itertuples():
            key = f"{video}|{r.track_id}"
            crop = next((a.run / "crops" / video).glob(f"{r.track_id}_f*.jpg"), None)
            if crop is None:
                continue
            f = int(crop.stem.split("_f")[1])
            name = f"{video}_{r.track_id}"
            ctx, cp = out / "img" / f"{name}_ctx.jpg", out / "img" / f"{name}_crop.jpg"
            if not ctx.exists():
                cap = cap or cv2.VideoCapture(str(src))
                cap.set(cv2.CAP_PROP_POS_FRAMES, f)
                ok, im = cap.read()
                if not ok:
                    continue
                x1, y1, x2, y2 = tr.loc[(r.track_id, f), ["x1", "y1", "x2", "y2"]].astype(int)
                cv2.rectangle(im, (x1 - 3, y1 - 3), (x2 + 3, y2 + 3), (0, 0, 0), 5)
                cv2.rectangle(im, (x1 - 3, y1 - 3), (x2 + 3, y2 + 3), (0, 255, 255), 2)
                lab = f"{r.vlm_clase}  {pd.Timestamp(r.t_cruce):%H:%M:%S}  {r.calzada}"
                cv2.putText(im, lab, (x1, max(18, y1 - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(im, lab, (x1, max(18, y1 - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
                cv2.imwrite(str(ctx), cv2.resize(im, (960, 540), interpolation=cv2.INTER_AREA),
                            [cv2.IMWRITE_JPEG_QUALITY, 85])
                shutil.copy(crop, cp)
            items.append({
                "key": key, "video": video, "track_id": int(r.track_id),
                "hora": f"{pd.Timestamp(r.t_cruce):%H:%M:%S}", "calzada": r.calzada, "sentido": r.sentido,
                "clase_yolo": r.clase_yolo, "clase_ia": r.vlm_clase,
                "confianza_ia": None if pd.isna(r.vlm_confianza) else float(r.vlm_confianza),
                "razon_ia": None if pd.isna(r.vlm_razon) else str(r.vlm_razon),
                "motor_ia": None if pd.isna(r.vlm_motor) else str(r.vlm_motor),
                "vel_kmh": None if pd.isna(r.vel_kmh) else round(float(r.vel_kmh), 1),
                "validacion_lineas": r.validacion,
                "ctx": f"revision/img/{ctx.name}", "crop": f"revision/img/{cp.name}"})
        if cap:
            cap.release()
    (out / "items.json").write_text(json.dumps(items, ensure_ascii=False))
    print(f"{len(items)} casos para revisar -> {out}")


if __name__ == "__main__":
    main()
