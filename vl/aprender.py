# -*- coding: utf-8 -*-
"""
APRENDIZAJE · cómo decide el sistema qué hacer (y cómo mejora solo)
==================================================================
Cada decisión es un "brazo" con historial de aciertos (muestreo de Thompson): al principio explora,
y a medida que hay datos elige más seguido lo que rinde, sin dejar de probar lo demás.

LO QUE IMPORTA (aprende fuerte): tema de la noticia · tono · tipo de gancho · cierre · duración · horario · voz
VARIEDAD (aprende suave):        tema visual

PUNTAJE DE CADA REEL (comparado con los últimos 60 reels de la página, percentil 0 a 1):
  comentarios por alcance (el debate es lo que te da visibilidad) ......... 25 %
  compartidos por alcance (la señal que más pesa en Instagram) ............ 20 %
  tiempo visto respecto de la duración (retención) ........................ 15 %
  los que NO lo pasaron de largo al principio (1 - tasa de salteo) ........ 15 %
  alcance ................................................................. 10 %
  me gusta por alcance .................................................... 10 %
  guardados por alcance ...................................................  5 %
A las 24 h se acredita el 40 % con datos provisorios y a las 72 h el 60 % restante.
Además, los mejores y peores ganchos (y los motivos de tus descartes) se le pasan a la IA en cada guion.
"""
import random, math

FOCO = ("tema", "tono", "gancho_tipo", "cierre", "duracion", "hora", "voz", "imagenes", "angulo")
# "segundos" = segundos vistos por persona: es lo que paga Facebook (Content Monetization paga por vistas y tiempo de reproducción),
# así el aprendizaje no castiga a un reel más largo si la gente lo mira.
# shares and retention up: Instagram barely recommends political content to non-followers (growth comes from shares) and
# Facebook doesn't pay views under 5 seconds (so not being skipped matters)
PESOS = {"shares": 0.22, "no_salteo": 0.18, "comments": 0.18, "segundos": 0.15, "visto": 0.10, "reach": 0.09, "likes": 0.05, "saved": 0.03}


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
         # the page's own replies also count as Instagram comments: subtract them so learning isn't skewed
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
    return isinstance(m, dict) and bool(m.get("views") or m.get("reach"))


def puntaje_fb(estado, reel, etapa):
    m = reel.get("fb_" + etapa)
    if not _fb_valido(m):
        return None
    s = senales_fb(m, reel.get("duracion", 30))
    otros = sorted([r for r in estado["reels"].values() if r is not reel and _fb_valido(r.get("fb_" + etapa))],
                   key=lambda r: r.get("publicado", ""))[-60:]
    hist = [senales_fb(r["fb_" + etapa], r.get("duracion", 30)) for r in otros]
    return round(sum(w * (_percentil(s[k], [x[k] for x in hist]) if len(hist) >= 3 else 0.5) for k, w in PESOS_FB.items()), 4)


def puntaje(estado, reel, etapa):
    """Puntaje del reel combinando redes.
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


def _puntaje_meta(estado, reel, etapa):
    m = reel.get("metricas_" + etapa) or {}
    s = senales(m, reel.get("duracion", 30))
    otros = sorted([r for r in estado["reels"].values() if r is not reel and r.get("metricas_" + etapa)],
                   key=lambda r: r.get("publicado", ""))[-60:]
    hist = [senales(r["metricas_" + etapa], r.get("duracion", 30)) for r in otros]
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
        w = w_total * (1.0 if grupo in FOCO else 0.5)
        b = _brazo(estado, grupo, clave)
        b["ok"] += round(w * p, 4)
        b["mal"] += round(w * (1 - p), 4)
    reel.setdefault("acreditado", []).append(etapa)
    return p


def reacreditar_pendientes(estado):
    for r in estado["reels"].values():
        for etapa in list(r.get("pendiente_acreditar", [])):
            if sum(1 for x in estado["reels"].values() if x.get("metricas_" + etapa)) >= 4:
                r["pendiente_acreditar"].remove(etapa)
                acreditar(estado, r, etapa)
