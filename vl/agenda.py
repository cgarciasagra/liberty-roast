# -*- coding: utf-8 -*-
"""
AGENDA · ¿hace falta producir un reel ahora?  (salida 0 = sí, 1 = no)
GitHub a veces atrasa o saltea las tareas programadas. Por eso cada 30 minutos una tarea liviana revisa:
si hay un horario de publicación en las próximas 3 horas que todavía no tiene reel, se produce ya.
No importa nada pesado: decide en un segundo y recién ahí se instalan las herramientas de video.
"""
import sys, datetime
from .comun import cfg, leer_estado, ahora, iso, log


def horarios_activos(c, est):
    por_dia = est.get("frecuencia", {}).get("por_dia", c["frecuencia"]["inicial"])
    hs = list(c["horarios"])
    if por_dia >= len(hs):
        return hs
    b = est.get("brazos", {}).get("hora", {})
    tasa = lambda h: (b.get(h, {}).get("ok", 0) + 1) / (b.get(h, {}).get("ok", 0) + b.get(h, {}).get("mal", 0) + 2)
    return sorted(sorted(hs, key=tasa, reverse=True)[:por_dia])


def hace_falta(c=None, est=None):
    c, est = c or cfg(), est or leer_estado()
    if c.get("pausado"):
        return False, "en pausa"
    ocupados = {r["programado"][:16] for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado")}
    base, tope = ahora() + datetime.timedelta(minutes=25), ahora() + datetime.timedelta(hours=3)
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
