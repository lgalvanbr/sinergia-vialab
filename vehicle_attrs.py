"""Ficha técnica por vehículo con el VLM de la Atom: marca, modelo, año, motor, combustible, norma de emisiones.

Usa hasta 3 recortes del mismo actor en una sola consulta. Orden: buses y camiones (mayor peso en
emisiones), motos, carros. Reanudable: escribe <run>/ficha/<video>.jsonl.
No lee ni transcribe placas.
"""
import argparse
import base64
import json
import queue
import re
import threading
import time
from pathlib import Path

import cv2
import pandas as pd
import requests

TIPOS = ["automovil", "taxi", "camioneta_suv", "pickup", "van_furgon", "microbus_buseta", "bus_urbano_sitp",
         "bus_articulado_transmilenio", "bus_intermunicipal_o_especial", "camion_liviano", "camion_mediano",
         "camion_pesado_o_volqueta", "moto_scooter", "moto_urbana_100_200cc", "moto_alto_cilindraje",
         "moto_electrica", "bicicleta", "bicicleta_electrica", "patineta_electrica", "bicitaxi_o_triciclo", "otro"]
PROMPT = f"""Eres experto en el parque automotor de Bogotá, Colombia. Las imágenes son recortes del MISMO vehículo
captado por una cámara de tráfico el 8 de septiembre de 2023 (el detector dijo: "{{det}}").
Identifica el vehículo para un inventario de emisiones. NO leas ni transcribas la placa.
Responde SOLO JSON compacto, sin texto extra:
{{{{"tipo": una de {TIPOS}, "servicio": "particular|publico|carga|oficial|desconocido",
 "marca": "", "modelo": "", "anio_min": int|null, "anio_max": int|null,
 "combustible": "gasolina|diesel|gnv|electrico|hibrido|desconocido", "cilindraje_cc": int|null,
 "norma": "pre-Euro|Euro I|Euro II|Euro III|Euro IV|Euro V|Euro VI|no aplica|desconocida",
 "c_tipo": 0-1, "c_modelo": 0-1, "c_anio": 0-1, "c_comb": 0-1}}}}
Contexto útil: taxis amarillos casi todos gasolina/GNV (Hyundai Atos/i10, Kia Picanto, Chevrolet Spark).
SITP zonal: buses diésel Euro IV-V y eléctricos BYD desde 2022 (sin tubo de escape, aviso "eléctrico").
TransMilenio troncal: articulados/biarticulados rojos, diésel Euro V-VI o gas (Scania, Volvo, Mercedes).
Motos: casi todas 4T gasolina 100-200cc (AKT, Bajaj, Yamaha, Honda, Suzuki, TVS, Hero).
La norma de emisiones se deduce del año y del mercado colombiano. Si no se distingue, usa "desconocido" y baja la confianza."""
MAX_SIDE = 384
N_IMGS = 2


def enc(p: Path) -> str:
    im = cv2.imread(str(p))
    s = MAX_SIDE / max(im.shape[:2])
    if s < 1:
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return base64.b64encode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 90])[1]).decode()


def ask(url, imgs, det, timeout=300):
    r = requests.post(f"{url}/api/chat", timeout=timeout, json={
        "model": "qwen3.8:27b", "stream": False, "think": False, "format": "json", "keep_alive": "60m",
        "options": {"temperature": 0, "num_ctx": 3072, "num_predict": 320},
        "messages": [{"role": "user", "content": PROMPT.format(det=det), "images": [enc(p) for p in imgs]}]})
    r.raise_for_status()
    txt = r.json()["message"]["content"]
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", txt, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        # rescate: respuesta cortada -> conservar los pares "clave": valor completos
        pares = re.findall(r'"(\w+)"\s*:\s*("(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?|null|true|false)\s*[,}\n]', txt)
        if len(pares) >= 6 and any(k == "tipo" for k, _ in pares):
            return {**{k: json.loads(v) for k, v in pares}, "_rescatado": True}
        return {"error": txt[:200]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--endpoints", default="http://atom.local:11434=3")
    ap.add_argument("--clases", default="bus,camion,moto,carro,bicicleta,persona")
    ap.add_argument("--muestra-carros", type=int, default=0,
                    help="si >0, primero una muestra aleatoria de N carros (estratificada en el tiempo); el resto va al final")
    a = ap.parse_args()
    out = a.run / "ficha"
    out.mkdir(exist_ok=True)
    done = set()
    for f in out.glob("*.jsonl"):
        done |= {(r["video"], r["track_id"]) for r in map(json.loads, f.open()) if "error" not in r}

    act = pd.read_parquet(a.run / "analysis" / "actores.parquet")
    c = act[act.contable & act.clase_yolo.isin(a.clases.split(","))].copy()
    prio = {k: i for i, k in enumerate(a.clases.split(","))}
    c["p"] = c.clase_yolo.map(prio).astype(float)
    if a.muestra_carros:
        car = c[c.clase_yolo == "carro"]
        frac = min(1.0, a.muestra_carros / max(1, len(car)))
        muestra = car.groupby(car.t_cruce.dt.floor("10min"), group_keys=False).sample(frac=frac, random_state=0).index
        c.loc[(c.clase_yolo == "carro") & ~c.index.isin(muestra), "p"] = 99  # resto de carros al final
    q, n = queue.Queue(), 0
    for r in c.sort_values(["p", "t_cruce"]).itertuples():
        if (r.video, r.track_id) in done:
            continue
        imgs = sorted((a.run / "crops_multi" / r.video).glob(f"{r.track_id}_*.jpg"))
        if len(imgs) > N_IMGS:  # los dos cuadros más separados del paso: vistas distintas del vehículo
            imgs = [imgs[0], imgs[-1]]
        if imgs:
            det = r.clase_yolo if pd.isna(r.vlm_clase) else f"{r.clase_yolo} / {r.vlm_clase}"
            q.put((r.video, int(r.track_id), det, imgs))
            n += 1
    print(f"{n} vehículos pendientes", flush=True)

    lock, files, st = threading.Lock(), {}, {"ok": 0, "err": 0, "t0": time.time()}

    def worker(url):
        while True:
            try:
                video, tid, det, imgs = q.get_nowait()
            except queue.Empty:
                return
            for intento in range(3):
                try:
                    res = ask(url, imgs, det)
                    break
                except Exception as e:  # noqa: BLE001 - reintento con espera; se registra si falla 3 veces
                    res = {"error": str(e)[:200]}
                    time.sleep(10 * (intento + 1))
            rec = {"video": video, "track_id": tid, "det": det, "n_imgs": len(imgs), **res}
            with lock:
                fo = files.setdefault(video, (out / f"{video}.jsonl").open("a"))
                fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fo.flush()
                st["err" if "error" in res else "ok"] += 1
                k = st["ok"] + st["err"]
                if k % 100 == 0:
                    rate = k / (time.time() - st["t0"]) * 60
                    print(f"{k}/{n} ({st['err']} err) {rate:.1f}/min, faltan ~{(n - k) / max(rate, 1e-6) / 60:.1f} h", flush=True)

    ths = []
    for spec in a.endpoints.split(","):
        url, k = spec.split("=")
        ths += [threading.Thread(target=worker, args=(url,)) for _ in range(int(k))]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    print(f"fin: {st['ok']} ok, {st['err']} err", flush=True)


if __name__ == "__main__":
    main()
