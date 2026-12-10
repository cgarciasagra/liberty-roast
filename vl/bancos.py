"""
BANCOS DE IMÁGENES LIBRES · fotos de apoyo con contexto, gratis y con licencia
==============================================================================
Cuando un bloque del guion necesita una imagen que no está en fotos/, la IA pide "buscar_imagen"
(ej. "Congreso de la Nación Argentina", "góndolas de supermercado", "Lula da Silva") y este módulo la busca en:

  1. Wikimedia Commons (gratis, sin clave): fotos reales de políticos, edificios, marchas, lugares.
     Solo licencias libres (dominio público, CC0, CC BY, CC BY-SA). Se muestra el crédito en pantalla,
     como piden esas licencias.
  2. Pexels (gratis, opcional): fotos de stock de calidad (supermercado, billetes, gente, ciudad). Para usarlo
     hay que crear una clave gratis en pexels.com/api y guardarla como secreto PEXELS_API_KEY.

Nunca usa fotos de diarios: tienen derechos de autor y pueden bajar la página.
Las fotos bajadas se guardan en fotos/_auto/ (con su crédito) y se reutilizan.
"""
import os, re, json, html
import requests
from .comun import RAIZ, log, norm, slug

AUTO = os.path.join(RAIZ, "fotos", "_auto")
INDICE = os.path.join(AUTO, "indice.json")
UA = {"User-Agent": "LibertyRoast/1.0 (https://github.com/cgarciasagra/liberty-roast; reels bot)"}
LICENCIAS_OK = re.compile(r"^(cc0|public domain|dominio p|pd\b|no restrictions|cc[- ]by(-sa)?[- ]\d)", re.I)
EVITAR = re.compile(r"\b(logo|map|mapa|flag|bandera|escudo|coat of arms|seal|sello|diagram|chart|grafico|svg|signature|firma)\b", re.I)
# fotos que NUNCA van en un video de humor político: víctimas, memoriales, muerte, tragedias (09/12: en un reel de humor salió
# una foto del memorial "Nunca Más" de desaparecidos, en la portada y en el video).
SENSIBLE = re.compile(r"(?i)nunca\s*m[aá]s|desaparecid|memoria y (verdad|justicia)|memorial|madres de plaza|abuelas de plaza|"
                      r"funeral|velorio|cementerio|cemetery|tumba|tomb|grave\b|ata[uú]d|coffin|cad[aá]ver|corpse|v[ií]ctima|victim|"
                      r"masacre|massacre|holocaust|genocid|atentado|terror|bombing|explosi[oó]n|herid[oa]s?\b|wounded|sangre|blood|"
                      r"\besma\b|centro clandestino|tortura|torture|amia|croma[nñ]|tragedia|tragedy|accidente|crash|incendio|"
                      r"hospital|enferm|ni[nñ]os?\b|children|kids?\b|escuela primaria|refugiad|refugee|guerra|war\b|soldad|muert|dead|death|morgue|"
                      r"nazi|esv[aá]stica|swastika|kkk")


def es_apta(im, q):
    """Mira la foto (IA) antes de usarla: que muestre lo buscado y que no tenga nada ofensivo o de mal gusto para un video
    de humor político. True / False / None (no se pudo mirar)."""
    try:
        import base64, json as _j
        from io import BytesIO
        from .comun import cfg
        from .portadas import _gemini_vision
        buf = BytesIO()
        x = im.copy(); x.thumbnail((640, 640)); x.convert("RGB").save(buf, "JPEG", quality=80)
        pedido = ("Esta foto se va a usar de fondo en un video corto de humor político sobre: «%s».\n"
                  "Respondé SOLO un JSON {\"apta\": true|false, \"motivo\": \"...\"}. apta=false si muestra o alude a: víctimas, "
                  "desaparecidos, memoriales, carteles de derechos humanos o de 'Nunca Más', fotos de personas fallecidas, muerte, "
                  "heridos, sangre, funerales, cementerios, tragedias, atentados, guerra, niños, desnudos, símbolos de odio, "
                  "religión usada como burla, o si no tiene nada que ver con lo buscado. Si lo buscado nombra a una persona, tiene que ser ESA persona (no un homónimo: José López ≠ José López Portillo) o una escena del hecho, no otra gente." % q)
        txt = _gemini_vision([{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
                              {"text": pedido}], cfg())
        m = re.search(r"\{.*\}", txt, re.S)
        j = _j.loads(m.group(0)) if m else {}
        if j.get("apta") is False:
            log("🚫 Foto descartada (%s): %s" % (q[:40], str(j.get("motivo", ""))[:100]))
            return False
        return True if "apta" in j else None
    except Exception as e:
        log("No pude revisar la foto (%s): %s" % (q[:40], str(e)[:100]))
        return None


def catalogo():
    try:
        return json.load(open(INDICE, encoding="utf-8"))
    except Exception:
        return {}


def _guardar(ind):
    os.makedirs(AUTO, exist_ok=True)
    json.dump(ind, open(INDICE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _limpiar(t, n=48):
    t = re.sub(r"<[^>]+>", "", html.unescape(t or "")).strip()
    t = re.sub(r"\s+", " ", t)
    return t[:n]


def _es_persona(q):
    try:
        from .fotos import PERSONAS
        return next((n.split(" (")[0] for n in PERSONAS if norm(n.split(" (")[0]) == norm(q)), None)
    except Exception:
        return None


def es_la_persona(im, nombre):
    """Le pregunta a Gemini (mirando la foto) si es realmente esa persona. True / False / None (no se pudo verificar).
    Evita que, por un homónimo o una foto mal etiquetada en Commons, salga la cara de otra persona."""
    key = os.environ.get("GEMINI_API_KEY_2") or os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    try:
        import base64
        from io import BytesIO
        from .comun import cfg
        buf = BytesIO()
        x = im.copy(); x.thumbnail((768, 768)); x.convert("RGB").save(buf, "JPEG", quality=85)
        datos = base64.b64encode(buf.getvalue()).decode()
        pedido = ("Does this photo clearly show %s (a US public figure in politics or the media)? If the face isn't clearly visible, "
                  "or it's someone else, a sign, a drawing or a group where you can't tell, answer NO. Answer only YES or NO." % nombre)
        for modelo in cfg()["ia"]["modelos_gemini"][:3]:
            r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo,
                              json={"contents": [{"parts": [{"inlineData": {"mimeType": "image/jpeg", "data": datos}}, {"text": pedido}]}],
                                    "generationConfig": {"temperature": 0}},
                              headers={"x-goog-api-key": key}, timeout=60)
            if r.status_code != 200:
                continue
            txt = norm("".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"] if not p.get("thought")))
            return txt.strip().startswith(("yes", "si"))
    except Exception as e:
        log("No pude verificar la foto de %s: %s" % (nombre, str(e)[:100]))
    return None


def _wikipedia(q):
    """La foto principal del artículo de Wikipedia de una persona (la más reconocible), si está en Commons con licencia libre.
    Para un nombre propio es mucho más confiable que buscar en Commons (que devuelve homónimos y fotos de grupo)."""
    if not re.match(r"^[A-ZÁÉÍÓÚÑ][\wáéíóúñ'.-]+( [A-ZÁÉÍÓÚÑ][\wáéíóúñ'.-]+){1,3}$", (q or "").strip()):
        return None
    from .comun import cfg
    lang = (cfg().get("youtube") or {}).get("idioma") or "es"
    api = "https://%s.wikipedia.org/w/api.php" % lang
    nombre = None
    for extra in ({"titles": q, "redirects": 1}, {"generator": "search", "gsrsearch": q, "gsrlimit": 2}):
        j = requests.get(api, headers=UA, timeout=30,
                         params=dict(extra, action="query", prop="pageimages", piprop="name", format="json")).json()
        for pag in sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
            # el artículo tiene que ser de esa persona: el apellido en el título (evita homónimos y artículos de otra cosa)
            if "missing" not in pag and pag.get("pageimage") and norm(q).split()[-1] in norm(pag.get("title", "")):
                nombre = pag["pageimage"]
                break
        if nombre:
            break
    if not nombre or re.search(r"(?i)\.svg$|logo|escudo|firma|signature|flag|bandera", nombre) or SENSIBLE.search(nombre):
        return None
    j = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30,
                     params={"action": "query", "titles": "File:" + nombre, "prop": "imageinfo", "iiprop": "url|extmetadata|size",
                             "iiurlwidth": 1400, "format": "json"}).json()
    p = next(iter((j.get("query") or {}).get("pages", {}).values()), {})
    ii = (p.get("imageinfo") or [{}])[0]
    meta = ii.get("extmetadata") or {}
    lic = _limpiar((meta.get("LicenseShortName") or {}).get("value", ""), 40)
    if not ii.get("url") or not LICENCIAS_OK.match(lic):
        return None
    autor = _limpiar((meta.get("Artist") or {}).get("value", ""), 40) or "autor desconocido"
    return [{"url": ii.get("thumburl") or ii.get("url"), "pagina": ii.get("descriptionurl"),
             "credito": "%s %s · Wikimedia Commons (%s)" % ("Photo:" if lang == "en" else "Foto:", autor, lic)}]


def _commons(q):
    url = "https://commons.wikimedia.org/w/api.php"
    params = {"action": "query", "generator": "search", "gsrsearch": q + " filetype:bitmap", "gsrnamespace": 6,
              "gsrlimit": 15, "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1400, "format": "json"}
    j = requests.get(url, params=params, headers=UA, timeout=30).json()
    pags = sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    palabras = [w for w in norm(q).split() if len(w) > 2]
    out = []
    for p in pags:
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = _limpiar((meta.get("LicenseShortName") or {}).get("value", ""), 40)
        titulo = p.get("title", "")
        desc = _limpiar((meta.get("ImageDescription") or {}).get("value", ""), 400)
        if not LICENCIAS_OK.match(lic) or EVITAR.search(titulo) or SENSIBLE.search(titulo + " " + desc):
            continue
        w, h = ii.get("width", 0), ii.get("height", 0)
        if min(w, h) < 700 or (w / max(h, 1)) > 2.3:
            continue
        # que el título de la foto tenga algo que ver con lo buscado
        if palabras and not any(x in norm(titulo) for x in palabras):
            continue
        if (_es_persona(q) or getattr(_commons, "estricto", False)) and norm(q).split()[-1] not in norm(titulo):   # una persona: el apellido tiene que estar en la foto
            continue
        autor = _limpiar((meta.get("Artist") or {}).get("value", ""), 40) or "autor desconocido"
        out.append({"url": ii.get("thumburl") or ii.get("url"), "pagina": ii.get("descriptionurl"),
                    "credito": "Photo: %s · Wikimedia Commons (%s)" % (autor, lic)})
        if len(out) >= 4:
            break
    return out or None


def _pexels(q):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    r = requests.get("https://api.pexels.com/v1/search", params={"query": q, "per_page": 8, "locale": "es-ES"},
                     headers={"Authorization": key}, timeout=30)
    if r.status_code != 200:
        return None
    out = [{"url": f.get("src", {}).get("large2x") or f.get("src", {}).get("large"), "pagina": f.get("url"),
            "credito": "Photo: %s · Pexels" % _limpiar(f.get("photographer", ""), 40)} for f in r.json().get("photos", [])[:3]]
    return out or None


def variantes(q):
    """Las fotos ya bajadas para una búsqueda (la principal y sus alternativas -2, -3…)."""
    base = "auto-" + slug(q, 40)
    ind = catalogo()
    return [k for k in ind if (k == base or re.match(re.escape(base) + r"-\d+$", k))
            and os.path.exists(os.path.join(RAIZ, ind[k]["archivo"]))]


def buscar(q, evitar=(), variedad=3):
    """Devuelve el nombre de catálogo de una foto de apoyo para la búsqueda q (o None).
    ANTES guardaba UNA sola foto por búsqueda: todos los bloques sobre Milei terminaban con la misma foto de Commons,
    en todos los videos. Ahora guarda hasta 'variedad' fotos distintas por búsqueda y devuelve la menos usada
    que no esté en 'evitar' (las que ya salieron en este video)."""
    q = (q or "").strip()
    if len(q) < 3:
        return None
    from .imagenes import menos_usada
    hechas = variantes(q)
    libres = [k for k in hechas if k not in evitar]
    if libres and (len(hechas) >= variedad or len(libres) > 1 or os.environ.get("VL_SIN_RED")):
        return menos_usada(libres)
    nueva = _bajar(q, catalogo(), excluir={catalogo()[k].get("url") for k in hechas}, n_ya=len(hechas))
    if nueva:
        return nueva
    return menos_usada(libres) if libres else (menos_usada(hechas) if hechas else None)


def foto_persona(nombre):
    """Foto de UNA persona con nombre y apellido (alguien que habla en un clip, o a quien nombra).
    Solo Wikipedia y Commons con el apellido en la foto, y la IA confirma la cara: nunca una foto genérica de stock
    (con el nombre de un político, una cara cualquiera es peor que ninguna)."""
    nombre = re.sub(r"\s+", " ", (nombre or "").strip())
    if len(nombre.split()) < 2:
        return None
    hechas = variantes(nombre)
    if hechas:
        from .imagenes import menos_usada
        return menos_usada(hechas)
    _commons.estricto = True
    try:
        return _bajar(nombre, catalogo(), motores=(_wikipedia, _commons), persona=nombre)
    finally:
        _commons.estricto = False


def _bajar(q, ind, excluir=(), n_ya=0, motores=None, persona=None):
    base = "auto-" + slug(q, 40)
    hallado = None
    palabras = q.split()
    intentos = [q] + ([" ".join(palabras[:3])] if len(palabras) > 3 else []) + ([" ".join(palabras[:2])] if len(palabras) > 2 else [])
    for consulta in intentos:   # si la búsqueda es muy específica, se prueba más corta
        if persona and consulta != q:
            break   # a una persona no se la busca "más corta" (saldría otra gente)
        for motor in (motores or (_wikipedia, _commons, _pexels)):
            try:
                hallado = [x for x in (motor(consulta) or []) if x["url"] not in excluir] or None
            except Exception as e:
                log("Banco de imágenes (%s) falló: %s" % (motor.__name__, e))
            if hallado:
                break
        if hallado:
            break
    if not hallado:
        if not n_ya:
            log("Sin foto libre para: %s" % q)
        return None
    # se bajan las candidatas y se queda la de mejor calidad (nitidez, resolución, contraste)
    from PIL import Image
    from io import BytesIO
    from .imagenes import puntaje_img
    mejor, nota, elegido = None, -1, None
    bajadas = []
    for cand in hallado:
        try:
            r = requests.get(cand["url"], headers=UA, timeout=60)
            r.raise_for_status()
            im = Image.open(BytesIO(r.content)).convert("RGB")
            im.thumbnail((1400, 1400))
            bajadas.append((puntaje_img(im), im, cand))
        except Exception as e:
            log("No pude bajar una foto candidata (%s): %s" % (q, str(e)[:80]))
    persona = persona or _es_persona(q)
    revisadas = 0
    for p, im, cand in sorted(bajadas, key=lambda x: -x[0]):
        if persona and es_la_persona(im, persona) is False:
            log("🎯 Foto descartada: no es %s (%s)" % (persona, cand.get("pagina", "")[:80]))
            continue
        if revisadas < 3:
            revisadas += 1
            if es_apta(im, q) is False:
                continue
        mejor, nota, elegido = im, p, cand
        break
    if mejor is None or (n_ya and nota < 35):     # una alternativa mala no suma variedad: suma fealdad
        return None
    nombre = base if not n_ya else "%s-%d" % (base, n_ya + 1)
    while nombre in ind:
        n_ya += 1; nombre = "%s-%d" % (base, n_ya + 1)
    os.makedirs(AUTO, exist_ok=True)
    dest = os.path.join(AUTO, nombre + ".jpg")
    mejor.save(dest, quality=88)
    ind[nombre] = {"tipo": "fondo", "archivo": os.path.relpath(dest, RAIZ), "credito": elegido["credito"],
                   "pagina": elegido.get("pagina"), "busqueda": q, "url": elegido["url"]}
    _guardar(ind)
    log("Foto de apoyo: %s → %s (%s)" % (q, nombre, elegido["credito"]))
    return nombre


def completar_guion(g, cat):
    """Para cada bloque que pidió 'buscar_imagen' y no tiene imagen propia, busca una libre. Devuelve el catálogo ampliado."""
    for b in g.get("beats", []):
        q = b.pop("buscar_imagen", None)
        if b.get("imagen") or not q or b.get("visual") in ("dato", "comparacion", "lista"):
            continue
        if not re.search(r"\b[A-Z][a-z]+", str(q)):
            # 12/9: generic stock searches ("supermarket aisle", "stock market screen") brought stock photos with unrelated
            # signs. Without a proper name we don't search: the block keeps the previous photo.
            continue
        usadas = {x.get("imagen") for x in g.get("beats", []) if x.get("imagen")}
        n = buscar(str(q), evitar=usadas)
        if n:
            b["imagen"] = n
            cat[n] = catalogo()[n]
    return cat
