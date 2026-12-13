# -*- coding: utf-8 -*-
"""
CARRIL URGENTE · cada 30 minutos: ¿explotó una noticia (vl/bomba.py) o un video de un referente (vl/ola.py)?
=========================================================================================================
13/12 (dueño: "¿cómo llegamos antes que los demás si tenemos horarios fijos?"). Corre dentro de la tarea del líder en vivo
(.github/workflows/lider.yml, cada 10 minutos, con su propio turno), así nunca hace esperar ni cancela a las tareas de
los horarios fijos. Esta tarea se encarga de que la revisión pesada se haga como mucho cada 'cada_min' (30) minutos.
  1. primero la NOTICIA BOMBA (muchos medios con el mismo tema nuevo);
  2. si no hubo, la OLA (un video de un referente que se dispara).
Entre las dos, como mucho 'max_por_dia' (3) reels urgentes por día, y nunca de madrugada ('desde' / 'hasta').
Cada urgente que sale hace que el horario fijo más cercano le ceda el lugar (vl/agenda.ceder).
Config: config.json → "urgente": {"cada_min", "desde", "hasta", "max_por_dia"}.
Uso: python -m vl.urgente          (respeta el intervalo)
     python -m vl.urgente ya       (revisa ahora, sin esperar el intervalo)
"""
import sys
from .comun import DATOS, cfg, leer_json, guardar_json, ahora, iso, desde_iso, log

ARCHIVO = DATOS + "/urgente.json"
DEF = {"cada_min": 30, "desde": "07:00", "hasta": "23:30", "max_por_dia": 3}


def _conf(c):
    d = dict(DEF)
    d.update(c.get("urgente") or {})
    return d


def hechos_hoy():
    hoy = ahora().strftime("%Y-%m-%d")
    n = 0
    for f, k in (("/bombas.json", "hechas"), ("/olas.json", "hechas")):
        n += sum(1 for x in leer_json(DATOS + f, {}).get(k, []) if str(x.get("fecha", "")).startswith(hoy) and x.get("reel"))
    return n


def main(forzar=False):
    c = cfg()
    if c.get("pausado"):
        log("Carril urgente: canal en pausa."); return
    o = _conf(c)
    if not o.get("activo", True):
        log("Carril urgente apagado (config.json → urgente.activo)."); return
    h = ahora()
    if not (o["desde"] <= h.strftime("%H:%M") <= o["hasta"]):
        log("Carril urgente: fuera del horario (%s a %s)." % (o["desde"], o["hasta"])); return
    reg = leer_json(ARCHIVO, {})
    if not forzar and reg.get("ultima"):
        try:
            pasaron = (h - desde_iso(reg["ultima"])).total_seconds() / 60
            if pasaron < o["cada_min"] - 3:      # 3 min de tolerancia: GitHub no arranca siempre en el minuto exacto
                log("Carril urgente: la última revisión fue hace %d min; la próxima en %d." % (pasaron, o["cada_min"] - pasaron)); return
        except Exception:
            pass
    reg["ultima"] = iso()
    guardar_json(ARCHIVO, reg)
    if hechos_hoy() >= o["max_por_dia"]:
        log("Carril urgente: ya salieron %d urgentes hoy (ola + bomba); no saturo el muro." % o["max_por_dia"]); return
    from . import bomba, ola
    salio = False
    try:
        salio = bomba.main()
    except Exception as e:
        log("Carril urgente: falló la revisión de noticias bomba (%s); sigo con la ola." % str(e)[:150])
    if salio:
        return
    ola.main()


if __name__ == "__main__":
    main(forzar=len(sys.argv) > 1 and sys.argv[1] == "ya")
