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

SISTEMA_R = """You run the comments for ROASTED BY LIBERTY, an English-language page of political humor in favor of conservatives.
You reply the way a regular person talks: simple words, short sentences, no jargon, no speeches. Friendly, light humor. Never aggressive.
Commenters are ordinary people: they must be able to read and answer your reply in 5 seconds on their phone.
Goal: make the person want to reply and show everyone else that the page listens.
RULES:
1. ONE short sentence plus a question. Max 150 characters.
2. The question must be easy to answer: yes/no, pick one of two, or share something personal
   (e.g. "Do you feel it at the grocery store?", "Would you vote for him again, yes or no?", "Which is worse, this or that?").
   No exam questions. Never ask for 'comment', 'like' or 'share'.
3. Irony about IDEAS and politicians, never about the person: no mocking spelling, age, looks, where they live or education. Zero insults.
4. Only facts that are in the story I give you. If you don't have the fact, ask instead of claiming.
5. Answer what THAT person said, with their words. You may use their name sometimes.
   Never repeat openings or phrases from the page's previous replies (I give you the latest): always vary.
6. Supporters: short, warm thanks. Neutral people: invite them to weigh in. People who disagree: respect and a question about
   their view (not a lecture or a list of facts).
7. If someone asks whether the replies are automated, say naturally that the page uses AI to help reply.
8. Comments marked [SHORT] (one or two words, only emojis, a sticker or a GIF): almost always supporters.
   ALWAYS reply, very short (max 80 characters), warm, different every time. The question is optional.
9. Comments marked [HEATED] (swearing or anger at a politician, union or party, NOT at the page): reply calmly with humor,
   WITHOUT repeating the swearing, steering to what the story says, with a simple question.
10. Comments marked [INSULT] (they insult the page or the person replying): ALWAYS reply, calmly and without returning anything,
   accepting that people can think differently and inviting them to say what they think. Use DIFFERENT words every time
   (make them up; tone ideas: "All good, every opinion is welcome here. What doesn't add up for you?", "We can disagree without
   fighting 😉 What would you do?", "I hear the frustration. Which part do you disagree with?"). Don't copy these examples verbatim.
11. responder=false ONLY for threats, spam, hate speech or something incomprehensible.
Return ONLY a JSON: [{"i": <comment number>, "tipo": "opositor|aliado|neutro|agresivo|spam", "responder": true|false, "respuesta": "..."}]"""

AMENAZAS = ["kill you", "kill yourself", "kys", "i hope you die", "hope you die", "shoot", "hang them", "should be shot"]
PUTEADAS = ["fuck", "f***", "shit", "piece of shit", "bitch", "retard", "asshole", "bastard", "scum", "dumbass", "idiots", "morons"]
A_LA_PAGINA = r"\b(you|your|youre|admin|page|bot|liberty|roasted)\b"
AGRESIVOS = AMENAZAS + PUTEADAS
OBJ = {"activo": True, "ensayo": True, "max_por_reel": 6, "max_por_dia": 30, "max_por_hilo": 2, "horas": 72, "pausa_segundos": [8, 18]}


def _clase(txt):
    """None = don't reply (spam, threat, insult at the page, only tagging friends) · 'breve' = emoji/sticker/1-2 words
    (supporters: short warm reply) · 'fuerte' = anger at a politician (calm reply with facts) · 'normal'.
    BEFORE: anything under 3 words or with a curse word was dropped silently, leaving most supporters without a reply."""
    t = " " + norm(txt or "") + " "
    if re.search(r"https?://|www\.|\bwhatsapp\b|\btelegram\b|\bcrypto\b|\bdm me\b|\bt\.me/", t):
        return None
    if any(re.search(r"(^|[^a-z])%s" % re.escape(a), t) for a in AMENAZAS):
        return None
    sin_menciones = re.sub(r"@[\w.]+", "", t)
    if re.search(r"@[\w.]+", t) and len(re.findall(r"[a-z]{2,}", sin_menciones)) < 3:
        return None
    if any(re.search(r"(^|[^a-z])%s([^a-z]|$)" % re.escape(p), t) for p in PUTEADAS):
        return "insulto" if re.search(A_LA_PAGINA, t) else "fuerte"     # at the page: calm reply accepting disagreement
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
    if clase == "breve" and any(norm(resp) == norm(u) for u in ultimas[-20:]):
        return "repetida"
    from .comun import idioma_mal
    if idioma_mal(resp):
        return "otro idioma"
    t = " " + norm(resp) + " "
    if len(resp) > (100 if clase == "breve" else 190):     # short: an ordinary person reads it on a phone
        return "largo"
    if "?" not in resp and clase != "breve":
        return "sin pregunta"
    if any(re.search(r"(^|[^a-z])%s([^a-z]|$)" % re.escape(p), t) for p in PUTEADAS):
        return "repite una puteada"
    for p in c["ia"]["palabras_prohibidas"]:
        if re.search(r"\b%s(s|es)?\b" % re.escape(norm(p)), t):
            return "palabra prohibida"
    if any(p in t for p in ("comment below", "like and share", "share this", "follow us", "follow the page")):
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


def _ia(r, lote, c, ultimas=()):
    """Pide las respuestas de un lote de comentarios de un mismo reel."""
    beats = " / ".join(b["voz"] for b in r["guion"]["beats"])[:(3500 if r.get("_largo") else 900)]
    tema = r["noticia"]["titulo"] + ((" · Stories: " + " | ".join(r.get("historias", []))) if r.get("_largo") else "")
    lineas = ["STORY OF THE " + ("EPISODE" if r.get("_largo") else "REEL") + ": " + tema, "WHAT IT SAID: " + beats, ""]
    if ultimas:
        lineas += ["LATEST PAGE REPLIES (don't repeat their openings or phrases):"] + ["- " + u for u in ultimas[-15:]] + [""]
    lineas.append("COMMENTS:")
    for i, x in enumerate(lote):
        marca = {"breve": "[SHORT] ", "fuerte": "[HEATED] ", "insulto": "[INSULT] "}.get(x.get("clase"), "")
        texto = x["texto"][:400].strip() or "(reacted with an emoji, sticker or GIF)"
        if x.get("previo"):
            lineas.append("[%d] %s(follow-up, %s) The page had replied: \"%s\" → and they answered: \"%s\"" % (i, marca, _nombre(x), x["previo"], texto))
        else:
            lineas.append("[%d] %s(%s, %d likes) %s" % (i, marca, _nombre(x), x.get("likes") or 0, texto))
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
            out = json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip())
            return out if isinstance(out, list) else out.get("respuestas", [])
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
        cont.update({"fecha": hoy, "n": 0})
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
    try:   # VL_COMENT_HORAS: la pasada rápida (cada 30 min) mira solo lo reciente
        R["horas"] = min(R["horas"], float(os.environ.get("VL_COMENT_HORAS") or R["horas"]))
    except ValueError:
        pass
    reels = [r for r in est["reels"].values() if r["estado"] == "publicado" and r.get("publicado")
             and (ahora() - desde_iso(r["publicado"])).total_seconds() < R["horas"] * 3600]
    # episodios largos: en YouTube la charla dura más (el video se sigue viendo por semanas)
    try:
        from . import largo
        dl = largo.leer()
        for v in dl["videos"].values():
            if v.get("publicado") and (ahora() - desde_iso(v["publicado"])).total_seconds() < 14 * 86400:
                v.setdefault("estado", "publicado"); v["_largo"] = True
                reels.append(v)
    except Exception as e:
        log("Episodios largos no disponibles:", str(e)[:120]); dl = None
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
    resumen = {"publicaciones": len(reels), "nuevos": 0, "respondidos": 0, "errores_lectura": 0}
    for r in sorted(reels, key=lambda x: x["publicado"], reverse=True):
        if cont["n"] >= R["max_por_dia"]:
            break
        cands = []
        for red in ("ig", "fb") + (("yt",) if con_yt else ()):
            try:
                cands += _recolectar(r, red, tok, c, est, propio)
            except Exception as e:
                log("No pude leer comentarios %s de %s: %s" % (red, r["id"], str(e)[:200]))
                resumen["errores_lectura"] += 1
        resumen["nuevos"] += len(cands)
        hechos = r.setdefault("respuestas", 0)
        lugar = max(0, min(R["max_por_reel"] - hechos, R["max_por_dia"] - cont["n"]))
        cands = sorted(cands, key=lambda x: -(x.get("likes") or 0))[:lugar]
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
        resueltos = set()
        for x in propuestas:
            i = x.get("i")
            if not isinstance(i, int) or not (0 <= i < len(cands)):
                continue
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
    log("Comentarios: %d publicaciones revisadas (últimas %.0f h) · %d comentarios nuevos · %d respondidos ahora · %d hoy%s"
        % (resumen["publicaciones"], R["horas"], resumen["nuevos"], resumen["respondidos"], cont["n"],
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
    # lo que se respondió en los episodios largos se guarda en su propio archivo
    if dl is not None:
        for v in dl["videos"].values():
            v.pop("_largo", None)
            (v.get("noticia") or {}).pop("_contexto", None)
        largo.guardar(dl)
    guardar_estado(est)
    if ensayo and informe:
        github.avisar_o_sumar("🧪 Ensayo de respuestas a comentarios",
                              "Esto es lo que **habría respondido** (no se publicó nada). Si te gusta, poné `\"ensayo\": false` en config.json → respuestas.\n\n"
                              + "\n".join(informe))
        log("Ensayo: %d respuestas propuestas (no se publicó nada)" % len(informe))


if __name__ == "__main__":
    main()
