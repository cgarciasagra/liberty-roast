# -*- coding: utf-8 -*-
"""
IMÁGENES · fotos propias que el sistema recorta y anima
======================================================
Subí fotos a la carpeta fotos/ del repositorio (con o sin fondo, da igual). Nombre = de qué es la foto:
  milei-sonriendo.jpg · milei-motosierra.png · kicillof-enojado.jpg · cristina-balcon.jpg · casa-rosada.jpg · billetes.jpg
- Personas y objetos: el sistema les SACA EL FONDO solo (rembg, gratis) y los usa como "stickers" animados
  que entran rebotando, se mueven con la voz y tiemblan en el remate.
- Paisajes y lugares (si al recortar no queda una figura clara): se usan de fondo completo con zoom lento.
- Los recortes se guardan en fotos/_recortes/ para no repetir el trabajo.
- La IA elige qué foto va en cada bloque según de qué habla. Una persona solo aparece cuando se habla de ella,
  y nunca junto a una frase entre comillas (no se le ponen palabras en la boca a nadie).
- El aprendizaje mide si los reels rinden más con imágenes o sin imágenes.
Usá fotos tuyas o que tengas derecho a usar: las de los diarios tienen derechos de autor y Meta castiga el contenido ajeno.
"""
import os, json, re, subprocess, sys, shutil, random
from .comun import RAIZ, MOTOR, log, norm

FOTOS = os.path.join(RAIZ, "fotos")
RECORTES = os.path.join(FOTOS, "_recortes")
INDICE = os.path.join(RECORTES, "indice.json")
EXT = (".jpg", ".jpeg", ".png", ".webp")


def _nombre(archivo):
    return re.sub(r"[^a-z0-9]+", "-", norm(os.path.splitext(os.path.basename(archivo))[0])).strip("-")


def _cobertura(img):
    """Qué parte de la imagen quedó con figura (0 a 1) después de recortar."""
    a = img.getchannel("A")
    h = a.histogram()
    return 1 - sum(h[:16]) / float(img.width * img.height)


ES_FONDO = re.compile(r"^(fondo|marcha|piquete|supermercado|gondola|congreso|casa-rosada|dolar|billete|calle|ciudad|paisaje)")


def _rembg():
    """Devuelve una función que recorta. Carga el modelo UNA sola vez (si no, tarda muchísimo por foto)."""
    try:
        from rembg import remove, new_session  # noqa
    except ImportError:
        log("Instalando el recortador de fondos (una sola vez por tanda)…")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "rembg", "onnxruntime"], check=False)
        try:
            from rembg import remove, new_session
        except ImportError:
            return None
    sesion = new_session("u2net")
    return lambda img: remove(img, session=sesion)


def preparar():
    """Procesa las fotos nuevas. Devuelve el catálogo {nombre: {"archivo", "tipo"}}."""
    if not os.path.isdir(FOTOS):
        return {}
    from PIL import Image
    os.makedirs(RECORTES, exist_ok=True)
    indice = json.load(open(INDICE, encoding="utf-8")) if os.path.exists(INDICE) else {}
    archivos = [f for f in os.listdir(FOTOS) if f.lower().endswith(EXT)]
    vigentes = {_nombre(f) for f in archivos}
    remove = None
    import time
    limite = time.time() + float(os.environ.get("VL_FOTOS_SEG", 480))   # el resto queda para la próxima corrida
    pendientes = 0
    for f in archivos:
        nom = _nombre(f)
        ruta = os.path.join(FOTOS, f)
        firma = "%s:%d" % (f, os.path.getsize(ruta))
        if nom in indice and indice[nom].get("firma") == firma:
            continue
        if time.time() > limite:
            pendientes += 1
            continue
        img = Image.open(ruta)
        img.thumbnail((1400, 1400))
        tipo, salida = "fondo", ruta
        recorte = None
        if ES_FONDO.match(nom):
            pass   # lugares y escenas (marchas, góndolas, Congreso…): siempre de fondo, sin recortar
        elif img.mode in ("RGBA", "LA") and _cobertura(img.convert("RGBA")) < 0.9:
            recorte = img.convert("RGBA")
        else:
            remove = remove or _rembg()
            if remove:
                try:
                    recorte = remove(img.convert("RGB"))
                except Exception as e:
                    log("No pude recortar %s: %s" % (f, e))
        if recorte is not None:
            cob = _cobertura(recorte)
            if 0.04 < cob < 0.85:
                bbox = recorte.getchannel("A").point(lambda x: 255 if x > 20 else 0).getbbox()
                if bbox:
                    recorte = recorte.crop(bbox)
                salida = os.path.join(RECORTES, nom + ".png")
                recorte.save(salida, optimize=True)
                tipo = "recorte"
        if tipo == "fondo":
            salida = os.path.join(RECORTES, nom + ".jpg")
            img.convert("RGB").save(salida, quality=88)
        indice[nom] = {"firma": firma, "tipo": tipo, "archivo": os.path.relpath(salida, RAIZ)}
        json.dump(indice, open(INDICE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)   # guarda de a una
        log("Imagen lista: %s (%s)" % (nom, tipo))
    if pendientes:
        log("Quedan %d fotos por recortar: siguen en la próxima corrida." % pendientes)
    for nom in list(indice):
        if nom not in vigentes:
            indice.pop(nom)
    json.dump(indice, open(INDICE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return indice


def catalogo():
    """Fotos propias (fotos/) + fotos de apoyo bajadas de bancos libres (fotos/_auto/)."""
    propio = json.load(open(INDICE, encoding="utf-8")) if os.path.exists(INDICE) else {}
    try:
        from . import bancos
        auto = bancos.catalogo()
        auto = {k: v for k, v in auto.items() if not bancos.es_web_de_cosa(k, v, auto)}   # cosas y lugares: solo IA
    except Exception:
        auto = {}
    cat = dict(auto, **propio)
    # cada recorte salió de una foto original completa que sigue en fotos/: esa foto también se ofrece (tipo fondo),
    # así el estilo serio y las portadas usan la foto real de calidad en vez del recorte
    for k, v in list(propio.items()):
        if v.get("tipo") == "recorte" and k + "-foto" not in cat:
            for ext in EXT:
                orig = os.path.join(FOTOS, k + ext)
                if os.path.exists(orig):
                    cat[k + "-foto"] = dict(v, tipo="fondo", archivo=os.path.relpath(orig, RAIZ))
                    break
    try:   # 11/12: fotos del stock (fx/stock.py) que el dueño aprobó: su crédito de Commons queda en fotos/creditos.json
        with open(os.path.join(FOTOS, "creditos.json"), encoding="utf-8") as f:
            cred = json.load(f)
        for k, v in cat.items():
            base = k[:-5] if k.endswith("-foto") else k
            if not v.get("credito") and cred.get(base):
                v["credito"] = cred[base]
    except (OSError, ValueError):
        pass
    for v in cat.values():     # créditos de Commons en castellano ("Foto: X from Madrid" → "Foto: X de Madrid")
        if v.get("credito"):
            c2 = re.sub(r"^Photo:", "Foto:", v["credito"])
            c2 = re.sub(r"\bRevised by Reworked\b", "editada", c2)
            c2 = re.sub(r"(?i)(?:unknown(?: author)?\s*)+(?=·|$)", "autor desconocido ", c2)   # "Unknown authorUnknown author"
            v["credito"] = re.sub(r"\bfrom\b", "de", re.sub(r"\bby\b", "por", c2))
    try:   # fotos que la auditoría (vl/auditar.py) marcó como de otra persona o inapropiadas: nunca se usan
        with open(os.path.join(RAIZ, "datos", "fotos_bloqueadas.json"), encoding="utf-8") as f:
            for k in json.load(f):
                cat.pop(k, None)
    except (OSError, ValueError):
        pass
    return cat


def para_el_guion(cat):
    if not cat:
        return ""
    lin = ["IMÁGENES DISPONIBLES (opcional: agregá \"imagen\": \"<nombre>\" a los bloques donde sume; no hace falta en todos):"]
    lin += ["- %s (%s)" % (k, "figura recortada" if v["tipo"] == "recorte" else "fondo de pantalla completa") for k, v in sorted(cat.items())
            if not k.startswith("auto-")]
    auto = sorted(k for k in cat if k.startswith("auto-"))[-40:]
    if auto:
        lin.append("Fotos de apoyo ya bajadas de bancos libres (fondos): " + ", ".join(auto))
    lin.append("Una persona SOLO en bloques que hablan de esa persona. Nunca uses comillas en un bloque con la foto de una persona.")
    return "\n".join(lin)


def validar(g, cat):
    """Saca imágenes inexistentes o mal usadas."""
    for b in g.get("beats", []):
        im = b.get("imagen")
        if not im:
            continue
        im = _nombre(str(im))
        if im not in cat:
            b.pop("imagen", None); continue
        b["imagen"] = im
        texto = " ".join(str(b.get(k, "")) for k in ("voz", "pantalla", "titular"))
        if cat[im]["tipo"] == "recorte" and b.get("visual") != "cita" and re.search(r"[\"“«]", texto):
            b.pop("imagen", None)


def copiar_al_motor(rid, g, cat):
    """Pone las imágenes elegidas al alcance del motor de video. Devuelve {nombre: ruta_relativa}."""
    out = {}
    d = os.path.join(MOTOR, "spec")
    os.makedirs(d, exist_ok=True)
    for b in g.get("beats", []):
      for im in [b.get("imagen")] + list(b.get("extras") or []):
        if im and im in cat and im not in out:
            src = os.path.join(RAIZ, cat[im]["archivo"])
            if os.path.exists(src):
                dst = "%s-%s%s" % (rid, im, os.path.splitext(src)[1])
                shutil.copy(src, os.path.join(d, dst))
                out[im] = "spec/" + dst
    return out


if __name__ == "__main__":
    print(json.dumps(preparar(), ensure_ascii=False, indent=1))


# ---------------------------------------------------------------------------
# PRIMER SEGUNDO: el gancho siempre arranca con la cara del protagonista
# ---------------------------------------------------------------------------
OFICIALISMO = ("javier-milei", "karina-milei", "caputo", "bullrich", "adorni", "sturzenegger", "francos", "pettovello",
               "santilli", "quirno", "monteoliva", "presti", "lugones", "petri", "martin-menem", "cuneo-libarona",
               "espert", "horacio-marin", "trump", "bukele")
GESTO_GANA = r"sonr|content|bravo|guin|pulgar|feliz|brazo|arenga|risa|balcon|canchero|festej|saluda"
GESTO_PIERDE = r"enoj|decepcion|llor|serio|seria|diciendo-no|asco|frunc|pensativ|corazon|callar|sorprend"


def _fotos_de(clave, cat):
    partes = clave.split("-")
    return [k for k in cat if all(p in k.split("-") for p in partes) and not (clave == "javier-milei" and "karina" in k)]


def _de_banco(q, cat):
    try:
        from . import bancos
        n = bancos.foto_persona(q)          # 11/12: de la web solo personas reales, con la cara confirmada
        if n:
            cat[n] = bancos.catalogo()[n]
        return n
    except Exception:
        return None


def foto_en_gancho(g, cat, solo_si_nombra=False, preferir_rival=False):
    """Si el primer bloque no trae foto, le pone la del protagonista que nombra (con un gesto acorde)."""
    beats = g.get("beats") or []
    if not beats or not cat:
        return
    b0 = beats[0]
    if b0.get("imagen") in cat:
        return
    from .fotos import PERSONAS, LUGARES
    texto = norm(" ".join(str(x) for x in (b0.get("voz"), g.get("gancho_pantalla"),
                                           beats[1].get("voz") if len(beats) > 1 else "")))
    elegida = None
    nombradas = [clave for nombre, (clave, pats) in list(PERSONAS.items()) + list(LUGARES.items())
                 if any(re.search(norm(p), texto) for p in pats) and _fotos_de(clave, cat)]
    if nombradas:
        elegida = nombradas[0]
        # 11/12 (dueño): en una placa "Milei apuntó contra Kicillof" va la cara de KICILLOF (a quien se critica), no la de
        # Milei: antes ganaba siempre el primero de la lista (Milei) y todas las placas salían con la misma foto suya.
        if preferir_rival:
            rival = next((k for k in nombradas if k not in OFICIALISMO and k in {v[0] for v in PERSONAS.values()}), None)
            if rival:
                elegida = rival
    if not elegida:
        for nombre, (clave, pats) in PERSONAS.items():
            if any(re.search(norm(p), texto) for p in pats):
                try:
                    from . import bancos
                    n = bancos.foto_persona(nombre.split(" (")[0])
                except Exception:
                    n = None
                if n:
                    cat[n] = bancos.catalogo()[n]
                    b0["imagen"] = n
                    return
                break
    if not elegida:
        # el protagonista puede aparecer recién más adelante en el guion: la portada igual lleva su cara
        todo = norm(" ".join(str(b.get(k, "")) for b in beats for k in ("voz", "titular", "autor", "quien")))
        for nombre, (clave, pats) in PERSONAS.items():
            if any(re.search(norm(p), todo) for p in pats):
                if _fotos_de(clave, cat):
                    elegida = clave
                else:
                    n = _de_banco(nombre.split(" (")[0], cat)
                    if n:
                        b0["imagen"] = n
                        return
                break
    if not elegida:
        # alguien que no está en la lista (ej. el autor de la cita): se busca su foto libre en Wikimedia Commons
        nombres = [str(b.get(k, "")) for b in beats for k in ("autor", "quien") if b.get(k)]
        nombres += re.findall(r"\b([A-ZÁÉÍÓÚ][a-záéíóúñ]+ [A-ZÁÉÍÓÚ][a-záéíóúñ]+)\b", " ".join(str(b.get("titular", "")) for b in beats[:3]))
        for q in list(dict.fromkeys(x.strip() for x in nombres if len(x.strip()) > 5))[:3]:
            n = _de_banco(q, cat)
            if n:
                b0["imagen"] = n
                return
    if not elegida and not solo_si_nombra:
        # ANTES: si no se nombraba a nadie, la portada llevaba a Milei igual (ej. un reel de la CGT con la cara de Milei).
        # Ahora solo si el tema es el gobierno; si no, la portada va con el lugar/tema o sin foto.
        if re.search(r"\bk\b|kirchner|cristina|cfk|peronis|kuka", texto) and _fotos_de("cristina-kirchner", cat):
            elegida = "cristina-kirchner"
        elif re.search(GOBIERNO, texto) and _fotos_de(OFICIALISMO[0], cat):     # el presidente del país del canal
            elegida = OFICIALISMO[0]
    if not elegida:
        return
    opciones = _fotos_de(elegida, cat)
    patron = GESTO_GANA if elegida in OFICIALISMO else GESTO_PIERDE
    con_gesto = [k for k in opciones if re.search(patron, k)]
    pool = [k for k in (con_gesto or opciones) if cat[k]["tipo"] == "recorte"] or (con_gesto or opciones)
    b0["imagen"] = menos_usada(pool)


# ---------------------------------------------------------------------------
# CALIDAD: se compara cada foto propia con la mejor del banco libre y se usa la mejor
# ---------------------------------------------------------------------------
CALIDAD = os.path.join(RECORTES, "calidad.json")


def puntaje_img(im):
    """Nota de calidad 0-100: resolución, nitidez, contraste y exposición."""
    from PIL import ImageFilter, ImageStat, Image
    w, h = im.size
    if im.mode in ("RGBA", "LA"):
        fondo = Image.new("RGB", im.size, (128, 128, 128))
        fondo.paste(im.convert("RGBA"), mask=im.convert("RGBA").getchannel("A"))
        im = fondo
    g = im.convert("L")
    g.thumbnail((512, 512))
    bordes = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).stddev[0]
    st = ImageStat.Stat(g)
    media, contraste = st.mean[0], st.stddev[0]
    p = 35 * min(1, min(w, h) / 1000.0) + 40 * min(1, bordes / 40.0) + 15 * min(1, contraste / 60.0)
    if not 40 <= media <= 215:
        p -= 10
    return round(max(0, p), 1)


def calidad(nombre, cat):
    """Nota de calidad de una foto del catálogo (se calcula una vez y se guarda)."""
    v = cat.get(nombre) or {}
    ruta = os.path.join(RAIZ, v.get("archivo", "-"))
    if not os.path.exists(ruta):
        return 0
    try:
        memo = json.load(open(CALIDAD, encoding="utf-8"))
    except Exception:
        memo = {}
    firma = "%s:%d" % (v["archivo"], os.path.getsize(ruta))
    if firma not in memo:
        from PIL import Image
        try:
            memo[firma] = puntaje_img(Image.open(ruta))
        except Exception:
            memo[firma] = 0
        os.makedirs(RECORTES, exist_ok=True)
        json.dump(memo, open(CALIDAD, "w", encoding="utf-8"), indent=0)
    return memo[firma] + (10 if v.get("tipo") == "recorte" else 0)   # la figura recortada se anima mejor


def mejorar(g, cat):
    """Para cada bloque con la foto de una persona, la compara con la mejor foto libre de esa persona
    (Wikimedia Commons) y usa la de mejor calidad. Una foto propia con el gesto justo tiene ventaja,
    porque el gesto le da contexto al chiste."""
    from .fotos import PERSONAS
    try:
        from . import bancos
    except Exception:
        return cat
    for b in g.get("beats", []):
        im = b.get("imagen")
        if not im or im not in cat or im.startswith("auto-"):
            continue
        persona = next((n for n, (clave, _) in PERSONAS.items() if all(p in im.split("-") for p in clave.split("-"))), None)
        if not persona:
            continue
        try:
            alt = bancos.foto_persona(persona.split(" (")[0])
            if alt in {x.get("imagen") for x in g.get("beats", [])}:
                alt = None
        except Exception:
            alt = None
        if not alt:
            continue
        cat[alt] = bancos.catalogo()[alt]
        propia = calidad(im, cat) + (15 if re.search(GESTO_GANA + "|" + GESTO_PIERDE, im) else 0)
        libre = calidad(alt, cat)
        # ANTES se cambiaba con 5 puntos de diferencia: casi todas las fotos propias (con gesto, variadas) terminaban
        # reemplazadas por LA MISMA foto de Commons. Ahora solo se reemplaza una foto propia realmente mala.
        if propia < 40 and libre > propia + 15:
            log("📸 Foto mejorada: %s (%.0f) → %s (%.0f)" % (im, propia, alt, libre))
            b["imagen"] = alt
    return cat


# ---------------------------------------------------------------------------
# VARIEDAD: que no se repitan siempre las mismas fotos (pedido de Cristian, dic 2026)
# ---------------------------------------------------------------------------
USO = os.path.join(RAIZ, "datos", "imagenes_uso.json")


def _uso():
    try:
        return json.load(open(USO, encoding="utf-8"))
    except Exception:
        return {}


_CAT_CAL = None


def _cat_calidad():
    global _CAT_CAL
    if _CAT_CAL is None:
        try:
            _CAT_CAL = catalogo()
        except Exception:
            _CAT_CAL = {}
    return _CAT_CAL


MARGEN_CALIDAD = 15   # puntos (sobre 100) por debajo de la mejor foto que todavía se aceptan para variar


def menos_usada(lista, uso=None):
    """De varias fotos posibles, la que menos se vio últimamente, PERO solo entre las buenas: antes se elegía la menos usada
    aunque fuera borrosa o chica, teniendo una excelente de la misma persona. Ahora la variedad se busca entre las que están
    a 15 puntos o menos de la mejor (resolución, nitidez, contraste); las que no se pueden medir no se descartan."""
    lista = [x for x in dict.fromkeys(lista) if x]
    if not lista:
        return None
    if len(lista) > 1:
        try:
            cat = _cat_calidad()
            notas = {k: calidad(k, cat) for k in lista if k in cat}
            notas = {k: v for k, v in notas.items() if v > 0}
            if notas:
                tope = max(notas.values())
                lista = [k for k in lista if k not in notas or notas[k] >= tope - MARGEN_CALIDAD] or lista
        except Exception:
            pass
    uso = _uso() if uso is None else uso
    random.shuffle(lista)
    return min(lista, key=lambda k: ((uso.get(k) or {}).get("t", ""), (uso.get(k) or {}).get("n", 0)))


def marcar_usadas(g):
    """Anota qué fotos salieron en este video (se guarda en datos/, así la memoria sigue de un día al otro)."""
    from .comun import iso
    uso = _uso()
    for b in g.get("beats", []):
      for im in [b.get("imagen")] + list(b.get("extras") or []):
        if im:
            u = uso.setdefault(im, {"n": 0})
            u["n"] = u.get("n", 0) + 1
            u["t"] = iso()
    os.makedirs(os.path.dirname(USO), exist_ok=True)
    json.dump(uso, open(USO, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


def persona_de(im, cat):
    """Clave de la persona que muestra una foto ('javier-milei'), o None si es un lugar/objeto."""
    from .fotos import PERSONAS
    partes = im.split("-")
    busq = norm((cat.get(im) or {}).get("busqueda", ""))
    for nombre, (clave, _) in PERSONAS.items():
        if all(p in partes for p in clave.split("-")) and not (clave == "javier-milei" and "karina" in partes):
            return clave
        if busq and busq == norm(nombre.split(" (")[0]):
            return clave
    return None


def alternativas(clave, cat, con_banco=True):
    """Todas las fotos de una persona: las propias (con gestos) y las libres ya bajadas."""
    from .fotos import PERSONAS
    fotos = _fotos_de(clave, cat)
    nombre = next((n for n, (k, _) in PERSONAS.items() if k == clave), None)
    if nombre and con_banco:
        try:
            from . import bancos
            for k in bancos.variantes(nombre.split(" (")[0]):
                cat.setdefault(k, bancos.catalogo()[k]); fotos.append(k)
        except Exception:
            pass
    return list(dict.fromkeys(fotos))


def _reciente(u, horas=24):
    if not u or not u.get("t"):
        return False
    from .comun import ahora, desde_iso
    try:
        return (ahora() - desde_iso(u["t"])).total_seconds() < horas * 3600
    except Exception:
        return False


def variar(g, cat, separacion=4):
    """Recorre el guion y cambia las fotos repetidas por otra de la MISMA persona (nunca otra persona):
    - la misma foto no vuelve a salir en el mismo video mientras haya otras de esa persona;
    - si no queda otra, al menos no se repite dentro de 'separacion' bloques;
    - entre fotos posibles, gana la que hace más tiempo que no se ve (memoria entre videos).
    Si a una persona le faltan fotos, se baja otra libre (Wikimedia Commons) en el momento."""
    beats = g.get("beats", [])
    uso, vistas, ult = _uso(), {}, {}
    cambios, agotadas = 0, set()     # personas para las que el banco ya no tiene más fotos (no se vuelve a buscar)
    for i, b in enumerate(beats):
        im = b.get("imagen")
        if not im or im not in cat:
            continue
        clave = persona_de(im, cat)
        repetida = im in vistas
        # también se cambia la que ya salió en las últimas 24 h, por otra de la misma persona con un gesto parecido
        if clave and not repetida and _reciente(uso.get(im)):
            gesto = GESTO_GANA if re.search(GESTO_GANA, im) else (GESTO_PIERDE if re.search(GESTO_PIERDE, im) else None)
            frescas = [k for k in alternativas(clave, cat, con_banco=False) if k not in vistas and not _reciente(uso.get(k))
                       and cat[k]["tipo"] == cat[im]["tipo"] and (not gesto or re.search(gesto, k))]
            if frescas:
                b["imagen"] = menos_usada(frescas, uso); cambios += 1
                im = b["imagen"]
        if clave and repetida:
            texto = " ".join(str(b.get(x, "")) for x in ("voz", "pantalla", "titular"))
            comillas = b.get("visual") != "cita" and re.search(r"[\"“«]", texto)
            pool = [k for k in alternativas(clave, cat) if not (comillas and cat[k]["tipo"] == "recorte")]
            nuevas = [k for k in pool if k not in vistas]
            if not nuevas and clave not in agotadas:
                agotadas.add(clave)
                from .fotos import PERSONAS
                nombre = next((n for n, (k, _) in PERSONAS.items() if k == clave), None)
                try:
                    from . import bancos
                    n = bancos.foto_persona(nombre.split(" (")[0]) if nombre else None
                    if n and n not in vistas:
                        cat[n] = bancos.catalogo()[n]; nuevas = [n]; agotadas.discard(clave)
                except Exception:
                    pass
            if not nuevas:   # no hay más fotos de esa persona: al menos que no esté pegada a la anterior
                nuevas = [k for k in pool if i - ult.get(k, -99) > separacion]
            if nuevas:
                b["imagen"] = menos_usada(_mismo_gesto(im, nuevas), uso); cambios += 1
        im = b["imagen"]
        vistas[im] = vistas.get(im, 0) + 1
        ult[im] = i
    if cambios:
        log("🖼️ Variedad: cambié %d fotos repetidas (%d fotos distintas en %d bloques con imagen)"
            % (cambios, len(vistas), sum(vistas.values())))
    try:
        from .comun import cfg
        if (cfg().get("video") or {}).get("estilo", "serio") == "serio":
            cat = sin_recortes(g, cat)
            cat = sumar_extras(g, cat)
    except Exception as e:
        log("No pude cambiar los recortes por fotos completas:", str(e)[:150])
    return cat


# ---------------------------------------------------------------------------
# COHERENCIA: que cada foto tenga que ver con lo que se dice en ESE momento
# ---------------------------------------------------------------------------
GOBIERNO = r"\bgobierno\b|\bpresidente\b|\bcasa rosada\b|\boficialismo\b|\blibertad avanza\b|\blla\b|\bmotosierra\b"


ASOCIADOS = [   # caras que representan un tema aunque no se las nombre (la CGT es Moyano; "los K" son Cristina y Máximo)
    (r"\bcgt\b|sindica|gremi|\bparo\b", ["hugo-moyano", "pablo-moyano"]),
    (r"kirchneris|\bk\b|\bcfk\b|la campora|\bkukas?\b", ["cristina-kirchner", "maximo-kirchner"]),
    (GOBIERNO, ["javier-milei", "karina-milei", "adorni"]),
    (r"econom|inflaci|\bdolar\b|reservas|riesgo pais", ["caputo"]),
]
from . import pais as _pais
_pais.aplicar(globals(), "imagenes")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)


def asociados(texto):
    t = norm(texto or "")
    return [k for patron, ks in ASOCIADOS if re.search(patron, t) for k in ks]


def _lugar_para(texto, cat, evitar=()):
    from .fotos import LUGARES
    t = norm(texto or "")
    for _, (clave, pats) in LUGARES.items():
        if any(re.search(norm(p), t) for p in pats):
            fotos = [k for k in _fotos_de(clave, cat) if k not in evitar]
            if fotos:
                return menos_usada(fotos)
    return None


def personas_en(texto):
    """Claves de las personas nombradas en un texto, en el orden en que aparecen."""
    from .fotos import PERSONAS
    t = norm(texto or "")
    hallados = []
    for nombre, (clave, pats) in PERSONAS.items():
        pos = [m.start() for p in pats for m in [re.search(norm(p), t)] if m]
        if pos:
            hallados.append((min(pos), clave))
    out = []
    for _, k in sorted(hallados):
        if k not in out and not (k == "javier-milei" and "karina-milei" in out and not re.search(r"\bjavier\b|\bpresidente\b", t)):
            out.append(k)
    return out


def _texto_beat(b):
    return " ".join(str(b.get(k, "")) for k in ("voz", "pantalla", "titular", "autor", "quien", "cita", "etiqueta"))


def _mismo_gesto(original, opciones):
    for patron in (GESTO_GANA, GESTO_PIERDE):
        if re.search(patron, original):
            iguales = [k for k in opciones if re.search(patron, k)]
            if iguales:
                return iguales
    return opciones


def coherencia(g, cat, contexto=""):
    """Revisa bloque por bloque que la cara que se ve sea de la persona de la que se habla:
    - si el bloque nombra a alguien y la foto es de OTRA persona → se cambia por una foto de la nombrada (mismo gesto si hay);
    - si el bloque no nombra a nadie, la foto vale solo si esa persona venía de los 2 bloques anteriores o es la de la noticia;
    - si no hay foto correcta posible, el bloque queda sin foto (mejor sin foto que con la cara equivocada).
    Las fotos de lugares/objetos (Congreso, billetes, marcha) no se tocan."""
    beats = g.get("beats", [])
    ctx = personas_en(contexto)
    recientes, cambios, sacadas = [], 0, 0
    for i, b in enumerate(beats):
        if i and (b.get("_cap", 0) != beats[i - 1].get("_cap", 0) or b.get("visual") == "titular"):
            recientes = []          # cambió la historia: la persona de la anterior ya no "viene de antes"
        nombrados = personas_en(_texto_beat(b))
        im = b.get("imagen")
        if im and im in cat:
            quien = persona_de(im, cat)
            if quien:
                asoc = [k for k in asociados(_texto_beat(b)) if alternativas(k, cat, con_banco=False)]
                if nombrados:
                    ok = quien in nombrados
                elif asoc:
                    ok = quien in asoc
                else:
                    ok = (quien in recientes[-2:] or quien in ctx or (i <= 1 and quien in asociados(contexto))
                          or i == 0 and quien in personas_en(_texto_beat(beats[1]) if len(beats) > 1 else ""))
                if not ok:
                    nuevo = None
                    for k in nombrados or asoc:
                        texto = _texto_beat(b)
                        comillas = b.get("visual") != "cita" and re.search(r"[\"“«]", texto)
                        pool = [x for x in alternativas(k, cat) if not (comillas and cat[x]["tipo"] == "recorte")]
                        if pool:
                            nuevo = menos_usada(_mismo_gesto(im, pool)); break
                    if nuevo:
                        log("🎯 Coherencia: bloque %d habla de %s → cambio %s por %s" % (i, (nombrados or asoc)[0], im, nuevo))
                        b["imagen"] = nuevo; cambios += 1
                    else:
                        previa = beats[i - 1].get("imagen") if i else None
                        lugar = _lugar_para(_texto_beat(b) + " " + contexto, cat, evitar={previa})
                        log("🎯 Coherencia: bloque %d no habla de %s → %s" % (i, quien, ("pongo " + lugar) if lugar else "saco la foto " + im))
                        if lugar:
                            b["imagen"] = lugar; cambios += 1
                        else:
                            b.pop("imagen", None); sacadas += 1
        recientes += nombrados or ([persona_de(b["imagen"], cat)] if b.get("imagen") in cat and persona_de(b["imagen"], cat) else [])
    if cambios or sacadas:
        log("🎯 Coherencia de fotos: %d cambiadas, %d sacadas" % (cambios, sacadas))
    return cat


def sin_recortes(g, cat):
    """ESTILO SERIO: nada de personas recortadas; cada bloque usa una FOTO COMPLETA de calidad (se anima con zoom lento).
    Si la persona tiene fotos completas propias, se usa la menos usada; si no, se busca una libre (Wikipedia/Commons) y
    queda guardada. Si no hay ninguna, el bloque queda sin foto (fondo de color) antes que mostrar un recorte."""
    cambios = 0
    buscadas = {}
    for b in g.get("beats", []):
        im = b.get("imagen")
        if not im or (cat.get(im) or {}).get("tipo") != "recorte":
            continue
        quien = persona_de(im, cat)
        nuevo = None
        if quien:
            completas = [k for k in _fotos_de(quien, cat) if cat[k].get("tipo") != "recorte"]
            if completas:
                nuevo = menos_usada(completas)
            else:
                if quien not in buscadas:
                    buscadas[quien] = None
                    try:
                        from . import bancos
                        from .fotos import PERSONAS
                        nombre = next((n.split(" (")[0] for n, (k, _) in PERSONAS.items() if k == quien), quien.replace("-", " ").title())
                        n = bancos.foto_persona(nombre)
                        if n:
                            cat[n] = bancos.catalogo()[n]
                            buscadas[quien] = n
                    except Exception as e:
                        log("Foto completa de %s no disponible: %s" % (quien, str(e)[:100]))
                nuevo = buscadas[quien]
        if nuevo:
            b["imagen"] = nuevo
        else:
            b.pop("imagen", None)
        cambios += 1
    if cambios:
        log("Estilo serio: %d recortes reemplazados por fotos completas" % cambios)
    return cat


# ---------------------------------------------------------------------------
# VARIAS IMÁGENES POR BLOQUE: la imagen cambia cada ~2,5 s con lo que se va diciendo (fotos y tomas de video)
# ---------------------------------------------------------------------------
def _segundos(b):
    return len(re.findall(r"\w+", str(b.get("voz", "")))) / 2.6


def sumar_extras(g, cat, cada=2.6, tope=3):
    """A cada bloque con foto que dure más de ~4 s le suma imágenes relacionadas con lo que dice ESE bloque:
    1) tomas de video aprobadas de la persona o el tema, 2) otras personas que se nombran, 3) otra foto de la misma
    persona, 4) un lugar o tema. Nunca repite una imagen dentro del mismo video."""
    usadas = {b.get("imagen") for b in g.get("beats", []) if b.get("imagen")}
    try:
        from . import tomas
        aprobadas = tomas.catalogo()
    except Exception:
        tomas, aprobadas = None, {}
    from . import escenas
    total = 0
    for b in g.get("beats", []):
        b.pop("extras", None)
        if b.get("visual") == "clip":
            continue
        tn = escenas.tono(_texto_beat(b))
        if tn:
            b["tono"] = tn       # sepia si habla del pasado, blanco y negro si es grave
        if not b.get("imagen") and b.get("visual") in ("gancho", "ironia") and not os.environ.get("VL_SIN_RED"):
            esc = escenas.escena(_texto_beat(b))      # bloque sin foto que habla de algo concreto: la escena es su imagen
            if esc:
                try:
                    from . import bancos
                    k = bancos.escena_ia(esc["q"], evitar=usadas)
                    if k:
                        cat[k] = bancos.catalogo()[k]; b["imagen"] = k; usadas.add(k)
                except Exception:
                    pass
        if not b.get("imagen"):
            continue
        c_b = 1.6 if b.get("visual") == "gancho" else cada   # el gancho cambia más rápido: los primeros 3 s deciden si se queda
        n = min(tope, int(_segundos(b) / c_b + 0.35) - 1)
        if n <= 0:
            continue
        texto = _texto_beat(b)
        cands = []
        if tomas and aprobadas:
            # VIDEO primero (movimiento real): de quien se nombra o, si no se nombra a nadie, de quien está en la foto.
            # Antes nunca salían: las tomas no estaban en el catálogo de fotos y el filtro de abajo las descartaba.
            tks = [k for k in tomas.para(texto, aprobadas) if k not in usadas]
            quien0 = persona_de(b["imagen"], cat)
            if not tks and quien0:
                tks = [k for k, v in aprobadas.items() if v.get("persona") == quien0 and k not in usadas]
                tks = [menos_usada(tks)] if tks else []
            for k in tks[:1]:
                cat[k] = aprobadas[k]
                cands.append(k)
        esc = escenas.escena(texto)
        if esc and not os.environ.get("VL_SIN_RED"):     # se habla de cárcel → una celda; de inflación → una góndola
            try:
                from . import bancos
                k = bancos.escena_ia(esc["q"], evitar=usadas | set(cands))
                if k:
                    cat[k] = bancos.catalogo()[k]
                    cands.append(k)
            except Exception as e:
                log("Escena %s no disponible: %s" % (esc["clave"], str(e)[:80]))
        quien = persona_de(b["imagen"], cat)
        for clave in personas_en(texto):
            if clave != quien:
                fs = [k for k in _fotos_de(clave, cat) if k not in usadas and cat[k].get("tipo") != "recorte"]
                if not fs:
                    fs = [k for k in alternativas(clave, cat) if k not in usadas and (cat.get(k) or {}).get("tipo") != "recorte"]
                if fs:
                    cands.append(menos_usada(fs))
        if quien:
            fs = [k for k in _fotos_de(quien, cat) if k not in usadas and k not in cands and cat[k].get("tipo") != "recorte"]
            if fs:
                cands.append(menos_usada(fs))
        lug = _lugar_para(texto, cat, evitar=usadas | set(cands))
        if lug:
            cands.append(lug)
        elegidas = []
        for k in cands:
            if k and k not in usadas and k not in elegidas and k in cat:
                elegidas.append(k)
            if len(elegidas) >= n:
                break
        if elegidas:
            b["extras"] = elegidas
            usadas.update(elegidas)
            total += len(elegidas)
    if total:
        log("Dinámica: %d imágenes extra relacionadas con lo que se dice" % total)
    return cat


def extras_spec(b, rutas, cat):
    """Lo que el motor necesita de cada imagen extra (las tomas de video llevan su tira de cuadros)."""
    out = []
    for k in b.get("extras") or []:
        if k in rutas and k in cat:
            e = {"src": rutas[k], "tipo": cat[k].get("tipo", "fondo")}
            e["persona"] = bool(persona_de(k, cat) or cat[k].get("persona"))
            if e["persona"] and e["tipo"] != "toma":
                e["cara"] = cara(os.path.join(MOTOR, rutas[k]))
            if e["tipo"] == "toma":
                e.update({x: cat[k][x] for x in ("cols", "n", "fps") if x in cat[k]})
            if cat[k].get("credito"):
                e["credito"] = cat[k]["credito"]
            out.append(e)
    return out


# ---------------------------------------------------------------------------
# DÓNDE ESTÁ LA CARA: para que ningún texto la tape y que ningún encuadre la corte
# ---------------------------------------------------------------------------
_CARAS = {}


def cara(ruta):
    """[x, y, ancho, alto] de la cara más grande, en fracciones de la foto (0 a 1), o None si no hay cara clara.
    Usa el detector de caras de OpenCV (gratis, local). Se guarda en memoria para no repetir."""
    if not ruta or not os.path.exists(ruta):
        return None
    if ruta in _CARAS:
        return _CARAS[ruta]
    res = None
    try:
        import cv2
        img = cv2.imread(ruta)
        if img is not None:
            g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            esc = 900.0 / max(g.shape)
            if esc < 1:
                g = cv2.resize(g, None, fx=esc, fy=esc)
            H, W = g.shape
            minimo = int(0.06 * min(H, W))
            for xml in ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml"):
                det = cv2.CascadeClassifier(cv2.data.haarcascades + xml)
                fs = det.detectMultiScale(g, 1.1, 6, minSize=(minimo, minimo))
                if len(fs):
                    x, y, w, h = max(fs, key=lambda f: f[2] * f[3])
                    res = [round((x + w / 2) / W, 3), round((y + h / 2) / H, 3), round(w / W, 3), round(h / H, 3)]
                    break
    except Exception as e:
        log("Detector de caras no disponible:", str(e)[:100])
    _CARAS[ruta] = res
    return res


# ───────────── VERIFICACIÓN FINAL DE CADA FOTO (la IA la mira, varias veces si hace falta) ─────────────
_VERIF = os.path.join(RAIZ, "datos", "fotos_verificadas.json")


def _b64(ruta, lado=512):
    import base64
    from io import BytesIO
    from PIL import Image
    im = Image.open(ruta).convert("RGB"); im.thumbnail((lado, lado))
    buf = BytesIO(); im.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


def _base(k):
    return k[:-5] if k.endswith("-foto") else k


def _referencia(clave, cat, distinta):
    """Una foto PROPIA (de la biblioteca fotos/, elegida a mano) de la persona, para comparar caras. Nunca una bajada sola,
    y nunca la misma foto (ni su recorte)."""
    otra = lambda k: _base(k) != _base(distinta)
    fs = [k for k in _fotos_de(clave, cat) if otra(k) and not k.startswith("auto-") and cat[k].get("tipo") != "recorte"]
    fs = fs or [k for k in _fotos_de(clave, cat) if otra(k) and not k.startswith("auto-")]
    for k in fs:
        ruta = os.path.join(RAIZ, cat[k]["archivo"])
        if os.path.exists(ruta):
            return ruta
    return None


def _nombre_de(clave):
    from .fotos import PERSONAS
    return next((n.split(" (")[0] for n, (k, _) in PERSONAS.items() if k == clave), clave.replace("-", " ").title())


def _mirar(im, cat, texto, clave, c, memo, cuenta):
    """¿La foto 'im' sirve para este momento del video? True / False / None (no se pudo mirar).
    Si se espera una persona, la IA la compara con una foto propia de esa persona (o con lo que sabe de ella)."""
    ruta = os.path.join(RAIZ, (cat.get(im) or {}).get("archivo", ""))
    if not os.path.exists(ruta):
        return False
    llave = "%s|%s" % (im, clave or "")
    if clave and memo.get(llave) is False:              # un rechazo no cambia: se recuerda
        return False
    if clave and memo.get(llave + "|v2") is True:       # ya la confirmaron DOS revisiones independientes
        return True
    if cuenta[0] <= 0:
        return None                                    # sin revisar = no se publica (ver verificar_fotos)
    from .portadas import _gemini_vision
    partes = [{"inlineData": {"mimeType": "image/jpeg", "data": _b64(ruta)}}]
    if clave:
        nombre = _nombre_de(clave)
        ref = _referencia(clave, cat, im)
        if ref:
            partes.append({"inlineData": {"mimeType": "image/jpeg", "data": _b64(ref, 384)}})
        # 13/12 (dueño: "las imágenes deben ser cotejadas con otras… no se puede publicar fotos de alguien que no es"):
        # además de la foto propia, fotos de REFERENCIA de Wikipedia/Wikidata (solo para comparar; nunca se publican).
        from .bancos import referencias
        externas = referencias(nombre)
        for x in externas:
            partes.append({"inlineData": {"mimeType": "image/jpeg", "data": x}})
        if not ref and not externas:
            log("🔍 Foto %s: no hay ninguna foto de referencia de %s para cotejar la cara: no se usa" % (im, nombre))
            return None
        n_ref = (1 if ref else 0) + len(externas)
        pedido = ("La PRIMERA foto se va a mostrar en un video mientras se habla de %s. %s"
                  "¿La primera foto muestra CLARAMENTE a %s (no a otra persona, no un homónimo, no un cartel ni un dibujo)? "
                  "Además, ¿hay algo ofensivo o de mal gusto (víctimas, desaparecidos, memoriales, muerte, heridos, niños, desnudos), o la foto está espejada o al revés (letras o carteles invertidos)? Si es así, ofensiva=true. "
                  "Respondé SOLO un JSON {\"es\": true|false, \"ofensiva\": true|false, \"motivo\": \"...\"}."
                  % (nombre, ("Las otras %d fotos son fotos de REFERENCIA seguras de %s: compará la CARA (rasgos, forma de la cara, ojos, "
                              "nariz, boca, orejas, línea del pelo), no la ropa ni el fondo; si no es la misma cara, es NO. " % (n_ref, nombre)),
                     nombre))
    else:
        pedido = ("Esta foto se va a mostrar en un video de humor político mientras la voz dice: «%s».\n"
                  "¿La foto ILUSTRA de forma directa y reconocible lo que se dice (la persona, el lugar, el objeto o la situación)? "
                  "Sé exigente: el espectador la ve 2 segundos en el celular y tiene que entender al instante qué es y por qué está. "
                  "Es NO si: es un paisaje, un camino, árboles o algo de campo que no tiene que ver; es un primer plano de un objeto "
                  "que no se reconoce (un borrador, una textura, un detalle); está abandonada, rota o con grafitis sin que el texto "
                  "lo diga; es de otro país sin motivo; o solo se relaciona de forma vaga o forzada. Ante la duda, es NO "
                  "(en ese caso el sistema pone un dibujo hecho a medida, que es mejor que una foto que no se entiende). Si muestra a una persona "
                  "reconocible que no se nombra ni tiene que ver, es NO. Si el texto nombra a alguien y la foto muestra a una persona, "
                  "tiene que ser EXACTAMENTE esa persona: cuidado con los homónimos (el José López exfuncionario argentino NO es "
                  "José López Portillo). Si no estás seguro de quién es, es NO. ¿Hay algo ofensivo o de mal gusto (víctimas, desaparecidos, "
                  "memoriales, muerte, heridos, niños, desnudos) o la foto está espejada o al revés (letras o carteles invertidos)? Respondé SOLO un JSON {\"es\": true|false, \"ofensiva\": true|false, "
                  "\"motivo\": \"...\"}." % texto[:400])
    partes.append({"text": pedido})

    def una(salto):
        """Una revisión. salto 0 y 1 = modelos y claves distintos (opiniones independientes)."""
        if cuenta[0] <= 0:
            return None, "sin presupuesto"
        cuenta[0] -= 1
        err = ""
        for intento in range(3):      # si la IA está saturada o sin cupo un momento, se espera y se vuelve a mirar
            try:
                txt = _gemini_vision(partes, c, salto=salto)
                m = re.search(r"\{.*\}", txt, re.S)
                j = json.loads(m.group(0)) if m else {}
                if "es" not in j:
                    return None, "sin respuesta clara"
                return bool(j.get("es")) and not j.get("ofensiva"), str(j.get("motivo", ""))[:120]
            except Exception as e:
                err = str(e)[:120]
                import time
                time.sleep(15 * (intento + 1))
        return None, err

    # DOBLE VERIFICACIÓN (regla del dueño, 09/12): una foto sale solo si DOS revisiones independientes dicen que sí.
    # Si cualquiera dice que no, se rechaza. Si alguna no se pudo hacer, queda sin confirmar y NO se publica.
    n = max(2, int((c.get("verificacion") or {}).get("confirmaciones", 2)))
    for k in range(n):
        ok, motivo = una(k)
        if ok is None:
            log("🔍 Foto %s sin confirmar (revisión %d de %d: %s): no se usa" % (im, k + 1, n, motivo))
            return None
        if not ok:
            if clave:
                memo[llave] = False
            log("🔍 Foto rechazada %s en la revisión %d de %d (%s): %s" % (im, k + 1, n, _nombre_de(clave) if clave else "escena", motivo))
            return False
    if clave:
        memo[llave + "|v2"] = True
    return True


def verificada(im, cat, clave=None, texto="", c=None, presupuesto=6):
    """True solo si la foto quedó confirmada por las revisiones independientes (para los lugares fuera del guion:
    caras de los clips de audio, fondo de las placas)."""
    from .comun import leer_json, guardar_json, cfg
    c = c or cfg()
    memo = leer_json(_VERIF, {})
    try:
        ok = _mirar(im, cat, texto, clave, c, memo, [presupuesto])
    except Exception as e:
        log("🔍 No pude verificar %s: %s" % (im, str(e)[:100])); ok = None
    guardar_json(_VERIF, dict(list(memo.items())[-5000:]))
    return ok is True




def verificar_fotos(g, cat, c, contexto="", presupuesto=120):   # 2 revisiones por foto
    """ÚLTIMO CONTROL antes de armar el video: cada foto (la principal de cada bloque y las extra) la mira la IA.
    - foto de una persona → se compara con una foto propia de esa persona: tiene que ser ella (no un homónimo);
    - foto de un lugar u objeto → tiene que tener que ver con lo que se dice en ese momento;
    - nada ofensivo.
    Si no pasa, se prueba con OTRA foto de la misma persona (hasta 4 intentos) o se busca otra escena; si ninguna pasa,
    el bloque queda sin esa foto. Mejor sin foto que con la equivocada. (09/12: salieron José López Portillo por José López
    y un cartel de desaparecidos.)"""
    from .comun import leer_json, guardar_json
    memo = leer_json(_VERIF, {})
    cuenta = [presupuesto]
    usadas = set()
    cambios = sacadas = 0

    def reemplazo(im, b, clave, texto):
        nonlocal cambios
        probadas = {im}
        if clave:
            pool = [k for k in alternativas(clave, cat) if k not in usadas and cat.get(k, {}).get("tipo") != "recorte"
                    and _base(k) != _base(im)]   # la misma foto en otro formato no cuenta como otra
            pool.sort(key=lambda k: k.startswith("auto-"))      # primero las propias
            for k in pool[:5]:
                if k in probadas:
                    continue
                probadas.add(k)
                if _mirar(k, cat, texto, clave, c, memo, cuenta) is True:
                    cambios += 1
                    log("🔍 Cambié %s por %s (sí es %s)" % (im, k, _nombre_de(clave)))
                    return k
            return None
        from . import escenas
        esc = escenas.escena(texto)
        if esc and not os.environ.get("VL_SIN_RED"):
            try:
                from . import bancos
                for _ in range(3):
                    k = bancos.escena_ia(esc["q"], evitar=usadas | probadas)
                    if not k or k in probadas:
                        break
                    cat[k] = bancos.catalogo()[k]; probadas.add(k)
                    if _mirar(k, cat, texto, None, c, memo, cuenta) is True:
                        cambios += 1
                        return k
            except Exception as e:
                log("Escena de reemplazo no disponible: %s" % str(e)[:80])
        return None

    for b in g.get("beats", []):
        if b.get("visual") == "clip":
            continue
        texto = _texto_beat(b) + " " + contexto[:200]
        nombrados = personas_en(_texto_beat(b))
        for campo in ("imagen", "extras"):
            lista = [b.get("imagen")] if campo == "imagen" else list(b.get("extras") or [])
            nuevas = []
            for im in lista:
                if not im or im not in cat or str(im).startswith("toma-"):
                    nuevas.append(im); continue
                clave = persona_de(im, cat)
                ok = _mirar(im, cat, texto, clave, c, memo, cuenta)
                if ok is not True:      # rechazada O sin confirmar: se busca otra confirmada, y si no hay, va sin foto
                    nuevo = reemplazo(im, b, clave or (nombrados[0] if nombrados and im.startswith("auto-") and
                                                         any(p in im for p in nombrados[0].split("-")) else None), texto)
                    if nuevo:
                        nuevas.append(nuevo); usadas.add(nuevo)
                    else:
                        sacadas += 1
                        log("🔍 Sin foto correcta para: %s" % _texto_beat(b)[:80])
                    continue
                nuevas.append(im); usadas.add(im)
            if campo == "imagen":
                if nuevas and nuevas[0]:
                    b["imagen"] = nuevas[0]
                else:
                    b.pop("imagen", None)
            else:
                nuevas = [x for x in nuevas if x]
                if nuevas:
                    b["extras"] = nuevas
                else:
                    b.pop("extras", None)
    guardar_json(_VERIF, dict(list(memo.items())[-5000:]))
    log("🔍 Fotos con doble verificación: %d revisiones, %d cambiadas, %d sacadas (lo no confirmado no sale)" % (presupuesto - cuenta[0], cambios, sacadas))
    return cat
