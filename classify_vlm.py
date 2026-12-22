"""Clasificación fina de recortes con un VLM servido por Ollama (qwen3.8:27b).

Toma los candidatos de analysis/actores.parquet (lo que realmente se cuenta), en orden de prioridad:
  1. motos y bicis que cruzan la línea de conteo (eléctrica vs combustión, patinetas)
  2. personas que no son conductores y se mueven a > 8 km/h (posibles patinetas / bicis no detectadas)
  3. carros, buses y camiones que cruzan (marca, modelo, tipo; solo con --vehiculos)
Reparte entre varios servidores Ollama (--endpoints). Escribe vlm/<video>.jsonl (reanudable).
"""
import argparse
import base64
import json
import queue
import re
import threading
from pathlib import Path

import cv2
import pandas as pd
import requests

CLASES = ["peaton", "ciclista", "bicicleta_electrica", "patineta_electrica", "patineta_o_skate",
          "moto_combustion", "moto_electrica", "carro_particular", "taxi", "camioneta_suv",
          "bus_sitp", "bus_transmilenio", "buseta_o_microbus", "camion", "bicitaxi_o_carga",
          "vendedor_o_carreta", "otro"]
PROMPT = f"""Recorte de una cámara de tráfico en Bogotá, Colombia (2023). El detector dijo: "{{det}}".
Clasifica el actor vial principal. Responde SOLO JSON:
{{{{"clase": una de {CLASES},
 "motor": "combustion" | "electrico" | "humano" | "desconocido",
 "marca": marca visible o probable (o "desconocida"),
 "modelo": modelo probable (o "desconocido"),
 "tipo_carroceria": breve (ej. "sedan", "scooter", "naked 150cc", "padron"),
 "confianza": 0 a 1,
 "razon": máximo 12 palabras}}}}
Pistas: moto eléctrica = sin tubo de escape ni tanque, motor en el cubo de la rueda, estilo scooter liviano.
Patineta eléctrica = persona de pie sobre plataforma con manubrio vertical.
Taxi = amarillo con placa blanca de servicio público. Buses: lee el logo (SITP, TransMilenio, alimentador).
Si la imagen es pequeña o borrosa, baja la confianza y usa "desconocida"."""
MAX_SIDE = 448


def encode(img: Path) -> str:
    im = cv2.imread(str(img))
    s = MAX_SIDE / max(im.shape[:2])
    if s < 1:
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return base64.b64encode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])[1]).decode()


def ask(url: str, img: Path, det: str, timeout=240):
    r = requests.post(f"{url}/api/chat", timeout=timeout, json={
        "model": "qwen3.8:27b", "stream": False, "think": False, "format": "json",
        "keep_alive": "30m", "options": {"temperature": 0, "num_ctx": 3072, "num_predict": 160},
        "messages": [{"role": "user", "content": PROMPT.format(det=det), "images": [encode(img)]}]})
    r.raise_for_status()
    txt = r.json()["message"]["content"]
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", txt, re.S)
        return json.loads(m.group(0)) if m else {"error": txt[:200]}


def candidatos(run: Path, vehiculos: bool) -> pd.DataFrame:
    act = pd.read_parquet(run / "analysis" / "actores.parquet")
    p1 = act[act.contable & act.clase_yolo.isin(["moto", "bicicleta"])].assign(prio=1)
    p2 = act[(act.clase_yolo == "persona") & ~act.es_conductor & (act.vel_kmh > 8)].assign(prio=2)
    parts = [p1, p2]
    if vehiculos:
        parts.append(act[act.contable & act.clase_yolo.isin(["carro", "bus", "camion"])].assign(prio=3))
    c = pd.concat(parts).sort_values(["prio", "video", "track_id"])
    return c[["video", "track_id", "clase_yolo", "prio"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--endpoints", default="http://atom.local:11434=2",
                    help="url=hilos separados por coma, ej. http://atom.local:11434=2,http://127.0.0.1:11434=4")
    ap.add_argument("--vehiculos", action="store_true", help="incluir carros/buses/camiones (marca/modelo)")
    a = ap.parse_args()
    out_dir = a.run / "vlm"
    out_dir.mkdir(exist_ok=True)

    done = set()
    for f in out_dir.glob("*.jsonl"):
        done |= {(r["video"], r["track_id"]) for r in map(json.loads, f.open())}
    q = queue.Queue()
    n = 0
    for r in candidatos(a.run, a.vehiculos).itertuples():
        if (r.video, r.track_id) in done:
            continue
        crop = next((a.run / "crops" / r.video).glob(f"{r.track_id}_f*.jpg"), None)
        if crop:
            q.put((r.video, r.track_id, r.clase_yolo, crop))
            n += 1
    print(f"{n} recortes pendientes", flush=True)

    lock, files, stats = threading.Lock(), {}, {"ok": 0, "err": 0}

    def worker(url):
        while True:
            try:
                video, tid, det, crop = q.get_nowait()
            except queue.Empty:
                return
            try:
                res = ask(url, crop, det)
            except Exception as e:  # noqa: BLE001 - se reintenta en la próxima corrida
                with lock:
                    stats["err"] += 1
                print("ERR", url, crop.name, e, flush=True)
                continue
            rec = {"video": video, "track_id": tid, "det": det, "crop": crop.name, "endpoint": url, **res}
            with lock:
                fo = files.setdefault(video, (out_dir / f"{video}.jsonl").open("a"))
                fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fo.flush()
                stats["ok"] += 1
                if stats["ok"] % 50 == 0:
                    print(f"{stats['ok']}/{n} ok, {stats['err']} err", flush=True)

    threads = []
    for spec in a.endpoints.split(","):
        url, k = spec.split("=")
        threads += [threading.Thread(target=worker, args=(url,)) for _ in range(int(k))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(f"fin: {stats['ok']} ok, {stats['err']} err", flush=True)


if __name__ == "__main__":
    main()
