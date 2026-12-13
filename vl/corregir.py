"""
CORREGIR UNA PUBLICACIÓN QUE YA SALIÓ · portada y título, sin volver a publicar el reel
=========================================================================================
12/12 (dueño): el reel del PAMI salió con Eduardo Feinmann en la portada y "FEINMANN EXPUSO..." en el título de YouTube,
y no era él quien hablaba ("parece que es Feinmann quien está en el curro, ojo con eso").

La corrección se describe en datos/correcciones/<id del reel>.json:
  {"texto": "CAYÓ EL CURRO PAMI", "acento": "CURRO",
   "arriba": "<escena en inglés para la IA hiperrealista>"   (o "arriba_archivo": una imagen del repositorio),
   "abajo_archivo": "datos/correcciones/<id>-abajo.jpg",     (la parte de abajo ya compuesta)
   "titulo_youtube": "<título nuevo>"}                         (opcional)

y se aplica con la tarea "corregir" (objetivo = id del reel):
  · arma la portada nueva con el mismo diseño de siempre (pantalla dividida y la frase en el medio);
  · la pone en Facebook y en YouTube, y corrige el título de YouTube si se pidió;
  · reemplaza la portada guardada del reel y deja el aviso con la imagen.
Instagram NO deja cambiar la portada de un reel ya publicado por la API: el aviso explica cómo hacerlo desde la app.
"""
import os, sys, json, shutil
from .comun import RAIZ, DATOS, cfg, log, iso, leer_estado, guardar_estado

CARPETA = os.path.join(DATOS, "correcciones")


def _medio(ruta):
    ab = ruta if os.path.isabs(ruta) else os.path.join(RAIZ, ruta)
    if not os.path.exists(ab):
        raise RuntimeError("No existe %s" % ruta)
    return {"src": ab, "tipo": "foto", "foco": [0.5, 0.45], "credito": ""}


def armar_portada(rid, pedido, c, arriba=None, abajo=None):
    from fx import visual, render, canal
    p = canal.persona(c)
    el = visual.Elector(c)
    if not arriba and pedido.get("arriba"):
        arriba = next(iter(el.escena(pedido["arriba"], n=1)), None)
        if not arriba:
            log("Corregir: la IA no armó la escena de arriba (%s)" % pedido["arriba"][:80])
    if not arriba and pedido.get("arriba_archivo"):
        arriba = _medio(pedido["arriba_archivo"])
    if not arriba:
        raise RuntimeError("No hay imagen para la parte de arriba de la portada")
    abajo = abajo or _medio(pedido["abajo_archivo"])
    salida = os.path.join(RAIZ, "salida")
    os.makedirs(salida, exist_ok=True)
    jpg = os.path.join(salida, rid + ".jpg")
    spec = {"id": "corregir", "dur": 1.0, "words": [{"w": " ", "a": 0.0, "b": 0.5}],
            "canal": {"marca": p["marca"], "mayus": True, "tema": p["tema"], "idioma": p["idioma"]},
            "beats": [{"tipo": "frase", "t0": 0, "t1": 1.0, "pantalla": "", "media": [abajo]}],
            "portada": {"texto": pedido["texto"], "acento": pedido.get("acento", ""), "imagen": arriba, "imagen2": abajo}}
    render.render("corregir", spec, None, os.path.join(salida, "corregir.mp4"), fps=10, portada=jpg)
    if not os.path.exists(jpg):
        raise RuntimeError("No se generó la portada")
    return jpg


def aplicar(rid):
    c = cfg()
    arch = os.path.join(CARPETA, rid + ".json")
    if not os.path.exists(arch):
        raise RuntimeError("No hay corrección pedida para %s (falta %s)" % (rid, os.path.relpath(arch, RAIZ)))
    pedido = json.load(open(arch, encoding="utf-8"))
    est = leer_estado()
    r = (est.get("reels") or {}).get(rid)
    if not r:
        raise RuntimeError("No encontré el reel %s" % rid)
    jpg = armar_portada(rid, pedido, c)
    hecho, fallas = [], []
    from . import meta, youtube, github
    if r.get("facebook_id"):
        try:
            meta.portada_facebook(r["facebook_id"], jpg, meta.token_pagina())
            hecho.append("portada de Facebook")
        except Exception as e:
            fallas.append("Facebook: %s" % str(e)[:200])
    if r.get("youtube_id") and youtube.activo():
        try:
            youtube.miniatura(r["youtube_id"], jpg)
            hecho.append("miniatura de YouTube")
        except Exception as e:
            fallas.append("miniatura de YouTube: %s" % str(e)[:200])
        if pedido.get("titulo_youtube"):
            try:
                youtube.cambiar_titulo(r["youtube_id"], pedido["titulo_youtube"])
                r["titulo_youtube"] = pedido["titulo_youtube"]
                hecho.append("título de YouTube")
            except Exception as e:
                fallas.append("título de YouTube: %s" % str(e)[:200])
    url = ""
    if github.activo():
        try:
            github.borrar_asset(rid + ".jpg")
            github.subir_asset(jpg)
            url = github.url_asset(rid + ".jpg") or ""
            hecho.append("portada guardada del reel")
        except Exception as e:
            fallas.append("portada guardada: %s" % str(e)[:200])
    r.setdefault("correcciones", []).append({"t": iso(), "hecho": hecho, "fallas": fallas})
    guardar_estado(est)
    texto = ("**Corrección aplicada al reel %s**\n\n✅ %s\n%s\n\n![portada nueva](%s)\n\n"
             "**Instagram** no deja cambiar la portada de un reel ya publicado desde la API. Desde la app: abrí el reel → "
             "los tres puntos → *Editar* → *Editar portada* → *Agregar desde la galería* y elegí esta imagen (descargala "
             "desde el enlace).\n\n%s" % (rid, " · ".join(hecho) or "nada", ("❌ " + " · ".join(fallas)) if fallas else "", url, url))
    log(texto.replace("\n\n", " · ")[:600])
    if github.activo():
        if r.get("issue"):
            github.comentar(r["issue"], texto)
        else:
            github.avisar("🖼️ Portada corregida: %s" % rid, texto)
    return not fallas


# ---------------------------------------------------------------------------
# REHACER UNA PORTADA RECHAZADA EN EL AVISO DE APROBACIÓN (12/12, dueño: "¿se rehace y me la manda hasta que la apruebe?")
# ---------------------------------------------------------------------------
def recortar_sobre_caras(origen, destino, alto_rel=0.80):
    """12/12 (dueño: "que se vean lo más completas posible las caras"): de un cuadro vertical, la franja apaisada para la
    mitad de abajo de la portada, centrada en las caras (con margen para frente y mentón)."""
    from PIL import Image
    from fx.render import foco_caras
    im = Image.open(origen)
    w, h = im.size
    alto = int(w * alto_rel)
    f = foco_caras(origen)
    cy = (f[1] * h) if f else h * 0.45
    y0 = int(max(0, min(h - alto, cy - alto * 0.48)))
    im.crop((0, y0, w, y0 + alto)).save(destino, quality=93)
    return destino


def componer_abajo(el, persona, persona2, rid):
    """La mitad de abajo: con dos personas, la composición del motor (la segunda atrás, cara grande) recortada sin texto
    ni logo; con una sola, su foto real. None si no hay foto de esa persona."""
    from fx import render, canal
    if persona and persona2:
        ms = el.para({"persona": persona, "persona2": persona2, "choque": ""}, "gancho", 1)
        if not ms:
            return None
        p = canal.persona(el.c)
        spec = {"id": "abajo", "dur": 2.0, "words": [{"w": " ", "a": 0.0, "b": 0.5}],
                "canal": {"marca": p["marca"], "mayus": True, "tema": p["tema"], "idioma": p["idioma"]},
                "beats": [{"tipo": "frase", "t0": 0, "t1": 2.0, "pantalla": "", "media": ms}]}
        salida = os.path.join(RAIZ, "salida")
        os.makedirs(salida, exist_ok=True)
        mp4, jpg = os.path.join(salida, "abajo.mp4"), os.path.join(salida, rid + "-abajo.jpg")
        render.render("abajo", spec, None, mp4, fps=10)
        import subprocess
        cuadro = jpg.replace(".jpg", "-cuadro.jpg")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.5", "-i", mp4, "-frames:v", "1", "-q:v", "2", cuadro],
                       check=True, timeout=120)
        recortar_sobre_caras(cuadro, jpg)
        return _medio(jpg)
    if persona:
        return el.foto(persona) or el.foto(persona, recorte=True)
    return None


def _nueva_version(r, c):
    """La IA convierte lo que pidió el dueño en una portada nueva (mismo diseño: arriba una escena, abajo personas)."""
    from fx import ia
    from vl import lecciones
    g = r.get("guion") or {}
    previa = r.get("portada_spec") or g.get("portada") or {}
    guion = " ".join(b.get("voz", "") for b in g.get("beats", []))[:1500]
    prompt = ("Sos el editor de portadas de VARA LIBERTARIA (canal a favor de Milei). El dueño RECHAZÓ la portada de un reel "
              "y hay que rehacerla haciendo EXACTAMENTE lo que pidió.\n\nGUION DEL REEL: %s\n\nPORTADA ANTERIOR: %s\n\n"
              "LO QUE PIDIÓ EL DUEÑO (en orden, lo último manda): %s\n%s\n\n"
              "Devolvé SOLO JSON: {\"texto\": \"<2 a 5 palabras, en mayúsculas>\", \"acento\": \"<una palabra del texto>\", "
              "\"arriba\": \"<EN INGLÉS, 8 a 20 palabras: la escena de la mitad de arriba, hiperrealista, NUNCA una persona real "
              "identificable (sí una persona anónima, ej. un jubilado preocupado)>\", \"persona\": \"<nombre-apellido en minúsculas "
              "con guiones de la persona real de abajo, o vacío>\", \"persona2\": \"<la segunda persona, atrás, o vacío>\"}\n"
              "Reglas: nunca la cara de alguien en algo que no le corresponde (un periodista no va al lado de un curro que "
              "denuncia); si se habla de un gobierno anterior, abajo van quienes gobernaban." % (
                  guion, json.dumps(previa, ensure_ascii=False), " | ".join(r.get("portada_pedidos") or []), lecciones.para_pedido()))
    nuevo = ia.json_(c, prompt)
    nuevo = (nuevo[0] if isinstance(nuevo, tuple) else nuevo) or {}     # 13/12: json_ devuelve (respuesta, modelo)
    if not (nuevo.get("texto") and nuevo.get("arriba")):
        raise RuntimeError("la IA no devolvió una portada válida")
    return nuevo


def rehacer(r, c):
    from fx import visual
    from vl.comun import slug
    from . import github
    spec = _nueva_version(r, c)
    el = visual.Elector(c)
    arriba = next(iter(el.escena(spec["arriba"], n=1)), None)
    persona, persona2 = slug(spec.get("persona") or "", 40), slug(spec.get("persona2") or "", 40)
    abajo = componer_abajo(el, persona, persona2, r["id"]) if persona else None
    if not abajo:            # sin persona (o sin foto): abajo otra escena del tema, distinta de la de arriba
        abajo = next(iter(el.escena(spec["arriba"] + ", different angle, wide shot", n=1)), None)
    if not (arriba and abajo):
        raise RuntimeError("no pude armar las imágenes de la portada nueva")
    jpg = armar_portada(r["id"], {"texto": spec["texto"], "acento": spec.get("acento", "")}, c, arriba=arriba, abajo=abajo)
    github.borrar_asset(r["id"] + ".jpg")
    github.subir_asset(jpg)
    r["portada_version"] = int(r.get("portada_version") or 1) + 1
    r["portada_spec"] = spec
    r["portada_estado"] = "esperando"
    url = (github.url_asset(r["id"] + ".jpg") or "") + "?v=%d" % r["portada_version"]
    if r.get("issue"):
        github.comentar(r["issue"], "🖼️ **Portada nueva (versión %d)**, hecha con lo que pediste: _%s_\n\n![portada](%s)\n\n"
                                    "[Verla en grande](%s)\n\nRespondé `portada ok` para aprobarla o `portada no: qué cambiar` "
                                    "para rehacerla otra vez." % (r["portada_version"], (r.get("portada_pedidos") or [""])[-1], url, url))
    log("Portada rehecha (versión %d) para %s" % (r["portada_version"], r["id"]))


def rehacer_pendientes():
    from . import publicar
    c = cfg()
    est = leer_estado()
    hechas = 0
    for r in publicar.portadas_por_rehacer(est):
        try:
            rehacer(r, c)
            hechas += 1
        except Exception as e:
            log("No pude rehacer la portada de %s: %s" % (r["id"], str(e)[:200]))
            r["portada_fallos"] = int(r.get("portada_fallos") or 0) + 1
            if r["portada_fallos"] >= 2:
                r["portada_estado"] = "sin"
                if r.get("issue"):
                    from . import github
                    github.comentar(r["issue"], "🖼️ No pude rehacer la portada (%s): el reel sale sin portada diseñada." % str(e)[:150])
        guardar_estado(est)
    return hechas


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "portadas":
        rehacer_pendientes()
        sys.exit(0)
    rid = (sys.argv[1] if len(sys.argv) > 1 else "") or os.environ.get("VL_OBJETIVO", "")
    if not rid:
        print("Uso: python -m vl.corregir <id del reel>")
        sys.exit(1)
    sys.exit(0 if aplicar(rid.strip()) else 1)
