# -*- coding: utf-8 -*-
"""
AGENDA · ¿hace falta producir un reel ahora?  (salida 0 = sí, 1 = no)
GitHub a veces atrasa o saltea las tareas programadas. Por eso cada 30 minutos una tarea liviana revisa:
si hay un horario de publicación en las próximas 2 horas que todavía no tiene reel, se produce ya.
REGLA DEL DUEÑO: siempre sale lo de MÁS POTENCIAL. Si un reel ya armado (todavía sin publicar) quedó flojo
porque después apareció una noticia con mucho más potencial, se reemplaza por uno nuevo sobre esa noticia.
No importa nada pesado: decide en un segundo y recién ahí se instalan las herramientas de video.
"""
import sys, datetime
from .comun import NOTICIAS, cfg, leer_estado, guardar_estado, leer_json, ahora, iso, desde_iso, log

MARGEN = 0.20   # cuánto más potencial tiene que tener la noticia nueva para reemplazar un reel ya armado


def horarios_activos(c, est):
    por_dia = est.get("frecuencia", {}).get("por_dia", c["frecuencia"]["inicial"])
    hs = list(c["horarios"])
    if por_dia >= len(hs):
        return hs
    b = est.get("brazos", {}).get("hora", {})
    tasa = lambda h: (b.get(h, {}).get("ok", 0) + 1) / (b.get(h, {}).get("ok", 0) + b.get(h, {}).get("mal", 0) + 2)
    return sorted(sorted(hs, key=tasa, reverse=True)[:por_dia])


def _mejor_disponible(est):
    """El mayor potencial entre las noticias del último radar que todavía no se usaron."""
    usadas = set(est.get("usadas", []))
    items = [g for g in leer_json(NOTICIAS, {"items": []}).get("items", []) if g.get("id") not in usadas]
    return max(items, key=lambda g: g.get("puntaje", 0)) if items else None


def reemplazar_si_conviene(c, est):
    """Si el próximo reel armado tiene mucho menos potencial que la mejor noticia de ahora, se descarta para rehacerlo."""
    h = ahora()
    prox = sorted([r for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado")
                   and not r.get("ola") and r.get("tipo") != "semanal" and r.get("potencial") is not None
                   and desde_iso(r["programado"]) - h >= datetime.timedelta(minutes=70)], key=lambda r: r["programado"])
    if not prox:
        return False
    r, mejor = prox[0], _mejor_disponible(est)
    if not mejor or mejor.get("puntaje", 0) - (r.get("potencial") or 0) < MARGEN or est.get("reemplazos_slot", {}).get(r["programado"][:16]):
        return False
    r["estado"] = "reemplazado"
    r["motivo"] = "apareció «%s» con más potencial (%.2f contra %.2f)" % (mejor["titulo"][:80], mejor.get("puntaje", 0), r.get("potencial") or 0)
    log("Agenda: reemplazo el reel de las %s: %s" % (r["programado"][11:16], r["motivo"]))
    try:
        from . import github
        if r.get("issue") and github.activo():
            github.comentar(r["issue"], "🔁 Reemplazado: " + r["motivo"]); github.cerrar(r["issue"], ["descartado"])
    except Exception:
        pass
    est.setdefault("reemplazos_slot", {})[r["programado"][:16]] = 1
    guardar_estado(est)
    return True


def hace_falta(c=None, est=None):
    c, est = c or cfg(), est or leer_estado()
    if c.get("pausado"):
        return False, "en pausa"
    try:
        reemplazar_si_conviene(c, est)
    except Exception as e:
        log("Agenda: no pude comparar el potencial:", str(e)[:120])
    ocupados = {r["programado"][:16] for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado")}
    base, tope = ahora() + datetime.timedelta(minutes=25), ahora() + datetime.timedelta(hours=2)
    for dias in range(2):
        d = (ahora() + datetime.timedelta(days=dias)).date()
        for h in horarios_activos(c, est):
            hh, mm = map(int, h.split(":"))
            dt = datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=ahora().tzinfo)
            if dt >= base and iso(dt)[:16] not in ocupados:
                return (dt <= tope), "próximo horario libre: %s" % dt.strftime("%d/%m %H:%M")
    return False, "sin horarios libres"


if __name__ == "__main__":
    si, motivo = hace_falta()
    log("Agenda: %s → %s" % (motivo, "produzco ahora" if si else "no hace falta producir"))
    sys.exit(0 if si else 1)
