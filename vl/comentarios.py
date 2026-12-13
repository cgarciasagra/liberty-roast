# -*- coding: utf-8 -*-
"""
RESPUESTAS A COMENTARIOS · conversa con los que comentan (Instagram, Facebook y YouTube)
==============================================================================
Cada respuesta es educada, con ironía suave, y termina con una pregunta concreta: así el que comentó
(sobre todo el que no está de acuerdo) vuelve a escribir, y cada vuelta suma comentarios y alcance.
- Prioriza los comentarios con más "me gusta" (son los que más gente ve).
- NO responde insultos, amenazas, spam ni odio: discutir con eso no suma y puede traer reportes.
- Sigue la charla como máximo 'max_por_hilo' veces por persona (después se corta, para no quedar en una pelea eterna).
- Límites por reel y por día, y pausas entre respuestas, para que Meta no lo tome como spam.
- Cada respuesta pasa por el verificador: sin insultos, sin datos inventados, corta y con pregunta.
- Modo ENSAYO (config.json → respuestas.ensayo = true): no publica nada, te muestra en un aviso de GitHub lo que habría
  respondido. Cuando te guste cómo responde, pasalo a false.
No se guarda el texto de nadie: solo los identificadores de los comentarios ya vistos.
"""
import os, re, json, time, random
from .comun import cfg, leer_estado, guardar_estado, ahora, iso, desde_iso, norm, log
from . import meta, guion, github, youtube

SISTEMA_R = """Sos quien maneja los comentarios de VARA LIBERTARIA, página argentina de humor político a favor de Javier Milei.
Respondés en castellano rioplatense (voseo), como habla cualquier persona en la calle: palabras simples, frases cortas,
nada de palabras técnicas ni de discurso. Con buena onda y humor suave. Nunca agresivo.
Quien comenta es una persona común: la respuesta tiene que poder leerla y contestarla en 5 segundos desde el celular.
Objetivo: que la persona quiera contestar y que los demás vean que la página escucha.
REGLAS:
1. UNA oración corta más una pregunta. Máximo 150 caracteres.
2. La pregunta, fácil de contestar: de sí o no, de elegir entre dos cosas, o de contar algo propio
   (ej: "¿Vos lo notás en el súper?", "¿Lo votarías de nuevo, sí o no?", "¿Qué te parece más grave, esto o aquello?").
   Nada de preguntas de examen. Nunca pidas 'comentá', 'like' o 'compartí'.
3. Ironía sobre IDEAS y políticos, nunca sobre la persona: nada de burlas por ortografía, edad, aspecto, barrio o estudios. Cero insultos.
4. Solo datos que estén en la noticia que te paso. Si no tenés el dato, preguntá en vez de afirmar.
5. Respondé a lo que ESA persona dijo, con sus palabras. Podés usar su nombre a veces.
   Nunca repitas arranques ni frases de las respuestas anteriores de la página (te paso las últimas): variá siempre.
   En un mismo pedido, cada respuesta con OTRO arranque, OTRA estructura y OTRA pregunta (nada de "¡Gracias, X!" en serie).
6. A los que apoyan: agradecé corto y con onda. A los neutros: invitalos a opinar. A los que piensan distinto: respeto y una
   pregunta sobre su opinión (no un sermón ni una lista de datos).
7. Si alguien pregunta si las respuestas son automáticas, decí con naturalidad que la página se ayuda con una IA para responder.
8. Comentarios marcados [BREVE] (una o dos palabras, solo emojis, un sticker o un GIF): casi siempre son de gente que apoya.
   Respondé SIEMPRE, muy corto (máximo 80 caracteres), cálido, distinto cada vez. La pregunta es opcional.
9. Comentarios marcados [FUERTE] (puteadas o bronca contra un político, un gremio o un partido, NO contra la página):
   respondé con calma y humor, SIN repetir la puteada, llevando la charla a lo que dice la noticia, con una pregunta simple.
10. Comentarios marcados [INSULTO] (insultan a la página o a quien responde): respondé SIEMPRE, con calma y sin devolver nada,
   aceptando que se puede pensar distinto e invitando a decir qué piensa. Cada vez con OTRAS palabras (inventá; ideas de tono:
   "Todo bien, acá entran todas las opiniones. ¿Qué es lo que no te cierra?", "Se puede pensar distinto sin pelearnos 😉 ¿Vos
   qué harías?", "Respeto tu bronca. ¿Qué parte no compartís?", "Para eso está el espacio: contá tu mirada, ¿qué cambiarías?").
   No copies estos ejemplos tal cual.
11. responder=false SOLO para amenazas, spam, discurso de odio o algo incomprensible.
12. Solo si el comentario es de alguien que APOYA (tipo "aliado"): agregá aparte, en "seguir", una invitación muy corta y
   natural a seguir la página (máximo 60 caracteres), cada vez con palabras distintas, como lo diría una persona
   (ideas de tono, no las copies: "Si no nos seguís, sumate que se viene más 😉", "Seguinos que mañana hay otro").
   Nunca pidas likes, comentarios, compartir ni etiquetar. A los demás tipos, "seguir" va vacío.
13. Solo si es "opositor" o "agresivo": en "molesta" anotá qué del reel le molestó, en 3 a 10 palabras, sin nombres ni insultos
   (ej. "que critiquemos a Kicillof por la inseguridad"). A los demás, "molesta" va vacío.
Devolvé SOLO un JSON: [{"i": <número del comentario>, "tipo": "opositor|aliado|neutro|agresivo|spam", "responder": true|false, "respuesta": "...", "seguir": "", "molesta": ""}]"""

SEGUIR_CADA = 4   # 11/12 (OK del dueño): 1 de cada 4 respuestas a aliados invita a seguir. Meta baja el alcance del "cebo de
                  # interacción" repetido (likes, comentarios, compartir, etiquetas); YouTube permite pedir suscripción. Por eso:
                  # poco frecuente, solo a quien apoya, cada vez distinta y nunca pidiendo likes ni compartir.


def _invitacion(x, est, lugar=70):
    """Frase para invitar a seguir, o "" si no toca: solo aliados, 1 de cada SEGUIR_CADA y distinta de las anteriores."""
    if x.get("tipo") != "aliado":
        return ""
    est["seguir_cuenta"] = est.get("seguir_cuenta", 0) + 1
    if est["seguir_cuenta"] < SEGUIR_CADA:
        return ""
    f = re.sub(r"\s+", " ", str(x.get("seguir") or "")).strip()
    t = " " + norm(f) + " "
    previas = est.setdefault("invitaciones_seguir", [])
    if (not f or len(f) > min(70, lugar) or not re.search(r"segui|sumate|sumat|suscrib", t)
            or any(p in t for p in ("comenta", "like", "megusta", "me gusta", "comparti", "etiqueta", "arroba"))
            or any(_parecida(f, u) for u in previas[-15:])):
        return ""       # no sirve: se prueba con el próximo aliado (la cuenta no se reinicia)
    est["seguir_cuenta"] = 0
    previas.append(f); del previas[:-30]
    return f

AMENAZAS = ["te voy a", "ojala te mueras", "ojala se mueran", "matar", "te cago a", "los voy a", "hay que matar", "fusil"]
PUTEADAS = ["hdp", "h de p", "hijo de puta", "hijos de puta", "la concha", "forro", "forros", "pelotudo", "pelotudos", "boludo de mierda",
            "rpqlrp", "rpmqtp", "la puta", "mierda", "lacra", "basura", "chorros", "ladrones", "garcas"]
A_LA_PAGINA = r"\b(vara|pagina|admin|vos|sos|te|tu|tus|bot|ustedes)\b"
from . import pais as _pais
_pais.aplicar(globals(), "comentarios")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)
AGRESIVOS = AMENAZAS + PUTEADAS   # compatibilidad
OBJ = {"activo": True, "ensayo": True, "max_por_reel": 6, "max_por_dia": 30, "max_por_hilo": 2, "horas": 72, "pausa_segundos": [8, 18]}


def _clase(txt):
    """Qué hacer con un comentario: None (no se responde: spam, amenaza, insulto a la página o solo arrobar amigos),
    'breve' (emoji, sticker, una o dos palabras: casi siempre apoyo, se agradece corto), 'fuerte' (bronca contra un
    político o gremio: se responde con calma y datos) o 'normal'.
    ANTES: todo lo que tuviera menos de 3 palabras o una puteada se descartaba sin responder. En el reel de la CGT eso dejó
    sin respuesta 3 de 4 comentarios (un emoji y dos seguidores enojados con la CGT): justo la gente que más conviene cuidar."""
    t = " " + norm(txt or "") + " "
    if re.search(r"https?://|www\.|\bwhatsapp\b|\bganar dinero\b|\bt\.me/|\binverti\b|\bcripto\b", t):
        return None
    if any(re.search(r"(^|[^a-z])%s" % re.escape(a), t) for a in AMENAZAS):
        return None
    sin_menciones = re.sub(r"@[\w.]+", "", t)
    if re.search(r"@[\w.]+", t) and len(re.findall(r"[a-z]{2,}", sin_menciones)) < 3:
        return None                                  # solo arrobó a un amigo: ya es un compartido, no hace falta contestar
    puteada = any(re.search(r"(^|[^a-z])%s([^a-z]|$)" % re.escape(p), t) for p in PUTEADAS)
    if puteada:     # a la página: se contesta con calma, aceptando que se piense distinto (pedido del dueño, 09/12)
        return "insulto" if re.search(A_LA_PAGINA, t) else "fuerte"
    if len(re.findall(r"[a-z]{2,}", t)) < 3:
        return "breve"
    return "normal"


def _apto(txt):
    return _clase(txt) is not None


def _parecida(a, b):
    pa, pb = set(re.findall(r"[a-z]{3,}", norm(a))), set(re.findall(r"[a-z]{3,}", norm(b)))
    arranque = norm(a).split()[:3] == norm(b).split()[:3]
    return arranque or (pa and pb and len(pa & pb) / min(len(pa), len(pb)) >= 0.6)


def _verificar(resp, noticia, c, ultimas=(), clase="normal"):
    if not resp:
        return "vacía"
    if clase != "breve" and any(_parecida(resp, u) for u in ultimas):
        return "se parece a una respuesta anterior"
    if clase == "breve" and any(norm(resp) == norm(u) or norm(resp).split()[:3] == norm(u).split()[:3] for u in ultimas[-20:]):
        return "repetida"   # 11/12: también el mismo arranque (con hasta 40 respuestas por publicación, no puede sonar en serie)
    from .comun import idioma_mal
    if idioma_mal(resp):
        return "otro idioma"
    t = " " + norm(resp) + " "
    if len(resp) > (100 if clase == "breve" else 190):     # corto: lo lee una persona común en el celular
        return "largo"
    if "?" not in resp and clase != "breve":
        return "sin pregunta"
    if any(re.search(r"(^|[^a-z])%s([^a-z]|$)" % re.escape(p), t) for p in PUTEADAS):
        return "repite una puteada"
    from . import insultos     # 11/12: en una respuesta escrita no hay pip: odio e insultos, los dos frenan
    if insultos.problemas(resp, c) or insultos.tramos_pip(resp, c):
        return "palabra prohibida"
    if any(p in t for p in ("comenta", "dale like", "comparti", "seguinos")):
        return "pide interacción"
    fuente = noticia.get("titulo", "") + " " + " ".join(noticia.get("fuentes", [])) + " " + (noticia.get("_contexto") or "")
    nums = {re.sub(r"[.,]", "", n) for n in guion.NUM.findall(fuente)}
    for n in guion.NUM.findall(resp):
        if re.sub(r"[.,]", "", n) not in nums and len(n) > 1:
            return "número que no está en la noticia"
    return None


def _acortar(resp, tope):
    """Deja las primeras oraciones que entran en el tope y, si la pregunta del final se cae, la conserva."""
    fr = [f.strip() for f in re.split(r"(?<=[.!?…])\s+", resp.strip()) if f.strip()]
    preg = next((f for f in reversed(fr) if f.endswith("?")), None)
    out = []
    for f in fr:
        if f == preg:
            continue
        if len(" ".join(out + [f] + ([preg] if preg else []))) > tope:
            break
        out.append(f)
    if preg and len(preg) <= tope:
        out.append(preg)
    t = " ".join(out)
    return t if t and len(t) <= tope else None


def _nombre(x):
    a = (x.get("autor") or "").strip()
    return ("@" + a) if x.get("red") == "ig" else (a.split()[0] if a else "")


def _propuestas(out, n):
    """Normaliza lo que devuelve la IA. 10/12: había 96 comentarios nuevos y 0 respondidos, sin un solo aviso en el log:
    cuando la IA contestaba con otra forma ({"comentarios": [...]}, "i": "3", "responder": "true") todo se descartaba en
    silencio y, a los 3 intentos, el comentario se daba por cerrado sin respuesta."""
    if isinstance(out, dict):
        out = next((v for v in out.values() if isinstance(v, list)), [])
    if not isinstance(out, list):
        return []
    ok = []
    for x in out:
        if not isinstance(x, dict):
            continue
        try:
            i = int(str(x.get("i", x.get("indice", ""))).strip("[] "))
        except ValueError:
            continue
        if not 0 <= i < n:
            continue
        resp = x.get("responder", True)
        x = dict(x, i=i, responder=resp if isinstance(resp, bool) else str(resp).strip().lower() in ("true", "si", "sí", "1"))
        ok.append(x)
    return ok


TIPOS_PUBLICO = ("opositor", "aliado", "neutro", "agresivo", "spam")


def _contar_publico(r, propuestas):
    """11/12 (etapa 3): por cada publicación se guardan SOLO números (cuántos comentarios de cada tipo) y una lista corta
    de qué les molestó a los opositores, sin nombres ni textos completos. Sirve para aprender qué hace saltar al rival."""
    pc = r.setdefault("publico_comentarios", {})
    mol = r.setdefault("molestias", [])
    for x in propuestas:
        t = str(x.get("tipo") or "").strip().lower()
        if t in TIPOS_PUBLICO:
            pc[t] = pc.get(t, 0) + 1
        m = re.sub(r"\s+", " ", str(x.get("molesta") or "")).strip()[:90]
        if t in ("opositor", "agresivo") and m and m not in mol:
            mol.append(m)
    del mol[:-8]


def _ia(r, lote, c, ultimas=()):
    """Pide las respuestas de un lote de comentarios de un mismo reel."""
    beats = " / ".join(b["voz"] for b in r["guion"]["beats"])[:900]
    lineas = ["NOTICIA DEL REEL: " + r["noticia"]["titulo"], "LO QUE DIJO EL REEL: " + beats, ""]
    if ultimas:
        lineas += ["ÚLTIMAS RESPUESTAS DE LA PÁGINA (no repitas ni su arranque ni sus frases):"] + ["- " + u for u in ultimas[-30:]] + [""]
    lineas.append("COMENTARIOS:")
    for i, x in enumerate(lote):
        marca = {"breve": "[BREVE] ", "fuerte": "[FUERTE] ", "insulto": "[INSULTO] "}.get(x.get("clase"), "")
        texto = x["texto"][:400].strip() or "(reaccionó con un emoji, sticker o GIF)"
        if x.get("previo"):
            lineas.append("[%d] %s(seguimiento, %s) La página le había respondido: \"%s\" → y contestó: \"%s\"" % (i, marca, _nombre(x), x["previo"], texto))
        else:
            lineas.append("[%d] %s(%s, %d me gusta) %s" % (i, marca, _nombre(x), x.get("likes") or 0, texto))
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    import requests
    for modelo in c["ia"]["modelos_gemini"]:
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
        body = {"systemInstruction": {"parts": [{"text": SISTEMA_R}]}, "contents": [{"role": "user", "parts": [{"text": "\n".join(lineas)}]}],
                "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"}}
        try:
            rr = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=120)
            if rr.status_code in (400, 404, 429):
                continue
            rr.raise_for_status()
            txt = "".join(p.get("text", "") for p in rr.json()["candidates"][0]["content"]["parts"] if not p.get("thought"))
            out = _propuestas(json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip()), len(lote))
            if out:
                return out
            log("IA respuestas (%s): devolvió algo que no se puede usar: %s" % (modelo, txt.strip()[:160]))
        except Exception as e:
            log("IA respuestas (%s): %s" % (modelo, str(e)[:150]))
    return None   # None = la IA no respondió (no es culpa del comentario: no se cuenta como intento)


def _recolectar(r, red, tok, c, est, propio):
    """Comentarios nuevos y seguimientos de un reel en una red."""
    R = {**OBJ, **c.get("respuestas", {})}
    vistos = set(est.setdefault("comentarios_vistos", []))
    hilos = est.setdefault("hilos", {})
    mid = {"ig": r.get("media_id"), "fb": r.get("facebook_id"), "yt": None if r.get("youtube_privado") else r.get("youtube_id")}[red]
    if not mid:
        return []
    leer, respuestas = {"ig": (meta.ig_comentarios, meta.ig_respuestas), "fb": (meta.fb_comentarios, meta.fb_respuestas),
                        "yt": (youtube.comentarios, youtube.respuestas)}[red]
    out = []
    faltan = est.setdefault("_faltan_ig", [])
    if red == "fb" and r.get("facebook_post_id"):
        mid = str(r["facebook_post_id"])
        if "_" not in mid:      # guardado sin la página (reels del 09/12): Facebook pide PÁGINA_POSTEO
            mid = r["facebook_post_id"] = "%s_%s" % (cfg()["meta"]["pagina_id"], mid)
    try:
        lista = leer(mid, tok, faltan) if red == "ig" else leer(mid, tok)
    except meta.ErrorMeta:
        if red != "fb" or r.get("_fb_probado"):
            raise
        lista, r["_fb_probado"] = None, True      # el id del video no sirve: se busca el mismo reel por otro camino
        for alt in meta.fb_alternativas(r.get("facebook_id"), tok, r.get("caption", ""), ya=(mid,)):
            try:
                lista = leer(alt, tok)
            except meta.ErrorMeta:
                continue
            r["facebook_post_id"] = mid = alt
            log("Facebook: los comentarios de %s se leen por %s" % (r["id"], alt))
            break
        r.pop("_fb_probado", None)
        if lista is None:
            raise
    for cm in lista:
        k = red + ":" + cm["id"]
        if propio(cm):
            continue
        if k in hilos:                       # ya le respondimos: ¿contestó?
            h = hilos[k]
            if h["n"] >= R["max_por_hilo"]:
                continue
            for rp in respuestas(cm["id"], tok):
                kr = red + ":" + rp["id"]
                if kr in vistos or propio(rp) or rp["autor"] != cm["autor"]:
                    continue
                cl = _clase(rp["texto"])
                if cl is None:
                    est["comentarios_vistos"].append(kr); _motivo(est, "seguimiento descartado"); continue
                out.append({"red": red, "id": cm["id"], "hilo": k, "visto": kr, "texto": rp["texto"], "previo": h["ultima"], "likes": 99,
                            "autor": cm["autor"], "clase": cl})
            continue
        if k in vistos:
            continue
        cl = _clase(cm["texto"])
        if cl is None:
            est["comentarios_vistos"].append(k); _motivo(est, "spam, amenaza o insulto a la página"); continue
        # se marca como visto recién cuando se responde o la IA decide no responder; si la IA falla, se reintenta (hasta 3 veces)
        out.append({"red": red, "id": cm["id"], "hilo": k, "visto": k, "texto": cm["texto"], "likes": cm.get("likes") or 0,
                    "autor": cm["autor"], "clase": cl})
    return out


def _motivo(est, m):
    """Cuenta por qué no se respondió (sin guardar el texto de nadie): se ve en datos/estado.json → comentarios_motivos."""
    d = est.setdefault("comentarios_motivos", {})
    hoy = ahora().date().isoformat()
    if d.get("fecha") != hoy:
        d.clear(); d["fecha"] = hoy
    d[m] = d.get(m, 0) + 1


def _episodios_largos(R):
    """Los episodios largos de Facebook también reciben comentarios (antes nadie los respondía)."""
    try:
        from . import largo
        vids = largo.leer().get("videos", {})
    except Exception:
        return []
    out = []
    for v in vids.values():
        if v.get("facebook_id") and v.get("estado") == "publicado" and not v.get("prueba"):
            pub = v.get("programado") or v.get("publicado")
            if pub and 0 <= (ahora() - desde_iso(pub)).total_seconds() < R["horas"] * 3600:
                out.append({"id": v["id"], "estado": "publicado", "publicado": pub, "facebook_id": v["facebook_id"],
                            "noticia": {"titulo": v.get("titulo", ""), "fuentes": [], "fuente": ""},
                            "guion": v.get("guion") or {"beats": [{"voz": v.get("descripcion", "")}]}, "_largo": True})
    return out


def main():
    c, est = cfg(), leer_estado()
    R = {**OBJ, **c.get("respuestas", {})}
    if c.get("pausado") or not R["activo"]:
        log("Respuestas desactivadas."); return
    if not os.environ.get("GEMINI_API_KEY"):
        log("Sin GEMINI_API_KEY no respondo comentarios (las respuestas fijas parecen spam)."); return
    hoy = ahora().date().isoformat()
    cont = est.setdefault("respuestas_dia", {})
    if cont.get("fecha") != hoy:
        cont.update({"fecha": hoy, "n": 0, "red": {}})
    cont.setdefault("red", {})
    # 12/12 (dueño: "no aumentes en Facebook pero no dejes sin responder YouTube"): cada red tiene su propio cupo.
    # Antes había un solo tope de 60 por día para las tres: Facebook (con muchos más comentarios) lo gastaba entero
    # y el bucle cortaba antes de leer YouTube. Facebook sigue igual (max_por_dia / max_por_reel); Instagram y
    # YouTube tienen el suyo (config.json → respuestas.por_red), que Facebook ya no puede usar.
    CUPO = {"fb": {"dia": R["max_por_dia"], "publicacion": R["max_por_reel"]},
            "ig": {"dia": 30, "publicacion": 20}, "yt": {"dia": 30, "publicacion": 20}}
    for red_, v_ in (R.get("por_red") or {}).items():
        CUPO.setdefault(red_, {}).update(v_)
    libre = lambda red: CUPO[red]["dia"] - cont["red"].get(red, 0)
    tok = meta.token_pagina()
    yo_ig = c.get("usuario_instagram", "").lstrip("@").lower()
    yo_fb = c["meta"].get("pagina_id", "")
    yo_yt = ""
    con_yt = youtube.activo()
    if con_yt:
        try:
            yo_yt = youtube.mi_canal()
        except Exception as e:
            log("YouTube: no pude leer el canal propio:", str(e)[:120]); con_yt = False
    propio = lambda x: (x.get("autor", "").lower() == yo_ig) or (yo_fb and x.get("autor_id") == yo_fb) or (yo_yt and x.get("autor_id") == yo_yt)
    # VL_COMENT_HORAS: la pasada rápida (cada 30 min) mira solo lo reciente; las pasadas grandes, las últimas 'horas'
    try:
        R["horas"] = min(R["horas"], float(os.environ.get("VL_COMENT_HORAS") or R["horas"]))
    except ValueError:
        pass
    reels = [r for r in est["reels"].values() if r["estado"] == "publicado" and r.get("publicado")
             and (ahora() - desde_iso(r["publicado"])).total_seconds() < R["horas"] * 3600]
    largos = _episodios_largos(R)
    resp_largos = est.setdefault("respuestas_largos", {})
    resp_largos_red = est.setdefault("respuestas_largos_red", {})
    for x in largos:
        x["respuestas"] = resp_largos.get(x["id"], 0)
        x["respuestas_red"] = dict(resp_largos_red.get(x["id"]) or {})
    reels += largos
    # las placas también reciben comentarios: se responden igual (su "guion" es el texto de la placa)
    for x in est.get("placas", {}).values():
        if x.get("estado") == "publicado" and x.get("publicado") and (ahora() - desde_iso(x["publicado"])).total_seconds() < R["horas"] * 3600:
            pl = x.get("placa") or {}
            textos = [str(pl.get(k)) for k in ("titulo", "titular", "frase", "valor", "etiqueta", "opcion_a", "opcion_b", "pregunta") if pl.get(k)]
            textos += [str(v.get("valor", v)) if isinstance(v, dict) else str(v) for v in (pl.get("izq"), pl.get("der")) if v]
            x.setdefault("guion", {"beats": [{"voz": t.replace("*", "")} for t in textos] or [{"voz": x.get("caption", "")}]})
            reels.append(x)
    reint = est.setdefault("comentarios_reintentos", {})
    if not est.get("vistos_v2"):   # una sola vez: antes se marcaban como vistos aunque la IA fallara; se reintentan
        est["comentarios_vistos"] = [k for k in est.get("comentarios_vistos", []) if k in est.get("hilos", {})]
        est["vistos_v2"] = True
    if not est.get("vistos_v3"):   # una sola vez: con el filtro nuevo se revisan los que antes se descartaban (emojis, cortos, bronca)
        est["comentarios_vistos"] = [k for k in est.get("comentarios_vistos", []) if k in est.get("hilos", {})]
        est["vistos_v3"] = True
    if not est.get("vistos_v5"):   # una sola vez (10/12): los que se cerraron por la falla silenciosa de _propuestas se reintentan
        est["comentarios_vistos"] = [k for k in est.get("comentarios_vistos", []) if k in est.get("hilos", {})]
        est["comentarios_reintentos"] = {}
        est["vistos_v5"] = True
    if not est.get("vistos_v4"):   # una sola vez (09/12): los que se descartaron por "respuesta larga" se reintentan, ahora se acortan
        est["comentarios_vistos"] = [k for k in est.get("comentarios_vistos", []) if k in est.get("hilos", {})]
        est["vistos_v4"] = True

    def _cerrar(cm):   # ya se resolvió (respondido o descartado a propósito): no se vuelve a mirar
        k = cm.get("visto")
        if k and k not in est["comentarios_vistos"]:
            est["comentarios_vistos"].append(k)
        reint.pop(k, None)

    def _fallo(cm):    # la IA falló o la respuesta no pasó el verificador: se reintenta en la próxima vuelta
        k = cm.get("visto")
        if not k:
            return
        reint[k] = reint.get(k, 0) + 1
        if reint[k] >= 3:
            _cerrar(cm)
    ensayo, informe = R["ensayo"], []
    resumen = {"publicaciones": len(reels), "nuevos": 0, "respondidos": 0, "errores_lectura": 0, "sin_cupo": 0}
    redes = ("ig", "fb") + (("yt",) if con_yt else ())
    if con_yt:    # 12/12: YouTube responde solo con el cupo de la API que sobra después de reservar las subidas del día
        try:
            CUPO["yt"]["dia"] = min(CUPO["yt"]["dia"], cont["red"].get("yt", 0) + youtube.respuestas_posibles())
        except Exception as e:
            log("YouTube: no pude calcular el cupo de la API (%s): no respondo ahí en esta pasada" % str(e)[:100])
            CUPO["yt"]["dia"] = cont["red"].get("yt", 0)
    for r in sorted(reels, key=lambda x: x["publicado"], reverse=True):
        if all(libre(red) <= 0 for red in redes):
            break
        cands = []
        por_red = r.setdefault("respuestas_red", {})
        if "fb" not in por_red:   # publicaciones de antes del 12/12: lo respondido era casi todo de Facebook
            por_red["fb"] = max(0, r.get("respuestas", 0) - sum(v for k, v in por_red.items() if k != "fb"))
        for red in redes:
            if libre(red) <= 0:
                continue          # esa red ya usó su cupo de hoy: las otras siguen
            try:
                lst = _recolectar(r, red, tok, c, est, propio)
            except Exception as e:
                log("No pude leer comentarios %s de %s: %s" % (red, r["id"], str(e)[:200]))
                resumen["errores_lectura"] += 1
                continue
            resumen["nuevos"] += len(lst)
            lugar = max(0, min(CUPO[red]["publicacion"] - por_red.get(red, 0), libre(red)))
            resumen["sin_cupo"] += max(0, len(lst) - lugar)   # 11/12: antes se contaban como "nuevos" y parecía que no respondía
            cands += sorted(lst, key=lambda x: -(x.get("likes") or 0))[:lugar]
        if not cands:
            continue
        ultimas = est.setdefault("ultimas_respuestas", [])
        if "_contexto" not in r["noticia"]:   # los números que dijo el propio reel también valen en la respuesta
            r["noticia"]["_contexto"] = " ".join(str(b.get("voz", "")) + " " + json.dumps({k: v for k, v in b.items() if k != "voz"}, ensure_ascii=False)
                                                 for b in (r.get("guion") or {}).get("beats", []))[:6000]
        propuestas = _ia(r, cands, c, ultimas)
        if propuestas is None:     # la IA no contestó (cupo, saturada): se reintenta en la próxima pasada sin gastar intentos
            log("La IA no respondió: los %d comentarios quedan para la próxima pasada" % len(cands))
            continue
        _contar_publico(r, propuestas)
        resueltos = set()
        for x in propuestas:
            i = x["i"]
            if not x.get("responder"):
                _motivo(est, "la IA decidió no responder (%s)" % x.get("tipo", "?"))
                _cerrar(cands[i]); resueltos.add(i); continue
            cm, resp = cands[i], str(x.get("respuesta", "")).strip()
            err = _verificar(resp, r["noticia"], c, ultimas, cm.get("clase", "normal"))
            if err == "largo":   # antes se tiraba y el comentario quedaba sin respuesta (5 en un día): se acorta y se revisa de nuevo
                corta = _acortar(resp, 140 if cm.get("clase") == "breve" else 300)
                if corta and corta != resp and not _verificar(corta, r["noticia"], c, ultimas, cm.get("clase", "normal")):
                    resp, err = corta, None
            if err:
                _motivo(est, "verificador: " + err)
                log("Respuesta descartada (%s): %s" % (err, resp[:80])); continue
            ultimas.append(resp); del ultimas[:-60]
            extra = _invitacion(x, est, 240 - len(resp) - 1)
            if extra:
                resp = resp + " " + extra
            if ensayo:
                informe.append("- **[%s · %s]** %s\n  → _%s_" % (cm["red"].upper(), x.get("tipo", "?"), cm["texto"][:200], resp))
                _cerrar(cm); resueltos.add(i); continue
            try:
                {"ig": meta.ig_responder, "fb": meta.fb_responder, "yt": youtube.responder}[cm["red"]](cm["id"], resp, tok)
            except Exception as e:
                log("No pude responder:", str(e)[:200]); continue
            h = est["hilos"].setdefault(cm["hilo"], {"n": 0, "reel": r["id"]})
            h.update({"n": h["n"] + 1, "ultima": resp, "t": iso()})
            r["respuestas"] = r.get("respuestas", 0) + 1
            r.setdefault("respuestas_red", {})[cm["red"]] = r["respuestas_red"].get(cm["red"], 0) + 1
            cont["red"][cm["red"]] = cont["red"].get(cm["red"], 0) + 1
            if r.get("_largo"):
                resp_largos[r["id"]] = r["respuestas"]
                resp_largos_red[r["id"]] = r["respuestas_red"]
            cont["n"] += 1
            _cerrar(cm); resueltos.add(i)
            resumen["respondidos"] += 1
            log("Respondí (%s, %s): %s" % (cm["red"], x.get("tipo"), resp))
            guardar_estado(est)
            time.sleep(random.uniform(*R["pausa_segundos"]))
        for j, cm in enumerate(cands):
            if j not in resueltos:
                _fallo(cm)
    # siempre deja constancia de qué hizo (antes, si no había nada nuevo, no escribía nada y parecía que no andaba)
    log("Comentarios: %d publicaciones revisadas (últimas %.0f h) · %d comentarios nuevos · %d respondidos ahora · %d hoy (%s)%s%s"
        % (resumen["publicaciones"], R["horas"], resumen["nuevos"], resumen["respondidos"], cont["n"],
           " · ".join("%s %d/%d" % (red.upper(), cont["red"].get(red, 0), CUPO[red]["dia"]) for red in redes),
           " · %d sin responder porque esa publicación o esa red ya llegó a su tope" % resumen["sin_cupo"] if resumen["sin_cupo"] else "",
           " · %d redes no se pudieron leer" % resumen["errores_lectura"] if resumen["errores_lectura"] else ""))
    faltan = est.pop("_faltan_ig", [])
    if faltan:
        n = sum(f[1] for f in faltan)
        for f in faltan:
            if len(f) >= 5:
                log("   · %s: Instagram cuenta %d, la API dio %d comentarios y %d respuestas" % (f[0], f[2], f[3], f[4]))
        log("⚠ Instagram dice que hay %d comentario(s) más de los que su API deja leer (en %d publicación/es): "
            "esos hay que contestarlos a mano desde la app hasta que Meta los muestre" % (n, len(faltan)))
        resumen["ocultos_por_la_api"] = n
        hoy = ahora().date().isoformat()
        av = est.setdefault("avisos", [])
        if not any(a.get("tipo") == "comentarios_ocultos" and str(a.get("fecha", ""))[:10] == hoy for a in av if isinstance(a, dict)):
            av.append({"fecha": iso(), "tipo": "comentarios_ocultos",
                       "detalle": "Instagram muestra %d comentario(s) que la API de Meta no deja leer: revisalos en la app" % n})
            est["avisos"] = av[-50:]
    est["comentarios_ultimo"] = dict(resumen, t=iso())
    est["comentarios_vistos"] = est.get("comentarios_vistos", [])[-6000:]
    for k in list(reint):
        if k in est["comentarios_vistos"]:
            reint.pop(k, None)
    for x in est.get("placas", {}).values():
        x.pop("guion", None)
    for r in est["reels"].values():
        (r.get("noticia") or {}).pop("_contexto", None)
    guardar_estado(est)
    if ensayo and informe:
        github.avisar_o_sumar("🧪 Ensayo de respuestas a comentarios",
                              "Esto es lo que **habría respondido** (no se publicó nada). Si te gusta, poné `\"ensayo\": false` en config.json → respuestas.\n\n"
                              + "\n".join(informe))
        log("Ensayo: %d respuestas propuestas (no se publicó nada)" % len(informe))


if __name__ == "__main__":
    main()
