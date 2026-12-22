"""Paso 3: taxonomía de buses de Bogotá (2023) y etiquetas débiles por track (ficha VLM + color + forma).

Regla principal: la LIBREA (color dominante de la carrocería) define el servicio del SITP/TransMilenio; la FORMA
(longitud aparente) separa van/microbús, buseta/busetón, padrón y articulado; la FICHA del modelo de visión aporta
tipo (van, camión, intermunicipal) y una pista de combustible que NO se acepta sola (ver advertencias).

Lee  runs/20230908_v2/buses/rasgos.parquet
Escribe runs/20230908_v2/buses/etiquetas_debiles.parquet y runs/20230908_v2/buses/taxonomia.json
Si existe resultados/buses/revision/buses.json (o validaciones.json), las etiquetas humanas sustituyen a las débiles
(columna etiqueta_oro) — esto lo usa buses_entrenar.py --oro.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

RES = Path("/datos/20230908/resultados/buses")

# ------------------------------------------------------------------ taxonomía
# "hipotesis": True = depende de conocimiento externo (librea↔servicio, flota) y debe contrastarse con el catálogo
# de flota de TransMilenio (otro agente) y con etiquetas humanas. "emisiones" es la pista para el inventario.
TAXONOMIA = [
    dict(clase="tm_troncal_articulado", nombre="TransMilenio troncal articulado/biarticulado", color="rojo",
         forma="articulado (≥ 16 m, fuelle)", hipotesis=False, entrenable=False,
         emisiones="diésel Euro V/VI o GNV; categoría COPERT 'urban bus articulated'",
         nota="No se observó ninguno confirmado: esta vía no es corredor troncal. Los 'largos' aparentes son cajas "
              "fusionadas de dos buses. Se conserva la clase para otras cámaras."),
    dict(clase="sitp_zonal_rojo", nombre="SITP zonal / dual, librea roja-blanca (frente verde)", color="rojo",
         forma="padrón (~12 m)", hipotesis=True, entrenable=True,
         emisiones="flota renovada 2019+: diésel Euro V/VI, GNV o eléctrica (BYD) — requiere catálogo/número interno",
         nota="Librea roja con techo blanco/gris y frente verde, rótulo TransMilenio. Hipótesis: flota zonal renovada "
              "(y posibles duales). La ficha VLM la llamó 'bus_articulado_transmilenio' en ~60 % de los casos: error de "
              "la IA (no tienen fuelle)."),
    dict(clase="sitp_zonal_azul", nombre="SITP zonal urbano, librea azul", color="azul",
         forma="busetón (~9–10 m) o padrón (~12 m)", hipotesis=True, entrenable=True,
         emisiones="diésel Euro IV/V (flota 2012–2016) y eléctricos BYD azules 2022+ — separar con frente/catálogo",
         nota="Rótulos 'Urbano', 'SITP' o 'TransMilenio'. Mezcla carrocerías viejas (frente plano) y nuevas (frente "
              "redondeado oscuro, posible BYD eléctrico)."),
    dict(clase="sitp_zonal_amarillo", nombre="SITP zonal, librea amarilla (rótulo TransMilenio)", color="amarillo",
         forma="busetón / padrón", hipotesis=True, entrenable=True,
         emisiones="hipótesis: flota zonal de un operador/concesión específica; diésel o eléctrico según catálogo",
         nota="Muchos buses amarillos con rótulo TransMilenio y número de ruta. NO confundir con escolar (amarillo sin "
              "rótulo TransMilenio, aviso 'escolar'), que solo puede asignar un humano."),
    dict(clase="alimentador_verde", nombre="TransMilenio alimentador, librea verde", color="verde",
         forma="busetón / padrón", hipotesis=True, entrenable=True,
         emisiones="diésel Euro IV/V; algunas flotas eléctricas/GNV recientes",
         nota="Verde con rótulo TransMilenio (servicio alimentador gratuito)."),
    dict(clase="sitp_complementario_naranja", nombre="SITP complementario, librea naranja", color="naranja",
         forma="busetón / padrón", hipotesis=False, entrenable=False,
         emisiones="diésel", nota="Rótulo 'SITP Complementario' visible; muy pocos casos (no entrenable aún)."),
    dict(clase="sitp_especial_vinotinto", nombre="SITP especial, librea vinotinto", color="vinotinto",
         forma="busetón", hipotesis=True, entrenable=False, emisiones="diésel",
         nota="Solo por etiqueta humana (el color se confunde con rojo en sombra)."),
    dict(clase="especial_intermunicipal", nombre="Especial / intermunicipal / institucional (no SITP)", color="blanco u otros",
         forma="bus de turismo, buseta empresarial, policía", hipotesis=False, entrenable=True,
         emisiones="diésel; año/norma muy variable (antigüedad mayor que SITP)",
         nota="Blancos de turismo/empresas, buses de policía, intermunicipales."),
    dict(clase="escolar", nombre="Escolar (amarillo, aviso 'escolar')", color="amarillo",
         forma="buseta / bus", hipotesis=False, entrenable=False, emisiones="diésel",
         nota="Solo por etiqueta humana."),
    dict(clase="buseta_colectivo_otro", nombre="Buseta / colectivo / SITP provisional u otra librea", color="varios",
         forma="buseta", hipotesis=True, entrenable=False, emisiones="diésel pre-Euro/Euro II–IV (flota vieja)",
         nota="Libreas no SITP (provisional, colectivos). Pocos o ninguno identificados automáticamente."),
    dict(clase="van_microbus", nombre="Van / microbús (Sprinter, Hiace…)", color="normalmente blanco",
         forma="< 7 m", hipotesis=False, entrenable=True, emisiones="diésel/gasolina liviano; categoría LCV o minibús",
         nota="YOLO las detectó como 'bus'; para emisiones van como vehículo comercial liviano."),
    dict(clase="no_bus", nombre="No es bus (camión, aviso de paradero, caja fusionada)", color="—", forma="—",
         hipotesis=False, entrenable=False, emisiones="excluir o reasignar",
         nota="Errores de detección/tracking."),
]
CLASES = [t["clase"] for t in TAXONOMIA]
FORMAS = ["van_microbus", "buseta", "padron", "largo_revisar"]


def forma(long_m):
    if pd.isna(long_m):
        return ""
    if long_m < 7.0:
        return "van_microbus"
    if long_m < 10.5:
        return "buseta"
    if long_m < 15.5:
        return "padron"
    return "largo_revisar"  # articulado o (casi siempre aquí) caja fusionada


def etiqueta(r):
    """Devuelve (clase, confianza 0-1, regla)."""
    tipo = r.f_tipo if isinstance(r.f_tipo, str) else ""
    c1 = r.color_1 if isinstance(r.color_1, str) else ""
    if not c1:
        return "no_bus", 0.3, "sin recortes útiles"
    p = {c: getattr(r, f"p_{c}") for c in ["rojo", "naranja", "amarillo", "lima", "verde", "azul", "morado", "blanco"]}
    if not tipo and not r.contable and r.long_est_m < 7.5 and c1 != "blanco":
        return "no_bus", 0.6, "no contado, sin ficha y < 7.5 m (aviso de paradero / objeto fijo)"
    if tipo.startswith("camion") or tipo == "taxi":
        return "no_bus", 0.75, f"ficha={tipo}"
    if tipo == "van_furgon" or (r.long_est_m < 7.0 and c1 in ("blanco", "gris")):
        return "van_microbus", 0.85 if tipo == "van_furgon" and r.long_est_m < 7.5 else 0.6, "ficha van / longitud < 7 m"
    if tipo == "bus_intermunicipal_o_especial":
        return "especial_intermunicipal", 0.7, "ficha intermunicipal/especial"
    if c1 == "morado":
        c1 = "rojo" if p["rojo"] >= 0.08 else "morado"
    if c1 == "blanco":  # techo blanco visto desde arriba puede dominar en buses rojos/azules
        if p["rojo"] >= 0.12:
            c1 = "rojo"
        elif p["azul"] >= 0.30:  # el parabrisas refleja azul: umbral alto
            c1 = "azul"
        elif (p["verde"] + p["lima"]) >= 0.04 and tipo in ("bus_urbano_sitp", "bus_articulado_transmilenio"):
            return "sitp_zonal_rojo", 0.4, "frente blanco con verde (vista frontal de librea roja)"
    if c1 == "verde" and p["rojo"] >= 0.08:  # frente verde de la librea roja en vista frontal
        c1 = "rojo"
    mapa = {"rojo": "sitp_zonal_rojo", "azul": "sitp_zonal_azul", "amarillo": "sitp_zonal_amarillo",
            "verde": "alimentador_verde", "naranja": "sitp_complementario_naranja", "blanco": "especial_intermunicipal"}
    if c1 not in mapa:
        return "buseta_colectivo_otro", 0.3, f"color {c1}"
    cl = mapa[c1]
    dom = p.get(c1, 0)
    croma = sorted((v for k, v in p.items() if k not in ("blanco", "lima")), reverse=True)
    margen = (croma[0] - croma[1]) if len(croma) > 1 else croma[0]
    conf = 0.45 + 0.5 * min(1.0, margen / 0.5) if c1 != "blanco" else 0.4 + 0.4 * min(1.0, p["blanco"])
    if tipo in ("bus_urbano_sitp", "bus_articulado_transmilenio", "microbus_buseta") and cl.startswith(("sitp", "alim")):
        conf += 0.05
    if tipo == "microbus_buseta" and cl == "especial_intermunicipal":
        conf -= 0.1
    if r.long_est_m >= 15.5:
        conf -= 0.2  # caja probablemente fusionada con otro vehículo
    return cl, round(max(0.05, min(conf, 0.99)), 3), f"librea {c1} ({dom:.0%})"


def leer_humanas():
    data = {}
    for nombre in ("validaciones.json", "buses.json"):  # buses.json manda si existen ambos
        f = RES / "revision" / nombre
        if f.exists():
            for k, v in json.load(open(f)).items():
                data[k] = v
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, default=Path("runs/20230908_v2"))
    a = ap.parse_args()
    base = a.run / "buses"
    df = pd.read_parquet(base / "rasgos.parquet")
    df["key"] = df.video + "_" + df.track_id.astype(str)
    out = df.apply(etiqueta, axis=1, result_type="expand")
    df["clase_debil"], df["conf_debil"], df["regla"] = out[0], out[1], out[2]
    df["forma"] = df.long_est_m.map(forma)
    df["electrico_candidato"] = (df.f_combustible == "electrico") & df.clase_debil.str.startswith(("sitp", "alim"))
    hum = leer_humanas()
    def oro(r):
        h = hum.get(r.key)
        if not h:
            return None
        if h["estado"] == "correcto":
            return r.clase_debil
        return h.get("clase_real") or None
    df["etiqueta_oro"] = df.apply(oro, axis=1)
    df.to_parquet(base / "etiquetas_debiles.parquet")
    json.dump({"taxonomia": TAXONOMIA, "formas": FORMAS,
               "catalogo_flota": {"_estado": "PENDIENTE: incorporar catálogo de flota TransMilenio/SITP (otro agente). "
                                  "Formato sugerido: lista de {clase, operador, carroceria, chasis, propulsion, norma, "
                                  "anio, n_vehiculos, pistas_visuales}.", "entradas": []}},
              open(base / "taxonomia.json", "w"), ensure_ascii=False, indent=1)
    print(df.clase_debil.value_counts().to_string())
    print(pd.crosstab(df.clase_debil, df.forma))
    print("eléctrico candidato:", df.electrico_candidato.sum(), " etiquetas humanas:", df.etiqueta_oro.notna().sum())


if __name__ == "__main__":
    main()
