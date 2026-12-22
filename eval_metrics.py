"""Evaluación humana del conteo: claves, asignaciones y eventos del modelo para el tablero /admin.

Subcomandos:
  claves        crea config/evaluadores.json (Evaluador 1-3 + admin, claves aleatorias, permisos 600).
                No sobrescribe si ya existe (usa --forzar para regenerar).
  asignaciones  crea config/asignaciones.json (semilla fija) y copia pública en resultados/evaluacion/asignaciones.json.
  modelo        exporta resultados/evaluacion/modelo_eventos.json desde cruce_AB/estado_ab.parquet.

Diseño de asignaciones (para el paper):
  * seg_0740 (07:40-07:45) es PRÁCTICA común: lo cuentan los 3 evaluadores primero, para entrenarse con la
    interfaz; se excluye de todas las métricas. Se usa el segmento completo (no recortado) para que la práctica
    sea igual a la tarea real. Si alguien quiere, puede usarse a posteriori para medir el efecto de aprendizaje.
  * Los otros 27 segmentos: cada uno lo cuentan 2 evaluadores distintos; 6 (uno al azar dentro de cada sexto de
    la mañana, para repartirlos en el tiempo) los cuentan los 3 -> 27*2 + 6 = 60 conteos = 20 por evaluador.
  * Los 21 segmentos dobles se reparten 7 por pareja (1-2, 1-3, 2-3), barajados en el tiempo.
  * Cada evaluador recibe su lista en orden aleatorio (práctica siempre de primera), para que el cansancio o el
    aprendizaje no se confundan con la hora del día.
"""
import argparse
import json
import os
import random
import secrets
from pathlib import Path

import pandas as pd

VIALAB = Path(__file__).resolve().parent
CONFIG = VIALAB / "config"
RES = Path("/datos/20230908/resultados")
RUN = Path(os.environ.get("VIALAB_RUN", VIALAB / "runs/20230908_v2"))
SEMILLA = 20230908
EVALUADORES = ["Evaluador 1", "Evaluador 2", "Evaluador 3"]
SEGS = [f"seg_{(7 * 60 + 40 + 5 * i) // 60:02d}{(7 * 60 + 40 + 5 * i) % 60:02d}" for i in range(28)]
PRACTICA = "seg_0740"
TIPOS = ["carro", "moto", "bus", "camion", "bicicleta", "patineta", "otro"]


def cmd_claves(a):
    path = CONFIG / "evaluadores.json"
    if path.exists() and not a.forzar:
        print(f"{path} ya existe; no se toca (usa --forzar para regenerar)")
        return
    CONFIG.mkdir(exist_ok=True)
    cfg = {"evaluadores": {e: {"clave": secrets.token_urlsafe(9)} for e in EVALUADORES},
           "admin": {"clave": secrets.token_urlsafe(12)},
           "proteger_validaciones": False}
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.chmod(path, 0o600)
    print(f"claves escritas en {path} (permisos 600)")


def cmd_asignaciones(a):
    rng = random.Random(SEMILLA)
    resto = [s for s in SEGS if s != PRACTICA]  # 27
    # 6 triples: uno al azar dentro de cada sexto de la mañana
    cortes = [round(i * len(resto) / 6) for i in range(7)]
    triples = [rng.choice(resto[cortes[i]:cortes[i + 1]]) for i in range(6)]
    dobles = [s for s in resto if s not in triples]  # 21
    parejas = [(0, 1), (0, 2), (1, 2)] * (len(dobles) // 3)
    rng.shuffle(parejas)
    por_seg = {PRACTICA: EVALUADORES[:]}
    for s in triples:
        por_seg[s] = EVALUADORES[:]
    for s, (i, j) in zip(dobles, parejas):
        por_seg[s] = [EVALUADORES[i], EVALUADORES[j]]
    orden = {}
    for e in EVALUADORES:
        mios = [s for s in resto if e in por_seg[s]]
        rng.shuffle(mios)
        orden[e] = [PRACTICA] + mios
    out = {"semilla": SEMILLA, "practica": PRACTICA, "triples": sorted(triples),
           "nota": ("seg_0740 es práctica común (excluida de métricas). 27 segmentos x 2 evaluadores + 6 triples "
                    "(uno por cada sexto de la mañana) = 60 conteos, 20 por evaluador; orden aleatorio por evaluador."),
           "por_segmento": {s: por_seg[s] for s in SEGS}, "evaluadores": orden}
    CONFIG.mkdir(exist_ok=True)
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    (CONFIG / "asignaciones.json").write_text(txt)
    (RES / "evaluacion" / "asignaciones.json").write_text(txt)
    for e in EVALUADORES:
        print(e, len(orden[e]) - 1, "segmentos +práctica:", " ".join(s[4:] for s in orden[e]))
    print("triples:", out["triples"])


def cmd_modelo(a):
    E = pd.read_parquet(RUN / "cruce_AB/estado_ab.parquet")
    t0 = pd.Timestamp("2023-09-08 07:40:00")
    s = (E.t - t0).dt.total_seconds()
    E = E.assign(i=(s // 300).astype(int), s=(s % 300).round(2))
    E = E[(E.i >= 0) & (E.i < len(SEGS))].sort_values(["i", "s"])
    est = sorted(E.estado.unique())
    out = {"t0": t0.isoformat(), "dur_s": 300, "tipos": TIPOS, "estados": est,
           "combinado": ["A", "solo_B_nueva", "solo_B_sin_verificar"],
           "formato": "por segmento: [segundo_en_segmento, tipo, juego, estado]; combinado = todo A + B con estado "
                      "solo_B_nueva o solo_B_sin_verificar",
           "segmentos": {SEGS[i]: [[r.s, r.cat, r.juego, r.estado] for r in g.itertuples()] for i, g in E.groupby("i")}}
    path = RES / "evaluacion" / "modelo_eventos.json"
    path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"{path}: {len(E)} eventos, {path.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("claves").add_argument("--forzar", action="store_true")
    sp.add_parser("asignaciones")
    sp.add_parser("modelo")
    a = ap.parse_args()
    {"claves": cmd_claves, "asignaciones": cmd_asignaciones, "modelo": cmd_modelo}[a.cmd](a)
