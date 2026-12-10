"""
CLIPS DE AUDIO REALES · "¿Escuchaste lo que dijo…?"
===================================================
Busca, en los canales de YouTube configurados (config.json → clips.fuentes), el fragmento más jugoso de los
videos recientes: lee los subtítulos automáticos, la IA elige 7 a 25 segundos que se entiendan solos y
el sistema baja SOLO ese pedazo de audio. En el reel suena la voz real, con fotos de quien habla, subtítulos
y una barra de audio animada; después la respuesta irónica de la página.

También podés subir clips propios a la carpeta clips/ (mp3, mp4, m4a, wav; hasta 30 s) con el nombre de quién
habla: "fantino-dice-que-....mp4". El sistema los transcribe solo.

⚠️ Riesgo: los dueños de esos videos pueden reclamar derechos (sobre todo canales de TV como C5N o TN).
Por eso: fragmentos cortos, siempre con comentario propio, crédito en pantalla y nunca atribuyendo la frase a una
persona si no está claro que es ella la que habla (si no, se dice "lo que se dijo en <canal>").
"""
import os, re, sys, json, glob, base64, subprocess, datetime
import requests
from .comun import RAIZ, cfg, log, norm, slug, ahora, iso, leer_estado, guardar_estado, duracion

CARPETA = os.path.join(RAIZ, "clips")
AUTO = os.path.join(CARPETA, "_auto")
INDICE = os.path.join(AUTO, "indice.json")
EXT = (".mp3", ".mp4", ".m4a", ".wav", ".ogg", ".webm")


def catalogo():
    """Índice general + una ficha por clip en clips/_auto/meta/ (así varios procesos pueden sumar clips a la vez sin pisarse)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(AUTO, "meta", "*.json"))):
        try:
            out[os.path.splitext(os.path.basename(f))[0]] = json.load(open(f, encoding="utf-8"))
        except Exception:
            pass
    try:
        out.update(json.load(open(INDICE, encoding="utf-8")))
    except Exception:
        pass
    return out


def guardar_ficha(cid, datos):
    os.makedirs(os.path.join(AUTO, "meta"), exist_ok=True)
    json.dump(datos, open(os.path.join(AUTO, "meta", cid + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _guardar(ind):
    os.makedirs(AUTO, exist_ok=True)
    json.dump(ind, open(INDICE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------
# RANKING DE FRAGMENTOS: siempre se usa el MEJOR material disponible, de cualquier programa y de hoy o ayer.
# Puntaje = nota de la IA (1-10) con un descuento chico por antigüedad: lo de hoy vale entero, lo de ayer pierde un poco.
# Así un 9 de ayer le gana a un 7 de hoy, pero un 8 de hoy le gana a un 8 de ayer. Pasadas las horas de vigencia
# (config.json → clips.vigencia_horas, 48 por defecto) el fragmento ya es viejo y no se ofrece.
# ---------------------------------------------------------------------------
DESCUENTO = [(12, 0.0), (24, 0.5), (36, 1.0), (10 ** 6, 1.5)]   # (hasta N horas, puntos que se descuentan)


def edad_horas(v, ref=None):
    from .comun import desde_iso
    try:
        return max(0.0, ((ref or ahora()) - desde_iso(str(v.get("emitido") or v.get("fecha")))).total_seconds() / 3600)
    except Exception:
        return 24.0


def puntaje(v, ref=None):
    try:
        n = float(v.get("nota") or 7)        # los clips de YouTube o propios no traen nota: valen un 7
    except Exception:
        n = 7.0
    h = edad_horas(v, ref)
    return round(n - next(d for lim, d in DESCUENTO if h < lim), 2)


def ranking(horas=None):
    """[(id, ficha, puntaje)] de los fragmentos sin usar y vigentes, del mejor al peor."""
    horas = horas or float((cfg().get("clips") or {}).get("vigencia_horas", 48))
    ref = ahora()
    out = [(k, v, puntaje(v, ref)) for k, v in catalogo().items()
           if not v.get("usado") and edad_horas(v, ref) <= horas and os.path.exists(os.path.join(RAIZ, v["archivo"]))]
    return sorted(out, key=lambda x: (-x[2], -float(x[1].get("nota") or 7), edad_horas(x[1], ref)))   # empate: el más nuevo


def disponibles(horas=None, tope=None):
    """Los mejores fragmentos sin usar, ORDENADOS del mejor al peor (el primero es el #1 del ranking)."""
    tope = tope or int((cfg().get("clips") or {}).get("ofrecer", 8))
    return {k: v for k, v, _ in ranking(horas)[:tope]}


def fecha_emision(v):
    """Fecha en que salió al aire (o se publicó) el audio, para el crédito."""
    from .comun import desde_iso
    try:
        d = desde_iso(str(v.get("emitido") or v.get("fecha")))
    except Exception:
        return ""
    if ((cfg().get("youtube") or {}).get("idioma") or "es") == "en":
        return d.strftime("%b ") + str(d.day) + d.strftime(", %Y")
    return d.strftime("%d/%m/%Y")


def credito(v, prefijo="Audio: "):
    """'Audio: <programa>, <radio> · <fecha>' (siempre programa y fecha)."""
    f = fecha_emision(v)
    return "%s%s%s" % (prefijo, v.get("canal") or (v.get("titulo") or "archivo propio"), (" · " + f) if f else "")


def marcar_usado(cid):
    ind = catalogo()
    if cid in ind:
        ind[cid]["usado"] = iso()
        _guardar(ind)


class Bloqueado(RuntimeError):
    pass


def _ytdlp(args, timeout=240):
    r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-warnings", "--quiet"] + args,
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode == 0:
        return r.stdout
    err = (r.stderr or r.stdout)[-300:]
    if re.search(r"not a bot|Sign in|cookies", err, re.I):
        raise Bloqueado(err)   # YouTube pide verificación: no se intenta esquivar
    raise RuntimeError(err)


def _gemini_json(prompt, c):
    for modelo in c["ia"]["modelos_gemini"]:
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
        body = {"contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4}}
        r = requests.post(url, json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=120)
        if r.status_code != 200:
            continue
        txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"] if not p.get("thought"))
        return json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip())
    raise RuntimeError("la IA no respondió")


def transcribir(ruta, c):
    """Verbatim transcription of a short clip with Gemini (for the reel subtitles): whole clip, retries, proper names."""
    import time
    mp3 = ruta + ".tx.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta, "-t", "90", "-ac", "1", "-b:a", "64k", mp3], check=True)
    datos = base64.b64encode(open(mp3, "rb").read()).decode()
    os.remove(mp3)
    try:
        from .fotos import PERSONAS
        nombres = ", ".join(n.split(" (")[0] for n in PERSONAS)[:1500]
    except Exception:
        nombres = "Donald Trump, JD Vance, Gavin Newsom, Kamala Harris"
    pedido = ("Transcribe verbatim, in English, everything that is said, word by word until the end. Spell proper names correctly "
              "(they may include: %s). Only the transcription, no quotation marks or notes." % nombres)
    ultimo = None
    for intento in range(2):
        for modelo in c["ia"]["modelos_gemini"]:
            url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
            body = {"contents": [{"parts": [{"inlineData": {"mimeType": "audio/mp3", "data": datos}}, {"text": pedido}]}],
                    "generationConfig": {"temperature": 0.1}}
            try:
                r = requests.post(url, json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=120)
            except requests.RequestException as e:
                ultimo = str(e)[:120]; continue
            if r.status_code == 200:
                txt = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"] if not p.get("thought")).strip()
                if txt:
                    return txt
            ultimo = "%s: %s" % (modelo, r.status_code)
        time.sleep(20)
    raise RuntimeError("no pude transcribir (%s)" % ultimo)


def _subtitulos(meta):
    """Subtítulos (automáticos o manuales) en INGLÉS → [(segundo, texto)]. Antes buscaba subtítulos en español (copiado de
    Vara Libertaria): en los canales de EE.UU. nunca los encontraba y no salía ningún clip de YouTube."""
    pistas = {}
    for k in ("subtitles", "automatic_captions"):
        for lang, lst in (meta.get(k) or {}).items():
            if lang.startswith("en"):
                pistas.setdefault(lang, lst)
    for lang in sorted(pistas, key=lambda x: (x != "en-orig", x != "en", len(x))):
        url = next((f["url"] for f in pistas[lang] if f.get("ext") == "json3"), None)
        if not url:
            continue
        j = requests.get(url, timeout=60).json()
        segs = []
        for ev in j.get("events", []):
            txt = "".join(s.get("utf8", "") for s in ev.get("segs", []) or []).replace("\n", " ").strip()
            if txt:
                segs.append((ev.get("tStartMs", 0) / 1000.0, txt))
        if segs:
            return segs
    return []


def _elegir_fragmento(meta, fuente, segs, c):
    lineas, total = [], 0
    for s, t in segs:
        l = "[%d] %s" % (int(s), t)
        total += len(l)
        if total > 45000:
            break
        lineas.append(l)
    prompt = """You are the editor of ROASTED BY LIBERTY (a US conservative political humor page for an American audience).
Video: "%s" · channel: %s (%s).
Below is the transcript with the start second of each line. Pick THE juiciest fragment for a reel:
a strong, controversial or revealing political line (a fact, a contradiction, a jab, an announcement, a gaffe) that makes
sense on its own, 7 to 25 seconds. If the channel is opposing, pick something we can rebut; if friendly, something that lands hard.
If there's nothing political worth it, return {"nada": true}.
Give it a score from 1 to 10 (7 or more = worth it; be demanding).
Return ONLY JSON: {"inicio": <second>, "fin": <second>, "nota": <1-10>, "texto": "<what is said, verbatim>",
"quien": "<speaker's name ONLY if the title or the line itself makes it crystal clear; else empty>",
"entrevistador": "<who asks the questions, ONLY if crystal clear; else empty>",
"tema": "<what it's about, 3 to 8 words>", "por_que": "<why it works, 1 line>"}

TRANSCRIPT:
%s""" % (meta.get("title", ""), fuente["nombre"], fuente.get("bando", "afin"), "\n".join(lineas))
    return _gemini_json(prompt, c)


def buscar_nuevos(c=None, maximo=1, presupuesto_seg=300):
    """Revisa los canales y deja listos hasta 'maximo' clips nuevos. Nunca rompe la producción si falla."""
    import time
    c = c or cfg()
    C = c.get("clips", {})
    if not C.get("activo") or not C.get("youtube_auto") or not os.environ.get("GEMINI_API_KEY"):
        return 0
    est = leer_estado()
    vistos = set(est.get("clips_revisados", []))
    ind, nuevos, t0 = catalogo(), 0, time.time()
    fuentes = list(C.get("fuentes", []))
    import random
    random.shuffle(fuentes)
    for f in fuentes:
        # se revisa todo lo que entra en el tiempo y se guardan TODOS los buenos (hasta 3): el ranking elige después el mejor
        if nuevos >= max(maximo, 3) or time.time() - t0 > presupuesto_seg:
            break
        try:
            lista = json.loads(_ytdlp(["--flat-playlist", "--playlist-end", "4", "-J", f["url"]], 90))
        except Exception as e:
            log("Clips: no pude leer %s (%s)" % (f["nombre"], str(e)[:120])); continue
        for e in (lista.get("entries") or [])[:4]:
            vid = e.get("id")
            if not vid or vid in vistos:
                continue
            url = "https://www.youtube.com/watch?v=" + vid
            try:
                meta = json.loads(_ytdlp(["-J", "--skip-download", url], 90))
                vistos.add(vid)
                if f.get("solo_canales") and meta.get("channel_id") not in f["solo_canales"]:
                    continue      # source by search (a show): only the official channel, never third-party reuploads
                fecha = meta.get("timestamp") or 0
                if fecha and (time.time() - fecha) > C.get("horas", 48) * 3600:
                    continue
                if (meta.get("duration") or 0) > 4 * 3600:
                    continue
                segs = _subtitulos(meta)
                if len(segs) < 5:
                    continue
                try:     # the full transcript stays 3 days: what the other side said about each topic
                    from . import temario
                    temario.guardar_transcripcion(f["nombre"], f.get("bando", "afin"), "yt-" + re.sub(r"[^a-z0-9]+", "-", f["nombre"].lower())[:24],
                                                  [(float(x[0]), float(x[1]) if len(x) > 2 else float(x[0]) + 4, str(x[-1])) for x in segs])
                except Exception as e:
                    log("Transcripción no guardada: %s" % str(e)[:100])
                elec = _elegir_fragmento(meta, f, segs, c)
                if elec.get("nada") or float(elec.get("nota") or 0) < float(C.get("nota_minima_radio", 7)):
                    continue      # mismo nivel de exigencia que la radio: solo material de 7 o más
                a, b = float(elec["inicio"]), float(elec["fin"])
                if not (5 <= b - a <= 30):
                    continue
                cid = "clip-" + slug(f["nombre"], 14) + "-" + vid[:8]
                os.makedirs(AUTO, exist_ok=True)
                destino = os.path.join(AUTO, cid + ".%(ext)s")
                _ytdlp(["-f", "bestaudio", "--download-sections", "*%.1f-%.1f" % (max(0, a - 0.3), b + 0.6), "-x",
                        "--audio-format", "mp3", "-o", destino, url], 240)
                mp3 = os.path.join(AUTO, cid + ".mp3")
                if not os.path.exists(mp3):
                    continue
                try:
                    texto = transcribir(mp3, c) or elec.get("texto", "")
                except Exception:
                    texto = elec.get("texto", "")
                ind[cid] = {"archivo": os.path.relpath(mp3, RAIZ), "quien": (elec.get("quien") or "").strip(),
                            "entrevistador": (elec.get("entrevistador") or "").strip(),
                            "canal": f["nombre"], "bando": f.get("bando", "afin"), "titulo": meta.get("title", ""),
                            "url": url + "&t=%d" % int(a), "texto": texto, "tema": elec.get("tema", ""), "nota": elec.get("nota"),
                            "dur": round(duracion(mp3), 1), "fecha": iso(), "licencia": f.get("licencia", ""),
                            "emitido": iso(datetime.datetime.fromtimestamp(fecha, ahora().tzinfo)) if fecha else iso()}
                _guardar(ind)
                nuevos += 1
                log("Clip nuevo: %s · %s: \"%s\"" % (f["nombre"], ind[cid]["quien"] or "—", texto[:90]))
                if time.time() - t0 > presupuesto_seg:
                    break
            except Bloqueado:
                log("Clips: YouTube pide verificación 'no soy un robot' a este servidor; no se intenta esquivar. "
                    "Usá la carpeta clips/ para subir audios.")
                est["clips_bloqueado"] = iso()
                guardar_estado(est)
                return nuevos
            except Exception as ex:
                vistos.add(vid)
                log("Clips: %s falló (%s)" % (vid, str(ex)[:150]))
    est["clips_revisados"] = list(vistos)[-500:]
    guardar_estado(est)
    return nuevos


def propios(c=None):
    """Clips que el dueño subió a clips/: se convierten, se transcriben y quedan en el catálogo."""
    c = c or cfg()
    if not os.path.isdir(CARPETA) or not os.environ.get("GEMINI_API_KEY"):
        return 0
    ind, n = catalogo(), 0
    for f in sorted(os.listdir(CARPETA)):
        if not f.lower().endswith(EXT):
            continue
        base = slug(os.path.splitext(f)[0], 40)
        cid = "clip-propio-" + base
        if cid in ind:
            continue
        os.makedirs(AUTO, exist_ok=True)
        mp3 = os.path.join(AUTO, cid + ".mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(CARPETA, f), "-t", "30", "-vn", "-ac", "1", mp3], check=True)
        try:
            texto = transcribir(mp3, c)
        except Exception as e:
            log("No pude transcribir %s: %s" % (f, e)); continue
        quien = " ".join(w.capitalize() for w in base.split("-")[:2])
        ind[cid] = {"archivo": os.path.relpath(mp3, RAIZ), "quien": quien, "canal": "", "bando": "",
                    "titulo": f, "url": "", "texto": texto, "tema": "", "dur": round(duracion(mp3), 1), "fecha": iso()}
        n += 1
        log("Clip propio listo: %s → \"%s\"" % (f, texto[:90]))
    if n:
        _guardar(ind)
    return n


def partes(cl):
    """En cuántas partes se corta un clip para el formato 'pausa y rebate' (una pausa cada ~14 s)."""
    d = float(cl.get("dur", 0) or 0)
    return 1 if d < 20 else 2      # 09/12: como mucho UNA interrupción ("Alto ahí… Pausa… Esperá" cuatro veces cansaba)


def para_el_guion(disp):
    if not disp:
        return ""
    lin = ["REAL AUDIO CLIPS AVAILABLE (for the 'clip' angle; the real voice plays).",
           "They are RANKED from BEST to worst (score = AI rating + freshness, across all shows): if you use a clip, use #1; "
           "another one only if it's DIRECTLY about the story and its score is within 1 point of #1. "
           "If the clip is from YESTERDAY, say so ('yesterday on <show>…'), never as if it were today."]
    for i, (k, v) in enumerate(disp.items()):
        h = edad_horas(v)
        cuando = "today" if h < 20 and fecha_emision(v) == fecha_emision({"fecha": iso()}) else ("yesterday" if h < 48 else "days ago")
        lin.append('#%d [score %.1f · rating %s · %s %s] %s · %s%s (%s side, %.0f s, %d part%s): "%s"' % (i + 1, puntaje(v), v.get("nota") or "—", cuando, fecha_emision(v), k,
                                                   (v["quien"] + " on ") if v.get("quien") else "what was said on ",
                                                   v.get("canal") or "an audio", "friendly" if v.get("bando") == "afin" else "opposing",
                                                   v.get("dur", 0), partes(v), "s" if partes(v) > 1 else "", v["texto"][:900]))
    lin.append("If the clip has 1 part: one block {\"visual\": \"clip\", \"clip\": \"<id>\", \"voz\": \"\"}. If it has 2 or more parts, "
               "use them ALL in order ({\"visual\": \"clip\", \"clip\": \"<id>\", \"parte\": 1}, then \"parte\": 2, etc.) and between each one "
               "a short block of yours that stops it and rebuts (stamp 'HOLD UP', 'PAUSE', 'WAIT'): the audio is not trimmed, it's intercut. Before it, a block that "
               "introduces it ('Did you hear what X said on Y? Listen.'); after it, the ironic answer with facts. If 'quien' is empty, "
               "DO NOT attribute the line to a person: say 'listen to what was said on <show>'.")
    return "\n".join(lin)


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "buscar"
    c = cfg()
    if a == "buscar":
        print(propios(c), buscar_nuevos(c, maximo=2, presupuesto_seg=600))


# ---------------------------------------------------------------------------
# SUBTÍTULOS EN SINCRONÍA: tiempo real de cada palabra del audio
# ---------------------------------------------------------------------------
def _tokens(t):
    from .comun import norm
    return [re.sub(r"[^a-z0-9ñ]", "", norm(w)) for w in t.split()]


def alinear(texto, oidas):
    """Le pone a cada palabra del texto prolijo (el que sale en pantalla) el tiempo en que se dice de verdad.
    'oidas' = [(palabra, inicio, fin)] reconocidas en el audio (pueden tener errores). Las que coinciden toman su tiempo
    exacto; las que no, se reparten entre las vecinas que sí coinciden. ANTES los tiempos se inventaban repartiendo
    el texto parejo en toda la duración, y en audios con pausas el subtítulo quedaba adelantado o atrasado."""
    import difflib
    pal = texto.split()
    if not pal or not oidas:
        return []
    a, b = _tokens(texto), [re.sub(r"[^a-z0-9ñ]", "", x) for x in _tokens(" ".join(w for w, _, _ in oidas))]
    t = [None] * len(pal)
    for bl in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(bl.size):
            _, x, y = oidas[bl.b + k]
            t[bl.a + k] = (x, y)
    # anclas en los extremos y relleno lineal entre anclas
    if t[0] is None:
        t[0] = (oidas[0][1], oidas[0][1] + 0.2)
    if t[-1] is None:
        t[-1] = (oidas[-1][2] - 0.2, oidas[-1][2])
    i = 0
    while i < len(t):
        if t[i] is None:
            j = i
            while t[j] is None:
                j += 1
            ini, fin = t[i - 1][1], t[j][0]
            paso = max(0.0, fin - ini) / (j - i + 1)
            paso = min(paso, 0.45)
            for k in range(i, j):
                s = ini + paso * (k - i + 0.5)
                t[k] = (round(s - paso / 2, 3), round(s + paso / 2, 3))
            i = j
        i += 1
    return [(w, round(x, 3), round(y, 3)) for w, (x, y) in zip(pal, t)]


def oir_palabras(ruta):
    """Palabras con tiempo reconocidas por Whisper en el servidor (sin gastar IA). [] si Whisper no está instalado."""
    try:
        from faster_whisper import WhisperModel
    except Exception:
        return []
    import numpy as np
    global _WH
    if "_WH" not in globals():
        _WH = WhisperModel(os.environ.get("VL_WHISPER_CLIPS", "base"), device="cpu", compute_type="int8")
    crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                           capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
    from .comun import cfg
    idioma = (cfg().get("youtube") or {}).get("idioma") or "es"
    segs, _ = _WH.transcribe(np.frombuffer(crudo, dtype=np.float32), language=idioma, word_timestamps=True, beam_size=1)
    return [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or []) if w.word.strip()]


def palabras_de(cid):
    """Tiempos reales de las palabras de un clip; se calculan una sola vez y quedan guardados en el catálogo."""
    ind = catalogo()
    cl = ind.get(cid) or {}
    if cl.get("palabras"):
        return [tuple(x) for x in cl["palabras"]]
    try:
        oidas = oir_palabras(os.path.join(RAIZ, cl["archivo"]))
        pal = alinear(cl.get("texto", ""), oidas)
    except Exception as e:
        log("No pude sincronizar el subtítulo del clip %s: %s" % (cid, str(e)[:120]))
        pal = []
    if pal:
        cl["palabras"] = [list(x) for x in pal]
        if os.path.exists(os.path.join(AUTO, "meta", cid + ".json")):
            guardar_ficha(cid, cl)
        else:
            _guardar({k: v for k, v in ind.items() if not os.path.exists(os.path.join(AUTO, "meta", k + ".json"))})
    return pal
