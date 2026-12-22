"""Medición: de tracks crudos a resumen por actor y series de tiempo.

Conteo con dos líneas transversales (principal y secundaria):
  - un actor que cruza ambas cuenta una vez;
  - un actor que solo cruza una (tapado en la otra) se intenta emparejar con otro ID que solo cruzó
    la otra línea (cambio de ID por oclusión): mismo grupo, franja y sentido, y tiempo de viaje coherente;
  - si no hay pareja, se cuenta igual (oclusión recuperada).

Salidas en <run>/analysis/:
  actores.parquet  -> una fila por track (clase final, calzada, sentido, cruces, velocidad, evento)
  serie_<bin>.csv  -> flujo, velocidad media y densidad por intervalo
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

VEH = ["carro", "moto", "bus", "camion", "bicicleta"]
RIDEABLE = ["moto", "bicicleta"]
GRUPO = {"carro": "auto", "bus": "auto", "camion": "auto", "moto": "moto", "bicicleta": "bici", "persona": "persona"}
KEY = ["video", "track_id"]


def in_roi(df, sc):
    """Punto de apoyo (centro inferior de la caja) dentro de la zona de detección de la escena."""
    if not sc.get("roi"):
        return np.ones(len(df), bool)
    from matplotlib.path import Path as MPath
    return MPath(sc["roi"]).contains_points(np.c_[(df.x1 + df.x2) / 2, df.y2])


def side(p, a, b):
    return np.sign((b[0] - a[0]) * (p[:, 1] - a[1]) - (b[1] - a[1]) * (p[:, 0] - a[0]))


class Ruler:
    """Escala 1D proyectiva a lo largo de una línea de carril: s = (a t + b) / (c t + 1).

    Con `vp` (punto de fuga transversal) cada punto se lleva a la línea de carril siguiendo la
    transversal real que pasa por él, en lugar de la perpendicular en la imagen.
    """

    def __init__(self, pts, period, vp=None, c_fijo=None):
        P = np.array(pts, float)
        self.m = P.mean(0)
        self.d = np.linalg.svd(P - self.m)[2][0]
        self.vp = None if vp is None else np.array(vp, float)
        t = (P - self.m) @ self.d
        s = np.arange(len(P)) * period
        if c_fijo is None:
            A = np.c_[t, np.ones_like(t), -t * s]
            self.a, self.b, self.c = np.linalg.lstsq(A, s, rcond=None)[0]
        else:  # perspectiva autocalibrada (calib_ruler.py): solo a y b se ajustan a las marcas
            self.c = c_fijo
            self.a, self.b = np.linalg.lstsq(np.c_[t, np.ones_like(t)], s * (c_fijo * t + 1), rcond=None)[0]

    def param(self, xy):
        xy = np.asarray(xy, float)
        if self.vp is None:
            return (xy - self.m) @ self.d
        # intersección de la recta xy->vp con la línea de carril m + t d
        e = self.vp - xy
        n = np.array([-self.d[1], self.d[0]])
        u = ((self.m - xy) @ n) / (e @ n)
        hit = xy + u[:, None] * e
        return (hit - self.m) @ self.d

    def __call__(self, xy):
        t = self.param(xy)
        return (self.a * t + self.b) / (self.c * t + 1)


def mark_riders(df):
    """Persona cuyo punto de apoyo cae dentro de una moto/bici en >=40% de sus cuadros -> conductor."""
    per = df[df.clase == "persona"][["video", "frame", "track_id", "cx", "y2"]]
    veh = df[df.clase.isin(RIDEABLE)][["video", "frame", "track_id", "x1", "y1", "x2", "y2"]]
    m = per.merge(veh, on=["video", "frame"], suffixes=("", "_v"))
    w = m.x2 - m.x1
    inside = (m.cx > m.x1 - 0.15 * w) & (m.cx < m.x2 + 0.15 * w) & (m.y2 > m.y1) & (m.y2 < m.y2_v + 0.15 * (m.y2_v - m.y1))
    m = m[inside]
    hits = m.groupby(KEY).agg(hits=("frame", "nunique"), veh=("track_id_v", lambda s: s.mode()[0]))
    hits = hits.join(per.groupby(KEY).size().rename("n"))
    return hits[hits.hits >= 0.4 * hits.n]


def first_crossing(df, a, b):
    d = df[KEY + ["t"]].assign(s=side(df[["cx", "y2"]].values, a, b))
    prev = d.groupby(KEY).s.shift()
    return d[prev.notna() & (prev != d.s) & (d.s != 0)].groupby(KEY).t.first()


def merge_fragments(act, gates, tol_min=0.6):
    """Une fragmentos del mismo actor (cambio de ID entre líneas) y califica cada actor por líneas cruzadas.

    Cada línea g tiene un retardo típico respecto a la principal (mediana de t_g - t_principal en actores que
    cruzan ambas, por franja y sentido). Con eso cada fragmento obtiene una hora de referencia t_ref en la
    línea principal. Dos fragmentos se unen si: mismo video/franja/sentido/grupo, no comparten líneas,
    t_ref a menos de la tolerancia y no coexisten en el tiempo (el ID viejo muere y nace el nuevo).
    """
    cols = {g: f"t_{g}" for g in gates}
    lag = {}
    for g in gates:
        if g == "principal":
            continue
        both = act[act.t_principal.notna() & act[cols[g]].notna()]
        d = (both[cols[g]] - both.t_principal).dt.total_seconds()
        lag[g] = d.groupby([both.calzada, both.sentido]).median()
    def lag_of(g, cz, se):
        return 0.0 if g == "principal" else float(lag[g].get((cz, se), np.nan))

    refs, resid = [], []
    for r in act.itertuples():
        ts = []
        for g in gates:
            t = getattr(r, cols[g])
            if pd.notna(t):
                L = lag_of(g, r.calzada, r.sentido)
                if not np.isnan(L):
                    ts.append(t - pd.Timedelta(seconds=L))
        if ts:
            ref = min(ts) + (max(ts) - min(ts)) / 2
            refs.append(ref)
            resid.append((max(ts) - min(ts)).total_seconds())
        else:
            refs.append(pd.NaT)
    act = act.assign(t_ref=refs)
    spread = np.nanmedian(resid) if resid else 0.0
    tol = max(tol_min, 3 * spread)

    lines = act[[cols[g] for g in gates]].notna()
    rep = {}  # track -> representante del grupo
    for _, g in act[act.t_ref.notna()].groupby(["video", "calzada", "sentido", "grupo"]):
        g = g.sort_values("t_ref")
        clusters = []  # [idx_tracks, set_lineas, t_ref_medio, t_fin_max, t_ini_min]
        for idx, r in g.iterrows():
            mine = {gt for gt in gates if lines.at[idx, cols[gt]]}
            best = None
            for c in clusters:
                if c[1] & mine:
                    continue
                if abs((r.t_ref - c[2]).total_seconds()) > tol:
                    continue
                coexist = (min(r.t_fin, c[3]) - max(r.t_ini, c[4])).total_seconds()
                if coexist > 1.0:
                    continue
                best = c
                break
            if best is None:
                clusters.append([[idx], mine, r.t_ref, r.t_fin, r.t_ini])
            else:
                best[0].append(idx)
                best[1] |= mine
                best[3], best[4] = max(best[3], r.t_fin), min(best[4], r.t_ini)
        for c in clusters:
            head = max(c[0], key=lambda i: act.at[i, "n"])
            for i in c[0]:
                rep[i] = f"{head[0]}|{head[1]}"
    act["rep"] = pd.Series(rep)
    return act, lag, tol


def validate(act, gates, order):
    """Líneas cruzadas por grupo (actor completo) y coherencia del orden con el sentido de marcha."""
    cols = [f"t_{g}" for g in order]
    grp = act[act.rep.notna()].groupby("rep")[cols].min()  # hora de cruce de cada línea por actor
    n = grp.notna().sum(axis=1)

    def orden_ok(row, sentido):
        t = [x for x in row if pd.notna(x)]
        if len(t) < 2:
            return True
        return t == sorted(t) if sentido == "hacia_camara" else t == sorted(t, reverse=True)

    sent = act[act.rep.notna()].groupby("rep").sentido.first().reindex(grp.index)
    ok = pd.Series([orden_ok(list(r), s) for r, s in zip(grp.values, sent)], index=grp.index)
    nivel = np.select([(n == 3) & ok, n == 3, n == 2, n == 1],
                      ["validado_3_lineas", "3_lineas_orden_dudoso", "2_lineas", "recuperado_1_linea"], "ninguna")
    out = pd.DataFrame({"n_lineas": n, "validacion": nivel, "n_fragmentos": act.groupby("rep").size()}, index=grp.index)
    for a_, b_ in zip(order, order[1:]):  # tiempo de viaje por tramo (s)
        out[f"tramo_{a_}_{b_}_s"] = (grp[f"t_{b_}"] - grp[f"t_{a_}"]).dt.total_seconds().abs()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--bins", default="10s,1min,5min")
    ap.add_argument("--vlm-min-conf", type=float, default=0.5)
    ap.add_argument("--validaciones", type=Path, help="revision/validaciones.json del hub (decisiones humanas)")
    ap.add_argument("--tag", help="juego de líneas alternativo: escribe en analysis_<tag>/ sin tocar analysis/")
    a = ap.parse_args()
    sc = json.loads(a.scene.read_text())
    gates = sc.get("gates") or {"principal": sc["gate"]}
    vp = sc.get("vp_transversal")
    out = a.run / (f"analysis_{a.tag}" if a.tag else "analysis")
    out.mkdir(exist_ok=True)

    df = pd.concat([pd.read_parquet(p) for p in sorted((a.run / "tracks").glob("*.parquet"))], ignore_index=True)
    df = df[in_roi(df, sc)].reset_index(drop=True)
    df["cx"] = (df.x1 + df.x2) / 2
    gx, gy = df.cx.values, df.y2.values  # punto de apoyo en el suelo
    # franja = cuántos separadores quedan por debajo del punto de apoyo
    above = sum((gy < np.interp(gx, *np.array(s["pts"]).T)).astype(int) for s in sc["separators"])
    df["calzada"] = np.array(sc["zones"])[above]
    df = df.sort_values(KEY + ["frame"])

    # --- resumen por track
    g = df.groupby(KEY)
    act = g.agg(clase_yolo=("clase", lambda s: s.mode()[0]), n=("frame", "size"),
                t_ini=("t", "min"), t_fin=("t", "max"), calzada=("calzada", lambda s: s.mode()[0]),
                conf=("conf", "mean"))
    first, last = g[["cx", "y2"]].first(), g[["cx", "y2"]].last()
    ax = np.subtract(*np.array(sc["road_axis"])[::-1]).astype(float)
    disp = (last.values - first.values) @ (ax / np.linalg.norm(ax))
    act["desplaz_px"] = disp
    act["sentido"] = np.where(disp > 0, "hacia_camara", "alejandose")
    act["grupo"] = act.clase_yolo.map(GRUPO)

    order = sc.get("gate_order", list(gates))
    for gname in order:
        act[f"t_{gname}"] = first_crossing(df, *gates[gname])

    # velocidad (km/h) por regresión s(t) dentro de la zona confiable de cada calzada
    speeds = {}
    for cz, cfg in sc["carriageways"].items():
        ruler = Ruler(cfg["dash_starts"], cfg["dash_period_m"], vp, cfg.get("c_fijo"))
        sub = df[(df.calzada == cz) & df.cx.between(*cfg["speed_zone_x"])]
        sub = sub.assign(s=ruler(sub[["cx", "y2"]].values), ts=(sub.frame / sc["fps"]))
        for k, gg in sub.groupby(KEY):
            if len(gg) >= 10 and gg.ts.max() - gg.ts.min() >= 0.5:
                speeds[k] = abs(np.polyfit(gg.ts, gg.s, 1)[0]) * 3.6
    act["vel_kmh"] = pd.Series(speeds)

    # conductores (personas sobre moto/bici) -> no son peatones
    riders = mark_riders(df)
    act["es_conductor"] = act.index.isin(riders.index)

    # clase fina del VLM
    vlm_files = sorted((a.run / "vlm").glob("*.jsonl")) if (a.run / "vlm").exists() else []
    if vlm_files:
        v = pd.concat([pd.read_json(f, lines=True) for f in vlm_files]).drop_duplicates(KEY, keep="last")
        v = v.set_index(KEY)[["clase", "motor", "marca", "modelo", "tipo_carroceria", "confianza", "razon"]]
        act = act.join(v.add_prefix("vlm_"))
    else:
        act["vlm_clase"], act["vlm_confianza"], act["vlm_marca"] = np.nan, np.nan, np.nan
    yolo_map = {"persona": "peaton", "bicicleta": "ciclista", "moto": "moto", "carro": "carro",
                "bus": "bus", "camion": "camion"}
    fine_ok = act.vlm_clase.notna() & (act.vlm_confianza >= a.vlm_min_conf)
    act["clase_final"] = np.where(fine_ok, act.vlm_clase, act.clase_yolo.map(yolo_map))
    act.loc[act.es_conductor, "clase_final"] = "conductor(" + act.loc[act.es_conductor, "clase_yolo"] + ")"

    # decisiones humanas de la página de revisión: mandan sobre la IA
    act["revision_humana"] = None
    if a.validaciones and a.validaciones.exists():
        for k, v in json.loads(a.validaciones.read_text()).items():
            vid, tid = k.rsplit("|", 1)
            idx = (vid, int(tid))
            if idx not in act.index:
                continue
            act.at[idx, "revision_humana"] = v["estado"]
            if v["estado"] == "incorrecto" and v.get("clase_real"):
                act.at[idx, "clase_final"] = v["clase_real"]
        print("validaciones humanas aplicadas:", act.revision_humana.value_counts().to_dict())

    # regla de la revisión humana (2023-09-08): ~80 % de las "motos eléctricas" de la IA eran de combustión.
    # Solo cuenta como eléctrica la confirmada por una persona; el resto pasa a combustión, marcada.
    no_conf = (act.clase_final == "moto_electrica") & (act.revision_humana.isna())
    act["electrica_no_confirmada"] = no_conf
    act.loc[no_conf, "clase_final"] = "moto_combustion"
    if no_conf.any():
        print("motos eléctricas no confirmadas -> combustión:", int(no_conf.sum()))

    # --- conteo con varias líneas: unir fragmentos y validar
    elig = ~act.es_conductor & (act.clase_final != "peaton")
    e, lag, tol = merge_fragments(act[elig], order)
    act = act.join(e[["t_ref", "rep"]])
    val = validate(act, gates, order)
    act = act.join(val, on="rep")
    own = pd.Series([f"{v}|{t}" for v, t in act.index], index=act.index)
    act["fusionado_con"] = act.rep.where(act.rep.notna() & (act.rep != own))
    act["t_cruce"] = act.t_ref  # hora del evento referida a la línea principal
    act["contable"] = elig & act.t_cruce.notna() & act.fusionado_con.isna()
    act.reset_index().to_parquet(out / "actores.parquet", index=False)

    # --- series de tiempo
    cnt = act[act.contable]
    ped = act[(act.clase_final == "peaton") & (act.n >= 20)]  # peatones: tracks de >=1 s, por aparición
    dz = df[in_roi(df, {"roi": sc.get("zona_medicion")})] if sc.get("zona_medicion") else df
    dens = dz[dz.clase.isin(VEH)].groupby(["t", "calzada"]).size().unstack(fill_value=0)
    dens = dens.reindex(sorted(df.t.unique()), fill_value=0)  # cuadros vacíos cuentan como 0
    for b in a.bins.split(","):
        flujo = (cnt.groupby([pd.Grouper(key="t_cruce", freq=b), "calzada", "sentido", "clase_final"])
                 .size().unstack(["calzada", "sentido", "clase_final"], fill_value=0))
        flujo.columns = ["n_" + "_".join(c) for c in flujo.columns]
        vel = (cnt.groupby([pd.Grouper(key="t_cruce", freq=b), "calzada"]).vel_kmh.mean()
               .unstack().add_prefix("vel_kmh_"))
        den = dens.resample(b).mean().add_prefix("veh_presentes_")
        pe = ped.groupby(pd.Grouper(key="t_ini", freq=b)).size().rename("peatones_nuevos")
        serie = pd.concat([flujo, vel, den, pe], axis=1, sort=True).fillna({c: 0 for c in flujo.columns})
        serie.index.name = "t"
        serie.to_csv(out / f"serie_{b}.csv")

    print("tracks:", len(act), "| contables:", int(act.contable.sum()), "| conductores:", int(act.es_conductor.sum()),
          "| fragmentos unidos:", int(act.fusionado_con.notna().sum()), f"| tolerancia {tol:.2f} s")
    print("validación:", act[act.contable].validacion.value_counts().to_dict())
    print("retardo típico de cada línea vs principal (s):")
    for g, L in lag.items():
        print(" ", g, L.round(2).to_dict())
    print(cnt.groupby(["calzada", "sentido", "clase_final"]).size().to_string())
    print("velocidad km/h por clase:\n", cnt.groupby(["calzada", "clase_yolo"]).vel_kmh.describe()[["count", "25%", "50%", "75%"]].round(1).to_string())


if __name__ == "__main__":
    main()
