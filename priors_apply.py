"""Evalúa la ficha v2 (prompt con catálogo de Bogotá) contra la v1 y contra las etiquetas humanas.

Salida: resultados/evaluacion/priors_v2.md (+ priors_v2.json). No modifica el pipeline.
- Casos borde con etiqueta humana (hub/revision): ¿es moto eléctrica? precisión/exhaustividad con IC 95 % (bootstrap
  por actor) y exactitud de la clase gruesa (moto, bicicleta, patineta, bicitaxi, persona).
- Posterior bayesiano de "moto eléctrica" con la prevalencia del parque (prior 0,5 %, rango 0,2–1 %).
- Buses: concordancia del tipo v2 con el clasificador de libreas/formas (buses/predicciones.csv), troncales
  "eléctricos" (prohibidos en 2023 por el catálogo) y cambio en la mezcla de normas.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

RES = Path("/datos/20230908/resultados")
REV = RES / "hub" / "revision"
GRUESA = {"moto_electrica": "moto", "moto_combustion": "moto", "moto_scooter": "moto", "moto_urbana_100_200cc": "moto",
          "moto_alto_cilindraje": "moto", "bicicleta": "bicicleta", "bicicleta_electrica": "bicicleta",
          "ciclista": "bicicleta", "patineta_electrica": "patineta", "bicitaxi_o_carga": "bicitaxi",
          "bicitaxi_o_triciclo": "bicitaxi", "peaton": "persona"}


def leer(d: Path) -> pd.DataFrame:
    rs = [r for f in sorted(d.glob("*.jsonl")) for r in map(json.loads, f.open()) if "error" not in r]
    return pd.DataFrame(rs).drop_duplicates(["video", "track_id"], keep="last").set_index(["video", "track_id"])


def boot(y, p, n=1000, seed=0):
    """precisión y exhaustividad de la clase positiva con IC 95 % (bootstrap por actor)."""
    y, p = np.asarray(y), np.asarray(p)
    rng = np.random.default_rng(seed)

    def pr(i):
        tp = (y[i] & p[i]).sum()
        return tp / max(p[i].sum(), 1), tp / max(y[i].sum(), 1)
    base = pr(np.arange(len(y)))
    bs = np.array([pr(rng.integers(0, len(y), len(y))) for _ in range(n)])
    lo, hi = np.percentile(bs, [2.5, 97.5], axis=0)
    return {"precision": base[0], "precision_ic": [lo[0], hi[0]], "exhaustividad": base[1],
            "exhaustividad_ic": [lo[1], hi[1]], "n": int(len(y)), "positivos": int(y.sum()), "predichos": int(p.sum())}


def posterior(sens, espec, prior):
    return sens * prior / (sens * prior + (1 - espec) * (1 - prior))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    a = ap.parse_args()
    v1, v2 = leer(a.run / "ficha"), leer(a.run / "ficha_v2")
    out = {}

    # --- casos borde con etiqueta humana ---
    items = {i["key"]: i for i in json.loads((REV / "items.json").read_text())}
    val = json.loads((REV / "validaciones.json").read_text())
    filas = []
    for k, d in val.items():
        if d["estado"] == "no_se" or k not in items:
            continue
        video, tid = k.split("|")
        real = items[k]["clase_ia"] if d["estado"] == "correcto" else d["clase_real"]
        key = (video, int(tid))
        filas.append({"key": k, "real": real, "ia_v1": items[k]["clase_ia"],
                      "ficha_v1": v1.tipo.get(key) if key in v1.index else None,
                      "ficha_v2": v2.tipo.get(key) if key in v2.index else None})
    h = pd.DataFrame(filas)
    h2 = h[h.ficha_v2.notna()]
    y = (h2.real == "moto_electrica").to_numpy()
    out["casos_borde"] = {
        "n_etiquetados": len(h), "n_con_v2": len(h2),
        "moto_electrica_clasificador_v1": boot(y, (h2.ia_v1 == "moto_electrica").to_numpy()),
        "moto_electrica_ficha_v2": boot(y, (h2.ficha_v2 == "moto_electrica").to_numpy()),
        "clase_gruesa_acierto_v1": float((h2.ia_v1.map(GRUESA) == h2.real.map(GRUESA)).mean()),
        "clase_gruesa_acierto_v2": float((h2.ficha_v2.map(GRUESA) == h2.real.map(GRUESA)).mean()),
    }
    hf = h2[h2.ficha_v1.notna()]
    if len(hf):
        yf = (hf.real == "moto_electrica").to_numpy()
        out["casos_borde"]["moto_electrica_ficha_v1_mismos"] = boot(yf, (hf.ficha_v1 == "moto_electrica").to_numpy())
        out["casos_borde"]["moto_electrica_ficha_v2_mismos"] = boot(yf, (hf.ficha_v2 == "moto_electrica").to_numpy())
    # posterior con la prevalencia del parque: el conjunto revisado está enriquecido (todos eran sospechosos)
    motos = h2[h2.real.map(GRUESA) == "moto"]
    ym, pm = (motos.real == "moto_electrica"), (motos.ficha_v2 == "moto_electrica")
    # suavizado de Laplace: con pocos falsos positivos una especificidad de 100 % daría un posterior engañoso
    sens = ((ym & pm).sum() + 1) / (ym.sum() + 2)
    espec = ((~ym & ~pm).sum() + 1) / ((~ym).sum() + 2)
    out["bayes_moto_electrica"] = {"sensibilidad_v2": float(sens), "especificidad_v2": float(espec),
                                   **{f"P(electrica|v2 dice electrica), prior {p:.1%}": float(posterior(sens, espec, p))
                                      for p in (0.002, 0.005, 0.01)}}

    # --- buses ---
    pb = pd.read_csv(a.run / "buses" / "predicciones.csv").set_index(["video", "track_id"])
    b = pb.join(v1[["tipo", "combustible", "norma"]].add_suffix("_v1"), how="left") \
          .join(v2[["tipo", "combustible", "norma", "servicio_tm"]].add_suffix("_v2"), how="inner")
    troncal_clf = b.clase.eq("tm_troncal_articulado")
    art = {k: b[f"tipo_{k}"].eq("bus_articulado_transmilenio") for k in ("v1", "v2")}
    out["buses"] = {
        "n": len(b),
        "articulado_v1": int(art["v1"].sum()), "articulado_v2": int(art["v2"].sum()),
        "articulado_clasificador": int(troncal_clf.sum()),
        "concordancia_articulado_v1": float((art["v1"] == troncal_clf).mean()),
        "concordancia_articulado_v2": float((art["v2"] == troncal_clf).mean()),
        "troncal_electrico_v1": int((art["v1"] & b.combustible_v1.eq("electrico")).sum()),
        "troncal_electrico_v2": int((art["v2"] & b.combustible_v2.eq("electrico")).sum()),
        "servicio_tm_v2": b.servicio_tm_v2.value_counts().to_dict(),
        "norma_v1": b.norma_v1.value_counts().to_dict(), "norma_v2": b.norma_v2.value_counts().to_dict(),
        "combustible_v1": b.combustible_v1.value_counts().to_dict(),
        "combustible_v2": b.combustible_v2.value_counts().to_dict(),
    }
    tok = v2["_prompt_tokens"].dropna()
    out["tokens_prompt_v2"] = {"mediana": float(tok.median()), "max": float(tok.max())}

    dest = RES / "evaluacion"
    (dest / "priors_v2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
    cb, bb, by = out["casos_borde"], out["buses"], out["bayes_moto_electrica"]

    def fila(nombre, m):
        return (f"| {nombre} | {m['precision']:.0%} ({m['precision_ic'][0]:.0%}–{m['precision_ic'][1]:.0%}) | "
                f"{m['exhaustividad']:.0%} ({m['exhaustividad_ic'][0]:.0%}–{m['exhaustividad_ic'][1]:.0%}) | "
                f"{m['predichos']} / {m['positivos']} |")
    md = ["# Prueba nocturna: ficha v2 (prompt con catálogo de Bogotá) frente a v1", "",
          f"Lote: {cb['n_con_v2']} casos borde con etiqueta humana y {bb['n']} buses contables. "
          f"Modelo qwen3.8:27b en la Atom, temperatura 0. Prompt v2: mediana {out['tokens_prompt_v2']['mediana']:.0f} tokens.", "",
          "## ¿Moto eléctrica? (casos borde revisados por una persona)", "",
          "| Fuente | Precisión (IC 95 %) | Exhaustividad (IC 95 %) | Predichas / reales |", "|---|---|---|---|",
          fila("Clasificador VLM v1 (el que se revisó)", cb["moto_electrica_clasificador_v1"]),
          fila("Ficha v2", cb["moto_electrica_ficha_v2"])]
    if "moto_electrica_ficha_v1_mismos" in cb:
        md += [fila("Ficha v1 (mismos actores con ficha v1)", cb["moto_electrica_ficha_v1_mismos"]),
               fila("Ficha v2 (mismos actores con ficha v1)", cb["moto_electrica_ficha_v2_mismos"])]
    md += ["", f"Clase gruesa correcta (moto / bicicleta / patineta / bicitaxi / persona): v1 {cb['clase_gruesa_acierto_v1']:.0%}, "
           f"v2 {cb['clase_gruesa_acierto_v2']:.0%}.", "",
           "**Bayes.** El conjunto revisado está enriquecido: todos eran sospechosos de ser eléctricos. "
           f"Con la sensibilidad ({by['sensibilidad_v2']:.0%}) y la especificidad ({by['especificidad_v2']:.0%}) de v2, "
           "la probabilidad de que una moto que v2 llama eléctrica lo sea de verdad, según la prevalencia en el tráfico, es:"]
    md += [f"- {k.split('prior ')[1]}: {v:.0%}" for k, v in by.items() if k.startswith("P(")]
    md += ["", "La regla del proyecto se mantiene: solo cuentan como eléctricas las confirmadas por una persona.", "",
           "## Buses", "",
           "| | v1 | v2 | Clasificador de libreas/formas |", "|---|---|---|---|",
           f"| Articulados TransMilenio | {bb['articulado_v1']} | {bb['articulado_v2']} | {bb['articulado_clasificador']} |",
           f"| Concordancia con el clasificador (articulado sí/no) | {bb['concordancia_articulado_v1']:.0%} | "
           f"{bb['concordancia_articulado_v2']:.0%} | — |",
           f"| Troncales \"eléctricos\" (imposibles en 2023) | {bb['troncal_electrico_v1']} | {bb['troncal_electrico_v2']} | — |", "",
           f"Servicio TM según v2: {bb['servicio_tm_v2']}", "",
           f"Normas v1: {bb['norma_v1']}", "", f"Normas v2: {bb['norma_v2']}", "",
           f"Combustible v1: {bb['combustible_v1']}", "", f"Combustible v2: {bb['combustible_v2']}", ""]
    (dest / "priors_v2.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
