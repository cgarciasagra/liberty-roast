# -*- coding: utf-8 -*-
"""
PUBLICAR · aprobaciones y publicación
=====================================
modo "subir":     sube el reel recién producido a GitHub y te abre un aviso (Issue) con el video, el guion y la fuente.
modo "publicar":  lee tus respuestas y publica en Instagram, Facebook (y YouTube Shorts si está activo) los aprobados cuya hora llegó.
Respuestas en el Issue:  publicar · ahora · descartar: motivo  (el motivo se le pasa a la IA para que no lo repita)
"""
import os, sys, re, json, datetime, traceback
from .comun import SALIDA, cfg, leer_estado, guardar_estado, ahora, iso, desde_iso, log
from . import github, meta, youtube

APROBAR = re.compile(r"^\s*(publicar|publicalo|ok|okey|si|sí|dale|aprobado|aprobar|ahora)\b", re.I)
DESCARTAR = re.compile(r"^\s*(descartar|descartalo|no|rechazar|borrar)\b", re.I)


def en_castellano(textos):
    """Solo para el aviso al dueño (que no domina el inglés): traducción al castellano de lo que se va a publicar.
    Nunca se publica: el video, la placa y el texto de la publicación siguen 100% en inglés. Si la IA no responde, el aviso
    sale igual sin la traducción."""
    try:   # primero la IA de apoyo gratis (no gasta el cupo de Gemini, que queda para los guiones)
        from . import ia_aux
        t = ia_aux.texto("Traducí al castellano rioplatense, claro y fiel, cada texto de esta lista. Respondé SOLO un JSON "
                         '{"t": ["...", ...]} con la misma cantidad y el mismo orden.\n' + json.dumps(textos, ensure_ascii=False))
        m = re.search(r"\{.*\}", t or "", re.S)
        t = (json.loads(m.group(0)).get("t") or []) if m else []
        if len(t) == len(textos):
            return [str(x) for x in t]
    except Exception:
        pass
    try:
        from . import guion
        r, _m = guion._gemini("Traducí al castellano rioplatense, claro y fiel, cada texto de esta lista. Respondé solo JSON "
                              '{"t": ["...", ...]} con la misma cantidad y el mismo orden.\n' + json.dumps(textos, ensure_ascii=False),
                              cfg(), sistema="Sos traductor del inglés al castellano. Respondés solo JSON.")
        t = r.get("t") or []
        return t if len(t) == len(textos) else []
    except Exception as e:
        log("Sin traducción para el aviso:", str(e)[:120])
        return []


def _cuerpo(r, url_video):
    c = cfg()
    dt = desde_iso(r["programado"])
    nota = {"aprobar": "No se publica nada sin tu OK.",
            "silencio": "Si no respondés en %d minutos, se publica solo." % c["aprobacion"]["minutos_silencio"],
            "automatico": "Modo automático: se publica solo."}[c["aprobacion"]["modo"]]
    n = r["noticia"]
    guion = "\n".join("%d. [%s] %s" % (i + 1, b.get("visual", ""), b.get("voz") or b.get("cita") or "") for i, b in enumerate(r["guion"]["beats"]))
    _vs = [b.get("voz") or "" for b in r["guion"]["beats"]]
    _tr = en_castellano(_vs + [r["caption"]])
    es = (["", "**🇦🇷 En castellano (solo para vos, no se publica):**", "```"] +
          ["%d. %s" % (i + 1, t) for i, t in enumerate(_tr[:-1])] + ["", "Publicación: " + _tr[-1], "```"]) if _tr else []
    return "\n".join([
        "### 🎬 [Ver el video](%s)" % url_video, "",
        "**Sale:** %s a las %s · **Duración:** %.0f s · **Guion:** %s · **Tono:** %s · **Voz:** %s%s" % (
            dt.strftime("%d/%m"), dt.strftime("%H:%M"), r["duracion"], r.get("motor_guion"), (r.get("estilo") or {}).get("tono") or (r.get("estilo") or {}).get("formato") or "-",
            (r["voz"].split(":", 1)[1] + " (Google)") if r["voz"].startswith("gemini:") else r["voz"].split("-")[-1].replace("Neural", ""), " · **Trial reel**" if r.get("trial") else ""),
        "", "**📰 Noticia:** [%s](%s) — %s (%d diarios)" % (n["titulo"], n.get("link") or "#", n["fuente"], len(n.get("fuentes") or [1])),
        "", "**Guion:**", "```", guion, "```",
        "**Texto de la publicación:**", "```", r["caption"], "```"] + es + ["---",
        "Revisá que el dato sea correcto antes de que salga. Respondé: `publicar` · `ahora` · `descartar: motivo`", "", "_%s_" % nota])


def subir_pendientes():
    est = leer_estado()
    if not github.activo():
        log("Sin GitHub: los videos quedan en la carpeta salida/"); return
    github.asegurar_etiquetas()
    for r in est["reels"].values():
        if r.get("issue") or r["estado"] not in ("pendiente", "aprobado", "muestra"):
            continue
        mp4 = os.path.join(SALIDA, r["id"] + ".mp4")
        if not os.path.exists(mp4):
            continue
        a = github.subir_asset(mp4)
        jpg = mp4.replace(".mp4", ".jpg")
        if os.path.exists(jpg):
            github.subir_asset(jpg)
        if r["estado"] == "muestra":
            iss = github.crear_issue("🧪 MUESTRA (no se publica) · " + r["noticia"]["titulo"][:70],
                                     "**Esto es una muestra: no se publica nunca.**\n\n" + _cuerpo(r, a["browser_download_url"]).split("\n---\n")[0], ["aviso"])
            r["issue"] = iss["number"]; guardar_estado(est); log("Muestra subida: aviso #%s" % iss["number"]); continue
        titulo = "%s %s · %s" % ("✅" if r["estado"] == "aprobado" else "🕐", desde_iso(r["programado"]).strftime("%d/%m %H:%M"), r["noticia"]["titulo"][:70])
        iss = github.crear_issue(titulo, _cuerpo(r, a["browser_download_url"]), ["pendiente"])
        r["issue"] = iss["number"]
        guardar_estado(est)
        log("Aviso #%s abierto para %s" % (iss["number"], r["id"]))


def leer_respuestas(est):
    c = cfg()
    for r in est["reels"].values():
        if r["estado"] != "pendiente":
            continue
        decision = None
        if r.get("issue"):
            for com in github.comentarios(r["issue"]):
                if com.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR"):
                    continue
                txt = com.get("body", "")
                if DESCARTAR.search(txt):
                    decision = ("descartar", txt)
                elif APROBAR.search(txt):
                    decision = ("ahora" if re.match(r"^\s*ahora", txt, re.I) else "publicar", txt)
        if decision and decision[0] == "descartar":
            r["estado"] = "descartado"
            r["motivo_descarte"] = re.sub(r"^\s*\w+\s*:?\s*", "", decision[1])[:300] or "sin motivo"
            for g, k in r.get("brazos", []):
                if g in ("hora", "voz", "tema_visual"):   # el descarte juzga el contenido, no el horario ni la voz
                    continue
                est["brazos"].setdefault(g, {}).setdefault(k, {"ok": 0, "mal": 0, "usos": 0})["mal"] += 0.5
            github.comentar(r["issue"], "🗑️ Descartado. La IA lo va a tener en cuenta en los próximos guiones.")
            github.cerrar(r["issue"], ["descartado"])
            _borrar_video(r)
            log("Descartado", r["id"])
        elif decision:
            r["estado"] = "aprobado"
            if decision[0] == "ahora":
                r["programado"] = iso()
            log("Aprobado", r["id"])
        elif c["aprobacion"]["modo"] == "automatico":
            r["estado"] = "aprobado"
        elif c["aprobacion"]["modo"] == "silencio":
            if (ahora() - desde_iso(r["creado"])).total_seconds() / 60 >= c["aprobacion"]["minutos_silencio"]:
                r["estado"] = "aprobado"; r["aprobado_por_silencio"] = True
                log("Aprobado por silencio", r["id"])


def _con_portada(video, jpg, seg=0.5):
    """YouTube no deja poner portada propia a los Shorts por la API (elige un cuadro del video) y Facebook a veces la ignora:
    por eso el video que va a YouTube y a Facebook ARRANCA con la portada diseñada (medio segundo, que además funciona como
    cartel de gancho). Instagram usa la portada aparte y recibe el video original. Si algo falla, va el video original."""
    if not (jpg and os.path.exists(jpg)):
        return video
    out = video.replace(".mp4", "-conportada.mp4")
    if os.path.exists(out):
        return out
    import subprocess
    fil = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30,format=yuv420p[c];"
           "[2:v]scale=1080:1920,setsar=1,fps=30,format=yuv420p[v];[1:a]aresample=48000[a0];[2:a]aresample=48000[a1];"
           "[c][a0][v][a1]concat=n=2:v=1:a=1[ov][oa]")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", str(seg), "-i", jpg, "-f", "lavfi", "-t", str(seg),
                        "-i", "anullsrc=r=48000:cl=stereo", "-i", video, "-filter_complex", fil, "-map", "[ov]", "-map", "[oa]",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-c:a", "aac", "-b:a", "160k",
                        "-movflags", "+faststart", out], check=True, timeout=600)
        log("Video con la portada al principio (YouTube / Facebook)")
        return out
    except Exception as e:
        log("No pude poner la portada al principio del video:", str(e)[:150])
        return video

def _toca_youtube(est, c):
    """YouTube no premia subir de más: con muchos Shorts por día cada uno recibe menos alcance, y un canal que sube muchos
    videos parecidos se parece a lo que YouTube llama contenido repetitivo (sin monetización). Por eso: como máximo
    'max_shorts_dia' reels por día en YouTube (más el avance del episodio) y al menos 'horas_entre' horas entre uno y otro.
    Los demás reels salen igual en Instagram y Facebook."""
    from .comun import desde_iso
    y = c.get("youtube", {})
    tope, horas = int(y.get("max_shorts_dia", 3)), float(y.get("horas_entre", 2.5))
    hoy = ahora().date()
    subidos = [desde_iso(x["youtube_t"]) for x in est["reels"].values() if x.get("youtube_t")]
    if sum(1 for t in subidos if t.date() == hoy) >= tope:
        log("YouTube: ya salieron %d Shorts hoy; este reel va solo a Instagram y Facebook" % tope); return False
    if subidos and (ahora() - max(subidos)).total_seconds() < horas * 3600:
        log("YouTube: el último Short salió hace menos de %.1f h; este va solo a Instagram y Facebook" % horas); return False
    return True


def _borrar_video(r):
    if not github.activo():
        return
    try:
        github.borrar_asset(r["id"] + ".mp4"); github.borrar_asset(r["id"] + ".jpg")
    except Exception as e:
        log("No pude borrar el video de GitHub:", e)


def publicar_listos():
    c = cfg()
    est = leer_estado()
    if c.get("pausado"):
        log("Sistema en pausa: no se publica."); return
    leer_respuestas(est); guardar_estado(est)
    # un reel que perdió su horario por más de 3 horas ya no es noticia: se descarta solo
    for r in est["reels"].values():
        if r["estado"] in ("pendiente", "aprobado") and (ahora() - desde_iso(r["programado"])).total_seconds() > 3 * 3600:
            r["estado"] = "vencido"; log("Vencido (la noticia ya no es fresca):", r["id"])
            if r.get("issue") and github.activo():
                github.comentar(r["issue"], "⌛ No salió a tiempo y la noticia ya no es fresca: no se publica."); github.cerrar(r["issue"], ["descartado"])
    margen = ahora() + datetime.timedelta(minutes=15)
    listos = sorted([r for r in est["reels"].values() if r["estado"] == "aprobado" and desde_iso(r["programado"]) <= margen],
                    key=lambda r: r["programado"])
    if not listos:
        guardar_estado(est); log("Nada para publicar ahora."); return
    try:
        tok = meta.token_pagina()
    except meta.ErrorMeta as e:
        github.avisar("⚠️ No puedo conectarme con Instagram",
                      "Detalle: `%s`\n\n**Cómo se arregla:** generá un token nuevo en el Explorador de la API Graph, extendelo en el "
                      "Depurador de token y pegalo en GitHub → Settings → Secrets and variables → Actions → `META_USER_TOKEN`." % e)
        raise
    r = listos[0]   # uno por pasada
    local = os.path.join(SALIDA, r["id"] + ".mp4")
    if not os.path.exists(local):
        os.makedirs(SALIDA, exist_ok=True)
        if not (github.activo() and github.bajar_asset(r["id"] + ".mp4", local)):
            log("No encuentro el video de", r["id"]); r["estado"] = "error"; guardar_estado(est); return
    try:
        try:
            url_pub = github.url_asset(r["id"] + ".mp4") if github.activo() else None
        except Exception:
            url_pub = None
        portada = local.replace(".mp4", ".jpg")
        if not os.path.exists(portada) and github.activo():
            github.bajar_asset(r["id"] + ".jpg", portada)
        try:
            url_portada = github.url_asset(r["id"] + ".jpg") if (github.activo() and r.get("portada")) else None
        except Exception:
            url_portada = None
        # Cada red se publica POR SEPARADO: si Instagram falla, el reel igual sale en Facebook (la red que paga por vistas)
        # y en YouTube. Antes, un error de Instagram dejaba el reel sin publicar en ninguna parte.
        # Lo que ya salió queda anotado (media_id / facebook_id / youtube_id) y nunca se vuelve a subir: sin duplicados.
        errores = {}
        if not r.get("media_id"):
            try:
                res = meta.publicar_instagram(local, r["caption"], tok, trial=r.get("trial", False), ia=c["meta"]["marcar_como_ia"],
                                              thumb_ms=300, url_publica=url_pub, cover_url=url_portada)
                r.update({"media_id": res["id"], "permalink": res.get("permalink"), "trial": res["trial"]})
                log("Publicado en Instagram:", res.get("permalink"))
            except Exception as e:
                errores["Instagram"] = str(e)[:300]
                log("Instagram falló:", e); traceback.print_exc()
        if c["meta"]["publicar_en_facebook"] and not r.get("facebook_id"):
            try:
                _fb = meta.publicar_facebook(_con_portada(local, portada) if r.get("portada") else local, r["caption"], tok)
                r["facebook_id"] = _fb["id"]
                if _fb.get("post_id"):
                    r["facebook_post_id"] = _fb["post_id"]
                log("Publicado en Facebook:", r["facebook_id"])
                if r.get("portada") and os.path.exists(portada):
                    try:
                        meta.portada_facebook(r["facebook_id"], portada, tok)
                    except Exception as e:
                        log("Portada de Facebook no puesta:", str(e)[:150])
            except Exception as e:
                errores["Facebook"] = str(e)[:300]
                log("Facebook falló:", e)
        if not r.get("youtube_id") and youtube.activo() and not est.get("youtube_bloqueado") and _toca_youtube(est, c):
            try:
                tags = re.findall(r"#\w+", r["caption"])
                r["youtube_id"] = youtube.subir(_con_portada(local, portada) if r.get("portada") else local,
                                                r["titulo_youtube"], r["caption"], tags)
                r["youtube_t"] = iso()
                if r.get("portada") and os.path.exists(portada):
                    try:
                        youtube.miniatura(r["youtube_id"], portada)
                    except Exception as e:
                        log("Portada del Short no puesta:", str(e)[:150])
            except youtube.BloqueoPrivado as e:
                est["youtube_bloqueado"] = iso()
                github.avisar("⚠️ YouTube dejó los Shorts en privado",
                              "YouTube bloquea en **privado** los videos subidos por programas que no pasaron su auditoría. "
                              "Dejé de subir a YouTube para no llenar tu canal de videos ocultos.\n\n"
                              "**Cómo se arregla (gratis):** completá el formulario *YouTube API Services - Audit and Quota Extension Form* "
                              "con el número de tu proyecto de Google Cloud. Cuando te lo aprueben, borrá la línea `youtube_bloqueado` "
                              "de `datos/estado.json` y vuelve a subir solo.\n\nMientras tanto, podés subir los Shorts a mano desde el video del aviso.")
            except Exception as e:
                errores["YouTube"] = str(e)[:300]
                log("YouTube falló:", e)
        if r.get("media_id") or r.get("facebook_id") or r.get("youtube_id"):
            r["estado"] = "publicado"
            r.setdefault("publicado", iso())
            if errores:
                r["errores_publicacion"] = errores
            enlaces = [x for x in (r.get("permalink") or (r.get("media_id") and "Instagram " + r["media_id"]),
                                   r.get("facebook_id") and "Facebook " + r["facebook_id"],
                                   r.get("youtube_id") and "https://youtube.com/shorts/" + r["youtube_id"]) if x]
            if r.get("issue"):
                nota = ""
                if errores:
                    nota = ("\n\n⚠️ No salió en: %s. El video queda en el aviso para subirlo a mano.\n%s" %
                            (", ".join(errores), "\n".join("- %s: `%s`" % kv for kv in errores.items())))
                github.comentar(r["issue"], "🚀 Publicado: %s%s" % (" · ".join(enlaces), nota))
                github.cerrar(r["issue"], ["publicado"])
            if not errores:
                _borrar_video(r)
        else:
            r["intentos"] = r.get("intentos", 0) + 1
            log("No se pudo publicar %s en ninguna red (%d/3): %s" % (r["id"], r["intentos"], errores))
            if r["intentos"] >= 3:
                r["estado"] = "error"
                github.avisar("⚠️ No se pudo publicar un reel", "Reel `%s` falló 3 veces en todas las redes.\n\n%s" % (
                    r["id"], "\n".join("- %s: `%s`" % kv for kv in errores.items())))
    except Exception as e:
        r["intentos"] = r.get("intentos", 0) + 1
        log("Error publicando %s: %s" % (r["id"], e)); traceback.print_exc()
        if r["intentos"] >= 3:
            r["estado"] = "error"
            github.avisar("⚠️ No se pudo publicar un reel", "Reel `%s` falló 3 veces.\n\nÚltimo error: `%s`" % (r["id"], e))
    guardar_estado(est)


def publicar_avances():
    """El avance de cada episodio largo, como reel en Instagram y Facebook, a su hora (25 min después del episodio)."""
    from . import largo
    c = cfg()
    if c.get("pausado"):
        return
    d = largo.leer()
    pend = [v for v in d.get("videos", {}).values() if (v.get("avance_reel") or {}).get("estado") == "pendiente"]
    if not pend:
        return
    for v in pend:
        a = v["avance_reel"]
        t = desde_iso(a["programado"])
        if t > ahora() + datetime.timedelta(minutes=10):
            continue
        if (ahora() - t).total_seconds() > 6 * 3600:
            a["estado"] = "vencido"; log("Avance vencido:", a["asset"]); continue
        local = os.path.join(SALIDA, a["asset"])
        os.makedirs(SALIDA, exist_ok=True)
        try:
            if not os.path.exists(local) and not (github.activo() and github.bajar_asset(a["asset"], local)):
                raise RuntimeError("no encuentro el video del avance")
            tok = meta.token_pagina()
            try:
                url_pub = github.url_asset(a["asset"]) if github.activo() else None
            except Exception:
                url_pub = None
            errores = {}
            if not a.get("media_id"):   # cada red por separado: si Instagram falla, igual sale en Facebook
                try:
                    res = meta.publicar_instagram(local, a["caption"], tok, ia=c["meta"]["marcar_como_ia"], thumb_ms=300, url_publica=url_pub)
                    a.update(media_id=res["id"], permalink=res.get("permalink"))
                    log("Avance del episodio publicado en Instagram:", res.get("permalink"))
                except Exception as e:
                    errores["Instagram"] = str(e)[:200]; log("Avance: Instagram falló:", e)
            if c["meta"].get("publicar_en_facebook") and not a.get("facebook_id"):
                try:
                    a["facebook_id"] = meta.publicar_facebook(local, a["caption"], tok)["id"]
                except Exception as e:
                    errores["Facebook"] = str(e)[:200]; log("Avance: Facebook falló:", e)
            if not (a.get("media_id") or a.get("facebook_id")):
                raise RuntimeError("no salió en ninguna red: %s" % errores)
            a.update(estado="publicado", publicado=a.get("publicado") or iso())
        except Exception as e:
            a["intentos"] = a.get("intentos", 0) + 1
            log("No pude publicar el avance (%d/3): %s" % (a["intentos"], str(e)[:200]))
            if a["intentos"] >= 3:
                a["estado"] = "error"
        finally:
            if os.path.exists(local):
                os.remove(local)
        break   # uno por pasada
    largo.guardar(d)


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "publicar"
    if modo == "subir":
        subir_pendientes()
    else:
        try:
            publicar_listos()
        finally:
            try:
                publicar_avances()
            except Exception as e:
                log("Avances del episodio largo:", str(e)[:200])
