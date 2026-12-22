"""Imágenes para la página de descargas: miniatura de datos o foto real de lo que contiene cada CSV (640x360)."""
import json
import os
from pathlib import Path

import cv2
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RES = Path("/datos/20230908/resultados")
D = RES / "datos"
OUT = RES / "descargas" / "img"
OUT.mkdir(parents=True, exist_ok=True)
RUN = Path(os.environ.get("VIALAB_RUN", "/opt/vialab/runs/20230908_v2"))
C = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
BG, INK, MUT, GRID = "#fcfcfb", "#1d1d1b", "#6f6e69", "#e7e6e1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUT,
                     "xtick.color": MUT, "ytick.color": MUT, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": .8, "axes.axisbelow": True})


def fig():
    f, ax = plt.subplots(figsize=(6.4, 3.6), dpi=100)
    f.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    return f, ax


def save(f, name):
    f.tight_layout(pad=.8)
    f.savefig(OUT / f"{name}.png", facecolor=BG)
    plt.close(f)


def collage(paths, name, cols=4, rows=2, labels=None):
    W, H = 640, 360
    cw, ch = W // cols, H // rows
    canvas = np.full((H, W, 3), 24, np.uint8)
    for i, p in enumerate(paths[: cols * rows]):
        im = cv2.imread(str(p))
        if im is None:
            continue
        s = min((cw - 6) / im.shape[1], (ch - 6) / im.shape[0])
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        r, c = divmod(i, cols)
        y0 = r * ch + (ch - im.shape[0]) // 2
        x0 = c * cw + (cw - im.shape[1]) // 2
        canvas[y0:y0 + im.shape[0], x0:x0 + im.shape[1]] = im
        if labels:
            t = labels[i]
            cv2.putText(canvas, t, (c * cw + 6, r * ch + ch - 8), 0, .42, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(canvas, t, (c * cw + 6, r * ch + ch - 8), 0, .42, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(OUT / f"{name}.jpg"), canvas, [cv2.IMWRITE_JPEG_QUALITY, 88])


def frame(video, t_s, name, crop=None):
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_MSEC, t_s * 1000)
    ok, im = cap.read()
    if ok:
        if crop:
            x0, y0, x1, y1 = crop
            im = im[y0:y1, x0:x1]
        im = cv2.resize(im, (640, 360), interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(OUT / f"{name}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 86])


TIP = [("n_carro", "Carro"), ("n_taxi", "Taxi"), ("n_moto", "Moto"), ("n_bus", "Bus"), ("n_camion", "Camión"), ("n_bicicleta", "Bici")]

# series maestras: área apilada por tipo
for b, lab in [("10s", "10 s"), ("1min", "1 min"), ("5min", "5 min")]:
    S = pd.read_csv(D / f"serie_maestra_{b}.csv", parse_dates=["inicio_intervalo"])
    x = S.inicio_intervalo
    if b == "10s":
        S = S.set_index("inicio_intervalo").rolling(30, min_periods=1, center=True).mean().reset_index()
    f, ax = fig()
    ax.stackplot(x, *[S[k] for k, _ in TIP], labels=[l for _, l in TIP], colors=C[:6], alpha=.9, linewidth=0)
    ax.set_ylabel(f"actores por {lab}")
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
    ax.legend(ncol=6, loc="upper center", bbox_to_anchor=(.5, 1.13), frameon=False, fontsize=8.5, handlelength=1)
    save(f, f"serie_maestra_{b}.csv")

# densidad
Dn = pd.read_csv(D / "densidad_por_segundo.csv")
f, ax = fig()
for k, l, c in [("dens_cercana", "Cercana", C[0]), ("dens_central", "Ciclorruta", C[1]), ("dens_lejana", "Lejana", C[2])]:
    ax.plot(Dn[k].rolling(300, min_periods=1, center=True).mean().values, color=c, lw=1.8, label=l)
tk = np.arange(0, 8401, 1800)
ax.set_xticks(tk, [f"{7 + (40 + t // 60) // 60:02d}:{(40 + t // 60) % 60:02d}" for t in tk])
ax.set_ylabel("vehículos en escena")
ax.legend(frameon=False, fontsize=9)
save(f, "densidad_por_segundo.csv")

# velocidades por tipo y calzada
V = pd.read_csv(D / "velocidades_por_tipo_calzada.csv")
V = V[V.n >= 20].sort_values("mediana")
f, ax = fig()
y = np.arange(len(V))
ax.hlines(y, V.p15, V.p85, color=[C[0] if z == "cercana" else C[2] if z == "lejana" else C[1] for z in V.calzada], lw=5, alpha=.5)
ax.scatter(V.mediana, y, color=INK, s=18, zorder=3)
ax.set_yticks(y, [f"{t} · {z}" for t, z in zip(V.tipo_simple, V.calzada)], fontsize=8)
ax.set_xlabel("km/h (p15 – mediana – p85)")
save(f, "velocidades_por_tipo_calzada.csv")

H = pd.read_csv(D / "histograma_velocidades.csv")
f, ax = fig()
piv = H.pivot_table(index="desde_kmh", columns="tipo_simple", values="actores", aggfunc="sum").fillna(0)
bottom = np.zeros(len(piv))
for i, t in enumerate([t for t in ["carro", "taxi", "moto", "bus", "camion", "bicicleta"] if t in piv]):
    ax.bar(piv.index + 1, piv[t], width=1.8, bottom=bottom, color=C[i], label=t)
    bottom += piv[t].values
ax.set_xlabel("km/h")
ax.set_ylabel("actores")
ax.legend(ncol=6, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(.5, 1.12))
save(f, "histograma_velocidades.csv")

K = pd.read_csv(D / "cinematica_por_segundo.csv")
f, ax = fig()
for i, cl in enumerate(["carro", "moto", "bus", "camion"]):
    k = K[K.clase_yolo == cl].sample(min(800, (K.clase_yolo == cl).sum()), random_state=0)
    ax.scatter(k.v_kmh, k.vsp_kwt.clip(-20, 40), s=5, alpha=.45, color=C[[0, 1, 3, 6][i]], label=cl)
ax.set_xlabel("velocidad (km/h)")
ax.set_ylabel("VSP (kW/t)")
ax.legend(frameon=False, fontsize=8.5, markerscale=3)
save(f, "cinematica_por_segundo.csv")

OP = pd.read_csv(D / "modos_operacion_por_clase.csv")
grp = {"Frenado": [0], "Ralentí": [1], "Crucero <25 mph": [11, 12], "Acel. <25 mph": [13, 14, 15, 16], "25–50 mph": list(range(21, 31))}
f, ax = fig()
cls = ["carro", "moto", "bus", "camion"]
left = np.zeros(4)
for i, (g, ids) in enumerate(grp.items()):
    v = np.array([OP[(OP.clase_yolo == c) & OP.opmode.isin(ids)].pct_de_la_clase.sum() for c in cls])
    ax.barh(cls, v, left=left, color=[C[7], "#9a9990", C[0], C[3], C[2]][i], label=g, height=.6)
    left += v
ax.set_xlabel("% del tiempo observado")
ax.legend(ncol=5, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(.5, 1.14))
ax.grid(axis="y", visible=False)
save(f, "modos_operacion_por_clase.csv")

VB = pd.read_csv(D / "vsp_histograma.csv")
f, ax = fig()
for i, cl in enumerate(["carro", "moto", "bus", "camion"]):
    v = VB[VB.clase_yolo == cl]
    ax.plot(v.desde_kw_t + 1, v.vehiculo_segundos / v.vehiculo_segundos.sum() * 100, color=C[[0, 1, 3, 6][i]], lw=2, label=cl)
ax.set_xlabel("VSP (kW/t)")
ax.set_ylabel("% del tiempo")
ax.legend(frameon=False, fontsize=9)
save(f, "vsp_histograma.csv")

FL = pd.read_csv(D / "flota_composicion.csv")
t = FL.groupby("tipo").vehiculos.sum().sort_values().tail(10)
f, ax = fig()
ax.barh([s.replace("_", " ")[:24] for s in t.index], t.values, color=C[0], height=.65)
ax.set_xlabel("vehículos")
ax.grid(axis="y", visible=False)
save(f, "flota_composicion.csv")

AN = pd.read_csv(D / "anio_modelo.csv")
piv = AN.pivot_table(index="anio", columns="clase_yolo", values="vehiculos", aggfunc="sum").fillna(0)
piv = piv[(piv.index >= 1995) & (piv.index <= 2024)]
f, ax = fig()
bottom = np.zeros(len(piv))
for i, cl in enumerate([c for c in ["carro", "moto", "bus", "camion"] if c in piv]):
    ax.bar(piv.index, piv[cl], bottom=bottom, color=C[[0, 1, 3, 6][i]], label=cl, width=.85)
    bottom += piv[cl].values
ax.set_xlabel("año de modelo estimado")
ax.legend(frameon=False, fontsize=9)
save(f, "anio_modelo.csv")

Q = pd.read_csv(D / "quien_emite.csv")
order = ["carro", "moto", "bus", "camion", "bus_electrico"]
Q = Q.set_index("grupo").reindex([o for o in order if o in Q.grupo.values])
f, ax = fig()
rows = [("Tráfico", "pct_trafico"), ("NOx", "pct_NOx"), ("PM2.5", "pct_PM25"), ("CO₂", "pct_CO2")]
for j, (lab, col) in enumerate(rows):
    left = 0
    for i, g in enumerate(Q.index):
        v = Q.at[g, col]
        ax.barh(lab, v, left=left, color=C[[0, 1, 3, 6, 5][i]], height=.6, label=g if j == 0 else None)
        if v > 8:
            ax.text(left + v / 2, j, f"{v:.0f}%", ha="center", va="center", color="white", fontsize=9, fontweight="bold")
        left += v
ax.invert_yaxis()
ax.set_xlim(0, 100)
ax.set_xlabel("%")
ax.grid(axis="y", visible=False)
ax.legend(ncol=5, frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(.5, 1.13))
save(f, "quien_emite.csv")

FE = pd.read_csv(D / "factores_emision_eea2023.csv")
sel = [("bus_estandar_diesel", "Bus diésel"), ("camion_rigido_12_14t", "Camión 12–14 t"), ("auto_diesel", "Auto diésel"),
       ("auto_gasolina_pequeno", "Auto gasolina"), ("moto_4t_menor_250", "Moto <250 cc")]
f, ax = fig()
for i, (k, l) in enumerate(sel):
    s = FE[(FE.categoria == k) & FE.tecnologia.str.match(r"Euro (I|II|III|IV|V|1|2|3|4|5)$")]
    ax.plot(range(len(s)), s.NOx.values, marker="o", ms=4, color=C[i], lw=2, label=l)
ax.set_yscale("log")
ax.set_xticks(range(5), ["Euro 1/I", "2/II", "3/III", "4/IV", "5/V"])
ax.set_ylabel("NOx (g/km, log)")
ax.legend(frameon=False, fontsize=8.5, ncol=2)
save(f, "factores_emision_eea2023.csv")

R = pd.read_csv(D / "doble_validacion_resumen.csv", index_col=0).drop(index="total", errors="ignore")
R = R.loc[[i for i in ["carro", "moto", "bus", "camion", "bicicleta"] if i in R.index]]
f, ax = fig()
x = np.arange(len(R))
for i, (col, lab) in enumerate([("juego_A", "Juego A (cercano)"), ("juego_B", "Juego B (lejano)"), ("combinado", "Combinado")]):
    ax.bar(x + (i - 1) * .27, R[col], width=.25, color=[C[2], C[4], C[0]][i], label=lab)
ax.set_xticks(x, R.index)
ax.set_ylabel("actores")
ax.legend(frameon=False, fontsize=9)
ax.grid(axis="x", visible=False)
save(f, "doble_validacion_resumen.csv")

CD = pd.read_csv(D / "comparacion_detectores.csv")
nom = {"yolo11x": "YOLO11x", "yolo26x": "YOLO26x", "rfdetr_large": "RF-DETR L", "yolo11x_mosaico": "YOLO11x+mosaico", "locateanything": "NVIDIA LocateAnything"}
CD = CD.sort_values("recall_total_%")
f, ax = fig()
ax.barh([nom.get(m, m) for m in CD.modelo], CD["recall_total_%"], color=C[0], height=.6)
for i, v in enumerate(CD["recall_total_%"]):
    ax.text(v - 1, i, f"{v:.1f} %", ha="right", va="center", color="white", fontsize=9, fontweight="bold")
ax.set_xlim(50, 100)
ax.set_xlabel("% de objetos reales encontrados")
ax.grid(axis="y", visible=False)
save(f, "comparacion_detectores.csv")

# ---- fotos reales
A = pd.read_csv(D / "actores_contados.csv")
pick = []
for tipo, n in [("carro", 1), ("taxi", 1), ("moto", 2), ("bus", 1), ("camion", 1), ("bicicleta", 1), ("patineta", 1)]:
    s = A[(A.tipo_simple == tipo) & (A.validacion_lineas == "validado_3_lineas")].sample(n * 4, random_state=3)
    for r in s.itertuples():
        p = sorted((RUN / "crops_multi" / r.video).glob(f"{r.track_id}_*.jpg"))
        if p:
            im = cv2.imread(str(p[-1]))
            if im is not None and im.shape[0] > 70:
                pick.append((p[-1], tipo))
            if sum(1 for _, t in pick if t == tipo) >= n:
                break
collage([p for p, _ in pick], "actores_contados.csv", labels=[t for _, t in pick])
mm = A[A.marca.notna() & ~A.marca.astype(str).str.contains("desconoc", case=False) & A.modelo.notna()]
top = mm.groupby(["marca", "modelo"]).size().sort_values(ascending=False).head(8).index
ps, ls = [], []
for marca, modelo in top:
    r = mm[(mm.marca == marca) & (mm.modelo == modelo)].iloc[0]
    p = sorted((RUN / "crops_multi" / r.video).glob(f"{r.track_id}_*.jpg"))
    if p:
        ps.append(p[-1])
        ls.append(f"{marca} {modelo}"[:22])
collage(ps, "marcas_modelos.csv", labels=ls)
im = cv2.imread(str(RUN / "cruce_AB" / "verificacion_moto_pares.jpg"))
if im is not None:
    cv2.imwrite(str(OUT / "verificacion_motos_solo_B.csv.jpg"), cv2.resize(im[:280, :560], (640, 320)), [cv2.IMWRITE_JPEG_QUALITY, 88])
rv = json.load(open(RES / "hub" / "revision" / "items.json"))
ps = [RES / "hub" / it["crop"] for it in rv if it["clase_ia"] in ("patineta_electrica", "bicicleta_electrica", "moto_electrica", "bicitaxi_o_carga")][:: 12][:8]
collage(ps, "revisiones_humanas.csv")
ob = Path("/opt/vialab/bench/frames")
fr = sorted(ob.glob("*.jpg"))
if fr:
    dets = json.load(open("/opt/vialab/bench/det_yolo11x_mosaico.json"))["cajas"]
    im = cv2.imread(str(fr[40]))
    for x1, y1, x2, y2, c, _ in dets.get(fr[40].name, []):
        cv2.rectangle(im, (int(x1), int(y1)), (int(x2), int(y2)), (255, 0, 255), 2)
    cv2.imwrite(str(OUT / "objetos_comparacion_detectores.csv.jpg"), cv2.resize(im, (640, 360)), [cv2.IMWRITE_JPEG_QUALITY, 86])

# fotogramas de los videos
frame(RES / "lineas" / "timelapse_ab_x10.mp4", 300, "doble_validacion_por_actor.csv", crop=(0, 0, 1280, 720))
frame(RES / "evaluacion" / "videos" / "seg_0810.mp4", 40, "conteos_manuales.csv")
frame(RES / "hub" / "timelapse_x10.mp4", 200, "hero", crop=(0, 0, 1280, 720))
for v, t in [("hub/timelapse_x10.mp4", 200), ("lineas/timelapse_ab_x10.mp4", 300), ("hub/dia_completo.mp4", 2000), ("lineas/dia_completo_ab.mp4", 3000),
             ("modelos/yolo11x.mp4", 60), ("modelos/yolo26x.mp4", 60), ("modelos/locateanything.mp4", 60)]:
    frame(RES / v, t, "video_" + v.replace("/", "_"))
print(sorted(p.name for p in OUT.iterdir()))
