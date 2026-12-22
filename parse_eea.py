"""Extrae las tablas Tier 2 del capítulo EMEP/EEA 2023 (upd. 2024) 1.A.3.b.i-iv por bloques de tecnología.

Un bloque = secuencia de tecnologías de un mismo tipo de vehículo (la secuencia reinicia al cambiar de tipo).
Los valores de PM2.5 de las tablas pares vienen en una línea propia encima de la fila: se asocian a la
fila siguiente. Salida: JSON {tabla: [{rotulo, filas: [{tec, valores...}]}]} para curar a mano.
"""
import json
import re
import sys

NUM = r"-?\d+(?:\.\d+)?(?:E[-+]\d+)?"
TECHS = ["PRE ECE", "ECE 15/00-01", "ECE 15/02", "ECE 15/03", "ECE 15/04", "Improved Conventional", "Open Loop",
         "Uncontrolled", "Conventional", "Euro I", "Euro II", "Euro III", "Euro IV", "Euro V", "EEV", "Euro VI A/B/C",
         "Euro VI D/E", "Euro VI", "Euro 1", "Euro 2", "Euro 3", "Euro 4", "Euro 5", "Euro 6 a/b/c", "Euro 6 d-temp",
         "Euro 6 d", "Euro 6", "Euro 5 (2020)", "Euro 6 a/b/c (2021)"]
TECHS = sorted(TECHS, key=len, reverse=True)
ORDER = {t: i for i, t in enumerate(["PRE ECE", "ECE 15/00-01", "ECE 15/02", "ECE 15/03", "ECE 15/04",
                                      "Improved Conventional", "Open Loop", "Uncontrolled", "Conventional",
                                      "Euro I", "Euro 1", "Euro II", "Euro 2", "Euro III", "Euro 3", "Euro IV",
                                      "Euro 4", "Euro V", "Euro 5", "EEV", "Euro VI", "Euro VI A/B/C", "Euro 6",
                                      "Euro 6 a/b/c", "Euro VI D/E", "Euro 6 d-temp", "Euro 6 d"])}
NOISE = ("guidebook", "1.A.3.b", "Passenger cars, light", "buses and motorcycles", "Notes", "THC-CH4", "Given as")

lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
res, table, blocks, pend_pm = {}, None, None, None
for ln in lines:
    m = re.match(r"\s*Table (3-(1[7-9]|2[0-6])): (.*)", ln)
    if m:
        table = m.group(1)
        blocks = res.setdefault(table, [])
        continue
    if table and re.match(r"\s*Table 3-\d+", ln):
        table = None
        continue
    if not table or any(n in ln for n in NOISE) or not ln.strip():
        continue
    if re.match(r"\s*(Type|Units|Category)\s", ln):
        if re.match(r"\s*(Type|Category)\s", ln):
            res[table + "_cols"] = re.split(r"\s{2,}", ln.strip())[1:]
        continue
    only = re.fullmatch(rf"(.*?)\s+({NUM})\s*", ln) or re.fullmatch(rf"()\s*({NUM})\s*", ln)
    if only and not any(re.search(rf"(^|\s){re.escape(t)}(\s|$)", ln) for t in TECHS) and not re.search(r"\d\s*-\s*$", only.group(1)):
        pend_pm = float(only.group(2))  # PM en línea propia (a veces junto al rótulo del tipo)
        if only.group(1).strip() and blocks:
            blocks[-1]["rotulo"].append(only.group(1).strip())
        continue
    tech = next((t for t in TECHS if re.search(rf"(^|\s){re.escape(t)}(\s|$)", ln)), None)
    if tech:
        i = ln.index(tech)
        label = ln[:i].strip()
        vals = [float(v) if v != "N/A" else None for v in re.findall(rf"{NUM}|N/A", ln[i + len(tech):])]
        if pend_pm is not None:
            vals = [pend_pm] + vals
            pend_pm = None
        new = not blocks or ORDER.get(tech, 99) <= ORDER.get(blocks[-1]["filas"][-1]["tec"], -1)
        if new:
            blocks.append({"rotulo": [], "filas": []})
        if label:
            blocks[-1]["rotulo"].append(label)
        blocks[-1]["filas"].append({"tec": tech, "v": vals})
    else:
        lab = ln.strip()
        if blocks is not None and len(lab) < 45 and not re.search(r"\d\.\d", lab):
            # rótulo suelto: pertenece al bloque en curso (aparece a mitad del bloque)
            if blocks:
                blocks[-1]["rotulo"].append(lab)
json.dump(res, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
for t in sorted(k for k in res if not k.endswith("_cols")):
    print(t, res.get(t + "_cols"))
    for i, b in enumerate(res[t]):
        print(f"  [{i}] {' '.join(b['rotulo'])[:60]:60s} {len(b['filas'])} filas: {b['filas'][0]['tec']} .. {b['filas'][-1]['tec']}")
