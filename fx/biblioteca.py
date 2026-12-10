# -*- coding: utf-8 -*-
"""
BIBLIOTECA DE ÉXITOS · lo que ya les funcionó a los referentes, desarmado en piezas reutilizables
=================================================================================================
Un canal nuevo no tiene datos propios: arranca con la experiencia de miles de videos ajenos frente al MISMO público.

1. CATALOGAR (YouTube Data API, gratis): todos los videos de los últimos meses de cada referente (afines y opositores),
   con vistas, me gusta, comentarios y duración. Se separan Shorts (≤ 3 min, nuestro formato) y videos largos.
2. DETECTAR ÉXITOS: cada video se compara contra la mediana de SU canal y SU formato ("x" = cuántas veces la superó).
   Así no gana el canal más famoso: gana la técnica. Entran a la cola los que superaron 2x, del mejor al peor.
3. DESARMAR: la IA de Google mira cada video (lo lee de YouTube, sin bajarlo) y anota segundo a segundo: el gancho de
   los primeros 3 s, la estructura (contexto, prueba, escalada, giro, remate), el ritmo, los recursos visuales, qué se
   comenta, la "fórmula" reutilizable y las CHICANAS textuales (quién, a quién, en qué contexto, por qué funcionó).
   Va de a poco (VL_BIB_VIDEOS por corrida) y retoma donde quedó: nunca frena la producción.
4. MANUAL: con cada tanda nueva de fichas, la IA sintetiza 12 a 20 ESTRUCTURAS COMPROBADAS (pasos, gancho modelo,
   duración ideal, ejemplos, fuerza = cuánto rindieron), reglas de oro y errores. El guionista escribe SOBRE esas
   estructuras; el aprendizaje mide cuál le rinde a ESTE canal y, a medida que hay datos propios, mandan los propios.
5. CHICANAS HISTÓRICAS: las de los videos y las de la radio/podcasts (que el mapa borra a los 14 días) se guardan para
   siempre en datos/biblioteca/chicanas/. Sirven de referencia de tono y, citadas con crédito, como material.

Se copia la MECÁNICA (estructura, ritmo, tipo de gancho), nunca las palabras ni los datos: copiar contenido ajeno hace que
Meta y YouTube corten la monetización, y lo que funciona en boca de un referente funciona en parte por ser él.

Uso:  python -m fx.biblioteca                (catalogar si toca + desarmar una tanda + manual si toca)
      python -m fx.biblioteca catalogar      (fuerza el catálogo)
      python -m fx.biblioteca manual         (fuerza la síntesis del manual)
      python -m fx.biblioteca estado         (cuánto hay hecho)
"""
import os, re, sys, json, glob, time, statistics, datetime
import requests
from vl.comun import DATOS, RAIZ, cfg, log, iso, ahora, desde_iso, leer_json, guardar_json, norm, slug
from . import ia, canal

BASE = os.path.join(DATOS, "biblioteca")
FICHAS = os.path.join(BASE, "fichas")
CHICANAS = os.path.join(BASE, "chicanas")
COLA = os.path.join(BASE, "cola.json")
MANUAL = os.path.join(BASE, "manual.json")
YT = "https://www.googleapis.com/youtube/v3/"


def conf(c):
    b = dict({"meses": 6, "por_canal_cortos": 25, "por_canal_largos": 4, "minimo_x": 2.0, "videos_por_corrida": 8,
              "minutos_largos": 10, "manual_cada": 15, "canales": None}, **((c.get("fx") or {}).get("biblioteca") or {}))
    return b


# ---------------------------------------------------------------------------
# 1. CANALES Y CATÁLOGO
# ---------------------------------------------------------------------------
def canales(c):
    """Referentes: config.json → fx.biblioteca.canales {nombre: {id, bando}} o, si no está, los del termómetro y el estudio."""
    b = conf(c)
    if b.get("canales"):
        return [{"nombre": k, "id": v["id"] if isinstance(v, dict) else v, "bando": (v.get("bando") if isinstance(v, dict) else "") or ""}
                for k, v in b["canales"].items()]
    out = []
    t = c.get("termometro") or {}
    for bando in ("afines", "opositores"):
        for k, v in (t.get(bando) or {}).items():
            if isinstance(v, str) and v.startswith("UC"):
                out.append({"nombre": k, "id": v, "bando": "afin" if bando == "afines" else "opositor"})
    ya = {x["id"] for x in out}
    for k, v in leer_json(os.path.join(DATOS, "estudio_canales.json"), {}).items():
        if isinstance(v, str) and v.startswith("UC") and v not in ya:
            out.append({"nombre": k.lstrip("@"), "id": v, "bando": ""})
    return out


def _dur(iso8601):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso8601 or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _yt(recurso, **p):
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise RuntimeError("falta YOUTUBE_API_KEY (Google Cloud → YouTube Data API v3, gratis)")
    r = requests.get(YT + recurso, params=dict(p, key=key), timeout=40)
    if r.status_code == 403 and "quota" in r.text.lower():
        raise RuntimeError("se agotó el cupo diario de la YouTube Data API (vuelve mañana)")
    r.raise_for_status()
    return r.json()


def videos_de(canal_id, meses=6, tope=400):
    """Todos los videos del canal en los últimos N meses, con estadísticas."""
    desde = (datetime.datetime.utcnow() - datetime.timedelta(days=30 * meses)).isoformat() + "Z"
    ids, token = [], None
    lista = "UU" + canal_id[2:]
    while len(ids) < tope:
        j = _yt("playlistItems", part="contentDetails", playlistId=lista, maxResults=50, **({"pageToken": token} if token else {}))
        nuevos = [it["contentDetails"] for it in j.get("items", [])]
        ids += [x["videoId"] for x in nuevos if x.get("videoPublishedAt", "9") >= desde]
        token = j.get("nextPageToken")
        if not token or (nuevos and nuevos[-1].get("videoPublishedAt", "9") < desde):
            break
    out = []
    for i in range(0, len(ids), 50):
        j = _yt("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]), maxResults=50)
        for v in j.get("items", []):
            st, sn = v.get("statistics", {}), v.get("snippet", {})
            out.append({"id": v["id"], "titulo": sn.get("title", ""), "fecha": sn.get("publishedAt", ""),
                        "vistas": int(st.get("viewCount", 0) or 0), "likes": int(st.get("likeCount", 0) or 0),
                        "comentarios": int(st.get("commentCount", 0) or 0), "dur": _dur(v.get("contentDetails", {}).get("duration"))})
    return out


def exitos(videos, minimo_x=2.0):
    """Marca cuánto superó cada video a la mediana de su canal y formato. Los de menos de 3 días no se juzgan (todavía suben)."""
    limite = (datetime.datetime.utcnow() - datetime.timedelta(days=3)).isoformat() + "Z"
    out = []
    for formato, f in (("corto", lambda v: 0 < v["dur"] <= 180), ("largo", lambda v: v["dur"] > 180)):
        grupo = [v for v in videos if f(v) and v["fecha"] < limite and v["vistas"] > 0]
        if len(grupo) < 6:
            continue
        med = statistics.median(v["vistas"] for v in grupo) or 1
        med_debate = statistics.median((v["comentarios"] / max(1, v["vistas"])) for v in grupo) or 1e-6
        for v in grupo:
            x = v["vistas"] / med
            xd = (v["comentarios"] / max(1, v["vistas"])) / med_debate
            if x >= minimo_x or (xd >= 3 and x >= 1.2):
                out.append(dict(v, formato=formato, x=round(x, 2), x_debate=round(xd, 2)))
    return sorted(out, key=lambda v: -(v["x"] + 0.3 * v["x_debate"]))


def catalogar(c=None):
    c = c or cfg()
    b = conf(c)
    os.makedirs(FICHAS, exist_ok=True)
    hechas = {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(FICHAS, "*.json"))}
    cola_vieja = {v["id"]: v for v in leer_json(COLA, {"videos": []}).get("videos", [])}
    por_canal = []
    for ca in canales(c):
        try:
            vs = videos_de(ca["id"], b["meses"])
        except Exception as e:
            log("Biblioteca: %s no disponible (%s)" % (ca["nombre"], str(e)[:120]))
            if "cupo" in str(e) or "falta" in str(e):
                break
            continue
        ex = exitos(vs, b["minimo_x"])
        elegidos = [v for v in ex if v["formato"] == "corto"][:b["por_canal_cortos"]] + \
                   [v for v in ex if v["formato"] == "largo"][:b["por_canal_largos"]]
        elegidos = [dict(v, canal=ca["nombre"], canal_id=ca["id"], bando=ca["bando"]) for v in elegidos if v["id"] not in hechas]
        log("Biblioteca: %s · %d videos en %d meses · %d éxitos nuevos para desarmar" % (ca["nombre"], len(vs), b["meses"], len(elegidos)))
        por_canal.append(elegidos)
    # se intercalan los canales (el mejor de cada uno primero), así la biblioteca es variada desde el día 1
    # primero TODOS los Shorts (son los destacados que el propio referente eligió y duran lo mismo que nuestros reels),
    # intercalando canales para que la biblioteca sea variada desde el día 1; después los videos largos
    cola = []
    for formato in ("corto", "largo"):
        listas = [[v for v in x if v["formato"] == formato] for x in por_canal]
        for k in range(max([len(x) for x in listas] or [0])):
            for lista in listas:
                if k < len(lista) and lista[k]["id"] not in {v["id"] for v in cola}:
                    cola.append(lista[k])
    for vid, v in cola_vieja.items():
        if vid not in hechas and vid not in {x["id"] for x in cola}:
            cola.append(v)
    guardar_json(COLA, {"actualizado": iso(), "videos": cola})
    log("Biblioteca: %d videos en la cola" % len(cola))
    return len(cola)


# ---------------------------------------------------------------------------
# 2. DESARMAR UN VIDEO
# ---------------------------------------------------------------------------
PEDIDO = {
    "es": """Mirá y escuchá este video de %(canal)s (%(bando)s). Rindió %(x)sx más vistas que lo normal de su canal
(%(vistas)s vistas, %(com)s comentarios). Sos un guionista y editor de reels políticos de primer nivel: DESARMALO para
entender POR QUÉ funcionó y poder reutilizar la técnica (no el contenido).
Devolvé SOLO este JSON:
{"tema": "<de qué trata, 1 línea>", "es_politico": <true si trata de política, economía, gobierno, Estado o figuras políticas; false si es espectáculo, deporte, policiales u otro>,
 "gancho": {"texto": "<lo que se dice o se lee en los primeros 3 segundos, textual>", "visual": "<qué se ve en el primer cuadro>",
            "tipo": "pregunta|dato_shock|conflicto|cita_del_rival|promesa|misterio|humor|indignacion|otro", "por_que_engancha": "..."},
 "estructura": [{"seg": <segundo de inicio>, "funcion": "gancho|contexto|prueba|escalada|giro|remate|cierre|bucle",
                 "que_pasa": "<qué se dice/muestra, 1 línea>"}],
 "ritmo": {"duracion_seg": <n>, "cortes_por_10s": <n aprox>, "texto_en_pantalla": true|false, "subtitulos": true|false,
           "voz": "<cómo habla: velocidad, energía, ironía>"},
 "recursos": ["<recursos de edición o retórica concretos: zoom en la cara, freeze frame, pantalla dividida, repetición, apodo...>"],
 "tono": "...", "remate": "<cómo termina, textual si es una frase>",
 "que_comentan": "<qué provoca en los comentarios y en qué bando>",
 "formula": "<la receta reutilizable en una línea, ej: 'cita del rival + dato oficial que lo contradice + remate con apodo'>",
 "por_que_funciono": "<2-3 razones concretas>",
 "chicanas": [{"texto": "<la chicana TEXTUAL>", "autor": "<quién la dice>", "blanco": "<contra quién>", "minuto": "m:ss",
               "contexto": "<a qué responde>", "tipo": "ironia|apodo|comparacion|doble_sentido|exageracion|dato_letal|otra",
               "por_que_funciona": "..."}]}
Chicanas: todas las frases filosas que valgan la pena (0 a 6), textuales. No inventes nada que no esté en el video.""",
    "en": """Watch and listen to this video from %(canal)s (%(bando)s). It got %(x)sx more views than usual for its channel
(%(vistas)s views, %(com)s comments). You are a top-tier political short-video writer and editor: TAKE IT APART to
understand WHY it worked and reuse the technique (not the content). Write values in Spanish, but keep quotes verbatim in English.
Return ONLY this JSON:
{"tema": "...", "es_politico": <true if it is about politics, economy, government or political figures; false for entertainment, sports, crime or other>,
 "gancho": {"texto": "<verbatim first 3 seconds>", "visual": "<first frame>",
            "tipo": "pregunta|dato_shock|conflicto|cita_del_rival|promesa|misterio|humor|indignacion|otro", "por_que_engancha": "..."},
 "estructura": [{"seg": <start second>, "funcion": "gancho|contexto|prueba|escalada|giro|remate|cierre|bucle", "que_pasa": "..."}],
 "ritmo": {"duracion_seg": <n>, "cortes_por_10s": <n>, "texto_en_pantalla": true|false, "subtitulos": true|false, "voz": "..."},
 "recursos": ["..."], "tono": "...", "remate": "...", "que_comentan": "...",
 "formula": "<reusable recipe in one line>", "por_que_funciono": "...",
 "chicanas": [{"texto": "<verbatim zinger>", "autor": "...", "blanco": "...", "minuto": "m:ss", "contexto": "...",
               "tipo": "ironia|apodo|comparacion|doble_sentido|exageracion|dato_letal|otra", "por_que_funciona": "..."}]}
Zingers: every sharp line worth keeping (0 to 6), verbatim. Never invent anything that is not in the video.""",
}


EXTRA = {
    "es": {"transcribir": '\nAgregá al JSON "transcripcion": "<TODO lo que se dice en el tramo que miraste, palabra por palabra, con [m:ss] cada tanto>".',
           "oposicion": ('\nEste canal es del bando CONTRARIO: agregá también "afirmaciones": [{"texto": "<lo que afirma, TEXTUAL>", "quien": "...", '
                         '"minuto": "m:ss", "dato": "<la cifra o hecho que sostiene, si hay>", "se_puede_contrastar": true|false, '
                         '"con_que": "<qué dato oficial lo confirmaría o desmentiría>"}] (todas las afirmaciones políticas importantes, hasta 10) '
                         'y "argumentos": [{"tesis": "...", "quien": "...", "datos_citados": ["..."]}].')},
    "en": {"transcribir": '\nAdd "transcripcion": "<EVERYTHING said in the part you watched, verbatim, with [m:ss] markers>".',
           "oposicion": ('\nThis channel is on the OTHER side: also add "afirmaciones": [{"texto": "<the claim, VERBATIM>", "quien": "...", '
                         '"minuto": "m:ss", "dato": "<number or fact it relies on>", "se_puede_contrastar": true|false, '
                         '"con_que": "<which official data would confirm or refute it>"}] (all important political claims, up to 10) '
                         'and "argumentos": [{"tesis": "...", "quien": "...", "datos_citados": ["..."]}].')},
}
DICHOS = os.path.join(BASE, "dichos")


def guardar_dicho(d, clave):
    os.makedirs(DICHOS, exist_ok=True)
    ruta = os.path.join(DICHOS, slug(clave, 80) + ".json")
    if not os.path.exists(ruta):
        guardar_json(ruta, dict(d, guardado=iso()))


def dichos(tope=None):
    out = []
    for f in glob.glob(os.path.join(DICHOS, "*.json")):
        try:
            out.append(json.load(open(f, encoding="utf-8")))
        except Exception:
            pass
    out.sort(key=lambda x: x.get("fecha", ""), reverse=True)
    return out[:tope] if tope else out


def desarmar(v, c):
    p = canal.persona(c)
    b = conf(c)
    idi = "en" if p["idioma"] == "en" else "es"
    pedido = PEDIDO[idi] % {
        "canal": v["canal"], "bando": {"afin": "afín a nuestra página" if p["idioma"] == "es" else "on our side",
                                       "opositor": "del bando contrario" if p["idioma"] == "es" else "the other side"}.get(v.get("bando"), "referente"),
        "x": v.get("x"), "vistas": v.get("vistas"), "com": v.get("comentarios")}
    # transcripción completa: siempre en los Shorts (son cortos y baratos) y en todo lo de la oposición (sus argumentos
    # y datos, frase por frase, son el material para contestarles)
    if v.get("formato") == "corto" or v.get("bando") == "opositor":
        pedido += EXTRA[idi]["transcribir"]
    if v.get("bando") == "opositor":
        pedido += EXTRA[idi]["oposicion"]
    fin = None if v.get("formato") == "corto" else int(b["minutos_largos"]) * 60
    f, modelo = ia.video_json(c, "https://www.youtube.com/watch?v=" + v["id"], pedido, hasta_seg=fin)
    if not isinstance(f, dict):
        raise RuntimeError("respuesta inesperada")
    f.update({k: v.get(k) for k in ("id", "canal", "canal_id", "bando", "titulo", "fecha", "vistas", "likes", "comentarios", "dur", "formato", "x", "x_debate")})
    f["url"] = "https://www.youtube.com/watch?v=" + v["id"]
    f["analizado"] = iso()
    f["modelo"] = modelo
    guardar_json(os.path.join(FICHAS, v["id"] + ".json"), f)
    # lo que AFIRMA la oposición queda archivado para siempre (con fecha y fuente): sirve para el formato
    # "lo que dijeron vs lo que pasó". Si el video es de esta semana, además entra al mapa de material del día.
    afs = [a for a in (f.get("afirmaciones") or []) if isinstance(a, dict) and a.get("texto")]
    for i, a in enumerate(afs):
        guardar_dicho(dict(a, fuente=v["canal"], url=f["url"], fecha=v.get("fecha", "")[:10], bando=v.get("bando", ""),
                           fuerza=v.get("x")), "d-%s-%d" % (v["id"], i))
    if v.get("bando") == "opositor" and (afs or f.get("argumentos")) and v.get("fecha", "") >= (
            datetime.datetime.utcnow() - datetime.timedelta(days=7)).isoformat():
        try:
            from . import escucha
            escucha.guardar_mapa({"id": "yt-%s" % v["id"], "fecha": iso(), "programa": v["titulo"][:90], "medio": "%s (YouTube)" % v["canal"],
                                  "bando": "opositor", "conductor": "", "cuando": v.get("fecha", "")[:10], "resumen": f.get("tema", ""),
                                  "argumentos": (f.get("argumentos") or [])[:10],
                                  "momentos": [{"cita": a["texto"], "quien": a.get("quien", ""), "inicio": a.get("minuto", ""), "tipo": "afirmacion",
                                                "tema": a.get("dato", "") or f.get("tema", ""), "por_que_explota": a.get("con_que", ""),
                                                "nota": 7 if a.get("se_puede_contrastar") else 6} for a in afs]})
        except Exception as e:
            log("Mapa (YouTube): %s" % str(e)[:100])
    for i, ch in enumerate(f.get("chicanas") or [] if f.get("es_politico", True) is not False else []):
        if isinstance(ch, dict) and ch.get("texto"):
            guardar_chicana(dict(ch, fuente=v["canal"], url=f["url"], fecha=v.get("fecha", "")[:10], bando=v.get("bando", ""),
                                 fuerza=v.get("x"), origen="video"), "v-%s-%d" % (v["id"], i))
    return f


CUPO = os.path.join(BASE, "cupo.json")


def cupo_restante(c):
    """Cuántos videos más puede mirar HOY el estudio. Con las claves gratis hay un techo diario (por defecto 30) para que
    la radio, los guiones y la voz nunca se queden sin cupo. Con la clave paga hay otro techo (por defecto 150) que
    funciona como freno de gasto, además del tope mensual que pongas en Google Cloud."""
    b = conf(c)
    hoy = ahora().strftime("%Y-%m-%d")
    usado = leer_json(CUPO, {}).get(hoy, 0)
    propias = ia.claves_estudio()
    # con claves propias del estudio el techo es por clave (la producción no se toca); sin ellas, el techo protege a la producción
    techo = int(b.get("por_clave_estudio", 150)) * len(propias) if propias else int(b.get("gratis_por_dia", 30))
    return max(0, techo - usado)


def _gastar(k=1):
    hoy = ahora().strftime("%Y-%m-%d")
    d = leer_json(CUPO, {})
    d = {hoy: d.get(hoy, 0) + k}
    guardar_json(CUPO, d)


def desarmar_tanda(c=None, n=None):
    c = c or cfg()
    b = conf(c)
    n = int(n or os.environ.get("VL_BIB_VIDEOS") or b["videos_por_corrida"])
    n = min(n, cupo_restante(c))
    if n <= 0:
        log("Biblioteca: se llegó al techo diario del estudio (se retoma mañana; la producción tiene su cupo intacto)")
        return 0
    cola = leer_json(COLA, {"videos": []})
    hechas, fallos = 0, 0
    pendientes = list(cola.get("videos", []))
    while pendientes and hechas < n and fallos < 4:
        v = pendientes.pop(0)
        if os.path.exists(os.path.join(FICHAS, v["id"] + ".json")):
            continue
        try:
            _gastar()
            f = desarmar(v, c)
            hechas += 1
            log("📚 %s · %sx · %s → %s" % (v["canal"], v.get("x"), v["titulo"][:60], (f.get("formula") or "")[:90]))
        except Exception as e:
            fallos += 1
            v["intentos"] = v.get("intentos", 0) + 1
            if v["intentos"] < 3:
                pendientes.append(v)
            log("Biblioteca: no pude desarmar %s (%s)" % (v["id"], str(e)[:140]))
            if "sin cupo" in str(e) and all(x in str(e) for x in ("sin cupo",)):
                break
    cola["videos"] = [v for v in pendientes if not os.path.exists(os.path.join(FICHAS, v["id"] + ".json"))]
    guardar_json(COLA, cola)
    log("Biblioteca: %d videos desarmados en esta corrida · quedan %d en la cola" % (hechas, len(cola["videos"])))
    return hechas


# ---------------------------------------------------------------------------
# 3. CHICANAS HISTÓRICAS (no se borran nunca)
# ---------------------------------------------------------------------------
def guardar_chicana(ch, clave):
    os.makedirs(CHICANAS, exist_ok=True)
    ruta = os.path.join(CHICANAS, slug(clave, 80) + ".json")
    if not os.path.exists(ruta):
        guardar_json(ruta, dict(ch, guardada=iso()))


def chicanas_del_mapa():
    """Las chicanas, confesiones y frases de humor que la IA escuchó en radio y podcasts pasan al archivo permanente."""
    from . import escucha
    n = 0
    for r in escucha.leer_mapa(24 * 13):
        for m in r.get("momentos", []):
            if (m.get("tipo") in ("chicana", "humor", "jab", "contradiccion", "contradiction", "confesion", "confession")
                    and float(m.get("nota") or 0) >= 7 and m.get("cita")):
                guardar_chicana({"texto": m["cita"], "autor": m.get("quien", ""), "blanco": "", "contexto": m.get("tema", ""),
                                 "tipo": m.get("tipo", ""), "por_que_funciona": m.get("por_que_explota", ""), "fuente": "%s, %s" % (r.get("programa", ""), r.get("medio", "")),
                                 "fecha": str(r.get("fecha", ""))[:10], "bando": r.get("bando", ""), "fuerza": m.get("nota"),
                                 "origen": "radio", "clip": m.get("clip", "")}, "r-%s-%s" % (r["id"], m.get("inicio", "")))
                n += 1
    return n


def chicanas(tope=None):
    out = []
    for f in glob.glob(os.path.join(CHICANAS, "*.json")):
        try:
            out.append(json.load(open(f, encoding="utf-8")))
        except Exception:
            pass
    out.sort(key=lambda x: -float(x.get("fuerza") or 0))
    return out[:tope] if tope else out


# ---------------------------------------------------------------------------
# 4. MANUAL DE ESTRUCTURAS COMPROBADAS
# ---------------------------------------------------------------------------
def fichas():
    out = []
    for f in glob.glob(os.path.join(FICHAS, "*.json")):
        try:
            out.append(json.load(open(f, encoding="utf-8")))
        except Exception:
            pass
    return out


def sintetizar(c=None, forzar=False):
    c = c or cfg()
    b = conf(c)
    fs = fichas()
    man = leer_json(MANUAL, {})
    if not fs or (not forzar and len(fs) - int(man.get("fichas", 0)) < int(b["manual_cada"])):
        return False
    p = canal.persona(c)
    compacto = []
    # lo político primero (es el tema del canal); el entretenimiento solo aporta técnica de gancho y edición
    for f in sorted(fs, key=lambda f: (f.get("es_politico", True) is False, -float(f.get("x") or 0)))[:160]:
        compacto.append({"id": f["id"], "canal": f.get("canal"), "bando": f.get("bando"), "formato": f.get("formato"), "x": f.get("x"),
                         "politico": f.get("es_politico", True),
                         "x_debate": f.get("x_debate"), "dur": f.get("dur"), "gancho": f.get("gancho"), "formula": f.get("formula"),
                         "estructura": [e.get("funcion") for e in (f.get("estructura") or []) if isinstance(e, dict)][:12],
                         "recursos": (f.get("recursos") or [])[:6], "por_que": f.get("por_que_funciono"), "comentan": f.get("que_comentan")})
    pr = ("Sos el director creativo de %s (%s). Estas son %d fichas de videos de referentes que superaron con creces el promedio "
          "de su propio canal ('x' = cuántas veces). Sintetizá un MANUAL DE ESTRUCTURAS COMPROBADAS para reels de 25 a 60 segundos.\n"
          "Agrupá las fórmulas que se repiten entre canales distintos (una técnica que funciona en varios canales vale más que un "
          "golpe de suerte de uno). Ponderá por 'x'. Las fichas con politico=false son espectáculo u otros temas: usalas SOLO para "
          "técnica de gancho, ritmo y edición, nunca como modelo de tema. Devolvé SOLO JSON:\n"
          '{"estructuras": [{"id": "<slug corto>", "nombre": "...", "cuando_usar": "...", "pasos": ["<paso 1 con segundos aprox>", "..."], '
          '"gancho_modelo": "<cómo tiene que ser el gancho, con un ejemplo genérico>", "duracion_ideal": "<seg>", '
          '"recursos": ["..."], "ejemplos": ["<ids de video>"], "canales": <cuántos canales distintos la usan>, "fuerza": <x promedio>, '
          '"provoca": "<qué reacción logra: comentarios del rival, compartidos del propio...>"}],\n'
          ' "reglas_de_oro": ["<10 a 15 reglas concretas que se cumplen en casi todos los éxitos>"],\n'
          ' "ganchos": [{"patron": "...", "fuerza": <x promedio>}],\n'
          ' "errores": ["<lo que NO aparece nunca en los éxitos>"]}\n'
          "Entre 12 y 20 estructuras, de la más fuerte a la más débil. Escribí en castellano rioplatense.\n\nFICHAS:\n%s") % (
        p["nombre"], p["publico"], len(compacto), json.dumps(compacto, ensure_ascii=False))
    r, modelo = ia.llamar(c, [{"text": pr}], temperatura=0.4, solo=ia.claves_estudio() or None)
    if not isinstance(r, dict) or not r.get("estructuras"):
        raise RuntimeError("el manual salió vacío")
    r.update({"fecha": iso(), "fichas": len(fs), "modelo": modelo})
    guardar_json(MANUAL, r)
    log("📘 Manual actualizado: %d estructuras comprobadas a partir de %d videos" % (len(r["estructuras"]), len(fs)))
    return True


def manual():
    return leer_json(MANUAL, {})


def ids_estructuras():
    return [e.get("id") for e in manual().get("estructuras", []) if e.get("id")]


def sembrar(est):
    """El aprendizaje arranca con la experiencia ajena: cada estructura entra con ventaja según su fuerza. A medida que
    el canal acumula resultados propios, esa ventaja pesa cada vez menos (la ponen en minoría los datos reales)."""
    from vl import aprender as va
    for e in manual().get("estructuras", []):
        if not e.get("id"):
            continue
        br = va._brazo(est, "estructura", e["id"])
        if not br.get("sembrado"):
            try:
                f = float(e.get("fuerza") or 2)
            except Exception:
                f = 2.0
            br["ok"] = br.get("ok", 0) + min(4.0, 0.5 + f / 3)
            br["sembrado"] = True


def para_el_guion(idioma="es", tema=""):
    man = manual()
    if not man.get("estructuras"):
        return ""
    en = idioma == "en"
    L = [("PROVEN STRUCTURES (taken apart from %d videos that beat their channel's average; build every idea ON one of these, "
          "copy the mechanics never the words):" if en else
          "ESTRUCTURAS COMPROBADAS (salen de desarmar %d videos de referentes que superaron con creces el promedio de su canal; "
          "armá cada idea SOBRE una de estas, copiando la mecánica, nunca las palabras):") % man.get("fichas", 0)]
    for e in man["estructuras"][:16]:
        L.append("- [%s] %s (fuerza %sx, %s canales) · cuándo: %s\n    pasos: %s\n    gancho: %s · provoca: %s" % (
            e.get("id"), e.get("nombre"), e.get("fuerza"), e.get("canales"), e.get("cuando_usar", ""),
            " → ".join(e.get("pasos", [])[:7]), e.get("gancho_modelo", ""), e.get("provoca", "")))
    if man.get("reglas_de_oro"):
        L.append(("GOLDEN RULES: " if en else "REGLAS DE ORO: ") + " | ".join(man["reglas_de_oro"][:15]))
    if man.get("errores"):
        L.append(("NEVER: " if en else "NUNCA: ") + " | ".join(man["errores"][:8]))
    ds = dichos()
    if ds:
        tt = set(re.findall(r"[a-z]{5,}", norm(tema)))
        rel = sorted(ds, key=lambda x: (-(len(tt & set(re.findall(r"[a-z]{5,}", norm(x.get("texto", "") + " " + x.get("dato", "")))))),
                                        x.get("fecha", "") and -int(x["fecha"].replace("-", "")[:8] or 0)))[:10]
        L.append(("WHAT THE OTHER SIDE CLAIMED (dated, verbatim; perfect for 'what they said vs what happened'. Quote verbatim, "
                  "with who and when; the rebuttal must use OFFICIAL DATA from the material):" if en else
                  "LO QUE AFIRMÓ LA OPOSICIÓN (con fecha, textual; ideal para 'lo que dijeron vs lo que pasó'. Citalo textual, con quién "
                  "y cuándo; la respuesta tiene que salir de los DATOS OFICIALES del material):"))
        for x in rel:
            L.append('- [%s] "%s" — %s (%s)%s' % (x.get("fecha", ""), x.get("texto", "")[:220], x.get("quien", ""), x.get("fuente", ""),
                                                 (" · dato: " + x["dato"]) if x.get("dato") else ""))
    chs = chicanas()
    if chs:
        tt = set(re.findall(r"[a-z]{5,}", norm(tema)))
        rel = sorted(chs, key=lambda x: (-(len(tt & set(re.findall(r"[a-z]{5,}", norm(x.get("texto", "") + " " + x.get("contexto", "")))))),
                                         -float(x.get("fuerza") or 0)))[:14]
        L.append(("ZINGER ARCHIVE (tone reference; if you quote one, it must be verbatim and credited to its author; never pass it off as ours):" if en else
                  "ARCHIVO DE CHICANAS (referencia de tono; si citás una, textual y con el crédito de quien la dijo; nunca como propia):"))
        for x in rel:
            L.append('- "%s" — %s (%s, %s) · contra: %s' % (x.get("texto", "")[:200], x.get("autor", ""), x.get("fuente", ""), x.get("fecha", ""), x.get("blanco", "")))
    return "\n".join(L)


def estado():
    m = manual()
    return {"fichas": len(fichas()), "en_cola": len(leer_json(COLA, {"videos": []}).get("videos", [])),
            "chicanas": len(glob.glob(os.path.join(CHICANAS, "*.json"))), "dichos_oposicion": len(glob.glob(os.path.join(DICHOS, "*.json"))),
            "estructuras": len(m.get("estructuras", [])), "manual": m.get("fecha", ""), "cupo_estudio_hoy": cupo_restante(cfg())}


def main():
    c = cfg()
    a = sys.argv[1] if len(sys.argv) > 1 else "auto"
    if a == "estado":
        print(json.dumps(estado(), ensure_ascii=False, indent=1)); return
    if a == "catalogar":
        catalogar(c); return
    if a == "manual":
        sintetizar(c, forzar=True); return
    cola = leer_json(COLA, {})
    if not cola.get("actualizado") or (ahora() - desde_iso(cola["actualizado"])).total_seconds() > 6 * 86400 or not cola.get("videos"):
        try:
            catalogar(c)
        except Exception as e:
            log("Biblioteca: catálogo no disponible (%s)" % str(e)[:150])
    desarmar_tanda(c)
    try:
        chicanas_del_mapa()
    except Exception as e:
        log("Chicanas de la radio:", str(e)[:100])
    try:
        sintetizar(c)
    except Exception as e:
        log("Manual no actualizado (%s)" % str(e)[:150])
    try:
        from . import informe
        informe.si_toca(c)
    except Exception as e:
        log("Informe semanal no generado (%s)" % str(e)[:150])
    log("Biblioteca: %s" % json.dumps(estado(), ensure_ascii=False))


if __name__ == "__main__":
    main()
