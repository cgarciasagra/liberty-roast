# -*- coding: utf-8 -*-
"""DIBUJOS PROFESIONALES cuando no hay foto buena (pedido del dueño, 09/12).
Si un bloque quedó sin foto (no había foto libre, la que había era mala, no pasó la doble verificación o tenía texto en el
otro idioma), en vez de repetir la del bloque anterior se dibuja una ilustración editorial de lo que se está diciendo.

Reglas:
  · solo escenas, lugares y objetos (el cartel del Banco Central, una góndola, el Congreso, una valija con billetes);
    NUNCA la cara de una persona real: un Milei hecho por IA pasaría por foto falsa. Las personas, solo con fotos reales.
  · siempre el mismo estilo (ilustración editorial), sin letras adentro (estos modelos escriben mal y podría colarse otro idioma).
  · el dibujo pasa por la MISMA doble verificación que las fotos: si no tiene que ver o sale raro, no va.
  · gratis: Cloudflare Workers AI (cuenta sin tarjeta, cupo diario). Sin las claves, no hace nada.
Secretos: CLOUDFLARE_ACCOUNT_ID y CLOUDFLARE_API_TOKEN."""
import os, base64
import requests
from .comun import RAIZ, log, slug

CREDITO = "Illustration"
MODELO_IMG = "@cf/black-forest-labs/flux-1-schnell"
ESTILO = ("professional editorial illustration for a news video, clean modern digital painting, cinematic dramatic lighting, "
          "rich saturated colors, strong depth, high detail, vertical composition, single clear subject. "
          "Absolutely no text, no letters, no words, no numbers, no signs with writing, no logos, no watermark. "
          "No recognizable real people and no faces: people only as anonymous silhouettes seen from behind or far away.")
POR_VIDEO = 3
NOTA_SUCIA = 45      # fotos de banco por debajo de esta nota (borrosas, oscuras, chicas) se cambian por un dibujo


def activo():
    return bool(os.environ.get("CLOUDFLARE_ACCOUNT_ID") and os.environ.get("CLOUDFLARE_API_TOKEN"))


def _url(modelo):
    return "https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s" % (os.environ["CLOUDFLARE_ACCOUNT_ID"].strip(), modelo)


def _h():
    return {"Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"].strip()}


def escena_en_ingles(texto):
    """Qué dibujar, en 8 a 18 palabras en inglés (el modelo de imagen entiende inglés). Un objeto, lugar o situación concreta."""
    from . import escenas
    esc = escenas.escena(texto)
    pedido = ("Describe in 8 to 18 English words ONE concrete visual scene that illustrates this sentence from a political news "
              "video. Only objects, places or situations (e.g. 'a central bank building at dusk with an empty frame on the wall'). "
              "Never a real person's face or name, never text or signs with writing, nothing gory or tragic. "
              "Reply with the description only.\nSentence: " + texto[:500])
    try:
        from . import ia_aux
        d = (ia_aux.texto(pedido, max_tokens=80) or "").strip().strip('"').splitlines()
        if d and len(d[0].split()) >= 4:
            return d[0][:200]
    except Exception as e:
        log("Dibujo: sin descripción de la IA de apoyo (%s)" % str(e)[:100])
    return esc["q"] if esc else None


def dibujar(descripcion):
    """Genera la ilustración y la guarda en el catálogo de fotos de apoyo. Devuelve la clave o None."""
    from PIL import Image
    from io import BytesIO
    from . import bancos
    try:
        r = requests.post(_url(MODELO_IMG), headers=_h(), json={"prompt": descripcion + ". " + ESTILO, "steps": 8}, timeout=120)
        r.raise_for_status()
        im = Image.open(BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB")
    except Exception as e:
        log("Dibujo no disponible (%s)" % str(e)[:150])
        return None
    ind = bancos.catalogo()
    base = "dibujo-" + slug(descripcion, 36)
    nombre, i = base, 1
    while nombre in ind:
        i += 1; nombre = "%s-%d" % (base, i)
    os.makedirs(bancos.AUTO, exist_ok=True)
    dest = os.path.join(bancos.AUTO, nombre + ".jpg")
    im.save(dest, quality=90)
    ind[nombre] = {"tipo": "fondo", "archivo": os.path.relpath(dest, RAIZ), "credito": CREDITO, "dibujo": True,
                   "busqueda": descripcion}
    bancos._guardar(ind)
    log("🎨 Dibujo: %s → %s" % (descripcion, nombre))
    return nombre


def rellenar(g, c, contexto="", verificar=True):
    """Los bloques (que no son audio) que quedaron sin foto, o con una foto de banco sucia, reciben un dibujo verificado. Hasta POR_VIDEO por reel,
    empezando por el gancho (los primeros segundos deciden si la gente se queda)."""
    if not activo() or os.environ.get("VL_SIN_RED"):
        return 0
    from . import imagenes
    cat0 = imagenes.catalogo()

    def sucia(b):
        """Foto de banco (no propia, no de una persona, no toma de video) de mala calidad."""
        k = b.get("imagen")
        if not k or not str(k).startswith("auto-") or k not in cat0 or imagenes.persona_de(k, cat0):
            return False
        return imagenes.calidad(k, cat0) < NOTA_SUCIA

    beats = [b for b in g.get("beats", []) if b.get("visual") != "clip" and (not b.get("imagen") or sucia(b))]
    beats.sort(key=lambda b: (bool(b.get("imagen")), b.get("visual") != "gancho"))   # primero los que no tienen nada
    hechos = 0
    for b in beats:
        if hechos >= POR_VIDEO:
            break
        texto = imagenes._texto_beat(b)
        if len(texto.split()) < 4:
            continue
        desc = escena_en_ingles(texto)
        if not desc:
            continue
        k = dibujar(desc)
        if not k:
            break        # sin cupo o sin servicio: no se insiste en este reel
        cat = imagenes.catalogo()
        if verificar and os.environ.get("GEMINI_API_KEY"):
            ok = imagenes.verificada(k, cat, None, texto + " " + contexto[:200], c)
            if ok is not True:
                log("🎨 Dibujo descartado por la verificación: %s" % k)
                continue
        b["imagen"] = k
        hechos += 1
    if hechos:
        log("🎨 %d bloque(s) con dibujo en vez de quedar sin foto" % hechos)
    return hechos
