"""Para los actores contados solo por una corrida, busca la caja de la otra corrida en el mismo cuadro y
clasifica por qué no cuenta allí. Uso: ens_diag.py <dir_comparacion> <run_v2> <run_v3> [solo=v2|v3]"""
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

cmp_dir, r2, r3 = map(Path, sys.argv[1:4])
solo = sys.argv[4] if len(sys.argv) > 4 else "v2"
o = pd.read_parquet(cmp_dir / "solo_una_corrida.parquet")
o = o[o.solo == solo]
mine_run, other_run = (r2, r3) if solo == "v2" else (r3, r2)
oth = pd.read_parquet(other_run / "analysis/actores.parquet").set_index(["video", "track_id"])
cnt = Counter()
razon = {}
TR = {}
for r in o.itertuples():
    for run in (mine_run, other_run):
        if (run, r.video) not in TR:
            TR[(run, r.video)] = pd.read_parquet(run / "tracks" / f"{r.video}.parquet")
    tm, to = TR[(mine_run, r.video)], TR[(other_run, r.video)]
    tr = tm[tm.track_id == r.track_id]
    b = tr.iloc[(tr.t - r.t_cruce).abs().argsort()].iloc[0]
    c = to[to.frame == b.frame]
    ix = (c[["x2"]].clip(upper=b.x2).values[:, 0] - c[["x1"]].clip(lower=b.x1).values[:, 0]).clip(0)
    iy = (c[["y2"]].clip(upper=b.y2).values[:, 0] - c[["y1"]].clip(lower=b.y1).values[:, 0]).clip(0)
    i = ix * iy
    u = (c.x2 - c.x1) * (c.y2 - c.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - i
    c = c.assign(iou=(i / u).values)
    c = c[c.iou >= 0.3].sort_values("iou")
    if not len(c):
        cnt[(r.grupo, "sin caja en la otra corrida")] += 1
        razon[r.Index] = "sin caja en la otra corrida"
        continue
    k = (r.video, int(c.track_id.iloc[-1]))
    if k not in oth.index:
        cnt[(r.grupo, "track fuera de zona")] += 1
        razon[r.Index] = "track fuera de zona"
        continue
    x = oth.loc[k]
    if x.contable:
        why = "contable allí (emparejamiento por tiempo/grupo falló o duplicado en esta corrida)"
    elif x.es_conductor:
        why = f"marcado conductor (clase track={x.clase_yolo})"
    elif pd.notna(x.fusionado_con):
        why = "fusionado con otro fragmento"
    elif pd.isna(x.t_cruce):
        why = f"no cruza ninguna línea (n={'<20' if x.n < 20 else '>=20'})"
    else:
        why = "otro"
    cnt[(r.grupo, why)] += 1
    razon[r.Index] = why
T = pd.Series(cnt).sort_values(ascending=False)
print(f"actores contados solo en {solo}: {len(o)}")
print(T.to_string())
T.to_csv(cmp_dir / f"diagnostico_solo_{solo}.csv")
o.assign(razon=pd.Series(razon)).to_parquet(cmp_dir / f"diagnostico_solo_{solo}.parquet")
