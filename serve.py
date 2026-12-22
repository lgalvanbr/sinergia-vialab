"""Servidor estático con soporte de HTTP Range (necesario para adelantar/atrasar videos largos) y endpoints POST.

Uso: serve.py <puerto> <carpeta_raiz> [--readonly] [--config <carpeta>]

Endpoints:
  POST <hub>/api/validacion              {key, estado, clase_real?, nota?, archivo?} -> <hub>/revision/<archivo>.json
  POST /evaluacion/api/conteo            {evaluador, segmento, eventos[], terminado} (cabecera X-Clave si hay claves)
                                         -> evaluacion/conteos/<seg>__<evaluador>.json, estado.json y log.jsonl
  POST /evaluacion/api/login             {evaluador} + X-Clave -> 200 si la clave es correcta, 403 si no
  GET  /evaluacion/api/config            {auth, readonly, evaluadores[]} (sin claves)
  GET  /admin/...                        tablero; exige HTTP Basic (usuario "admin") si hay claves
  GET  /admin/api/conteos                todos los conteos (lista de objetos)
  GET  /admin/api/log                    evaluacion/log.jsonl (también protegido si se pide directo)

Claves: si existe <config>/evaluadores.json ({"evaluadores": {"Evaluador 1": {"clave": "..."}}, "admin": {"clave": "..."}})
se exige autenticación (con "proteger_validaciones": true también para /api/validacion); si no existe, todo queda abierto como antes. <config> por omisión = carpeta config/ junto a este archivo.
"""
import base64
import hmac
import json
import os
import posixpath
import re
import sys
import threading
import time
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit


LOCK = threading.Lock()
READONLY = "--readonly" in sys.argv  # versión pública: sin escritura
CONFIG_DIR = (sys.argv[sys.argv.index("--config") + 1] if "--config" in sys.argv
              else os.path.join(os.path.dirname(os.path.abspath(__file__)), "config"))
ESTADOS = ("correcto", "incorrecto", "no_se", "pendiente", "mismo", "distinto", "real", "falso",
           "parada", "trafico")
ARCHIVOS = {"pares": "pares.json", "detecciones": "detecciones.json", "paradas": "paradas.json", "buses": "buses.json"}
RE_CLASE = re.compile(r"[\w\- .áéíóúñÁÉÍÓÚÑ]{1,60}")
GRUPOS = {"Carro", "Camioneta", "Moto", "Bus", "Camión", "Bicicleta", "Patineta", "Otro", "Parada"}
CLASES_MODELO = {None, "carro", "moto", "bus", "camion", "bicicleta", "persona"}
RE_HORA = re.compile(r"\d{2}:\d{2}:\d{2}")
RE_ID = re.compile(r"[\w.]{1,40}")


def evento_valido(e):
    """Cada registro de conteo: solo campos y valores esperados (lo que se guarda se vuelve a mostrar en páginas)."""
    num = lambda v, lo, hi: isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi  # noqa: E731
    if not isinstance(e, dict) or not set(e) <= {"t", "hora", "grupo", "sub", "id", "modo", "x", "y", "obj", "clase_modelo", "dup"}:
        return False
    if not (num(e.get("t"), 0, 400) and isinstance(e.get("hora"), str) and RE_HORA.fullmatch(e["hora"])
            and e.get("grupo") in GRUPOS and isinstance(e.get("sub"), str) and RE_CLASE.fullmatch(e["sub"])
            and isinstance(e.get("id"), str) and RE_ID.fullmatch(e["id"])):
        return False
    if e.get("modo") not in (None, "clic") or e.get("clase_modelo") not in CLASES_MODELO or not isinstance(e.get("dup", False), bool):
        return False
    for k, hi in (("x", 1280), ("y", 720)):
        if k in e and e[k] is not None and not num(e[k], -50, hi + 50):
            return False
    return e.get("obj") is None or (isinstance(e["obj"], int) and not isinstance(e["obj"], bool) and 0 <= e["obj"] < 10 ** 7)


def claves():
    """Lee evaluadores.json en cada petición (así un cambio de claves no exige reiniciar). None = sin autenticación."""
    path = os.path.join(CONFIG_DIR, "evaluadores.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def igual(a, b):
    return isinstance(a, str) and isinstance(b, str) and hmac.compare_digest(a.encode(), b.encode())


def nombre_limpio(s):
    return re.sub(r"[^\w\- ]", "", str(s), flags=re.UNICODE).strip()[:40]


def es_vehiculo(e):
    """Registro que suma vehículos: no es marca de parada ni clic repetido sobre un actor ya contado."""
    return isinstance(e, dict) and e.get("grupo") != "Parada" and not e.get("dup")


def es_parada(e):
    return isinstance(e, dict) and e.get("grupo") == "Parada"


class RangeHandler(SimpleHTTPRequestHandler):
    # ------------------------------------------------------------------ utilidades
    def ruta(self):
        p = posixpath.normpath(unquote(urlsplit(self.path).path))
        return "/" + p.lstrip("/") + ("/" if self.path.split("?")[0].endswith("/") and p != "/" else "")

    def json_resp(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        # páginas HTML: el navegador revalida siempre (las páginas de conteo cambian y deben llegar al día)
        if self.ruta().endswith(("/", ".html")) and getattr(self, "_headers_buffer", None) is not None:
            if not any(b"Cache-Control" in h for h in self._headers_buffer):
                self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def es_admin(self):
        """True si no hay claves o si la cabecera Basic trae usuario admin con la clave correcta."""
        cfg = claves()
        if cfg is None:
            return True
        h = self.headers.get("Authorization", "")
        if not h.startswith("Basic "):
            return False
        try:
            user, _, pw = base64.b64decode(h[6:]).decode().partition(":")
        except Exception:  # noqa: BLE001
            return False
        ok = user == "admin" and igual(pw, cfg.get("admin", {}).get("clave"))
        if not ok:
            time.sleep(0.5)  # frena la fuerza bruta
        return ok

    def pedir_basic(self):
        body = b"Se requiere usuario y clave de administrador"
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="SinergIA admin", charset="UTF-8"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def clave_evaluador(self, ev):
        """None si es válida (o no hay claves); si no, (código, mensaje)."""
        cfg = claves()
        if cfg is None:
            return None
        ev_cfg = cfg.get("evaluadores", {}).get(ev)
        if ev_cfg is None:
            return 403, "Evaluador no registrado"
        if not igual(self.headers.get("X-Clave", ""), ev_cfg.get("clave")):
            time.sleep(0.5)
            return 403, "Clave incorrecta"
        return None

    def eval_dir(self):
        return os.path.join(self.directory, "evaluacion")

    def protegida(self, p):
        return p == "/admin" or p.startswith("/admin/") or p.endswith("/log.jsonl")

    def ruta_real(self):
        """Ruta relativa a la raíz del archivo que realmente se serviría (evita diferencias entre analizadores de URL)."""
        real = os.path.realpath(self.translate_path(self.path))
        root = os.path.realpath(self.directory)
        if real != root and not real.startswith(root + os.sep):
            return None
        return "/" + os.path.relpath(real, root).replace(os.sep, "/").lstrip("./") if real != root else "/"

    def list_directory(self, path):  # sin listados de carpetas
        self.send_error(403)
        return None

    def puede_leer_conteo(self, real_rel):
        """Un conteo individual solo lo leen su evaluador (X-Clave) o el admin."""
        if claves() is None or self.es_admin():
            return True
        try:
            ev = json.load(open(self.translate_path(self.path))).get("evaluador")
        except Exception:  # noqa: BLE001
            return False
        return bool(ev) and self.clave_evaluador(ev) is None

    # ------------------------------------------------------------------ GET
    def send_head(self):
        if "#" in self.path or "\\" in self.path:
            self.send_error(400)
            return None
        p = self.ruta()
        rr = self.ruta_real()
        if rr is None:
            self.send_error(404)
            return None
        if rr.startswith("/evaluacion/conteos"):
            if rr.rstrip("/") == "/evaluacion/conteos" or os.path.isdir(self.translate_path(self.path)):
                self.send_error(403)
                return None
            if not self.puede_leer_conteo(rr):
                self.send_error(403)
                return None
        if (self.protegida(p) or self.protegida(rr)) and not self.es_admin():
            self.pedir_basic()
            return None
        if p == "/evaluacion/api/config":
            cfg = claves()
            self.json_resp({"auth": cfg is not None, "readonly": READONLY,
                            "evaluadores": sorted(cfg.get("evaluadores", {})) if cfg else None})
            return None
        if p == "/admin/api/conteos":
            folder = os.path.join(self.eval_dir(), "conteos")
            out = []
            for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
                if f.endswith(".json") and "__" in f:
                    try:
                        out.append(json.load(open(os.path.join(folder, f))))
                    except Exception:  # noqa: BLE001 - archivo a medio escribir
                        pass
            self.json_resp(out)
            return None
        if p == "/admin/api/log":
            path = os.path.join(self.eval_dir(), "log.jsonl")
            rows = []
            if os.path.exists(path):
                for line in open(path):
                    try:
                        rows.append(json.loads(line))
                    except Exception:  # noqa: BLE001
                        pass
            self.json_resp(rows)
            return None
        return self.send_range()

    # ------------------------------------------------------------------ POST
    def do_POST(self):
        if READONLY:
            self.send_error(403, "Solo lectura: las validaciones se hacen en la red local")
            return
        p = self.ruta()
        if p.endswith("/api/conteo"):
            return self.guardar_conteo()
        if p.endswith("/api/login"):
            return self.login()
        if not p.endswith("/api/validacion"):
            self.send_error(404)
            return
        cfg = claves()
        if cfg and cfg.get("proteger_validaciones") and not self.es_admin():
            # opcional (p. ej. en producción con escritura): las validaciones exigen la cuenta admin
            self.pedir_basic()
            return
        base = self.translate_path(self.path[: -len("api/validacion")])  # carpeta del hub que hizo la petición
        try:
            rec = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            assert isinstance(rec.get("key"), str) and len(rec["key"]) < 300 and rec.get("estado") in ESTADOS
            cr = rec.get("clase_real")
            assert cr is None or (isinstance(cr, str) and (cr == "" or RE_CLASE.fullmatch(cr)))
            assert isinstance(rec.get("nota", ""), str) and len(rec.get("nota", "")) < 2000
            archivo = ARCHIVOS.get(rec.get("archivo"), "validaciones.json")
        except Exception:  # noqa: BLE001 - cualquier cuerpo inválido es 400
            self.send_error(400)
            return
        path = os.path.join(base, "revision", archivo)
        if not os.path.isdir(os.path.dirname(path)):
            self.send_error(404)
            return
        with LOCK:
            data = json.load(open(path)) if os.path.exists(path) else {}
            if rec["estado"] == "pendiente":
                data.pop(rec["key"], None)
            else:
                data[rec["key"]] = {"estado": rec["estado"], "clase_real": rec.get("clase_real"),
                                    "nota": rec.get("nota", ""), "fecha": datetime.now().isoformat(timespec="seconds")}
            tmp = path + ".tmp"
            json.dump(data, open(tmp, "w"), ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        self.json_resp({"ok": True, "n": len(data)})

    def login(self):
        try:
            rec = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            ev = nombre_limpio(rec["evaluador"])
            assert ev
        except Exception:  # noqa: BLE001
            self.send_error(400)
            return
        err = self.clave_evaluador(ev)
        if err:
            return self.json_resp({"ok": False, "error": err[1]}, err[0])
        self.json_resp({"ok": True, "evaluador": ev})

    def guardar_conteo(self):
        try:
            rec = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            seg = rec["segmento"]
            assert re.fullmatch(r"seg_\d{4}", seg)
            ev = nombre_limpio(rec["evaluador"])
            assert ev and isinstance(rec.get("eventos"), list) and len(rec["eventos"]) < 20000
            assert all(map(evento_valido, rec["eventos"]))
        except Exception:  # noqa: BLE001 - cuerpo inválido
            self.send_error(400)
            return
        err = self.clave_evaluador(ev)
        if err:
            return self.json_resp({"ok": False, "error": err[1]}, err[0])
        base = self.translate_path(self.path[: -len("api/conteo")])
        folder = os.path.join(base, "conteos")
        if not os.path.isdir(folder):
            self.send_error(404)
            return
        path = os.path.join(folder, f"{seg}__{ev.replace(' ', '_')}.json")
        terminado = bool(rec.get("terminado"))
        n_veh = sum(map(es_vehiculo, rec["eventos"]))
        n_par = sum(map(es_parada, rec["eventos"]))
        ahora = datetime.now().isoformat(timespec="seconds")
        data = {"evaluador": ev, "segmento": seg, "eventos": rec["eventos"], "terminado": terminado, "actualizado": ahora}
        with LOCK:
            prev = None
            if os.path.exists(path):
                try:
                    prev = json.load(open(path))
                except Exception:  # noqa: BLE001
                    prev = None
            n_prev = sum(map(es_vehiculo, prev["eventos"])) if prev else 0
            p_prev = sum(map(es_parada, prev["eventos"])) if prev else 0
            delta = n_veh - n_prev
            if prev is None:
                accion = "inicio"
            elif terminado and not prev.get("terminado"):
                accion = "termina"
            elif prev.get("terminado") and not terminado:
                accion = "reabre"
            elif delta > 0 or n_par > p_prev:
                accion = "agrega"
            elif delta < 0 or n_par < p_prev:
                accion = "quita"
            else:
                accion = "guarda"
            tmp = path + ".tmp"
            json.dump(data, open(tmp, "w"), ensure_ascii=False)
            os.replace(tmp, path)
            with open(os.path.join(base, "log.jsonl"), "a") as f:
                f.write(json.dumps({"ts": ahora, "evaluador": ev, "segmento": seg, "n_eventos": n_veh, "delta": delta,
                                    "n_paradas": n_par, "terminado": terminado, "accion": accion},
                                   ensure_ascii=False) + "\n")
            # índice para que la página sepa qué segmentos tiene cada evaluador
            idx = {}
            for f in sorted(os.listdir(folder)):
                if f.endswith(".json") and "__" in f:
                    d = json.load(open(os.path.join(folder, f)))
                    idx.setdefault(d["segmento"], {})[d["evaluador"]] = {
                        "n": sum(map(es_vehiculo, d["eventos"])),
                        "terminado": d["terminado"], "actualizado": d["actualizado"]}
            tmp = os.path.join(base, "estado.json.tmp")
            json.dump(idx, open(tmp, "w"), ensure_ascii=False)
            os.replace(tmp, os.path.join(base, "estado.json"))
        self.json_resp({"ok": True, "n": n_veh})

    # ------------------------------------------------------------------ Range
    def send_range(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not rng or not os.path.isfile(path):
            return super().send_head()
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        size = os.path.getsize(path)
        start = int(m.group(1)) if m and m.group(1) else 0
        end = int(m.group(2)) if m and m.group(2) else size - 1
        end = min(end, size - 1)
        if start > end:
            self.send_error(416)
            return None
        f = open(path, "rb")
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self._remaining = end - start + 1
        return f

    def copyfile(self, source, outputfile):
        n = getattr(self, "_remaining", None)
        if n is None:
            return super().copyfile(source, outputfile)
        while n > 0:
            buf = source.read(min(1 << 20, n))
            if not buf:
                break
            try:
                outputfile.write(buf)
            except (BrokenPipeError, ConnectionResetError):
                break
            n -= len(buf)
        self._remaining = None


if __name__ == "__main__":
    port, root = int(sys.argv[1]), sys.argv[2]
    ThreadingHTTPServer(("127.0.0.1", port), partial(RangeHandler, directory=root)).serve_forever()
