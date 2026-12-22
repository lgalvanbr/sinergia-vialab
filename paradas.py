"""Detenciones de buses y zonas de parada (2023-09-08, cámara fija).

Uso:  .venv/bin/python paradas.py runs/20230908_v2 --scene scenes/20230908_v2.json \
          --site /datos/20230908/resultados/paradas [--sin-clips]

Método (resumen; detalle en la página):
1. Punto de apoyo (centro inferior de la caja) suavizado con mediana móvil de 9 cuadros (0,45 s).
   Velocidad en px/s = desplazamiento entre t-0,5 s y t+0,5 s.
2. Escala longitudinal local L(y) [px/m] por calzada, empírica: percentil 85 de la velocidad en px/s de los
   carros en cada franja de 10 px de altura dividido por el percentil 85 de la velocidad medida con la regla
   de la escena (vel_kmh de actores, misma calzada). Supone que el p85 de flujo libre es parecido a lo largo
   del tramo; donde hay cola (fondo) el p85 baja y L queda subestimada -> la velocidad queda sobreestimada,
   o sea el criterio de "detenido" es conservador. Donde L < 4 px/m la resolución es baja (marcado).
3. Detenido: v < 1,0 m/s (3,6 km/h). Tramos detenidos separados por <= 1 s con v < 2,5 m/s se unen;
   se exige >= 2 s. Eventos de fragmentos de track del mismo bus (cambio de ID) se unen si están a menos de
   max(25 px, 0,25 ancho de caja) y el hueco es <= 3 s.
4. Zonas: agrupamiento jerárquico (enlace simple, 45 px en espacio (x, 2y)) de la posición mediana de cada
   detención; grupos con < 5 eventos -> "dispersa".
5. Clasificación por evento con evidencia de los demás vehículos de la misma calzada (cinemática por segundo):
   cola detrás (detenidos aguas arriba), vehículos que pasan al bus mientras está detenido, caída de velocidad
   de la franja frente a la línea base +-2 min, y geometría (bahía demarcada vs carril).
"""
import argparse
import glob
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as MPath
from scipy.cluster.hierarchy import fcluster, linkage

sys.path.insert(0, str(Path(__file__).parent))


FPS = 20
KEY = ["video", "track_id"]
VEH = ["carro", "moto", "bus", "camion"]
V_STOP, V_CREEP, MIN_STOP_S, GAP_S = 1.0, 2.5, 2.0, 1.0
BUS_TIPOS = {"bus_urbano_sitp", "bus_articulado_transmilenio", "microbus_buseta", "bus_intermunicipal_o_especial"}
VIDEOS_DIR = Path("/datos/20230908")
# bahías demarcadas (achurado blanco junto a cada paradero), trazadas a mano sobre el cuadro 1280x720
BAHIAS = {
    "cercana": [(330, 300), (380, 315), (660, 480), (490, 555), (330, 430)],
    "lejana": [(860, 300), (1000, 318), (1280, 405), (1280, 470), (1100, 412), (870, 345)],
}
# Zonas de parada (anclas = centro del grupo; carácter definido con la revisión visual de cuadros, ver página)
ZONAS = {
    "A": {"xy": (394, 433), "tipo": "paradero_bahia", "nombre": "Paradero con bahía demarcada, calzada cercana",
          "evidencia": "refugio del paradero y achurado blanco junto al andén; los buses se detienen solos sobre el achurado"},
    "B": {"xy": (1120, 414), "tipo": "paradero_bahia", "nombre": "Paradero calzada lejana (derecha)",
          "evidencia": "refugio en el andén lejano y achurado; los demás vehículos pasan al bus detenido"},
    "C1": {"xy": (217, 226), "tipo": "paradero_anden", "nombre": "Fondo, calzada cercana: paradero junto a la señal SITP",
           "evidencia": "bus pegado al andén junto a la señal azul/blanca de paradero SITP; los demás siguen (revisión visual)"},
    "C2": {"xy": (350, 207), "tipo": "paradero_anden", "nombre": "Fondo, calzada lejana: paradero junto al refugio",
           "evidencia": "bus junto al andén lejano frente a un refugio; carros y motos lo pasan (revisión visual)"},
    "C3": {"xy": (274, 199), "tipo": "semaforo", "nombre": "Fondo, calzada lejana: línea de pare de la intersección",
           "evidencia": "buses detenidos al final de la calzada mientras el tráfico transversal cruza delante y peatones "
                        "cruzan: semáforo de la intersección del fondo (revisión visual)"},
}
NOMBRE_TIPO = {"bus_urbano_sitp": "SITP", "bus_articulado_transmilenio": "TransMilenio articulado",
               "microbus_buseta": "Buseta/microbús", "bus_intermunicipal_o_especial": "Intermunicipal/especial",
               "sin_ficha": "Sin ficha"}


def sep_y(x, pts):
    """y del separador en x, con extrapolación lineal más allá de sus extremos (np.interp recorta y en el fondo
    izquierdo, x < 280, pondría la calzada cercana como 'central')."""
    P = np.array(pts, float)
    y = np.interp(x, P[:, 0], P[:, 1])
    m0 = (P[1, 1] - P[0, 1]) / (P[1, 0] - P[0, 0])
    m1 = (P[-1, 1] - P[-2, 1]) / (P[-1, 0] - P[-2, 0])
    y = np.where(x < P[0, 0], P[0, 1] + m0 * (x - P[0, 0]), y)
    return np.where(x > P[-1, 0], P[-1, 1] + m1 * (x - P[-1, 0]), y)


def calzada_de(x, y, sc):
    above = sum((y < sep_y(x, s["pts"])).astype(int) for s in sc["separators"])
    return np.array(sc["zones"])[above]


def cargar(run, sc):
    df = pd.concat([pd.read_parquet(p) for p in sorted((run / "tracks").glob("*.parquet"))], ignore_index=True)
    df = df[df.clase.isin(VEH)]
    df = df.copy()  # sin filtro ROI: la zona del fondo (fuera del campo de conteo) también interesa
    df["cx"] = (df.x1 + df.x2) / 2
    df["cz"] = calzada_de(df.cx.values, df.y2.values, sc)
    df = df.sort_values(KEY + ["frame"]).reset_index(drop=True)
    g = df.groupby(KEY, sort=False)
    for c in ("cx", "y2"):
        df[c + "_s"] = g[c].transform(lambda s: s.rolling(9, center=True, min_periods=3).median())
    g = df.groupby(KEY, sort=False)
    dx = g.cx_s.shift(-10) - g.cx_s.shift(10)
    dy = g.y2_s.shift(-10) - g.y2_s.shift(10)
    df["vpx"] = np.hypot(dx, dy)
    # en los bordes del track (sin vecino a +-0,5 s) usar la ventana disponible
    return df


def escala(df, act):
    """L(y) px/m por calzada a partir del p85 de los carros (ver docstring)."""
    out = {}
    c = df[(df.clase == "carro") & df.vpx.notna()]
    for cz in ("cercana", "lejana", "central"):
        ref = act[(act.clase_yolo == "carro") & act.contable & (act.calzada == (cz if cz != "central" else "lejana"))]
        v85 = ref.vel_kmh.quantile(0.85) / 3.6
        s = c[c.cz == cz]
        t = s.groupby((s.y2 // 10) * 10).vpx.agg(p85=lambda x: x.quantile(0.85), n="size")
        t = t[t.n >= 300]
        p = t.p85.rolling(3, center=True, min_periods=1).median()
        out[cz] = {"y": (p.index + 5).tolist(), "px_m": (p / v85).round(3).tolist(), "v85_ms": round(v85, 2)}
    for cz in list(out):
        if len(out[cz]["y"]) < 3:  # sin carros suficientes (p. ej. ciclorruta): usa la calzada lejana
            out[cz] = dict(out["lejana"], nota="copiada de lejana")
    return out


def L_de(esc, cz, y):
    e = esc.get(cz, esc["lejana"])
    return np.interp(y, e["y"], e["px_m"])


def por_segundo(df):
    """Cinemática de todos los vehículos a 1 s: posición mediana, v (m/s), calzada."""
    df = df.assign(sec=df.t.dt.floor("1s"))
    k = df.groupby(KEY + ["sec"], sort=False).agg(clase=("clase", "first"), cz=("cz", lambda s: s.mode()[0]),
                                                  x=("cx_s", "median"), y=("y2_s", "median"), v=("v", "median"),
                                                  w=("w", "median")).reset_index()
    return k


def runs_bool(mask):
    m = np.r_[False, mask, False].astype(int)
    d = np.diff(m)
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1)  # [ini, fin)


def detectar(bus):
    ev = []
    for (vid, tid), g in bus.groupby(KEY, sort=False):
        if len(g) < MIN_STOP_S * FPS:
            continue
        v = g.v.values
        stop = v < V_STOP
        s, e = runs_bool(stop)
        # unir tramos separados por <= GAP_S con avance lento
        i = 0
        merged = []
        for a, b in zip(s, e):
            if merged and a - merged[-1][1] <= GAP_S * FPS and np.nanmax(np.r_[v[merged[-1][1]:a], 0]) < V_CREEP:
                merged[-1][1] = b
            else:
                merged.append([a, b])
        for a, b in merged:
            if b - a < MIN_STOP_S * FPS:
                continue
            seg = g.iloc[a:b]
            ev.append(dict(video=vid, track_id=int(tid), frame_ini=int(seg.frame.iloc[0]), frame_fin=int(seg.frame.iloc[-1]),
                           t_llegada=seg.t.iloc[0], t_salida=seg.t.iloc[-1], x=float(seg.cx_s.median()), y=float(seg.y2_s.median()),
                           ancho_px=float(seg.w.median()), alto_px=float(seg.h.median()), calzada=seg.cz.mode()[0],
                           L_px_m=float(seg.L.median()), v_media_ms=float(np.nanmean(seg.v)),
                           x1=float(seg.x1.median()), y1=float(seg.y1.median()), x2=float(seg.x2.median()), y2b=float(seg.y2.median())))
        i += 1
    return pd.DataFrame(ev)


def unir_fragmentos(ev):
    """Une detenciones del mismo bus partidas por cambio de ID (o por el corte entre archivos de 5 min)."""
    ev = ev.sort_values("t_llegada").reset_index(drop=True)
    parent = list(range(len(ev)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    t0 = ev.t_llegada.values.astype("datetime64[ms]").astype(np.int64) / 1000
    t1 = ev.t_salida.values.astype("datetime64[ms]").astype(np.int64) / 1000
    for i in range(len(ev)):
        for j in range(i + 1, len(ev)):
            if t0[j] - t1[i] > 3 and t0[j] - t1[:i + 1].max() > 3:
                break
            if ev.calzada[i] != ev.calzada[j] or t0[j] - t1[i] > 3:
                continue
            tol = max(25.0, 0.25 * max(ev.ancho_px[i], ev.ancho_px[j]))
            if np.hypot(ev.x[i] - ev.x[j], ev.y[i] - ev.y[j]) < tol:
                parent[find(j)] = find(i)
    ev["grupo"] = [find(i) for i in range(len(ev))]
    agg = []
    for _, g in ev.groupby("grupo"):
        r = g.sort_values("t_llegada").iloc[0].to_dict()
        r["t_salida"] = g.t_salida.max()
        r["tracks"] = ";".join(f"{v}|{t}" for v, t in zip(g.video, g.track_id))
        r["n_fragmentos"] = len(g)
        last = g.sort_values("t_salida").iloc[-1]
        r["video_fin"], r["track_fin"], r["frame_fin"] = last.video, int(last.track_id), int(last.frame_fin)
        agg.append(r)
    out = pd.DataFrame(agg).drop(columns="grupo")
    out["detenido_s"] = (out.t_salida - out.t_llegada).dt.total_seconds() + 1 / FPS
    return out.sort_values("t_llegada").reset_index(drop=True)


def zonas(ev):
    X = np.c_[ev.x, 2 * ev.y]
    lab = fcluster(linkage(X, "single"), 45, "distance")
    ev["cluster"] = lab
    cnt = ev.cluster.value_counts()
    ev.loc[ev.cluster.map(cnt) < 5, "cluster"] = -1
    return ev


def vp_via(sc):
    """Punto de fuga de la vía: eje de la vía cortado con el horizonte de la escena."""
    (x0, y0), (x1, y1) = np.array(sc["road_axis"], float)
    yh = sc["horizonte_y"]
    return np.array([x0 + (yh - y0) * (x1 - x0) / (y1 - y0), yh])


def evidencia(ev, k, sc, act_bus_keys):
    """Cola detrás, vehículos que pasan, caída de velocidad de la franja durante cada detención."""
    # coordenada a lo largo de la vía = distancia en la imagen al punto de fuga de la vía (crece hacia la cámara)
    vp = vp_via(sc)
    k = k.assign(u=np.hypot(k.x - vp[0], k.y - vp[1]))
    ks = k.set_index("sec").sort_index()
    rows = []
    for r in ev.itertuples():
        own = set(r.tracks.split(";"))
        u_bus = float(np.hypot(r.x - vp[0], r.y - vp[1]))
        hacia = r.calzada == "cercana"  # cercana viaja hacia la cámara (u creciente); lejana se aleja
        w = max(r.ancho_px, 30)
        dur = ks.loc[r.t_llegada.floor("1s"):r.t_salida.floor("1s")]
        dur = dur[(dur.cz == r.calzada) & ~(dur.video + "|" + dur.track_id.astype(str)).isin(own)]
        # aguas arriba = de donde vienen los vehículos de esa calzada
        du = (u_bus - dur.u) if hacia else (dur.u - u_bus)
        detras = dur[(du > 0.2 * w) & (du < 4 * w)]
        cerca = dur[(du.abs() < 4 * w)]
        st = detras.groupby(["video", "track_id"]).v.median()
        n_cola = int((st < V_STOP).sum())
        n_cola_bus = int(sum((st < V_STOP) & st.index.map(lambda i: f"{i[0]}|{i[1]}" in act_bus_keys)))
        # pasan al bus: tracks cerca con posición que cruza u_bus mientras se mueven (> 2,5 m/s)
        pas = 0
        for _, g in cerca.groupby(["video", "track_id"]):
            d = (g.u - u_bus) * (1 if hacia else -1)
            if len(g) >= 1 and d.min() < 0 < d.max() and g.v.max() > V_CREEP:
                pas += 1
        frac_det = float((cerca.groupby(["video", "track_id"]).v.median() < V_STOP).mean()) if len(cerca) else np.nan
        v_dur = float(cerca.v.median()) if len(cerca) else np.nan
        base = ks.loc[r.t_llegada - pd.Timedelta("120s"):r.t_salida + pd.Timedelta("120s")]
        base = base[(base.cz == r.calzada)]
        bu = (u_bus - base.u) if hacia else (base.u - u_bus)
        base = base[(bu.abs() < 4 * w) & ((base.index < r.t_llegada) | (base.index > r.t_salida))]
        v_base = float(base.v.median()) if len(base) else np.nan
        rows.append(dict(n_cola_detras=n_cola, n_cola_buses=n_cola_bus, n_pasan=pas, frac_detenidos_cerca=frac_det,
                         n_vecinos=int(cerca.groupby(["video", "track_id"]).ngroups) if len(cerca) else 0,
                         v_franja_durante_kmh=v_dur * 3.6, v_franja_base_kmh=v_base * 3.6))
    out = pd.concat([ev, pd.DataFrame(rows, index=ev.index)], axis=1)
    out["caida_vel_pct"] = (100 * (1 - out.v_franja_durante_kmh / out.v_franja_base_kmh)).round(1)
    return out


def clasificar(r):
    ev = []
    if r.en_bahia:
        ev.append("en bahía demarcada del paradero")
    if r.n_pasan:
        ev.append(f"{r.n_pasan} vehículo(s) lo pasan mientras está detenido")
    if r.n_cola_detras:
        ev.append(f"{r.n_cola_detras} detenido(s) detrás")
    if pd.notna(r.frac_detenidos_cerca):
        ev.append(f"{100 * r.frac_detenidos_cerca:.0f}% de los vecinos detenidos")
    if pd.notna(r.caida_vel_pct):
        ev.append(f"velocidad de la franja {r.v_franja_durante_kmh:.0f} vs {r.v_franja_base_kmh:.0f} km/h base")
    if r.resolucion_baja:
        ev.append("fondo de la imagen: resolución de velocidad baja")
    fr = r.frac_detenidos_cerca if pd.notna(r.frac_detenidos_cerca) else 0
    zt = ZONAS.get(r.zona, {}).get("tipo")
    if r.resolucion_baja and zt:  # fondo: la cinemática no resuelve -> carácter de la zona (revisión visual)
        ev.append(f"zona {r.zona}: {ZONAS[r.zona]['evidencia']}")
        cola = r.n_cola_detras >= 2 or (r.n_cola_detras >= 1 and fr >= 0.5)
        if zt == "semaforo":
            return ("detencion_trafico" if r.n_pasan < 2 else "dudosa"), "; ".join(ev)
        return ("parada_pasajeros" if not cola and fr < 0.5 else "dudosa"), "; ".join(ev)
    cola = r.n_cola_detras >= 2 or (r.n_cola_detras >= 1 and fr >= 0.5)
    if cola and r.n_pasan == 0 and not r.en_bahia:
        c = "detencion_trafico"
    elif r.en_bahia and (r.n_pasan >= 1 or fr < 0.5):
        c = "parada_pasajeros"
    elif r.n_pasan >= 2 and fr < 0.5:
        c = "parada_pasajeros"
    elif r.resolucion_baja and (cola or fr >= 0.5):
        c = "detencion_trafico"
    else:
        c = "dudosa"
    return c, "; ".join(ev)


def arrancada(ev, k):
    """Tras la salida: aceleración media 0->(v a los 5 s) y tiempo hasta 15 km/h, con el track del final."""
    ks = k.set_index(["video", "track_id"]).sort_index()
    a5, t15, v5 = [], [], []
    for r in ev.itertuples():
        try:
            g = ks.loc[(r.video_fin, r.track_fin)].set_index("sec").sort_index()
        except KeyError:
            a5.append(np.nan), t15.append(np.nan), v5.append(np.nan)
            continue
        g = g.loc[r.t_salida.floor("1s"):r.t_salida + pd.Timedelta("6s")]
        if len(g) < 3:
            a5.append(np.nan), t15.append(np.nan), v5.append(np.nan)
            continue
        dt = (g.index - g.index[0]).total_seconds().values
        vv = g.v.rolling(2, min_periods=1).median().values
        j = min(len(g) - 1, int(np.searchsorted(dt, 5)))
        v5.append(vv[j] * 3.6)
        a5.append((vv[j] - vv[0]) / max(dt[j], 1))
        hit = np.flatnonzero(vv * 3.6 >= 15)
        t15.append(dt[hit[0]] if len(hit) else np.nan)
    ev["arranque_v5s_kmh"] = np.round(v5, 1)
    ev["arranque_a_ms2"] = np.round(a5, 2)
    ev["arranque_t15kmh_s"] = t15
    return ev


def clip(job):
    """MP4 640x360 h264 (CPU, libx264) con la caja del bus; job = dict con video, frames, cajas."""
    import cv2
    out = Path(job["out"])
    if out.exists() and out.stat().st_size > 1000:
        return str(out)
    src = glob.glob(str(VIDEOS_DIR / (job["video"] + "*.mp4")))[0]
    cap = cv2.VideoCapture(src)
    cap.set(cv2.CAP_PROP_POS_FRAMES, job["f0"])
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "640x360",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
                          "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-threads", "2", str(out)], stdin=subprocess.PIPE)
    boxes = job["boxes"]
    for f in range(job["f0"], job["f1"] + 1):
        ok, im = cap.read()
        if not ok:
            break
        b = boxes.get(f)
        stopped = job["s0"] <= f <= job["s1"]
        if b is not None:
            cv2.rectangle(im, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (0, 0, 255) if stopped else (0, 200, 255), 3)
        cv2.putText(im, ("DETENIDO " if stopped else "") + job["label"], (20, 690), cv2.FONT_HERSHEY_SIMPLEX, 1.1,
                    (255, 255, 255), 3, cv2.LINE_AA)
        p.stdin.write(cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA).tobytes())
    p.stdin.close()
    p.wait()
    return str(out)


def escena_img(ev, sc, path, zinfo):
    import cv2
    cap = cv2.VideoCapture(glob.glob(str(VIDEOS_DIR / "09.20.00*.mp4"))[0])
    cap.set(cv2.CAP_PROP_POS_FRAMES, 4600)
    ok, im = cap.read()
    ov = im.copy()
    for cz, poly in BAHIAS.items():
        cv2.fillPoly(ov, [np.array(poly, np.int32)], (255, 200, 0))
    im = cv2.addWeighted(ov, 0.25, im, 0.75, 0)
    for cz, poly in BAHIAS.items():
        cv2.polylines(im, [np.array(poly, np.int32)], True, (255, 200, 0), 2, cv2.LINE_AA)
    col = {"parada_pasajeros": (80, 200, 60), "detencion_trafico": (40, 60, 230), "dudosa": (0, 190, 240)}
    for r in ev.itertuples():
        cv2.circle(im, (int(r.x), int(r.y)), int(3 + min(r.detenido_s, 40) / 4), col[r.clasificacion], 2, cv2.LINE_AA)
    for z in zinfo:
        x, y = int(z["x"]), int(z["y"])
        txt = z["zona"] if z["zona"] in ZONAS else ""
        cv2.putText(im, txt, (x + 12, y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(im, txt, (x + 12, y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.imwrite(str(path), im, [cv2.IMWRITE_JPEG_QUALITY, 88])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--site", type=Path, required=True)
    ap.add_argument("--sin-clips", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    sc = json.loads(a.scene.read_text())
    out = a.run / "analysis"
    act = pd.read_parquet(out / "actores.parquet")

    df = cargar(a.run, sc)
    df["w"], df["h"] = df.x2 - df.x1, df.y2 - df.y1
    esc = escala(df, act)
    df["L"] = 0.0
    for cz in df.cz.unique():
        m = df.cz == cz
        df.loc[m, "L"] = L_de(esc, cz, df.loc[m, "y2_s"].fillna(df.loc[m, "y2"]).values)
    df["v"] = df.vpx / df.L
    print("escala px/m:", {cz: (min(e["px_m"]), max(e["px_m"])) for cz, e in esc.items()})

    # --- buses: clase YOLO bus o ficha de tipo bus (directa o del representante del fragmento)
    fichas = pd.concat([pd.read_json(f, lines=True) for f in sorted((a.run / "ficha").glob("*.jsonl"))])
    fichas = fichas.drop_duplicates(KEY, keep="last").set_index(KEY)
    act = act.set_index(KEY)
    rep = act.rep.fillna(act.fusionado_con)
    def ficha_de(key):
        if key in fichas.index:
            return fichas.loc[key]
        r = rep.get(key)
        if isinstance(r, str):
            v, t = r.rsplit("|", 1)
            if (v, int(t)) in fichas.index:
                return fichas.loc[(v, int(t))]
        return None
    es_bus = act.clase_yolo.eq("bus") | act.clase_final.eq("bus")
    fb = fichas[fichas.tipo.isin(BUS_TIPOS)].index
    es_bus = es_bus | act.index.isin(fb)
    bus_keys = set(act.index[es_bus])
    print("tracks de bus:", len(bus_keys))
    act_bus_str = {f"{v}|{t}" for v, t in bus_keys}

    idx = pd.MultiIndex.from_frame(df[KEY])
    bus = df[idx.isin(bus_keys)]
    ev = detectar(bus)
    print("detenciones por track:", len(ev))
    ev = unir_fragmentos(ev)
    print("eventos tras unir fragmentos:", len(ev))

    # ficha del bus
    tipos, comb, marca = [], [], []
    for r in ev.itertuples():
        f = None
        for kk in r.tracks.split(";"):
            v, t = kk.rsplit("|", 1)
            f = ficha_de((v, int(t)))
            if f is not None:
                break
        tipos.append(f.tipo if f is not None and f.tipo in BUS_TIPOS else ("sin_ficha" if f is None else f"otro:{f.tipo}"))
        comb.append(f.combustible if f is not None else "desconocido")
        marca.append(f.marca if f is not None else "")
    ev["tipo_bus"], ev["combustible"] = tipos, comb
    ev["tipo_nombre"] = ev.tipo_bus.map(NOMBRE_TIPO).fillna(ev.tipo_bus)
    ev.loc[ev.combustible.eq("electrico"), "tipo_nombre"] += " eléctrico"

    ev["en_bahia"] = [bool(MPath(BAHIAS[c]).contains_point((x, y))) if c in BAHIAS else False
                      for c, x, y in zip(ev.calzada, ev.x, ev.y)]
    ev["resolucion_baja"] = ev.L_px_m < 4

    # cinemática por segundo de todos los vehículos
    k = por_segundo(df)
    ev = evidencia(ev, k, sc, act_bus_str)
    # zonas: grupos espaciales nombrados por cercanía a anclas revisadas visualmente
    ev = zonas(ev)
    zinfo, nombres = [], {}
    for c, g in ev[ev.cluster > 0].groupby("cluster"):
        x, y = float(g.x.median()), float(g.y.median())
        d = {z: np.hypot(x - v["xy"][0], y - v["xy"][1]) for z, v in ZONAS.items()}
        z = min(d, key=d.get)
        nombre = z if d[z] < 60 and z not in nombres.values() else f"otra{c}"
        nombres[c] = nombre
        zinfo.append(dict(cluster=int(c), zona=nombre, n=len(g), x=x, y=y, calzada=g.calzada.mode()[0]))
    ev["zona"] = ev.cluster.map(nombres).fillna("dispersa")
    ev = ev.drop(columns="cluster")
    cl = ev.apply(clasificar, axis=1, result_type="expand")
    ev["clasificacion"], ev["evidencia"] = cl[0], cl[1]
    ev = arrancada(ev, k)
    ev.insert(0, "evento", [f"P{i:03d}" for i in range(len(ev))])

    cols = ["evento", "video", "track_id", "tracks", "n_fragmentos", "zona", "calzada", "t_llegada", "t_salida", "detenido_s",
            "en_bahia", "tipo_bus", "tipo_nombre", "combustible", "clasificacion", "evidencia", "n_cola_detras", "n_cola_buses",
            "n_pasan", "n_vecinos", "frac_detenidos_cerca", "v_franja_durante_kmh", "v_franja_base_kmh", "caida_vel_pct",
            "arranque_v5s_kmh", "arranque_a_ms2", "arranque_t15kmh_s", "x", "y", "ancho_px", "alto_px", "L_px_m",
            "resolucion_baja", "v_media_ms", "frame_ini", "frame_fin", "video_fin", "track_fin", "x1", "y1", "x2", "y2b"]
    ev = ev[cols]
    ev.to_parquet(out / "paradas_eventos.parquet", index=False)
    ev.to_csv(out / "paradas_eventos.csv", index=False)

    # zonas: caracterización
    zrows = []
    for z, g in ev.groupby("zona"):
        zrows.append(dict(zona=z, calzada=g.calzada.mode()[0], n_eventos=len(g), x=round(g.x.median()), y=round(g.y.median()),
                          pct_en_bahia=round(100 * g.en_bahia.mean(), 1), mediana_s=round(g.detenido_s.median(), 1),
                          p90_s=round(g.detenido_s.quantile(0.9), 1), max_s=round(g.detenido_s.max(), 1),
                          ralenti_total_s=round(g.detenido_s.sum(), 1),
                          pct_parada=round(100 * g.clasificacion.eq("parada_pasajeros").mean(), 1),
                          pct_trafico=round(100 * g.clasificacion.eq("detencion_trafico").mean(), 1),
                          pct_dudosa=round(100 * g.clasificacion.eq("dudosa").mean(), 1),
                          cola_detras_media=round(g.n_cola_detras.mean(), 2), pasan_media=round(g.n_pasan.mean(), 2),
                          frac_vecinos_detenidos=round(g.frac_detenidos_cerca.mean(), 2),
                          pct_resolucion_baja=round(100 * g.resolucion_baja.mean(), 1)))
    zt = pd.DataFrame(zrows).sort_values("n_eventos", ascending=False)
    zt.to_csv(out / "paradas_zonas.csv", index=False)

    # actividad para emisiones: ralentí por zona y tipo, arrancadas
    acts = (ev.groupby(["zona", "tipo_nombre"]).agg(eventos=("evento", "size"), ralenti_s=("detenido_s", "sum"),
                                                   mediana_s=("detenido_s", "median"),
                                                   arrancadas=("arranque_a_ms2", "count"),
                                                   a_arranque_mediana_ms2=("arranque_a_ms2", "median"))
            .round(2).reset_index())
    acts["escape"] = np.where(acts.tipo_nombre.str.contains("eléctrico"), "cero_escape", "combustion")
    acts["fuente_factor_faltante"] = np.where(
        acts.escape == "combustion",
        "factor de ralentí g/h por tecnología (p. ej. MOVES opMode 1 para bus urbano diésel Euro V, o mediciones "
        "PEMS de flota SITP/TransMilenio); no incluido", "no aplica (sin escape)")
    acts.to_csv(out / "paradas_actividad.csv", index=False)
    por_tipo = (ev.assign(escape=np.where(ev.combustible.eq("electrico"), "cero_escape", "combustion"))
                .groupby(["tipo_nombre"]).agg(eventos=("evento", "size"), ralenti_s=("detenido_s", "sum"),
                                              mediana_s=("detenido_s", "median"), p90_s=("detenido_s", lambda x: x.quantile(.9)),
                                              pct_parada=("clasificacion", lambda x: 100 * x.eq("parada_pasajeros").mean()),
                                              pct_trafico=("clasificacion", lambda x: 100 * x.eq("detencion_trafico").mean()),
                                              a_arranque_ms2=("arranque_a_ms2", "median"))
                .round(1).reset_index())
    por_tipo.to_csv(out / "paradas_por_tipo.csv", index=False)
    (out / "paradas_escala.json").write_text(json.dumps(
        {"metodo": "L(y) = p85(px/s carros en franja de 10 px) / p85(vel. regla, carros, calzada)", "umbral_detenido_ms": V_STOP,
         "min_s": MIN_STOP_S, "bahias": BAHIAS, "escala": esc}, ensure_ascii=False, indent=1))

    # ---- sitio
    site = a.site
    (site / "clips").mkdir(parents=True, exist_ok=True)
    (site / "revision").mkdir(exist_ok=True)
    escena_img(ev, sc, site / "escena_paradas.jpg", [z for z in zinfo if z["n"] >= 5])

    if not a.sin_clips:
        bk = df[idx.isin(bus_keys)].set_index(KEY)
        jobs = []
        for r in ev.itertuples():
            v0, t0 = r.tracks.split(";")[0].rsplit("|", 1)
            fr = bk.loc[[(v0, int(t0))] + ([(r.video_fin, r.track_fin)] if r.video_fin == v0 else [])]
            boxes = {int(f): (x1, y1, x2, y2) for f, x1, y1, x2, y2 in fr[["frame", "x1", "y1", "x2", "y2"]].itertuples(index=False)}
            s0 = r.frame_ini
            s1 = r.frame_fin if r.video_fin == v0 else 5999
            dur = (s1 - s0) / FPS
            if dur <= 6:
                mid = (s0 + s1) // 2
                f0, f1 = mid - 4 * FPS, mid + 4 * FPS
            else:  # llegada + primeros segundos detenido y la salida no cabe: 2 s antes, 8 s después
                f0, f1 = s0 - 2 * FPS, s0 + 8 * FPS
                if dur <= 10:
                    f1 = s1 + 2 * FPS
            f0, f1 = max(0, f0), min(5999, f1)
            jobs.append(dict(out=str(site / "clips" / f"{r.evento}.mp4"), video=v0, f0=int(f0), f1=int(f1), s0=int(s0),
                             s1=int(s1), boxes=boxes, label=f"{r.evento} zona {r.zona} {r.detenido_s:.0f}s"))
        with Pool(a.workers) as p:
            for i, _ in enumerate(p.imap_unordered(clip, jobs)):
                if i % 50 == 0:
                    print("clips", i, "/", len(jobs), flush=True)

    # datos para la página
    def iso(t):
        return t.strftime("%H:%M:%S")
    data = {
        "generado": pd.Timestamp.now().isoformat(timespec="seconds"),
        "metodo": {"umbral_ms": V_STOP, "min_s": MIN_STOP_S, "gap_s": GAP_S, "v_creep_ms": V_CREEP},
        "escala": esc,
        "zonas": zt.to_dict("records"),
        "zonas_def": {z: {k: v for k, v in d.items() if k != "xy"} for z, d in ZONAS.items()},
        "por_tipo": por_tipo.to_dict("records"),
        "n_tracks_bus": len(bus_keys),
        "actividad": acts.to_dict("records"),
        "eventos": [dict(id=r.evento, video=r.video, track=int(r.track_id), zona=r.zona, calzada=r.calzada,
                         lleg=iso(r.t_llegada), sal=iso(r.t_salida), s=round(r.detenido_s, 1), bahia=bool(r.en_bahia),
                         tipo=r.tipo_nombre, comb=r.combustible, cls=r.clasificacion, ev=r.evidencia, cola=int(r.n_cola_detras),
                         pasan=int(r.n_pasan), vdur=None if pd.isna(r.v_franja_durante_kmh) else round(r.v_franja_durante_kmh, 1),
                         vbase=None if pd.isna(r.v_franja_base_kmh) else round(r.v_franja_base_kmh, 1),
                         caida=None if pd.isna(r.caida_vel_pct) else float(r.caida_vel_pct),
                         a=None if pd.isna(r.arranque_a_ms2) else float(r.arranque_a_ms2),
                         fondo=bool(r.resolucion_baja), clip=f"clips/{r.evento}.mp4",
                         sec=round((r.t_llegada - pd.Timestamp("2023-09-08 07:40:00")).total_seconds(), 1))
                    for r in ev.itertuples()],
    }
    (site / "data_paradas.json").write_text(json.dumps(data, ensure_ascii=False))
    ev.to_csv(site / "paradas_eventos.csv", index=False)
    zt.to_csv(site / "paradas_zonas.csv", index=False)
    acts.to_csv(site / "paradas_actividad.csv", index=False)
    por_tipo.to_csv(site / "paradas_por_tipo.csv", index=False)
    print(zt.to_string())
    print(ev.groupby(["zona", "clasificacion"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
