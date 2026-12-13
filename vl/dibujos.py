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

# 10/12 (dueño): nada de dibujos ni caricaturas: imágenes REALISTAS, de cine. Como son generadas, el crédito lo dice
# siempre ("Imagen generada con IA") y YouTube las recibe declaradas como contenido sintético (vl/youtube.py).
CREDITO = "Imagen generada con IA"
from . import pais as _pais
_pais.aplicar(globals(), "dibujos")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)
MODELO_IMG = "@cf/black-forest-labs/flux-1-schnell"
PASOS = 4      # flux-schnell está hecho para 1-4 pasos: con 8 cada imagen costaba casi el doble del cupo diario, sin mejora visible
# Todo en POSITIVO: el modelo (flux) no entiende negaciones y lo que se nombra aparece ("not a cartoon" invoca caricaturas,
# "no faces" pone caras). Muestra #341: "never the US Capitol" dibujó el Capitolio.
ESTILO = ("hyperrealistic photograph, photorealistic cinematic still, shot on a full-frame cinema camera, 35mm lens, natural motivated lighting, "
          "shallow depth of field, subtle film grain, realistic skin, textures and colors, documentary news photography, vertical "
          "composition, single clear subject. "
          "Plain unmarked surfaces and blank walls. People appear only as anonymous figures seen from behind or "
          "softly blurred in the background.")
POR_VIDEO = 5      # 10/12: con el control de fotos más exigente, más bloques quedan para dibujo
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
              "If the sentence names a specific place, region or landmark (e.g. the Malvinas Islands, Patagonia, the Obelisco), "
              "the scene MUST show that exact place. "
              "If it names an institution, agency or company (PAMI, ANSES, ARCA/AFIP, a hospital, a supermarket chain, a bank), "
              "never its building, logo or branch: show a generic scene that gives its CONTEXT (PAMI -> an elderly retiree at the "
              "counter of a public health office; ANSES -> retirees waiting in line at a public office; a supermarket -> an aisle "
              "with shelves full of groceries; prices -> grocery products on a shelf). If you are not sure what a word means, "
              "describe the context of the whole sentence, never a guess. "
              "Never a real person's face or name, never text or signs with writing, nothing gory or tragic. "
              "Reply with the description only.\nSentence: " + texto[:500])
    try:
        from . import ia_aux
        d = (ia_aux.texto(pedido, max_tokens=80) or "").strip().strip('"').splitlines()
        if d and len(d[0].split()) >= 4:
            return d[0][:200]
    except Exception as e:
        log("Imagen IA: sin descripción de la IA de apoyo (%s)" % str(e)[:100])
    return esc["q"] if esc else None


def dibujar(descripcion):
    """Genera la ilustración y la guarda en el catálogo de fotos de apoyo. Devuelve la clave o None."""
    from PIL import Image
    from io import BytesIO
    from . import bancos
    try:
        r = requests.post(_url(MODELO_IMG), headers=_h(), json={"prompt": descripcion + ". " + ESTILO, "steps": PASOS}, timeout=120)
        r.raise_for_status()
        im = Image.open(BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB")
    except Exception as e:
        log("Imagen IA no disponible (%s)" % str(e)[:150])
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
    log("📷 Imagen IA: %s → %s" % (descripcion, nombre))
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
                log("📷 Imagen IA descartada por la verificación: %s" % k)
                continue
        b["imagen"] = k
        hechos += 1
    if hechos:
        log("📷 %d bloque(s) con imagen IA en vez de quedar sin foto" % hechos)
    return hechos
