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


MAX_HASHTAGS = 5   # Instagram acepta como máximo 5 hashtags por reel o publicación (desde diciembre de 2025)


def limitar_hashtags(texto, n=MAX_HASHTAGS):
    """Deja solo los primeros n hashtags del texto (sin repetir). Los que sobran: en una línea de puros hashtags se borran;
    dentro de una frase se les saca el '#' (la palabra queda). Más de 5 en Instagram ya no se permite y, según Instagram,
    pocos hashtags específicos rinden más que muchos genéricos."""
    vistos, out = [], []
    for lin in (texto or "").split("\n"):
        solo_tags = bool(lin.strip()) and not re.sub(r"(?<![\w&])#\w+", "", lin).strip()
        def f(m):
            t = m.group(0).lower()
            if t in vistos or len(vistos) >= n:
                return "" if solo_tags else m.group(0)[1:]
            vistos.append(t)
            return m.group(0)
        nueva = re.sub(r"(?<![\w&])#\w+", f, lin)
        if solo_tags:
            nueva = re.sub(r"\s{2,}", " ", nueva).strip()
            if not nueva:
                continue
        out.append(nueva)
    return "\n".join(out).rstrip()


def hashtags_finales(especificos, generales, marca, n=MAX_HASHTAGS):
    """Los n hashtags que van en la publicación: hasta 3 específicos de la noticia, después los generales,
    y SIEMPRE el de la marca (agrupa todo el contenido propio de la página)."""
    tags = []
    for t in list(especificos or [])[:3] + list(generales or []):
        t = "#" + str(t).lstrip("#").replace(" ", "")
        if len(t) > 1 and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
    propio = "#" + re.sub(r"[^A-Za-z0-9]", "", (marca or "").title())
    con_marca = [t for t in tags if t.lower() == propio.lower()]
    resto = [t for t in tags if t.lower() != propio.lower()]
    return (resto[:n - 1] + con_marca[:1]) if con_marca else tags[:n]


# palabras que delatan el otro idioma (nombres propios como "Wall Street" o "La Nación" no cuentan: son pocas y se toleran)
_ES = set("el la los las del que por para con una pero porque esto esta este hoy vos sos tenés mirá escuchá también ahora "
          "dijo años semana gobierno nadie todos cuando donde quien fuente foto ojo dato lo te momento último ultimo cuentan "
          "atención atencion más qué cómo él sí también así otra vez mientras tanto chau gracias".split())
_EN = set("the and you your this that with from what they them their today just about would should could because "
          "people there were been have has said news source photo watch breaking heads up won't don't it's sound off "
          "meanwhile oops pick one".split())


def idioma_mal(texto, idioma=None):
    """Devuelve las palabras del OTRO idioma si el texto mezcla idiomas (None si está bien).
    Regla fija: en los reels en inglés no va ni una palabra en castellano, y viceversa.
    Los nombres propios (Nicolás Maduro, Las Vegas, The Economist) no cuentan: se miran las palabras en minúscula y,
    en los textos de pantalla en MAYÚSCULAS, solo las palabras comunes del otro idioma."""
    idioma = idioma or ((cfg().get("youtube") or {}).get("idioma") or "es")
    t = re.sub(r"#\w+|@[\w.]+|https?://\S+", " ", texto or "")
    malas = []
    lista = _ES if idioma == "en" else _EN
    for w in re.findall(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü']+", t):
        if w[0].isupper() and not (w.isupper() and len(w) > 1):
            continue                      # Nombre Propio
        lw = w.lower()
        if lw in lista or (idioma == "en" and w.islower() and re.search(r"[áéíóúñ]", w)):
            malas.append(lw)
    if idioma == "en" and re.search(r"[¿¡]", t):
        malas.append("¿/¡")
    malas = sorted(set(malas))
    return malas if (len(malas) >= 2 or "¿/¡" in malas) else None
