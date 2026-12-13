# -*- coding: utf-8 -*-
"""
VIDEO LARGO · episodio horizontal de 8 a 12 minutos para YouTube (y Facebook)
===========================================================================
Es el formato que más paga: el Short deja centavos por cada mil vistas y el video largo, dólares.
Un episodio = las mejores noticias del día en cuenta regresiva (la mejor al final), armado para retener:
  - apertura en frío: arranca con el momento más fuerte del episodio, sin resolverlo, y promete el desenlace;
  - menú de lo que viene (crea preguntas abiertas que la gente quiere ver cerradas);
  - cada historia es un capítulo: qué pasó (claro), contexto, cita textual, dato, remates, y un PUENTE al siguiente;
  - cada 60 a 90 segundos una nueva promesa ("en un minuto te muestro el número que no quieren que veas");
  - algo nuevo en pantalla cada pocos segundos (el motor mueve la cámara y resalta las palabras al hablar);
  - capítulos con marcas de tiempo en la descripción, miniatura propia y título con nombre propio.
Material: el texto completo de las notas (no solo el titular), lo que dijeron en radios y podcasts
(como CITA textual, sin usar su audio: así no hay reclamos de derechos), y lo que indigna afuera (estudio).
Todo pasa por el mismo verificador de los reels: sin datos inventados y citas textuales.
Se guarda en datos/largos.json (no toca estado.json: corre en paralelo con el resto sin pisarlo).
config.json → "largo": {"activo": true, "dias": [0, 2, 4], ...}   (0 = lunes)
"""
import hashlib
import os, re, sys, json, html, time, random, datetime, subprocess
import requests
from .comun import (MOTOR, RAIZ, SALIDA, DATOS, NOTICIAS, cfg, leer_estado, leer_json, guardar_json, ahora, iso, desde_iso,
                    norm, slug, duracion, log)
from . import guion, estudio

LARGOS = os.path.join(DATOS, "largos.json")
OBJ = {"activo": False, "dias": [0, 2, 4], "hora_publicacion": "13:00", "palabras": [1250, 1750], "historias": 5, "candidatas": 9, "fps": 25,
       "facebook": True, "youtube": True}

TXT = {
"en": {
 "sistema_extra": """
THIS TIME YOU WRITE A LONG EPISODE (8 to 12 minutes, horizontal, for YouTube), not a reel.
The voice is a sharp, funny podcast host roasting the day's news. Same rules above: real facts only, verbatim quotes only.
RETENTION IS EVERYTHING (YouTube pays per minute watched):
- COLD OPEN (first 4 to 6 beats, ~30 seconds): open with the single most outrageous moment of the WHOLE episode (it belongs to the
  LAST story), name the person in the first sentence, but DON'T resolve it. Promise the payoff: "stick around, it gets worse".
- Then a 'lista' beat with the menu of what's coming (3 to 5 teasers of 3 to 5 words, curiosity, no spoilers).
- Then a countdown of the stories, from the weakest to the strongest (the best one LAST). Each story is a chapter:
  'titular' (what happened, crystal clear) → context → 'cita' (verbatim) and/or 'dato'/'comparacion' if there are numbers →
  2 or 3 roasts ('ironia' with a stamp) → a BRIDGE beat that teases the next story ("But that's nothing compared to what Newsom did…").
- Every 60 to 90 seconds plant a new open loop ("In a minute I'll show you the number they buried").
- Around the middle, ONE natural line inviting new viewers to subscribe ("If you're new here: we roast the news every day, subscribe").
  Never ask for likes, shares or comments.
- Never two consecutive beats with the same visual. Each beat 1 to 3 short sentences (12 to 40 words).
- Never say "in conclusion", "to sum up", "that's all for today" (people leave). End with the #1 payoff and the final 'pregunta'.
- Use the FULL TEXT of the stories: details, names, numbers and quotes make long videos interesting. Never pad or repeat.
- REAL FACES HOLD VIEWERS: people stay to watch the faces of the politicians and pundits being roasted. EVERY block except
  'dato', 'comparacion' and 'lista' MUST carry "imagen" (from IMAGES AVAILABLE) or "buscar_imagen" with the REAL NAME of the person
  being talked about at that moment (or a famous US place). Change the photo as the conversation moves from one person to another.""",
 "pedido": """Write today's EPISODE. Pick the %d best stories below (the ones that will make people react the most) and order them as a countdown.
LENGTH (very important, YouTube only pays mid-roll ads from 8 minutes): between %d and %d spoken words in total (all 'voz' together).
To get there: the cold open chapter has 6 to 8 blocks; EACH story chapter has %d to %d blocks; EVERY 'voz' has 18 to 32 words.
That is at least %d blocks in total. Chapters: the first is the cold open + menu, then one per story.
VARIETY: at most ONE 'titular' (newspaper headline card) per chapter; alternate 'dato', 'comparacion', 'cita', 'lista' and 'ironia' so the screen keeps changing.

STORIES (with full text when available):
%s

WHAT HOSTS SAID ON AIR (radio / podcasts). You may quote these lines VERBATIM in a 'cita' block, naming who said it and where:
%s

%s
%s

Return ONLY this JSON:
{
 "titulo": "<YouTube title, max 70 characters: a known name + curiosity, no clickbait lies. E.g. 'Newsom's $5 Gas Excuse Just Fell Apart'>",
 "miniatura": {"texto": "<2 to 4 HUGE words for the thumbnail that ADD curiosity to the title, e.g. 'HE SAID WHAT?'>", "imagen": "<a person's photo from IMAGES AVAILABLE or empty>", "quien": "<the main person>", "rival": "<if the story is a clash, the other person's full name; else empty>", "dato": "<if there's a shocking number from the sources, max 8 characters, e.g. '$2T' or '87%%'; else empty>"},
 "descripcion": "<2 or 3 lines for the YouTube description: what the episode covers, ending with a question>",
 "tags": ["<8 to 12 YouTube tags: names and topics>"],
 "hashtags": ["#...", "#...", "#..."],
 "capitulos": [
   {"titulo": "<chapter title, max 40 characters>", "historia": <number of the story, -1 for the cold open>, "beats": [ ...blocks with the shape below... ]}
 ]
}
BLOCK SHAPES (same as reels; no 'clip' blocks):
%s""",
 "menu": "COMING UP", "aud": "Source", "suscribite": "", "fuente": "Roasted by Liberty",
 "trailer_pantalla": "FULL STORY IN TODAY'S EPISODE", "trailer_desc": "Full episode 👉 https://youtu.be/%s",
 "avance_caption": "🎬 Today's full episode is out: the whole story, with the receipts. Watch it on our YouTube channel and our Facebook page (link in bio).",
},
"es": {
 "sistema_extra": """
ESTA VEZ ESCRIBÍS UN EPISODIO LARGO (8 a 12 minutos, horizontal, para YouTube), no un reel.
La voz es la de un conductor filoso y gracioso que destroza las noticias del día. Mismas reglas de arriba: solo datos reales y citas textuales.
LA RETENCIÓN ES TODO (YouTube paga por minuto visto):
- APERTURA EN FRÍO (primeros 4 a 6 bloques, ~30 segundos): arrancá con el momento más fuerte de TODO el episodio (es de la ÚLTIMA
  historia), nombrando a la persona en la primera frase, pero SIN resolverlo. Prometé el final: "quedate, que se pone peor".
- Después un bloque 'lista' con el menú de lo que viene (3 a 5 adelantos de 3 a 5 palabras, que den intriga, sin spoilers).
- Después la cuenta regresiva de las historias, de la más floja a la más fuerte (la mejor AL FINAL). Cada historia es un capítulo:
  'titular' (qué pasó, clarísimo) → contexto → 'cita' (textual) y/o 'dato'/'comparacion' si hay números → 2 o 3 remates
  ('ironia' con sello) → un bloque PUENTE que adelanta la siguiente ("Pero eso no es nada al lado de lo que hizo Kicillof…").
- Cada 60 a 90 segundos sembrá una nueva intriga ("en un minuto te muestro el número que escondieron").
- Nunca pidas seguir la página, suscribirse, likes, compartir ni comentar (Meta le baja el alcance a eso).
- Nunca dos bloques seguidos con el mismo visual. Cada bloque 1 a 3 frases cortas (12 a 40 palabras).
- Nunca digas "en conclusión", "resumiendo", "eso es todo por hoy" (la gente se va). Cerrá con el desenlace del #1 y la 'pregunta' final.
- Usá el TEXTO COMPLETO de las notas: detalles, nombres, números y citas hacen interesante un video largo. Nunca rellenes ni repitas.
- LAS CARAS REALES RETIENEN: la gente se queda a ver la cara de los políticos y periodistas de los que se habla. TODOS los bloques
  menos 'dato', 'comparacion' y 'lista' TIENEN que llevar "imagen" (de IMÁGENES DISPONIBLES) o "buscar_imagen" con el NOMBRE REAL de la
  persona de la que se habla en ese momento (o un lugar conocido). Cambiá la foto cuando la charla pasa de una persona a otra.""",
 "pedido": """Escribí el EPISODIO de hoy. Elegí las %d mejores historias de abajo (las que más reacción van a generar) y ordenalas como cuenta regresiva.
LARGO (muy importante, YouTube paga anuncios en el medio recién desde los 8 minutos): entre %d y %d palabras habladas en total (todas las 'voz' juntas).
Para llegar: el capítulo de apertura tiene 6 a 8 bloques; CADA capítulo de historia tiene %d a %d bloques; CADA 'voz' tiene 18 a 32 palabras.
O sea, al menos %d bloques en total. Capítulos: el primero es la apertura + menú, después uno por historia.
VARIEDAD: como máximo UN bloque 'titular' (la tarjeta del diario) por capítulo; alterná 'dato', 'comparacion', 'cita', 'lista' e 'ironia' para que la pantalla cambie todo el tiempo.

HISTORIAS (con el texto completo cuando está):
%s

LO QUE DIJERON AL AIRE (radios / podcasts). Podés citar estas frases TEXTUALES en un bloque 'cita', diciendo quién y dónde:
%s

%s
%s

Devolvé SOLO este JSON:
{
 "titulo": "<título de YouTube, máx 70 caracteres: un nombre conocido + intriga, sin mentir>",
 "miniatura": {"texto": "<2 a 4 palabras ENORMES para la miniatura que SUMEN intriga al título, ej. '¿DIJO ESO?'>", "subtexto": "<segunda línea, más chica: 3 a 6 palabras que digan QUIÉN y QUÉ, ej. 'MILEI ACORRALÓ A KICILLOF'>", "imagen": "<foto de una persona de IMÁGENES DISPONIBLES o vacío>", "quien": "<la persona principal>", "rival": "<si la historia es un choque, nombre y apellido del otro; si no, vacío>", "dato": "<si hay un número impactante de las fuentes, máx 8 caracteres, ej. '$2T' o '87%%'; si no, vacío>"},
 "descripcion": "<2 o 3 líneas para la descripción de YouTube: qué cubre el episodio, terminando con una pregunta>",
 "tags": ["<8 a 12 etiquetas de YouTube: nombres y temas>"],
 "hashtags": ["#...", "#...", "#..."],
 "capitulos": [
   {"titulo": "<título del capítulo, máx 40 caracteres>", "historia": <número de la historia, -1 para la apertura>, "beats": [ ...bloques con la forma de abajo... ]}
 ]
}
FORMA DE LOS BLOQUES (igual que en los reels; sin bloques 'clip'):
%s""",
 "menu": "LO QUE VIENE", "aud": "Fuente", "suscribite": "", "fuente": "Vara Libertaria",
 "trailer_pantalla": "LA HISTORIA COMPLETA, EN EL EPISODIO DE HOY", "trailer_desc": "Episodio completo 👉 https://youtu.be/%s",
 "avance_caption": "🎬 Ya salió el episodio de hoy: la historia completa, con los datos. Miralo entero en nuestra página de Facebook (pestaña Videos).",
}}


# ---------------------------------------------------------------------------
def conf(c=None):
    c = c or cfg()
    return {**OBJ, **c.get("largo", {})}


def leer():
    return leer_json(LARGOS, {"videos": {}})


def guardar(d):
    guardar_json(LARGOS, d)


def _limpio(t):
    """Comillas y apóstrofos tipográficos a los simples: si no, una cita copiada bien ("don't") no coincide con la nota ("don’t")."""
    return re.sub(r"\s+", " ", str(t or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
                  .replace("–", "-").replace("—", "-").replace("\u00a0", " ")).strip()


def _resolver_gn(url):
    """Los enlaces de Google News son una redirección por JavaScript: se pide la URL real del diario."""
    from urllib.parse import quote
    from .noticias import UA
    m = re.search(r"/articles/([^?/]+)", url)
    if not m:
        return url
    gid = m.group(1)
    h = requests.get("https://news.google.com/rss/articles/" + gid, headers=UA, timeout=20).text
    sg = re.search(r'data-n-a-sg="([^"]+)"', h)
    ts = re.search(r'data-n-a-ts="([^"]+)"', h)
    if not (sg and ts):
        return url
    pedido = ["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
                             "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], gid, int(ts.group(1)), sg.group(1)]
    cuerpo = "f.req=" + quote(json.dumps([[["Fbv4je", json.dumps(pedido), None, "generic"]]]))
    r = requests.post("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=cuerpo, timeout=20,
                      headers={**UA, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
    datos = json.loads(r.text.split("\n\n")[1])[:-2]
    real = json.loads(datos[0][2])[1]
    return real if str(real).startswith("http") else url


def _texto_nota(url, maximo=4500):
    """Texto completo de la nota (lo que se pueda leer sin muro de pago). Mejor esfuerzo."""
    if not url or not url.startswith("http"):
        return ""
    try:
        from .noticias import UA
        if "news.google.com" in url:
            url = _resolver_gn(url)
        r = requests.get(url, headers=UA, timeout=20, allow_redirects=True)
        if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
            return ""
        h = re.sub(r"(?is)<(script|style|noscript|figure|aside|nav|footer|header)[^>]*>.*?</\1>", " ", r.text)
        ps = [html.unescape(re.sub(r"<[^>]+>", " ", p)) for p in re.findall(r"(?is)<p[^>]*>(.*?)</p>", h)]
        ps = [re.sub(r"\s+", " ", p).strip() for p in ps]
        ps = [p for p in ps if len(p) > 70 and not re.search(r"(?i)cookie|subscribe|sign up|newsletter|all rights reserved|suscrib", p)]
        out, n = [], 0
        for p in ps:
            if n + len(p) > maximo:
                break
            out.append(p); n += len(p)
        return " ".join(out)
    except Exception as e:
        log("No pude leer la nota %s: %s" % (url[:60], str(e)[:80]))
        return ""


def material(c, est, L):
    datos = leer_json(NOTICIAS, {"items": []})
    corte = (ahora() - datetime.timedelta(hours=36)).isoformat()
    items = [g for g in datos.get("items", []) if (g.get("fecha") or "9") >= corte[:19]] or datos.get("items", [])
    items = sorted(items, key=lambda g: -(g.get("puntaje") or 0))[: L["candidatas"]]
    for g in items:
        if "news.google.com" in (g.get("link") or ""):
            try: g["link"] = _resolver_gn(g["link"])
            except Exception: pass
        g["texto"] = _limpio(_texto_nota(g.get("link")))
        g["titulo"], g["resumen"] = _limpio(g.get("titulo")), _limpio(g.get("resumen"))
        g["otros_titulos"] = [_limpio(x) for x in g.get("otros_titulos", [])]
    dichos = []
    try:
        from . import clips
        corte72 = (ahora() - datetime.timedelta(hours=72)).isoformat()[:19]
        corte30 = (ahora() - datetime.timedelta(hours=30)).isoformat()[:19]
        cand = [v for v in clips.catalogo().values() if v.get("fecha", "") >= corte72 and len(str(v.get("texto", "")).split()) >= 8]
        # lo MEJOR de lo que se escuchó: primero lo de las últimas 30 h, y dentro de eso la nota más alta.
        # ANTES tomaba los 12 primeros en orden alfabético del archivo (siempre los mismos programas, aunque fueran viejos)
        cand.sort(key=lambda v: (v.get("fecha", "") >= corte30, float(v.get("nota") or 0), v.get("fecha", "")), reverse=True)
        for v in cand:
            dichos.append({"quien": v.get("quien") or "", "canal": v.get("canal") or "", "texto": _limpio(v["texto"])[:900]})
    except Exception as e:
        log("Clips no disponibles para citar:", str(e)[:100])
    return items, dichos[:12]


def _ia(prompt, sistema, c, timeout=420):
    # 11/12: el episodio NO usa los modelos "lite" (escribían la mitad del largo pedido y tumbaban el episodio) y, si una
    # clave se queda sin cupo, prueba con las otras (2ª y 3ª, solo en modo gratis) antes de rendirse
    from fx import ia as _fia      # misma regla que el resto: en modo pago, una sola clave (no se rotan cuentas)
    claves = _fia.claves()
    if not claves:
        raise RuntimeError("sin GEMINI_API_KEY")
    errores = []
    modelos = [m for m in c["ia"]["modelos_gemini"] if "lite" not in m] or c["ia"]["modelos_gemini"]
    for modelo, key in [(m, k) for m in modelos for k in claves]:
        for vuelta in range(3):
            body = {"systemInstruction": {"parts": [{"text": sistema}]}, "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": c["ia"].get("temperatura", 0.9), "responseMimeType": "application/json",
                                         "maxOutputTokens": 32000}}
            try:
                r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo, json=body,
                                  headers={"x-goog-api-key": key}, timeout=timeout)
                if r.status_code in (400, 404) and "model" in r.text.lower():
                    errores.append("%s no existe" % modelo); break
                if r.status_code == 429:
                    if vuelta == 0 and "PerDay" not in r.text:   # límite por minuto: se espera y se reintenta
                        time.sleep(65); continue
                    errores.append("%s: sin cupo" % modelo); break
                if r.status_code in (500, 502, 503, 504) and vuelta < 2:   # saturado: se espera y se reintenta
                    time.sleep(40 * (vuelta + 1)); continue
                r.raise_for_status()
                txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"] if not p.get("thought"))
                return _json(txt), modelo
            except Exception as e:
                errores.append("%s: %s" % (modelo, str(e)[:150]))
                if isinstance(e, ValueError) and vuelta < 2:   # JSON mal cerrado: se pide de nuevo
                    continue
                break
    raise RuntimeError(" | ".join(errores) or "Gemini no respondió")


def _json(txt):
    t = re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip()
    try:
        return json.loads(t)
    except ValueError:
        t = t[t.find("{"): t.rfind("}") + 1]
        t = re.sub(r",\s*([\]}])", r"\1", t)          # comas sobrantes
        return json.loads(t)


def _mini(ep):
    """La miniatura siempre como diccionario (si la IA la manda como texto suelto, es el texto grande)."""
    m = ep.get("miniatura") or {}
    if not isinstance(m, dict):
        m = {"texto": str(m)}
    ep["miniatura"] = m
    return m


def _aplanar(ep):
    beats, marcas = [], []
    for k, ch in enumerate(ep.get("capitulos") or []):
        bs = [b for b in (ch.get("beats") or []) if isinstance(b, dict)]
        if not bs:
            continue
        marcas.append((len(beats), str(ch.get("titulo") or "")[:48], ch.get("historia", -1)))
        bs = [b for b in bs if str(b.get("voz", "")).strip()]
        for b in bs:
            if b.get("visual") == "clip":
                b["visual"] = "ironia"
            b["_cap"] = len(marcas) - 1
        beats += bs
    return beats, marcas


def _formas():
    """Solo la forma de los bloques y las reglas de imágenes del FORMATO de los reels (sin lo que es propio de un reel)."""
    F = guion.FORMATO
    m = re.search(r'"beats": \[\n(.*?)\n \],', F, re.S)
    formas = m.group(1) if m else F
    resto = F.split("\n}\n", 1)[1] if "\n}\n" in F else ""
    resto = "\n".join(l for l in resto.splitlines() if not re.match(r"\s*(Use |Usá |The last line|La última)", l))
    return formas + "\n" + resto


def _citas_textuales(ep, fuente):
    """La IA suele citar casi textual (cambia un signo, corta una palabra). Si la frase real está en la fuente,
    se reemplaza por la frase exacta; si no aparece nada parecido, el bloque de cita se saca."""
    import difflib
    frases = [f.strip() for f in re.split(r"(?<=[.!?…])\s+|\n+", fuente) if len(f.split()) >= 4]
    nf = norm(fuente)
    arreglos = quitadas = 0
    for ch in ep.get("capitulos") or []:
        nuevos = []
        for b in ch.get("beats") or []:
            if b.get("visual") == "cita":
                cita = _limpio(b.get("cita", "")).strip('"«»')
                b["cita"] = cita
                if len(cita.split()) >= 3 and norm(cita) in nf:
                    nuevos.append(b); continue
                nc = norm(cita)
                mejor, r = None, 0.0
                for f in frases:
                    x = difflib.SequenceMatcher(None, nc, norm(f)).ratio()
                    if x > r:
                        mejor, r = f, x
                if mejor and r >= 0.8:
                    b["cita"] = mejor.strip().strip('"“”«»')[:240]; arreglos += 1
                    nuevos.append(b)
                else:
                    quitadas += 1
                continue
            nuevos.append(b)
        ch["beats"] = nuevos
    if arreglos or quitadas:
        log("Citas: %d corregidas a la frase exacta, %d sacadas por no estar en la fuente" % (arreglos, quitadas))
    return ep


def reparar(ep, problemas):
    """Saca los bloques (que no sean el primero ni el último) con números o citas que el verificador rechazó."""
    malos = re.findall(r"number '([^']+)'|número '([^']+)'|isn't there: \"([^\"]{8,60})|no está: \"([^\"]{8,60})", " ".join(problemas))
    claves = [norm(x) for t in malos for x in t if x]
    otros = [p for p in problemas if not re.search(r"number|número|quote|cita", p, re.I)]
    if not claves or otros:
        return None
    ep = json.loads(json.dumps(ep))
    caps = ep.get("capitulos") or []
    total = sum(len(ch.get("beats") or []) for ch in caps)
    n = 0
    for ci, ch in enumerate(caps):
        nuevos = []
        for bi, b in enumerate(ch.get("beats") or []):
            n += 1
            primero, ultimo = (ci == 0 and bi == 0), (n == total)
            txt = norm(" ".join(str(b.get(k, "")) for k in ("voz", "pantalla", "titular", "valor", "cita", "etiqueta")) + " " +
                       json.dumps(b.get("izq", "")) + json.dumps(b.get("der", "")) + " ".join(map(str, b.get("items", []))))
            malo = lambda s: any(k and re.search(r"(?<![\d.,])" + re.escape(k) + r"(?!\d)", norm(s)) for k in claves)
            if malo(txt):
                if not primero and not ultimo:
                    continue
                # la apertura y el cierre no se sacan: se saca SOLO la frase con el dato que no está en la fuente.
                # (hoy, 08/12, el episodio se cayó 3 veces porque el número rechazado estaba en la primera frase)
                frases = re.split(r"(?<=[.!?…])\s+", str(b.get("voz", "")))
                quedan = [f for f in frases if not malo(f)]
                if quedan and len(" ".join(quedan).split()) >= 6:
                    b["voz"] = " ".join(quedan)
                    for k2 in ("pantalla", "titular", "valor"):
                        if b.get(k2) and malo(str(b[k2])):
                            b.pop(k2, None)
            nuevos.append(b)
        ch["beats"] = nuevos
    ep["capitulos"] = [ch for ch in caps if ch.get("beats")]
    # el texto de la miniatura también se verifica: si el número rechazado está ahí, se saca esa palabra
    # (el 08/12 Liberty perdió el episodio 4 veces por un "100" que estaba en la miniatura, no en el guion)
    m = _mini(ep)
    for k2 in ("texto", "dato"):
        if m.get(k2) and any(k and re.search(r"(?<![\d.,])" + re.escape(k) + r"(?!\d)", norm(str(m[k2]))) for k in claves):
            quedan = [w for w in str(m[k2]).split() if not re.search(r"\d", w)]
            m[k2] = " ".join(quedan) if k2 == "texto" and len(quedan) >= 2 else ""
    return ep


def escribir(c, est, items, dichos, L, idi):
    t = TXT[idi]
    lo, hi = L["palabras"]
    bloques = []
    for i, g in enumerate(items):
        bloques.append("[%d] %s · %s (%d outlets)\nSUMMARY: %s\nFULL TEXT: %s" % (
            i, g["titulo"], g.get("fuente", ""), len(g.get("fuentes") or [1]), g.get("resumen", "")[:600], g.get("texto") or "(not available)"))
    ds = "\n".join("- %s%s: %s" % (d["quien"] or "a host", (" on " + d["canal"]) if d["canal"] else "", d["texto"]) for d in dichos) or "(none today)"
    try:
        from . import imagenes
        imgs = imagenes.para_el_guion(imagenes.catalogo())
    except Exception:
        imgs = ""
    extra = ""
    try:
        extra = estudio.para_el_guion(formato="largo") or ""
    except Exception:
        pass
    pseudo = {"id": "largo", "titulo": " · ".join(g["titulo"] for g in items), "fuente": t["fuente"], "fuentes": [t["fuente"]],
              "link": "", "tema": items[0].get("tema") or "politica", "otros_titulos": [x for g in items for x in g.get("otros_titulos", [])][:40],
              "resumen": " ".join([g.get("resumen", "") + " " + (g.get("texto") or "") for g in items] + [d["texto"] for d in dichos])}
    sistema = guion.SISTEMA + "\n" + t["sistema_extra"]
    problemas, ep, modelo, previo = None, None, None, None
    for intento in range(4):
        por_hist = max(10, int(round((lo / 24.0 - 7) / L["historias"])))
        prompt = t["pedido"] % (L["historias"], lo, hi, por_hist, por_hist + 4, 7 + por_hist * L["historias"],
                                "\n\n".join(bloques), ds, extra, imgs, _formas())
        try:   # cómo escribir el texto de la miniatura, según lo que rinde esta semana en el nicho
            from . import portadas
            prompt += "\n\n" + portadas.para_prompt(c)
        except Exception:
            pass
        if problemas:
            prompt += ("\n\nYOUR PREVIOUS SCRIPT WAS REJECTED. Keep what worked and fix ONLY this:\n- " if idi == "en"
                       else "\n\nTU GUION ANTERIOR FUE RECHAZADO. Mantené lo que estaba bien y corregí SOLO esto:\n- ") + "\n- ".join(problemas[:12])
        if previo is not None:
            prompt += ("\n\nYOUR PREVIOUS EPISODE (JSON) is below. Keep it and EXPAND it: same chapters and order, add new blocks inside each "
                       "chapter with more details, context and quotes from the FULL TEXT, until the total is between %d and %d words, and fix the problems listed above. "
                       "Return the WHOLE episode.\n"
                       if idi == "en" else "\n\nTU EPISODIO ANTERIOR (JSON) está abajo. Mantenelo y AMPLIALO: mismos capítulos y orden, sumá bloques nuevos "
                       "en cada capítulo con más detalles, contexto y citas del TEXTO COMPLETO, hasta llegar a entre %d y %d palabras. Devolvé el episodio ENTERO.\n") % (lo, hi) \
                      + json.dumps(previo, ensure_ascii=False)[:30000]
        ep, modelo = _ia(prompt, sistema, c)
        ep = _citas_textuales(ep, pseudo["resumen"] + " " + pseudo["titulo"])
        beats, marcas = _aplanar(ep)
        g = {"beats": beats, "gancho_pantalla": _mini(ep).get("texto", "")}
        problemas = [p for p in guion.verificar(g, pseudo, "largo", c) if not re.search(r"words and a|palabras y un|para un reel|Clip ", p)]
        if problemas:   # un episodio largo no se tira entero por 2 o 3 frases: se sacan los bloques con datos que no están en la fuente
            ep2 = reparar(ep, problemas)
            if ep2:
                b2, m2 = _aplanar(ep2)
                g2 = {"beats": b2, "gancho_pantalla": _mini(ep2).get("texto", "")}
                p2 = [p for p in guion.verificar(g2, pseudo, "largo", c) if not re.search(r"words and a|palabras y un|para un reel|Clip ", p)]
                if not p2:
                    log("Episodio reparado: saqué %d bloques con datos que no estaban en la fuente" % (len(beats) - len(b2)))
                    ep, beats, marcas, g, problemas = ep2, b2, m2, g2, []
        n_pal = sum(len(str(b.get("voz", "")).split()) for b in beats)
        if n_pal < lo * 0.85:
            problemas.append(("Too short: %d spoken words in %d blocks; it must have between %d and %d words. Write MORE BLOCKS (at least %d) "
                              "with more substance from the FULL TEXT (details, quotes, numbers, context, background), not filler."
                              if idi == "en" else "Muy corto: %d palabras en %d bloques; tienen que ser entre %d y %d. Escribí MÁS BLOQUES (al menos %d) "
                              "con más sustancia del TEXTO COMPLETO, no relleno.") % (n_pal, len(beats), lo, hi, int(len(beats) * lo / max(1, n_pal)) + 4))
        if n_pal > hi * 1.2:
            problemas.append(("Too long: %d words, max %d." if idi == "en" else "Muy largo: %d palabras, máximo %d.") % (n_pal, hi))
        if len(marcas) < 3:
            problemas.append("At least 3 chapters (cold open + 2 stories or more)." if idi == "en" else "Al menos 3 capítulos.")
        # último intento: si lo único que falla es el largo y pasa de los 8 minutos (anuncios en el medio), sale igual
        if problemas and intento == 3 and n_pal >= lo * 0.8 and all(re.search(r"Too short|Muy corto", p) for p in problemas):
            log("Último intento: el episodio queda algo más corto (%d palabras) pero sin errores; sale igual" % n_pal)
            problemas = []
        if not problemas:
            log("Episodio aprobado (%s, intento %d): %d palabras, %d capítulos, %d bloques" % (modelo, intento + 1, n_pal, len(marcas), len(beats)))
            return ep, g, marcas, pseudo, modelo
        log("Episodio rechazado (intento %d): %s" % (intento + 1, "; ".join(problemas[:5])))
        # si lo único que falta es largo, el próximo intento amplía este mismo episodio en vez de empezar de cero
        solo_largo = any(re.search(r"Too short|Muy corto", p) for p in problemas) and \
            all(re.search(r"Too short|Muy corto|first sentence|primera frase|VERBATIM|TEXTUAL|number|número", p) for p in problemas)
        previo = {k: v for k, v in ep.items() if k != "_beats"} if solo_largo else None
    raise RuntimeError("el verificador rechazó los 4 episodios: " + "; ".join(problemas[:4]))


# ---------------------------------------------------------------------------
# VOZ: toda con la misma voz. Se graba por tomas (varios capítulos juntos) con la voz actuada de Google;
# si alguna toma falla, se graba TODO con la voz de respaldo (nunca dos voces distintas en un episodio).
def grabar(g, marcas, rid, c, sin_voz=False):
    from . import producir, voz
    beats = g["beats"]
    tomas, actual, n = [], [], 0
    for k, (ini, _, _) in enumerate(marcas):
        fin = marcas[k + 1][0] if k + 1 < len(marcas) else len(beats)
        cap = list(range(ini, fin))
        pal = sum(len(str(beats[i].get("voz", "")).split()) for i in cap)
        if actual and n + pal > 650:
            tomas.append(actual); actual, n = [], 0
        actual += cap; n += pal
    if actual:
        tomas.append(actual)
    gap, t0 = c["video"]["pausa_entre_frases"], c["video"]["inicio"]
    voces = c["voz"].get("gemini_tts", {}).get("voces", [])
    if voz.gemini_disponible(c) and voces and not sin_voz:
        voz_g = random.choice(voces)
        try:
            partes, palabras, tiempos, t = [], [], [], t0
            cola, j, partidas = list(tomas), 0, 0
            while cola:
                toma = cola.pop(0)
                habla = [beats[i] for i in toma]
                wav = os.path.join(SALIDA, "%s-t%02d.wav" % (rid, j)); j += 1
                try:
                    voz.guion_actuado(habla, voz_g, wav, c)
                except Exception as e:
                    # un error de Google en una toma NO pasa todo el episodio a la voz de respaldo (el 08/12 Vara salió
                    # entero con la voz de Microsoft por un solo error 500): la toma se parte en dos y se graba de nuevo
                    if len(toma) >= 4 and partidas < 8:
                        partidas += 1
                        log("Toma %d falló (%s): la grabo en dos partes" % (j, str(e)[:100]))
                        cola[:0] = [toma[:len(toma) // 2], toma[len(toma) // 2:]]
                        continue
                    raise
                for i, (a, z) in zip(toma, voz.cortar_en_bloques(wav, habla)):
                    mp3 = os.path.join(SALIDA, "%s-b%03d.mp3" % (rid, i))
                    producir.cortar_bloque(wav, a, z, mp3)
                    d = duracion(mp3)
                    pal = voz.tiempos_palabras(beats[i]["voz"], [], d)
                    partes.append((mp3, t)); tiempos.append((t, d))
                    palabras += [{"w": w, "a": round(t + x, 3), "b": round(t + y, 3)} for w, x, y in pal]
                    t += d + gap
                os.remove(wav)
            return partes, palabras, tiempos, round(t - gap + c["video"]["final"] + 1.5, 2), "gemini:" + voz_g
        except Exception as e:
            for f in os.listdir(SALIDA):
                if f.startswith(rid + "-"):
                    os.remove(os.path.join(SALIDA, f))
            if not sin_voz and not os.environ.get("VL_PRUEBA"):   # regla del dueño: nunca un episodio con voz robótica
                raise voz.VozNoNatural("no hubo voz actuada natural para el episodio (%s)" % str(e)[:200])
            log("Voz actuada no disponible para el episodio (%s): PRUEBA con la voz de respaldo" % str(e)[:200])
    elif not sin_voz and not os.environ.get("VL_PRUEBA"):
        raise voz.VozNoNatural("no hay voz actuada de Google disponible para el episodio")
    voz_id = c["voz"]["voces"][0]
    partes, palabras, tiempos, fin = producir.grabar({"beats": beats}, voz_id, rid, c, sin_voz=sin_voz)
    return partes, palabras, tiempos, fin + 1.5, voz_id


# ---------------------------------------------------------------------------
def _foto_mini(quien, cat, evitar=()):
    """Foto de una persona para la miniatura: primero un recorte propio (silueta limpia), después una foto libre."""
    from . import imagenes
    from .fotos import PERSONAS
    q = norm(str(quien or ""))
    if not q:
        return None
    for nom, (clave, pats) in PERSONAS.items():
        if any(re.search(norm(p), q) for p in pats) or norm(nom.split(" (")[0]) == q:
            fs = [f for f in imagenes._fotos_de(clave, cat) if f not in evitar]
            completas = [f for f in fs if cat[f].get("tipo") != "recorte"]   # la portada usa fotos reales completas
            fuerte = [f for f in completas if re.search(r"enoj|grit|sorprend|senal|asco|risa|llor|decepcion|bravo|arenga|furi|indign|puno|furious|angry|shock|yell|point", f)]
            if fuerte or completas or fs:
                return imagenes.menos_usada(fuerte or completas or fs)   # una emoción clara es lo que hace cliquear
    try:
        from . import bancos
        n_b = bancos.foto_persona(str(quien))        # 11/12: solo la foto real de esa persona, nunca una búsqueda suelta
        if n_b:
            cat[n_b] = bancos.catalogo().get(n_b, {"tipo": "fondo"})
            return n_b
    except Exception as e:
        log("Foto para la miniatura no disponible:", str(e)[:120])
    return None


MINI_CSS = """@font-face{font-family:Anton;src:url(fuentes/anton.ttf)}
*{margin:0;padding:0;box-sizing:border-box}html,body{width:1280px;height:720px;overflow:hidden;background:#000}
#R{position:absolute;inset:0;background:radial-gradient(1000px 760px at 68% 42%,FONDO,FONDO2 78%)}
#luz{position:absolute;inset:0;background:radial-gradient(520px 520px at 70% 40%,rgba(255,255,255,.28),transparent 70%)}
#rayas{position:absolute;inset:-200px;background:repeating-conic-gradient(from 0deg at 70% 45%,rgba(255,255,255,.07) 0 6deg,transparent 6deg 18deg)}
.t{position:absolute;font-family:Anton;line-height:.95;color:TEXTO;text-transform:uppercase;-webkit-text-stroke:12px #000;paint-order:stroke fill;
 text-shadow:0 12px 0 rgba(0,0,0,.55)}
.t .r{color:RESALTE}
.t .k{display:inline-block;background:CAJA;color:#fff;-webkit-text-stroke:0;padding:0 18px 6px;border-radius:10px;transform:rotate(-3deg);
 box-shadow:0 10px 0 rgba(0,0,0,.45);margin-top:10px}
.p{position:absolute;bottom:-12px;object-fit:contain;filter:saturate(1.3) contrast(1.12) drop-shadow(9px 0 0 #fff) drop-shadow(-9px 0 0 #fff)
 drop-shadow(0 -9px 0 #fff) drop-shadow(0 26px 34px rgba(0,0,0,.75))}
.p.fondo{filter:saturate(1.3) contrast(1.12);object-fit:cover;border:10px solid #fff;border-radius:22px;box-shadow:0 24px 40px rgba(0,0,0,.7);bottom:60px}
#vs{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) rotate(-6deg);font-family:Anton;font-size:190px;color:RESALTE;
 -webkit-text-stroke:14px #000;paint-order:stroke fill;text-shadow:0 14px 0 rgba(0,0,0,.6);z-index:5}
#flecha{position:absolute;width:230px;height:120px;z-index:6}
#logo{position:absolute;left:40px;bottom:34px;width:96px;height:96px;border-radius:50%;box-shadow:0 6px 18px rgba(0,0,0,.6)}"""


def _mini_html(layout, b, texto, cara, rival, dato):
    """HTML de una variante de miniatura. layout: cara (cara grande + texto), versus (dos caras), dato (número gigante)."""
    css = MINI_CSS
    for k, v in (("FONDO2", b["fondo2"]), ("FONDO", b["fondo"]), ("TEXTO", b["color_texto"]), ("RESALTE", b["color_resalte"]), ("CAJA", b["color_caja"])):
        css = css.replace(k, v)
    pal = html.escape(texto).split()
    if len(pal) >= 2:   # la última palabra va en el recuadro rojo; la anteúltima, resaltada
        pal[-1] = '<span class="k">%s</span>' % pal[-1]
        pal[-2] = '<span class="r">%s</span>' % pal[-2]
    txt = " ".join(pal)

    def img(src, clase, estilo):
        return '<img class="p %s" src="%s" style="%s">' % (clase, src[0], estilo) if src else ""
    fo = lambda x: "fondo" if (x and x[1]) else ""
    tam = lambda x, a, b: a if (x and x[1]) else b
    if layout == "versus":
        cuerpo = (img(cara, fo(cara), "left:10px;height:%s;width:%s;" % tam(cara, ("560px", "560px"), ("690px", "600px"))) +
                  img(rival, fo(rival), "right:10px;height:%s;width:%s;" % tam(rival, ("560px", "560px"), ("690px", "600px"))) +
                  '<div id="vs">VS</div><div class="t" id="t" style="left:0;right:0;top:26px;text-align:center;font-size:110px">%s</div>' % txt)
    elif layout == "dato":
        cuerpo = (img(cara, fo(cara), "right:30px;height:%s;width:%s;" % tam(cara, ("600px", "540px"), ("720px", "620px"))) +
                  '<div class="t" id="t" style="left:44px;top:60px;width:700px;font-size:200px"><span class="r">%s</span></div>' % html.escape(dato) +
                  '<div class="t" id="t2" style="left:44px;top:330px;width:700px;font-size:96px">%s</div>' % txt +
                  '<svg id="flecha" style="left:600px;top:250px" viewBox="0 0 230 120"><path d="M8 60 L170 60 M120 14 L196 60 L120 106" fill="none" '
                  'stroke="#000" stroke-width="40" stroke-linecap="round" stroke-linejoin="round"/><path d="M8 60 L170 60 M120 14 L196 60 L120 106" '
                  'fill="none" stroke="%s" stroke-width="24" stroke-linecap="round" stroke-linejoin="round"/></svg>' % b["color_caja"])
    else:
        cuerpo = (img(cara, fo(cara), "right:40px;height:%s;width:%s;" % tam(cara, ("600px", "560px"), ("760px", "660px"))) +
                  '<div class="t" id="t" style="left:44px;top:56px;width:%dpx;font-size:170px">%s</div>' % (690 if cara else 1180, txt))
    return """<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body><div id="R"><div id="rayas"></div><div id="luz"></div>
%s<img id="logo" src="logo.png"></div>
<script>for(const id of ['t','t2']){const t=document.getElementById(id);if(!t)continue;let f=parseFloat(getComputedStyle(t).fontSize);
const maxH=id==='t2'?300:(document.getElementById('vs')?230:560);
while(f>54&&(t.scrollHeight>maxH||t.scrollWidth>t.clientWidth+4)){f-=6;t.style.fontSize=f+'px'}}</script></body></html>""" % (css, cuerpo)



def _mini_noticia(texto, sub, cara, rival, escena, acento="#FFD400", marco="#FFD400", estilo="izq"):
    """PORTADA ESTILO NOTICIERO DE ALTO IMPACTO. Aprendida mirando las portadas de los canales que más crecen con noticias
    (MeidasTouch, Benny Johnson, Timcast, Fran Fijap, TN): fotos REALES y enormes (nada de recortes), una emoción clara,
    el rival o lo que se nombra en el video del otro lado, una flecha amarilla o un círculo rojo, dos líneas de texto
    gigante (amarilla: el gancho; blanca: quién y qué) y un marco del mismo color en TODAS (se reconoce el canal en el feed).
    REGLA DE ORO: EL TEXTO NUNCA TAPA UNA CARA. El detector de caras ubica cada cara y el texto va del lado sin cara
    (sobre la escena); si hay dos caras, las caras suben y el texto va abajo. La esquina inferior derecha queda libre (duración).
    VARIEDAD: izq (cara a la izquierda) · der (espejado) · circulo (círculo rojo en el otro) · arriba (texto arriba)."""
    from . import imagenes
    from .comun import MOTOR
    cara_de = lambda src: imagenes.cara(os.path.join(MOTOR, src)) if src else None
    der = rival or escena
    if estilo == "der" and not der:
        estilo = "izq"
    if estilo == "der":
        cara, der = der, cara
    fi, fd = cara_de(cara), cara_de(der)
    if estilo == "circulo" and not fd:      # un círculo sobre un edificio no dice nada: flecha
        estilo = "izq"
    # dónde va el texto
    if estilo == "arriba":
        lado = "arriba"
    elif der and not fd and fi:
        lado = "der_panel"                   # la escena está a la derecha: el texto va encima de ella
    elif der and fd and not fi:
        lado = "izq_panel"                   # la escena quedó a la izquierda (estilo espejado)
    else:
        lado = "abajo"                       # dos caras: suben y el texto va abajo
    ty = {"arriba": .55, "abajo": .34}.get(lado, .42)
    css = """@font-face{font-family:Anton;src:url(fuentes/anton.ttf)}
*{margin:0;padding:0;box-sizing:border-box}html,body{width:1280px;height:720px;overflow:hidden;background:#0a0a0a}
#fondo{position:absolute;inset:0;background-size:cover;background-position:center;filter:brightness(.42) saturate(1.25) blur(3px);transform:scale(1.06)}
.ph{position:absolute;top:0;bottom:0;overflow:hidden}
.ph i{position:absolute;inset:0;background-size:cover;background-position:50% 20%;transform:scale(1.16);transform-origin:50% 22%;
 filter:saturate(1.35) contrast(1.15) brightness(1.06)}
#izq{left:0;width:720px;-webkit-mask-image:linear-gradient(90deg,#000 76%,transparent)}
#der{right:0;width:640px;-webkit-mask-image:linear-gradient(270deg,#000 78%,transparent)}
#sombra{position:absolute;left:0;right:0;bottom:0;height:430px;background:linear-gradient(0deg,rgba(0,0,0,.93),rgba(0,0,0,.55) 55%,transparent)}
#t{position:absolute;left:44px;right:190px;bottom:34px;font-family:Anton;text-transform:uppercase;line-height:.98;-webkit-text-stroke:14px #000;
 paint-order:stroke fill;text-shadow:0 10px 0 rgba(0,0,0,.7)}
#t .a{display:block;color:ACENTO;font-size:156px;white-space:nowrap}
#t .b{display:block;color:#fff;font-size:84px;margin-top:6px;white-space:nowrap}
.l-der_panel #t{left:660px;right:40px;bottom:70px;text-align:right}
.l-der_panel #t .b,.l-izq_panel #t .b{white-space:normal;font-size:62px;line-height:1.02}
.l-der_panel #sombra{left:600px;height:520px;background:linear-gradient(0deg,rgba(0,0,0,.9),rgba(0,0,0,.45) 60%,transparent)}
.l-izq_panel #t{left:44px;right:660px;bottom:70px}
.l-izq_panel #sombra{right:600px;height:520px}
#marco{position:absolute;inset:0;border:12px solid MARCO}
#logo{position:absolute;left:30px;top:26px;width:92px;height:92px;border-radius:50%;box-shadow:0 6px 18px rgba(0,0,0,.6);border:4px solid #fff}
#fl{position:absolute;left:560px;top:110px;width:250px;height:150px;filter:drop-shadow(0 8px 0 rgba(0,0,0,.55))}
.e-der #fl{left:470px;transform:scaleX(-1)}
.l-izq_panel #logo{left:auto;right:30px}
.e-arriba #t{top:30px;bottom:auto}.e-arriba #sombra{top:0;bottom:auto;transform:scaleY(-1)}.e-arriba #logo{left:auto;right:30px}
.e-arriba .ph{top:190px}.e-arriba #fl{left:600px;top:250px;transform:rotate(18deg)}
#circ{position:absolute;left:785px;top:60px;width:350px;height:350px;border-radius:50%;border:14px solid #E3141B;box-shadow:0 0 0 6px #000,inset 0 0 0 6px #000}"""
    css = css.replace("ACENTO", acento).replace("MARCO", marco)
    fl = ('<svg id="fl" viewBox="0 0 250 150"><path d="M10 40 L170 70 L160 30 L240 95 L145 140 L155 100 L5 75 Z" fill="%s" '
          'stroke="#000" stroke-width="9" stroke-linejoin="round"/></svg>' % acento) if der and estilo != "circulo" else ""
    if estilo == "circulo" and der:
        fl = '<div id="circ"></div>'
    dato_cara = lambda f: (' data-f="%s" data-ty="%s"' % (",".join(str(x) for x in f), ty)) if f else ""
    cuerpo = ('<div id="fondo" style="background-image:url(%s)"></div>' % (escena or der or cara or "")) + \
        ('<div class="ph" id="der"><i style="background-image:url(%s)"%s></i></div>' % (der, dato_cara(fd)) if der else "") + \
        ('<div class="ph" id="izq"><i style="background-image:url(%s)"%s></i></div>' % (cara, dato_cara(fi)) if cara else "") + \
        '<div id="sombra"></div>' + fl + \
        '<div id="t"><span class="a">%s</span>%s</div>' % (html.escape(texto), ('<span class="b">%s</span>' % html.escape(sub)) if sub else "") + \
        '<img id="logo" src="logo.png"><div id="marco"></div>'
    js = """<script>const t=document.getElementById('t');for(const c of ['a','b']){const e=t.querySelector('.'+c);if(!e)continue;
let f=parseFloat(getComputedStyle(e).fontSize);while(f>48&&e.scrollWidth>t.clientWidth){f-=4;e.style.fontSize=f+'px'}}
""" + ENCUADRE_JS + "</script>"
    return '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body class="e-%s l-%s">%s%s</body></html>' % (css, estilo, lado, cuerpo, js)


# Encuadre por la cara: agranda la foto lo justo para que la cara se vea grande (≈40%% del alto del panel) y la ubica en el
# lugar pedido (data-ty), sin dejar bordes vacíos. Lo usan las portadas de YouTube y las de los reels.
ENCUADRE_JS = """document.querySelectorAll('.ph i[data-f]').forEach(el=>{const [fx,fy,fw,fh]=el.dataset.f.split(',').map(Number),ty=+el.dataset.ty;
const src=el.style.backgroundImage.slice(4,-1).replace(/["']/g,''),im=new Image();im.onload=()=>{const W=el.clientWidth,H=el.clientHeight;
let s=Math.max(W/im.width,H/im.height);s=Math.max(s,Math.min(s*1.7,(+el.dataset.z||.40)*H/(fh*im.height)));const iw=im.width*s,ih=im.height*s;
let x=W*.5-fx*iw,y=H*ty-fy*ih;x=Math.min(0,Math.max(W-iw,x));y=Math.min(0,Math.max(H-ih,y));
el.style.transform='none';el.style.backgroundSize=iw+'px '+ih+'px';el.style.backgroundPosition=x+'px '+y+'px'};im.src=src});"""


def miniatura(rid, ep, cat, tema, c, destino):
    """Miniatura 1280x720: es lo que decide el clic. Se arman hasta 3 variantes con las reglas que el sistema aprendió
    de las portadas que mejor rinden en los canales de referencia (vl/portadas.py): cara grande + texto, dos caras
    enfrentadas (si la historia es un choque) y número gigante (si hay un dato fuerte). La IA, mirándolas como un
    espectador del feed, elige la más cliqueable. ANTES había una sola, de fondo casi negro y la cara chica."""
    from playwright.sync_api import sync_playwright
    from .comun import MOTOR
    from . import imagenes, portadas
    b = portadas.leer(c)
    m = ep.get("miniatura") or {}
    if not isinstance(m, dict):      # si la IA la manda como texto suelto, se usa como el texto grande
        m = ep["miniatura"] = {"texto": str(m)}
    im = m.get("imagen") if m.get("imagen") in cat else None
    im = im or _foto_mini(m.get("quien"), cat)
    _conf = lambda x: bool(x) and (bool(os.environ.get("VL_PRUEBA")) or
                                   imagenes.verificada(x, cat, imagenes.persona_de(x, cat), str(ep.get("titulo", ""))[:300]))
    if im and not _conf(im):      # doble verificación: si no queda confirmada, se usa una cara ya verificada del episodio
        im = None
    if not im:   # cualquier cara del episodio antes que una miniatura sin cara
        im = next((x.get("imagen") for x in (ep.get("_beats") or []) if x.get("imagen") in cat and imagenes.persona_de(x["imagen"], cat)), None)
    riv = _foto_mini(m.get("rival"), cat, evitar=(im,)) if m.get("rival") else None
    if riv and not _conf(riv):
        riv = None
    rutas = imagenes.copiar_al_motor(rid, {"beats": [{"imagen": x} for x in (im, riv) if x]}, cat)
    cara = (rutas[im], cat[im].get("tipo") != "recorte") if im in rutas else None
    rival = (rutas[riv], cat[riv].get("tipo") != "recorte") if riv in rutas else None
    texto = " ".join(str(m.get("texto") or ep.get("titulo", "")).upper().split()[:max(2, b["palabras_max"])])[:44]
    dato = str(m.get("dato") or "").strip().upper()[:12]
    sub = " ".join(str(m.get("subtexto") or "").upper().split())[:40]
    # escena: un lugar o tema del episodio (sin cara) para el fondo o el lado derecho
    esc = next((x.get("imagen") for x in (ep.get("_beats") or []) if x.get("imagen") in cat and not imagenes.persona_de(x["imagen"], cat)
                and cat[x["imagen"]].get("tipo") != "recorte"), None)
    if not esc and not os.environ.get("VL_SIN_RED"):   # algo concreto de lo que habla el episodio: celda, billetes, Congreso...
        try:
            from . import escenas, bancos
            e_ = escenas.escena(" ".join([str(ep.get("titulo", "")), texto, sub]))
            if e_:
                esc = bancos.escena_ia(e_["q"])             # 11/12: la escena la hace la IA (coherencia visual)
                if esc:
                    cat[esc] = bancos.catalogo()[esc]
        except Exception as e:
            log("Escena para la portada no disponible:", str(e)[:100])
    if esc and esc not in rutas:
        rutas.update(imagenes.copiar_al_motor(rid + "-e", {"beats": [{"imagen": esc}]}, cat))
    escena = rutas.get(esc) if esc else None
    acento, marco = (c.get("largo") or {}).get("mini_acento", "#FFD400"), (c.get("largo") or {}).get("mini_marco", "#FFD400")
    # tres variantes con estilos distintos que van rotando día a día; la IA elige y los clics reales enseñan cuál rinde más
    estilos = ["izq", "der", "circulo", "arriba"]
    k0 = int(hashlib.md5(rid.encode()).hexdigest(), 16) % 4
    estilos = estilos[k0:] + estilos[:k0]
    propio = portadas.layout_propio() if hasattr(portadas, "layout_propio") else None
    if propio and propio.startswith("noticia-") and propio.split("-", 1)[1] in estilos:
        estilos.remove(propio.split("-", 1)[1]); estilos.insert(0, propio.split("-", 1)[1])
    # no siempre dos caras: una variante usa la cara + lo que se nombra en el video (la escena), si la hay
    v1 = "noticia-" + estilos[0] if rival else ("escena-" + estilos[0] if escena else "noticia-" + estilos[0])
    v2 = "escena-" + estilos[1] if escena else "noticia-" + estilos[1]
    v3 = "dato-" + estilos[2] if dato and re.search(r"\d", dato) else ("noticia-" + estilos[2] if rival else "escena-" + estilos[2] if escena else "noticia-" + estilos[2])
    variantes = list(dict.fromkeys([v1, v2, v3]))
    hechas = []
    with sync_playwright() as p:
        chrome = os.environ.get("CHROME", "/usr/bin/google-chrome")
        br = p.chromium.launch(executable_path=chrome if os.path.exists(chrome) else None, args=["--allow-file-access-from-files"])
        pg = br.new_page(viewport={"width": 1280, "height": 720})
        for lay in variantes:
            pag = os.path.join(MOTOR, "_mini_%s_%s.html" % (rid, lay))
            if lay.startswith("noticia-"):
                h = _mini_noticia(texto, sub, cara and cara[0], rival and rival[0], escena, acento, marco, lay.split("-", 1)[1])
            elif lay.startswith("escena-"):
                h = _mini_noticia(texto, sub, cara and cara[0], None, escena, acento, marco, lay.split("-", 1)[1])
            elif lay.startswith("dato-"):
                h = _mini_noticia(dato, texto, cara and cara[0], rival and rival[0], escena, acento, marco, lay.split("-", 1)[1])
            else:
                h = _mini_html(lay, b, texto, cara, rival, dato)
            open(pag, "w", encoding="utf-8").write(h)
            pg.goto(__import__("pathlib").Path(pag).resolve().as_uri())
            pg.wait_for_timeout(1000)
            ruta = destino.replace(".jpg", "-%s.jpg" % lay)
            pg.screenshot(path=ruta, type="jpeg", quality=90)
            hechas.append((lay, ruta))
            os.remove(pag)
        br.close()
    # la IA revisa cada variante antes de elegir: nada ofensivo, de mal gusto, con homónimos o nombres mal escritos
    from .producir import revisar_portada
    buenas = []
    for lay, ruta in hechas:
        ok, motivo = revisar_portada(ruta, texto, c)
        if ok is True:      # doble verificación: otra revisión independiente (otro modelo)
            ok, motivo = revisar_portada(ruta, texto, c, salto=1)
        if ok is not True:
            log("🚫 Miniatura '%s' %s: %s" % (lay, "objetada" if ok is False else "sin confirmar", motivo))
        else:
            buenas.append((lay, ruta))
    for lay, ruta in hechas:
        if (lay, ruta) not in buenas and os.path.exists(ruta):
            os.remove(ruta)
    if not buenas:   # antes, si TODAS eran objetadas, se usaban igual. Ahora: sin miniatura confirmada, no hay miniatura propia
        log("🚫 Ninguna miniatura quedó confirmada: el episodio sale con el cuadro que elija la plataforma")
        return None
    hechas = buenas
    k = portadas.elegir([r for _, r in hechas], str(ep.get("titulo", "")), c) if len(hechas) > 1 else 0
    ep["_miniatura_layout"] = hechas[k][0]
    os.replace(hechas[k][1], destino)
    for _, r in hechas:
        if os.path.exists(r):
            os.remove(r)
    log("Miniatura: %d variantes, elegida '%s'" % (len(hechas), hechas[k][0]))
    return destino


def caras(g, cat):
    """Ningún bloque de charla sin una foto real: si le falta, usa fotos de las PERSONAS del capítulo, pero de todo su
    repertorio (fotos propias con distintos gestos + fotos libres), no solo las 1 o 2 que eligió la IA: antes un capítulo
    de 12 bloques alternaba las mismas dos fotos y cansaba. Los gráficos (dato, comparación, lista) quedan limpios."""
    from . import imagenes
    beats = g["beats"]
    por_cap = {}
    for b in beats:
        if b.get("imagen") in cat:
            por_cap.setdefault(b.get("_cap", 0), []).append(b["imagen"])
    todas = [im for ims in por_cap.values() for im in ims]
    pool_cap = {}
    for cap, ims in por_cap.items():
        pool = list(ims)
        for clave in dict.fromkeys(filter(None, (imagenes.persona_de(im, cat) for im in ims))):
            pool += imagenes.alternativas(clave, cat)
        pool_cap[cap] = list(dict.fromkeys(pool))
    usadas = {}
    for b in beats:
        if b.get("imagen") in cat:
            usadas[b["imagen"]] = usadas.get(b["imagen"], 0) + 1
    for i, b in enumerate(beats):
        if b.get("imagen") in cat or b.get("visual") in ("dato", "comparacion", "lista"):
            continue
        # primero la persona que se nombra en ESTE bloque; si no nombra a nadie, la del bloque anterior (la charla sigue
        # sobre ella); recién si no, las del capítulo. Así la cara siempre corresponde a lo que se está diciendo.
        nombrados = imagenes.personas_en(" ".join(str(b.get(x, "")) for x in ("voz", "pantalla", "titular", "autor", "quien")))
        mismo_cap = i and beats[i - 1].get("_cap", 0) == b.get("_cap", 0) and b.get("visual") != "titular"
        previa = imagenes.persona_de(beats[i - 1]["imagen"], cat) if mismo_cap and beats[i - 1].get("imagen") in cat else None
        texto_b = " ".join(str(b.get(x, "")) for x in ("voz", "pantalla", "titular"))
        fotos = []
        for clave in nombrados or imagenes.asociados(texto_b) or ([previa] if previa else []):
            fotos = imagenes.alternativas(clave, cat)
            if fotos:
                break
        if not fotos and not nombrados:
            lugar = imagenes._lugar_para(texto_b, cat)
            fotos = [lugar] if lugar else pool_cap.get(b.get("_cap", 0), [])   # nunca fotos de OTRO capítulo
        if not fotos:
            continue
        texto = " ".join(str(b.get(x, "")) for x in ("voz", "pantalla"))
        if b.get("visual") != "cita" and re.search(r"[\"“«]", texto):
            fotos = [f for f in fotos if cat[f]["tipo"] != "recorte"]
        cerca = {beats[j].get("imagen") for j in range(max(0, i - 3), i)}
        opciones = [f for f in fotos if f not in cerca] or fotos
        if not opciones:
            continue
        menos = min(usadas.get(f, 0) for f in opciones)
        b["imagen"] = imagenes.menos_usada([f for f in opciones if usadas.get(f, 0) == menos])
        usadas[b["imagen"]] = usadas.get(b["imagen"], 0) + 1
    con = sum(1 for b in beats if b.get("imagen") in cat)
    log("Fotos reales en %d de %d bloques (%d fotos distintas)" % (con, len(beats), len({b.get("imagen") for b in beats if b.get("imagen") in cat})))


AVANCES = {}   # rid del episodio → ruta del avance vertical (vive solo durante esta corrida)


def avance(rid, g, marcas, partes, tiempos, palabras, rutas, cat, pseudo, tema, c, t):
    """AVANCE VERTICAL: un Short armado con la apertura en frío del episodio (el momento más fuerte, sin resolver) y un cierre
    que manda al episodio completo. No gasta IA ni voz: reutiliza el guion y el audio ya grabados.
    Es UN Short por día (no cinco recortes): subir muchos cortes del mismo video es justo lo que YouTube trata como
    contenido repetitivo; uno solo, con gancho propio, es el puente Short → video largo que YouTube recomienda."""
    from . import imagenes
    from . import producir as P
    beats = g["beats"]
    a = marcas[0][0]
    z = marcas[1][0] if len(marcas) > 1 else len(beats)
    idx, dur = [], 0.0
    for i in range(a, z):
        if dur + tiempos[i][1] > 50 and idx:
            break
        idx.append(i); dur += tiempos[i][1]
    if len(idx) < 2:
        return None
    gap, ini = c["video"]["pausa_entre_frases"], c["video"]["inicio"]
    t0 = tiempos[idx[0]][0]
    sub, tiem, partes2 = [], [], []
    for i in idx:
        b = dict(beats[i]); b.pop("_cap", None)
        sub.append(b)
        tiem.append((round(tiempos[i][0] - t0 + ini, 3), tiempos[i][1]))
    mp3s = [pp for pp in partes if t0 - 0.01 <= pp[1] <= tiempos[idx[-1]][0] + 0.01]
    partes2 = [(pp[0], round(pp[1] - t0 + ini, 3)) for pp in mp3s]
    fin_voz = tiem[-1][0] + tiem[-1][1]
    sub.append({"visual": "ironia", "pantalla": t["trailer_pantalla"], "voz": ""})   # sin el cartel de "opiná": acá solo se manda al episodio
    tiem.append((round(fin_voz + gap, 3), 2.4))
    fin = round(fin_voz + gap + 2.4 + 0.3, 2)
    t_fin = tiempos[idx[-1]][0] + tiempos[idx[-1]][1]
    pal = [{"w": w["w"], "a": round(w["a"] - t0 + ini, 3), "b": round(w["b"] - t0 + ini, 3)} for w in palabras if t0 - 0.01 <= w["a"] <= t_fin]
    rid2 = rid + "-avance"
    spec = P.armar_spec(rid2, {"beats": sub, "gancho_pantalla": g.get("gancho_pantalla", "")}, pseudo, tiem, pal, fin, tema, c)
    for b in spec["beats"]:
        if b.get("imagen") in rutas:
            b["img"], b["img_tipo"] = rutas[b["imagen"]], cat[b["imagen"]]["tipo"]
            b["extra"] = imagenes.extras_spec(b, rutas, cat)
            b["img_persona"] = bool(imagenes.persona_de(b["imagen"], cat))   # personas en marco; escenas y lugares a pantalla completa
            b["img_cara"] = imagenes.cara(os.path.join(MOTOR, b["img"])) if b["img_persona"] else None   # encuadre centrado en la cara
            if cat[b["imagen"]].get("credito"):
                b["credito"] = cat[b["imagen"]]["credito"]
    audio = os.path.join(SALIDA, rid2 + ".m4a")
    P.armar_audio(partes2, P.eventos_sonido(spec), fin, audio, c)
    video = os.path.join(SALIDA, rid2 + ".mp4")
    P.render(rid2, spec, audio, video)
    os.remove(audio)
    log("Avance vertical listo (%.0f s): %s" % (fin, video))
    return video


def _mmss(s):
    s = int(s)
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


def descripcion(ep, capitulos, items, marcas, c, idi):
    lin = [str(ep.get("descripcion", "")).strip(), ""]
    lin += [("⏱️ Chapters" if idi == "en" else "⏱️ Capítulos")]
    lin += ["%s %s" % (_mmss(t), tit) for t, tit in capitulos]
    usadas = sorted({m[2] for m in marcas if isinstance(m[2], int) and 0 <= m[2] < len(items)})
    if usadas:
        lin += ["", ("📰 Sources:" if idi == "en" else "📰 Fuentes:")]
        lin += ["- %s (%s)%s" % (items[i]["titulo"][:90], items[i].get("fuente", ""), (" " + items[i]["link"]) if items[i].get("link") else "") for i in usadas]
    lin += ["", ("Satire and political commentary. Voice generated with AI; facts and quotes come from the sources above."
                 if idi == "en" else "Sátira y opinión política. Voz generada con IA; los datos y las citas salen de las fuentes de arriba.")]
    if c.get("firma"):
        lin.append(c["firma"])
    tags = [("#" + str(h).lstrip("#").replace(" ", "")) for h in (ep.get("hashtags") or [])][:3]
    if tags:
        lin += ["", " ".join(tags)]
    return "\n".join(lin)[:4900]


# ---------------------------------------------------------------------------
def producir(prueba=False):
    if prueba:
        os.environ["VL_PRUEBA"] = "1"
    else:
        os.environ.pop("VL_PRUEBA", None)
    from . import producir as P, imagenes, aprender
    c, est = cfg(), leer_estado()
    L, idi = conf(c), estudio._idioma(c)
    t = TXT[idi]
    if prueba and os.environ.get("VL_EPISODIO_JSON"):
        ep = json.load(open(os.environ["VL_EPISODIO_JSON"], encoding="utf-8"))
        items = ep.pop("_items", [{"titulo": "Test story", "fuente": "Test", "link": ""}])
        beats, marcas = _aplanar(ep); g = {"beats": beats}; modelo = "ejemplo"
        pseudo = {"titulo": "test", "fuente": t["fuente"], "fuentes": [t["fuente"]], "tema": "politica", "resumen": "", "otros_titulos": []}
    else:
        if not os.environ.get("GEMINI_API_KEY"):
            raise RuntimeError("Sin GEMINI_API_KEY no se puede escribir el episodio")
        items, dichos = material(c, est, L)
        if len(items) < 3:
            raise RuntimeError("Hay solo %d noticias: no alcanza para un episodio" % len(items))
        log("Material: %d historias (%d con texto completo) y %d frases de radios/podcasts" % (
            len(items), sum(1 for x in items if x.get("texto")), len(dichos)))
        ep, g, marcas, pseudo, modelo = escribir(c, est, items, dichos, L, idi)
        try:   # 11/12 (dueño): insultos con "piiip" en la voz y tachados en pantalla y en el título
            from . import insultos
            insultos.censurar(g, c, voz="texto")
            for k in ("titulo", "descripcion", "miniatura", "titulo_miniatura"):
                if isinstance(ep.get(k), str):
                    ep[k] = insultos.tachar(ep[k], c)
            if isinstance(ep.get("miniatura"), dict):   # el texto ENORME de la miniatura también se tacha
                for k in ("texto", "subtexto"):
                    if isinstance(ep["miniatura"].get(k), str):
                        ep["miniatura"][k] = insultos.tachar(ep["miniatura"][k], c)
        except Exception as e:
            log("No pude preparar el pip:", str(e)[:120])
    # imágenes de apoyo (mismo circuito que los reels)
    try:
        imagenes.preparar()
    except Exception as e:
        log("Imágenes no disponibles:", e)
    cat = imagenes.catalogo()
    imagenes.validar(g, cat)
    try:
        from . import bancos
        cat = bancos.completar_guion(g, cat)
    except Exception as e:
        log("Bancos de imágenes no disponibles:", e)
    imagenes.foto_en_gancho(g, cat)
    try:
        cat = imagenes.mejorar(g, cat)
    except Exception as e:
        log("Comparación de fotos no disponible:", e)
    caras(g, cat)
    try:
        cat = imagenes.coherencia(g, cat, " ".join(str(x.get("titulo", "")) for x in items[:3]))
    except Exception as e:
        log("Revisión de coherencia de fotos no disponible:", e)
    try:
        cat = imagenes.variar(g, cat, separacion=6)
    except Exception as e:
        log("Variedad de fotos no disponible:", e)
    rid = "largo-" + ahora().strftime("%Y%m%d-%H%M") + "-" + slug(ep.get("titulo", "episodio"), 24)
    os.makedirs(SALIDA, exist_ok=True)
    partes, palabras, tiempos, fin, voz_id = grabar(g, marcas, rid, c, sin_voz=prueba and not P._hay_tts())
    tema = os.environ.get("VL_TEMA") or aprender.elegir(est, "tema_visual", c["video"]["temas_visuales"])
    if not prueba:
        # regla del dueño: ninguna foto sin corroborar (doble revisión independiente). Si no se puede verificar, sin fotos.
        try:
            if not os.environ.get("GEMINI_API_KEY"):
                raise RuntimeError("sin clave de IA para verificar")
            cat = imagenes.verificar_fotos(g, cat, c, str(ep.get("titulo", "")), presupuesto=240)
        except Exception as e:
            log("🔍 Verificación de fotos no disponible (%s): el episodio sale SIN fotos" % str(e)[:150])
            for _b in g.get("beats", []):
                if not str(_b.get("imagen", "")).startswith("toma-"):
                    _b.pop("imagen", None)
                _b["extras"] = [x for x in (_b.get("extras") or []) if str(x).startswith("toma-")] or None
                if not _b["extras"]:
                    _b.pop("extras")
    spec = P.armar_spec(rid, g, pseudo, tiempos, palabras, fin, tema, c)
    spec["formato"] = "h"
    # cartel de apertura: "RESUMEN DEL DÍA · MARTES 8 DE DICIEMBRE" (los primeros segundos: el espectador sabe qué está viendo)
    if estudio._idioma(c) == "en":
        from zoneinfo import ZoneInfo
        hoy_et = ahora().astimezone(ZoneInfo("America/New_York"))
        spec["resumen"] = "TODAY'S RUNDOWN · " + hoy_et.strftime("%A, %B ") .upper() + str(hoy_et.day)
    else:
        dias = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
        meses = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
        h = ahora()
        spec["resumen"] = "RESUMEN DEL DÍA · %s %d DE %s" % (dias[h.weekday()], h.day, meses[h.month - 1])
    capitulos = []
    for i, tit, hist in marcas:
        t_ini = 0.0 if not capitulos else round(tiempos[i][0], 2)
        capitulos.append((t_ini, tit))
    spec["capitulos"] = [{"t0": a, "titulo": b.upper()} for a, b in capitulos]
    spec["fuente"] = capitulos[0][1].upper() if capitulos else ""
    for b in spec["beats"]:
        k = b.pop("_cap", 0)
        if b.get("visual") == "titular":
            hist = marcas[k][2] if k < len(marcas) else -1
            b["medio"] = items[hist].get("fuente", "") if isinstance(hist, int) and 0 <= hist < len(items) else t["fuente"]
    rutas = imagenes.copiar_al_motor(rid, g, cat) if cat else {}
    if not prueba:
        imagenes.marcar_usadas(g)
    for b in spec["beats"]:
        if b.get("imagen") in rutas:
            b["img"], b["img_tipo"] = rutas[b["imagen"]], cat[b["imagen"]]["tipo"]
            b["extra"] = imagenes.extras_spec(b, rutas, cat)
            b["img_persona"] = bool(imagenes.persona_de(b["imagen"], cat))   # personas en marco; escenas y lugares a pantalla completa
            b["img_cara"] = imagenes.cara(os.path.join(MOTOR, b["img"])) if b["img_persona"] else None   # encuadre centrado en la cara
            if cat[b["imagen"]].get("credito"):
                b["credito"] = cat[b["imagen"]]["credito"]
    audio = os.path.join(SALIDA, rid + ".m4a")
    P.armar_audio(partes, P.eventos_sonido(spec), fin, audio, c)
    video = os.path.join(SALIDA, rid + ".mp4")
    t0 = time.time()
    P.render(rid, spec, audio, video, ancho=1920, alto=1080, fps=L["fps"])
    corto = None
    if L.get("avance", True):
        try:
            corto = avance(rid, g, marcas, partes, tiempos, palabras, rutas, cat, pseudo, tema, c, t)
        except Exception as e:
            log("No pude armar el avance vertical:", str(e)[:200])
    for p, _ in partes:
        if os.path.exists(p):
            os.remove(p)
    os.remove(audio)
    ep["_beats"] = g["beats"]
    mini = miniatura(rid, ep, cat, tema, c, os.path.join(SALIDA, rid + "-mini.jpg"))
    log("Episodio %s listo: %s (render %d s)" % (rid, _mmss(fin), time.time() - t0))
    if corto:
        AVANCES[rid] = corto
    d = leer()
    d["videos"][rid] = {"id": rid, "creado": iso(), "titulo": str(ep.get("titulo", ""))[:95], "duracion": fin, "voz": voz_id,
                        "motor_guion": modelo, "capitulos": capitulos, "descripcion": descripcion(ep, capitulos, items, marcas, c, idi),
                        "tags": [str(x) for x in (ep.get("tags") or [])][:15], "estado": "listo", "prueba": prueba,
                        "noticia": {"titulo": str(ep.get("titulo", "")), "fuente": t["fuente"]},
                        "miniatura": ep.get("miniatura") or {}, "miniatura_layout": ep.get("_miniatura_layout", ""),
                        "guion": {"beats": [{k: v for k, v in b.items() if k in ("visual", "voz")} for b in g["beats"]]},
                        "historias": [items[m[2]]["titulo"] for m in marcas if isinstance(m[2], int) and 0 <= m[2] < len(items)]}
    guardar(d)
    return rid, video, mini


def publicar(rid, video, mini):
    from . import youtube, meta, github
    c = cfg(); L = conf(c)
    d = leer(); v = d["videos"][rid]
    # se arma temprano (con el cupo de la IA recién renovado) y sale a la hora de más audiencia, programado en cada red
    cuando = None
    try:
        hh, mm = [int(x) for x in str(L.get("hora_publicacion", "13:00")).split(":")]
        objetivo = ahora().replace(hour=hh, minute=mm, second=0, microsecond=0)
        if (objetivo - ahora()).total_seconds() > 20 * 60:
            cuando = objetivo
            v["programado"] = iso(objetivo)
    except Exception as e:
        log("Hora de publicación inválida:", e)
    corto = AVANCES.pop(rid, None)
    if L["youtube"] and youtube.activo():
        try:
            vid = youtube.subir(video, v["titulo"], v["descripcion"], v["tags"], corto=False, publicar_a=cuando)
            v["youtube_id"] = vid
            if corto and os.path.exists(corto):
                try:
                    import datetime as _dt
                    t = TXT[estudio._idioma(c)]
                    desc = t["trailer_desc"] % vid + "\n\n" + v["descripcion"].split("\n")[0]
                    v["youtube_avance_id"] = youtube.subir(corto, v["titulo"], desc, v["tags"], corto=True,
                                                           publicar_a=(cuando + _dt.timedelta(minutes=20)) if cuando else None)
                    log("Avance publicado como Short: https://youtube.com/shorts/%s" % v["youtube_avance_id"])
                except Exception as e:
                    log("No pude subir el avance:", str(e)[:200])
            try:   # lista de episodios: el siguiente arranca solo y suma tiempo de sesión
                youtube.a_lista(vid, L.get("lista", "Daily Episodes"), L.get("lista_desc", ""))
                v["en_lista"] = True
            except Exception as e:
                log("No pude agregar el episodio a la lista (se reintenta en la próxima corrida):", str(e)[:160])
                v["lista_pendiente"] = L.get("lista", "Daily Episodes")
            try:
                if not mini:
                    raise RuntimeError("no hay miniatura confirmada")
                youtube.miniatura(vid, mini)
            except Exception as e:
                log("No pude poner la miniatura (¿canal sin verificar por teléfono?):", str(e)[:200])
                v["miniatura_pendiente"] = True
        except youtube.BloqueoPrivado as e:
            v["youtube_id"] = str(e); v["youtube_privado"] = True
            log("YouTube dejó el episodio en privado (falta la auditoría de la API).")
        except Exception as e:
            log("YouTube falló:", str(e)[:300])
    if L["facebook"] and c.get("meta", {}).get("pagina_id"):
        try:
            tok = meta.token_pagina()
            v["facebook_id"] = meta.publicar_video_largo(video, v["titulo"], v["descripcion"], tok, miniatura=mini, publicar_a=cuando)["id"]
            log("Episodio publicado en Facebook:", v["facebook_id"])
        except Exception as e:
            log("Facebook falló:", str(e)[:300])
    # el avance vertical también sale como reel en Instagram y Facebook, 25 minutos después del episodio:
    # lleva a la gente de los reels (donde están las vistas) al video largo (donde está la plata). Lo publica la tarea
    # de reels (vl/publicar.py → publicar_avances) a su hora; acá solo se guarda el video y el texto.
    if corto and os.path.exists(corto):
        try:
            if L.get("avance_redes", True) and github.activo() and (v.get("facebook_id") or v.get("youtube_id")):
                import datetime as _dt
                t = TXT[estudio._idioma(c)]
                github.subir_asset(corto)
                tags = " ".join("#" + re.sub(r"\W", "", str(x)) for x in (v.get("tags") or [])[:5] if re.sub(r"\W", "", str(x)))
                v["avance_reel"] = {"asset": os.path.basename(corto), "estado": "pendiente",
                                    "programado": iso((cuando or ahora()) + _dt.timedelta(minutes=25)),
                                    "caption": "\n\n".join(x for x in (t["avance_caption"], v["descripcion"].split("\n")[0], tags) if x)}
                log("Avance guardado para salir como reel a las", v["avance_reel"]["programado"][11:16])
        except Exception as e:
            log("No pude guardar el avance para los reels:", str(e)[:200])
        finally:
            os.remove(corto)
    v["estado"] = "publicado" if (v.get("youtube_id") and not v.get("youtube_privado")) or v.get("facebook_id") else "sin_publicar"
    v["publicado"] = iso()
    # el archivo queda en GitHub para bajarlo (y subirlo a mano si YouTube todavía no lo acepta por la API)
    if github.activo():
        try:
            a = github.subir_asset(video)
            if mini:
                github.subir_asset(mini)
            v["descarga"] = a["browser_download_url"]
            enlaces = (["🕑 Programado para salir: %s (hora Argentina)" % v["programado"][11:16]] if v.get("programado") else [])
            if v.get("youtube_id") and not v.get("youtube_privado"):
                enlaces.append("▶️ YouTube: https://youtu.be/%s" % v["youtube_id"])
            if v.get("facebook_id"):
                enlaces.append("📘 Facebook: https://www.facebook.com/%s" % v["facebook_id"])
            nota = ("" if not v.get("youtube_privado") else
                    "\n\n⚠️ YouTube lo dejó en **privado** hasta que aprueben la auditoría de la API. Si querés, bajalo y subilo a mano "
                    "desde YouTube Studio con este título, descripción y miniatura.")
            github.avisar("🎬 Episodio largo · " + v["titulo"][:70],
                          "**Duración:** %s\n\n%s\n\n[⬇️ Video](%s) · [🖼️ Miniatura](%s)\n\n**Título:** %s\n\n**Descripción:**\n```\n%s\n```%s" % (
                              _mmss(v["duracion"]), "\n".join(enlaces) or "No se publicó en ninguna red (mirá el detalle en Actions).",
                              a["browser_download_url"], a["browser_download_url"].replace(os.path.basename(video), os.path.basename(mini)) if mini else "(sin miniatura confirmada)",
                              v["titulo"], v["descripcion"], nota))
        except Exception as e:
            log("No pude subir el episodio a GitHub:", str(e)[:200])
    guardar(d)
    for f in (video, mini, video.replace(".mp4", ".jpg")):
        if f and os.path.exists(f):
            os.remove(f)


def toca_hoy(c, forzar=False):
    L = conf(c)
    if forzar:
        return True
    if not L["activo"] or c.get("pausado"):
        log("Videos largos desactivados (config.json → largo.activo)."); return False
    if ahora().weekday() not in L["dias"]:
        log("Hoy no toca episodio largo."); return False
    hoy = ahora().date().isoformat()
    if any(v.get("creado", "")[:10] == hoy and not v.get("prueba") for v in leer()["videos"].values()):
        log("El episodio de hoy ya se hizo."); return False
    return True


def medir_miniaturas(c):
    """CTR real de cada miniatura (a partir de los 3 días, cuando ya hubo impresiones): es lo que enseña qué composición
    se cliquea en NUESTRO canal (vl/portadas.py la pone primero). Necesita el permiso de YouTube Analytics en el token."""
    from . import youtube
    if not youtube.activo():
        return
    d = leer()
    n = 0
    for v in d["videos"].values():
        if not v.get("youtube_id") or v.get("prueba") or not v.get("publicado") or v.get("ctr_final"):
            continue
        dias = (ahora() - desde_iso(v["publicado"])).total_seconds() / 86400
        if dias < 3:
            continue
        a = youtube.analitica(v["youtube_id"], v["publicado"])
        if not a:
            return   # sin permiso de Analytics: no insistir
        v["impresiones"] = int(a.get("videoThumbnailImpressions") or 0)
        v["ctr"] = round(float(a.get("videoThumbnailImpressionsClickRate") or 0), 2)
        v["retencion"] = round(float(a.get("averageViewPercentage") or 0), 1)
        if dias >= 14:
            v["ctr_final"] = True
        n += 1
    if n:
        guardar(d)
        log("CTR de miniaturas medido en %d episodios" % n)


def reintentar_miniaturas(c):
    """Los episodios que quedaron con la miniatura automática de YouTube (un cuadro cualquiera del video) porque el canal
    todavía no estaba verificado por teléfono: en cuanto YouTube lo permite, se les pone la miniatura propia."""
    from . import youtube, imagenes
    d = leer()
    if not youtube.activo():
        return
    L = (c.get("largo") or {})
    for v in [v for v in d["videos"].values() if v.get("youtube_id") and not v.get("en_lista") and not v.get("youtube_privado")][-4:]:
        try:   # episodios que no entraron a la lista por un error pasajero de YouTube (si ya está, no se duplica)
            youtube.a_lista(v["youtube_id"], v.get("lista_pendiente") or L.get("lista", "Daily Episodes"), L.get("lista_desc", ""))
            v.pop("lista_pendiente", None); v["en_lista"] = True
        except Exception as e:
            log("Lista todavía pendiente en %s: %s" % (v["youtube_id"], str(e)[:120]))
    guardar(d)
    pend = [v for v in d["videos"].values() if v.get("miniatura_pendiente") and v.get("youtube_id") and not v.get("youtube_privado")]
    if not pend:
        return
    cat = imagenes.catalogo()
    for v in pend[-3:]:
        ep = {"titulo": v.get("titulo", ""), "miniatura": dict(v.get("miniatura") or {})}
        if not ep["miniatura"].get("quien"):   # episodios viejos: la persona del título ("Daniel Penny Exposes AOC…")
            m = re.search(r"([A-Z][a-z]+(?: [A-Z][a-z]+)+)", v.get("titulo", ""))
            ep["miniatura"]["quien"] = m.group(1) if m else ""
        try:
            jpg = miniatura(v["id"] + "-r", ep, cat, "leon", c, os.path.join(SALIDA, v["id"] + "-mini.jpg"))
            if not jpg:
                raise RuntimeError("ninguna miniatura quedó confirmada")
            youtube.miniatura(v["youtube_id"], jpg)
            v.pop("miniatura_pendiente", None)
            v["miniatura_layout"] = ep.get("_miniatura_layout", "")
            log("Miniatura propia puesta (tarde) en", v["youtube_id"])
        except Exception as e:
            log("Miniatura todavía pendiente en %s: %s" % (v["youtube_id"], str(e)[:160]))
            if "permissions" in str(e):
                break   # el canal sigue sin verificar: no tiene sentido probar los demás
    guardar(d)


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    c = cfg()
    try:
        reintentar_miniaturas(c)
    except Exception as e:
        log("No pude reintentar miniaturas:", str(e)[:150])
    try:
        medir_miniaturas(c)
    except Exception as e:
        log("No pude medir las miniaturas:", str(e)[:150])
    if arg == "prueba":
        rid, video, mini = producir(prueba=True)
        log("Prueba lista:", video, mini); return
    if not toca_hoy(c, forzar=(arg == "forzar")):
        return
    from . import voz as _voz
    try:
        rid, video, mini = producir()
    except _voz.VozNoNatural as e:
        log("🎙️ Episodio NO producido: %s. Nunca se publica con voz robótica; se reintenta en la próxima corrida." % e)
        return
    publicar(rid, video, mini)


if __name__ == "__main__":
    main()
