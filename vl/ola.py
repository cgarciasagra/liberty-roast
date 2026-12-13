# -*- coding: utf-8 -*-
"""
MODO OLA · si un video de un referente (a favor o en contra) se está disparando AHORA, sale ya un reel
sobre ese tema, con nuestro estilo y con la noticia de los diarios que lo respalda (los datos siempre salen de la noticia).
Corre cada 30 minutos (vl/urgente.py, en el turno propio del líder en vivo; antes cada 2 horas). Es liviano: solo mira los feeds públicos de YouTube; instala las herramientas de video
únicamente si encontró una ola. Máximo config "ola.max_por_dia" (por defecto 2) para no saturar.
"""
import os, json, shutil, subprocess, statistics
from .comun import RAIZ, DATOS, cfg, leer_json, guardar_json, leer_estado, guardar_estado, ahora, iso, desde_iso, log
from . import estudio, termometro, noticias

ARCHIVO = DATOS + "/olas.json"
DEF = {"es": {"min_vistas": 15000, "x_min": 3.0, "max_por_dia": 2, "horas_max": 10, "saltear_silencio": True},
       "en": {"min_vistas": 60000, "x_min": 3.0, "max_por_dia": 2, "horas_max": 10, "saltear_silencio": True}}


def _conf(c):
    d = dict(DEF[estudio._idioma(c)])
    d.update(c.get("ola") or {})
    return d


def _edad(v, h):
    return (h - desde_iso(v["fecha"].replace("Z", "+00:00"))).total_seconds() / 3600


def detectar(c):
    """Videos de las últimas horas que van MUY por encima de lo normal de su canal para esa edad."""
    o, h = _conf(c), ahora()
    cache = leer_json(DATOS + "/estudio_canales.json", {})
    olas = []
    for nombre, (ref, bando) in estudio._canales(c).items():
        try:
            vids = estudio._feed(termometro._id_canal(ref, cache))
        except Exception as e:
            log("Ola: no pude leer %s (%s)" % (nombre, str(e)[:80]))
            continue
        maduros = [v["vistas"] for v in vids if v["vistas"] and v["fecha"] and _edad(v, h) > 24]
        if len(maduros) < 4:
            continue
        med = statistics.median(maduros) or 1
        for v in vids:
            if not (v["vistas"] and v["fecha"]):
                continue
            e = _edad(v, h)
            if 0.5 <= e <= o["horas_max"]:
                esperado = med * min(1.0, e / 24) ** 0.7     # lo que suele tener un video de ese canal a esa edad
                x = v["vistas"] / max(1.0, esperado)
                if x >= o["x_min"] and v["vistas"] >= o["min_vistas"]:
                    olas.append(dict(v, canal=nombre, bando=bando, x=round(x, 1), horas=round(e, 1)))
    guardar_json(DATOS + "/estudio_canales.json", cache)
    return sorted(olas, key=lambda v: -v["x"])


def _noticia_para(ola, cands):
    """La noticia de los diarios que cuenta lo mismo que el video (sin noticia no hay datos: no se hace)."""
    pt = set(termometro.palabras(ola["titulo"]))
    mejor, score = None, 0
    for n in cands:
        pn = set(termometro.palabras(" ".join([n["titulo"], n.get("resumen", "")] + n.get("otros_titulos", []))))
        s = len(pt & pn)
        if s > score:
            mejor, score = n, s
    return mejor if pt and score >= 2 and score >= 0.3 * len(pt) else None


def _instalar():
    if shutil.which("ffmpeg"):
        return
    log("Ola: instalo las herramientas de video")
    subprocess.run("sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg fonts-noto-color-emoji > /dev/null && "
                   "pip install -q -r requirements.txt", shell=True, check=True, cwd=RAIZ)


def main():
    c, est = cfg(), leer_estado()
    if c.get("pausado"):
        log("Sistema en pausa: no hay modo ola."); return
    o = _conf(c)
    reg = leer_json(ARCHIVO, {"hechas": [], "vistas": []})
    hoy = ahora().strftime("%Y-%m-%d")
    if sum(1 for x in reg["hechas"] if x["fecha"].startswith(hoy)) >= o["max_por_dia"]:
        log("Ola: ya salieron %d hoy, no saturo." % o["max_por_dia"]); return
    ya = {x["video"] for x in reg["hechas"]} | set(reg.get("vistas", []))
    olas = [v for v in detectar(c) if v["id"] not in ya]
    if not olas:
        log("Ola: nada se está disparando ahora."); return
    log("Ola: %d videos disparados → %s" % (len(olas), " | ".join("%s %s× (%s)" % (v["canal"], v["x"], v["titulo"][:50]) for v in olas[:4])))
    noticias.main()
    cands = noticias.candidatas(est, cuantas=60)
    elegido = None
    for v in olas[:6]:
        n = _noticia_para(v, cands)
        if n:
            elegido = (v, n); break
    reg["vistas"] = (reg.get("vistas", []) + [v["id"] for v in olas])[-300:]
    if not elegido:
        guardar_json(ARCHIVO, reg)
        log("Ola: ningún diario respalda todavía esos temas; no invento. Se revisa en la próxima vuelta."); return
    v, n = elegido
    from . import temario
    if temario.repetido(n, est):     # 09/12: la ola repitió el tema de los reels anteriores (riesgo país y Cristina otra vez)
        reg["vistas"] = (reg.get("vistas", []) + [v["id"]])[-300:]
        guardar_json(ARCHIVO, reg)
        log('Ola: el tema «%s» ya salió en los últimos reels; no lo repito.' % n["titulo"][:80]); return
    try:     # la radio primero también en la ola: si hay un fragmento del mismo tema, el reel se arma alrededor de él
        from . import fusionar
        fusionar.recuperar()
        cl = temario.clip_para(n)
        if cl:
            n = dict(n, clip_obligatorio=cl[2], otro_lado=temario.otro_lado(cl[3]))
            log('Ola: hay audio real del mismo tema → %s (%s)' % (cl[2], cl[3].get("canal", "")))
    except Exception as e:
        log("Ola: no pude buscar fragmento (%s)" % str(e)[:100])
    log("Ola: hago un reel YA sobre «%s» (disparado en %s, %s× lo normal) con la noticia «%s»" % (v["titulo"][:70], v["canal"], v["x"], n["titulo"][:70]))
    try:   # la IA mira el video que se disparó para entender qué se dijo y por qué pega (solo ángulo, no fuente)
        dur = 0
        k = os.environ.get("YOUTUBE_API_KEY", "").strip()
        if k:
            import requests
            it = requests.get(estudio.YT_API + "videos", params={"part": "contentDetails", "id": v["id"], "key": k}, timeout=25).json().get("items", [])
            dur = estudio._iso_dur(it[0]["contentDetails"]["duration"]) if it else 0
        if not dur or dur <= 40 * 60:
            j = estudio.mirar_video(dict(v, titulo=v["titulo"]), c)
            if j:
                n = dict(n, pista_video=json.dumps({"canal": v["canal"], "resumen": j.get("resumen"), "momentos": j.get("momentos"),
                                                    "tono": j.get("tono")}, ensure_ascii=False))
                log("Ola: la IA miró el video → %s" % (j.get("resumen") or "")[:150])
    except Exception as e:
        log("Ola: no pude mirar el video (%s); sigo con la noticia" % str(e)[:120])
    _instalar()
    from . import producir, publicar
    info = {"ola": {"canal": v["canal"], "bando": v["bando"], "video": v.get("url") or "https://youtu.be/" + v["id"],
                    "titulo": v["titulo"], "x": v["x"], "horas": v["horas"]}}
    # 13/12 (dueño: "creó un reel a las 00 hs con el modelo viejo"): la ola escribe con la sala de guionistas nueva (fx), con
    # la noticia de la ola como tema obligatorio. Si no logra un guion aprobado, la ola se saltea: NUNCA el guionista viejo.
    from fx import producir as fxp
    try:
        rid = fxp.producir_uno(c, est, ahora().strftime("%H:%M"), ahora(), prioridad=n, extra=info)
    except Exception as e:
        # no es un error del sistema: la IA no logró un guion que pase el verificador. Se anota y se sigue (sin mail de error).
        log("Ola: la sala de guionistas no logró un guion aprobado (%s). Se saltea esta ola." % str(e)[:200])
        reg["hechas"] = (reg["hechas"] + [{"fecha": iso(), "video": v["id"], "canal": v["canal"], "titulo": v["titulo"],
                                           "x": v["x"], "reel": None, "noticia": n["titulo"], "fallo": str(e)[:120]}])[-100:]
        guardar_json(ARCHIVO, reg)
        return
    r = est["reels"][rid]
    if o.get("saltear_silencio", True) and c["aprobacion"]["modo"] != "aprobar" and not publicar._es_plan_b(r) and not r.get("frenado_por_revisor"):
        r["estado"], r["programado"] = "aprobado", iso()      # una ola no espera: si llega tarde, ya no sirve
    try:   # 13/12: el horario fijo que iba a salir enseguida le cede el lugar (no salen dos pegados)
        from . import agenda
        agenda.ceder(est)
    except Exception as e:
        log("Ola: no pude liberar el horario cercano (%s)" % str(e)[:100])
    guardar_estado(est)
    reg["hechas"] = (reg["hechas"] + [{"fecha": iso(), "video": v["id"], "canal": v["canal"], "titulo": v["titulo"],
                                       "x": v["x"], "reel": rid, "noticia": n["titulo"]}])[-100:]
    guardar_json(ARCHIVO, reg)
    publicar.subir_pendientes()
    publicar.publicar_listos()
    return True


if __name__ == "__main__":
    main()
