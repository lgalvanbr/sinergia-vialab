"""LocateAnything-3B (NVIDIA) sobre los cuadros de prueba, como auditor de lo que pierden los detectores.

Código de inferencia según la ficha oficial (nvidia/LocateAnything-3B). Licencia: solo investigación no comercial.
Salida: bench/det_locateanything.json (mismo formato que bench_yolo.py) y respuestas crudas.
"""
import json
import re
import sys
import time
from pathlib import Path

import torch
from PIL import Image
from transformers import AutoModel, AutoProcessor, AutoTokenizer

MODEL = str(Path(__file__).with_name("models") / "LocateAnything-3B")
CATS = ["person", "bicycle", "car", "motorcycle", "bus", "truck", "electric scooter", "tricycle"]
MAP = {"person": "persona", "bicycle": "bicicleta", "car": "carro", "motorcycle": "moto", "bus": "bus", "truck": "camion",
       "electric scooter": "patineta", "tricycle": "triciclo"}
B = Path(__file__).with_name("bench")


class Worker:
    def __init__(self, path):
        self.tok = AutoTokenizer.from_pretrained(path, trust_remote_code=True)
        self.proc = AutoProcessor.from_pretrained(path, trust_remote_code=True)
        self.model = AutoModel.from_pretrained(path, torch_dtype=torch.bfloat16, trust_remote_code=True).to("cuda").eval()

    @torch.no_grad()
    def detect(self, image, cats, mode="hybrid"):
        q = "Locate all the instances that matches the following description: " + "</c>".join(cats) + "."
        msgs = [{"role": "user", "content": [{"type": "image", "image": image}, {"type": "text", "text": q}]}]
        text = self.proc.py_apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        imgs, vids = self.proc.process_vision_info(msgs)
        inp = self.proc(text=[text], images=imgs, videos=vids, return_tensors="pt").to("cuda")
        r = self.model.generate(pixel_values=inp["pixel_values"].to(torch.bfloat16), input_ids=inp["input_ids"],
                                attention_mask=inp["attention_mask"], image_grid_hws=inp.get("image_grid_hws"),
                                tokenizer=self.tok, max_new_tokens=8192, use_cache=True, generation_mode=mode,
                                temperature=0.7, do_sample=True, top_p=0.9, repetition_penalty=1.1, verbose=False)
        return r[0] if isinstance(r, tuple) else r


def parse(ans, W, H):
    """'<ref>car</ref><box><x1><y1><x2><y2></box>...' -> [[x1,y1,x2,y2,clase,1.0]] en píxeles (coords 0-1000)."""
    out, label = [], None
    for m in re.finditer(r"<ref>(.*?)</ref>|<box><(\d+)><(\d+)><(\d+)><(\d+)></box>", ans):
        if m.group(1) is not None:
            label = m.group(1).strip().lower()
            continue
        x1, y1, x2, y2 = (int(g) for g in m.groups()[1:])
        out.append([round(x1 / 1000 * W, 1), round(y1 / 1000 * H, 1), round(x2 / 1000 * W, 1), round(y2 / 1000 * H, 1),
                    MAP.get(label, label or "?"), 1.0])
    return out


if __name__ == "__main__":
    meta = json.load(open(B / "frames.json"))
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else len(meta)
    torch.manual_seed(0)
    w = Worker(MODEL)
    out, raw, ts = {}, {}, []
    for i, m in enumerate(meta[:lim]):
        im = Image.open(B / "frames" / m["img"]).convert("RGB")
        torch.cuda.synchronize()
        t = time.perf_counter()
        ans = w.detect(im, CATS)
        torch.cuda.synchronize()
        ts.append(time.perf_counter() - t)
        raw[m["img"]] = ans
        out[m["img"]] = parse(ans, *im.size)
        if i < 2 or i % 25 == 0:
            print(i, m["img"], f"{ts[-1]:.1f}s", len(out[m["img"]]), "cajas", flush=True)
    json.dump({"modelo": "locateanything", "tiempo_ms": round(1000 * sum(ts[1:]) / max(1, len(ts) - 1), 1), "cajas": out},
              open(B / "det_locateanything.json", "w"))
    json.dump(raw, open(B / "raw_locateanything.json", "w"))
    print("locateanything", f"{sum(ts[1:]) / max(1, len(ts) - 1):.2f} s/cuadro", sum(len(v) for v in out.values()), "cajas")
