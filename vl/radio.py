"""
RADIO EN VIVO → CLIPS REALES, 100 % AUTOMÁTICO · PROGRAMA COMPLETO
==================================================================
Es "grabar la pantalla", pero con la radio. Cuando empieza cada programa, el sistema lo escucha ENTERO,
de punta a punta, en tramos de 30 minutos:
  1. graba el tramo de la transmisión pública en vivo (la misma que escucha cualquiera en la web),
  2. mientras graba el siguiente, pasa el anterior a texto con marcas de tiempo (en el servidor, sin gastar IA),
  3. la IA lee el tramo y, si hay algo bueno de verdad (nota 7 o más sobre 10), elige el fragmento entero (de 7 a 60 segundos, sin cortar la idea),
  4. lo recorta, lo transcribe bien para los subtítulos y lo deja en el catálogo al instante,
     así el reel siguiente ya lo puede usar ("¿Escuchaste lo que se dijo en…?" + respuesta irónica).
Si un tramo es tanda, música o charla sin interés, se descarta y no se publica nada flojo.

No se esquiva ningún control: si una radio corta la transmisión o pide algo, se saltea.

A quién se le atribuye: al PROGRAMA y la radio, porque hablan conductores, columnistas e invitados.
Solo se nombra a la persona si en el propio audio queda clarísimo que es ella.

⚠️ Riesgo de derechos: las radios pueden reclamar. Por eso fragmentos cortos, comentario propio, crédito en pantalla.

Uso:  python -m vl.radio grabar      (graba completos los programas que empiezan ahora)
      python -m vl.radio prueba      (15 s de cada radio, para ver cuáles se pueden grabar desde el servidor)
      VL_RADIO=mitre VL_MINUTOS=30 python -m vl.radio grabar   (una radio a mano, N minutos)
"""
import os, re, sys, json, time, threading, subprocess, datetime
import requests
from .comun import RAIZ, DATOS, cfg, log, iso, duracion
from . import clips

# Horarios en hora argentina, lunes (0) a viernes (4). Se puede pisar todo desde config.json → "radios".
RADIOS = [
    {"id": "mitre", "radio": "Radio Mitre", "programa": "Alguien tiene que decirlo", "conductor": "Eduardo Feinmann",
     "bando": "afin", "dias": [0, 1, 2, 3, 4], "desde": "06:00", "hasta": "10:00", "buscar": "Mitre",
     "urls": ["https://playerservices.streamtheworld.com/api/livestream-redirect/AM790_56AAC.aac",
              "https://buecrplb01.cienradios.com.ar/Mitre790.aac"]},
    {"id": "radio10", "radio": "Radio 10", "programa": "la mañana de Radio 10", "conductor": "",
     "bando": "opositor", "dias": [0, 1, 2, 3, 4], "desde": "06:00", "hasta": "11:30", "buscar": "Radio 10",
     "urls": ["https://radio10.stweb.tv/radio10/live/playlist.m3u8"]},
    {"id": "observador", "radio": "El Observador 107.9", "programa": "Majul 1079", "conductor": "Luis Majul",
     "bando": "afin", "dias": [0, 1, 2, 3, 4], "desde": "10:00", "hasta": "13:00", "buscar": "Observador",
     "urls": []},
    {"id": "rivadavia-mediodia", "radio": "Radio Rivadavia", "programa": "el mediodía de Rivadavia", "conductor": "",
     "bando": "afin", "dias": [0, 1, 2, 3, 4], "desde": "12:00", "hasta": "15:00", "buscar": "Rivadavia",
     "urls": ["https://playerservices.streamtheworld.com/api/livestream-redirect/RIVADAVIAAAC.aac"]},
    {"id": "rivadavia", "radio": "Radio Rivadavia", "programa": "Pan y circo", "conductor": "Jonatan Viale",
     "bando": "afin", "dias": [0, 1, 2, 3, 4], "desde": "15:00", "hasta": "17:00", "buscar": "Rivadavia",
     "urls": ["https://playerservices.streamtheworld.com/api/livestream-redirect/RIVADAVIAAAC.aac"]},
    {"id": "am750", "radio": "AM 750", "programa": "la tarde de la AM 750", "conductor": "",
     "bando": "opositor", "dias": [0, 1, 2, 3, 4], "desde": "15:00", "hasta": "19:00", "buscar": "AM 750",
     "urls": ["https://playerservices.streamtheworld.com/api/livestream-redirect/AM750AAC.aac"]},
]
ESPEJOS = ["https://de1.api.radio-browser.info", "https://de2.api.radio-browser.info",
           "https://fi1.api.radio-browser.info", "https://all.api.radio-browser.info"]
TMP = os.path.join(RAIZ, "clips", "_radio_tmp")
TRAMO = 30 * 60                 # segundos por tramo
TOPE = 5 * 3600 + 40 * 60       # GitHub corta los trabajos a las 6 h
_lock = threading.Lock()
_lock_modelo = threading.Lock()
_modelo = None


def radios(c=None):
    c = c or cfg()
    return c.get("radios") or RADIOS


def hora_ar():
    return datetime.datetime.utcnow() - datetime.timedelta(hours=3)


def _hoy_a(hm):
    h, m = map(int, hm.split(":"))
    return hora_ar().replace(hour=h, minute=m, second=0, microsecond=0)


def empiezan_ahora(c):
    """Programas que arrancan entre 15 min antes y 45 min después de este momento (GitHub a veces se atrasa)."""
    t = hora_ar()
    return [r for r in radios(c) if t.weekday() in r.get("dias", range(7))
            and -15 * 60 <= (t - _hoy_a(r["desde"])).total_seconds() <= 45 * 60]


def _directorio(nombre):
    """Busca la URL actual de la transmisión en radio-browser.info (directorio público y gratuito)."""
    for base in ESPEJOS:
        try:
            r = requests.get(base + "/json/stations/search", timeout=20,
                             params={"name": nombre, "countrycode": "AR", "hidebroken": "true",
                                     "order": "clickcount", "reverse": "true", "limit": 6},
                             headers={"User-Agent": "VaraLibertaria/1.0"})
            if r.status_code == 200:
                return [s.get("url_resolved") or s.get("url") for s in r.json() if (s.get("url_resolved") or s.get("url"))]
        except Exception:
            continue
    return []


def _grabar_url(url, seg, destino):
    """Graba 'seg' segundos de una transmisión. Devuelve True si quedó audio real."""
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-user_agent", "Mozilla/5.0", "-rw_timeout", "20000000",
                        "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "10",
                        "-i", url, "-t", str(seg), "-vn", "-ac", "1", "-ar", "44100", "-b:a", "96k", destino],
                       timeout=seg + 120, capture_output=True)
    except Exception:
        pass
    return os.path.exists(destino) and duracion(destino) >= min(seg * 0.5, max(seg - 60, 10))


def _candidatas(r):
    out = []
    for u in list(r.get("urls") or []) + _directorio(r.get("buscar") or r["radio"]):
        if u not in out:
            out.append(u)
    return out


def grabar_tramo(r, seg, destino, urls):
    """Graba un tramo probando las URLs; la que anda pasa adelante para el próximo tramo."""
    for i, u in enumerate(list(urls)):
        if _grabar_url(u, seg, destino):
            if i:
                urls.insert(0, urls.pop(i))
            return True
    return False


def _transcribir_largo(ruta):
    """Texto con marcas de tiempo: [(inicio, fin, texto)]. Primero Whisper GRANDE gratis (Groq, mucho más exacto en las citas);
    si no hay clave o se acabó el cupo, el Whisper del servidor (sin gastar cuota de IA)."""
    try:
        from . import ia_aux
        g = ia_aux.transcribir(ruta, "en")
        if g:
            return g
    except Exception as e:
        log("Whisper grande no disponible:", str(e)[:100])
    global _modelo
    with _lock_modelo:
        if _modelo is None:
            from faster_whisper import WhisperModel
            _modelo = WhisperModel(os.environ.get("VL_WHISPER", "small"), device="cpu", compute_type="int8")
        # el audio se decodifica con ffmpeg (la lectura interna de faster-whisper choca con versiones nuevas de PyAV)
        import numpy as np
        crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                               capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
        segs, _ = _modelo.transcribe(np.frombuffer(crudo, dtype=np.float32), language="en", vad_filter=True, beam_size=1)
        return [(s.start, s.end, s.text.strip()) for s in segs if s.text.strip()]


def _palabras_oidas(ruta):
    """[(word, start, end)] of the already-cut clip, with the same (already loaded) Whisper model."""
    global _modelo
    with _lock_modelo:
        import numpy as np
        crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                               capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
        if _modelo is None:
            from faster_whisper import WhisperModel
            _modelo = WhisperModel(os.environ.get("VL_WHISPER", "small"), device="cpu", compute_type="int8")
        segs, _ = _modelo.transcribe(np.frombuffer(crudo, dtype=np.float32), language="en", word_timestamps=True, beam_size=1)
        return [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or []) if w.word.strip()]


def datos_clip(mp3, texto, elec, r):
    """Word timings (subtitles glued to the voice) + who asks the questions, for the clip index."""
    from . import clips
    try:
        pal = clips.alinear(texto, _palabras_oidas(mp3))
    except Exception as e:
        log("Clip: no word timings (%s)" % str(e)[:120]); pal = []
    quien = (elec.get("quien") or "").strip()
    # the host only counts as "who asks" when someone else is the one speaking (if the speaker is unknown, it may be the host)
    entrev = (elec.get("entrevistador") or "").strip() or (r.get("conductor", "") if quien else "")
    if quien and entrev.lower() == quien.lower():
        entrev = ""
    return {"palabras": [list(x) for x in pal], "entrevistador": entrev}


def _elegir(r, segs, cuando, c):
    lineas = ["[%d] %s" % (int(a), t) for a, _, t in segs]
    texto = "\n".join(lineas)[:60000]
    prog = ("%s (%s)" % (r["programa"], r["conductor"])) if r.get("conductor") else r["programa"]
    prompt = """You are the editor of ROASTED BY LIBERTY (pro-Trump political humor page for American audiences).
This is about %s minutes of %s (%s), published/aired on %s. Editorial line of the show: %s.
Below is the automatic transcript with the start second of each line (it may contain recognition errors).
Find THE best clip for a "Did you hear what they said on...?" reel: a strong, controversial, funny or revealing political line
(a fact, a contradiction, a jab, an announcement, a confession) about Trump, the White House, the Democrats, the left, the media,
the economy, immigration or a culture-war fight. It must make sense on its own, with no prior context. DON'T CUT THE GOOD PART:
take the full idea, 7 to 60 seconds (whatever it takes; if it's long, the reel intercuts it with our answers),
starting and ending on a full sentence, with no filler before or after. No ads, sponsor reads, sports, weather or music.
If the show is on the other side (opositor), prefer something that can be rebutted with facts or irony; if it's friendly (afin), something that hits hard.
WHAT PERFORMS BEST (measured on reference channels from both sides): a well-known host or public figure "losing it on air"
or saying something explosive (3x the views), and CLASHES between two people (one firing back at the other: almost 4x).
If the audio has one of those moments, it goes first.
Give a score from 1 to 10 for how good it is for the reel (7 or more = worth it; be demanding).
If nothing reaches 7, return {"nada": true, "temas_del_tramo": [...]}.
ALWAYS add "temas_del_tramo": 2 to 6 political or economic topics discussed in this segment
(3 to 8 words each, IN ENGLISH, with proper names; e.g. "Trump tariffs on Canadian lumber"). It tells us what the shows talk about today.
And "humor_del_tramo": 0 to 3 political jokes, jabs or ironic lines said on air that got laughs (max 20 words each, as said, IN ENGLISH).
It teaches us what makes people laugh. If none, an empty list.
Return ONLY JSON: {"inicio": <second>, "fin": <second>, "nota": <1-10>, "texto": "<what is said, verbatim>",
"quien": "<name of the speaker ONLY if the audio itself makes it crystal clear (they introduce themselves or are named right before); else empty>",
"entrevistador": "<if it's an interview: name of the person asking the questions, ONLY if crystal clear from the audio; else empty>",
"tema": "<what it's about, IN ENGLISH, 3 to 8 words>", "por_que": "<why it works, 1 line>", "temas_del_tramo": ["...", "..."]}

TRANSCRIPT:
%s""" % (int((segs[-1][1] if segs else 0) / 60) or 1, prog, r["radio"], cuando, r.get("bando", "afin"), texto)
    try:   # lo que el estudio de mercado detectó que indigna y genera comentarios
        from . import estudio
        e = estudio.leer()
        a = e.get("analisis") or {}
        temas = ["%s (%s)" % (x.get("tema", ""), x.get("que_los_enoja", "")) for x in
                 sorted(a.get("indignacion", []), key=lambda x: -float(x.get("nivel") or 0))[:6]]
        temas += [x.get("tema", "") for x in a.get("temas_que_funcionan", [])[:4]]
        temas = [t for t in temas if t.strip(" ()")]
        if temas and e.get("fecha") and (estudio.ahora() - estudio.desde_iso(e["fecha"])).total_seconds() < 4 * 86400:
            pista = ("\n\nHINT (daily study of the comments on the big commentators' channels, both sides): these are the topics that "
                     "anger people the most and drive the most comments this week:\n- " + "\n- ".join(temas) +
                     "\nIf the fragment squarely hits one of these topics, you may add 1 point to the score; otherwise judge it as usual "
                     "(a weak fragment is still weak even if it touches the topic).")
            k = prompt.rfind("\n\nTRANSCRIP")
            prompt = prompt[:k] + pista + prompt[k:] if k > 0 else prompt + pista
    except Exception:
        pass
    k = prompt.rfind("\n\nTRANSCRIP")
    multi = '\n\nIMPORTANT: if this segment has MORE than one good clip (rating 7 or more), do NOT pick only one: return {"fragmentos": [{...}, {...}], "temas_del_tramo": [...]} with up to 3, best first, not overlapping, each with all the fields (inicio, fin, nota, texto, quien, entrevistador, tema, por_que). That way an almost-as-good clip is not lost.'
    prompt = prompt[:k] + multi + prompt[k:] if k > 0 else prompt + multi
    return clips._gemini_json(prompt, c), prog


MAX_POR_TRAMO = 3


def _fragmentos(elec, minima):
    """Todos los fragmentos buenos de un tramo, del mejor al peor, sin superponerse. Antes se guardaba solo EL mejor:
    si había otro casi igual de bueno en el mismo tramo, se perdía para siempre (el audio del tramo se borra)."""
    if not isinstance(elec, dict) or elec.get("nada"):
        return []
    lista = elec.get("fragmentos") if isinstance(elec.get("fragmentos"), list) else [elec]
    ok = []
    for f in sorted([f for f in lista if isinstance(f, dict)], key=lambda f: -float(f.get("nota") or 0)):
        try:
            a, b, n = float(f["inicio"]), float(f["fin"]), float(f.get("nota") or 0)
        except Exception:
            continue
        if n < minima or any(a < y and b > x for x, y, _ in ok):
            continue
        ok.append((a, b, f))
    return [f for _, _, f in ok][:MAX_POR_TRAMO]


def procesar_tramo(r, ruta, n_tramo, c):
    try:
        segs = _transcribir_largo(ruta)
        if len(segs) < 15:
            log("Radio %s tramo %d: casi no hay palabras (música o tanda)" % (r["radio"], n_tramo)); return None
        cuando = hora_ar().strftime("%d/%m a las %H:%M")
        try:     # la media hora entera queda guardada 3 días: sirve para saber qué dijo el otro lado sobre cada tema
            from . import temario
            prog0 = ("%s (%s)" % (r["programa"], r["conductor"])) if r.get("conductor") else r["programa"]
            with _lock:
                temario.guardar_transcripcion("%s, %s" % (prog0, r["radio"]), r.get("bando", "afin"), r["id"], segs)
        except Exception as e:
            log("Radio %s: transcripción no guardada (%s)" % (r["radio"], str(e)[:100]))
        elec, prog = _elegir(r, segs, cuando, c)
        try:     # what was discussed in this segment, clip or not: feeds today's topic list
            if isinstance(elec, dict) and (elec.get("temas_del_tramo") or elec.get("humor_del_tramo")):
                from . import temario
                with _lock:
                    temario.guardar_temas("%s, %s" % (prog, r["radio"]), elec.get("temas_del_tramo") or [], humor=elec.get("humor_del_tramo"))
                    _subir("Show topics: " + r["radio"])
        except Exception as e:
            log("Radio %s: temas del tramo no guardados (%s)" % (r["radio"], str(e)[:100]))
        frags = _fragmentos(elec, float(c.get("clips", {}).get("nota_minima_radio", 7)))
        if not frags:
            log("Radio %s tramo %d: nada que valga la pena (nota %s)" % (r["radio"], n_tramo, elec.get("nota", "—") if isinstance(elec, dict) else "—")); return None
        if len(frags) > 1:
            log("Radio %s tramo %d: %d fragmentos buenos (notas %s): se guardan todos" % (r["radio"], n_tramo, len(frags), ", ".join(str(f.get("nota")) for f in frags)))
        hechos = []
        for j, elec in enumerate(frags):
            a, b = float(elec["inicio"]), float(elec["fin"])
            # el fin se ajusta al final real de la frase según la transcripción
            fin_frase = [f for s, f, _ in segs if s <= b <= f + 0.5]
            if fin_frase:
                b = max(b, fin_frase[0])
            if not (5 <= b - a <= 65):
                log("Radio %s tramo %d: fragmento de largo raro (%.0f s), descartado" % (r["radio"], n_tramo, b - a)); continue
            cid = "clip-%s-%s%s" % (r["id"], hora_ar().strftime("%Y%m%d-%H%M"), "-%d" % (j + 1) if j else "")
            mp3 = os.path.join(clips.AUTO, cid + ".mp3")
            os.makedirs(clips.AUTO, exist_ok=True)
            largo_clip = (b + 0.5) - max(0, a - 0.25)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % max(0, a - 0.25), "-t", "%.2f" % largo_clip,
                            "-i", ruta, "-ac", "1", "-b:a", "96k",
                            # fundidos cortos: sin ellos el corte en medio de la transmisión suena como un golpe
                            "-af", "afade=t=in:d=0.08,afade=t=out:st=%.2f:d=0.25" % max(0, largo_clip - 0.25), mp3], check=True)
            texto = " ".join(t for s, f, t in segs if f > a and s < b) or elec.get("texto", "")
            try:
                texto = clips.transcribir(mp3, c) or texto      # versión prolija para los subtítulos
            except Exception:
                pass
            canal = prog if r["radio"] in prog else "%s, %s" % (prog, r["radio"])
            extra = datos_clip(mp3, texto, elec, r)
            with _lock:
                ind = clips.catalogo()
                ind[cid] = dict(extra, **{"archivo": os.path.relpath(mp3, RAIZ), "quien": (elec.get("quien") or "").strip(),
                            "canal": canal, "bando": r.get("bando", "afin"), "titulo": "%s, en vivo %s" % (canal, cuando),
                            "url": "", "texto": texto, "tema": elec.get("tema", ""), "nota": elec.get("nota"),
                            "dur": round(duracion(mp3), 1), "fecha": iso(), "licencia": "radio en vivo · fragmento con comentario",
                            # la charla alrededor del fragmento: el guion entiende la discusión y sale más rico
                            "contexto_antes": " ".join(t for s, f, t in segs if s >= a - 480 and f <= a + 0.5)[-4500:],
                            "contexto_despues": " ".join(t for s, f, t in segs if b - 0.5 <= s <= b + 300)[:3000]})
                clips._guardar(ind)
                _subir("Clip de radio: " + canal)
            log("Clip de radio listo (nota %s): %s → \"%s\"" % (elec.get("nota"), canal, texto[:100]))
            hechos.append(cid)
        return hechos[0] if hechos else None
    except Exception as e:
        log("Radio %s tramo %d: falló el procesado (%s)" % (r["radio"], n_tramo, str(e)[:200]))
    finally:
        try:
            os.remove(ruta)
        except Exception:
            pass


def _subir(msg):
    """Guarda el clip en el repositorio en el momento, para que el próximo reel ya lo tenga."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    try:
        from . import fusionar
        for _ in range(4):
            # antes de guardar se junta con lo que guardaron las otras radios (si no, la última pisaba a las demás)
            fusionar.fusionar()
            subprocess.run(["git", "add", "clips/_auto/"], cwd=RAIZ, check=True, capture_output=True)
            if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=RAIZ).returncode != 0:
                subprocess.run(["git", "commit", "-m", msg], cwd=RAIZ, check=True, capture_output=True)
            subprocess.run(["git", "pull", "--rebase", "-X", "theirs"], cwd=RAIZ, capture_output=True)
            if subprocess.run(["git", "push"], cwd=RAIZ, capture_output=True).returncode == 0:
                return
            subprocess.run(["git", "rebase", "--abort"], cwd=RAIZ, capture_output=True)
            time.sleep(8)
        log("No pude subir el clip al repositorio (se reintenta con el próximo)")
    except Exception as e:
        log("Error subiendo el clip: %s" % str(e)[:150])


def escuchar_programa(r, c, fin, t_limite):
    """Graba el programa completo en tramos; cada tramo se analiza mientras se graba el siguiente."""
    urls = _candidatas(r)
    if not urls:
        log("Radio %s: no encontré la transmisión" % r["radio"]); return 0
    os.makedirs(TMP, exist_ok=True)
    hilos, n, fallos = [], 0, 0
    while True:
        quedan = min((fin - hora_ar()).total_seconds(), t_limite - time.time())
        if quedan < 120:
            break
        seg = int(min(TRAMO, quedan))
        n += 1
        ruta = os.path.join(TMP, "%s-%02d.mp3" % (r["id"], n))
        if not grabar_tramo(r, seg, ruta, urls):
            fallos += 1
            log("Radio %s tramo %d: no se pudo grabar" % (r["radio"], n))
            if fallos >= 3:
                break
            time.sleep(30); continue
        h = threading.Thread(target=procesar_tramo, args=(r, ruta, n, c))
        h.start()
        hilos.append(h)
    for h in hilos:
        h.join()
    log("Radio %s: programa terminado (%d tramos)" % (r["radio"], n))
    return n


def grabar_ahora(c=None):
    c = c or cfg()
    t0 = time.time()
    a_mano = os.environ.get("VL_RADIO")
    if a_mano:
        lista = [r for r in radios(c) if r["id"] == a_mano]
        mins = int(os.environ.get("VL_MINUTOS") or 30)
        fines = {r["id"]: hora_ar() + datetime.timedelta(minutes=mins) for r in lista}
    else:
        lista = empiezan_ahora(c)
        fines = {r["id"]: _hoy_a(r["hasta"]) for r in lista}
    if not lista:
        log("Radio: ningún programa configurado empieza ahora (%s)" % hora_ar().strftime("%a %H:%M")); return 0
    espera = (min(_hoy_a(r["desde"]) for r in lista) - hora_ar()).total_seconds()
    if espera > 0 and not a_mano:
        log("Espero %d s a que empiece el programa" % espera); time.sleep(espera)
    log("Radio: escucho completo → " + ", ".join("%s (%s)" % (r["radio"], r["programa"]) for r in lista))
    hilos = [threading.Thread(target=escuchar_programa, args=(r, c, fines[r["id"]], t0 + TOPE)) for r in lista]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return len(lista)


def prueba(c=None):
    c = c or cfg()
    os.makedirs(TMP, exist_ok=True)
    salida = {}
    for r in radios(c):
        urls = _candidatas(r)
        ruta = os.path.join(TMP, r["id"] + "-prueba.mp3")
        ok = grabar_tramo(r, 15, ruta, urls)
        salida[r["id"]] = {"radio": r["radio"], "programa": r["programa"], "ok": ok, "url": urls[0] if ok else "",
                           "fecha": iso(), "candidatas": len(urls)}
        if ok:
            os.remove(ruta)
        log("Radio %s: %s" % (r["radio"], "OK" if ok else "NO se pudo grabar"))
    os.makedirs(DATOS, exist_ok=True)
    json.dump(salida, open(os.path.join(DATOS, "radios_prueba.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return salida


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "grabar"
    if a == "prueba":
        prueba()
    else:
        print(grabar_ahora())
