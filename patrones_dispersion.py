"""Patrones periódicos del tráfico, emisión segundo a segundo, dispersión cerca de la vía y efecto de las paradas de bus.

Entrada (corrida v2): analysis/actores.parquet, emisiones_vehiculos.parquet, paradas_eventos.parquet,
resultados/datos/densidad_por_segundo.csv. Salida: resultados/patrones/ (CSV, PNG, resumen.json).

1. Periodicidad: autocorrelación y espectro del flujo por segundo de cada corriente; periodo dominante
   (ciclo semafórico), su estabilidad en la mañana, perfil plegado por fase del ciclo, pelotones.
2. Emisión: fuerza de fuente lineal Q(t) [g/m/s] = Σ FE[g/km]/1000 de los vehículos que cruzan en cada segundo.
3. Dispersión: fuente lineal gaussiana a nivel del suelo con reflexión (C = 2Q / (√(2π) u σz)), σz urbano de
   Briggs (McElroy-Pooler) más mezcla inicial por el tráfico σz0, retardo x/u y suavizado temporal σy/u.
   Escenarios meteorológicos supuestos (no hay datos de viento); los resultados son incrementos sobre el fondo.
4. Paradas de bus: consumo instantáneo por potencia (frenado, ralentí, arranque) frente a pasar sin parar;
   el exceso de combustible se convierte a NOx/PM con el factor de emisión de ese bus (g/km ÷ combustible/km).
"""
import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RES = Path("/datos/20230908/resultados")
T0 = pd.Timestamp("2023-09-08 07:40:00")
N = 140 * 60  # 07:40-10:00 en segundos
POL = ["NOx", "PM2.5", "CO2"]
C = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6", "#e34948", "#008300"]
BG, INK, MUT, GRID = "#fcfcfb", "#1d1d1b", "#6f6e69", "#e7e6e1"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUT,
                     "xtick.color": MUT, "ytick.color": MUT, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": .8, "axes.axisbelow": True,
                     "legend.frameon": False})

# corrientes principales (las otras combinaciones calzada/sentido son marginales o contravías)
FLUJOS = {"cercana_hacia_camara": ("cercana", "hacia_camara", "Calzada cercana (hacia la cámara)"),
          "lejana_alejandose": ("lejana", "alejandose", "Calzada lejana (alejándose)"),
          "central": ("central", None, "Cicloruta central (ambos sentidos)")}

# ---- geometría supuesta (m, perpendicular a la vía, 0 = borde de la calzada cercana, acera cercana negativa)
Y_FUENTE = {"cercana": 5.0, "central": 12.0, "lejana": 20.0}
SIGMA_Z0 = 1.5  # mezcla inicial por la estela de los vehículos
DIST = [3, 5, 10, 20, 35, 50, 75, 100]  # receptores en la acera cercana: metros desde el borde de la calzada
# Briggs (McElroy-Pooler, urbano)
SZ = {"C": lambda x: 0.20 * x, "D": lambda x: 0.14 * x / np.sqrt(1 + 0.0003 * x), "E": lambda x: 0.08 * x / np.sqrt(1 + 0.0015 * x)}
SY = {"C": lambda x: 0.22 * x / np.sqrt(1 + 0.0004 * x), "D": lambda x: 0.16 * x / np.sqrt(1 + 0.0004 * x),
      "E": lambda x: 0.11 * x / np.sqrt(1 + 0.0004 * x)}
ESCENARIOS = {  # nombre: (lista de (hasta_segundo, clase, u m/s), ángulo viento-vía en grados)
    "estable_u1": ([(N, "E", 1.0)], 90, "Estable (inversión), viento 1 m/s"),
    "neutra_u1.5": ([(N, "D", 1.5)], 90, "Neutra, viento 1,5 m/s"),
    "neutra_u3": ([(N, "D", 3.0)], 90, "Neutra, viento 3 m/s"),
    "convectiva_u2": ([(N, "C", 2.0)], 90, "Ligeramente inestable, viento 2 m/s"),
    "manana_tipica": ([(40 * 60, "E", 1.0), (90 * 60, "D", 1.5), (N, "C", 2.0)], 90,
                      "Mañana típica: estable hasta 08:20, neutra hasta 09:10, inestable después"),
    "manana_tipica_45": ([(40 * 60, "E", 1.0), (90 * 60, "D", 1.5), (N, "C", 2.0)], 45, "Mañana típica, viento a 45° de la vía"),
}

# ---- modelo de consumo de bus (supuestos, ver resumen.json)
RHO, G, CR, LHV, ETA = 0.95, 9.81, 0.008, 43e3, 0.30  # aire a 2.600 m, rodadura, J/g diésel, eficiencia tanque-rueda
BUS = {"bus_midi_diesel": (10000, 4.5), "default": (16000, 6.0)}  # masa kg (con pasajeros), CdA m²
IDLE_G_S = {"bus_midi_diesel": 0.35, "default": 0.58}  # ~1,5 y ~2,5 L/h de diésel en ralentí
CAR = (1300, 0.7, 0.14)  # masa, CdA, ralentí g/s (~0,6 L/h)
A_DEC = 1.0


def fig(w=7.2, h=3.4):
    f, ax = plt.subplots(figsize=(w, h), dpi=110)
    f.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    return f, ax


def save(f, out, name):
    f.tight_layout(pad=.8)
    f.savefig(out / f"{name}.png", facecolor=BG)
    plt.close(f)


def acf(x, maxlag):
    x = x - x.mean()
    d = np.dot(x, x)
    return np.array([1.0] + [np.dot(x[:-k], x[k:]) / d for k in range(1, maxlag)])


def periodo(r, lo=60, hi=200):
    k = lo + int(np.argmax(r[lo:hi]))
    y0, y1, y2 = r[k - 1], r[k], r[k + 1]  # interpolación parabólica del pico
    den = y0 - 2 * y1 + y2
    return k + (0.5 * (y0 - y2) / den if den else 0.0), float(y1)


def serie(df, col=None):
    s = ((df.t_cruce - T0).dt.total_seconds()).astype(int).clip(0, N - 1)
    return np.bincount(s, weights=None if col is None else df[col].values, minlength=N)[:N].astype(float)


# ---------------------------------------------------------------- 1. periodicidad
def periodicidad(c, dens, out, R):
    filas, acfs, perfiles = [], {}, {}
    xs = {}
    for k, (cz, se, nom) in FLUJOS.items():
        g = c[(c.calzada == cz) & ((c.sentido == se) if se else True)]
        x = serie(g)
        xs[k] = x
        r = acf(np.convolve(x, np.ones(10) / 10, "same"), 400)
        acfs[k] = r
        T, fuerza = periodo(r)
        hw = np.diff(np.sort(((g.t_cruce - T0).dt.total_seconds()).values))
        c10 = x[: N // 10 * 10].reshape(-1, 10).sum(1)
        filas.append({"corriente": nom, "vehiculos": len(g), "periodo_s": round(T, 1), "acf_en_periodo": round(fuerza, 3),
                      "acf_en_2periodos": round(float(r[int(round(2 * T))]), 3),
                      "frac_intervalos_menores_2s": round(float((hw < 2).mean()), 3),
                      "cv_intervalos": round(float(hw.std() / hw.mean()), 2),
                      "indice_dispersion_10s": round(float(c10.var() / c10.mean()), 2)})
    tab = pd.DataFrame(filas)
    T = float(np.median(tab.periodo_s))
    R["periodo_global_s"] = round(T, 1)
    tab.to_csv(out / "periodicidad_corrientes.csv", index=False)

    # estabilidad en la mañana: ventanas de 20 min cada 5 min
    win = []
    tot = sum(xs.values())
    for i0 in range(0, N - 1200 + 1, 300):
        r = acf(np.convolve(tot[i0:i0 + 1200], np.ones(10) / 10, "same"), 260)
        Tw, fw = periodo(r)
        win.append({"desde": (T0 + pd.Timedelta(seconds=i0)).strftime("%H:%M"),
                    "hasta": (T0 + pd.Timedelta(seconds=i0 + 1200)).strftime("%H:%M"), "periodo_s": round(Tw, 1), "acf": round(fw, 3)})
    W = pd.DataFrame(win)
    W.to_csv(out / "periodo_ventanas_20min.csv", index=False)

    # desfase entre corrientes (correlación cruzada de la cercana contra la lejana)
    a, b = [np.convolve(xs[k], np.ones(10) / 10, "same") for k in ("cercana_hacia_camara", "lejana_alejandose")]
    a, b = a - a.mean(), b - b.mean()
    lags = np.arange(-int(T // 2), int(T // 2) + 1)
    cc = [np.dot(a[max(0, -l):N - max(0, l)], b[max(0, l):N - max(0, -l)]) / np.sqrt(np.dot(a, a) * np.dot(b, b)) for l in lags]
    R["desfase_lejana_menos_cercana_s"] = int(lags[int(np.argmax(cc))])
    R["correlacion_cruzada_max"] = round(float(max(cc)), 3)

    # perfil plegado por fase del ciclo (fase 0 = inicio de la mañana; se recentra en el máximo de la cercana)
    fase = (np.arange(N) % T)
    bins = np.arange(0, T + 5, 5)
    idx = np.digitize(fase, bins) - 1
    nb = len(bins) - 1
    prof = {}
    for k, x in xs.items():
        prof[k] = np.array([x[idx == i].mean() * 3600 for i in range(nb)])  # veh/h
    for cz in ("cercana", "lejana"):
        d = dens[f"dens_{cz}"].values[:N]
        prof[f"densidad_{cz}"] = np.array([np.nanmean(d[idx == i]) for i in range(nb)])
    P = pd.DataFrame({"fase_s": bins[:-1], **{f"flujo_{k}_veh_h" if not k.startswith("densidad") else f"{k}_veh": v for k, v in prof.items()}})
    for k in ("cercana_hacia_camara", "lejana_alejandose"):
        v = prof[k]
        on = v > 0.5 * v.max()
        R[f"frac_ciclo_con_flujo_alto_{k}"] = round(float(on.mean()), 2)
    P.to_csv(out / "perfil_ciclo.csv", index=False)

    # gráficas
    f, ax = fig()
    for i, (k, r) in enumerate(acfs.items()):
        ax.plot(np.arange(len(r)), r, color=C[i], lw=1.6, label=FLUJOS[k][2])
    for m in (1, 2, 3):
        ax.axvline(m * T, color=MUT, lw=.8, ls="--")
    ax.set_xlabel("desfase (s)")
    ax.set_ylabel("autocorrelación del flujo")
    ax.set_title(f"El flujo se repite cada {T:.0f} s (ciclo semafórico)", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=8)
    save(f, out, "g1_autocorrelacion")

    f, ax = fig()
    for i, k in enumerate(FLUJOS):
        ax.plot(P.fase_s, P[f"flujo_{k}_veh_h"], color=C[i], lw=2, label=FLUJOS[k][2])
    ax2 = ax.twinx()
    ax2.plot(P.fase_s, P.densidad_cercana_veh, color=C[3], lw=1.2, ls="--", label="vehículos presentes, calzada cercana")
    ax2.plot(P.fase_s, P.densidad_lejana_veh, color=C[4], lw=1.2, ls="--", label="vehículos presentes, calzada lejana")
    ax2.set_ylabel("vehículos en la zona", color=MUT)
    ax2.grid(False)
    ax.set_xlabel(f"segundo dentro del ciclo de {T:.0f} s")
    ax.set_ylabel("flujo (veh/h)")
    ax.set_title("Un ciclo promedio: pelotón en verde, vacío en rojo", loc="left", fontsize=11, color=INK)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=7, loc="upper right")
    save(f, out, "g2_ciclo_promedio")

    f, ax = fig(7.2, 3.0)
    xx = np.arange(len(W))
    ax.plot(xx, W.periodo_s, color=C[0], lw=2, marker="o", ms=3)
    ax.set_ylim(T - 30, T + 30)
    ax.set_ylabel("periodo (s)")
    ax2 = ax.twinx()
    ax2.bar(xx, W.acf, color=C[1], alpha=.25, width=.8)
    ax2.set_ylim(0, 1)
    ax2.set_ylabel("fuerza del ciclo (acf)", color=MUT)
    ax2.grid(False)
    ax.set_xticks(xx[::3])
    ax.set_xticklabels(W.desde[::3])
    ax.set_title("El ciclo es estable toda la mañana", loc="left", fontsize=11, color=INK)
    save(f, out, "g3_estabilidad_ciclo")
    return tab, xs, T, P


# ---------------------------------------------------------------- 2. emisión
def emision(e, out, R):
    Q = {}
    for p in POL:
        for cz in Y_FUENTE:
            Q[(p, cz)] = serie(e[e.calzada == cz], p) / 1000.0  # g/m/s (Σ g/km ÷ 1000 por cada segundo)
    grp = np.where(e.clase_yolo.isin(["bus", "camion"]), "pesados", np.where(e.clase_yolo == "moto", "motos", "livianos"))
    tot = {p: sum(Q[(p, cz)] for cz in Y_FUENTE) for p in POL}
    S = pd.DataFrame({"t": (T0 + pd.to_timedelta(np.arange(N), "s")).strftime("%H:%M:%S"),
                      **{f"Q_{p}_g_m_s": tot[p] for p in POL}})
    for gname in ("pesados", "livianos", "motos"):
        S[f"Q_NOx_{gname}_g_m_s"] = serie(e[grp == gname], "NOx") / 1000.0
    S.to_csv(out / "emision_1s.csv", index=False)
    # concentración del NOx en pocos eventos: % de la emisión del día en el 5 % de segundos más altos
    q = np.sort(tot["NOx"])[::-1]
    R["frac_NOx_en_5pct_segundos"] = round(float(q[: N // 20].sum() / q.sum()), 3)
    R["Q_NOx_medio_g_m_s"] = float(tot["NOx"].mean())
    R["Q_PM25_medio_g_m_s"] = float(tot["PM2.5"].mean())
    # mañana a 5 min: flujo, emisión
    return Q, S


# ---------------------------------------------------------------- 3. dispersión
def kernel(dist, cls, u, ang):
    """Concentración por unidad de fuente [s/m] y retardo/suavizado para un receptor a 'dist' m de la fuente."""
    s = np.sin(np.radians(ang))
    x = dist / s  # recorrido a lo largo del viento
    sz = np.sqrt(SIGMA_Z0 ** 2 + SZ[cls](x) ** 2)
    k = 2.0 / (np.sqrt(2 * np.pi) * u * sz * s)
    return k, x / u, max(1.0, SY[cls](x) / u)


def convolve_delay(q, delay, sig):
    n = int(np.ceil(delay + 4 * sig)) + 1
    t = np.arange(n)
    w = np.exp(-0.5 * ((t - delay) / sig) ** 2)
    w /= w.sum()
    return np.convolve(q, w)[: len(q)]


def dispersion(Q, out, R, T):
    res, series = [], {}
    for esc, (tramos, ang, nom) in ESCENARIOS.items():
        for d in DIST:
            conc = {p: np.zeros(N) for p in POL}
            i0 = 0
            for hasta, cls, u in tramos:
                for cz, y in Y_FUENTE.items():
                    k, dl, sg = kernel(d + y, cls, u, ang)
                    for p in POL:
                        c = convolve_delay(Q[(p, cz)], dl, sg) * k
                        conc[p][i0:hasta] += c[i0:hasta]
                i0 = hasta
            ug = {p: conc[p] * 1e6 for p in POL}  # µg/m³ (CO2 también en µg/m³ -> se reporta en mg/m³)
            c10 = {p: ug[p][: N // 10 * 10].reshape(-1, 10).mean(1) for p in POL}
            # componente del ciclo semafórico en la serie de 10 s (amplitud relativa a la media)
            ph = np.exp(-2j * np.pi * np.arange(len(c10["NOx"])) * 10 / T)
            amp = 2 * abs(np.dot(c10["NOx"] - c10["NOx"].mean(), ph)) / len(ph)
            res.append({"escenario": esc, "descripcion": nom, "dist_m": d,
                        "NOx_medio_ug_m3": round(ug["NOx"].mean(), 1), "NOx_p95_10s": round(float(np.percentile(c10["NOx"], 95)), 1),
                        "NOx_max_10s": round(float(c10["NOx"].max()), 1),
                        "PM25_medio_ug_m3": round(ug["PM2.5"].mean(), 2), "PM25_p95_10s": round(float(np.percentile(c10["PM2.5"], 95)), 2),
                        "CO2_medio_mg_m3": round(ug["CO2"].mean() / 1000, 2),
                        "amplitud_ciclo_NOx_pct": round(float(100 * amp / c10["NOx"].mean()), 1)})
            if esc == "manana_tipica":
                series[d] = (ug, c10)
    D = pd.DataFrame(res)
    D.to_csv(out / "dispersion_receptores.csv", index=False)
    # series de 10 s para el escenario mañana típica
    tt = (T0 + pd.to_timedelta(np.arange(N // 10) * 10, "s")).strftime("%H:%M:%S")
    S10 = pd.DataFrame({"t": tt, **{f"NOx_{d}m_ug_m3": series[d][1]["NOx"].round(2) for d in DIST},
                        **{f"PM25_{d}m_ug_m3": series[d][1]["PM2.5"].round(3) for d in DIST}})
    S10.to_csv(out / "concentracion_10s_manana_tipica.csv", index=False)
    m = D[D.escenario == "manana_tipica"].set_index("dist_m")
    R["NOx_medio_10m_manana_tipica"] = float(m.loc[10, "NOx_medio_ug_m3"])
    R["NOx_medio_50m_manana_tipica"] = float(m.loc[50, "NOx_medio_ug_m3"])
    R["PM25_medio_10m_manana_tipica"] = float(m.loc[10, "PM25_medio_ug_m3"])

    f, ax = fig()
    for i, esc in enumerate(["estable_u1", "neutra_u1.5", "convectiva_u2", "neutra_u3", "manana_tipica_45"]):
        s = D[D.escenario == esc]
        ax.plot(s.dist_m, s.NOx_medio_ug_m3, color=C[i], lw=2, marker="o", ms=3, label=ESCENARIOS[esc][2])
    ax.set_xscale("log")
    ax.set_xticks(DIST)
    ax.set_xticklabels(DIST)
    ax.set_xlabel("distancia al borde de la calzada (m, acera cercana)")
    ax.set_ylabel("NOx aportado por la vía (µg/m³)")
    ax.set_title("La contaminación de la vía cae rápido con la distancia y depende del viento", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=7)
    save(f, out, "g6_decaimiento_distancia")

    f, ax = fig(7.2, 3.6)
    w0, w1 = 50 * 60 // 10, 60 * 60 // 10  # 08:30-08:40
    for i, d in enumerate([5, 20, 50]):
        ug, c10 = series[d]
        ax.plot(np.arange(w0 * 10, w1 * 10), ug["NOx"][w0 * 10:w1 * 10], color=C[i], lw=.6, alpha=.35)
        ax.step(np.arange(w0, w1) * 10, c10["NOx"][w0:w1], where="post", color=C[i], lw=1.8, label=f"{d} m (media de 10 s)")
    tk = np.arange(w0 * 10, w1 * 10 + 1, 120)
    ax.set_xticks(tk)
    ax.set_xticklabels([(T0 + pd.Timedelta(seconds=int(s))).strftime("%H:%M:%S") for s in tk], fontsize=8)
    ax.set_ylabel("NOx aportado por la vía (µg/m³)")
    ax.set_title("Así se vería en un sensor de 10 s: picos con cada pelotón (08:30–08:40)", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=8)
    save(f, out, "g7_serie_receptor")

    f, ax = fig(7.2, 3.0)
    for i, esc in enumerate(["estable_u1", "neutra_u1.5", "convectiva_u2", "neutra_u3"]):
        s = D[D.escenario == esc]
        ax.plot(s.dist_m, s.amplitud_ciclo_NOx_pct, color=C[i], lw=2, marker="o", ms=3, label=ESCENARIOS[esc][2])
    ax.set_xscale("log")
    ax.set_xticks(DIST)
    ax.set_xticklabels(DIST)
    ax.set_xlabel("distancia (m)")
    ax.set_ylabel("amplitud del ciclo (% media)")
    ax.set_ylim(0, 100)
    ax.set_title("Hasta qué distancia un sensor de 10 s 've' el semáforo", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=7)
    save(f, out, "g8_ciclo_visible")
    return D


# ---------------------------------------------------------------- 4. paradas
def fuel_rate(v, a, m, cda, idle):
    p = m * a * v + m * G * CR * v + 0.5 * RHO * cda * v ** 3
    return idle + np.maximum(p, 0) / (ETA * LHV)


def parada_exceso(v, a_acc, dwell, m, cda, idle):
    """Combustible extra (g) por detenerse: frenado (ralentí) + espera (ralentí) + arranque, menos pasar a velocidad v."""
    t_dec, t_acc = v / A_DEC, v / a_acc
    d_tot = v ** 2 / (2 * A_DEC) + v ** 2 / (2 * a_acc)
    tt = np.linspace(0, t_acc, 200)
    f_acc = np.trapezoid(fuel_rate(a_acc * tt, a_acc, m, cda, idle), tt)
    real = idle * (t_dec + dwell) + f_acc
    crucero = fuel_rate(v, 0.0, m, cda, idle) * d_tot / v
    return {"ralenti_g": idle * (t_dec + dwell), "arranque_g": f_acc, "crucero_g": crucero, "exceso_g": real - crucero,
            "dur_s": t_dec + dwell + t_acc}


def paradas(p, e, Q, out, R, T):
    ev = p[p.clasificacion.isin(["parada_pasajeros", "parada_en_via", "parada_bahia"]) | p.clasificacion.str.startswith("parada")].copy()
    ev = p.copy() if ev.empty else ev
    ef = e.set_index(["video", "track_id"])
    bus_mean = e[e.clase_yolo == "bus"][POL + ["categoria"]]
    filas = []
    for r in ev.itertuples():
        key = (r.video, int(r.track_id))
        if key in ef.index:
            row = ef.loc[key]
            efs = {k: float(row[k]) for k in POL}
            cat = row["categoria"]
        else:
            efs = bus_mean[POL].mean().to_dict()
            cat = "promedio_buses"
        cero = (r.combustible == "electrico") or efs["CO2"] == 0
        m, cda = BUS.get(cat, BUS["default"])
        idle = IDLE_G_S.get(cat, IDLE_G_S["default"])
        v = max(3.0, (r.v_franja_base_kmh if pd.notna(r.v_franja_base_kmh) else 20.0) / 3.6)
        a_acc = float(np.clip(r.arranque_a_ms2 if pd.notna(r.arranque_a_ms2) else 0.8, 0.3, 1.5))
        x = parada_exceso(v, a_acc, float(r.detenido_s), m, cda, idle)
        fuel_km = (efs["CO2"] / 3.16) if efs["CO2"] else np.nan  # g de combustible por km según el factor del bus
        fila = {"evento": r.evento, "zona": r.zona, "calzada": r.calzada, "en_bahia": bool(r.en_bahia), "hora": r.t_llegada.strftime("%H:%M:%S"),
                "detenido_s": round(float(r.detenido_s), 1), "v_corredor_kmh": round(v * 3.6, 1), "a_arranque_ms2": a_acc,
                "electrico": bool(cero), "cola_detras": int(r.n_cola_detras), **{k: round(vv, 1) for k, vv in x.items()}}
        for k in POL:
            fac = 0.0 if cero else efs[k] / fuel_km
            fila[f"{k}_exceso_g"] = round(x["exceso_g"] * fac, 4)
            fila[f"{k}_ralenti_g"] = round(x["ralenti_g"] * fac, 4)
            fila[f"{k}_evento_g"] = round((x["ralenti_g"] + x["arranque_g"]) * fac, 4)  # todo lo emitido en frenado+espera+arranque
            fila[f"{k}_arranque_extra_g"] = round((x["arranque_g"] - x["crucero_g"]) * fac, 4)
            fila[f"{k}_tasa_ralenti_g_s"] = round(idle * fac, 5)
            fila[f"{k}_tasa_pico_arranque_g_s"] = round(float(fuel_rate(v, a_acc, m, cda, idle)) * fac, 5)
        # vehículos que esperan detrás: ralentí extra de carros durante la espera
        car_fac = e[e.clase_yolo == "carro"]["NOx"].mean() / (e[e.clase_yolo == "carro"]["CO2"].mean() / 3.17)
        fila["NOx_cola_g"] = round(int(r.n_cola_detras) * CAR[2] * float(r.detenido_s) * car_fac, 4)
        filas.append(fila)
    Pd = pd.DataFrame(filas)
    Pd.to_csv(out / "paradas_emisiones.csv", index=False)

    horas = N / 3600
    # emisión de toda la vía en 100 m alrededor de la parada, en el mismo tiempo (para comparar)
    linea = {k: sum(Q[(k, cz)] for cz in Y_FUENTE).sum() * 100 for k in POL}  # g en 100 m durante la mañana
    zonas = []
    for z, g in Pd.groupby("zona"):
        cz = g.calzada.iloc[0]
        lin_cz = {k: Q[(k, cz)].sum() * 100 for k in POL}
        zonas.append({"zona": z, "calzada": cz, "paradas": len(g), "paradas_por_hora": round(len(g) / horas, 1),
                      "detenido_medio_s": round(g.detenido_s.mean(), 1),
                      "NOx_paradas_g": round(g.NOx_exceso_g.sum() + g.NOx_cola_g.sum(), 2),
                      "NOx_trafico_calzada_100m_g": round(lin_cz["NOx"], 1),
                      "pct_extra_NOx_100m_calzada": round(100 * (g.NOx_exceso_g.sum() + g.NOx_cola_g.sum()) / lin_cz["NOx"], 1),
                      "PM25_paradas_g": round(g["PM2.5_exceso_g"].sum(), 3),
                      "pct_extra_PM25_100m_calzada": round(100 * g["PM2.5_exceso_g"].sum() / lin_cz["PM2.5"], 1)})
    Z = pd.DataFrame(zonas)
    Z.to_csv(out / "paradas_por_zona_impacto.csv", index=False)
    no_el = Pd[~Pd.electrico]
    R["paradas"] = {"eventos": int(len(Pd)), "electricos": int(Pd.electrico.sum()),
                    "detenido_mediana_s": float(Pd.detenido_s.median()),
                    "NOx_exceso_por_parada_mediana_g": float(no_el.NOx_exceso_g.median()),
                    "frac_exceso_por_ralenti": round(float(no_el.NOx_ralenti_g.sum() / no_el.NOx_exceso_g.sum()), 2),
                    "NOx_paradas_total_g": round(float(Pd.NOx_exceso_g.sum() + Pd.NOx_cola_g.sum()), 1),
                    "NOx_cola_total_g": round(float(Pd.NOx_cola_g.sum()), 2),
                    "NOx_exceso_por_parada_p90_g": float(no_el.NOx_exceso_g.quantile(.9)),
                    "tasa_ralenti_NOx_mediana_g_s": float(no_el.NOx_tasa_ralenti_g_s.median()),
                    "tasa_pico_arranque_NOx_mediana_g_s": float(no_el.NOx_tasa_pico_arranque_g_s.median())}

    # exposición en el paradero: fuente puntual (bus) a 4 m, frente a la vía, viento hacia la acera, neutra u=1,5
    u, cls, r_m = 1.5, "D", 4.0
    sy = np.sqrt(2.0 ** 2 + SY[cls](r_m) ** 2)
    sz = np.sqrt(SIGMA_Z0 ** 2 + SZ[cls](r_m) ** 2)
    kp = 1.0 / (np.pi * u * sy * sz)  # s/m³, fuente y receptor a nivel del suelo
    q_idle = R["paradas"]["tasa_ralenti_NOx_mediana_g_s"]
    q_acc = R["paradas"]["tasa_pico_arranque_NOx_mediana_g_s"]
    k_line, _, _ = kernel(3 + Y_FUENTE["cercana"], cls, u, 90)
    # promedio del evento completo (frenado + espera + arranque) = NOx total del evento / duración
    q_ev = float((no_el.NOx_evento_g / no_el.dur_s).median())
    R["paradero"] = {"supuesto": "receptor a 4 m del tubo de escape, viento 1,5 m/s hacia la acera, neutra; pluma estacionaria (cota superior)",
                     "NOx_durante_espera_ug_m3": round(q_idle * kp * 1e6), "NOx_promedio_evento_ug_m3": round(q_ev * kp * 1e6),
                     "NOx_pico_arranque_orden_ug_m3": round(q_acc * kp * 1e6, -3), "duracion_evento_mediana_s": float(no_el.dur_s.median()),
                     "NOx_via_mismo_punto_medio_ug_m3": round(float(Q[("NOx", "cercana")].mean() * k_line * 1e6))}

    f, ax = fig()
    s = no_el.sort_values("NOx_exceso_g", ascending=False).reset_index(drop=True)
    ax.bar(s.index, s.NOx_ralenti_g, color=C[0], label="frenado y espera en ralentí")
    ax.bar(s.index, s.NOx_arranque_extra_g, bottom=s.NOx_ralenti_g, color=C[1], label="arranque (sobre pasar sin parar)")
    ax.set_xlabel(f"{len(s)} paradas de buses diésel/gas, de mayor a menor")
    ax.set_ylabel("NOx extra por parada (g)")
    ax.set_title("Cada parada suma NOx, sobre todo al volver a arrancar", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=8)
    save(f, out, "g9_paradas_exceso")
    return Pd, Z


# ---------------------------------------------------------------- tendencias de la mañana
def tendencias(c, e, dens, out, R):
    b5 = pd.Grouper(key="t_cruce", freq="5min")
    flujo = c.groupby([b5, "calzada"]).size().unstack(fill_value=0) * 12
    vel = c.groupby([b5, "calzada"]).vel_kmh.median().unstack()
    q = e.groupby(b5)[POL].sum() / 300 / 1000
    dd = dens.copy()
    dd["t"] = pd.to_datetime("2023-09-08 " + dd.segundo)
    den = dd.set_index("t")[["dens_cercana", "dens_lejana"]].resample("5min").mean()
    Tt = pd.concat([flujo.add_prefix("flujo_veh_h_"), vel.add_prefix("vel_mediana_kmh_"), den.add_prefix("presentes_"),
                    q.add_prefix("Q_").add_suffix("_g_m_s")], axis=1)
    Tt.index.name = "t"
    Tt.round(5).to_csv(out / "tendencia_5min.csv")
    f, axs = plt.subplots(3, 1, figsize=(7.2, 6.4), dpi=110, sharex=True)
    f.patch.set_facecolor(BG)
    for ax in axs:
        ax.set_facecolor(BG)
    for i, cz in enumerate(["cercana", "lejana", "central"]):
        if f"flujo_veh_h_{cz}" in Tt:
            axs[0].plot(Tt.index, Tt[f"flujo_veh_h_{cz}"], color=C[i], lw=2, label=cz)
            axs[1].plot(Tt.index, Tt[f"vel_mediana_kmh_{cz}"], color=C[i], lw=2)
    axs[0].set_ylabel("flujo (veh/h)")
    axs[0].legend(fontsize=8, ncol=3)
    axs[1].set_ylabel("velocidad mediana (km/h)")
    axs[2].plot(Tt.index, Tt["Q_NOx_g_m_s"] * 1000, color=C[6], lw=2, label="NOx (mg/m/s)")
    axs[2].plot(Tt.index, Tt["Q_PM2.5_g_m_s"] * 1e5, color=C[5], lw=2, label="PM2.5 (×10⁻² mg/m/s)")
    axs[2].set_ylabel("emisión de la vía")
    axs[2].legend(fontsize=8)
    axs[0].set_title("La mañana en bloques de 5 minutos", loc="left", fontsize=11, color=INK)
    axs[2].xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
    save(f, out, "g4_tendencias")

    # diagrama fundamental (1 min): flujo vs vehículos presentes
    b1 = pd.Grouper(key="t_cruce", freq="1min")
    f1 = c.groupby([b1, "calzada"]).size().unstack(fill_value=0) * 60
    d1 = dd.set_index("t")[["dens_cercana", "dens_lejana"]].resample("1min").mean()
    f, ax = fig()
    for i, cz in enumerate(["cercana", "lejana"]):
        j = f1[[cz]].join(d1[[f"dens_{cz}"]], how="inner")
        ax.scatter(j[f"dens_{cz}"], j[cz], s=10, color=C[i], alpha=.6, label=cz)
    ax.set_xlabel("vehículos presentes en la zona (promedio del minuto)")
    ax.set_ylabel("flujo (veh/h)")
    ax.set_title("Flujo vs densidad: casi siempre en flujo libre", loc="left", fontsize=11, color=INK)
    ax.legend(fontsize=8)
    save(f, out, "g5_diagrama_fundamental")
    return Tt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path, default=RES / "patrones")
    ap.add_argument("--comparar", type=Path, help="otra corrida (p. ej. v3) para confirmar el periodo")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    c = act[act.contable & act.t_cruce.notna()].copy()
    e = pd.read_parquet(a.run / "analysis" / "emisiones_vehiculos.parquet")
    e = e[e.t_cruce.notna()]
    p = pd.read_parquet(a.run / "analysis" / "paradas_eventos.parquet")
    dens = pd.read_csv(RES / "datos" / "densidad_por_segundo.csv")
    R = {"corrida": str(a.run), "supuestos": {
        "geometria_m": Y_FUENTE, "sigma_z0_m": SIGMA_Z0, "sigma": "Briggs urbano (McElroy-Pooler)",
        "escenarios": {k: v[2] for k, v in ESCENARIOS.items()},
        "bus": {"masa_kg": BUS, "rho_aire": RHO, "Cr": CR, "eficiencia": ETA, "ralenti_g_s": IDLE_G_S, "desaceleracion_ms2": A_DEC},
        "nota": "Incrementos sobre el fondo; sin química NO→NO2, sin edificios (cañón urbano) ni datos de viento medidos."}}
    tab, xs, T, P = periodicidad(c, dens, a.out, R)
    if a.comparar:
        a2 = pd.read_parquet(a.comparar / "analysis" / "actores.parquet")
        c2 = a2[a2.contable & a2.t_cruce.notna()]
        r2 = acf(np.convolve(serie(c2), np.ones(10) / 10, "same"), 400)
        T2, f2 = periodo(r2)
        R["periodo_otra_corrida_s"] = round(T2, 1)
        R["acf_otra_corrida"] = round(f2, 3)
    Q, S = emision(e, a.out, R)
    # perfil del ciclo para la emisión de NOx
    fase = (np.arange(N) % T)
    idx = np.digitize(fase, np.arange(0, T + 5, 5)) - 1
    qn = sum(Q[("NOx", cz)] for cz in Y_FUENTE)
    P["Q_NOx_mg_m_s"] = [qn[idx == i].mean() * 1000 for i in range(len(P))]
    P.to_csv(a.out / "perfil_ciclo.csv", index=False)
    R["Q_NOx_ciclo_max_sobre_min"] = round(float(P.Q_NOx_mg_m_s.max() / max(P.Q_NOx_mg_m_s.min(), 1e-9)), 1)
    tendencias(c, e, dens, a.out, R)
    D = dispersion(Q, a.out, R, T)
    Pd, Z = paradas(p, e, Q, a.out, R, T)
    (a.out / "resumen.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=float))
    print(json.dumps(R, ensure_ascii=False, indent=1, default=float)[:6000])
    print(tab.to_string(index=False))
    print(D[D.escenario == "manana_tipica"].to_string(index=False))
    print(Z.to_string(index=False))


if __name__ == "__main__":
    main()
