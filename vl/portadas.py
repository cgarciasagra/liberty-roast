"""
PORTADAS QUE SE CLIQUEAN · aprende de las miniaturas que mejor rinden en los canales de referencia.

Cada 3 días (desde el radar, junto al estudio de mercado):
1. Lee el feed público de YouTube de cada canal de referencia (termometro + estudio.youtube; gratis, sin clave).
2. Por canal, compara cada video con la mediana de ESE canal: los que rinden muy por encima ("TOP x3.1") y los que
   rinden muy por debajo ("FLOP x0.4"). Así no gana el canal más grande, gana la portada que hizo la diferencia.
3. Le muestra a Gemini (visión) las miniaturas de unos y otros, y le pide las reglas concretas que separan a las
   ganadoras: cuántas palabras, qué colores, qué emoción, qué composición, qué evitar.
4. Deja datos/portadas.json. Lo usan: el guion del episodio largo (qué texto poner) y largo.miniatura (colores,
   composición y la elección final entre 3 variantes).

Si algo falla, el sistema sigue con las reglas por defecto (las que dicen los estudios de portadas de 2026).
"""
import os, re, json, base64, statistics
import requests
from .comun import DATOS, cfg, log, iso, ahora, desde_iso, leer_json, guardar_json

ARCHIVO = os.path.join(DATOS, "portadas.json")
CADA_HORAS = 72

# Lo que dicen los estudios grandes de portadas (vidIQ, junio 2026: 500 portadas que explotaron en 30 nichos):
# una cara en el 69 %, texto encima en el 72 % (mediana: 5 palabras), alto contraste en el 56 %.
BASE = {
    "en": {"palabras_max": 4, "color_texto": "#FFFFFF", "color_resalte": "#FFD400", "color_caja": "#E3141B",
           "fondo": "#0B3BD1", "fondo2": "#030B2A", "emocion": "shock or smug disbelief, eyes to camera",
           "layout": "cara", "reglas": ["One clear face, big, eye contact", "3-4 huge words that ADD to the title, never repeat it",
                                         "High contrast: yellow/white text with black outline over a saturated background",
                                         "One word in a red box", "Nothing important in the bottom-right corner (timestamp)"]},
    "es": {"palabras_max": 4, "color_texto": "#FFFFFF", "color_resalte": "#FFD400", "color_caja": "#E3141B",
           "fondo": "#0B3BD1", "fondo2": "#030B2A", "emocion": "sorpresa o burla incrédula, mirada a cámara",
           "layout": "cara", "reglas": ["Una sola cara, grande, mirando a cámara", "3 o 4 palabras enormes que SUMEN al título, nunca lo repitan",
                                         "Alto contraste: texto amarillo/blanco con borde negro sobre fondo saturado",
                                         "Una palabra en recuadro rojo", "Nada importante en la esquina inferior derecha (la duración)"]},
}


def _idioma(c=None):
    return ((c or cfg()).get("youtube") or {}).get("idioma") or "es"


def leer(c=None):
    d = leer_json(ARCHIVO, {})
    base = dict(BASE[_idioma(c)])
    base.update({k: v for k, v in (d.get("brief") or {}).items() if v})
    propio = layout_propio()
    if propio:
        base["layout"] = propio
    return base


def _candidatos(c):
    from . import estudio, termometro
    cache = leer_json(os.path.join(DATOS, "estudio_canales.json"), {})
    top, flop = [], []
    for nombre, (ref, bando) in estudio._canales(c).items():
        try:
            vids = [v for v in estudio._feed(termometro._id_canal(ref, cache)) if v.get("vistas")]
        except Exception as e:
            log("Portadas: %s no respondió (%s)" % (nombre, str(e)[:80])); continue
        h = ahora()
        vids = [v for v in vids if v.get("fecha") and (h - desde_iso(v["fecha"].replace("Z", "+00:00"))).total_seconds() > 24 * 3600]
        if len(vids) < 6:
            continue
        med = statistics.median(v["vistas"] for v in vids) or 1
        for v in vids:
            v.update(canal=nombre, x=round(v["vistas"] / med, 2))
        vids.sort(key=lambda v: -v["x"])
        top += [v for v in vids[:3] if v["x"] >= 1.4]
        flop += [v for v in vids[-2:] if v["x"] <= 0.7]
    top.sort(key=lambda v: -v["x"])
    flop.sort(key=lambda v: v["x"])
    return top[:12], flop[:6]


def _miniatura(vid):
    r = requests.get("https://i.ytimg.com/vi/%s/mqdefault.jpg" % vid, timeout=20)
    r.raise_for_status()
    return base64.b64encode(r.content).decode()


PEDIDO = {
    "en": """You are a YouTube packaging expert for a US conservative political-humor channel (audience: Americans).
Above are thumbnails from US political channels. Each is labeled TOP (performed far ABOVE that channel's median views) or FLOP
(far BELOW). Find what separates TOP from FLOP: number of words, text color and outline, background colors, face size and emotion,
composition (one face + text, two faces versus, big number, arrows/circles), and what to avoid.
Return ONLY JSON: {"reglas": ["<6 to 8 concrete, actionable rules, most important first>"], "palabras_max": <int>,
"color_texto": "#hex", "color_resalte": "#hex", "color_caja": "#hex", "fondo": "#hex (saturated background color)",
"fondo2": "#hex (darker edge color)", "emocion": "<face emotion that wins>", "layout": "cara|versus|dato",
"ejemplos_texto": ["<4 example thumbnail texts in the winning style>"], "evitar": ["<3 things FLOPs do>"]}""",
    "es": """Sos experto en empaque de YouTube para un canal argentino de humor político (público argentino).
Arriba hay miniaturas de canales políticos. Cada una dice TOP (rindió muy por ENCIMA de la mediana de vistas de su canal) o FLOP
(muy por DEBAJO). Encontrá qué separa a las TOP de las FLOP: cantidad de palabras, color y borde del texto, colores de fondo,
tamaño y emoción de la cara, composición (una cara + texto, dos caras enfrentadas, un número gigante, flechas/círculos) y qué evitar.
Devolvé SOLO JSON: {"reglas": ["<6 a 8 reglas concretas y aplicables, la más importante primero>"], "palabras_max": <int>,
"color_texto": "#hex", "color_resalte": "#hex", "color_caja": "#hex", "fondo": "#hex (color de fondo saturado)",
"fondo2": "#hex (color más oscuro del borde)", "emocion": "<la emoción de cara que gana>", "layout": "cara|versus|dato",
"ejemplos_texto": ["<4 textos de miniatura de ejemplo con el estilo ganador>"], "evitar": ["<3 cosas que hacen las FLOP>"]}""",
}


_MALAS = set()


def _gemini_vision(partes, c, salto=0):
    """Gemini con imágenes. Prueba las 3 claves (si una no sirve o se quedó sin cupo, sigue con la otra).
    salto=1, 2…: empieza por OTRO modelo y otra clave. Así la segunda revisión de una foto la hace un modelo distinto
    (dos opiniones independientes, no la misma IA dos veces)."""
    claves = [k for k in (os.environ.get(n, "").strip() for n in ("GEMINI_API_KEY_2", "GEMINI_API_KEY_3", "GEMINI_API_KEY")) if k and k not in _MALAS]
    if not claves:
        raise RuntimeError("sin claves de Gemini válidas")
    if _AGOTADO:
        raise RuntimeError("cupo gratis de Gemini agotado por hoy (todas las claves y modelos)")
    claves = claves[salto % len(claves):] + claves[:salto % len(claves)]
    # TODOS los modelos, también los "lite" (tienen mucho más cupo gratis por día): antes se usaban 3 y el 09/12 se
    # agotaron a media tarde, sin poder revisar fotos ni voces. Primero los grandes (más precisos), los lite de reserva.
    modelos = list(c["ia"]["modelos_gemini"])
    modelos = (modelos[salto % len(modelos):] + modelos[:salto % len(modelos)]) if modelos else []
    err, intentos, sin_cupo = None, 0, 0
    for key in claves:
        for modelo in modelos:
            intentos += 1
            try:
                r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo,
                                  json={"contents": [{"parts": partes}], "generationConfig": {"temperature": 0.3}},
                                  headers={"x-goog-api-key": key}, timeout=120)
                if r.status_code in (400, 401, 403) and "API key" in r.text:
                    _MALAS.add(key); err = "clave no válida"; break
                if r.status_code == 429:
                    sin_cupo += 1
                if r.status_code != 200:
                    err = "%s: %s" % (modelo, r.text[:150]); continue
                return "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            except Exception as e:
                err = "%s: %s" % (modelo, str(e)[:150])
    if intentos and sin_cupo == intentos:
        # el 09/12 una producción se quedó 40 minutos reintentando foto por foto sin cupo y GitHub la cortó:
        # si TODO dio "cupo agotado", no se insiste más en esta corrida (las fotos sin revisar no se usan, como siempre)
        globals()["_AGOTADO"] = True
    raise RuntimeError(err or "Gemini no respondió")


_AGOTADO = False


def _hex(x, defecto):
    return x if isinstance(x, str) and re.match(r"^#[0-9A-Fa-f]{6}$", x) else defecto


def estudiar(c=None, forzar=False):
    c = c or cfg()
    prev = leer_json(ARCHIVO, {})
    if not forzar and prev.get("fecha") and (ahora() - desde_iso(prev["fecha"])).total_seconds() < CADA_HORAS * 3600:
        log("Portadas: el estudio todavía está fresco"); return prev
    top, flop = _candidatos(c)
    if len(top) < 4:
        log("Portadas: pocos videos destacados para aprender (%d)" % len(top)); return prev
    partes, usados = [], []
    for etiqueta, lista in (("TOP", top), ("FLOP", flop)):
        for v in lista:
            try:
                partes.append({"inlineData": {"mimeType": "image/jpeg", "data": _miniatura(v["id"])}})
                partes.append({"text": "%s x%.1f · %s · \"%s\"" % (etiqueta, v["x"], v["canal"], v["titulo"][:90])})
                usados.append({"tipo": etiqueta, "x": v["x"], "canal": v["canal"], "titulo": v["titulo"], "url": "https://youtu.be/" + v["id"]})
            except Exception:
                pass
    idi = _idioma(c)
    partes.append({"text": PEDIDO[idi]})
    try:
        txt = _gemini_vision(partes, c)
        brief = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
    except Exception as e:
        log("Portadas: la IA no respondió (%s); sigo con las reglas base" % str(e)[:150]); return prev
    b = BASE[idi]
    brief = {"reglas": [str(x) for x in (brief.get("reglas") or [])][:8] or b["reglas"],
             "palabras_max": max(2, min(6, int(brief.get("palabras_max") or b["palabras_max"]))),
             "color_texto": _hex(brief.get("color_texto"), b["color_texto"]),
             "color_resalte": _hex(brief.get("color_resalte"), b["color_resalte"]),
             "color_caja": _hex(brief.get("color_caja"), b["color_caja"]),
             "fondo": _hex(brief.get("fondo"), b["fondo"]), "fondo2": _hex(brief.get("fondo2"), b["fondo2"]),
             "emocion": str(brief.get("emocion") or b["emocion"])[:120],
             "layout": brief.get("layout") if brief.get("layout") in ("cara", "versus", "dato") else "cara",
             "ejemplos_texto": [str(x) for x in (brief.get("ejemplos_texto") or [])][:4],
             "evitar": [str(x) for x in (brief.get("evitar") or [])][:3]}
    res = {"fecha": iso(), "brief": brief, "muestras": usados}
    guardar_json(ARCHIVO, res)
    log("Portadas: aprendí %d reglas de %d portadas TOP y %d FLOP" % (len(brief["reglas"]), len(top), len(flop)))
    return res


def layout_propio():
    """La composición de miniatura con mejor CTR en NUESTROS episodios (si hay al menos 2 medidos de 2 composiciones)."""
    d = leer_json(os.path.join(DATOS, "largos.json"), {"videos": {}})
    por = {}
    for v in d.get("videos", {}).values():
        if v.get("miniatura_layout") and v.get("impresiones", 0) >= 300:
            por.setdefault(v["miniatura_layout"], []).append(v["ctr"])
    medidos = {k: sum(x) / len(x) for k, x in por.items() if len(x) >= 2}
    return max(medidos, key=medidos.get) if len(medidos) >= 2 else None


def para_prompt(c=None):
    """Bloque de texto para el guion del episodio: cómo escribir el texto de la miniatura."""
    b = leer(c)
    if _idioma(c) == "en":
        out = ["THUMBNAIL RULES (learned from the thumbnails that beat their channel's average this week):"]
        out += ["- " + r for r in b["reglas"]]
        out.append("- Thumbnail text: max %d words, ALL CAPS, it must ADD curiosity to the title (never repeat it)." % b["palabras_max"])
        if b.get("ejemplos_texto"):
            out.append("- Winning style examples: " + " | ".join(b["ejemplos_texto"]))
    else:
        out = ["REGLAS DE MINIATURA (aprendidas de las portadas que superaron el promedio de su canal esta semana):"]
        out += ["- " + r for r in b["reglas"]]
        out.append("- Texto de la miniatura: máximo %d palabras, en MAYÚSCULAS, que SUME intriga al título (nunca lo repita)." % b["palabras_max"])
        if b.get("ejemplos_texto"):
            out.append("- Ejemplos del estilo ganador: " + " | ".join(b["ejemplos_texto"]))
    return "\n".join(out)


def elegir(rutas, titulo, c=None):
    """Gemini mira las variantes de miniatura (como un espectador del feed) y elige la más cliqueable.
    Devuelve el índice elegido (0 si no se pudo preguntar)."""
    c = c or cfg()
    if len(rutas) < 2:
        return 0
    b = leer(c)
    partes = []
    for i, r in enumerate(rutas):
        partes.append({"text": "OPTION %d:" % (i + 1)})
        partes.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(open(r, "rb").read()).decode()}})
    publico = "an American viewer scrolling YouTube on a phone" if _idioma(c) == "en" else "un espectador argentino que scrollea YouTube en el celular"
    partes.append({"text": ("You judge YouTube thumbnails as %s. Video title: \"%s\". Rules that win in this niche: %s. "
                            "Which OPTION gets the most clicks while being honest to the title? Consider readability at small size, "
                            "face emotion, contrast and curiosity. Answer with ONLY the option number.") % (publico, titulo, "; ".join(b["reglas"][:6]))})
    try:
        txt = _gemini_vision(partes, c)
        n = int(re.search(r"\d+", txt).group(0)) - 1
        return n if 0 <= n < len(rutas) else 0
    except Exception as e:
        log("Portadas: no pude elegir con la IA (%s); queda la primera" % str(e)[:120])
        return 0


if __name__ == "__main__":
    import sys
    print(json.dumps(estudiar(forzar="forzar" in sys.argv), ensure_ascii=False, indent=1)[:3000])
