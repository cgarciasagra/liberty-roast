# -*- coding: utf-8 -*-
"""
LA PLACA DE LOS SÁBADOS (config.json → placas.tierlist)
  · En Vara (castellano): LA TURRO LIST DE LA SEMANA (12/12, pedido del dueño). "¿Quién fue el más turro de la semana?":
    4 rivales en una cuadrícula de 2 arriba y 2 abajo (diseño elegido por el dueño: fondo violeta, marcos dorados, "argentino
    de bien dejá tu voto"), cada uno recortado como en los reels, con su número (1 a 4), su nombre y el logo de Vara en cada
    foto para que no la roben. El hecho de la semana de cada uno va en el texto de la publicación. Por prevención (dueño,
    12/12) se los nombra SOLO por el nombre de pila (Axel, Cristina, Sergio): nunca el apellido, ni en la placa ni en el texto.
    Las fotos tienen que ser ACTUALES (cómo se ve hoy, no de hace años) y con la silueta limpia: la IA mira cada recorte
    antes de usarlo. Primero van las fotos actuales que eligió el dueño (fx/stock.py → turro), con cara de enojado, en
    primer plano (cabeza y hombros). Solo rivales y casta (lista
    config.json → placas.tierlist.rivales): nunca los nuestros, porque el rival sacaría captura ("hasta Vara dice que...").
    El orden sale de los comentarios y compartidos REALES de las publicaciones donde aparece cada uno; cada hecho se escribe
    SOLO con lo que ya dijeron esas publicaciones (ya verificado). Cambia sola cada semana con las noticias.
  · En Roasted (inglés): el RANKING DE LA SEMANA en filas S / A / B / C (lo de abajo).
Copiado de lo que mejor les funciona a los referentes (las tierlists de Carajo rindieron 6 veces su promedio): la gente
comenta para discutir el ORDEN ("esto tendría que estar en S").
Reglas para que sea propio y verificado:
  · el orden NO lo decide la IA: sale de los comentarios y compartidos REALES de nuestras publicaciones de los últimos 7 días
    (Instagram + Facebook);
  · cada casillero se escribe SOLO con lo que ya dijo ese reel o placa (ya verificado): ningún nombre ni número nuevo;
  · sin fotos de nadie (solo texto): nada que corroborar ni derechos de imagen.
"""
import re, json
from .comun import ahora, desde_iso, norm, log, idioma_mal

TXT = {
    "es": {"titulo": "EL RANKING DE LA *SEMANA*",
           "letras": {"S": "1°", "A": "2°", "B": "3°", "C": "4°"}, "contexto": "Ordenado por lo que *más comentaron* ustedes en los últimos 7 días",
           "filas": {"S": "PRENDIÓ FUEGO", "A": "PICANTE", "B": "DIO QUE HABLAR", "C": "TIBIO"},
           "pregunta": "¿Qué cambiarías de lugar?", "fuente": "comentarios y compartidos de @varalibertaria", "medio": "Vara Libertaria",
           "pedido": "Armá los casilleros del RANKING DE LA SEMANA de nuestra página. El ORDEN ya está decidido (sale de los "
                     "comentarios reales): vos solo escribís el texto de cada casillero.\nREGLAS:\n- 'etiqueta': 2 a 6 palabras, "
                     "quién + qué hizo (ej. 'Kicillof y el impuestazo', 'La CGT y su paro número 9'), con ironía.\n- Usá SOLO nombres, "
                     "números y hechos que estén en el texto de ESA publicación. Nada nuevo, nada inventado, sin insultos.\n- 'caption': 2 a 3 "
                     "líneas con emojis, invitando a discutir el orden; termina con la pregunta '¿Qué cambiarías de lugar?'. Sin hashtags.\n"
                     "- 'hashtags': 1 a 3 específicos.\nDevolvé SOLO un JSON: {\"etiquetas\": {\"0\": \"...\", \"1\": \"...\"}, \"caption\": \"...\", "
                     "\"hashtags\": [\"...\"]}\n\nPUBLICACIONES (de la más comentada a la menos):\n%s"},
    "en": {"titulo": "THIS WEEK'S *TIER LIST*",
           "letras": {"S": "S", "A": "A", "B": "B", "C": "C"}, "contexto": "Ranked by what *you commented on most* in the last 7 days",
           "filas": {"S": "SET IT ON FIRE", "A": "SPICY", "B": "GOT PEOPLE TALKING", "C": "LUKEWARM"},
           "pregunta": "What would you move?", "fuente": "comments and shares on @roastedbyliberty", "medio": "Roasted by Liberty",
           "pedido": "Write the boxes for our page's WEEKLY TIER LIST. The ORDER is already decided (it comes from real comments): "
                     "you only write each box's text.\nRULES:\n- 'etiqueta': 2 to 6 words, who + what they did (e.g. 'Newsom and the gas tax', "
                     "'AOC's ninth meltdown'), with irony.\n- Use ONLY names, numbers and facts found in THAT post's text. Nothing new, nothing "
                     "made up, no insults.\n- 'caption': 2 to 3 lines with emojis inviting people to argue about the order; end with the question "
                     "'What would you move?'. No hashtags.\n- 'hashtags': 1 to 3 specific ones.\nReturn ONLY a JSON: {\"etiquetas\": {\"0\": \"...\", "
                     "\"1\": \"...\"}, \"caption\": \"...\", \"hashtags\": [\"...\"]}\n\nPOSTS (most commented first):\n%s"},
}
COMUNES = {"el", "la", "los", "las", "una", "uno", "otra", "otro", "del", "sus", "the", "and", "his", "her", "their", "another",
           "con", "por", "para", "que", "como", "with", "for", "from", "who", "how", "new", "nuevo", "nueva"}
REPARTO = [("S", 2), ("A", 2), ("B", 2), ("C", 2)]   # 8 casilleros como máximo


def _idioma(c):
    from fx import canal
    return "en" if canal.idioma(c) == "en" else "es"


def conf(c):
    return {"activo": True, "dia": 5, **((c.get("placas") or {}).get("tierlist") or {})}


def toca(c, est, dt):
    """¿La placa de este horario es la tierlist / turro list? Solo el día elegido, una por semana."""
    t = conf(c)
    if not t.get("activo") or not dt or dt.weekday() != int(t.get("dia", 5)):
        return False
    for x in est.get("placas", {}).values():
        if x.get("tipo") in ("tierlist", "turrolist") and x.get("estado") not in ("descartado", "vencido", "error") and not x.get("prueba"):
            try:
                if (dt - desde_iso(x["programado"])).total_seconds() < 6 * 86400:
                    return False
            except Exception:
                pass
    return True


def _texto(x):
    """Todo lo que ya dijo (verificado) una publicación nuestra."""
    if x.get("placa"):
        p = x["placa"]
        partes = [str(p.get(k, "")) for k in ("contexto", "titulo", "titular", "frase", "valor", "etiqueta", "opcion_a", "opcion_b", "pregunta")]
        partes += [json.dumps(p.get(k), ensure_ascii=False) for k in ("izq", "der") if p.get(k)]
    else:
        g = x.get("guion") or {}
        partes = [g.get("gancho_pantalla", "")] + [str(b.get("voz", "")) + " " + " ".join(str(b.get(k, "")) for k in ("titular", "pantalla", "valor", "etiqueta"))
                                                    for b in g.get("beats", [])]
    partes.append((x.get("noticia") or {}).get("titulo", ""))
    return re.sub(r"\s+", " ", " ".join(partes)).replace("*", "").strip()


def _peso(x):
    v = x.get("vivo") or {}
    ig, fb = v.get("ig") or {}, v.get("fb") or {}
    return (ig.get("comments") or 0) + (fb.get("comments") or 0) + 0.5 * ((ig.get("shares") or 0) + (fb.get("shares") or 0))


def candidatos(est, dias=7, ref=None):
    ref = ref or ahora()
    out = []
    for grupo in ("reels", "placas"):
        for x in est.get(grupo, {}).values():
            if x.get("estado") != "publicado" or x.get("prueba") or x.get("tipo") in ("semanal", "tierlist", "turrolist") or not x.get("publicado"):
                continue
            try:
                edad = (ref - desde_iso(x["publicado"])).total_seconds()
            except Exception:
                continue
            if 0 <= edad <= dias * 86400:
                out.append({"id": x["id"], "peso": _peso(x), "texto": _texto(x), "noticia": x.get("noticia") or {}})
    out.sort(key=lambda y: -y["peso"])
    # una sola por noticia (un reel y una placa del mismo tema ocuparían dos casilleros)
    vistas, unicas = set(), []
    for y in out:
        k = norm(y["noticia"].get("titulo", ""))[:60] or y["id"]
        if k not in vistas:
            vistas.add(k); unicas.append(y)
    return unicas[:sum(n for _, n in REPARTO)]


def verificar_etiqueta(et, texto, idioma):
    """Problema (texto) o None. Números y nombres propios tienen que estar en lo que ya dijo esa publicación."""
    et = str(et or "").strip()
    pal = et.split()
    if not 2 <= len(pal) <= 7:
        return "tiene que tener 2 a 6 palabras"
    base = " " + norm(texto) + " "
    for num in re.findall(r"\d+(?:[.,]\d+)*", et):
        if num not in texto and num.replace(".", "").replace(",", "") not in re.sub(r"[.,]", "", texto):
            return "el número %s no está en la publicación" % num
    for w in pal:
        w2 = re.sub(r"'s$|’s$", "", re.sub(r"[^\wÁÉÍÓÚÑÜáéíóúñü'’-]", "", w))
        if w2[:1].isupper() and len(w2) > 2 and norm(w2) not in COMUNES and norm(w2) not in base:
            return "'%s' no aparece en la publicación" % w2
    if idioma_mal(et, idioma):
        return "mezcla idiomas"
    return None


# ---------------------------------------------------------------------------------------------------------------------
# TURRO LIST (Vara)
# ---------------------------------------------------------------------------------------------------------------------
RIVALES = ["cristina-kirchner", "maximo-kirchner", "kicillof", "massa", "alberto-fernandez", "grabois", "hugo-moyano",
           "pablo-moyano", "baradel", "mayans", "german-martinez", "taiana", "insfran", "quintela", "bregman", "boudou",
           "de-vido", "lazaro-baez", "jose-lopez", "juan-manzur", "jorge-capitanich", "eduardo-de-pedro", "sergio-berni",
           "anibal-fernandez", "andres-larroque", "mayra-mendoza", "victoria-tolosa-paz", "agustin-rossi", "juliana-di-tullio",
           "leopoldo-moreau", "itai-hagman", "carlos-bianco", "leandro-santoro", "mariano-recalde", "oscar-parrilli",
           "teresa-garcia", "julio-alak", "fernando-espinoza", "jorge-ferraresi", "martin-insaurralde", "luis-d-elia",
           "guillermo-moreno", "eduardo-belliboni", "emilio-persico", "nicolas-del-cano", "gabriel-solano", "romina-del-pla",
           "hector-daer", "carlos-acuna", "jorge-sola", "cristian-jeronimo", "octavio-arguello", "hugo-yasky", "rodolfo-aguiar",
           "luis-barrionuevo", "abel-furlan", "sergio-palazzo", "omar-maturano", "ruben-sobrero", "nicolas-maduro",
           "gustavo-petro", "lula", "pedro-sanchez", "claudia-sheinbaum", "gabriel-boric"]
from . import pais as _pais
TURRO = {"titulo": "LA TURRO LIST DE LA SEMANA", "subtitulo": "ARGENTINO DE BIEN, *DEJÁ TU VOTO* 👇",
         "voto": "💬 COMENTÁ EL NÚMERO DEL MÁS TURRO:",
         "fuente": "lo más comentado", "medio": "Vara Libertaria",
         "pedido": "Armá la TURRO LIST DE LA SEMANA de nuestra página (humor político partidario, pro Milei). El ORDEN ya está "
                   "decidido: sale de los comentarios reales. Vos escribís, para cada uno, el HECHO de esta semana que le valió el "
                   "puesto.\nREGLAS:\n- 'hechos': 3 a 7 palabras por persona, con ironía filosa, SOLO con nombres, números y hechos "
                   "que estén en el texto de SUS publicaciones (abajo). Nada nuevo, nada inventado, sin insultos ni acusaciones "
                   "que esas publicaciones no hagan. No repitas su nombre (ya va arriba del hecho).\n- A cada uno nombralo SOLO por su "
                   "nombre de pila (Axel, Cristina, Sergio), NUNCA por el apellido, en ningún lado.\n- 'caption': 2 a 3 líneas con "
                   "emojis, picante, que invite a discutir el podio; termina con '¿Quién fue el más turro para vos?'. Sin hashtags."
                   "\n- 'hashtags': 1 a 3 específicos.\nDevolvé SOLO JSON: {\"hechos\": {\"1\": \"...\", \"2\": \"...\", \"3\": \"...\", "
                   "\"4\": \"...\"}, \"caption\": \"...\", \"hashtags\": [\"...\"]}\n\nEL PODIO (puesto · quién · sus publicaciones):\n%s"}
# 12/12 (dueño): "que estén enojados y la foto en un plano más cercano". Primero las fotos ACTUALES que eligió el dueño
# (fx/stock.py → turro: <clave>-<gesto>-actual-cNN), y entre ellas las de enojado; después cualquier enojado o serio.
TURRO_GESTOS = (r"(enoj|frunc|grit|bronca)\w*-actual", r"(serio|seria|decepcion)\w*-actual", r"-actual",
                r"enoj|frunc|grit|bronca", r"serio|seria|decepcion", r"sonr|canchero|risa|guin|complice")
_pais.aplicar(globals(), "tierlist")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)


def _nombre(clave):
    from .fotos import PERSONAS
    for n, (k, _p) in PERSONAS.items():
        if k == clave:
            return re.sub(r"\s*\(.*?\)", "", n).strip()
    return clave.replace("-", " ").title()


def _pila(nombre):
    """Solo el nombre de pila (prevención, pedido del dueño): 'Cristina Kirchner' → 'Cristina'."""
    return (nombre.split() or [nombre])[0]


def _sin_apellidos(texto, puestos):
    """Saca los apellidos del texto de la publicación: 'Axel Kicillof' y 'Kicillof' → 'Axel'."""
    for p in puestos:
        partes = p["completo"].split()
        if len(partes) < 2:
            continue
        ap = " ".join(partes[1:])
        texto = re.sub(r"\b%s\s+%s\b" % (re.escape(partes[0]), re.escape(ap)), partes[0], texto, flags=re.I)
        for a in [ap] + partes[1:]:
            if len(a) > 2:
                texto = re.sub(r"\b%s\b" % re.escape(a), partes[0], texto, flags=re.I)
    return texto


def _primer_plano(ruta):
    """Recorta el recorte a cabeza y hombros (plano cercano, como un retrato), centrado en la cara. Sin cara detectada,
    queda como estaba."""
    try:
        import cv2
        import numpy as np
        from PIL import Image
        im = Image.open(ruta).convert("RGBA")
        g = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2GRAY)
        mn = max(24, int(0.07 * min(g.shape)))
        det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        caras = sorted(det.detectMultiScale(g, 1.1, 5, minSize=(mn, mn)), key=lambda f: -f[2])
        if not len(caras):
            return False
        x, y, w, h = [int(v) for v in caras[0]]
        W, H = im.size
        cx = x + w // 2
        x0, x1 = max(0, int(cx - 1.65 * w)), min(W, int(cx + 1.65 * w))
        y0, y1 = max(0, int(y - 0.85 * h)), min(H, int(y + 3.1 * h))
        if (y1 - y0) < 2.2 * h:          # la foto no tiene hombros abajo de la cara: mejor dejarla como está
            return False
        im.crop((x0, y0, x1, y1)).save(ruta)
        return True
    except Exception as e:
        log("Turro list: sin primer plano (%s)" % str(e)[:80])
        return False


FOTO_VIEJA = re.compile(r"joven|juventud|archivo|antigu|historic|19[5-9]\d|200\d")


def _actual_y_limpia(ruta, nombre, elegida=False):
    """La IA mira el recorte ya preparado (12/12, dueño: 'Cristina está muy joven en esa foto y no sacó bien el fondo'):
    tiene que ser cómo se ve HOY esa persona y la silueta tiene que estar limpia. Sin IA no se usa. elegida: la eligió el
    dueño como foto actual (fx/stock.py → turro), así que solo se mira que el recorte haya quedado limpio."""
    try:
        from .portadas import _gemini_vision
        from .imagenes import _b64
        from .comun import cfg
        pedido = ("Esta figura recortada de %s va en una placa de redes sociales sobre un fondo gris liso. Respondé SOLO un JSON "
                  "{\"actual\": true|false, \"limpia\": true|false}: actual = se ve como esa persona HOY (no una foto de hace "
                  "muchos años, más joven o de otra época); limpia = la silueta está prolija, sin pedazos del fondo viejo pegados "
                  "(sillas, paredes, otras personas, objetos grandes) y sin bordes serruchados. OJO: es un PRIMER PLANO a propósito: "
                  "que la figura esté cortada abajo (a la altura del pecho o los hombros) o a los costados por el encuadre ESTÁ BIEN "
                  "y no cuenta como sucia; un micrófono o un cable chico tampoco." % nombre)
        r = _gemini_vision([{"inlineData": {"mimeType": "image/png", "data": _b64(ruta)}}, {"text": pedido}], cfg())
        j = json.loads(re.search(r"\{.*\}", r, re.S).group(0))
        if not j.get("limpia"):
            log("Turro list: el recorte de %s no quedó limpio" % nombre)
        elif not (elegida or j.get("actual")):
            log("Turro list: la foto de %s no parece actual" % nombre)
        return bool(j.get("limpia")) and (elegida or bool(j.get("actual")))
    except Exception as e:
        log("Turro list: no pude revisar la foto de %s (%s): no se usa" % (nombre, str(e)[:100]))
        return False


def podio(est, c, cands=None, n=4):
    """Los n rivales más comentados de la semana: [(clave, peso, [publicaciones])]. Solo rivales de la lista."""
    from . import imagenes
    rivales = set((conf(c).get("rivales") or RIVALES))
    cands = cands if cands is not None else candidatos(est)
    por = {}
    for x in cands:
        for k in imagenes.personas_en(x["texto"]):
            if k in rivales:
                d = por.setdefault(k, {"peso": 0.0, "pubs": []})
                d["peso"] += max(float(x["peso"]), 0.1)      # una publicación sin medir igual cuenta un poco
                d["pubs"].append(x)
    orden = sorted(por.items(), key=lambda kv: (-kv[1]["peso"], -len(kv[1]["pubs"])))
    return [(k, v["peso"], v["pubs"]) for k, v in orden][:n + 4]       # sobran por si a alguno le falta foto


def armar_turro(est, c, cands=None):
    """(placa, noticia_resumen) o None. Arma los recortes (motor/spec/turro-N.png) y verifica cada hecho."""
    from . import imagenes, placas, guion
    import os
    lista = podio(est, c, cands)
    cat = imagenes.catalogo()
    os.makedirs(os.path.join(placas.MOTOR, "spec"), exist_ok=True)
    puestos = []
    for clave, peso, pubs in lista:
        if len(puestos) >= 4:
            break
        textos = " ".join(x["texto"] for x in pubs)
        dest = os.path.join(placas.MOTOR, "spec", "turro-%d.png" % (len(puestos) + 1))
        completo = _nombre(clave)
        evitar = [x for x in imagenes._fotos_de(clave, cat) if FOTO_VIEJA.search(x)]
        k = None
        for _ in range(4):        # hasta 4 recortes: actual y con la silueta limpia
            k = placas._recorte_de(clave, cat, TURRO_GESTOS, textos, dest, evitar=tuple(evitar))
            if k:
                _primer_plano(dest)
            if not k or os.environ.get("VL_PRUEBA") or _actual_y_limpia(dest, completo, elegida="-actual-" in k):
                break
            log("Turro list: la foto %s de %s no es actual o no está bien recortada; pruebo otra" % (k, completo))
            evitar.append(k)
            k = None
        if not k:
            log("Turro list: %s no tiene un recorte actual y limpio; va el siguiente" % clave)
            continue
        puestos.append({"clave": clave, "completo": completo, "nombre": _pila(completo), "peso": peso, "pubs": pubs, "k": k,
                        "img": "spec/" + os.path.basename(dest), "credito": cat[k].get("credito", "")})
    if len(puestos) < 4:
        log("Turro list: solo %d rivales con publicaciones y foto esta semana: no se arma" % len(puestos)); return None
    texto_de = {i + 1: " ".join(x["texto"] for x in p["pubs"]) for i, p in enumerate(puestos)}
    bloque = "\n".join("%d · %s (nombralo solo «%s») · %s" % (i, p["completo"], p["nombre"], texto_de[i][:1200])
                       for i, p in enumerate(puestos, 1))
    hechos, extra, prob = {}, {}, []
    for intento in range(3):
        pedido = TURRO["pedido"] % bloque
        if prob:
            pedido += "\n\nCORREGÍ ESTO (hechos rechazados):\n- " + "\n- ".join(prob)
        try:
            r, _ = guion._gemini(pedido, c)
        except RuntimeError as e:
            log("Turro list: IA no disponible (%s)" % e); return None
        prob = []
        for kk, v in ((r or {}).get("hechos") or {}).items():
            try:
                i = int(kk)
            except (TypeError, ValueError):
                continue
            if i not in texto_de or i in hechos:
                continue
            e = verificar_etiqueta(v, texto_de[i] + " " + puestos[i - 1]["completo"], "es")
            if e:
                prob.append("%d (%s): %s → %s" % (i, puestos[i - 1]["completo"], v, e))
            else:
                hechos[i] = str(v).strip().rstrip(".")
        if r and r.get("caption") and not idioma_mal(r["caption"], "es"):
            extra = r
        if len(hechos) == 4 and extra:
            break
    if len(hechos) < 4 or not extra:
        log("Turro list: la IA no dio los 4 hechos verificados (%d)" % len(hechos)); return None
    if not os.environ.get("VL_PRUEBA"):
        imagenes.marcar_usadas({"beats": [{"imagen": p["k"]} for p in puestos]})
    fuentes = []
    for p in puestos:
        for x in p["pubs"]:
            for f in x["noticia"].get("fuentes") or [x["noticia"].get("fuente")]:
                if f and f not in fuentes:
                    fuentes.append(f)
    # el hecho verificado de cada uno va en el texto de la publicación (la placa, como la eligió el dueño, lleva solo los nombres)
    podio_txt = "\n".join("%s %s: %s" % (("1️⃣", "2️⃣", "3️⃣", "4️⃣")[i - 1], p["nombre"], _sin_apellidos(hechos[i], puestos))
                          for i, p in enumerate(puestos, 1))
    pl = {"tipo": "turrolist", "titulo": TURRO["titulo"], "subtitulo": TURRO["subtitulo"], "voto": TURRO["voto"],
          "puestos": [{"n": i, "nombre": p["nombre"], "hecho": hechos[i], "img": p["img"]} for i, p in enumerate(puestos, 1)],
          "creditos": " · ".join(dict.fromkeys(p["credito"] for p in puestos if p["credito"])),
          "caption": (podio_txt + "\n\n" + _sin_apellidos(str(extra.get("caption", "")).strip(), puestos)).strip(),
          "hashtags": [h for h in (extra.get("hashtags") or [])
                       if not any(norm(a) in norm(h) for p in puestos for a in p["completo"].split()[1:] if len(a) > 2)],
          "medio": TURRO["medio"]}
    n = {"id": None, "titulo": "Turro list de la semana", "fuente": TURRO["fuente"], "fuentes": [TURRO["fuente"]] + fuentes[:2],
         "link": "", "tema": "semanal"}
    log("😏 Turro list: " + " · ".join("%d. %s" % (i, p["nombre"]) for i, p in enumerate(puestos, 1)))
    return pl, n


def armar(est, c, cands=None):
    """(placa, noticia_resumen) o None si no hay material o la IA no da casilleros verificados."""
    idi = _idioma(c)
    if idi == "es" or c.get("canal"):      # 12/12: la lista de los rivales (Turro / Clown List) en todos los canales nuevos
        return armar_turro(est, c, cands)
    t = TXT[idi]
    cands = cands if cands is not None else candidatos(est)
    cands = [x for x in cands if x["peso"] > 0] or cands
    if len(cands) < 4:
        log("Tierlist: pocas publicaciones medidas esta semana (%d): no se arma" % len(cands)); return None
    from . import guion
    lista = "\n".join("[%d] (%d comentarios+) %s" % (i, round(x["peso"]), x["texto"][:900]) for i, x in enumerate(cands))
    etiquetas, extra, prob = {}, {}, []
    for intento in range(3):
        pedido = t["pedido"] % lista
        if prob:
            pedido += "\n\nCORREGÍ ESTO (casilleros rechazados):\n- " + "\n- ".join(prob)
        try:
            r, _ = guion._gemini(pedido, c)
        except RuntimeError as e:
            log("Tierlist: IA no disponible (%s)" % e); return None
        prob = []
        for k, v in (r.get("etiquetas") or {}).items():
            try:
                i = int(k)
            except (TypeError, ValueError):
                continue
            if not 0 <= i < len(cands) or i in etiquetas:
                continue
            e = verificar_etiqueta(v, cands[i]["texto"], idi)
            if e:
                prob.append("[%d] %s: %s" % (i, v, e))
            else:
                etiquetas[i] = str(v).strip()
        if r.get("caption") and not idioma_mal(r["caption"], idi):
            extra = r
        if len(etiquetas) == len(cands) and extra:
            break
    usables = [i for i in range(len(cands)) if i in etiquetas]
    if len(usables) < 4 or not extra:
        log("Tierlist: la IA no dio casilleros verificados suficientes (%d)" % len(usables)); return None
    filas, k = [], 0
    for tier, n in REPARTO:
        items = [etiquetas[i] for i in usables[k:k + n]]
        k += n
        if items:
            filas.append({"tier": tier, "letra": t["letras"][tier], "nombre": t["filas"][tier], "items": items})
    fuentes = []
    for i in usables:
        for f in cands[i]["noticia"].get("fuentes") or [cands[i]["noticia"].get("fuente")]:
            if f and f not in fuentes:
                fuentes.append(f)
    p = {"tipo": "tierlist", "titulo": t["titulo"], "contexto": t["contexto"], "filas": filas, "pregunta": t["pregunta"],
         "caption": str(extra.get("caption", "")).strip(), "hashtags": extra.get("hashtags") or [], "medio": t["medio"]}
    n = {"id": None, "titulo": t["titulo"].replace("*", ""), "fuente": t["fuente"], "fuentes": [t["fuente"]] + fuentes[:2],
         "link": "", "tema": "semanal"}
    return p, n


def ejemplo(c):
    """Publicaciones de muestra (solo para 'python -m vl.placas prueba' con VL_PLACA_TIPO=tierlist)."""
    if _idioma(c) == "en":
        base = [("Newsom signed a 12 cent gas tax hike in California", 41), ("AOC called the border plan cruel for the third time", 33),
                ("Biden-era agency lost 2 billion dollars in an audit", 25), ("Schumer blocked the vote again in the Senate", 19),
                ("The Fed cut rates and Wall Street hit a record", 12), ("Harvard cut its DEI office after the funding fight", 8)]
    else:
        base = [("Kicillof subió el impuesto inmobiliario un 45 por ciento en Buenos Aires", 41), ("La CGT anunció su paro número 9 en la era Milei", 33),
                ("Cristina Kirchner sigue presa en San José 1111 por la causa Vialidad", 25), ("El riesgo país perforó los 900 puntos", 19),
                ("Grabois cortó la Panamericana con 300 militantes", 12), ("Massa reapareció y dijo que la inflación de 211 por ciento no fue culpa suya", 10),
                ("La inflación de noviembre fue 1,9 por ciento según el INDEC", 8)]
    return [{"id": "ej%d" % i, "peso": p, "texto": t, "noticia": {"titulo": t, "fuente": "Ejemplo", "fuentes": ["Ejemplo"]}} for i, (t, p) in enumerate(base)]
