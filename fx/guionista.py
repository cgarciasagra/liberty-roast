# -*- coding: utf-8 -*-
"""
SALA DE GUIONISTAS · del material escuchado al guion que retiene
================================================================
1. MATERIAL: momentos y argumentos que la IA escuchó en radio/podcasts (datos/mapa), clips con audio real, noticias del
   día, datos oficiales y hechos verificados. Más la MEMORIA (lo que ya dijimos: prohibido repetir) y el ADN de los reels
   que mejor y peor rindieron, con sus números reales.
2. PITCH: la IA propone 6 ideas distintas (formato, gancho, conflicto, giro, remate).
3. JEFE DE CONTENIDO: otra pasada, fría, puntúa cada idea (frena el dedo, se entiende en 3 s, novedad, comentarios del
   rival, compartidos del propio, respaldo en datos) y elige una.
4. GUION: se escribe la idea elegida, bloque por bloque, con dirección de actuación y de imagen.
5. VERIFICADOR: cada número y cada cita tiene que estar en el material; nada de insultos, nada de "comentá/compartí";
   gancho corto; largo justo; sin repetir lo ya dicho. Si falla, vuelve a la IA con el motivo (hasta 3 veces).
"""
import os, re, json, random, difflib
from vl.comun import cfg, log, norm, ahora, RAIZ
from vl import aprender as vl_aprender
from . import ia, canal, memoria, aprender, nombres

FORMATOS = {
    "es": {
        "pausa_rebate": "CLIP RIVAL + REBATE: suena la frase real de un opositor, frenás ('pará, pará') y la desarmás con UN dato y un remate.",
        "refuerzo": "CLIP PROPIO QUE PEGA: suena una frase fuerte de un aliado y explicás por qué al rival le duele (con un dato).",
        "contradiccion": "LA CONTRADICCIÓN: lo que dicen hoy contra lo que hicieron o dijeron antes (solo con hechos verificados).",
        "dato_bomba": "DATO BOMBA: un número oficial que da vuelta la discusión, contado como un misterio que se revela al final.",
        "antes_ahora": "ANTES Y AHORA: comparación con datos oficiales del día (diciembre 2023 vs hoy), sin trampas.",
        "ranking": "RANKING: 'las 3 frases más insólitas de la semana en la radio K' (o del día), de menor a mayor, con remate.",
        "cuento": "HUMOR: un cuentito absurdo y exagerado (que nadie pueda tomar como real) atado a un hecho verificado.",
        "historia": "HISTORIA: un personaje real y una escena concreta (quién, dónde, qué pasó), con tensión y un giro al final. Cero o una cifra.",
        "ironia": "IRONÍA: el clip del rival y una respuesta corta, sobradora y graciosa. Nada de números: gana el que hace reír.",
        "pregunta_incomoda": "LA PREGUNTA INCÓMODA: una sola pregunta que el rival no puede contestar sin quedar mal, y por qué la esquiva.",
        "profecia": "PROFECÍA FALLIDA: lo que anunciaron que iba a pasar (con fecha y fuente) contra lo que pasó.",
        "detras": "LO QUE NO TE CONTARON: el dato o el detalle que el clip o la noticia se calla, contado como un secreto.",
    },
    "en": {
        "pausa_rebate": "RIVAL CLIP + TAKEDOWN: play the real line from a left-wing host or politician, stop it ('hold on'), dismantle it with ONE fact and a punchline.",
        "refuerzo": "ALLY CLIP THAT HITS: play a strong line from a conservative voice and explain why it stings the left (with a fact).",
        "contradiccion": "THE HYPOCRISY: what they say now vs what they did or said before (verified facts only).",
        "dato_bomba": "THE BOMB STAT: one number that flips the debate, told as a mystery revealed at the end.",
        "ranking": "COUNTDOWN: 'the 3 most unhinged things the left said on podcasts this week', building to the worst.",
        "cuento": "SATIRE: an absurd, obviously exaggerated mini-story (nobody could take it as real) tied to a verified fact.",
        "historia": "STORY: a real character and a concrete scene (who, where, what happened), with tension and a twist at the end. Zero or one number.",
        "ironia": "IRONY: the rival's clip and a short, smug, funny reply. No numbers: whoever gets the laugh wins.",
        "pregunta_incomoda": "THE QUESTION THEY DODGE: one question the rival can't answer without looking bad, and why they avoid it.",
        "profecia": "FAILED PROPHECY: what they said would happen (with date and source) vs what actually happened.",
        "detras": "WHAT THEY LEFT OUT: the detail the clip or the story hides, told like a secret.",
    },
}

CEBO = {
    "es": r"\b(coment[aá]|comentalo|compart[ií]|compartilo|dale like|dej[aá] tu like|seguime|suscrib|etiquet[aá]|mand[aá]selo|guard[aá] este|en (los )?comentarios|abajo en coment|avis[aá]me|contame (en|abajo|qu)|escrib[ií] (en|abajo)|te leo|los leo|leo tus|dej[aá] tu opini)\w*",
    "en": r"\b(comment below|drop a comment|let me know in the comments|share this|smash|like and subscribe|follow for|subscribe|tag (a|someone|your)|send this to|in the comments|comments below|let (me|us) know|tell (me|us) (in|below|why|what)|sound off)\b",
}
NUMERICOS = {"dato_bomba", "antes_ahora"}       # formatos que viven de cifras: nunca dos seguidos
CON_CLIP = {"pausa_rebate", "refuerzo", "ironia"}

PROHIBIDAS_EN = ["retard", "faggot", "nigger", "kill", "shoot", "hang them", "vermin", "rat", "scum", "subhuman", "animals"]


# ---------------------------------------------------------------------------
# MATERIAL
# ---------------------------------------------------------------------------
def material(c, est):
    from . import escucha
    from vl import clips, noticias
    p = canal.persona(c)
    mats = {"momentos": [], "argumentos": [], "noticias": [], "datos": [], "hechos": []}
    vistos = set()
    disp = clips.disponibles(horas=float((c.get("fx") or {}).get("vigencia_clips_horas", 36)), tope=14)
    usados = memoria.clips_usados(8)
    try:   # también los de los reels ya guardados (los de antes de este cambio no estaban en la memoria)
        for r in sorted((est.get("reels") or {}).values(), key=lambda r: r.get("creado", ""))[-8:]:
            usados |= {b.get("clip") for b in (r.get("guion") or {}).get("beats", []) if b.get("visual") == "clip"}
    except Exception:
        pass
    for k, v in disp.items():
        if k in usados:      # ese audio ya salió en un reel reciente
            continue
        mats["momentos"].append({"id": k, "clip": k, "quien": nombres.corregir(v.get("quien", ""), p["idioma"]), "medio": v.get("canal", ""),
                                 "bando": v.get("bando", ""), "cita": v.get("texto", "")[:700], "tema": v.get("tema", ""),
                                 "tipo": v.get("tipo", ""), "por_que": v.get("por_que", ""), "respuesta": v.get("respuesta", ""),
                                 "nota": v.get("nota"), "dur": v.get("dur"), "cuando": clips.fecha_emision(v), "audio": True})
        vistos.add(norm(v.get("texto", ""))[:60])
    for r in escucha.leer_mapa(36)[:60]:
        for m in r.get("momentos", []):
            if m.get("clip") or norm(m.get("cita", ""))[:60] in vistos:
                continue
            try:
                if float(m.get("nota") or 0) < 6:
                    continue
            except Exception:
                continue
            mats["momentos"].append({"id": "dicho:%s:%s" % (r["id"], m.get("inicio", "")), "clip": "", "quien": m.get("quien", ""),
                                     "medio": "%s, %s" % (r.get("programa", ""), r.get("medio", "")), "bando": r.get("bando", ""),
                                     "cita": m.get("cita", "")[:500], "tema": m.get("tema", ""), "tipo": m.get("tipo", ""),
                                     "por_que": m.get("por_que_explota", ""), "nota": m.get("nota"), "cuando": r.get("cuando", ""),
                                     "audio": False})
        for a in r.get("argumentos", [])[:6]:
            mats["argumentos"].append({"tesis": a.get("tesis", ""), "quien": a.get("quien", ""), "postura": a.get("postura", ""),
                                       "datos": a.get("datos_citados", [])[:4], "medio": r.get("medio", "")})
    # VIDEOS DE LOS REFERENTES (afines y opositores) que rindieron muy por encima de su promedio: la IA los miró
    # (vl.estudio) y anotó qué se dice, quién y por qué pega. Entran como material para responder o reforzar.
    try:
        from vl import estudio
        e = estudio.leer()
        for d in (e.get("destacados") or [])[:30]:
            v = d.get("visto") or {}
            for mo in (v.get("momentos") or [])[:3]:
                if not mo.get("frase"):
                    continue
                mats["momentos"].append({"id": "video:%s@%s" % (d.get("url", ""), mo.get("minuto", "")), "clip": "",
                                         "quien": mo.get("quien", ""), "medio": "%s (YouTube, %s)" % (d.get("canal", ""), d.get("titulo", "")[:60]),
                                         "bando": d.get("bando", ""), "cita": mo["frase"][:400], "tema": d.get("titulo", "")[:80],
                                         "tipo": "video", "por_que": mo.get("por_que_pega", ""),
                                         "nota": min(9.5, 6 + float(d.get("x_promedio") or 1) / 5), "cuando": str(e.get("fecha", ""))[:10],
                                         "audio": False})
        mats["pistas"] = estudio.para_el_guion(e, c=c)
    except Exception as ex:
        log("Estudio de referentes no disponible:", str(ex)[:100])
    try:
        from vl import termometro
        mats["pistas"] = "\n".join(x for x in (mats.get("pistas"), termometro.para_el_guion()) if x)
    except Exception:
        pass
    mats["momentos"] = sorted(mats["momentos"], key=lambda m: (-(1 if m["audio"] else 0), -float(m.get("nota") or 0)))[:26]
    mats["argumentos"] = mats["argumentos"][:30]
    try:
        mats["noticias"] = noticias.candidatas(est)[:8]
    except Exception as e:
        log("Noticias no disponibles:", str(e)[:100])
    try:
        from vl import guion as vg
        mats["datos"] = vg._datos_hoy(lista=True)
        mats["calendario"] = vg.calendario() if p["idioma"] == "es" else ""
    except Exception:
        mats["calendario"] = ""
    mats["hechos"] = list((c.get("ia") or {}).get("hechos_historicos") or []) + list((c.get("fx") or {}).get("hechos_extra") or [])
    mats["trampas"] = list(p.get("trampas") or [])
    try:
        from . import biblioteca
        temas = " ".join(m.get("tema", "") for m in mats["momentos"][:10]) + " " + " ".join(n.get("titulo", "") for n in mats["noticias"][:5])
        mats["biblioteca"] = biblioteca.para_el_guion(p["idioma"], temas)
        mats["chicanas"] = [x.get("texto", "") for x in biblioteca.chicanas(400)] + [x.get("texto", "") + " " + x.get("dato", "") for x in biblioteca.dichos(400)]
        mats["estructuras"] = biblioteca.ids_estructuras()
    except Exception as ex:
        log("Biblioteca no disponible:", str(ex)[:100])
        mats["biblioteca"], mats["chicanas"], mats["estructuras"] = "", [], []
    return mats


def _bloque_material(m, idioma):
    en = idioma == "en"
    L = []
    if m["momentos"]:
        L.append("WHAT WAS SAID ON AIR (listened by our AI; 'clip' = we have the real audio and can play it):" if en else
                 "LO QUE SE DIJO AL AIRE (lo escuchó nuestra IA; 'clip' = tenemos el audio real y se puede hacer sonar):")
        for i, x in enumerate(m["momentos"]):
            etiqueta = (("CLIP id=%s" if not en else "CLIP id=%s") % x["clip"]) if x.get("clip") else \
                ("SIN AUDIO: solo para citar o rebatir, NUNCA como bloque clip" if not en else "NO AUDIO: quote or rebut only, NEVER as a clip block")
            L.append('[M%d] %s · %s%s (%s · %s) · nota %s · %s%s\n     "%s"%s' % (
                i, etiqueta, (x["quien"] + " en ") if x["quien"] else "", x["medio"], x["bando"], x["cuando"], x.get("nota"),
                x.get("tipo") or "", (" · %.0f s" % float(x["dur"])) if x.get("dur") else "", x["cita"][:420],
                ("\n     why it explodes: " if en else "\n     por qué explota: ") + x["por_que"][:200] if x.get("por_que") else ""))
    if m["argumentos"]:
        L.append("")
        L.append("ARGUMENTS DEBATED TODAY ON RADIO/PODCASTS:" if en else "ARGUMENTOS QUE SE DISCUTIERON HOY EN RADIO:")
        for a in m["argumentos"][:20]:
            L.append("- %s (%s, %s, %s)%s" % (a["tesis"][:200], a["quien"], a["medio"], a["postura"],
                                              (" · datos: " + "; ".join(a["datos"])) if a["datos"] else ""))
    if m["noticias"]:
        L.append("")
        L.append("TODAY'S NEWS:" if en else "NOTICIAS DE HOY:")
        for i, n in enumerate(m["noticias"]):
            L.append("[N%d] %s (%s y %d más) · %s\n     %s" % (i, n["titulo"], n.get("fuente", ""), max(0, len(n.get("fuentes", [])) - 1),
                                                         n.get("tema", ""), (n.get("resumen") or "")[:300]))
    if m["datos"]:
        L.append("")
        L.append("OFFICIAL DATA OF THE DAY (verified, use EXACT numbers):" if en else
                 "DATOS OFICIALES DEL DÍA (verificados, usalos con los números EXACTOS):")
        L += ["- " + d for d in m["datos"]]
    if m["hechos"]:
        L.append("")
        L.append("VERIFIED HISTORICAL FACTS (the only past facts allowed):" if en else
                 "HECHOS HISTÓRICOS VERIFICADOS (los únicos datos del pasado permitidos):")
        L += ["- " + h for h in m["hechos"]]
    if m.get("calendario"):
        L += ["", "CALENDARIO: " + m["calendario"]]
    if m.get("pistas"):
        L += ["", ("WHAT IS WORKING FOR OTHER CHANNELS (hints for topic and hook only; NEVER a source of facts, never copy):" if idioma == "en" else
                   "LO QUE LES FUNCIONA A LOS REFERENTES (pistas para elegir tema y gancho; NUNCA fuente de datos, nunca copiar):"), m["pistas"]]
    if m.get("trampas"):
        L += ["", ("KNOWN TRAPS (mistakes already made; never repeat them):" if idioma == "en" else
                   "TRAMPAS CONOCIDAS (errores que ya se cometieron; no los repitas nunca):")] + ["- " + x for x in m["trampas"]]
    return "\n".join(L)


def _sistema(p, c):
    en = p["idioma"] == "en"
    if en:
        return ("You are the head writer of %(n)s, a political commentary and roast channel for short vertical video "
                "(Instagram Reels, Facebook Reels, YouTube Shorts). AUDIENCE: %(pub)s RIVALS: %(riv)s.\nNARRATOR: %(per)s\n\n"
                "NON-NEGOTIABLE RULES (break one and the reel is thrown away):\n"
                "1. Only facts that appear in the MATERIAL. Never invent numbers, dates, quotes or events. Satire must be obviously absurd.\n"
                "2. Quotes in quotation marks only if they are verbatim in the material. Never put words in a real person's mouth.\n"
                "3. Roast ideas, statements and records, never protected traits (race, religion, sex, disability...). No slurs, no "
                "dehumanizing words, no calls to violence or harassment.\n"
                "4. Never ask for comments, likes, shares, follows or tags (platforms punish it). Provoke the reaction with the content.\n"
                "5. Everything in American English.") % {"n": p["nombre"], "pub": p["publico"], "riv": p["rival"], "per": p["personaje"]}
    return ("Sos el guionista jefe de %(n)s, un canal de opinión y humor político en video vertical corto (Reels de Instagram "
            "y Facebook, YouTube Shorts). PÚBLICO: %(pub)s RIVALES: %(riv)s.\nNARRADOR: %(per)s\n\n"
            "REGLAS QUE NO SE NEGOCIAN (si rompés una, el reel se tira):\n"
            "1. Solo hechos que estén en el MATERIAL. Nunca inventes cifras, fechas, citas ni hechos. El humor inventado tiene que ser obviamente absurdo.\n"
            "2. Citas entre comillas solo si están textuales en el material. Nunca pongas palabras en boca de una persona real.\n"
            "3. Se ataca lo que dicen y hacen, nunca rasgos de las personas (origen, religión, sexo, discapacidad, aspecto). "
            "Sin insultos, sin palabras que deshumanicen, sin llamar a la violencia ni al acoso.\n"
            "4. Nunca pidas comentarios, me gusta, compartir, seguir ni etiquetar (las redes lo castigan). La reacción la provoca el contenido.\n"
            "5. Todo en castellano rioplatense, con voseo. Ni una palabra en inglés.") % {"n": p["nombre"], "pub": p["publico"], "riv": p["rival"], "per": p["personaje"]}


RETENCION_ES = """CÓMO SE GANA LA RETENCIÓN (esto es lo que separa 300 vistas de 300.000):
- SEGUNDO 0: el primer cuadro ya plantea un CONFLICTO o una PROMESA concreta, con nombre propio o cifra. Nada de saludos, ni
  "hoy te cuento", ni contexto. El gancho hablado tiene como mucho 12 palabras; el texto en pantalla, como mucho 7.
- CARA EN EL SEGUNDO 0: el gancho SIEMPRE se ve sobre la cara de un protagonista (imagen.persona), nunca solo letras ni
  una escena genérica. Si el reel responde un audio, el protagonista es QUIEN HABLA en ese audio, y el gancho lo NOMBRA por su
  apellido ("Duggan dice que...", "Lo que Kicillof no te cuenta..."). Si no hay audio, es el político central de la noticia.
- FÓRMULAS DE GANCHO QUE FUNCIONAN (elegí una, nunca la misma dos veces seguidas):
  · Cita + desmentida: "Duggan dijo 'tres años de desgracia'. Los números dicen otra cosa."
  · Pregunta con nombre: "¿Por qué Kicillof no quiere que veas esto?"
  · Cifra imposible: "1.920 puntos de riesgo país: eso dejaron."
  · Contradicción: "Hace un año decía lo contrario."
  · Acusación concreta y verdadera: "Te mintió en vivo y lo grabamos."
- BUCLE ABIERTO: en los primeros 3 segundos abrí una pregunta que recién se cierra al final ("y lo mejor es lo que pasó después").
- ESCALADA: cada bloque sube la apuesta (escena → choque → giro → remate). Si un bloque no suma tensión, se borra.
PSICOLOGÍA (por qué alguien NO desliza):
- CURIOSIDAD: el cerebro no tolera una pregunta abierta. Prometé algo concreto y pagalo recién al final.
- HISTORIAS, NO ESTADÍSTICAS: una persona en una escena (un jubilado en la fila, Kicillof en un acto, Duggan al aire) pega
  diez veces más que un porcentaje. Si usás una cifra, que sea UNA, y traducila a la vida real (tu sueldo, el alquiler, el asado).
- EMOCIÓN QUE CAMBIA: bronca → risa → orgullo. Un reel en una sola nota se abandona. El humor es lo que más se comparte.
- TRIBU: el que mira tiene que sentir "esto es lo que yo pienso y no me animaba a decir"; el rival, que lo están mirando a él.
- CORTE DE PATRÓN: algo cambia cada 2-3 segundos (imagen, tono, una pausa, una pregunta). Lo previsible se desliza.
- VOZ DE PERSONA: hablá como un amigo canchero que cuenta algo en un asado, no como un noticiero ni un economista.
- NOVEDAD: lo que ya dijiste (mismo dato, misma frase, mismo formato) la gente lo reconoce y se va. Cada reel, un ángulo nuevo.
- PRUEBA: cuando hay audio real del rival, se escucha SU voz: eso da credibilidad y bronca. Después, la respuesta con UN dato.
- REMATE: la última frase es la más filosa; corta, con la palabra fuerte al final.
- BUCLE DE REPETICIÓN: la última frase conecta con la primera, así el video se vuelve a ver.
- COMENTARIOS: no se piden. Se provocan con una afirmación tajante (y verdadera) que el rival NECESITA corregir, o con un dilema
  que divide. El que piensa distinto tiene que sentir que si no contesta, pierde.
- COMPARTIDOS: el propio comparte lo que lo hace quedar inteligente frente al otro ("esto es lo que le mando a mi cuñado").
- Frases cortas. Una idea por bloque. Nada de palabras de noticiero ("en este contexto", "cabe destacar")."""

RETENCION_EN = """HOW RETENTION IS WON (this is what separates 300 views from 300,000):
- SECOND 0: the first frame already states a CONFLICT or a concrete PROMISE, with a name or a number. No greetings, no "today
  I'm going to", no context. Spoken hook max 12 words; on-screen text max 7.
- A FACE AT SECOND 0: the hook ALWAYS plays over a protagonist's face (imagen.persona), never plain text or a generic scene.
  If the reel answers an audio clip, the protagonist is WHO SPEAKS in it, and the hook NAMES them by last name
  ("Favreau says...", "What Newsom won't tell you..."). With no clip, it's the central politician of the story.
- HOOK FORMULAS THAT WORK (pick one, never the same twice in a row):
  · Quote + rebuttal: "Favreau called it 'a booming economy.' The numbers disagree."
  · Question with a name: "Why doesn't Newsom want you to see this?"
  · Impossible number: "9.1% inflation. That was their record."
  · Contradiction: "A year ago he said the exact opposite."
  · Concrete, true accusation: "He said it live. We have the tape."
- OPEN LOOP: in the first 3 seconds open a question that only closes at the end ("and it gets worse").
- ESCALATION: every block raises the stakes (fact → hypocrisy → punchline). If a block adds no tension, cut it.
- RECEIPTS: when we have the rival's real audio, let them hang themselves with their own voice. Then the answer with ONE fact.
- PUNCHLINE: the last line is the sharpest; short, strongest word last.
- LOOP: the last line connects back to the first one so people rewatch.
- COMMENTS: never asked for. Provoked by a bold (true) claim the other side NEEDS to correct, or a dilemma that splits people.
- SHARES: your side shares what makes them look smart ("sending this to my liberal brother-in-law").
- Short sentences. One idea per block. No newsroom words.
PSYCHOLOGY (why someone does NOT swipe):
- CURIOSITY: the brain can't stand an open question. Promise something concrete and pay it off only at the end.
- STORIES, NOT STATISTICS: one person in one scene (a mom at the pump, Newsom at a podium, a host live on air) hits ten times
  harder than a percentage. If you use a number, use ONE and translate it to real life (your paycheck, rent, groceries).
- SHIFTING EMOTION: outrage → laughter → pride. One-note reels get abandoned. Humor is what gets shared most.
- TRIBE: viewers must feel "that's exactly what I think"; the rival must feel they're being watched.
- PATTERN INTERRUPT: something changes every 2-3 seconds (image, tone, a pause, a question). Predictable gets swiped.
- HUMAN VOICE: talk like a sharp friend telling a story, not a news anchor or an economist.
- NOVELTY: what you've already said (same stat, same line, same format) people recognize and leave. Every reel, a new angle."""


# ---------------------------------------------------------------------------
# PASOS
# ---------------------------------------------------------------------------
def _pitch(c, p, mats, formato, adn, mem, estructura=None):
    en = p["idioma"] == "en"
    fm = FORMATOS["en" if en else "es"]
    txt = [RETENCION_EN if en else RETENCION_ES, ""]
    ev = mats.get("_evitar") or {}
    if ev:
        txt += [("DO NOT REPEAT (the last reels already did this; the audience would notice):" if en else
                 "NO REPITAS (los últimos reels ya hicieron esto y la gente se da cuenta):"),
                ("- formats: " if en else "- formatos: ") + (", ".join(f for f in ev.get("formatos", []) if f) or "-"),
                ("- hooks: " if en else "- ganchos: ") + " | ".join(g for g in ev.get("ganchos", []) if g)]
        if ev.get("comparacion"):
            txt.append("- NO comparisons or number-driven ideas today: story, irony, a question or a failed prophecy." if en else
                       "- HOY NADA de comparaciones ni ideas basadas en cifras: historia, ironía, pregunta incómoda o profecía fallida.")
        txt.append("")
    if mats.get("biblioteca"):
        txt += [mats["biblioteca"], ""]
        if estructura:
            txt += [("STRUCTURE THE LEARNING SYSTEM WANTS TO TEST TODAY (use it in at least 2 ideas): " if en else
                     "ESTRUCTURA QUE EL APRENDIZAJE QUIERE PROBAR HOY (usala en al menos 2 ideas): ") + estructura, ""]
    txt += [
           ("FORMATS:" if en else "FORMATOS:")] + ["- %s: %s" % (k, v) for k, v in fm.items()]
    txt += ["", ("PREFERRED FORMAT TODAY (the learning system suggests it; use it in at least 3 pitches): " if en else
                 "FORMATO SUGERIDO HOY (lo sugiere el aprendizaje; usalo en al menos 3 ideas): ") + formato, ""]
    if adn:
        txt += [adn, ""]
    if mem:
        txt += [mem, ""]
    txt += ["MATERIAL:", _bloque_material(mats, p["idioma"]), ""]
    if en:
        txt.append("""Pitch 6 DIFFERENT reel ideas (different sources, formats and hooks). Prefer material with real audio ('clip') and
high scores. Return ONLY JSON: {"ideas": [{"formato": "<key>", "estructura": "<id of the proven structure it is built on, or empty>", "fuente": "<M3 | N1 | data>", "clip": "<clip id or empty>",
"gancho_voz": "<spoken hook, max 12 words>", "gancho_pantalla": "<on-screen hook, max 7 words>", "conflicto": "...",
"giro": "<the twist>", "remate": "<punchline>", "por_que_comentan_los_rivales": "...", "por_que_comparten_los_propios": "...",
"datos": ["<exact facts from the material it relies on>"]}]}""")
    else:
        txt.append("""Proponé 6 ideas de reel DISTINTAS (distintas fuentes, formatos y ganchos). Priorizá material con audio real ('clip') y
nota alta. Devolvé SOLO JSON: {"ideas": [{"formato": "<clave>", "estructura": "<id de la estructura comprobada sobre la que se arma, o vacío>", "fuente": "<M3 | N1 | datos>", "clip": "<id del clip o vacío>",
"gancho_voz": "<gancho hablado, máx 12 palabras>", "gancho_pantalla": "<texto en pantalla, máx 7 palabras>", "conflicto": "...",
"giro": "<el giro>", "remate": "<remate>", "por_que_comentan_los_rivales": "...", "por_que_comparten_los_propios": "...",
"datos": ["<hechos exactos del material en los que se apoya>"]}]}""")
    r, modelo = ia.json_(c, "\n".join(txt), sistema=_sistema(p, c), tipo="rapido", temperatura=1.0)
    ideas = r.get("ideas") if isinstance(r, dict) else r
    return [i for i in (ideas or []) if isinstance(i, dict)], modelo


def _jefe(c, p, ideas, mem):
    en = p["idioma"] == "en"
    lista = json.dumps(ideas, ensure_ascii=False, indent=0)[:12000]
    if en:
        pr = ("You are the head of content of a channel with millions of views. Be cold and demanding. Score each idea 1-10 on: "
              "stop_scroll (would the first frame stop a thumb?), clarity_3s (understood in 3 s without context), novelty (vs WHAT WE "
              "ALREADY SAID), rival_comments (will the other side feel compelled to reply?), shares (will our side send it?), "
              "backed (100%% supported by the listed facts). Total = stop_scroll*3 + clarity_3s*2 + novelty*2 + rival_comments*2 + shares + backed*2. "
              "An idea with backed < 7 is discarded. Then pick the best and improve its hook (sharper, shorter, more specific).\n\n%s\n\nIDEAS:\n%s\n\n"
              'Return ONLY JSON: {"puntajes": [{"i": 0, "total": 0, "motivo": "..."}], "elegida": <index>, '
              '"gancho_voz_mejorado": "...", "gancho_pantalla_mejorado": "...", "notas_para_el_guionista": "..."}') % (mem or "", lista)
    else:
        pr = ("Sos el jefe de contenido de un canal con millones de vistas. Sé frío y exigente. Puntuá cada idea del 1 al 10 en: "
              "frena_el_dedo (¿el primer cuadro frena el pulgar?), claridad_3s (se entiende en 3 s sin contexto), novedad (contra LO QUE "
              "YA DIJIMOS), comentarios_rival (¿el que piensa distinto va a sentir que tiene que contestar?), compartidos (¿los nuestros "
              "lo van a mandar?), respaldo (100%% apoyado en los datos listados). Total = frena_el_dedo*3 + claridad_3s*2 + novedad*2 + "
              "comentarios_rival*2 + compartidos + respaldo*2. Una idea con respaldo menor a 7 se descarta. Elegí la mejor y mejorale el "
              "gancho (más filoso, más corto, más concreto).\n\n%s\n\nIDEAS:\n%s\n\n"
              'Devolvé SOLO JSON: {"puntajes": [{"i": 0, "total": 0, "motivo": "..."}], "elegida": <índice>, '
              '"gancho_voz_mejorado": "...", "gancho_pantalla_mejorado": "...", "notas_para_el_guionista": "..."}') % (mem or "", lista)
    r, modelo = ia.json_(c, pr, tipo="rapido", temperatura=0.3)
    return r if isinstance(r, dict) else {}


FORMATO_GUION_ES = """Escribí el guion COMPLETO de la idea elegida. Devolvé SOLO JSON:
{"formato": "<clave>", "estructura": "<id de la estructura comprobada que seguís>", "fuente_id": "<M3 | N1 | datos>", "noticia": <índice N de la noticia relacionada o null>,
 "tesis": "<la idea central en 1 línea>", "argumentos": ["<cada argumento que usás, 1 línea>"],
 "datos_usados": ["<cada cifra o hecho, tal cual figura en el material>"], "personas": ["<slug de cada persona real que aparece: javier-milei, cristina-kirchner...>"],
 "beats": [
  {"visual": "gancho", "voz": "<máx 12 palabras>", "pantalla": "<máx 7 palabras, MAYÚSCULAS no hace falta>", "acentos": ["<1 o 2 palabras de pantalla a resaltar>"],
   "etiqueta": "<cartelito de 1-3 palabras: ESCUCHÁ ESTO / LO DIJERON AL AIRE / OJO>", "actuacion": "<cómo se dice: ej. 'incrédulo, sobrador, arranca fuerte'>",
   "imagen": {"persona": "<slug de la persona que se tiene que ver, o vacío>", "escena": "<si no hay persona: qué se ve, en inglés para buscar en bancos de imágenes, ej. 'argentine pesos bills close up'>"}},
  {"visual": "clip", "clip": "<el id que figura después de CLIP id= (solo momentos con audio)>", "frase": "<8-25 palabras TEXTUALES del clip: lo más fuerte que dijo; suenan solo ~10 s alrededor de esa frase>", "pantalla": "<opcional: 3-6 palabras que resumen lo que dice>"},
  {"visual": "frase", "voz": "...", "pantalla": "<opcional, máx 6 palabras>", "acentos": [], "actuacion": "...", "imagen": {...}},
  {"visual": "dato", "voz": "...", "dato": {"valor": "<la cifra EXACTA, ej. 25,5%>", "label": "<qué es, máx 6 palabras>", "fuente": "<INDEC, BCRA...>"}, "actuacion": "...", "imagen": {...}},
  {"visual": "comparacion", "voz": "...", "comparacion": {"izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."}, "ganador": "izq|der"}, "actuacion": "...", "imagen": {...}},
  {"visual": "titular", "voz": "...", "titular": {"medio": "...", "texto": "<titular textual de la noticia>", "marcar": ["<parte a resaltar>"]}, "actuacion": "...", "imagen": {...}},
  {"visual": "golpe", "voz": "<el remate>", "pantalla": "<máx 5 palabras>", "sello": "<opcional: 1-2 palabras que caen como sello>", "actuacion": "...", "imagen": {...}},
  {"visual": "cierre", "voz": "<la frase final que conecta con el principio y provoca respuesta>", "pantalla": "<máx 8 palabras>", "actuacion": "...", "imagen": {...}}
 ],
 "caption": "<texto de la publicación: 1-2 líneas con gancho + contexto, sin pedir comentarios>", "hashtags": ["<3 a 5>"],
 "titulo_youtube": "<título de Short, máx 70 caracteres, con nombre propio>"}
IMAGEN: "persona" es SOLO quien protagoniza lo que se dice en ESE bloque. Nunca muestres a alguien al lado de una frase
que no dijo ni de un hecho que no le corresponde (en un clip con voz anónima no va ninguna persona).
Bloques: entre 6 y 11. Usá los tipos que sirvan (no hace falta usar todos). Escribí las cifras con números (25,5%), no en letras.
En "voz" no pongas indicaciones entre paréntesis: eso va en "actuacion"."""

FORMATO_GUION_EN = """Write the FULL script for the chosen idea. Return ONLY JSON:
{"formato": "<key>", "estructura": "<id of the proven structure you follow>", "fuente_id": "<M3 | N1 | data>", "noticia": <related news index N or null>,
 "tesis": "<core idea, 1 line>", "argumentos": ["<each argument you use, 1 line>"],
 "datos_usados": ["<each number or fact, exactly as in the material>"], "personas": ["<slug of each real person shown: donald-trump, aoc...>"],
 "beats": [
  {"visual": "gancho", "voz": "<max 12 words>", "pantalla": "<max 7 words>", "acentos": ["<1-2 on-screen words to highlight>"],
   "etiqueta": "<1-3 word tag: LISTEN TO THIS / THEY SAID IT LIVE / RECEIPTS>", "actuacion": "<delivery: e.g. 'deadpan, disbelief, strong start'>",
   "imagen": {"persona": "<slug of the person to show, or empty>", "escena": "<if no person: what we see, stock search query, e.g. 'capitol building at night'>"}},
  {"visual": "clip", "clip": "<the id after CLIP id= (only moments with audio)>", "frase": "<8-25 VERBATIM words from the clip: the strongest line; only ~10 s around it will play>", "pantalla": "<optional 3-6 word summary>"},
  {"visual": "frase", "voz": "...", "pantalla": "<optional, max 6 words>", "acentos": [], "actuacion": "...", "imagen": {...}},
  {"visual": "dato", "voz": "...", "dato": {"valor": "<EXACT number>", "label": "<max 6 words>", "fuente": "<source>"}, "actuacion": "...", "imagen": {...}},
  {"visual": "comparacion", "voz": "...", "comparacion": {"izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."}, "ganador": "izq|der"}, "actuacion": "...", "imagen": {...}},
  {"visual": "golpe", "voz": "<the punchline>", "pantalla": "<max 5 words>", "sello": "<optional 1-2 word stamp: ROASTED, YIKES>", "actuacion": "...", "imagen": {...}},
  {"visual": "cierre", "voz": "<final line that loops back to the start and provokes a reply>", "pantalla": "<max 8 words>", "actuacion": "...", "imagen": {...}}
 ],
 "caption": "<post text: 1-2 lines, hook + context, never ask for comments>", "hashtags": ["<3 to 5>"],
 "titulo_youtube": "<Shorts title, max 70 chars, with a proper name>"}
IMAGE: "persona" is ONLY whoever is the subject of what is said in THAT block. Never show someone next to a line they did
not say or a fact that is not theirs (an anonymous voice clip shows no person).
Between 6 and 11 blocks. Use the types that help (no need to use all). Write numbers as digits. No stage directions in "voz": those go in "actuacion"."""


def _escribir(c, p, mats, idea, jefe, adn, mem, dur, problemas=None, previo=None):
    en = p["idioma"] == "en"
    lo, hi = dur
    txt = [RETENCION_EN if en else RETENCION_ES, ""]
    if adn:
        txt += [adn, ""]
    if mem:
        txt += [mem, ""]
    if mats.get("biblioteca"):
        txt += [mats["biblioteca"], ""]
    txt += ["MATERIAL:", _bloque_material(mats, p["idioma"]), "",
            ("CHOSEN IDEA:" if en else "IDEA ELEGIDA:"), json.dumps(idea, ensure_ascii=False)]
    if jefe:
        txt += [("HEAD OF CONTENT NOTES: " if en else "NOTAS DEL JEFE DE CONTENIDO: ") + json.dumps(
            {k: jefe.get(k) for k in ("gancho_voz_mejorado", "gancho_pantalla_mejorado", "notas_para_el_guionista")}, ensure_ascii=False)]
    txt += ["", ("LENGTH: between %d and %d spoken words in total (without counting the clips)." if en else
                 "LARGO: entre %d y %d palabras habladas en total (sin contar los clips).") % (lo, hi), "",
            FORMATO_GUION_EN if en else FORMATO_GUION_ES]
    if problemas:
        txt += ["", ("YOUR PREVIOUS SCRIPT WAS REJECTED. Fix this and return the full JSON:" if en else
                     "TU GUION ANTERIOR FUE RECHAZADO. Corregí esto y devolvé el JSON completo:")] + ["- " + x for x in problemas]
        txt += [("Previous script:" if en else "Guion anterior:"), json.dumps(previo, ensure_ascii=False)[:5000]]
    return ia.json_(c, "\n".join(txt), sistema=_sistema(p, c), tipo="texto" if not problemas else "rapido",
                    temperatura=0.85 if not problemas else 0.6)


# ---------------------------------------------------------------------------
# VERIFICADOR
# ---------------------------------------------------------------------------
_NUM = re.compile(r"(?<![\w])(\d{1,3}(?:[.,]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)\s*(%|por ciento|percent)?")


def _nums(t):
    out = set()
    for m in _NUM.finditer(t or ""):
        x = m.group(1)
        if re.match(r"^\d{1,3}([.,]\d{3})+$", x) and not re.match(r"^\d{1,3},\d{1,2}$", x):
            x = re.sub(r"[.,]", "", x)
        else:
            x = x.replace(",", ".")
        try:
            v = float(x)
        except Exception:
            continue
        out.add(("%g" % v))
    return out


def textos(g):
    out = []
    for b in g.get("beats", []):
        for k in ("voz", "pantalla", "sello"):
            if b.get(k):
                out.append(str(b[k]))
        for k in ("dato", "comparacion", "titular"):
            if isinstance(b.get(k), dict):
                out += _planos(b[k])
    return out


def _planos(x):
    """Todos los textos sueltos de un dict/lista (sin la sintaxis JSON, que tiene comillas)."""
    if isinstance(x, dict):
        return [t for v in x.values() for t in _planos(v)]
    if isinstance(x, list):
        return [t for v in x for t in _planos(v)]
    return [str(x)] if isinstance(x, (str, int, float)) and str(x).strip() else []


def corpus(mats, g):
    from vl import clips
    partes = list(mats["datos"]) + list(mats["hechos"]) + [mats.get("calendario", "")]
    for n in mats["noticias"]:
        partes.append(" ".join([n.get("titulo", ""), n.get("resumen", "") or ""] + list(n.get("otros_titulos", []))))
    for m in mats["momentos"]:
        partes.append(m["cita"])
    for a in mats["argumentos"]:
        partes.append(a["tesis"] + " " + " ".join(a["datos"]))
    partes += list(mats.get("chicanas") or [])
    cat = clips.catalogo()
    for b in g.get("beats", []):
        if b.get("visual") == "clip" and b.get("clip") in cat:
            partes.append(cat[b["clip"]].get("texto", ""))
    return partes


def verificar(g, mats, c, p, dur):
    from vl import clips
    from vl.comun import idioma_mal
    en = p["idioma"] == "en"
    pr = []
    beats = g.get("beats") or []
    if not (5 <= len(beats) <= 13):
        pr.append(("the script needs 6 to 11 blocks (it has %d)" if en else "el guion tiene que tener de 6 a 11 bloques (tiene %d)") % len(beats))
    if not beats:
        return pr
    if beats[0].get("visual") != "gancho":
        beats[0]["visual"] = "gancho"
    if len((beats[0].get("voz") or "").split()) > 14:
        pr.append("the spoken hook is too long: max 12 words" if en else "el gancho hablado es largo: máximo 12 palabras")
    if len((beats[0].get("pantalla") or "").split()) > 8:
        pr.append("the on-screen hook is too long: max 7 words" if en else "el texto del gancho en pantalla es largo: máximo 7 palabras")
    # el gancho va sobre una cara, y esa persona tiene que estar nombrada en el gancho
    g0 = beats[0]
    p0 = ((g0.get("imagen") or {}).get("persona") or "").strip()
    hablantes = []
    for b in beats:
        if b.get("visual") == "clip":
            q = (clips.catalogo().get(str(b.get("clip") or "").replace("clip:", "")) or {}).get("quien") or ""
            if q and len(q.split()) >= 2:
                hablantes.append(nombres.corregir(q, p["idioma"]))
    from .visual import _nombrada
    if not p0:
        pr.append(("the hook has no face: set imagen.persona to the protagonist%s and name them in the hook" if en else
                   "el gancho no tiene cara: poné en imagen.persona al protagonista%s y nombralo en el gancho") %
                  ((" (" + hablantes[0] + ", who speaks in the clip)" if en else " (" + hablantes[0] + ", que habla en el clip)") if hablantes else ""))
    elif re.search(r"(^|-)(conductor|conductora|periodista|presentador|locutor|panelista|columnista|oyente|host|anchor|radio|programa)(-|$)", p0):
        pr.append(("the hook's face must be a real person's name (first and last name), not '%s'" if en else
                   "la cara del gancho tiene que ser una persona con nombre y apellido, no '%s'") % p0)
    elif not _nombrada(p0, g0):
        pr.append(("the hook shows %s but doesn't name them: say their last name in the spoken hook or on screen" if en else
                   "el gancho muestra a %s pero no lo nombra: decí su apellido en el gancho hablado o en pantalla") % p0)
    cat = clips.catalogo()
    for b in beats:
        if b.get("visual") == "clip":
            # el modelo a veces copia el id con prefijo ("clip:xxx") o con comillas: se normaliza en el mismo guion
            k = str(b.get("clip") or "").strip().strip("'\"` ")
            if k.lower().startswith("clip:"):
                k = k[5:].strip()
            if k.lower().startswith("id="):
                k = k[3:].strip()
            mm = re.match(r"^\[?M(\d+)\]?$", k, re.I)       # el modelo a veces pone el número de la lista ("M4")
            if mm and int(mm.group(1)) < len(mats.get("momentos") or []):
                k = mats["momentos"][int(mm.group(1))].get("clip") or k
            if k not in cat:
                parecidos = [x for x in cat if x.startswith(k) or k.startswith(x)]
                if len(parecidos) == 1:
                    k = parecidos[0]
            b["clip"] = k
            if b.get("clip") not in cat or not os.path.exists(os.path.join(RAIZ, cat[b["clip"]]["archivo"])):
                pr.append(("clip '%s' does not exist: use an exact id from the material" if en else
                           "el clip '%s' no existe: usá un id exacto del material") % b.get("clip"))
        elif not (b.get("voz") or "").strip():
            pr.append(("a '%s' block has no voice line" if en else "hay un bloque '%s' sin texto de voz") % b.get("visual"))
    # comparaciones: los dos lados tienen que medir LO MISMO (no "dólar $990 vs inflación 2,2%")
    def _unidad(v):
        v = str(v or "").lower()
        if "%" in v or "por ciento" in v or "percent" in v:
            return "%"
        if re.search(r"\bpts?\b|punto|point|bps", v):
            return "pts"
        if "$" in v or "us$" in v or "usd" in v or "peso" in v or "dólar" in v or "dolar" in v:
            return "$"
        return "n"
    for b in beats:
        cp = b.get("comparacion") or {}
        if b.get("visual") == "comparacion" and cp:
            iz, de = cp.get("izq") or {}, cp.get("der") or {}
            ui, ud = _unidad(iz.get("valor")), _unidad(de.get("valor"))
            if ui != ud and "n" not in (ui, ud):
                pr.append(("the comparison mixes different measures (%s vs %s): both sides must be the same indicator, then vs now" if en else
                           "la comparación mezcla medidas distintas (%s vs %s): los dos lados tienen que ser el MISMO indicador, antes vs ahora")
                          % (iz.get("valor"), de.get("valor")))
    # LOS NÚMEROS CANSAN: como mucho UNA tarjeta de cifras (dato o comparación) y 3 cifras habladas en todo el reel
    tarjetas_n = sum(1 for x in beats if x.get("visual") in ("dato", "comparacion"))
    if tarjetas_n > 1:
        pr.append("too many number cards (%d): max ONE dato/comparacion per reel; tell the rest as story, irony or a question" % tarjetas_n if en else
                  "demasiadas tarjetas de cifras (%d): como mucho UNA (dato o comparación) por reel; lo demás contalo con historia, ironía o una pregunta" % tarjetas_n)
    cifras = set()
    for x in beats:
        if x.get("visual") != "clip":
            cifras |= {n for n in _nums(x.get("voz") or "") if not re.match(r"^(199\d|20[0-3]\d)$", n)}
    if len(cifras) > 3:
        pr.append("too many numbers spoken (%s): max 3 per reel; humans remember stories, not statistics" % ", ".join(sorted(cifras)) if en else
                  "demasiadas cifras habladas (%s): como mucho 3 por reel; la gente recuerda historias, no estadísticas" % ", ".join(sorted(cifras)))
    ev = mats.get("_evitar") or {}
    if ev.get("comparacion") and any(x.get("visual") == "comparacion" for x in beats):
        pr.append("the previous reel already had a comparison: no 'comparacion' block today" if en else
                  "el reel anterior ya tuvo comparación: hoy nada de bloque 'comparacion'")
    hablados = [x for x in beats if x.get("visual") != "clip"]
    ult = ((hablados[-1].get("voz") if hablados else "") or "").strip()
    if ult.endswith(("...", "…")) or len(ult.split()) < 5:
        pr.append("the last line is cut off or empty: close with a complete punchline" if en else
                  "la última frase quedó cortada o vacía: cerrá con un remate completo")
    palabras = sum(len((b.get("voz") or "").split()) for b in beats if b.get("visual") != "clip")
    lo, hi = dur
    if palabras < lo * 0.8 or palabras > hi * 1.2:
        pr.append(("it has %d spoken words: it must be between %d and %d" if en else "tiene %d palabras habladas: tienen que ser entre %d y %d") % (palabras, lo, hi))
    # números
    base = " ".join(corpus(mats, g))
    permitidos = _nums(base) | {str(x) for x in range(0, 11)} | {str(y) for y in range(2015, 2032)}
    for t in textos(g):
        for n in _nums(t):
            if n not in permitidos:
                pr.append(("the number %s does not appear in the material: remove it or use an exact one" if en else
                           "el número %s no está en el material: sacalo o usá uno exacto") % n)
    # tarjetas de dato/comparación: la cifra grande tiene que salir del material (no alcanza con "0" o "3", que
    # el verificador general deja pasar para frases comunes: "0 DAYS FIRED · Source: state records" era inventado)
    solo_material = _nums(base)
    for b in beats:
        tarjetas = []
        if b.get("visual") == "dato" and isinstance(b.get("dato"), dict):
            tarjetas.append(b["dato"].get("valor"))
        elif b.get("visual") == "dato":
            tarjetas.append(b.get("dato"))
        if b.get("visual") == "comparacion" and isinstance(b.get("comparacion"), dict):
            tarjetas += [(b["comparacion"].get(k) or {}).get("valor") for k in ("izq", "der")]
        for v in tarjetas:
            ns = _nums(str(v or ""))
            if b.get("visual") == "dato" and not ns:
                pr.append("a 'dato' block needs a real number from the material (or use 'frase')" if en else
                          "un bloque 'dato' necesita una cifra real del material (si no hay, usá 'frase')")
            for n in ns:
                if n not in solo_material:
                    pr.append(("the card number %s is not in the material" if en else "la cifra %s de la tarjeta no está en el material") % n)
    # citas textuales
    nb = norm(base)
    for t in textos(g):
        for q in re.findall(r"[\"“«]([^\"”»]{12,})[\"”»]", t):
            nq = norm(q).strip(" .,")
            if nq and nq not in nb:
                bloque = difflib.SequenceMatcher(None, nq, nb, autojunk=False).find_longest_match(0, len(nq), 0, len(nb))
                if bloque.size < 0.85 * len(nq):
                    pr.append(("the quote \"%s\" is not verbatim in the material" if en else
                               "la cita \"%s\" no está textual en el material") % q[:80])
    # insultos y cebo
    proh = [w.lower() for w in (c.get("ia") or {}).get("palabras_prohibidas", [])] + (PROHIBIDAS_EN if en else [])
    todo = " ".join(textos(g) + [g.get("caption", "")])
    for w in proh:
        if re.search(r"(?<![a-záéíóúñ])%s(?![a-záéíóúñ])" % re.escape(norm(w)), norm(todo)):
            pr.append(("forbidden word: '%s'" if en else "palabra prohibida: '%s'") % w)
    if re.search(CEBO["en" if en else "es"], norm(todo)):
        pr.append("it asks for comments/likes/shares/follows: forbidden (engagement bait)" if en else
                  "pide comentar/compartir/seguir/me gusta: prohibido (las redes lo castigan)")
    try:
        if idioma_mal(" ".join(b.get("voz", "") for b in beats), p["idioma"]):
            pr.append("there are words in the wrong language" if en else "hay palabras en otro idioma")
    except Exception:
        pass
    pr += memoria.choques(g, p["idioma"])
    return list(dict.fromkeys(pr))


# ---------------------------------------------------------------------------
# REVISIÓN LEGAL Y DE CONTEXTO (lo que un verificador automático no ve)
# ---------------------------------------------------------------------------
REVISION = {
    "es": ("Sos abogado especialista en medios y chequeador de datos de una página política argentina. Revisá este guion ANTES de "
           "que se publique. El verificador automático ya controló que cada cifra y cada cita estén en el material: vos buscás lo que "
           "una máquina no ve:\n"
           "1. ATRIBUCIÓN: ¿se le adjudica a una persona algo que en el material dijo OTRA persona o un medio?\n"
           "2. INJURIA/CALUMNIA: ¿se acusa a una persona con nombre de un delito o conducta que el material no respalda (condena, causa)?\n"
           "3. CONTEXTO FALSO: ¿un dato verdadero usado de forma engañosa? (comparar períodos que no se comparan, atribuir un número al "
           "gobierno equivocado, presentar algo viejo como de hoy)\n"
           "4. ODIO: ¿ataques por origen, religión, sexo, orientación, discapacidad o aspecto? ¿palabras que deshumanicen?\n"
           "5. MENORES o VÍCTIMAS: ¿se expone a alguien vulnerable?\n"
           "Sé estricto con 1, 2 y 3 (son los que traen denuncias y destruyen la credibilidad) pero NO censures la ironía, la burla "
           "política ni las opiniones fuertes: eso es legítimo.\n\nMATERIAL:\n%s\n\nGUION:\n%s\n\n"
           'Devolvé SOLO JSON: {"aprobado": true|false, "problemas": ["<qué está mal y cómo corregirlo, concreto>"]}'),
    "en": ("You are a media lawyer and fact-checker for a political page. Review this script BEFORE it is published. The automatic "
           "checker already confirmed every number and quote is in the material: you look for what a machine misses:\n"
           "1. ATTRIBUTION: is something said by ANOTHER person or outlet attributed to someone else?\n"
           "2. DEFAMATION: is a named person accused of a crime or conduct the material does not support?\n"
           "3. FALSE CONTEXT: a true number used misleadingly (comparing non-comparable periods, wrong administration, old as new)?\n"
           "4. HATE: attacks on origin, religion, sex, orientation, disability or looks? dehumanizing words?\n"
           "5. MINORS or VICTIMS exposed?\n"
           "Be strict on 1, 2 and 3 but do NOT censor irony, political mockery or strong opinions: those are legitimate.\n\n"
           "MATERIAL:\n%s\n\nSCRIPT:\n%s\n\n"
           'Return ONLY JSON: {"aprobado": true|false, "problemas": ["<what is wrong and how to fix it, concrete>"]}'),
}


def revision_legal(c, p, g, mats):
    """Devuelve la lista de problemas (vacía = aprobado). Si la revisión no se puede hacer (sin cupo), no frena el reel:
    el verificador automático ya pasó; queda anotado en el log."""
    en = p["idioma"] == "en"
    plano = "\n".join("[%s] %s" % (b.get("visual"), b.get("voz") or ("CLIP " + str(b.get("clip")))) for b in g.get("beats", []))
    plano += "\n" + " · ".join(textos(g)) + "\nTESIS: " + g.get("tesis", "")
    try:
        # los datos oficiales, los hechos verificados y las trampas van PRIMERO y completos: antes el material se recortaba
        # a 14.000 caracteres y se perdían justo los hechos históricos (la revisión frenaba datos verdaderos)
        base = "\n".join(["DATOS OFICIALES:"] + list(mats.get("datos") or []) + ["HECHOS VERIFICADOS:"] + list(mats.get("hechos") or []) +
                         ["TRAMPAS CONOCIDAS:"] + list(mats.get("trampas") or []))
        resto = _bloque_material(dict(mats, datos=[], hechos=[], trampas=[]), p["idioma"])
        r, _ = ia.json_(c, REVISION["en" if en else "es"] % (base + "\n\n" + resto[:16000], plano), tipo="rapido", temperatura=0.1)
    except Exception as e:
        log("Revisión legal no disponible (%s): queda el verificador automático" % str(e)[:100])
        return []
    if isinstance(r, dict) and r.get("aprobado") is False:
        return [("legal/context review: " if en else "revisión legal/contexto: ") + str(x) for x in (r.get("problemas") or [])][:5] or \
               ["legal review rejected it" if en else "la revisión legal lo rechazó"]
    return []


# ---------------------------------------------------------------------------
# PRINCIPAL
# ---------------------------------------------------------------------------
def escribir(c, est, forzar_formato=None):
    """Devuelve (guion, info). Lanza RuntimeError si no se logró un guion verificado."""
    p = canal.persona(c)
    mats = material(c, est)
    if not mats["momentos"] and not mats["noticias"]:
        raise RuntimeError("sin material (¿corrieron la radio/podcasts y el radar?)")
    hay_clip = any(m["audio"] for m in mats["momentos"])
    opciones = [f for f in FORMATOS["en" if p["idioma"] == "en" else "es"]
                if (f not in CON_CLIP or hay_clip) and (f != "antes_ahora" or mats["datos"])]
    # VARIEDAD: ni el formato de los últimos 2 reels, ni un formato de cifras si el anterior ya fue de cifras o comparaciones
    ult = memoria.ultimos(3)
    usados = [r.get("formato") for r in ult[-2:]]
    numerico_antes = any(r.get("formato") in NUMERICOS or "comparacion" in (r.get("tipos") or []) for r in ult[-1:])
    variadas = [f for f in opciones if f not in usados and not (numerico_antes and f in NUMERICOS)]
    opciones = variadas or opciones
    formato = forzar_formato or vl_aprender.elegir(est, "formato", opciones, 0.15)
    mats["_evitar"] = {"formatos": usados, "comparacion": numerico_antes,
                       "ganchos": [r.get("gancho", "") for r in ult]}
    dur = tuple(((c.get("fx") or {}).get("palabras") or {}).get(p["idioma"], [70, 135] if p["idioma"] == "es" else [65, 125]))
    adn = aprender.adn_para_el_prompt(est, p["idioma"])
    mem = memoria.para_el_prompt(p["idioma"])
    estructura = None
    if mats.get("estructuras"):
        from . import biblioteca
        biblioteca.sembrar(est)
        estructura = vl_aprender.elegir(est, "estructura", mats["estructuras"], 0.15)
    ideas, m1 = _pitch(c, p, mats, formato, adn, mem, estructura)
    if not ideas:
        raise RuntimeError("la IA no propuso ideas")
    jefe = {}
    try:
        jefe = _jefe(c, p, ideas, mem)
    except Exception as e:
        log("Jefe de contenido no disponible (%s): elijo la primera idea" % str(e)[:100])
    k = jefe.get("elegida", 0)
    idea = ideas[k] if isinstance(k, int) and 0 <= k < len(ideas) else ideas[0]
    log("💡 Idea elegida (%s): %s" % (idea.get("formato"), idea.get("gancho_voz", "")[:120]))
    problemas, previo, modelo = None, None, m1
    for intento in range(3):
        g, modelo = _escribir(c, p, mats, idea, jefe, adn, mem, dur, problemas, previo)
        if not isinstance(g, dict):
            problemas, previo = ["return a JSON object" if p["idioma"] == "en" else "devolvé un objeto JSON"], g
            continue
        problemas = verificar(g, mats, c, p, dur)
        if not problemas:
            problemas = revision_legal(c, p, g, mats)
        if not problemas:
            g["formato"] = g.get("formato") or idea.get("formato") or formato
            g["estructura"] = g.get("estructura") or idea.get("estructura") or ""
            if g["estructura"] not in (mats.get("estructuras") or []):
                g["estructura"] = ""
            noti = None
            if isinstance(g.get("noticia"), int) and 0 <= g["noticia"] < len(mats["noticias"]):
                noti = mats["noticias"][g["noticia"]]
            log("✅ Guion verificado (%s, intento %d)" % (modelo, intento + 1))
            return g, {"motor": modelo, "intentos": intento + 1, "idea": idea, "jefe": jefe, "material": mats, "noticia": noti,
                       "formato_sugerido": formato}
        log("Verificador (intento %d): %s" % (intento + 1, " | ".join(problemas[:5])))
        previo = g
    raise RuntimeError("el verificador rechazó 3 guiones: " + " | ".join((problemas or [])[:4]))
