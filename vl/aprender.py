# -*- coding: utf-8 -*-
"""
APRENDIZAJE · cómo decide el sistema qué hacer (y cómo mejora solo)
==================================================================
Cada decisión es un "brazo" con historial de aciertos (muestreo de Thompson): al principio explora,
y a medida que hay datos elige más seguido lo que rinde, sin dejar de probar lo demás.

LO QUE IMPORTA (aprende fuerte): tema de la noticia · tono · tipo de gancho · cierre · duración · horario · voz
VARIEDAD (aprende suave):        tema visual

PUNTAJE DE CADA REEL (comparado con los últimos 60 reels de la página, percentil 0 a 1) · versión 2 (11/12):
  alcance (a cuánta gente llegó: es el resultado que se busca) ............. 25 %
  compartidos por alcance (la señal que más pesa en Instagram) ............ 18 %
  los que NO lo pasaron de largo al principio (1 - tasa de salteo) ........ 15 %
  % del video que se vio (retención real, no segundos sueltos) ............ 15 %
  comentarios por alcance (sin contar las respuestas de la página) ........ 15 %
  segundos vistos por persona ..............................................  5 %
  me gusta y guardados por alcance .........................................  7 %
  comentarios de OPOSITORES por alcance (etapa 3; solo reels con el dato) ... +15 % (se reparte con el resto)
  Facebook cuenta recién cuando un reel pasa las 300 vistas ahí (con 10 o 30 vistas es ruido y tapaba a Instagram).
  Por qué se cambió: con la versión 1, el reel de 4.313 vistas (12 veces el promedio) puntuaba 0,47 y uno de 356 vistas
  0,52, porque "segundos vistos" premiaba a los reels largos y Facebook con 14 vistas pesaba 1,5 veces.
A las 24 h se acredita el 40 % con datos provisorios y a las 72 h el 60 % restante.
Además, los mejores y peores ganchos (y los motivos de tus descartes) se le pasan a la IA en cada guion.
"""
import random, math, re

FOCO = ("tema", "tono", "gancho_tipo", "cierre", "duracion", "hora", "voz", "imagenes", "angulo")
# compartidos y retención arriba: Instagram casi no recomienda política a quien no te sigue (crece por compartidos) y
# Facebook no paga vistas de menos de 5 segundos (por eso pesa que no lo pasen de largo)
# "segundos" = segundos vistos por persona: Facebook paga por vistas y tiempo de reproducción, así el aprendizaje
# no castiga a un reel más largo si la gente lo mira (igual que en Roasted by Liberty)
PESOS = {"reach": 0.25, "shares": 0.18, "no_salteo": 0.15, "visto": 0.15, "comments": 0.15, "segundos": 0.05, "likes": 0.04, "saved": 0.03,
         "opositores": 0.15}
# "opositores" (11/12, etapa 3): comentarios de opositores y agresivos por cada mil alcanzados. Cuando el rival salta a
# discutir, el algoritmo muestra el reel a más gente. Los reels viejos no tienen el dato: para ellos no cuenta.
VERSION = 4          # 4 (13/12): el puntaje pasa a ser vistas totales + compartidos (el del PAMI valía 0,56) · 3 (11/12): el recálculo vuelve a contar los descartes del dueño · al cambiar la forma de puntuar se recalcula todo el historial (ver recalcular)


def hora_normal(hora, c=None):
    """Los reels "ya", de ola o de la red de seguridad salen a cualquier minuto (17:58, 22:42...). Para aprender, cada uno
    cuenta para el horario de config.json más cercano: si no, cada minuto es un brazo con 1 uso y no se aprende nada."""
    try:
        if c is None:
            from .comun import cfg
            c = cfg()
        hs = list(c.get("horarios") or [])
        if not hs or not re.match(r"^\d{1,2}:\d{2}$", str(hora or "")):
            return hora
        m = lambda x: int(x.split(":")[0]) * 60 + int(x.split(":")[1])
        return min(hs, key=lambda h: min(abs(m(h) - m(hora)), 1440 - abs(m(h) - m(hora))))
    except Exception:
        return hora


def _brazo(estado, grupo, clave):
    return estado["brazos"].setdefault(grupo, {}).setdefault(clave, {"ok": 0.0, "mal": 0.0, "usos": 0})


def muestra(estado, grupo, clave):
    b = _brazo(estado, grupo, clave)
    return random.betavariate(1 + b["ok"], 1 + b["mal"])


def elegir(estado, grupo, opciones, exploracion_minima=None):
    opciones = list(opciones)
    if not opciones:
        return None
    if exploracion_minima is None:
        exploracion_minima = 0.12 if grupo in FOCO else 0.5
    if random.random() < exploracion_minima:
        return random.choice(opciones)
    return max(opciones, key=lambda o: muestra(estado, grupo, o))


def marcar_uso(estado, grupo, clave):
    if grupo == "hora":
        clave = hora_normal(clave)
    _brazo(estado, grupo, clave)["usos"] += 1


def bucket_duracion(seg, c):
    for k, (lo, hi) in c["video"]["duraciones"].items():
        if seg <= hi + 4:
            return k
    return list(c["video"]["duraciones"])[-1]


def senales(m, dur):
    alc = max(1, m.get("reach") or 0)
    s = {"reach": math.log10(alc),
         "shares": (m.get("shares") or 0) / alc,
         "saved": (m.get("saved") or 0) / alc,
         "likes": (m.get("likes") or 0) / alc,
         # las respuestas de la propia página también cuentan como comentarios en Instagram: se restan, si no el sistema
         # "aprendería" que rinden mejor los reels donde más contestó él mismo
         "comments": max(0, (m.get("comments") or 0) - (m.get("respuestas_pagina") or 0)) / alc,
         "visto": min(1.5, (m.get("ig_reels_avg_watch_time") or 0) / 1000.0 / max(1, dur)),
         "segundos": (m.get("ig_reels_avg_watch_time") or 0) / 1000.0}
    if m.get("reels_skip_rate") is not None:
        sk = m["reels_skip_rate"]
        s["no_salteo"] = 1 - (sk / 100 if sk > 1 else sk)
    return s


def _percentil(v, h):
    if not h:
        return 0.5
    return (sum(1 for x in h if x < v) + 0.5 * sum(1 for x in h if x == v)) / len(h)


def senales_yt(m):
    """Señales de YouTube (Shorts): vistas, y me gusta y comentarios por vista."""
    v = max(1, int(m.get("viewCount") or 0))
    return {"yt_vistas": math.log10(v), "yt_likes": int(m.get("likeCount") or 0) / v, "yt_comentarios": int(m.get("commentCount") or 0) / v}


PESOS_YT = {"yt_vistas": 0.6, "yt_comentarios": 0.25, "yt_likes": 0.15}


def puntaje_yt(estado, reel, etapa):
    m = reel.get("youtube_" + etapa)
    if not m or not m.get("viewCount"):
        return None
    s = senales_yt(m)
    hist = [senales_yt(r["youtube_" + etapa]) for r in estado["reels"].values()
            if r is not reel and (r.get("youtube_" + etapa) or {}).get("viewCount")][-60:]
    tot = sum(w * (_percentil(s[k], [x[k] for x in hist]) if len(hist) >= 3 else 0.5) for k, w in PESOS_YT.items())
    return round(tot, 4)


def senales_fb(m, dur):
    """Señales de Facebook: es la red que PAGA (Content Monetization paga por vistas calificadas y tiempo visto)."""
    v, alc = max(1, m.get("views") or 0), max(1, m.get("reach") or m.get("views") or 0)
    seg = (m.get("avg_ms") or 0) / 1000.0
    return {"fb_vistas": math.log10(v), "fb_segundos": seg, "fb_visto": min(1.5, seg / max(1, dur)),
            "fb_compartidos": (m.get("shares") or 0) / alc, "fb_comentarios": (m.get("comments") or 0) / alc,
            "fb_reacciones": (m.get("likes") or 0) / alc}


PESOS_FB = {"fb_vistas": 0.35, "fb_segundos": 0.20, "fb_visto": 0.10, "fb_compartidos": 0.15, "fb_comentarios": 0.12, "fb_reacciones": 0.08}


def _fb_valido(m):
    """Facebook entra al puntaje solo con vistas suficientes (config.json → aprender_plataformas.facebook_minimo)."""
    if not isinstance(m, dict):
        return False
    try:
        from .comun import cfg
        minimo = int((cfg().get("aprender_plataformas") or {}).get("facebook_minimo", 300))
    except Exception:
        minimo = 300
    return int(m.get("views") or 0) >= minimo


def puntaje_fb(estado, reel, etapa):
    m = reel.get("fb_" + etapa)
    if not _fb_valido(m):
        return None
    s = senales_fb(m, reel.get("duracion", 30))
    otros = sorted([r for r in estado["reels"].values() if r is not reel and _fb_valido(r.get("fb_" + etapa))],
                   key=lambda r: r.get("publicado", ""))[-60:]
    hist = [senales_fb(r["fb_" + etapa], r.get("duracion", 30)) for r in otros]
    return round(sum(w * (_percentil(s[k], [x[k] for x in hist]) if len(hist) >= 3 else 0.5) for k, w in PESOS_FB.items()), 4)


def _vistas_totales(r, etapa):
    """Vistas sumadas de Instagram + Facebook + YouTube y compartidos de Instagram + Facebook (None si no hay datos)."""
    ig, fb, yt = r.get("metricas_" + etapa) or {}, r.get("fb_" + etapa) or {}, r.get("youtube_" + etapa) or {}
    if not isinstance(fb, dict):
        fb = {}
    v = int(ig.get("views") or ig.get("plays") or 0) + int(fb.get("views") or 0) + int(yt.get("viewCount") or 0)
    if not (ig or fb or yt) or v <= 0:
        return None
    return v, int(ig.get("shares") or 0) + int(fb.get("shares") or 0)


def puntaje(estado, reel, etapa):
    """13/12 (dueño: "el sistema no aprende de lo que le va bien"): el reel del PAMI hizo 81.000 vistas y 2.300 compartidos
    y el puntaje viejo le daba 0,56, casi lo mismo que a uno de 300 vistas (comparaba tasas por alcance y percentiles, y
    YouTube, donde todos tienen ~1.300, pesaba 60%). Ahora el puntaje es lo que PAGA y lo que hace crecer:
      - 80%: vistas totales (Instagram + Facebook + YouTube) contra la mediana de los últimos reels, en escala logarítmica
             (igual a la mediana = 0,5 · 10 veces la mediana = 0,9 · un décimo = 0,1);
      - 20%: compartidos por vista, comparado con los otros reels.
    Así un éxito grande enseña mucho y uno flojo resta, que es lo que tiene que aprender."""
    yo = _vistas_totales(reel, etapa)
    if not yo:
        return 0.5
    v, comp = yo
    otros = [x for x in (_vistas_totales(r, etapa) for r in sorted(estado["reels"].values(), key=lambda r: r.get("publicado", ""))
                         if r is not reel) if x][-60:]
    if len(otros) < 3:
        return 0.5
    vs = sorted(o[0] for o in otros)
    med = vs[len(vs) // 2] if len(vs) % 2 else (vs[len(vs) // 2 - 1] + vs[len(vs) // 2]) / 2.0
    r = math.log10((v + 1.0) / (med + 1.0))
    p_vistas = 1.0 / (1.0 + math.exp(-2.2 * r))
    p_comp = _percentil(comp / max(1, v), [o[1] / max(1, o[0]) for o in otros])
    return round(0.8 * p_vistas + 0.2 * p_comp, 4)


def puntaje_viejo(estado, reel, etapa):
    """Puntaje anterior al 13/12 (tasas por alcance y percentiles por red). Queda solo como referencia.
    - Instagram y Facebook se promedian; Facebook pesa más porque es la que paga (config.json → aprender_plataformas.facebook,
      1.5 = vale una vez y media lo que Instagram). Antes Facebook no contaba para nada en el aprendizaje.
    - YouTube recomienda política a quien no te sigue (Instagram casi no): si el reel salió en YouTube, sus vistas pesan más
      (aprender_plataformas.youtube).
    - Si un reel salió solo en alguna red (por ejemplo, Instagram falló), se puntúa con las que tiene."""
    from .comun import cfg
    pl = cfg().get("aprender_plataformas") or {}
    p_ig = _puntaje_meta(estado, reel, etapa) if reel.get("metricas_" + etapa) else None
    p_fb = puntaje_fb(estado, reel, etapa)
    partes = [(p, w) for p, w in ((p_ig, 1.0), (p_fb, float(pl.get("facebook", 1.5)))) if p is not None]
    p_meta = sum(p * w for p, w in partes) / sum(w for _, w in partes) if partes else None
    p_yt = puntaje_yt(estado, reel, etapa)
    if p_yt is None:
        return round(p_meta, 4) if p_meta is not None else 0.5
    if p_meta is None:
        return p_yt
    w = pl.get("youtube", 0.6)
    return round((1 - w) * p_meta + w * p_yt, 4)


def _senales_reel(r, etapa):
    s = senales(r.get("metricas_" + etapa) or {}, r.get("duracion", 30))
    pc = r.get("publico_comentarios") or {}
    alcance = float((r.get("metricas_" + etapa) or {}).get("reach") or 0)
    if pc and alcance > 0:
        s["opositores"] = 1000.0 * (pc.get("opositor", 0) + pc.get("agresivo", 0)) / alcance
    return s


def _puntaje_meta(estado, reel, etapa):
    s = _senales_reel(reel, etapa)
    otros = sorted([r for r in estado["reels"].values() if r is not reel and r.get("metricas_" + etapa)],
                   key=lambda r: r.get("publicado", ""))[-60:]
    hist = [_senales_reel(r, etapa) for r in otros]
    tot = peso = 0.0
    for k, w in PESOS.items():
        if k not in s:
            continue
        h = [x[k] for x in hist if k in x]
        tot += w * (_percentil(s[k], h) if len(h) >= 3 else 0.5)
        peso += w
    return round(tot / peso, 4) if peso else 0.5


def acreditar(estado, reel, etapa):
    p = puntaje(estado, reel, etapa)
    reel["puntaje_" + etapa] = p
    reel["puntaje"] = p
    w_total = {"24h": 0.4, "72h": 0.6}.get(etapa, 0)
    if sum(1 for r in estado["reels"].values() if r.get("metricas_" + etapa)) < 4:
        reel.setdefault("pendiente_acreditar", []).append(etapa)
        return p
    for grupo, clave in reel.get("brazos", []):
        if grupo == "hora":
            clave = hora_normal(clave)
        w = w_total * (1.0 if grupo in FOCO else 0.5)
        b = _brazo(estado, grupo, clave)
        b["ok"] += round(w * p, 4)
        b["mal"] += round(w * (1 - p), 4)
    reel.setdefault("acreditado", []).append(etapa)
    return p


def castigar_descarte(estado, reel, solo=None):
    """Un reel que el dueño descartó resta en lo que juzga el contenido (no en el horario, la voz ni el estilo visual).
    solo: limitar a esos grupos (el recálculo solo rehace algunos; los demás ya tienen el descarte contado)."""
    for g, k in reel.get("brazos", []):
        if g in ("hora", "voz", "tema_visual") or (solo is not None and g not in solo):
            continue
        _brazo(estado, g, k)["mal"] += 0.5


def reacreditar_pendientes(estado):
    for r in estado["reels"].values():
        for etapa in list(r.get("pendiente_acreditar", [])):
            if sum(1 for x in estado["reels"].values() if x.get("metricas_" + etapa)) >= 4:
                r["pendiente_acreditar"].remove(etapa)
                acreditar(estado, r, etapa)


# grupos cuyo historial se rehace al cambiar la forma de puntuar. "estructura" no: arranca con la experiencia de los
# referentes (fx.biblioteca.sembrar) y esa ventaja no sale de este puntaje.
_REHACER = ("tema", "tono", "gancho_tipo", "cierre", "duracion", "hora", "voz", "imagenes", "angulo", "tema_visual",
            "formato", "motor")   # placa_tipo y placa_fondo NO: las placas se puntúan en vl.placas y no se podrían rehacer


def recalcular(estado, forzar=False):
    """Rehace el aprendizaje con la forma de puntuar actual (VERSION). Borra también las ventajas regaladas de arranque
    (ej. +3 a los reels de 61-80 s): con datos reales ya no hacen falta y pesaban más que todos los datos juntos.
    Los usos se conservan; los aciertos y errores se recalculan reel por reel."""
    if not forzar and estado.get("aprendizaje_version") == VERSION:
        return False
    for grupo in _REHACER:
        viejo = estado.get("brazos", {}).get(grupo) or {}
        nuevo = {}
        for clave, b in viejo.items():
            k = hora_normal(clave) if grupo == "hora" else clave
            nb = nuevo.setdefault(k, {"ok": 0.0, "mal": 0.0, "usos": 0})
            nb["usos"] += b.get("usos", 0)
            if b.get("sembrado"):
                nb["sembrado"] = True         # que no se vuelva a regalar la ventaja de arranque
        if viejo:
            estado.setdefault("brazos", {})[grupo] = nuevo
    try:
        from .comun import cfg
        c = cfg()
    except Exception:
        c = None
    if c and estado.get("brazos", {}).get("duracion") is not None:
        # la duración se vuelve a contar con los casilleros actuales (sin huecos), a partir de lo que duró cada reel
        dur = {k: {"ok": 0.0, "mal": 0.0, "usos": 0, "sembrado": True} for k in c["video"]["duraciones"]}
        for r in estado.get("reels", {}).values():
            if r.get("duracion") and r.get("brazos"):
                k = bucket_duracion(r["duracion"], c)
                r["brazos"] = [[g, (k if g == "duracion" else v)] for g, v in r["brazos"]]
                if any(g == "duracion" for g, _ in r["brazos"]):
                    dur[k]["usos"] += 1
        estado["brazos"]["duracion"] = dur
    for r in sorted(estado.get("reels", {}).values(), key=lambda x: x.get("publicado", "")):
        for etapa in ("24h", "72h"):
            if etapa in (r.get("acreditado") or []):
                r["acreditado"].remove(etapa)
                acreditar(estado, r, etapa)
        if r.get("estado") == "descartado":     # 11/12: antes el recálculo borraba lo que restaban tus descartes
            castigar_descarte(estado, r, solo=_REHACER)
    estado["aprendizaje_version"] = VERSION
    return True
