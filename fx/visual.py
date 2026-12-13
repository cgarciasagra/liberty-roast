# -*- coding: utf-8 -*-
"""
VISUAL · elige qué se ve en cada bloque y arma el "spec" para el motor.
REGLAS DEL DUEÑO (12/12) para TODA imagen de un reel:
  · PERSONAS: foto profesional y real del protagonista con el CUERPO RECORTADO, puesta sobre el fondo que pide el guionista
    para ese bloque ("lugar"; si no lo pidió, la escena de lo que dice el bloque). Si no hay recorte que pase el control:
    toma de video HD aprobada → foto → toma vieja. Nunca dibujos de personas reales.
  · LUGARES, OBJETOS Y SITUACIONES: imagen hiperrealista y cinematográfica hecha a medida por Cloudflare según lo que dice el
    guion (después, escenas aprobadas a mano o tomas propias). Nunca fotos buscadas al azar en internet.
  · COHERENCIA: ninguna imagen sin apoyo en lo que dice el bloque. Un bloque sin imagen propia NO hereda la del anterior ni
    toma prestada una de después: va el fondo animado de la marca con la palabra en pantalla.
Nunca la misma imagen dos veces en un reel; entre reels, la menos usada.
"""
import os, re, json, glob, math, random
from vl.comun import RAIZ, norm, slug, log
from . import canal, nombres

HD = os.path.join(RAIZ, "tomas_hd")
MARCO_TV = [0.06, 0.10, 0.06, 0.21]      # se descartan bordes: logos de canal, zócalos y subtítulos quemados


_VACIAS_AC = {"que", "con", "para", "por", "los", "las", "del", "una", "uno", "pero", "como", "mas", "más", "sus", "este", "esta",
              "the", "and", "for", "with", "that", "this", "from"}


def _cada_3s(beats, maximo=3.0):
    """11/12 (regla del dueño): NINGUNA imagen más de 3 s en pantalla. Se pedía una imagen cada 3 s, pero si el buscador
    conseguía menos (o el bloque heredaba la anterior) una foto podía quedar 6 u 8 s. Control final, sin gastar IA:
      1) se suman imágenes de los bloques vecinos que sean del MISMO tipo (la misma persona, o escenas si el bloque no
         muestra a nadie: nunca la cara de alguien en un bloque que no lo nombra);
      2) si igual faltan, se repite una del bloque con otro encuadre (el motor la muestra con otro movimiento y transición).
    Las citas (clip) no se tocan: tienen su propio video o sus caras rotando cada 2,4 s."""
    for i, x in enumerate(beats):
        ms = x.get("media") or []
        if x.get("tipo") == "clip" or not ms:
            continue        # las tomas de video también cuentan: una de 3 s en un bloque de 8 s se repetiría en bucle
        dur = max(0.5, x["t1"] - max(0, x["t0"]))
        falta = min(7, math.ceil(dur / maximo)) - len(ms)
        if falta <= 0:
            continue
        persona = ms[0].get("_persona") or ""
        ya = {m.get("_k") or m.get("src") for m in ms}
        vecinos = sorted((j for j in range(len(beats)) if j != i and beats[j].get("tipo") != "clip"), key=lambda j: abs(j - i))
        for j in vecinos:
            for m in beats[j].get("media") or []:
                k = m.get("_k") or m.get("src")
                if falta <= 0 or k in ya or m.get("sin_bucle") or (m.get("_persona") or "") != persona:
                    continue
                n = dict(m); n.pop("_heredada", None)
                ms.append(n); ya.add(k); falta -= 1
        base = [m for m in ms if not m.get("sin_bucle")] or ms
        v = 0
        while falta > 0 and base:
            n = dict(base[v % len(base)])
            fc = list(n.get("foco") or [0.5, 0.4])
            n["foco"] = [min(0.8, max(0.2, fc[0] + (0.14 if v % 2 == 0 else -0.14))), min(0.7, max(0.25, fc[1] + 0.06))]
            n["inicio"] = (n.get("inicio") or 0) + 1.3
            ms.append(n); falta -= 1; v += 1
        x["media"] = ms


def acentos_en_pantalla(pantalla, acentos, siempre=False):
    """11/12: las palabras a resaltar tienen que estar EN el texto de pantalla, tal cual (el motor compara palabra por palabra).
    Antes la IA marcaba 'careta' o 'baño de sangre' y no se resaltaba nada. Una frase se parte en palabras; las que no están
    se descartan; en el gancho, si no queda ninguna, se resalta la palabra más fuerte (la más larga que no sea de relleno)."""
    from vl.comun import norm
    limpio = lambda w: re.sub(r"[¿?¡!.,;:\"“”*]", "", w).lower()
    toks = [limpio(w) for w in str(pantalla or "").split() if limpio(w)]
    por_norm = {norm(t): t for t in toks}
    out = []
    for a in acentos or []:
        for w in str(a).split():
            t = por_norm.get(norm(limpio(w)))
            if t and t not in out:
                out.append(t)
    if not out and siempre:
        cand = [t for t in toks if len(t) >= 4 and norm(t) not in _VACIAS_AC]
        if cand:
            out = [max(cand, key=len)]
    return out[:3]


def _toks(s):
    return {t for t in re.findall(r"[a-z0-9]+", norm(s or "").replace("-", " ")) if len(t) > 2}


def tomas_hd():
    """Índice de tomas HD: se arma solo con los archivos de tomas_hd/ (el nombre dice quién o qué es).
    tomas_hd/indice.json puede agregar crédito, marco, foco o 'bloqueada': true."""
    extra = {}
    try:
        extra = json.load(open(os.path.join(HD, "indice.json"), encoding="utf-8"))
    except Exception:
        pass
    out = {}
    for f in sorted(glob.glob(os.path.join(HD, "*.mp4"))):
        k = os.path.splitext(os.path.basename(f))[0]
        # nombre "persona__detalle.mp4" (ej. javier-milei__cadena-nacional) o "tema.mp4" (ej. congreso-exterior, billetes)
        persona = k.split("__")[0] if "__" in k else ""
        v = {"archivo": f, "persona": persona, "toks": _toks(persona) if persona else _toks(k), "credito": "", "marco": MARCO_TV, "tv": True}
        v.update(extra.get(k) or {})
        if v.get("bloqueada"):
            continue
        out[k] = v
    return out


def _persona_toks(persona):
    t = _toks(persona)
    return {x for x in t if x not in ("de", "la", "del")}


def _coincide(toks_persona, toks_archivo):
    """Misma persona SOLO si están TODOS sus nombres (nombre y apellido). Antes alcanzaba con uno:
    'sergio-massa' encontraba a Sergio Berni y 'cristina-kirchner' a Máximo Kirchner. Mostrar a la persona equivocada
    junto a un dato o una frase es el peor error posible (y una denuncia)."""
    return bool(toks_persona) and toks_persona <= toks_archivo


# 12/12: fotos que no se usan para componer (heridas, enfermedad, velorios): el chiste lo hace la composición, nunca el
# cuerpo de la persona (regla del canal). Salió Néstor con la herida de la frente al lado de "usaban a los abuelos".
FOTO_SENSIBLE = re.compile(r"herid|sangr|golpe|lastim|hospital|internad|enferm|velorio|ataud|funeral|muerte|cajon", re.I)



PRESUPUESTO_DIBUJOS_S = 7 * 60    # 13/12: tope de tiempo de imágenes IA por reel (la tarea tiene 40 min en total)
MAX_RECHAZOS_DIBUJOS = 6

class Elector:
    def __init__(self, c):
        self.c = c
        self.usados = set()
        self.fallidas = set()
        self.sin_cara = set()
        self.contexto = ""
        self.idioma = canal.idioma(c)
        self.hd = tomas_hd()
        try:
            from vl import imagenes
            self.im = imagenes
            self.cat = imagenes.catalogo()
        except Exception:
            self.im, self.cat = None, {}
        try:
            self.viejas = json.load(open(os.path.join(RAIZ, "tomas", "indice.json"), encoding="utf-8"))
        except Exception:
            self.viejas = {}

    def _libre(self, ruta):
        return ruta and ruta not in self.usados and os.path.exists(ruta)

    def _tomar(self, m):
        self.usados.add(m["src"])
        if m.get("_libre"):
            self.usados.add(m.pop("_libre"))       # recorte preparado: cuenta como usada la foto original
        return m

    def video_hd(self, persona=None, escena=None):
        tp, te = _persona_toks(persona or ""), _toks(escena or "")
        cands = []
        for k, v in self.hd.items():
            if not self._libre(v["archivo"]):
                continue
            if tp and v["persona"] and _coincide(tp, v["toks"]):
                cands.append(v)
            elif not tp and not v["persona"] and te and v["toks"] and v["toks"] <= te:   # una escena nunca muestra a una persona; y
                # la toma tiene que ser de ESO (todas las palabras de su nombre en la escena pedida), no de algo que comparte una palabra
                cands.append(v)
        if not cands:
            return None
        if tp and len({c["persona"] for c in cands}) > 1:      # nombre ambiguo (ej. 'milei'): no se adivina
            return None
        v = random.choice(cands)
        return self._tomar({"src": v["archivo"], "tipo": "video", "marco": v.get("marco", MARCO_TV), "foco": v.get("foco", [.5, .42]),
                            "credito": v.get("credito", ""), "inicio": round(random.uniform(0, 2.5), 2), "_k": "hd:" + os.path.basename(v["archivo"])})

    def foto(self, persona, recorte=False):
        if not self.im:
            return None
        claves = [k for k, v in self.cat.items() if (self.im.persona_de(k, self.cat) or "") == persona
                  and (v.get("tipo") == "recorte") == recorte and self._libre(os.path.join(RAIZ, v["archivo"]))]
        claves = [k for k in claves if not FOTO_SENSIBLE.search(k)] or claves   # sin heridas ni hospitales si hay otra
        if not claves:
            tp = _persona_toks(persona)
            claves = [k for k, v in self.cat.items() if (v.get("tipo") == "recorte") == recorte and _coincide(tp, _toks(k))
                      and self._libre(os.path.join(RAIZ, v["archivo"]))]
            quienes = {self.im.persona_de(k, self.cat) or k for k in claves}
            if len(quienes) > 1:
                log("Nombre ambiguo '%s' (%s): no muestro a nadie" % (persona, ", ".join(sorted(quienes))[:120]))
                return None
        if not claves:
            return None
        if recorte:
            # 11/12 (dueño): misma técnica que las placas. El recorte se limpia (sin restos del fondo viejo), se queda con
            # cabeza y torso y se funde abajo; si no tiene calidad (fantasmas, dos personas, chico) no se usa y el bloque
            # va con la foto o el video de la persona. Se prueban hasta 4 recortes.
            from vl import placas
            dest_dir = os.path.join(RAIZ, "salida", "_recortes_reel")
            os.makedirs(dest_dir, exist_ok=True)
            resto = list(claves)
            for _ in range(min(15, len(resto))):       # muchos recortes viejos no pasan el control: se prueban varios
                k = self.im.menos_usada(resto); resto.remove(k)
                dest = os.path.join(dest_dir, re.sub(r"[^\w-]", "_", k)[:80] + ".png")
                try:
                    if placas._recorte_listo(k, self.cat, dest):
                        v = self.cat[k]
                        return self._tomar({"src": dest, "tipo": "recorte", "credito": v.get("credito", ""), "_k": k,
                                            "_libre": os.path.join(RAIZ, v["archivo"])})
                except Exception as e:
                    log("Recorte no disponible (%s): %s" % (k, str(e)[:100]))
                self.usados.add(os.path.join(RAIZ, self.cat[k]["archivo"]))
            return None
        k = self.im.menos_usada(claves)
        v = self.cat[k]
        ruta = os.path.join(RAIZ, v["archivo"])
        m = {"src": ruta, "tipo": "recorte" if recorte else "foto", "credito": v.get("credito", ""), "_k": k}
        if not recorte:
            try:
                cara = self.im.cara(ruta)
                if cara:
                    m["foco"] = [cara[0], cara[1]]
            except Exception:
                pass
        return self._tomar(m)

    def objeto(self, desc):
        """11/12 (dueño): un OBJETO que cuenta la idea (una máquina de contar billetes, un bolso con dólares, una tijera
        gigante), dibujado por Cloudflare, sin fondo, para ponerlo DENTRO de la escena. Se guarda y se reutiliza: el mismo
        objeto no se vuelve a dibujar. Nunca en la mano de una persona real."""
        desc = re.sub(r"\s+", " ", (desc or "").strip().lower())
        if not desc or getattr(self, "_sin_objetos", False):
            return None
        carpeta = os.path.join(RAIZ, "fotos", "_objetos")
        os.makedirs(carpeta, exist_ok=True)
        dest = os.path.join(carpeta, slug(desc, 50) + ".png")
        if not os.path.exists(dest):
            import time as _t
            if getattr(self, "_t_dib", 0.0) > PRESUPUESTO_DIBUJOS_S:   # 13/12: el mismo tope de tiempo que las imágenes IA
                self._sin_objetos = True; return None
            t0 = _t.monotonic()
            try:
                return self._objeto_nuevo(desc, dest)
            finally:
                self._t_dib = getattr(self, "_t_dib", 0.0) + _t.monotonic() - t0
        from vl import dibujos
        return {"src": dest, "tipo": "recorte", "credito": dibujos.CREDITO, "_k": "obj:" + os.path.basename(dest)}

    def _objeto_nuevo(self, desc, dest):
        try:
            from vl import dibujos, bancos, imagenes
            if not dibujos.activo() or os.environ.get("VL_SIN_RED"):
                self._sin_objetos = True; return None
            # hiperrealista y limpio (no foto vieja): fotografía publicitaria de producto, todo en positivo (Flux)
            k = dibujos.dibujar(desc + ", one single object, centered and complete in frame, high-end commercial product "
                                "photography, ultra detailed crisp textures, sharp focus, softbox studio lighting, modern and new, "
                                "vivid true-to-life colors, isolated on a seamless plain light grey studio backdrop")
            if not k:
                self._sin_objetos = True; return None
            cat = bancos.catalogo()
            if os.environ.get("GEMINI_API_KEY") and self.im and self.im.verificada(
                    k, cat, None, "Tiene que verse SOLO este objeto, como una foto real actual y nítida (no un dibujo, no una "
                    "foto vieja o gastada): %s. Si hay personas, manos, banderas o letras, NO sirve." % desc, self.c) is not True:
                log("🧰 Objeto IA descartado por la verificación: %s" % desc); return None
            quitar = imagenes._rembg()
            if not quitar:
                return None
            from PIL import Image
            im = Image.open(os.path.join(RAIZ, cat[k]["archivo"])).convert("RGBA")
            rec = quitar(im)
            bb = rec.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
            if not bb or (bb[2] - bb[0]) * (bb[3] - bb[1]) < 0.06 * im.size[0] * im.size[1]:
                log("🧰 El objeto no se pudo recortar bien: %s" % desc); return None
            rec.crop(bb).save(dest)
            log("🧰 Objeto nuevo armado con IA y sin fondo: %s" % desc)
        except Exception as e:
            log("🧰 Objeto no disponible (%s): %s" % (desc, str(e)[:120]))
            return None
        from vl import dibujos
        return {"src": dest, "tipo": "recorte", "credito": dibujos.CREDITO, "_k": "obj:" + os.path.basename(dest)}

    def _recorte_gesto(self, persona, patrones):
        """Un recorte limpio de la persona, priorizando los gestos pedidos (ej. distraído para el que está atrás)."""
        if not self.im:
            return None
        claves = [k for k, v in self.cat.items() if (self.im.persona_de(k, self.cat) or "") == persona and v.get("tipo") == "recorte"
                  and self._libre(os.path.join(RAIZ, v["archivo"])) and not FOTO_SENSIBLE.search(k)]
        orden = [k for pt in patrones for k in claves if re.search(pt, k)]
        orden += [k for k in claves if k not in orden]
        from vl import placas
        dest_dir = os.path.join(RAIZ, "salida", "_recortes_reel")
        os.makedirs(dest_dir, exist_ok=True)
        for k in orden[:15]:
            dest = os.path.join(dest_dir, re.sub(r"[^\w-]", "_", k)[:80] + ".png")
            try:
                if placas._recorte_listo(k, self.cat, dest):
                    self.usados.add(os.path.join(RAIZ, self.cat[k]["archivo"]))
                    return {"src": dest, "tipo": "recorte", "credito": self.cat[k].get("credito", ""), "_k": k}
            except Exception as e:
                log("Recorte no disponible (%s): %s" % (k, str(e)[:100]))
        return None

    def vieja(self, persona=None, escena=None):
        tp, te = _persona_toks(persona or ""), _toks(escena or "")
        cands = []
        for k, v in self.viejas.items():
            ruta = os.path.join(RAIZ, v.get("archivo", ""))
            if not self._libre(ruta):
                continue
            if (tp and v.get("persona") and _coincide(tp, _toks(v.get("persona") or ""))) or (not tp and not v.get("persona") and te and v.get("tema") and v["tema"] in te):
                cands.append((k, v, ruta))
        if not cands:
            return None
        if tp and len({(x[1].get("persona") or "") for x in cands}) > 1:
            return None
        k, v, ruta = random.choice(cands)
        return self._tomar({"src": ruta, "tipo": "sprite", "cols": v.get("cols", 6), "n": v.get("n", 48), "fps": v.get("fps", 12),
                            "credito": v.get("credito", ""), "_k": k})

    def _pertinente(self, bancos, k, q):
        """La IA mira la foto CON lo que dice el bloque: si no tiene que ver con el tema, no se usa (muestra 3: un afiche
        de cine para hablar de emisión, un banco de otro país para el BCRA)."""
        try:
            from PIL import Image
            ruta = os.path.join(RAIZ, bancos.catalogo()[k]["archivo"])
            pedido = "%s. En ese momento el video dice: «%s». La foto tiene que ilustrar ESO de forma directa y " \
                     "reconocible para un argentino (o un estadounidense en Liberty); si es genérica, de otro país sin motivo, " \
                     "un afiche, una obra de arte o algo con texto que distraiga, NO es apta" % (q, (self.contexto or "")[:300])
            return bancos.es_apta(Image.open(ruta), pedido) is not False
        except Exception:
            return True

    def lugar(self, texto):
        """Foto del lugar nombrado (Casa Rosada, Congreso, Banco Central...) del catálogo propio."""
        if not self.im:
            return None
        k = None
        try:
            from vl.fotos import LUGARES
            t = norm(texto or "")
            for _, (clave, pats) in LUGARES.items():
                if clave == "marcha":      # "se paró la maquinita" no es un paro: solo con marcha/piquete/movilización explícitos
                    pats = [x for x in pats if "paro" not in x]
                if any(re.search(norm(x), t) for x in pats):
                    fotos = [f for f in self.im._fotos_de(clave, self.cat)
                             if self._libre(os.path.join(RAIZ, self.cat.get(f, {}).get("archivo", "")))]
                    if fotos:
                        k = self.im.menos_usada(fotos)
                        break
        except Exception:
            return None
        v = self.cat.get(k) if k else None
        if not v:
            return None
        ruta = os.path.join(RAIZ, v["archivo"])
        if not self._libre(ruta) or v.get("tipo") == "recorte":
            return None
        if not self._ilustra(ruta, k):      # 12/12: "inflación" no alcanza para meter cualquier supermercado
            self.usados.add(ruta)
            return None
        return self._tomar({"src": ruta, "tipo": "foto", "credito": v.get("credito", ""), "_k": k})

    def foto_web(self, nombre):
        """Cara de una persona con nombre y apellido que no está en el catálogo: foto principal de su artículo de
        Wikipedia (o Commons con su apellido), con licencia libre y verificada por la IA (que sea esa persona).
        Queda guardada en fotos/_auto, así la próxima vez sale del catálogo."""
        nombre = nombres.corregir(nombre, self.idioma)
        if not self.im or len(nombre.split()) < 2 or nombre in self.sin_cara:
            return None
        try:
            from vl import bancos
            from . import caras
            k = caras.buscar(nombre)
            if not k:
                self.sin_cara.add(nombre)
                return None
            v = bancos.catalogo().get(k) or {}
            ruta = os.path.join(RAIZ, v.get("archivo", ""))
            if not v or not os.path.exists(ruta):
                return None
            m = {"src": ruta, "tipo": "foto", "credito": v.get("credito", ""), "_k": k}
            cara = None
            try:
                cara = self.im.cara(ruta)
                if cara:
                    m["foco"] = [cara[0], cara[1]]
            except Exception:
                pass
            if not cara:
                # 13/12: una foto guardada sin ninguna cara visible (así entró la planta "salvia" por Agustín Salvia) se
                # vuelve a mirar: si la IA no confirma que es la persona, se descarta para siempre y no se usa.
                try:
                    from PIL import Image
                    ok = bancos.es_la_persona(Image.open(ruta).convert("RGB"), nombre)
                except Exception:
                    ok = None
                if ok is not True:
                    bancos.descartar(k, "sin cara visible y la IA no confirmó que sea %s" % nombre)
                    self.sin_cara.add(nombre)
                    return None
            log("🧑 Cara de %s: %s" % (nombre, v.get("credito", "")[:70]))
            return m
        except Exception as e:
            log("Foto de %s: %s" % (nombre, str(e)[:100]))
            self.sin_cara.add(nombre)
            return None

    def banco(self, q):
        if not q or not self.im or q in self.fallidas:
            return None
        # gráficos de banco = curvas de otro país/otro dato con texto en inglés: parecen datos y no lo son.
        # Para eso está la tarjeta de dato; de fondo va el fondo animado de la marca.
        if re.search(r"chart|graph|gr[aá]fic|stock market|bolsa|index|curve|statistic|estad[ií]stic", q, re.I):
            return None
        # Commons para escenas genéricas trae cualquier cosa ("wind" → el afiche de Lo que el viento se llevó; "central bank"
        # → el de India): para escenas solo Pexels (fotos de stock reales). Sin clave de Pexels, fondo animado de la marca.
        # Pexels primero (fotos de stock reales); Commons también, pero SIEMPRE con el control de la IA de abajo
        # (_pertinente), que descarta lo que no ilustra lo que se dice. Sin ninguna foto el video queda estático.
        try:
            from vl import bancos
            original = bancos._bajar
            motores_escena = ((bancos._pexels,) if os.environ.get("PEXELS_API_KEY") else ()) + (bancos._commons,)
            bancos._bajar = lambda q_, ind, excluir=(), n_ya=0, motores=None, persona=None: \
                original(q_, ind, excluir, n_ya, motores=motores or motores_escena, persona=persona)
            try:
                k = bancos.buscar(q, evitar=[m for m in self.usados])
            finally:
                bancos._bajar = original
            if k and not self._pertinente(bancos, k, q):
                self.usados.add(os.path.join(RAIZ, bancos.catalogo()[k]["archivo"]))
                k = None
            if not k:
                self.fallidas.add(q)
                return None
            v = bancos.catalogo()[k]
            ruta = os.path.join(RAIZ, v["archivo"])
            if not self._libre(ruta):
                return None
            if _vieja_o_gris(ruta, v.get("credito", "")):
                # fotos de archivo en blanco y negro (radios de los años 30, NBC, Seattle Archives): de fondo de una
                # escena actual parecen de otro país y otra época. Mejor el fondo animado de la marca.
                log("🚫 Foto de archivo descartada para «%s»: %s" % (q, v.get("credito", "")[:60]))
                self.usados.add(ruta)
                return None
            return self._tomar({"src": ruta, "tipo": "foto", "credito": v.get("credito", ""), "_k": k})
        except Exception as e:
            log("Banco de imágenes:", str(e)[:100])
            self.fallidas.add(q)
            return None

    def para(self, imagen, tipo_bloque, n=1):
        """Las n imágenes de un bloque. Si el bloque es de una PERSONA: sus fotos reales (nunca dibujos de personas reales).
        Si es de una ESCENA (objeto, lugar, situación): self.escena(), que las arma del mismo tema y distintas entre sí."""
        imagen = imagen or {}
        persona = slug(imagen.get("persona") or "", 40) if imagen.get("persona") else ""
        escena = imagen.get("escena") or ""
        out = []
        if persona:
            for j in range(n):
                # 12/12 (dueño): la persona va SIEMPRE recortada (cuerpo y figura) sobre el fondo que ordena el guionista, en
                # todos los bloques. Solo si no hay un recorte que pase el control: video HD, foto, toma vieja.
                m = self.foto(persona, recorte=True) or self.video_hd(persona=persona) or self.foto(persona) \
                    or self.vieja(persona=persona) or (self.foto_web(nombres.legible(persona)) if j == 0 else None)
                if not m:
                    break
                if m["tipo"] == "recorte":
                    # el FONDO lo ordena el guionista ("lugar" o "escena" del bloque); si no lo pidió, la escena de lo que dice
                    # el bloque (hecha por Cloudflare). Nunca un fondo que no tenga que ver con lo que se dice.
                    lugar = imagen.get("lugar") or escena or self.describir(self.contexto or "") or ""
                    m["fondo"] = (self.escena(lugar, n=1) or [None])[0] if lugar else None
                    m["lado"] = random.choice([-1, 0, 1]) if tipo_bloque != "gancho" else 0
                    # 11/12 (dueño): el criticado aparece ATRÁS, más chico y apagado, con cara de distraído; si los dos chocan
                    # de igual a igual ("choque": "enfrentamiento"), la pantalla se parte con una grieta
                    p2 = slug(imagen.get("persona2") or "", 40) if imagen.get("persona2") else ""
                    if p2 and p2 != persona and j == 0:
                        m2 = self._recorte_gesto(p2, ("pensativ|distra|mirando|costado|duda|preocup|aburr|serio|seria|decepcion",
                                                      "sorprend|asombr|boca"))
                        if m2:
                            m["b"] = m2
                            m["duo"] = "grieta" if str(imagen.get("choque") or "").lower().startswith("enfrent") else "escena"
                            m["lado"] = 0
                out.append(m)
        if len(out) < n and escena:
            out += self.escena(escena, n=n - len(out))
        acusa = re.search(r"money|cash|dollar|bill|bag|briefcase|handcuff|prison|jail|bribe|plata|billete|bolso|esposas|carcel|coima",
                          imagen.get("objeto") or "", re.I)
        if out and imagen.get("objeto") and persona and acusa:
            log("⚖️ Objeto que acusa (%s) en un bloque con %s: no se pone junto a una persona real" % (imagen["objeto"], persona))
        elif out and imagen.get("objeto"):               # el objeto que cuenta la idea, dentro de la escena
            ob = self.objeto(imagen["objeto"])
            if ob:
                out[0]["objeto"] = ob
        elif not out and imagen.get("objeto") and not persona:
            # sin una escena que sirva: en vez de una imagen cualquiera, el OBJETO solo, grande, sobre el fondo de la marca
            ob = self.objeto(imagen["objeto"])
            if ob:
                ob["es_objeto"] = True
                out.append(ob)
        return out

    # ------------------------------------------------------------------
    # ESCENAS: lo que no es una persona (10/12, pedido del dueño)
    # ------------------------------------------------------------------
    # Antes: una foto de banco por bloque, buscada con la descripción literal del guionista. Los bancos libres casi nunca
    # tienen "un portón de escuela con candado": salían cosas que no tenían que ver (un tronco en un camino de campo) y una
    # sola foto quieta 6 segundos. Ahora, en este orden, y siempre con el control de la IA:
    #   1. tomas de video reales ya aprobadas de esa escena (movimiento real);
    #   2. DIBUJOS a medida (Cloudflare Workers AI): 2 o 3 variantes de la MISMA escena con distinto encuadre, para que el
    #      bloque cambie de imagen sin cambiar de tema. Se verifica la primera: si no ilustra lo que se dice, no va ninguna;
    #   3. si no hay dibujos (sin claves o sin cupo del día): fotos libres de los bancos, con la descripción completa y,
    #      si no aparece nada, con lo esencial ("school blackboard" en vez de "...with failing grades in red ink").
    IA_POR_ESCENA = 2
    ENCUADRES = ("", "wide establishing shot, seen from a distance", "close-up detail shot, shallow depth of field",
                 "low angle view, dramatic perspective")

    def escena(self, desc, n=1):
        desc = (desc or "").strip()
        if not desc or n <= 0:
            return []
        # 11/12 (dueño, 13:13): PRIMERO la imagen IA de Cloudflare, hiperrealista y cinematográfica, hecha a medida de lo que
        # se dice (como mucho 2 por escena: ~15 por reel, el cupo gratis da ~170 por día). Si no sale o se acabó el cupo, las
        # fotos de la biblioteca de escenas que el dueño aprobó a mano (fx/escenas.py); después toma de video o foto real,
        # siempre verificadas.
        out = self._dibujos(desc, min(self.IA_POR_ESCENA, n))
        if len(out) < n:
            out += self._biblioteca(desc, n - len(out))
        if len(out) < n:
            v = self.video_hd(escena=desc) or self.vieja(escena=desc)
            if v:
                out.append(v)
        # 11/12 (dueño): ya NO se buscan fotos de cosas en la web (traían fotos al azar, viejas, de otro país o caricaturas
        # y rompían la estética). Si Cloudflare no pudo y no hay escena aprobada ni toma propia, el bloque queda con el
        # objeto o el fondo de la marca. Las personas siguen siendo SIEMPRE fotos reales verificadas.
        if len(out) < n and os.environ.get("VL_ESCENAS_WEB"):
            out += self._fotos_escena(desc, n - len(out))
        return out[:n]

    def completar(self, media, n, texto, escena=""):
        """Un bloque nunca se queda con menos imágenes que las que pide su duración (10/12: en la muestra #74 el recinto
        quedó 19 segundos quieto: el bloque tenía una sola foto del lugar y el siguiente la heredaba). Completa con otra
        foto del lugar que se nombra y, si falta, con la escena de lo que se dice (pedida o descripta por la IA)."""
        media = list(media or [])
        while len(media) < n:
            lg = self.lugar(texto)
            if not lg:
                break
            media.append(lg)
        if len(media) < n:
            desc = escena or self.describir(texto)
            if desc:
                media += self.escena(desc, n=n - len(media))
        return self._recuadrar(media, n)

    RECUADROS = ([.28, .36], [.72, .44], [.5, .62], [.5, .3])

    def _recuadrar(self, media, n):
        """Si faltan imágenes, las fotos que hay vuelven con OTRO recorte (otra parte de la foto, con transición) en vez
        de quedar quietas. Muestra #343: sin cupo de imágenes IA, un embotellamiento quedó 19 s fijo."""
        fotos = [m for m in media if m.get("tipo") == "foto"]
        i = 0
        while fotos and len(media) < n:
            m = dict(fotos[i % len(fotos)])
            k = m.get("_k")
            es_persona = bool(k and self.im and self.im.persona_de(k, self.cat))
            if not es_persona:     # una cara no se corre de cuadro: vuelve igual, con otro movimiento de cámara
                m["foco"] = list(self.RECUADROS[i % len(self.RECUADROS)])
            media.append(m)
            i += 1
        return media

    def describir(self, texto):
        """La escena (en inglés, para el dibujo o la búsqueda) que ilustra una frase del guion. Una vez por frase."""
        if not hasattr(self, "_descr"):
            self._descr = {}
        if texto not in self._descr:
            try:
                from vl import dibujos
                self._descr[texto] = dibujos.escena_en_ingles(texto) if len((texto or "").split()) >= 4 else None
            except Exception:
                self._descr[texto] = None
        return self._descr[texto]

    # dónde transcurre la escena: sin esto, "privilegios de la casta" salió con el Capitolio de EE. UU. (muestra #74)
    # Solo en POSITIVO: el modelo de imagen no entiende "never"/"no"; en la muestra #341 "never the United States
    # Capitol or US flags" dibujó justamente el Capitolio y la bandera de EE. UU. (nombrarlo lo invoca).
    # 11/12 (dueño: "una bandera argentina con franja invertida"): la IA de imágenes dibuja MAL banderas, escudos, mapas y
    # letras. Ya no se le piden: el país se nota por la arquitectura, la calle y los objetos. Y la verificación las rechaza.
    # (Flux no entiende negaciones: "sin banderas" DIBUJA banderas. Todo en positivo; la verificación descarta lo que se cuele.)
    PAIS = {"es": "in Argentina, Argentine architecture and streets, plain unmarked walls and surfaces",
            "en": "in Washington D.C., United States, plain unmarked walls and surfaces"}
    VERIFICAR = {"es": " Tiene que ser una FOTO realista y actual: si es una caricatura, un grabado, una pintura, un dibujo o una ilustración, NO sirve (regla del dueño: nunca). Si aparece CUALQUIER bandera, escudo, mapa o letras/carteles legibles, NO sirve (la IA los dibuja mal). Tiene que verse Argentina: si aparece el Capitolio de EE. UU., una bandera de EE. UU. u otro país, "
                       "una bandera argentina SIN el sol dorado en el centro de la franja blanca, con azul oscuro en vez de "
                       "celeste, con las franjas en VERTICAL (11/12: salió una así colgada de un atril; la argentina tiene las "
                       "tres franjas HORIZONTALES: celeste arriba, blanca al medio, celeste abajo), o una cara reconocible, NO sirve.",
                 "en": " It must be a realistic, current PHOTO: a caricature, engraving, painting, drawing or illustration does NOT work. If it shows ANY flag, emblem, map or readable letters/signs, it does NOT work. It must look like the United States; if it shows another country's landmarks or flags, or a "
                       "recognizable face, it does NOT work."}

    def _dibujos(self, desc, n):
        if getattr(self, "_sin_dibujos", False):
            return []
        try:
            from vl import dibujos, bancos
        except Exception:
            self._sin_dibujos = True
            return []
        if not dibujos.activo() or os.environ.get("VL_SIN_RED"):
            self._sin_dibujos = True
            return []
        out = []
        import time as _t
        self._t_dib = getattr(self, "_t_dib", 0.0)
        for j in range(n):
            # 13/12 (muestra de Roasted cortada a los 40 min): las imágenes IA rechazadas una tras otra se comían todo el
            # tiempo de la tarea y el reel nunca terminaba. Tope por reel: 7 minutos o 6 rechazos; después, fotos libres.
            if self._t_dib > PRESUPUESTO_DIBUJOS_S or getattr(self, "_rech_dib", 0) >= MAX_RECHAZOS_DIBUJOS:
                self._sin_dibujos = True
                log("📷 Tope de imágenes IA de este reel (%.0f min, %d rechazadas): sigo con fotos libres"
                    % (self._t_dib / 60, getattr(self, "_rech_dib", 0)))
                break
            t0 = _t.monotonic()
            k = dibujos.dibujar(", ".join(x for x in (desc, self.ENCUADRES[j % len(self.ENCUADRES)],
                                                     self.PAIS.get(self.idioma, "")) if x))
            if not k:
                self._sin_dibujos = True       # sin cupo o sin servicio: el resto del reel va con fotos, sin insistir
                log("📷 Sin imágenes IA por hoy (cupo o servicio): sigo con fotos libres")
                break
            cat = bancos.catalogo()
            if self.im and os.environ.get("GEMINI_API_KEY"):
                # se verifica CADA variante (muestra #341: la segunda, sin verificar, traía el Capitolio de EE. UU.)
                ctx = "%s (escena pedida: %s).%s" % (self.contexto, desc, self.VERIFICAR.get(self.idioma, ""))
                ok_v = self.im.verificada(k, cat, None, ctx, self.c)
                self._t_dib += _t.monotonic() - t0
                if not ok_v:
                    self._rech_dib = getattr(self, "_rech_dib", 0) + 1
                    log("📷 Imagen IA descartada por la verificación (%s)" % desc[:60])
                    continue
            else:
                self._t_dib += _t.monotonic() - t0
            ruta = os.path.join(RAIZ, cat[k]["archivo"])
            out.append(self._tomar({"src": ruta, "tipo": "foto", "credito": dibujos.CREDITO, "_k": k, "dibujo": True}))
        return out

    def _biblioteca(self, desc, n):
        if self.idioma != "es":
            return []          # la biblioteca es de escenas argentinas
        try:
            from . import escenas
            fotos = escenas.elegir(desc, self.usados, n + 2)
        except Exception as e:
            log("Biblioteca de escenas: %s" % str(e)[:100])
            return []
        # 12/12 (dueño): una foto aprobada es una buena foto, pero no sirve para cualquier cosa (el supermercado Disco en el
        # reel del PAMI). La IA la mira CON lo que dice el bloque antes de usarla.
        ok = []
        for f in fotos:
            if len(ok) >= n:
                break
            if self._ilustra(f["src"], desc):
                ok.append(f)
            else:
                log("📚 Foto de la biblioteca descartada (%s): no ilustra «%s»" % (f["tema"], desc[:50]))
        if ok:
            log("📚 Escena de la biblioteca aprobada (%s): %d foto(s) para «%s»" % (ok[0]["tema"], len(ok), desc[:50]))
        return [self._tomar({"src": f["src"], "tipo": "foto", "credito": f["credito"]}) for f in ok]

    def _ilustra(self, ruta, desc):
        """¿La foto muestra lo que dice el bloque? Si se ve la marca o el cartel de un comercio o empresa (un supermercado,
        un banco, una farmacia) de la que el bloque no habla, NO: parecería que la noticia es sobre ella."""
        try:
            from PIL import Image
            from vl import bancos
            pedido = ("%s. En ese momento el video dice: «%s». La foto tiene que mostrar ESO de forma directa y reconocible. "
                      "Si muestra otra cosa (por ejemplo un supermercado cuando se habla de una farmacia, del PAMI o de un "
                      "hospital), o si se ve la marca, el logo o el cartel de un comercio o empresa de la que no se habla, NO es apta"
                      % (desc, (self.contexto or "")[:300]))
            return bancos.es_apta(Image.open(ruta), pedido) is not False
        except Exception:
            return True

    def _fotos_escena(self, desc, n):
        out = []
        for q in [desc] + _simplificar(desc):
            while len(out) < n:
                m = self.banco(q)
                if not m:
                    break
                out.append(m)
            if len(out) >= n:
                break
        return out


_RELLENO = set("""a an the of with in on at by for to from and or while looking walking standing sitting holding
argentine argentinian argentina american usa us old new empty wooden red blue green yellow black white dark bright
nervous angry happy sad worried smiling crying close-up closeup up shot photo image picture scene view background
modern vintage dramatic busy crowded small large big huge little ink grades failing""".split())


def _simplificar(escena):
    """De "argentine school blackboard with failing grades in red ink" → ["school blackboard", "blackboard"]."""
    base = re.split(r"\b(?:with|while|looking|walking|standing|sitting|holding|during|at|in|on)\b", escena or "", 1)[0]
    pal = [w for w in re.findall(r"[a-zA-Záéíóúñ'-]+", base.lower()) if w not in _RELLENO and len(w) > 2]
    if not pal:
        pal = [w for w in re.findall(r"[a-zA-Záéíóúñ'-]+", (escena or "").lower()) if w not in _RELLENO and len(w) > 2]
    out = []
    for q in (" ".join(pal[-3:]), " ".join(pal[-2:]), pal[0] if len(pal) == 1 else ""):
        if q and q not in out and q != (escena or "").lower():
            out.append(q)
    return out[:2]


def _vieja_o_gris(ruta, credito=""):
    if re.search(r"archive|archivo|library of congress|new york times|national archives|public domain|dominio p", credito or "", re.I):
        if re.search(r"archive|archivo|library of congress|new york times|national archives", credito or "", re.I):
            return True
    # 11/12: grabados y caricaturas de siglos pasados (salió un James Gillray de 1800 para "político confundido")
    if re.search(r"print made by|published by|engrav|etching|lithograph|grabado|litograf|caricatur|gillray|cruikshank|daumier|"
                 r"\b1[5-8]\d\d\b|\b19[0-6]\d\b|century|siglo", credito or "", re.I):
        return True
    try:
        from PIL import Image, ImageStat
        im = Image.open(ruta).convert("HSV").resize((96, 96))
        return ImageStat.Stat(im.getchannel("S")).mean[0] < 22     # casi sin color = blanco y negro o sepia lavado
    except Exception:
        return False


def _partes_nombre(persona):
    """Las partes del nombre que sirven para reconocerlo (4+ letras). 13/12: si la persona viene como sigla corta
    ("aoc", "rfk", "jd") se usa la sigla: antes quedaba vacío y el guion se rechazaba por "no lo nombra" aunque lo nombrara."""
    toks = [t for t in re.split(r"[-_ ]+", norm(persona)) if t and not t.isdigit() and t not in ("auto", "foto")]
    largas = [t for t in toks if len(t) >= 4]
    return largas or [t for t in toks if len(t) >= 2]


def _nombrada(persona, b):
    """¿El bloque nombra a la persona? Basta el apellido (o cualquier parte del nombre de 4+ letras)."""
    partes = _partes_nombre(persona)
    if not partes:
        return False
    texto = norm(" ".join(str(b.get(k) or "") for k in ("voz", "pantalla", "dato", "comparacion", "titular", "sello")))
    alias = {"milei": ("presidente", "gobierno", "libertario"), "trump": ("president", "white house", "administration"),
             "kirchner": ("cfk", "cristina"), "caputo": ("ministro de economia", "economia"),
             # 13/12 (muestra de Roasted perdida: 4 guiones rechazados por "AOC"): siglas y apellidos son la misma persona
             "aoc": ("ocasio", "cortez"), "ocasio": ("aoc",), "cortez": ("aoc",), "rfk": ("kennedy",), "kennedy": ("rfk",)}
    for t in list(partes):
        partes += list(alias.get(t, ()))
    return any(re.search(r"\b%s\b" % re.escape(t), texto) for t in partes)


def _clip_quien(cl):
    """Nombre y apellido de quien habla, o "". Sale de vl/criterio.py (lo mismo que usa el puntaje, así la imagen y el
    ranking nunca se contradicen): "el presidente Javier Milei" es Javier Milei. "El conductor", un columnista, oyente o
    invitado sin nombre en el audio va sin cara: nunca la de otro (12/12: se puso a Feinmann y hablaba un panelista).
    Con el video real (grabador en vivo de la PC) se ve a quien habla de verdad."""
    from vl import criterio
    tipo, nombre = criterio.quien_es(cl)
    return nombre if tipo in ("figura", "nombre") else ""


def _caras_de(el, quien, cat, c, n=4):
    """Varias fotos FIJAS de quien habla, para rotarlas en una cita de solo audio (que no quede quieta):
    fotos libres verificadas + cuadros congelados de sus propios videos (verificados por la IA). Nunca la cara de otro."""
    out, vistos = [], set()

    def sumar(m):
        if m and m.get("src") and m["src"] not in vistos:
            vistos.add(m["src"]); out.append(m)
    try:
        sumar(el.foto(slug(quien, 40)))
        sumar(el.foto(slug(quien, 40)))                  # otra del catálogo, si hay (la anterior quedó usada)
        sumar(el.foto(slug(quien, 40), recorte=True))
        if not out:
            sumar(el.foto_web(quien))
    except Exception as e:
        log("Fotos de %s: %s" % (quien, str(e)[:80]))
    try:
        from . import caras_video
        ref = next((m["src"] for m in out if m.get("tipo") == "foto"), None)
        for ruta in caras_video.de_videos(quien, cat, c, referencia=ref, n=max(1, n - len(out))):
            sumar({"src": ruta, "tipo": "foto", "foco": [.5, .42], "credito": "", "_k": "cara:" + os.path.basename(ruta)})
    except Exception as e:
        log("Cuadros de %s: %s" % (quien, str(e)[:80]))
    if len(out) > 1:
        log("🧑 %d imágenes de %s para rotar en la cita" % (len(out), quien))
    return out[:n]


def _video_clip(cl, b):
    """El video del mismo tramo que suena (vl.clips guarda video y audio del mismo archivo, así comparten el tiempo).
    'inicio' = segundo del archivo donde arranca el tramo; el motor busca cuadro a cuadro desde ahí."""
    from vl import clips
    rel = cl.get("video") or ""
    ruta = os.path.join(RAIZ, rel) if rel else ""
    if not rel or not os.path.exists(ruta) or not b.get("_corte"):
        return None
    return {"src": ruta, "tipo": "video", "inicio": float(b["_corte"][0]), "foco": [.5, .38], "marco": [0, 0, 0, 0],
            "credito": clips.credito(cl, "Video: "), "_k": "clip:" + os.path.basename(rel), "sin_bucle": True}


RIVAL = """Noticia argentina: «{tema}». En el video aparece: {ya}.
Para la portada (dos caras: una arriba y otra abajo) necesito la CARA DEL OTRO LADO: la figura pública argentina más
conocida que hoy encarna a quienes critican, resisten o sufren esto (ej.: los gremios docentes → Roberto Baradel; la CGT →
su secretario general actual). Tiene que ser una persona real, muy conocida y relacionada directamente con ESTE tema. Si el otro lado se ve mejor como
GRUPO (el bloque de diputados peronistas en el recinto, un gremio marchando), devolvé además "grupo": una búsqueda corta en
inglés para Wikimedia Commons (ej. "Unión por la Patria deputies Argentina Congress").
Si no hay nada claro, "NADIE". Respondé SOLO este JSON:
{{"nombre": "Nombre Apellido" o "NADIE", "grupo": "búsqueda en inglés" o "", "motivo": "..."}}"""


def _cara_rival(el, g, noticia, c, protagonista):
    """La foto (libre y verificada, de Wikipedia/Commons) de quien representa al otro lado de la noticia, o None."""
    try:
        from . import ia
        tema = "%s. %s" % ((noticia or {}).get("titulo", ""), g.get("tesis", ""))
        j, _ = ia.llamar(c, [{"text": RIVAL.format(tema=tema[:400], ya=nombres.legible(protagonista) or "nadie")}],
                         tipo="rapido", temperatura=0.2)
        nombre = str((j or {}).get("nombre") or "").strip()
        grupo = str((j or {}).get("grupo") or "").strip()
        m = None
        if nombre and nombre.upper() != "NADIE" and len(nombre.split()) >= 2 and \
                not (protagonista and norm(nombre.split()[-1]) in norm(protagonista)):
            m = el.foto(slug(nombre, 40)) or el.foto_web(nombre)
            if m:
                m["_persona"] = slug(nombre, 40)
                log("Portada: abajo va %s (el otro lado de la noticia)" % nombre)
        if not m and grupo:
            # 11/12 (dueño): el grupo (jubilados, piqueteros…) sale de las escenas aprobadas o de una imagen IA hiperrealista
            # verificada; ya no de una foto al azar de la web
            m = (el._biblioteca(grupo, 1) or el._dibujos(grupo, 1) or [None])[0]
            if m:
                log("Portada: abajo va el grupo «%s»" % grupo)
        if m:
            m["_rival"] = True
        return m
    except Exception as e:
        log("Portada: sin cara del otro lado (%s)" % str(e)[:100])
        return None


def _portada(g, beats, el=None, c=None, noticia=None):
    """La miniatura, SIEMPRE de pantalla dividida (10/12, dueño: es lo que atrae; "Cristina y su ancla" 1.874 vistas contra
    98 de una sola cara). Arriba, el TEMA: el lugar u objeto de la noticia, en imagen IA hiperrealista (las Malvinas), con lo
    que el protagonista combate TACHADO con una X roja (la petrolera). Abajo, el PROTAGONISTA: un cuadro de su video si hay
    cita con video, si no su foto de Commons. En el medio, la frase gigante con la palabra clave en amarillo. Nunca dos
    imágenes iguales ni dos escenas parecidas."""
    pt = g.get("portada") if isinstance(g.get("portada"), dict) else {}
    texto = (pt.get("texto") or g["beats"][0].get("pantalla") or "").strip()
    if not texto:
        return None
    if el is not None:
        el.contexto = "%s. %s" % (texto, g.get("tesis", ""))
    # abajo: el protagonista
    cara, etiqueta = None, ""
    for x in beats:
        if x["tipo"] == "clip" and (x.get("clip") or {}).get("video") and x.get("media"):
            cara = dict(x["media"][0])
            cara["inicio"] = float(cara.get("inicio") or 0) + max(0.5, 0.4 * max(0.5, x["t1"] - max(0, x["t0"])))
            etiqueta = "%s · %s" % (x["clip"].get("medio", ""), x["clip"].get("quien", ""))
            break
    todos = [m for x in beats for m in (x.get("media") or []) if m.get("tipo") != "video"]
    if not cara:
        cara = next((m for m in todos if m.get("_persona")), None)
    usadas = {(cara or {}).get("src")}
    # arriba: el tema (imagen IA pedida por el guion → otra persona del video o el otro lado → una escena del video)
    arriba = None
    if el is not None and (pt.get("arriba") or "").strip():
        arriba = next(iter(el.escena(pt["arriba"].strip(), n=1)), None)
    if not arriba:
        arriba = next((m for m in todos if m.get("_persona") and m["_persona"] != (cara or {}).get("_persona")), None)
    if not arriba and el is not None and c is not None:
        arriba = _cara_rival(el, g, noticia, c, (cara or {}).get("_persona") or "")
    if not arriba or arriba.get("src") in usadas:
        arriba = next((m for m in todos if not m.get("_persona") and m.get("src") not in usadas), None)
    if not cara:      # sin cara del protagonista: abajo, otra escena distinta de la de arriba
        cara = next((m for m in todos if m.get("src") not in usadas | {(arriba or {}).get("src")}), None)
    tachado = None
    if el is not None and arriba and (pt.get("tachado") or "").strip():
        tachado = next(iter(el.escena(pt["tachado"].strip(), n=1)), None)
    out = {"texto": texto[:60], "acento": (pt.get("acento") or "").strip(), "etiqueta": etiqueta.strip(" ·")}
    if arriba and cara:
        out["imagen"], out["imagen2"] = dict(arriba), dict(cara)
        if tachado and tachado.get("src") not in (arriba.get("src"), cara.get("src")):
            out["tachado"] = dict(tachado)
    else:
        out["imagen"] = dict(arriba or cara) if (arriba or cara) else None
    return out


def armar_spec(rid, g, tiempos, palabras, fin, c, noticia=None):
    from vl import clips
    p = canal.persona(c)
    el = Elector(c)
    cat = clips.catalogo()
    beats = []
    for i, (b, (t0, d)) in enumerate(zip(g["beats"], tiempos)):
        x = {"tipo": b.get("visual", "frase"), "t0": -1 if i == 0 else round(t0 - 0.05, 3),
             "t1": round(tiempos[i + 1][0] - 0.05 if i + 1 < len(tiempos) else fin, 3)}
        for k in ("pantalla", "acentos", "sello", "dato", "comparacion"):
            if b.get(k):
                x[k] = b[k]
        if i == 0:
            x["etiqueta"] = b.get("etiqueta") or random.choice(p["etiquetas"])
            x["pantalla"] = b.get("pantalla") or b.get("voz")
        if x.get("pantalla"):
            x["acentos"] = acentos_en_pantalla(x["pantalla"], x.get("acentos"), siempre=(i == 0))
        if b.get("titular"):
            x["titular"] = dict(b["titular"])
            x["titular"].setdefault("medio", (noticia or {}).get("fuente", ""))
            x["titular"].setdefault("fecha", "HOY" if p["idioma"] == "es" else "TODAY")
        if x["tipo"] == "frase" and not b.get("pantalla"):
            x["tipo"] = "frase"
        dur = max(0.5, x["t1"] - max(0, x["t0"]))
        # una imagen cada 3 s como mucho, en TODOS los bloques (muestra #341: el dato "32" quedó 7 s con la misma
        # plataforma y el titular 4,5 s con la misma toma, porque dato/titular/comparación recibían siempre una sola)
        n = max(1, min(7, math.ceil(dur / 3.0)))
        if x["tipo"] == "clip":
            cl = cat.get(b.get("clip"), {})
            quien = nombres.corregir(_clip_quien(cl), p["idioma"])
            medio = (cl.get("canal") or "").split(",")[-1].strip() or cl.get("canal", "")
            x["clip"] = {"medio": ("%s · %s" % (p["vivo"], medio)).upper(), "quien": quien or (cl.get("canal", "").split(",")[0]),
                         "programa": "%s · %s" % (cl.get("canal", "").split(",")[0], clips.fecha_emision(cl)) if quien else clips.fecha_emision(cl)}
            x["clip"]["radio"] = medio
            x["clip"]["iniciales"] = quien or ""      # monograma SOLO con el nombre de una persona, nunca el del programa
            # solo se muestra a una persona si es QUIEN HABLA (con nombre claro). Si no, escena propia de radio al aire.
            # quien habla, con nombre claro y foto verificada de ESA persona → su cara dentro de la onda de radio.
            # Si no se sabe con certeza (o no hay foto suya), micrófono: nunca la cara de otro.
            x["media"] = []
            vid = _video_clip(cl, b)
            if vid:      # la cita se VE: la persona diciéndolo, en el segundo exacto del audio
                x["media"] = [vid]
                x["clip"]["video"] = True
                x["credito"] = vid["credito"]
            else:
                caps = [os.path.join(RAIZ, r) for r in (cl.get("capturas") or []) if os.path.exists(os.path.join(RAIZ, r))]
                if caps:     # 11/12 (dueño): cita de TV → capturas FIJAS del canal en ese tramo, que van rotando
                    x["clip"]["cara"] = {"src": caps[0], "tipo": "foto", "foco": [.5, .45], "credito": "", "_k": "cap:" + os.path.basename(caps[0])}
                    x["clip"]["caras"] = [{"src": r, "tipo": "foto", "foco": [.5, .45], "credito": "", "_k": "cap:" + os.path.basename(r)} for r in caps]
                    log("📺 %d capturas del canal para rotar en la cita de TV" % len(caps))
                elif quien:
                    caras = _caras_de(el, quien, cat, c)
                    if caras:
                        x["clip"]["cara"] = caras[0]
                        x["clip"]["caras"] = caras      # el motor las rota (fotos FIJAS: nunca video de otro momento)
                x["credito"] = clips.credito(cl, "Audio y capturas: " if caps else "Audio: ")
        else:
            im = dict(b.get("imagen") or {})
            if im.get("persona") and not _nombrada(im["persona"], b):
                # la cara de alguien SOLO en el bloque que habla de esa persona: "Juez borracho" con la cara de Newsom
                # es atribuirle algo que no hizo (pasó en la primera muestra de Liberty)
                log("🙅 Sin cara de %s en el bloque %d: el texto no la nombra" % (im["persona"], i + 1))
                im["persona"] = ""
            texto = " ".join(str(b.get(k) or "") for k in ("voz", "pantalla", "dato", "comparacion", "titular"))
            el.contexto = texto
            if not im.get("persona") and el.im:
                try:      # el bloque nombra a alguien con fotos propias → su cara (mejor que una escena genérica)
                    nombrados = [k for k in el.im.personas_en(texto) if _nombrada(k, b)]
                    if nombrados:
                        im["persona"] = nombrados[0]
                except Exception:
                    pass
            x["media"] = el.completar(el.para(im, x["tipo"], n=n), n, texto, im.get("escena") or "")
            for m in x["media"]:
                m["_persona"] = im.get("persona") or ""
        # 12/12 (dueño): "ninguna imagen sin apoyo de lo que el guion diga". Un bloque sin imagen propia ya no hereda la del
        # bloque anterior (era de OTRA frase): queda el fondo animado de la marca, que cambia con la palabra en pantalla.
        beats.append(x)
    # el gancho sin imagen: si presenta un audio, escena de radio al aire (es lo que se dice: "escuchá esto"). Si no, el
    # fondo de la marca: nunca una imagen prestada de otro bloque que habla de otra cosa.
    if not beats[0].get("media") and len(beats) > 1 and beats[1]["tipo"] == "clip":
        beats[0]["aire"] = True
        beats[0]["clip"] = {"radio": beats[1]["clip"].get("radio", ""), "quien": beats[1]["clip"].get("quien", ""),
                            "iniciales": beats[1]["clip"].get("iniciales", ""),
                            "cara": beats[1]["clip"].get("cara")}
    _cada_3s(beats)
    spec_portada = _portada(g, beats, el, c, noticia)
    usados = [m.get("_k") for b in beats for m in b.get("media", []) if m.get("_k")]
    words = [{"w": w["w"], "a": w["a"], "b": w["b"], "ajena": bool(w.get("ajena"))} for w in palabras]
    spec = {"id": rid, "dur": fin, "outro": float((c.get("fx") or {}).get("final", 1.7)), "words": words, "beats": beats,
            "canal": {"marca": p["marca"], "logo": os.path.join(RAIZ, "motor", "logo.png"), "mayus": p.get("mayus", True), "tema": p["tema"],
                      "idioma": p["idioma"], "vivo": p.get("vivo")}}
    if spec_portada:
        spec["portada"] = spec_portada
    return spec, usados
