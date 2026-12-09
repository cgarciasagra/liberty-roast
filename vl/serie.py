# -*- coding: utf-8 -*-
"""
SERIE FIJA · un reel por día con NOMBRE, NÚMERO y HORARIO fijos (config.json → "serie").
Lo que hace crecer a los referentes (La Misa en Carajo, Industria Nacional en Gelatina) no es un video suelto: es la
CITA. La gente vuelve a buscar "el de hoy". Por eso el reel del horario de la serie sale con:
  · un sello en pantalla todo el video ("EL PARTE · Nº 12"),
  · el cierre hablado que nombra la serie y el horario de mañana, justo antes de la pregunta,
  · la primera línea del texto y el título de YouTube con el nombre y el número (así se busca y se encadena).
El contenido es el de siempre (la noticia de MÁS potencial de ese momento, verificada igual que todo).
El número sale de contar los capítulos que de verdad se armaron: si uno se descarta o se reemplaza, no se saltea.
"""
from .comun import cfg

TXT = {
    "es": {"sello": "%s · Nº %d", "cierre": "Esto fue %s número %d. Mañana %s, otro.",
           "linea": "📺 %s Nº %d · todas las noches a las %s (hora argentina)", "yt": "%s #%d | %s"},
    "en": {"sello": "%s · #%d", "cierre": "That was %s, episode %d. Tomorrow %s, another one.",
           "linea": "📺 %s #%d · every night at %s", "yt": "%s #%d | %s"},
}
VIVOS = ("pendiente", "aprobado", "publicado")


def conf(c=None):
    c = c or cfg()
    s = c.get("serie") or {}
    return s if s.get("activo") and s.get("nombre") and s.get("hora") else None


def _idioma(c):
    return "en" if ((c.get("youtube") or {}).get("idioma") or "es") == "en" else "es"


def numero(est):
    return 1 + sum(1 for r in est.get("reels", {}).values() if r.get("serie") and r.get("estado") in VIVOS and not r.get("prueba"))


def episodio(c, est, hora, prueba=False):
    """{'nombre','n','hora'} si este reel es el capítulo de la serie, o None."""
    s = conf(c)
    if not s or (hora != s["hora"] and not (prueba and s.get("probar_en_prueba", True))):
        return None
    try:
        from .comun import ahora, desde_iso
        hoy = ahora().date()
        if not prueba and any(r.get("serie") and r.get("estado") in VIVOS and desde_iso(r["programado"]).date() == hoy
                              for r in est.get("reels", {}).values()):
            return None      # ya hay capítulo hoy (por ejemplo, uno que se reemplazó por otra noticia mejor)
    except Exception:
        pass
    return {"nombre": s["nombre"], "n": numero(est), "hora": s["hora"], "dicha": s.get("hora_dicha") or ("a las " + s["hora"]),
            "publica": s.get("hora_publica") or s["hora"]}


def aplicar(g, ep, c):
    """Sello en pantalla + cierre hablado justo antes de la pregunta final (la pregunta sigue siendo lo último)."""
    t = TXT[_idioma(c)]
    beats = g.get("beats") or []
    if not beats:
        return g
    cierre = t["cierre"] % (ep["nombre"], ep["n"], ep["dicha"])
    ult = beats[-1]
    ult["voz"] = (cierre + " " + str(ult.get("voz", "")).strip()).strip()
    g["_serie"] = t["sello"] % (ep["nombre"].upper(), ep["n"])
    return g


def caption(cap, ep, c):
    t = TXT[_idioma(c)]
    return t["linea"] % (ep["nombre"], ep["n"], ep.get("publica") or ep["hora"]) + "\n\n" + cap


def titulo_yt(titulo, ep, c):
    t = TXT[_idioma(c)]
    return (t["yt"] % (ep["nombre"], ep["n"], titulo))[:95]
