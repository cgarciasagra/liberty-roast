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
        "domada": ("LA DOMADA: el movilero o el conductor buscaba la queja contra el gobierno y alguien le dio vuelta la nota en la cara. "
                   "Presentá qué canal era y qué buscaba la pregunta, dejá que la respuesta suene ENTERA y después SUMALE valor: el dato "
                   "que le da la razón al que domó y un remate. El héroe es el que respondió (si es un ciudadano común, nunca su nombre: "
                   "'un jubilado', 'un vecino'); el blanco es el canal o el notero, nunca el ciudadano."),
        "domadas": ("COMPILADO DE DOMADAS: de 2 a 4 domadas cortas del MISMO tema (ej. 'la economía', 'los jubilados'), una atrás de "
                    "otra. Cada una suena ENTERA y entre una y otra va un bloque TUYO que suma algo (el dato que le da la razón, la "
                    "pregunta que el canal no hizo, una chicana): nunca dos domadas pegadas. La segunda mejor abre (para que no lo "
                    "salteen) y la MEJOR cierra (para que lo vean entero). Héroes los que responden (si son ciudadanos comunes, nunca "
                    "sus nombres); el blanco es el canal o el notero."),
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
        "domada": ("THE SHUTDOWN: a hostile reporter or host fished for a complaint against the government and someone flipped it on "
                   "them live. Say which outlet it was and what the question was fishing for, let the answer play WHOLE, then ADD value: "
                   "the fact that proves the speaker right and a punchline. The hero is whoever answered (if a private citizen, never "
                   "their name); the target is the outlet or the reporter, never the citizen."),
        "domadas": ("SHUTDOWN COMPILATION: 2 to 4 short shutdowns on the SAME topic, back to back. Each plays WHOLE and between them "
                    "goes a block of YOURS that adds something (the fact that proves them right, the question the outlet didn't ask, "
                    "a jab): never two shutdowns glued together. The second best opens and the BEST closes. The heroes are whoever "
                    "answered (private citizens are never named); the target is the outlet or the reporter."),
    },
}

CEBO = {
    "es": r"\b(coment[aá]|comentalo|compart[ií]|compartilo|dale like|dej[aá] tu like|seguime|suscrib|etiquet[aá]|mand[aá]selo|guard[aá] este|en (los )?comentarios|abajo en coment|avis[aá]me|contame (en|abajo|qu)|escrib[ií] (en|abajo)|te leo|los leo|leo tus|dej[aá] tu opini)\w*",
    "en": r"\b(comment below|drop a comment|let me know in the comments|share this|smash|like and subscribe|follow for|subscribe|tag (a|someone|your)|send this to|in the comments|comments below|let (me|us) know|tell (me|us) (in|below|why|what)|sound off)\b",
}
NUMERICOS = {"dato_bomba", "antes_ahora"}       # formatos que viven de cifras: nunca dos seguidos
CON_CLIP = {"pausa_rebate", "refuerzo", "ironia", "domada", "domadas"}
# 12/12 (dueño): "si es muy corta la domada se puede unir varias". Una domada que dura menos que esto no se banca sola un
# reel: si hay otras, van juntas en un COMPILADO (formato "domadas"). Una domada fuerte y larga sale sola, que pega más.
DOMADA_CORTA_S = 15.0
DOMADAS_MIN, DOMADAS_MAX = 2, 4
DOMADAS_CITA_MAX_S = 45.0      # suma de lo que suenan todas: con 4 palabras propias por segundo, el reel queda en ~1:30


def _es_domada(m):
    return str((m or {}).get("tipo") or "").startswith("domada")


def _dur_momento(m):
    """Lo que dura la idea entera del fragmento (sus tramos; si no los tiene, su duración)."""
    trs = (m or {}).get("tramos") or []
    return sum(float(x["dur"]) for x in trs) if trs else float((m or {}).get("dur") or 0)


def _clips_de(idea):
    """Los ids de clip de una idea: la lista "clips" del compilado, o el "clip" único de siempre."""
    out = []
    for k in list((idea or {}).get("clips") or []) + [(idea or {}).get("clip")]:
        k = str(k or "").strip()
        if k and k not in out:
            out.append(k)
    return out

PROHIBIDAS_EN = ["retard", "faggot", "nigger", "kill", "shoot", "hang them", "vermin", "rat", "scum", "subhuman", "animals"]


# ---------------------------------------------------------------------------
# MATERIAL
# ---------------------------------------------------------------------------
def material(c, est, prioridad=None):
    from . import escucha
    from vl import clips, noticias
    p = canal.persona(c)
    mats = {"momentos": [], "argumentos": [], "noticias": [], "datos": [], "hechos": []}
    vistos = set()
    try:   # 12/12 (dueño): los fragmentos viejos reciben su nota de "línea del canal" antes de competir
        clips.evaluar_linea(c)
    except Exception as e:
        log("Línea de los fragmentos no evaluada:", str(e)[:120])
    disp = clips.disponibles(tope=14)      # vigencia única: vl/criterio.py → config.json clips.vigencia_horas (36 h)
    usados = memoria.clips_usados(8)
    try:   # también los de los reels ya guardados (los de antes de este cambio no estaban en la memoria)
        for r in sorted((est.get("reels") or {}).values(), key=lambda r: r.get("creado", ""))[-8:]:
            usados |= {b.get("clip") for b in (r.get("guion") or {}).get("beats", []) if b.get("visual") == "clip"}
    except Exception:
        pass
    for k, v in disp.items():
        if k in usados:      # ese audio ya salió en un reel reciente
            continue
        try:
            trs = clips.tramos(k, float((c.get("fx") or {}).get("tramo_max_s", 8.5)))
        except Exception as e:
            log("Tramos no disponibles para %s: %s" % (k, str(e)[:100]))
            trs = []
        from vl import criterio as _crit   # 12/12: quien habla sale del criterio único; sin nombre en el audio = sin nombre
        _tq, _nq = _crit.quien_es(v)
        mats["momentos"].append({"id": k, "clip": k, "quien": nombres.corregir(_nq, p["idioma"]) if _tq in ("figura", "nombre") else "",
                                 "sin_identificar": _tq in ("conductor", "rol", ""), "medio": v.get("canal", ""),
                                 "bando": v.get("bando", ""), "cita": v.get("texto", "")[:700], "tema": v.get("tema", ""),
                                 "tipo": v.get("tipo", ""), "por_que": v.get("por_que", ""), "respuesta": v.get("respuesta", ""),
                                 "nota": v.get("nota"), "dur": v.get("dur"), "cuando": clips.fecha_emision(v), "audio": True,
                                 "tramos": trs, "video": bool(v.get("video"))})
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
        mats["pistas"] = estudio.para_el_guion(e, c=c, formato="corto")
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
    # 11/12 (dueño): de la radio y la TV no solo citas: los ARGUMENTOS de cada bando por tema, con datos y cómo rebatirlos
    mats["argumentario"], mats["datos_aire"] = "", []
    if p["idioma"] == "es":
        try:
            from . import argumentario
            temas = " ".join(m.get("tema", "") + " " + m.get("cita", "")[:120] for m in mats["momentos"][:10]) + " " + \
                " ".join(n.get("titulo", "") for n in mats["noticias"][:6])
            mats["argumentario"], mats["datos_aire"] = argumentario.para_el_guion(c, temas)
            if mats["argumentario"]:
                mats["argumentos"] = mats["argumentos"][:8]      # el argumentario ya los trae ordenados: no repetir
        except Exception as ex:
            log("Argumentario no disponible:", str(ex)[:100])
        # 11/12 (dueño): lo que la oposición dijo ANTES (con fecha y programa), de las personas y temas de hoy
        try:
            from . import biblioteca
            mats["hemeroteca"], mats["dichos_antes"] = biblioteca.hemeroteca(temas)
        except Exception as ex:
            mats["hemeroteca"], mats["dichos_antes"] = "", []
            log("Hemeroteca no disponible:", str(ex)[:100])
    mats["hechos"] = list((c.get("ia") or {}).get("hechos_historicos") or []) + list((c.get("fx") or {}).get("hechos_extra") or [])
    mats["trampas"] = list(p.get("trampas") or [])
    try:
        from . import biblioteca
        temas = " ".join(str(m.get("tema") or "") for m in mats["momentos"][:10]) + " " + " ".join(str(n.get("titulo") or "") for n in mats["noticias"][:5])
        mats["biblioteca"] = biblioteca.para_el_guion(p["idioma"], temas)
        mats["chicanas"] = [x.get("texto", "") for x in biblioteca.chicanas(400)] + [x.get("texto", "") + " " + x.get("dato", "") for x in biblioteca.dichos(400)]
        mats["estructuras"] = biblioteca.ids_estructuras()
    except Exception as ex:
        log("Biblioteca no disponible:", str(ex)[:100])
        mats["biblioteca"], mats["chicanas"], mats["estructuras"] = "", [], []
    try:   # 12/12 (dueño): lo que tira el rival se contesta con hechos buscados en la web, con fuente (fx/rebatir.py)
        from . import rebatir
        _tm = " ".join(str(m.get("tema") or "") for m in mats["momentos"][:10]) + " " + " ".join(str(n.get("titulo") or "") for n in mats["noticias"][:5])
        mats["respuestas"], mats["datos_respuesta"] = rebatir.para_el_guion(_tm)
    except Exception as ex:
        mats["respuestas"], mats["datos_respuesta"] = "", []
        log("Respuestas al rival no disponibles:", str(ex)[:100])
    if prioridad:   # 13/12: una OLA / NOTICIA BOMBA / LÍDER EN VIVO trae su noticia obligatoria: el reel es SOLO sobre ese tema
        # 13/12 (primera bomba real: se detectó la noticia y el reel salió sobre otra cosa): con el resto de los diarios y de
        # los fragmentos de radio a mano, la IA y la regla "la cita con video primero" elegían otro tema. Ahora el material
        # es solo la noticia obligatoria y, si hay, el fragmento de radio del MISMO tema que encontró quien la detectó.
        co = prioridad.get("clip_obligatorio")
        mats["noticias"] = [prioridad]
        mats["momentos"] = [m for m in mats["momentos"] if co and m.get("clip") == co]
        mats["prioridad"] = prioridad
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
                i, etiqueta, (x["quien"] + " en ") if x["quien"] else
                (("SPEAKER NOT IDENTIFIED (do NOT name or show anyone, not even the host) · " if en else
                  "HABLA ALGUIEN NO IDENTIFICADO (NO lo nombres ni pongas la cara de nadie, ni la del conductor) · ")
                 if x.get("sin_identificar") else ""), x["medio"], x["bando"], x["cuando"], x.get("nota"),
                x.get("tipo") or "", (" · %.0f s" % float(x["dur"])) if x.get("dur") else "", x["cita"][:420],
                ("\n     why it explodes: " if en else "\n     por qué explota: ") + x["por_que"][:200] if x.get("por_que") else ""))
            if x.get("tramos"):
                L.append(("     TRAMOS (the full idea, split only at the speaker's pauses; %s):" if en else
                          "     TRAMOS (la idea entera, partida solo en las pausas de quien habla; %s):")
                         % (("with VIDEO" if en else "con VIDEO") if x.get("video") else ("audio only" if en else "solo audio")))
                for tr in x["tramos"]:
                    L.append('       T%d (%.1f s): "%s"' % (tr["n"], tr["dur"], tr["texto"][:300]))
    if m["argumentos"]:
        L.append("")
        L.append("ARGUMENTS DEBATED TODAY ON RADIO/PODCASTS:" if en else "ARGUMENTOS QUE SE DISCUTIERON HOY EN RADIO:")
        for a in m["argumentos"][:20]:
            L.append("- %s (%s, %s, %s)%s" % (a["tesis"][:200], a["quien"], a["medio"], a["postura"],
                                              (" · datos: " + "; ".join(a["datos"])) if a["datos"] else ""))
    if m.get("argumentario"):
        L.append("")
        L.append("ARGUMENTARIO: lo que se discutió en radio y TV por tema (argumentos de cada bando, datos dichos al aire "
                 "—atribuilos: 'según dijo X'—, puntos flojos del rival y cómo rebatirlo). Usalo para darle CONTEXTO y "
                 "ARGUMENTOS al guion, no solo el titular:")
        L.append(m["argumentario"])
    if m.get("hemeroteca"):
        L.append("")
        L.append("HEMEROTECA: lo que la oposición dijo ANTES (textual, con fecha y programa). Sirve para 'lo que dijeron vs lo "
                 "que pasó' o para mostrar que se contradicen. Si lo usás, decí SIEMPRE cuándo y dónde lo dijo:")
        L.append(m["hemeroteca"])
    if m.get("respuestas"):
        L.append("")
        L.append(m["respuestas"])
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


OBJETIVO_ES = """

OBJETIVO DEL CANAL (lo fijó el dueño el 12/12; TODA decisión se toma en función de esto):
Máximas visualizaciones para la mejor monetización. Cada idea y cada frase se juzgan con una sola pregunta: ¿esto lo van a
mirar entero, comentar y compartir más que el reel anterior?
1. PARTIDARIO, NO INFORMATIVO: tomamos partido por el gobierno y las ideas de la libertad. Cada reel tiene una tesis, una
   chicana y un remate. Prohibido el tono de agencia ("según Infobae", "repudió", "afirmó que no tolerará"): si el rival
   dice algo, se lo da vuelta con ironía o con un dato que lo contradice.
2. QUE EL RIVAL SALTE: tocá una fibra sensible del opositor (lo que lo indigna según los comentarios de sus canales) para que
   sienta que TIENE que contestar, y dale a los nuestros algo que quieran mandar.
3. ACTUALIDAD: el tema sale de lo que se está diciendo HOY en radio, TV y YouTube. Lo de ayer, solo si sigue en el aire.
4. A LA CHICANA DEL RIVAL SE LE CONTESTA CON DATOS: la respuesta sale de las RESPUESTAS VERIFICADAS y de los datos del
   material (en qué quedó la causa, qué dice el INDEC), con ironía. Un dato que lo da vuelta vale más que diez adjetivos.
5. APRENDÉ DE LOS QUE YA GANAN: armá sobre las ESTRUCTURAS COMPROBADAS, el ARCHIVO DE CHICANAS DE NUESTRO LADO y lo que
   hace comentar. Se copia la mecánica, nunca las palabras.
6. RETENCIÓN ANTE TODO: el primer segundo frena el dedo (cara + conflicto + nombre propio), cada bloque sube la apuesta y el
   final engancha con el principio para que lo vuelvan a ver.
7. LAS REGLAS DE ARRIBA CUIDAN EL ALCANCE, NO SON TIBIEZA: romperlas baja el alcance, corta la monetización y expone a
   denuncias. Dentro de ellas, lo más filoso posible: entre una versión segura y una con más filo, elegí la de más filo.
8. LAS LECCIONES DEL DUEÑO mandan sobre cualquier otra pista.
"""

# 13/12: el mismo objetivo para los canales de EE.UU. (Roasted). Antes el guionista en inglés no lo tenía, ni las lecciones
# del dueño: la primera muestra salió criticando "al Congreso" en general en vez de tomar partido.
OBJETIVO_US = """

CHANNEL GOAL (set by the owner; EVERY decision is made for this):
Maximum views for maximum monetization. Every idea and every line is judged by one question: will people watch it to the end,
comment and share it more than the last reel?
1. PARTISAN, NOT INFORMATIVE: we take sides with President Trump, the Republicans and the ideas of liberty. Every reel has a
   thesis, a jab and a punchline. No wire-service tone ("according to reports", "slammed", "vowed"): if the other side says
   something, flip it with irony or with a fact that contradicts it. Criticism always lands on Democrats, the progressive left
   or the legacy media, never on "politicians in general" or on our own side.
2. MAKE THE OTHER SIDE REACT: hit a nerve of the Democratic/progressive viewer (what outrages them according to the comments
   on their channels) so they feel they HAVE to answer, and give our side something they want to send to friends.
3. TODAY: the topic comes from what is being said TODAY on podcasts, TV and YouTube. Yesterday only if it is still on the air.
4. ANSWER THEIR TALKING POINTS WITH FACTS: from the VERIFIED ANSWERS and the official data in the material (BLS, CBO, Census,
   FBI), with irony. One fact that flips their claim beats ten adjectives.
5. LEARN FROM WHO ALREADY WINS: build on the PROVEN STRUCTURES, the ZINGER ARCHIVE FROM OUR SIDE and what makes people
   comment. Copy the mechanics, never the words.
6. RETENTION FIRST: the first second stops the thumb (face + conflict + a name), every block raises the stakes and the ending
   loops back to the start so they watch it again.
7. THE RULES ABOVE PROTECT REACH, THEY ARE NOT TIMIDITY: breaking them cuts reach and monetization. Within them, as sharp as
   possible: between a safe version and a sharper one, pick the sharper one.
8. THE OWNER'S LESSONS (below, written in Spanish) override any other hint. Apply them to this channel.

THE RECEIPT TECHNIQUE (13/12, approved by the owner) · how a clip of a rival becomes a roast. Use it whenever the material
has a rival's own words (clip or quote):
 a. HOOK = THE RECEIPT (first seconds): open with the contradiction or the uncomfortable fact that exposes their position
    (what they said or promised vs. what it means in practice). Never a neutral opener ("X continues to spark debate").
 b. FRAME THE CLIP AS EVIDENCE: introduce the speaker as proof of a concrete agenda ("made it crystal clear where the
    progressive wing actually stands"), never as "one view among many".
 c. THE CLIP: their own words, verbatim.
 d. IRONY, NOT INSULTS: one sharp ironic contrast between their talk and everyday reality.
 e. THE ANCHOR (mandatory): say what Trump and the Republicans do instead (border security, backing law enforcement,
    lower prices, results) so the viewer sees two clear sides and ours is the sensible one.
 f. CLOSE WITH A TRAP QUESTION that forces people to pick a side ("Should ICE get more funding or less? Pick one."). Never
    ask to comment, like or share.
 Limits that still apply: never put words in quotes that are not verbatim in the material (no "Democrats love to say '…'"
 unless someone in the material said it), never a number that is not in the material, and the length follows the format
 (the learning system tests longer cuts; do not pad).
"""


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
                "5. Everything in American English.") % {"n": p["nombre"], "pub": p["publico"], "riv": p["rival"], "per": p["personaje"]} \
            + OBJETIVO_US + _lecciones()
    if p.get("pais", "ar") != "ar":     # canal en castellano de otro país (Roasted Latino): español neutro y su objetivo
        return ("Sos el guionista jefe de %(n)s, un canal de opinión y humor político en video vertical corto (Reels de Instagram "
                "y Facebook, YouTube Shorts). PÚBLICO: %(pub)s RIVALES: %(riv)s.\nNARRADOR: %(per)s\n\n"
                "REGLAS QUE NO SE NEGOCIAN (si rompés una, el reel se tira):\n"
                "1. Solo hechos que estén en el MATERIAL. Nunca inventes cifras, fechas, citas ni hechos. El humor inventado tiene que ser obviamente absurdo.\n"
                "2. Citas entre comillas solo si están textuales en el material. Nunca pongas palabras en boca de una persona real.\n"
                "3. Se ataca lo que dicen y hacen, nunca rasgos de las personas (origen, religión, sexo, discapacidad, aspecto). "
                "Sin insultos, sin palabras que deshumanicen, sin llamar a la violencia ni al acoso.\n"
                "4. Nunca pidas comentarios, me gusta, compartir, seguir ni etiquetar (las redes lo castigan). La reacción la provoca el contenido.\n"
                "5. Todo en español neutro latinoamericano, con tuteo (nunca voseo) y sin modismos de un solo país.") % {
                    "n": p["nombre"], "pub": p["publico"], "riv": p["rival"], "per": p["personaje"]} + OBJETIVO_US + _lecciones()
    return ("Sos el guionista jefe de %(n)s, un canal de opinión y humor político en video vertical corto (Reels de Instagram "
            "y Facebook, YouTube Shorts). PÚBLICO: %(pub)s RIVALES: %(riv)s.\nNARRADOR: %(per)s\n\n"
            "REGLAS QUE NO SE NEGOCIAN (si rompés una, el reel se tira):\n"
            "1. Solo hechos que estén en el MATERIAL. Nunca inventes cifras, fechas, citas ni hechos. El humor inventado tiene que ser obviamente absurdo.\n"
            "2. Citas entre comillas solo si están textuales en el material. Nunca pongas palabras en boca de una persona real.\n"
            "3. Se ataca lo que dicen y hacen, nunca rasgos de las personas (origen, religión, sexo, discapacidad, aspecto). "
            "Sin insultos, sin palabras que deshumanicen, sin llamar a la violencia ni al acoso.\n"
            "4. Nunca pidas comentarios, me gusta, compartir, seguir ni etiquetar (las redes lo castigan). La reacción la provoca el contenido.\n"
            "5. Todo en castellano rioplatense, con voseo. Ni una palabra en inglés.") % {"n": p["nombre"], "pub": p["publico"], "riv": p["rival"], "per": p["personaje"]} \
        + OBJETIVO_ES.replace("%%", "%") + _lecciones()


def _lecciones():
    """12/12: lo que el dueño corrigió después de ver reels (vl/lecciones.py), como reglas que no se negocian."""
    try:
        from vl import lecciones
        return lecciones.para_pedido()
    except Exception:
        return ""


RETENCION_ES = """CÓMO SE GANA LA RETENCIÓN (esto es lo que separa 300 vistas de 300.000):
- SEGUNDO 0: el primer cuadro ya plantea un CONFLICTO o una PROMESA concreta, con nombre propio o cifra. Nada de saludos, ni
  "hoy te cuento", ni contexto. El gancho hablado tiene como mucho 12 palabras; el texto en pantalla, como mucho 7.
- CARA EN EL SEGUNDO 0: el gancho SIEMPRE se ve sobre la cara de un protagonista (imagen.persona), nunca solo letras ni
  una escena genérica. Si el audio es de un RIVAL, el protagonista es QUIEN HABLA y el gancho lo NOMBRA por su apellido
  ("Duggan dice que...", "Lo que Kicillof no te cuenta..."). Si el audio es de un periodista AFÍN, él NO es la noticia: el
  protagonista es el DENUNCIADO (el político o el grupo del que se habla) y el gancho arranca por el escándalo; el periodista
  aparece después, como prueba. Si no hay audio, es el político central de la noticia.
- EL GANCHO NUNCA ARRANCA CON: "X te muestra / te cuenta / explica / expone / destapó / mandó al frente", "mirá", "te dejo
  los números", "los datos reales", "la realidad los aplastó", "lo destruyeron", "te mintieron" sin decir quién y en qué.
  Esas frases no prometen nada concreto y el pulgar sigue de largo.
- PRUEBA DEL GANCHO: alguien que no sabe nada del tema, ¿entiende en 3 segundos QUIÉN hizo QUÉ y por qué le tendría que
  importar? Si falta el quién, el qué o el "y a vos te toca", reescribilo.
- FÓRMULAS DE GANCHO QUE FUNCIONAN (elegí una, nunca la misma dos veces seguidas):
  · Bolsillo: "27 asesores para un solo senador. Y los pagás vos."
  · Cita + desmentida: "Duggan dijo 'tres años de desgracia'. Los números dicen otra cosa."
  · Pregunta con nombre: "¿Por qué Kicillof no quiere que veas esto?"
  · Cifra imposible: "1.920 puntos de riesgo país: eso dejaron."
  · Contradicción: "Hace un año decía lo contrario."
  · Acusación concreta y verdadera: "Te mintió en vivo y lo grabamos."
- BUCLE ABIERTO: en los primeros 3 segundos abrí una pregunta que recién se cierra al final ("y lo mejor es lo que pasó después").
- ESCALADA: cada bloque sube la apuesta (escena → choque → giro → remate). Si un bloque no suma tensión, se borra.
- UN SOLO MOTOR: elegí UNO que sirva a este material (choque con el audio del rival, contradicción de datos, escena con
  consecuencia o giro irónico) y armá todo alrededor. Meter todos los recursos juntos rompe el ritmo y suena a fórmula.
- QUE NO SUENE A PLANTILLA: no repitas conectores, muletillas ni la misma estructura de frase dentro del guion; mezclá
  frases muy cortas con alguna más larga, como habla una persona. Las fórmulas de gancho son ejemplos, no moldes para copiar.
- NO EXPLIQUES EL CHISTE: soltá la ironía y seguí. Si después del golpe viene "o sea..." o "es decir...", se borra.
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
  If the clip is from a RIVAL, the protagonist is WHO SPEAKS and the hook NAMES them by last name ("Favreau says...",
  "What Newsom won't tell you..."). If the clip is from a FRIENDLY host, the host is NOT the story: the protagonist is the
  ACCUSED (the politician or group being exposed) and the hook opens with the scandal; the host comes later, as proof.
  With no clip, it's the central politician of the story.
- THE HOOK NEVER OPENS WITH: "X shows you / explains / exposes / reveals", "look at this", "here are the real numbers",
  "they got destroyed", "they lied to you" without saying who and about what. Those promise nothing concrete.
- HOOK TEST: would someone who knows nothing about it understand in 3 seconds WHO did WHAT and why they should care?
  If the who, the what or the "and it costs you" is missing, rewrite it.
- HOOK FORMULAS THAT WORK (pick one, never the same twice in a row):
  · Your wallet: "27 staffers for one senator. And you're paying."
  · Quote + rebuttal: "Favreau called it 'a booming economy.' The numbers disagree."
  · Question with a name: "Why doesn't Newsom want you to see this?"
  · Impossible number: "9.1% inflation. That was their record."
  · Contradiction: "A year ago he said the exact opposite."
  · Concrete, true accusation: "He said it live. We have the tape."
- OPEN LOOP: in the first 3 seconds open a question that only closes at the end ("and it gets worse").
- ESCALATION: every block raises the stakes (fact → hypocrisy → punchline). If a block adds no tension, cut it.
- ONE ENGINE: pick ONE that fits this material (clash with the rival's audio, contradiction in the facts, a scene with
  consequences, or an ironic twist) and build everything around it. Stacking every device kills the rhythm and sounds canned.
- NO TEMPLATE FEEL: never repeat connectors, filler words or the same sentence shape within the script; mix very short
  lines with a longer one, like a real person talks. The hook formulas are examples, not molds to copy.
- DON'T EXPLAIN THE JOKE: land the irony and move on. If the jab is followed by "in other words..." or "basically...", cut it.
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
    if mats.get("prioridad"):
        n = mats["prioridad"]
        txt += [("MANDATORY TOPIC (this story is exploding right now: ALL 6 ideas are about THIS story, built on the only item in "
                 "TODAY'S NEWS and, if there is one, the clip of the same topic; 'fuente' = that news item or that clip): " if en else
                 "TEMA OBLIGATORIO (esta noticia está explotando ahora: las 6 ideas son sobre ESTA noticia, armadas con la única nota "
                 "de NOTICIAS DE HOY y, si hay, el fragmento del mismo tema; 'fuente' = esa nota o ese fragmento): ") + n.get("titulo", "")]
        if n.get("pista_video"):
            txt += [("What the exploding video says (angle only, never a source of facts): " if en else
                     "Qué dice el video que explotó (solo para el ángulo, nunca como fuente de datos): ") + str(n["pista_video"])[:1200]]
        txt.append("")
    txt += ["MATERIAL:", _bloque_material(mats, p["idioma"]), ""]
    if en:
        txt.append("""Pitch 6 DIFFERENT reel ideas (different sources, formats and hooks). Prefer material with real audio ('clip') and
high scores. Return ONLY JSON: {"ideas": [{"formato": "<key>", "estructura": "<id of the proven structure it is built on, or empty>", "fuente": "<M3 | N1 | data>", "clip": "<clip id or empty>",
"gancho_voz": "<spoken hook, max 12 words>", "gancho_pantalla": "<on-screen hook, max 7 words>", "conflicto": "...",
"giro": "<the twist>", "remate": "<punchline>", "por_que_comentan_los_rivales": "...", "por_que_comparten_los_propios": "...",
"datos": ["<exact facts from the material it relies on>"]}]}
ONLY for formato "domadas" (compilation) also add "clips": ["<2 to 4 clip ids of shutdowns on the same topic, in playing order: the second best first, the best last>"] and put the first one in "clip".""")
    else:
        txt.append("""Proponé 6 ideas de reel DISTINTAS (distintas fuentes, formatos y ganchos). Priorizá material con audio real ('clip') y
nota alta. Devolvé SOLO JSON: {"ideas": [{"formato": "<clave>", "estructura": "<id de la estructura comprobada sobre la que se arma, o vacío>", "fuente": "<M3 | N1 | datos>", "clip": "<id del clip o vacío>",
"gancho_voz": "<gancho hablado, máx 12 palabras>", "gancho_pantalla": "<texto en pantalla, máx 7 palabras>", "conflicto": "...",
"giro": "<el giro>", "remate": "<remate>", "por_que_comentan_los_rivales": "...", "por_que_comparten_los_propios": "...",
"datos": ["<hechos exactos del material en los que se apoya>"]}]}
SOLO para el formato "domadas" (compilado) agregá también "clips": ["<de 2 a 4 ids de clip de domadas del mismo tema, en el orden en que suenan: la segunda mejor primero, la mejor al final>"] y poné el primero en "clip".""")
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
              "edge (does it take a side, land a jab and leave the rival exposed with a fact? 1 = wire-service tone, 10 = the other side "
              "is fuming and can't refute it), backed (100%% supported by the listed facts). Total = stop_scroll*3 + edge*3 + clarity_3s*2 + novelty*2 + rival_comments*2 + shares + backed*2. "
              "An idea with backed < 7 is discarded, and so is one with edge < 6. Then pick the best and improve its hook (sharper, shorter, more specific): it opens with WHO did WHAT (the accused, never a friendly host 'showing' it) and why it matters to the viewer, with no filler like 'here are the real numbers'.\n\n%s\n\nIDEAS:\n%s\n\n"
              'Return ONLY JSON: {"puntajes": [{"i": 0, "total": 0, "motivo": "..."}], "elegida": <index>, '
              '"gancho_voz_mejorado": "...", "gancho_pantalla_mejorado": "...", "notas_para_el_guionista": "..."}') % (mem or "", lista)
    else:
        pr = ("Sos el jefe de contenido de un canal con millones de vistas. Sé frío y exigente. Puntuá cada idea del 1 al 10 en: "
              "frena_el_dedo (¿el primer cuadro frena el pulgar?), claridad_3s (se entiende en 3 s sin contexto), novedad (contra LO QUE "
              "YA DIJIMOS), comentarios_rival (¿el que piensa distinto va a sentir que tiene que contestar?), compartidos (¿los nuestros "
              "lo van a mandar?), filo (¿toma partido, tiene chicana y deja mal parado al rival con un dato? 1 = tono de agencia, 10 = al "
              "opositor le hierve la sangre y no lo puede refutar), respaldo (100%% apoyado en los datos listados). "
              "Total = frena_el_dedo*3 + filo*3 + claridad_3s*2 + novedad*2 + "
              "comentarios_rival*2 + compartidos + respaldo*2. Una idea con respaldo menor a 7 se descarta; una con filo menor a 6 también "
              "(somos un canal partidario, no informativo). Elegí la mejor y mejorale el "
              "gancho (más filoso, más corto, más concreto): que arranque con QUIÉN hizo QUÉ (el denunciado, nunca un periodista afín 'que te muestra') y por qué le importa al que mira, sin muletillas como 'te dejo los números reales'.\n\n%s\n\nIDEAS:\n%s\n\n"
              'Devolvé SOLO JSON: {"puntajes": [{"i": 0, "total": 0, "motivo": "..."}], "elegida": <índice>, '
              '"gancho_voz_mejorado": "...", "gancho_pantalla_mejorado": "...", "notas_para_el_guionista": "..."}') % (mem or "", lista)
    r, modelo = ia.json_(c, pr, sistema=_sistema(p, c), tipo="rapido", temperatura=0.3)   # 12/12: el jefe también decide con el objetivo del canal
    return r if isinstance(r, dict) else {}


FORMATO_GUION_ES = """Escribí el guion COMPLETO de la idea elegida. Devolvé SOLO JSON:
{"formato": "<clave>", "estructura": "<id de la estructura comprobada que seguís>", "fuente_id": "<M3 | N1 | datos>", "noticia": <índice N de la noticia relacionada o null>,
 "tesis": "<la idea central en 1 línea>", "argumentos": ["<cada argumento que usás, 1 línea>"],
 "datos_usados": ["<cada cifra o hecho, tal cual figura en el material>"], "personas": ["<slug de cada persona real que aparece: javier-milei, cristina-kirchner...>"],
 "beats": [
  {"visual": "gancho", "voz": "<máx 12 palabras>", "pantalla": "<máx 7 palabras, MAYÚSCULAS no hace falta>", "acentos": ["<1 o 2 palabras de pantalla a resaltar>"],
   "etiqueta": "<cartelito de 1-3 palabras: ESCUCHÁ ESTO / LO DIJERON AL AIRE / OJO>", "actuacion": "<cómo se dice: ej. 'incrédulo, sobrador, arranca fuerte'>",
   "imagen": {"persona": "<slug de la persona que se tiene que ver, o vacío>", "escena": "<si no hay persona: qué se ve, en inglés, como una foto hiperrealista y cinematográfica que la IA arma a medida de lo que dice el bloque, ej. 'argentine pesos bills close up'>", "persona2": "<opcional: si el bloque CRITICA a alguien, el criticado (aparece atrás, chico, con cara de distraído)>", "choque": "<opcional: 'enfrentamiento' si los dos chocan de igual a igual (pantalla partida con grieta)>", "lugar": "<OBLIGATORIO si hay persona, en inglés: el FONDO sobre el que va la persona recortada, que tenga que ver con lo que dice el bloque, ej. 'argentine congress chamber'>", "objeto": "<opcional, en inglés: UN objeto que cuenta la idea del bloque, se arma con IA y va dentro de la escena (ej. 'money counting machine full of dollar bills', 'duffel bag full of dollar bills', 'giant scissors', 'empty shopping cart')>"}},
  {"visual": "clip", "clip": "<el id que figura después de CLIP id= (solo momentos con audio)>", "tramo": "<un tramo (T2) o un rango seguido que suena de corrido (T1-T3)>", "pantalla": "<opcional: 3-6 palabras que resumen lo que dice>"},
  {"visual": "frase", "voz": "...", "pantalla": "<opcional, máx 6 palabras>", "acentos": [], "actuacion": "...", "imagen": {...}},
  {"visual": "dato", "voz": "...", "dato": {"valor": "<la cifra EXACTA, ej. 25,5%>", "label": "<qué es, máx 6 palabras>", "fuente": "<INDEC, BCRA...>"}, "actuacion": "...", "imagen": {...}},
  {"visual": "comparacion", "voz": "...", "comparacion": {"izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."}, "ganador": "izq|der"}, "actuacion": "...", "imagen": {...}},
  {"visual": "titular", "voz": "...", "titular": {"medio": "...", "texto": "<titular textual de la noticia>", "marcar": ["<parte a resaltar>"]}, "actuacion": "...", "imagen": {...}},
  {"visual": "golpe", "voz": "<el remate>", "pantalla": "<máx 5 palabras>", "sello": "<opcional: 1-2 palabras que caen como sello>", "actuacion": "...", "imagen": {...}},
  {"visual": "cierre", "voz": "<la frase final que conecta con el principio y provoca respuesta>", "pantalla": "<máx 8 palabras>", "actuacion": "...", "imagen": {...}}
 ],
 "portada": {"texto": "<MINIATURA: 2 a 5 palabras que obligan a tocar, distintas del gancho hablado; con el apellido del protagonista si suma>", "acento": "<la palabra del texto que va resaltada>",
              "arriba": "<EN INGLÉS, 6 a 14 palabras: el LUGAR u OBJETO concreto del que trata la noticia, para la mitad de arriba, reconocible al instante y a pleno día, bien iluminado y de cerca (ej. 'the rocky coast of the Malvinas Islands on a bright sunny day, close view'); nunca una persona, nunca una vista satelital ni de noche>",
              "tachado": "<EN INGLÉS, 2 a 6 palabras: el OBJETO concreto que el protagonista combate o rechaza, que va tachado con una X roja; tiene que reconocerse solo, en un recuadro chico (ej. 'offshore oil drilling platform'); vacío si no hay>"},
 "caption": "<texto de la publicación: 1-2 líneas con gancho + contexto, sin pedir comentarios>", "hashtags": ["<3 a 5>"],
 "titulo_youtube": "<título de Short, máx 70 caracteres, con nombre propio>"}
LA CITA (bloques clip): la idea del otro va ENTERA y en su orden, nunca recortada a mitad de frase.
- ANTES de que suene, el bloque anterior PRESENTA a quien habla: su nombre (o el programa, si no se sabe), en qué radio o
  programa, y de qué va a hablar. Nadie tiene que preguntarse "¿y este quién es?".
- DEJALO HABLAR: la idea suena entera, en uno o dos pedazos como mucho, cada pedazo de 6 s o más. Para que suene de corrido
  usá un rango ("tramo": "T1-T3"). Como mucho UNA interrupción tuya en el medio, y solo si agrega algo que el audio no tiene
  (el dato que lo contradice, lo que esa persona dijo antes). PROHIBIDO cortarlo cada dos frases o repetir lo que se escuchó.
- Tus palabras habladas: al menos {PPC} por cada segundo de cita. El largo del reel sale de la cita.
IMAGEN: cada imagen muestra lo que se dice en ESE bloque, nunca otra cosa. "persona" es SOLO quien protagoniza lo que se
dice ahí: va con el cuerpo recortado sobre el fondo que pedís en "lugar" (obligatorio). Lo que no es persona ("escena",
"objeto") lo arma la IA hiperrealista y cinematográfica: describilo concreto. Una institución o empresa (PAMI, ANSES, un
supermercado, un banco) nunca se pide por su edificio o su cartel: pedí la escena que le da contexto ("an elderly retiree at
the counter of a public health office" para el PAMI; "supermarket aisle with shelves full of groceries" para el
supermercado). Nunca muestres a alguien al lado de una frase
que no dijo ni de un hecho que no le corresponde (en un clip con voz anónima no va ninguna persona).
- Que el clip salga del programa de un conductor NO quiere decir que hable él: si el material dice "HABLA ALGUIEN NO
  IDENTIFICADO", ni su nombre ni su cara (ni "FEINMANN:" en pantalla). Se presenta como "en <programa>, por <radio>".
- ÉPOCA (dueño, 12/12): cuando un bloque apunta a un gobierno anterior ("el Estado presente", "la década ganada", el
  kirchnerismo, "los K"), la imagen muestra a quienes gobernaban, para que se sepa de qué mandato se habla:
  persona "cristina-kirchner" y persona2 "nestor-kirchner" (2003-2015) o persona "alberto-fernandez" y persona2
  "cristina-kirchner" (2019-2023).
"persona2" solo en 1 o 2 bloques fuertes (gancho, golpe) y solo si ese bloque habla del criticado; nunca en una situación que
no pasó: el chiste lo hacen el gesto y la composición, nunca deformar ni ridiculizar el cuerpo.
"objeto": cuando la escena sola no cuenta la idea, un objeto concreto la cuenta (la plata que se gasta, el recorte, el
aumento). REGLA LEGAL: un objeto que acusa (plata, bolsos, esposas) NUNCA en un bloque con una persona real salvo que la
noticia diga eso mismo de esa persona (causa judicial con su nombre); si no, va en un bloque del LUGAR (el Senado, el
despacho), nunca junto a alguien. Nada de banderas, escudos ni mapas: la IA los dibuja mal.
Bloques: entre 6 y 13 (con cita en varios tramos: 11 + 2 por tramo como máximo). Usá los tipos que sirvan (no hace falta usar todos). Escribí las cifras con números (25,5%), no en letras.
En "voz" no pongas indicaciones entre paréntesis: eso va en "actuacion"."""

FORMATO_GUION_EN = """Write the FULL script for the chosen idea. Return ONLY JSON:
{"formato": "<key>", "estructura": "<id of the proven structure you follow>", "fuente_id": "<M3 | N1 | data>", "noticia": <related news index N or null>,
 "tesis": "<core idea, 1 line>", "argumentos": ["<each argument you use, 1 line>"],
 "datos_usados": ["<each number or fact, exactly as in the material>"], "personas": ["<slug of each real person shown: donald-trump, alexandria-ocasio-cortez...>"],
 "beats": [
  {"visual": "gancho", "voz": "<max 12 words>", "pantalla": "<max 7 words>", "acentos": ["<1-2 on-screen words to highlight>"],
   "etiqueta": "<1-3 word tag: LISTEN TO THIS / THEY SAID IT LIVE / RECEIPTS>", "actuacion": "<delivery: e.g. 'deadpan, disbelief, strong start'>",
   "imagen": {"persona": "<slug of the person to show, or empty>", "escena": "<if no person: what we see, as a hyperrealistic cinematic photo the AI makes to fit what the block says, e.g. 'capitol building at night'>", "persona2": "<optional: if the block CRITICIZES someone, that person (shown behind, small, looking distracted)>", "choque": "<optional: 'enfrentamiento' if both clash as equals (split screen with a crack)>", "lugar": "<REQUIRED if there is a person: the BACKGROUND the cut-out person stands on, matching what the block says, e.g. 'us capitol rotunda'>", "objeto": "<optional: ONE object that tells the block's idea, AI-made and placed inside the scene (e.g. 'stack of hundred dollar bills', 'giant scissors')>"}},
  {"visual": "clip", "clip": "<the id after CLIP id= (only moments with audio)>", "tramo": "<one tramo (T2) or a consecutive range that plays straight through (T1-T3)>", "pantalla": "<optional 3-6 word summary>"},
  {"visual": "frase", "voz": "...", "pantalla": "<optional, max 6 words>", "acentos": [], "actuacion": "...", "imagen": {...}},
  {"visual": "dato", "voz": "...", "dato": {"valor": "<EXACT number>", "label": "<max 6 words>", "fuente": "<source>"}, "actuacion": "...", "imagen": {...}},
  {"visual": "comparacion", "voz": "...", "comparacion": {"izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."}, "ganador": "izq|der"}, "actuacion": "...", "imagen": {...}},
  {"visual": "golpe", "voz": "<the punchline>", "pantalla": "<max 5 words>", "sello": "<optional 1-2 word stamp: ROASTED, YIKES>", "actuacion": "...", "imagen": {...}},
  {"visual": "cierre", "voz": "<final line that loops back to the start and provokes a reply>", "pantalla": "<max 8 words>", "actuacion": "...", "imagen": {...}}
 ],
 "portada": {"texto": "<THUMBNAIL: 2 to 5 words that force a tap, different from the spoken hook; include the protagonist's last name if it helps>", "acento": "<the word to highlight>",
              "arriba": "<6 to 14 words: the concrete PLACE or OBJECT the story is about, for the top half (e.g. 'the US-Mexico border wall at dusk'); never a person>",
              "tachado": "<2 to 6 words: what the protagonist fights or rejects, crossed out with a red X (e.g. 'stack of IRS tax forms'); empty if none>"},
 "caption": "<post text: 1-2 lines, hook + context, never ask for comments>", "hashtags": ["<3 to 5>"],
 "titulo_youtube": "<Shorts title, max 70 chars, with a proper name>"}
THE QUOTE (clip blocks): the other side's idea plays WHOLE and in order, never cut mid-sentence.
- BEFORE it plays, the previous block INTRODUCES the speaker: their name (or the show, if unknown), which show or station,
  and what they are about to talk about. Nobody should wonder "who is this guy?".
- LET THEM TALK: the idea plays whole, in one or two pieces at most, each 6 s or longer. To play it straight through use a
  range ("tramo": "T1-T3"). At most ONE interruption of yours in the middle, and only if it adds something the audio lacks.
  NEVER cut it every two sentences or repeat what was just heard.
- Your spoken words: at least {PPC} per second of quote. The reel's length follows the quote.
IMAGE: every image shows what is said in THAT block, never anything else. "persona" is ONLY whoever is the subject of what
is said there: shown as a body cut-out on the background you ask for in "lugar" (required). What is not a person ("escena",
"objeto") is made by the AI, hyperrealistic and cinematic: describe it concretely. An institution or company (an agency, a
supermarket, a bank) is never requested by its building or sign: ask for the scene that gives it context ("an elderly retiree
at the counter of a public office"; "supermarket aisle with shelves full of groceries"). Never show someone next to a line they did
not say or a fact that is not theirs (an anonymous voice clip shows no person).
"persona2" only in 1 or 2 strong blocks (hook, punch) and only if that block is about that person; never in a situation that
did not happen: the joke is the expression and the composition, never distorting or mocking anyone's body.
"objeto": when the scene alone doesn't tell the idea, a concrete object does. LEGAL RULE: an object that accuses (cash, bags,
handcuffs) NEVER in a block with a real person unless the story says exactly that about that person; otherwise it goes in a
block about the PLACE, never next to someone. No flags, emblems or maps: the AI draws them wrong.
Between 6 and 13 blocks (with a multi-tramo quote: at most 11 + 2 per tramo). Use the types that help (no need to use all). Write numbers as digits. No stage directions in "voz": those go in "actuacion"."""


# 11/12 (dueño): la idea del que habla NO se corta por tiempo. El guion se arma alrededor de lo que dure la cita: por cada
# segundo de cita van al menos 4 palabras propias (~1,3 s de contexto, opinión y remate), así lo propio siempre es la
# mayor parte del reel (~57 %) y la cita queda como material comentado, que es lo que las redes piden para monetizar.
PALABRAS_POR_SEG_CITA = 4      # 10/12 (dueño): con 9 la cita quedaba cortita y en minoría; hay que dejarla hablar
CITA_MAX_S = 60.0              # antes 25: más de 60 s ya no es una idea sino un monólogo


def _cita_s(beats, mats):
    """Segundos de cita que suenan en el guion (suma de los tramos usados; un rango suma todos sus tramos)."""
    from vl.clips import rango_tramos
    por_id = {m.get("clip"): m for m in (mats.get("momentos") or []) if m.get("clip")}
    total = 0.0
    for b in beats:
        if b.get("visual") == "clip":
            m = por_id.get(b.get("clip")) or {}
            r = rango_tramos(b.get("tramo"))
            dentro = [x for x in (m.get("tramos") or []) if r and r[0] <= int(x["n"]) <= r[1]]
            total += sum(float(x["dur"]) for x in dentro) if dentro else float(m.get("dur") or 10)
    return total


PEDAZO_MIN_S = 6.0      # cada vez que suena la cita, al menos esto (10/12: "Suponete, la maniobra era así" duró 2,8 s)


def verificar_cita(beats, mats, en=False):
    """10/12 (dueño): antes de que suene se presenta a quien habla; la idea suena entera, en uno o dos pedazos de 6 s o
    más (un rango "T1-T3" suena de corrido), con como mucho una interrupción en el medio."""
    from vl.clips import rango_tramos
    from .visual import _nombrada
    pr = []
    por_id = {m.get("clip"): m for m in (mats.get("momentos") or []) if m.get("clip")}
    usados, presentado, medios_ya = {}, set(), set()
    for j, b in enumerate(beats):
        if b.get("visual") != "clip":
            continue
        m = por_id.get(b.get("clip")) or {}
        trs = m.get("tramos") or []
        if not trs:
            continue                                  # clip sin tramos (sin tiempos de palabras): corte clásico
        r = rango_tramos(b.get("tramo"))
        if not r or not all(any(int(x["n"]) == n for x in trs) for n in range(r[0], r[1] + 1)):
            pr.append(("clip block %d: \"tramo\" must be an existing tramo (T2) or range (T1-T3)" if en else
                       "bloque clip %d: \"tramo\" tiene que ser un tramo que exista (T2) o un rango (T1-T3)") % (j + 1))
            continue
        b["tramo"] = "%d-%d" % r if r[1] > r[0] else r[0]
        usados.setdefault(b["clip"], []).append(r)
        if j > 0 and beats[j - 1].get("visual") == "clip":
            if mats.get("_formato_idea") == "domadas":
                pr.append("two shutdowns in a row: put a block of yours between them" if en else
                          "dos domadas pegadas: entre una y otra va un bloque tuyo que sume algo")
            else:
                pr.append("two clip blocks in a row: join them in one range (T1-T3)" if en else
                          "dos bloques clip seguidos: juntalos en un solo rango (T1-T3), que suena de corrido")
        dur = sum(float(x["dur"]) for x in trs if r[0] <= int(x["n"]) <= r[1])
        total = sum(float(x["dur"]) for x in trs)
        if dur < min(PEDAZO_MIN_S, total) - 0.3:
            pr.append(("clip block %d plays only %.1f s: let it talk, use a range of at least %.0f s" if en else
                       "el bloque clip %d suena solo %.1f s: dejalo hablar, usá un rango de %.0f s o más") % (j + 1, dur, PEDAZO_MIN_S))
        if b["clip"] not in presentado:
            presentado.add(b["clip"])
            previo = beats[j - 1] if j > 0 else {}
            quien = (m.get("quien") or "").strip()
            medio = (m.get("medio") or "").split(",")[-1].strip()
            ref = quien if len(quien.split()) >= 2 else medio
            # en un compilado, si las domadas son del mismo canal, el canal se nombra una vez (no antes de cada una)
            ya = ref == medio and medio in medios_ya
            if medio:
                medios_ya.add(medio)
            if ref and not ya and not (_nombrada(ref, previo) or (medio and _nombrada(medio, previo))):
                pr.append(("before the quote, introduce who speaks: say %s (and the show) in the block right before it" if en else
                           "antes de la cita presentá a quien habla: nombrá a %s (y el programa) en el bloque justo anterior") % ref)
    for k, rs in usados.items():
        if len(rs) > 2:
            pr.append(("clip %s is cut into %d pieces: at most 2 (one interruption)" if en else
                       "el clip %s está cortado en %d pedazos: como mucho 2 (una sola interrupción)") % (k, len(rs)))
        if any(b[0] != a[1] + 1 for a, b in zip(rs, rs[1:])):
            pr.append(("the tramos of %s must be consecutive and in order" if en else
                       "los tramos de %s tienen que ser consecutivos y en orden") % k)
    S = _cita_s(beats, mats)
    if mats.get("_formato_idea") == "domadas":
        pr += _verificar_compilado(usados, por_id, S, en)
    elif S > CITA_MAX_S + 1:
        pr.append(("the quote plays %.0f s: max %.0f s; use a shorter complete idea (consecutive tramos)" if en else
                   "la cita suena %.0f s: como mucho %.0f s; usá una idea completa más corta (tramos consecutivos)") % (S, CITA_MAX_S))
    habladas = sum(len((b.get("voz") or "").split()) for b in beats if b.get("visual") != "clip")
    if S and habladas < PALABRAS_POR_SEG_CITA * S * 0.9:
        falta = int(PALABRAS_POR_SEG_CITA * S) - habladas
        pr.append(("the quote plays %.0f s and you only have %d spoken words: you need at least %d (add %d words of context, "
                   "facts and punchlines in your blocks)" if en else
                   "la cita suena %.0f s y tenés solo %d palabras habladas: hacen falta al menos %d (agregá %d palabras de "
                   "contexto, datos y remates en tus bloques)") % (S, habladas, int(PALABRAS_POR_SEG_CITA * S), falta))
    return pr


def _verificar_compilado(usados, por_id, S, en=False):
    """El compilado de domadas: de 2 a 4 domadas distintas, cada una suena una sola vez y entera, y entre todas no se pasan
    de DOMADAS_CITA_MAX_S. (Que no vayan dos pegadas ya lo exige verificar_cita: "dos bloques clip seguidos".)"""
    pr = []
    if not (DOMADAS_MIN <= len(usados) <= DOMADAS_MAX):
        pr.append(("a shutdown compilation needs %d to %d different clips (it has %d)" if en else
                   "el compilado de domadas lleva de %d a %d clips distintos (tiene %d)") % (DOMADAS_MIN, DOMADAS_MAX, len(usados)))
    for k, rs in usados.items():
        if not _es_domada(por_id.get(k)):
            pr.append(("clip %s is not a shutdown: the compilation only uses clips marked as shutdowns" if en else
                       "el clip %s no es una domada: el compilado solo usa fragmentos marcados como domada") % k)
        if len(rs) > 1:
            pr.append(("in the compilation each shutdown plays once, whole (clip %s is cut)" if en else
                       "en el compilado cada domada suena una sola vez y entera (el clip %s está cortado)") % k)
    if S > DOMADAS_CITA_MAX_S + 1:
        pr.append(("the shutdowns play %.0f s in total: max %.0f s; drop one or use shorter ranges" if en else
                   "las domadas suenan %.0f s en total: como mucho %.0f s; sacá una o usá rangos más cortos") % (S, DOMADAS_CITA_MAX_S))
    return pr


def _plan_compilado(mats, ids, en=False):
    """Tabla del compilado: cuánto suena cada domada entera y cuántas palabras propias pide el total."""
    por_id = {m.get("clip"): m for m in (mats.get("momentos") or []) if m.get("clip")}
    filas, total = [], 0.0
    for n, k in enumerate(ids[:DOMADAS_MAX]):
        m = por_id.get(k) or {}
        trs = m.get("tramos") or []
        d = _dur_momento(m)
        total += d
        rango = ("T1-T%d" % len(trs)) if len(trs) > 1 else "T1"
        filas.append(("- shutdown %d: clip %s, \"tramo\": \"%s\" (%.0f s, plays whole) · %s" if en else
                      "- domada %d: clip %s, \"tramo\": \"%s\" (%.0f s, suena entera) · %s")
                     % (n + 1, k, rango, d, (m.get("medio") or "").split(",")[0]))
    pal = int(PALABRAS_POR_SEG_CITA * min(total, DOMADAS_CITA_MAX_S))
    if en:
        return ("COMPILATION PLAN (%d shutdowns, %.0f s of quotes in total → at least %d words of yours):\n%s\n"
                "Shape: hook (max 12 words) → block that says which outlet and what the reporter was fishing for → shutdown 1 → "
                "YOUR block (a fact or a jab that adds something) → shutdown 2 → ... → the BEST one last → short closing punchline. "
                "Never two clip blocks in a row. If they are all from the same outlet, name it once at the start."
                % (len(filas), total, pal, "\n".join(filas)))
    return ("PLAN DEL COMPILADO (%d domadas, %.0f s de citas en total → al menos %d palabras tuyas):\n%s\n"
            "Forma: gancho (máx 12 palabras) → bloque que dice qué canal era y qué buscaba el notero → domada 1 → bloque TUYO "
            "(un dato o una chicana que sume) → domada 2 → ... → la MEJOR al final → remate corto. Nunca dos bloques clip "
            "seguidos. Si son todas del mismo canal, nombralo una vez al principio."
            % (len(filas), total, pal, "\n".join(filas)))


def _plan_cita(mats, idea, en=False):
    """Números concretos para la cita elegida: cuántas palabras propias exige cada rango de tramos y una estructura
    que llega solo. Los modelos no calculan bien '9 por segundo'; con la tabla delante, sí cumplen."""
    if len(_clips_de(idea)) > 1:
        return _plan_compilado(mats, _clips_de(idea), en)
    m = next((m for m in (mats.get("momentos") or []) if m.get("clip") and m.get("clip") == str(idea.get("clip") or "").strip()), None)
    trs = (m or {}).get("tramos") or []
    if not trs:
        return ""
    filas, acu = [], 0.0
    for i, x in enumerate(trs):
        acu += float(x["dur"])
        if acu > CITA_MAX_S + 1:
            break
        filas.append(("- T1%s (%.0f s of quote): at least %d words of yours" if en else
                      "- T1%s (%.0f s de cita): al menos %d palabras tuyas")
                     % ("" if i == 0 else "-T%d" % (i + 1), acu, int(PALABRAS_POR_SEG_CITA * acu)))
    quien = (m.get("quien") or "").strip() or (m.get("medio") or "")
    if en:
        return ("QUOTE PLAN for clip %s (speaker: %s):\n%s\n"
                "Shape: hook (max 12 words) → context block 25-40 words that INTRODUCES the speaker (name, show) and what they "
                "will say → the quote as ONE range that plays straight through (e.g. \"tramo\": \"T1-T3\"), or two ranges with "
                "ONE block of yours in between → punch block 25-35 words → close 15-25 words."
                % (m["clip"], quien, "\n".join(filas)))
    return ("PLAN DE LA CITA del clip %s (habla: %s):\n%s\n"
            "Forma: gancho (máx 12 palabras) → bloque de contexto de 25 a 40 palabras que PRESENTA a quien habla (nombre, "
            "programa) y de qué va a hablar → la cita en UN rango que suena de corrido (ej. \"tramo\": \"T1-T3\"), o en dos "
            "rangos con UN bloque tuyo en el medio → golpe de 25 a 35 palabras → cierre de 15 a 25 palabras."
            % (m["clip"], quien, "\n".join(filas)))


# 11/12 (dueño): DÓNDE VA EL CLIP (la cita de radio/TV) rota de reel en reel y el sistema aprende cuál rinde más
# (grupo "pos_clip" del aprendizaje: arranque / medio / cierre). Con las mediciones se saca la norma.
POS_CLIP = {
    "arranque": "DÓNDE VA LA CITA: ARRANQUE. El clip suena en el bloque 1 o 2: la voz del otro ES el gancho (lo primero que se "
                "escucha); tu voz entra después para rebatir y rematar.",
    "medio": "DÓNDE VA LA CITA: MEDIO. Primero tu gancho y el contexto (2 o 3 bloques), el clip suena en el medio del reel y "
             "después viene tu golpe.",
    "cierre": "DÓNDE VA LA CITA: CIERRE. Armá la tensión con tu voz (lo que vas a mostrar, por qué importa) y el clip suena en el "
              "último tercio como prueba final; después de la cita, solo el remate corto.",
}
POS_CLIP_EN = {
    "arranque": "WHERE THE QUOTE GOES: OPENING. The clip plays in block 1 or 2: the other side's voice IS the hook; your voice "
                "comes after to rebut and finish.",
    "medio": "WHERE THE QUOTE GOES: MIDDLE. Your hook and context first (2 or 3 blocks), the clip plays mid-reel, then your punch.",
    "cierre": "WHERE THE QUOTE GOES: CLOSING. Build tension with your voice (what you'll show, why it matters) and the clip plays in "
              "the last third as the final proof; after it, only a short closer.",
}


def pos_clip_real(g):
    """Dónde quedó de verdad el clip en el guion aprobado (se aprende de lo que salió, no de lo que se pidió)."""
    bs = g.get("beats") or []
    i = next((n for n, b in enumerate(bs) if b.get("visual") == "clip"), None)
    if i is None or len(bs) < 3:
        return ""
    f = i / float(len(bs) - 1)
    return "arranque" if f <= 0.25 else ("medio" if f <= 0.62 else "cierre")


# 13/12 (dueño: "si tiene demasiadas órdenes y se confunde, dividilo"): el ÁNGULO se decide ANTES de escribir, por un agente
# que hace solo eso. El guionista recibe una orden cerrada (a quién le pegamos, con qué hecho, con qué chicana) en vez de
# tener que deducirla entre cien reglas, y el editor de postura controla que el guion cumpla ESE contrato.
ESTRATEGA = {
    "en": ("You are the political strategist of %(n)s. OUR SIDE: %(pub)s RIVALS: %(riv)s\n"
           "Before anyone writes, decide the ANGLE of this reel idea. You only decide; you do not write the script.\n"
           "- 'blanco': WHO we hit (a rival, or someone attacking our side). Never our own side, never a neutral bystander.\n"
           "- 'hecho': the ONE verified fact from the material below that exposes them (copy it exactly; never invent).\n"
           "- 'chicana': the jab, one line, max 15 words, built on that fact (irony or promise-vs-reality contrast, no insults or internet slang).\n"
           "- 'tesis': our stance in one sentence.\n"
           "- 'disparo_propios': what makes OUR audience feel vindicated (\"we were right\") and eager to share it (1 line).\n"
           "- 'disparo_rivales': the exact contradiction or claim that forces the RIVAL audience to jump in and argue (1 line).\n"
           "- 'dilema_cierre': a sharp either-or or trap question for the end that forces viewers to pick a side, without asking for "
           "comments or likes (max 12 words).\n"
           "- 'neutral_si': the specific neutral version the writer must avoid for THIS story (1 line).\n"
           "If the material offers no honest way to hit a rival (e.g. the story only hurts our side and no fact flips it), set "
           "\"viable\": false. Return ONLY JSON: {\"viable\": true|false, \"blanco\": \"\", \"hecho\": \"\", "
           "\"chicana\": \"\", \"tesis\": \"\", \"disparo_propios\": \"\", \"disparo_rivales\": \"\", \"dilema_cierre\": \"\", "
           "\"neutral_si\": \"\", \"motivo\": \"<if not viable>\"}\n\n"
           "%(aprendido)s\n\nIDEA:\n%(idea)s\n\nMATERIAL OF THIS IDEA:\n%(mat)s"),
    "es": ("Sos el estratega político de %(n)s. NUESTRO LADO: %(pub)s RIVALES: %(riv)s\n"
           "Antes de que nadie escriba, decidí el ÁNGULO de esta idea de reel. Solo decidís; no escribís el guion.\n"
           "- 'blanco': A QUIÉN le pegamos (un rival, o alguien que ataca a los nuestros). Nunca a los nuestros ni a alguien neutral.\n"
           "- 'hecho': el ÚNICO hecho verificado del material de abajo que lo deja expuesto (copialo tal cual; nunca inventes).\n"
           "- 'chicana': el golpe, una línea, máximo 15 palabras, armado sobre ese hecho (ironía o contraste promesa vs. realidad, sin "
           "insultos ni jerga de internet).\n"
           "- 'tesis': nuestra postura en una oración.\n"
           "- 'disparo_propios': qué hace que NUESTRO público sienta \"teníamos razón\" y ganas de mandárselo a alguien (1 línea).\n"
           "- 'disparo_rivales': qué contradicción o afirmación exacta va a hacer saltar al RIVAL a contestar en los comentarios (1 línea).\n"
           "- 'dilema_cierre': una disyuntiva o pregunta trampa para el final que obligue a elegir bando, sin pedir comentarios ni likes "
           "(máx 12 palabras).\n"
           "- 'neutral_si': la versión neutral concreta que el guionista tiene que evitar en ESTA historia (1 línea).\n"
           "Si el material no da una forma honesta de pegarle a un rival (por ejemplo, la noticia solo perjudica a los nuestros y "
           "ningún hecho la da vuelta), poné \"viable\": false. Devolvé SOLO JSON: {\"viable\": true|false, \"blanco\": \"\", "
           "\"hecho\": \"\", \"chicana\": \"\", \"tesis\": \"\", \"disparo_propios\": \"\", \"disparo_rivales\": \"\", "
           "\"dilema_cierre\": \"\", \"neutral_si\": \"\", \"motivo\": \"<si no es viable>\"}\n\n"
           "%(aprendido)s\n\nIDEA:\n%(idea)s\n\nMATERIAL DE ESTA IDEA:\n%(mat)s"),
}


def _material_de_idea(mats, idea):
    """Solo lo que usa la idea: sus datos, el clip que eligió y la noticia (el estratega no necesita todo el material)."""
    partes = ["- " + str(d) for d in (idea.get("datos") or [])[:8]]
    cl = str(idea.get("clip") or "").strip()
    for m in mats.get("momentos") or []:
        if cl and cl in (m.get("clip"), m.get("_clip_audio")):
            partes.append("CLIP (%s): %s" % (m.get("quien") or m.get("fuente") or "", str(m.get("texto") or "")[:1500]))
            break
    f = str(idea.get("fuente") or "")
    mm = re.match(r"N(\d+)", f)
    if mm and mats.get("noticias"):
        k = int(mm.group(1)) - 1
        if 0 <= k < len(mats["noticias"]):
            n = mats["noticias"][k]
            partes.append("NOTICIA: %s · %s" % (n.get("titulo", ""), str(n.get("resumen") or "")[:600]))
    return "\n".join(partes) or "-"


def _estratega(c, p, mats, idea):
    """El contrato de ángulo de la idea (dict), o None si la IA no respondió (se escribe igual, como antes)."""
    en = p["idioma"] == "en"
    pr = ESTRATEGA["en" if en else "es"] % {"n": p["nombre"], "pub": p["publico"], "riv": p["rival"],
                                             "idea": json.dumps(idea, ensure_ascii=False)[:3000], "mat": _material_de_idea(mats, idea),
                                             "aprendido": mats.get("_angulos") or ""}
    try:
        r = ia.json_(c, pr, tipo="rapido", temperatura=0.4)
        r = r[0] if isinstance(r, tuple) else r
    except Exception as e:
        log("Estratega no disponible (%s): el guion se escribe sin contrato de ángulo" % str(e)[:100])
        return None
    return r if isinstance(r, dict) else None


def _contrato_txt(k, en):
    if not k:
        return ""
    if en:
        return ("ANGLE ALREADY DECIDED BY THE STRATEGIST (non-negotiable; the whole script serves this):\n"
                "- We hit: %s\n- With this verified fact: %s\n- The jab: %s\n- Our stance: %s\n- Do NOT write the neutral version: %s"
                % (k.get("blanco"), k.get("hecho"), k.get("chicana"), k.get("tesis"), k.get("neutral_si"))
                + ("\n- Our audience must feel: %s" % k["disparo_propios"] if k.get("disparo_propios") else "")
                + ("\n- The rival audience must want to reply to: %s" % k["disparo_rivales"] if k.get("disparo_rivales") else "")
                + ("\n- Possible close (a dilemma; or end on the punchline if it hits harder): %s" % k["dilema_cierre"] if k.get("dilema_cierre") else ""))
    return ("ÁNGULO YA DECIDIDO POR EL ESTRATEGA (innegociable; todo el guion sirve a esto):\n"
            "- Le pegamos a: %s\n- Con este hecho verificado: %s\n- La chicana: %s\n- Nuestra postura: %s\n- NO escribas la versión neutral: %s"
            % (k.get("blanco"), k.get("hecho"), k.get("chicana"), k.get("tesis"), k.get("neutral_si"))
            + ("\n- Los nuestros tienen que sentir: %s" % k["disparo_propios"] if k.get("disparo_propios") else "")
            + ("\n- Al rival lo tiene que hacer saltar: %s" % k["disparo_rivales"] if k.get("disparo_rivales") else "")
            + ("\n- Cierre posible (una disyuntiva; o el remate, si pega más): %s" % k["dilema_cierre"] if k.get("dilema_cierre") else ""))


# 13/12 (dueño: "esa estrategia aplicala al resto, por ejemplo a las imágenes"): la imagen de cada bloque la decide un
# DIRECTOR DE ARTE sobre el guion ya aprobado, sabiendo qué puede y qué no puede la IA de imágenes. Antes la elegía el
# guionista entre cien reglas y la verificación descartaba muchas (muestra de Massie: 7 imágenes descartadas, ~10 minutos).
DIRECTOR = {
    "en": ("You are the art director of %(n)s, a partisan short-video channel. The script below is approved. Decide the IMAGE of "
           "each non-clip block so the viewer feels the jab. The angle: we hit %(blanco)s · %(chicana)s.\n"
           "RULES (the image tools only manage this):\n"
           "- The HOOK block (index 0) shows the face of the person it talks about: 'persona' = their slug (lowercase-hyphen full "
           "name, e.g. 'gavin-newsom'), plus 'lugar'.\n"
           "- A block that names a real person: 'persona' = that slug, 'lugar' = a background WITHOUT people (e.g. 'us senate chamber "
           "empty'). If it criticizes someone else, 'persona2' = the criticized one.\n"
           "- A block without a person: 'escena' = ONE concrete photographable thing, hyperrealistic, with NO people, NO faces, NO flags, "
           "NO maps, NO text/letters/signs, NO logos (the image AI draws those wrong and the check rejects them). Best: a physical "
           "metaphor of the jab (e.g. 'empty gas pump nozzle on dry asphalt'), and 'objeto' = that one object.\n"
           "- Never abstract or 'concept art'. Never a generic 'politicians debating'. Each image shows what THAT block says.\n"
           "Return ONLY JSON: {\"imagenes\": [{\"i\": <block index>, \"imagen\": {\"persona\": \"\", \"persona2\": \"\", "
           "\"lugar\": \"\", \"escena\": \"\", \"objeto\": \"\"}}]}\n\nBLOCKS:\n%(bloques)s"),
    "es": ("Sos el director de arte de %(n)s, un canal partidario de video corto. El guion de abajo ya está aprobado. Decidí la "
           "IMAGEN de cada bloque que no es clip para que se sienta la chicana. El ángulo: le pegamos a %(blanco)s · %(chicana)s.\n"
           "REGLAS (es lo único que las herramientas de imagen hacen bien):\n"
           "- El GANCHO (bloque 0) muestra la cara de la persona de la que habla: 'persona' = su slug (nombre completo en minúsculas "
           "con guiones, ej. 'axel-kicillof'), y 'lugar'.\n"
           "- Un bloque que nombra a una persona real: 'persona' = ese slug, 'lugar' = un fondo SIN gente (en inglés, ej. 'argentine "
           "congress chamber empty'). Si critica a otro, 'persona2' = el criticado.\n"
           "- Un bloque sin persona: 'escena' (en inglés) = UNA cosa concreta y fotografiable, hiperrealista, SIN gente, SIN caras, SIN "
           "banderas, SIN mapas, SIN textos ni carteles, SIN logos (la IA de imágenes los dibuja mal y la verificación los rechaza). "
           "Lo mejor: una metáfora física de la chicana (ej. 'empty shopping cart in a supermarket aisle'), y 'objeto' = ese objeto.\n"
           "- Nunca abstracto ni 'arte conceptual'. Nunca 'políticos debatiendo' genérico. Cada imagen muestra lo que dice ESE bloque.\n"
           "Devolvé SOLO JSON: {\"imagenes\": [{\"i\": <índice del bloque>, \"imagen\": {\"persona\": \"\", \"persona2\": \"\", "
           "\"lugar\": \"\", \"escena\": \"\", \"objeto\": \"\"}}]}\n\nBLOQUES:\n%(bloques)s"),
}


def direccion_de_arte(c, p, g, contrato=None):
    """Reemplaza la imagen de cada bloque (no clip) por la del director de arte. Si la IA no responde, quedan las del guionista."""
    en = p["idioma"] == "en"
    beats = g.get("beats") or []
    bloques = "\n".join("[%d] (%s) %s" % (i, b.get("visual"), b.get("voz") or "") for i, b in enumerate(beats) if b.get("visual") != "clip")
    k = contrato or {}
    try:
        r = ia.json_(c, DIRECTOR["en" if en else "es"] % {"n": p["nombre"], "blanco": k.get("blanco") or "-",
                                                          "chicana": k.get("chicana") or "-", "bloques": bloques}, tipo="rapido", temperatura=0.5)
        r = r[0] if isinstance(r, tuple) else r
    except Exception as e:
        log("Director de arte no disponible (%s): quedan las imágenes del guionista" % str(e)[:100])
        return 0
    n = 0
    for x in (r.get("imagenes") if isinstance(r, dict) else None) or []:
        try:
            i = int(x.get("i"))
        except (TypeError, ValueError, AttributeError):
            continue
        im = x.get("imagen")
        if not (0 <= i < len(beats)) or beats[i].get("visual") == "clip" or not isinstance(im, dict):
            continue
        nueva = {kk: str(v).strip() for kk, v in im.items() if kk in ("persona", "persona2", "lugar", "escena", "objeto", "choque") and str(v or "").strip()}
        if not (nueva.get("persona") or nueva.get("escena")):
            continue
        if nueva.get("persona") and not nueva.get("lugar"):
            nueva["lugar"] = ((beats[i].get("imagen") or {}).get("lugar") or "")
        viejo = beats[i].get("imagen") if isinstance(beats[i].get("imagen"), dict) else {}
        if viejo.get("choque") and "choque" not in nueva:
            nueva["choque"] = viejo["choque"]
        beats[i]["imagen"] = nueva
        n += 1
    if n:
        log("🎨 Dirección de arte: %d bloques con imagen decidida sobre el ángulo" % n)
    return n


def _escribir(c, p, mats, idea, jefe, adn, mem, dur, problemas=None, previo=None, contrato=None):
    en = p["idioma"] == "en"
    lo, hi = dur
    ct = _contrato_txt(contrato, en)
    txt = ([ct, ""] if ct else []) + [RETENCION_EN if en else RETENCION_ES, ""]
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
    txt += ["", ("LENGTH: between %d and %d spoken words in total (without counting the clips). IF YOU USE A CLIP, the length follows "
                 "the quote instead: at least %d of your words per second of the tramos you use (e.g. tramos totaling 12 s → 48+ words)." if en else
                 "LARGO: entre %d y %d palabras habladas en total (sin contar los clips). SI USÁS UN CLIP, el largo lo manda la cita: "
                 "al menos %d palabras tuyas por cada segundo de los tramos que uses (ej. tramos que suman 12 s → 48 palabras o más).")
            % (lo, hi, PALABRAS_POR_SEG_CITA)]
    plan = _plan_cita(mats, idea, en)
    if plan:
        txt += ["", plan]
        pos = mats.get("_pos_clip")
        if pos in POS_CLIP:
            txt += ["", (POS_CLIP_EN if en else POS_CLIP)[pos]]
    if ct:     # se repite al final: lo último que lee el guionista antes de escribir es el ángulo
        txt += ["", ct]
    txt += ["",
            (FORMATO_GUION_EN if en else FORMATO_GUION_ES).replace("{PPC}", str(PALABRAS_POR_SEG_CITA))]
    if problemas:
        txt += ["", ("YOUR PREVIOUS SCRIPT WAS REJECTED. Fix this and return the full JSON:" if en else
                     "TU GUION ANTERIOR FUE RECHAZADO. Corregí esto y devolvé el JSON completo:")] + ["- " + x for x in problemas]
        txt += [("Previous script:" if en else "Guion anterior:"), json.dumps(previo, ensure_ascii=False)[:5000]]
    return ia.json_(c, "\n".join(txt), sistema=_sistema(p, c), tipo="texto",
                    temperatura=0.85 if not problemas else 0.6)


# ---------------------------------------------------------------------------
# VERIFICADOR
# ---------------------------------------------------------------------------
_NUM = re.compile(r"(?<![\w])(\d{1,3}(?:[.,]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)\s*(%|por ciento|percent)?")


# 13/12 (muestra de Vara perdida): "AM 750", "Radio 10", "G20", "F-35", "Covid-19" son NOMBRES, no cifras: el verificador
# los tomaba como números inventados ("el número 750 no está en el material") y como "demasiadas cifras habladas".
_NOMBRE_CON_NUM = re.compile(r"\b(?:AM|FM|Radio|Canal|Channel|Cadena|Fox|TV|C|G|F|B|Agenda|Covid|COVID|Air Force|Título|Title|"
                             r"Artículo|Article|Ley|Bill|Prop|Proposition|Section|Sección)[\s-]?\d+(?:[.,]\d+)*\b")


def _nums(t):
    out = set()
    t = _NOMBRE_CON_NUM.sub(" ", t or "")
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
    partes += list(mats.get("datos_respuesta") or [])      # hechos con fuente web que contestan al rival (fx/rebatir.py)
    partes += list(mats.get("datos_aire") or []) + list(mats.get("dichos_antes") or [])      # datos dichos al aire (ya filtrados: sus cifras están en lo escuchado)
    cat = clips.catalogo()
    for b in g.get("beats", []):
        if b.get("visual") == "clip" and b.get("clip") in cat:
            partes.append(cat[b["clip"]].get("texto", ""))
    return partes


_FLOJOS_ES = (r"\bte (muestra|mostr[oó]|cuenta|cont[oó]|explica|explic[oó])\b",
              r"\b(expone|expuso|explica|explic[oó]|destap[oó]|revela|revel[oó]|mand[oó] al frente)\b",
              r"\b(cont[oó]|mostr[oó]) c[oó]mo\b",
              r"^\s*mir[aá]\b", r"\bte dejo (los|el|la)\b", r"\b(los )?(datos|n[uú]meros) reales\b",
              r"\bla realidad (los|lo|la) aplast[oó]\b", r"\b(la|lo|los) destruyeron\b", r"^\s*te mintieron\b")
_FLOJOS_EN = (r"\b(shows|showed|tells|told) you\b", r"\b(exposes|exposed|explains|explained|reveals|revealed)\b", r"^\s*look at\b", r"\bhere (are|is) the\b",
              r"\bthe real (numbers|data)\b", r"\bgot destroyed\b", r"^\s*they lied to you\b")


def _gancho_flojo(texto, en=False):
    """La muletilla que hace flojo al gancho (la primera que aparece), o "" si no tiene ninguna.
    10/12: "Jonatan Viale te muestra cómo un solo senador mete 27 asesores" arrancaba por el periodista afín y no
    por el escándalo; "te dejo los números reales" o "la realidad los aplastó" no prometen nada concreto."""
    t = (texto or "").strip().lower()
    for pat in (_FLOJOS_EN if en else _FLOJOS_ES):
        m = re.search(pat, t)
        if m:
            return m.group(0).strip()
    return ""


def _nombrar_en_gancho(g0, en=False):
    """11/12: el gancho muestra una cara pero no dice su apellido → en vez de tirar el guion entero (la muestra del 11/12
    perdió 4 guiones seguidos por esto y no salió reel), se agrega el apellido al texto en pantalla: «MILEI: ...»."""
    from .visual import _nombrada
    p0 = ((g0.get("imagen") or {}).get("persona") or "").strip()
    if not p0 or _nombrada(p0, g0) or \
            re.search(r"(^|-)(conductor|conductora|periodista|presentador|locutor|panelista|columnista|oyente|host|anchor|radio|programa)(-|$)", p0):
        return
    from .visual import _partes_nombre
    partes = _partes_nombre(p0)
    if not partes:
        return
    # 13/12 (muestra de Roasted: «BIDEN: VANCE: THEY CALLED IT…»): si el texto ya arrancaba con otro «APELLIDO:», se reemplaza
    # ese nombre (la imagen cambió de persona), nunca se apilan dos
    sin_prefijo = re.sub(r"^\s*[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ .'-]{1,24}:\s*", "", str(g0.get("pantalla") or ""))
    pal = sin_prefijo.split()[:6]
    g0["pantalla"] = (partes[-1].upper() + (": " + " ".join(pal) if pal else "")).strip()
    log("Gancho: muestra a %s y no lo nombraba → en pantalla «%s»" % (p0, g0["pantalla"]))


# 11/12 (dueño: "le falta chicana, es muy tibio, no es un canal informativo"): el texto de agencia se detecta y se devuelve
# para reescribir (mismo criterio que en las placas). Solo en castellano.
TIBIO_ES = (r"\bseg[uú]n (reportes|informes|fuentes|medios|la prensa|infobae|clar[ií]n|la naci[oó]n|el destape|p[aá]gina ?12|tn|perfil)",
            r"\b(infobae|clar[ií]n|el destape|p[aá]gina ?12|perfil|tn|la naci[oó]n) (inform[oó]|report[oó]|inform(aron|an)|public[oó])",
            r"\breportes? de prensa\b", r"\bgenera (debate|pol[eé]mica|posturas)\b", r"\bqu[eé] impacto (tendr[aá]|tiene|tienen|podr[ií]a)",
            r"\bdiversas opiniones\b", r"\bse(ñ|n)alan que\b", r"\bse pronunci[oó] (sobre|tras)\b", r"\brepudi[oó] (los hechos|lo ocurrido)\b")

# 13/12: lo mismo en inglés (la 2ª muestra de Roasted salió "neutral": "sparks debate", "critics argue… supporters maintain").
TIBIO_EN = (r"\b(continues? to |)sparks? (debate|controversy|discussion)", r"\breflect(s|ing) (the |)broader debates?",
            r"\bcritics (argue|say|claim)\b.*\bsupporters (argue|say|maintain|claim)", r"\bsupporters (argue|maintain|say)\b",
            r"\bdivided (viewpoints|opinions)\b", r"\bcontrasting (approaches|views)\b", r"\bongoing (dialogue|debate|discussion)\b",
            r"\baccording to (reports|sources|media)\b", r"\breiterated (her|his|their) position\b", r"\bhighlighting (the |)ongoing\b",
            r"\bboth sides\b", r"\bremains to be seen\b", r"\bmixed reactions\b")


def _tibio(g, en=False):
    beats = (g.get("beats") or []) if en else (g.get("beats") or [])[:4]
    todo = norm(" ".join(str(b.get("voz") or "") + " " + str(b.get("pantalla") or "") for b in beats) +
                (" " + str(g.get("caption") or "") if en else ""))
    for pat in (TIBIO_EN if en else TIBIO_ES):
        m = re.search(norm(pat), todo)
        if m:
            if en:
                return ("Wire-service tone ('%s'): we are a PARTISAN channel, not a news outlet. Take a side against the Democrats/"
                        "the left with a jab: flip what they said with irony or a fact that contradicts it, so they react. "
                        "Never 'both sides', never 'critics argue / supporters maintain'." % m.group(0))
            return ("Tono de agencia ('%s'): somos un canal PARTIDARIO, no informativo. Tomá partido con chicana: dalo vuelta "
                    "con ironía o con un dato que lo contradiga, para que el opositor reaccione." % m.group(0))
    return None


def _atribucion_falsa(beats, en=False):
    """12/12 (dueño: "pusiste la imagen de Eduardo Feinmann pero no es él quien habla sino uno de sus panelistas"):
    si en el clip habla alguien NO identificado, el conductor del programa no puede aparecer: ni su cara en ningún
    bloque ni su apellido como firma en pantalla ("FEINMANN: ...")."""
    from vl import clips, criterio
    from vl.comun import slug
    pr, conductores = [], {}
    cat = clips.catalogo()
    for b in beats:
        if b.get("visual") != "clip":
            continue
        cl = cat.get(str(b.get("clip") or "").replace("clip:", "")) or {}
        if criterio.quien_es(cl)[0] in ("figura", "nombre"):
            continue
        m = re.search(r"\(([^()]+)\)", (cl.get("canal") or "").split(",")[0])
        if m and not re.search(r"\d|#", m.group(1)) and len(m.group(1).split()) >= 2:
            conductores[slug(m.group(1))] = m.group(1).strip()
    for j, b in enumerate(beats):
        per = slug(str((b.get("imagen") or {}).get("persona") or ""))
        pant = norm(str(b.get("pantalla") or ""))
        for sl, nombre in conductores.items():
            apellido = norm(nombre.split()[-1])
            if per and (per == sl or apellido in per.split("-")):
                pr.append(("block %d shows %s, who is not the speaker in the clip (speaker not identified): remove that face" if en else
                           "el bloque %d muestra a %s, pero no es quien habla en el clip (no está identificado): sacá esa cara") % (j + 1, nombre))
            if re.match(r"^\W*%s\s*:" % re.escape(apellido), pant):
                pr.append(("block %d signs the screen text with \"%s:\" but he is not who speaks: remove it" if en else
                           "el bloque %d firma la pantalla con \"%s:\" y no es quien habla: sacalo") % (j + 1, nombre.split()[-1].upper()))
    return pr


EPOCAS = (   # 12/12 (dueño): "cuando dice 'te militaban el Estado presente' hay que poner a Cristina junto con Néstor"
    (re.compile(r"estado presente|d[eé]cada ganada|kirchneris|kirchnerist|\blos k\b|cristinis|modelo k\b|nac ?& ?pop|"
                r"(los )?(doce|12) años k", re.I), "cristina-kirchner", "nestor-kirchner"),
    (re.compile(r"gobierno de alberto|alberto fern[aá]ndez|cuarentena eterna|vacunatorio vip|fiesta de olivos", re.I),
     "alberto-fernandez", "cristina-kirchner"),
)


def aplicar_epoca(g):
    """Si un bloque apunta a un gobierno anterior y quedó sin cara, se pone a quienes gobernaban (para que se sepa de qué
    mandato se habla). No pisa a nadie que el guion ya haya elegido. Devuelve cuántos bloques completó."""
    n = 0
    for b in g.get("beats") or []:
        if b.get("visual") == "clip":
            continue
        img = b.setdefault("imagen", {}) if isinstance(b.get("imagen", {}), dict) else None
        if img is None or (img.get("persona") or "").strip():
            continue
        texto = " ".join(str(b.get(k) or "") for k in ("voz", "pantalla"))
        for patron, a, b2 in EPOCAS:
            if patron.search(texto):
                img["persona"], img["persona2"] = a, b2
                img.setdefault("choque", "")
                n += 1
                break
    return n


def verificar(g, mats, c, p, dur):
    from vl import clips
    from vl.comun import idioma_mal
    en = p["idioma"] == "en"
    pr = []
    beats = g.get("beats") or []
    n_clip = sum(1 for b in beats if b.get("visual") == "clip")
    tope = 13 if n_clip < 3 else 11 + 2 * n_clip     # cita en varios tramos: cada tramo trae su bloque de análisis
    if not (5 <= len(beats) <= tope):
        pr.append(("the script needs 6 to %d blocks (it has %d)" if en else "el guion tiene que tener de 6 a %d bloques (tiene %d)") % (tope, len(beats)))
    if not beats:
        return pr
    pr += _atribucion_falsa(beats, en)
    if beats[0].get("visual") != "gancho":
        beats[0]["visual"] = "gancho"
    _nombrar_en_gancho(beats[0], en)
    t = _tibio(g, en)      # 13/12: también en inglés (Roasted)
    if t:
        pr.append(t)
    if len((beats[0].get("voz") or "").split()) > 14:
        pr.append("the spoken hook is too long: max 12 words" if en else "el gancho hablado es largo: máximo 12 palabras")
    if len((beats[0].get("pantalla") or "").split()) > 8:
        pr.append("the on-screen hook is too long: max 7 words" if en else "el texto del gancho en pantalla es largo: máximo 7 palabras")
    # el gancho va sobre una cara, y esa persona tiene que estar nombrada en el gancho
    g0 = beats[0]
    p0 = ((g0.get("imagen") or {}).get("persona") or "").strip()
    hablantes = []      # solo los rivales: si habla un afín, la cara del gancho es el denunciado, no el periodista
    for b in beats:
        if b.get("visual") == "clip":
            cl = clips.catalogo().get(str(b.get("clip") or "").replace("clip:", "")) or {}
            q = cl.get("quien") or ""
            if q and len(q.split()) >= 2 and cl.get("bando") != "afin":
                hablantes.append(nombres.corregir(q, p["idioma"]))
    flojo = _gancho_flojo(" ".join(str(g0.get(k) or "") for k in ("voz", "pantalla")), en)
    if flojo:
        pr.append(("weak hook (\"%s\"): open with WHO did WHAT and why it matters to the viewer, not with that phrase" if en else
                   "gancho flojo (\"%s\"): arrancá con QUIÉN hizo QUÉ y por qué le importa al que mira, no con esa frase") % flojo)
    from .visual import _nombrada
    if not p0:
        pr.append(("the hook has no face: set imagen.persona to the protagonist%s and name them in the hook" if en else
                   "el gancho no tiene cara: poné en imagen.persona al protagonista%s y nombralo en el gancho") %
                  ((" (" + hablantes[0] + ", who speaks in the clip)" if en else " (" + hablantes[0] + ", que habla en el clip)") if hablantes else
                   (" (the one responsible for what is denounced, or the government of that time; NEVER the host of the show the clip comes from)"
                    if en else " (el responsable de lo que se denuncia, o quienes gobernaban en esa época; NUNCA el conductor del programa del clip)")))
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
    pr += verificar_cita(beats, mats, en)
    palabras = sum(len((b.get("voz") or "").split()) for b in beats if b.get("visual") != "clip")
    lo, hi = dur
    S = _cita_s(beats, mats)
    if S:                                            # con cita, el largo lo manda LA CITA QUE SE USA (no el clip entero)
        lo, hi = max(55, int(PALABRAS_POR_SEG_CITA * S * 0.9)), max(dur[1], int(PALABRAS_POR_SEG_CITA * S * 1.6) + 20)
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
    # 11/12: odio contra grupos y amenazas rechazan; los insultos a una persona llevan pip y van tachados (vl/insultos.py)
    from vl import insultos
    todo = " ".join(textos(g) + [g.get("caption", "")])
    pr += insultos.problemas(todo, c, en)
    for w in (PROHIBIDAS_EN if en else []):
        if re.search(r"(?<![a-záéíóúñ])%s(?![a-záéíóúñ])" % re.escape(norm(w)), norm(todo)):
            pr.append("forbidden word: '%s'" % w)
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
                         ["TRAMPAS CONOCIDAS:"] + list(mats.get("trampas") or []) +
                         ["RESPUESTAS VERIFICADAS (hechos con fuente que contestan al rival):"] + list(mats.get("datos_respuesta") or []))
        resto = _bloque_material(dict(mats, datos=[], hechos=[], trampas=[]), p["idioma"])
        r, _ = ia.json_(c, REVISION["en" if en else "es"] % (base + "\n\n" + resto[:16000], plano), tipo="rapido", temperatura=0.1)
    except Exception as e:
        log("Revisión legal no disponible (%s): queda el verificador automático" % str(e)[:100])
        return []
    if isinstance(r, dict) and r.get("aprobado") is False:
        return [("legal/context review: " if en else "revisión legal/contexto: ") + str(x) for x in (r.get("problemas") or [])][:5] or \
               ["legal review rejected it" if en else "la revisión legal lo rechazó"]
    return []


# 13/12 (3ª muestra de Roasted, guion de agencia con palabras que la lista no tenía): la POSTURA ya no depende de frases
# puntuales. Un editor con IA lee el guion entero y decide si toma partido. Si no, vuelve a escribirse con el motivo.
POSTURA = {
    "en": ("You are the executive editor of %(n)s, a PARTISAN short-video channel. OUR SIDE: %(pub)s RIVALS: %(riv)s\n"
           "Judge ONLY the emotional punch and stance of this script (facts and legal issues are checked elsewhere). Answer YES only if ALL hold:\n"
           "1. It takes a clear side: it defends ours or hits a rival (or someone who attacks our side) with sharp irony or a verified contradiction.\n"
           "2. WIN FOR OUR SIDE: a viewer from our side gets a clear fact or punchline they feel proud to share (\"finally someone said it\").\n"
           "3. TRIGGER FOR RIVALS: a viewer from the rival side feels their position is directly challenged and wants to reply.\n"
           "4. Sharp close: it ends on a punchline or a concrete dilemma/trap question (never begging for likes, comments or shares). "
           "A closing either-or question is NOT neutral by itself: judge the side the script took BEFORE it. It is neutral only if "
           "the script never took a side and leaves the viewer to decide ('what do you think?').\n"
           "5. It is NOT a neutral summary: no 'X discussed Y', 'the debate continues', 'supporters say / critics say', no "
           "presenting both views as equal.\n"
           "If the material gives no rival or no angle for our side, say so in 'angulo' and propose the sharpest honest angle "
           "using only facts in the script.\n"
           "Return ONLY JSON: {\"toma_partido\": true|false, \"contra\": \"<who it hits, or ''>\", \"puntaje\": <0-10 "
           "emotional & partisan punch>, \"motivo\": \"<1 line, why>\", \"angulo\": \"<if false: 1-2 lines, how to rewrite it so our side "
           "cheers and rivals argue>\"}\n\n"
           "SCRIPT:\n%(g)s"),
    "es": ("Sos el editor jefe de %(n)s, un canal de video corto PARTIDARIO. NUESTRO LADO: %(pub)s RIVALES: %(riv)s\n"
           "Juzgá SOLO el impacto emocional y la postura de este guion (los datos y lo legal se revisan aparte). Respondé SÍ solo si se cumple TODO:\n"
           "1. Toma partido claro: defiende a los nuestros o le pega a un rival (o a quien ataca a los nuestros) con ironía filosa o una contradicción verificada.\n"
           "2. ORGULLO EN LOS PROPIOS: un espectador de nuestro lado recibe un dato o remate que le da orgullo compartir (\"por fin alguien lo dice\").\n"
           "3. LOS CONTRARIOS SALTAN: un espectador del lado rival siente tocada su postura y quiere contestar.\n"
           "4. Cierre filoso: termina en un remate o en un dilema/pregunta trampa concreta (nunca pidiendo likes, comentarios ni compartidos). "
           "Una pregunta de cierre NO es neutral por sí sola: juzgá el bando que tomó el guion ANTES de ella. Solo es neutral si el "
           "guion nunca tomó partido y deja que el espectador decida ('¿vos qué pensás?').\n"
           "5. NO es un resumen neutral: nada de 'X habló de Y', 'sigue el debate', 'unos dicen / otros dicen', ni las dos "
           "posturas como si valieran lo mismo.\n"
           "Si el material no trae rival ni ángulo para nuestro lado, decilo en 'angulo' y proponé el ángulo más filoso y honesto "
           "usando solo hechos del guion.\n"
           "Devolvé SOLO JSON: {\"toma_partido\": true|false, \"contra\": \"<a quién le pega, o ''>\", \"puntaje\": <0-10 de "
           "impacto y postura>, \"motivo\": \"<1 línea, por qué>\", \"angulo\": \"<si es false: 1-2 líneas, cómo reescribirlo para que "
           "festejen los propios y salten los contrarios>\"}\n\n"
           "GUION:\n%(g)s"),
}


def revision_postura(c, p, g, contrato=None, nota=""):
    """Lista de problemas (vacía = toma partido). Si la IA no responde, queda el control por frases (_tibio).
    nota: cómo leer el formato (13/12: una placa termina siempre con una pregunta; eso no la hace neutral)."""
    en = p["idioma"] == "en"
    plano = (nota + "\n") if nota else ""
    plano += (("AGREED ANGLE (the script must hit %s with: %s)\n" if en else "ÁNGULO ACORDADO (el guion tiene que pegarle a %s con: %s)\n")
             % (contrato.get("blanco"), contrato.get("hecho"))) if contrato and contrato.get("blanco") else ""
    plano += "\n".join("[%s] %s" % (b.get("visual"), b.get("voz") or ("CLIP " + str(b.get("clip")))) for b in g.get("beats", []))
    plano += "\nCAPTION: " + str(g.get("caption") or "") + "\nTESIS: " + str(g.get("tesis") or "")
    try:
        r = ia.json_(c, POSTURA["en" if en else "es"] % {"n": p["nombre"], "pub": p["publico"], "riv": p["rival"], "g": plano},
                     tipo="rapido", temperatura=0.1)
        r = r[0] if isinstance(r, tuple) else r
    except Exception as e:
        log("Revisión de postura no disponible (%s): queda el control por frases" % str(e)[:100])
        return []
    if not isinstance(r, dict):
        return []
    try:
        pts = float(r.get("puntaje") or 0)
    except (TypeError, ValueError):
        pts = 0.0
    g["postura"] = {"puntaje": pts, "contra": str(r.get("contra") or "")[:80]}
    if r.get("toma_partido") is True and pts >= 7:
        log("🎯 Postura: %.0f/10 contra %s" % (pts, g["postura"]["contra"] or "?"))
        return []
    pr = (("NO STANCE (%.0f/10): %s. We are a PARTISAN channel, not a news outlet. Rewrite it taking a side with a jab. %s" if en else
           "SIN POSTURA (%.0f/10): %s. Somos un canal PARTIDARIO, no informativo. Reescribilo tomando partido con chicana. %s")
          % (pts, str(r.get("motivo") or "")[:200], str(r.get("angulo") or "")[:300])).strip()
    return [pr]


CORRECTOR = {
    "es": ("Sos el CORRECTOR de la sala de guionistas de %(n)s. El verificador encontró estos problemas en un guion que, por lo "
           "demás, está bien:\n%(pr)s\n\nArreglá SOLO eso con el cambio más chico posible: no reescribas, no cambies el ángulo, "
           "el gancho ni las chicanas que no estén en la lista. Reglas: un número o dato que no está en el MATERIAL se saca o se "
           "dice sin el número (nunca inventes otro); si falta presentar a alguien o nombrar a alguien, agregá su apellido o "
           "quién es en pocas palabras; respetá los largos que pide el problema. El TONO no se toca: somos un canal PARTIDARIO; "
           "dejá la postura, las chicanas y la ironía exactamente como están, nunca las suavices ni las vuelvas neutrales. "
           "Devolvé el guion COMPLETO en el mismo JSON.\n\n"
           "MATERIAL:\n%(m)s\n\nGUION:\n%(g)s"),
    "en": ("You are the COPY EDITOR of %(n)s's writers' room. The checker found these problems in a script that is otherwise fine:\n"
           "%(pr)s\n\nFix ONLY that with the smallest possible change: do not rewrite, do not change the angle, the hook or the jabs "
           "that are not on the list. Rules: a number or fact that is not in the MATERIAL is removed or said without the number (never "
           "invent another); if someone must be introduced or named, add their last name or who they are in a few words; keep the "
           "lengths the problem asks for. The TONE is untouchable: we are a PARTISAN channel; keep the stance, the jabs and the irony "
           "exactly as they are, never soften or neutralize them. Return the COMPLETE script in the same JSON.\n\nMATERIAL:\n%(m)s\n\nSCRIPT:\n%(g)s"),
}


DAR_POSTURA = {
    "es": ("Sos el EDITOR DE POSTURA de %(n)s, un canal PARTIDARIO. Este guion se rechazó por tibio:\n%(pr)s\n\nÁNGULO ACORDADO: "
           "%(ang)s\n\nReescribí SOLO lo que se dice (voz) y los textos en pantalla de los bloques que NO son clip, para que tome "
           "partido claro y le pegue al blanco con la chicana: nada de 'unos dicen / otros dicen', 'debate', 'polémica' ni tono de "
           "agencia; ironía y remate filoso. Mismos hechos y números (nunca inventes), mismos bloques en el mismo orden, mismo "
           "largo (±10 %%%%), los clips y las citas no se tocan. Devolvé el guion COMPLETO en el mismo JSON.\n\nGUION:\n%(g)s"),
    "en": ("You are the STANCE EDITOR of %(n)s, a PARTISAN channel. This script was rejected for being lukewarm:\n%(pr)s\n\n"
           "AGREED ANGLE: %(ang)s\n\nRewrite ONLY the spoken lines (voz) and on-screen texts of the blocks that are NOT clips so it "
           "clearly takes a side and hits the target with the jab: no 'supporters say / critics say', 'debate', 'controversy' or "
           "wire-service tone; irony and a sharp punchline. Same facts and numbers (never invent), same blocks in the same order, "
           "same length (±10 %%%%), clips and quotes untouched. Return the COMPLETE script in the same JSON.\n\nSCRIPT:\n%(g)s"),
}


def dar_postura(c, p, g, problemas, contrato=None):
    """13/12 (muestra de Vara: el guion salía tibio y se tiraba entero): decidir → hacer → revisar → CORREGIR también la
    postura. Un editor reescribe solo el tono de lo que se dice (no los hechos ni la estructura) y se vuelve a revisar."""
    en = p["idioma"] == "en"
    k = contrato or {}
    ang = " · ".join("%s: %s" % (x, k.get(x)) for x in ("blanco", "hecho", "chicana", "tesis") if k.get(x)) or "-"
    try:
        r = ia.json_(c, (DAR_POSTURA["en" if en else "es"] % {"n": p["nombre"], "pr": "\n".join(problemas[:3]), "ang": ang,
                                                               "g": json.dumps(g, ensure_ascii=False)[:12000]}).replace("%%", "%"),
                     tipo="rapido", temperatura=0.5)
        r = r[0] if isinstance(r, tuple) else r
    except Exception as e:
        log("Editor de postura no disponible:", str(e)[:120])
        return None
    if not isinstance(r, dict) or not isinstance(r.get("beats"), list) or len(r["beats"]) != len(g.get("beats") or []):
        return None
    for a, b in zip(g["beats"], r["beats"]):      # los clips y las citas no se tocan nunca
        if a.get("visual") == "clip" and isinstance(b, dict):
            b.clear(); b.update(a)
    return r


def corregir(c, p, g, problemas, mats):
    """13/12 (muestra de Roasted perdida por detalles): decidir → hacer → revisar → CORREGIR. Antes un detalle (un número
    que no está en el material, presentar a quien habla) mandaba a reescribir el guion entero, y la reescritura traía
    errores nuevos: 6 guiones tirados y ningún reel. Ahora un corrector arregla SOLO lo marcado y se vuelve a verificar."""
    en = p["idioma"] == "en"
    try:
        base = "\n".join(list(mats.get("datos") or []) + list(mats.get("hechos") or []) + list(mats.get("datos_respuesta") or []))
        try:
            resto = _bloque_material(dict(mats, datos=[], hechos=[], trampas=[]), p["idioma"])
        except Exception:
            resto = ""
        r = ia.json_(c, CORRECTOR["en" if en else "es"] % {"n": p["nombre"], "pr": "\n".join("- " + x for x in problemas[:6]),
                                                            "m": (base + "\n\n" + resto)[:14000],
                                                            "g": json.dumps(g, ensure_ascii=False)[:12000]},
                     tipo="rapido", temperatura=0.2)
        r = r[0] if isinstance(r, tuple) else r
    except Exception as e:
        log("Corrector no disponible:", str(e)[:120])
        return None
    if not isinstance(r, dict) or not isinstance(r.get("beats"), list) or len(r["beats"]) != len(g.get("beats") or []):
        return None
    return r


def _blando(problema, g, mats, dur):
    """Problemas que no justifican perder un turno: gancho mejorable, o el largo corrido hasta un 35 % (no más)."""
    if problema.startswith(("gancho flojo", "weak hook")):
        return True
    m = re.match(r"^(?:tiene|it has) (\d+) (?:palabras habladas|spoken words): .*? (\d+) (?:y|and) (\d+)", problema)
    if m:
        n, lo, hi = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return lo * 0.65 <= n <= hi * 1.35
    return False


# ---------------------------------------------------------------------------
# PRINCIPAL
# ---------------------------------------------------------------------------
def _armar_compilado(idea, domadas):
    """Deja en la idea del compilado solo clips que son domadas de verdad (de 2 a 4). Si la IA puso de menos, se completa
    con las mejores domadas del mismo tema; si no alcanza, la idea pasa a ser una domada sola."""
    validas = {m["clip"]: m for m in domadas if m.get("clip")}
    ids = [k for k in _clips_de(idea) if k in validas][:DOMADAS_MAX]
    if len(ids) < DOMADAS_MIN and ids:
        tema = norm(validas[ids[0]].get("tema", ""))
        extra = sorted((m for m in domadas if m["clip"] not in ids),
                       key=lambda m: (-len(set(norm(m.get("tema", "")).split()) & set(tema.split())), -float(m.get("nota") or 0)))
        ids += [m["clip"] for m in extra][:DOMADAS_MIN - len(ids)]
    if len(ids) < DOMADAS_MIN:
        ids = [m["clip"] for m in domadas if m.get("clip")][:DOMADAS_MIN]
    if len(ids) >= DOMADAS_MIN:
        idea["clips"], idea["clip"] = ids, ids[0]
    else:
        idea["formato"] = "domada"
        idea.pop("clips", None)
        if ids:
            idea["clip"] = ids[0]


def escribir(c, est, forzar_formato=None, prioridad=None):
    """Devuelve (guion, info). Lanza RuntimeError si no se logró un guion verificado.
    prioridad: noticia obligatoria (una OLA, vl/ola.py): las ideas son todas sobre ese tema."""
    p = canal.persona(c)
    mats = material(c, est, prioridad)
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
    # 11/12 (dueño), REGLA: lo PRIORITARIO sale de la radio y la TV (guion sobre audio real: mejor y se aprende); los
    # diarios quedan de respaldo. Si hay un fragmento de nota 7+ (las radios con cámara ya vienen con su video: vl.clips
    # filtra los que esperan video; la TV viene con sus capturas), el reel es de cita. Los que se VEN van primero.
    aire = [m for m in mats["momentos"] if m.get("audio") and m.get("clip") and float(m.get("nota") or 0) >= 7]
    hay_video = any(m.get("audio") and m.get("video") and m.get("tramos") for m in mats["momentos"])
    if prioridad:   # en una ola solo cuenta el audio del MISMO tema (el que encontró vl/ola.py), nunca otro fragmento suelto
        aire = [m for m in aire if m.get("clip") and m.get("clip") == prioridad.get("clip_obligatorio")]
    if aire and not forzar_formato:
        de_cita = [f for f in opciones if f in CON_CLIP] or [f for f in FORMATOS["en" if p["idioma"] == "en" else "es"] if f in CON_CLIP]
        if de_cita:
            opciones = de_cita
            mats["momentos"].sort(key=lambda m: (not m.get("audio"), not (m.get("video") and m.get("tramos")), -float(m.get("nota") or 0)))
    # 12/12 (dueño): LA DOMADA va primero cuando hay una al aire: es lo que más rinde en los referentes ("El Chad de la Calle",
    # 11,7 veces su promedio). Salvo que uno de los dos últimos reels ya haya sido domada o compilado (variedad).
    # Si la mejor domada es corta (menos de DOMADA_CORTA_S) y hay otras, van juntas en un compilado; si es larga, sale sola.
    domadas = sorted([m for m in aire if _es_domada(m)], key=lambda m: -float(m.get("nota") or 0))
    if domadas and not forzar_formato and not {"domada", "domadas"} & set(usados):
        compilado = len(domadas) >= DOMADAS_MIN and _dur_momento(domadas[0]) < DOMADA_CORTA_S
        opciones = ["domadas"] if compilado else ["domada"]
        log("🗣️ %d domada(s) al aire (la mejor dura %.0f s): %s" % (len(domadas), _dur_momento(domadas[0]),
            "van juntas en un compilado" if compilado else "sale sola"))
        mats["momentos"].sort(key=lambda m: (not _es_domada(m), not m.get("audio"), -float(m.get("nota") or 0)))
    formato = forzar_formato or os.environ.get("VL_FORMATO") or vl_aprender.elegir(est, "formato", opciones, 0.15)
    mats["_evitar"] = {"formatos": usados, "comparacion": numerico_antes,
                       "ganchos": [r.get("gancho", "") for r in ult]}
    dur = tuple(((c.get("fx") or {}).get("palabras") or {}).get(p["idioma"], [70, 135] if p["idioma"] == "es" else [65, 125]))
    adn = aprender.adn_para_el_prompt(est, p["idioma"])
    try:
        mats["_angulos"] = aprender.angulos_para_el_estratega(est, p["idioma"])
    except Exception as e:
        log("Ángulos aprendidos no disponibles:", str(e)[:100])
    mem = memoria.para_el_prompt(p["idioma"])
    estructura = None
    if mats.get("estructuras"):
        from . import biblioteca
        biblioteca.sembrar(est)
        estructura = vl_aprender.elegir(est, "estructura", mats["estructuras"], 0.15)
    ideas, m1 = _pitch(c, p, mats, formato, adn, mem, estructura)
    if prioridad and ideas:   # 13/12: con tema obligatorio solo valen las ideas armadas sobre esa noticia o su fragmento
        co = str(prioridad.get("clip_obligatorio") or "")
        sobre = [i for i in ideas if re.search(r"\bN\d", str(i.get("fuente") or "").upper())   # la única noticia del material
                 or (co and str(i.get("clip") or "").strip() == co)]
        if len(sobre) < len(ideas):
            log("🎯 Tema obligatorio: descarto %d idea(s) que no eran sobre «%s»" % (len(ideas) - len(sobre), prioridad.get("titulo", "")[:70]))
        ideas = sobre
        if not ideas:
            raise RuntimeError("ninguna idea fue sobre el tema obligatorio")
    if not ideas:
        raise RuntimeError("la IA no propuso ideas")
    jefe = {}
    try:
        try:     # 13/12: qué tipos de gancho ganaron las pruebas A/B en este canal
            from . import ganchos
            _ab = ganchos.resumen(est, p["idioma"])
        except Exception:
            _ab = ""
        jefe = _jefe(c, p, ideas, (mem + "\n\n" + _ab) if _ab else mem)
    except Exception as e:
        log("Jefe de contenido no disponible (%s): elijo la primera idea" % str(e)[:100])
    k = jefe.get("elegida", 0)
    idea = ideas[k] if isinstance(k, int) and 0 <= k < len(ideas) else ideas[0]
    for i in ideas:
        if i.get("formato") == "domadas":
            _armar_compilado(i, domadas)
    if aire and not forzar_formato and not str(idea.get("clip") or "").strip():
        # el jefe eligió una idea de diario habiendo material al aire: va la mejor idea con clip (regla del dueño)
        pts = {int(x.get("i", -1)): float(x.get("total") or 0) for x in (jefe.get("puntajes") or []) if isinstance(x, dict)}
        con_clip = sorted([(pts.get(i, 0), i) for i, x in enumerate(ideas) if str(x.get("clip") or "").strip()], reverse=True)
        if con_clip:
            idea = ideas[con_clip[0][1]]
            log("📻 Radio/TV primero: en vez de la idea de diario va la mejor idea con audio real")
    if hay_video:                                    # hay cita que se puede VER: no elegir una de solo audio
        _vid = {m.get("clip") for m in mats["momentos"] if m.get("clip") and m.get("video") and m.get("tramos")}
        _es_clip = {m.get("clip") or m.get("_clip_audio") for m in mats["momentos"] if m.get("clip") or m.get("_clip_audio")}
        def _ok(i):
            cl = str(i.get("clip") or "").strip()
            return cl in _vid or cl not in _es_clip
        if not _ok(idea) and idea.get("formato") != "domadas":   # el compilado puede mezclar domadas con y sin video
            alt = [i for i in ideas if str(i.get("clip") or "").strip() in _vid]
            if alt:
                log("🎥 La idea elegida era de solo audio: paso a una con VIDEO de la persona")
                idea = alt[0]
    log("💡 Idea elegida (%s): %s" % (idea.get("formato"), idea.get("gancho_voz", "")[:120]))
    m_idea = next((m for m in mats["momentos"] if m.get("clip") and m.get("clip") == str(idea.get("clip") or "").strip()), None)
    if m_idea and m_idea.get("tramos"):
        S = min(CITA_MAX_S, sum(float(x["dur"]) for x in m_idea["tramos"]))
        log("⏱️ Clip de %.1f s en %d tramos: el largo del reel sale de los tramos que use el guion (%d palabras propias por segundo de cita)"
            % (S, len(m_idea["tramos"]), PALABRAS_POR_SEG_CITA))
    # 11/12: un turno ya no se pierde por un detalle. Si la idea elegida no pasa en 4 intentos, se prueba la segunda mejor
    # idea (2 intentos más). En el último intento de cada idea, si lo único que falla es "blando" (gancho mejorable o el
    # largo apenas fuera de rango) el guion sale igual: los controles de datos, citas y revisión legal NUNCA se aflojan.
    pts = {int(x.get("i", -1)): float(x.get("total") or 0) for x in (jefe.get("puntajes") or []) if isinstance(x, dict)}
    otras = sorted([i for i in range(len(ideas)) if ideas[i] is not idea], key=lambda i: -pts.get(i, 0))
    if hay_video:
        otras = [i for i in otras if _ok(ideas[i])] or otras
    if aire and not forzar_formato:                 # la segunda opción también respeta "radio y TV primero"
        otras = [i for i in otras if str(ideas[i].get("clip") or "").strip()] or otras
    if str(idea.get("clip") or "").strip():          # rota y aprende dónde rinde más la cita (arranque / medio / cierre)
        mats["_pos_clip"] = os.environ.get("VL_POS_CLIP") or vl_aprender.elegir(est, "pos_clip", list(POS_CLIP), 0.34)
        log("📍 Posición de la cita en este reel: %s" % mats["_pos_clip"])
    candidatas = [(idea, 4)] + [(ideas[i], 2) for i in otras[:2]]
    problemas, previo, modelo = None, None, m1
    probadas = 0
    for n_idea, (idea, intentos) in enumerate(candidatas):
        if probadas >= 2:            # como antes: como mucho 2 ideas escritas (la tercera solo si el estratega descartó una)
            break
        mats["_formato_idea"] = idea.get("formato")
        if n_idea:
            log("🔁 Paso a la siguiente idea (%s)" % idea.get("gancho_voz", "")[:100])
            problemas, previo = None, None
        contrato = _estratega(c, p, mats, idea)
        if contrato is not None and contrato.get("viable") is False:
            log("🧭 Estratega: la idea no da para pegarle a un rival (%s): se descarta" % str(contrato.get("motivo") or "")[:150])
            problemas = ["sin ángulo partidario: " + str(contrato.get("motivo") or "")[:150]]
            continue
        if contrato:
            log("🧭 Ángulo: contra %s · %s" % (str(contrato.get("blanco"))[:60], str(contrato.get("chicana"))[:120]))
        probadas += 1
        for intento in range(intentos):
            g, modelo = _escribir(c, p, mats, idea, jefe, adn, mem, dur, problemas, previo, contrato)
            if not isinstance(g, dict):
                problemas, previo = ["return a JSON object" if p["idioma"] == "en" else "devolvé un objeto JSON"], g
                continue
            problemas = verificar(g, mats, c, p, dur)
            if problemas and not all(_blando(x, g, mats, dur) for x in problemas):
                g2 = corregir(c, p, g, problemas, mats)
                if g2 is not None:
                    p2 = verificar(g2, mats, c, p, dur)
                    if len(p2) < len(problemas):
                        log("🩹 Corrector: %d → %d problema(s) sin reescribir el guion" % (len(problemas), len(p2)))
                        g, problemas = g2, p2
            if intento == intentos - 1 and problemas and all(_blando(x, g, mats, dur) for x in problemas):
                log("⚠️ Último intento con detalles menores; va igual: %s" % " | ".join(problemas[:2]))
                problemas = []      # un gancho mejorable o el largo apenas corrido no tumban un reel que pasó los demás controles
            if not problemas:
                problemas = revision_postura(c, p, g, contrato)
                if problemas:      # 13/12: tibio → lo reescribe el editor de postura (solo el tono) y se vuelve a revisar
                    g3 = dar_postura(c, p, g, problemas, contrato)
                    if g3 is None:
                        log("🩹 Editor de postura: la IA no devolvió un guion; se reescribe en el próximo intento")
                    else:
                        p3 = verificar(g3, mats, c, p, dur)
                        if p3 and not all(_blando(x, g3, mats, dur) for x in p3):
                            # 13/12: al darle filo a veces mete un dato o una frase que no pasa el verificador: el corrector
                            # lo arregla sin tocar el tono (antes ahí se perdía todo el trabajo del editor sin dejar rastro)
                            g4 = corregir(c, p, g3, p3, mats)
                            p4 = verificar(g4, mats, c, p, dur) if g4 is not None else p3
                            if len(p4) < len(p3):
                                g3, p3 = g4, p4
                        if not p3 or all(_blando(x, g3, mats, dur) for x in p3):
                            p3 = revision_postura(c, p, g3, contrato)
                            if not p3:
                                log("🩹 Editor de postura: el guion tibio ahora toma partido")
                                g, problemas = g3, []
                            else:
                                log("🩹 Editor de postura: lo reescribió pero sigue tibio (%s)" % p3[0][:120])
                        else:
                            log("🩹 Editor de postura: su versión no pasó el verificador (%s)" % " | ".join(p3[:2])[:160])
            if not problemas:
                problemas = revision_legal(c, p, g, mats)
            if not problemas:
                if contrato:
                    g["angulo"] = {k: contrato.get(k) for k in ("blanco", "hecho", "chicana", "tesis")}
                direccion_de_arte(c, p, g, contrato)
                if not mats.get("prioridad"):     # 13/12: el gancho B para la prueba (las olas y el líder en vivo no esperan)
                    try:
                        from . import ganchos
                        if ganchos.activo(c):
                            g["gancho_b"] = ganchos.proponer(c, p, g, mats, dur, contrato, est)
                    except Exception as e:
                        log("Gancho B no armado:", str(e)[:150])
                g["pos_clip"] = pos_clip_real(g)
                if mats.get("_pos_clip") and g["pos_clip"] and g["pos_clip"] != mats["_pos_clip"]:
                    log("📍 Se pidió la cita en %s y quedó en %s: se aprende de donde quedó" % (mats["_pos_clip"], g["pos_clip"]))
                g["formato"] = g.get("formato") or idea.get("formato") or formato
                g["estructura"] = g.get("estructura") or idea.get("estructura") or ""
                if g["estructura"] not in (mats.get("estructuras") or []):
                    g["estructura"] = ""
                noti = None
                if isinstance(g.get("noticia"), int) and 0 <= g["noticia"] < len(mats["noticias"]):
                    noti = mats["noticias"][g["noticia"]]
                if p["idioma"] != "en":
                    n_ep = aplicar_epoca(g)
                    if n_ep:
                        log("🕰️ %d bloque(s) que hablan de un gobierno anterior llevan a quienes gobernaban" % n_ep)
                try:   # 11/12 (dueño): un insulto no descarta el video: pip en la voz y palabra tachada en pantalla
                    from vl import insultos
                    n_pip = insultos.censurar(g, c, voz="pip")
                    if n_pip:
                        log("🔇 %d insulto(s) con pip y tachados en pantalla" % n_pip)
                except Exception as e:
                    log("No pude preparar el pip:", str(e)[:120])
                log("✅ Guion verificado (%s, idea %d, intento %d)" % (modelo, n_idea + 1, intento + 1))
                return g, {"motor": modelo, "intentos": intento + 1, "idea": idea, "jefe": jefe, "material": mats, "noticia": noti,
                           "formato_sugerido": formato}
            log("Verificador (idea %d, intento %d): %s" % (n_idea + 1, intento + 1, " | ".join(problemas[:5])))
            previo = g
    raise RuntimeError("el verificador rechazó todos los guiones: " + " | ".join((problemas or [])[:4]))
