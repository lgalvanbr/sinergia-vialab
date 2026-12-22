"""Paso 4: clasificador de buses (Ultralytics yolo11s-cls) con división por segmento de video.

- Unidad de evaluación = track (se promedian las probabilidades de sus recortes).
- Validación cruzada por grupos: los 28 segmentos de 5 min se reparten en 4 pliegues (seg i -> pliegue i % 4);
  ningún track ni segmento aparece a la vez en entrenamiento y validación. Se usa last.pt (no best.pt) para no
  elegir el modelo mirando el pliegue de validación.
- Luego se entrena un modelo final con todo y se predicen todos los tracks.

Niveles:
  --nivel servicio  (defecto) etiqueta = clase_debil (o etiqueta_oro con --oro)
  --nivel fino      exploratorio: familia de chasis/carrocería según la ficha VLM (O-500, K9, Hiace, Sprinter...)

Reentrenar con etiquetas humanas: corre buses_etiquetas.py (lee resultados/buses/revision/buses.json) y luego
  .venv/bin/python buses_entrenar.py --oro
Con --oro, los tracks con etiqueta humana usan esa etiqueta y pesan más (se duplican sus recortes); además las
métricas se reportan contra las etiquetas humanas (solo tracks con etiqueta humana).

Salidas en runs/20230908_v2/buses/modelo_<nivel>[_oro]/: metricas.json, oof.parquet, pesos final, y (nivel servicio)
runs/20230908_v2/buses/predicciones.csv
"""
import argparse
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

RUN = Path("runs/20230908_v2")
BASE = RUN / "buses"
MIN_TRACKS = 10      # clases con menos tracks no se entrenan (quedan como etiqueta débil/humana)
MIN_CONF = 0.4       # confianza mínima de la etiqueta débil para entrar al entrenamiento
FOLDS = 4


def familia(r):
    m = str(r.f_modelo).upper().replace(" ", "").replace("-", "")
    if r.f_c_modelo is None or pd.isna(r.f_c_modelo) or r.f_c_modelo < 0.5:
        return None
    if m.startswith("O500"):
        return "mb_o500"
    if m == "K9":
        return "byd_k9"
    if "HIACE" in m:
        return "toyota_hiace"
    if "SPRINTER" in m:
        return "mb_sprinter"
    if m.startswith("OF1"):
        return "mb_of_buseta"
    return None


def crops_de(r):
    return sorted((BASE / "crops" / r.video).glob(f"{r.track_id}_*.jpg"))


def armar_split(df, carpeta, train_keys, val_keys, oro_keys=()):
    if carpeta.exists():
        shutil.rmtree(carpeta)
    for split, keys in (("train", train_keys), ("val", val_keys)):
        sub = df[df.key.isin(keys)]
        for r in sub.itertuples():
            d = carpeta / split / r.y
            d.mkdir(parents=True, exist_ok=True)
            for p in crops_de(r):
                os.symlink(p.resolve(), d / f"{r.key}_{p.name}")
                if split == "train" and r.key in oro_keys:  # etiqueta humana: doble peso
                    os.symlink(p.resolve(), d / f"{r.key}_dup_{p.name}")
    for c in df.y.unique():  # ultralytics exige las mismas carpetas de clase en val
        (carpeta / "val" / c).mkdir(parents=True, exist_ok=True)
        (carpeta / "train" / c).mkdir(parents=True, exist_ok=True)


def entrenar(carpeta, nombre, salida, epochs, pesos):
    from ultralytics import YOLO
    model = YOLO(pesos)
    model.train(data=str(carpeta.resolve()), epochs=epochs, imgsz=224, batch=64, workers=4, device=0,
                project=str(salida.resolve()), name=nombre, exist_ok=True, verbose=False, plots=False,
                patience=0, seed=0, deterministic=False, amp=False, fliplr=0.5, hsv_h=0.0, hsv_s=0.3, hsv_v=0.3,
                erasing=0.2)
    return salida / nombre / "weights" / "last.pt"


def predecir(pesos, df):
    from ultralytics import YOLO
    model = YOLO(pesos)
    names = model.names
    out = {}
    for r in df.itertuples():
        ps = crops_de(r)
        if not ps:
            continue
        res = model.predict([str(p) for p in ps], imgsz=224, verbose=False, device=0, batch=16)
        prob = np.mean([x.probs.data.cpu().numpy() for x in res], axis=0)
        out[r.key] = prob
    return out, [names[i] for i in range(len(names))]


def matriz(y, p, clases):
    m = pd.crosstab(pd.Categorical(y, clases), pd.Categorical(p, clases), dropna=False)
    m.index.name, m.columns.name = "real", "pred"
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nivel", choices=["servicio", "fino"], default="servicio")
    ap.add_argument("--oro", action="store_true")
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--pesos", default=str(BASE / "pesos" / "yolo11s-cls.pt"))
    ap.add_argument("--sin-cv", action="store_true", help="solo modelo final")
    ap.add_argument("--solo-exportar", action="store_true", help="rehace predicciones.csv con lo ya entrenado")
    a = ap.parse_args()
    (BASE / "pesos").mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(BASE / "etiquetas_debiles.parquet")
    df = df[df.n_recortes > 0].copy()
    oro_keys = set()
    if a.nivel == "servicio":
        df["y"] = df.clase_debil.where(df.conf_debil >= MIN_CONF)
        if a.oro:
            m = df.etiqueta_oro.notna()
            df.loc[m, "y"] = df.loc[m, "etiqueta_oro"]
            oro_keys = set(df.key[m])
            print("etiquetas humanas usadas:", m.sum())
            if m.sum() < 20:
                raise SystemExit("Hay menos de 20 etiquetas humanas: revisa más buses en /buses/ antes de usar --oro "
                                 "(primero corre buses_etiquetas.py para leer revision/buses.json).")
    else:
        df["y"] = df.apply(familia, axis=1)
    cnt = df.y.value_counts()
    clases = sorted(cnt[cnt >= MIN_TRACKS].index)
    entren = df[df.y.isin(clases)].copy()
    print("clases:", cnt.to_dict(), "-> entrenables:", clases)
    tag = f"modelo_{a.nivel}" + ("_oro" if a.oro else "")
    salida = BASE / tag
    if a.solo_exportar:
        return exportar(df, pd.read_parquet(salida / "pred_todos.parquet"), salida, a.oro)
    salida.mkdir(parents=True, exist_ok=True)
    videos = sorted(df.video.unique())
    fold_de = {v: i % FOLDS for i, v in enumerate(videos)}
    entren["fold"] = entren.video.map(fold_de)

    met = {"nivel": a.nivel, "oro": a.oro, "clases": clases, "n_tracks": cnt[clases].to_dict(),
           "n_recortes": int(entren.n_recortes.sum()), "folds": {v: f for v, f in fold_de.items()}}
    if not a.sin_cv:
        oof = []
        for k in range(FOLDS):
            tr = entren[entren.fold != k]
            va = entren[entren.fold == k]
            carpeta = salida / "ds" / f"fold{k}"
            armar_split(entren, carpeta, set(tr.key), set(va.key), oro_keys)
            w = entrenar(carpeta, f"fold{k}", salida / "train", a.epochs, a.pesos)
            probs, names = predecir(w, va)
            for key, p in probs.items():
                oof.append({"key": key, "fold": k, "pred": names[int(p.argmax())], "conf": float(p.max()),
                            **{f"p_{n}": float(x) for n, x in zip(names, p)}})
            print(f"pliegue {k}: {len(va)} tracks val", flush=True)
        oof = pd.DataFrame(oof).merge(entren[["key", "y", "conf_debil", "etiqueta_oro"]], on="key")
        oof.to_parquet(salida / "oof.parquet")
        ref = oof if not a.oro else oof[oof.etiqueta_oro.notna()]
        acc = float((ref.pred == ref.y).mean())
        m = matriz(ref.y, ref.pred, clases)
        rec = {c: float(m.loc[c, c] / m.loc[c].sum()) if m.loc[c].sum() else None for c in clases}
        prec = {c: float(m.loc[c, c] / m[c].sum()) if m[c].sum() else None for c in clases}
        alta = ref[ref.conf_debil >= 0.8]
        met.update(exactitud_tracks=acc, n_eval=len(ref), recall=rec, precision=prec,
                   exactitud_balanceada=float(np.nanmean([v for v in rec.values() if v is not None])),
                   exactitud_etiqueta_debil_conf_ge_0_8=float((alta.pred == alta.y).mean()) if len(alta) else None,
                   matriz_confusion={"filas_real": clases, "cols_pred": clases, "valores": m.values.tolist()},
                   exactitud_por_pliegue={int(k): float((g.pred == g.y).mean()) for k, g in ref.groupby("fold")})
        print(m.to_string())
        print(f"exactitud OOF por track: {acc:.3f}  balanceada: {met['exactitud_balanceada']:.3f}")

    # modelo final con todos los tracks entrenables
    carpeta = salida / "ds" / "final"
    keys = set(entren.key)
    armar_split(entren, carpeta, keys, set(list(keys)[:40]), oro_keys)  # val simbólico (no se usa para elegir)
    w = entrenar(carpeta, "final", salida / "train", a.epochs, a.pesos)
    shutil.copy(w, salida / f"{tag}.pt")
    met["pesos"] = str((salida / f"{tag}.pt").resolve())
    json.dump(met, open(salida / "metricas.json", "w"), ensure_ascii=False, indent=1)
    shutil.rmtree(salida / "ds", ignore_errors=True)

    probs, names = predecir(salida / f"{tag}.pt", df)
    pr = pd.DataFrame([{"key": k, "pred": names[int(p.argmax())], "conf": float(p.max()),
                        **{f"p_{n}": float(x) for n, x in zip(names, p)}} for k, p in probs.items()])
    pr.to_parquet(salida / "pred_todos.parquet")
    if a.nivel == "servicio":
        exportar(df, pr, salida, a.oro)


def exportar(df, pr, salida, oro):
    """predicciones.csv por bus. clase = etiqueta humana si existe; si no, predicción del modelo (o la débil si el
    modelo no conoce esa clase). Para el OOF se usa la predicción fuera de pliegue cuando existe."""
    d = df.merge(pr, on="key", how="left")
    oof_f = salida / "oof.parquet"
    if oof_f.exists():
        oof = pd.read_parquet(oof_f)[["key", "pred", "conf"]].rename(columns={"pred": "pred_oof", "conf": "conf_oof"})
        d = d.merge(oof, on="key", how="left")
    else:
        d["pred_oof"], d["conf_oof"] = None, None
    conocidas = [c[2:] for c in pr.columns if c.startswith("p_")]

    def final(r):
        """Prioridad: humana > ficha (camión/van/intermunicipal: la IA de visión los distingue bien) > predicción
        fuera de pliegue (CV) si discrepa con confianza >= 0.7 > débil. La predicción del modelo final sobre sus
        propios datos de entrenamiento casi copia la etiqueta débil, por eso se prefiere la de CV."""
        if isinstance(r.etiqueta_oro, str):
            return r.etiqueta_oro, 1.0, "humana"
        if str(r.regla).startswith(("ficha", "no contado")):
            return r.clase_debil, r.conf_debil, "debil"
        if r.clase_debil not in conocidas:  # clases raras (naranja, otras) que el modelo no aprende
            return r.clase_debil, r.conf_debil, "debil"
        if isinstance(r.pred_oof, str):
            if r.pred_oof == r.clase_debil:
                return r.clase_debil, round(max(r.conf_debil, r.conf_oof), 3), "debil+modelo"
            if r.conf_oof >= 0.7:
                return r.pred_oof, round(r.conf_oof, 3), "modelo_cv"
            return r.clase_debil, round(min(r.conf_debil, 0.5), 3), "debil (modelo discrepa)"
        if isinstance(r.pred, str):
            return r.pred, round(r.conf, 3), "modelo"
        return r.clase_debil, r.conf_debil, "debil"
    f = d.apply(final, axis=1, result_type="expand")
    d["clase"], d["confianza"], d["fuente"] = f[0], f[1], f[2]
    cols = ["video", "track_id", "contable", "calzada", "sentido", "t_cruce", "clase", "confianza", "fuente", "regla",
            "clase_debil", "conf_debil", "pred", "conf", "pred_oof", "conf_oof", "color_1", "color_2", "forma",
            "long_est_m", "aspecto", "electrico_candidato", "f_tipo", "f_marca", "f_modelo", "f_combustible",
            "etiqueta_oro", "n_recortes"]
    d = d.rename(columns={})[cols].rename(columns={"pred": "pred_modelo", "conf": "conf_modelo"})
    d.sort_values(["video", "track_id"]).to_csv(BASE / "predicciones.csv", index=False)
    print("predicciones.csv:", len(d), "buses;", d.clase.value_counts().to_dict())


if __name__ == "__main__":
    main()
