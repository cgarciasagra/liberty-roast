# -*- coding: utf-8 -*-
"""
VOZ EN OFF GRATIS · voces neuronales argentinas de Microsoft (edge-tts, sin clave y sin costo)
==============================================================================================
- es-AR-TomasNeural (hombre) y es-AR-ElenaNeural (mujer): el sistema aprende cuál rinde más.
- Genera cada frase por separado y saca el momento exacto de cada palabra: con eso se hacen
  los subtítulos "karaoke" (la palabra que se dice se ilumina), que es lo que más retiene.
"""
import asyncio, os, re, base64, subprocess, json, time, shutil
from .comun import duracion, log, norm

# Cómo se dicen los nombres (se escribe con tilde donde va el acento: "Miléi", no "Mílei")
PRONUNCIA = {r"\bGOP\b": "G O P", r"\bAOC\b": "A O C", r"\bDOGE\b": "Doge", r"\bDNC\b": "D N C"}
# Cómo "actúa" cada tipo de frase con la voz de Microsoft (velocidad, tono, volumen)
ACTUACION = {
    "gancho": ("+18%", "+6Hz", "+15%"), "titular": ("+10%", "+0Hz", "+0%"), "dato": ("+4%", "-2Hz", "+10%"),
    "comparacion": ("+8%", "+0Hz", "+0%"), "lista": ("+12%", "+2Hz", "+0%"), "ironia": ("-4%", "-6Hz", "+0%"),
    "pregunta": ("+6%", "+8Hz", "+10%"),
}


def _para_decir(texto):
    for k, v in PRONUNCIA.items():
        texto = re.sub(k, v, texto)
    return texto


async def _sintetizar(texto, voz, velocidad, tono, destino, volumen="+0%"):
    import edge_tts
    try:
        com = edge_tts.Communicate(texto, voz, rate=velocidad, pitch=tono, volume=volumen, boundary="WordBoundary")
    except TypeError:          # versiones viejas de edge-tts no tienen 'boundary' (ya mandan palabras)
        com = edge_tts.Communicate(texto, voz, rate=velocidad, pitch=tono, volume=volumen)
    palabras = []
    with open(destino, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                palabras.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
    return palabras


def tiempos_palabras(texto, frontera, dur):
    """Tiempo (inicio, fin) de cada palabra del texto ORIGINAL (para mostrarla tal cual se escribió)."""
    palabras = texto.split()
    if frontera and len(frontera) == len(palabras):
        return [(w, round(a, 3), round(b, 3)) for w, (a, b, _) in zip(palabras, frontera)]
    # si no coinciden, se reparte por largo de cada palabra dentro de la parte hablada
    t0 = frontera[0][0] if frontera else 0.05
    t1 = frontera[-1][1] if frontera else max(0.3, dur - 0.1)
    pesos = [len(re.sub(r"\W", "", w)) + 2 for w in palabras]
    tot, t, out = sum(pesos), t0, []
    for w, p in zip(palabras, pesos):
        d = (t1 - t0) * p / tot
        out.append((w, round(t, 3), round(t + d, 3)))
        t += d
    return out


def _suma(a, b, unidad):
    return "%+d%s" % (int(re.sub(r"[^-\d]", "", a) or 0) + int(re.sub(r"[^-\d]", "", b) or 0), unidad)


def frase(texto, voz, destino, c, intentos=4, visual=None):
    """Graba una frase con la voz de Microsoft. Devuelve (duración, [(palabra, inicio, fin), ...])."""
    v = c["voz"]
    r, p, vol = ACTUACION.get(visual, ("+0%", "+0Hz", "+0%"))
    vel, ton = _suma(v.get("velocidad", "+10%"), r, "%"), _suma(v.get("tono", "+0Hz"), p, "Hz")
    ultimo = None
    for i in range(intentos):
        try:
            fr = asyncio.run(_sintetizar(_para_decir(texto), voz, vel, ton, destino, vol))
            if os.path.getsize(destino) < 2000:
                raise RuntimeError("audio vacío")
            d = duracion(destino)
            return d, tiempos_palabras(texto, fr, d)
        except Exception as e:
            ultimo = e
            log("Voz: reintento %d (%s)" % (i + 1, str(e)[:120]))
            import time; time.sleep(4 * (i + 1))
    raise RuntimeError("No pude generar la voz: %s" % ultimo)


# ---------------------------------------------------------------------------
# VOZ ACTUADA (Gemini TTS, gratis con límite diario): lee TODO el guion de una vez, con intención
# ---------------------------------------------------------------------------
DIRECCION = """You are the voice of an American political humor page: think a sharp, charismatic US podcast host roasting the news.
ACCENT: native General American English, like a host born and raised in the Midwest. Absolutely no foreign, Latin American,
Spanish or British accent, no rolled R's, American vowels and American intonation throughout. Warm, confident, slightly low register.
Natural, conversational American English with real attitude, NOT a newsreader. Vary your pace and pitch all the time:
punch the hook fast and urgent, slow down and stress the key words of each fact, drop to a dry, sarcastic tone for the irony
with a tiny beat of silence right before the punchline, let a hint of a smirk or laugh come through, and end with a direct,
provocative challenge to the viewer. Short, snappy pauses between paragraphs (half a second), never long gaps. Never monotone.
Read ONLY the text you are given, without adding anything."""



def arranca_bien(wav, primera_frase, c):
    """Escucha los primeros segundos con Gemini y confirma que arranca con el guion (y no leyendo indicaciones).
    Si no se puede verificar (sin cupo), lo da por bueno."""
    import requests
    corte = wav + ".ini.mp3"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-t", "9", "-ac", "1", "-b:a", "48k", corte], check=True)
        datos = base64.b64encode(open(corte, "rb").read()).decode()
        os.remove(corte)
        for modelo in c["ia"]["modelos_gemini"]:
            url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
            body = {"contents": [{"parts": [{"inlineData": {"mimeType": "audio/mp3", "data": datos}},
                                            {"text": "Transcribe verbatim, in English, what is said in this audio. Only the transcription."}]}]}
            r = requests.post(url, json=body, headers={"x-goog-api-key": (_claves_tts() or [os.environ.get("GEMINI_API_KEY", "")])[0]}, timeout=90)
            if r.status_code != 200:
                continue
            oido = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            o, f = norm(oido).split(), [w for w in norm(_para_decir(primera_frase)).split()][:8]
            if re.search(r"you are the voice|political humor page|read only the text|commentator with", norm(oido)):
                return False, oido
            coinciden = sum(1 for w in f if w in o[:14])
            return coinciden >= max(2, len(f) // 2), oido
    except Exception as e:
        log("No pude verificar el arranque de la voz:", str(e)[:120])
    return True, ""


def decodificar_audio_gemini(datos, mime, destino_wav):
    """Convierte el audio que devuelve Gemini TTS en un WAV limpio.
    OJO (causa del 'crash' al final de los reels): gemini-3.8-flash-tts devuelve un archivo WAV COMPLETO (con encabezado al
    principio y un bloque de metadatos al final), no PCM crudo como los modelos viejos. Si se lo lee como PCM crudo, esos bytes
    se reproducen como un chasquido al principio y una ráfaga de estática al final. Acá se detecta el formato real."""
    tasa = int((re.search(r"rate=(\d+)", mime or "") or [0, 24000])[1])
    if datos[:4] == b"RIFF" or "wav" in (mime or "").lower():
        crudo = destino_wav + ".in.wav"
        entrada = ["-i", crudo]                     # ffmpeg lee el encabezado y descarta los metadatos del final
    else:
        crudo = destino_wav + ".pcm"
        entrada = ["-f", "s16le", "-ar", str(tasa), "-ac", "1", "-i", crudo]
    open(crudo, "wb").write(datos)
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y"] + entrada + ["-ac", "1",
                        "-af", "silenceremove=start_periods=1:start_threshold=-45dB", destino_wav], check=True)
    finally:
        if os.path.exists(crudo):
            os.remove(crudo)
    limpiar_cola(destino_wav)
    return destino_wav


def limpiar_cola(wav, umbral="-40dB"):
    """Saca lo que quede después de la última palabra: silencio largo y ráfagas cortas de ruido (algunas tomas de
    Gemini terminan con un 'pff' o estática de 50-250 ms separado de la voz). Deja 0,25 s de aire y un fundido suave."""
    try:
        d = duracion(wav)
        out = subprocess.run(["ffmpeg", "-i", wav, "-af", "silencedetect=noise=%s:d=0.12" % umbral, "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        ini = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
        fin = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
        corte = d
        if len(ini) > len(fin):                      # termina en silencio: se corta donde empieza
            corte = ini[-1]
            ini, fin = ini[:-1], fin
        # ráfaga corta aislada al final (después de una pausa): es ruido, no una palabra
        if fin and ini and corte - fin[-1] < 0.25 and fin[-1] > d * 0.6:
            corte = ini[-1]
        corte = min(d, corte + 0.25)
        if corte < d - 0.02:
            tmp = wav + ".cola.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-t", "%.3f" % corte,
                            "-af", "afade=t=out:st=%.3f:d=0.12" % max(0, corte - 0.12), tmp], check=True)
            os.replace(tmp, wav)
    except Exception as e:
        log("No pude limpiar el final de la voz:", str(e)[:120])


def gemini_disponible(c):
    return bool(_claves_tts()) and c["voz"].get("gemini_tts", {}).get("activo", True)


def guion_actuado(beats, voz_gemini, destino_wav, c):
    """Una sola llamada para todo el guion. Devuelve la ruta del audio o lanza RuntimeError (ej: cupo diario agotado)."""
    import requests
    claves = _claves_tts()
    if not claves:
        raise RuntimeError("sin clave de Gemini para la voz")
    def _cerrar(x):
        x = x.strip()
        return x if re.search(r"[.!?…]$", x) else x + "."
    # las indicaciones van como instrucción de sistema (no se leen); el contenido es SOLO el guion
    texto = "\n\n".join(_cerrar(_para_decir(b["voz"])) for b in beats)
    ultimo, mejor = None, (0, None)
    modelos = c["voz"].get("gemini_tts", {}).get("modelos", ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"])
    # las 3 claves gratis de Google (cada una tiene su propio cupo diario de voz): antes solo se usaba la primera y, al
    # agotarse, el reel salía con la voz de Microsoft (robótica)
    for key, modelo in [(k, m) for k in claves for m in modelos]:
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
        body = {"systemInstruction": {"parts": [{"text": direccion_para(voz_gemini)}]},
                "contents": [{"parts": [{"text": texto}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"languageCode": c["voz"].get("idioma_tts", "en-US"),
                                                      "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voz_gemini}}}}}
        try:
            r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=180)
            if r.status_code == 400 and "languageCode" in r.text:   # modelo que no acepta el idioma explícito
                body["generationConfig"]["speechConfig"].pop("languageCode", None)
                r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=180)
            if r.status_code == 400 and "nstruction" in r.text:   # el modelo no acepta instrucción de sistema: solo el guion
                body.pop("systemInstruction")
                r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=180)
            if r.status_code >= 500:   # error pasajero de Google: un reintento con el mismo modelo antes de pasar al siguiente
                time.sleep(15)
                r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=180)
            if r.status_code in (400, 404, 429):
                ultimo = "%s: %s" % (modelo, r.text[:160]); continue
            r.raise_for_status()
            parte = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
            decodificar_audio_gemini(base64.b64decode(parte["data"]), parte.get("mimeType", ""), destino_wav)
            n_pal = sum(len(_para_decir(b["voz"]).split()) for b in beats)
            if duracion(destino_wav) > n_pal / 1.8 + 4:   # leyó de más (ej. las indicaciones): no sirve
                ultimo = "%s: audio demasiado largo (%.0fs para %d palabras)" % (modelo, duracion(destino_wav), n_pal); continue
            ok, oido = arranca_bien(destino_wav, beats[0]["voz"], c)
            if not ok:
                ultimo = "%s: el audio no arranca con el guion (se oye: %s)" % (modelo, oido[:80]); continue
            nat, por_que = suena_natural(destino_wav, c)
            if not nat:      # regla del dueño: ningún video con voz robótica. Se graba de nuevo con otro modelo o clave
                ultimo = "%s: la voz no pasó el control de naturalidad (%s)" % (modelo, por_que); log("🎙️ " + ultimo)
                if ULTIMA_NOTA.get("aceptable") and ULTIMA_NOTA.get("puntos", 0) > mejor[0]:
                    mejor = (ULTIMA_NOTA["puntos"], modelo)      # no robótica y casi perfecta: queda de reserva
                    shutil.copyfile(destino_wav, destino_wav + ".mejor")
                continue
            log("Voz actuada con %s (%s) · natural confirmada por dos revisiones" % (modelo, voz_gemini))
            return destino_wav
        except Exception as e:
            ultimo = "%s: %s" % (modelo, str(e)[:160])
    if mejor[1] and os.path.exists(destino_wav + ".mejor"):
        os.replace(destino_wav + ".mejor", destino_wav)    # ninguna toma fue perfecta: la mejor de las NO robóticas
        log("Voz actuada con %s (%s) · la mejor toma no robótica (nota %.1f)" % (mejor[1], voz_gemini, mejor[0]))
        return destino_wav
    raise RuntimeError(ultimo or "Gemini TTS no respondió")


def cortar_en_bloques(wav, beats):
    """Encuentra las pausas entre bloques. Devuelve [(inicio, fin)] de cada bloque dentro del audio.
    Cada corte se busca CERCA de donde debería caer según el largo del texto (no 'las pausas más largas':
    una pausa dramática dentro de una frase confundía el corte y desincronizaba voz y pantalla).
    Si algún bloque queda muy desproporcionado, lanza error y se usa la voz de respaldo (sincronía exacta)."""
    d = duracion(wav)
    out = subprocess.run(["ffmpeg", "-i", wav, "-af", "silencedetect=noise=-38dB:d=0.18", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    ini = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    fin = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    sil = [(a, b) for a, b in zip(ini, fin) if 0.3 < a < d - 0.3]
    largos = [max(1, len(_para_decir(b["voz"]))) for b in beats]
    tot = float(sum(largos))
    esperado, acc = [], 0.0
    for L in largos[:-1]:
        acc += L / tot * d
        esperado.append(acc)
    prom = d / len(beats)
    cortes, desde = [], 0.0
    for e in esperado:
        cand = [x for x in sil if x[0] > desde + 0.4 and abs((x[0] + x[1]) / 2 - e) < max(1.5, prom * 0.45)]
        if cand:
            x = min(cand, key=lambda x: abs((x[0] + x[1]) / 2 - e) - 1.5 * (x[1] - x[0]))
        else:
            x = (max(e - 0.1, desde + 0.4), max(e + 0.1, desde + 0.6))
        cortes.append(x); desde = x[1]
    bordes, t = [], 0.0
    for a, b in cortes:
        bordes.append((t, a)); t = b
    bordes.append((t, d))
    for (a, b), L in zip(bordes, largos):
        esperado_b = L / tot * d
        if b - a < 0.4 or not (0.45 < (b - a) / esperado_b < 2.2):
            raise RuntimeError("corte de bloques desproporcionado (%.1fs vs %.1fs esperados)" % (b - a, esperado_b))
    return bordes


# ---------------------------------------------------------------------------
# LOCUTORA DEL TITULAR: cuando el reel muestra el titular real de un diario (largo), lo lee una segunda voz, femenina y
# expresiva. Separa "lo que dice el diario" de "lo que opina la página", corta el ritmo y le da credibilidad al dato.
# Usa la clave de respaldo de Gemini (así no le gasta el cupo de voz al comentarista); si no hay, la voz de Microsoft.
# config.json → voz.titular = {"activo": true, "voz_gemini": "Zephyr", "voz_microsoft": "en-US-AriaNeural", "min_palabras": 8}
# ---------------------------------------------------------------------------
TITULAR_DEF = {"activo": True, "voz_gemini": "Zephyr", "voz_microsoft": "en-US-AriaNeural", "velocidad": "+6%", "min_palabras": 8, "max_palabras": 30}
DIRECCION_TITULAR = """You are an expressive American female TV news anchor with a native General American accent (no foreign, Latin or British accent). Read the newspaper HEADLINE aloud exactly as written, like quoting it on air: lively, punchy emphasis on the key word, a hint of surprise, good pace, never mocking. Read ONLY the headline, nothing added or removed."""


def conf_titular(c):
    t = dict(TITULAR_DEF)
    t.update((c.get("voz") or {}).get("titular") or {})
    return t


def lectura_titular(texto, destino, c, narrador=None):
    """Graba el titular con la voz de la locutora. Devuelve la duración en segundos (o lanza RuntimeError).
    Si el comentarista es una mujer, el titular lo lee un locutor varón (el contraste de voces es la idea)."""
    import requests
    T = dict(conf_titular(c))
    direccion = DIRECCION_TITULAR
    if narrador in FEMENINAS:
        T["voz_gemini"] = T.get("voz_gemini_varon", "Charon")
        for x, y in (("Sos una locutora argentina", "Sos un locutor argentino"), ("expressive American female", "expressive American male")):
            direccion = direccion.replace(x, y)
    texto = _para_decir(texto.strip())
    if not re.search(r"[.!?…]$", texto):
        texto += "."
    claves = [k for k in dict.fromkeys((os.environ.get(n) or "").strip() for n in ("GEMINI_API_KEY_3", "GEMINI_API_KEY_2", "GEMINI_API_KEY")) if k]
    if claves and (c["voz"].get("gemini_tts") or {}).get("activo", True):
        wav = destino.rsplit(".", 1)[0] + "-tit.wav"
        for key in claves[:2]:
            for modelo in (c["voz"].get("gemini_tts") or {}).get("modelos", ["gemini-2.5-flash-preview-tts"]):
                body = {"systemInstruction": {"parts": [{"text": direccion}]}, "contents": [{"parts": [{"text": texto}]}],
                        "generationConfig": {"responseModalities": ["AUDIO"],
                                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": T["voz_gemini"]}}}}}
                try:
                    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
                    r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=90)
                    if r.status_code == 400 and "nstruction" in r.text:
                        body.pop("systemInstruction")
                        r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=90)
                    if r.status_code >= 400:
                        continue
                    parte = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                    decodificar_audio_gemini(base64.b64decode(parte["data"]), parte.get("mimeType", ""), wav)
                    if duracion(wav) > len(texto.split()) / 1.6 + 3:     # leyó de más: no sirve
                        continue
                    limpiar_cola(wav)
                    nat, por_que = suena_natural(wav, c)
                    if not nat:       # la locutora también: nada robótico
                        log("🎙️ Locutora no natural (%s): pruebo otra" % por_que); continue
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000", destino],
                                   check=True, stdin=subprocess.DEVNULL, timeout=120)
                    os.remove(wav)
                    log("Titular leído por la locutora (Gemini %s, %s)" % (modelo, T["voz_gemini"]))
                    return duracion(destino)
                except Exception as e:
                    log("Locutora Gemini (%s): %s" % (modelo, str(e)[:120]))
    if not os.environ.get("VL_PRUEBA"):   # en lo que se publica, nunca la voz de Microsoft: sin locutora natural, va sin locutora
        raise VozNoNatural("la locutora no quedó natural")
    vv = dict(c["voz"]); vv["velocidad"] = T.get("velocidad", vv.get("velocidad", "+0%"))
    d, _ = frase(texto, T["voz_microsoft"], destino, dict(c, voz=vv), visual="titular")
    log("Titular leído por la locutora (Microsoft %s)" % T["voz_microsoft"])
    return d


# ---------------------------------------------------------------------------
# VOZ NATURAL SIEMPRE (regla del dueño, 09/12): ningún video se publica con voz robótica.
# - la voz actuada de Google usa las 3 claves gratis (cada una con su cupo);
# - cada grabación la escuchan DOS revisiones independientes (otro modelo, otra clave): tiene que sonar humana, expresiva
#   y con el acento correcto; si no, se vuelve a grabar;
# - la voz de Microsoft queda solo para pruebas: si no hay voz natural, el reel NO sale y se reintenta en el próximo turno.
# ---------------------------------------------------------------------------
class VozNoNatural(RuntimeError):
    pass


FEMENINAS = {"Zephyr", "Kore", "Leda", "Aoede", "Callirrhoe", "Autonoe", "Despina", "Erinome", "Laomedeia", "Achernar",
             "Gacrux", "Pulcherrima", "Vindemiatrix", "Sulafat"}


def _claves_tts():
    return [k for k in dict.fromkeys((os.environ.get(n) or "").strip() for n in ("GEMINI_API_KEY", "GEMINI_API_KEY_3", "GEMINI_API_KEY_2")) if k]


def direccion_para(voz_gemini):
    """La dirección de actuación según la voz: si es femenina, 'la locutora / la conductora'."""
    d = DIRECCION
    if voz_gemini in FEMENINAS:
        for a, b in (("Sos el locutor", "Sos la locutora"), ("como un conductor", "como una conductora"),
                     ("You are the voice", "You are the voice"), ("podcast host", "podcast host (a woman)")):
            d = d.replace(a, b)
    return d


PEDIDO_NATURAL = ('Listen to this voice-over from a social media video. It is an AI-generated voice: that is NOT penalized (they all are); '
                  'what matters is how an ordinary viewer experiences it. Answer ONLY JSON: {"robotica": true|false, "natural": <1-10>, '
                  '"expresiva": <1-10>, "acento": "americano"|"neutro"|"otro", "motivo": "..."}. robotica=true ONLY if an ordinary viewer '
                  'would notice it as robotic: sounds like a GPS, phone menu or old computer, monotone, choppy, metallic or with words glued '
                  'together. natural = how fluent and human it feels (7 = good social media host, 10 = indistinguishable from a person). '
                  'expresiva = energy, emphasis and attitude. acento: "americano" for a native General American accent, "neutro" for a '
                  'neutral English with no strong regional mark, "otro" if clearly British, Australian, Indian, etc.')
ACENTO_OK = 'americano'
ACENTO_ACEPTABLE = ('americano',)


ULTIMA_NOTA = {}   # nota de la última toma revisada (para quedarse con la mejor si ninguna es perfecta)


def suena_natural(wav, c, revisiones=None):
    """(True|False, motivo). True solo si DOS revisiones independientes confirman que no es robótica, que es natural y
    expresiva y que el acento es el del canal. Si no se pudo revisar, es False (no se publica sin confirmar)."""
    if os.environ.get("VL_PRUEBA"):
        return True, "prueba"
    V = (c.get("voz") or {}).get("calidad") or {}
    min_nat, min_exp = float(V.get("natural_minima", 6.5)), float(V.get("expresiva_minima", 6))
    ULTIMA_NOTA.clear()
    n = int(revisiones or V.get("revisiones", 2))
    muestra = wav + ".nat.mp3"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-t", "25", "-ac", "1", "-b:a", "64k", muestra], check=True,
                       stdin=subprocess.DEVNULL, timeout=120)
        datos = base64.b64encode(open(muestra, "rb").read()).decode()
    except Exception as e:
        return False, "no pude preparar la muestra: %s" % str(e)[:80]
    finally:
        if os.path.exists(muestra):
            os.remove(muestra)
    from .portadas import _gemini_vision
    for k in range(n):
        try:
            txt = _gemini_vision([{"inlineData": {"mimeType": "audio/mp3", "data": datos}}, {"text": PEDIDO_NATURAL}], c, salto=k)
            m = re.search(r"\{.*\}", txt, re.S)
            j = json.loads(m.group(0)) if m else {}
        except Exception as e:
            return False, "revisión %d sin respuesta (%s)" % (k + 1, str(e)[:80])
        if not j:
            return False, "revisión %d sin respuesta clara" % (k + 1)
        try:
            nat, exp = float(j.get("natural") or 0), float(j.get("expresiva") or 0)
        except (TypeError, ValueError):
            nat = exp = 0
        acento = str(j.get("acento", "")).lower()
        # para quedarse con la mejor toma si ninguna es perfecta: manda la peor nota de las revisiones; nunca una robótica
        aceptable = (not j.get("robotica")) and nat >= min_nat - 0.5 and exp >= min_exp - 0.5 and any(a in acento for a in ACENTO_ACEPTABLE)
        ULTIMA_NOTA.update(aceptable=aceptable and ULTIMA_NOTA.get("aceptable", True),
                           puntos=min(ULTIMA_NOTA.get("puntos", 99), nat + exp + (2 if ACENTO_OK in acento else 0)))
        if j.get("robotica") or nat < min_nat or exp < min_exp or ACENTO_OK not in acento:
            return False, "revisión %d: robótica=%s natural=%s expresiva=%s acento=%s · %s" % (
                k + 1, j.get("robotica"), j.get("natural"), j.get("expresiva"), acento, str(j.get("motivo", ""))[:100])
    return True, "ok"

