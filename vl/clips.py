"""
CLIPS DE AUDIO REALES · "¿Escuchaste lo que dijo…?"
===================================================
Busca, en los canales de YouTube configurados (config.json → clips.fuentes), el fragmento más jugoso de los
videos recientes: lee los subtítulos automáticos, la IA elige la idea completa (6 a 60 s) que se entienda sola y
el sistema baja SOLO ese pedazo de audio. En el reel suena la voz real, con fotos de quien habla, subtítulos
y una barra de audio animada; después la respuesta irónica de la página.

También podés subir clips propios a la carpeta clips/ (mp3, mp4, m4a, wav; hasta 30 s) con el nombre de quién
habla: "fantino-dice-que-....mp4". El sistema los transcribe solo.

⚠️ Riesgo: los dueños de esos videos pueden reclamar derechos (sobre todo canales de TV como C5N o TN).
Por eso: fragmentos cortos, siempre con comentario propio, crédito en pantalla y nunca atribuyendo la frase a una
persona si no está claro que es ella la que habla (si no, se dice "lo que se dijo en <canal>").
"""
import os, re, sys, json, glob, base64, subprocess, datetime, time
import requests
from .comun import RAIZ, cfg, log, norm, slug, ahora, iso, leer_estado, guardar_estado, duracion
from .criterio import quien_es, bono_quien, ajuste_linea, bono_cruce, ajuste_variedad, recientes, vigente, LINEA_CAMPO as LINEA_PEDIDO   # 12/12: el criterio vive en vl/criterio.py

CARPETA = os.path.join(RAIZ, "clips")
AUTO = os.path.join(CARPETA, "_auto")
INDICE = os.path.join(AUTO, "indice.json")
EXT = (".mp3", ".mp4", ".m4a", ".wav", ".ogg", ".webm")


def catalogo():
    """Índice general + una ficha por clip en clips/_auto/meta/ (la escriben procesos que corren a la vez, como los
    podcasts de Roasted, sin pisarse con el índice). Si un clip está en los dos lados, vale el índice."""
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
# (config.json → clips.vigencia_horas, 36 por defecto, la misma para todo el sistema) el fragmento ya es viejo y no se ofrece.
# ---------------------------------------------------------------------------
DESCUENTO = [(12, 0.0), (24, 0.5), (36, 1.0), (10 ** 6, 1.5)]   # (hasta N horas, puntos que se descuentan)


def edad_horas(v, ref=None):
    from .comun import desde_iso
    try:
        return max(0.0, ((ref or ahora()) - desde_iso(str(v.get("emitido") or v.get("fecha")))).total_seconds() / 3600)
    except Exception:
        return 24.0


# 12/12 (dueño): la domada (alguien le tapa la boca al movilero o al conductor opositor) es la estructura que más rindió en
# los referentes ("El Chad de la Calle", 11,7 veces su promedio): en el ranking de fragmentos suma esto sobre su nota.
DOMADA_BONO = 1.5


def desglose(v, ref=None, rec=None):
    """De dónde sale el puntaje de un fragmento (vl/criterio.py): nota de la IA − antigüedad + rendimiento en YouTube
    + quién habla + línea del canal + cruce + variedad. Se guarda en cada reel para saber por qué ganó el que ganó.
    rec = recientes(...) para la variedad (lo calcula ranking() una vez)."""
    try:
        n = float(v.get("nota") or 7)        # los clips de YouTube o propios no traen nota: valen un 7
    except Exception:
        n = 7.0
    h = edad_horas(v, ref)
    tipo, nombre = quien_es(v)
    return {"nota": n, "antiguedad": -next(d for lim, d in DESCUENTO if h < lim), "rinde": bono_rinde(v),
            "quien": bono_quien(v), "linea": ajuste_linea(v), "cruce": bono_cruce(v), "variedad": ajuste_variedad(v, rec),
            "domada": DOMADA_BONO if str(v.get("tipo") or "").startswith("domada") else 0.0,
            "quien_tipo": tipo, "quien_nombre": nombre,
            "linea_ia": v.get("linea"), "horas": round(h, 1)}


def puntaje(v, ref=None, rec=None):
    d = desglose(v, ref, rec)
    return round(d["nota"] + d["antiguedad"] + d["rinde"] + d["quien"] + d["linea"] + d["cruce"] + d["variedad"] + d.get("domada", 0), 2)


_linea_hecha = False


def evaluar_linea(c=None, tope=120):
    """A los fragmentos vigentes que todavía no tienen 'linea' (los de antes del 12/12) se la pone la IA, de a 40 por
    consulta. Corre en GitHub antes de armar cada reel; si no hay IA, no cambia nada."""
    global _linea_hecha
    c = c or cfg()
    if not os.environ.get("GEMINI_API_KEY") or _linea_hecha:
        return 0
    _linea_hecha = True          # una vez por corrida
    faltan = [(k, v) for k, v, _ in ranking(reel=False) if v.get("linea") is None][:tope]
    if not faltan:
        return 0
    from fx import ia, canal
    from .criterio import LINEA_CAMPO_EN
    per = canal.persona(c)
    hechos = {}
    for i in range(0, len(faltan), 40):
        tanda = faltan[i:i + 40]
        lista = "\n".join('%s | medio: %s (%s) | habla: %s | "%s"' % (
            k, (v.get("canal") or "")[:60], v.get("bando", ""), v.get("quien") or "?", (v.get("texto") or "")[:400].replace("\n", " "))
            for k, v in tanda)
        if per.get("canal", "vara") == "vara":
            cab = "Sos editor de VARA LIBERTARIA, canal argentino a favor de Milei. Para cada fragmento de radio o TV, poné " + LINEA_PEDIDO
        else:     # 13/12: cada canal se evalúa con SU línea (antes decía Vara/Milei en todos)
            cab = ("You are the editor of %s. OUR SIDE: %s RIVALS: %s For each radio/TV fragment set " % (
                per["nombre"], per["publico"], per["rival"])) + LINEA_CAMPO_EN
        prompt = (cab + ".\nDevolvé SOLO JSON / Return ONLY JSON: {\"<id>\": {\"linea\": <número>, \"cruce\": true|false}, ...}"
                  "\n\nFRAGMENTOS:\n" + lista)
        try:
            r = ia.json_(c, prompt)
            r = r[0] if isinstance(r, tuple) else r      # 13/12: json_ devuelve (respuesta, modelo); antes fallaba siempre
        except Exception as e:
            log("Línea de los fragmentos: la IA no respondió (%s)" % str(e)[:120]); break
        for k, _ in tanda:
            x = (r or {}).get(k)
            x = x if isinstance(x, dict) else {"linea": x}
            try:
                hechos[k] = (max(1, min(10, int(round(float(x.get("linea")))))), x.get("cruce") is True)
            except (TypeError, ValueError):
                pass
    if hechos:
        ind = catalogo()
        for k, (l, cruce) in hechos.items():
            if k in ind:
                ind[k]["linea"] = l
                if ind[k].get("cruce") is None:
                    ind[k]["cruce"] = cruce
        _guardar(ind)
        bajos = sum(1 for l, _ in hechos.values() if l <= 3)
        log("🎯 Línea del canal: %d fragmentos evaluados (%d no tienen que ver con el canal y bajan; %d son cruces y suben)" % (
            len(hechos), bajos, sum(1 for _, x in hechos.values() if x)))
    return len(hechos)


def bono_rinde(v):
    """11/12 (dueño): lo que ya le funcionó al canal sube. 'rinde' = vistas por hora del corte contra la mediana de los
    últimos videos de ese canal (1 = normal). x2 → +1 punto, x4 o más → +2; si rindió menos de la mitad, -0,5."""
    import math
    try:
        r = float(v.get("rinde") or 0)
    except Exception:
        return 0.0
    if not r:
        return 0.0
    return -0.5 if r < 0.5 else round(min(2.0, max(0.0, math.log2(r))), 2)


def rendimiento(c=None, horas=36):
    """Corre en GitHub (YOUTUBE_API_KEY, gratis: ~2 unidades por canal de 10.000 diarias). Para los cortes de YouTube de
    las últimas 'horas' (sobre todo la TV de anoche): vistas, me gusta y comentarios de ahora, y cuánto rindieron contra
    lo normal de su canal. Así a la mañana sube el que más funcionó y el reel propio sale de eso."""
    import statistics
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        log("Rendimiento de cortes: sin YOUTUBE_API_KEY"); return 0
    api = "https://www.googleapis.com/youtube/v3/"
    ind, ref = catalogo(), ahora()
    elegidos = {k: v for k, v in ind.items() if v.get("yt_id") and not v.get("usado") and edad_horas(v, ref) <= horas}
    if not elegidos:
        return 0

    def stats(ids):
        out = {}
        for i in range(0, len(ids), 50):
            j = requests.get(api + "videos", params={"part": "statistics,snippet", "id": ",".join(ids[i:i + 50]), "key": key},
                             timeout=30).json()
            for it in j.get("items", []):
                st, sn = it.get("statistics", {}), it.get("snippet", {})
                try:
                    from .comun import desde_iso
                    horas_sub = max(1.0, (ref - desde_iso(sn["publishedAt"].replace("Z", "+00:00"))).total_seconds() / 3600)
                except Exception:
                    horas_sub = 12.0
                out[it["id"]] = {"vistas": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                                 "comentarios": int(st.get("commentCount", 0)), "horas": round(horas_sub, 1),
                                 "canal_id": sn.get("channelId", "")}
        return out
    try:
        propios_ = stats([v["yt_id"] for v in elegidos.values()])
        base = {}
        for canal_id in {x["canal_id"] for x in propios_.values() if x["canal_id"]}:
            j = requests.get(api + "playlistItems", params={"part": "contentDetails", "playlistId": "UU" + canal_id[2:],
                                                             "maxResults": 25, "key": key}, timeout=30).json()
            ids = [it["contentDetails"]["videoId"] for it in j.get("items", [])]
            vel = [x["vistas"] / x["horas"] for x in stats(ids).values() if x["horas"] >= 2]
            if len(vel) >= 5:
                base[canal_id] = statistics.median(vel) or 1.0
    except Exception as e:
        log("Rendimiento de cortes: YouTube no respondió (%s)" % str(e)[:120]); return 0
    n = 0
    for k, v in elegidos.items():
        x = propios_.get(v["yt_id"])
        if not x:
            continue
        v["stats"] = {kk: x[kk] for kk in ("vistas", "likes", "comentarios", "horas")}
        if x["canal_id"] in base and x["horas"] >= 2:
            v["rinde"] = round((x["vistas"] / x["horas"]) / base[x["canal_id"]], 2)
            n += 1
    _guardar(ind)
    top = sorted(((k, v) for k, v in elegidos.items() if v.get("rinde")), key=lambda kv: -kv[1]["rinde"])[:5]
    log("📈 Rendimiento de cortes: %d medidos. Los que más funcionaron: %s" % (n, " | ".join(
        "%s x%.1f (%s, %d vistas)" % (v.get("canal", "")[:30], v["rinde"], (v.get("tema") or "")[:40], v["stats"]["vistas"]) for k, v in top)))
    return n


def fuente_vigente(v, nombres=None):
    """Un clip de YouTube se usa SOLO si su canal sigue en config.json → clips.fuentes. Si una fuente se saca de la lista
    (por ejemplo, un creador que pasa a 'solo estudio'), sus clips ya bajados dejan de ofrecerse."""
    if "youtube.com" not in (v.get("url") or ""):
        return True                     # radio grabada por el sistema o clip propio
    if nombres is None:
        nombres = {norm(f.get("nombre", "")) for f in ((cfg().get("clips") or {}).get("fuentes") or [])}
    return norm(v.get("fuente") or v.get("canal", "")) in nombres or norm((v.get("canal") or "").split(",")[-1].strip()) in nombres


def esperando_video(k, v, c=None):
    """11/12 (dueño): una radio que transmite CON CÁMARA (Pan y circo en Rivadavia, etc.) va con el video real del
    conductor hablando, no con una foto fija. Mientras el ayudante todavía busca ese video, el fragmento no se ofrece
    a los reels; si el video no aparece nunca, ese fragmento no se usa. La foto fija queda para la TV (solo audio por
    ahora) y para las radios sin cámara.
    12/12 (dueño: "si no se puede, debería haber la imagen de quien habla"): la PC graba el directo y el video suele
    aparecer en la pasada siguiente. Se espera como máximo clips.espera_video_horas (3 h por defecto); si no apareció,
    o la búsqueda ya se dio por vencida, el fragmento sale igual con la imagen de quien habla (o la escena de radio).
    Así un 9 o un 10 nunca se pierde por esperar un video que no llega."""
    if v.get("video") or v.get("video_estado") == "sin_video":
        return False
    try:
        espera = float(((c or cfg()).get("clips") or {}).get("espera_video_horas", 3))
        if edad_horas(v) > espera:
            return False
    except Exception:
        pass
    try:
        from . import radio_video
        if not radio_video._rid_de_id(k):
            return False
        return bool(radio_video.canal_youtube(dict(v, _id=k), c or cfg()))
    except Exception:
        return False


def ranking(horas=None, reel=True):
    """[(id, ficha, puntaje)] de los fragmentos sin usar y vigentes, del mejor al peor.
    reel=True (lo que se ofrece a los reels): sin los de radio con cámara que todavía esperan su video."""
    c = cfg()
    from .criterio import vigencia_horas
    horas = horas or vigencia_horas(c)
    ref = ahora()
    nombres = {norm(f.get("nombre", "")) for f in ((c.get("clips") or {}).get("fuentes") or [])}
    cat = catalogo()
    rec = recientes(cat, ref)            # variedad: quién y qué programa salieron hace poco
    out = [(k, v, puntaje(v, ref, rec)) for k, v in cat.items()
           if not v.get("usado") and vigente(v, edad_horas(v, ref), ref, horas) and os.path.exists(os.path.join(RAIZ, v["archivo"]))
           and fuente_vigente(v, nombres) and not (reel and esperando_video(k, v, c))]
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
    from fx import canal
    if canal.idioma(cfg()) == "en":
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


def datos_aire(radio_id, grabado_desde, inicio_en_tramo):
    """Campos de un clip de radio grabado en vivo: a qué hora EXACTA salió al aire y que todavía le falta el video.
    El ayudante de la notebook (vl/radio_video.py) usa la hora para buscar ese mismo momento en el YouTube de la radio."""
    out = {"radio_id": radio_id, "falta_video": True}
    if grabado_desde:
        out["aire"] = iso(datetime.datetime.fromtimestamp(float(grabado_desde) + float(inicio_en_tramo), ahora().tzinfo))
    return out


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
    """Transcripción textual de un audio corto con Gemini (para los subtítulos del reel).
    Antes cortaba a los 40 s (los clips de radio llegan a 60) y si Gemini tardaba una vez, quedaba el texto crudo de Whisper
    con nombres mal escritos ("Ocarzago", "Milé"). Ahora transcribe el clip entero, reintenta y le pasa los nombres propios."""
    import time
    mp3 = ruta + ".tx.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta, "-t", "90", "-ac", "1", "-b:a", "64k", mp3], check=True)
    datos = base64.b64encode(open(mp3, "rb").read()).decode()
    os.remove(mp3)
    try:
        from .fotos import PERSONAS
        nombres = ", ".join(n.split(" (")[0] for n in PERSONAS)[:1500]
    except Exception:
        nombres = "Javier Milei, Axel Kicillof, Cristina Kirchner, Patricia Bullrich, Luis Caputo"
    pedido = ("Transcribí textual, en español rioplatense, lo que se dice, palabra por palabra y completo hasta el final. "
              "Escribí bien los nombres propios (pueden aparecer: %s). Solo la transcripción, sin comillas ni aclaraciones." % nombres)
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


class SinSubtitulos(Exception):
    pass


def _subtitulos_ia(url, meta, c, ventana=2400, tope_seg=4.5 * 3600):
    """Gemini MIRA el video directo desde YouTube (no se baja nada y no cuenta para el freno de YouTube) y devuelve la
    transcripción con el segundo de cada frase. 15/12: el programa ENTERO, en ventanas de 40 minutos (antes solo los
    primeros 40: de un stream de 3 horas se perdía casi todo), con pocas imágenes por segundo (lo que importa es el audio)."""
    from fx import ia
    dur = float(meta.get("duration") or 0) or ventana
    salida = []
    ini = 0
    while ini < min(dur, tope_seg):
        fin = min(ini + ventana, dur)
        pedido = ("Transcribí TEXTUALMENTE lo que se dice en este tramo del video, en castellano, frase por frase, con el "
                  "segundo (contado desde el inicio del VIDEO COMPLETO) en que empieza cada frase. No resumas ni corrijas: "
                  'palabra por palabra. Devolvé SOLO JSON: {"frases": [{"t": <segundo>, "texto": "<lo que se dice>"}]}')
        try:
            j, _ = ia.video_json(c, url, pedido, hasta_seg=fin, desde_seg=ini, fps=0.2)
            frases = (j or {}).get("frases") if isinstance(j, dict) else j
            for x in (frases or []):
                if isinstance(x, dict) and str(x.get("texto") or "").strip():
                    t = float(x.get("t") or 0)
                    if t < ini - 5:          # por si contó desde el inicio del tramo y no del video
                        t += ini
                    salida.append((t, str(x.get("texto")).strip()))
        except Exception as e:
            log("Clips: tramo %d-%d min de %s sin transcribir (%s)" % (ini // 60, fin // 60, meta.get("id", ""), str(e)[:80]))
            if not salida and ini == 0:
                raise
        ini = fin
    return salida


def _subtitulos(meta):
    """Subtítulos (automáticos o manuales) en español → [(segundo, texto)]."""
    pistas = {}
    for k in ("subtitles", "automatic_captions"):
        for lang, lst in (meta.get(k) or {}).items():
            if lang.startswith("es"):
                pistas.setdefault(lang, lst)
    for lang in sorted(pistas, key=lambda x: (x != "es-orig", x != "es", len(x))):
        url = next((f["url"] for f in pistas[lang] if f.get("ext") == "json3"), None)
        if not url:
            continue
        r = requests.get(url, timeout=60)
        if r.status_code != 200 or not r.text.strip():
            # 14/12: desde el 12/12 YouTube devuelve los subtítulos VACÍOS a yt-dlp en casi todos los videos (antes se
            # tomaba como "respondió vacío" y tras 3 intentos el video se perdía: 0 clips nuevos en 3 días).
            raise SinSubtitulos("subtítulos %s: HTTP %s, %d bytes" % (lang, r.status_code, len(r.text)))
        j = r.json()
        segs = []
        for ev in j.get("events", []):
            txt = "".join(s.get("utf8", "") for s in ev.get("segs", []) or []).replace("\n", " ").strip()
            if txt:
                segs.append((ev.get("tStartMs", 0) / 1000.0, txt))
        if segs:
            return segs
    return []


def _elegir_fragmento(meta, fuente, segs, c):
    """El programa ENTERO: la transcripción se lee por partes (~40.000 caracteres cada una, unos 40-50 minutos de radio)
    y de cada parte sale su mejor idea; después gana la de mejor nota. Antes se leía solo la primera parte y en un
    programa de 3 horas quedaban afuera las 2 últimas."""
    partes, actual, total = [], [], 0
    for s, t in segs:
        l = "[%d] %s" % (int(s), t)
        if total + len(l) > 40000 and actual:
            partes.append(actual); actual, total = [], 0
        actual.append(l); total += len(l)
    if actual:
        partes.append(actual)
    mejores = []
    for k, lineas in enumerate(partes[:6]):          # hasta ~4,5 horas de programa (cuida el cupo diario de la IA)
        try:
            r = _elegir_en(meta, fuente, lineas, c, k + 1, len(partes))
        except Exception as e:
            log("Clips: la parte %d/%d de %s no se pudo leer (%s)" % (k + 1, len(partes), fuente["nombre"], str(e)[:80]))
            continue
        if isinstance(r, dict) and not r.get("nada") and r.get("inicio") is not None:
            mejores.append(r)
    if not mejores:
        return {"nada": True}
    return max(mejores, key=lambda r: float(r.get("nota") or 0))


def _elegir_varios(meta, fuente, segs, c, minima=7, tope=3):
    """15/12 (dueño: "en Neura debe haber material a patadas"): de un programa largo salen TODAS las ideas buenas (una por
    parte de ~45 min, hasta 'tope'), no solo la mejor. Antes un stream de 3 horas dejaba como mucho 1 clip."""
    partes, actual, total = [], [], 0
    for s_, t in segs:
        l = "[%d] %s" % (int(s_), t)
        if total + len(l) > 40000 and actual:
            partes.append(actual); actual, total = [], 0
        actual.append(l); total += len(l)
    if actual:
        partes.append(actual)
    buenas = []
    for k, lineas in enumerate(partes[:6]):
        try:
            r = _elegir_en(meta, fuente, lineas, c, k + 1, len(partes))
        except Exception as e:
            log("Clips: la parte %d/%d de %s no se pudo leer (%s)" % (k + 1, len(partes), fuente["nombre"], str(e)[:80]))
            continue
        if isinstance(r, dict) and not r.get("nada") and r.get("inicio") is not None and float(r.get("nota") or 0) >= minima:
            buenas.append(r)
    buenas.sort(key=lambda r: -float(r.get("nota") or 0))
    return buenas[:tope]


def _elegir_en(meta, fuente, lineas, c, parte=1, partes=1):
    prompt = """Sos editor de VARA LIBERTARIA (página argentina de humor político a favor de Milei).
Video: "%s" · canal: %s (%s). Parte %d de %d del programa.
Abajo está la transcripción con el segundo de inicio de cada línea. Elegí EL fragmento más jugoso para un reel:
una IDEA POLÍTICA COMPLETA, fuerte, polémica o reveladora (un dato, una contradicción, una chicana, un anuncio).
REGLA DE ORO: la idea no se corta. Empieza donde empieza la oración que la plantea y termina cuando el que habla
TERMINÓ de decirla (su argumento y su remate), nunca a mitad de frase. Tiene que entenderse sola, sin lo de antes.
Duración: LO QUE DURE LA IDEA COMPLETA (de 6 a 60 segundos). No la recortes para que sea más corta: el guion se arma
alrededor de lo que dure. Si pasa de 60 s es más de una idea: elegí la más fuerte, entera.
Si el canal es opositor, buscá algo que se pueda rebatir; si es afín, algo que pegue.
LO QUE MÁS RINDE ES LA DOMADA: si en el video alguien (un vecino, un laburante, un jubilado, un comerciante o un político
afín) le da vuelta la pregunta al movilero o al conductor que buscaba la queja contra el gobierno, y lo deja sin respuesta,
ESE es el fragmento aunque haya otros: desde la pregunta del periodista hasta que el otro termina de taparle la boca.
Marcalo con "tipo": "domada" y en "entrevistador" poné el movilero o el canal. Si el que responde es un ciudadano común,
en "quien" no pongas su nombre (se lo presenta como "un vecino", "un jubilado").
Si no hay nada político que valga la pena, devolvé {"nada": true}.
Poné una nota del 1 al 10 (7 o más = vale la pena; sé exigente).
{{FIN_CANAL}}
Devolvé SOLO JSON: {"inicio": <segundo>, "fin": <segundo>, "nota": <1-10>, "texto": "<lo que se dice, textual>",
"quien": "<nombre de quien habla SOLO si el título o la propia frase lo dejan clarísimo; si no, vacío>",
"entrevistador": "<quien hace las preguntas, SOLO si queda clarísimo; si no, vacío>",
"programa": "<nombre del programa SOLO si el título lo dice (ej. 'Odisea Argentina'); si no, vacío>",
"tema": "<de qué habla, 3 a 8 palabras>", "tipo": "<liquidada | domada | cruce_pelea | contradiccion | dato_shock | cita_disparatada | furcio_papelon | anuncio_drastico | logro_gestion | chicana | otro>", "por_que": "<por qué sirve, 1 línea>",
{{LINEA}}}

TRANSCRIPCIÓN:
%s""" % (meta.get("title", ""), fuente["nombre"], fuente.get("bando", "afin"), parte, partes, "\n".join(lineas))
    from .criterio import en_pedido
    return _gemini_json(en_pedido(prompt), c)


# ---------------------------------------------------------------------------
# VIDEO DEL CLIP: la cita se VE (la persona diciéndolo), no solo se escucha
# ---------------------------------------------------------------------------
# Criterio (YouTube y Meta, 2026): usar fragmentos ajenos se permite si el reel AGREGA análisis propio; lo que se castiga
# es pegar clips o narrar lo que ya se ve. Por eso la cita va entera pero es minoría del reel (la regla de proporción
# está en fx/guionista.py) y siempre con crédito. El riesgo que queda es el reclamo automático de un medio que registró
# su contenido: cada fuente se puede apagar con "video": false en config.json → clips.fuentes, y las bloqueadas en
# clips.video_bloqueadas (por nombre) no bajan video nunca.
def con_video(f, C):
    if not C.get("video", True) or f.get("video") is False:
        return False
    return norm(f.get("nombre", "")) not in {norm(x) for x in (C.get("video_bloqueadas") or [])}


def bajar_video(url, rango, cid, f, C):
    """Baja SOLO el tramo elegido en hasta 720p y lo recomprime liviano (se guarda en el repositorio). None si falla."""
    crudo = os.path.join(AUTO, cid + ".crudo.%(ext)s")
    try:
        _ytdlp(["-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/b[height<=720]/b",
                "--download-sections", rango, "--merge-output-format", "mp4", "-o", crudo, url], 300)
    except Bloqueado:
        raise
    except Exception as e:
        log("Clips: sin video para %s (%s): queda solo el audio" % (cid, str(e)[:120]))
        return None
    hecho = next(iter(glob.glob(os.path.join(AUTO, cid + ".crudo.*"))), None)
    if not hecho:
        return None
    final = os.path.join(AUTO, cid + ".mp4")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", hecho, "-vf", "scale=-2:'min(720,ih)'", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", str(C.get("video_crf", 28)), "-g", "15", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", final], check=True, stdin=subprocess.DEVNULL, timeout=300)
    except Exception as e:
        log("Clips: no pude recomprimir el video de %s (%s)" % (cid, str(e)[:120]))
        final = None
    for x in glob.glob(os.path.join(AUTO, cid + ".crudo.*")):
        os.remove(x)
    return final if final and os.path.exists(final) else None


TV_HORAS = (19, 23)        # 11/12 (dueño): de la TV solo los programas políticos de 19 a 23
TV_CAPTURAS = 6


def es_tv(f):
    return (f or {}).get("tipo") == "tv"


def en_horario_tv(meta):
    """El corte se subió durante o después del programa de 19 a 23 (los canales suben los segmentos en el momento
    o al rato): hora de subida entre las 19:00 y las 02:59 de Argentina."""
    ts = meta.get("release_timestamp") or meta.get("timestamp")
    if not ts:
        return False
    h = datetime.datetime.fromtimestamp(ts, ahora().tzinfo).hour
    return TV_HORAS[0] <= h <= 23 or h <= 2


def capturas(url, rango, cid, n=TV_CAPTURAS):
    """Cita de TV (solo audio): n capturas FIJAS de la pantalla del canal en ese mismo tramo, para que la imagen vaya
    cambiando mientras suena. Se baja un video chico solo para sacar los cuadros y se borra. [] si falla."""
    crudo = os.path.join(AUTO, cid + ".cap.%(ext)s")
    out = []
    try:
        _ytdlp(["-f", "bv*[height<=480][ext=mp4]/b[height<=480][ext=mp4]/bv*[height<=480]/b",
                "--download-sections", rango, "-o", crudo, url], 300)
        hecho = next(iter(glob.glob(os.path.join(AUTO, cid + ".cap.*"))), None)
        if hecho:
            dur = max(1.0, duracion(hecho))
            for i in range(n):
                jpg = os.path.join(AUTO, "%s-cap%d.jpg" % (cid, i + 1))
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % (dur * (i + 0.5) / n), "-i", hecho,
                                "-frames:v", "1", "-q:v", "3", jpg], check=True, stdin=subprocess.DEVNULL, timeout=60)
                if os.path.exists(jpg) and os.path.getsize(jpg) > 5000:
                    out.append(os.path.relpath(jpg, RAIZ))
    except Bloqueado:
        raise
    except Exception as e:
        log("Clips: sin capturas para %s (%s)" % (cid, str(e)[:120]))
    for x in glob.glob(os.path.join(AUTO, cid + ".cap.*")):
        os.remove(x)
    return out


def C_video(c):
    return bool((c.get("clips") or {}).get("video", True))


def limpiar_videos(horas=96):
    """Los videos pesan: se borran los de clips ya usados o vencidos (el audio y la transcripción quedan)."""
    ind, n = catalogo(), 0
    for k, v in ind.items():
        ruta = os.path.join(RAIZ, v.get("video") or "")
        if v.get("video") and os.path.exists(ruta) and (v.get("usado") or edad_horas(v) > horas):
            os.remove(ruta); v["video"] = ""; n += 1
    if n:
        _guardar(ind)
    return n


# ---------------------------------------------------------------------------
# TRAMOS: la idea entera, partida SOLO donde el que habla hace una pausa o termina una oración
# ---------------------------------------------------------------------------
def rango_tramos(valor):
    """"T2" → (2, 2); "T1-T3" / "1 a 3" → (1, 3); lo que no se entiende → None. Un rango suena de corrido (10/12, dueño:
    la cita no se interrumpe cada dos frases)."""
    n = [int(x) for x in re.findall(r"\d+", str(valor or ""))][:2]
    if not n:
        return None
    a, z = n[0], n[-1]
    return (a, z) if 0 < a <= z else None


def tramos(cid, maximo=8.5, minimo=2.5):
    """[{n, a, z, dur, texto}] que cubren el clip completo. Cada tramo termina en un final de oración (o, si no hay,
    en la pausa más larga) y dura como mucho ~'maximo' s, así entre tramo y tramo entra la respuesta sin cortar ninguna
    frase. Se calculan una sola vez y quedan en el catálogo."""
    ind = catalogo()
    cl = ind.get(cid) or {}
    if cl.get("tramos") and cl.get("_tramos_max") == maximo:
        return cl["tramos"]
    pal = palabras_de(cid)
    if not pal:
        return []
    ind = catalogo()                                 # palabras_de() pudo guardar el catálogo: se relee
    cl = ind.get(cid) or {}
    fin_txt = lambda w: w.rstrip().endswith((".", "?", "!", "…"))
    out, ini = [], 0
    while ini < len(pal):
        a = pal[ini][1]
        if pal[-1][2] - a <= maximo + 1.5:          # lo que queda entra entero
            fin = len(pal) - 1
        else:
            cands = []
            for j in range(ini, len(pal) - 1):
                d = pal[j][2] - a
                if d > maximo:
                    break
                if d < minimo:
                    continue
                pausa = pal[j + 1][1] - pal[j][2]
                peso = (3 if fin_txt(pal[j][0]) else 0) + (2 if pausa > 0.45 else 1 if pausa > 0.25 else 0) + \
                       (1 if pal[j][0].rstrip().endswith((",", ";", ":")) else 0)
                if peso:
                    cands.append((peso, d, j))
            if cands:
                fin = max(cands)[2]                  # el mejor corte (oración > pausa larga > coma), y entre iguales el más largo
            else:                                    # nadie hace pausa: se corta en la última palabra antes del máximo
                fin = max(ini, next((j - 1 for j in range(ini, len(pal)) if pal[j][2] - a > maximo), len(pal) - 1))
        z = pal[fin][2]
        out.append({"n": len(out) + 1, "a": round(max(0.0, a - 0.12), 3), "z": round(z + 0.2, 3),
                    "dur": round(z + 0.2 - max(0.0, a - 0.12), 2), "texto": " ".join(w for w, _, _ in pal[ini:fin + 1])})
        ini = fin + 1
    cl["tramos"], cl["_tramos_max"] = out, maximo
    ind[cid] = cl
    _guardar(ind)
    return out



# ---------------------------------------------------------------- consultas a YouTube por la API oficial (13/12)
# YouTube frenó las descargas desde la notebook 5 veces en dos días: cada pasada abría con yt-dlp la lista de ~25 canales
# y, uno por uno, cada video nuevo, incluidos los directos que todavía no empezaron (127 veces en el registro). La lista y el
# filtro (¿está al aire?, ¿es viejo?, ¿fuera del horario de TV?) ahora se le preguntan a la YouTube Data API: es la vía
# oficial, cuesta 1 consulta por canal y no dispara el freno. yt-dlp queda solo para los videos que pasan el filtro.
# Sin YOUTUBE_API_KEY, o en las fuentes por búsqueda, todo sigue como antes.
YTAPI = "https://www.googleapis.com/youtube/v3/"


def _api_key():
    return (os.environ.get("YOUTUBE_API_KEY") or "").strip()


def _api(recurso, **p):
    import requests
    r = requests.get(YTAPI + recurso, params=dict(p, key=_api_key()), timeout=30)
    r.raise_for_status()
    return r.json()


def _canal_de_url(url):
    m = re.search(r"youtube\.com/(?:channel/(UC[\w-]{20,})|(@[\w.\-]+))", url or "")
    if not m:
        return None                     # fuente por búsqueda: sigue con yt-dlp
    if m.group(1):
        return m.group(1)
    from fx import biblioteca           # resuelve el @usuario una sola vez y lo guarda
    return biblioteca._id_de(m.group(2)) or None


def _api_listar(f, cuantos):
    """Ids de los últimos videos del canal (subidos y directos), con 1 consulta. None si no se puede usar la API."""
    if not _api_key():
        return None
    cid = _canal_de_url(f.get("url"))
    if not cid:
        return None
    j = _api("playlistItems", part="contentDetails", playlistId="UU" + cid[2:], maxResults=min(50, int(cuantos)))
    return [it["contentDetails"]["videoId"] for it in j.get("items", []) if it.get("contentDetails", {}).get("videoId")]


def _ts(iso8601):
    try:
        return datetime.datetime.fromisoformat(str(iso8601).replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0


def _dur_iso(x):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", x or "")
    return sum(int(v or 0) * k for v, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


API_META = {}


def _api_filtro(ids, f, C):
    """{id: 'ok' | 'esperar' | 'descartar'} para hasta 50 videos, con 1 consulta.
    esperar = al aire o programado (no se marca visto y NO se vuelve a abrir con yt-dlp hasta que termine)."""
    out = {}
    if not ids or not _api_key():
        return out
    j = _api("videos", part="snippet,contentDetails,liveStreamingDetails", id=",".join(ids[:50]))
    for v in j.get("items", []):
        sn0, ls0 = v.get("snippet") or {}, v.get("liveStreamingDetails") or {}
        # 15/12: los datos del video salen de la API oficial; ya no hace falta abrirlo con yt-dlp (un pedido menos a YouTube)
        API_META[v["id"]] = {"id": v["id"], "title": sn0.get("title", ""), "channel_id": sn0.get("channelId"),
                             "timestamp": _ts(ls0.get("actualStartTime") or sn0.get("publishedAt")),
                             "duration": _dur_iso((v.get("contentDetails") or {}).get("duration")),
                             "live_status": "was_live" if ls0 else "not_live", "_api": True}
        sn, ls = v.get("snippet") or {}, v.get("liveStreamingDetails") or {}
        if sn.get("liveBroadcastContent") in ("live", "upcoming") or (ls and not ls.get("actualEndTime")):
            out[v["id"]] = "esperar"; continue
        ts = _ts(ls.get("actualStartTime") or sn.get("publishedAt"))
        if ts and time.time() - ts > float(C.get("horas", 48)) * 3600:
            out[v["id"]] = "descartar"; continue
        if es_tv(f) and not f.get("sin_horario_tv") and ts and not en_horario_tv({"timestamp": ts}):
            out[v["id"]] = "descartar"; continue
        if _dur_iso((v.get("contentDetails") or {}).get("duration")) > 7 * 3600:
            out[v["id"]] = "descartar"; continue
        out[v["id"]] = "ok"
    return out


def limpiar_huerfanos():
    """15/12 (dueño: el repo pasó 1 GB): videos de clips que quedaron sin catálogo (bajadas cortadas, clips descartados)
    se borran; antes se acumulaban (había 68, 118 MB)."""
    ind = catalogo()
    usados = {os.path.normpath(os.path.join(RAIZ, v[k])) for v in ind.values() for k in ("video", "archivo") if v.get(k)}
    n = 0
    for f in os.listdir(AUTO):
        p = os.path.normpath(os.path.join(AUTO, f))
        if f.endswith((".mp4", ".mp3", ".m4a", ".webm", ".part")) and p not in usados:
            try:
                os.remove(p); n += 1
            except OSError:
                pass
    if n:
        log("Clips: %d videos sin catálogo borrados" % n)


def limpiar_viejos(dias=4):
    """15/12 (dueño: el repo pasó 1 GB): el audio y el video de los clips de más de 'dias' se borran (el texto, los tiempos
    de cada palabra y los datos quedan en el catálogo). Se salvan los que están en datos/prioridad.json o en una escaleta
    de la sala. Lo viejo que haga falta para el archivo se vuelve a bajar."""
    import glob
    ind = catalogo()
    lim = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=dias)).isoformat()
    try:
        salvar = set(json.load(open(os.path.join(RAIZ, "datos", "prioridad.json"), encoding="utf-8")).get("clips", []))
    except Exception:
        salvar = set()
    for f in glob.glob(os.path.join(RAIZ, "datos", "sala", "*.json")):
        try:
            salvar |= set(re.findall(r"clip-[a-z0-9\-]+", open(f, encoding="utf-8").read()))
        except Exception:
            pass
    n, cambio = 0, False
    for cid, v in ind.items():
        if cid in salvar or (v.get("fecha") or "9") >= lim[:10]:
            continue
        for k in ("video", "archivo"):
            if v.get(k) and os.path.exists(os.path.join(RAIZ, v[k])):
                try:
                    os.remove(os.path.join(RAIZ, v[k])); n += 1
                except OSError:
                    pass
            if v.get(k):
                v[k + "_borrado"] = v.pop(k); cambio = True
    if cambio:
        _guardar(ind)
    if n:
        log("Clips: %d archivos de clips de más de %d días borrados (el texto queda)" % (n, dias))


def buscar_nuevos(c=None, maximo=1, presupuesto_seg=300):
    """Revisa los canales y deja listos hasta 'maximo' clips nuevos. Nunca rompe la producción si falla."""
    import time
    c = c or cfg()
    C = c.get("clips", {})
    if not C.get("activo") or not C.get("youtube_auto") or not os.environ.get("GEMINI_API_KEY"):
        return 0
    try:
        limpiar_videos(float(C.get("video_horas", 96)))
    except Exception as e:
        log("Clips: limpieza de videos no aplicada (%s)" % str(e)[:100])
    est = leer_estado()
    # El ayudante de la notebook (ayudante/ayudante.py) no toca datos/estado.json (lo escribe GitHub todo el tiempo):
    # lleva SU lista de videos revisados en un archivo propio (VL_VISTOS_LOCAL).
    local = os.environ.get("VL_VISTOS_LOCAL")
    if local:
        try:
            vistos = set(json.load(open(local, encoding="utf-8")))
        except Exception:
            vistos = set()
    else:
        vistos = set(est.get("clips_revisados", []))
    arch_re = (local + ".reintentos") if local else None
    try:
        reintentos = json.load(open(arch_re, encoding="utf-8")) if arch_re else dict(est.get("clips_reintentos") or {})
    except Exception:
        reintentos = {}
    tope = int(os.environ.get("VL_CLIPS_MAX") or max(maximo, 3))
    ind, nuevos, t0 = catalogo(), 0, time.time()
    fuentes = list(C.get("fuentes", []))
    import random
    random.shuffle(fuentes)
    fuentes.sort(key=lambda f: 0 if f.get("prioridad") else 1)   # 12/12: La Cornisa se revisa primero (no la deja afuera el tiempo)
    for f in fuentes:
        # se revisa todo lo que entra en el tiempo y se guardan TODOS los buenos (hasta 3): el ranking elige después el mejor
        if nuevos >= tope or time.time() - t0 > presupuesto_seg:
            break
        cuantos = 10 if es_tv(f) else 4       # los canales de TV suben muchos cortes por noche
        ids = None
        try:
            ids = _api_listar(f, cuantos)          # 13/12: por la API oficial (no cuenta para el freno de YouTube)
        except Exception as e:
            log("Clips: la API de YouTube no respondió para %s (%s): uso yt-dlp" % (f["nombre"], str(e)[:100]))
        if ids is None:
            try:
                lista = json.loads(_ytdlp(["--flat-playlist", "--playlist-end", str(cuantos), "-J", f["url"]], 90))
                ids = [e.get("id") for e in (lista.get("entries") or [])[:cuantos]]
            except Exception as e:
                log("Clips: no pude leer %s (%s)" % (f["nombre"], str(e)[:120])); continue
        ids = [x for x in ids[:cuantos] if x and x not in vistos]
        try:
            filtro = _api_filtro(ids, f, C)
        except Exception as e:
            filtro = {}
            log("Clips: sin filtro de la API para %s (%s)" % (f["nombre"], str(e)[:100]))
        for vid in ids:
            if filtro.get(vid) == "esperar":
                continue                      # al aire o programado: ni se abre (antes se consultaba en cada pasada)
            if filtro.get(vid) == "descartar":
                vistos.add(vid); continue     # viejo, fuera del horario de TV o demasiado largo: ya se sabe sin abrirlo
            url = "https://www.youtube.com/watch?v=" + vid
            try:
                meta = API_META.get(vid) or json.loads(_ytdlp(["-J", "--skip-download", url], 90))
                if meta.get("live_status") in ("is_live", "is_upcoming", "post_live"):
                    continue      # 12/12: al aire o procesándose: NO se da por visto, se revisa cuando el programa está completo
                vistos.add(vid)
                if f.get("solo_canales") and meta.get("channel_id") not in f["solo_canales"]:
                    continue      # fuente por búsqueda (un programa): solo el canal oficial, nunca resubidas de terceros
                fecha = meta.get("timestamp") or 0
                if fecha and (time.time() - fecha) > C.get("horas", 48) * 3600:
                    continue
                if es_tv(f) and not f.get("sin_horario_tv") and not en_horario_tv(meta):
                    continue      # de la TV solo los programas políticos de 19 a 23 (salvo un programa puntual, ej. La Cornisa)
                if (meta.get("duration") or 0) > 7 * 3600:
                    continue
                try:
                    if meta.get("_api"):    # 15/12: sin pedirle subtítulos a YouTube (eran 429 seguidos): Gemini lo mira
                        raise SinSubtitulos("datos por la API oficial")
                    segs = _subtitulos(meta)
                except SinSubtitulos as e:
                    log("Clips: %s sin subtítulos de YouTube (%s): los transcribe la IA mirando el video" % (vid, str(e)[:80]))
                    try:
                        segs = _subtitulos_ia(url, meta, c)
                    except Exception as e2:
                        log("Clips: %s la IA tampoco pudo transcribir (%s)" % (vid, str(e2)[:120]))
                        segs = []
                if len(segs) < 5:
                    continue
                try:     # the full transcript stays 3 days: what the other side said about each topic
                    from . import temario
                    temario.guardar_transcripcion(f["nombre"], f.get("bando", "afin"), "yt-" + re.sub(r"[^a-z0-9]+", "-", f["nombre"].lower())[:24],
                                                  [(float(x[0]), float(x[1]) if len(x) > 2 else float(x[0]) + 4, str(x[-1])) for x in segs])
                except Exception as e:
                    log("Transcripción no guardada: %s" % str(e)[:100])
                elecs = _elegir_varios(meta, f, segs, c, float(C.get("nota_minima_radio", 7)), int(C.get("clips_por_video", 3)))
                for k_el, elec in enumerate(elecs):
                    a, b = float(elec["inicio"]), float(elec["fin"])
                    if not (5 <= b - a <= 65):     # 11/12 (dueño): la idea se deja terminar; el guion se arma según lo que dure
                        continue
                    cid = "clip-" + slug(f["nombre"], 14) + "-" + vid[:8] + ("-%d" % k_el if k_el else "")
                    if cid in ind:
                        continue                  # ya está en el catálogo (quizás ya usado): nunca se vuelve a cargar
                    os.makedirs(AUTO, exist_ok=True)
                    destino = os.path.join(AUTO, cid + ".%(ext)s")
                    rango = "*%.1f-%.1f" % (max(0, a - 0.3), b + 0.6)
                    mp3 = os.path.join(AUTO, cid + ".mp3")
                    video = bajar_video(url, rango, cid, f, C) if con_video(f, C) else None
                    if con_video(f, C) and not video:
                        # 14/12 (dueño): el formato nuevo es SIEMPRE audio y video (se ve a la persona diciéndolo). Si el video no
                        # bajó, no se guarda solo el audio: se reintenta en las próximas pasadas (hasta 3) y después se descarta.
                        reintentos[vid] = reintentos.get(vid, 0) + 1
                        if reintentos[vid] < 3:
                            vistos.discard(vid)
                            log("Clips: %s sin video esta vez (intento %d de 3): no se guarda solo el audio, se reintenta" % (vid, reintentos[vid]))
                        else:
                            log("Clips: %s descartado: el video no bajó en 3 intentos (solo audio no sirve)" % vid)
                        continue
                    if video:    # el audio sale del MISMO archivo: video, audio y subtítulos comparten la línea de tiempo
                        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-b:a", "128k", mp3],
                                       check=True, stdin=subprocess.DEVNULL, timeout=120)
                    else:
                        _ytdlp(["-f", "bestaudio", "--download-sections", rango, "-x", "--audio-format", "mp3", "-o", destino, url], 240)
                    if not os.path.exists(mp3):
                        continue
                    caps = capturas(url, rango, cid) if (es_tv(f) and not video) else []
                    try:
                        texto = transcribir(mp3, c) or elec.get("texto", "")
                    except Exception:
                        texto = elec.get("texto", "")
                    ind[cid] = {"archivo": os.path.relpath(mp3, RAIZ), "quien": (elec.get("quien") or "").strip(),
                                "entrevistador": (elec.get("entrevistador") or "").strip(),
                                "canal": (("%s, %s" % (elec["programa"].strip(), f["nombre"])) if (elec.get("programa") or "").strip() else f["nombre"]),
                                "fuente": f["nombre"], "tipo_fuente": f.get("tipo", ""), "capturas": caps, "yt_id": vid,
                                "bando": f.get("bando", "afin"), "titulo": meta.get("title", ""),
                                "url": url + "&t=%d" % int(a), "texto": texto, "tema": elec.get("tema", ""), "tipo": (elec.get("tipo") or "").strip().lower(), "nota": elec.get("nota"), "linea": elec.get("linea"), "cruce": elec.get("cruce"),
                                "dur": round(duracion(mp3), 1), "fecha": iso(), "licencia": f.get("licencia", ""),
                                "video": os.path.relpath(video, RAIZ) if video else "",
                                "emitido": iso(datetime.datetime.fromtimestamp(fecha, ahora().tzinfo)) if fecha else iso()}
                    _guardar(ind)
                    nuevos += 1
                    log("Clip nuevo: %s · %s: \"%s\"" % (f["nombre"], ind[cid]["quien"] or "—", texto[:90]))
                    if time.time() - t0 > presupuesto_seg:
                        break
            except Bloqueado:
                log("Clips: YouTube pide verificación 'no soy un robot' a este servidor; no se intenta esquivar. "
                    "Usá la carpeta clips/ para subir audios.")
                if local:
                    json.dump(sorted(vistos)[-2000:], open(local, "w", encoding="utf-8"))
                    raise
                est["clips_bloqueado"] = iso()
                guardar_estado(est)
                return nuevos
            except Exception as ex:
                if re.search(r"live event will begin|Premieres in|is not available yet|will begin in", str(ex), re.I):
                    # 12/12: un vivo o un estreno que todavía no empezó NO se da por visto (antes se perdía el programa entero)
                    log("Clips: %s todavía no empezó: se reintenta en la próxima pasada" % vid)
                    continue
                if isinstance(ex, ValueError) and "Expecting value" in str(ex):
                    # YouTube respondió vacío (corte momentáneo): se reintenta hasta 3 pasadas antes de darlo por perdido
                    reintentos[vid] = reintentos.get(vid, 0) + 1
                    if reintentos[vid] < 3:
                        log("Clips: %s respondió vacío (intento %d de 3): se reintenta" % (vid, reintentos[vid]))
                        continue
                vistos.add(vid)
                log("Clips: %s falló (%s)" % (vid, str(ex)[:150]))
    reintentos = {k: n for k, n in list(reintentos.items())[-300:] if k not in vistos}
    if local:
        json.dump(sorted(vistos)[-2000:], open(local, "w", encoding="utf-8"))
        try:
            json.dump(reintentos, open(arch_re, "w", encoding="utf-8"))
        except Exception:
            pass
        return nuevos
    est["clips_revisados"] = list(vistos)[-500:]
    est["clips_reintentos"] = reintentos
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
        src = os.path.join(CARPETA, f)
        video = ""
        if f.lower().endswith((".mp4", ".webm")) and C_video(c):        # un video propio: se guarda también la imagen
            vf = os.path.join(AUTO, cid + ".mp4")
            try:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", "30", "-vf", "scale=-2:'min(720,ih)'", "-c:v", "libx264",
                                "-preset", "veryfast", "-crf", "28", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", vf],
                               check=True, stdin=subprocess.DEVNULL, timeout=300)
                video, src = os.path.relpath(vf, RAIZ), vf
            except Exception as e:
                log("Clip propio %s: sin video (%s)" % (f, str(e)[:100]))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", "30", "-vn", "-ac", "1", mp3], check=True)
        try:
            texto = transcribir(mp3, c)
        except Exception as e:
            log("No pude transcribir %s: %s" % (f, e)); continue
        quien = " ".join(w.capitalize() for w in base.split("-")[:2])
        ind[cid] = {"archivo": os.path.relpath(mp3, RAIZ), "quien": quien, "canal": "", "bando": "",
                    "titulo": f, "url": "", "texto": texto, "tema": "", "dur": round(duracion(mp3), 1), "fecha": iso(),
                    "video": video}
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
    lin = ["CLIPS DE AUDIO REALES DISPONIBLES (para el ángulo 'clip'; se escucha la voz real).",
           "Están ORDENADOS del MEJOR al peor (ranking por nota y frescura, de todos los programas): si usás un clip, usá el #1; "
           "otro solo si tiene que ver DIRECTO con la noticia y su puntaje está a 1 punto o menos del #1. "
           "Si el clip es de AYER, decilo así ('ayer en <programa>…'), nunca como si fuera de hoy."]
    for i, (k, v) in enumerate(disp.items()):
        h = edad_horas(v)
        cuando = "hoy" if h < 20 and fecha_emision(v) == fecha_emision({"fecha": iso()}) else ("ayer" if h < 48 else "hace días")
        lin.append('#%d [puntaje %.1f · nota %s · %s %s] %s · %s%s (%.0f s, %d parte%s): "%s"' % (i + 1, puntaje(v), v.get("nota") or "—", cuando, fecha_emision(v), k,
                                                   (v["quien"] + " en ") if v.get("quien") else "lo que se dijo en ",
                                                   v.get("canal") or "un audio", v.get("dur", 0), partes(v),
                                                   "s" if partes(v) > 1 else "", v["texto"][:900]))
    lin.append("Si el clip tiene 1 parte: un bloque {\"visual\": \"clip\", \"clip\": \"<id>\", \"voz\": \"\"}. Si tiene 2 o más partes, "
               "usalas TODAS en orden ({\"visual\": \"clip\", \"clip\": \"<id>\", \"parte\": 1}, después \"parte\": 2, etc.) y entre cada una "
               "un bloque tuyo corto que frena y rebate (sello 'ALTO AHÍ', 'PAUSA', 'ESPERÁ'): el audio no se recorta, se intercala. Antes, un bloque que lo "
               "presente ('¿Escuchaste lo que dijo X en Y? Escuchá.'); después, la respuesta irónica con datos. Si 'quien' está vacío, "
               "NO le atribuyas la frase a una persona: decí 'mirá lo que se dijo en <canal>'.")
    return "\n".join(lin)


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "buscar"
    c = cfg()
    if a == "buscar":
        if os.environ.get("VL_VISTOS_LOCAL"):
            # en la notebook, PRIMERO lo prioritario: ponerle video a las citas de radio que grabó GitHub
            from . import radio_video
            try:
                radio_video.completar(c)
            except Exception as e:
                if type(e).__name__ == "Bloqueado":   # (como __main__, la clase de vl.clips es otra: se compara el nombre)
                    raise
                log("Radio con video: falló la pasada (%s)" % str(e)[:200])
        # 15/12: hasta 6 por pasada (cada programa largo ahora da varias ideas; con 2 se cortaba enseguida)
        print(propios(c), buscar_nuevos(c, maximo=int(os.environ.get("VL_CLIPS_MAX_PASADA") or 6), presupuesto_seg=int(os.environ.get("VL_CLIPS_SEG") or 900)))
        try:
            limpiar_viejos()
            limpiar_huerfanos()
        except Exception as e:
            log("Clips: no pude limpiar huérfanos (%s)" % str(e)[:120])
        if os.environ.get("VL_VISTOS_LOCAL"):
            # 14/12 (dueño): los memes aprobados se cortan (solo sus segundos, audio y video) y quedan listos para el episodio
            try:
                from fx import archivo
                print("MEMES_ARCHIVOS=" + json.dumps(archivo.cortar_memes(c)))
            except Exception as e:
                if type(e).__name__ == "Bloqueado":
                    raise
                log("Memes: no pude cortar (%s)" % str(e)[:200])
    elif a == "rendimiento":
        print(rendimiento(c))
    elif a == "radio-video":
        from . import radio_video
        print(radio_video.completar(c))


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
        _guardar(ind)
    return pal
