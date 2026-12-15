# -*- coding: utf-8 -*-
"""
ARCHIVO DE DICHOS · lo que dijo cada opositor, año por año, en entrevistas, discursos y sesiones
================================================================================================
13/12 (dueño): "que el archivo sea rico: muchas veces las entrevistas fueron riquísimas, y lo que dijo antes y después
se puede recorrer años para atrás y dar videos riquísimos con chicanas que se compartan".

Cómo trabaja (de a poco, retomando donde quedó; NO descarga nada: la IA de Google mira el video en YouTube):
  1. BUSCAR: para cada persona de config.json → archivo.personas, busca con la YouTube Data API (vía oficial) sus
     entrevistas, discursos y sesiones, año por año (los años calientes primero), de las más vistas a las menos.
  2. MIRAR: la IA mira cada video y anota los DICHOS de esa persona que sirven para el formato "lo que dijo antes":
     promesas, predicciones, acusaciones, datos, definiciones, furcios. Con la frase textual, el tema y el segundo exacto.
  3. GUARDAR: cada dicho entra a la hemeroteca común (datos/biblioteca/dichos/, el mismo formato que ya usa el sistema)
     y al índice por persona (datos/archivo/personas/<persona>.json), para encontrarlo al instante.
  4. CONSULTAR: contrastes(persona, tema) devuelve lo que esa persona dijo antes sobre ese tema, del más fuerte al más
     débil. Lo usan la selección de la noche y el guion del episodio para el chiste "lo que dijo antes vs. lo que dice hoy".

El video de un dicho se baja solo cuando se va a usar en un episodio, y solo esos segundos.
Uso:  python -m fx.archivo [auto | buscar | mirar | estado | <persona> <tema>]
"""
import os, re, sys, json, glob, datetime, collections
from vl.comun import DATOS, cfg, log, iso, leer_json, guardar_json, norm, slug
from . import ia

BASE = os.path.join(DATOS, "archivo")
COLA = os.path.join(BASE, "cola.json")
VIDEOS = os.path.join(BASE, "videos")
PERSONAS = os.path.join(BASE, "personas")
FALLAS = os.path.join(BASE, "fallas.json")

DEFECTO = {"busquedas_por_tanda": 6, "videos_por_tanda": 8, "dur_min": 180, "dur_max": 7200, "minutos_max": 60,
           "anios": [2023, 2019, 2021, 2022, 2020, 2024, 2025, 2015, 2017, 2018, 2016, 2014, 2013, 2012, 2026],
           "tipos_busqueda": ["entrevista", "discurso"], "personas": {},
           # 14/12 (dueño, con 4 furcios de Axel de ejemplo): búsquedas aparte para memes, que son videos CORTOS
           "tipos_memes": ["furcio", "blooper", "se equivocó"], "meme_dur_min": 8, "meme_dur_max": 900}

TIPOS = ("promesa", "prediccion", "acusacion", "dato", "definicion", "defensa", "furcio", "insulto", "chicana")

PEDIDO = """Sos documentalista de un programa diario de humor político PARTIDARIO (a favor %(a_favor)s). Armamos un archivo de
lo que dijo cada opositor a lo largo de los años, para mostrar después "lo que dijo antes vs. lo que dice hoy" o "lo que
prometió vs. lo que pasó".

Mirá este video (título: "%(titulo)s" · canal: %(canal)s · publicado: %(fecha)s) y anotá los DICHOS de %(nombre)s
(y, si aparecen hablando, de estas otras personas del archivo: %(otros)s). Solo lo que dicen ELLOS con su voz, nunca lo que
dice el entrevistador ni lo que se cuenta de ellos.

Anotá todo lo que pueda servir, sobre todo:
- promesas ("vamos a…", "no va a haber…"), predicciones ("esto va a terminar en…"), definiciones fuertes ("la inflación es…"),
- acusaciones a otros, datos y cifras que afirman, defensas de su gestión,
- furcios, contradicciones dentro del mismo video, frases que hoy suenan absurdas.

Devolvé SOLO JSON:
{"habla": <true si %(nombre)s aparece hablando en el video; false si solo lo nombran o no está>,
 "contexto": "<dónde y cuándo: programa o lugar, con quién, en qué momento político (1 línea)>",
 "dichos": [{"persona": "<id de la lista: %(ids)s>",
             "t": <segundo del video en que empieza la frase>, "dur": <segundos que dura>,
             "texto": "<la frase TEXTUAL, completa, hasta 60 palabras>",
             "tema": "<de qué habla, 2 a 6 palabras>",
             "tipo": "<%(tipos)s>",
             "dato": "<cifra o hecho que afirma, si hay>",
             "por_que_sirve": "<por qué hoy se puede usar: qué pasó después, qué contradice, qué lo hace absurdo>",
             "fuerza": <1 a 5: qué tan bueno es para un chiste o una chicana que se comparta>,
             "se_ve": <true si en ese momento se le ve la cara>}],
 "memes": [{"persona": "<id de la lista>", "t": <segundo>, "dur": <segundos, 2 a 8>,
            "tipo": "<tentada | furcio | gesto | silencio_incomodo | enojo | trabada | frase_absurda>",
            "que_pasa": "<qué se ve y qué se oye, 1 línea>", "por_que_da_gracia": "<1 línea>", "fuerza": <1 a 5>}]}
En "memes" van los momentos de 2 a 8 segundos de esas personas que sirven SOLOS como reacción en otro video (como hace
Bendita): una tentada, un furcio, un gesto, un silencio incómodo, un enojo, una frase absurda. Nunca algo de salud, del
cuerpo o de una forma de hablar que sea una condición.
Sé exhaustivo: todos los dichos útiles, no solo los primeros. Los segundos son del video.%(angulo)s%(ejemplos)s"""

PEDIDO_SEMILLA = """El dueño del canal marcó este video como un MEME de %(nombre)s (%(nota)s): un momento corto que da gracia solo, o una frase
comodín para responderle a un opositor con sus propias palabras o las de su líder,
y que se puede usar como remate o reacción en un informe de humor político (estilo Bendita).
Es un video completo: miralo ENTERO y encontrá cada momento así (si hay más de uno, todos), con el segundo exacto
en que empieza y cuánto dura, para cortar SOLO ese pedacito (desde un instante antes de que arranque hasta que termina
la reacción).
Devolvé SOLO JSON:
{"memes": [{"t": <segundo en que empieza>, "dur": <segundos, 2 a 12>,
            "tipo": "<furcio | tentada | trabada | frase_absurda | gesto | silencio_incomodo | enojo | frase_comodin>",
            "dice": "<lo que dice, TEXTUAL>", "que_pasa": "<qué se ve y qué se oye, 1 línea>",
            "por_que_da_gracia": "<1 línea>"}],
 "receta": "<en 1 o 2 líneas: qué tiene este momento que lo hace meme, para reconocer otros parecidos>"}"""


def conf(c):
    o = dict(DEFECTO)
    o.update((c or {}).get("archivo") or {})
    return o


def personas(c):
    return {k: v for k, v in (conf(c).get("personas") or {}).items() if not k.startswith("_") and not (isinstance(v, dict) and v.get("pausada"))}


def _nombre(p):
    return p["nombre"] if isinstance(p, dict) else str(p)


def _yt(recurso, **p):
    from . import biblioteca
    return biblioteca._yt(recurso, **p)


def _dur(x):
    from . import biblioteca
    return biblioteca._dur(x)


# ---------------------------------------------------------------- 1. buscar
def buscar(c=None, n=None):
    """Hace hasta n búsquedas (persona × año × tipo) que todavía no se hicieron, y suma los videos a la cola."""
    c = c or cfg()
    o = conf(c)
    cola = leer_json(COLA, {"videos": [], "hechas": []})
    hechas, ya = set(cola.get("hechas", [])), {v["id"] for v in cola.get("videos", [])}
    ps = personas(c)
    # la persona con menos videos en la cola va primero: el archivo crece parejo
    cuenta = collections.Counter(v["persona"] for v in cola.get("videos", []))
    plan = []
    for anio in o["anios"]:
        for pid in sorted(ps, key=lambda k: cuenta.get(k, 0)):
            # cada persona puede tener sus propias palabras de búsqueda (ej. Canosa: "kirchnerismo", para su pasado anti-K)
            propias = ps[pid].get("busquedas") if isinstance(ps[pid], dict) else None
            # 15/12 (dueño): Milei está en el archivo por sus PROMESAS ("lo dijo y lo hizo"): a él no se le buscan memes
            memes_tipos = [] if (isinstance(ps[pid], dict) and ps[pid].get("propio")) else list(o.get("tipos_memes") or [])
            for tipo in list(propias or o["tipos_busqueda"]) + memes_tipos:
                clave = "%s|%s|%s" % (pid, anio, tipo)
                if clave not in hechas:
                    plan.append((pid, anio, tipo, clave))
    n = int(n or o["busquedas_por_tanda"])
    nuevos = 0
    for pid, anio, tipo, clave in plan[:n]:
        nombre = _nombre(ps[pid])
        try:
            j = _yt("search", part="snippet", q='"%s" %s' % (nombre, tipo), type="video", order="viewCount", maxResults=15,
                    relevanceLanguage="es", regionCode="AR", publishedAfter="%d-01-01T00:00:00Z" % anio,
                    publishedBefore="%d-01-01T00:00:00Z" % (anio + 1))
            ids = [it["id"]["videoId"] for it in j.get("items", []) if it.get("id", {}).get("videoId")]
            ids = [x for x in ids if x not in ya]
            if ids:
                d = _yt("videos", part="snippet,statistics,contentDetails", id=",".join(ids))
                for v in d.get("items", []):
                    sn, st = v.get("snippet", {}), v.get("statistics", {})
                    dur = _dur(v.get("contentDetails", {}).get("duration"))
                    titulo = sn.get("title", "")
                    # el nombre (o el apellido) tiene que estar en el título o la descripción: si no, es otra cosa
                    apellido = norm(nombre).split()[-1]
                    # 13/12: en el TÍTULO (en la descripción entraban entrevistas a otros que solo la nombraban)
                    if apellido not in norm(titulo):
                        continue
                    es_meme = tipo in (o.get("tipos_memes") or [])
                    lo, hi = (o["meme_dur_min"], o["meme_dur_max"]) if es_meme else (o["dur_min"], o["dur_max"])
                    if not (int(lo) <= dur <= int(hi)):
                        continue
                    cola["videos"].append({"id": v["id"], "persona": pid, "titulo": titulo, "canal": sn.get("channelTitle", ""),
                                           "fecha": sn.get("publishedAt", "")[:10], "vistas": int(st.get("viewCount", 0) or 0),
                                           "dur": dur, "busqueda": clave, "meme": es_meme})
                    ya.add(v["id"]); nuevos += 1
            hechas.add(clave)
        except Exception as e:
            log("Archivo: no pude buscar %s (%s)" % (clave, str(e)[:150]))
            if "cupo" in str(e).lower() or "quota" in str(e).lower():
                break
    cola["hechas"] = sorted(hechas)
    cola["fecha"] = iso()
    os.makedirs(BASE, exist_ok=True)
    guardar_json(COLA, cola)
    log("Archivo: %d videos nuevos en la cola (%d en total, %d búsquedas hechas de %d)" % (
        nuevos, len(cola["videos"]), len(hechas), len(hechas) + len(plan) - min(len(plan), n)))
    return nuevos


# ---------------------------------------------------------------- 2. mirar
def pendientes(cola=None):
    cola = cola or leer_json(COLA, {"videos": []})
    fallas = leer_json(FALLAS, {})
    out = [v for v in cola.get("videos", []) if not os.path.exists(os.path.join(VIDEOS, v["id"] + ".json")) and fallas.get(v["id"], 0) < 2]
    # parejo entre personas: una ronda de cada una (la más vista de cada persona primero), después la segunda, etc.
    por = collections.defaultdict(list)
    for v in sorted(out, key=lambda v: -v.get("vistas", 0)):
        por[v["persona"]].append(v)
    ronda = []
    while any(por.values()):
        for pid in list(por):
            if por[pid]:
                ronda.append(por[pid].pop(0))
    return ronda


def mirar(v, c):
    o = conf(c)
    ps = personas(c)
    le = (c.get("linea_editorial") or {})
    pedido = PEDIDO % {"a_favor": le.get("a_favor", "del gobierno"), "titulo": v.get("titulo", "")[:150], "canal": v.get("canal", ""),
                       "fecha": v.get("fecha", ""), "nombre": _nombre(ps.get(v["persona"], v["persona"])),
                       "otros": ", ".join(_nombre(p) for k, p in ps.items() if k != v["persona"]),
                       "ids": ", ".join(ps), "tipos": " | ".join(TIPOS),
                       "ejemplos": ejemplos_memes(),
                       "angulo": ("\nPRESTÁ ESPECIAL ATENCIÓN A: " + ps[v["persona"]]["angulo"]) if isinstance(ps.get(v["persona"]), dict)
                       and ps[v["persona"]].get("angulo") else ""}
    hasta = min(int(v.get("dur") or 0), int(o["minutos_max"]) * 60) or None
    f, modelo = ia.video_json(c, "https://www.youtube.com/watch?v=" + v["id"], pedido, hasta_seg=hasta)
    if not isinstance(f, dict):
        raise RuntimeError("respuesta inesperada de la IA")
    f.update({k: v.get(k) for k in ("id", "persona", "titulo", "canal", "fecha", "vistas", "dur")})
    f["url"] = "https://www.youtube.com/watch?v=" + v["id"]
    f["analizado"], f["modelo"] = iso(), modelo
    os.makedirs(VIDEOS, exist_ok=True)
    guardar_json(os.path.join(VIDEOS, v["id"] + ".json"), f)
    f["_memes"] = guardar_memes(f, ps)
    return guardar_dichos(f, ps)


MEMES = os.path.join(BASE, "memes.json")
SEMILLAS = os.path.join(BASE, "memes_semilla.json")
FUERZA_MIN_MEME = 4      # 14/12: los automáticos de 3 para abajo (una sonrisa, una cara de aburrido) no son memes


def ejemplos_memes(tope=6):
    """Los memes que aprobó el dueño, como vara: los automáticos tienen que estar a esa altura."""
    ok = [m for m in leer_json(MEMES, {"memes": []})["memes"] if m.get("aprobado") is True][-tope:]
    if not ok:
        return ""
    lineas = ["- %s · %s: \"%s\" (%s)" % (m.get("quien", ""), m.get("tipo", ""), (m.get("dice") or m.get("que_pasa", ""))[:120],
                                         m.get("por_que", "")) for m in ok]
    recetas = [m["receta"] for m in ok if m.get("receta")][:3]
    return ("\n\nASÍ ES UN MEME QUE VALE (elegidos por el dueño; solo anotá en \"memes\" momentos a esta altura, "
            "y poné fuerza 4 o 5 solo si de verdad da risa sin explicarlo):\n" + "\n".join(lineas) +
            ("\nQué los hace memes: " + " / ".join(recetas) if recetas else ""))


PEDIDO_CORTO = """Este es un recorte (short/reel) de un momento de %(nombre)s. Miralo y decime de dónde sale, para buscar el
video ORIGINAL completo en YouTube. Devolvé SOLO JSON:
{"quien": "<quién habla>", "dice": "<lo que dice, TEXTUAL>", "donde": "<programa, acto, sesión o entrevista, si se nota>",
 "cuando": "<año o fecha aproximada, si se nota>", "tipo": "<furcio | tentada | trabada | frase_absurda | gesto | enojo | frase_comodin>",
 "por_que_da_gracia": "<1 línea>",
 "busquedas": ["<3 búsquedas cortas para YouTube que encontrarían el video original: nombre + lugar/programa + tema>"]}"""

PEDIDO_UBICAR = """Buscamos en este video el momento en que %(quien)s dice: "%(dice)s". ¿Está? Devolvé SOLO JSON:
{"esta": <true/false>, "t": <segundo en que empieza, si está>, "dur": <segundos que dura el momento con la reacción, 2 a 12>}"""


def _vid(url):
    m = re.search(r"(?:v=|shorts/|youtu\.be/)([\w-]{11})", url or "")
    return m.group(1) if m else ""


def buscar_original(c, s_, nombre):
    """14/12 (dueño): pasó un short ("este es el reel, buscá el video"). La IA mira el short, arma las búsquedas, se revisan
    los candidatos con la YouTube Data API y la IA confirma en cuál está el momento. Devuelve (url, momento) o (None, info)."""
    corto = "https://www.youtube.com/watch?v=" + _vid(s_["url"])
    info, _ = ia.video_json(c, corto, PEDIDO_CORTO % {"nombre": nombre})
    info = info if isinstance(info, dict) else {}
    s_["corto_info"] = info
    apellido = norm(nombre).split()[-1] if nombre else ""
    cands = []
    for q in (info.get("busquedas") or [])[:3]:
        try:
            j = _yt("search", part="snippet", q=q, type="video", maxResults=8, relevanceLanguage="es", regionCode="AR")
            ids = [it["id"]["videoId"] for it in j.get("items", []) if it.get("id", {}).get("videoId")]
            if not ids:
                continue
            d = _yt("videos", part="snippet,contentDetails", id=",".join(ids))
            for v in d.get("items", []):
                dur = _dur(v.get("contentDetails", {}).get("duration"))
                if v["id"] == _vid(s_["url"]) or dur < 90 or any(x[0] == v["id"] for x in cands):
                    continue      # el original es más largo que el recorte
                tit = norm(v.get("snippet", {}).get("title", ""))
                cands.append((v["id"], dur, 1 if apellido and apellido in tit else 0))
        except Exception as e:
            log("Archivo: búsqueda del original falló (%s)" % str(e)[:100])
    cands.sort(key=lambda x: -x[2])
    for vid, dur, _ in cands[:4]:
        try:
            r, _ = ia.video_json(c, "https://www.youtube.com/watch?v=" + vid,
                                 PEDIDO_UBICAR % {"quien": info.get("quien") or nombre, "dice": (info.get("dice") or "")[:300]},
                                 hasta_seg=min(dur, 3600))
            if isinstance(r, dict) and r.get("esta") and r.get("t") is not None:
                log("🔎 Original encontrado para %s: %s (segundo %s)" % (s_["url"], vid, r.get("t")))
                return "https://www.youtube.com/watch?v=" + vid, r
        except Exception as e:
            log("Archivo: no pude revisar el candidato %s (%s)" % (vid, str(e)[:100]))
    log("Archivo: no encontré el original de %s; se corta del recorte" % s_["url"])
    return None, info


def semillas(c=None):
    """Los videos que marcó el dueño como meme: la IA encuentra el momento exacto y entran APROBADOS al banco."""
    c = c or cfg()
    ps = personas(c)
    sem = leer_json(SEMILLAS, {"videos": []})
    banco = leer_json(MEMES, {"memes": []})
    hechos = {m.get("semilla") for m in banco["memes"] if m.get("semilla")}
    n = 0
    for s_ in sem.get("videos", []):
        url = s_.get("url", "")
        if not url or url in hechos or s_.get("falla", 0) >= 2:
            continue
        nombre = s_.get("quien") or _nombre(ps.get(s_.get("persona"), s_.get("persona", "")))
        try:
            if s_.get("buscar_original") and not s_.get("original_buscado"):
                orig, r = buscar_original(c, s_, nombre)
                s_["original_buscado"] = iso()
                info = s_.get("corto_info") or {}
                base = orig or ("https://www.youtube.com/watch?v=" + _vid(url))
                t = int(float((r or {}).get("t") or 0)) if orig else None
                if t is not None:     # sin original, el momento se ubica en el recorte mismo (sigue abajo)
                    banco["memes"].append({"persona": s_.get("persona"), "quien": info.get("quien") or nombre,
                                           "tipo": info.get("tipo", ""), "dice": info.get("dice", ""), "que_pasa": info.get("donde", ""),
                                           "por_que": info.get("por_que_da_gracia", ""), "fuerza": 5, "t": t,
                                           "dur": (r or {}).get("dur") or 6, "url": "%s&t=%ds" % (base, t), "fecha": info.get("cuando", ""),
                                           "semilla": url, "recorte": url, "origen": "dueño", "aprobado": True, "uso": s_.get("uso", "")})
                    n += 1
                    log("😂 Meme del dueño (desde el original): %s · %s" % (nombre, base))
                    continue
            # 14/12 (dueño): son videos completos: la IA los mira ENTEROS y marca el segundo exacto de cada furcio
            url_ver = "https://www.youtube.com/watch?v=" + _vid(url) if _vid(url) else url   # los shorts, en formato watch
            f, _ = ia.video_json(c, url_ver, PEDIDO_SEMILLA % {"nombre": nombre, "nota": s_.get("nota", "")})
            for m in (f or {}).get("memes") or []:
                t = int(float(m.get("t") or 0))
                banco["memes"].append({"persona": s_.get("persona"), "quien": nombre, "tipo": m.get("tipo", ""),
                                       "dice": m.get("dice", ""), "que_pasa": m.get("que_pasa", ""),
                                       "por_que": m.get("por_que_da_gracia", ""), "receta": (f or {}).get("receta", ""),
                                       "fuerza": 5, "t": t, "dur": m.get("dur"), "url": "%s&t=%ds" % (url_ver, t),
                                       "semilla": url, "origen": "dueño", "aprobado": True,
                                       "uso": s_.get("uso", "")})   # 14/12: frases comodín (ej. Perón) dicen cuándo usarlas
                n += 1
            log("😂 Meme del dueño: %s · %s" % (nombre, url))
        except Exception as e:
            s_["falla"] = s_.get("falla", 0) + 1
            log("Archivo: no pude mirar el meme %s (%s)" % (url, str(e)[:120]))
    guardar_json(MEMES, banco)
    guardar_json(SEMILLAS, sem)
    return n


MEMES_VIDEO = os.path.join(BASE, "memes_video")
MEMES_VIDEO_IDX = os.path.join(MEMES_VIDEO, "indice.json")


def _clave_meme(m):
    return re.sub(r"[^A-Za-z0-9_-]+", "-", "%s-%s" % (m.get("persona", ""), m.get("url", "").split("v=")[-1]))[:80]


def cortar_memes(c=None, tope=4):
    """EN LA NOTEBOOK (YouTube no deja bajar desde GitHub): corta SOLO los segundos de cada meme aprobado, con audio y
    video, y los deja listos en datos/archivo/memes_video/. El índice es propio de la notebook (no pisa memes.json).
    Devuelve las rutas a subir."""
    from vl import clips
    import subprocess
    c = c or cfg()
    idx = leer_json(MEMES_VIDEO_IDX, {})
    os.makedirs(MEMES_VIDEO, exist_ok=True)
    archivos = []
    for m in leer_json(MEMES, {"memes": []})["memes"]:
        if len(archivos) >= tope * 1:
            break
        if m.get("aprobado") is not True or not m.get("url"):
            continue
        k = _clave_meme(m)
        final = os.path.join(MEMES_VIDEO, k + ".mp4")
        if k in idx and os.path.exists(final):
            continue
        if (idx.get(k) or {}).get("fallas", 0) >= 3:
            continue
        t, dur = float(m.get("t") or 0), float(m.get("dur") or 5)
        rango = "*%.1f-%.1f" % (max(0, t - 1.0), t + dur + 1.5)      # un instante antes y la reacción completa
        base = m["url"].split("&t=")[0]
        crudo = os.path.join(MEMES_VIDEO, k + ".crudo.%(ext)s")
        try:
            clips._ytdlp(["-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b[height<=720]/b",
                          "--download-sections", rango, "--merge-output-format", "mp4", "-o", crudo, base], 300)
            hecho = next(iter(glob.glob(os.path.join(MEMES_VIDEO, k + ".crudo.*"))), None)
            if not hecho:
                raise RuntimeError("yt-dlp no dejó archivo")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", hecho, "-vf", "scale=-2:'min(720,ih)'", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "24", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", final],
                           check=True, stdin=subprocess.DEVNULL, timeout=300)
            idx[k] = {"video": os.path.relpath(final, os.path.dirname(DATOS)).replace("\\", "/"), "url": m["url"],
                      "persona": m.get("persona"), "quien": m.get("quien"), "tipo": m.get("tipo"), "dice": m.get("dice", ""),
                      "que_pasa": m.get("que_pasa", ""), "por_que": m.get("por_que", ""), "desde": max(0, t - 1.0),
                      "cortado": iso()}
            archivos.append(final)
            log("✂️ Meme cortado: %s · %s (%s)" % (m.get("quien"), m.get("tipo"), rango))
        except Exception as e:
            if type(e).__name__ == "Bloqueado":
                raise
            idx[k] = {"fallas": (idx.get(k) or {}).get("fallas", 0) + 1, "error": str(e)[:150]}
            log("Meme sin cortar %s: %s" % (k, str(e)[:120]))
        finally:
            for x in glob.glob(os.path.join(MEMES_VIDEO, k + ".crudo.*")):
                os.remove(x)
    guardar_json(MEMES_VIDEO_IDX, idx)
    return archivos + [MEMES_VIDEO_IDX] if archivos else []


def guardar_memes(f, ps):
    """13/12 (dueño): muchos memes salen de la TV. Banco de momentos cortos (tentadas, furcios, gestos) de cada opositor,
    para usarlos como reacción en el episodio. Quedan para que el dueño los apruebe antes de usarlos."""
    banco = leer_json(MEMES, {"memes": []})
    ya = {m.get("url") for m in banco["memes"]}
    n = 0
    for m in f.get("memes") or []:
        if not isinstance(m, dict) or m.get("persona") not in ps:
            continue
        if isinstance(ps[m["persona"]], dict) and ps[m["persona"]].get("propio"):
            continue          # 15/12: nunca memes de nuestro lado
        try:
            t = int(float(m.get("t") or 0))
        except Exception:
            continue
        url = "%s&t=%ds" % (f["url"], t)
        if url in ya:
            continue
        try:
            if float(m.get("fuerza") or 0) < FUERZA_MIN_MEME:
                continue
        except Exception:
            continue
        banco["memes"].append({"persona": m["persona"], "quien": _nombre(ps[m["persona"]]), "tipo": m.get("tipo", ""),
                               "que_pasa": m.get("que_pasa", ""), "por_que": m.get("por_que_da_gracia", ""), "fuerza": m.get("fuerza"),
                               "t": t, "dur": m.get("dur"), "url": url, "fuente": f.get("canal", ""), "fecha": f.get("fecha", ""),
                               "aprobado": None})
        ya.add(url); n += 1
    if n:
        guardar_json(MEMES, banco)
    return n


def guardar_dichos(f, ps):
    """Cada dicho a la hemeroteca común (mismo formato que ya usa el sistema) y al índice de su persona."""
    from .biblioteca import guardar_dicho
    n = 0
    for i, d in enumerate(f.get("dichos") or []):
        if not isinstance(d, dict) or not d.get("texto") or d.get("persona") not in ps:
            continue
        try:
            t = int(float(d.get("t") or 0))
        except Exception:
            t = 0
        dicho = {"texto": d["texto"], "quien": _nombre(ps[d["persona"]]), "persona": d["persona"], "tema": d.get("tema", ""),
                 "tipo": d.get("tipo", ""), "dato": d.get("dato", ""), "por_que": d.get("por_que_sirve", ""),
                 "fuerza": d.get("fuerza"), "se_ve": d.get("se_ve"), "minuto": "%d:%02d" % (t // 60, t % 60), "t": t,
                 "dur": d.get("dur"), "fuente": f.get("canal", ""), "programa": f.get("contexto", ""), "fecha": f.get("fecha", ""),
                 "url": "%s&t=%ds" % (f["url"], t), "bando": "opositor", "origen": "archivo"}
        guardar_dicho(dicho, "a-%s-%d" % (f["id"], i))
        idx = os.path.join(PERSONAS, d["persona"] + ".json")
        p = leer_json(idx, {"persona": d["persona"], "dichos": []})
        if not any(x.get("url") == dicho["url"] for x in p["dichos"]):
            p["dichos"].append(dicho)
            os.makedirs(PERSONAS, exist_ok=True)
            guardar_json(idx, p)
            n += 1
    return n


def tanda(c=None, n=None):
    c = c or cfg()
    o = conf(c)
    pend = pendientes()[: int(n or os.environ.get("VL_ARCHIVO_VIDEOS") or o["videos_por_tanda"])]
    fallas = leer_json(FALLAS, {})
    total = 0
    for v in pend:
        try:
            k = mirar(v, c)
            total += k
            log("🗂️ Archivo: %s · %s (%s) · %d dichos" % (v["persona"], v.get("titulo", "")[:60], v.get("fecha", ""), k))
        except Exception as e:
            fallas[v["id"]] = fallas.get(v["id"], 0) + 1
            log("Archivo: no pude mirar %s: %s" % (v["id"], str(e)[:160]))
            if "cupo" in str(e).lower() or "quota" in str(e).lower() or "429" in str(e):
                break
    guardar_json(FALLAS, fallas)
    return total


# ---------------------------------------------------------------- 4. consultar
def promesas_cumplidas(tema, tope=4):
    """15/12 (dueño): cuando la noticia es positiva, lo que Milei PROMETIÓ sobre ese tema (para "lo dijo y lo hizo")."""
    return [d for d in contrastes("javier-milei", tema, tope * 2) if d.get("tipo") in ("promesa", "prediccion", "definicion")][:tope]


def contrastes(persona, tema, tope=8):
    """Lo que dijo esa persona antes sobre ese tema, del más útil al menos útil (para el guion y la selección)."""
    p = leer_json(os.path.join(PERSONAS, persona + ".json"), {"dichos": []})
    palabras = {w for w in re.findall(r"[a-z0-9áéíóúñ]{4,}", norm(tema))}

    def nota(d):
        texto = norm("%s %s %s %s" % (d.get("texto", ""), d.get("tema", ""), d.get("dato", ""), d.get("por_que", "")))
        coincide = sum(1 for w in palabras if w in texto)
        return coincide * 3 + float(d.get("fuerza") or 0) + (1 if d.get("se_ve") else 0) + (1 if d.get("tipo") in ("promesa", "prediccion") else 0)
    out = sorted(p["dichos"], key=nota, reverse=True)
    return [d for d in out if not palabras or nota(d) >= 3][:tope]


def estado(c=None):
    c = c or cfg()
    cola = leer_json(COLA, {"videos": [], "hechas": []})
    vistos = len(glob.glob(os.path.join(VIDEOS, "*.json")))
    print("Archivo: %d videos en la cola · %d mirados · %d búsquedas hechas · %d memes en el banco" % (
        len(cola.get("videos", [])), vistos, len(cola.get("hechas", [])), len(leer_json(MEMES, {"memes": []})["memes"])))
    for pid in personas(c):
        p = leer_json(os.path.join(PERSONAS, pid + ".json"), {"dichos": []})
        en_cola = sum(1 for v in cola.get("videos", []) if v["persona"] == pid)
        mejores = sorted(p["dichos"], key=lambda d: -float(d.get("fuerza") or 0))[:1]
        print("  %-22s %3d dichos · %3d videos en cola%s" % (pid, len(p["dichos"]), en_cola,
              (" · mejor: \"%s\" (%s)" % (mejores[0]["texto"][:70], mejores[0].get("fecha", ""))) if mejores else ""))


def main():
    arg = sys.argv[1:] or ["auto"]
    c = cfg()
    if arg[0] == "buscar":
        buscar(c)
    elif arg[0] == "mirar":
        tanda(c)
    elif arg[0] == "estado":
        estado(c)
    elif arg[0] == "memes":
        semillas(c)
    elif arg[0] == "auto":
        semillas(c)          # 14/12: los memes que marcó el dueño van primero (son la vara de los automáticos)
        if len(pendientes()) < conf(c)["videos_por_tanda"] * 2:
            buscar(c)
        tanda(c)
        estado(c)
    else:
        for d in contrastes(arg[0], " ".join(arg[1:])):
            print("- %s · %s · %s\n  \"%s\"\n  %s" % (d.get("fecha"), d.get("tipo"), d.get("url"), d.get("texto"), d.get("por_que")))


if __name__ == "__main__":
    main()
