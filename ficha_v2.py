"""Prueba nocturna del prompt v2 de la ficha (catálogo de buses de Bogotá, taxis, prevalencias, normas colombianas).

No toca el pipeline: escribe <run>/ficha_v2/<video>.jsonl con el mismo formato que vehicle_attrs.py.
Lote de evaluación: (1) actores con etiqueta humana (hub/revision/validaciones.json) y (2) buses contables,
que pesan más en emisiones. Se comparan después con la ficha v1 (priors_apply.py).
Vigila la memoria de la Atom: si quedan menos de 8 GB disponibles, pausa los hilos.
"""
import argparse
import json
import queue
import subprocess
import threading
import time
from pathlib import Path

import pandas as pd
import requests

import vehicle_attrs as va

INV = Path("/datos/20230908/resultados/investigacion/parque_automotor_bogota.md")
VALID = Path("/datos/20230908/resultados/hub/revision/validaciones.json")
MIN_GB = 8


def prompt_v2() -> str:
    """Prompt v2 tal como quedó en §7.2 del informe de parque automotor (se lee del informe para no duplicarlo)."""
    txt = INV.read_text().split("### 7.2", 1)[1].split("```text", 1)[1].split("```", 1)[0].strip()
    txt = txt.replace("{TIPOS}", str(va.TIPOS))
    # las llaves del JSON van escapadas para .format(det=...)
    return txt.replace("{", "{{").replace("}", "}}").replace("{{det}}", "{det}")


PROMPT = prompt_v2()


def ask(url, imgs, det, timeout=400):
    r = requests.post(f"{url}/api/chat", timeout=timeout, json={
        "model": "qwen3.8:27b", "stream": False, "think": False, "format": "json", "keep_alive": "60m",
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400},
        "messages": [{"role": "user", "content": PROMPT.format(det=det), "images": [va.enc(p) for p in imgs]}]})
    r.raise_for_status()
    d = r.json()
    res = va.parse(d["message"]["content"]) if hasattr(va, "parse") else None
    if res is None:
        import re
        txt = d["message"]["content"]
        try:
            res = json.loads(txt)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", txt, re.S)
            try:
                res = json.loads(m.group(0)) if m else {"error": txt[:200]}
            except json.JSONDecodeError:
                res = {"error": txt[:200]}
    res["_prompt_tokens"] = d.get("prompt_eval_count")
    return res


def atom_libre_gb() -> float:
    try:
        o = subprocess.run(["ssh", "-o", "ConnectTimeout=5", "usuario@atom.local",
                            "awk '/MemAvailable/{print $2}' /proc/meminfo"], capture_output=True, text=True, timeout=15)
        return int(o.stdout.strip()) / 1e6
    except Exception:  # noqa: BLE001 - sin lectura no se pausa, pero se avisa
        return float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--endpoints", default="http://atom.local:11434=3")
    ap.add_argument("--limite", type=int, default=0, help="solo N actores (prueba)")
    a = ap.parse_args()
    out = a.run / "ficha_v2"
    out.mkdir(exist_ok=True)
    done = set()
    for f in out.glob("*.jsonl"):
        done |= {(r["video"], r["track_id"]) for r in map(json.loads, f.open()) if "error" not in r}

    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    humanos = {tuple(k.split("|")) for k in json.loads(VALID.read_text())}
    act["humano"] = [(v, str(t)) in humanos for v, t in zip(act.video, act.track_id)]
    lote = act[act.humano | (act.contable & (act.clase_yolo == "bus"))].copy()
    lote["p"] = (~lote.humano).astype(int)  # primero los que tienen etiqueta humana
    q = queue.Queue()
    for r in lote.sort_values(["p", "t_cruce"]).itertuples():
        if (r.video, int(r.track_id)) in done:
            continue
        imgs = sorted((a.run / "crops_multi" / r.video).glob(f"{r.track_id}_*.jpg"))
        if len(imgs) > va.N_IMGS:
            imgs = [imgs[0], imgs[-1]]
        if imgs:
            det = r.clase_yolo if pd.isna(r.vlm_clase) else f"{r.clase_yolo} / {r.vlm_clase}"
            q.put((r.video, int(r.track_id), det, imgs, bool(r.humano)))
        if a.limite and q.qsize() >= a.limite:
            break
    n = q.qsize()
    print(f"{n} actores pendientes ({int(lote.humano.sum())} con etiqueta humana en el lote)", flush=True)

    lock, files = threading.Lock(), {}
    st = {"ok": 0, "err": 0, "t0": time.time(), "pausa": False}

    def vigia():
        while any(t.is_alive() for t in ths):
            gb = atom_libre_gb()
            pausa = gb == gb and gb < MIN_GB
            if pausa != st["pausa"]:
                print(f"memoria Atom {gb:.1f} GB -> {'PAUSA' if pausa else 'reanuda'}", flush=True)
            st["pausa"] = pausa
            time.sleep(30)

    def worker(url):
        while True:
            while st["pausa"]:
                time.sleep(10)
            try:
                video, tid, det, imgs, hum = q.get_nowait()
            except queue.Empty:
                return
            for intento in range(3):
                try:
                    res = ask(url, imgs, det)
                    break
                except Exception as e:  # noqa: BLE001 - reintento con espera; se registra si falla 3 veces
                    res = {"error": str(e)[:200]}
                    time.sleep(10 * (intento + 1))
            rec = {"video": video, "track_id": tid, "det": det, "n_imgs": len(imgs), "humano": hum,
                   "prompt": "v2", **res}
            with lock:
                fo = files.setdefault(video, (out / f"{video}.jsonl").open("a"))
                fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fo.flush()
                st["err" if "error" in res else "ok"] += 1
                k = st["ok"] + st["err"]
                if k % 25 == 0 or k == n:
                    rate = k / (time.time() - st["t0"]) * 60
                    print(f"{k}/{n} ({st['err']} err) {rate:.1f}/min, faltan ~{(n - k) / max(rate, 1e-6) / 60:.1f} h",
                          flush=True)

    ths = []
    for spec in a.endpoints.split(","):
        url, k = spec.split("=")
        ths += [threading.Thread(target=worker, args=(url,)) for _ in range(int(k))]
    for t in ths:
        t.start()
    threading.Thread(target=vigia, daemon=True).start()
    for t in ths:
        t.join()
    print(f"fin: {st['ok']} ok, {st['err']} err", flush=True)


if __name__ == "__main__":
    main()
