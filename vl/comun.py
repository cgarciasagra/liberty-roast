# -*- coding: utf-8 -*-
"""Utilidades compartidas: rutas, configuración, memoria del sistema (estado) y hora argentina."""
import json, os, datetime, subprocess, re, unicodedata

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(RAIZ, "config.json")
DATOS = os.path.join(RAIZ, "datos")
ESTADO = os.path.join(DATOS, "estado.json")
NOTICIAS = os.path.join(DATOS, "noticias.json")
MOTOR = os.path.join(RAIZ, "motor")
SALIDA = os.path.join(RAIZ, "salida")
TZ = datetime.timezone(datetime.timedelta(hours=-3))  # Argentina

BASE_ESTADO = {"reels": {}, "brazos": {}, "frecuencia": {}, "avisos": [], "usadas": []}


def ahora():
    return datetime.datetime.now(TZ)


def iso(dt=None):
    return (dt or ahora()).isoformat(timespec="seconds")


def desde_iso(s):
    d = datetime.datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=TZ)


def cfg():
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)


def leer_json(ruta, defecto):
    if not os.path.exists(ruta):
        return json.loads(json.dumps(defecto))
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def guardar_json(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def leer_estado():
    e = leer_json(ESTADO, BASE_ESTADO)
    for k, v in BASE_ESTADO.items():
        e.setdefault(k, json.loads(json.dumps(v)))
    return e


def guardar_estado(e):
    guardar_json(ESTADO, e)


def duracion(archivo):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", archivo],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


def norm(s):
    """minúsculas y sin acentos: para comparar textos."""
    return unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")[:n] or "reel"


def log(*a):
    print("[" + ahora().strftime("%d/%m %H:%M") + "]", *a, flush=True)
