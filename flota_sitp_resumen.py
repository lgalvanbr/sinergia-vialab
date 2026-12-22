"""Resume la flota vinculada del SITP (TransMilenio, datos abiertos, CC-BY-4.0) para priors de buses.

Entrada: datos_externos/flota_sitp_tm/buses-en-operacion-{junio,noviembre}-2023.csv (sep-2023 queda entre ambas).
Salida: ref/flota_sitp_2023.json. Se descarta la columna de matrícula (no se usan placas).
"""
import json
import sys
from pathlib import Path

import pandas as pd

D = Path(__file__).with_name("datos_externos") / "flota_sitp_tm"


def cargar(f):
    df = pd.read_csv(f, sep=";", encoding="latin-1", dtype=str).drop(columns=["Matricula"], errors="ignore")
    df.columns = [c.strip() for c in df.columns]
    df["norma"] = df["Nivel Emsion"].str.strip().str.upper().str.replace(" - ", " ", regex=False)
    df["modelo"] = pd.to_numeric(df["Modelo"], errors="coerce")
    for c in ("TipoVehiculo", "TipoServicio", "Marca"):
        df[c] = df[c].str.strip().str.upper()
    return df


def resumen(df):
    pct = lambda s: (s.value_counts(normalize=True).round(4)).to_dict()  # noqa: E731
    out = {"n": len(df), "por_servicio": df.TipoServicio.value_counts().to_dict()}
    for srv, g in df.groupby("TipoServicio"):
        out[srv] = {"n": len(g), "tipo_vehiculo": pct(g.TipoVehiculo), "norma": pct(g.norma), "marca": pct(g.Marca),
                    "anio_modelo_mediana": float(g.modelo.median()), "anio_modelo_p10_p90": g.modelo.quantile([.1, .9]).tolist()}
    return out


if __name__ == "__main__":
    res = {"fuente": "https://datosabiertos.bogota.gov.co/dataset/flota-vinculada-del-sitp (TransMilenio S.A., CC-BY-4.0)",
           "nota": "Corte de junio y noviembre de 2023; el video es del 8-sep-2023. Sin placas."}
    for f in sorted(D.glob("buses-en-operacion-*-2023.csv")):
        res[f.stem.split("-")[-2]] = resumen(cargar(f))
    Path(__file__).with_name("ref").joinpath("flota_sitp_2023.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    j = res["junio"]
    print(json.dumps({k: j[k] for k in j if k != "por_servicio"} | {"por_servicio": j["por_servicio"]}, ensure_ascii=False, indent=1)[:5000], file=sys.stdout)
