# -*- coding: utf-8 -*-
"""
NOTICIA BOMBA · si muchos medios publican el MISMO tema nuevo a la vez, sale un reel YA, sin esperar el horario fijo
=================================================================================================================
13/12 (dueño: "¿cómo llegamos antes que los demás si tenemos horarios fijos?"). Los horarios fijos son el volumen de
todos los días; esto es el carril rápido para lo que explota (una renuncia, un decreto, un escándalo) aunque no haya un
video viral ni el líder esté hablando.

Cómo decide (liviano: solo lee los feeds de noticias, segundos; instala lo de video únicamente si encontró una bomba):
  - el tema es NUEVO: su primera nota salió hace menos de 'horas_max' (3 h);
  - muchos medios distintos lo publicaron en las últimas 3 horas ('min_medios', 6);
  - no salió ya en nuestros últimos reels (vl/temario.repetido) ni se usó antes;
  - como mucho 'max_por_dia' (2) por día, y nunca de madrugada (vl/urgente.py pone la ventana horaria).
Si el reel del próximo horario fijo ya está armado sobre ESE mismo tema, no se hace otro: ese reel sale ya.
El estratega decide si hay un ángulo honesto para nuestro lado; si no lo hay, no se publica nada (no se fuerza).
Al salir, el horario fijo más cercano le cede el lugar (vl/agenda.ceder), así no salen dos reels pegados.
Config: config.json → "bomba": {"min_medios", "horas_max", "max_por_dia"}.
Uso: python -m vl.bomba            (detecta y, si hay, arma y publica)
     python -m vl.bomba detectar   (solo muestra qué encontró)
"""
import sys
from .comun import DATOS, cfg, leer_json, guardar_json, leer_estado, guardar_estado, ahora, iso, desde_iso, log
from . import noticias

ARCHIVO = DATOS + "/bombas.json"
DEF = {"min_medios": 6, "horas_max": 3.0, "max_por_dia": 2}


def _conf(c):
    d = dict(DEF)
    d.update(c.get("bomba") or {})
    return d


def detectar(c, est):
    """Temas nuevos que muchos medios están publicando AHORA, del más fuerte al más débil (ya filtrados los usados)."""
    o = _conf(c)
    notas, estado = noticias.recolectar(c)
    grupos = noticias.agrupar(notas, c, noticias.tasas_por_tema(est), {})
    usadas = set(est.get("usadas", []))
    usados_tit = [r.get("noticia", {}).get("titulo", "") for r in est.get("reels", {}).values()][-60:]
    out = []
    for g in grupos:
        try:
            edad = (ahora() - desde_iso(g["primera"])).total_seconds() / 3600
        except Exception:
            continue
        if g.get("medios_3h", 0) < o["min_medios"] or edad > o["horas_max"]:
            continue
        if g["id"] in usadas or any(noticias._parecidas(g["titulo"], t) for t in usados_tit if t):
            continue
        out.append(dict(g, horas=round(edad, 1)))
    return sorted(out, key=lambda g: (-g["medios_3h"], -g["puntaje"]))


def _ya_armado(est, n):
    """El reel de horario fijo pendiente que ya cuenta esta misma noticia (o None)."""
    for r in sorted(est.get("reels", {}).values(), key=lambda x: x.get("programado") or ""):
        if r.get("estado") in ("pendiente", "aprobado") and not r.get("prueba") and noticias._parecidas(
                r.get("noticia", {}).get("titulo", ""), n["titulo"]):
            return r
    return None


def main(solo_detectar=False):
    c, est = cfg(), leer_estado()
    if c.get("pausado"):
        log("Sistema en pausa: no hay noticia bomba."); return False
    o = _conf(c)
    reg = leer_json(ARCHIVO, {"hechas": []})
    hoy = ahora().strftime("%Y-%m-%d")
    if not solo_detectar and sum(1 for x in reg["hechas"] if x["fecha"].startswith(hoy) and x.get("reel")) >= o["max_por_dia"]:
        log("Bomba: ya salieron %d hoy, no saturo." % o["max_por_dia"]); return False
    ya = {x["id"] for x in reg["hechas"]}
    bombas = [g for g in detectar(c, est) if g["id"] not in ya]
    if not bombas:
        log("Bomba: ningún tema nuevo está explotando en los medios ahora."); return False
    log("Bomba: %s" % " | ".join("%d medios en 3 h, hace %.1f h: %s" % (g["medios_3h"], g["horas"], g["titulo"][:70]) for g in bombas[:4]))
    if solo_detectar:
        return False
    from . import temario, publicar, agenda
    n = None
    for g in bombas[:4]:
        if temario.repetido(g, est):
            log("Bomba: «%s» ya salió en los últimos reels; no lo repito." % g["titulo"][:70])
            reg["hechas"] = (reg["hechas"] + [{"fecha": iso(), "id": g["id"], "titulo": g["titulo"], "reel": None, "fallo": "repetido"}])[-100:]
            continue
        n = g; break
    if not n:
        guardar_json(ARCHIVO, reg); return False
    r = _ya_armado(est, n)
    if r and c["aprobacion"]["modo"] != "aprobar" and not publicar._es_plan_b(r) and not r.get("frenado_por_revisor"):
        # el reel del horario fijo ya es sobre esta bomba: no se gasta otro, sale ahora
        log("Bomba: el reel de las %s ya cuenta este tema → lo adelanto y sale ya" % r["programado"][11:16])
        r["estado"], r["programado"], r["bomba"] = "aprobado", iso(), {"titulo": n["titulo"], "medios": n["medios_3h"], "adelantado": True}
        agenda.ceder(est)
        guardar_estado(est)
        reg["hechas"] = (reg["hechas"] + [{"fecha": iso(), "id": n["id"], "titulo": n["titulo"], "reel": r.get("id"), "adelantado": True}])[-100:]
        guardar_json(ARCHIVO, reg)
        publicar.subir_pendientes(); publicar.publicar_listos()
        return True
    try:   # la radio primero también acá: si hay un fragmento del mismo tema, el reel se arma alrededor de él
        from . import fusionar
        fusionar.recuperar()
        cl = temario.clip_para(n)
        if cl:
            n = dict(n, clip_obligatorio=cl[2], otro_lado=temario.otro_lado(cl[3]))
            log("Bomba: hay audio real del mismo tema → %s (%s)" % (cl[2], cl[3].get("canal", "")))
    except Exception as e:
        log("Bomba: no pude buscar fragmento (%s)" % str(e)[:100])
    log("Bomba: hago un reel YA sobre «%s» (%d medios en 3 h)" % (n["titulo"][:80], n["medios_3h"]))
    from . import ola
    ola._instalar()
    from fx import producir as fxp
    info = {"bomba": {"titulo": n["titulo"], "medios": n["medios_3h"], "horas": n["horas"], "link": n.get("link")}}
    try:
        rid = fxp.producir_uno(c, est, ahora().strftime("%H:%M"), ahora(), prioridad=n, extra=info)
    except Exception as e:
        # no es un error del sistema: el estratega no vio un ángulo honesto o el guion no pasó los controles
        log("Bomba: la sala de guionistas no logró un guion aprobado (%s). No se fuerza." % str(e)[:200])
        reg["hechas"] = (reg["hechas"] + [{"fecha": iso(), "id": n["id"], "titulo": n["titulo"], "reel": None, "fallo": str(e)[:120]}])[-100:]
        guardar_json(ARCHIVO, reg)
        return False
    r = est["reels"][rid]
    if c["aprobacion"]["modo"] != "aprobar" and not publicar._es_plan_b(r) and not r.get("frenado_por_revisor"):
        r["estado"], r["programado"] = "aprobado", iso()      # lo urgente no espera: si llega tarde, ya no sirve
    agenda.ceder(est)
    guardar_estado(est)
    reg["hechas"] = (reg["hechas"] + [{"fecha": iso(), "id": n["id"], "titulo": n["titulo"], "reel": rid}])[-100:]
    guardar_json(ARCHIVO, reg)
    publicar.subir_pendientes()
    publicar.publicar_listos()
    return True


if __name__ == "__main__":
    main(solo_detectar=len(sys.argv) > 1 and sys.argv[1] == "detectar")
