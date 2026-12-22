"""Tabla curada de factores de emisión Tier 2 (EMEP/EEA 2023 upd. 2024) para las categorías del análisis."""
import json

B = json.load(open("ref/eea2023_tier2_bloques.json"))
MAP = {  # categoría propia: (tabla gases, tabla PM, bloque gases, bloque PM, rótulo EEA)
    "auto_gasolina_pequeno": ("3-17", "3-18", 1, 1, "Petrol Small"),
    "auto_gasolina_mediano": ("3-17", "3-18", 2, 2, "Petrol Medium"),
    "suv_gasolina": ("3-17", "3-18", 3, 3, "Petrol Large-SUV-Executive"),
    "auto_diesel": ("3-17", "3-18", 6, 6, "Diesel Medium"),
    "suv_diesel": ("3-17", "3-18", 7, 7, "Diesel Large-SUV-Executive"),
    "auto_hibrido": ("3-17", "3-18", 10, 14, "Hybrid Petrol Medium"),
    "auto_gnv": ("3-17", "3-18", 16, 22, "CNG Bifuel (PM: Medium)"),
    "liviano_carga_gasolina": ("3-19", "3-20", 1, 1, "Petrol N1-II"),
    "liviano_carga_diesel": ("3-19", "3-20", 4, 4, "Diesel N1-II & N1-III"),
    "camion_rigido_7_12t": ("3-21", "3-22", 2, 2, "Diesel Rigid 7.5 - 12 t"),
    "camion_rigido_12_14t": ("3-21", "3-22", 3, 3, "Diesel Rigid 12 - 14 t"),
    "camion_rigido_20_26t": ("3-21", "3-22", 5, 5, "Diesel Rigid 20 - 26 t"),
    "bus_gnv": ("3-23", "3-24", 0, 0, "Urban CNG Buses"),
    "bus_midi_diesel": ("3-23", "3-24", 1, 1, "Urban Diesel Buses Midi <=15 t"),
    "bus_estandar_diesel": ("3-23", "3-24", 2, 2, "Urban Diesel Buses Standard 15 - 18 t"),
    "bus_articulado_diesel": ("3-23", "3-24", 3, 3, "Urban Diesel Buses Articulated >18 t"),
    "bus_hibrido_diesel": ("3-23", "3-24", 4, 4, "Urban Diesel Hybrid Buses"),
    "moto_4t_menor_250": ("3-25", "3-26", 3, 3, "Motorcycles 4-stroke <250 cm3"),
    "moto_4t_250_750": ("3-25", "3-26", 4, 4, "Motorcycles 4-stroke 250 - 750 cm3"),
}
POL = ("CO", "NMVOC", "NOx", "CO2")
out = {"fuente": "EMEP/EEA air pollutant emission inventory guidebook 2023 (Update 2024), capítulo 1.A.3.b.i-iv, "
                 "Tier 2, Tablas 3-17 a 3-26 (COPERT 5.8). g/km; NOx como NO2 eq.; NMVOC como THC-CH4; PM2.5 de escape.",
       "url": "https://copert.emisia.com/wp-content/uploads/2024/07/1.A.3.b.i-iv-Road-transport-2024.pdf",
       "nota": "Tier 2 = promedio por tecnología (sin dependencia de velocidad). Eléctricos: 0 en escape.",
       "categorias": {}}
for k, (tg, tp, ig, ip, lab) in MAP.items():
    cols = B[tg + "_cols"]
    g = {r["tec"]: r["v"] for r in B[tg][ig]["filas"]}
    p = {r["tec"]: r["v"] for r in B[tp][ip]["filas"]}
    tec = {}
    for t, vals in g.items():
        d = {c: v for c, v in zip(cols, vals) if c in POL}
        if p.get(t):
            d["PM2.5"] = p[t][0]
        tec[t] = d
    out["categorias"][k] = {"eea": lab, "tablas": [tg, tp], "tecnologias": tec}
json.dump(out, open("ref/factores_emision_eea2023.json", "w"), indent=1, ensure_ascii=False)
print(len(out["categorias"]), "categorías")
