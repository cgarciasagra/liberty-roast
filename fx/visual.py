# -*- coding: utf-8 -*-
"""
VISUAL · elige qué se ve en cada bloque y arma el "spec" para el motor.
Prioridad de imagen para una persona: toma de video HD aprobada (tomas_hd/) → foto recortada grande → foto → toma vieja.
Para una escena: toma HD por tema → toma vieja por tema → foto de banco libre (Pexels/Commons, buscada en el momento).
Nunca la misma imagen dos veces en un reel; entre reels, la menos usada.
"""
import os, re, json, glob, random
from vl.comun import RAIZ, norm, slug, log
from . import canal, nombres

HD = os.path.join(RAIZ, "tomas_hd")
MARCO_TV = [0.06, 0.10, 0.06, 0.21]      # se descartan bordes: logos de canal, zócalos y subtítulos quemados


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
        return m

    def video_hd(self, persona=None, escena=None):
        tp, te = _persona_toks(persona or ""), _toks(escena or "")
        cands = []
        for k, v in self.hd.items():
            if not self._libre(v["archivo"]):
                continue
            if tp and v["persona"] and _coincide(tp, v["toks"]):
                cands.append(v)
            elif not tp and not v["persona"] and te and len(te & v["toks"]) >= 1:   # una escena nunca muestra a una persona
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
            try:
                cara = self.im.cara(ruta)
                if cara:
                    m["foco"] = [cara[0], cara[1]]
            except Exception:
                pass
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
        imagen = imagen or {}
        persona = slug(imagen.get("persona") or "", 40) if imagen.get("persona") else ""
        escena = imagen.get("escena") or ""
        out = []
        for j in range(n):
            m = None
            if persona:
                quiere_recorte = tipo_bloque in ("gancho", "golpe", "cierre") and j == 0
                m = (self.foto(persona, recorte=True) if quiere_recorte else None) or self.video_hd(persona=persona) \
                    or self.foto(persona) or self.foto(persona, recorte=True) or self.vieja(persona=persona) \
                    or (self.foto_web(nombres.legible(persona)) if j == 0 else None)
                if m and m["tipo"] == "recorte":
                    m["fondo"] = self.video_hd(escena=escena) or self.banco(escena) if escena else None
                    m["lado"] = random.choice([-1, 0, 1]) if tipo_bloque != "gancho" else 0
            if not m and escena:
                m = self.video_hd(escena=escena) or self.vieja(escena=escena) or self.banco(escena)
            if m:
                out.append(m)
        return out


def _vieja_o_gris(ruta, credito=""):
    if re.search(r"archive|archivo|library of congress|new york times|national archives|public domain|dominio p", credito or "", re.I):
        if re.search(r"archive|archivo|library of congress|new york times|national archives", credito or "", re.I):
            return True
    try:
        from PIL import Image, ImageStat
        im = Image.open(ruta).convert("HSV").resize((96, 96))
        return ImageStat.Stat(im.getchannel("S")).mean[0] < 22     # casi sin color = blanco y negro o sepia lavado
    except Exception:
        return False


def _nombrada(persona, b):
    """¿El bloque nombra a la persona? Basta el apellido (o cualquier parte del nombre de 4+ letras)."""
    partes = [t for t in re.split(r"[-_ ]+", norm(persona)) if len(t) >= 4 and not t.isdigit() and t not in ("auto", "foto")]
    if not partes:
        return False
    texto = norm(" ".join(str(b.get(k) or "") for k in ("voz", "pantalla", "dato", "comparacion", "titular", "sello")))
    alias = {"milei": ("presidente", "gobierno", "libertario"), "trump": ("president", "white house", "administration"),
             "kirchner": ("cfk", "cristina"), "caputo": ("ministro de economia", "economia")}
    for t in list(partes):
        partes += list(alias.get(t, ()))
    return any(re.search(r"\b%s\b" % re.escape(t), texto) for t in partes)


def _clip_quien(cl):
    q = (cl.get("quien") or "").strip()
    if not q or re.search(r"\b(conductor|columnista|oyente|host|guest|caller|panelist|un |una |the |a )\b", norm(q)):
        return ""
    return q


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
        if b.get("titular"):
            x["titular"] = dict(b["titular"])
            x["titular"].setdefault("medio", (noticia or {}).get("fuente", ""))
            x["titular"].setdefault("fecha", "HOY" if p["idioma"] == "es" else "TODAY")
        if x["tipo"] == "frase" and not b.get("pantalla"):
            x["tipo"] = "frase"
        dur = max(0.5, x["t1"] - max(0, x["t0"]))
        n = 1 if dur < 3.6 or x["tipo"] in ("dato", "comparacion", "titular") else (2 if dur < 7 else 3)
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
            if quien:
                cara = el.foto(slug(quien, 40)) or el.foto(slug(quien, 40), recorte=True) or el.foto_web(quien)
                if cara:
                    x["clip"]["cara"] = cara
            x["credito"] = clips.credito(cl, "Audio: " if p["idioma"] == "es" else "Audio: ")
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
            x["media"] = el.para(im, x["tipo"], n=n)
            if not x["media"]:
                lg = el.lugar(texto)
                if lg:
                    x["media"] = [lg]
            for m in x["media"]:
                m["_persona"] = im.get("persona") or ""
        if not x["media"] and beats and x["tipo"] != "clip":   # sin imagen propia: sigue la anterior (NUNCA en un clip: parecería que lo dijo otro)
            # se hereda UNA sola vez: la misma foto 15 segundos aburre (muestra 4: el supermercado en 6 bloques seguidos).
            # Si el anterior ya era heredado, va el fondo animado de la marca, que cambia con la palabra en pantalla.
            prev = [m for m in beats[-1].get("media", []) if not m.get("_heredada")
                    and (not m.get("_persona") or _nombrada(m["_persona"], b))]
            if prev:
                m = dict(prev[-1]); m["inicio"] = (m.get("inicio") or 0) + 1.7; m["foco"] = [0.42, 0.38]
                m["_heredada"] = True
                x["media"] = [m]
        beats.append(x)
    # el gancho sin imagen: si presenta un audio, escena de radio al aire; si no, la primera imagen que aparezca después
    if not beats[0].get("media") and len(beats) > 1 and beats[1]["tipo"] == "clip":
        beats[0]["aire"] = True
        beats[0]["clip"] = {"radio": beats[1]["clip"].get("radio", ""), "quien": beats[1]["clip"].get("quien", ""),
                            "iniciales": beats[1]["clip"].get("iniciales", ""),
                            "cara": beats[1]["clip"].get("cara")}
    elif not beats[0].get("media"):
        sig = next((b["media"][0] for b in beats[1:] if b.get("media")), None)
        if sig:
            beats[0]["media"] = [dict(sig)]
    usados = [m.get("_k") for b in beats for m in b.get("media", []) if m.get("_k")]
    words = [{"w": w["w"], "a": w["a"], "b": w["b"], "ajena": bool(w.get("ajena"))} for w in palabras]
    spec = {"id": rid, "dur": fin, "outro": float((c.get("fx") or {}).get("final", 1.7)), "words": words, "beats": beats,
            "canal": {"marca": p["marca"], "logo": os.path.join(RAIZ, "motor", "logo.png"), "mayus": p.get("mayus", True), "tema": p["tema"],
                      "idioma": p["idioma"]}}
    return spec, usados
