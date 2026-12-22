"""Tabla de sensibilidad de las emisiones del día a los supuestos de norma (lee emisiones_vehiculos*.parquet)."""
import sys
from pathlib import Path

import pandas as pd

AN = Path(sys.argv[1]) / "analysis"
ESC = [("", "Colombia probable (central) + flota SITP oficial"),
       ("_pesimista", "Colombia mínimo legal (pesimista) + flota SITP oficial"),
       ("_ue", "UE (supuesto anterior) + flota SITP oficial"),
       ("_busesficha", "Colombia probable, buses por año de la ficha VLM (sin flota oficial)")]
filas = []
for suf, nombre in ESC:
    f = AN / f"emisiones_vehiculos{suf}.parquet"
    if not f.exists():
        continue
    e = pd.read_parquet(f)
    tot = e[["NOx", "PM2.5", "CO", "CO2"]].sum()
    pes = e[e.clase_yolo.isin(["bus", "camion"])]
    bus = e[e.clase_yolo == "bus"]
    filas.append({"escenario": nombre, "NOx_g_km": round(tot.NOx), "PM25_g_km": round(tot["PM2.5"], 1),
                  "CO_g_km": round(tot.CO), "CO2_kg_km": round(tot.CO2 / 1000),
                  "pesados_%NOx": round(pes.NOx.sum() / tot.NOx * 100, 1),
                  "pesados_%PM": round(pes["PM2.5"].sum() / tot["PM2.5"] * 100, 1),
                  "buses_%NOx": round(bus.NOx.sum() / tot.NOx * 100, 1),
                  "motos_%PM": round(e[e.clase_yolo == "moto"]["PM2.5"].sum() / tot["PM2.5"] * 100, 1)})
t = pd.DataFrame(filas)
t.to_csv(AN / "emisiones_sensibilidad_normas.csv", index=False)
print(t.to_string(index=False))
