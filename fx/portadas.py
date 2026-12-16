# -*- coding: utf-8 -*-
"""
PORTADAS (guía maestra v5.2 §4): una 16:9 y una 9:16 por video.
  16:9 → contraste panorámico: a la izquierda el opositor EN GRIS (cuadro del clip con la expresión propicia), a la
         derecha la realidad EN COLOR; el gancho en 2 líneas abajo sobre base oscura; la frase de él, corta, arriba.
  9:16 → apilada nativa: gancho amarillo arriba (zona segura), el choque al centro (él gris / la realidad color) y la
         zona de abajo despejada (ahí van los botones de la app).
Regla 3-2-1: hasta 3 palabras de golpe, 2 elementos (cara + prueba), 1 contraste fuerte. Las caras salen de cuadros de los
clips (nunca inventadas). test_movil(): la achica al 25% para ver si el gancho se lee en el celular.
"""
import os, json, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance, ImageFilter

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUENTES = os.path.join(RAIZ, "motor", "fuentes")
LOGO = os.path.join(RAIZ, "motor", "logo.png")
AMA, BLA, NEG, ROJO = (255, 212, 0), (255, 255, 255), (0, 0, 0), (215, 25, 35)


def f(z, nombre="anton.ttf"):
    return ImageFont.truetype(os.path.join(FUENTES, nombre), z)


Image.MAX_IMAGE_PIXELS = 60_000_000


def logo_redondo(tam):
    """El logo de Vara Libertaria redondo con aro amarillo (guía v5.2: siempre arriba a la izquierda)."""
    lg = Image.open(LOGO).convert("RGBA").resize((tam - 8, tam - 8), Image.LANCZOS)
    m = Image.new("L", lg.size, 0); ImageDraw.Draw(m).ellipse((0, 0, lg.width - 1, lg.height - 1), fill=255); lg.putalpha(m)
    aro = Image.new("RGBA", (tam, tam), (0, 0, 0, 0)); ImageDraw.Draw(aro).ellipse((0, 0, tam - 1, tam - 1), fill=AMA + (255,))
    aro.alpha_composite(lg, (4, 4))
    return aro


def _poner_logo(lienzo, tam, x=24, y=22):
    lg = logo_redondo(tam)
    lienzo.paste(lg, (x, y), lg)


def cuadro(video, seg, recorte=None):
    """Un cuadro del clip (la expresión elegida); recorte = (x, y, w, h) en proporciones."""
    tmp = "/tmp/_cuadro_%d.jpg" % (abs(hash((video, seg))) % 10 ** 8)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % seg, "-i", video, "-frames:v", "1", tmp], check=True)
    im = Image.open(tmp).convert("RGB")
    if recorte:
        x, y, w, h = recorte
        im = im.crop((int(x * im.width), int(y * im.height), int((x + w) * im.width), int((y + h) * im.height)))
    return im


def _gris(im):
    g = ImageOps.grayscale(im).convert("RGB")
    return ImageEnhance.Contrast(g).enhance(1.25)


def _color(im):
    return ImageEnhance.Color(ImageEnhance.Contrast(im).enhance(1.12)).enhance(1.25)


def _texto_ajustado(d, texto, ancho, z0, minimo=40):
    z = z0
    while d.textlength(texto, font=f(z)) > ancho and z > minimo:
        z -= 4
    return f(z)


def _logo(lienzo, x, y, alto):
    try:
        lg = Image.open(LOGO).convert("RGBA")
        lg = lg.resize((int(lg.width * alto / lg.height), alto))
        lienzo.paste(lg, (x - (lg.width if x < 0 else 0) + (lienzo.width if x < 0 else 0), y), lg)
    except Exception:
        pass


def _frase(d, texto, x, y, ancho, z=46):
    """La frase de él, corta y entre comillas, sobre un cartel blanco (como un subtítulo pegado)."""
    fz = _texto_ajustado(d, texto, ancho, z, 28)
    tw = d.textlength(texto, font=fz)
    d.rectangle((x - 14, y - 8, x + tw + 14, y + fz.size + 18), fill=BLA)
    d.text((x, y), texto, font=fz, fill=NEG)


NAR = (255, 106, 0)


def _explosion(lienzo, cx, cy, r, semilla=3):
    """Explosión gráfica al centro del choque (estilo Agarrá la Pala). Dibujo propio, sin personas."""
    import random, math
    rng = random.Random(semilla)
    capa = Image.new("RGBA", lienzo.size, (0, 0, 0, 0)); d = ImageDraw.Draw(capa)
    for rr, col in ((r, NAR + (255,)), (r * 0.72, AMA + (255,)), (r * 0.38, (255, 255, 235, 255))):
        pts = []
        n = 18
        for k in range(n * 2):
            ang = math.pi * k / n + rng.uniform(-0.08, 0.08)
            rad = rr * (1.0 if k % 2 == 0 else rng.uniform(0.45, 0.6))
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        d.polygon(pts, fill=col)
    capa = capa.filter(ImageFilter.GaussianBlur(1.2))
    lienzo.paste(capa, (0, 0), capa)


def _dato(lienzo, texto, x_der, y, z=150):
    """El dato/prueba grande (ej. 1,5%) en una caja negra con borde amarillo."""
    d = ImageDraw.Draw(lienzo)
    fz = f(z)
    tw = d.textlength(texto, font=fz)
    x = x_der - tw - 40
    d.rounded_rectangle((x - 22, y - 10, x + tw + 22, y + z + 26), 18, fill=(10, 10, 10), outline=AMA, width=8)
    d.text((x, y), texto, font=fz, fill=AMA)


def _lineas_choque(d, lineas, x0, y0, ancho, z0, centrado=False):
    y = y0
    for i, l in enumerate(lineas[:2]):
        l = l.upper()
        fz = _texto_ajustado(d, l, ancho, z0 if i == 0 else int(z0 * 0.78))
        tw = d.textlength(l, font=fz)
        x = x0 + ((ancho - tw) / 2 if centrado else 0)
        d.text((x, y), l, font=fz, fill=AMA if i == 0 else BLA, stroke_width=8, stroke_fill=NEG)
        y += fz.size + 6
    return y


def portada_16x9(destino, opositor, realidad, gancho, frase=None, sello=None, dato=None, opositor_color=False):
    """Estilo Agarrá la Pala sintetizado (dueño 15/12): dos paneles con caras reales (oposición gris | realidad color),
    explosión al centro, franja naranja con el CHOQUE en pocas palabras, su frase corta entre comillas, el dato grande y
    el logo arriba a la izquierda."""
    W, H = 1280, 720
    lienzo = Image.new("RGB", (W, H), (12, 12, 16))
    izq = ImageOps.fit((_color if opositor_color else _gris)(opositor), (660, 560), centering=(0.5, 0.15))
    der = ImageOps.fit(_color(realidad), (660, 560), centering=(0.5, 0.3))
    lienzo.paste(der, (W - 660, 0))
    masc = Image.new("L", (660, 560), 0)
    ImageDraw.Draw(masc).polygon([(0, 0), (660, 0), (600, 560), (0, 560)], fill=255)
    lienzo.paste(izq, (0, 0), masc)
    d = ImageDraw.Draw(lienzo)
    d.polygon([(652, 0), (672, 0), (612, 560), (592, 560)], fill=NEG)
    _explosion(lienzo, 612, 492, 86)       # en el corte, sobre la franja: nunca sobre una cara
    if dato:
        _dato(lienzo, str(dato).upper(), W - 20, 40, 120)
    # franja naranja con el choque
    d = ImageDraw.Draw(lienzo)
    d.rectangle((0, 530, W, H), fill=NAR)
    d.rectangle((0, 522, W, 532), fill=NEG)
    lineas = gancho if isinstance(gancho, list) else [gancho]
    _lineas_choque(d, lineas, 30, 540 if len(lineas) > 1 else 575, W - 60, 86)
    if frase:   # sobre el pecho del opositor, nunca sobre la cara
        _frase(d, "“%s”" % frase.upper(), 34, 440, 520, 44)
    _poner_logo(lienzo, 96)
    lienzo.save(destino, quality=93)
    return destino


def portada_9x16(destino, opositor, realidad, gancho, frase=None, dato=None, opositor_color=False):
    """Apilada nativa: logo arriba a la izquierda, franja naranja con el choque, él en gris, explosión en el corte, la
    realidad en color con el dato; el tercio de abajo sin texto crítico (botones de la app)."""
    W, H = 1080, 1920
    lienzo = Image.new("RGB", (W, H), (12, 12, 16))
    arriba = ImageOps.fit((_color if opositor_color else _gris)(opositor), (W, 660), centering=(0.5, 0.15))
    abajo = ImageOps.fit(_color(realidad), (W, 660), centering=(0.5, 0.3))
    lienzo.paste(arriba, (0, 500))
    lienzo.paste(abajo, (0, 1170))
    d = ImageDraw.Draw(lienzo)
    d.rectangle((0, 1158, W, 1172), fill=NEG)
    _explosion(lienzo, W // 2, 1165, 140)
    d = ImageDraw.Draw(lienzo)
    d.rectangle((0, 210, W, 500), fill=NAR)
    lineas = gancho if isinstance(gancho, list) else [gancho]
    _lineas_choque(d, lineas, 40, 240, W - 80, 130, centrado=True)
    if frase:
        _frase(d, "“%s”" % frase.upper(), 50, 1040, W - 100, 56)
    if dato:
        _dato(lienzo, str(dato).upper(), W - 30, 1220, 150)
    _poner_logo(lienzo, 170, 30, 24)
    lienzo.save(destino, quality=93)
    return destino


def test_movil(portada, destino=None):
    """La guía §4: achicada al 25% tiene que leerse el gancho. Devuelve la ruta de la versión chica para mirarla."""
    im = Image.open(portada)
    chica = im.resize((im.width // 4, im.height // 4), Image.LANCZOS)
    destino = destino or portada.replace(".jpg", "-25.jpg")
    chica.save(destino, quality=90)
    return destino


def elegir_cuadro(video, descripcion, n=8, retrato=False):
    """Gemini mira n cuadros del clip y elige el que mejor muestra 'descripcion' (la expresión propicia de alguien, o la
    prueba) y el recorte. Devuelve (segundo, (x, y, w, h)) o None."""
    import base64, json
    from fx import ia
    from vl.comun import cfg
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                               capture_output=True, text=True).stdout.strip() or 10)
    partes, segs = [], []
    for k in range(n):
        t = 0.4 + (dur - 0.8) * k / max(1, n - 1)
        tmp = "/tmp/_elige_%d.jpg" % k
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", video, "-frames:v", "1", "-vf", "scale=480:-2", tmp], check=True)
        partes += [{"text": "Cuadro %d (segundo %.1f):" % (k, t)},
                   {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(open(tmp, "rb").read()).decode()}}]
        segs.append(t)
    partes.append({"text": ("Si se nombra a una persona: primero deducí por su nombre si es HOMBRE o MUJER y marcá SOLO a esa "
                            "persona (si hay otras al lado, como su compañero/a de programa, NO). "
                            "Elegí el cuadro que mejor muestra: %s. Para una portada: expresión fuerte y clara, cara visible, sin "
                            "nada tapándola. Si la persona o la cosa pedida NO aparece en ningún cuadro, devolvé {\"cuadro\": -1}. Marcá la caja de ESA persona (cabeza y hombros) o de la cosa que se ve, en el formato "
                            "box_2d de siempre: [ymin, xmin, ymax, xmax] normalizado a 0-1000. "
                            'JSON: {"cuadro": <n>, "box_2d": [ymin, xmin, ymax, xmax]}') % descripcion})
    try:
        j, _ = ia.llamar(cfg(), partes, tipo="texto", temperatura=0.2, timeout=120)
        if isinstance(j, list):
            j = j[0]
        if int(j.get("cuadro", 0)) < 0:
            return "no_esta"
        k = max(0, min(len(segs) - 1, int(j["cuadro"])))
        y0, x0, y1, x1 = [max(0.0, min(1000.0, float(v))) / 1000 for v in j["box_2d"]]
        if x1 - x0 < 0.03 or y1 - y0 < 0.03:
            return segs[k], None
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if retrato:   # placa: foto vertical, la cara arriba al centro con los hombros (en proporciones de un cuadro 16:9)
            bw = (x1 - x0)
            w = min(1.0, max(0.12, bw * 2.2))       # angosto: que no entre el compañero de al lado
            h = min(1.0, w * 16 / 9 * 1.35)
            x = max(0.0, min(1 - w, cx - w / 2)); y = max(0.0, min(1 - h, y0 - (y1 - y0) * 0.45))
            return segs[k], (x, y, w, h)
        # se agranda la caja para que entren hombros/contexto, con proporción 4:3 aprox., y se recorta al cuadro
        w = max(0.30, min(1.0, (x1 - x0) * 1.8))
        h = max(0.40, min(1.0, w * 16 / 9 * 0.75))
        x = max(0.0, min(1 - w, cx - w / 2)); y = max(0.0, min(1 - h, cy - h * 0.42))
        return segs[k], (x, y, w, h)
    except Exception as e:
        print("elegir_cuadro: %s" % str(e)[:150])
        return None


def _norm(t):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(ch) != "Mn")


def otros_clips_de(persona, cat, cat_video, excluir=()):
    """Dueño 15/12: si el personaje no está en el clip, se lo busca en OTROS videos donde aparezca (más nuevos primero)."""
    if not persona or not cat:
        return []
    claves = [w for w in _norm(persona).split() if len(w) > 3]
    out = []
    for cid, v in sorted(cat.items(), key=lambda kv: kv[1].get("fecha") or "", reverse=True):
        if cid in excluir or not v.get("video"):
            continue
        q = _norm(" ".join(str(v.get(k) or "") for k in ("quien", "titulo")))
        if claves and all(w in q for w in claves[-1:]):
            try:
                ruta = cat_video(cid)
            except Exception:
                continue
            if ruta and os.path.exists(ruta):
                out.append(ruta)
    return out[:4]


def tomas_de(persona, expresion=""):
    """Tomas HD aprobadas de la persona (tomas_hd/<persona>__<gesto>.mp4), primero las del gesto pedido
    (celebrando → riendo/sonriendo/gritando)."""
    import glob
    if not persona:
        return []
    slug = "-".join(_norm(persona).split())
    try:
        idx = json.load(open(os.path.join(RAIZ, "tomas_hd", "indice.json"), encoding="utf-8"))
    except Exception:
        idx = {}
    fs = [f for f in glob.glob(os.path.join(RAIZ, "tomas_hd", "*.mp4"))
          if os.path.basename(f).split("__")[0] in (slug, slug.split("-")[-1]) or os.path.basename(f).startswith(slug + "__")]
    fs = [f for f in fs if not (idx.get(os.path.basename(f)[:-4]) or {}).get("bloqueada")]
    e = _norm(expresion)
    afines = {"celebr": ("riendo", "sonriendo", "gritando"), "fest": ("riendo", "sonriendo", "gritando"), "rie": ("riendo",),
              "sonri": ("sonriendo",), "feliz": ("riendo", "sonriendo"), "enoj": ("gritando",), "grit": ("gritando",)}
    quiero = [g for k, gs in afines.items() if k in e for g in gs]
    return sorted(fs, key=lambda f: 0 if any(g in os.path.basename(f) for g in quiero) else 1)


def _cuadro_de(parte, defecto, cat, cat_video):
    """La imagen de 'parte' ({"clip", "persona", "expresion"/"que_se_ve"}): primero su clip; si ahí no está la persona
    (o no hay clip), los otros videos donde aparece."""
    desc = parte.get("expresion") or parte.get("que_se_ve") or defecto
    if parte.get("persona"):
        gen = parte.get("genero") or genero_de(parte["persona"])
        desc = "%s%s, la persona que está HABLANDO en el clip (no su compañero/a de al lado) — %s" % (
            parte["persona"], (" (un HOMBRE)" if gen == "hombre" else " (una MUJER)" if gen == "mujer" else ""), desc)
    rutas = []
    if parte.get("clip"):
        try:
            rutas.append(cat_video(parte["clip"]))
        except Exception:
            pass
    if parte.get("toma_primero"):
        rutas = tomas_de(parte.get("persona"), desc)[:3] + rutas
    rutas += otros_clips_de(parte.get("persona"), cat, cat_video, excluir=(parte.get("clip"),))
    rutas += tomas_de(parte.get("persona"), desc)[:3]
    for r in rutas:
        if not r or not os.path.exists(r):
            continue
        e = elegir_cuadro(r, desc, retrato=bool(parte.get("retrato")))
        if e == "no_esta":
            print("portada: %s no aparece en %s, busco en otro video" % (parte.get("persona") or desc[:30], os.path.basename(r)))
            continue
        e = e or (1.0, None)
        im = cuadro(r, e[0], e[1])
        prueba = im
        if parte.get("retrato"):
            try:   # se controla lo que va a quedar en la portada: el recorte sin fondo
                rec = recortar_persona(im)
                prueba = Image.new("RGB", rec.size, (255, 255, 255)); prueba.paste(rec, (0, 0), rec)
            except Exception as ex:
                print("control recorte: %s" % str(ex)[:100])
        if parte.get("persona") and not es_la_persona(prueba, parte["persona"], parte.get("genero")):
            print("portada: el recorte de %s no es esa persona, pruebo otro video" % parte["persona"])
            continue
        return im
    return None


_GENERO = {}


def genero_de(persona):
    """'hombre' o 'mujer' según el nombre (Gemini, solo texto; se guarda)."""
    from fx import ia
    from vl.comun import cfg
    if persona in _GENERO:
        return _GENERO[persona]
    try:
        j, _ = ia.llamar(cfg(), [{"text": '¿"%s" es un hombre o una mujer? JSON: {"genero": "hombre"|"mujer"}' % persona}],
                         tipo="texto", temperatura=0, timeout=40)
        if isinstance(j, list):
            j = j[0]
        _GENERO[persona] = j.get("genero")
    except Exception:
        _GENERO[persona] = None
    return _GENERO[persona]


def es_la_persona(im, persona, genero=None):
    """Control (dueño 15/12: salió la compañera en vez de Duggan): la persona del centro del recorte tiene que ser del
    mismo género que la pedida. Se pregunta qué se VE (hombre o mujer), no si 'es' alguien que la IA no conoce."""
    import base64, io
    from fx import ia
    from vl.comun import cfg
    genero = genero or genero_de(persona)
    if genero not in ("hombre", "mujer"):
        return True
    try:
        b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=85)
        j, _ = ia.llamar(cfg(), [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b.getvalue()).decode()}},
                                 {"text": 'La persona más grande y centrada de esta imagen, ¿es un hombre o una mujer? JSON: {"ve": "hombre"|"mujer"|"nadie"}'}],
                              tipo="texto", temperatura=0, timeout=60)
        if isinstance(j, list):
            j = j[0]
        print("es_la_persona: pedida %s (%s), se ve %s" % (persona, genero, j.get("ve")))
        return j.get("ve") == genero
    except Exception as e:
        print("es_la_persona: %s" % str(e)[:100])
        return True


def portadas_del_video(carpeta, nombre, mini, cat_video, cat=None):
    """Arma las dos portadas desde la escaleta: mini = {"gancho": [l1, l2], "frase": "...",
    "opositor": {"clip", "persona", "expresion"}, "realidad": {"clip", "persona", "que_se_ve"}}. cat_video(cid) → ruta del video.
    Devuelve las rutas (y las de 25% para el test)."""
    op, re_ = dict(mini.get("opositor") or {}), dict(mini.get("realidad") or {})
    limpia = bool(re_.get("persona"))       # dueño 15/12: protagonistas recortados sobre un fondo del contexto
    if limpia:
        op["retrato"] = re_["retrato"] = True
    im1 = _cuadro_de(op, "la cara del que habla con la expresión más fuerte", cat, cat_video)
    im2 = _cuadro_de(re_, "la prueba de lo que se cuenta", cat, cat_video)
    if im1 is None or im2 is None:
        print("portadas: falta la imagen de %s" % ("el opositor" if im1 is None else "la realidad"))
        return []
    g = mini.get("gancho") or [mini.get("titular") or ""]
    dato = mini.get("dato") if mini.get("dato") not in (None, "null", "") else None
    col = bool(op.get("color"))
    if limpia and im1 is not None and im2 is not None:
        try:
            texto = mini.get("texto") or (g[0] if g else "")
            a = portada_limpia_16x9(os.path.join(carpeta, nombre + "-portada-16x9.jpg"), im1, im2, texto,
                                    fondo_contexto(mini.get("fondo"), 1280, 720), op_gris=not col)
            b = portada_limpia_9x16(os.path.join(carpeta, nombre + "-portada-9x16.jpg"), im1, im2, texto,
                                    fondo_contexto(mini.get("fondo"), 1080, 1920), op_gris=not col)
            return [a, b, test_movil(a), test_movil(b)]
        except Exception as e:
            import traceback; traceback.print_exc()
            print("portada limpia: %s (va la de paneles)" % str(e)[:150])
    a = portada_16x9(os.path.join(carpeta, nombre + "-portada-16x9.jpg"), im1, im2, g, frase=mini.get("frase"), dato=dato, opositor_color=col)
    b = portada_9x16(os.path.join(carpeta, nombre + "-portada-9x16.jpg"), im1, im2, g, frase=mini.get("frase"), dato=dato, opositor_color=col)
    return [a, b, test_movil(a), test_movil(b)]


# =====================================================================================================================
# PORTADA LIMPIA (dueño 15/12): "solo los protagonistas, eliminado el fondo, con otro que tenga que ver con el contexto,
# texto en amarillo fuerte entre medio, solo 'DUGGAN LLORA POR LA INFLACIÓN'".
# =====================================================================================================================
_SES = {}


def recortar_persona(im):
    """Saca el fondo (rembg, modelo de personas) y deja SOLO la persona principal: la mancha que toca el centro-arriba
    del recorte (el recorte ya viene centrado en su cara). Devuelve RGBA recortado a la persona."""
    import numpy as np, cv2
    from rembg import remove, new_session
    if "s" not in _SES:
        for modelo in ("birefnet-portrait", "isnet-general-use", "u2net_human_seg"):   # el mejor que haya
            try:
                _SES["s"] = new_session(modelo)
                print("recorte: modelo %s" % modelo)
                break
            except Exception as e:
                print("recorte: %s no disponible (%s)" % (modelo, str(e)[:80]))
    rgba = remove(im.convert("RGB"), session=_SES["s"])
    a = np.array(rgba)[:, :, 3]
    m = (a > 100).astype("uint8")
    n, lab, stats, cents = cv2.connectedComponentsWithStats(m, 8)
    if n > 2:
        h, w = m.shape
        cx, cy = w // 2, int(h * 0.35)
        # la mancha más cercana al lugar de la cara (centro, tercio de arriba) y que sea grande
        mejor = min(range(1, n), key=lambda i: (abs(cents[i][0] - cx) + abs(cents[i][1] - cy)) / max(1, stats[i][4]) ** 0.5)
        arr = np.array(rgba)
        arr[:, :, 3] = np.where(lab == mejor, arr[:, :, 3], 0)
        rgba = Image.fromarray(arr)
    bb = rgba.getbbox()
    return rgba.crop(bb) if bb else rgba


def fondo_contexto(desc, W, H):
    """Fondo del contexto sin personas (Cloudflare FLUX: solo el lugar u objeto). Si no hay, un fondo oscuro con rayos."""
    import base64, requests, hashlib
    cuenta, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(), os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if desc and cuenta and token:
        try:
            from fx.caricaturas import MODELO
            prompt = (desc + ". Wide background photo of the place or objects only, NO people, no faces, no hands, no text, "
                      "no logos, dramatic light, shallow depth of field, photorealistic")
            r = requests.post("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s" % (cuenta, MODELO),
                              headers={"Authorization": "Bearer " + token}, timeout=120,
                              files={"prompt": (None, prompt), "width": (None, "1024"), "height": (None, "576")})
            if r.status_code < 400:
                if r.headers.get("content-type", "").startswith("image/"):
                    datos = r.content
                else:
                    j = r.json(); datos = base64.b64decode((j.get("result") or {}).get("image") or j.get("image"))
                import io
                bg = Image.open(io.BytesIO(datos)).convert("RGB")
                bg = ImageOps.fit(bg, (W, H)).filter(ImageFilter.GaussianBlur(3))
                return ImageEnhance.Brightness(bg).enhance(0.62)
            print("fondo: Cloudflare %d" % r.status_code)
        except Exception as e:
            print("fondo: %s" % str(e)[:120])
    import math
    bg = Image.new("RGB", (W, H), (25, 12, 8)); d = ImageDraw.Draw(bg)
    cx, cy = W / 2, H * 0.55
    for k in range(24):
        a0, a1 = 2 * math.pi * k / 24, 2 * math.pi * (k + 0.5) / 24
        d.polygon([(cx, cy), (cx + 3000 * math.cos(a0), cy + 3000 * math.sin(a0)), (cx + 3000 * math.cos(a1), cy + 3000 * math.sin(a1))],
                  fill=(70, 30, 10))
    return bg.filter(ImageFilter.GaussianBlur(2))


def _pegar_persona(lienzo, persona, alto, x_centro, y_pie, gris=False, espejo=False):
    p = persona
    if espejo:
        p = ImageOps.mirror(p)
    if gris:
        a = p.split()[3]
        p = ImageOps.grayscale(p.convert("RGB")).convert("RGBA"); p.putalpha(a)
    esc = alto / p.height
    p = p.resize((max(1, int(p.width * esc)), int(alto)), Image.LANCZOS)
    # contorno blanco fino (el "recorte" que se ve en las portadas de los referentes)
    a = p.split()[3].filter(ImageFilter.MaxFilter(9))
    borde = Image.new("RGBA", p.size, (255, 255, 255, 0)); borde.putalpha(a)
    x = int(x_centro - p.width / 2); y = int(y_pie - p.height)
    lienzo.paste(borde, (x, y), borde)
    lienzo.paste(p, (x, y), p)


def _texto_central(lienzo, texto, cx, cy, ancho, z0):
    """Texto amarillo fuerte con borde negro grueso, en 1-2 líneas, centrado en (cx, cy)."""
    d = ImageDraw.Draw(lienzo)
    pal = texto.upper().split()
    if len(pal) > 2:
        mejor = min(range(1, len(pal)), key=lambda i: abs(len(" ".join(pal[:i])) - len(" ".join(pal[i:]))))
        lineas = [" ".join(pal[:mejor]), " ".join(pal[mejor:])]
    else:
        lineas = [" ".join(pal)]
    fz = min(_texto_ajustado(d, l, ancho, z0).size for l in lineas)
    fz = f(fz)
    alto = len(lineas) * fz.size * 1.02
    y = cy - alto / 2
    for l in lineas:
        tw = d.textlength(l, font=fz)
        d.text((cx - tw / 2, y), l, font=fz, fill=AMA, stroke_width=max(8, fz.size // 10), stroke_fill=NEG)
        y += fz.size * 1.02


def portada_limpia_16x9(destino, op_img, re_img, texto, fondo, op_gris=True):
    W, H = 1280, 720
    lienzo = fondo.copy().convert("RGBA") if fondo else fondo_contexto(None, W, H).convert("RGBA")
    a = recortar_persona(op_img); b = recortar_persona(re_img)
    _pegar_persona(lienzo, a, 690, 300, H + 10, gris=op_gris)
    _pegar_persona(lienzo, b, 690, W - 300, H + 10)
    _texto_central(lienzo, texto, W / 2, H * 0.72, 760, 120)
    _poner_logo(lienzo, 96)
    lienzo.convert("RGB").save(destino, quality=93)
    return destino


def portada_limpia_9x16(destino, op_img, re_img, texto, fondo, op_gris=True):
    W, H = 1080, 1920
    lienzo = fondo.copy().convert("RGBA") if fondo else fondo_contexto(None, W, H).convert("RGBA")
    a = recortar_persona(op_img); b = recortar_persona(re_img)
    _pegar_persona(lienzo, a, 820, W * 0.40, 1030, gris=op_gris)
    _pegar_persona(lienzo, b, 820, W * 0.60, 1820)
    _texto_central(lienzo, texto, W / 2, 1060, W - 80, 150)
    _poner_logo(lienzo, 170, 30, 24)
    lienzo.convert("RGB").save(destino, quality=93)
    return destino
