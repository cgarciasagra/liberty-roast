# -*- coding: utf-8 -*-
"""TOMAS DE VIDEO (b-roll): planos cortos de 4 segundos, SIN AUDIO, para que la imagen no quede quieta.

Solo fuentes que no generan reclamos de derechos:
  · Pexels: videos libres (temas y lugares: supermercado, billetes, Congreso, calle...)
  · Wikimedia Commons: videos con licencia libre (personas y actos oficiales)
  · Canales oficiales de YouTube que permiten reutilizar (Casa Rosada CC BY 2.5 AR / Casa Blanca, dominio público)
Nunca canales de TV: sus videos están registrados en Content ID y el reclamo se lleva la monetización.

NADA SE USA SIN TU OK. Cada tanda abre un Issue con las tomas numeradas (con vista previa animada). Respondés:
    si 1 3 4        → esas quedan aprobadas
    no 2            → esa se borra
    si todas        → todas aprobadas
Las que no marques quedan esperando y no se usan.

Uso:  python -m vl.tomas buscar   (baja candidatas nuevas y abre el Issue)
      python -m vl.tomas leer     (lee tus respuestas)
"""
import os, re, sys, json, base64, time, random, shutil, hashlib, subprocess, tempfile
import requests
from .comun import RAIZ, log, norm, slug, iso, cfg

TOMAS = os.path.join(RAIZ, "tomas")
INDICE = os.path.join(TOMAS, "indice.json")
FPS, SEG, W, H, COLS, FILAS = 12, 4.0, 640, 360, 6, 8      # 48 cuadros en una sola imagen (el motor los recorre)
UA = {"User-Agent": "VaraLibertaria/1.0 (tomas de video; https://github.com/cgarciasagra)"}

from .escenas import ESCENAS as TEMAS   # las mismas escenas que usan las fotos: cárcel, tribunal, góndola...
YOUTUBE = [   # canales oficiales con licencia que permite reutilizar
    {"nombre": "Casa Rosada", "url": "https://www.youtube.com/@casarosada/videos", "credito": "Video: Casa Rosada (CC BY 2.5 AR)"},
    # 11/12 (dueño): canal oficial de la Presidencia (actos, discursos, cadenas). Son videos propios de quienes aparecen
    # (Milei, Pettovello, Caputo...): entran por la regla "cuadros de sus propios videos"
    {"nombre": "Oficina del Presidente", "url": "https://www.youtube.com/@OPRArg/videos", "credito": "Video: Oficina del Presidente"},
]
EXTRA_COMMONS = ""   # palabra que ayuda a la búsqueda en Commons


def _conf():
    t = (cfg().get("tomas") or {})
    return {"temas": t.get("temas") or TEMAS, "youtube": t.get("youtube") or YOUTUBE,
            "por_tanda": int(t.get("por_tanda", 6)), "activo": t.get("activo", True)}


# ---------------------------------------------------------------- índice
def _todo():
    try:
        return json.load(open(INDICE, encoding="utf-8"))
    except Exception:
        return {}


def _guardar(ind):
    os.makedirs(TOMAS, exist_ok=True)
    json.dump(ind, open(INDICE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def catalogo():
    """Solo las tomas APROBADAS, con el formato del catálogo de imágenes (tipo 'toma')."""
    out = {}
    for k, v in _todo().items():
        if v.get("estado") == "aprobada" and os.path.exists(os.path.join(RAIZ, v.get("archivo", ""))):
            out[k] = dict(v, tipo="toma")
    return out


def para(texto, aprobadas=None):
    """Tomas aprobadas que tienen que ver con lo que se dice: primero las de las personas nombradas, después los temas."""
    from .imagenes import personas_en, menos_usada
    aprobadas = catalogo() if aprobadas is None else aprobadas
    t = norm(texto or "")
    quienes = personas_en(texto)
    out = []
    for q in quienes:
        ks = [k for k, v in aprobadas.items() if v.get("persona") == q]
        if ks:
            out.append(menos_usada(ks))
    for tema in _conf()["temas"]:
        if re.search(tema["patron"], t):
            ks = [k for k, v in aprobadas.items() if v.get("tema") == tema["clave"]]
            if ks:
                out.append(menos_usada(ks))
    return [k for k in dict.fromkeys(out) if k]


# ---------------------------------------------------------------- armado de la toma
def _ff(args, timeout=180):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True, timeout=timeout)


def _dur(ruta):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ruta],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except Exception:
        return 0.0


def _movimiento(ruta, desde):
    """Cuánto cambia la imagen (0 = foto quieta). Una toma sin movimiento no aporta nada."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(desde), "-t", str(SEG), "-i", ruta, "-an",
                        "-vf", "fps=4,scale=160:90,signalstats,metadata=mode=print:key=lavfi.signalstats.YDIF:file=-", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=120)
    v = [float(x) for x in re.findall(r"YDIF=([\d.]+)", r.stderr + r.stdout)]
    return sum(v[1:]) / max(1, len(v) - 1) if len(v) > 1 else 0.0


def _armar(origen, desde, nombre):
    """Convierte 4 s del video en una tira de 48 cuadros (sin audio) + vista previa animada para el Issue."""
    os.makedirs(os.path.join(TOMAS, "_previa"), exist_ok=True)
    tira = os.path.join(TOMAS, nombre + ".jpg")
    esc = "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (W, H, W, H)
    _ff(["-ss", "%.2f" % desde, "-t", str(SEG), "-i", origen, "-an", "-vf",
         "fps=%d,%s,tile=%dx%d" % (FPS, esc, COLS, FILAS), "-frames:v", "1", "-q:v", "4", tira])
    gif = os.path.join(TOMAS, "_previa", nombre + ".gif")
    _ff(["-ss", "%.2f" % desde, "-t", str(SEG), "-i", origen, "-an", "-vf",
         "fps=6,scale=320:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=80[p];[b][p]paletteuse", gif])
    mp4 = os.path.join(TOMAS, "_previa", nombre + ".mp4")
    try:
        _ff(["-ss", "%.2f" % desde, "-t", str(SEG), "-i", origen, "-an", "-vf", "scale=640:-2,fps=25",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4])
    except Exception:
        pass
    return tira, gif


def _bajar(url, destino, tope_mb=60):
    with requests.get(url, headers=UA, stream=True, timeout=120) as r:
        r.raise_for_status()
        n = 0
        with open(destino, "wb") as f:
            for ch in r.iter_content(1 << 20):
                n += len(ch)
                if n > tope_mb << 20:
                    raise RuntimeError("archivo demasiado grande")
                f.write(ch)
    return destino


def _cuadro_b64(origen, t):
    f = tempfile.mktemp(suffix=".jpg")
    try:
        _ff(["-ss", "%.2f" % t, "-i", origen, "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "5", f], 60)
        return base64.b64encode(open(f, "rb").read()).decode()
    finally:
        if os.path.exists(f):
            os.remove(f)


def _foto_referencia(persona):
    """Una foto conocida de la persona, para que la IA compare caras."""
    try:
        from . import imagenes
        cat = imagenes.catalogo()
        fs = [k for k in imagenes._fotos_de(persona, cat) if cat[k].get("tipo") != "recorte"] or imagenes._fotos_de(persona, cat)
        if not fs:
            from . import bancos
            from .fotos import PERSONAS
            nombre = next((n.split(" (")[0] for n, (k, _) in PERSONAS.items() if k == persona), persona.replace("-", " "))
            n = bancos.foto_persona(nombre)
            if n:
                cat = bancos.catalogo(); fs = [n]
        if fs:
            ruta = os.path.join(RAIZ, cat[fs[0]]["archivo"])
            return base64.b64encode(open(ruta, "rb").read()).decode()
    except Exception as e:
        log("Tomas: sin foto de referencia de %s (%s)" % (persona, str(e)[:80]))
    return None


def _verificar(origen, desdes, persona, tema):
    """LA TOMA TIENE QUE MOSTRAR LO QUE DICE. La IA (visión) mira 3 cuadros de cada tramo posible y confirma que la persona
    aparece CLARAMENTE y en primer plano (comparando con una foto conocida) o que la escena es la del tema. Devuelve el
    primer tramo que pasa, o None. Antes se aceptaba por el título del archivo y 8 de cada 10 tomas mostraban otra cosa."""
    from .portadas import _gemini_vision
    from .fotos import PERSONAS
    partes, etiquetas = [], []
    for i, d0 in enumerate(desdes[:3]):
        letra = "ABC"[i]
        etiquetas.append(letra)
        partes.append({"text": "Tramo %s:" % letra})
        for t in (d0 + 0.4, d0 + SEG / 2, d0 + SEG - 0.4):
            partes.append({"inline_data": {"mime_type": "image/jpeg", "data": _cuadro_b64(origen, t)}})
    if persona:
        nombre = next((n.split(" (")[0] for n, (k, _) in PERSONAS.items() if k == persona), persona.replace("-", " ").title())
        ref = _foto_referencia(persona)
        pre = [{"text": "Foto de referencia de %s:" % nombre}, {"inline_data": {"mime_type": "image/jpeg", "data": ref}}] if ref else []
        preg = ("¿En qué tramos aparece %s CLARAMENTE, de frente o de perfil, como figura principal (no de espaldas, no lejos, "
                "no tapado, no otra persona parecida)? Sé estricto: si dudás, no." % nombre)
    else:
        q = next((t["q"] for t in _conf()["temas"] if t["clave"] == tema), tema)
        pre = []
        preg = ("¿En qué tramos se ve CLARAMENTE una escena de '%s' (tema: %s), real y reconocible a primera vista, sin carteles "
                "ni texto encima? Sé estricto: si dudás, no." % (q, tema))
    partes = pre + partes + [{"text": preg + ' Respondé SOLO JSON: {"tramos_ok": ["A", ...]}'}]
    try:
        r = _gemini_vision(partes, cfg())
        ok = json.loads(re.search(r"\{.*\}", r, re.S).group(0)).get("tramos_ok", [])
    except Exception as e:
        log("Tomas: no pude verificar con la IA (%s); la dejo para otra vuelta" % str(e)[:100])
        return "error"
    for letra, d0 in zip(etiquetas, desdes):
        if letra in ok:
            return d0
    return None


def _nueva(ind, vistos, fuente_id, origen, desde, persona, tema, credito, pagina, titulo):
    if fuente_id in vistos:
        return None
    vistos.add(fuente_id)
    desdes = desde if isinstance(desde, (list, tuple)) else [desde]
    desdes = [d0 for d0 in desdes if _movimiento(origen, d0) >= 1.2]
    if not desdes:
        log("Tomas: %s descartada (casi sin movimiento)" % titulo[:60]); return None
    desde = _verificar(origen, desdes, persona, tema)
    if desde == "error":   # la IA no respondió: no se marca como vista, se reintenta en la próxima búsqueda
        vistos.discard(fuente_id); return None
    if desde is None:
        log("Tomas: %s descartada (no muestra %s)" % (titulo[:60], persona or tema)); return None
    nombre = "toma-" + slug(persona or tema or "video", 24) + "-" + hashlib.md5(fuente_id.encode()).hexdigest()[:8]
    if nombre in ind:
        return None
    tira, gif = _armar(origen, desde, nombre)
    ind[nombre] = {"archivo": os.path.relpath(tira, RAIZ), "previa": os.path.relpath(gif, RAIZ),
                   "previa_mp4": os.path.relpath(os.path.join(TOMAS, "_previa", nombre + ".mp4"), RAIZ), "cols": COLS,
                   "n": int(SEG * FPS), "fps": FPS, "persona": persona, "tema": tema, "credito": credito,
                   "pagina": pagina, "titulo": titulo[:120], "fuente_id": fuente_id, "estado": "pendiente", "creada": iso()}
    log("Toma candidata:", nombre, "·", titulo[:70])
    return nombre


# ---------------------------------------------------------------- fuentes
def _pexels(tema, ind, vistos, tmp):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key},
                     params={"query": tema["q"], "per_page": 15, "orientation": "landscape"}, timeout=60)
    r.raise_for_status()
    vids = r.json().get("videos", [])
    random.shuffle(vids)
    for v in vids:
        if "pexels:%s" % v["id"] in vistos or (v.get("duration") or 0) < SEG + 1:
            continue
        fs = sorted([f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and 600 <= (f.get("height") or 0) <= 1080],
                    key=lambda f: abs((f.get("height") or 0) - 720))
        if not fs:
            continue
        orig = _bajar(fs[0]["link"], os.path.join(tmp, "p%s.mp4" % v["id"]))
        desde = min(1.0, max(0.0, _dur(orig) - SEG - 0.2))
        autor = (v.get("user") or {}).get("name", "Pexels")
        n = _nueva(ind, vistos, "pexels:%s" % v["id"], orig, desde, None, tema["clave"], "Video: %s (Pexels)" % autor,
                   v.get("url", ""), "Pexels · " + tema["q"])
        if n:
            return n
    return None


def _commons(nombre, clave, ind, vistos, tmp, tema=None):
    """Videos libres de Wikimedia Commons: de una persona (el apellido tiene que estar en el título) o de un tema."""
    ape = None if tema else norm(nombre.split(" (")[0]).split()[-1]
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=60, params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 12,
        "gsrsearch": ('filetype:video %s' % nombre) if tema else ('filetype:video "%s"%s' % (nombre.split(" (")[0], EXTRA_COMMONS)),
        "prop": "videoinfo", "viprop": "url|size|extmetadata|derivatives"})
    pags = list(((r.json().get("query") or {}).get("pages") or {}).values())
    random.shuffle(pags)
    for p in pags:
        if ape and ape not in norm(p.get("title", "")):
            continue
        vi = (p.get("videoinfo") or [{}])[0]
        meta = vi.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        if not re.search(r"^(cc|public domain|pd)", lic, re.I) or re.search(r"\bnd\b|nc", lic, re.I):
            continue
        ders = sorted([d for d in vi.get("derivatives", []) if 360 <= (d.get("height") or 0) <= 1080],
                      key=lambda d: abs((d.get("height") or 0) - 720))
        src = ders[0]["src"] if ders else vi.get("url")
        if not src:
            continue
        fid = "commons:" + p["title"]
        if fid in vistos:
            continue
        try:
            orig = _bajar(src, os.path.join(tmp, "c%s.webm" % p.get("pageid")))
        except Exception as e:
            log("Tomas: Commons no bajó %s (%s)" % (p["title"][:50], str(e)[:80])); continue
        d = _dur(orig)
        if d < SEG + 1:
            continue
        autor = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()[:50] or "Wikimedia Commons"
        n = _nueva(ind, vistos, fid, orig, [max(0.5, min(d - SEG - 0.3, d * x)) for x in (0.15, 0.4, 0.65)], clave, tema, "Video: %s (%s)" % (autor, lic),
                   vi.get("descriptionurl", ""), p["title"])
        if n:
            return n
    return None


def _youtube(canal, nombre, clave, ind, vistos, tmp):
    from .clips import _ytdlp
    ape = norm(nombre.split(" (")[0]).split()[-1]
    lista = json.loads(_ytdlp(["--flat-playlist", "--playlist-end", "60", "-J", canal["url"]], 120))
    ents = [e for e in (lista.get("entries") or []) if ape in norm(e.get("title", "")) and "yt:" + str(e.get("id")) not in vistos]
    for e in ents[:1]:   # uno por persona: bajar un tramo de YouTube puede tardar varios minutos
        url = "https://www.youtube.com/watch?v=" + e["id"]
        dur = float(e.get("duration") or 600)
        a = max(20, dur * random.uniform(0.2, 0.45))
        dest = os.path.join(tmp, "y%s.%%(ext)s" % e["id"])
        _ytdlp(["-f", "bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]", "--download-sections",
                "*%d-%d" % (a, a + SEG + 3), "-o", dest, url], 150)
        orig = next((os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith("y" + e["id"])), None)
        if not orig:
            continue
        n = _nueva(ind, vistos, "yt:%s" % e["id"], orig, 1.0, clave, None, canal["credito"], url + "&t=%d" % int(a + 1),
                   "%s · %s" % (canal["nombre"], e.get("title", "")))
        if n:
            return n
    return None


# ---------------------------------------------------------------- búsqueda
def _protagonistas(maximo=6):
    """Las personas más nombradas en las noticias recientes que todavía tienen pocas tomas."""
    from .imagenes import personas_en
    from .fotos import PERSONAS
    try:
        nots = json.load(open(os.path.join(RAIZ, "datos", "noticias.json"), encoding="utf-8"))
        nots = (nots.get("items") or nots.get("noticias") or []) if isinstance(nots, dict) else nots
    except Exception:
        nots = []
    cuenta = {}
    for n in nots[:150]:
        for k in personas_en(" ".join(str(n.get(x, "")) for x in ("titulo", "resumen"))):
            cuenta[k] = cuenta.get(k, 0) + 1
    ind = _todo()
    tienen = {}
    for v in ind.values():
        if v.get("persona") and v.get("estado") in ("aprobada", "pendiente"):
            tienen[v["persona"]] = tienen.get(v["persona"], 0) + 1
    orden = sorted(cuenta, key=lambda k: -cuenta[k])
    orden += [k for _, (k, _) in list(PERSONAS.items())[:max(12, maximo)] if k not in orden]
    nombres = {k: n for n, (k, _) in PERSONAS.items()}
    return [(nombres[k], k) for k in orden if tienen.get(k, 0) < 4 and k in nombres][:maximo]


def lote(presupuesto=2700, maximo=45):
    """TANDA GRANDE para arrancar: muchas personas (2 tomas c/u) y todos los temas (2 c/u). No abre Issue: las vistas previas
    se revisan en la carpeta Tomas de la computadora; lo que se borra queda rechazado y lo que queda, aprobado."""
    return buscar(presupuesto, maximo=maximo, personas=25, por_persona=2, por_tema=2, issue=False)


def buscar(presupuesto=480, maximo=None, personas=6, por_persona=1, por_tema=1, issue=True):   # corto: mientras corre, las publicaciones esperan
    from .clips import Bloqueado
    C = _conf()
    if not C["activo"]:
        return []
    if maximo:
        C["por_tanda"] = maximo
    ind = _todo()
    vistos = {v.get("fuente_id") for v in ind.values()} | set(json.load(open(INDICE + ".vistos", encoding="utf-8")) if os.path.exists(INDICE + ".vistos") else [])
    nuevas, t0 = [], time.time()
    tmp = tempfile.mkdtemp()
    yt_ok = True
    # 1) personas de las noticias: Commons y canales oficiales
    for nombre, clave in [x for x in _protagonistas(personas) for _ in range(por_persona)]:
        if len(nuevas) >= C["por_tanda"] - (3 if issue else len(C["temas"])) or time.time() - t0 > presupuesto * 0.7:
            break
        n = None
        for canal in C["youtube"]:
            if n or not yt_ok or time.time() - t0 > presupuesto * 0.5:
                break
            try:
                n = _youtube(canal, nombre, clave, ind, vistos, tmp)
            except Bloqueado:
                yt_ok = False; log("Tomas: YouTube pide verificación a este servidor; sigo con Commons y Pexels.")
            except Exception as e:
                log("Tomas: %s en %s falló (%s)" % (nombre, canal["nombre"], str(e)[:120]))
        if not n:
            try:
                n = _commons(nombre, clave, ind, vistos, tmp)
            except Exception as e:
                log("Tomas: Commons %s falló (%s)" % (nombre, str(e)[:120]))
        if n:
            nuevas.append(n); _guardar(ind)
    # 2) temas: Pexels (los que tienen menos tomas primero)
    cuenta = {}
    for v in ind.values():
        if v.get("tema") and v.get("estado") in ("aprobada", "pendiente"):
            cuenta[v["tema"]] = cuenta.get(v["tema"], 0) + 1
    for tema in [t for t in sorted(C["temas"], key=lambda x: (cuenta.get(x["clave"], 0), random.random())) for _ in range(por_tema)]:
        if len(nuevas) >= C["por_tanda"] or time.time() - t0 > presupuesto:
            break
        n = None
        try:
            n = _pexels(tema, ind, vistos, tmp)
        except Exception as e:
            log("Tomas: Pexels %s falló (%s)" % (tema["clave"], str(e)[:120]))
        if not n:   # sin clave de Pexels (o sin resultado): videos libres de Wikimedia Commons sobre el tema
            try:
                n = _commons(tema["q"], None, ind, vistos, tmp, tema=tema["clave"])
            except Exception as e:
                log("Tomas: Commons %s falló (%s)" % (tema["clave"], str(e)[:120]))
        if n:
            nuevas.append(n); _guardar(ind)
    json.dump(sorted(x for x in vistos if x)[-3000:], open(INDICE + ".vistos", "w", encoding="utf-8"))
    _guardar(ind)
    shutil.rmtree(tmp, ignore_errors=True)
    if nuevas and issue:
        _pedir_ok(nuevas, ind)
    elif nuevas:
        from .comun import iso as _iso
        for n in nuevas:
            ind[n]["lote"] = _iso()[:10]
        _guardar(ind)
    log("Tomas: %d candidatas nuevas" % len(nuevas))
    return nuevas


# ---------------------------------------------------------------- aprobación
def _pedir_ok(nombres, ind):
    from . import github
    if not github.activo():
        log("Tomas: sin GitHub, quedan pendientes:", ", ".join(nombres)); return
    filas = []
    for i, n in enumerate(nombres, 1):
        v = ind[n]
        try:
            gif = github.subir_asset(os.path.join(RAIZ, v["previa"])).get("browser_download_url", "")
        except Exception as e:
            gif = ""; log("Tomas: no pude subir la vista previa de", n, str(e)[:100])
        v["numero"] = i
        de = v.get("persona") or v.get("tema") or ""
        filas.append("### %d · %s\n%s\n\n%s · [ver original](%s)\n" % (
            i, de.replace("-", " ").title(), ("![toma %d](%s)" % (i, gif)) if gif else "_(sin vista previa)_",
            v["credito"], v.get("pagina", "")))
    duenio = github.repo().split("/")[0]
    cuerpo = ("Tomas de video de 4 segundos, **sin audio**, para que las imágenes de los videos no queden quietas. "
              "Solo de fuentes libres u oficiales (no generan reclamos de derechos).\n\n" + "\n".join(filas) +
              "\n---\n📩 @%s · respondé con los números: **si 1 3 4** · **no 2** · o **si todas**. "
              "Las que no marques no se usan." % duenio)
    iss = github._req("POST", "/repos/%s/issues" % github.repo(), json={
        "title": "🎬 %d tomas de video para aprobar" % len(nombres), "body": cuerpo, "labels": ["tomas"], "assignees": [duenio]})
    for n in nombres:
        ind[n]["issue"] = iss["number"]
    _guardar(ind)


def _numeros(txt, palabra):
    m = re.search(r"\b%s\b\s*:?\s*((?:todas|todos|all)\b|[\d\s,y&and-]+)" % palabra, txt, re.I)
    if not m:
        return None
    g = m.group(1).lower()
    if re.match(r"todas|todos|all", g):
        return "todas"
    return {int(x) for x in re.findall(r"\d+", g)}


def _decision_carpeta(ind):
    """tomas/decision.json = {"aprobar": [...], "rechazar": [...]}: lo que quedó o se borró de la carpeta de revisión."""
    ruta = os.path.join(TOMAS, "decision.json")
    if not os.path.exists(ruta):
        return 0
    try:
        dec = json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return 0
    n = 0
    for k in dec.get("aprobar", []):
        if k in ind and ind[k].get("estado") == "pendiente":
            ind[k]["estado"] = "aprobada"; ind[k]["aprobada"] = iso(); n += 1
    for k in dec.get("rechazar", []):
        if k in ind and ind[k].get("estado") == "pendiente":
            ind[k]["estado"] = "rechazada"; n += 1
            try:
                os.remove(os.path.join(RAIZ, ind[k]["archivo"]))
            except Exception:
                pass
    for k in list(dec.get("aprobar", [])) + list(dec.get("rechazar", [])):
        for f in ("previa", "previa_mp4"):
            try:
                os.remove(os.path.join(RAIZ, (ind.get(k) or {}).get(f, "") or "x"))
            except Exception:
                pass
    os.remove(ruta)
    _guardar(ind)
    log("Tomas: %d decisiones de la carpeta aplicadas" % n)
    return n


def leer():
    from . import github
    ind = _todo()
    _decision_carpeta(ind)
    if not github.activo():
        return
    issues = sorted({v["issue"] for v in ind.values() if v.get("estado") == "pendiente" and v.get("issue")})
    cambios = 0
    for num in issues:
        del_issue = {k: v for k, v in ind.items() if v.get("issue") == num and v.get("estado") == "pendiente"}
        si, no = set(), set()
        for com in github.comentarios(num):
            if com.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR"):
                continue
            txt = com.get("body", "")
            for pal, dest in ((r"(?:si|sí|ok|dale|yes|aprobadas?|van)", si), (r"(?:no|fuera|descartar|borrar)", no)):
                r = _numeros(txt, pal)
                if r == "todas":
                    dest.update(v.get("numero") for v in del_issue.values())
                elif r:
                    dest.update(r)
        for k, v in del_issue.items():
            if v.get("numero") in no:
                for f in (v.get("archivo"), v.get("previa")):
                    try:
                        os.remove(os.path.join(RAIZ, f))
                    except Exception:
                        pass
                v["estado"] = "rechazada"; cambios += 1
            elif v.get("numero") in si:
                v["estado"] = "aprobada"; v["aprobada"] = iso(); cambios += 1
                try:
                    os.remove(os.path.join(RAIZ, v["previa"]))
                except Exception:
                    pass
        if all(v["estado"] != "pendiente" for v in del_issue.values()):
            ok = sum(1 for v in del_issue.values() if v["estado"] == "aprobada")
            github.comentar(num, "✅ Listo: %d tomas aprobadas, %d descartadas. Ya entran en los videos." % (ok, len(del_issue) - ok))
            github.cerrar(num, ["tomas"])
    if cambios:
        _guardar(ind)
        log("Tomas: %d decisiones leídas" % cambios)


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "leer"
    if modo == "buscar":
        leer(); buscar()
    elif modo == "lote":
        leer(); lote()
    else:
        leer()
