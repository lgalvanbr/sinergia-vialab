"""Video de doble validación: los dos juegos de líneas (A cercano, B lejano) y el estado de cada actor.

Colores de caja:  blanco = contado por A y B · cian = solo A · magenta = solo B, nuevo ·
naranja = solo B sin verificar · amarillo = solo B, dudoso (pendiente) · gris = solo B, duplicado (no suma).
Panel: conteo acumulado del día de A, B y combinado por tipo, y acuerdo entre juegos.
"""
import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from analyze import in_roi

COL = {"ambos": (255, 255, 255), "solo_A": (255, 220, 0), "solo_B_nueva": (255, 0, 255),
       "solo_B_sin_verificar": (0, 165, 255), "solo_B_dudosa": (0, 255, 255), "solo_B_duplicado": (140, 140, 140)}
LBL = {"ambos": "A+B", "solo_A": "solo A", "solo_B_nueva": "nuevo B", "solo_B_sin_verificar": "B sin verif.",
       "solo_B_dudosa": "B dudoso", "solo_B_duplicado": "B duplicado"}
CATS = [("carro", "Carros"), ("moto", "Motos"), ("bus", "Buses"), ("camion", "Camiones"), ("bicicleta", "Bicicletas"),
        ("patineta", "Patinetas")]
SUMA_B = {"solo_B_nueva", "solo_B_sin_verificar"}
PANEL_W = 400


def txt(im, s, p, sz=0.5, c=(235, 235, 235), th=1):
    cv2.putText(im, s, p, cv2.FONT_HERSHEY_SIMPLEX, sz, c, th, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--step", type=int, default=1)
    a = ap.parse_args()
    scA = json.loads((a.run / "scene.json").read_text())
    scB = json.loads(Path(__file__).with_name("scenes").joinpath("20230908_v2_B.json").read_text())
    stem = a.video.stem.split("[")[0]

    E = pd.read_parquet(a.run / "cruce_AB" / "estado_ab.parquet")
    est = {(r.juego, r.key): r.estado for r in E.itertuples()}
    # fragmento -> actor representativo en cada juego
    rep = {}
    for j, p in (("A", "analysis"), ("B", "analysis_B")):
        d = pd.read_parquet(a.run / p / "actores.parquet", columns=["video", "track_id", "rep"])
        d = d[d.video == stem]
        for r in d.itertuples():
            k = f"{r.video}|{r.track_id}"
            rep[(j, k)] = r.rep if isinstance(r.rep, str) else k
    tA = E[E.juego == "A"].set_index("key").t
    tB = E[E.juego == "B"].set_index("key").t
    evA = E[E.juego == "A"].sort_values("t")
    evB = E[E.juego == "B"].sort_values("t")
    evC = pd.concat([evA, evB[evB.estado.isin(SUMA_B)]]).sort_values("t")

    df = pd.read_parquet(a.run / "tracks" / f"{stem}.parquet")
    df = df[in_roi(df, scA)]
    by_frame = dict(tuple(df.groupby("frame")))
    t0v = df.t.min() - pd.Timedelta(seconds=df.frame.min() / scA["fps"])

    cap = cv2.VideoCapture(str(a.video))
    W, H = int(cap.get(3)), int(cap.get(4))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W + PANEL_W}x{H}",
                           "-r", str(scA["fps"]), "-i", "-", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "28",
                           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(a.out)], stdin=subprocess.PIPE)
    shade = np.zeros((720, 1280), np.uint8)
    cv2.fillPoly(shade, [np.array(scA["roi"], np.int32)], 255)
    f, frame = -1, None
    while True:
        ok, im = cap.read()
        if not ok:
            break
        f += 1
        if f % a.step:
            continue
        t = t0v + pd.Timedelta(seconds=f / scA["fps"])
        im[shade == 0] = (im[shade == 0] * 0.45).astype(np.uint8)
        for g, c in zip(scA["gate_order"], [(255, 220, 0), (60, 60, 255), (0, 140, 255)]):
            cv2.line(im, *map(tuple, scA["gates"][g]), c, 2 if g == "principal" else 1, cv2.LINE_AA)
        for g, c in zip(scB["gate_order"], [(255, 0, 255), (0, 255, 0), (255, 255, 255)]):
            p1, p2 = (tuple(map(int, p)) for p in scB["gates"][g])
            for k in range(0, 1, 1):  # línea punteada para distinguir el juego B
                n = int(np.hypot(p2[0] - p1[0], p2[1] - p1[1]) // 12)
                for i in range(0, n, 2):
                    q1 = (int(p1[0] + (p2[0] - p1[0]) * i / n), int(p1[1] + (p2[1] - p1[1]) * i / n))
                    q2 = (int(p1[0] + (p2[0] - p1[0]) * (i + 1) / n), int(p1[1] + (p2[1] - p1[1]) * (i + 1) / n))
                    cv2.line(im, q1, q2, c, 2 if g == "principal" else 1, cv2.LINE_AA)
        for r in by_frame.get(f, pd.DataFrame()).itertuples():
            k = f"{stem}|{r.track_id}"
            ra, rb = rep.get(("A", k), k), rep.get(("B", k), k)
            ea, eb = est.get(("A", ra)), est.get(("B", rb))
            e = ea or eb
            if e is None:
                continue
            c = COL[e]
            hot = []
            for j, tt, rk in (("A", tA, ra), ("B", tB, rb)):
                tc = tt.get(rk)
                if tc is not None and pd.Timedelta(0) <= t - tc <= pd.Timedelta(seconds=1.5):
                    hot.append(j)
            cv2.rectangle(im, (int(r.x1), int(r.y1)), (int(r.x2), int(r.y2)), c, 3 if hot else 2)
            lab = LBL[e] if ea is None or eb is None or e != "ambos" else "A+B"
            txt(im, lab, (int(r.x1), int(r.y1) - 5), 0.45, (0, 0, 0), 3)
            txt(im, lab, (int(r.x1), int(r.y1) - 5), 0.45, c, 1)
            if hot:
                s = "+1 " + "/".join(hot)
                txt(im, s, (int(r.x2) + 4, int(r.y1) + 16), 0.6, (0, 0, 0), 4)
                txt(im, s, (int(r.x2) + 4, int(r.y1) + 16), 0.6, (255, 255, 255), 2)

        P = np.full((H, PANEL_W, 3), 24, np.uint8)
        txt(P, "DOBLE VALIDACION  A (cercano) / B (lejano)", (14, 26), 0.47, (150, 150, 150))
        txt(P, f"{t:%H:%M:%S}", (14, 66), 1.1, (255, 255, 255), 2)
        t64 = np.datetime64(t)
        sa, sb, sc_ = (d[d.t.values <= t64] for d in (evA, evB, evC))
        y = 104
        txt(P, "tipo", (14, y), 0.42, (130, 130, 130))
        for i, h in enumerate(["A", "B", "Combinado"]):
            txt(P, h, (170 + 70 * i, y), 0.42, (130, 130, 130))
        for key, lab in CATS:
            y += 28
            txt(P, lab, (14, y), 0.47)
            for i, d in enumerate((sa, sb, sc_)):
                txt(P, f"{int((d.cat == key).sum()):5d}", (160 + 70 * i, y), 0.5, (255, 255, 255) if i == 2 else (200, 200, 200), 2 if i == 2 else 1)
        y += 16
        cv2.line(P, (14, y), (PANEL_W - 14, y), (60, 60, 60), 1)
        y += 26
        txt(P, "Total", (14, y), 0.55)
        for i, d in enumerate((sa, sb, sc_)):
            txt(P, f"{len(d):5d}", (156 + 70 * i, y), 0.6, (255, 255, 255), 2)
        amb = int((sa.estado == "ambos").sum())
        y += 34
        txt(P, f"Acuerdo A-B: {100 * amb / max(len(sc_), 1):.1f} % de los actores", (14, y), 0.47)
        y += 22
        txt(P, f"Solo A: {int((sa.estado == 'solo_A').sum())}   nuevos de B: {int(sb.estado.isin(SUMA_B).sum())}", (14, y), 0.47)
        y += 22
        txt(P, f"B duplicados (no suman): {int((sb.estado == 'solo_B_duplicado').sum())}   dudosos: {int((sb.estado == 'solo_B_dudosa').sum())}", (14, y), 0.47)
        y += 34
        txt(P, "CAJAS", (14, y), 0.42, (150, 150, 150))
        for e in ["ambos", "solo_A", "solo_B_nueva", "solo_B_sin_verificar", "solo_B_dudosa", "solo_B_duplicado"]:
            y += 20
            cv2.rectangle(P, (14, y - 10), (24, y), COL[e], -1)
            txt(P, {"ambos": "contado por A y B", "solo_A": "solo A (B lo perdio)", "solo_B_nueva": "solo B, nuevo (suma)",
                    "solo_B_sin_verificar": "solo B, sin verificar (suma)", "solo_B_dudosa": "solo B, dudoso (pendiente)",
                    "solo_B_duplicado": "solo B, duplicado (no suma)"}[e], (32, y), 0.42)
        txt(P, "lineas continuas = A   punteadas = B", (14, H - 14), 0.4, (120, 120, 120))
        frame = np.hstack([im, P])
        ff.stdin.write(frame.tobytes())
    target = -(-int(300 * scA["fps"]) // a.step)
    for _ in range(max(0, target - (-(-(f + 1) // a.step)))):
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    ff.wait()
    print("ok", a.out)


if __name__ == "__main__":
    main()
