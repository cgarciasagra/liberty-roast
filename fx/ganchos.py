# -*- coding: utf-8 -*-
"""
DOS GANCHOS POR VIDEO · los primeros 2 segundos deciden las vistas, así que cada reel se prueba con dos ganchos
================================================================================================================
13/12 (dueño): "arrancá con probar dos ganchos por video, pensando minuciosamente cómo sería lo más óptimo".

Diseño (para que la comparación sea limpia y el sistema aprenda rápido):
  1. Un agente "redactor de ganchos" escribe el gancho B: OTRO TIPO de arranque que el A (si A es una cita, B es una
     pregunta o una contradicción…), con el mismo ángulo, solo con hechos del guion. Pasa por el MISMO verificador.
  2. Se arma el video B cambiando SOLO el gancho: misma voz (se graba solo esa frase), mismas imágenes, misma música, mismo
     resto del video corrido en el tiempo. Así, si B rinde distinto, es por el gancho y no por otra cosa.
  3. (13/12, dueño: "en política 24 h es demasiado") NADA ESPERA: en Instagram el A sale normal al instante (seguidores
     incluidos) y el B como "reel de prueba" (solo no seguidores; nunca dos reels casi iguales en tu perfil).
  4. A las 3 h se comparan: cuánto del video se vio y cuántos lo pasaron al principio (retención: se estabiliza con unos
     cientos de vistas). El A juega con ventaja (sus seguidores miran más): si el B lo iguala gana el B; el A gana solo
     por más de 10 %; en el medio es empate y no se anota. El ganador suma a su TIPO de gancho; el redactor (y el jefe)
     ven qué tipos ganan en ESTE canal y escriben más de esos.
  5. (13/12, dueño: "son públicos diferentes, deberían aprender por separado") CADA RED PRUEBA Y APRENDE POR SU LADO:
     - Instagram: A normal y B como reel de prueba (arriba).
     - Facebook: la prueba A/B propia de Facebook (los dos como borrador, Facebook los muestra a grupos distintos de tu público
       y publica solo el ganador). Si la app no tiene permiso, sale el A y Facebook aprende video contra video.
     - YouTube: no tiene prueba para Shorts: sale el gancho que el YouTube de este canal viene prefiriendo (y 1 de cada 4
       veces el otro, para seguir probando) y se compara con el resto de los Shorts del canal.
     Cada red arranca con lo que aprendió el canal entero y se separa a medida que SUS números muestran que su público es
     distinto (promedio con "peso" del conjunto: con pocos datos manda el canal; con muchos, la red).
Se prende por canal en config.json → "ab_ganchos": {"activo": true}. Arranca prendido en los canales nuevos (Roasted, Sin
Pelos): sin seguidores todavía, que el A salga como prueba no le saca nada a nadie. En Vara queda apagado hasta que el dueño
decida: ahí el A como prueba haría que sus seguidores lo vean recién cuando Instagram lo "gradúa".
Las olas y el líder en vivo no se duplican: la velocidad manda.
"""
import os, re, json, copy, random
from vl.comun import log, iso, ahora
from . import ia

TIPOS = {
    "cita": "a strong line said by the protagonist, in their own words / una frase fuerte del protagonista, con sus palabras",
    "pregunta": "a direct question that splits the audience / una pregunta directa que divide",
    "dato": "a shocking verified number first / un número verificado que impacta, primero",
    "contradiccion": "what they said before vs what they say now / lo que dijo antes contra lo que dice ahora",
    "acusacion": "who did what, said as an accusation backed by the fact / quién hizo qué, como acusación con el hecho",
    "desafio": "a challenge to the rival or to the viewer / un desafío al rival o al que mira",
    "giro": "an unexpected twist or irony / un giro inesperado o una ironía",
}

PEDIDO = {
    "en": ("You write HOOKS (the first 2 seconds) for %(n)s, a partisan short-video channel. The script below is approved; its "
           "hook is A. Write hook B: a DIFFERENT TYPE of opening than A, with the same angle (we hit %(blanco)s), so we can test "
           "which type keeps more people watching.\nTypes: %(tipos)s\n%(aprendido)s"
           "Rules: spoken hook max 12 words, on-screen hook max 7 words; it must name WHO (the protagonist); only facts and numbers "
           "that appear in the script below (never invent); no quotes in quotation marks unless they are verbatim in the script; "
           "it has to flow into block 2 exactly as A does.\n"
           'Return ONLY JSON: {"tipo_a": "<type of A>", "tipo_b": "<type of B, different>", "voz": "<spoken hook B>", '
           '"pantalla": "<on-screen hook B>", "por_que": "<1 line>"}\n\nSCRIPT:\n%(guion)s'),
    "es": ("Escribís GANCHOS (los primeros 2 segundos) para %(n)s, un canal partidario de video corto. El guion de abajo ya está "
           "aprobado; su gancho es el A. Escribí el gancho B: un TIPO de arranque DISTINTO al A, con el mismo ángulo (le pegamos a "
           "%(blanco)s), para probar qué tipo retiene más gente.\nTipos: %(tipos)s\n%(aprendido)s"
           "Reglas: gancho hablado de máximo 12 palabras, en pantalla máximo 7; tiene que nombrar a QUIÉN (el protagonista); solo "
           "hechos y números que estén en el guion de abajo (nunca inventes); nada entre comillas salvo que esté textual en el "
           "guion; tiene que empalmar con el bloque 2 igual que el A.\n"
           'Devolvé SOLO JSON: {"tipo_a": "<tipo del A>", "tipo_b": "<tipo del B, distinto>", "voz": "<gancho B hablado>", '
           '"pantalla": "<gancho B en pantalla>", "por_que": "<1 línea>"}\n\nGUION:\n%(guion)s'),
}


def activo(c):
    return bool((c.get("ab_ganchos") or {}).get("activo", False))


def proponer(c, p, g, mats, dur, contrato=None, est=None):
    """El gancho B ya verificado: {"tipo_a", "tipo_b", "voz", "pantalla"} o None."""
    from . import guionista
    en = p["idioma"] == "en"
    plano = "\n".join("[%d · %s] %s" % (i, b.get("visual"), b.get("voz") or ("CLIP " + str(b.get("clip"))))
                      for i, b in enumerate(g.get("beats") or []))
    pedido = PEDIDO["en" if en else "es"] % {
        "n": p["nombre"], "blanco": (contrato or {}).get("blanco") or "-",
        "tipos": "; ".join("%s = %s" % kv for kv in TIPOS.items()),
        "aprendido": (resumen(est, p["idioma"]) + "\n") if est else "", "guion": plano}
    problemas = None
    for intento in range(2):
        txt = pedido + (("\n\nYOUR PREVIOUS HOOK B WAS REJECTED: " if en else "\n\nTU GANCHO B ANTERIOR FUE RECHAZADO: ") +
                        " | ".join(problemas) if problemas else "")
        try:
            r = ia.json_(c, txt, tipo="rapido", temperatura=0.9)
            r = r[0] if isinstance(r, tuple) else r
        except Exception as e:
            log("Gancho B no disponible (%s)" % str(e)[:100]); return None
        if not isinstance(r, dict) or not str(r.get("voz") or "").strip():
            continue
        tb = str(r.get("tipo_b") or "").strip().lower()
        if tb not in TIPOS or tb == str(r.get("tipo_a") or "").strip().lower():
            problemas = ["tipo_b must be one of the types and different from tipo_a" if en else "tipo_b tiene que ser uno de los tipos y distinto del A"]
            continue
        gb = copy.deepcopy(g)
        b0 = gb["beats"][0]
        b0["voz"], b0["pantalla"] = str(r["voz"]).strip(), str(r.get("pantalla") or r["voz"]).strip()
        b0.pop("acentos", None)
        base = set(guionista.verificar(copy.deepcopy(g), mats, c, p, dur))    # lo que ya tenía el A (y se aceptó) no cuenta
        nuevos = [x for x in guionista.verificar(gb, mats, c, p, dur) if x not in base and not guionista._blando(x, gb, mats, dur)]
        if nuevos:
            problemas = nuevos[:3]
            continue
        log("🅱️ Gancho B (%s → %s): %s" % (r.get("tipo_a"), tb, b0["voz"][:100]))
        return {"tipo_a": str(r.get("tipo_a") or "").strip().lower(), "tipo_b": tb, "voz": b0["voz"], "pantalla": b0["pantalla"],
                "por_que": str(r.get("por_que") or "")[:200]}
    log("Gancho B: no pasó el verificador (%s): este reel sale con un solo gancho" % " | ".join(problemas or ["sin respuesta"]))
    return None


def armar_variante(c, rid, g, partes, palabras, tiempos, fin, spec_a, gb):
    """Video B: el mismo reel con SOLO el gancho cambiado. Devuelve (rid_b, spec_b, partes_b, fin_b) o None."""
    from . import voz, visual
    if not tiempos or (g["beats"][0].get("visual") == "clip"):
        return None
    rid_b = rid + "-b"
    b0 = dict(g["beats"][0], voz=gb["voz"], pantalla=gb["pantalla"])
    b0.pop("acentos", None)
    pb, palb, tb, _, _ = voz.grabar({"beats": [b0]}, rid_b, c)
    t0a, da = tiempos[0]
    t0b, db = tb[0]
    corr = db - da
    partes_b = [(pb[0][0], t0a)] + [(m, t + corr) for m, t in partes[1:]]
    fin_a_gancho = t0a + da + 0.01
    pal_b = [dict(w, a=round(w["a"] - t0b + t0a, 3), b=round(w["b"] - t0b + t0a, 3)) for w in palb] + \
            [dict(w, a=round(w["a"] + corr, 3), b=round(w["b"] + corr, 3)) for w in palabras if w["a"] >= fin_a_gancho - 0.02]
    spec = copy.deepcopy(spec_a)
    spec["id"] = rid_b
    spec["dur"] = round(fin + corr, 2)
    spec["words"] = [{"w": w["w"], "a": w["a"], "b": w["b"], "ajena": bool(w.get("ajena"))} for w in pal_b]
    for i, x in enumerate(spec["beats"]):
        if i == 0:
            x["pantalla"] = gb["pantalla"]
            x["acentos"] = visual.acentos_en_pantalla(gb["pantalla"], None, siempre=True)
            x["t1"] = round(x["t1"] + corr, 3)
        else:
            x["t0"] = round(x["t0"] + corr, 3)
            x["t1"] = round(x["t1"] + corr, 3)
    spec.pop("portada", None)       # la portada es la del A (la que va en el perfil)
    return rid_b, spec, partes_b, round(fin + corr, 2)


# ---------------------------------------------------------------------------------------------------------------------
# RESULTADOS Y APRENDIZAJE
# ---------------------------------------------------------------------------------------------------------------------
MIN_VISTAS = 300     # con menos vistas que esto, la diferencia entre dos ganchos es azar: se espera (6 h, 24 h)


def vistas(m):
    return int((m or {}).get("views") or (m or {}).get("reach") or 0)


def _nota(m, dur):
    """Qué tan bien funcionó un gancho (Instagram):
    - retención: % del video visto en promedio y % que NO lo pasó al principio (lo principal: el gancho es eso);
    - difusión (13/12, dueño: "lo que el espectador busca"): compartidos y comentarios cada mil personas. En política lo
      que hace viral un video es que la gente lo mande y discuta; un gancho que retiene pero nadie comparte vale menos."""
    if not m:
        return None
    seg = float(m.get("ig_reels_avg_watch_time") or 0) / 1000.0
    skip = m.get("reels_skip_rate")
    if not seg and skip is None:
        return None
    ret = min(1.5, seg / max(1.0, float(dur or 1)))
    nota = ret * 100 + (100 - float(skip if skip is not None else 50)) * 0.6
    alc = float(m.get("reach") or m.get("views") or 0)
    if alc >= 50:
        nota += min(40.0, (2 * float(m.get("shares") or 0) + float(m.get("comments") or 0)) * 1000.0 / alc)
    return round(nota, 1)


VENTAJA_A = 1.10    # el A sale normal (lo ven los seguidores, que miran más); el B solo no seguidores: el A tiene que ganar por >10 %


def evaluar(est, r, clave="metricas_3h"):
    """A las 3 h: ¿qué gancho retuvo más? Queda en el reel y en est['ganchos_ab'] (lo que lee el redactor de ganchos).
    Justo: el A juega con ventaja (seguidores), así que si el B lo iguala, gana el B; el A gana solo si saca >10 %;
    en el medio es empate y no se anota (no se aprende de un resultado dudoso)."""
    vb = r.get("variante_b") or {}
    if vb.get("resultado") or not vb.get(clave) or not r.get(clave):
        return None
    na, nb = _nota(r[clave], r.get("duracion")), _nota(vb[clave], vb.get("duracion") or r.get("duracion"))
    if na is None or nb is None:
        return None
    gan = "b" if nb >= na else ("a" if na > nb * VENTAJA_A else None)
    if gan is None:
        vb["resultado"] = {"a": na, "b": nb, "ganador": "empate", "t": iso()}
        log("🅰️🅱️ %s: empate de ganchos (%s %.0f contra %s %.0f), no se anota" % (r["id"], vb.get("tipo_a"), na, vb.get("tipo_b"), nb))
        return None
    vb["resultado"] = {"a": na, "b": nb, "ganador": gan, "t": iso()}
    est.setdefault("ganchos_ab", []).append({"reel": r["id"], "tipo_a": vb.get("tipo_a"), "tipo_b": vb.get("tipo_b"), "ganador": gan,
                                             "a": na, "b": nb, "gancho_a": (r["guion"]["beats"][0].get("voz") or "")[:120],
                                             "gancho_b": (vb.get("voz") or "")[:120]})
    est["ganchos_ab"] = est["ganchos_ab"][-200:]
    observar(est, "ig", vb.get("tipo_" + gan), True, r["id"])
    observar(est, "ig", vb.get("tipo_" + ("b" if gan == "a" else "a")), False, r["id"])
    log("🅰️🅱️ %s: gancho %s gana (%s %.0f contra %s %.0f)" % (r["id"], gan.upper(), vb.get("tipo_a"), na, vb.get("tipo_b"), nb))
    return gan


REDES = {"ig": "Instagram", "fb": "Facebook", "yt": "YouTube"}
PESO_CANAL = 4.0       # cuántas pruebas "vale" lo aprendido por el canal entero cuando una red todavía tiene pocos datos


def observar(est, red, tipo, gano, reel=""):
    """Una observación: en esta red, este tipo de gancho ganó (1) o perdió (0)."""
    if not tipo:
        return
    est.setdefault("ganchos_obs", []).append({"red": red, "tipo": tipo, "gano": 1 if gano else 0, "reel": reel, "t": iso()})
    est["ganchos_obs"] = est["ganchos_obs"][-600:]


def puntajes(est, red=None):
    """{tipo: probabilidad de ganar} en esa red, arrancando de lo del canal entero (y del canal, si red es None)."""
    obs = (est or {}).get("ganchos_obs") or []
    tot = {}
    for o in obs:
        j, g = tot.get(o["tipo"], (0, 0))
        tot[o["tipo"]] = (j + 1, g + o["gano"])
    canal = {t: (g + 1.0) / (j + 2.0) for t, (j, g) in tot.items()}
    if not red:
        return canal
    out = {}
    for t, base in canal.items():
        j = sum(1 for o in obs if o["red"] == red and o["tipo"] == t)
        g = sum(o["gano"] for o in obs if o["red"] == red and o["tipo"] == t)
        out[t] = (g + PESO_CANAL * base) / (j + PESO_CANAL)
    return out


def elegir_yt(est, vb):
    """Qué gancho va a YouTube: el que el YouTube del canal prefiere, salvo 1 de cada 4 (para seguir aprendiendo)."""
    pt = puntajes(est, "yt")
    a, b = pt.get(vb.get("tipo_a"), 0.5), pt.get(vb.get("tipo_b"), 0.5)
    mejor, otro = ("a", "b") if a >= b else ("b", "a")
    return otro if random.SystemRandom().random() < 0.25 else mejor


def evaluar_fb(est, r, prueba):
    """Resultado de la prueba A/B de Facebook: el ganador que declaró Facebook suma a su tipo en Facebook."""
    vb = r.get("variante_b") or {}
    ti = (prueba or {}).get("test_insights") or {}
    w = ti.get("declared_winning_video")
    gan = str((w.get("id") if isinstance(w, dict) else w) or "")
    fb = vb.get("fb_test") or {}
    if not gan or not fb:
        return None
    lado = "a" if gan == str(fb.get("a")) else ("b" if gan == str(fb.get("b")) else None)
    if not lado:
        return None
    observar(est, "fb", vb.get("tipo_" + lado), True, r["id"])
    observar(est, "fb", vb.get("tipo_" + ("b" if lado == "a" else "a")), False, r["id"])
    fb["ganador"] = lado
    log("🅰️🅱️ Facebook: gana el gancho %s (%s) en %s" % (lado.upper(), vb.get("tipo_" + lado), r["id"]))
    return lado


def registrar_yt(est, r, nota):
    """YouTube no tiene prueba: el Short se compara con los anteriores del canal (¿retuvo más que la mitad de ellos?)."""
    vb = r.get("variante_b") or {}
    lado = r.get("youtube_gancho")
    if nota is None or not lado or vb.get("yt_registrado"):
        return
    prev = [x for x in (est.get("yt_notas_3h") or [])][-20:]
    if len(prev) >= 3:      # con menos de 3 Shorts de referencia no hay contra qué comparar: solo se guarda
        observar(est, "yt", vb.get("tipo_" + lado), nota >= sorted(prev)[len(prev) // 2], r["id"])
    est["yt_notas_3h"] = (prev + [nota])[-40:]
    vb["yt_registrado"] = True


def resumen(est, idioma="es"):
    """Qué TIPOS de gancho ganan en este canal (con ejemplos reales), para el redactor de ganchos y el jefe."""
    hs = (est or {}).get("ganchos_ab") or []
    if len(hs) < 2 and len((est or {}).get("ganchos_obs") or []) < 4:
        return ""
    en = idioma == "en"
    jug, gano = {}, {}
    for h in hs:
        for lado in ("a", "b"):
            t = h.get("tipo_" + lado)
            if t:
                jug[t] = jug.get(t, 0) + 1
                gano[t] = gano.get(t, 0) + (1 if h["ganador"] == lado else 0)
    orden = sorted(jug, key=lambda t: -(gano[t] + 1) / (jug[t] + 2))
    L = [("HOOK TESTS ON THIS CHANNEL (real results, %d tests): " if en else "PRUEBAS DE GANCHOS EN ESTE CANAL (resultados reales, %d pruebas): ") % len(hs)]
    L.append(", ".join("%s %d/%d" % (t, gano[t], jug[t]) for t in orden))
    mejores = [h for h in hs[-12:] if abs(h["a"] - h["b"]) >= 5][-3:]
    for h in mejores:
        w = h["gancho_" + h["ganador"]]
        L.append(("- winner (%s): \"%s\"" if en else "- ganó (%s): \"%s\"") % (h["tipo_" + h["ganador"]], w))
    if (est or {}).get("ganchos_obs"):
        for red, nombre in REDES.items():
            pt = puntajes(est, red)
            if pt:
                L.append(("- on %s: " if en else "- en %s: ") % nombre + ", ".join("%s %.0f%%" % (t, 100 * v) for t, v in
                                                                                    sorted(pt.items(), key=lambda kv: -kv[1])[:4]))
    L.append("Prefer the winning types, but keep testing others." if en else "Preferí los tipos que ganan, pero seguí probando otros.")
    return "\n".join(L)
