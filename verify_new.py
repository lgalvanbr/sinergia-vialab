"""Verifica que los actores que SOLO contó el juego B sean realmente nuevos y no un doble conteo de algo que A ya contó.

Para cada actor solo-B de la clase pedida:
  - candidatas: actores contados por A (emparejados o no) en el mismo video, franja y sentido, con |Δt| <= VENTANA
    respecto a la hora esperada (desfase típico A-B);
  - coexistencia: si algún fragmento del candidato y el actor B aparecen en los mismos cuadros con cajas distintas
    (IoU < 0.3) durante >= 5 cuadros -> son vehículos diferentes (prueba fuerte);
  - continuidad: si uno termina y el otro empieza con brecha <= 3 s y el salto espacial es plausible -> posible
    mismo vehículo con otro ID;
  - apariencia: similitud coseno de características YOLO entre los mejores recortes;
  - juez VLM (Atom): para posibles duplicados y dudosos, "¿mismo vehículo y conductor?" con las dos fotos.
Veredicto: nueva_confirmada | duplicado | dudosa. Salidas en <run>/cruce_AB/verificacion_<clase>.*
"""
import argparse
import base64
import json
import re
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import requests
from ultralytics import YOLO

GR = {"carro": "auto", "bus": "auto", "camion": "auto", "moto": "moto", "bicicleta": "bici", "persona": "persona"}
VENTANA, BRECHA = 6.0, 3.0
SIM_MIN = 0.75  # similitud coseno mínima de apariencia para aceptar "mismo vehículo"
VIDEOS = Path("/datos/20230908")


def iou(a, b):
    ix = np.maximum(0, np.minimum(a[:, 2], b[:, 2]) - np.maximum(a[:, 0], b[:, 0]))
    iy = np.maximum(0, np.minimum(a[:, 3], b[:, 3]) - np.maximum(a[:, 1], b[:, 1]))
    inter = ix * iy
    ua = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - inter
    return inter / np.maximum(ua, 1e-9)


def best_crop(run, key):
    vid, tid = key.split("|")
    p = next(iter(sorted((run / "crops" / vid).glob(f"{tid}_f*.jpg"))), None)
    if p:
        return p
    # seguimiento muy corto (sin recorte guardado): extraer del video el cuadro con la caja más grande
    out = run / "crops_extra" / vid
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{tid}.jpg"
    if p.exists():
        return p
    t = pd.read_parquet(run / "tracks" / f"{vid}.parquet")
    t = t[t.track_id == int(tid)]
    if t.empty:
        return None
    r = t.loc[((t.x2 - t.x1) * (t.y2 - t.y1)).idxmax()]
    src = next(VIDEOS.glob(f"{vid}[[]*.mp4"))
    cap = cv2.VideoCapture(str(src))
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(r.frame))
    ok, im = cap.read()
    if not ok:
        return None
    pw, ph = 0.15 * (r.x2 - r.x1), 0.15 * (r.y2 - r.y1)
    crop = im[max(0, int(r.y1 - ph)):int(r.y2 + ph), max(0, int(r.x1 - pw)):int(r.x2 + pw)]
    cv2.imwrite(str(p), crop)
    return p


def b64(p, side=384):
    im = cv2.imread(str(p))
    s = side / max(im.shape[:2])
    if s < 1:
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return base64.b64encode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])[1]).decode()


def juez(p1, p2, url="http://atom.local:11434"):
    prompt = ("Las dos imágenes vienen de la misma cámara de tráfico con pocos segundos de diferencia. "
              "¿Muestran el MISMO vehículo con el MISMO conductor (misma moto, color, casco, ropa, carga)? "
              'Responde SOLO JSON: {"mismo": true|false, "confianza": 0-1, "razon": "máx 15 palabras"}')
    r = requests.post(f"{url}/api/chat", timeout=180, json={
        "model": "qwen3.8:27b", "stream": False, "think": False, "format": "json",
        "options": {"temperature": 0, "num_ctx": 3072, "num_predict": 120},
        "messages": [{"role": "user", "content": prompt, "images": [b64(p1), b64(p2)]}]})
    r.raise_for_status()
    t = r.json()["message"]["content"]
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0)) if m else {"error": t[:120]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--clase", default="moto")
    ap.add_argument("--sin-juez", action="store_true")
    a = ap.parse_args()
    run, out = a.run, a.run / "cruce_AB"

    def actores(df):
        df = df.copy()
        df["key"] = df.video + "|" + df.track_id.astype(str)
        df["rep_key"] = df.rep.fillna(df.key)
        frag = df.groupby("rep_key").key.apply(set)
        c = df[df.contable].copy()
        c["frags"] = c.key.map(lambda k: frag.get(k, {k}))
        c["grupo"] = c.clase_yolo.map(GR)
        return c.set_index("key")

    A = actores(pd.read_parquet(run / "analysis" / "actores.parquet"))
    B = actores(pd.read_parquet(run / "analysis_B" / "actores.parquet"))
    pares = pd.read_csv(out / "pares.csv", parse_dates=["t_A", "t_B"])
    solo_b = pd.read_csv(out / "solo_B.csv", parse_dates=["t_cruce"]).set_index("key")
    lag = (pares.assign(l=(pares.t_B - pares.t_A).dt.total_seconds()).merge(
        A[["sentido"]], left_on="key_A", right_index=True).groupby(["calzada", "sentido"]).l.median())
    sel = solo_b[B.loc[solo_b.index, "grupo"] == GR[a.clase]]
    print(f"{len(sel)} actores '{a.clase}' solo en B a verificar")

    tracks = {}

    def tr(video):
        if video not in tracks:
            tracks[video] = pd.read_parquet(run / "tracks" / f"{video}.parquet").set_index("track_id")
        return tracks[video]

    def frames_of(keys):
        vid = next(iter(keys)).split("|")[0]
        t = tr(vid)
        ids = [int(k.split("|")[1]) for k in keys]
        return t.loc[t.index.isin(ids)].reset_index()

    model = YOLO("yolo11x.pt")

    def emb(p):
        return model.embed(str(p), verbose=False)[0].cpu().numpy()

    rows = []
    for key, r in sel.iterrows():
        b = B.loc[key]
        vid = key.split("|")[0]
        L = lag.get((b.calzada, b.sentido), 0.0)
        cand = A[(A.index.str.startswith(vid + "|")) & (A.calzada == b.calzada) & (A.sentido == b.sentido) & (A.grupo == b.grupo)]
        cand = cand[((b.t_cruce - cand.t_cruce).dt.total_seconds() - L).abs() <= VENTANA]
        fb = frames_of(b.frags)
        res = {"key_B": key, "t_B": b.t_cruce, "calzada": b.calzada, "sentido": b.sentido, "clase_B": b.clase_final,
               "n_candidatas": len(cand), "veredicto": "nueva_confirmada", "motivo": "ninguna moto de A cerca en el tiempo"}
        best = None
        for ka, c in cand.iterrows():
            fa = frames_of(c.frags)
            m = fa.merge(fb, on="frame", suffixes=("_a", "_b"))
            coex = 0
            if len(m):
                io = iou(m[["x1_a", "y1_a", "x2_a", "y2_a"]].values, m[["x1_b", "y1_b", "x2_b", "y2_b"]].values)
                coex = int((io < 0.3).sum())
                if (io >= 0.5).sum() >= 5:  # misma caja en los mismos cuadros: mismo objeto con dos IDs
                    best = (ka, "duplicado", f"misma caja que {ka} en {(io >= 0.5).sum()} cuadros", None)
                    break
            if coex >= 5:
                continue  # coexisten separadas: vehículo distinto, sigue buscando
            # continuidad: brecha entre fin de uno e inicio del otro
            ea, sa = fa.frame.max(), fa.frame.min()
            eb, sb = fb.frame.max(), fb.frame.min()
            gap = (sb - ea) if sb > ea else (sa - eb) if sa > eb else 0
            if gap / 20 <= BRECHA:
                pa = fa.sort_values("frame").iloc[-1 if sb > ea else 0]
                pb = fb.sort_values("frame").iloc[0 if sb > ea else -1]
                salto = float(np.hypot((pa.x1 + pa.x2) / 2 - (pb.x1 + pb.x2) / 2, pa.y2 - pb.y2))
                plausible = salto <= 80 + 40 * gap / 20  # px: 80 px + 40 px por segundo de brecha
                ca, cb = best_crop(run, ka), best_crop(run, key)
                sim = float(np.dot(e1 := emb(ca), e2 := emb(cb)) / (np.linalg.norm(e1) * np.linalg.norm(e2))) if ca and cb else None
                if plausible and (best is None or (sim or 0) > (best[3] or 0)):
                    best = (ka, "posible_duplicado", f"continuidad: brecha {gap / 20:.1f}s, salto {salto:.0f}px", sim)
        if best:
            res.update(key_A=best[0], veredicto=best[1], motivo=best[2], sim_apariencia=best[3])
        elif len(cand):
            res["motivo"] = "las motos de A cercanas coexisten con esta en cuadro (son otras)"
        rows.append(res)
    V = pd.DataFrame(rows)

    # juez VLM para los posibles duplicados
    if not a.sin_juez:
        for i, r in V[V.veredicto == "posible_duplicado"].iterrows():
            p1, p2 = best_crop(run, r.key_A), best_crop(run, r.key_B)
            try:
                j = juez(p1, p2)
            except Exception as e:  # noqa: BLE001 - se marca dudosa
                j = {"error": str(e)[:100]}
            V.at[i, "juez_mismo"] = j.get("mismo")
            V.at[i, "juez_conf"] = j.get("confianza")
            V.at[i, "juez_razon"] = j.get("razon", j.get("error"))
            if j.get("mismo") is True and (j.get("confianza") or 0) >= 0.8 and (r.sim_apariencia or 0) >= SIM_MIN:
                V.at[i, "veredicto"] = "duplicado"
            elif j.get("mismo") is False and (j.get("confianza") or 0) >= 0.6:
                V.at[i, "veredicto"] = "nueva_confirmada"
                V.at[i, "motivo"] = "juez visual: vehículo distinto"
            else:
                V.at[i, "veredicto"] = "dudosa"
    V.to_csv(out / f"verificacion_{a.clase}.csv", index=False)
    print(V.veredicto.value_counts().to_string())
    print(V.motivo.str.split(":").str[0].value_counts().to_string())

    # hoja de pares para revisión: izquierda A, derecha B
    tiles = []
    for r in V[V.veredicto != "nueva_confirmada"].itertuples():
        pa, pb = best_crop(run, r.key_A), best_crop(run, r.key_B)
        if not (pa and pb):
            continue
        im = np.hstack([cv2.resize(cv2.imread(str(pa)), (140, 140)), cv2.resize(cv2.imread(str(pb)), (140, 140))])
        txt = f"{r.veredicto[:10]} {pd.Timestamp(r.t_B):%H:%M:%S}"
        cv2.putText(im, txt, (3, 13), 0, 0.4, (0, 0, 0), 3)
        cv2.putText(im, txt, (3, 13), 0, 0.4, (0, 255, 255), 1)
        tiles.append(im)
    if tiles:
        while len(tiles) % 4:
            tiles.append(np.zeros_like(tiles[0]))
        cv2.imwrite(str(out / f"verificacion_{a.clase}_pares.jpg"),
                    np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]))


if __name__ == "__main__":
    main()
