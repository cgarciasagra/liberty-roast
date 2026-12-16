"""
RADIO CON VIDEO · que se VEA al conductor cuando la cita sale de una radio
=========================================================================
GitHub graba las radios en vivo (vl/radio.py, fx/escucha.py): eso es SOLO AUDIO. Casi todas esas radios transmiten
el mismo programa con cámaras en su canal de YouTube. Este paso (lo corre el ayudante de la notebook, porque YouTube
no deja bajar desde GitHub) busca ESE momento en el video del MISMO programa y lo pega al clip:

  1. Para cada clip de radio sin video (y sin usar), busca en el canal de YouTube de esa radio (config.json →
     clips.fuentes, tipo "radio") el directo de ese día que cubre la hora en que salió al aire.
  2. Ubica el momento: primero por los subtítulos automáticos del video (aproximado), después comparando el AUDIO del
     clip con el del video (correlación de la envolvente de la voz, precisión de centésimas). Si el audio no coincide
     de verdad, NO se usa: nunca se pega video de otro momento ni de otro programa.
  3. Baja solo ese tramo (720p) y corta AUDIO Y VIDEO JUNTOS de YouTube (vienen sincronizados: la boca y la voz no
     se desfasan), en el mismo instante y con la misma duración que el clip de radio. El audio del clip pasa a ser el
     de YouTube; un control final comprueba que arranca igual que el de la radio, así los tramos y subtítulos ya
     calculados siguen valiendo. Se guarda como clips/_auto/<id>.mp4 (y <id>.mp3).

Si la radio no tiene video ese día o no aparece el momento, el clip queda de solo audio (video_estado = "sin_video")
y el guionista hace otro formato. No se esquiva ningún control de YouTube ni se usan cookies.

Uso (en la notebook):  python -m vl.radio_video
"""
import os, re, sys, json, glob, time, datetime, subprocess
from .comun import RAIZ, DATOS, cfg, log, norm, iso, ahora, desde_iso, duracion, leer_json
from . import clips

SR = 8000              # muestras por segundo para comparar audios (voz)
HOP = 0.01             # la envolvente va de a 10 ms
R_MIN = 0.55           # coincidencia mínima (correlación) para aceptar que es el mismo audio
VENTANA_S = 600        # ±10 minutos alrededor de la hora estimada cuando no hay subtítulos
INTENTOS_MAX = 4
HORAS_SIN_VOD = 20     # si pasadas estas horas sigue sin haber video del programa, se da por perdido
DVR_HORAS = 11         # 11/12 (dueño): en un directo que sigue al aire YouTube deja volver atrás hasta ~12 h: se corta
                       # de ahí, sin esperar a que la radio suba el programa (Rivadavia transmite 24 h y nunca lo sube)


# ---------------------------------------------------------------------------
# AUDIO: envolvente de la voz y búsqueda del desfase
# ---------------------------------------------------------------------------
def _pcm(ruta, a=None, d=None):
    import numpy as np
    cmd = ["ffmpeg", "-v", "error"]
    if a is not None:
        cmd += ["-ss", "%.3f" % max(0.0, a)]
    if d is not None:
        cmd += ["-t", "%.3f" % d]
    cmd += ["-i", ruta, "-vn", "-ac", "1", "-ar", str(SR), "-af", "highpass=f=200,lowpass=f=3400", "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True, stdin=subprocess.DEVNULL, timeout=900).stdout
    return np.frombuffer(raw, dtype=np.float32)


def envolvente(x):
    """Energía de la voz en escala logarítmica, de a 10 ms (ventana de 30 ms). Es robusta a ecualización, compresión
    y mezcla distinta: la radio y el YouTube del mismo programa salen de consolas distintas pero dicen lo mismo."""
    import numpy as np
    h = int(SR * HOP)
    n = len(x) // h
    if n < 10:
        return np.zeros(0, dtype=np.float32)
    e = (x[: n * h].astype(np.float64) ** 2).reshape(n, h).mean(axis=1)
    e = np.convolve(e, np.ones(3) / 3, mode="same")
    return np.log10(e + 1e-7).astype(np.float64)


def correlar(ref, sig):
    """Correlación normalizada (Pearson) de 'ref' contra cada posición de 'sig'. Devuelve (posición, r, segundo mejor r
    lejos del pico). posición en cuadros de 10 ms, con interpolación."""
    import numpy as np
    m, n = len(ref), len(sig)
    if m < 50 or n < m:
        return None, 0.0, 0.0
    r0 = ref - ref.mean()
    nr = np.sqrt((r0 ** 2).sum())
    if nr == 0:
        return None, 0.0, 0.0
    L = 1 << int(np.ceil(np.log2(n + m)))
    num = np.fft.irfft(np.fft.rfft(sig, L) * np.conj(np.fft.rfft(r0, L)), L)[: n - m + 1]
    c1 = np.concatenate([[0.0], np.cumsum(sig)])
    c2 = np.concatenate([[0.0], np.cumsum(sig * sig)])
    s1 = c1[m:] - c1[:-m]
    s2 = c2[m:] - c2[:-m]
    var = np.maximum(s2 - s1 * s1 / m, 1e-12)
    r = num / (nr * np.sqrt(var))
    k = int(np.argmax(r))
    best = float(r[k])
    lejos = np.concatenate([r[: max(0, k - 100)], r[k + 101:]])      # a más de 1 s del pico
    segundo = float(lejos.max()) if len(lejos) else 0.0
    pos = float(k)
    if 0 < k < len(r) - 1:                                           # interpolación parabólica: precisión < 10 ms
        y0, y1, y2 = r[k - 1], r[k], r[k + 1]
        den = y0 - 2 * y1 + y2
        if den < 0:
            pos = k + 0.5 * (y0 - y2) / den
    return pos, best, segundo


def ubicar(clip_mp3, archivo, t0_archivo=0.0):
    """¿En qué segundo de 'archivo' empieza el clip? → (segundo_en_el_video, r, ok). t0_archivo = a qué segundo del
    video corresponde el inicio de 'archivo' (cuando se bajó una ventana)."""
    ref = envolvente(_pcm(clip_mp3))
    sig = envolvente(_pcm(archivo))
    pos, r, seg = correlar(ref, sig)
    if pos is None:
        return None, 0.0, False
    ok = r >= R_MIN and (r - seg) >= 0.08
    return t0_archivo + pos * HOP, round(r, 3), ok


# ---------------------------------------------------------------------------
# YOUTUBE: canal de la radio, directos que cubren la hora y subtítulos
# ---------------------------------------------------------------------------
def canal_youtube(cl, c):
    """URL /streams de la radio de este clip (config.json → clips.fuentes, tipo radio). None si no tiene."""
    C = c.get("clips") or {}
    medio = ""
    rid = cl.get("radio_id") or _rid_de_id(cl.get("_id", ""))
    try:
        from . import radio
        r = next((x for x in radio.radios(c) if x.get("id") == rid), None)
        if r:
            if r.get("youtube"):
                return r["youtube"]
            medio = r.get("radio", "")
    except Exception:
        pass
    medio = medio or (cl.get("canal") or "").split(",")[-1].strip()
    for f in C.get("fuentes") or []:
        if f.get("tipo") == "radio" and norm(f.get("nombre", "")) == norm(medio):
            return f["url"] if clips.con_video(f, C) else None
    return None


def _rid_de_id(cid):
    m = re.match(r"clip-(.+?)-(\d{8})-(\d{4})(?:-\d+)?$", cid or "")
    return m.group(1) if m else ""


def hora_aire(cid, cl):
    """(desde, hasta) en epoch: cuándo pudo haber salido al aire. Exacta si el clip trae 'aire'; si es un clip viejo,
    se deduce del nombre (la hora del nombre es cuando se PROCESÓ: el tramo de 30 min terminó un poco antes)."""
    d = float(cl.get("dur") or 20)
    if cl.get("aire"):
        t = desde_iso(cl["aire"]).timestamp()
        return t, t + d, True
    m = re.match(r"clip-.+?-(\d{8})-(\d{4})(?:-\d+)?$", cid)
    if not m:
        return None, None, False
    t = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M").replace(tzinfo=ahora().tzinfo).timestamp()
    return t - 42 * 60, t + 2 * 60, False


def _subs_palabras(meta):
    """Subtítulos del video con el segundo de CADA palabra: [(segundo, palabra_normalizada)]."""
    import requests
    pistas = {}
    for k in ("subtitles", "automatic_captions"):
        for lang, lst in (meta.get(k) or {}).items():
            if lang.startswith("es"):
                pistas.setdefault(lang, lst)
    for lang in sorted(pistas, key=lambda x: (x != "es-orig", x != "es", len(x))):
        url = next((f["url"] for f in pistas[lang] if f.get("ext") == "json3"), None)
        if not url:
            continue
        try:
            j = requests.get(url, timeout=60).json()
        except Exception:
            continue
        out = []
        for ev in j.get("events", []):
            t = ev.get("tStartMs", 0) / 1000.0
            for s in ev.get("segs") or []:
                for w in (s.get("utf8") or "").split():
                    tok = re.sub(r"[^a-z0-9ñ]", "", norm(w))
                    if tok:
                        out.append((t + s.get("tOffsetMs", 0) / 1000.0, tok))
        if out:
            return out
    return []


def por_texto(texto, subs, desde=None, hasta=None):
    """Segundo aproximado del video donde se dice 'texto' (según los subtítulos automáticos). None si no aparece."""
    toks = [re.sub(r"[^a-z0-9ñ]", "", norm(w)) for w in (texto or "").split()]
    toks = [t for t in toks if len(t) >= 4][:40]                     # sin palabras cortas y comunes ("que", "los")
    claves = set(toks)
    if len(claves) < 5 or not subs:
        return None
    pos = {t: i for i, t in reversed(list(enumerate(toks)))}         # primera aparición de cada palabra en el clip
    rel = {}                                                         # segundo aproximado de cada palabra dentro del clip
    acum = 0.0
    for w in (texto or "").split():
        tk = re.sub(r"[^a-z0-9ñ]", "", norm(w))
        if len(tk) >= 4:
            rel.setdefault(tk, acum)
        acum += 0.33                                                 # ~3 palabras por segundo
    largo = int(len(toks) * 2) + 8
    mejor, en = 0, None
    for i, (t, w) in enumerate(subs):
        if w not in claves or (desde is not None and t < desde) or (hasta is not None and t > hasta):
            continue
        vistas = {}
        for tj, x in subs[i: i + largo]:
            if x in claves and x not in vistas:
                vistas[x] = tj - rel.get(x, pos[x] * 0.33)           # cada palabra "vota" dónde empieza el clip
        if len(vistas) > mejor:
            votos = sorted(vistas.values())
            mejor, en = len(vistas), votos[len(votos) // 2]
    if mejor >= max(5, 0.35 * len(claves)):
        return max(0.0, en)
    return None


_metas = {}


def _meta(vid):
    if vid not in _metas:
        _metas[vid] = json.loads(clips._ytdlp(["-J", "--skip-download", "https://www.youtube.com/watch?v=" + vid], 120))
    return _metas[vid]


_listas = {}


def directos(url_canal):
    """Los últimos directos del canal: [(id, inicio_epoch, fin_epoch o None si sigue al aire, meta)]."""
    if url_canal not in _listas:
        lista = json.loads(clips._ytdlp(["--flat-playlist", "--playlist-end", "12", "-J", url_canal], 120))
        out = []
        for e in (lista.get("entries") or [])[:12]:
            vid = e.get("id")
            if not vid:
                continue
            try:
                m = _meta(vid)
            except clips.Bloqueado:
                raise
            except Exception as ex:
                log("  no pude leer el video %s (%s)" % (vid, str(ex)[:80]))
                continue
            ini = m.get("release_timestamp") or m.get("timestamp")
            if not ini or m.get("live_status") == "is_upcoming":
                continue
            fin = None if m.get("live_status") == "is_live" else ini + float(m.get("duration") or 0)
            out.append((vid, float(ini), fin, m))
        _listas[url_canal] = out
    return _listas[url_canal]


# ---------------------------------------------------------------------------
# BAJAR Y ARMAR EL VIDEO
# ---------------------------------------------------------------------------
def _borrar(base):
    for x in glob.glob(base + ".*"):
        try:
            os.remove(x)
        except Exception:
            pass


def _bajar_vivo(url, a, b, base, solo_audio, ini, timeout):
    """Tramo a-b (segundos desde el inicio) de un directo que SIGUE al aire: se pide la lista de pedacitos (HLS) del
    directo, que cubre las últimas horas, y ffmpeg arranca en el pedacito de ese momento (lo mismo que hace el
    reproductor al retroceder la barra). 11/12: yt-dlp con --live-from-start rechaza bajar un tramo ("This format
    cannot be partially downloaded"). El arranque cae en el borde de un pedacito (2-5 s): ubicar() lo corrige midiendo
    la voz, nunca se adivina."""
    import math, requests
    fmt = "best[protocol*=m3u8][height<=360]/best[protocol*=m3u8]" if solo_audio else "best[protocol*=m3u8][height<=720]/best[protocol*=m3u8]"
    m3u8 = clips._ytdlp(["-g", "-f", fmt, url], 120).strip().splitlines()[0]
    lista = requests.get(m3u8, timeout=30).text
    durs = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", lista)]
    if not durs:
        raise RuntimeError("el directo no dio la lista de pedacitos")
    seg = sum(durs) / len(durs)
    atras = time.time() - (ini + a)                  # cuántos segundos antes del borde en vivo empieza el tramo
    k = int(math.ceil(atras / seg)) + 1
    if k > len(durs):
        raise RuntimeError("ese momento ya no está en lo que el directo deja volver atrás (%.1f h disponibles)" % (sum(durs) / 3600))
    salida = base + (".m4a" if solo_audio else ".mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-live_start_index", str(-k), "-i", m3u8, "-t", "%.1f" % (b - a + seg)]
    cmd += (["-vn", "-c:a", "copy"] if solo_audio else ["-c", "copy"]) + [salida]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, timeout=timeout, capture_output=True)
    return salida, a - (k * seg - atras)             # archivo y segundo real (aprox.) en que arranca


def _bajar(url, a, b, base, solo_audio=False, timeout=300, en_vivo=False):
    """Baja el tramo a-b (segundos desde el inicio de la transmisión)."""
    _borrar(base)
    fmt = "worstaudio[acodec!=none]/ba" if solo_audio else \
        "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b[height<=720]/b"
    args = ["-f", fmt, "--download-sections", "*%.1f-%.1f" % (max(0.0, a), b), "-o", base + ".%(ext)s", url]
    if not solo_audio:
        args[4:4] = ["--merge-output-format", "mp4"]
    try:
        clips._ytdlp(args, timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError("YouTube tardó más de %d s en dar ese tramo" % timeout)
    hecho = [x for x in glob.glob(base + ".*") if not x.endswith((".part", ".ytdl"))]
    if not hecho:
        raise RuntimeError("yt-dlp no dejó archivo")
    return hecho[0]


def armar(video_crudo, desde, mp3, destino, crf=28):
    """Corta del video de YouTube, desde el segundo 'desde', VIDEO Y AUDIO JUNTOS (vienen sincronizados de fábrica: la
    boca y la voz no se pueden desfasar), con la misma duración que el clip de radio. Después el audio del clip pasa a
    ser el de YouTube (mismo instante de arranque: los tramos y subtítulos ya calculados siguen valiendo).
    Control final: el audio nuevo tiene que empezar en el mismo instante que el de la radio (±40 ms); si no, se deshace."""
    d = duracion(mp3)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % max(0.0, desde), "-i", video_crudo, "-t", "%.3f" % d,
                    "-map", "0:v:0", "-map", "0:a:0",
                    "-vf", "scale=-2:'min(720,ih)',fps=30",
                    "-af", "aresample=async=1,loudnorm=I=-16:TP=-1.5",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-g", "15", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", destino],
                   check=True, stdin=subprocess.DEVNULL, timeout=600)
    if duracion(destino) < d - 0.3:
        raise RuntimeError("el video de YouTube termina antes que la cita")
    nuevo = mp3 + ".yt.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", destino, "-vn", "-ac", "1", "-b:a", "128k", nuevo],
                   check=True, stdin=subprocess.DEVNULL, timeout=120)
    t, r, ok = ubicar(mp3, nuevo, 0.0)
    if not ok or abs(t) > 0.04:
        os.remove(nuevo)
        raise RuntimeError("control de sincronía: el audio de YouTube arranca %.3f s corrido (r=%.2f)" % (t or 0, r))
    os.replace(nuevo, mp3)          # desde ahora el audio del clip es el de YouTube (mismo arranque que el video)
    return destino, round(t, 3), r


def por_grabacion(cid, cl, c, desde, hasta, dur, mp3):
    """12/12: la notebook graba el directo de cada radio mientras está al aire (vl/vivo.py). Se busca la voz del clip
    en TODO ese tramo de la grabación (±15 min, o el bloque entero si el clip es viejo) y se corta video y audio juntos.
    None si no hay grabación de ese momento o si la voz no coincide de verdad (nunca se pega otro momento)."""
    from . import vivo
    carpeta = vivo.carpeta_por_defecto()
    rid = cl.get("radio_id") or _rid_de_id(cid)
    if not carpeta or not rid:
        return None
    partes = vivo.tramos(carpeta, rid, desde - 900, hasta + 900)
    if not partes:
        return None
    C = c.get("clips") or {}
    tmp = os.path.join(clips.AUTO, "_vivo_%d_%s.ts" % (os.getpid(), cid))
    try:
        vivo.unir(partes, tmp)
        t, r, ok = ubicar(mp3, tmp, 0.0)
        if not ok:
            log("  %s: en la grabación de la PC (%d pedazos) la voz no coincide (%.2f)" % (cid, len(partes), r))
            return None
        log("  %s: encontrado en la grabación en vivo de la PC → segundo %.1f, coincidencia %.2f" % (cid, t, r))
        final = os.path.join(clips.AUTO, cid + ".mp4")
        if len(partes) > 2:
            # 15/12: saltar a un segundo dentro de muchos pedazos pegados falla en algunas grabaciones (los tiempos internos
            # de cada pedazo no siguen); se vuelve a pegar SOLO el pedazo donde está la voz y el siguiente, y se ubica ahí.
            acum, k = 0.0, 0
            for i, (pz, _) in enumerate(partes):
                dz = duracion(pz) or 600.0
                if acum + dz > t:
                    k = i
                    break
                acum += dz
            chico = partes[max(0, k - (1 if t - acum < 5 else 0)):k + 2]
            vivo.unir(chico, tmp)
            t, r, ok = ubicar(mp3, tmp, 0.0)
            if not ok:
                log("  %s: al recortar la grabación la voz dejó de coincidir (%.2f)" % (cid, r))
                return None
        _, corrido, rc = armar(tmp, t, mp3, final, C.get("video_crf", 28))
        log("  %s: audio y video cortados juntos de la grabación; control de sincronía %+.3f s (r=%.2f)" % (cid, corrido, rc))
        return "listo", "", {"video": os.path.relpath(final, RAIZ).replace("\\", "/"), "falta_video": False,
                             "audio_de": "grabacion_pc", "video_r": rc}
    except Exception as ex:
        log("  %s: no pude usar la grabación de la PC (%s)" % (cid, str(ex)[:150]))
        return None
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def buscar_video(cid, cl, c):
    """Intenta ponerle video a UN clip de radio. Devuelve (estado, motivo, campos_extra)."""
    C = c.get("clips") or {}
    mp3 = os.path.join(RAIZ, cl["archivo"])
    canal = canal_youtube(dict(cl, _id=cid), c)
    if not canal:
        return "sin_video", "la radio no tiene canal de YouTube habilitado en config.json", {}
    desde, hasta, exacta = hora_aire(cid, cl)
    if desde is None:
        return "sin_video", "no se sabe a qué hora salió al aire", {}
    dur = duracion(mp3)
    hecho = por_grabacion(cid, cl, c, desde, hasta, dur, mp3)     # 12/12: primero, lo que grabó la PC en vivo
    if hecho:
        return hecho
    if os.environ.get("VL_SOLO_GRABACION"):
        # 15/12: con YouTube en descanso igual se cruza con la grabación de la PC (no toca YouTube); el resto espera
        return "buscando", "no está en la grabación de la PC; YouTube en descanso, se busca después", {}
    cands, en_vivo = [], False
    for vid, ini, fin, m in directos(canal):
        if ini - 180 > hasta:
            continue
        if fin is None:
            if ini <= desde:
                en_vivo = True
                if time.time() - desde < DVR_HORAS * 3600:
                    cands.append((vid, ini, None, m))      # sigue al aire: se vuelve atrás en la misma transmisión
            continue
        if fin + 180 < desde:
            continue
        if (m.get("duration") or 0) > 12 * 3600:
            continue
        cands.append((vid, ini, fin, m))
    if not cands:
        horas = (time.time() - desde) / 3600
        if en_vivo:
            return "buscando", ("el directo sigue al aire pero ese momento ya salió de las %d h que YouTube deja volver "
                                "atrás; se espera el video grabado" % DVR_HORAS), {}
        if horas > HORAS_SIN_VOD:
            return "sin_video", "la radio no subió video de ese horario", {}
        return "buscando", "todavía no aparece el video de ese horario (%.0f h)" % horas, {}
    if cl.get("video_intentos", 0) >= INTENTOS_MAX:
        return "sin_video", "no encontré el momento en el video después de %d intentos" % INTENTOS_MAX, {}

    tmp = os.path.join(clips.AUTO, "_rv_%d_%s" % (os.getpid(), cid))
    t_inicio = time.time()
    for vid, ini, fin, m in cands:
        url = "https://www.youtube.com/watch?v=" + vid
        vivo = fin is None
        largo = (time.time() - ini - 30) if vivo else float(m.get("duration") or 0)
        # dónde debería estar, en segundos del video (la radio y YouTube tienen unos segundos de diferencia)
        e0, e1 = desde - ini, hasta - ini
        ventanas = []
        try:
            subs = _subs_palabras(m)
        except Exception:
            subs = []
        t_txt = por_texto(cl.get("texto", ""), subs, e0 - VENTANA_S - 600, e1 + VENTANA_S + 600) if subs else None
        if t_txt is None and subs and not exacta:
            t_txt = por_texto(cl.get("texto", ""), subs)      # clip viejo sin hora exacta: en todo el video
        if t_txt is not None:
            ventanas.append((t_txt - 45, t_txt + dur + 45, "subtítulos"))
        # por horario: de a 5 minutos, empezando por donde es más probable y alejándose (para apenas coincide)
        margen = VENTANA_S if exacta else 180
        lo, hi = e0 - margen, e1 + margen + dur
        centro = (e0 + e1) / 2 if exacta else e1 - 20 * 60          # clip viejo: suele estar en la 2ª mitad del tramo
        TROZO = 300
        trozos = []
        x = lo
        while x < hi:
            trozos.append((x, min(hi, x + TROZO + dur + 5)))
            x += TROZO
        trozos.sort(key=lambda w: abs((w[0] + w[1]) / 2 - centro))
        ventanas += [(a, b, "horario") for a, b in trozos[:14]]
        for a, b, como in ventanas:
            if time.time() - t_inicio > 600:
                return "buscando", "se acabó el tiempo para este clip; sigo en la próxima pasada", {"_intento": True}
            a = max(0.0, a)
            b = min(largo or b, b)
            if b - a < dur + 2:
                continue
            try:
                if vivo:
                    aud, a_real = _bajar_vivo(url, a, b, tmp + "_a", True, ini, 300)
                else:
                    aud, a_real = _bajar(url, a, b, tmp + "_a", solo_audio=True), a
                t, r, ok = ubicar(mp3, aud, a_real)
            except clips.Bloqueado:
                raise
            except Exception as ex:
                log("  %s: no pude bajar el audio de %s, minuto %d (%s)" % (cid, vid, a // 60, str(ex)[-160:]))
                if vivo:
                    break          # en un directo, si un tramo no baja, los demás tampoco: no se pierde la pasada
                continue
            finally:
                _borrar(tmp + "_a")
            if not ok:
                if como == "subtítulos":
                    log("  %s: los subtítulos marcaban el segundo %.0f de %s pero la voz no coincide (%.2f)" % (cid, t or 0, vid, r))
                continue
            log("  %s: encontrado por %s en %s%s → segundo %.1f, coincidencia %.2f" % (cid, como, vid, " (directo, volviendo atrás)" if vivo else "", t, r))
            # el video: un margen de 4 s y se vuelve a medir sobre su propio audio (el corte de YouTube no es exacto)
            try:
                margen_v = 15 if vivo else 4       # en vivo el arranque cae en el borde de un pedacito
                crudo = (_bajar_vivo(url, t - margen_v, t + dur + margen_v, tmp + "_v", False, ini, 600)[0] if vivo
                         else _bajar(url, t - 4, t + dur + 4, tmp + "_v"))
                t2, r2, ok2 = ubicar(mp3, crudo, 0.0)
                if not ok2:
                    log("  %s: el tramo de video bajado no coincide (%.2f): no se usa" % (cid, r2))
                    continue
                final = os.path.join(clips.AUTO, cid + ".mp4")
                _, corrido, rc = armar(crudo, t2, mp3, final, C.get("video_crf", 28))
                log("  %s: audio y video cortados juntos de YouTube; control de sincronía %+.3f s (r=%.2f)" % (cid, corrido, rc))
                return "listo", "", {"video": os.path.relpath(final, RAIZ).replace("\\", "/"), "falta_video": False,
                                     "audio_de": "youtube",
                                     "video_url": url + "&t=%d" % int(t), "video_seg": round(t - margen_v + t2, 2),
                                     "video_r": r2, "video_titulo": (m.get("title") or "")[:120]}
            except clips.Bloqueado:
                raise
            except Exception as ex:
                log("  %s: falló el video (%s)" % (cid, str(ex)[:150]))
            finally:
                _borrar(tmp + "_v")
    return "buscando", "el audio no coincidió en ningún video de ese horario", {"_intento": True}


# ---------------------------------------------------------------------------
# PASADA: todos los clips de radio que esperan video, del mejor al peor
# ---------------------------------------------------------------------------
def pendientes(c=None):
    c = c or cfg()
    from .criterio import vigencia_horas
    horas = vigencia_horas(c)
    out = []
    for k, v, p in clips.ranking(horas, reel=False):
        if v.get("video") or v.get("url") or v.get("video_estado") in ("listo", "sin_video"):
            continue
        if not (v.get("falta_video") or _rid_de_id(k)):
            continue
        out.append((k, v, p))

    def urgente(x):
        """Los que todavía están dentro de las horas que el directo deja volver atrás van primero: si esperan su turno,
        salen de la ventana y se pierden (11/12: 44 clips en cola y se miraban 2 o 3 por pasada)."""
        try:
            desde = hora_aire(x[0], x[1])[0]
        except Exception:
            desde = None
        return 0 if desde and time.time() - desde < DVR_HORAS * 3600 else 1
    # 13/12 (dueño): primero los que eligió la selección de la noche (vl/casting.py): no se gastan descargas en fragmentos
    # que no se van a usar. Después, los que están por salir de la ventana del directo.
    try:
        from .casting import para_el_episodio
        elegidos = {e.get("id") for e in para_el_episodio()}
    except Exception:
        elegidos = set()
    # 14/12 (dueño): pedidos a mano (datos/prioridad.json → {"clips": [ids]}): se buscan primero y sin el corte de 48 h
    try:
        elegidos |= set(leer_json(os.path.join(DATOS, "prioridad.json"), {}).get("clips") or [])
    except Exception:
        pass
    # 14/12 (dueño): los que llevan más de 'radio_video_horas' (48 h) desde que salieron al aire y siguen sin video no se
    # buscan más: cada búsqueda inútil suma consultas a YouTube y ayuda a que frene la notebook. No se borran: el audio
    # y lo que se dijo quedan para el archivo. Los elegidos por la selección de la noche se buscan igual.
    tope_h = float(((c.get("clips") or {}).get("radio_video_horas")) or 48)

    def vencido(x):
        try:
            desde = hora_aire(x[0], x[1])[0]
        except Exception:
            return False
        return bool(desde) and time.time() - desde > tope_h * 3600
    antes = len(out)
    out = [x for x in out if x[0] in elegidos or not vencido(x)]
    if antes > len(out):
        log("Radio con video: %d clip(s) con más de %d h sin video quedan para el archivo (no se buscan más)." % (antes - len(out), tope_h))
    out.sort(key=lambda x: (0 if x[0] in elegidos else 1, urgente(x)))   # sort estable: dentro de cada grupo, por calidad
    return out


def completar(c=None, presupuesto_seg=None, tope=None):
    c = c or cfg()
    presupuesto_seg = presupuesto_seg or int(os.environ.get("VL_RADIO_VIDEO_SEG") or 1200)
    tope = tope or int(os.environ.get("VL_RADIO_VIDEO_MAX") or 8)
    t0, hechos = time.time(), 0
    lista = pendientes(c)
    if not lista:
        log("Radio con video: no hay clips de radio esperando video.")
        return 0
    log("Radio con video: %d clip(s) de radio esperan video." % len(lista))
    for cid, cl, _ in lista[:tope]:
        if time.time() - t0 > presupuesto_seg:
            log("Radio con video: se acabó el tiempo de esta pasada; sigo en la próxima.")
            break
        try:
            estado, motivo, extra = buscar_video(cid, cl, c)
        except clips.Bloqueado:
            log("Radio con video: YouTube pide verificación 'no soy un robot'; no se esquiva. Bloqueado")
            raise
        except Exception as ex:
            estado, motivo, extra = "buscando", "error: %s" % str(ex)[:150], {"_intento": True}
        ind = clips.catalogo()
        if cid not in ind:
            continue
        v = ind[cid]
        if extra.pop("_intento", False):
            v["video_intentos"] = int(v.get("video_intentos") or 0) + 1
        v.update(extra)
        v["video_estado"] = estado
        v["video_motivo"] = motivo
        v["video_revisado"] = iso()
        if estado == "sin_video":
            v["falta_video"] = False
        clips._guardar(ind)
        if estado == "listo":
            hechos += 1
            log("🎬 Radio con video: %s → %s (coincidencia %.2f)" % (cid, v.get("video_titulo", ""), v.get("video_r", 0)))
        else:
            log("Radio con video: %s · %s · %s" % (cid, estado, motivo))
    return hechos


if __name__ == "__main__":
    print(completar())
