"""Exporta todos los datos extraídos como tablas CSV descargables + manifiesto para la página "Datos y descargas".

Salida: resultados/datos/*.csv, diccionario_columnas.csv, manifest.json, todo_los_datos.zip
"""
import json
import os
import shutil
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

RUN = Path(os.environ.get("VIALAB_RUN", "/opt/vialab/runs/20230908_v2"))  # corrida a exportar
AN = RUN / "analysis"
RES = Path("/datos/20230908/resultados")
OUT = RES / "datos"
OUT.mkdir(exist_ok=True)
VEH = ["carro", "moto", "bus", "camion"]
DIC = []  # (archivo, columna, descripción)


def tipo_simple(clase_final, ficha_tipo=None):
    c = str(clase_final)
    if ficha_tipo == "taxi" or c == "taxi":
        return "taxi"
    if c.startswith("moto_electrica"):
        return "moto_electrica"
    if c.startswith("moto"):
        return "moto"
    if c.startswith("bus") or c in ("buseta", "buseta_o_microbus"):
        return "bus"
    if c.startswith("camion"):
        return "camion"
    if c in ("ciclista", "bicicleta", "bicicleta_electrica"):
        return "bicicleta"
    if c.startswith("patineta"):
        return "patineta"
    if c in ("carro", "carro_particular", "camioneta_suv"):
        return "carro"
    return "otro"


def guardar(df, name, desc, cols):
    p = OUT / name
    df.to_csv(p, index=False)
    for c, d in cols.items():
        DIC.append((name, c, d))
    return {"archivo": name, "descripcion": desc, "filas": int(len(df)), "columnas": list(df.columns),
            "bytes": p.stat().st_size}


man = {"tablas": [], "videos": []}
act = pd.read_parquet(AN / "actores.parquet")
emi = pd.read_parquet(AN / "emisiones_vehiculos.parquet")
cin = pd.read_parquet(AN / "cinematica.parquet")
cin1 = pd.read_parquet(AN / "cinematica_1s.parquet")
c = act[act.contable].copy()
c = c.merge(emi[["video", "track_id", "tipo", "combustible", "marca", "modelo", "anio_min", "anio_max", "norma_vlm",
                 "categoria", "tecnologia", "origen_norma", "NOx", "PM2.5", "CO", "NMVOC", "CO2", "imputado"]],
            on=["video", "track_id"], how="left")
c = c.merge(cin, on=["video", "track_id"], how="left")
c["tipo_simple"] = [tipo_simple(a, b) for a, b in zip(c.clase_final, c.tipo)]

# 1) actores contados -------------------------------------------------------
cols1 = {
    "hora_cruce": "Hora en que cruzó la línea principal de conteo (juego A)", "video": "Segmento de 5 min de origen",
    "track_id": "Id del seguimiento dentro del segmento", "calzada": "Franja: cercana (hacia la cámara), central (ciclorruta), lejana",
    "sentido": "hacia_camara o alejandose", "clase_detector": "Clase del detector YOLO (COCO)",
    "clase_final": "Clase final (IA de visión + revisión humana)", "tipo_simple": "Tipo agrupado para conteos",
    "vel_kmh": "Velocidad media en la zona calibrada (km/h, ±15 %)",
    "validacion_lineas": "Cuántas de las 3 líneas cruzó: validado_3_lineas, 2_lineas, recuperado_1_linea, 3_lineas_orden_dudoso",
    "tramo_lejana_principal_s": "Tiempo de viaje entre la línea lejana y la principal (s)",
    "tramo_principal_secundaria_s": "Tiempo de viaje entre la principal y la secundaria (s)",
    "revision_humana": "Decisión de la revisión de casos borde (correcto/incorrecto) si la hubo",
    "ficha_tipo": "Tipo de vehículo según la ficha técnica de la IA", "combustible": "Combustible estimado por la IA",
    "marca": "Marca estimada", "modelo": "Modelo estimado", "anio_min": "Año de modelo mínimo estimado",
    "anio_max": "Año de modelo máximo estimado", "norma_ia": "Norma de emisiones estimada por la IA",
    "categoria_eea": "Categoría de vehículo EMEP/EEA asignada", "tecnologia_eea": "Tecnología/norma EEA usada para el factor",
    "origen_norma": "De dónde salió la norma: norma (IA), anio_UE (por año), tipo (eléctrico)",
    "EF_NOx_g_km": "Factor de emisión NOx (g/km, EEA 2023 Tier 2)", "EF_PM25_g_km": "Factor de emisión PM2.5 de escape (g/km)",
    "EF_CO_g_km": "Factor de emisión CO (g/km)", "EF_NMVOC_g_km": "Factor de emisión COVNM (g/km)", "EF_CO2_g_km": "Factor de emisión CO2 (g/km)",
    "ef_imputado": "True si el factor es el promedio de su clase (sin ficha utilizable)",
    "seg_en_zona": "Segundos observados en la zona calibrada", "a_abs_max_ms2": "Aceleración absoluta máxima (m/s², indicativa)",
    "vsp_medio_kw_t": "Potencia específica media (kW/t)", "frac_ralenti": "Fracción del tiempo a < 2 km/h"}
A1 = pd.DataFrame({
    "hora_cruce": c.t_cruce.dt.strftime("%H:%M:%S.%f").str[:-4], "video": c.video, "track_id": c.track_id, "calzada": c.calzada,
    "sentido": c.sentido, "clase_detector": c.clase_yolo, "clase_final": c.clase_final, "tipo_simple": c.tipo_simple,
    "vel_kmh": c.vel_kmh.round(1), "validacion_lineas": c.validacion, "tramo_lejana_principal_s": c.tramo_lejana_principal_s.round(2),
    "tramo_principal_secundaria_s": c.tramo_principal_secundaria_s.round(2), "revision_humana": c.revision_humana,
    "ficha_tipo": c.tipo, "combustible": c.combustible, "marca": c.marca, "modelo": c.modelo, "anio_min": c.anio_min,
    "anio_max": c.anio_max, "norma_ia": c.norma_vlm, "categoria_eea": c.categoria, "tecnologia_eea": c.tecnologia,
    "origen_norma": c.origen_norma, "EF_NOx_g_km": c.NOx, "EF_PM25_g_km": c["PM2.5"], "EF_CO_g_km": c.CO,
    "EF_NMVOC_g_km": c.NMVOC, "EF_CO2_g_km": c.CO2, "ef_imputado": c.imputado, "seg_en_zona": c.seg_en_zona,
    "a_abs_max_ms2": c.a_abs_max.round(2), "vsp_medio_kw_t": c.vsp_medio.round(2), "frac_ralenti": c.frac_ralenti.round(3)})
A1 = A1.sort_values("hora_cruce")
man["tablas"].append({"grupo": "Actores", "titulo": "Actores contados (uno por fila)", **guardar(
    A1, "actores_contados.csv", "Cada vehículo, bicicleta o patineta que cruzó la línea de conteo, con su velocidad, validación, ficha técnica y factores de emisión.", cols1)})

# 2) serie maestra ----------------------------------------------------------
hub = json.load(open(RES / "hub" / "data.json"))
t0 = pd.Timestamp(hub["t0"])
dens = pd.DataFrame(np.array(hub["density"]).T, columns=["dens_cercana", "dens_central", "dens_lejana"])
dens.index = t0 + pd.to_timedelta(dens.index, unit="s")
peat = pd.Series(1, index=t0 + pd.to_timedelta(hub["peatones"], unit="s"))
ab = pd.read_parquet(RUN / "cruce_AB" / "estado_ab.parquet")
abA, abB = ab[ab.juego == "A"], ab[ab.juego == "B"]
abC = pd.concat([abA, abB[abB.estado.isin(["solo_B_nueva", "solo_B_sin_verificar"])]])
eq = c[c.clase_yolo.isin(VEH)]
TIPOS = ["carro", "taxi", "moto", "moto_electrica", "bus", "camion", "bicicleta", "patineta", "otro"]
cols2 = {"inicio_intervalo": "Hora de inicio del intervalo", "total": "Actores contados (juego A)",
         **{f"n_{t}": f"Conteo de {t.replace('_', ' ')}" for t in TIPOS},
         "n_cercana": "Conteo en la calzada cercana (hacia la cámara)", "n_central": "Conteo en la ciclorruta central",
         "n_lejana": "Conteo en la calzada lejana (alejándose)",
         "vel_media_vehicular_kmh": "Velocidad media de carros, motos, buses y camiones", "vel_p85_vehicular_kmh": "Percentil 85 de velocidad vehicular",
         "vel_media_cercana_kmh": "Velocidad media vehicular, calzada cercana", "vel_media_lejana_kmh": "Velocidad media vehicular, calzada lejana",
         "frac_lentos_menor_10kmh": "Fracción de vehículos a menos de 10 km/h",
         "dens_cercana": "Vehículos presentes en escena en promedio, calzada cercana", "dens_central": "Idem, ciclorruta",
         "dens_lejana": "Idem, calzada lejana", "peatones_nuevos": "Peatones que aparecen en el intervalo",
         "combinado_AB": "Conteo combinado de los dos juegos de líneas sin duplicados", "acuerdo_AB_pct": "% de actores contados por ambos juegos",
         "Q_NOx_g_km_s": "Fuerza de emisión NOx del tramo (g/km/s)", "Q_PM25_g_km_s": "Fuerza de emisión PM2.5 (g/km/s)",
         "Q_CO_g_km_s": "Fuerza de emisión CO (g/km/s)", "Q_NMVOC_g_km_s": "Fuerza de emisión COVNM (g/km/s)", "Q_CO2_g_km_s": "Fuerza de emisión CO2 (g/km/s)",
         "Q_NOx_pesados_g_km_s": "NOx de buses y camiones", "Q_PM25_pesados_g_km_s": "PM2.5 de buses y camiones",
         "Q_NOx_carros_g_km_s": "NOx de carros", "Q_NOx_motos_g_km_s": "NOx de motos"}
for b, lab in [("10s", "10 s"), ("1min", "1 min"), ("5min", "5 min")]:
    dt = pd.Timedelta(b).total_seconds()
    G = lambda df, key="t_cruce": df.groupby(pd.Grouper(key=key, freq=b))
    S = pd.DataFrame({"total": G(c).size()})
    for t in TIPOS:
        S[f"n_{t}"] = G(c[c.tipo_simple == t]).size()
    for z in ["cercana", "central", "lejana"]:
        S[f"n_{z}"] = G(c[c.calzada == z]).size()
    S["vel_media_vehicular_kmh"] = G(eq).vel_kmh.mean()
    S["vel_p85_vehicular_kmh"] = G(eq).vel_kmh.quantile(.85)
    S["vel_media_cercana_kmh"] = G(eq[eq.calzada == "cercana"]).vel_kmh.mean()
    S["vel_media_lejana_kmh"] = G(eq[eq.calzada == "lejana"]).vel_kmh.mean()
    S["frac_lentos_menor_10kmh"] = G(eq).vel_kmh.apply(lambda s: (s < 10).mean() if len(s) else np.nan)
    S = S.join(dens.resample(b).mean(), how="outer").join(peat.resample(b).sum().rename("peatones_nuevos"), how="outer")
    S["combinado_AB"] = abC.groupby(pd.Grouper(key="t", freq=b)).size()
    amb = abA[abA.estado == "ambos"].groupby(pd.Grouper(key="t", freq=b)).size()
    S["acuerdo_AB_pct"] = (100 * amb / S.combinado_AB).round(1)
    for p, n in [("NOx", "NOx"), ("PM2.5", "PM25"), ("CO", "CO"), ("NMVOC", "NMVOC"), ("CO2", "CO2")]:
        S[f"Q_{n}_g_km_s"] = G(c)[p].sum() / dt
    pes = c[c.clase_yolo.isin(["bus", "camion"])]
    S["Q_NOx_pesados_g_km_s"] = G(pes).NOx.sum() / dt
    S["Q_PM25_pesados_g_km_s"] = G(pes)["PM2.5"].sum() / dt
    S["Q_NOx_carros_g_km_s"] = G(c[c.clase_yolo == "carro"]).NOx.sum() / dt
    S["Q_NOx_motos_g_km_s"] = G(c[c.clase_yolo == "moto"]).NOx.sum() / dt
    S = S[(S.index >= t0) & (S.index < t0 + pd.Timedelta(seconds=8400))]
    cnt = [k for k in S.columns if k.startswith("n_") or k in ("total", "peatones_nuevos", "combinado_AB")]
    S[cnt] = S[cnt].fillna(0).astype(int)
    S = S.round(4).reset_index(names="inicio_intervalo")
    S["inicio_intervalo"] = S.inicio_intervalo.dt.strftime("%Y-%m-%d %H:%M:%S")
    man["tablas"].append({"grupo": "Series de tiempo", "titulo": f"Serie maestra cada {lab}", **guardar(
        S, f"serie_maestra_{b}.csv", f"Todo lo de las gráficas por intervalo de {lab}: conteo por tipo y calzada, velocidad, densidad, peatones, doble validación y emisiones.", cols2)})

# 3) densidad por segundo -----------------------------------------------------
D = dens.reset_index(names="segundo")
D["segundo"] = D.segundo.dt.strftime("%H:%M:%S")
man["tablas"].append({"grupo": "Series de tiempo", "titulo": "Densidad por segundo", **guardar(
    D, "densidad_por_segundo.csv", "Vehículos presentes en la zona de medición, promedio de cada segundo, por calzada.",
    {"segundo": "Hora", "dens_cercana": "Vehículos presentes, calzada cercana", "dens_central": "Ciclorruta",
     "dens_lejana": "Calzada lejana"})})

# 4) velocidades ----------------------------------------------------------------
V = (c[c.vel_kmh.notna()].groupby(["tipo_simple", "calzada"]).vel_kmh
     .describe(percentiles=[.15, .5, .85]).reset_index().rename(columns={"count": "n", "15%": "p15", "50%": "mediana", "85%": "p85"}))
V = V[["tipo_simple", "calzada", "n", "mean", "p15", "mediana", "p85", "min", "max"]].round(1).rename(columns={"mean": "media"})
man["tablas"].append({"grupo": "Velocidad y cinemática", "titulo": "Velocidades por tipo y calzada", **guardar(
    V, "velocidades_por_tipo_calzada.csv", "Distribución de velocidades (km/h) por tipo de actor y calzada.",
    {"tipo_simple": "Tipo", "calzada": "Calzada", "n": "Actores con velocidad", "media": "Media", "p15": "Percentil 15",
     "mediana": "Mediana", "p85": "Percentil 85", "min": "Mínimo", "max": "Máximo"})})
K = cin1.copy()
K["t"] = K.t.dt.strftime("%H:%M:%S")
K = K.round(3)
man["tablas"].append({"grupo": "Velocidad y cinemática", "titulo": "Cinemática por vehículo y segundo", **guardar(
    K, "cinematica_por_segundo.csv", "Velocidad, aceleración, potencia específica (VSP) y modo de operación MOVES de cada vehículo en cada segundo dentro de la zona calibrada.",
    {"t": "Hora", "v_kmh": "Velocidad (km/h)", "a_ms2": "Aceleración (m/s², indicativa)", "vsp_kwt": "Potencia específica (kW/t)",
     "opmode": "Modo de operación MOVES (0 frenado, 1 ralentí, 11-16 <25 mph, 21-30 25-50 mph)", "vsp_formula": "Fórmula usada"})})
OP = cin1[cin1.clase_yolo.isin(VEH)].groupby(["clase_yolo", "opmode"]).size().rename("vehiculo_segundos").reset_index()
OP["pct_de_la_clase"] = (100 * OP.vehiculo_segundos / OP.groupby("clase_yolo").vehiculo_segundos.transform("sum")).round(2)
man["tablas"].append({"grupo": "Velocidad y cinemática", "titulo": "Modos de operación por clase", **guardar(
    OP, "modos_operacion_por_clase.csv", "Cuánto tiempo pasa cada clase en frenado, ralentí, crucero y aceleración (modos MOVES).",
    {"clase_yolo": "Clase", "opmode": "Modo MOVES", "vehiculo_segundos": "Segundos observados", "pct_de_la_clase": "% del tiempo de la clase"})})

# 5) flota y emisiones ------------------------------------------------------------
E = emi.copy()
FL = (E[E.ficha].groupby(["clase_yolo", "tipo", "combustible", "tecnologia"], dropna=False).size().rename("vehiculos").reset_index()
      .sort_values("vehiculos", ascending=False))
man["tablas"].append({"grupo": "Flota y emisiones", "titulo": "Composición de la flota", **guardar(
    FL, "flota_composicion.csv", "Vehículos por clase, tipo, combustible y tecnología/norma (ficha técnica de la IA).",
    {"clase_yolo": "Clase del detector", "tipo": "Tipo de la ficha", "combustible": "Combustible", "tecnologia": "Tecnología EEA", "vehiculos": "Cantidad"})})
MM = (E[E.ficha & E.marca.notna() & ~E.marca.astype(str).str.contains("desconoc", case=False)]
      .groupby(["clase_yolo", "marca", "modelo"], dropna=False).agg(vehiculos=("track_id", "size"),
                                                                     anio_medio=("anio_min", lambda s: round(np.nanmean(s), 0) if s.notna().any() else np.nan))
      .reset_index().sort_values("vehiculos", ascending=False))
man["tablas"].append({"grupo": "Flota y emisiones", "titulo": "Marcas y modelos", **guardar(
    MM, "marcas_modelos.csv", "Marcas y modelos identificados por la IA (sin placas).",
    {"marca": "Marca", "modelo": "Modelo", "vehiculos": "Cantidad", "anio_medio": "Año mínimo medio estimado"})})
E["grupo"] = np.where((E.clase_yolo == "bus") & (E.categoria == "cero_escape"), "bus_electrico", E.clase_yolo)
tot = E[["NOx", "PM2.5", "CO", "NMVOC", "CO2"]].sum()
QE = E.groupby("grupo").agg(vehiculos=("track_id", "size"), NOx_g_km=("NOx", "sum"), PM25_g_km=("PM2.5", "sum"),
                            CO_g_km=("CO", "sum"), NMVOC_g_km=("NMVOC", "sum"), CO2_g_km=("CO2", "sum")).reset_index()
QE["pct_trafico"] = (100 * QE.vehiculos / QE.vehiculos.sum()).round(2)
for p, k in [("NOx", "NOx_g_km"), ("PM2.5", "PM25_g_km"), ("CO", "CO_g_km"), ("CO2", "CO2_g_km")]:
    QE[f"pct_{k.split('_')[0]}"] = (100 * QE[k] / tot[p]).round(2)
man["tablas"].append({"grupo": "Flota y emisiones", "titulo": "¿Quién emite? Tráfico vs emisiones", **guardar(
    QE.round(2), "quien_emite.csv", "Participación de cada grupo en el tráfico y en las emisiones totales del día (g por km de vía).",
    {"grupo": "Grupo", "vehiculos": "Vehículos", "NOx_g_km": "NOx emitido por km de vía en el día (g)", "pct_trafico": "% del tráfico",
     "pct_NOx": "% del NOx", "pct_PM25": "% del PM2.5", "pct_CO": "% del CO", "pct_CO2": "% del CO2"})})
fe = json.load(open("/opt/vialab/ref/factores_emision_eea2023.json"))
FE = pd.DataFrame([{"categoria": k, "categoria_eea": v["eea"], "tablas_eea": "/".join(v["tablas"]), "tecnologia": t, **vals}
                   for k, v in fe["categorias"].items() for t, vals in v["tecnologias"].items()])
man["tablas"].append({"grupo": "Flota y emisiones", "titulo": "Factores de emisión EMEP/EEA 2023", **guardar(
    FE, "factores_emision_eea2023.csv", fe["fuente"], {"tecnologia": "Norma/tecnología", "NOx": "g/km", "PM2.5": "g/km, escape", "CO": "g/km", "NMVOC": "g/km", "CO2": "g/km"})})

SN = pd.read_csv(AN / "emisiones_sensibilidad_normas.csv")
man["tablas"].append({"grupo": "Flota y emisiones", "titulo": "Sensibilidad a la tabla de normas", **guardar(
    SN, "emisiones_sensibilidad_normas.csv", "", {"escenario": "Tabla año→norma usada", "NOx_g_km": "NOx total del día por km de vía (g)",
    "pesados_%NOx": "% del NOx de buses y camiones"})})

FS = pd.concat([pd.read_csv(f, sep=";", encoding="latin-1", dtype=str, usecols=lambda c: c != "Matricula").assign(corte=f.stem.split("-")[-2] + "-2023")
                for f in sorted(Path("/opt/vialab/datos_externos/flota_sitp_tm").glob("buses-en-operacion-*-2023.csv"))])
FS.columns = [c.strip() for c in FS.columns]
FS = FS.groupby(["corte", "TipoServicio", "TipoVehiculo", "Nivel Emsion", "Marca"]).size().rename("buses").reset_index() \
       .rename(columns={"TipoServicio": "servicio", "TipoVehiculo": "tipo_vehiculo", "Nivel Emsion": "norma", "Marca": "marca"})
man["tablas"].append({"grupo": "Flota y emisiones", "titulo": "Flota oficial del SITP 2023", **guardar(
    FS, "flota_sitp_2023.csv", "Flota vinculada del SITP, TransMilenio S.A. (CC-BY-4.0)", {"buses": "Número de buses en el corte", "norma": "Nivel de emisión declarado"})})

# 6) doble validación y comparación de detectores ---------------------------------------
AB = ab.copy()
AB["t"] = AB.t.dt.strftime("%H:%M:%S.%f").str[:-4]
man["tablas"].append({"grupo": "Validación", "titulo": "Doble validación A/B por actor", **guardar(
    AB.round(1), "doble_validacion_por_actor.csv", "Estado de cada actor en los dos juegos de líneas (cercano A y lejano B).",
    {"juego": "A (cercano) o B (lejano)", "estado": "ambos, solo_A, solo_B_nueva, solo_B_duplicado, solo_B_dudosa, solo_B_sin_verificar"})})
man["tablas"].append({"grupo": "Validación", "titulo": "Doble validación A/B: resumen", **guardar(
    pd.read_csv(RUN / "cruce_AB" / "resumen_estado_ab.csv"), "doble_validacion_resumen.csv",
    "Conteo de A, B y combinado por tipo, con cuántos actores pierde cada juego.", {})})
cmp = Path("/opt/vialab/bench/comparacion.csv")
if cmp.exists():
    man["tablas"].append({"grupo": "Validación", "titulo": "Comparación de detectores", **guardar(
        pd.read_csv(cmp), "comparacion_detectores.csv", "Recall de cada detector sobre 308 cuadros (YOLO11x, YOLO26x, RF-DETR, mosaico, NVIDIA LocateAnything).", {})})
rev = []
for f, tipo in [("validaciones.json", "casos_borde"), ("pares.json", "pares_AB"), ("detecciones.json", "detecciones")]:
    p = RES / "hub" / "revision" / f
    if p.exists():
        for k, v in json.load(open(p)).items():
            rev.append({"revision": tipo, "clave": k, **v})
man["tablas"].append({"grupo": "Validación", "titulo": "Revisiones humanas", **guardar(
    pd.DataFrame(rev), "revisiones_humanas.csv", "Todas las decisiones tomadas en las páginas de revisión.",
    {"revision": "casos_borde, pares_AB o detecciones", "clave": "Actor u objeto revisado", "estado": "Decisión", "clase_real": "Clase corregida"})})
ev = []
for p in sorted((RES / "evaluacion" / "conteos").glob("*.json")):
    d = json.load(open(p))
    ev += [{"evaluador": d["evaluador"], "segmento": d["segmento"], **e} for e in d["eventos"]]
man["tablas"].append({"grupo": "Validación", "titulo": "Conteos manuales de evaluadores", **guardar(
    pd.DataFrame(ev, columns=["evaluador", "segmento", "t", "hora", "grupo", "sub", "modo", "x", "y", "obj", "clase_modelo", "dup", "id"])
      .astype({"x": "Int64", "y": "Int64", "obj": "Int64", "dup": "boolean"}), "conteos_manuales.csv",
    "Cada clic de los evaluadores humanos (se llena a medida que cuentan).", {"t": "Segundo dentro del video de 5 min", "grupo": "Categoría", "sub": "Subcategoría",
    "modo": "botones o clic en el video", "x": "Píxel x del clic (video 1280x720)", "y": "Píxel y del clic", "obj": "Actor del modelo bajo el clic (vacío = el modelo no tenía caja ahí)",
    "clase_modelo": "Clase del modelo para ese actor", "dup": "True = clic repetido sobre un actor ya contado (no suma)"})})

# extras: gráficas sin tabla propia ----------------------------------------------------------
H = c[c.vel_kmh.notna()].assign(desde_kmh=lambda d: (d.vel_kmh // 2 * 2).clip(0, 70).astype(int))
H = H.groupby(["tipo_simple", "desde_kmh"]).size().rename("actores").reset_index()
H["hasta_kmh"] = H.desde_kmh + 2
man["tablas"].append({"grupo": "Velocidad y cinemática", "titulo": "Histograma de velocidades", **guardar(
    H[["tipo_simple", "desde_kmh", "hasta_kmh", "actores"]], "histograma_velocidades.csv", "", {"desde_kmh": "Límite inferior del tramo", "hasta_kmh": "Límite superior", "actores": "Actores en el tramo"})})
VB = cin1[cin1.clase_yolo.isin(VEH)].assign(desde_kw_t=lambda d: (d.vsp_kwt.clip(-20, 39.99) // 2 * 2).astype(int))
VB = VB.groupby(["clase_yolo", "desde_kw_t"]).size().rename("vehiculo_segundos").reset_index()
man["tablas"].append({"grupo": "Velocidad y cinemática", "titulo": "Distribución de VSP", **guardar(
    VB, "vsp_histograma.csv", "", {"desde_kw_t": "Límite inferior del tramo de VSP (kW/t, tramos de 2)", "vehiculo_segundos": "Segundos observados"})})
AN_ = E[E.ficha].assign(anio=lambda d: d[["anio_min", "anio_max"]].mean(axis=1).round())
AN_ = AN_[AN_.anio.notna()].groupby(["clase_yolo", "anio"]).size().rename("vehiculos").reset_index()
AN_["anio"] = AN_.anio.astype(int)
man["tablas"].append({"grupo": "Flota y emisiones", "titulo": "Año de modelo estimado", **guardar(
    AN_, "anio_modelo.csv", "", {"anio": "Año de modelo (punto medio del rango estimado)", "vehiculos": "Cantidad"})})
VM = pd.read_csv(RUN / "cruce_AB" / "verificacion_moto.csv")
man["tablas"].append({"grupo": "Validación", "titulo": "Verificación de motos nuevas (solo B)", **guardar(
    VM, "verificacion_motos_solo_B.csv", "", {"key_B": "Moto vista solo por B (segmento|id)", "veredicto": "nueva_confirmada, duplicado o dudosa",
    "motivo": "Evidencia principal", "key_A": "Moto de A con la que se comparó", "sim_apariencia": "Similitud coseno de apariencia (0-1)",
    "juez_mismo": "Juez visual: ¿misma moto?", "juez_conf": "Confianza del juez", "juez_razon": "Explicación del juez"})})
ob = Path("/opt/vialab/bench/objetos.csv")
if ob.exists():
    man["tablas"].append({"grupo": "Validación", "titulo": "Objetos de la comparación de detectores", **guardar(
        pd.read_csv(ob), "objetos_comparacion_detectores.csv", "", {"obj": "Cuadro#objeto", "n_modelos": "Cuántos modelos lo detectaron",
        "real": "Real (consenso o revisión humana)", "pendiente": "Visto por un solo modelo y sin revisar"})})

# documentación (qué es, de dónde sale, cómo se calcula) ----------------------------------------
from docs_datos import DOCS, PASOS
for t in man["tablas"]:
    d = DOCS.get(t["archivo"], {})
    if "igual_a" in d:
        d = {**DOCS[d["igual_a"]], "titulo": d["titulo"], "grupo": d["grupo"]}
    t.update({k: d[k] for k in ("titulo", "grupo", "que_es", "origen", "calculo", "advertencias") if k in d})
    t["descripcion"] = t.get("que_es", t.get("descripcion", ""))
    t["dic"] = [{"columna": a[1], "descripcion": a[2]} for a in DIC if a[0] == t["archivo"]]
man["pasos"] = [{"id": i, "titulo": n, "texto": x} for i, n, x in PASOS]

# diccionario, videos, zip ------------------------------------------------------------------
pd.DataFrame(DIC, columns=["archivo", "columna", "descripcion"]).to_csv(OUT / "diccionario_columnas.csv", index=False)
VIDS = [("hub/timelapse_x10.mp4", "Time-lapse ×10 del día (conteo acumulado)", "14 min que resumen 2 h 20 min, con cajas, líneas y panel de conteo."),
        ("lineas/timelapse_ab_x10.mp4", "Time-lapse ×10 de la doble validación A/B", "Las 6 líneas y el estado de cada actor en ambos juegos."),
        ("hub/dia_completo.mp4", "Día completo en tiempo real (conteo)", "2 h 20 min anotados."),
        ("lineas/dia_completo_ab.mp4", "Día completo en tiempo real (doble validación A/B)", "2 h 20 min con los dos juegos de líneas."),
        ("modelos/yolo11x.mp4", "Clip comparativo: YOLO11x", "3 min, 08:10–08:13."), ("modelos/yolo26x.mp4", "Clip comparativo: YOLO26x", "3 min, 08:10–08:13."),
        ("modelos/locateanything.mp4", "Clip comparativo: NVIDIA LocateAnything-3B", "3 min, 08:10–08:13.")]
man["videos"] = [{"ruta": "/" + r, "titulo": t, "descripcion": d, "bytes": (RES / r).stat().st_size} for r, t, d in VIDS if (RES / r).exists()]
with zipfile.ZipFile(OUT / "todos_los_datos.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(OUT.glob("*.csv")):
        z.write(f, f.name)
man["zip"] = {"archivo": "todos_los_datos.zip", "bytes": (OUT / "todos_los_datos.zip").stat().st_size}
man["generado"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")
json.dump(man, open(OUT / "manifest.json", "w"), ensure_ascii=False, indent=1)
print(len(man["tablas"]), "tablas,", len(man["videos"]), "videos, zip", round(man["zip"]["bytes"] / 1e6, 1), "MB")
for t in man["tablas"]:
    print(f"  {t['archivo']:38s} {t['filas']:7d} filas  {len(t['columnas']):3d} cols")
