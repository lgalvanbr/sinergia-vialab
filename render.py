"""Video anotado con panel de mediciones acumuladas (tiempo real o time-lapse con --step N).

Cuadro: zona de detección, líneas de conteo, cajas con id/clase/velocidad y "+1" al contar.
Panel lateral: conteo acumulado del día por tipo y franja, flujo y velocidad del último minuto.
"""
import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from analyze import in_roi

CATS = [("carro", "Carros / taxis", (214, 120, 42)), ("moto", "Motos", (52, 104, 235)),
        ("moto_electrica", "Motos electricas", (122, 175, 27)), ("bus", "Buses", (0, 161, 237)),
        ("camion", "Camiones", (164, 123, 232)), ("bicicleta", "Bicicletas", (0, 131, 0)),
        ("patineta", "Patinetas", (214, 80, 98)), ("otro", "Otros", (72, 73, 227))]
CAT_MAP = {"carro": "carro", "carro_particular": "carro", "taxi": "carro", "camioneta_suv": "carro",
           "moto": "moto", "moto_combustion": "moto", "moto_electrica": "moto_electrica",
           "bus": "bus", "bus_sitp": "bus", "bus_transmilenio": "bus", "buseta_o_microbus": "bus",
           "camion": "camion", "ciclista": "bicicleta", "bicicleta": "bicicleta", "bicicleta_electrica": "bicicleta",
           "patineta_electrica": "patineta", "patineta_o_skate": "patineta"}
COLOR = {k: c for k, _, c in CATS}
ZONES = [("cercana", "Cercana"), ("central", "Ciclorruta"), ("lejana", "Lejana")]
PANEL_W = 380
FLASH_S = 1.5


def txt(im, s, p, sz=0.5, c=(235, 235, 235), th=1):
    cv2.putText(im, s, p, cv2.FONT_HERSHEY_SIMPLEX, sz, c, th, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--step", type=int, default=1, help="1 = tiempo real; 10 = time-lapse x10")
    a = ap.parse_args()
    sc = json.loads(a.scene.read_text())
    stem = a.video.stem.split("[")[0]

    df = pd.read_parquet(a.run / "tracks" / f"{stem}.parquet")
    df = df[in_roi(df, sc)]
    by_frame = dict(tuple(df.groupby("frame")))
    t_of_frame = df.groupby("frame").t.first()
    t0_video = df.t.min() - pd.Timedelta(seconds=df.frame.min() / sc["fps"])
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    act["tipo"] = act.clase_final.map(CAT_MAP).fillna("otro")
    mine = act[act.video == stem].set_index("track_id")
    ev = act[act.contable].sort_values("t_cruce")  # eventos de TODO el día -> acumulado continuo entre videos
    ev_t = ev.t_cruce.values
    ped_t = np.sort(act[(act.clase_final == "peaton") & (act.n >= 20)].t_ini.values)
    flash = mine[mine.contable].t_cruce

    gates = sc.get("gates") or {"principal": sc["gate"]}
    shade = np.zeros((720, 1280), np.uint8)
    if sc.get("roi"):
        cv2.fillPoly(shade, [np.array(sc["roi"], np.int32)], 255)

    cap = cv2.VideoCapture(str(a.video))
    W, H = int(cap.get(3)), int(cap.get(4))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                           "-s", f"{W + PANEL_W}x{H}", "-r", str(sc["fps"]), "-i", "-",
                           "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "28", "-pix_fmt", "yuv420p",
                           "-movflags", "+faststart", str(a.out)], stdin=subprocess.PIPE)
    f = -1
    while True:
        ok, im = cap.read()
        if not ok:
            break
        f += 1
        if f % a.step:
            continue
        t = t_of_frame.get(f, t0_video + pd.Timedelta(seconds=f / sc["fps"]))
        t64 = np.datetime64(t)
        if sc.get("roi"):
            im[shade == 0] = (im[shade == 0] * 0.45).astype(np.uint8)
        for gname, gcol, gw in [("lejana", (255, 220, 0), 1), ("principal", (60, 60, 255), 2), ("secundaria", (0, 140, 255), 1)]:
            if gname in gates:
                cv2.line(im, *map(tuple, gates[gname]), gcol, gw, cv2.LINE_AA)
        for r in by_frame.get(f, pd.DataFrame()).itertuples():
            info = mine.loc[r.track_id] if r.track_id in mine.index else None
            if info is None or info.es_conductor:
                continue
            if info.clase_final == "peaton":
                cv2.rectangle(im, (int(r.x1), int(r.y1)), (int(r.x2), int(r.y2)), (170, 170, 170), 1)
                continue
            c = COLOR[info.tipo]
            tc = flash.get(r.track_id)
            hot = tc is not None and pd.Timedelta(0) <= (t - tc) <= pd.Timedelta(seconds=FLASH_S)
            cv2.rectangle(im, (int(r.x1), int(r.y1)), (int(r.x2), int(r.y2)), (255, 255, 255) if hot else c, 4 if hot else 2)
            lab = info.clase_final.replace("_", " ")
            if pd.notna(info.vel_kmh):
                lab += f" {info.vel_kmh:.0f} km/h"
            nl = info.get("n_lineas") if hasattr(info, "get") else None
            if pd.notna(nl):
                lab += f" [{int(nl)}L]"
            txt(im, lab, (int(r.x1), int(r.y1) - 5), 0.45, (0, 0, 0), 3)
            txt(im, lab, (int(r.x1), int(r.y1) - 5), 0.45, c, 1)
            if hot:
                txt(im, "+1", (int(r.x2) + 4, int(r.y1) + 18), 0.8, (0, 0, 0), 4)
                txt(im, "+1", (int(r.x2) + 4, int(r.y1) + 18), 0.8, (255, 255, 255), 2)

        # ---- panel de mediciones
        P = np.full((H, PANEL_W, 3), 24, np.uint8)
        txt(P, "MEDICIONES ACUMULADAS", (16, 30), 0.55, (150, 150, 150))
        txt(P, f"{t:%Y-%m-%d}", (16, 58), 0.55)
        txt(P, f"{t:%H:%M:%S}", (16, 98), 1.2, (255, 255, 255), 2)
        k = np.searchsorted(ev_t, t64, side="right")
        seen = ev.iloc[:k]
        tot = seen.groupby("tipo").size()
        byz = seen.groupby(["tipo", "calzada"]).size()
        y = 136
        txt(P, "tipo", (16, y), 0.42, (130, 130, 130))
        for i, (_, zl) in enumerate(ZONES):
            txt(P, zl[:8], (196 + 62 * i, y), 0.38, (130, 130, 130))
        y += 10
        for key, label, c in CATS:
            n = int(tot.get(key, 0))
            if key in ("patineta", "otro", "moto_electrica") and n == 0:
                continue
            y += 27
            cv2.rectangle(P, (16, y - 14), (26, y - 2), c, -1)
            txt(P, label, (34, y - 2), 0.45)
            txt(P, f"{n:5d}", (140, y - 2), 0.58, (255, 255, 255), 2)
            for i, (z, _) in enumerate(ZONES):
                txt(P, f"{int(byz.get((key, z), 0)):4d}", (196 + 62 * i, y - 2), 0.45, (190, 190, 190))
        y += 16
        cv2.line(P, (16, y), (PANEL_W - 16, y), (60, 60, 60), 1)
        y += 28
        txt(P, "Total vehiculos", (16, y), 0.5)
        txt(P, f"{k:6d}", (200, y), 0.8, (255, 255, 255), 2)
        y += 24
        npd = int(np.searchsorted(ped_t, t64, side="right"))
        txt(P, "Peatones (apariciones)", (16, y), 0.45, (190, 190, 190))
        txt(P, f"{npd:6d}", (216, y), 0.6, (190, 190, 190), 1)
        last = ev[(ev.t_cruce > t - pd.Timedelta(minutes=1)) & (ev.t_cruce <= t)]
        y += 30
        txt(P, "ULTIMO MINUTO", (16, y), 0.45, (150, 150, 150))
        y += 24
        txt(P, f"Flujo: {len(last)} actores/min", (16, y), 0.5)
        v = last[~last.tipo.isin(["bicicleta", "patineta"])].vel_kmh.mean()
        y += 22
        txt(P, f"Vel. media vehicular: {v:.0f} km/h" if pd.notna(v) else "Vel. media vehicular: -", (16, y), 0.5)
        y += 22
        motos = last.tipo.isin(["moto", "moto_electrica"]).sum()
        txt(P, f"Motos: {100 * motos / len(last):.0f} %" if len(last) else "Motos: -", (16, y), 0.5)
        vk = seen.validacion.value_counts() if "validacion" in seen else pd.Series(dtype=int)
        y += 30
        txt(P, "VALIDACION (lineas cruzadas)", (16, y), 0.45, (150, 150, 150))
        for lab_v, key_v in [("3 lineas", "validado_3_lineas"), ("2 lineas", "2_lineas"),
                             ("1 linea (recuperado)", "recuperado_1_linea"), ("orden dudoso", "3_lineas_orden_dudoso")]:
            y += 21
            n_v = int(vk.get(key_v, 0))
            txt(P, lab_v, (16, y), 0.45)
            txt(P, f"{n_v:5d}  {100 * n_v / max(1, k):3.0f}%", (200, y), 0.45, (220, 220, 220))
        txt(P, "cian = lejana  rojo = principal  naranja = secundaria", (16, H - 16), 0.38, (120, 120, 120))
        frame = np.hstack([im, P])
        ff.stdin.write(frame.tobytes())
    # cada archivo fuente dura 5 min: rellenar con el último cuadro para que los segmentos unidos no se desfasen
    target = -(-int(sc.get("segment_s", 300) * sc["fps"]) // a.step)
    written = -(-(f + 1) // a.step)
    for _ in range(max(0, target - written)):
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    ff.wait()
    print("ok", a.out)


if __name__ == "__main__":
    main()
