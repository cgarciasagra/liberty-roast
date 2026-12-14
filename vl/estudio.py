# -*- coding: utf-8 -*-
"""
ESTUDIO DE MERCADO · qué les funciona a los referentes (de los dos bandos) y qué INDIGNA en sus comentarios
===========================================================================================================
Corre solo una vez por día (dentro del radar) y deja datos/estudio.json. Fuentes, todas gratis y oficiales:
- YouTube (feed público): vistas y likes de los últimos videos de cada canal de config.json → termometro y estudio.youtube.
  Se marcan los videos que rindieron mucho más que el promedio de SU canal (así no gana el más famoso, gana el tema).
- YouTube Data API (opcional, secret YOUTUBE_API_KEY): cantidad de comentarios y los comentarios más votados
  de esos videos → índice de indignación y las palabras que usa la gente.
- Instagram (Business Discovery, con el token de Meta que ya está): likes y comentarios de cuentas públicas
  de config.json → estudio.instagram. Mucho comentario por cada like = polémica.
La IA resume: temas que funcionan, ganchos, qué indigna a cada bando y cómo usarlo A FAVOR de nuestros temas.
El guion lo recibe como PISTA (nunca como fuente de datos ni para copiar); los resultados propios mandan.
"""
import os, re, json, statistics
import xml.etree.ElementTree as ET
import requests
from .comun import DATOS, cfg, leer_json, guardar_json, ahora, iso, desde_iso, log, norm
from . import noticias, termometro

ARCHIVO = DATOS + "/estudio.json"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "media": "http://search.yahoo.com/mrss/"}
YT_API = "https://www.googleapis.com/youtube/v3/"

TXT = {
    "es": {
        "sistema": "Sos analista de audiencias de redes sociales para una página de humor político argentina. "
                   "Analizás qué contenido de otros canales (a favor y en contra del gobierno) rindió por encima de lo normal "
                   "y qué indigna a la gente en los comentarios. No inventes nada que no esté en los datos. "
                   "Tus conclusiones se usan para ELEGIR TEMAS Y GANCHOS; el contenido final siempre se basa en hechos verificados "
                   "de los diarios, sin insultos a personas ni grupos y sin mentiras. Respondés solo JSON.",
        "pedido": "Estos son los videos y publicaciones que rindieron MUCHO MÁS que el promedio de su propio canal en los últimos días "
                  "(en vistas o en comentarios: 'x_debate' = cuántas veces más comentarios por vista que lo normal de ese canal), "
                  "con sus comentarios más votados y, en algunos, lo que realmente se dice en el video (lo miró la IA). 'bando' dice si el canal es afín a nuestra página (a favor del gobierno) "
                  "u opositor. 'x_promedio' = cuántas veces superó a su promedio. 'polemica' = comentarios por cada like (más alto = más debate).\n\n%s\n\n"
                  "Devolvé este JSON (en español rioplatense, frases cortas y concretas):\n"
                  '{"temas_que_funcionan":[{"tema":"...","bando":"afines|opositores|ambos","por_que":"..."}],'
                  '"ganchos_que_funcionan":["patrón de título o arranque que se repite en lo exitoso"],'
                  '"indignacion":[{"tema":"...","nivel":1-10,"quien_se_enoja":"afines|opositores","que_los_enoja":"...","palabras_del_publico":["frases cortas que usa la gente"]}],'
                  '"como_usarlo":["3 a 6 ideas concretas para que NUESTRA página genere más comentarios con estos temas, siempre con datos reales"],'
                  '"evitar":["lo que no conviene (temas quemados, cosas que generan rechazo hasta en los afines)"],'
                  '"por_formato":{"corto":{"ganchos":["..."],"chicanas":["..."],"que_genera_comentarios":["..."]},'
                  '"largo":{"ganchos":["..."],"chicanas":["..."],"que_genera_comentarios":["..."]},'
                  '"placa":{"ganchos":["..."],"chicanas":["..."],"que_genera_comentarios":["..."]}}}\n'
                  "'formato' de cada pieza: corto = Short o Reel, largo = video largo de YouTube, placa = imagen. En por_formato "
                  "separá lo que funcionó en CADA formato (lo que pega en un Short no es lo mismo que en un video largo); poné un "
                  "formato solo si hay piezas de ese formato en los datos.",
        "bloque": "LO QUE ESTÁ FUNCIONANDO EN OTROS CANALES (estudio del %s; es una PISTA para elegir ángulo y gancho, "
                  "NO es fuente de datos; nunca copies títulos ni frases; si algo no se puede respaldar con la noticia, no lo uses):",
        "temas": "- Temas que rinden", "ganchos": "- Ganchos que rinden", "indig": "- Lo que más indigna (genera comentarios)",
        "usar": "- Cómo usarlo a nuestro favor", "evitar": "- Evitar",
        "conv": "- Temas que EXPLOTAN A LA VEZ en varios canales de referencia (si la noticia toca uno, usalo de gancho)",
        "rasgos": "- Rasgos de título MEDIDOS en %d videos de los referentes (vistas contra el promedio de su propio canal)",
        "mas": "rinde %.0f%% más", "menos": "rinde %.0f%% menos",
    },
    "en": {
        "sistema": "You are a social media audience analyst for an American politics humor page run from Argentina. "
                   "You analyze which content from other channels (both pro-Trump and Democrat-leaning) performed far above normal "
                   "and what makes people angry in the comments. Never invent anything not in the data. "
                   "Your conclusions are used to PICK TOPICS AND HOOKS; the final content is always based on verified news facts, "
                   "with no insults to people or groups and no lies. Reply with JSON only.",
        "pedido": "These are videos and posts that performed FAR above their own channel's average in recent days (in views or in comments: "
                  "'x_debate' = how many times more comments per view than that channel's normal), with their "
                  "most-liked comments when available and, for some, what is actually said in the video (our AI watched it). 'bando' says whether the channel is friendly to our page (afines = right/pro-Trump) "
                  "or opposition (opositores = left/Democrat). 'x_promedio' = how many times it beat its own average. "
                  "'polemica' = comments per like (higher = more debate).\n\n%s\n\n"
                  "Return this JSON (in Spanish, so the page owner can read it; short, concrete sentences):\n"
                  '{"temas_que_funcionan":[{"tema":"...","bando":"afines|opositores|ambos","por_que":"..."}],'
                  '"ganchos_que_funcionan":["title or opening pattern repeated among the winners"],'
                  '"indignacion":[{"tema":"...","nivel":1-10,"quien_se_enoja":"afines|opositores","que_los_enoja":"...","palabras_del_publico":["short phrases people use, in English"]}],'
                  '"como_usarlo":["3 to 6 concrete ideas for OUR page to get more comments with these topics, always with real facts"],'
                  '"evitar":["what to avoid (burnt-out topics, things that turn off even friendly viewers)"],'
                  '"por_formato":{"corto":{"ganchos":["..."],"chicanas":["..."],"que_genera_comentarios":["..."]},'
                  '"largo":{"ganchos":["..."],"chicanas":["..."],"que_genera_comentarios":["..."]},'
                  '"placa":{"ganchos":["..."],"chicanas":["..."],"que_genera_comentarios":["..."]}}}\n'
                  "Each piece's 'formato': corto = Short or Reel, largo = long YouTube video, placa = image post. In por_formato "
                  "separate what worked in EACH format (what hits in a Short is not what hits in a long video); include a format "
                  "only if there are pieces of it in the data.",
        "bloque": "WHAT IS WORKING ON OTHER CHANNELS (study from %s; a HINT for choosing the angle and hook, NOT a data source; "
                  "never copy titles or phrases; if the news doesn't back something, don't use it):",
        "temas": "- Topics that perform", "ganchos": "- Hooks that perform", "indig": "- What angers people most (drives comments)",
        "usar": "- How to use it in our favor", "evitar": "- Avoid",
        "conv": "- Topics BLOWING UP AT THE SAME TIME on several reference channels (if the story touches one, hook with it)",
        "rasgos": "- Title traits MEASURED on %d reference videos (views vs. each channel's own median)",
        "mas": "performs %.0f%% better", "menos": "performs %.0f%% worse",
    },
}


# Por defecto (si config.json no trae "estudio"). Se pueden cambiar desde config.json → estudio.
DEFECTO = {
    "es": {"idioma": "es", "cada_horas": 20,
           "youtube": {"afines": {"LN+ (Majul)": "@lanacionmas", "Radio Mitre": "@radiomitre"}, "opositores": {"Futurock": "@FuturockFM"}},
           "instagram": {"afines": ["luis_majul", "vialejonatan", "lanacionmas"],
                         "opositores": ["pedrorosemblat", "c5n"]}},
    "en": {"idioma": "en", "cada_horas": 20,
           "youtube": {"afines": {"Megyn Kelly": "@MegynKelly", "Tucker Carlson": "@TuckerCarlson"},
                       "opositores": {"MeidasTouch": "@MeidasTouch", "Brian Tyler Cohen": "@briantylercohen",
                                      "The Young Turks": "@TheYoungTurks", "The Daily Show": "@TheDailyShow"}},
           "instagram": {"afines": ["foxnews", "megynkelly", "tuckercarlson", "whitehouse"],
                         "opositores": ["cnn", "meidastouch", "briantylercohen", "gavinnewsom"]}},
}


def _conf(c):
    if c.get("estudio"):
        return c["estudio"]
    from fx import canal     # los referentes por defecto dependen del PAÍS del canal (us = EE.UU.), no de la marca
    return DEFECTO["en" if canal.pais(c) == "us" else "es"]


def _idioma(c):
    from fx import canal
    return (c.get("estudio") or {}).get("idioma") or canal.idioma(c)


def leer():
    return leer_json(ARCHIVO, {})


# ---------------------------------------------------------------- filtro político (13/12, dueño)
# El estudio tomaba CUALQUIER video que superara el promedio de su canal: así entraron Marta Fort, el Clan Puccio,
# el chori más largo y The Office como "lo que funciona". De cada referente se aprende SOLO de lo político.
def _rx(palabras):
    return re.compile(r"\b(" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in palabras) + r")\b")


# Fuertes: con una alcanza (nombres propios, partidos, causas, organismos, economía). Una frase va entre | |.
_FUERTES = _rx([w.strip() for w in """
milei|karina|adorni|caputo|bullrich|pettovello|sturzenegger|petri|francos|santilli|espert|lemoine|villarruel|menem|
cristina|kirchner|kirchnerismo|kirchnerista|kirchneristas|kicillof|massa|alberto fernandez|maximo kirchner|grabois|moyano|bregman|
macri|larreta|lousteau|schiaretti|llaryora|pullaro|kueider|insaurralde|mayra mendoza|quintela|
peronismo|peronista|peronistas|libertario|libertarios|libertaria|la libertad avanza|casta|oposicion|oficialismo|kukas|kuka|zurdos|
militancia|militantes|militante|pauta|periodismo|periodista|periodistas|bonaerense|
duggan|feinmann|majul|trebucq|viale|cristina perez|laje|rial|navarro|rosemblat|novaresio|di marco|lanata|

diputado|diputada|diputados|senado|senador|senadora|congreso|legislatura|gobernador|gobernadora|intendente|
jefe de gabinete|vocero|eleccion|elecciones|electoral|boleta|candidato|candidata|
cgt|cta|ate|uom|camioneros|gremio|gremios|sindicato|sindical|piqueteros|planes sociales|
inflacion|indec|dolar|riesgo pais|fmi|deuda|bonos|reservas|bcra|banco central|presupuesto|motosierra|
jubilados|jubilacion|jubilaciones|pami|anses|subsidios|impuestos|retenciones|salarios|pobreza|desempleo|
fiscal|fiscalia|juez|jueza|condena|condenada|tobillera|hotesur|vialidad|cuadernos|corrupcion|coimas|dnu|decreto|veto|
universidades|docentes|pruebas aprender|ministerio de|fuerzas armadas|defensa nacional|geopolitica|militar
""".replace("\n", "").split("|") if w.strip()])
# Débiles: hacen falta dos, y ninguna palabra de deporte o espectáculo ("el presidente entregó la copa" no es política).
_DEBILES = _rx("presidente presidenta gobierno ministro ministra policia marcha protesta paro ley reforma ajuste".split())
_NO_POLITICA = _rx([w.strip() for w in """
futbol|futbolista|river|boca|torneo|copa|final del|polo|hinchas|estadio|seleccion|mundial|gol|
show|recital|banda|cantante|festival|actor|actriz|serie|pelicula|novela|reality|gran hermano|bailando|
gastronomia|receta|chef|moda|horoscopo|influencer|tiktoker|streamer
""".replace("\n", "").split("|") if w.strip()])


def es_politico(v):
    """True si el video o el posteo trata de política, economía o justicia (solo con el título y la descripción).
    Una palabra fuerte alcanza; si solo hay palabras débiles hacen falta dos y nada de deporte ni espectáculos."""
    texto = norm(" ".join(str(v.get(k) or "") for k in ("titulo", "descripcion", "caption")))
    if _FUERTES.search(texto):
        return True
    return len(set(_DEBILES.findall(texto))) >= 2 and not _NO_POLITICA.search(texto)


# ---------------------------------------------------------------- YouTube
def _feed(cid):
    r = requests.get(termometro.YT_RSS % cid, headers=noticias.UA, timeout=25)
    r.raise_for_status()
    out = []
    for e in ET.fromstring(r.content).findall("a:entry", NS):
        g = e.find("media:group", NS)
        st = g.find("media:community/media:statistics", NS) if g is not None else None
        rt = g.find("media:community/media:starRating", NS) if g is not None else None
        ln = e.find("a:link", NS)
        href = ln.get("href", "") if ln is not None else ""
        out.append({"id": e.findtext("yt:videoId", namespaces=NS), "titulo": (e.findtext("a:title", namespaces=NS) or "").strip(),
                    # 13/12 (dueño: cada red y formato aprende lo suyo): un Short y un video largo no se estudian igual
                    "formato": "corto" if "/shorts/" in href else "largo",
                    "fecha": e.findtext("a:published", namespaces=NS) or "",
                    "vistas": int(st.get("views", 0)) if st is not None else 0,
                    "likes": int(rt.get("count", 0)) if rt is not None else 0})
    return out


def _canales(c):
    """{nombre: (ref, bando)} de termometro + estudio.youtube."""
    out = {}
    for bando in ("afines", "opositores"):
        for n, ref in (c.get("termometro", {}).get(bando) or {}).items():
            out[n] = (ref, bando)
        for n, ref in (_conf(c).get("youtube", {}).get(bando) or {}).items():
            out[n] = (ref, bando)
    return out


def youtube(c, estado, todos=None):
    cache = leer_json(DATOS + "/estudio_canales.json", {})
    destacados = []
    for nombre, (ref, bando) in _canales(c).items():
        try:
            vids = _feed(termometro._id_canal(ref, cache))
        except Exception as e:
            estado[nombre] = "✗ " + str(e)[:80]
            continue
        h = ahora()
        maduros = [v for v in vids if v["vistas"] and v["fecha"] and (h - desde_iso(v["fecha"].replace("Z", "+00:00"))).total_seconds() > 12 * 3600]
        if len(maduros) < 4:
            estado[nombre] = "pocos videos"
            continue
        med = statistics.median(v["vistas"] for v in maduros) or 1
        recientes = [v for v in maduros if (h - desde_iso(v["fecha"].replace("Z", "+00:00"))).total_seconds() < 8 * 86400
                     and es_politico(v)]     # 13/12: el promedio del canal se mide con todo, pero se aprende solo de lo político
        n = 0
        if todos is not None:
            todos += [dict(v, canal=nombre, bando=bando, red="youtube", x_promedio=round(v["vistas"] / med, 1),
                           url="https://youtu.be/" + v["id"]) for v in recientes]
        for v in recientes:
            x = v["vistas"] / med
            if x >= 1.8:
                destacados.append(dict(v, canal=nombre, bando=bando, red="youtube", x_promedio=round(x, 1),
                                       url="https://youtu.be/" + v["id"]))
                n += 1
        estado[nombre] = "%d videos, %d destacados" % (len(maduros), n)
    guardar_json(DATOS + "/estudio_canales.json", cache)
    destacados.sort(key=lambda v: -v["x_promedio"])
    return destacados


def comentarios_yt(videos, todos=None, n_videos=16, por_video=30):
    """Con YOUTUBE_API_KEY: cuenta comentarios de TODOS los videos recientes de los referentes y lee los comentarios
    más votados de los que más debate generaron (comentarios cada mil vistas) y de los que más rindieron.
    Gasta ~1 unidad cada 50 videos + 1 por video leído (el cupo gratis es 10.000 por día)."""
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    pool = {v["id"]: v for v in (todos or []) + videos if v.get("id")}
    if not key or not pool:
        return False, []
    ids = list(pool)
    try:
        for i in range(0, len(ids), 50):
            r = requests.get(YT_API + "videos", params={"part": "statistics,contentDetails", "id": ",".join(ids[i:i + 50]), "key": key}, timeout=25).json()
            if r.get("error"):
                log("Estudio: YouTube API:", str(r["error"].get("message"))[:150]); return False, []
            for it in r.get("items", []):
                s = it.get("statistics", {})
                v = pool[it["id"]]
                v["comentarios"] = int(s.get("commentCount", 0))
                v["likes"] = int(s.get("likeCount", v.get("likes") or 0))
                v["vistas"] = int(s.get("viewCount", v.get("vistas") or 0))
                v["polemica"] = round(v["comentarios"] / max(1, v["likes"]), 3)
                v["coment_x_mil"] = round(1000 * v["comentarios"] / max(1, v["vistas"]), 2)
                v["duracion_seg"] = _iso_dur(it.get("contentDetails", {}).get("duration", ""))
    except Exception as e:
        log("Estudio: YouTube API no respondió:", e); return False, []
    con = [v for v in pool.values() if v.get("comentarios")]
    # por canal, el que más debate generó comparado con su propio canal
    por_canal = {}
    for v in con:
        por_canal.setdefault(v["canal"], []).append(v)
    debate = []
    for canal, vs in por_canal.items():
        med = statistics.median([v["coment_x_mil"] for v in vs]) or 0.01
        for v in vs:
            v["x_debate"] = round(v["coment_x_mil"] / med, 1)
        debate += sorted(vs, key=lambda v: -v["x_debate"])[:2]
    debate.sort(key=lambda v: -(v["x_debate"] * min(3.0, v["comentarios"] / 200 + 0.3)))
    elegidos, vistos = [], set()
    for v in debate[:n_videos // 2] + sorted(videos, key=lambda v: -v["x_promedio"]):
        if v["id"] not in vistos and len(elegidos) < n_videos:
            elegidos.append(v); vistos.add(v["id"])
    for v in elegidos:
        try:
            j = requests.get(YT_API + "commentThreads", params={"part": "snippet", "videoId": v["id"], "order": "relevance",
                                                                 "maxResults": por_video, "textFormat": "plainText", "key": key}, timeout=25).json()
            v["top_comentarios"] = [(t["snippet"]["topLevelComment"]["snippet"]["textDisplay"][:220],
                                     t["snippet"]["topLevelComment"]["snippet"].get("likeCount", 0)) for t in j.get("items", [])]
        except Exception:
            v["top_comentarios"] = []
    return True, [v for v in debate[:n_videos // 2] if v not in videos]


def _iso_dur(d):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    dd, h, mi, se = (int(x or 0) for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + se


MIRAR = {
    "es": "Mirá y escuchá este video de %s (canal %s, del lado %s). Decime con precisión qué se dice y qué genera reacción. "
          "Devolvé SOLO JSON: {\"resumen\": \"<2 frases>\", \"momentos\": [{\"minuto\": \"m:ss\", \"quien\": \"...\", "
          "\"frase\": \"<lo que se dice, lo más textual posible>\", \"por_que_pega\": \"<por qué indigna, divierte o genera debate>\"}], "
          "\"tono\": \"<cómo lo cuentan: indignado, burlón, alarmista…>\", \"gancho\": \"<cómo arranca el video en los primeros segundos>\"}. "
          "Máximo 4 momentos, los más fuertes.",
    "en": "Watch and listen to this video from %s (channel %s, %s side). Tell me precisely what is said and what triggers reactions. "
          "Return ONLY JSON (write the values in Spanish, but keep 'frase' in the original English): {\"resumen\": \"<2 sentences>\", "
          "\"momentos\": [{\"minuto\": \"m:ss\", \"quien\": \"...\", \"frase\": \"<what is said, as verbatim as possible>\", "
          "\"por_que_pega\": \"<why it angers, amuses or sparks debate>\"}], \"tono\": \"<how they tell it: outraged, mocking, alarmist…>\", "
          "\"gancho\": \"<how the video opens in the first seconds>\"}. At most 4 moments, the strongest ones.",
}


def mirar_video(v, c):
    """La IA de Google mira el video público de YouTube (sin bajarlo: Google lo lee de YouTube). Gratis hasta 8 h de video por día."""
    # 11/12: con la clave del ESTUDIO (proyecto aparte) el estudio no le saca cupo a los guiones
    key = (os.environ.get("GEMINI_API_KEY_ESTUDIO") or os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key or not v.get("id"):
        return None
    url = "https://www.youtube.com/watch?v=" + v["id"]
    texto = MIRAR[_idioma(c)] % (v.get("titulo", "")[:120], v.get("canal", ""), v.get("bando", ""))
    for modelo in c["ia"]["modelos_gemini"]:
        body = {"contents": [{"role": "user", "parts": [{"fileData": {"fileUri": url}}, {"text": texto}]}],
                "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json", "mediaResolution": "MEDIA_RESOLUTION_LOW"}}
        try:
            r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo, json=body,
                              headers={"x-goog-api-key": key}, timeout=300)
            if r.status_code in (404, 429, 500, 503) or (r.status_code == 400 and "model" in r.text.lower()):
                continue
            r.raise_for_status()
            partes = r.json()["candidates"][0]["content"]["parts"]
            txt = "".join(p.get("text", "") for p in partes if not p.get("thought"))
            txt = re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip()
            j = json.loads(txt)
            j["modelo"] = modelo
            return j
        except Exception as e:
            log("Estudio: no pude mirar %s con %s (%s)" % (v["id"], modelo, str(e)[:150]))
            return None
    return None


def mirar_varios(videos, c, max_videos=4, max_min_total=150):
    """Mira los más jugosos (prioriza debate) sin pasarse del cupo: videos de hasta 25 min y ~2,5 h en total por día."""
    usados, out = 0, []
    for v in videos:
        if len(out) >= max_videos:
            break
        d = v.get("duracion_seg") or 0
        if not d or d > 25 * 60 or usados + d > max_min_total * 60:
            continue
        j = mirar_video(v, c)
        if j:
            v["visto"] = j
            out.append(v)
            usados += d
    if out:
        log("Estudio: la IA miró %d videos (%d min)" % (len(out), usados // 60))
    return out


# ---------------------------------------------------------------- Instagram (Business Discovery)
def instagram(c, estado):
    cuentas = _conf(c).get("instagram") or {}
    if not cuentas:
        return []
    try:
        from . import meta
        tok = meta.token_pagina()
    except Exception as e:
        estado["instagram"] = "✗ sin token de Meta: " + str(e)[:80]
        return []
    ig = c["meta"]["instagram_id"]
    out = []
    for bando in ("afines", "opositores"):
        for user in cuentas.get(bando, []):
            campos = "business_discovery.username(%s){followers_count,media.limit(25){caption,like_count,comments_count,timestamp,media_type,permalink}}" % user
            try:
                from . import meta
                bd = meta.llamar("GET", ig, tok, {"fields": campos}, intentos=1)["business_discovery"]
            except Exception as e:
                estado["@" + user] = "✗ " + str(e)[:80]
                continue
            media = [m for m in bd.get("media", {}).get("data", []) if m.get("like_count") is not None]
            if len(media) < 5:
                estado["@" + user] = "pocos posteos visibles"
                continue
            eng = [m["like_count"] + 3 * m.get("comments_count", 0) for m in media]
            med = statistics.median(eng) or 1
            n = 0
            for m, e in zip(media, eng):
                if (ahora() - desde_iso(m["timestamp"].replace("+0000", "+00:00"))).total_seconds() > 8 * 86400:
                    continue
                x = e / med
                if x >= 1.8 and es_politico({"caption": m.get("caption")}):   # 13/12: nada de deportes ni espectáculos
                    out.append({"red": "instagram", "canal": "@" + user, "bando": bando, "titulo": (m.get("caption") or "")[:220],
                                "likes": m["like_count"], "comentarios": m.get("comments_count", 0),
                                "polemica": round(m.get("comments_count", 0) / max(1, m["like_count"]), 3),
                                "x_promedio": round(x, 1), "url": m.get("permalink", ""), "tipo": m.get("media_type"),
                                "formato": "corto" if m.get("media_type") in ("VIDEO", "REELS") else "placa"})
                    n += 1
            estado["@" + user] = "%d seguidores, %d destacados" % (bd.get("followers_count", 0), n)
    out.sort(key=lambda v: -v["x_promedio"])
    return out


# ---------------------------------------------------------------- rasgos de título (estadística, sin IA)
def _mayus(t):
    l = re.sub(r"[^A-Za-zÁÉÍÓÚÑÜáéíóúñü]", "", t)
    return bool(l) and sum(ch.isupper() for ch in l) / len(l) > 0.7


RASGOS = {
    "es": {
        "nombra a Milei": lambda t: re.search(r"\bmilei\b", t, re.I),
        "pregunta (¿...?)": lambda t: "?" in t,
        "cifra o número": lambda t: re.search(r"\d", t),
        "cita textual entre comillas": lambda t: re.search(r'["“”]', t),
        "emoji o 🚨": lambda t: re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", t),
        "casi todo en MAYÚSCULAS": _mayus,
        "título corto (45 letras o menos)": lambda t: len(t) <= 45,
        "verbo de choque (estalló, destrozó, humilló...)": lambda t: re.search(r"estall|destroz|humill|explot|liquid|aplast|bomba|furi", t, re.I),
        "nombre propio de otra figura": lambda t: re.search(r"\b(kicillof|cristina|cfk|massa|macri|bullrich|caputo|adorni|villarruel|karina|grabois|moyano)\b", t, re.I),
        "nombra a un periodista o figura de medios": lambda t: re.search(r"\b(feinmann|etchecopar|majul|trebucq|rial|viale|fantino|rossi|lanata|tenembaum|navarro|rosemblat|mercuriali|sylvestre|duggan|waldman|canosa|szeta)\b", t, re.I),
        "cruce entre dos (contra, le respondió, vs)": lambda t: re.search(r"\bvs\.?\b|\bcontra\b|cruce|cruz[oó]|le respond|le contest|le dijo|le sacud|le llena", t, re.I),
    },
    "en": {
        "names Trump": lambda t: re.search(r"\btrump\b", t, re.I),
        "question (?)": lambda t: "?" in t,
        "number or figure": lambda t: re.search(r"\d", t),
        "direct quote in quotation marks": lambda t: re.search(r'["“”]', t),
        "emoji": lambda t: re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", t),
        "mostly ALL CAPS": _mayus,
        "short title (45 chars or less)": lambda t: len(t) <= 45,
        "clash verb (destroys, slams, wrecks...)": lambda t: re.search(r"destroy|slam|wreck|obliterat|humiliat|melts? down|epic|torch", t, re.I),
        "names another figure": lambda t: re.search(r"\b(biden|harris|newsom|aoc|obama|pelosi|vance|musk|schumer|mamdani)\b", t, re.I),
        "names a host or pundit": lambda t: re.search(r"\b(tucker|hannity|maddow|rogan|kimmel|colbert|megyn|shapiro|gutfeld|watters|cuomo|tapper|walz|piers)\b", t, re.I),
        "clash between two (vs, fires back, responds)": lambda t: re.search(r"\bvs\.?\b|fires back|responds? to|claps back|confront|spar|clash|goes off on", t, re.I),
    },
}


def rasgos(todos, idioma="es", minimo=8):
    """Qué rasgos de título acompañan a los videos que rinden por encima de SU canal (media geométrica de x_promedio).
    Solo informa diferencias claras (≥20%) y con al menos `minimo` videos de cada lado: es medición, no opinión."""
    vs = [v for v in todos if v.get("x_promedio") and v.get("titulo")]
    if len(vs) < 3 * minimo:
        return {"n": len(vs), "rasgos": []}
    import math
    gm = lambda a: math.exp(sum(math.log(max(v["x_promedio"], 0.01)) for v in a) / len(a))
    out = []
    for nombre, f in RASGOS.get(idioma, RASGOS["es"]).items():
        con = [v for v in vs if f(v["titulo"])]
        sin = [v for v in vs if not f(v["titulo"])]
        if len(con) < minimo or len(sin) < minimo:
            continue
        lift = gm(con) / gm(sin)
        if abs(lift - 1) >= 0.2:
            out.append({"rasgo": nombre, "efecto": round(lift, 2), "con": len(con), "sin": len(sin)})
    out.sort(key=lambda x: -abs(math.log(x["efecto"])))
    return {"n": len(vs), "rasgos": out}


_VACIAS = set("""sobre desde hasta entre porque cuando donde contra todos todas tiene tienen estan estaba fueron hacer
dijo dice para pero esto esta este estos estas como mucho muchos nuevo nueva video vivo shorts completo programa entrevista
noticias hoy that with from this have will your what about after their there they them just were been said says says
video live full show news today""".split())


def convergencias(todos, n=8):
    """Temas que EXPLOTAN A LA VEZ en varios canales de referencia (los dos bandos): la palabra está en videos que superan
    1,5 veces su promedio en al menos 2 canales distintos. Es la señal más fuerte de tema del día (medido el 09/12:
    riesgo país, violencia contra periodistas, Bullrich, Feinmann... coincidían en 3 a 8 canales)."""
    pal = {}
    for v in todos:
        if not v.get("titulo") or not v.get("x_promedio"):
            continue
        for w in set(re.findall(r"[a-zñ]{5,}", norm(v["titulo"]))):
            if w in _VACIAS:
                continue
            d = pal.setdefault(w, {"canales": set(), "top": set(), "xs": []})
            d["canales"].add(v.get("canal")); d["xs"].append(float(v["x_promedio"]))
            if float(v["x_promedio"]) >= 1.5:
                d["top"].add(v.get("canal"))
    out = [{"tema": w, "canales": len(d["top"]), "x": round(sum(d["xs"]) / len(d["xs"]), 1), "quienes": sorted(x for x in d["top"] if x)[:6]}
           for w, d in pal.items() if len(d["top"]) >= 2]
    out.sort(key=lambda x: (-x["canales"], -x["x"]))
    return out[:n]


# ---------------------------------------------------------------- análisis
def _para_ia(items):
    lin = []
    for v in items:
        x = {"red": v["red"], "formato": v.get("formato", ""), "canal": v["canal"], "bando": v["bando"], "titulo": v["titulo"][:200],
             "x_promedio": v["x_promedio"]}
        for k in ("vistas", "likes", "comentarios", "polemica", "coment_x_mil", "x_debate"):
            if v.get(k) is not None:
                x[k] = v[k]
        if v.get("visto"):
            x["lo_que_se_dice_en_el_video"] = v["visto"]
        if v.get("top_comentarios"):
            x["comentarios_mas_votados"] = [t for t, _ in sorted(v["top_comentarios"], key=lambda t: -t[1])[:15]]
        lin.append(json.dumps(x, ensure_ascii=False))
    return "\n".join(lin)


def estudiar(c=None, forzar=False):
    c = c or cfg()
    prev = leer()
    horas = _conf(c).get("cada_horas", 20)
    if not forzar and prev.get("analisis") and prev.get("fecha") and (ahora() - desde_iso(prev["fecha"])).total_seconds() < horas * 3600:
        log("Estudio: todavía está fresco (se hace cada %d h)" % horas); return prev
    estado = {}
    todos = []
    yt = youtube(c, estado, todos)
    con_comentarios, mas_debatidos = comentarios_yt(yt, todos)
    mas_debatidos = [v for v in mas_debatidos if es_politico(v)]
    for v in mas_debatidos:   # videos que no rindieron en vistas pero explotaron en comentarios: también enseñan
        v["x_promedio"] = max(v.get("x_promedio") or 1.0, 1.0)
        yt.append(v)
    ig = instagram(c, estado)
    # mezcla: los mejores de cada red y de cada bando, para que no se lo lleve uno solo
    items = []
    for red in (yt, ig):
        for b in ("afines", "opositores"):
            items += [v for v in red if v["bando"] == b][:8]
    items.sort(key=lambda v: -(v["x_promedio"] * (1 + min(2.0, 20 * (v.get("polemica") or 0))) + (v.get("x_debate") or 0)))
    if con_comentarios and os.environ.get("GEMINI_API_KEY"):
        try:
            mirar_varios([v for v in items if v.get("red") == "youtube"], c)
        except Exception as e:
            log("Estudio: no se pudieron mirar los videos:", str(e)[:150])
    res = {"fecha": iso(), "fuentes": estado, "con_comentarios": con_comentarios,
           "destacados": [{k: v.get(k) for k in ("red", "canal", "bando", "titulo", "x_promedio", "x_debate", "vistas", "likes", "comentarios", "polemica", "url", "visto")}
                          for v in items[:30]]}
    try:
        res["convergencias"] = convergencias(todos)
    except Exception as e:
        log("Estudio: no se pudieron medir las convergencias:", str(e)[:150])
    try:
        res["titulos"] = rasgos(todos, _idioma(c))
    except Exception as e:
        log("Estudio: no se pudieron medir los rasgos de título:", str(e)[:150])
    if items and os.environ.get("GEMINI_API_KEY"):
        from . import guion
        t = TXT[_idioma(c)]
        try:
            from fx import ia as fia
            if fia.claves_estudio():
                r, modelo = fia.llamar(c, [{"text": t["pedido"] % _para_ia(items[:26])}], sistema=t["sistema"], tipo="texto",
                                       temperatura=0.4, solo=fia.claves_estudio())
            else:
                r, modelo = guion._gemini(t["pedido"] % _para_ia(items[:26]), c, sistema=t["sistema"])
            res["analisis"] = r
            res["modelo"] = modelo
        except Exception as e:
            res["error_ia"] = str(e)[:600]
            log("Estudio: la IA no respondió (se reintenta en el próximo radar):", str(e)[:300])
    guardar_json(ARCHIVO, res)
    try:   # cada 3 días: qué portadas se cliquean en el nicho (para las miniaturas de los episodios largos)
        from . import portadas
        portadas.estudiar(c)
    except Exception as e:
        log("Portadas: no se pudo estudiar:", str(e)[:150])
    log("Estudio listo: %d destacados (YouTube %d, Instagram %d)%s" % (len(items), len(yt), len(ig),
                                                                         " con comentarios" if con_comentarios else " (sin YOUTUBE_API_KEY: sin comentarios)"))
    return res


def para_el_guion(e=None, c=None, formato=None):
    """Bloque para la IA del guion y de las placas: lo que funciona afuera (referentes) + lo que dice nuestro propio público.
    formato (13/12): 'corto' (reels), 'largo' (episodio) o 'placa': suma lo que funcionó en ESE formato."""
    afuera = _para_el_guion(e, c, formato)
    try:
        from . import pulso
        propio = pulso.para_el_guion() if _idioma(c or cfg()) == "es" else ""
    except Exception as ex:
        log("Pulso: %s" % str(ex)[:100]); propio = ""
    return "\n\n".join(x for x in (afuera, propio) if x)


def _para_el_guion(e=None, c=None, formato=None):
    """Pista de lo que funciona afuera (solo si tiene menos de 4 días)."""
    e = e if e is not None else leer()
    a = e.get("analisis") or {}
    if not a or (ahora() - desde_iso(e["fecha"])).total_seconds() > 4 * 86400:
        return ""
    idi = _idioma(c or cfg())
    t = TXT[idi]
    lin = [t["bloque"] % e["fecha"][:10]]
    pf = ((a.get("por_formato") or {}).get(formato) or {}) if formato else {}
    if pf:      # 13/12: lo de ESTE formato va primero (lo que pega en un Short no es lo de un video largo)
        nom = {"corto": ("Shorts y Reels", "Shorts and Reels"), "largo": ("videos largos", "long videos"),
               "placa": ("placas", "image posts")}.get(formato, (formato, formato))[0 if idi == "es" else 1]
        for k, et in (("ganchos", ("Ganchos", "Hooks")), ("chicanas", ("Chicanas", "Jabs")),
                      ("que_genera_comentarios", ("Lo que genera comentarios", "What drives comments"))):
            if pf.get(k):
                lin.append("- %s %s %s: %s" % (et[0 if idi == "es" else 1], "que rinden en" if idi == "es" else "that work in", nom,
                                               " | ".join(str(x) for x in pf[k][:5])))
    if a.get("temas_que_funcionan"):
        lin.append(t["temas"] + ": " + " | ".join("%s (%s)" % (x.get("tema", ""), x.get("por_que", "")) for x in a["temas_que_funcionan"][:6]))
    if a.get("ganchos_que_funcionan"):
        lin.append(t["ganchos"] + ": " + " | ".join(a["ganchos_que_funcionan"][:5]))
    if a.get("indignacion"):
        lin.append(t["indig"] + ": " + " | ".join("%s → %s (%s/10)" % (x.get("tema", ""), x.get("que_los_enoja", ""), x.get("nivel", "?"))
                                                  for x in sorted(a["indignacion"], key=lambda x: -float(x.get("nivel") or 0))[:5]))
    if a.get("como_usarlo"):
        lin.append(t["usar"] + ": " + " | ".join(a["como_usarlo"][:5]))
    if a.get("evitar"):
        lin.append(t["evitar"] + ": " + " | ".join(a["evitar"][:4]))
    cv = e.get("convergencias") or []
    if cv:
        lin.append(t["conv"] + ": " + ", ".join("%s (%d canales)" % (x["tema"], x["canales"]) for x in cv[:8]))
    r = e.get("titulos") or {}
    if r.get("rasgos"):
        lin.append((t["rasgos"] % r["n"]) + ": " + " | ".join(
            "%s → %s" % (x["rasgo"], (t["mas"] if x["efecto"] > 1 else t["menos"]) % (abs(x["efecto"] - 1) * 100))
            for x in r["rasgos"][:6]))
    return "\n".join(lin)


def calor(texto, e=None):
    """0 a 1: cuánto se parece una noticia a los temas que más rinden/indignan afuera (suma al puntaje del radar)."""
    e = e if e is not None else leer()
    a = e.get("analisis") or {}
    if not a or not e.get("fecha") or (ahora() - desde_iso(e["fecha"])).total_seconds() > 4 * 86400:
        return 0.0
    pal = set(termometro.palabras(texto))
    best = 0.0
    temas = [(x.get("tema", ""), 0.7) for x in a.get("temas_que_funcionan", [])]
    temas += [(x.get("tema", "") + " " + x.get("que_los_enoja", ""), min(1.0, float(x.get("nivel") or 5) / 10)) for x in a.get("indignacion", [])]
    for tema, peso in temas:
        tp = set(termometro.palabras(tema))
        if tp:
            best = max(best, peso * len(pal & tp) / min(len(tp), 4))
    return round(min(1.0, best), 3)


if __name__ == "__main__":
    estudiar(forzar=os.environ.get("VL_FORZAR") == "1" or "forzar" in os.sys.argv)
