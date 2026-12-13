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

    def tasa(h):
        # un horario recién se juzga con datos reales (al menos ~3 reels medidos); antes vale la prioridad de config.json
        ok, mal = b.get(h, {}).get("ok", 0), b.get(h, {}).get("mal", 0)
        return (ok + 1) / (ok + mal + 2) if ok + mal >= 1.5 else 0.5
    orden = {h: i for i, h in enumerate(hs)}   # config.json → "horarios" va de mayor a menor prioridad
    rank = sorted(hs, key=lambda h: (-tasa(h), orden[h]))
    # REPARTIDOS en el día (mañana, mediodía/tarde, noche): dos reels pegados se comen el alcance entre sí y dejan
    # franjas sin nada. Primero el mejor de cada franja; si sobran lugares, los siguientes por rendimiento.
    elegidos = []
    for f in franjas(c):
        mejor = next((h for h in rank if f[0] <= h < f[1] and h not in elegidos), None)
        if mejor and len(elegidos) < por_dia:
            elegidos.append(mejor)
    for h in rank:
        if len(elegidos) >= por_dia:
            break
        if h not in elegidos:
            elegidos.append(h)
    return sorted(elegidos)


def franjas(c):
    """Franjas del día en hora local del sistema, de mayor a menor prioridad (config.json → "franjas" para cambiarlas)."""
    return [tuple(x) for x in c.get("franjas", [["19:00", "24:00"], ["12:00", "19:00"], ["00:00", "12:00"]])]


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


RESCATE_MIN = 40   # 12/12 (dueño): un horario que quedó vacío por un descarte de último momento se rescata hasta 40 min después

def rescate(c, est):
    """(slot, dt) si un descarte de último momento dejó un horario sin reel. La red de seguridad normal solo produce para
    horarios que están a más de 25 minutos: si el dueño descarta más cerca de la hora, el horario quedaba vacío.
    El reemplazo se produce ya y sale apenas esté aprobado (vl/producir.py lo programa a 10 minutos). None si no hace falta."""
    h = ahora()
    ocupados = {r["programado"][:16] for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado")}
    rescatados = set(est.get("rescates", {}))
    for r in sorted(est.get("reels", {}).values(), key=lambda x: x.get("programado", "")):
        if r.get("estado") != "descartado" or r.get("tipo") == "semanal" or r.get("ola") or not r.get("programado"):
            continue
        slot = r["programado"][:16]
        if slot in ocupados or slot in rescatados:
            continue
        try:
            falta = (desde_iso(r["programado"]) - h).total_seconds()
        except Exception:
            continue
        if -RESCATE_MIN * 60 <= falta <= 25 * 60:
            return slot, desde_iso(r["programado"])
    return None

def hace_falta(c=None, est=None):
    c, est = c or cfg(), est or leer_estado()
    if c.get("pausado"):
        return False, "en pausa"
    try:
        reemplazar_si_conviene(c, est)
    except Exception as e:
        log("Agenda: no pude comparar el potencial:", str(e)[:120])
    try:
        if rescate(c, est):
            return True, "un descarte de último momento dejó vacío un horario: produzco el reemplazo ya"
    except Exception as e:
        log("Agenda: no pude revisar los rescates:", str(e)[:120])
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


def placa_falta(c=None, est=None):
    """Lo mismo para las placas: GitHub a veces saltea el horario fijo de producción y el día queda sin placa."""
    c, est = c or cfg(), est or leer_estado()
    P = c.get("placas", {})
    if c.get("pausado") or not P.get("activo", True):
        return False, "placas en pausa"
    ocupados = {x.get("programado", "")[:16] for x in est.get("placas", {}).values()
                if x.get("estado") not in ("descartado", "borrado", "error", "muestra")}
    for h in P.get("horarios", []):
        hh, mm = map(int, h.split(":"))
        d = ahora().replace(hour=hh, minute=mm, second=0, microsecond=0)
        if ahora() + datetime.timedelta(minutes=25) <= d <= ahora() + datetime.timedelta(hours=2, minutes=30) and iso(d)[:16] not in ocupados:
            return True, "placa de las %s sin armar" % h
    return False, "placas al día"


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "placa":
        si, motivo = placa_falta()
        log("Agenda (placas): %s → %s" % (motivo, "la armo ahora" if si else "nada que hacer"))
        sys.exit(0 if si else 1)
    si, motivo = hace_falta()
    log("Agenda: %s → %s" % (motivo, "produzco ahora" if si else "no hace falta producir"))
    sys.exit(0 if si else 1)
