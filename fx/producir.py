# -*- coding: utf-8 -*-
"""
PRODUCIR v2 · material escuchado → guion verificado → voz actuada → video a pantalla completa
=============================================================================================
Reemplaza a vl.producir para hacer el reel. Deja el reel en el MISMO formato que antes (datos/estado.json + salida/),
así la aprobación por GitHub, la publicación en Instagram/Facebook/YouTube, las métricas y las respuestas a
comentarios siguen funcionando igual.

Uso:  python -m fx.producir            (para el próximo horario libre)
      python -m fx.producir ahora      (ya, para dentro de 5 minutos)
      python -m fx.producir muestra    (muestra que no se publica)
"""
import os, sys, json, random, time, datetime
from vl.comun import RAIZ, SALIDA, cfg, leer_estado, guardar_estado, ahora, iso, slug, log, duracion
from . import guionista, voz, visual, render, memoria, canal


def sonidos(spec):
    ev, ult = [], -9
    for b in spec["beats"][1:]:
        t0 = b["t0"]
        if b["tipo"] in ("dato", "comparacion") :
            ev.append(("pip", t0 + 0.05))
        elif t0 - ult > 2.5 and b["tipo"] != "clip":
            ev.append(("aire", t0 - 0.08)); ult = t0
        if b.get("sello"):
            d = max(.5, b["t1"] - t0)
            ev.append(("golpe", t0 + min(d * .55, 1.3)))
        if b["tipo"] == "clip":
            ev.append(("whoosh", t0 - 0.15))
    return sorted(ev, key=lambda e: e[1])


def _noticia_de(g, info, c):
    n = info.get("noticia")
    if n:
        return n
    from vl import clips
    cat = clips.catalogo()
    cl = next((cat[b["clip"]] for b in g.get("beats", []) if b.get("visual") == "clip" and b.get("clip") in cat), None)
    medio = (cl or {}).get("canal") or canal.persona(c)["nombre"]
    return {"id": "fx-" + slug(g.get("tesis", "") or g["beats"][0].get("voz", ""), 40), "titulo": g.get("titulo_youtube") or g.get("tesis", ""),
            "fuente": medio, "fuentes": [medio], "link": "", "tema": (cl or {}).get("tema", "") or g.get("formato", "")}


def producir_uno(c, est, hora, programado, muestra=False, prioridad=None, extra=None):
    """prioridad: noticia obligatoria (una OLA); extra: datos que se guardan en el reel (ej. de qué ola salió)."""
    from vl import aprender as va, producir as vp, imagenes
    p = canal.persona(c)
    g, info = guionista.escribir(c, est, prioridad=prioridad)
    elegidos, ranking_clips, hablante = [], [], ""
    try:   # (antes de marcar los clips como usados) 12/12 (dueño): cada reel guarda POR QUÉ ganó su fragmento (desglose de vl/criterio.py) y contra quiénes
        from vl import clips as _cl
        elegidos = [b.get("clip") for b in g.get("beats", []) if b.get("visual") == "clip" and b.get("clip")]
        cat_c = _cl.catalogo()
        rec = _cl.recientes(cat_c, ahora())
        ranking_clips = [dict(id=k, puntaje=p_, elegido=k in elegidos, **_cl.desglose(v, None, rec)) for k, v, p_ in _cl.ranking()[:8]]
        for k in elegidos:
            if k in cat_c and k not in {x["id"] for x in ranking_clips}:
                ranking_clips.append(dict(id=k, puntaje=_cl.puntaje(cat_c[k], None, rec), elegido=True, **_cl.desglose(cat_c[k], None, rec)))
        if elegidos and elegidos[0] in cat_c:
            hablante = _cl.desglose(cat_c[elegidos[0]])["quien_tipo"] or "sin_dato"
    except Exception as e:
        log("No pude guardar el ranking de fragmentos:", str(e)[:120])
    rid = ahora().strftime("%Y%m%d-%H%M%S") + "-" + slug(g.get("tesis") or g["beats"][0].get("voz", ""), 30)
    partes, palabras, tiempos, fin, voz_id = voz.grabar(g, rid, c)
    n = _noticia_de(g, info, c)
    spec, usados = visual.armar_spec(rid, g, tiempos, palabras, fin, c, noticia=n)
    audio = os.path.join(SALIDA, rid + ".m4a")
    random.seed(rid)                 # 13/12: la variante B usa la MISMA música en el mismo punto (solo cambia el gancho)
    musica = vp.armar_audio(partes, sonidos(spec), fin, audio, c)
    video = os.path.join(SALIDA, rid + ".mp4")
    seg = render.render(rid, spec, audio, video, portada=video.replace(".mp4", ".jpg"))
    revision = None
    try:      # 13/12 (dueño): una IA mira y escucha el video TERMINADO antes de que te llegue (fx/revisor.py)
        from . import revisor
        revision = revisor.revisar(c, p, g, video, tiempos)
    except Exception as e:
        log("Revisor del video no disponible:", str(e)[:150])
    variante = None
    if g.get("gancho_b"):            # 13/12 (dueño): dos ganchos por video (fx/ganchos.py)
        try:
            from . import ganchos
            x = ganchos.armar_variante(c, rid, g, partes, palabras, tiempos, fin, spec, g["gancho_b"]) if ganchos.activo(c) else None
            if x:
                rid_b, spec_b, partes_b, fin_b = x
                audio_b = os.path.join(SALIDA, rid_b + ".m4a")
                random.seed(rid)
                vp.armar_audio(partes_b, sonidos(spec_b), fin_b, audio_b, c)
                render.render(rid_b, spec_b, audio_b, os.path.join(SALIDA, rid_b + ".mp4"))
                for f_ in (audio_b, partes_b[0][0]):
                    if os.path.exists(f_):
                        os.remove(f_)
                variante = dict(g["gancho_b"], id=rid_b, duracion=fin_b)
                log("🅱️ Video B listo (%s): %s" % (rid_b, g["gancho_b"]["voz"][:90]))
        except Exception as e:
            log("Video B no armado (sale con un solo gancho):", str(e)[:200])
    for a, _ in partes:
        if os.path.exists(a) and "/clips/" not in a.replace("\\", "/"):
            os.remove(a)
    os.remove(audio)
    if not muestra:
        try:
            imagenes.marcar_usadas({"beats": [{"imagen": k} for k in usados if not str(k).startswith("hd:")]})
        except Exception:
            pass
        try:
            from vl import clips
            for b in g["beats"]:
                if b.get("visual") == "clip":
                    clips.marcar_usado(b.get("clip"))
        except Exception:
            pass
    brazos = [["formato", g.get("formato", "")], ["hora", hora], ["voz", "gemini:" + voz_id]] + \
             ([["estructura", g["estructura"]]] if g.get("estructura") else []) + \
             ([["pos_clip", g["pos_clip"]]] if g.get("pos_clip") else []) + \
             ([["hablante", hablante]] if hablante else []) + [
              ["duracion", va.bucket_duracion(fin, c)], ["motor", "v2"]]
    for gr, k in brazos:
        va.marcar_uso(est, gr, k)
    modo = c["aprobacion"]["modo"]
    g["_v2"] = True
    # el publicador viejo (vl.publicar) lee b["visual"] y b["voz"] de cada bloque: los clips no tienen voz propia,
    # se deja la cita real entre comillas para que el aviso muestre qué se escucha en ese momento
    for b in g.get("beats") or []:
        b.setdefault("visual", "frase")
        if not b.get("voz"):
            cita = (b.get("cita") or b.get("texto") or b.get("pantalla") or "").strip()
            b["voz"] = ("«%s»" % cita) if (b.get("visual") == "clip" and cita) else (cita or "(clip %s)" % b.get("clip", ""))
    est["reels"][rid] = {
        "id": rid, "estado": "muestra" if muestra else ("aprobado" if modo == "automatico" else "pendiente"),
        "creado": iso(), "programado": iso(programado), "hora": hora,
        "noticia": {k: n.get(k) for k in ("id", "titulo", "fuente", "fuentes", "link", "tema")},
        "guion": g, "estilo": {"formato": g.get("formato"), "tono": g.get("tono") or g.get("estructura") or g.get("formato") or "v2", "motor": "v2", "idea": info.get("idea"), "jefe": info.get("jefe")},
        "motor_guion": info.get("motor"), "voz": "gemini:" + voz_id, "tema_visual": "v2", "duracion": fin,
        "potencial": n.get("puntaje"), "caption": vp.caption(g, n, c),
        "titulo_youtube": (g.get("titulo_youtube") or n.get("titulo") or "")[:95],
        "trial": bool(c.get("trial_reels", {}).get("activo")) and random.SystemRandom().random() < c.get("trial_reels", {}).get("proporcion", 0),
        "musica": musica, "brazos": brazos, "prueba": False, "portada": True, "ranking_clips": ranking_clips,
    }
    if variante:
        est["reels"][rid]["variante_b"] = variante
    if revision:
        est["reels"][rid]["revision_video"] = revision
        if revision.get("graves") and not muestra:      # un problema grave nunca sale solo: espera el OK del dueño
            est["reels"][rid]["frenado_por_revisor"] = True
            est["reels"][rid]["estado"] = "pendiente"
    if extra:
        est["reels"][rid].update(extra)
    if n.get("id") and not muestra:
        est["usadas"] = (est.get("usadas", []) + [n["id"]])[-300:]
    memoria.anotar(rid, g, "muestra" if muestra else "producido")
    log("🎬 Reel %s listo (%.1f s de video, render %d s) · %s" % (rid, fin, seg, g["beats"][0].get("voz", "")[:90]))
    return rid


def main():
    from vl import producir as vp, voz as vv
    c, est = cfg(), leer_estado()
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if c.get("pausado") and arg not in ("muestra",):
        log("Sistema en pausa (config.json → \"pausado\": true)."); return None
    if arg == "muestra":
        os.environ.setdefault("VL_PREFERIR_CITA", "1")     # la muestra prueba lo nuevo: si hay cita con video, va cita
    if arg in ("ahora", "muestra"):
        hora, dt = ahora().strftime("%H:%M"), ahora() + datetime.timedelta(minutes=5)
    else:
        hora, dt = vp.proximo_horario(c, est)
        if not hora:
            log("No hay horarios libres en las próximas horas."); return None
        from vl.agenda import TOPE_HORAS
        if (dt - ahora()).total_seconds() > TOPE_HORAS * 3600:
            log("El próximo horario (%s) está lejos: lo produzco más tarde, con material más fresco." % dt.strftime("%d/%m %H:%M")); return None
    try:
        rid = producir_uno(c, est, hora, dt, muestra=(arg == "muestra"))
    except vv.VozNoNatural as e:
        log("🎙️ Sin voz natural confirmada (%s): no publico voz robótica; se reintenta en el próximo turno." % e)
        est.setdefault("avisos", []).append({"fecha": iso(), "tipo": "sin_voz_natural", "detalle": str(e)[:300]})
        est["avisos"] = est["avisos"][-50:]; guardar_estado(est); return None
    except RuntimeError as e:
        log("No salió un reel a la altura (%s): se reintenta en el próximo turno." % str(e)[:300])
        est.setdefault("avisos", []).append({"fecha": iso(), "tipo": "v2_sin_guion", "detalle": str(e)[:300]})
        est["avisos"] = est["avisos"][-50:]; guardar_estado(est); return None
    guardar_estado(est)
    return rid


if __name__ == "__main__":
    main()
