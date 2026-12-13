# -*- coding: utf-8 -*-
"""
EL LÍDER EN VIVO · cuando Milei (Vara) o Trump (Roasted, Sin Pelos) habla AHORA, el reel sale primero
======================================================================================================
13/12 (dueño): "cuando aparezca Trump o Milei hablando en vivo en algún lugar, esa debe ser la prioridad de armado rápido y
publicado, para ser los primeros: la gente quiere verlos a ellos".

Cómo funciona (corre cada 10 minutos, con su propio turno: nunca hace esperar ni cancela a las otras tareas):
  1. DETECTAR (liviano, segundos): mira los feeds públicos de los canales donde el líder aparece en vivo (Casa Rosada,
     White House, Fox, Forbes…; lista por país en LIDER, se puede cambiar en config.json → lider.canales). Se queda con
     los videos de las últimas horas cuyo título lo nombra (o del canal propio del líder) y pregunta a YouTube si están
     AL AIRE o si terminaron hace poco.
  2. CAPTURAR: si está al aire, graba los últimos ~12 minutos del directo (video + audio); si ya terminó, baja el audio.
  3. ELEGIR: Whisper transcribe y la IA elige el mejor momento en que habla EL LÍDER (no el periodista ni el presentador),
     de 8 a 60 segundos; una segunda IA escucha el audio y confirma que es su voz. Si no es él, no se usa.
  4. ARMAR Y PUBLICAR: con ese fragmento como clip obligatorio, la sala de guionistas (estratega, guionista, editor de
     postura, legal, director de arte) arma el reel y sale enseguida, sin esperar turno (como una ola). Si el canal publica
     solo con tu aprobación, te llega el aviso al toque.
Límites: config.json → lider.max_por_dia (4) y un segundo reel del mismo directo solo si sigue al aire 40 minutos después.
Si YouTube pide "no soy un robot" a este servidor, no se esquiva: se anota y se reintenta en la próxima vuelta.
Uso: python -m vl.lider            (detecta y, si hay, arma y publica)
     python -m vl.lider detectar   (solo muestra qué encontró)
"""
import os, re, sys, json, glob, time, shutil, datetime, subprocess
from .comun import duracion, RAIZ, DATOS, cfg, leer_json, guardar_json, leer_estado, guardar_estado, ahora, iso, desde_iso, log, norm, slug

ARCHIVO = DATOS + "/lider.json"
YT_API = "https://www.googleapis.com/youtube/v3/videos"
HORAS_ATRAS = 4            # un discurso que terminó hace más de esto ya no es "primero"
MIN_ENTRE_CORTES = 40      # segundo reel del mismo directo: solo si sigue al aire y pasaron estos minutos
VENTANA_VIVO_S = 720       # cuánto del directo se mira (los últimos ~12 minutos)
AUDIO_MAX_S = 3600         # de un discurso ya terminado se mira como mucho la primera hora

# Por país (vl/pais_us.py lo reemplaza para Roasted y Sin Pelos). 'propios' = canales del líder o de su gobierno: ahí todo
# video es de él. En los demás, el título tiene que nombrarlo.
LIDER = {
    "nombre": "Javier Milei",
    "slug": "javier-milei",
    "patron": r"\bmilei\b|\bjavier milei\b|cadena nacional|presidente de la naci[oó]n",
    # Casa Rosada sube también las conferencias del vocero: por eso va con el filtro del título, no como canal propio
    "propios": {},
    "canales": {"Casa Rosada": "@casarosada", "TN": "@todonoticias", "A24": "@A24com", "Neura": "UC-40U87JsevMIMn7PMw4jPw",
                "Carajo": "UC4mdhKZXjrKoq5aVG6juHEg", "La Derecha Diario TV": "UCicmqOz0mgEUY_NqgEbWy1A"},
}
from . import pais as _pais
_pais.aplicar(globals(), "lider")


def _conf(c):
    o = {"activo": True, "max_por_dia": 4}
    o.update(c.get("lider") or {})
    return o


def _canales(c):
    """{nombre: (ref, propio)}: los de LIDER más los que el dueño agregue en config.json → lider.canales / lider.propios."""
    o = _conf(c)
    out = {n: (r, True) for n, r in dict(LIDER["propios"], **(o.get("propios") or {})).items()}
    out.update({n: (r, False) for n, r in dict(LIDER["canales"], **(o.get("canales") or {})).items()})
    return out


def _lo_nombra(texto):
    return bool(re.search(LIDER["patron"], norm(texto or ""), re.I))


def _estado_api(ids):
    """{id: {"vivo": bool, "termino": datetime|None, "titulo", "dur"}} con la API de YouTube (1 unidad por pedido)."""
    k = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not k or not ids:
        return None
    import requests
    out = {}
    for i in range(0, len(ids), 50):
        r = requests.get(YT_API, params={"part": "snippet,liveStreamingDetails,contentDetails", "id": ",".join(ids[i:i + 50]), "key": k},
                         timeout=25)
        if r.status_code != 200:
            log("Líder: la API de YouTube respondió %s" % r.status_code)
            return None
        for it in r.json().get("items", []):
            sn, lv = it.get("snippet") or {}, it.get("liveStreamingDetails") or {}
            fin = lv.get("actualEndTime")
            out[it["id"]] = {"vivo": sn.get("liveBroadcastContent") == "live", "proximo": sn.get("liveBroadcastContent") == "upcoming",
                             "termino": desde_iso(fin.replace("Z", "+00:00")) if fin else None, "titulo": sn.get("title", ""),
                             "descripcion": (sn.get("description") or "")[:600], "fue_vivo": bool(lv)}
    return out


def _estado_ytdlp(vid):
    from . import clips
    m = json.loads(clips._ytdlp(["-J", "--skip-download", "https://www.youtube.com/watch?v=" + vid], 90))
    st = m.get("live_status") or ""
    fin = None
    if st in ("was_live", "post_live") and m.get("release_timestamp") and m.get("duration"):
        fin = datetime.datetime.fromtimestamp(m["release_timestamp"] + m["duration"], ahora().tzinfo)
    return {"vivo": st == "is_live", "proximo": st == "is_upcoming", "termino": fin, "titulo": m.get("title", ""),
            "descripcion": (m.get("description") or "")[:600], "fue_vivo": st in ("is_live", "was_live", "post_live")}


def detectar(c=None):
    """Videos del líder AL AIRE o recién terminados, del más urgente al menos. Liviano: feeds públicos + 1 pedido a la API."""
    from . import termometro, estudio
    c = c or cfg()
    cache = leer_json(DATOS + "/estudio_canales.json", {})
    h = ahora()
    cands = []
    for nombre, (ref, propio) in _canales(c).items():
        try:
            vids = estudio._feed(termometro._id_canal(ref, cache))
        except Exception as e:
            log("Líder: no pude leer %s (%s)" % (nombre, str(e)[:80]))
            continue
        for v in vids[:8]:
            try:
                edad = (h - desde_iso(v["fecha"].replace("Z", "+00:00"))).total_seconds() / 3600
            except Exception:
                continue
            if edad <= HORAS_ATRAS + 2 and (propio or _lo_nombra(v["titulo"])):
                cands.append(dict(v, canal=nombre, propio=propio))
    guardar_json(DATOS + "/estudio_canales.json", cache)
    if not cands:
        return []
    est = _estado_api([v["id"] for v in cands])
    out = []
    for v in cands:
        try:
            s = (est or {}).get(v["id"]) if est is not None else _estado_ytdlp(v["id"])
        except Exception as e:
            log("Líder: no pude ver el estado de %s (%s)" % (v["id"], str(e)[:100]))
            continue
        if not s or s["proximo"]:
            continue
        if not (v["propio"] or _lo_nombra(s["titulo"] + " " + s["descripcion"])):
            continue
        if s["vivo"]:
            v.update(s, urgencia=0)
        elif s["termino"] and (h - s["termino"]).total_seconds() <= HORAS_ATRAS * 3600:
            v.update(s, urgencia=1 + (h - s["termino"]).total_seconds() / 3600)
        elif not s["fue_vivo"]:
            # un video subido (no un directo): cuenta si es de las últimas horas y es un discurso o declaración suya
            if (h - desde_iso(v["fecha"].replace("Z", "+00:00"))).total_seconds() > HORAS_ATRAS * 3600:
                continue
            v.update(s, urgencia=2)
        else:
            continue
        out.append(v)
    return sorted(out, key=lambda v: v["urgencia"])


# ---------------------------------------------------------------------------------------------------------------------
# CAPTURA
# ---------------------------------------------------------------------------------------------------------------------
def _tmp():
    d = os.path.join(RAIZ, "clips", "_lider_tmp")
    os.makedirs(d, exist_ok=True)
    return d


def capturar_vivo(v):
    """Los últimos ~12 minutos del directo (video 720p como mucho + audio) en un .ts. None si no se pudo."""
    from . import clips
    url = "https://www.youtube.com/watch?v=" + v["id"]
    m3u8 = clips._ytdlp(["-g", "-f", "best[height<=720][protocol*=m3u8]/best[protocol*=m3u8]", url], 120).strip().splitlines()
    if not m3u8:
        return None
    dest = os.path.join(_tmp(), v["id"] + ".ts")
    # se arranca ~12 minutos atrás en la lista del directo: lo ya emitido baja rápido y el resto se graba en vivo
    cmd = ["ffmpeg", "-v", "error", "-y", "-live_start_index", "-240", "-i", m3u8[0], "-t", str(VENTANA_VIVO_S),
           "-map", "0:v:0?", "-map", "0:a:0", "-c", "copy", dest]
    try:
        subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=VENTANA_VIVO_S + 300)
    except subprocess.TimeoutExpired:
        pass
    return dest if os.path.exists(dest) and os.path.getsize(dest) > 200000 else None


def capturar_audio(v):
    """Audio del discurso ya terminado (o subido), como mucho la primera hora."""
    from . import clips
    url = "https://www.youtube.com/watch?v=" + v["id"]
    destino = os.path.join(_tmp(), v["id"] + ".%(ext)s")
    clips._ytdlp(["-f", "bestaudio", "--download-sections", "*0-%d" % AUDIO_MAX_S, "-x", "--audio-format", "mp3",
                  "--audio-quality", "7", "-o", destino, url], 900)
    mp3 = os.path.join(_tmp(), v["id"] + ".mp3")
    return mp3 if os.path.exists(mp3) else None


def _audio_de(ruta):
    mp3 = os.path.splitext(ruta)[0] + ".audio.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", mp3],
                   check=True, stdin=subprocess.DEVNULL, timeout=600)
    return mp3


# ---------------------------------------------------------------------------------------------------------------------
# ELEGIR EL MOMENTO (y confirmar que habla él)
# ---------------------------------------------------------------------------------------------------------------------
ELEGIR = {
    "en": """You are the editor of %(n)s. OUR SIDE: %(pub)s
Below is the transcript (with the start second of each line) of %(lider)s %(como)s: "%(titulo)s" (%(canal)s).
Find the best moments where %(lider)s HIMSELF speaks (never the host, a reporter, an interpreter or another guest) for a reel
that our audience will share: a strong line, an attack on rivals, an announcement, a funny moment, a promise, a number.
Each moment 8 to 60 seconds, complete idea, starting and ending on a complete sentence, understandable on its own.
Score each 1-10 (7+ = worth it; be demanding). Up to 2 moments, best first, not overlapping.
Return ONLY JSON: {"momentos": [{"inicio": <second>, "fin": <second>, "nota": <1-10>, "texto": "<what he says, verbatim>",
"tema": "<3 to 8 words>", "por_que": "<1 line>", "seguro_que_es_el": true|false}], "temas": ["<2 to 5 topics he talked about>"]}
If he does not speak or nothing reaches 7, return {"momentos": [], "temas": [...]}.

TRANSCRIPT:
%(texto)s""",
    "es": """Sos editor de %(n)s. NUESTRO LADO: %(pub)s
Abajo está la transcripción (con el segundo de inicio de cada línea) de %(lider)s %(como)s: "%(titulo)s" (%(canal)s).
Buscá los mejores momentos en que habla %(lider)s EN PERSONA (nunca el conductor, un periodista, un traductor ni otro invitado)
para un reel que los nuestros quieran compartir: una frase fuerte, un ataque a los rivales, un anuncio, un momento gracioso,
una promesa, un número. Cada momento de 8 a 60 segundos, idea completa, que empiece y termine en frase completa y se entienda sola.
Nota de 1 a 10 (7 o más = vale la pena; sé exigente). Hasta 2 momentos, el mejor primero, sin superponerse.
Devolvé SOLO JSON: {"momentos": [{"inicio": <segundo>, "fin": <segundo>, "nota": <1-10>, "texto": "<lo que dice, textual>",
"tema": "<3 a 8 palabras>", "por_que": "<1 línea>", "seguro_que_es_el": true|false}], "temas": ["<2 a 5 temas de los que habló>"]}
Si no habla él o nada llega a 7, devolvé {"momentos": [], "temas": [...]}.

TRANSCRIPCIÓN:
%(texto)s""",
}


def elegir(c, v, segs):
    from fx import canal
    from . import clips
    p = canal.persona(c)
    en = p["idioma"] == "en"
    texto = "\n".join("[%d] %s" % (int(a), t) for a, _, t in segs)[:70000]
    como = ("live right now" if v.get("vivo") else "in a speech from the last hours") if en else \
           ("en vivo ahora" if v.get("vivo") else "en un discurso de las últimas horas")
    r = clips._gemini_json(ELEGIR["en" if en else "es"] % {"n": p["nombre"], "pub": p["publico"], "lider": LIDER["nombre"],
                                                          "como": como, "titulo": v.get("titulo", ""), "canal": v["canal"],
                                                          "texto": texto}, c)
    ok = []
    for m in (r.get("momentos") if isinstance(r, dict) else None) or []:
        try:
            a, b, n = float(m["inicio"]), float(m["fin"]), float(m.get("nota") or 0)
        except Exception:
            continue
        fin_frase = [f for s, f, _ in segs if s <= b <= f + 0.5]   # el corte termina donde termina la frase de verdad
        if fin_frase:
            b = max(b, fin_frase[0])
        if n >= 7 and m.get("seguro_que_es_el") is not False and 8 <= b - a <= 65 and not any(a < y and b > x for x, y, _ in ok):
            ok.append((a, b, dict(m, inicio=a, fin=b)))
    return [m for _, _, m in ok][:2]


def es_su_voz(mp3, c):
    """Una IA ESCUCHA el fragmento y confirma que habla el líder. Sin confirmación, el fragmento no se usa."""
    import base64, requests
    datos = base64.b64encode(open(mp3, "rb").read()).decode()
    pedido = ("Listen. Is the main speaker in this audio %s himself (not an impersonator, a host, a reporter or an interpreter)? "
              'Return ONLY JSON: {"es_el": true|false, "seguridad": <0-10>}' % LIDER["nombre"])
    for modelo in c["ia"]["modelos_gemini"]:
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
        body = {"contents": [{"parts": [{"inlineData": {"mimeType": "audio/mp3", "data": datos}}, {"text": pedido}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
        try:
            r = requests.post(url, json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=120)
        except Exception:
            continue
        if r.status_code != 200:
            continue
        try:
            txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"] if not p.get("thought"))
            j = json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip())
            return bool(j.get("es_el")) and float(j.get("seguridad") or 0) >= 7
        except Exception:
            continue
    return False


def cortar(v, origen, m, c):
    """Deja el clip en el catálogo (audio + video si lo hay) y devuelve su id."""
    from . import clips, radio
    a, b = max(0.0, float(m["inicio"]) - 0.25), float(m["fin"]) + 0.5
    cid = "clip-lider-%s-%s" % (v["id"][:8], ahora().strftime("%H%M"))
    os.makedirs(clips.AUTO, exist_ok=True)
    mp3 = os.path.join(clips.AUTO, cid + ".mp3")
    video = None
    if origen.endswith(".ts"):     # del directo grabado: video y audio salen del MISMO archivo, con la misma línea de tiempo
        video = os.path.join(clips.AUTO, cid + ".mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % a, "-t", "%.2f" % (b - a), "-i", origen,
                        "-vf", "scale=-2:'min(720,ih)'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-g", "15",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", video], check=True, stdin=subprocess.DEVNULL, timeout=300)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-b:a", "128k", mp3], check=True,
                       stdin=subprocess.DEVNULL, timeout=120)
    else:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % a, "-t", "%.2f" % (b - a), "-i", origen, "-ac", "1",
                        "-b:a", "128k", "-af", "afade=t=in:d=0.08,afade=t=out:st=%.2f:d=0.25" % max(0, b - a - 0.25), mp3],
                       check=True, stdin=subprocess.DEVNULL, timeout=120)
        try:     # de un discurso ya subido: se baja SOLO ese tramo en video
            video = clips.bajar_video("https://www.youtube.com/watch?v=" + v["id"], "*%.1f-%.1f" % (a, b), cid,
                                      {"nombre": v["canal"]}, c.get("clips", {}))
        except clips.Bloqueado:
            raise
        except Exception as e:
            log("Líder: sin video del tramo (%s): va con el audio y su foto" % str(e)[:100])
    if not es_su_voz(mp3, c):
        log("Líder: la IA no confirma que sea la voz de %s en ese tramo: no se usa" % LIDER["nombre"])
        for x in (mp3, video):
            if x and os.path.exists(x):
                os.remove(x)
        return None
    texto = m.get("texto", "")
    try:
        texto = clips.transcribir(mp3, c) or texto
    except Exception:
        pass
    try:
        pal = clips.alinear(texto, radio._palabras_oidas(mp3))
    except Exception as e:
        log("Líder: sin tiempos por palabra (%s)" % str(e)[:100]); pal = []
    ind = clips.catalogo()
    ind[cid] = {"archivo": os.path.relpath(mp3, RAIZ), "quien": LIDER["nombre"], "entrevistador": "", "palabras": [list(x) for x in pal],
                "canal": v["canal"], "fuente": v["canal"], "bando": "afin", "titulo": v.get("titulo", ""), "yt_id": v["id"],
                "url": "https://www.youtube.com/watch?v=%s&t=%d" % (v["id"], int(a)), "texto": texto, "tema": m.get("tema", ""),
                "tipo": "figura", "nota": m.get("nota"), "linea": 10, "cruce": False, "lider": True,
                "vivo": bool(v.get("vivo")), "dur": round(duracion(mp3), 1), "fecha": iso(),
                "licencia": "discurso público · fragmento con comentario", "video": os.path.relpath(video, RAIZ) if video else "",
                "emitido": iso()}
    clips._guardar(ind)
    log("🎤 Clip de %s listo (nota %s, %.0f s): \"%s\"" % (LIDER["nombre"], m.get("nota"), b - a, texto[:100]))
    return cid


# ---------------------------------------------------------------------------------------------------------------------
# PRINCIPAL
# ---------------------------------------------------------------------------------------------------------------------
def _puede(reg, v, o):
    hoy = ahora().strftime("%Y-%m-%d")
    if sum(1 for x in reg["hechos"] if x["fecha"].startswith(hoy) and x.get("reel")) >= int(o["max_por_dia"]):
        return False
    previos = [x for x in reg["hechos"] if x["video"] == v["id"]]
    if not previos:
        return True
    if not v.get("vivo"):
        return False       # de un discurso ya terminado, un solo reel (el mejor momento)
    ult = max(desde_iso(x["fecha"]) for x in previos)
    return (ahora() - ult).total_seconds() >= MIN_ENTRE_CORTES * 60 and len(previos) < 3


def main(solo_detectar=False):
    c, est = cfg(), leer_estado()
    o = _conf(c)
    if c.get("pausado") or not o.get("activo", True):
        log("Líder en vivo: canal en pausa o desactivado."); return
    vs = detectar(c)
    if not vs:
        log("Líder en vivo: %s no está hablando ahora (ni en las últimas %d horas)." % (LIDER["nombre"], HORAS_ATRAS)); return
    log("Líder en vivo: %s" % " | ".join("%s %s (%s)" % ("🔴 AL AIRE" if v.get("vivo") else "terminó", v["titulo"][:60], v["canal"]) for v in vs[:4]))
    if solo_detectar:
        return
    reg = leer_json(ARCHIVO, {"hechos": []})
    vs = [v for v in vs if _puede(reg, v, o)]
    if not vs:
        log("Líder en vivo: ya salió lo que correspondía de esos videos (o se llegó al máximo del día)."); return
    v = vs[0]
    from . import ola, clips
    ola._instalar()
    origen = None
    try:
        origen = capturar_vivo(v) if v.get("vivo") else capturar_audio(v)
    except clips.Bloqueado:
        log("Líder en vivo: YouTube pide verificación 'no soy un robot' a este servidor; no se esquiva. Reintento en 10 minutos.")
        return
    except Exception as e:
        log("Líder en vivo: no pude capturar %s (%s)" % (v["id"], str(e)[-200:]))
    if not origen:
        reg["hechos"] = (reg["hechos"] + [{"fecha": iso(), "video": v["id"], "reel": None, "fallo": "sin captura"}])[-200:]
        guardar_json(ARCHIVO, reg); return
    try:
        from . import radio
        segs = radio._transcribir_largo(_audio_de(origen) if origen.endswith(".ts") else origen)
        momentos = elegir(c, v, segs) if len(segs) >= 8 else []
        cid = None
        for m in momentos:
            cid = cortar(v, origen, m, c)
            if cid:
                break
    finally:
        shutil.rmtree(_tmp(), ignore_errors=True)
    if not cid:
        reg["hechos"] = (reg["hechos"] + [{"fecha": iso(), "video": v["id"], "reel": None, "fallo": "sin momento de él"}])[-200:]
        guardar_json(ARCHIVO, reg)
        log("Líder en vivo: no hubo un momento de %s que llegue a 7 (o no se confirmó su voz)." % LIDER["nombre"]); return
    cl = clips.catalogo()[cid]
    n = {"id": "lider-" + v["id"], "titulo": "%s: %s" % (LIDER["nombre"], v.get("titulo", "")), "resumen": cl["texto"][:700],
         "fuente": v["canal"], "fuentes": [v["canal"]], "link": "https://www.youtube.com/watch?v=" + v["id"], "tema": "politica",
         "otros_titulos": [], "puntaje": 1.0, "clip_obligatorio": cid}
    from fx import producir as fxp
    from . import publicar
    info = {"lider": {"video": v["id"], "canal": v["canal"], "vivo": bool(v.get("vivo")), "titulo": v.get("titulo", ""), "clip": cid}}
    try:
        rid = fxp.producir_uno(c, est, ahora().strftime("%H:%M"), ahora(), prioridad=n, extra=info)
    except Exception as e:
        log("Líder en vivo: la sala de guionistas no logró un guion aprobado (%s)." % str(e)[:200])
        reg["hechos"] = (reg["hechos"] + [{"fecha": iso(), "video": v["id"], "reel": None, "clip": cid, "fallo": str(e)[:120]}])[-200:]
        guardar_json(ARCHIVO, reg); guardar_estado(est); return
    r = est["reels"][rid]
    if c["aprobacion"]["modo"] != "aprobar" and not publicar._es_plan_b(r) and not r.get("frenado_por_revisor"):
        r["estado"], r["programado"] = "aprobado", iso()     # el líder en vivo no espera turno: llegar primero es todo
    try:   # 13/12: el horario fijo que iba a salir enseguida le cede el lugar (no salen dos pegados)
        from . import agenda
        agenda.ceder(est)
    except Exception as e:
        log("Líder en vivo: no pude liberar el horario cercano (%s)" % str(e)[:100])
    guardar_estado(est)
    reg["hechos"] = (reg["hechos"] + [{"fecha": iso(), "video": v["id"], "reel": rid, "clip": cid}])[-200:]
    guardar_json(ARCHIVO, reg)
    publicar.subir_pendientes()
    publicar.publicar_listos()
    log("🎤 Reel del líder en vivo: %s (%s)" % (rid, r["estado"]))


if __name__ == "__main__":
    main(solo_detectar=len(sys.argv) > 1 and sys.argv[1] == "detectar")
