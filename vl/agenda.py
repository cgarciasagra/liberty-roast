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
        if -RESCATE_MIN * 60 <= falta <= 25 * 60 and not cubierto(est, desde_iso(r["programado"])):
            return slot, desde_iso(r["programado"])
    return None

URGENTES = ("ola", "lider", "bomba")
CEDE_ANTES_MIN = 90    # 13/12 (dueño: "llegar antes que los demás"): un horario fijo que cae hasta 90 min después de un urgente
CEDE_DESPUES_MIN = 20  # (o hasta 20 min antes) se cede: el urgente ya ocupó ese lugar en el muro, no salen dos pegados


def es_urgente(r):
    return any(r.get(k) for k in URGENTES)


def cubierto(est, dt):
    """True si un reel urgente (ola, líder en vivo, noticia bomba) sale cerca de este horario fijo y ya lo ocupa."""
    for r in est.get("reels", {}).values():
        if es_urgente(r) and r.get("estado") in ("pendiente", "aprobado", "publicado") and r.get("programado"):
            try:
                d = (dt - desde_iso(r["programado"])).total_seconds() / 60
            except Exception:
                continue
            if -CEDE_DESPUES_MIN <= d <= CEDE_ANTES_MIN:
                return True
    return False


def ceder(est, momento=None):
    """Sale un urgente: el reel de horario fijo que iba a salir poco después cede su lugar (se descarta, no se mueve:
    correrlo de horario lo publicaría con la noticia vieja). Devuelve cuántos cedieron."""
    m = momento or ahora()
    n = 0
    for r in est.get("reels", {}).values():
        if es_urgente(r) or r.get("estado") not in ("pendiente", "aprobado") or r.get("tipo") == "semanal" or not r.get("programado"):
            continue
        try:
            d = (desde_iso(r["programado"]) - m).total_seconds() / 60
        except Exception:
            continue
        if -CEDE_DESPUES_MIN <= d <= CEDE_ANTES_MIN:
            r["estado"], r["motivo"] = "reemplazado", "salió un reel urgente a las %s y ocupa este horario" % m.strftime("%H:%M")
            log("Agenda: el reel de las %s cede su lugar al urgente" % r["programado"][11:16])
            try:
                from . import github
                if r.get("issue") and github.activo():
                    github.comentar(r["issue"], "⏩ " + r["motivo"]); github.cerrar(r["issue"], ["descartado"])
            except Exception:
                pass
            n += 1
    return n


ATRASO_MAX = 100    # 13/12 (día sin reels): GitHub arrancó las tareas programadas hasta 1 h 30 tarde y el horario se perdía
TOPE_HORAS = 3      # se produce hasta 3 h antes (antes 2): un hueco de GitHub de 3 h ya no deja un horario sin reel


def _cerca(fechas, dt, antes_min, despues_min):
    return any(-antes_min * 60 <= (f - dt).total_seconds() <= despues_min * 60 for f in fechas)


def atrasado(c, est):
    """(hora, dt) de un horario de HOY que pasó hace menos de ATRASO_MAX minutos (o está a menos de 25) y quedó sin reel
    porque la tarea programada arrancó tarde. Se recupera: se produce ya y sale apenas esté listo. None si no hace falta.
    No recupera si ya hay un reel cerca de ese horario (pendiente, aprobado o publicado), para no salir dos pegados."""
    h = ahora()
    fechas = []
    for r in est.get("reels", {}).values():
        if r.get("estado") in ("pendiente", "aprobado", "publicado") and r.get("programado"):
            try:
                fechas.append(desde_iso(r["programado"]))
            except Exception:
                pass
    for hr in horarios_activos(c, est):
        hh, mm = map(int, hr.split(":"))
        dt = h.replace(hour=hh, minute=mm, second=0, microsecond=0)
        falta = (dt - h).total_seconds()
        if -ATRASO_MAX * 60 <= falta < 25 * 60 and not _cerca(fechas, dt, 60, ATRASO_MAX + 60) and not cubierto(est, dt):
            return hr, dt
    return None


MAX_RECHAZOS_PLACA = 3   # 13/12 (dueño): "una vez que la rechazo, que vuelva a generar hasta 3"


def rechazos_placa(est, dt):
    """Cuántas placas de ese horario descartó el dueño. Con 3, ese horario se da por perdido (no se insiste más)."""
    clave = iso(dt)[:16]
    return sum(1 for x in est.get("placas", {}).values()
               if x.get("estado") == "descartado" and str(x.get("programado") or "")[:16] == clave)


def placa_atrasada(c, est):
    """Lo mismo para las placas (13/12: la de las 10:30 se perdió porque la tarea arrancó 1 h 25 tarde)."""
    h = ahora()
    fechas = []
    for x in est.get("placas", {}).values():
        if x.get("estado") not in ("descartado", "borrado", "error", "muestra") and x.get("programado"):
            try:
                fechas.append(desde_iso(x["programado"]))
            except Exception:
                pass
    for hr in c.get("placas", {}).get("horarios", []):
        hh, mm = map(int, hr.split(":"))
        dt = h.replace(hour=hh, minute=mm, second=0, microsecond=0)
        falta = (dt - h).total_seconds()
        if -ATRASO_MAX * 60 <= falta < 20 * 60 and not _cerca(fechas, dt, 60, ATRASO_MAX + 60) \
                and rechazos_placa(est, dt) < MAX_RECHAZOS_PLACA:
            return hr, dt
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
    try:
        at = atrasado(c, est)
        if at:
            return True, "el horario de las %s quedó sin reel (GitHub arrancó tarde): lo recupero ya" % at[0]
    except Exception as e:
        log("Agenda: no pude revisar horarios atrasados:", str(e)[:120])
    ocupados = {r["programado"][:16] for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado")}
    base, tope = ahora() + datetime.timedelta(minutes=25), ahora() + datetime.timedelta(hours=TOPE_HORAS)
    for dias in range(2):
        d = (ahora() + datetime.timedelta(days=dias)).date()
        for h in horarios_activos(c, est):
            hh, mm = map(int, h.split(":"))
            dt = datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=ahora().tzinfo)
            if dt >= base and iso(dt)[:16] not in ocupados and not cubierto(est, dt):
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
        if ahora() + datetime.timedelta(minutes=25) <= d <= ahora() + datetime.timedelta(hours=TOPE_HORAS) and iso(d)[:16] not in ocupados:
            r = rechazos_placa(est, d)
            if r >= MAX_RECHAZOS_PLACA:
                log("Agenda (placas): la de las %s ya la rechazaste %d veces: ese horario queda sin placa" % (h, r))
                continue
            return True, ("placa de las %s sin armar" % h) if not r else \
                ("rechazaste la placa de las %s (%d de %d): armo otra" % (h, r, MAX_RECHAZOS_PLACA))
    try:
        at = placa_atrasada(c, est)
        if at:
            return True, "la placa de las %s quedó sin armar (GitHub arrancó tarde): la recupero ya" % at[0]
    except Exception as e:
        log("Agenda: no pude revisar placas atrasadas:", str(e)[:120])
    return False, "placas al día"


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "placa":
        si, motivo = placa_falta()
        log("Agenda (placas): %s → %s" % (motivo, "la armo ahora" if si else "nada que hacer"))
        sys.exit(0 if si else 1)
    si, motivo = hace_falta()
    log("Agenda: %s → %s" % (motivo, "produzco ahora" if si else "no hace falta producir"))
    sys.exit(0 if si else 1)
