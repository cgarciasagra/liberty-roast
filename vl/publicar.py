# -*- coding: utf-8 -*-
"""
PUBLICAR · aprobaciones y publicación
=====================================
modo "subir":     sube el reel recién producido a GitHub y te abre un aviso (Issue) con el video, el guion y la fuente.
modo "publicar":  lee tus respuestas y publica en Instagram, Facebook (y YouTube Shorts si está activo) los aprobados cuya hora llegó.
Respuestas en el Issue:  publicar · ahora · descartar: motivo  (el motivo se le pasa a la IA para que no lo repita)
                         aprender: regla  (aunque el reel ya haya salido: queda como lección del dueño, vl/lecciones.py)
"""
import os, sys, re, json, datetime, traceback
from .comun import SALIDA, cfg, leer_estado, guardar_estado, ahora, iso, desde_iso, log
from . import github, aprender, meta, youtube

APROBAR = re.compile(r"^\s*(publicar|publicalo|ok|okey|si|sí|dale|aprobado|aprobar|ahora)\b", re.I)
DESCARTAR = re.compile(r"^\s*(descartar|descartalo|no|rechazar|borrar)\b", re.I)
PORTADA_NO = re.compile(r"^\s*portada\s*(no\b|mal\b|fea\b|cambiar\b|cambiala\b|sin\b|:\s*(?!ok\b|si\b|sí\b|dale\b))", re.I)   # 12/12: se aprueba aparte


def _por_que_fragmento(r):
    """12/12 (dueño): por qué el reel usó ESE fragmento: su desglose (vl/criterio.py) y los mejores que tenía al lado."""
    rk = r.get("ranking_clips") or []
    if not rk:
        return []

    def linea(x):
        q = {"figura": x.get("quien_nombre") or "figura", "nombre": (x.get("quien_nombre") or "") + " (poco conocido)",
             "conductor": "conductor", "rol": "panelista/oyente", "": "sin dato"}.get(x.get("quien_tipo") or "", "")
        extra = "".join(" · %s %+g" % (t, x[k]) for k, t in (("cruce", "cruce"), ("variedad", "variedad"), ("rinde", "rinde en YouTube"))
                        if x.get(k))
        return "%.1f = nota %g · quién habla %+g (%s) · línea del canal %+g%s · antigüedad %+g%s" % (
            x["puntaje"], x["nota"], x["quien"], q, x["linea"], (" [%s/10]" % x["linea_ia"]) if x.get("linea_ia") is not None else "",
            x["antiguedad"], extra)
    out = ["", "**🎯 Fragmento:**"]
    for x in [x for x in rk if x.get("elegido")][:2]:
        out.append("- ✅ usado: " + linea(x))
    otros = [x for x in rk if not x.get("elegido")][:3]
    if otros:
        out.append("- los mejores que había al lado: " + " | ".join("%.1f (%s)" % (x["puntaje"], x.get("quien_nombre") or x.get("quien_tipo") or "—") for x in otros))
    return out


PORTADA_OK = re.compile(r"^\s*portada\s*(ok|okey|si|sí|dale|bien|aprobada|aprobar|va)\b", re.I)
PORTADA_INTENTOS = 3


def _rechazar_portada(r, txt, cid):
    """12/12 (dueño): la portada rechazada SE REHACE con lo que dijo el dueño y se vuelve a mandar en el mismo aviso,
    hasta que la apruebe (hasta 3 versiones). El reel sigue su curso aparte: si llega su hora y la portada nueva todavía
    no está aprobada, sale sin portada diseñada (nunca con una rechazada). El motivo queda como lección."""
    if cid in (r.get("portada_respuestas") or []):
        return
    r.setdefault("portada_respuestas", []).append(cid)
    motivo = re.sub(r"^\s*portada\s*(no|mal|fea|cambiar|cambiala|sin)?\s*:?\s*", "", github.motivo(txt) or txt, flags=re.I).strip()
    r.setdefault("portada_pedidos", []).append(motivo or "otra versión")
    try:
        from . import lecciones
        if motivo:
            lecciones.agregar("Portada: " + motivo, "portada rechazada en el aviso de %s" % r["id"])
    except Exception:
        pass
    if len(r["portada_pedidos"]) >= PORTADA_INTENTOS + 1:
        r["portada_estado"] = "sin"
        github.comentar(r["issue"], "🖼️ Portada rechazada %d veces: el reel sale sin portada diseñada. El motivo queda como regla." % len(r["portada_pedidos"]))
    else:
        r["portada_estado"] = "rehacer"
        github.comentar(r["issue"], "🖼️ Entendido. Rehago la portada con eso y te la mando acá en unos minutos para que la apruebes. "
                                    "El reel no se frena: si llega su hora sin portada aprobada, sale sin portada diseñada.")
    log("Portada rechazada", r["id"], motivo[:120])


def _aprobar_portada(r, cid):
    if cid in (r.get("portada_respuestas") or []):
        return
    r.setdefault("portada_respuestas", []).append(cid)
    r["portada_estado"] = "ok"
    log("Portada aprobada", r["id"])


def usar_portada(r):
    """¿Esta publicación lleva la portada diseñada? Solo si existe y no está rechazada ni esperando aprobación."""
    return bool(r.get("portada")) and r.get("portada_estado") in (None, "ok")


def portadas_por_rehacer(est=None):
    est = est or leer_estado()
    return [r for r in est.get("reels", {}).values()
            if r.get("portada_estado") == "rehacer" and r["estado"] in ("pendiente", "aprobado")]


def en_castellano(textos):
    """Canales en otro idioma (Roasted): traducción al castellano SOLO para el aviso al dueño, que no domina el inglés.
    Nunca se publica: el video, la placa y el texto de la publicación siguen en su idioma. Si la IA no responde, el aviso
    sale igual, sin la traducción."""
    pedido = ("Traducí al castellano rioplatense, claro y fiel, cada texto de esta lista. Respondé SOLO un JSON "
              '{"t": ["...", ...]} con la misma cantidad y el mismo orden.\n' + json.dumps(textos, ensure_ascii=False))
    try:   # primero la IA de apoyo gratis (no gasta el cupo de Gemini, que queda para los guiones)
        from . import ia_aux
        m = re.search(r"\{.*\}", ia_aux.texto(pedido, max_tokens=3000) or "", re.S)
        t = (json.loads(m.group(0)).get("t") or []) if m else []
        if len(t) == len(textos):
            return [str(x) for x in t]
    except Exception:
        pass
    try:
        from fx import ia
        r = ia.json_(cfg(), pedido, sistema="Sos traductor del inglés al castellano. Respondés solo JSON.", tipo="rapido",
                     temperatura=0.1)
        r = r[0] if isinstance(r, tuple) else r
        t = (r or {}).get("t") or []
        return [str(x) for x in t] if len(t) == len(textos) else []
    except Exception as e:
        log("Sin traducción para el aviso:", str(e)[:120])
        return []


def _en_castellano(r):
    """Bloque del aviso con el guion y el texto traducidos (solo si el canal no sale en castellano)."""
    try:
        from fx import canal
        if canal.idioma(cfg()) == "es":
            return []
    except Exception:
        return []
    vs = [b.get("voz") or b.get("cita") or "" for b in r["guion"]["beats"]]
    tr = en_castellano(vs + [r.get("caption") or ""])
    if not tr:
        return ["", "_(No pude traducir el guion al castellano esta vez.)_"]
    return (["", "**🇦🇷 En castellano (solo para vos, no se publica):**", "```"] +
            ["%d. %s" % (i + 1, t) for i, t in enumerate(tr[:-1])] + ["", "Publicación: " + tr[-1], "```"])


def _cuerpo(r, url_video):
    c = cfg()
    dt = desde_iso(r["programado"])
    nota = {"aprobar": "No se publica nada sin tu OK.",
            "silencio": "Si no respondés en %d minutos, se publica solo." % c["aprobacion"]["minutos_silencio"],
            "automatico": "Modo automático: se publica solo."}[c["aprobacion"]["modo"]]
    n = r["noticia"]
    guion = "\n".join("%d. [%s] %s" % (i + 1, b.get("visual", ""), b.get("voz") or b.get("cita") or "") for i, b in enumerate(r["guion"]["beats"]))
    return "\n".join([
        "### 🎬 [Ver el video](%s)" % url_video, "",
        "**Sale:** %s a las %s · **Duración:** %.0f s · **Guion:** %s · **Tono:** %s · **Voz:** %s%s" % (
            dt.strftime("%d/%m"), dt.strftime("%H:%M"), r["duracion"], r.get("motor_guion"), (r.get("estilo") or {}).get("tono") or (r.get("estilo") or {}).get("formato") or "-",
            (r["voz"].split(":", 1)[1] + " (Google)") if r["voz"].startswith("gemini:") else r["voz"].split("-")[-1].replace("Neural", ""), " · **Trial reel**" if r.get("trial") else ""),
        "", "**📰 Noticia:** [%s](%s) — %s (%d diarios)" % (n["titulo"], n.get("link") or "#", n["fuente"], len(n.get("fuentes") or [1])),
        ] + _por_que_fragmento(r) + _linea_guionista(r) + _seccion_respuestas(r) + [
        "", "**Guion:**", "```", guion, "```",
        "**Texto de la publicación:**", "```", r["caption"], "```",
        ] + _en_castellano(r) + _seccion_revisor(r) + _seccion_gancho_b(r) + _seccion_portada(r) + ["---",
        "Revisá que el dato sea correcto antes de que salga. Respondé: `publicar` · `ahora` · `descartar: motivo` · "
        "y si algo está mal aunque lo publiques: `aprender: lo que hay que corregir` (queda como regla para siempre)",
        "💡 **Cómo enseñarle:** `descartar: motivo` y `aprender: …` quedan los dos como reglas para siempre. Escribilo como te salga "
        "(_\"no aparece Duggan\"_ alcanza): el sistema lo convierte solo en regla general (_\"siempre que se nombra a alguien, se ve su "
        "cara\"_), une las repetidas y, si alguna vez te contradecís, gana lo último que dijiste. Si el reel sirve igual, respondé "
        "`publicar` y en la línea de abajo `aprender: …` (sale y aprende). No hay nada que aprobar los domingos: lo que aprende de los "
        "números se aplica solo y nunca pisa lo tuyo.",
        "**La portada se aprueba aparte:** `portada no: qué cambiar` → la rehago con eso y te la mando acá (hasta 3 veces); "
        "`portada ok` → la aprobás. El reel no se frena: si llega su hora sin portada aprobada, sale sin portada diseñada.", "", "_%s_" % nota])


def _es_plan_b(r):
    """12/12 (dueño): un reel que NO escribió la sala de guionistas nueva (fx) no usa la biblioteca de chicanas, ni las
    lecciones del dueño, ni la regla de canal partidario: nunca sale solo, necesita el OK del dueño."""
    return bool(r.get("plan_b")) or (r.get("estilo") or {}).get("motor") != "v2"


def _linea_guionista(r):
    """12/12 (dueño): cada aviso dice quién escribió el guion y qué tuvo en cuenta, para ver si el sistema hace caso."""
    try:
        from . import lecciones
        n_lec = len(lecciones.todas())
    except Exception:
        n_lec = 0
    if _es_plan_b(r):
        return ["", "⚠️ **Lo escribió el guionista VIEJO (plan B: el nuevo falló).** No usa la biblioteca de chicanas, ni tus "
                    "lecciones, ni la regla de canal partidario. **No sale solo:** si igual te sirve, respondé `publicar`."]
    return ["", "✍️ **Guionista nuevo** · formato: %s · usa la biblioteca de chicanas (las de nuestro lado como modelo de tono) "
                "y tus %d lecciones" % ((r.get("estilo") or {}).get("formato") or "-", n_lec)]


def _limpiar_motivo(m):
    """Los motivos guardados antes del 11/12 traen pegado el mail citado en una sola línea
    ("…es un error El vie, 11 dic 2026, 7:41, github-actions[bot] escribió: > Assigned #82…"): se corta ahí."""
    m = re.split(r"\s(?:El|On)\s+(?i:lun|mar|mi[eé]|jue|vie|s[aá]b|dom|mon|tue|wed|thu|fri|sat|sun)\w*\.?,?\s+\d{1,2}\s+\w{3,}\.?,?\s+20\d\d.*$", str(m or ""), maxsplit=1)[0]
    m = re.split(r"\s>\s", m, maxsplit=1)[0]
    m = re.sub(r"\s+", " ", m).strip()
    return "" if m == "sin motivo" else m


def _seccion_respuestas(r):
    """12/12 (dueño): si el reel contesta al rival con una respuesta verificada (fx/rebatir.py), el aviso muestra de dónde
    sale cada dato (medio, titular y enlace) para revisarlo en 5 segundos antes de que salga."""
    try:
        from fx import rebatir
        fs = rebatir.fuentes_de(r.get("guion") or {})
    except Exception:
        return []
    if not fs:
        return []
    out = ["", "🛡️ **Respuesta al rival: de dónde sale cada dato** (revisalo; es lo que te cubre ante una denuncia):"]
    for f in fs[:5]:
        fuente = ("[%s](%s)" % (f.get("fuente") or "fuente", f["url"])) if f.get("url") else (f.get("fuente") or "")
        out.append("- %s — %s%s" % (f.get("hecho", ""), fuente, (" · _%s_" % f["titular"][:90]) if f.get("titular") else ""))
    return out


def _seccion_revisor(r):
    try:
        from fx import revisor
        return revisor.seccion_aviso(r)
    except Exception:
        return []


def _seccion_gancho_b(r):
    """13/12 (dueño): el mismo reel con otro gancho (fx/ganchos.py). En Instagram salen los dos como reels de prueba y el que
    rinde llega a tus seguidores; Facebook y YouTube reciben el A."""
    vb = r.get("variante_b") or {}
    if not vb.get("id"):
        return []
    try:
        url = github.url_asset(vb["id"] + ".mp4")
    except Exception:
        url = None
    return ["", "**🅰️🅱️ Prueba de dos ganchos** (en Instagram salen los dos como reels de prueba; el que más retiene llega a tus "
                "seguidores):", "- A (%s): «%s»" % (vb.get("tipo_a") or "-", (r["guion"]["beats"][0].get("voz") or "")[:140]),
            "- B (%s): «%s»%s" % (vb.get("tipo_b") or "-", vb.get("voz", "")[:140], (" · [ver el video B](%s)" % url) if url else ""),
            "Si el B no te gusta: `sin b` (sale solo el A)."]


def _seccion_portada(r):
    """12/12 (dueño): la portada viaja en el mismo mail que el reel, para aprobar uno y el otro no."""
    if not r.get("portada"):
        return []
    try:
        url = github.url_asset(r["id"] + ".jpg")
    except Exception:
        url = None
    if not url:
        return []
    return ["", "**🖼️ Portada** (es lo primero que se ve en el perfil y en YouTube):", "", "![portada](%s)" % url, "",
            "[Ver la portada en grande](%s)" % url, ""]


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
        vb = r.get("variante_b") or {}
        if vb.get("id") and os.path.exists(os.path.join(SALIDA, vb["id"] + ".mp4")):
            try:
                github.subir_asset(os.path.join(SALIDA, vb["id"] + ".mp4"))
            except Exception as e:
                log("Video B no subido (sale solo el A):", str(e)[:150]); r.pop("variante_b", None)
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
    try:   # 12/12: "aprender: ..." / "regla: ..." respondido a un aviso queda como lección del dueño (vl/lecciones.py)
        from . import lecciones
        lecciones.leer_de_avisos(est)
    except Exception as e:
        log("Lecciones del dueño no leídas:", str(e)[:150])
    for r in est["reels"].values():
        # la portada se sigue leyendo aunque el reel ya esté aprobado (hasta que sale): "portada ok" llega después
        if r["estado"] == "aprobado" and r.get("issue") and r.get("portada_estado") in ("rehacer", "esperando"):
            for com in github.comentarios(r["issue"]):
                if com.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR"):
                    continue
                for linea in com.get("body", "").splitlines():
                    if PORTADA_OK.search(linea):
                        _aprobar_portada(r, str(com.get("id"))); break
                    if PORTADA_NO.search(linea):
                        _rechazar_portada(r, linea, str(com.get("id"))); break
            continue
        if r["estado"] != "pendiente":
            continue
        decision = None
        if r.get("issue"):
            for com in github.comentarios(r["issue"]):
                if com.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR"):
                    continue
                txt = com.get("body", "")
                lineas = txt.splitlines()
                for k, linea in enumerate(lineas):           # la portada se decide aparte, en su propia línea
                    if PORTADA_OK.search(linea) or PORTADA_NO.search(linea):
                        if PORTADA_OK.search(linea):
                            _aprobar_portada(r, str(com.get("id")))
                        else:
                            _rechazar_portada(r, linea, str(com.get("id")))
                        txt = "\n".join(lineas[:k] + lineas[k + 1:]).strip()
                        break
                if re.search(r"(?im)^\s*sin\s+b\b", txt) and r.get("variante_b") and not r["variante_b"].get("sin_b"):
                    r["variante_b"]["sin_b"] = "el dueño pidió solo el A"     # 13/12: prueba de dos ganchos cancelada
                    log("Gancho B cancelado por el dueño:", r["id"])
                if not txt:
                    continue
                if DESCARTAR.search(txt):
                    decision = ("descartar", txt)
                elif APROBAR.search(txt):
                    decision = ("ahora" if re.match(r"^\s*ahora", txt, re.I) else "publicar", txt)
        if decision and decision[0] == "descartar":
            r["estado"] = "descartado"
            r["motivo_descarte"] = github.motivo(decision[1]) or "sin motivo"
            aprender.castigar_descarte(est, r)    # el descarte juzga el contenido, no el horario ni la voz
            github.comentar(r["issue"], "🗑️ Descartado. La IA lo va a tener en cuenta en los próximos guiones.")
            github.cerrar(r["issue"], ["descartado"])
            _borrar_video(r)
            log("Descartado", r["id"])
        elif decision:
            r["estado"] = "aprobado"
            r["ok_dueno"] = True
            if decision[0] == "ahora":
                r["programado"] = iso()
            log("Aprobado", r["id"])
        elif c["aprobacion"]["modo"] == "automatico" and not _es_plan_b(r):
            r["estado"] = "aprobado"
        elif c["aprobacion"]["modo"] == "silencio" and not _es_plan_b(r):
            if (ahora() - desde_iso(r["creado"])).total_seconds() / 60 >= c["aprobacion"]["minutos_silencio"]:
                r["estado"] = "aprobado"; r["aprobado_por_silencio"] = True
                log("Aprobado por silencio", r["id"])
    try:   # 12/12 (dueño): cada motivo de descarte queda también como lección permanente (incluye los descartes anteriores)
        from . import lecciones
        for _r in est["reels"].values():
            _m = _limpiar_motivo(_r.get("motivo_descarte"))
            if _r.get("estado") == "descartado" and _m and _m != "sin motivo" and not _r.get("leccion_guardada"):
                lecciones.agregar("El dueño descartó un reel por esto (no repetir este error): " + _m, "descarte de %s" % _r["id"])
                _r["leccion_guardada"] = True
    except Exception as e:
        log("Descartes no guardados como lección:", str(e)[:150])
    try:   # 12/12 (dueño): la lista se reescribe en limpio apenas entra algo nuevo (si no cambió, no hace nada ni gasta IA)
        from . import lecciones
        lecciones.ordenar(c)
    except Exception as e:
        log("Lecciones no ordenadas:", str(e)[:150])


def _con_portada(video, jpg, seg=0.1):
    """YouTube no deja poner portada propia a los Shorts por la API (elige un cuadro del video) y Facebook a veces la ignora:
    por eso el video que va a YouTube y a Facebook ARRANCA con la portada diseñada. 10/12 (pedido del dueño): dura solo
    3 cuadros (0,1 s): quieto se ve como portada, y apenas arranca el reel desaparece en el acto (antes era medio segundo).
    Instagram usa la portada aparte y recibe el video original. Si algo falla, va el video original."""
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


def _borrar_vencidos(est):
    """Borra de GitHub los videos ya publicados hace más de 3 días (antes se borraban en el acto y el link del aviso
    daba 'Not Found' apenas salía el reel)."""
    from .comun import desde_iso
    cambios = False
    for r in est["reels"].values():
        if r.get("borrar_video") and desde_iso(r["borrar_video"]) <= ahora():
            _borrar_video(r)
            r.pop("borrar_video", None)
            cambios = True
    if cambios:
        guardar_estado(est)


def _borrar_video(r):
    if not github.activo():
        return
    try:
        github.borrar_asset(r["id"] + ".mp4"); github.borrar_asset(r["id"] + ".jpg")
    except Exception as e:
        log("No pude borrar el video de GitHub:", e)


def _fb_ab_bloqueado(est):
    """Si Facebook rechazó la prueba A/B, no se reintenta en 7 días (sale el A normal)."""
    t = est.get("fb_ab_bloqueado")
    return bool(t) and (ahora() - desde_iso(t)).total_seconds() < 7 * 86400


def revisar_pruebas_fb(est, tok=None):
    """13/12: cuando termina la prueba de ganchos de Facebook, el ganador ya está publicado: queda como EL reel de Facebook
    (métricas, comentarios, portada) y el resultado suma al aprendizaje de Facebook. Si a las 26 h no hubo ganador, se
    publica el A normal (nunca queda sin salir)."""
    pend = [r for r in est["reels"].values() if (r.get("variante_b") or {}).get("fb_test") and not r.get("facebook_id")]
    if not pend:
        return 0
    from fx import ganchos
    tok = tok or meta.token_pagina()
    n = 0
    for r in pend:
        vb = r["variante_b"]; fb = vb["fb_test"]
        try:
            pr = meta.leer_prueba_ab(fb["id"], tok)
        except Exception as e:
            log("Prueba de Facebook %s no leída: %s" % (fb["id"], str(e)[:120])); pr = {}
        lado = ganchos.evaluar_fb(est, r, pr)
        if lado:
            r["facebook_id"] = fb[lado]
            r.setdefault("publicado", iso())
            try:
                portada = os.path.join(SALIDA, r["id"] + ".jpg")
                if r.get("portada") and (os.path.exists(portada) or (github.activo() and github.bajar_asset(r["id"] + ".jpg", portada))):
                    meta.portada_facebook(r["facebook_id"], portada, tok)
            except Exception as e:
                log("Portada de Facebook no puesta:", str(e)[:120])
            n += 1
        elif (ahora() - desde_iso(fb["t"])).total_seconds() > 26 * 3600:
            log("La prueba de Facebook de %s no declaró ganador: sale el A normal" % r["id"])
            vb["fb_test"]["sin_ganador"] = True
            try:
                local = os.path.join(SALIDA, r["id"] + ".mp4")
                if os.path.exists(local) or (github.activo() and github.bajar_asset(r["id"] + ".mp4", local)):
                    r["facebook_id"] = meta.publicar_facebook(local, r["caption"], tok)["id"]
            except Exception as e:
                log("Facebook (A sin prueba) falló:", str(e)[:150])
    return n


def publicar_listos():
    c = cfg()
    est = leer_estado()
    if c.get("pausado"):
        log("Sistema en pausa: no se publica."); return
    leer_respuestas(est); guardar_estado(est)
    try:
        if revisar_pruebas_fb(est):
            guardar_estado(est)
    except Exception as e:
        log("Pruebas de Facebook no revisadas:", str(e)[:150])
    _borrar_vencidos(est)
    # un reel que perdió su horario por más de 3 horas ya no es noticia: se descarta solo
    for r in est["reels"].values():
        if r["estado"] in ("pendiente", "aprobado") and (ahora() - desde_iso(r["programado"])).total_seconds() > 3 * 3600:
            r["estado"] = "vencido"; log("Vencido (la noticia ya no es fresca):", r["id"])
            if r.get("issue") and github.activo():
                github.comentar(r["issue"], "⌛ No salió a tiempo y la noticia ya no es fresca: no se publica."); github.cerrar(r["issue"], ["descartado"])
    margen = ahora() + datetime.timedelta(minutes=15)
    # 13/12 (dueño): un reel del guionista viejo (plan B) NUNCA sale sin el OK escrito del dueño, venga de donde venga
    for r in est["reels"].values():
        if r["estado"] == "aprobado" and _es_plan_b(r) and not r.get("ok_dueno") and not r.get("publicado"):
            r["estado"] = "pendiente"
            log("Plan B sin tu OK: vuelve a esperar tu respuesta", r["id"])
        # 13/12: lo que el revisor del video frenó por un problema grave tampoco sale sin el OK del dueño
        if r["estado"] == "aprobado" and r.get("frenado_por_revisor") and not r.get("ok_dueno") and not r.get("publicado"):
            r["estado"] = "pendiente"
            log("El revisor del video encontró un problema grave: espera tu respuesta", r["id"])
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
    if r.get("portada") and not usar_portada(r):
        log("La portada de %s no está aprobada (%s): sale sin portada diseñada" % (r["id"], r.get("portada_estado")))
        if r.get("issue") and github.activo() and r.get("portada_estado") != "sin":
            github.comentar(r["issue"], "🖼️ Llegó la hora y la portada nueva no estaba aprobada: el reel sale sin portada diseñada.")
        r["portada"] = False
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
        vb = r.get("variante_b") or {}
        ab = bool(vb.get("id")) and not vb.get("sin_b") and (c.get("ab_ganchos") or {}).get("activo", False)
        # Facebook y YouTube prueban por su cuenta: si Instagram no aceptó su prueba, igual prueban (salvo que el dueño diga "sin b")
        ab_otras = bool(vb.get("id")) and vb.get("sin_b") != "el dueño pidió solo el A" and (c.get("ab_ganchos") or {}).get("activo", False)
        if not r.get("media_id"):
            try:
                if ab:      # 13/12: prueba de dos ganchos → el A también sale como reel de prueba (mismo público que el B)
                    try:
                        res = meta.publicar_instagram(local, r["caption"], tok, trial=True, ia=c["meta"]["marcar_como_ia"], thumb_ms=300,
                                                      url_publica=url_pub, cover_url=url_portada, estricto=True)
                    except meta.ErrorMeta as e:
                        if "prueba" not in str(e):
                            raise
                        log("Instagram no acepta reels de prueba en esta cuenta: sale el A normal y no se prueba el B (%s)" % str(e)[:120])
                        vb["sin_b"], ab = "instagram no acepta reels de prueba", False
                        res = meta.publicar_instagram(local, r["caption"], tok, trial=False, ia=c["meta"]["marcar_como_ia"],
                                                      thumb_ms=300, url_publica=url_pub, cover_url=url_portada)
                else:
                    res = meta.publicar_instagram(local, r["caption"], tok, trial=r.get("trial", False), ia=c["meta"]["marcar_como_ia"],
                                                  thumb_ms=300, url_publica=url_pub, cover_url=url_portada)
                r.update({"media_id": res["id"], "permalink": res.get("permalink"), "trial": res["trial"]})
                log("Publicado en Instagram:", res.get("permalink"))
            except Exception as e:
                errores["Instagram"] = str(e)[:300]
                log("Instagram falló:", e); traceback.print_exc()
        if ab and r.get("media_id") and r.get("trial") and not vb.get("media_id"):
            try:     # el B: SOLO como reel de prueba (nunca un segundo reel casi igual en el perfil)
                local_b = os.path.join(SALIDA, vb["id"] + ".mp4")
                if not os.path.exists(local_b) and github.activo():
                    github.bajar_asset(vb["id"] + ".mp4", local_b)
                try:
                    url_b = github.url_asset(vb["id"] + ".mp4") if github.activo() else None
                except Exception:
                    url_b = None
                rb = meta.publicar_instagram(local_b, r["caption"], tok, trial=True, ia=c["meta"]["marcar_como_ia"], thumb_ms=300,
                                             url_publica=url_b, cover_url=url_portada, estricto=True)
                vb.update({"media_id": rb["id"], "permalink": rb.get("permalink"), "publicado": iso()})
                r["variante_b"] = vb
                log("🅱️ Gancho B publicado como reel de prueba:", rb.get("permalink"))
            except Exception as e:
                vb["sin_b"] = str(e)[:200]; r["variante_b"] = vb
                log("Gancho B no publicado (el A sigue normal):", str(e)[:200])
        # 13/12 (dueño: "son públicos diferentes"): en Facebook la prueba de ganchos es la de Facebook (A y B como borrador,
        # Facebook los muestra a grupos distintos y publica solo el ganador). Si la app no tiene permiso, sale el A normal.
        if ab_otras and c["meta"]["publicar_en_facebook"] and not r.get("facebook_id") and not vb.get("fb_test") and not _fb_ab_bloqueado(est):
            try:
                local_b = os.path.join(SALIDA, vb["id"] + ".mp4")
                if not os.path.exists(local_b) and github.activo():
                    github.bajar_asset(vb["id"] + ".mp4", local_b)
                da = meta.subir_reel_borrador(_con_portada(local, portada) if r.get("portada") else local, r["caption"], tok)
                db = meta.subir_reel_borrador(_con_portada(local_b, portada) if r.get("portada") else local_b, r["caption"], tok)
                tid = meta.crear_prueba_ab(da, [db], tok, "Ganchos %s" % r["id"], minutos=int((c.get("ab_ganchos") or {}).get("fb_minutos", 60)))
                vb["fb_test"] = {"id": tid, "a": da, "b": db, "t": iso()}
                r["variante_b"] = vb
                log("🅰️🅱️ Facebook: prueba de ganchos creada (%s); Facebook publica solo el ganador" % tid)
            except Exception as e:
                est["fb_ab_bloqueado"] = iso()
                log("Facebook no aceptó la prueba de ganchos (sale el A normal; se reintenta en 7 días):", str(e)[:200])
        if c["meta"]["publicar_en_facebook"] and not r.get("facebook_id") and not vb.get("fb_test"):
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
                local_yt = local
                if ab_otras:     # 13/12: YouTube no tiene prueba: va el gancho que el YouTube del canal viene prefiriendo
                    from fx import ganchos
                    r["youtube_gancho"] = ganchos.elegir_yt(est, vb)
                    if r["youtube_gancho"] == "b":
                        local_yt = os.path.join(SALIDA, vb["id"] + ".mp4")
                        if not os.path.exists(local_yt) and not (github.activo() and github.bajar_asset(vb["id"] + ".mp4", local_yt)):
                            local_yt, r["youtube_gancho"] = local, "a"
                    log("YouTube: sale el gancho %s" % r["youtube_gancho"].upper())
                r["youtube_id"] = youtube.subir(_con_portada(local_yt, portada) if r.get("portada") else local_yt,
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
                # el video queda 3 días en el aviso (para mirarlo o compartirlo); después se borra solo
                r["borrar_video"] = (ahora() + datetime.timedelta(days=3)).isoformat(timespec="seconds")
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
    elif modo == "portadas":        # sale con 0 si hay portadas para rehacer (el flujo instala el motor solo entonces)
        sys.exit(0 if portadas_por_rehacer() else 1)
    else:
        try:
            publicar_listos()
        finally:
            try:
                publicar_avances()
            except Exception as e:
                log("Avances del episodio largo:", str(e)[:200])
