"""Emisiones del tramo observado a partir del conteo + ficha técnica (VLM) + factores EMEP/EEA 2023 Tier 2.

Para cada vehículo contado se asigna categoría EEA y tecnología (norma Euro):
  1. norma que estimó el VLM; si es 'desconocida',
  2. año estimado por el VLM -> norma por fechas de la UE (SUPUESTO configurable: Colombia adoptó las normas
     más tarde, así que este paso tiende a SUBESTIMAR emisiones);
  3. sin ficha (carros fuera de la muestra, o fallo del VLM): factor esperado = promedio de los vehículos con
     ficha de la misma clase YOLO y franja (imputación por muestra).
Intensidad de línea por intervalo:  Q [g/km/s] = Σ_i EF_i [g/km] / Δt [s]  (vehículos que cruzan la línea principal).
Es la "fuerza de fuente" de la vía, comparable entre intervalos y directamente usable en un modelo de dispersión.

Salidas en <run>/analysis/: emisiones_vehiculos.parquet, emisiones_<bin>.csv
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

POL = ["NOx", "PM2.5", "CO", "NMVOC", "CO2"]
ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI"}
# SUPUESTO: año de modelo -> norma Euro según fechas de la UE (ver docstring)
EU_LDV = [(1992, 0), (1996, 1), (2000, 2), (2005, 3), (2010, 4), (2014, 5), (9999, 6)]
EU_HDV = [(1992, 0), (1995, 1), (2000, 2), (2005, 3), (2008, 4), (2013, 5), (9999, 6)]
EU_MOTO = [(1999, 0), (2003, 1), (2006, 2), (2016, 3), (2020, 4), (9999, 5)]
# Normas colombianas (ref/priors_bogota.json, c_normas_colombia): Res. 910/2008, Res. 1111/2013, Ley 1972/2019,
# Res. 762/2022. 'probable' = escenario central; 'legal_minimo' = pesimista; 'ue' = supuesto anterior (sensibilidad).
_CO = json.loads((Path(__file__).with_name("ref") / "priors_bogota.json").read_text())["c_normas_colombia"]["tablas"]


def tabla_norma(fam, comb, escenario):
    if escenario == "ue":
        return {"ldv": EU_LDV, "hdv": EU_HDV, "moto": EU_MOTO}[fam]
    key = {"moto": "moto", "hdv": "hdv_gnv" if comb == "gnv" else "hdv_diesel"}.get(fam) or (
        "ldv_diesel" if comb == "diesel" else "ldv_gasolina")
    t = _CO[key]
    return [tuple(x) for x in (t.get("legal_minimo") if escenario == "pesimista" else t.get("probable", t["legal_minimo"]))]


ESCENARIO = "probable"

# Flota oficial del SITP (TransMilenio, datos abiertos, cortes jun y nov 2023; flota_sitp_resumen.py lee los CSV).
# Para un bus del SITP no se puede saber su norma desde el video, pero sí su servicio (librea): se usa el factor
# ESPERADO de ese servicio, ponderado por la mezcla real de tipo de vehículo, combustible y norma.
SERVICIO_SITP = {"sitp_zonal_azul": ["URBANO"], "sitp_zonal_rojo": ["URBANO"], "sitp_zonal_amarillo": ["URBANO"],
                 "alimentador_verde": ["ALIMENTADOR", "ALIMENTADOR_V"], "sitp_complementario_naranja": ["COMPLEMENTARIO"],
                 "tm_troncal_articulado": ["TRONCAL"]}
_FLOTA = Path(__file__).with_name("datos_externos") / "flota_sitp_tm"


def _norma_flota(norma, tipo_veh):
    """(categoría EEA, nivel) de una fila de la flota vinculada; None = cero escape."""
    n, t = norma.upper(), tipo_veh.upper()
    if n.startswith("ELÉCTRICO") or n.startswith("ELECTRICO"):
        return None
    if "ARTICULADO" in t and "GAS" not in t:
        cat = "bus_articulado_diesel"
    elif "GAS" in t or "GNC" in n:
        cat = "bus_gnv"
    elif "HÍBRIDO" in n or "HIBRIDO" in n or "ELÉCTRICO" in n:
        cat = "bus_hibrido_diesel"
    elif any(k in t for k in ("(50)", "(40)", "(19)", " 50")):
        cat = "bus_midi_diesel"
    else:
        cat = "bus_estandar_diesel"
    # "(<) A EURO IV" se toma como Euro III (supuesto conservador); "EURO V-CON FILTRO" como Euro V
    lv = 3 if "(<)" in n else next((v for k, v in (("VI", 6), ("IV", 4), ("V", 5), ("III", 3), ("II", 2)) if f"EURO {k}" in n), 5)
    return cat, lv


def factores_flota(EF):
    """{servicio: {contaminante: g/km esperado}} a partir de la flota vinculada de 2023."""
    fs = sorted(_FLOTA.glob("buses-en-operacion-*-2023.csv"))
    if not fs:
        return {}
    df = pd.concat([pd.read_csv(f, sep=";", encoding="latin-1", dtype=str, usecols=lambda c: c != "Matricula") for f in fs])
    df.columns = [c.strip() for c in df.columns]
    out = {}
    for srv, g in df.groupby(df.TipoServicio.str.strip().str.upper()):
        acc, n = {p: 0.0 for p in POL}, 0
        for (norma, tv), k in g.groupby(["Nivel Emsion", "TipoVehiculo"]).size().items():
            ct = _norma_flota(str(norma), str(tv))
            if ct is not None:
                cat, lv = ct
                tec = tecnologia(cat, "hdv", lv, EF[cat]["tecnologias"])
                for p in POL:
                    acc[p] += k * (EF[cat]["tecnologias"][tec].get(p) or 0.0)
            n += k
        out[srv] = (acc, n)
    return out


def categoria(f):
    """Ficha VLM -> (categoría EEA o 'cero_escape', familia de tecnología 'ldv'|'hdv'|'moto')."""
    tipo, comb = f.get("tipo") or "", (f.get("combustible") or "desconocido")
    cc = f.get("cilindraje_cc") or 0
    if comb == "electrico" or tipo in ("moto_electrica", "bicicleta", "bicicleta_electrica", "patineta_electrica"):
        return "cero_escape", None
    if tipo.startswith("moto"):
        return ("moto_4t_250_750" if cc and cc >= 250 else "moto_4t_menor_250"), "moto"
    if tipo in ("automovil", "taxi"):
        if comb == "diesel":
            return "auto_diesel", "ldv"
        if comb == "gnv":
            return "auto_gnv", "ldv"
        if comb == "hibrido":
            return "auto_hibrido", "ldv"
        return ("auto_gasolina_mediano" if cc and cc > 1400 else "auto_gasolina_pequeno"), "ldv"
    if tipo == "camioneta_suv":
        return {"diesel": "suv_diesel", "hibrido": "auto_hibrido", "gnv": "auto_gnv"}.get(comb, "suv_gasolina"), "ldv"
    if tipo in ("pickup", "van_furgon"):
        return ("liviano_carga_diesel" if comb == "diesel" else "liviano_carga_gasolina"), "ldv"
    if tipo in ("microbus_buseta", "bus_urbano_sitp", "bus_articulado_transmilenio", "bus_intermunicipal_o_especial"):
        if comb == "gnv":
            return "bus_gnv", "hdv"
        if comb == "hibrido":
            return "bus_hibrido_diesel", "hdv"
        return {"microbus_buseta": "bus_midi_diesel", "bus_articulado_transmilenio": "bus_articulado_diesel"}.get(
            tipo, "bus_estandar_diesel"), "hdv"
    if tipo == "camion_liviano":
        return "camion_rigido_7_12t", "hdv"
    if tipo == "camion_mediano":
        return "camion_rigido_12_14t", "hdv"
    if tipo == "camion_pesado_o_volqueta":
        return "camion_rigido_20_26t", "hdv"
    return None, None


def nivel_euro(f, fam):
    """Nivel 0..6 (0 = pre-Euro) y su origen.

    Desde 2026-12-16 el nivel se deduce del AÑO estimado con la tabla de normas de Colombia (escenario global
    ESCENARIO). La norma que declara el modelo de visión solo se usa si no estimó el año: esa norma la infería
    con calendario europeo, que subestima emisiones en Colombia (adopción más tardía).
    """
    a0, a1 = f.get("anio_min"), f.get("anio_max")
    if a0 or a1:
        y = np.nanmean([v for v in (a0, a1) if v])
        tab = tabla_norma(fam, f.get("combustible"), ESCENARIO)
        return next(lv for lim, lv in tab if y <= lim), f"anio_{ESCENARIO}"
    n = (f.get("norma") or f.get("norma_emisiones") or "").strip()
    rom = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}
    if n.lower().startswith("pre"):
        return 0, "norma_ia"
    if n.startswith("Euro "):
        x = n.split()[1]
        lv = rom.get(x) or (int(x) if x.isdigit() else None)
        if lv:
            return lv, "norma_ia"
    return None, "sin_dato"


def tecnologia(cat, fam, lv, tecs):
    if lv is None:
        return None
    if fam == "hdv":
        if lv == 0:
            t = "Conventional"
        elif lv == 6:
            t = "Euro VI A/B/C"
        else:
            t = f"Euro {ROMAN[lv]}"
        if t not in tecs:  # p. ej. buses GNV / híbridos tienen menos filas
            t = min(tecs, key=lambda k: abs(_lv(k) - lv))
        return t
    if fam == "moto":
        t = "Conventional" if lv == 0 else f"Euro {min(lv, 5)}"
    else:
        t = ("Improved Conventional" if "Improved Conventional" in tecs else "Conventional") if lv == 0 else (
            "Euro 6 a/b/c" if lv >= 6 else f"Euro {lv}")
    if t not in tecs:
        t = min(tecs, key=lambda k: abs(_lv(k) - lv))
    return t


def _lv(tec):
    for k, v in {"VI": 6, "V": 5, "IV": 4, "III": 3, "II": 2, "I": 1}.items():
        if tec.startswith(f"Euro {k}") and (len(tec) == 5 + len(k) or tec[5 + len(k)] == " "):
            return v
    for d in range(6, 0, -1):
        if tec.startswith(f"Euro {d}"):
            return d
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--factores", type=Path, default=Path(__file__).with_name("ref") / "factores_emision_eea2023.json")
    ap.add_argument("--bins", default="10s,1min,5min")
    ap.add_argument("--validaciones", type=Path, help="revision/validaciones.json (decisiones humanas)")
    ap.add_argument("--escenario", choices=["probable", "pesimista", "ue"], default="probable",
                    help="tabla año→norma: Colombia probable (central), Colombia mínimo legal, o fechas UE (anterior)")
    ap.add_argument("--buses", choices=["flota", "ficha"], default="flota",
                    help="norma de buses SITP: mezcla oficial de la flota por servicio (flota) o año de la ficha VLM (ficha)")
    ap.add_argument("--sufijo", default="", help="sufijo para archivos de salida (análisis de sensibilidad)")
    a = ap.parse_args()
    global ESCENARIO
    ESCENARIO = a.escenario
    EF = json.loads(a.factores.read_text())["categorias"]
    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    if "vlm_clase" not in act:
        act["vlm_clase"] = None
    veh = act[act.contable & act.clase_yolo.isin(["carro", "moto", "bus", "camion"])].copy()

    fichas = {}
    for f in sorted((a.run / "ficha").glob("*.jsonl")):
        for r in map(json.loads, f.open()):
            if "error" not in r:
                fichas[(r["video"], r["track_id"])] = r
    val = json.loads(a.validaciones.read_text()) if a.validaciones and a.validaciones.exists() else {}
    # clasificador de buses por librea y forma (buses_*.py): corrige "articulado" a buses rígidos
    pb = a.run / "buses" / "predicciones.csv"
    bus_cls = {}
    if pb.exists():
        bp = pd.read_csv(pb)
        bus_cls = {(r.video, int(r.track_id)): r.clase for r in bp.itertuples()}
    ff = factores_flota(EF) if a.buses == "flota" else {}
    n_corr, n_flota = 0, 0
    recs = []
    for r in veh.itertuples():
        f = fichas.get((r.video, r.track_id))
        h = val.get(f"{r.video}|{r.track_id}")
        bc = bus_cls.get((r.video, int(r.track_id)))
        if f and f.get("tipo") == "bus_articulado_transmilenio" and bc and bc != "tm_troncal_articulado":
            # sin fuelle según el clasificador (padrón ~12 m): factor de bus estándar, no de articulado
            f = dict(f, tipo="bus_urbano_sitp", _corregido_articulado=True)
            n_corr += 1
        if f and r.clase_yolo == "moto":
            f = dict(f)
            ia_electrica = f.get("tipo") == "moto_electrica" or f.get("combustible") == "electrico" or r.vlm_clase == "moto_electrica"
            humano_ok = h and ((h["estado"] == "correcto" and r.vlm_clase == "moto_electrica") or h.get("clase_real") == "moto_electrica")
            if ia_electrica and not humano_ok:
                # la revisión humana mostró que ~80 % de las "motos eléctricas" de la IA son de combustión:
                # solo se acepta cero escape si una persona lo confirmó
                f.update(tipo="moto_urbana_100_200cc", combustible="gasolina", _electrica_no_confirmada=True)
            elif humano_ok:
                f.update(tipo="moto_electrica", combustible="electrico")
        row = {"video": r.video, "track_id": r.track_id, "ficha": f is not None}
        if f is None and r.clase_yolo == "bus" and bc in SERVICIO_SITP and ff:
            f = {}  # sin ficha, pero la librea basta para la mezcla de flota
        if f is not None:
            cat, fam = categoria(f)
            row.update(tipo=f.get("tipo"), combustible=f.get("combustible"), marca=f.get("marca"),
                       modelo=f.get("modelo"), anio_min=f.get("anio_min"), anio_max=f.get("anio_max"),
                       norma_vlm=f.get("norma") or f.get("norma_emisiones"), categoria=cat,
                       electrica_no_confirmada=bool(f.get("_electrica_no_confirmada")),
                       revision_humana=h["estado"] if h else None)
            srvs = SERVICIO_SITP.get(bc) if r.clase_yolo == "bus" else None
            if srvs and ff and all(x in ff for x in srvs):
                tot_n = sum(ff[x][1] for x in srvs)
                row.update({p: sum(ff[x][0][p] for x in srvs) / tot_n for p in POL},
                           tecnologia=f"mezcla flota SITP 2023 ({'+'.join(srvs)})", origen_norma="flota_sitp_2023",
                           servicio_sitp="+".join(srvs))
                n_flota += 1
            elif cat == "cero_escape":
                row.update({p: 0.0 for p in POL}, tecnologia="eléctrico/cero escape", origen_norma="tipo")
            elif cat:
                lv, origen = nivel_euro(f, fam)
                tec = tecnologia(cat, fam, lv, EF[cat]["tecnologias"])
                row.update(tecnologia=tec, origen_norma=origen)
                if tec:
                    row.update({p: EF[cat]["tecnologias"][tec].get(p) for p in POL})
        recs.append(row)
    e = pd.DataFrame(recs)
    for p in POL:
        if p not in e:
            e[p] = np.nan
    e = veh[["video", "track_id", "clase_yolo", "calzada", "sentido", "t_cruce", "vel_kmh"]].merge(e, on=["video", "track_id"])
    if "electrica_no_confirmada" in e:
        print("motos 'eléctricas' de la IA no confirmadas -> combustión:", int(e.electrica_no_confirmada.fillna(False).sum()))
    # imputación: promedio de la muestra con ficha, por clase YOLO y franja (luego solo por clase)
    e["imputado"] = e[POL[0]].isna()
    for keys in (["clase_yolo", "calzada"], ["clase_yolo"]):
        m = e[~e.imputado].groupby(keys)[POL].mean()
        idx = e[POL[0]].isna()
        if idx.any() and len(m):
            fill = e.loc[idx, keys].merge(m, left_on=keys, right_index=True, how="left")[POL]
            e.loc[idx, POL] = fill.values
    print(f"escenario de normas: {ESCENARIO} | buses 'articulados' corregidos a padrón: {n_corr} | "
          f"buses con mezcla de flota SITP: {n_flota}")
    e.to_parquet(a.run / "analysis" / f"emisiones_vehiculos{a.sufijo}.parquet", index=False)

    for b in a.bins.split(","):
        dt = pd.Timedelta(b).total_seconds()
        g = e.groupby(pd.Grouper(key="t_cruce", freq=b))
        q = (g[POL].sum() / dt).add_prefix("Q_").add_suffix("_g_km_s")
        by = e.assign(grupo=np.where(e.clase_yolo.isin(["bus", "camion"]), "pesados", e.clase_yolo))
        qn = by.groupby([pd.Grouper(key="t_cruce", freq=b), "grupo"])["NOx"].sum().unstack(fill_value=0) / dt
        qn.columns = [f"Q_NOx_{c}" for c in qn.columns]
        qp = by.groupby([pd.Grouper(key="t_cruce", freq=b), "grupo"])["PM2.5"].sum().unstack(fill_value=0) / dt
        qp.columns = [f"Q_PM2.5_{c}" for c in qp.columns]
        out = pd.concat([q, qn, qp], axis=1).fillna(0)
        out.index.name = "t"
        out.to_csv(a.run / "analysis" / f"emisiones_{b}{a.sufijo}.csv")

    con = e[~e.imputado]
    print(f"vehículos: {len(e)} | con ficha: {int(e.ficha.sum())} | factor directo: {len(con)} | imputados: {int(e.imputado.sum())}")
    print("origen de la norma:", con.origen_norma.value_counts().to_dict() if "origen_norma" in con else {})
    tot = e[POL].sum()
    print("aporte por clase (% del total del día):")
    print((e.groupby("clase_yolo")[POL].sum() / tot * 100).round(1).to_string())


if __name__ == "__main__":
    main()
