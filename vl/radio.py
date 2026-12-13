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
    {"id": "observador", "radio": "El Observador 107.9", "programa": "#Majul1079", "conductor": "Luis Majul",
     "bando": "afin", "dias": [0, 1, 2, 3, 4], "desde": "13:00", "hasta": "16:00", "buscar": "Observador",
     "urls": ["https://redirector.dps.live/observador/aac/icecast.audio"]},   # la del reproductor oficial (elobservador1079.com.ar/player)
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
    """Programas que le tocan a esta corrida. GitHub a veces arranca los horarios con más de una hora de atraso:
    si el programa ya empezó, igual se graba desde ahora hasta que termine (antes se perdía el día entero)."""
    t = hora_ar()
    hoy = [r for r in radios(c) if t.weekday() in r.get("dias", range(7))]
    cron = (os.environ.get("VL_CRON") or "").split()
    if len(cron) >= 2 and cron[0].isdigit() and cron[1].isdigit():
        # hora del horario programado (viene en UTC; Argentina es UTC-3): le tocan los programas que empiezan en la hora siguiente
        prog = t.replace(hour=(int(cron[1]) - 3) % 24, minute=int(cron[0]), second=0, microsecond=0)
        return [r for r in hoy if 0 <= (_hoy_a(r["desde"]) - prog).total_seconds() < 70 * 60
                and (_hoy_a(r["hasta"]) - t).total_seconds() > 10 * 60]
    return [r for r in hoy if -15 * 60 <= (t - _hoy_a(r["desde"])).total_seconds() <= 45 * 60]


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
        g = ia_aux.transcribir(ruta, "es")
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
        segs, _ = _modelo.transcribe(np.frombuffer(crudo, dtype=np.float32), language=_lengua(), vad_filter=True, beam_size=1)
        return [(s.start, s.end, s.text.strip()) for s in segs if s.text.strip()]


def _lengua():
    """Idioma en que se transcribe lo escuchado: el del canal (12/12: Roasted escucha podcasts en inglés)."""
    try:
        from fx import canal
        return canal.idioma(cfg())
    except Exception:
        return "es"


def datos_clip(mp3, texto, elec, r):
    """Tiempo real de cada palabra (subtítulo pegado a la voz) + quién pregunta, para la ficha del clip (vl/podcasts.py)."""
    from . import clips
    try:
        pal = clips.alinear(texto, _palabras_oidas(mp3))
    except Exception as e:
        log("Clip: sin tiempos por palabra (%s)" % str(e)[:120]); pal = []
    quien = (elec.get("quien") or "").strip()
    entrev = (elec.get("entrevistador") or "").strip() or (r.get("conductor", "") if quien else "")
    if quien and entrev.lower() == quien.lower():
        entrev = ""
    return {"palabras": [list(x) for x in pal], "entrevistador": entrev}


def _palabras_oidas(ruta):
    """[(palabra, inicio, fin)] del clip ya cortado, con el mismo modelo de Whisper (ya cargado)."""
    global _modelo
    with _lock_modelo:
        import numpy as np
        crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                               capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
        if _modelo is None:
            from faster_whisper import WhisperModel
            _modelo = WhisperModel(os.environ.get("VL_WHISPER", "small"), device="cpu", compute_type="int8")
        segs, _ = _modelo.transcribe(np.frombuffer(crudo, dtype=np.float32), language=_lengua(), word_timestamps=True, beam_size=1)
        return [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or []) if w.word.strip()]


def _elegir(r, segs, cuando, c):
    lineas = ["[%d] %s" % (int(a), t) for a, _, t in segs]
    texto = "\n".join(lineas)[:60000]
    prog = ("%s (%s)" % (r["programa"], r["conductor"])) if r.get("conductor") else r["programa"]
    prompt = """Sos editor de VARA LIBERTARIA (página argentina de humor político a favor de Milei).
Esto es media hora de %s, %s, al aire en vivo el %s. Línea editorial de la radio: %s.
Abajo, la transcripción automática con el segundo de inicio de cada línea (puede tener errores de reconocimiento).
Buscá EL mejor fragmento para un reel "¿Escuchaste lo que se dijo en…?": una frase política fuerte, polémica,
graciosa o reveladora (un dato, una contradicción, una chicana, un anuncio, una confesión) sobre Milei, el gobierno,
el kirchnerismo, la oposición, la economía o la CGT. Que se entienda sola, sin contexto previo. NO CORTES LO BUENO:
tomá la idea completa, de 7 a 60 segundos (lo que haga falta; si es largo, el reel lo intercala con nuestras respuestas),
que empiece y termine en frase completa, sin relleno antes ni después. Nada de tandas, publicidad, deportes, tránsito, clima ni música.
Si la radio es opositora, priorizá algo que se pueda rebatir con datos o ironía; si es afín, algo que pegue fuerte.
LO QUE MÁS RINDE (medido en los canales de referencia de los dos bandos, 09/12): un periodista o figura conocida que
"explota al aire" o suelta algo fuerte (3 veces más vistas), y los CRUCES entre dos personas (uno le responde o le
contesta al otro: casi 4 veces más). Si en el audio hay uno de esos momentos, ese va primero.
Poné una nota del 1 al 10 de qué tan bueno es para el reel (7 o más = vale la pena; sé exigente).
{{FIN_CANAL}}
Si no hay nada que llegue a 7, devolvé {"nada": true, "temas_del_tramo": [...]}.
SIEMPRE agregá "temas_del_tramo": de 2 a 6 temas políticos o económicos de los que se habló en esta media hora
(3 a 8 palabras cada uno, con nombres propios; ej: "veto de Milei al presupuesto universitario"). Sirve para saber de qué habla hoy la radio.
Y "humor_del_tramo": de 0 a 3 ironías, chicanas o chistes políticos que se dijeron al aire y causaron risa (máximo 20 palabras cada uno,
tal cual se dijeron). Sirve para aprender qué hace reír. Si no hubo, lista vacía.
Devolvé SOLO JSON: {"inicio": <segundo>, "fin": <segundo>, "nota": <1-10>, "texto": "<lo que se dice, textual>",
"quien": "<nombre de quien habla SOLO si en el propio audio queda clarísimo (se presenta, lo nombran justo antes); si no, vacío>",
"entrevistador": "<si es una entrevista: nombre de quien pregunta, SOLO si queda clarísimo en el audio; si no, vacío>",
"tema": "<de qué habla, 3 a 8 palabras>", "por_que": "<por qué sirve, 1 línea>", {{LINEA}}, "temas_del_tramo": ["...", "..."]}

TRANSCRIPCIÓN:
%s""" % (prog, r["radio"], cuando, r.get("bando", "afin"), texto)
    try:   # lo que el estudio de mercado detectó que indigna y genera comentarios
        from . import estudio
        e = estudio.leer()
        a = e.get("analisis") or {}
        temas = ["%s (%s)" % (x.get("tema", ""), x.get("que_los_enoja", "")) for x in
                 sorted(a.get("indignacion", []), key=lambda x: -float(x.get("nivel") or 0))[:6]]
        temas += [x.get("tema", "") for x in a.get("temas_que_funcionan", [])[:4]]
        temas = [t for t in temas if t.strip(" ()")]
        if temas and e.get("fecha") and (estudio.ahora() - estudio.desde_iso(e["fecha"])).total_seconds() < 4 * 86400:
            pista = ("\n\nPISTA (estudio diario de los comentarios en los canales de los referentes, a favor y en contra): estos temas son los que "
                     "MÁS indignan y más comentarios generan esta semana:\n- " + "\n- ".join(temas) +
                     "\nSi el fragmento toca de lleno uno de estos temas, podés subirle 1 punto a la nota; si no, evaluálo igual que siempre "
                     "(un fragmento flojo sigue siendo flojo aunque toque el tema).")
            k = prompt.rfind("\n\nTRANSCRIP")
            prompt = prompt[:k] + pista + prompt[k:] if k > 0 else prompt + pista
    except Exception:
        pass
    k = prompt.rfind("\n\nTRANSCRIP")
    multi = '\n\nIMPORTANTE: si en este tramo hay MÁS de un fragmento bueno (nota 7 o más), NO elijas uno solo: devolvé {"fragmentos": [{...}, {...}], "temas_del_tramo": [...]} con hasta 3, del mejor al peor, que no se superpongan, cada uno con todos los campos (inicio, fin, nota, texto, quien, entrevistador, tema, por_que, linea, cruce). Así no se pierde uno casi igual de bueno.'
    prompt = prompt[:k] + multi + prompt[k:] if k > 0 else prompt + multi
    from .criterio import en_pedido      # 12/12: el criterio del canal sale de vl/criterio.py
    return clips._gemini_json(en_pedido(prompt), c), prog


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


def inicio_grabacion(ruta):
    """Hora (epoch) en que arrancó la grabación del tramo: el archivo se termina de escribir al final, así que es la hora
    de modificación menos lo que dura. None si no se puede saber."""
    try:
        return round(os.path.getmtime(ruta) - duracion(ruta), 1)
    except Exception:
        return None


def procesar_tramo(r, ruta, n_tramo, c):
    t_grab = inicio_grabacion(ruta)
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
        try:     # de qué se habló en esta media hora, haya o no fragmento: alimenta el temario del día
            if isinstance(elec, dict) and (elec.get("temas_del_tramo") or elec.get("humor_del_tramo")):
                from . import temario
                with _lock:
                    temario.guardar_temas("%s, %s" % (prog, r["radio"]), elec.get("temas_del_tramo") or [], humor=elec.get("humor_del_tramo"))
                    _subir("Temas de radio: " + r["radio"])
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
            canal = "%s, %s" % (prog, r["radio"])
            try:   # tiempo real de cada palabra: el subtítulo del reel va pegado a la voz (y las fotos de los nombrados, también)
                pal = clips.alinear(texto, _palabras_oidas(mp3))
            except Exception as e:
                log("Radio %s: sin tiempos por palabra (%s)" % (r["radio"], str(e)[:120])); pal = []
            quien = (elec.get("quien") or "").strip()
            # el conductor solo "pregunta" si habla otro (si no se sabe quién habla, puede ser el propio conductor)
            entrev = (elec.get("entrevistador") or "").strip() or (r.get("conductor", "") if quien else "")
            if entrev and quien and entrev.lower() == quien.lower():
                entrev = r.get("conductor", "") if r.get("conductor", "").lower() != quien.lower() else ""
            with _lock:
                ind = clips.catalogo()
                ind[cid] = {"archivo": os.path.relpath(mp3, RAIZ), "quien": quien, "entrevistador": entrev, "palabras": [list(x) for x in pal],
                            "canal": canal, "bando": r.get("bando", "afin"), "titulo": "%s, en vivo %s" % (canal, cuando),
                            "url": "", "texto": texto, "tema": elec.get("tema", ""), "nota": elec.get("nota"), "linea": elec.get("linea"), "cruce": elec.get("cruce"),
                            "dur": round(duracion(mp3), 1), "fecha": iso(), "licencia": "radio en vivo · fragmento con comentario",
                            # la charla alrededor del fragmento: el guion entiende la discusión y sale más rico
                            "contexto_antes": " ".join(t for s, f, t in segs if s >= a - 480 and f <= a + 0.5)[-4500:],
                            "contexto_despues": " ".join(t for s, f, t in segs if b - 0.5 <= s <= b + 300)[:3000]}
                ind[cid].update(clips.datos_aire(r["id"], t_grab, max(0, a - 0.25)))   # para buscar el video en YouTube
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
