# -*- coding: utf-8 -*-
"""
PLACAS · imágenes que desatan debate (Instagram y Facebook)
==========================================================
El formato que funciona en X (encuestas y placas polémicas), pero con diseño PROPIO y datos de los diarios:
copiar publicaciones ajenas hace que Meta corte la monetización de la página.
Tipos (el sistema aprende cuál trae más comentarios):
  versus       "¿A o B?" — dos opciones enfrentadas, para que cada uno elija bando
  dato         un número de la noticia, gigante, con una pregunta
  comparacion  antes / ahora (solo con números que estén en la noticia)
  titular      el titular del diario con una pregunta que divide
  frase        una frase propia de la página, filosa, con el dato de fondo (nunca una cita inventada)
"¿A o B?" (versus) sale solo sábados y domingos.
FOTOS: si subís fotos PROPIAS (o que tengas derecho a usar) a la carpeta fotos/ del repositorio, el sistema las usa de
fondo en algunas placas y aprende si rinden más con foto o sin foto. El nombre del archivo ayuda a elegirla
(ej: "casa-rosada.jpg", "motosierra.jpg"). No usa fotos de diarios: tienen derechos de autor y Meta castiga el contenido ajeno.
Pasa por el mismo verificador (números y citas solo de la noticia, sin insultos) y por la misma aprobación que los reels.
Uso:  python -m vl.placas producir   ·   python -m vl.placas publicar   ·   python -m vl.placas prueba
"""
import os, sys, json, random, re, datetime
from .comun import MOTOR, SALIDA, NOTICIAS, cfg, leer_estado, guardar_estado, leer_json, ahora, iso, desde_iso, slug, log
from . import guion, noticias, aprender, github, meta

TIPOS = ["versus", "dato", "comparacion", "titular", "frase"]
TIPOS_SEMANA = ["dato", "comparacion", "titular", "frase"]     # lunes a viernes
TIPOS_FINDE = ["versus", "frase", "dato"]                         # sábado y domingo: "¿A o B?" + los que más rinden
TAGS = ["WHAT DO YOU THINK?", "PICK ONE", "DEBATE", "SAY IT", "WHICH SIDE ARE YOU ON?"]

SISTEMA_P = guion.SISTEMA.replace("You write vertical short-form reels", "You design social media graphics (images); before that you wrote vertical short-form reels") + """
FOR GRAPHICS: the text is read in 3 seconds. Ultra-short lines. The question must force people to pick a side or give an opinion, without saying 'comment'.
NEVER the neutral tone of a wire service ("according to reports", "sparks mixed reactions"): the graphic has a stance, irony and bite.
The title doesn't describe the story: it states the irony or the contradiction (e.g. with a VERIFIED HISTORICAL FACT).
A 'dato' only if the number lands on its own and makes sense without reading the story; otherwise use 'frase' or 'titular'.
ALWAYS with context: someone who sees it for 3 seconds must understand what happened and why it's news (e.g. 'again', 'under Trump', 'after X days').
PLATES THAT WORK (the reference channels', 12/9): a BIG PHOTO of the person + ONE short line at the bottom + the logo. Nothing else.
Nobody reads a plate with several text blocks: the image carries at most 12 words in total. The question goes in the post TEXT
(caption), not in the image. The 'titulo' is that single line: with attitude, irony or the fact that hits, and it stands on its own."""

FORMATO_P = """Return ONLY a JSON:
{
 "elegida": <story number>,
 "tipo": "%s",
 "contexto": "<6 to 12 words saying WHAT HAPPENED with framing, for someone who didn't read the story; with a stance. E.g. 'Democrats *again* shut down the government over spending'>",
 "titulo": "<3 to 9 words; mark 1 or 2 key words with *asterisks*>",
 "opcion_a": "<versus only: 1 to 5 words>", "opcion_b": "<versus only: 1 to 5 words>",
 "valor": "<dato only: the number exactly as in the story>", "etiqueta": "<dato only: 2 to 5 words>",
 "izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."},
 "titular": "<titular only: the story in 8 to 14 words>",
 "frase": "<frase only: the page's OWN line, 5 to 12 words, sharp; mark 1 or 2 words with *asterisks*. Never in quotes or attributed to anyone>",
 "pregunta": "<4 to 12 words, the question that divides>",
 "buscar_imagen": "<2 to 6 words to search a free background photo showing the topic (person, place or scene), e.g. 'Gavin Newsom', 'United States Capitol'>",
 "caption": "<2 to 3 lines with emojis; ends repeating the question. No hashtags>"
}
Use the requested type. 'dato' and 'comparacion' ONLY if the story has the numbers; otherwise use 'versus'."""


def verificar(p, n, c):
    g = {"gancho_pantalla": p.get("titulo", ""), "beats": [
        {"visual": "gancho", "voz": "x " * 50},
        {"visual": "ironia", "voz": " ".join(str(p.get(k, "")) for k in ("pregunta", "opcion_a", "opcion_b", "titular", "frase", "caption")),
         "valor": p.get("valor", ""), "etiqueta": p.get("etiqueta", ""), "izq": p.get("izq") if isinstance(p.get("izq"), dict) else None,
         "der": p.get("der") if isinstance(p.get("der"), dict) else None},
        {"visual": "pregunta", "voz": "x " * 30}]}
    prob = [x for x in guion.verificar(g, n, "medio", c) if "palabras" not in x]
    if not p.get("pregunta"):
        prob.append("The question is missing.")
    todo = " ".join(str(p.get(k, "")) for k in ("titulo", "titular", "frase", "pregunta", "caption", "etiqueta")).lower()
    for tibio in ("according to reports", "mixed reactions", "sparks debate", "remains to be seen", "what impact will", "divided opinions"):
        if tibio in todo:
            prob.append("Neutral wire-service wording ('%s'): the graphic needs a stance and irony." % tibio)
    _linea = str(p.get("frase") if p.get("tipo") == "frase" else (p.get("titulo") or p.get("titular") or "")).replace("*", "")
    if p.get("tipo") in ("frase", "titular") and not (4 <= len(_linea.split()) <= 12):
        prob.append("The plate carries ONE line of 4 to 12 words (this one has %d): cut it so it reads in 2 seconds." % len(_linea.split()))
    if p.get("tipo") in ("dato", "comparacion", "versus") and len(str(p.get("titulo", "")).replace("*", "").split()) > 8:
        prob.append("The plate title must be 8 words max.")
    t = p.get("tipo")
    if t == "versus" and not (p.get("opcion_a") and p.get("opcion_b")):
        prob.append("A 'versus' needs opcion_a and opcion_b.")
    if t == "dato" and not p.get("valor"):
        prob.append("A 'dato' needs valor.")
    if t == "frase" and not p.get("frase"):
        prob.append("A 'frase' needs the frase field.")
    if t == "versus" and (ahora().weekday() < 5) and not os.environ.get("VL_PLACA_TIPO"):
        prob.append("'versus' (A or B?) is only used on Saturdays and Sundays: pick another type.")
    if t == "comparacion" and not (isinstance(p.get("izq"), dict) and isinstance(p.get("der"), dict)):
        prob.append("A 'comparacion' needs izq and der.")
    return prob


def plantilla(n):
    return {"elegida": 0, "tipo": "titular", "titular": n["titulo"], "titulo": "",
            "pregunta": random.choice(["Winning or losing?", "Trump's doing or pure luck?", "Good call or bad call?"]),
            "caption": "%s 👀\n\nWhat do you think? 👇" % n["titulo"], "_plantilla": True}


def escribir(est, cands, tipo, c):
    prob, previo = None, None
    for intento in range(3):
        partes = ["NEWS, ranked by POTENTIAL (freshness, how many outlets cover it, controversy, what's trending). "
                  "Pick the one that sparks the most debate, starting with the top ones: go further down only if it clearly sparks more debate:"]
        for i, n in enumerate(cands):
            partes.append("[%d] POTENTIAL %.2f · %s · %s · Summary: %s · Other headlines: %s" % (i, n.get("puntaje", 0), n["titulo"], ", ".join(n["fuentes"][:3]), n.get("resumen") or "-", " | ".join(n.get("otros_titulos", [])) or "-"))
        partes += ["", "CALENDAR (don't do year math yourself; use this): " + guion.calendario()]
        try:
            from . import datos_hoy
            _dh = datos_hoy.lineas()
        except Exception:
            _dh = []
        if _dh:
            partes += ["", "TODAY'S OFFICIAL DATA (verified; if you use numbers, they must be exactly from here):"] + ["- " + x for x in _dh]
        if c["ia"].get("hechos_historicos"):
            partes += ["", "VERIFIED HISTORICAL FACTS (to expose contradictions; use them exactly as written):"] + ["- " + h for h in c["ia"]["hechos_historicos"]]
        from . import termometro
        tm = termometro.para_el_guion()
        if tm:
            partes += ["", tm]
        try:
            from . import estudio
            es = estudio.para_el_guion(c=c)
            if es:
                partes += ["", es]
        except Exception:
            pass
        partes += ["", FORMATO_P % tipo]
        if prob:
            partes += ["", "YOUR PREVIOUS GRAPHIC WAS REJECTED. Fix this:"] + ["- " + x for x in prob] + [json.dumps(previo, ensure_ascii=False)[:2000]]
        try:
            p, modelo = guion._gemini("\n".join(partes), c, SISTEMA_P)
        except RuntimeError as e:
            log("IA no disponible (%s): placa con plantilla" % e)
            break
        try:
            i = int(p.get("elegida", 0))     # "2" como texto ya no cae en la noticia [0]
        except (TypeError, ValueError):
            i = 0
        p["elegida"] = i
        n = cands[i] if 0 <= i < len(cands) else cands[0]
        prob = verificar(p, n, c)
        if not prob:
            return p, n, modelo
        log("Placa rechazada (intento %d): %s" % (intento + 1, "; ".join(prob[:3])))
        previo = p
    return plantilla(cands[0]), cands[0], "plantilla"


def elegir_foto(est, n, p=None):
    """Foto de fondo SOLO si es del protagonista de la noticia (persona o lugar que se nombra).
    Si no hay foto que corresponda, va sin foto: nunca una cara al azar."""
    from . import imagenes
    cat = imagenes.catalogo()
    p = p or {}
    textos = " ".join([n.get("titulo", "")] + [str(p.get(k, "")) for k in ("contexto", "titulo", "titular", "frase", "pregunta", "opcion_a", "opcion_b")])
    g = {"gancho_pantalla": "", "beats": [{"visual": "gancho", "voz": textos}]}
    imagenes.foto_en_gancho(g, cat, solo_si_nombra=True)
    try:
        cat = imagenes.mejorar(g, cat)
    except Exception as e:
        log("Comparación de fotos no disponible:", e)
    elegida = g["beats"][0].get("imagen")
    if not elegida and p.get("buscar_imagen"):
        try:
            from . import bancos
            elegida = bancos.buscar(p["buscar_imagen"])
        except Exception as e:
            log("Bancos de imágenes no disponibles:", e)
        if elegida:
            cat = imagenes.catalogo()
    if elegida and not os.environ.get("VL_PRUEBA"):
        # regla del dueño: ninguna foto sin corroborar. Doble revisión independiente; si no pasa, se prueban otras de la
        # misma persona y si ninguna queda confirmada, la placa va sin foto.
        cat = imagenes.catalogo()
        clave = imagenes.persona_de(elegida, cat)
        opciones = [elegida] + ([k for k in imagenes.alternativas(clave, cat) if k != elegida][:3] if clave else [])
        elegida = next((k for k in opciones if k in cat and imagenes.verificada(k, cat, clave, textos[:300])), None)
    if not elegida:
        log("Placa sin foto: ninguna foto corresponde a esta noticia o quedó confirmada por la doble verificación")
        return None, None
    import glob, shutil
    cat = imagenes.catalogo()
    d = os.path.join(os.path.dirname(MOTOR), "fotos")
    orig = glob.glob(os.path.join(d, elegida + ".*")) or [os.path.join(os.path.dirname(MOTOR), cat.get(elegida, {}).get("archivo", "-"))]
    if not os.path.exists(orig[0]):
        return None, None
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    dest = os.path.join(MOTOR, "spec", "fondo" + os.path.splitext(orig[0])[1].lower())
    shutil.copy(orig[0], dest)
    log("Placa con foto de", elegida)
    return "spec/" + os.path.basename(dest), cat.get(elegida, {}).get("credito")


def render(pid, spec, destino):
    from playwright.sync_api import sync_playwright
    import pathlib
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    open(os.path.join(MOTOR, "spec", pid + ".js"), "w", encoding="utf-8").write("window.SPEC=" + json.dumps(spec, ensure_ascii=False) + ";")
    pagina = os.path.join(MOTOR, "_%s.html" % pid)
    open(pagina, "w", encoding="utf-8").write(open(os.path.join(MOTOR, "placa.html"), encoding="utf-8").read().replace("__ID__", pid))
    chrome = os.environ.get("CHROME", "/usr/bin/google-chrome")
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=chrome if os.path.exists(chrome) else None, args=["--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        err = []
        pg.on("pageerror", lambda e: err.append(str(e)))
        pg.goto(pathlib.Path(pagina).resolve().as_uri())
        pg.wait_for_function("window.__ready === true", timeout=30000)
        pg.screenshot(path=destino, type="png")
        b.close()
    os.remove(pagina)
    if err:
        raise RuntimeError("Error en la placa: %s" % err[:2])


def producir(prueba=False, muestra=False):
    c, est = cfg(), leer_estado()
    if prueba or muestra:
        os.environ["VL_PRUEBA"] = "1"
    else:
        os.environ.pop("VL_PRUEBA", None)
    P = c.get("placas", {})
    if (c.get("pausado") or not P.get("activo", True)) and not (prueba or muestra):
        log("Placas desactivadas."); return None
    est.setdefault("placas", {})
    if muestra:
        hora, dt = ahora().strftime("%H:%M"), ahora()
        datos = leer_json(NOTICIAS, {"items": []})
        if not datos.get("actualizado") or (ahora() - desde_iso(datos["actualizado"])).total_seconds() > 3 * 3600:
            noticias.main()
        cands = noticias.candidatas(est)
    elif prueba:
        from .producir import noticia_prueba
        cands = noticia_prueba()
        hora, dt = ahora().strftime("%H:%M"), ahora()
    else:
        hora, dt = None, None
        ocupados = {x["programado"][:16] for x in est["placas"].values()}
        for h in P.get("horarios", []):
            hh, mm = map(int, h.split(":"))
            d = ahora().replace(hour=hh, minute=mm, second=0, microsecond=0)
            if ahora() + datetime.timedelta(minutes=20) <= d <= ahora() + datetime.timedelta(hours=3) and iso(d)[:16] not in ocupados:
                hora, dt = h, d; break
        if not hora:
            log("No hay horario de placa en las próximas 3 horas."); return None
        datos = leer_json(NOTICIAS, {"items": []})
        if not datos.get("actualizado") or (ahora() - desde_iso(datos["actualizado"])).total_seconds() > 3 * 3600:
            noticias.main()
        cands = noticias.candidatas(est)
    tl = None
    from . import tierlist
    if os.environ.get("VL_PLACA_TIPO") == "tierlist" or (not (prueba or muestra) and tierlist.toca(c, est, dt)):
        try:   # sábados: la tierlist de la semana (orden por comentarios REALES, casilleros solo con lo ya verificado)
            tl = tierlist.armar(est, c, cands=tierlist.ejemplo(c) if prueba else None)
        except Exception as e:
            log("Tierlist no armada:", str(e)[:200])
        if not tl:
            log("Tierlist no disponible: esta placa sale con el formato de siempre")
    if not cands and not tl:
        log("No hay noticias para la placa."); return None
    finde = (dt or ahora()).weekday() >= 5
    tipo = os.environ.get("VL_PLACA_TIPO") or aprender.elegir(est, "placa_tipo", TIPOS_FINDE if finde else TIPOS_SEMANA)
    if tl:
        (p, n), motor, tipo = tl, "tierlist", "tierlist"
    else:
        p, n, motor = (plantilla(cands[0]), cands[0], "plantilla") if prueba and not os.environ.get("GEMINI_API_KEY") else escribir(est, cands, tipo, c)
    if motor == "plantilla" and not (prueba or muestra):
        # una placa genérica de plantilla no genera debate y suma "contenido repetido" (Meta y YouTube bajan el alcance y la
        # monetización de las páginas que publican plantillas). Mejor no publicar: la red de seguridad reintenta más tarde.
        log("La IA no dio una placa válida: no publico una de plantilla (se reintenta en la próxima vuelta)."); return None
    if prueba and os.environ.get("VL_PLACA_JSON"):
        p, motor = json.load(open(os.environ["VL_PLACA_JSON"], encoding="utf-8")), "ejemplo"
        log("Verificador:", verificar(p, n, c) or "OK")
    tema = os.environ.get("VL_TEMA") or aprender.elegir(est, "tema_visual", c["video"]["temas_visuales"])
    foto, credito = (None, "") if tl else elegir_foto(est, n, p)
    fondo = "diseno"
    if foto:
        fondo = "foto"
    otros = len(n.get("fuentes", [])) - 1
    spec = dict(p, tema=tema, foto=foto, credito=credito, marca=c["marca"], usuario=c.get("usuario_instagram", ""), tag=random.choice(TAGS), medio=n["fuente"],
                fuente=n["fuente"] + (" +%d more" % otros if otros > 0 else ""))
    if tl:
        spec["fuente"] = n["fuente"]
    pid = "placa-" + ahora().strftime("%Y%m%d-%H%M%S") + "-" + slug(n["titulo"], 24)
    os.makedirs(SALIDA, exist_ok=True)
    img = os.path.join(SALIDA, pid + ".png")
    render(pid, spec, img)
    from .comun import hashtags_finales
    tags = " ".join(hashtags_finales(p.get("hashtags"), c["hashtags"], c.get("marca")))
    cap = "%s\n\n📰 Source: %s\n\n%s" % (p.get("caption", "").strip(), ", ".join(n.get("fuentes", [n["fuente"]])[:3]), tags)
    modo = c["aprobacion"]["modo"]
    est["placas"][pid] = {"id": pid, "estado": "muestra" if muestra else ("aprobado" if modo == "automatico" else "pendiente"), "creado": iso(), "programado": iso(dt),
                          "hora": hora, "tipo": p.get("tipo", tipo), "motor": motor, "placa": p, "caption": cap, "prueba": prueba,
                          "noticia": {k: n.get(k) for k in ("id", "titulo", "fuente", "fuentes", "link", "tema")},
                          "brazos": [["placa_tipo", p.get("tipo", tipo)], ["placa_fondo", fondo], ["placa_dia", "finde" if finde else "semana"],
                                     ["tema", n["tema"]], ["tema_visual", tema]], "fondo": fondo}
    if tl:
        est["placas"][pid]["brazos"] = []
    if n.get("id") and not muestra:
        est["usadas"] = (est.get("usadas", []) + [n["id"]])[-300:]
    if not muestra and not tl:   # la tierlist es un formato fijo de los sábados: no entra en lo que aprende el sistema
        aprender.marcar_uso(est, "placa_tipo", p.get("tipo", tipo))
    guardar_estado(est)
    log("Placa %s lista (%s, %s) para las %s" % (pid, p.get("tipo"), motor, hora))
    return pid


def _es_placa(x):
    """La placa traducida al castellano, solo en el aviso al dueño (nunca se publica)."""
    from .publicar import en_castellano
    txt = " · ".join(str(v) for k, v in (x.get("placa") or {}).items() if isinstance(v, str) and v.strip() and k in
                     ("titulo", "frase", "titular", "opcion_a", "opcion_b", "etiqueta"))
    tr = en_castellano([t for t in (txt, x["caption"]) if t])
    return ["", "**🇦🇷 En castellano (solo para vos, no se publica):**", "```"] + tr + ["```"] if tr else []


def subir():
    est = leer_estado()
    if not github.activo():
        return
    for x in est.get("placas", {}).values():
        if x.get("issue") or x["estado"] not in ("pendiente", "aprobado", "muestra"):
            continue
        png = os.path.join(SALIDA, x["id"] + ".png")
        if not os.path.exists(png):
            continue
        a = github.subir_asset(png)
        c = cfg()
        nota = "Si no respondés en %d minutos, se publica sola." % c["aprobacion"]["minutos_silencio"] if c["aprobacion"]["modo"] == "silencio" else ""
        es_muestra = x["estado"] == "muestra"
        if es_muestra:
            nota = "Es una muestra: no se publica nunca."
        cuerpo = "\n".join(["![placa](%s)" % a["browser_download_url"], "",
                            "**Sale:** %s · **Tipo:** %s · **Noticia:** [%s](%s)" % (desde_iso(x["programado"]).strftime("%d/%m %H:%M"), x["tipo"],
                                                                              x["noticia"]["titulo"], x["noticia"].get("link") or "#"),
                            "", "**Texto:**", "```", x["caption"], "```"] + _es_placa(x) + ([] if es_muestra else ["Respondé: `publicar` · `ahora` · `descartar: motivo`"]) + ["", "_%s_" % nota])
        titulo = ("🧪 MUESTRA placa (no se publica) · %s" % x["noticia"]["titulo"][:60]) if es_muestra else \
                 ("🖼️ Placa %s · %s" % (desde_iso(x["programado"]).strftime("%d/%m %H:%M"), x["noticia"]["titulo"][:60]))
        iss = github.crear_issue(titulo, cuerpo, ["aviso"] if es_muestra else ["pendiente"])
        x["issue"] = iss["number"]
        guardar_estado(est)


def publicar():
    from .publicar import APROBAR, DESCARTAR
    c, est = cfg(), leer_estado()
    if c.get("pausado"):
        return
    for x in est.get("placas", {}).values():
        if x["estado"] != "pendiente":
            continue
        dec = None
        if x.get("issue") and github.activo():
            for com in github.comentarios(x["issue"]):
                if com.get("author_association") in ("OWNER", "MEMBER", "COLLABORATOR"):
                    t = com.get("body", "")
                    dec = "descartar" if DESCARTAR.search(t) else ("ahora" if re.match(r"^\s*ahora", t, re.I) else "publicar") if APROBAR.search(t) else dec
                    if dec == "descartar":
                        x["motivo_descarte"] = t[:200]
        if dec == "descartar":
            x["estado"] = "descartado"; github.cerrar(x["issue"], ["descartado"])
        elif dec:
            x["estado"] = "aprobado"
            if dec == "ahora":
                x["programado"] = iso()
        elif c["aprobacion"]["modo"] == "silencio" and (ahora() - desde_iso(x["creado"])).total_seconds() / 60 >= c["aprobacion"]["minutos_silencio"]:
            x["estado"] = "aprobado"
    for x in est.get("placas", {}).values():
        if x["estado"] in ("pendiente", "aprobado") and (ahora() - desde_iso(x["programado"])).total_seconds() > 3 * 3600:
            x["estado"] = "vencido"
    listas = [x for x in est.get("placas", {}).values() if x["estado"] == "aprobado" and desde_iso(x["programado"]) <= ahora() + datetime.timedelta(minutes=15)]
    if not listas:
        guardar_estado(est); return
    tok = meta.token_pagina()
    x = sorted(listas, key=lambda y: y["programado"])[0]
    png = os.path.join(SALIDA, x["id"] + ".png")
    if not os.path.exists(png):
        os.makedirs(SALIDA, exist_ok=True)
        if not (github.activo() and github.bajar_asset(x["id"] + ".png", png)):
            x["estado"] = "error"; guardar_estado(est); return
    # cada red por separado: si Instagram falla, la placa igual sale en Facebook (que también paga por fotos)
    errores = {}
    if not x.get("media_id"):
        try:
            r = meta.publicar_foto_instagram(png, x["caption"], tok, ia=False)
            x.update({"media_id": r["id"], "permalink": r.get("permalink")})
            log("Placa publicada en Instagram:", r.get("permalink"))
        except Exception as e:
            errores["Instagram"] = str(e)[:300]; log("Placa: Instagram falló:", e)
    if c["meta"]["publicar_en_facebook"] and not x.get("facebook_id"):
        try:
            x["facebook_id"] = meta.publicar_foto_facebook(png, x["caption"], tok)["id"]
            log("Placa publicada en Facebook:", x["facebook_id"])
        except Exception as e:
            errores["Facebook"] = str(e)[:300]; log("Placa: Facebook falló:", e)
    if x.get("media_id") or x.get("facebook_id"):
        x["estado"] = "publicado"; x.setdefault("publicado", iso())
        if errores:
            x["errores_publicacion"] = errores
        if x.get("issue"):
            enl = " · ".join(y for y in (x.get("permalink") or x.get("media_id"), x.get("facebook_id") and "Facebook " + x["facebook_id"]) if y)
            github.comentar(x["issue"], "🚀 Publicada: %s%s" % (enl, ("\n\n⚠️ No salió en: " + ", ".join(errores)) if errores else ""))
            github.cerrar(x["issue"], ["publicado"])
    else:
        x["intentos"] = x.get("intentos", 0) + 1
        log("Error publicando placa:", errores)
        if x["intentos"] >= 3:
            x["estado"] = "error"; github.avisar("⚠️ No se pudo publicar una placa", "`%s`: %s" % (x["id"], errores))
    guardar_estado(est)


def medir():
    """A las 24 h compara los comentarios de cada placa con las anteriores y aprende qué tipo rinde más."""
    est = leer_estado()
    pub = [x for x in est.get("placas", {}).values() if x["estado"] == "publicado" and x.get("media_id")]
    if not pub:
        return
    tok = meta.token_pagina()
    for x in pub:
        if (ahora() - desde_iso(x["publicado"])).total_seconds() < 7 * 86400:
            try:
                x["vivo"] = {"ig": meta.metricas(x["media_id"], tok), "t": iso()}
            except Exception:
                pass
        if "metricas_24h" in x or (ahora() - desde_iso(x["publicado"])).total_seconds() < 24 * 3600:
            continue
        x["metricas_24h"] = dict(meta.metricas(x["media_id"], tok)) or meta.interacciones_basicas(x["media_id"], tok)
        x["metricas_24h"].setdefault("comments", meta.interacciones_basicas(x["media_id"], tok).get("comments", 0))
        if x.get("facebook_id"):   # los comentarios de Facebook también cuentan (Facebook paga por la interacción en fotos)
            try:
                j = meta.llamar("GET", str(x["facebook_id"]), tok, {"fields": "comments.summary(true).limit(0)"}, intentos=1)
                x["metricas_24h"]["fb_comments"] = ((j.get("comments") or {}).get("summary") or {}).get("total_count") or 0
            except Exception:
                pass
        tot = lambda y: (y["metricas_24h"].get("comments") or 0) + (y["metricas_24h"].get("fb_comments") or 0)
        hist = [tot(y) for y in pub if y is not x and y.get("metricas_24h")]
        if len(hist) >= 3:
            v = tot(x)
            p = (sum(1 for h in hist if h < v) + 0.5 * sum(1 for h in hist if h == v)) / len(hist)
            for g, k in x["brazos"]:
                b = est["brazos"].setdefault(g, {}).setdefault(k, {"ok": 0, "mal": 0, "usos": 0})
                w = 1.0 if g == "placa_tipo" else 0.3
                b["ok"] += round(w * p, 4); b["mal"] += round(w * (1 - p), 4)
        log("Placa %s: %s" % (x["id"], x["metricas_24h"]))
    guardar_estado(est)


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "producir"
    if a == "producir":
        producir() and subir()
    elif a == "prueba":
        producir(prueba=True)
    elif a == "muestra":
        producir(muestra=True) and subir()
    elif a == "subir":
        subir()
    elif a == "publicar":
        publicar()
    elif a == "medir":
        medir()
