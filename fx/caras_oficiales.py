# -*- coding: utf-8 -*-
"""
CARAS OFICIALES · muchas fotos reales de cada político, con distintos gestos, sacadas de SUS PROPIOS canales
============================================================================================================
11/12 (dueño): "son pocas las de Milei o de Kicillof; sacarlas de canales oficiales con diferentes emociones".
Commons tiene pocas fotos de cada uno. Los canales oficiales tienen horas de video de cada persona hablando, enojada,
riéndose, señalando… De ahí se sacan cuadros: es la regla del dueño "fotos libres o cuadros de sus propios videos".

Lo corre el AYUDANTE de la PC (YouTube no deja bajar videos desde GitHub):
  buscar  → de cada canal, los videos nuevos: baja hasta 10 minutos en 720p (sin audio), saca un cuadro cada 2 s,
            detecta caras grandes y nítidas, descarta las repetidas, y la IA dice de quién es cada cara (comparando con
            una foto de referencia) y qué gesto tiene. Las buenas quedan en la carpeta de revisión de la PC:
            F:\\NexSal\\Reels\\CARAS_PARA_REVISAR\\<persona>\\<persona>-<gesto>-....jpg  (+ .mp4: los 3 s de video
            alrededor de esa cara, sin audio, uno por gesto)
  aplicar → cuando el dueño revisó (borró las malas) y existe LISTO.txt en esa carpeta, las que quedaron pasan a fotos/
            con su gesto en el nombre y el crédito del canal en fotos/creditos.json. Las borradas nunca vuelven.
Uso:  python -m fx.caras_oficiales buscar  <carpeta> [segundos]
      python -m fx.caras_oficiales aplicar <carpeta>      (imprime JSON con los archivos agregados a fotos/)
      python -m fx.caras_oficiales limpiar <carpeta>      (después de subir: borra de la carpeta lo que ya pasó)
"""
import os, re, sys, json, glob, time, shutil, hashlib, base64, subprocess, tempfile
from io import BytesIO
from vl.comun import RAIZ, cfg, log, slug

FOTOS = os.path.join(RAIZ, "fotos")
TOMAS_HD = os.path.join(RAIZ, "tomas_hd")      # tomas de video por persona: "persona__detalle.mp4" (fx/visual.py → video_hd)
SEG_TOMA = 3.0                                 # regla del dueño: nada más de 3 s
CRED_FOTOS = os.path.join(FOTOS, "creditos.json")
GESTOS = ["sonriendo", "riendo", "festejando", "saludando", "hablando", "serio", "enojado", "gritando", "pensativo",
          "sorprendido", "preocupado", "senalando", "arenga", "triste"]
OFICIALISMO = ["javier-milei", "karina-milei", "pettovello", "caputo", "adorni", "bullrich", "sturzenegger"]
CANALES = [
    {"nombre": "Oficina del Presidente", "url": "https://www.youtube.com/@OPRArg/videos", "personas": OFICIALISMO},
    {"nombre": "Casa Rosada", "url": "https://www.youtube.com/@casarosada/videos", "personas": OFICIALISMO},
    {"nombre": "Axel Kicillof", "url": "https://www.youtube.com/@AxelKicillofok/videos", "personas": ["kicillof"]},
    {"nombre": "Gobierno de la Provincia de Buenos Aires", "url": "https://www.youtube.com/@BAProvincia/videos", "personas": ["kicillof"]},
    {"nombre": "Cristina Kirchner", "url": "https://www.youtube.com/@CFKArgentina/videos", "personas": ["cristina-kirchner"]},
    # 11/12 (dueño: "una base de caras mayor"): canales oficiales del Congreso. Hay decenas de políticos por video; las
    # personas que se buscan salen del TÍTULO del video ("SENADORA PATRICIA BULLRICH - …") o, si no nombra a nadie, de la
    # lista de los que más aparecen en las noticias. Senado sube un video por senador: ideal para caras de frente.
    {"nombre": "Senado de la Nación", "url": "https://www.youtube.com/@SenadoTVArgentina/videos", "personas": "titulo"},
    {"nombre": "Cámara de Diputados", "url": "https://www.youtube.com/@diputados.argentina/videos", "personas": "titulo"},
]
# los que más aparecen en las noticias (para los videos del Congreso que no nombran a nadie en el título)
FRECUENTES = ["javier-milei", "karina-milei", "bullrich", "kicillof", "cristina-kirchner", "massa", "martin-menem", "villarruel",
              "caputo", "adorni", "mayans", "german-martinez", "espert", "santilli", "maximo-kirchner", "bregman"]
from vl import pais as _pais
_pais.aplicar(globals(), "caras_oficiales")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)
POR_GESTO = 2          # por persona, gesto y video (así un video no llena la carpeta de la misma cara)
MIN_ANCHO, MIN_ALTO = 400, 500   # 11/12 (dueño): recortes de ~300 px se veían borrosos a pantalla completa
CANDIDATAS = 24        # caras por video que mira la IA (en una sola consulta)

PEDIDO = """Sos el control de identidad de un canal de noticias. Primero van las FOTOS DE REFERENCIA (con su nombre).
Después, %d CARAS numeradas sacadas de un video del canal "%s".
Para CADA cara decí quién es comparándola con las referencias (o "otro" si no es ninguna o dudás), el gesto principal
(una palabra de: %s) y si SIRVE como foto para un video: nítida, de frente o tres cuartos, con los ojos visibles y sin
nada que TAPE la cara (un zócalo, un cartel o una mano encima). Hablando, gesticulando o con la boca abierta SIRVE:
justamente buscamos gestos. Logos chicos o textos lejos de la cara no importan (después se recorta).
Ante la mínima duda sobre la identidad, "otro". Devolvé SOLO JSON:
{"caras": [{"i": <número>, "quien": "<clave de la referencia u otro>", "gesto": "<palabra>", "sirve": true|false}]}"""


# ---------------------------------------------------------------- utilidades
def _leer(ruta, defecto):
    try:
        return json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return defecto


def _guardar(ruta, d):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _canales():
    return ((cfg().get("fx") or {}).get("caras_oficiales") or {}).get("canales") or CANALES


def _dhash(img):
    import cv2
    g = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (9, 8))
    return sum(1 << i for i, v in enumerate((g[:, 1:] > g[:, :-1]).flatten()) if v)


def _jpg(img, lado=None, calidad=90):
    import cv2
    if lado:
        h, w = img.shape[:2]
        e = lado / float(max(h, w))
        if e < 1:
            img = cv2.resize(img, (int(w * e), int(h * e)), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, calidad])[1].tobytes()


def _referencia(clave):
    """La mejor foto propia de la persona (para que la IA compare). None si no hay."""
    from vl import imagenes
    cat = imagenes.catalogo()
    ops = [k for k in imagenes._fotos_de(clave, cat) if cat[k].get("tipo") != "recorte"]
    for k in sorted(ops, key=lambda k: ("auto-" in k, k)):
        ruta = os.path.join(RAIZ, cat[k].get("archivo", ""))
        if os.path.exists(ruta):
            from PIL import Image
            im = Image.open(ruta).convert("RGB"); im.thumbnail((384, 384))
            buf = BytesIO(); im.save(buf, "JPEG", quality=82)
            return base64.b64encode(buf.getvalue()).decode()
    return None


# ---------------------------------------------------------------- buscar
def _videos(canal, n=8):
    from vl.clips import _ytdlp
    n = max(n, 8)
    out = _ytdlp(["--flat-playlist", "--playlist-end", str(n), "-J", canal["url"]], 120)
    j = json.loads(out or "{}")
    return [(e["id"], e.get("title", "")) for e in (j.get("entries") or []) if e.get("id")]


def _caras_del_video(ruta):
    """Cuadro cada 2 s; de cada uno la cara más grande si es grande y nítida. Devuelve [(t, recorte_4x5, miniatura)].
    11/12: los cuadros los saca ffmpeg de una (antes se decodificaba todo el video: 14 minutos por documental), y se aceptan
    caras desde el 9 % del alto (en los actos la cámara está más lejos que en un estudio de radio)."""
    import cv2
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    tmp = tempfile.mkdtemp()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta, "-vf", "fps=1/2", "-q:v", "3", os.path.join(tmp, "f_%05d.jpg")],
                   timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out, hashes = [], []
    for i, fn in enumerate(sorted(glob.glob(os.path.join(tmp, "f_*.jpg")))):
        fr = cv2.imread(fn)
        n = (i + 1) * 2
        if fr is None:
            continue
        H, W = fr.shape[:2]
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        fs = det.detectMultiScale(g, 1.1, 6, minSize=(int(0.11 * H), int(0.11 * H)))
        if not len(fs):
            continue
        x, y, w, h = max(fs, key=lambda f: f[2] * f[3])
        if cv2.Laplacian(g[y:y + h, x:x + w], cv2.CV_64F).var() < 60:
            continue                                   # borrosa
        ancho = int(w * 2.6); alto = int(ancho * 1.25)
        if alto > H:                                   # primer plano muy cerrado: el recorte 4:5 entra justo en el alto
            alto, ancho = H, int(H / 1.25)
        cx, cy = x + w // 2, y + h // 2
        x0 = max(0, min(W - ancho, cx - ancho // 2)); y0 = max(0, min(H - alto, cy - int(alto * 0.38)))
        rec = fr[y0:y0 + alto, x0:x0 + ancho]
        if rec.shape[1] < MIN_ANCHO or rec.shape[0] < MIN_ALTO:
            continue
        hsh = _dhash(fr[y:y + h, x:x + w])
        if any(bin(hsh ^ o).count("1") <= 6 for o in hashes):
            continue                                   # casi igual a otra ya elegida
        hashes.append(hsh)
        out.append((n, rec, fr[y:y + h, x:x + w]))
    shutil.rmtree(tmp, ignore_errors=True)
    if len(out) > CANDIDATAS:                          # repartidas a lo largo del video
        paso = len(out) / float(CANDIDATAS)
        out = [out[int(i * paso)] for i in range(CANDIDATAS)]
    return out


def _toma(video, t, destino):
    """3 s de video (desde 1 s antes del cuadro elegido), 720p, SIN audio. Si falla no pasa nada: queda la foto."""
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % max(0, t - 1.0), "-t", str(SEG_TOMA), "-i", video, "-an",
                        "-vf", "scale=-2:720,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", destino], check=True, timeout=120,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        log("Caras oficiales: sin toma de video (%s)" % str(e)[:100])


def _clasificar(canal, caras, c):
    from fx import ia
    partes = []
    claves = []
    for k in canal["personas"]:
        ref = _referencia(k)
        if ref:
            partes += [{"text": "REFERENCIA %s:" % k}, {"inlineData": {"mimeType": "image/jpeg", "data": ref}}]
            claves.append(k)
    if not claves:
        return {}
    for i, (_, _, mini) in enumerate(caras):
        partes += [{"text": "CARA %d:" % i}, {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(_jpg(mini, 256, 85)).decode()}}]
    partes.append({"text": PEDIDO % (len(caras), canal["nombre"], ", ".join(GESTOS))})
    r, _ = ia.llamar(c, partes, tipo="rapido", temperatura=0.1, timeout=240, solo=ia.claves_estudio() or None)
    try:
        from collections import Counter
        cs = [x for x in (r if isinstance(r, list) else (r or {}).get("caras") or []) if isinstance(x, dict)]
        log("  IA: " + ", ".join("%s %d" % kv for kv in Counter(str(x.get("quien")) + ("" if x.get("sirve") else " (no sirve)")
                                                                for x in cs).most_common(6)) + " · referencias: " + ", ".join(claves))
    except Exception:
        pass
    out = {}
    lista = r if isinstance(r, list) else (r or {}).get("caras") or []     # a veces la IA devuelve la lista sola
    for x in lista:
        if not isinstance(x, dict):
            continue
        try:
            i = int(x.get("i"))
        except Exception:
            continue
        g = re.sub(r"[^a-z]", "", (x.get("gesto") or "").lower().replace("ñ", "n"))
        if x.get("sirve") and x.get("quien") in claves and 0 <= i < len(caras):
            out[i] = (x["quien"], g if g in GESTOS else "hablando")
    return out


def _opencv_sano():
    """En la PC del dueño quedó un OpenCV a medias (sin el detector de caras). Mejor avisar y no gastar descargas."""
    try:
        import cv2
        return hasattr(cv2, "CascadeClassifier") and os.path.exists(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    except Exception:
        return False


def _personas_de(canal, titulo):
    """Las personas que se buscan en un video: las fijas del canal o, en los del Congreso, las que nombra el título."""
    if canal.get("personas") != "titulo":
        return canal["personas"]
    from vl import imagenes
    nombradas = imagenes.personas_en(titulo or "")
    return (nombradas or FRECUENTES)[:8]


def buscar(destino, segundos=1200, por_canal=2, lista=8, minutos=10):
    """lista: cuántos videos recientes mira por canal (la tanda grande va más atrás) · minutos: cuánto de cada video baja.
    Cada pasada arranca por un canal distinto (antes la primera se comía todo el tiempo y los últimos canales no se miraban)."""
    from vl.clips import _ytdlp, Bloqueado
    if not _opencv_sano():
        log("Caras oficiales: falta el detector de caras de OpenCV en esta PC (el ayudante lo reinstala); no bajo videos")
        return 0
    c = cfg()
    fin = time.time() + segundos
    vistos = set(_leer(os.path.join(destino, "_vistos.json"), []))
    meta = _leer(os.path.join(destino, "_meta.json"), {})
    nuevas = 0
    canales = _canales()
    ronda = _leer(os.path.join(destino, "_ronda.json"), {}).get("proximo", 0) % max(1, len(canales))
    canales = canales[ronda:] + canales[:ronda]
    _guardar(os.path.join(destino, "_ronda.json"), {"proximo": ronda + 1})
    for canal in canales:
        if time.time() > fin:
            break
        try:
            vids = [v for v in _videos(canal, lista) if v[0] not in vistos][:por_canal]
        except Bloqueado:
            log("🛑 YouTube pidió verificación: no se esquiva; sigo en la próxima pasada"); raise
        except Exception as e:
            log("Caras oficiales: %s no disponible (%s)" % (canal["nombre"], str(e)[:150])); continue
        for vid, titulo in vids:
            if time.time() > fin:
                break
            tmp = tempfile.mkdtemp()
            hecho = False
            try:
                ruta = os.path.join(tmp, "v.mp4")
                _ytdlp(["-f", "bv*[height<=1080][ext=mp4]/b[height<=1080][ext=mp4]/b[height<=1080]", "--download-sections", "*0-%d" % (60 * minutos),
                        "-o", ruta, "https://www.youtube.com/watch?v=" + vid], 600)
                caras = _caras_del_video(ruta) if os.path.exists(ruta) else []
                elegidas = _clasificar(dict(canal, personas=_personas_de(canal, titulo)), caras, c) if caras else {}
                cuenta = {}
                for i, (quien, gesto) in elegidas.items():
                    if cuenta.get((quien, gesto), 0) >= POR_GESTO:
                        continue
                    cuenta[(quien, gesto)] = cuenta.get((quien, gesto), 0) + 1
                    t, rec, _ = caras[i]
                    nombre = "%s-%s-%s-%s-%d.jpg" % (quien, gesto, slug(canal["nombre"], 12), vid, t)
                    os.makedirs(os.path.join(destino, quien), exist_ok=True)
                    open(os.path.join(destino, quien, nombre), "wb").write(_jpg(rec, 1400, 92))
                    # 11/12 (dueño): además de la foto, los 3 s de VIDEO alrededor de ese momento, sin audio (una por gesto)
                    if cuenta[(quien, gesto)] == 1:
                        _toma(ruta, t, os.path.join(destino, quien, nombre[:-4] + ".mp4"))
                    meta[nombre] = {"quien": quien, "gesto": gesto, "credito": "Video: %s (YouTube)" % canal["nombre"],
                                    "url": "https://youtu.be/%s?t=%d" % (vid, t), "titulo": titulo[:120]}
                    nuevas += 1
                log("Caras oficiales: %s · %s → %d caras detectadas, %d confirmadas" % (canal["nombre"], titulo[:60], len(caras), len(elegidas)))
                hecho = True
            except Bloqueado:
                log("🛑 YouTube pidió verificación: no se esquiva; sigo en la próxima pasada"); raise
            except Exception as e:
                log("Caras oficiales: no pude procesar %s (%s)" % (vid, str(e)[:150]))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
                if hecho:                      # 11/12: un video que falló se vuelve a intentar en la próxima pasada
                    vistos.add(vid)
                _guardar(os.path.join(destino, "_vistos.json"), sorted(vistos))
                _guardar(os.path.join(destino, "_meta.json"), meta)
    log("Caras oficiales: %d caras nuevas para revisar" % nuevas)
    return nuevas


# ---------------------------------------------------------------- aplicar
def _nombre_final(archivo, quien, gesto):
    return "%s-%s-o%s" % (quien, gesto, hashlib.md5(archivo.encode()).hexdigest()[:6])


def aplicar(origen):
    """Si el dueño dejó LISTO.txt: las caras que quedan en la carpeta pasan a fotos/ (nombre fijo por archivo: se puede
    repetir sin duplicar). Devuelve la lista de archivos del repositorio que hay que subir."""
    if not os.path.exists(os.path.join(origen, "LISTO.txt")):
        return []
    meta = _leer(os.path.join(origen, "_meta.json"), {})
    cred = _leer(CRED_FOTOS, {})
    subir = []
    # las tomas de video que quedaron (el dueño borra las malas igual que las fotos) van a tomas_hd/
    ind_hd = _leer(os.path.join(TOMAS_HD, "indice.json"), {})
    for ruta in sorted(glob.glob(os.path.join(origen, "*", "*.mp4"))):
        f = os.path.basename(ruta)
        m = meta.get(f[:-4] + ".jpg") or {}
        quien = m.get("quien") or os.path.basename(os.path.dirname(ruta))
        gesto = m.get("gesto") or "hablando"
        nom = "%s__%s-o%s" % (quien, gesto, hashlib.md5(f.encode()).hexdigest()[:6])
        dest = os.path.join(TOMAS_HD, nom + ".mp4")
        os.makedirs(TOMAS_HD, exist_ok=True)
        if not os.path.exists(dest):
            shutil.copy(ruta, dest)
        ind_hd[nom] = {"credito": m.get("credito", ""), "fuente": m.get("url", ""), "gesto": gesto}
        subir.append(dest)
    if any(x.endswith(".mp4") for x in subir):
        _guardar(os.path.join(TOMAS_HD, "indice.json"), ind_hd)
        subir.append(os.path.join(TOMAS_HD, "indice.json"))
    for ruta in sorted(glob.glob(os.path.join(origen, "*", "*.jpg"))):
        f = os.path.basename(ruta)
        m = meta.get(f) or {}
        quien = m.get("quien") or os.path.basename(os.path.dirname(ruta))
        gesto = m.get("gesto") or "hablando"
        nom = _nombre_final(f, quien, gesto)
        dest = os.path.join(FOTOS, nom + ".jpg")
        if not os.path.exists(dest):
            shutil.copy(ruta, dest)
        cred[nom] = m.get("credito", "")
        subir.append(dest)
    if subir:
        _guardar(CRED_FOTOS, cred)
        subir.append(CRED_FOTOS)
    return subir


def limpiar(origen):
    """Ya subidas: se borran de la carpeta de revisión (quedan _vistos y _meta para no volver a bajarlas)."""
    meta = _leer(os.path.join(origen, "_meta.json"), {})
    for ruta in glob.glob(os.path.join(origen, "*", "*.jpg")) + glob.glob(os.path.join(origen, "*", "*.mp4")):
        os.remove(ruta)
        meta.pop(os.path.basename(ruta), None)
    for d in glob.glob(os.path.join(origen, "*")):
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
    _guardar(os.path.join(origen, "_meta.json"), meta)
    try:
        os.remove(os.path.join(origen, "LISTO.txt"))
    except OSError:
        pass


if __name__ == "__main__":
    accion, carpeta = sys.argv[1], sys.argv[2]
    if accion == "buscar":
        a = [int(x) for x in sys.argv[3:7]]          # segundos · videos por canal · videos recientes a mirar · minutos por video
        buscar(carpeta, *(a or [1200]))
    elif accion == "aplicar":
        print("ARCHIVOS=" + json.dumps(aplicar(carpeta)))
    elif accion == "limpiar":
        limpiar(carpeta)
