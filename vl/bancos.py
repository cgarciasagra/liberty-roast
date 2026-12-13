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
UA = {"User-Agent": "VaraLibertaria/1.0 (https://github.com/cgarciasagra/vara-libertaria; bot de reels)"}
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
                  "religión usada como burla, o si no tiene nada que ver con lo buscado. También apta=false si NO es una fotografía real y actual: dibujo, caricatura, grabado, pintura, ilustración, historieta, afiche antiguo o foto en blanco y negro de época (regla del dueño: nunca caricaturas). Si lo buscado nombra a una persona, tiene que ser ESA persona (no un homónimo: José López ≠ José López Portillo) o una escena del hecho, no otra gente." % q)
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


_CARGO = re.compile(r"^(?:presidente|presidenta|dirigente|empresario|empresaria|conductor|conductora|ministro|ministra|"
                    r"diputado|diputada|senador|senadora|gobernador|gobernadora|intendente|periodista|economista|"
                    r"juez|jueza|fiscal|rector|sindicalista)\s+", re.I)
_NO_NOMBRE = {"banco", "sede", "hotel", "hosteria", "hostería", "universidad", "comodoro", "tribunales", "puerto", "planta",
              "barco", "bolsa", "cancilleria", "cancillería", "carta", "cosecha", "documento", "edificio", "fachada", "hall",
              "linea", "línea", "oro", "propiedades", "recinto", "banderas", "malvinas", "provincial", "diario", "casa",
              "plaza", "congreso", "senado", "camara", "cámara", "palacio", "quinta", "ministerio", "estadio", "calle"}


def parece_persona(q):
    """¿La búsqueda es el nombre de una persona? ('Agustín Salvia', 'Dirigente Daniel Yofra entrevista' → sí;
    'Sede Banco Central', 'confused politician' → no)."""
    q = _CARGO.sub("", (q or "").strip())
    t = [w for w in q.split() if w.lower() not in ("de", "del", "da", "la")]
    if len(t) < 2 or norm(t[0]) in {norm(x) for x in _NO_NOMBRE}:
        return False
    return all(w[:1].isupper() and w[1:].replace("-", "").isalpha() for w in t[:2])


def es_web_de_cosa(k, v, ind=None):
    """11/12 (dueño: "todo debe tener coherencia"): foto bajada de la web ANTES de la regla que no es de una persona real
    (billetes, maletines, fachadas, 'confused politician' de stock). Ya no se ofrece: las cosas y lugares los hace la IA."""
    if v.get("dibujo"):
        return False
    try:
        from .imagenes import persona_de
        if persona_de(k, ind or {k: v}):
            return False
    except Exception:
        pass
    if "pexels" in str(v.get("credito", "")).lower():
        return True     # de stock: aunque sea una cara, no es la de nadie con nombre
    return not parece_persona(v.get("busqueda", ""))


def _guardar(ind):
    os.makedirs(AUTO, exist_ok=True)
    json.dump(ind, open(INDICE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _autor(meta):
    """Autor de Commons sin repeticiones ("Unknown authorUnknown author" viene del HTML) y en castellano si es desconocido."""
    a = _limpiar((meta.get("Artist") or {}).get("value", ""), 80)
    a = re.sub(r"^(.{4,}?)\s*\1$", r"\1", a)
    if not a or re.fullmatch(r"(?i)(unknown( author)?|anonymous|desconocido|author unknown)", a):
        return "autor desconocido"
    return a[:40]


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
        refs = referencias(nombre)
        if refs:      # 13/12 (dueño): se coteja contra fotos de referencia de esa persona, no solo contra lo que "sabe" la IA
            pedido = ("La PRIMERA foto es la que queremos usar. Las otras %d son fotos de REFERENCIA de %s (de Wikipedia/Wikidata). "
                      "Compará la CARA (rasgos, forma de la cara, ojos, nariz, boca, orejas, línea del pelo), no la ropa ni el fondo. "
                      "¿La primera foto muestra claramente a la MISMA persona? Si no se ve bien la cara, si es otra persona parecida, "
                      "un cartel, un dibujo o un grupo donde no se distingue, respondé NO. Respondé solo SI o NO." % (len(refs), nombre))
        else:
            from fx import canal
            pais = {"us": "de EE.UU.", "ar": "ARGENTINA"}.get(canal.pais(cfg()), "")
            pedido = ("¿Esta foto muestra claramente a %s (figura pública %s de la política o los medios; ojo con homónimos de otros países)? Si no se ve bien la cara, "
                      "o es otra persona, o es un cartel, un dibujo o un grupo donde no se distingue, respondé NO. Respondé solo SI o NO." % (nombre, pais))
        partes = [{"inlineData": {"mimeType": "image/jpeg", "data": datos}}] + \
                 [{"inlineData": {"mimeType": "image/jpeg", "data": x}} for x in refs] + [{"text": pedido}]
        for modelo in cfg()["ia"]["modelos_gemini"][:3]:
            r = requests.post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo,
                              json={"contents": [{"parts": partes}],
                                    "generationConfig": {"temperature": 0}},
                              headers={"x-goog-api-key": key}, timeout=60)
            if r.status_code != 200:
                continue
            txt = norm("".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"] if not p.get("thought")))
            return txt.strip().startswith("si")
    except Exception as e:
        log("No pude verificar la foto de %s: %s" % (nombre, str(e)[:100]))
    return None


_REFS = {}


def referencias(nombre, n=2):
    """13/12 (dueño: "las imágenes deben ser cotejadas con otras, aunque tengan derechos, solo para corroborarlas; no se puede
    publicar fotos de alguien que no es"). Fotos de REFERENCIA de una persona para comparar caras: la foto principal de su
    artículo de Wikipedia y la de Wikidata. Se usan SOLO para comparar (nunca se publican ni se guardan en el repositorio),
    así que su licencia no importa. Devuelve [jpeg en base64] (hasta n), o [] si no se encontró a esa persona."""
    if nombre in _REFS:
        return _REFS[nombre]
    out, vistos = [], set()
    try:
        import base64
        from io import BytesIO
        from PIL import Image
        from fx import canal
        from .comun import cfg
        langs = ["en", "es"] if canal.pais(cfg()) == "us" else ["es", "en"]
        ape = norm(nombre).split()[-1]
        urls = []
        for lang in langs:
            j = requests.get("https://%s.wikipedia.org/w/api.php" % lang, headers=UA, timeout=25,
                             params={"action": "query", "titles": nombre, "redirects": 1, "prop": "pageimages|pageprops",
                                     "piprop": "thumbnail|name", "pithumbsize": 500, "format": "json"}).json()
            for pag in ((j.get("query") or {}).get("pages") or {}).values():
                if "missing" in pag or ape not in norm(pag.get("title", "")) or "disambiguation" in (pag.get("pageprops") or {}):
                    continue
                if pag.get("thumbnail", {}).get("source") and pag.get("pageimage") not in vistos:
                    urls.append(pag["thumbnail"]["source"]); vistos.add(pag.get("pageimage"))
                qid = (pag.get("pageprops") or {}).get("wikibase_item")
                if qid:
                    w = requests.get("https://www.wikidata.org/w/api.php", headers=UA, timeout=25,
                                     params={"action": "wbgetclaims", "entity": qid, "property": "P18", "format": "json"}).json()
                    for cl in (w.get("claims") or {}).get("P18", [])[:2]:
                        f = ((cl.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                        if f and f.replace(" ", "_") not in {str(v).replace(" ", "_") for v in vistos}:
                            urls.append("https://commons.wikimedia.org/wiki/Special:FilePath/%s?width=500" % f.replace(" ", "_"))
                            vistos.add(f)
            if len(urls) >= n:
                break
        for u in urls[:n]:
            try:
                r = requests.get(u, headers=UA, timeout=30)
                im = Image.open(BytesIO(r.content)).convert("RGB"); im.thumbnail((384, 384))
                buf = BytesIO(); im.save(buf, "JPEG", quality=82)
                out.append(base64.b64encode(buf.getvalue()).decode())
            except Exception:
                pass
    except Exception as e:
        log("Sin fotos de referencia de %s (%s)" % (nombre, str(e)[:100]))
    _REFS[nombre] = out
    return out


def _wikipedia(q):
    """La foto principal del artículo de Wikipedia de una persona (la más reconocible), si está en Commons con licencia libre.
    Para un nombre propio es mucho más confiable que buscar en Commons (que devuelve homónimos y fotos de grupo)."""
    if not re.match(r"^[A-ZÁÉÍÓÚÑ][\wáéíóúñ'.-]+( [A-ZÁÉÍÓÚÑ][\wáéíóúñ'.-]+){1,3}$", (q or "").strip()):
        return None
    from .comun import cfg
    lang = (cfg().get("youtube") or {}).get("idioma") or "es"
    api = "https://%s.wikipedia.org/w/api.php" % lang
    nombre = None
    qn = re.sub(r"\s+Argentina$", "", q.strip())     # "José López Argentina": se busca con el país, pero el apellido es López
    extras = ({"generator": "search", "gsrsearch": qn + " Argentina", "gsrlimit": 3},) if qn != q.strip() else \
             ({"titles": q, "redirects": 1}, {"generator": "search", "gsrsearch": q, "gsrlimit": 2})
    q = qn
    for extra in extras:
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
    autor = _autor(meta)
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
        autor = _autor(meta)
        out.append({"url": ii.get("thumburl") or ii.get("url"), "pagina": ii.get("descriptionurl"),
                    "credito": "Foto: %s · Wikimedia Commons (%s)" % (autor, lic)})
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
            "credito": "Foto: %s · Pexels" % _limpiar(f.get("photographer", ""), 40)} for f in r.json().get("photos", [])[:3]]
    return out or None


DESCARTADAS = os.path.join(RAIZ, "datos", "fotos_descartadas.json")


def descartadas():
    try:
        return json.load(open(DESCARTADAS, encoding="utf-8"))
    except Exception:
        return {}


def descartar(k, motivo):
    """13/12 (salió una planta, la salvia, como cara de Agustín Salvia): una foto guardada que resultó no ser la persona
    queda descartada para siempre y la próxima vez se busca otra (o va el nombre con monograma)."""
    d = descartadas()
    d[k] = motivo[:200]
    os.makedirs(os.path.dirname(DESCARTADAS), exist_ok=True)
    json.dump(d, open(DESCARTADAS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("🗑️ Foto %s descartada para siempre: %s" % (k, motivo[:120]))


def variantes(q):
    """Las fotos ya bajadas para una búsqueda (la principal y sus alternativas -2, -3…), sin las descartadas."""
    base = "auto-" + slug(q, 40)
    ind, fuera = catalogo(), descartadas()
    return [k for k in ind if (k == base or re.match(re.escape(base) + r"-\d+$", k)) and k not in fuera
            and os.path.exists(os.path.join(RAIZ, ind[k]["archivo"]))]


ARTE_VIEJO = re.compile(r"caricatur|cartoon|engrav|etching|lithograph|print made by|published by|grabado|litograf|"
                        r"ilustraci|illustration|drawing|dibujo|painting|pintura|oil on canvas|óleo|watercolou?r|acuarela|"
                        r"gillray|cruikshank|daumier|hogarth|punch magazine|\b1[5-8]\d\d\b|\b19[0-5]\d\b|siglo xi|century", re.I)


def es_arte_viejo(v):
    """Grabado, caricatura, pintura u obra antigua (no las imágenes de IA, que son fotos hiperrealistas)."""
    if not v or v.get("dibujo") or str(v.get("archivo", "")).split("/")[-1].startswith("dibujo-"):
        return False
    return bool(ARTE_VIEJO.search(" ".join(str(v.get(k, "")) for k in ("credito", "url", "pagina", "titulo", "descripcion", "autor"))))


def buscar(q, evitar=(), variedad=3):
    """Devuelve el nombre de catálogo de una foto de apoyo para la búsqueda q (o None).
    ANTES guardaba UNA sola foto por búsqueda: todos los bloques sobre Milei terminaban con la misma foto de Commons,
    en todos los videos. Ahora guarda hasta 'variedad' fotos distintas por búsqueda y devuelve la menos usada
    que no esté en 'evitar' (las que ya salieron en este video)."""
    q = (q or "").strip()
    if len(q) < 3:
        return None
    from .imagenes import menos_usada
    cat0 = catalogo()
    hechas = [k for k in variantes(q) if not es_arte_viejo(cat0.get(k))]    # las caricaturas viejas guardadas, nunca más
    libres = [k for k in hechas if k not in evitar]
    if libres and (len(hechas) >= variedad or len(libres) > 1 or os.environ.get("VL_SIN_RED")):
        return menos_usada(libres)
    nueva = _bajar(q, catalogo(), excluir={catalogo()[k].get("url") for k in hechas}, n_ya=len(hechas))
    if nueva:
        return nueva
    return menos_usada(libres) if libres else (menos_usada(hechas) if hechas else None)


def escena_ia(q, evitar=()):
    """11/12 (dueño: "todo debe tener coherencia"): la imagen de una COSA o un LUGAR ya no se busca en la web: la hace
    Cloudflare, hiperrealista, y la IA la revisa. Hasta 3 versiones por búsqueda (después rotan). None si no hay cupo."""
    q = (q or "").strip()
    if len(q) < 3 or os.environ.get("VL_SIN_RED"):
        return None
    try:
        from . import dibujos
        from .imagenes import menos_usada
    except Exception:
        return None
    clave = slug(q, 40)
    hechas = [k for k, v in catalogo().items() if v.get("dibujo") and v.get("escena_q") == clave and k not in evitar]
    if len(hechas) >= 3 or not dibujos.activo():
        return menos_usada(hechas) if hechas else None
    k = dibujos.dibujar(q + ", in Argentina, Argentine architecture and streets, plain unmarked walls and surfaces")
    if not k:
        return menos_usada(hechas) if hechas else None
    try:
        from PIL import Image
        ind = catalogo()
        im = Image.open(os.path.join(RAIZ, ind[k]["archivo"])).convert("RGB")
        if es_apta(im, q) is False:
            log("📷 Imagen IA descartada por la revisión: %s" % q)
            return menos_usada(hechas) if hechas else None
        ind[k]["escena_q"] = clave
        _guardar(ind)
    except Exception as e:
        log("No pude revisar la imagen IA (%s): %s" % (q, str(e)[:80]))
    return k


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
    # Vara es argentina: primero se busca con "Argentina" (09/12: "José López" sin país trajo a José López Portillo, de México)
    con_pais = [q + " Argentina"] if "argentin" not in norm(q) else []
    intentos = con_pais + [q] + ([" ".join(palabras[:3])] if len(palabras) > 3 else []) + ([" ".join(palabras[:2])] if len(palabras) > 2 else [])
    for consulta in intentos:   # si la búsqueda es muy específica, se prueba más corta
        if persona and consulta not in (q, q + " Argentina"):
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
    if hallado:   # 11/12 (dueño: "nunca esas caricaturas, jamás"): fuera grabados, caricaturas, pinturas y obras antiguas
        hallado = [x for x in hallado if not ARTE_VIEJO.search(" ".join(str(v) for v in x.values()))] or None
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
        if persona:
            # 13/12: antes solo se descartaba si la IA decía "no"; si no podía verificar (sin cupo, error) la foto pasaba
            # igual, y así entró una planta (la salvia) como cara de Agustín Salvia. La cara de una persona real se usa
            # SOLO si la IA confirma que es ella; si no, va su nombre con monograma (nunca la cara equivocada).
            ok = es_la_persona(im, persona)
            if ok is not True:
                log("🎯 Foto descartada: %s %s (%s)" % ("no es" if ok is False else "no se pudo confirmar que sea", persona,
                                                       cand.get("pagina", "")[:80]))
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
        if b.get("imagen") or not q:
            continue
        if not re.search(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+", str(q)):
            # 09/12: búsqueda genérica ("supermarket aisle", "stock market screen") → traía fotos de stock con carteles en
            # inglés que no tenían que ver. Sin nombre propio no se busca: el bloque sigue con la foto anterior.
            continue
        usadas = {x.get("imagen") for x in g.get("beats", []) if x.get("imagen")}
        n = buscar(str(q), evitar=usadas)
        if n:
            b["imagen"] = n
            cat[n] = catalogo()[n]
    return cat
