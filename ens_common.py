"""Piezas comunes del detector en conjunto (v3): detección cruda por fuente y fusión por cuadro.

Fuentes (columna `src`):
  0 = YOLO11x imagen completa (imgsz 1280)
  1 = YOLO11x mosaico: 6 recortes 640x420 con solape, ampliados ~2x dentro de la red
  2 = RF-DETR Large imagen completa
Cada detección cruda: [x1, y1, x2, y2, conf, cls6, src] con cls6 índice en CLASES.

Fusión (fuse): agrupa cajas de la misma familia de clase (vehículo 4 ruedas / dos ruedas / persona) con
IoU >= iou, promedia la caja ponderando por confianza (Weighted Boxes Fusion) y decide la clase por voto
ponderado. Puntaje fusionado = 1 - prod(1 - w_src * conf) (o-ruidoso: el acuerdo entre fuentes sube la
confianza). Las cajas vistas por una sola fuente deben superar un umbral propio de esa fuente.
"""
import numpy as np

CLASES = ["persona", "bicicleta", "carro", "moto", "bus", "camion"]
COCO2C = {0: 0, 1: 1, 2: 2, 3: 3, 5: 4, 7: 5}  # COCO (YOLO) -> índice en CLASES
RF2C = {"person": 0, "bicycle": 1, "car": 2, "motorcycle": 3, "bus": 4, "truck": 5}
FAMILIA = np.array([2, 1, 0, 1, 0, 0])  # persona=2, dos ruedas=1, 4 ruedas=0
TILES_X, TILES_Y, TW, TH = [0, 427, 853], [0, 300], 640, 420

# configuración final (ajustada en bench, ver ens_bench.py)
CFG = dict(iou=0.55, w=(1.0, 0.9, 1.0), solo_min=(0.25, 0.30, 0.35), fused_min=0.25, ios=0.85)


def tiles(im):
    return [(x0, y0, im[y0:y0 + TH, x0:x0 + TW]) for y0 in TILES_Y for x0 in TILES_X]


def yolo_raw(model, frames, conf=0.1, imgsz=1280, mosaico=None):
    """YOLO completo + mosaico sobre una lista de cuadros BGR -> lista de arrays (n, 7).
    mosaico: lista de bool por cuadro (False = solo imagen completa); por defecto todos con mosaico."""
    keep = list(COCO2C)
    mosaico = [True] * len(frames) if mosaico is None else mosaico
    full = model.predict(frames, imgsz=imgsz, conf=conf, classes=keep, half=True, verbose=False)
    tl = [t for im, m in zip(frames, mosaico) if m for t in tiles(im)]
    tres = model.predict([t[2] for t in tl], imgsz=imgsz, conf=conf, classes=keep, half=True,
                         verbose=False) if tl else []
    out = []
    H, W = frames[0].shape[:2]
    k = 0
    for i, r in enumerate(full):
        rows = [_rows(r.boxes, 0, 0, 0)]
        for j in range(6 if mosaico[i] else 0):
            x0, y0, _ = tl[k]
            b = _rows(tres[k].boxes, x0, y0, 1)
            k += 1
            # descarta cajas cortadas por el borde interior del recorte (las ve entera la imagen completa
            # u otro recorte con solape)
            m = np.ones(len(b), bool)
            if x0 > 0:
                m &= b[:, 0] > x0 + 2
            if x0 + TW < W:
                m &= b[:, 2] < x0 + TW - 2
            if y0 > 0:
                m &= b[:, 1] > y0 + 2
            if y0 + TH < H:
                m &= b[:, 3] < y0 + TH - 2
            rows.append(b[m])
        out.append(np.concatenate(rows).astype(np.float32))
    return out


def _rows(boxes, x0, y0, src):
    if boxes is None or len(boxes) == 0:
        return np.zeros((0, 7), np.float32)
    xy = boxes.xyxy.cpu().numpy() + np.array([x0, y0, x0, y0])
    c = boxes.conf.cpu().numpy()
    k = np.array([COCO2C[int(v)] for v in boxes.cls.cpu().numpy()])
    return np.c_[xy, c, k, np.full(len(c), src)].astype(np.float32)


def _iou_mat(a, b):
    ix = np.clip(np.minimum(a[:, None, 2], b[None, :, 2]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    iy = np.clip(np.minimum(a[:, None, 3], b[None, :, 3]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = ix * iy
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (aa[:, None] + ab[None, :] - inter + 1e-9), inter / (np.minimum(aa[:, None], ab[None, :]) + 1e-9)


def fuse(d, iou=0.55, w=(1.0, 0.9, 1.0), solo_min=(0.25, 0.40, 0.45), fused_min=0.25, ios=0.85,
         same_iou=0.8, srcs=(0, 1, 2), return_n=False):
    """d: (n, 7) crudas de un cuadro -> (m, 6) [x1,y1,x2,y2,score,cls6] (+ n_fuentes si return_n)."""
    d = d[np.isin(d[:, 6], srcs)]
    if not len(d):
        z = np.zeros((0, 6), np.float32)
        return (z, np.zeros(0, int)) if return_n else z
    w = np.asarray(w)
    out, nsrc = [], []
    for fam in (0, 1, 2):
        x = d[FAMILIA[d[:, 5].astype(int)] == fam]
        if not len(x):
            continue
        x = x[np.argsort(-x[:, 4])]
        I, _ = _iou_mat(x[:, :4], x[:, :4])
        used = np.zeros(len(x), bool)
        for i in range(len(x)):
            if used[i]:
                continue
            # grupo: cajas libres que se solapan con la semilla; como máximo la mejor de cada fuente
            cand = np.where(~used & (I[i] >= iou))[0]
            grp = []
            for s in (0, 1, 2):
                cs = cand[x[cand, 6] == s]
                if len(cs):
                    grp.append(cs[0])  # ya ordenadas por confianza
                    used[cs[0]] = True
                    # resto de la misma fuente: duplicado solo si es del mosaico (recortes con solape) o casi idéntico
                    dup = cs[1:][(s == 1) | (I[i, cs[1:]] >= same_iou)]
                    used[dup] = True
            g = x[grp]
            wc = g[:, 4] * w[g[:, 6].astype(int)]
            box = (g[:, :4] * wc[:, None]).sum(0) / wc.sum()
            score = 1 - np.prod(1 - wc)
            vote = np.bincount(g[:, 5].astype(int), weights=wc, minlength=6)
            k = int(vote.argmax())
            if len(g) == 1 and g[0, 4] < solo_min[int(g[0, 6])]:
                continue
            if score < fused_min:
                continue
            out.append([*box, min(score, 0.999), k])
            nsrc.append(len(g))
    if not out:
        z = np.zeros((0, 6), np.float32)
        return (z, np.zeros(0, int)) if return_n else z
    o = np.array(out, np.float32)
    n = np.array(nsrc)
    # caja contenida casi entera en otra más confiable de la misma familia y vista por una sola fuente:
    # suele ser un pedazo (recorte) del mismo actor
    if ios < 1 and len(o) > 1:
        _, S = _iou_mat(o[:, :4], o[:, :4])
        fam = FAMILIA[o[:, 5].astype(int)]
        area = (o[:, 2] - o[:, 0]) * (o[:, 3] - o[:, 1])
        drop = np.zeros(len(o), bool)
        for i in range(len(o)):
            if n[i] > 1:
                continue
            m = (S[i] >= ios) & (fam == fam[i]) & (area > 1.3 * area[i]) & (o[:, 4] >= o[i, 4])
            m[i] = False
            drop[i] = m.any()
        o, n = o[~drop], n[~drop]
    return (o, n) if return_n else o
