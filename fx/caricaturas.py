# -*- coding: utf-8 -*-
"""
CARICATURAS · una cara reconocible para los protagonistas que NO tienen foto libre (ej. Pablo Duggan)
=====================================================================================================
Las fotos de periodistas y de muchos políticos son de diarios y canales: usarlas trae reclamos. Para ellos el sistema
dibuja una caricatura editorial con Cloudflare Workers AI (FLUX.2 klein 4B, cupo gratis de 10.000 "neuronas" por día).

Persona por persona:
  1. ¿HAY FOTO LIBRE? Busca la foto oficial en Wikidata/Commons (licencia libre comprobada). Si existe, la deja bajada en
     el banco (fotos/_auto) para los reels y NO hace caricatura: la foto real siempre es mejor.
  2. SIN FOTO LIBRE → FOTOS DE MODELO. Busca videos de YouTube con su nombre completo en el título, toma las miniaturas
     con UNA sola cara y la IA verifica cuáles son la misma persona (ayudada por la descripción que saca de un video donde
     un zócalo lo identifica). Se quedan las 3 mejores. Esas fotos NO se publican ni se guardan: son el modelo que mira el
     dibujante, como hace cualquier caricaturista.
  3. DIBUJO: el primer gesto se dibuja mirando las 3 fotos a la vez (así no sale de ninguna foto en particular), en otra
     pose, con fondo blanco y en estilo caricatura. Los otros gestos salen de ese dibujo propio, para que el personaje
     sea siempre el mismo. Si no hay fotos de modelo, plan B: dibuja desde la descripción en texto (se parece menos).
  4. TU OK: todo queda en caricaturas/pendientes/ con un aviso en GitHub (las imágenes + el video y los rasgos que usó).
     Aprobás desde Actions → Caricaturas → Run workflow → aprobar. Recién ahí pasa a fotos/ y el sistema la usa.
     Si no se parece, corregí los rasgos en config.json y volvé a generarla.

Quién entra: primero los que HABLAN en los clips y no tienen foto libre (datos/caras_faltantes.json, lo anota fx/caras.py),
después las personas que los guiones pidieron ("foto_que_falta"), los de vl/fotos.py más nombrados en las noticias y las
que agregues en config.json → fx.caricaturas.extra. Una caricatura aprobada queda en fotos/<nombre>-caricatura-<gesto>.png:
visual.py la encuentra sola por el nombre (en el clip de radio aparece la cara de quien habla).

Uso:  python -m fx.caricaturas                      (las más nombradas que no tienen foto)
      python -m fx.caricaturas "Pablo Duggan"       (una persona puntual; con foto libre o sin ella)
      python -m fx.caricaturas aprobar "Pablo Duggan, Jonatan Viale"   (o "todas")
      python -m fx.caricaturas rechazar "Pablo Duggan"
      python -m fx.caricaturas estado
Secretos: CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN (permiso Workers AI), YOUTUBE_API_KEY y GEMINI_API_KEY (ya los tenés).
"""
import os, re, io, sys, json, glob, html, base64, shutil, zlib, datetime
import requests
from vl.comun import RAIZ, DATOS, cfg, log, iso, ahora, norm, slug, leer_json, guardar_json, leer_estado

CARPETA = os.path.join(RAIZ, "caricaturas")
PEND = os.path.join(CARPETA, "pendientes")
FOTOS = os.path.join(RAIZ, "fotos")
ESTADO = os.path.join(DATOS, "caricaturas.json")
CREDITOS = os.path.join(CARPETA, "CREDITOS.md")
MODELO = "@cf/black-forest-labs/flux-2-klein-4b"
UA = {"User-Agent": "VaraLibertaria-caricaturas/1.0 (bot de reels; contacto en el repositorio de GitHub)"}
LIC_OK = re.compile(r"^(cc0|public domain|dominio p|pd\b|no restrictions|cc[- ]by(-sa)?[- ]?\d)", re.I)
LIC_MAL = re.compile(r"\b(nc|nd)\b|noncommercial|noderivs", re.I)

GESTOS = {   # nombre de archivo (coincide con los gestos que ya reconoce vl/fotos.py) → indicación para el dibujo
    "sonriendo": "with a big confident smile",
    "enojado": "angry, frowning, furrowed eyebrows",
    "pensativo": "thoughtful, hand on chin, eyes looking up",
    "sorprendido": "surprised, eyebrows raised, mouth open",
    "hablando": "talking passionately, pointing with one finger",
}
ESTILO_FOTO = ("Editorial political caricature of the person in image 0, {gesto}. Keep the person clearly recognizable: "
               "same face shape, hairstyle, hair color, facial hair, glasses and skin tone as in image 0, with the most "
               "distinctive features gently exaggerated. ")
ESTILO_REFS = ("Editorial political caricature of the man or woman shown in the reference images ({refs}): they are all the same person. "
               "The person is {gesto}. Keep the person clearly recognizable: same face shape, hairstyle, hair color, facial hair, "
               "glasses and skin tone, with the most distinctive features gently exaggerated. Do not copy any reference photo: "
               "new pose, new framing, drawn from scratch. ")
ESTILO_TEXTO = ("Editorial political caricature of this person: {rasgos}. The person is {gesto}. "
                "Exaggerate the most distinctive features described, keeping the person recognizable. ")
ESTILO_GESTO = ("The exact same cartoon character as in image 0: identical face, hair, facial hair, glasses, clothes, colors "
                "and drawing style. Now the character is {gesto}. ")
DIBUJO = ("Big head on a small body, head and shoulders, centered, facing the viewer. "
          "Hand-drawn newspaper cartoon: bold clean ink outlines, flat vivid colors, simple cel shading. "
          "Plain pure white background. No text, no letters, no logos, no watermark. Illustration, not a photograph.")


def conf(c):
    return dict({"por_corrida": 12, "gestos": list(GESTOS), "personas_por_corrida": 3, "extra": {}, "rasgos": {},
                 "solo_sin_foto_libre": True},
                **((c.get("fx") or {}).get("caricaturas") or {}))


def _pais(c):
    """Para desempatar homónimos en Wikidata: Argentina (Q414) en Vara, Estados Unidos (Q30) en Liberty."""
    from . import canal
    return "Q30" if canal.idioma(c) == "en" else "Q414"


# ---------------------------------------------------------------------------
# 1. FOTO DE REFERENCIA CON LICENCIA LIBRE
# ---------------------------------------------------------------------------
def _wd(**p):
    r = requests.get("https://www.wikidata.org/w/api.php", params=dict(p, format="json"), headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def _claims(ent, prop):
    return [((s.get("mainsnak") or {}).get("datavalue") or {}).get("value") for s in (ent.get("claims") or {}).get(prop, [])]


def foto_wikidata(nombre, pais="Q414"):
    """Archivo de Commons de la foto oficial (P18) de la persona, o None si no hay o es ambiguo."""
    res = _wd(action="wbsearchentities", search=nombre, language="es", type="item", limit=7).get("search", [])
    if not res:
        return None
    ents = _wd(action="wbgetentities", ids="|".join(x["id"] for x in res), props="claims").get("entities", {})
    cands = []
    for x in res:
        e = ents.get(x["id"]) or {}
        humano = any(isinstance(v, dict) and v.get("id") == "Q5" for v in _claims(e, "P31"))
        fotos = [v for v in _claims(e, "P18") if isinstance(v, str)]
        if humano and fotos:
            local = any(isinstance(v, dict) and v.get("id") == pais for v in _claims(e, "P27"))
            cands.append((local, fotos[0]))
    if not cands:
        return None
    locales = [f for l, f in cands if l]
    if len(cands) == 1:
        return cands[0][1]
    if len(locales) == 1:
        return locales[0]
    log("  %s: nombre ambiguo en Wikidata (%d personas con foto): no adivino" % (nombre, len(cands)))
    return None


def info_commons(archivo):
    """URL (miniatura de 900 px), autor y licencia de un archivo de Commons. None si la licencia no es libre."""
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
        "action": "query", "titles": "File:" + archivo, "prop": "imageinfo", "iiprop": "url|extmetadata",
        "iiurlwidth": 900, "format": "json"})
    r.raise_for_status()
    pag = next(iter(r.json().get("query", {}).get("pages", {}).values()), {})
    ii = (pag.get("imageinfo") or [{}])[0]
    md = ii.get("extmetadata") or {}
    val = lambda k: re.sub(r"<[^>]+>", "", html.unescape((md.get(k) or {}).get("value", ""))).strip()
    lic = val("LicenseShortName")
    if not LIC_OK.search(lic) or LIC_MAL.search(lic):
        log("  %s: licencia '%s' no es libre, la descarto" % (archivo, lic))
        return None
    return {"url": ii.get("thumburl") or ii.get("url"), "pagina": ii.get("descriptionurl", ""), "archivo": archivo,
            "autor": val("Artist")[:120] or "autor desconocido", "licencia": lic, "licencia_url": val("LicenseUrl")}


def _desde_bancos(nombre):
    """Plan B: fotos libres de esa persona que vl/bancos.py ya bajó de Commons (con su crédito)."""
    try:
        from vl import bancos
        if not bancos.variantes(nombre):
            bancos.foto_persona(nombre)                     # la baja de Commons si todavía no estaba
        cat = bancos.catalogo()
        out = []
        for k in bancos.variantes(nombre):
            v = cat[k]
            cred = v.get("credito", "")
            if "commons" not in norm(cred):          # solo Commons (las de Pexels casi nunca son de una persona real)
                continue
            m = re.search(r"Foto: (.*?) · Wikimedia Commons \((.*?)\)", cred)
            out.append({"ruta": os.path.join(RAIZ, v["archivo"]), "autor": m.group(1) if m else cred,
                        "licencia": m.group(2) if m else "", "pagina": v.get("pagina", ""), "archivo": os.path.basename(v["archivo"])})
        return out
    except Exception as e:
        log("  bancos:", str(e)[:100])
        return []


def recorte_cara(datos, minimo=40):
    """Cabeza y hombros de la ÚNICA cara de la foto, achicado a menos de 512 px (límite del modelo).
    Devuelve bytes PNG, o None si hay 0 o varias caras."""
    from PIL import Image
    im = Image.open(io.BytesIO(datos)).convert("RGB")
    caras = None
    try:
        import cv2, numpy as np
        g = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2GRAY)
        det = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
        if det.empty():
            raise RuntimeError("falta el modelo de caras (instalar opencv-python-headless<5)")
        caras = det.detectMultiScale(g, scaleFactor=1.1, minNeighbors=6, minSize=(max(minimo, g.shape[1] // 14),) * 2)
    except Exception as e:
        log("  (sin detector de caras: %s; uso la foto entera)" % str(e)[:60])
        if minimo > 40:
            return None                   # para miniaturas de YouTube el detector es obligatorio
    if caras is not None:
        if len(caras) != 1:
            log("  la foto tiene %d caras: la descarto" % len(caras))
            return None
        x, y, w, h = [int(v) for v in caras[0]]
        cx, cy, lado = x + w / 2, y + h * 0.75, w * 2.6          # incluye pelo, cuello y hombros
        caja = (max(0, cx - lado / 2), max(0, cy - lado * 0.55), min(im.width, cx + lado / 2), min(im.height, cy + lado * 0.45))
        im = im.crop(tuple(int(v) for v in caja))
    im.thumbnail((500, 500))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def referencia(nombre, c):
    """(bytes de la cara, crédito) con licencia libre, o (None, motivo)."""
    try:
        f = foto_wikidata(nombre, _pais(c))
        if f:
            info = info_commons(f)
            if info and info.get("url"):
                r = requests.get(info["url"], headers=UA, timeout=60)
                r.raise_for_status()
                cara = recorte_cara(r.content)
                if cara:
                    return cara, info
    except Exception as e:
        log("  Wikidata/Commons:", str(e)[:120])
    for alt in _desde_bancos(nombre):
        try:
            cara = recorte_cara(open(alt["ruta"], "rb").read())
            if cara:
                return cara, alt
        except Exception:
            pass
    return None, "no encontré una foto con licencia libre y una sola cara"


# ---------------------------------------------------------------------------
# 2. DIBUJO CON CLOUDFLARE WORKERS AI
# ---------------------------------------------------------------------------
def dibujar(prompt, imagen=None, seed=None):
    """Una imagen de Cloudflare Workers AI. imagen: PNG (o lista de hasta 4) de menos de 512 px que el modelo toma de referencia."""
    cuenta, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(), os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if not cuenta or not token:
        raise RuntimeError("faltan los secretos CLOUDFLARE_ACCOUNT_ID y CLOUDFLARE_API_TOKEN")
    campos = {"prompt": (None, prompt + DIBUJO), "width": (None, "768"), "height": (None, "1024")}
    for i, im in enumerate(([imagen] if isinstance(imagen, bytes) else list(imagen or []))[:4]):
        campos["input_image_%d" % i] = ("ref%d.png" % i, im, "image/png")
    if seed is not None:
        campos["seed"] = (None, str(seed))
    r = requests.post("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s" % (cuenta, MODELO),
                      headers={"Authorization": "Bearer " + token}, files=campos, timeout=180)
    if r.status_code == 429 or (r.status_code >= 400 and "neuron" in r.text.lower()):
        raise RuntimeError("se terminó el cupo gratis de hoy de Cloudflare (vuelve mañana)")
    if r.status_code >= 400:
        raise RuntimeError("Cloudflare %d: %s" % (r.status_code, r.text[:200]))
    if r.headers.get("content-type", "").startswith("image/"):
        return r.content
    j = r.json()
    img = (j.get("result") or {}).get("image") or j.get("image")
    if not img:
        raise RuntimeError("Cloudflare no devolvió imagen: %s" % str(j)[:200])
    return base64.b64decode(img)


def _chico(png):
    """El dibujo base achicado a menos de 512 px, para usarlo de referencia de los otros gestos."""
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im.thumbnail((500, 500))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


# ---------------------------------------------------------------------------
# 2a. FOTOS DE MODELO (sin foto libre): miniaturas de YouTube con el nombre en el título
# ---------------------------------------------------------------------------
# Las fotos NO se publican ni se guardan en el repositorio: son el modelo que mira el dibujante, como hace cualquier
# caricaturista. Se usan 3 a la vez para que el dibujo no salga de ninguna foto en particular.
VERIFICAR = """Estas {n} caras salen de miniaturas de videos de YouTube cuyo título nombra a {nombre}.
{desc}Agrupá las caras que son claramente la MISMA persona. Devolvé el grupo más grande (mínimo 2) que corresponde a {nombre}
según el título{y_desc}. Descartá caras borrosas, de perfil, tapadas o de otras personas. Si hay descripción, EXCLUÍ toda cara
que no coincida en pelo (largo, color, calvicie), barba o anteojos, aunque esté en el mismo video: suele ser un invitado o
el compañero de programa. Si no hay un grupo claro, devolvé [].
Respondé SOLO este JSON: {{"misma_persona": [<índices empezando en 0, la mejor primero>], "seguro": true/false, "motivo": "..."}}"""


def fotos_modelo(nombre, c, rasgos_es=""):
    """Hasta 3 recortes de cara (PNG < 512 px) de la misma persona, verificados por la IA. ([], motivo) si no hay."""
    vids = videos_youtube(nombre, n=15)
    caras, urls = [], []
    for u in vids:
        vid = u.split("v=")[-1]
        for calidad in ("maxresdefault", "hqdefault"):
            try:
                r = requests.get("https://i.ytimg.com/vi/%s/%s.jpg" % (vid, calidad), headers=UA, timeout=30)
                if r.status_code != 200 or len(r.content) < 5000:
                    continue
                cara = recorte_cara(r.content, minimo=90)
                if cara:
                    caras.append(cara); urls.append(u)
                break
            except Exception:
                continue
        if len(caras) >= 6:
            break
    if len(caras) < 2:
        return [], [], "no encontré al menos 2 miniaturas con una sola cara de %s" % nombre
    from . import ia
    partes = []
    for i, cara in enumerate(caras):
        partes += [{"text": "Cara %d:" % i}, {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(cara).decode()}}]
    desc = ("Descripción de %s sacada de un video donde un zócalo lo identifica: %s\n" % (nombre, rasgos_es)) if rasgos_es else ""
    partes.append({"text": VERIFICAR.format(n=len(caras), nombre=nombre, desc=desc, y_desc=" y a esa descripción" if rasgos_es else "")})
    try:
        j, _ = ia.llamar(c, partes, tipo="rapido", temperatura=0.1)
    except Exception as e:
        return [], [], "la IA no pudo verificar las caras: %s" % str(e)[:100]
    idx = [i for i in (j.get("misma_persona") or []) if isinstance(i, int) and 0 <= i < len(caras)]
    if not j.get("seguro") or len(idx) < 2:
        return [], [], "las miniaturas no muestran con seguridad a la misma persona (%s)" % str(j.get("motivo", ""))[:100]
    idx = idx[:3]
    return [caras[i] for i in idx], [urls[i] for i in idx], ""


# ---------------------------------------------------------------------------
# 2b. RASGOS EN TEXTO (para quien no tiene foto libre)
# ---------------------------------------------------------------------------
PEDIDO_RASGOS = """Necesito describir a {nombre} para que un caricaturista lo dibuje SIN ver ninguna foto.
Mirá este video. Primero decidí si {nombre} aparece en cámara y si estás SEGURO de cuál de las personas es: porque un zócalo
muestra su nombre, porque es el conductor del programa que lleva su nombre o porque lo presentan por su nombre. Si dudás, seguro=false.
Si estás seguro, describí solo su aspecto físico, con datos concretos y visibles (nada de opiniones):
sexo, edad aproximada, contextura, forma de la cara, pelo (color, largo, peinado, entradas o calvicie), barba o bigote
(forma y color), cejas, nariz, anteojos (forma y color del marco), ropa típica en el programa y su gesto o postura típica.
Respondé SOLO este JSON:
{{"aparece": true/false, "seguro": true/false, "como_lo_identificaste": "...", "minuto": "mm:ss",
 "pelo": "<largo, color y peinado, ej. corto, gris, peinado hacia atrás / calvo>", "barba": "<no / barba candado gris / bigote…>",
 "anteojos": "<no / sí: forma y color>",
 "rasgos_en": "<50 a 80 palabras en inglés, frases cortas, empezando por sexo y edad>", "rasgos_es": "<lo mismo en castellano>"}}"""


CONTROL = """Esta caricatura tiene que representar a {nombre}, cuya descripción (sacada de un video donde un zócalo lo identifica) es:
{desc}
Compará SOLO lo verificable: pelo (largo, color, peinado o calvicie), barba o bigote, anteojos, edad aproximada y sexo.
La exageración de caricatura está permitida; contradecir la descripción no (ej. pelo largo si es corto, barba si está afeitado,
anteojos si no usa). Respondé SOLO este JSON: {{"coincide": true/false, "diferencias": "<en inglés, cortas, para corregir el dibujo>"}}"""


def coincide(png, desc, nombre, c):
    """La IA compara el dibujo con la descripción. (True, '') si coincide. Si la IA no responde, no se frena."""
    from . import ia
    try:
        j, _ = ia.llamar(c, [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(_chico(png)).decode()}},
                             {"text": CONTROL.format(nombre=nombre, desc=desc)}], tipo="rapido", temperatura=0.1)
        return bool(j.get("coincide")), str(j.get("diferencias", ""))
    except Exception as e:
        log("  (control del dibujo sin IA: %s)" % str(e)[:80])
        return True, ""


def videos_youtube(nombre, n=4):
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        return []
    r = requests.get("https://www.googleapis.com/youtube/v3/search", timeout=30, params={
        "part": "snippet", "q": nombre, "type": "video", "maxResults": n, "relevanceLanguage": "es",
        "videoEmbeddable": "true", "key": key})
    if r.status_code != 200:
        log("  YouTube:", r.text[:120])
        return []
    toks = [t for t in norm(nombre).split() if len(t) > 2]
    out = []
    for it in r.json().get("items", []):
        tit = norm((it.get("snippet") or {}).get("title", ""))
        if all(t in tit for t in toks):                          # el nombre completo en el título del video
            out.append("https://www.youtube.com/watch?v=" + it["id"]["videoId"])
    return out


def rasgos(nombre, c):
    """(texto en inglés para el dibujo, {fuente, rasgos_es}) o (None, motivo)."""
    manual = next((v for k, v in (conf(c).get("rasgos") or {}).items() if norm(k) == norm(nombre)), None)
    if manual:
        return manual, {"fuente": "config.json (rasgos escritos a mano)", "rasgos_es": manual}
    from . import ia
    for url in videos_youtube(nombre):
        try:
            j, _ = ia.video_json(c, url, PEDIDO_RASGOS.format(nombre=nombre), hasta_seg=240)
        except Exception as e:
            log("  IA (rasgos):", str(e)[:140])
            continue
        if isinstance(j, dict) and j.get("aparece") and j.get("seguro") and len(j.get("rasgos_en", "")) > 60:
            log("  rasgos sacados de %s (%s)" % (url, str(j.get("como_lo_identificaste", ""))[:80]))
            clave = "Hair: %s. Facial hair: %s. Glasses: %s." % (j.get("pelo", "?"), j.get("barba", "?"), j.get("anteojos", "?"))
            return j["rasgos_en"], {"fuente": "%s (min %s)" % (url, j.get("minuto", "?")),
                                    "rasgos_es": "%s Pelo: %s. Barba: %s. Anteojos: %s." % (j.get("rasgos_es", ""), j.get("pelo", "?"),
                                                                                           j.get("barba", "?"), j.get("anteojos", "?")),
                                    "clave_en": clave, "identificado": j.get("como_lo_identificaste", "")}
    return None, ("no encontré un video donde se lo identifique con seguridad: escribí sus rasgos en config.json → "
                  "fx.caricaturas.rasgos")


# ---------------------------------------------------------------------------
# 3. QUIÉN, APROBACIÓN Y CRÉDITOS
# ---------------------------------------------------------------------------
def personas(c):
    """{nombre: clave} de vl/fotos.py + config fx.caricaturas.extra."""
    out = {}
    try:
        from vl.fotos import PERSONAS
        out = {n.split(" (")[0]: k for n, (k, _) in PERSONAS.items()}
    except Exception:
        pass
    for n, k in (conf(c).get("extra") or {}).items():
        out[n] = k or slug(n)
    return out


def base_archivo(nombre, clave):
    """'eduardo-feinmann' (+ la clave si no está incluida): así lo encuentran visual.py e imagenes.persona_de."""
    b = slug(nombre, 40)
    if not all(p in b.split("-") for p in clave.split("-")):
        b += "-" + clave
    return b


def tiene_caricatura(base):
    return bool(glob.glob(os.path.join(FOTOS, base + "-caricatura-*.png")) or glob.glob(os.path.join(PEND, base + "-caricatura-*.png")))


def tiene_foto_propia(clave):
    partes = clave.split("-")
    for f in glob.glob(os.path.join(FOTOS, "*.*")):
        t = re.sub(r"[^a-z0-9]+", "-", norm(os.path.splitext(os.path.basename(f))[0])).split("-")
        if all(p in t for p in partes) and "caricatura" not in t:
            return True
    return False


NOMBRE = re.compile(r"^([A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?: (?:de |del |la )?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){1,3})")


def prioridad(c):
    """Personas sin foto propia ni caricatura, de la más nombrada a la menos. Suma las que pidieron los guiones
    ('foto_que_falta', ej. "Pablo Duggan en Radio 10" → Pablo Duggan)."""
    e = leer_estado()
    dem = e.get("fotos_demanda", {})
    previas = leer_json(ESTADO, {"personas": {}}).get("personas", {})
    todos = personas(c)
    peso = {n: sum(len(v) for k, v in dem.items() if k.split(" (")[0] == n) for n in todos}
    for n0, v in leer_json(os.path.join(DATOS, "caras_faltantes.json"), {}).items():   # fx/caras.py: hablan y no tienen foto libre
        n = next((x for x in todos if norm(x) == norm(n0)), n0.strip())
        if len(n.split()) >= 2:
            todos.setdefault(n, slug(n))
            peso[n] = peso.get(n, 0) + 3 * int((v or {}).get("veces", 1))
    for p in (e.get("fotos_pedidas") or {}).values():
        m = NOMBRE.match((p.get("texto") or "").strip())
        if m and len(m.group(1).split()) >= 2:
            n = next((x for x in todos if norm(x) == norm(m.group(1))), m.group(1))
            todos.setdefault(n, slug(n))
            peso[n] = peso.get(n, 0) + 2 * int(p.get("n", 1))   # un guion que la necesitó pesa más que una mención
    hace = lambda d: iso(ahora() - datetime.timedelta(days=d))
    out = []
    for nombre, clave in todos.items():
        if tiene_caricatura(base_archivo(nombre, clave)) or tiene_foto_propia(clave):
            continue
        p = previas.get(nombre) or {}
        if p.get("estado") == "rechazada" or (p.get("estado") == "sin_referencia" and p.get("fecha", "") > hace(7)) \
                or (p.get("estado") == "tiene_foto_libre" and p.get("fecha", "") > hace(30)):
            continue
        out.append((peso.get(nombre, 0), nombre, clave))
    return [(nm, cl) for n, nm, cl in sorted(out, key=lambda x: -x[0])]


def _creditos(est):
    lin = ["# Créditos de las caricaturas", "",
           "Las caricaturas son ilustraciones propias del canal. Las que se dibujaron a partir de una foto con licencia libre",
           "de Wikimedia Commons nombran acá al autor de esa foto (las basadas en fotos CC BY-SA quedan bajo CC BY-SA).", ""]
    for nombre, d in sorted(est.get("personas", {}).items()):
        if d.get("estado") in ("pendiente", "aprobada") and d.get("modo") == "foto_libre":
            lin.append("- **%s**: foto de referencia de %s, %s. %s" % (nombre, d.get("autor", "?"), d.get("licencia", "?"), d.get("pagina", "")))
    os.makedirs(CARPETA, exist_ok=True)
    open(CREDITOS, "w", encoding="utf-8").write("\n".join(lin) + "\n")


def hacer(nombre, clave, c, cupo, pedida=False):
    b = conf(c)
    base = base_archivo(nombre, clave)
    log("🎨 %s" % nombre)
    est = leer_json(ESTADO, {"personas": {}})
    cara, info = referencia(nombre, c)
    if cara is not None and b["solo_sin_foto_libre"] and not pedida:
        try:
            from vl import bancos
            bancos.foto_persona(nombre)                     # que la foto libre quede en el banco para los reels
        except Exception:
            pass
        est["personas"][nombre] = {"estado": "tiene_foto_libre", "fecha": iso(), "autor": info.get("autor", ""),
                                   "licencia": info.get("licencia", ""), "pagina": info.get("pagina", "")}
        guardar_json(ESTADO, est)
        log("  ✓ tiene foto libre (%s): se usa esa, no hace falta caricatura" % info.get("licencia", ""))
        return 0
    seed = zlib.crc32(base.encode()) % 100000
    gestos = b["gestos"][:cupo]
    if cara is not None:                               # pedida a mano y con foto libre: se dibuja desde la foto
        prompts = [(g, ESTILO_FOTO.format(gesto=GESTOS[g]), cara) for g in gestos]
        datos = {"modo": "foto_libre", "autor": info.get("autor", ""), "licencia": info.get("licencia", ""),
                 "pagina": info.get("pagina", ""), "archivo_ref": info.get("archivo", "")}
    else:
        txt, meta = rasgos(nombre, c)                  # descripción: ayuda a verificar las fotos y es el plan B
        refs, urls, motivo = fotos_modelo(nombre, c, (meta or {}).get("rasgos_es", "") if txt else "")
        regla = ""
        if txt:
            regla = ("MANDATORY appearance (this overrides the images): %s %s " % ((meta or {}).get("clave_en", ""), txt.strip().rstrip(".") + "."))
        if refs:
            n = len(refs)
            nombres = ", ".join("image %d" % i for i in range(n))
            prompts = [(gestos[0], ESTILO_REFS.format(refs=nombres, gesto=GESTOS[gestos[0]]) + regla, refs)]
            prompts += [(g, ESTILO_GESTO.format(gesto=GESTOS[g]) + "Images 1 and 2 show the real person, for reference only. " + regla,
                         ["BASE"] + refs[:2]) for g in gestos[1:]]
            datos = {"modo": "fotos_modelo", "fuente": " ".join(urls), "rasgos_es": (meta or {}).get("rasgos_es", "") if txt else "",
                     "rasgos_en": txt or ""}
            log("  modelo: %d miniaturas verificadas" % n)
        elif txt:
            log("  sin fotos de modelo (%s): dibujo desde la descripción" % motivo)
            prompts = [(gestos[0], ESTILO_TEXTO.format(rasgos=txt.strip().rstrip("."), gesto=GESTOS[gestos[0]]), None)]
            prompts += [(g, ESTILO_GESTO.format(gesto=GESTOS[g]) + regla, ["BASE"]) for g in gestos[1:]]
            datos = dict(meta, modo="rasgos", rasgos_en=txt)
        else:
            est["personas"][nombre] = {"estado": "sin_referencia", "motivo": "%s; %s" % (motivo, meta), "fecha": iso()}
            guardar_json(ESTADO, est)
            log("  ✗ %s" % motivo)
            return 0
    os.makedirs(PEND, exist_ok=True)
    for f in glob.glob(os.path.join(PEND, base + "-*")):
        os.remove(f)
    if cara is not None:
        open(os.path.join(PEND, base + "-referencia.png"), "wb").write(cara)   # para comparar al aprobar
    hechas, base_png = 0, None
    for gesto, prompt, ref in prompts:
        if isinstance(ref, list) and "BASE" in ref:
            if not base_png:
                break
            ref = [_chico(base_png) if x == "BASE" else x for x in ref]
        try:
            png = dibujar(prompt, ref, seed=seed)
            if base_png is None and datos.get("rasgos_es"):          # el primer dibujo define al personaje: se controla
                ok, dif = coincide(png, datos["rasgos_es"], nombre, c)
                if not ok:
                    log("  ✗ el dibujo no coincide (%s): lo rehago" % dif[:120])
                    png = dibujar(prompt + "Fix these differences: %s. " % dif, ref, seed=seed + 1)
                    ok, dif = coincide(png, datos["rasgos_es"], nombre, c)
                    if not ok:
                        log("  ✗ tampoco coincide (%s): no entrego caricaturas que no se parecen" % dif[:120])
                        est["personas"][nombre] = {"estado": "sin_referencia", "fecha": iso(),
                                                   "motivo": "el dibujo no coincidió con la descripción: escribí sus rasgos en config.json"}
                        guardar_json(ESTADO, est)
                        return 0
        except Exception as e:
            log("  ✗ %s: %s" % (gesto, str(e)[:160]))
            if "cupo" in str(e):
                break
            continue
        base_png = base_png or png
        open(os.path.join(PEND, "%s-caricatura-%s.png" % (base, gesto)), "wb").write(png)
        hechas += 1
        log("  ✓ %s" % gesto)
    if hechas:
        open(os.path.join(PEND, base + "-fuente.txt"), "w", encoding="utf-8").write(
            "%s\nModo: %s\nFuente: %s\nRasgos: %s\n" % (nombre, datos["modo"], datos.get("fuente") or datos.get("pagina", ""),
                                                       datos.get("rasgos_es") or datos.get("licencia", "")))
        est["personas"][nombre] = dict(datos, estado="pendiente", base=base, fecha=iso())
        guardar_json(ESTADO, est)
        _creditos(est)
    return hechas


def aprobar(lista, si=True):
    est = leer_json(ESTADO, {"personas": {}})
    pend = {n: d for n, d in est["personas"].items() if d.get("estado") == "pendiente"}
    elegidos = list(pend) if norm(lista).strip() in ("todas", "todos", "all") else [x.strip() for x in lista.split(",") if x.strip()]
    for n in elegidos:
        d = next((pend[k] for k in pend if norm(k) == norm(n)), None)
        if not d:
            log("No hay caricaturas pendientes de '%s'" % n)
            continue
        for f in glob.glob(os.path.join(PEND, d["base"] + "-*")):
            if si and "-caricatura-" in f:
                shutil.move(f, os.path.join(FOTOS, os.path.basename(f)))
            else:
                os.remove(f)
        d["estado"] = "aprobada" if si else "rechazada"
        log(("✓ Aprobadas: %s" if si else "✗ Rechazadas: %s") % n)
    guardar_json(ESTADO, est)
    _creditos(est)


def estado():
    est = leer_json(ESTADO, {"personas": {}})
    for e in ("aprobada", "pendiente", "sin_referencia", "tiene_foto_libre", "rechazada"):
        q = sorted(n for n, d in est["personas"].items() if d.get("estado") == e)
        print("%s (%d): %s" % (e.upper(), len(q), ", ".join(q) or "-"))
    print("FALTAN (por prioridad):", ", ".join(n for n, _ in prioridad(cfg())[:15]) or "-")


def main():
    a = [x for x in sys.argv[1:] if x.strip()]
    c = cfg()
    if a and a[0] == "estado":
        return estado()
    if a and a[0] in ("aprobar", "rechazar"):
        return aprobar(" ".join(a[1:]), si=a[0] == "aprobar")
    b = conf(c)
    cupo = int(os.environ.get("VL_CARICATURAS", b["por_corrida"]))
    if a:
        todos = personas(c)
        cola = [(n, todos.get(n) or next((k for m, k in todos.items() if norm(m) == norm(n)), slug(n))) for n in " ".join(a).split(",") if n.strip()]
        cola = [(n.strip(), k) for n, k in cola]
    else:
        cola = prioridad(c)[:b["personas_por_corrida"]]
    if not cola:
        log("Todas las personas de la lista ya tienen foto o caricatura.")
    total = 0
    for nombre, clave in cola:
        if total >= cupo:
            break
        total += hacer(nombre, clave, c, cupo - total, pedida=bool(a))
    log("Listo: %d caricaturas nuevas en caricaturas/pendientes/. Aprobalas desde Actions → Caricaturas → aprobar." % total)


if __name__ == "__main__":
    main()
