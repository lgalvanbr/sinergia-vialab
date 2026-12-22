"""Sentidos de circulación, carriles, cambios de carril, contravías y origen-destino en la escena.

Uso:  .venv/bin/python sentidos.py runs/20230908_v2 --scene scenes/20230908_v2.json \
          --site /datos/20230908/resultados/sentidos

Carril (método):
  Cada línea de conteo (lejana, principal, secundaria) es una transversal real (apunta al punto de fuga
  transversal VP2), así que la posición del cruce A LO LARGO de la línea es una coordenada lateral sin
  distorsión longitudinal. Para cada calzada y cada línea:
   - los extremos son las intersecciones de la línea con los separadores (bolardos, separador elevado) y,
     del lado de los andenes, el percentil 0,5/99,5 de los cruces observados;
   - los límites entre carriles son los valles de la distribución (KDE) de cruces de carros/buses/camiones
     (las motos circulan entre carriles y no se usan para definir límites); se exige prominencia mínima;
   - donde la escena tiene marcas de carril (dash_starts de la calzada cercana) se compara el valle con la
     intersección de la marca con la línea (se reporta la diferencia).
  Carril 1 = el del separador (izquierdo en el sentido de marcha); el número crece hacia el andén (derecho).
  Cambio de carril: carril distinto entre dos líneas consecutivas cruzadas por el mismo actor.
Contravía: sentido opuesto al dominante (>90 %) de su calzada; en la ciclorruta bidireccional, ir por el lado
  que usa el otro sentido (carril de la ciclorruta dominado >80 % por el sentido opuesto).
Entrada/salida: primer y último punto de apoyo del actor (uniendo fragmentos) frente a los bordes de la imagen.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import find_peaks
from scipy.stats import gaussian_kde

sys.path.insert(0, str(Path(__file__).parent))

KEY = ["video", "track_id"]
CAT = {"carro": "carro", "carro_particular": "carro", "taxi": "carro", "moto": "moto", "moto_combustion": "moto",
       "moto_electrica": "moto", "bus": "bus", "camion": "camion", "ciclista": "bicicleta", "bicicleta": "bicicleta",
       "bicicleta_electrica": "bicicleta", "patineta_electrica": "otro", "bicitaxi_o_carga": "otro"}
W, H = 1280, 720


def side(p, a, b):
    return (b[0] - a[0]) * (p[:, 1] - a[1]) - (b[1] - a[1]) * (p[:, 0] - a[0])


def seg_inter(a, b, c, d):
    """Intersección de la recta ab con la recta cd -> parámetro t en ab (0..1 dentro del segmento)."""
    a, b, c, d = map(lambda v: np.asarray(v, float), (a, b, c, d))
    r, s = b - a, d - c
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-9:
        return None
    return ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den


def sep_inter(gate, pts):
    """Parámetro t de la línea de conteo donde corta una polilínea (separador), con extrapolación."""
    P = np.array(pts, float)
    best = None
    for i in range(len(P) - 1):
        t = seg_inter(gate[0], gate[1], P[i], P[i + 1])
        if t is None:
            continue
        q = np.array(gate[0]) + t * (np.array(gate[1]) - np.array(gate[0]))
        u = np.dot(q - P[i], P[i + 1] - P[i]) / np.dot(P[i + 1] - P[i], P[i + 1] - P[i])
        if 0 <= u <= 1 or (i == 0 and u < 0) or (i == len(P) - 2 and u > 1):
            best = t
    return best


def cruces(df, gate):
    """Punto de cruce interpolado de cada track con una línea: (video, track_id) -> t (param), tiempo."""
    a, b = np.array(gate[0], float), np.array(gate[1], float)
    s = side(df[["cx", "y2"]].values, a, b)
    df = df.assign(s=s)
    prev = df.groupby(KEY, sort=False)[["s", "cx", "y2", "t"]].shift()
    m = prev.s.notna() & (np.sign(prev.s) != np.sign(df.s)) & (df.s != 0)
    c = df[m]
    p = prev[m]
    f = (p.s / (p.s - c.s)).values  # fracción entre el cuadro anterior y el actual
    x = p.cx.values + f * (c.cx.values - p.cx.values)
    y = p.y2.values + f * (c.y2.values - p.y2.values)
    d = b - a
    t = ((x - a[0]) * d[0] + (y - a[1]) * d[1]) / (d @ d)
    out = pd.DataFrame({"video": c.video.values, "track_id": c.track_id.values, "tg": t, "t": c.t.values, "x": x, "y": y})
    return out.groupby(KEY).first()  # primer cruce


N_CARRILES = {"cercana": 3, "lejana": 3, "central": 2}  # por demarcación visible en la escena


def limites(vals, lo, hi, n, min_prom=0.03):
    """Los n picos más prominentes de la KDE entre lo y hi = centros de carril; límites = mínimo entre picos."""
    v = vals[(vals > lo) & (vals < hi)]
    if len(v) < 50:
        return [], [], None
    xs = np.linspace(lo, hi, 400)
    kde = gaussian_kde(v, bw_method=0.05)(xs)
    kde = kde / kde.max()
    pk, pr = find_peaks(kde, prominence=min_prom)
    top = sorted(pk[np.argsort(pr["prominences"])[::-1][:n]])
    lims = [float(xs[i + np.argmin(kde[i:j + 1])]) for i, j in zip(top[:-1], top[1:])]
    return [float(xs[i]) for i in top], lims, dict(x=xs[::4].round(4).tolist(), y=kde[::4].round(4).tolist())


def borde(x, y, margin=25):
    if y >= H - margin:
        return "abajo"
    if x <= margin:
        return "izquierda"
    if x >= W - margin:
        return "derecha"
    if y < 245:
        return "fondo"
    return "interior"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--site", type=Path, required=True)
    a = ap.parse_args()
    sc = json.loads(a.scene.read_text())
    out = a.run / "analysis"
    act = pd.read_parquet(out / "actores.parquet")
    cnt = act[act.contable].copy()
    cnt["key"] = cnt.video + "|" + cnt.track_id.astype(str)
    cnt["cat"] = cnt.clase_final.map(CAT).fillna("otro")
    # fragmentos de cada actor contado: él mismo + los fusionados con él
    act["key"] = act.video + "|" + act.track_id.astype(str)
    frag = act[act.fusionado_con.notna() & act.fusionado_con.isin(cnt.key)][["key", "fusionado_con"]]
    fr = pd.concat([cnt[["key"]].assign(actor=cnt.key), frag.rename(columns={"fusionado_con": "actor"})[["key", "actor"]]])
    fr[["video", "track_id"]] = fr.key.str.rsplit("|", n=1, expand=True)
    fr["track_id"] = fr.track_id.astype(int)

    df = pd.concat([pd.read_parquet(p, columns=["frame", "track_id", "x1", "x2", "y2", "t", "video"])
                    for p in sorted((a.run / "tracks").glob("*.parquet"))], ignore_index=True)
    df = df.merge(fr[["video", "track_id", "actor"]], on=KEY)
    df["cx"] = (df.x1 + df.x2) / 2
    df = df.sort_values(KEY + ["frame"]).reset_index(drop=True)

    # entrada / salida por borde (uniendo fragmentos)
    ff = df.sort_values("t").groupby("actor")
    first, last = ff[["cx", "y2"]].first(), ff[["cx", "y2"]].last()
    od = pd.DataFrame({"entrada": [borde(x, y) for x, y in first.values], "salida": [borde(x, y) for x, y in last.values],
                       "x_ini": first.cx.round(1), "y_ini": first.y2.round(1), "x_fin": last.cx.round(1), "y_fin": last.y2.round(1)})

    # cruces con cada línea
    order = sc["gate_order"]
    gates = sc["gates"]
    cz_list = ["cercana", "central", "lejana"]
    X = {}
    for g in order:
        c = cruces(df, gates[g]).reset_index()
        c = c.merge(fr[["video", "track_id", "actor"]], on=KEY).sort_values("t").groupby("actor").first()
        X[g] = c
    # límites por línea y calzada
    geo = {}
    for g in order:
        gate = gates[g]
        tb = sep_inter(gate, sc["separators"][0]["pts"])  # bolardos (cercana | central)
        te = sep_inter(gate, sc["separators"][1]["pts"])  # separador elevado (central | lejana)
        c = X[g].join(cnt.set_index("key")[["calzada", "cat", "sentido"]])
        geo[g] = {"t_bolardos": tb, "t_elevado": te}
        for cz in cz_list:
            v = c[(c.calzada == cz)]
            motor = v[v.cat.isin(["carro", "bus", "camion"])].tg.values if cz != "central" else v.tg.values
            if len(v) < 30:
                continue
            # cercana: del andén (extremo bajo/izquierdo de la línea, t pequeño) a los bolardos
            if cz == "cercana":
                lo, hi = np.quantile(v.tg, 0.005), tb
            elif cz == "central":
                lo, hi = tb, te
            else:
                lo, hi = te, np.quantile(v.tg, 0.995)
            lo, hi = (min(lo, hi), max(lo, hi))
            picos, lims, kde = limites(motor, lo, hi, N_CARRILES[cz])
            geo[g][cz] = {"lo": lo, "hi": hi, "picos": picos, "limites": lims, "kde": kde}
    # marca de carril de la cercana vs valle
    dash = np.array(sc["carriageways"]["cercana"]["dash_starts"], float)
    p0, p1 = dash[0], dash[-1]
    for g in order:
        t = seg_inter(gates[g][0], gates[g][1], p0, p1)
        geo[g]["t_marca_cercana"] = t

    def carril(tg, cz, g):
        """(carril, z): carril 1 = junto al separador central; z = posición lateral en 'unidades de carril'
        (interpolando entre los centros de carril de esa línea), comparable entre líneas."""
        info = geo[g].get(cz)
        if info is None or pd.isna(tg) or not info["picos"]:
            return np.nan, np.nan
        lims, pk = sorted(info["limites"]), info["picos"]
        k = int(np.searchsorted(lims, tg))
        n = len(pk)
        idx = np.arange(n, dtype=float)
        z = float(np.interp(tg, pk, idx)) if n > 1 else 0.0
        if n > 1:  # extrapolar fuera de los picos extremos
            if tg < pk[0]:
                z = (tg - pk[0]) / (pk[1] - pk[0])
            elif tg > pk[-1]:
                z = n - 1 + (tg - pk[-1]) / (pk[-1] - pk[-2])
        if cz == "cercana":  # separador (bolardos) en t alto
            return n - k, (n - 1) - z + 1
        return k + 1, z + 1

    res = cnt.set_index("key")[["video", "track_id", "clase_final", "cat", "calzada", "sentido", "t_cruce", "vel_kmh",
                                "n", "desplaz_px", "validacion"]].copy()
    for g in order:
        c = X[g]
        res[f"t_{g}"] = c.tg.reindex(res.index)
        cz_ = [carril(t, cz, g) for t, cz in zip(res[f"t_{g}"], res.calzada)]
        res[f"carril_{g}"] = [c[0] for c in cz_]
        res[f"z_{g}"] = [c[1] for c in cz_]
    res = res.join(od)
    # carril de referencia: en la principal; si no la cruzó, secundaria; si no, lejana
    res["carril"] = res.carril_principal.fillna(res.carril_secundaria).fillna(res.carril_lejana)
    res["linea_carril"] = np.where(res.carril_principal.notna(), "principal",
                                   np.where(res.carril_secundaria.notna(), "secundaria",
                                            np.where(res.carril_lejana.notna(), "lejana", "")))
    seq = res[[f"carril_{g}" for g in order]]
    res["n_lineas_carril"] = seq.notna().sum(axis=1)
    zs = res[[f"z_{g}" for g in order]]

    def cambios(i):
        """Cambio de carril entre líneas consecutivas: carril distinto Y desplazamiento lateral >= 0,6 carriles
        (evita contar como cambio el ruido de un vehículo que va sobre la raya)."""
        c, z = seq.iloc[i].values, zs.iloc[i].values
        ok = ~pd.isna(c)
        c, z = c[ok], z[ok]
        return int(sum(1 for j in range(1, len(c)) if c[j] != c[j - 1] and abs(z[j] - z[j - 1]) >= 0.6))
    res["cambios_carril"] = [cambios(i) for i in range(len(res))]
    # contravía
    res["contravia"] = False
    for cz in ("cercana", "lejana"):
        d = res[res.calzada == cz].sentido.value_counts(normalize=True)
        if d.iloc[0] > 0.9:
            res.loc[(res.calzada == cz) & (res.sentido != d.index[0]), "contravia"] = True
    # ciclorruta: lado de cada sentido
    cic = res[res.calzada == "central"]
    lado = pd.crosstab(cic.carril, cic.sentido, normalize="index")
    lado_dom = {k: r.idxmax() for k, r in lado.iterrows() if r.max() > 0.8}
    m = (res.calzada == "central") & res.carril.map(lado_dom).notna() & (res.sentido != res.carril.map(lado_dom))
    res.loc[m, "contravia"] = True
    # confirmada: track de >= 1 s, desplazamiento >= 50 px y no recuperado con una sola línea (en los tracks de
    # 3-8 cuadros el signo del desplazamiento es ruido)
    res["contravia_confirmada"] = res.contravia & (res.n >= 20) & (res.desplaz_px.abs() >= 50) & (res.validacion != "recuperado_1_linea")
    res["tipo_contravia"] = np.where(~res.contravia, "", np.where(res.calzada == "central", "lado_opuesto_ciclorruta", "sentido_opuesto_calzada"))
    res = res.reset_index().rename(columns={"key": "actor"})
    res.to_parquet(out / "sentidos_actores.parquet", index=False)
    res.to_csv(out / "sentidos_actores.csv", index=False)

    # series
    res["t_cruce"] = pd.to_datetime(res.t_cruce)
    series = {}
    for b in ("1min", "5min"):
        g = res.groupby([pd.Grouper(key="t_cruce", freq=b), "calzada", "sentido", "cat"]).size()
        s = g.unstack(["calzada", "sentido", "cat"], fill_value=0)
        s.columns = ["n_" + "_".join(c) for c in s.columns]
        cr = res[res.carril.notna()].assign(cc=lambda d: d.calzada + "_c" + d.carril.astype(int).astype(str))
        pc = cr.groupby([pd.Grouper(key="t_cruce", freq=b), "cc"]).size().unstack(fill_value=0)
        tot = cr.groupby([pd.Grouper(key="t_cruce", freq=b), "calzada"]).size().unstack(fill_value=0)
        pct = pd.DataFrame({f"pct_{c}": 100 * pc[c] / tot[c.split("_c")[0]].replace(0, np.nan) for c in pc.columns}).round(1)
        cv = res[res.contravia_confirmada].groupby([pd.Grouper(key="t_cruce", freq=b), "calzada"]).size().unstack(fill_value=0).add_prefix("contravia_")
        cc = res[res.cambios_carril > 0].groupby([pd.Grouper(key="t_cruce", freq=b), "calzada"]).size().unstack(fill_value=0).add_prefix("cambio_carril_")
        full = pd.concat([s, pc.add_prefix("n_carril_"), pct, cv, cc], axis=1).fillna(0)
        full.index.name = "t"
        full.to_csv(out / f"sentidos_serie_{b}.csv")
        series[b] = full

    # resúmenes
    resumen = {
        "total": int(len(res)),
        "por_cat": res.cat.value_counts().to_dict(),
        "calzada_sentido": res.groupby(["calzada", "sentido"]).size().rename("n").reset_index().to_dict("records"),
        "calzada_sentido_cat": res.groupby(["calzada", "sentido", "cat"]).size().rename("n").reset_index().to_dict("records"),
        "carril": res[res.carril.notna()].groupby(["calzada", "carril", "cat"]).size().rename("n").reset_index().to_dict("records"),
        "carril_sentido_central": res[(res.calzada == "central") & res.carril.notna()].groupby(["carril", "sentido"]).size().rename("n").reset_index().to_dict("records"),
        "sin_carril": int(res.carril.isna().sum()),
        "cambios": res[res.n_lineas_carril >= 2].groupby(["calzada", "cat"]).agg(n=("cambios_carril", "size"),
                                                                              con_cambio=("cambios_carril", lambda s: int((s > 0).sum()))).reset_index().to_dict("records"),
        "contravia": res[res.contravia].groupby(["calzada", "tipo_contravia", "cat", "contravia_confirmada"]).size().rename("n").reset_index().to_dict("records"),
        "od": res.groupby(["calzada", "sentido", "entrada", "salida"]).size().rename("n").reset_index().to_dict("records"),
        "geo": {g: {k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items()}) for k, v in geo[g].items()} for g in order},
        "lado_ciclorruta": {str(int(k)): v for k, v in lado_dom.items()},
        "generado": pd.Timestamp.now().isoformat(timespec="seconds"),
    }
    t0 = pd.Timestamp("2023-09-08 07:40:00")
    def ser(df):
        return {"t": [(i - t0).total_seconds() for i in df.index], **{c: df[c].round(2).tolist() for c in df.columns}}
    data = {"resumen": resumen, "serie_1min": ser(series["1min"]), "serie_5min": ser(series["5min"])}
    a.site.mkdir(parents=True, exist_ok=True)
    (a.site / "data_sentidos.json").write_text(json.dumps(data, ensure_ascii=False, default=float))
    res.to_csv(a.site / "sentidos_actores.csv", index=False)
    for b in ("1min", "5min"):
        series[b].to_csv(a.site / f"sentidos_serie_{b}.csv")
    escena(a.site / "escena_sentidos.jpg", sc, geo, res, df, order)

    # informe en consola
    print("actores:", len(res), res.cat.value_counts().to_dict())
    print(res.groupby(["calzada", "sentido"]).size())
    for g in order:
        print(g, {cz: ([round(x, 3) for x in geo[g][cz]["picos"]], [round(x, 3) for x in geo[g][cz]["limites"]]) for cz in cz_list if cz in geo[g]},
              "bolardos", round(geo[g]["t_bolardos"], 3), "elevado", round(geo[g]["t_elevado"], 3),
              "marca cercana", None if geo[g]["t_marca_cercana"] is None else round(geo[g]["t_marca_cercana"], 3))
    print(res.groupby(["calzada", "carril"]).size())
    print("sin carril:", res.carril.isna().sum())
    print("cambios de carril:", (res.cambios_carril > 0).sum(), "de", (res.n_lineas_carril >= 2).sum())
    print("contravía:", res.contravia.sum(), "confirmadas:", res.contravia_confirmada.sum(),
          res[res.contravia_confirmada].groupby(["calzada", "cat"]).size().to_dict())
    print(res.groupby(["entrada", "salida"]).size().sort_values().tail(10))


def flecha(im, pts, c, w):
    import cv2
    if len(pts) < 2:
        return
    cv2.polylines(im, [pts], False, c, w, cv2.LINE_AA)
    a, b = pts[max(0, len(pts) - 4)], pts[-1]
    L = max(1.0, float(np.hypot(*(b - a))))
    cv2.arrowedLine(im, tuple(int(v) for v in a), tuple(int(v) for v in b), c, w, cv2.LINE_AA, tipLength=min(0.9, 18 / L))


def escena(path, sc, geo, res, df, order):
    import glob
    import cv2
    cap = cv2.VideoCapture(glob.glob("/datos/20230908/09.20.00*.mp4")[0])
    cap.set(cv2.CAP_PROP_POS_FRAMES, 4600)
    ok, im = cap.read()
    im = cv2.addWeighted(im, 0.55, np.full_like(im, 30), 0.45, 0)
    col = {("cercana", "hacia_camara"): (60, 180, 255), ("lejana", "alejandose"): (255, 160, 60),
           ("central", "hacia_camara"): (80, 220, 80), ("central", "alejandose"): (200, 90, 230)}
    rng = np.random.default_rng(0)
    trk = df.groupby("actor")
    for (cz, se), c in col.items():
        for ln in sorted(res[(res.calzada == cz) & (res.sentido == se)].carril.dropna().unique()):
            sel = res[(res.calzada == cz) & (res.sentido == se) & (res.carril == ln) & (res.cambios_carril == 0)
                      & res.cat.isin(["carro", "bus", "bicicleta"])]
            for k in sel.actor.sample(min(6, len(sel)), random_state=1):
                g = trk.get_group(k).sort_values("t")
                pts = g[["cx", "y2"]].rolling(15, min_periods=1).median().values[::5].astype(np.int32)
                flecha(im, pts, c, 2)
    # contravías de ejemplo
    for k in res[res.contravia_confirmada].actor.head(10):
        g = trk.get_group(k).sort_values("t")
        pts = g[["cx", "y2"]].rolling(15, min_periods=1).median().values[::5].astype(np.int32)
        flecha(im, pts, (40, 40, 240), 3)
    # líneas de conteo y límites de carril
    for g in order:
        a, b = np.array(sc["gates"][g], float)
        cv2.line(im, tuple(a.astype(int)), tuple(b.astype(int)), (220, 220, 220), 1, cv2.LINE_AA)
        for cz in ("cercana", "central", "lejana"):
            if cz not in geo[g]:
                continue
            for t in geo[g][cz]["limites"]:
                p = (a + t * (b - a)).astype(int)
                cv2.circle(im, tuple(p), 6, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.imwrite(str(path), im, [cv2.IMWRITE_JPEG_QUALITY, 88])


if __name__ == "__main__":
    main()
