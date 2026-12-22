"""Estado de cada actor en los dos juegos de líneas (A cercano, B lejano) y datos de la página Líneas A/B.

Estado por actor:
  ambos                 contado por A y por B (mismo seguimiento o emparejado por tiempo)
  solo_A                solo A lo contó (B lo perdió)
  solo_B_nueva          solo B lo contó y es nuevo (verificado: no es doble conteo)
  solo_B_duplicado      solo B lo contó pero es el mismo vehículo que ya contó A -> no suma
  solo_B_dudosa         pendiente de revisión humana -> no suma hasta revisarse
  solo_B_sin_verificar  solo B, clase sin verificación vehículo a vehículo (por ahora solo motos) -> suma, marcado
La revisión humana de pares (hub/revision/pares.json: mismo|distinto) manda sobre la verificación automática.
Combinado = todo A + solo_B_nueva + solo_B_sin_verificar.

Salidas: <run>/cruce_AB/estado_ab.parquet y <out>/data_ab.json
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

CATS = ["carro", "moto", "bus", "camion", "bicicleta", "patineta", "otro"]
EST = ["ambos", "solo_A", "solo_B_nueva", "solo_B_duplicado", "solo_B_dudosa", "solo_B_sin_verificar"]
SUMA = {"ambos", "solo_A", "solo_B_nueva", "solo_B_sin_verificar"}


def cat(c):
    c = str(c)
    if c.startswith("moto"):
        return "moto"
    if c.startswith("bus") or c == "buseta":
        return "bus"
    if c.startswith("camion"):
        return "camion"
    if c in ("ciclista", "bicicleta", "bicicleta_electrica"):
        return "bicicleta"
    if c.startswith("patineta"):
        return "patineta"
    if c in ("carro", "carro_particular", "taxi", "camioneta_suv"):
        return "carro"
    return "otro"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--pares-humanos", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    cx = a.run / "cruce_AB"

    def actores(path):
        df = pd.read_parquet(path)
        df["key"] = df.video + "|" + df.track_id.astype(str)
        df["rep_key"] = df.rep.fillna(df.key)
        return df

    A, B = actores(a.run / "analysis" / "actores.parquet"), actores(a.run / "analysis_B" / "actores.parquet")
    pares = pd.read_csv(cx / "pares.csv")
    ver = pd.read_csv(cx / "verificacion_moto.csv") if (cx / "verificacion_moto.csv").exists() else pd.DataFrame()
    hum = json.loads(a.pares_humanos.read_text()) if a.pares_humanos.exists() else {}
    hum_b = {k.split("~")[1]: v["estado"] for k, v in hum.items() if "~" in k}

    est_a = {k: "ambos" for k in pares.key_A}
    est_b = {k: "ambos" for k in pares.key_B}
    for k in A[A.contable].key:
        est_a.setdefault(k, "solo_A")
    vmap = {r.key_B: r.veredicto for r in ver.itertuples()} if len(ver) else {}
    for r in B[B.contable].itertuples():
        if r.key in est_b:
            continue
        h = hum_b.get(r.key)
        if h == "mismo":
            est_b[r.key] = "solo_B_duplicado"
        elif h == "distinto":
            est_b[r.key] = "solo_B_nueva"
        elif r.key in vmap:
            est_b[r.key] = {"nueva_confirmada": "solo_B_nueva", "duplicado": "solo_B_duplicado"}.get(vmap[r.key], "solo_B_dudosa")
        else:
            est_b[r.key] = "solo_B_sin_verificar"

    rows = []
    for juego, df, est in (("A", A, est_a), ("B", B, est_b)):
        c = df[df.contable]
        for r in c.itertuples():
            rows.append({"juego": juego, "key": r.key, "rep_key": r.rep_key, "estado": est[r.key], "t": r.t_cruce,
                         "calzada": r.calzada, "sentido": r.sentido, "clase": r.clase_final, "cat": cat(r.clase_final),
                         "vel_kmh": r.vel_kmh, "validacion_lineas": r.validacion})
    E = pd.DataFrame(rows)
    E.to_parquet(cx / "estado_ab.parquet", index=False)

    # resumen
    a_ = E[E.juego == "A"]
    b_ = E[E.juego == "B"]
    comb = pd.concat([a_, b_[b_.estado.isin(["solo_B_nueva", "solo_B_sin_verificar"])]])
    res = pd.DataFrame({"juego_A": a_.cat.value_counts(), "juego_B": b_.cat.value_counts(), "combinado": comb.cat.value_counts(),
                        "en_ambos": a_[a_.estado == "ambos"].cat.value_counts(),
                        "solo_A": a_[a_.estado == "solo_A"].cat.value_counts(),
                        "solo_B_nueva": b_[b_.estado == "solo_B_nueva"].cat.value_counts(),
                        "solo_B_duplicado": b_[b_.estado == "solo_B_duplicado"].cat.value_counts(),
                        "solo_B_dudosa": b_[b_.estado == "solo_B_dudosa"].cat.value_counts(),
                        "solo_B_sin_verificar": b_[b_.estado == "solo_B_sin_verificar"].cat.value_counts()}).fillna(0).astype(int)
    res.loc["total"] = res.sum()
    res.to_csv(cx / "resumen_estado_ab.csv")
    print(res.to_string())

    t0 = E.t.min().floor("min")
    ev = [[round((r.t - t0).total_seconds(), 2), 0 if r.juego == "A" else 1, ["cercana", "central", "lejana"].index(r.calzada),
           CATS.index(r.cat), EST.index(r.estado), -1 if pd.isna(r.vel_kmh) else round(float(r.vel_kmh), 1)]
          for r in E.itertuples()]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "data_ab.json").write_text(json.dumps({
        "t0": t0.isoformat(), "dur_s": 8400, "cats": CATS, "estados": EST, "suma": sorted(SUMA, key=EST.index),
        "zones": ["cercana", "central", "lejana"], "events": ev, "n_pares_humanos": len(hum),
        "videos": [{"file": "dia_completo_ab.mp4", "step": 1}, {"file": "timelapse_ab_x10.mp4", "step": 10}]},
        ensure_ascii=False, separators=(",", ":")))
    print("->", a.out / "data_ab.json", len(ev), "eventos")


if __name__ == "__main__":
    main()
