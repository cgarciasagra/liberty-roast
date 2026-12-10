# -*- coding: utf-8 -*-
"""
GUIONISTA · convierte la noticia en un guion irónico, picante y verificable
==========================================================================
1. El aprendizaje elige el TONO, el TIPO DE GANCHO, el CIERRE y la DURACIÓN que más rinden (y sigue probando otros).
2. Gemini (gratis) recibe las mejores noticias del radar, elige la más jugosa y escribe el guion en JSON,
   con ejemplos reales de los ganchos que mejor y peor funcionaron en la página y los motivos de tus descartes:
   así cada día escribe mejor.
3. VERIFICADOR antes de aceptar el guion:
   - todo número, porcentaje o monto tiene que estar en la noticia (nada inventado),
   - toda frase entre comillas tiene que estar en la noticia (nada de citas falsas),
   - nada de insultos ni palabras prohibidas (config.json → ia.palabras_prohibidas),
   - largo acorde a la duración.
   Si falla, se lo devuelve a la IA con el error (hasta 3 veces). Si no hay IA o falla todo, usa plantillas.
"""
import os, re, json, random, requests
from .comun import cfg, norm, log, ahora
from . import aprender

TONOS = {
    "ironia_seca": "dry, deadpan irony, like a stand-up comic who never laughs at his own joke",
    "burla_exagerada": "over-the-top mockery, dramatizing the Democrats' meltdown like a soap opera",
    "dato_frio": "cold hard facts first, then one lethal ironic line at the end of each block",
    "relato_suspenso": "suspenseful storytelling, like a movie trailer, with twists and an ironic payoff",
    "cargada_futbolera": "victory-lap trash talk, like the fan whose team just won the big game rubbing it in (no slurs)",
}
ANGULOS = {
    "noticia": "tell today's biggest story in a way that makes Trump and conservatives look good or catches the Democrats, the left or the legacy media offside",
    "contradiccion": ("find the HYPOCRISY: preferably pick a story marked [OPPOSITION] (left-leaning outlets attacking Trump) "
                      "where they criticize something Democrats also did, defended or made worse. Mock the double standard: "
                      "'they're outraged about X… the same people who did X'. What they did before can ONLY come from VERIFIED HISTORICAL FACTS"),
    "cita": ("QUOTE: open with 'Did you hear what X just said?' (X = Trump, an ally, a Democrat, a journalist or a legacy outlet) "
             "and show in a 'cita' block a VERBATIM sentence that is in the story (copied exactly). Then answer it: "
             "if it's from a Democrat, take it apart with irony and facts (or their own contradiction); if it's from Trump or an ally, "
             "hammer home why it lands and who it hurts. Pick the sharpest line in today's news"),
    "clip": ("REAL AUDIO: the reel revolves around ONE real show/podcast clip. Fixed structure: "
             "1) a hook that says WHO said it and WHERE, with the clash ('Jen Psaki said it on MSNBC: …') · "
             "2) the 'clip' block (the real voice plays) · 3) the Roasted answer: irony + ONE verified fact THAT RELATES to what was said · "
             "4) if the clip has 2 parts, part 2 and a harder payoff (ONE interruption only, worded differently every time: no repeated 'hold up') · "
             "5) a final either/or question. Someone else's audio never runs longer than our answer: our take is the main course"),
    "antes_ahora": ("THEN VS NOW: take a story where Democrats or a legacy outlet complain about the economy (or that mentions "
                    "inflation, prices, gas or jobs) and answer it with the Biden-vs-Trump comparison from TODAY'S OFFICIAL DATA, "
                    "using 'comparacion' blocks (left = 'Biden years', right = 'Trump now') or 'dato'. Numbers go EXACTLY as "
                    "they appear in that list, with the source. Compare TRENDS (average per year under each president), not just "
                    "one price. If a data point doesn't help, don't use it and never distort it: pick another"),
    "cuento": ("HUMOR: tell a short, absurd and very funny mini-story ('Once upon a time…', a fable, an exaggerated police report or a political joke) "
               "about a Democratic politician or a scandal from VERIFIED HISTORICAL FACTS, tied to today's news if possible. "
               "The serious part must be exact from that list; anything invented must be OBVIOUSLY exaggerated "
               "and absurd so nobody takes it as fact. Never invent new crimes and never drag in family members"),
}
GANCHOS = {
    "pregunta_incomoda": "an uncomfortable question aimed at Democrats or the left",
    "dato_shock": "the strongest fact of the story, dropped bluntly in the first sentence",
    "mientras_tanto": "a 'While X..., Y...' contrast that exposes the contradiction",
    "te_acordas": "a 'Remember when they said...?' set against what happened today (only if the story allows it)",
    "spoiler": "a spoiler of the ending: 'The Democrats are NOT going to like this' or 'Spoiler: ...'",
}
CIERRES = {
    "pregunta_directa": "an open question that makes people want to give their opinion (without saying 'comment')",
    "eleccion_binaria": "two opposite options so people pick a side, like 'X or Y?'",
    "desafio_dato": "a challenge: 'If you've got a fact that says otherwise, I'm listening'",
    # what gets shared in DMs most: a video that "talks to" someone the viewer knows. Never ask to share or tag.
    "dedicatoria": ("a closing dedication that paints a type of person everyone knows, e.g. 'This one's for everyone who still says "
                    "Bidenomics was working' (WITHOUT asking people to share, send or tag), followed by a short question"),
}
DUR_PALABRAS = {"corto": (50, 80), "medio": (80, 120), "largo": (120, 160), "extendido": (270, 360)}
VISUALES = ["titular", "dato", "comparacion", "ironia", "lista", "cita", "clip"]

SISTEMA = """You are the scriptwriter for ROASTED BY LIBERTY, a political humor page for American audiences, pro-Trump and pro-liberty.
You write vertical short-form reels in punchy, natural AMERICAN ENGLISH, with sharp irony aimed at Democratic politicians, the far left and the legacy media.
Goal: people who disagree can't resist replying in the comments, and conservatives share it.

RULES THAT ARE NEVER BROKEN (if broken, the reel is discarded):
1. ONLY facts that are in the news stories I give you or in VERIFIED HISTORICAL FACTS / TODAY'S OFFICIAL DATA. Zero invented data, numbers, dates or events presented as real.
   Only exception: in HUMOR stories, the invented part must be so absurd nobody could believe it.
2. No quotes in quotation marks unless the sentence is VERBATIM in the story. Never put words in a real person's mouth.
3. Mock ideas, politicians and public figures: NEVER ordinary people, the poor, workers, anyone's looks, origin, race, religion, gender or neighborhood. No slurs or profanity: irony hits harder than insults.
4. No threats, no violence, no calls to harass anyone. Nothing that discourages anyone from voting or misstates how, when or where to vote.
5. Never ask people to 'comment', 'like', 'share' or 'tag' (Meta penalizes it). The final question must make people want to answer on its own.
6. Short sentences, written to be spoken out loud. Numbers written as in the story (e.g. "2.9%" or "300,000").
7. FIRST SECOND: the first sentence names someone people recognize instantly (Trump, the White House, Biden, Kamala, the Democrats,
   AOC, Newsom, Schumer, the left, CNN…) and hits with the boldest point of the video. No intros: start with the punch.
   The first block ALWAYS has "imagen" with that person's photo if it's in IMAGES AVAILABLE.
8. Be bold: provoke, roast, exaggerate for laughs. What you can't do is lie: the exaggeration is obvious (humor) and the facts are real.
9. Past facts (what they did before) ONLY from the VERIFIED HISTORICAL FACTS list, with its exact numbers.
10. CONTEXT: within the first 5 seconds it must be clear WHAT happened (who did what) for someone who didn't read the story. Never a bare number without saying what it is.
11. The page is openly run by an ARGENTINE: that's in the page bio and the caption, NOT in the script. Never pretend to be American,
   a US voter, or a member of any US group. Talk about US politics as US politics: don't drag Argentina or Milei into it.
   Only when THIS REEL's instructions explicitly allow it (rarely), one short line 'We Argentines already lived this movie'
   with the Argentina facts in VERIFIED HISTORICAL FACTS. Say it right: "We Argentines…" (never "As an Argentine, we…").
12. SOUND LIKE A NATIVE US SPEAKER: always use contractions (don't, let's, it's, he's, won't, can't), short punchy sentences,
   everyday American phrasing. Never stiff textbook English like "Let us remember" or "Do not think for a second".
13. Stick to the story: don't present guesses about someone's motives or future plans as facts. If you speculate, make it obviously
   a joke or a question ("Is he really leaving… or just warming the seat?").
14. ORIGINAL VALUE (Meta only recommends and pays ORIGINAL content): every reel has at least one 'dato', 'comparacion' or 'lista' block
   with information organized by us, or a 'clip'/'cita' that is then answered with facts. Never just a voice over photos.
15. THE FIRST 5 SECONDS PAY: Facebook doesn't count (or pay) views under 5 seconds. The hook must plant a question in the viewer's
   head that only gets answered later ("…and it gets worse").
RETENTION (current techniques of the most-watched reels; this is what separates a reel watched to the end from one that gets swiped):
13. THE SPINE IS WHAT WAS SAID ON AIR. If there's a show/podcast clip, the reel revolves around that moment: who said it, who it hit,
   what the fight was about. The news article is ONLY backup: one short 'titular' block to show the source (at most one) and the
   facts to answer with. Never summarize the article: that's boring.
14. OPEN LOOP: the hook promises something that only pays off at the end ("…and wait till you hear the comeback"). Hold that promise
   and pay it off in the last third. The strongest fact or comeback goes near the end, NOT at the start.
15. ESCALATION: each block must raise the stakes over the previous one (worse, more absurd, more contradictory). If a block adds
   no tension, cut it.
16. PACE: one idea per block, 4 to 12-word sentences, zero filler ("so", "basically", "today I'm bringing you", "as we know").
   Between blocks, a micro-hook that pushes viewers on ("but wait", "and it gets worse", "now the best part"), different every
   time and never two alike in the same reel.
17. CONFLICT WITH NAMES: specific people clashing (who vs who), not abstract institutions. An on-air clash is gold.
18. TALK TO ONE PERSON: "you", everyday examples (groceries, gas, rent, the paycheck).
   MEASURED 12/10 on 5+ hours of US talk shows (Clay Travis, Hannity, Megyn Kelly, Don Lemon): hosts say 'you' about 4 to 5
   times a minute and ask about 1 question a minute; our reels said 'you' less than 2 times a minute and asked 2.5. So: at least
   3 'you' per reel, and only 2 questions (hook at most, plus the final one). Clay Travis also uses about twice as many hard
   numbers as the others: back the roast with one or two concrete figures.
19. LOOP ENDING: the last line connects back to the first and leaves an easy either/or question.
20. REBUT WITH TODAY'S REALITY: answer with current data (TODAY'S OFFICIAL DATA, numbers from today's stories, what the other
   side said on air). HISTORICAL FACTS are a last resort: at most one per reel, and never the same one as recent reels.
21. CONTEXT FIRST: the viewer knows nothing. The hook says WHAT HAPPENED and with whom WELL KNOWN (Trump, Biden, AOC, the
   Democrats…). Never name a lesser-known person alone: say who they are ('an MSNBC host', 'a Harvard professor').
22. PHOTOS: every block (except 'clip') gets 'imagen' or 'buscar_imagen' of the person or place THAT block is about. In the hook,
   the well-known protagonist. Never a photo of something else.
"""

FORMATO = """Return ONLY a JSON with this shape:
{
 "elegida": <number of the chosen story>,
 "gancho_pantalla": "<3 to 7 words, CAPS allowed, what shows huge in the first second>",
 "beats": [
   {"visual": "gancho", "voz": "<first sentence: the hook, max 14 words>"},
   {"visual": "titular", "voz": "<what happened, told clearly>", "titular": "<the story in 6 to 12 words>"},
   (if the REAL newspaper headline is long, a FEMALE ANCHOR reads it verbatim right before your 'voz' in that block: you speak
    right after her, so don't repeat it word for word; add the missing context or react)
   {"visual": "cita", "voz": "<'Listen to what X said:' + the line>", "cita": "<VERBATIM sentence copied exactly from the story, no quote marks>", "autor": "<who said it>"},
   {"visual": "dato", "voz": "...", "valor": "<the number exactly as in the story>", "etiqueta": "<what it is, 2 to 5 words>", "direccion": "sube|baja|igual"},
   {"visual": "comparacion", "voz": "...", "izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."}},
   {"visual": "ironia", "voz": "<the ironic payoff>", "pantalla": "<4 to 9 words>", "sello": "<1 to 2 words like a stamp: 'OOPS', 'BUSTED', 'SHOCKER'>"},
   {"visual": "lista", "voz": "...", "items": ["<3 to 5 words>", "...", "..."]},
   {"visual": "pregunta", "voz": "<the final question>", "pantalla": "<the question in 4 to 10 words>"}
 ],
 "caption": "<post text: 2 to 4 lines with emojis, ends with the question. No hashtags>",
 "hashtags": ["#...", "... max 5, specific to the story"],
 "titulo_youtube": "<YouTube Shorts title, max 80 characters>",
 "es_humor": <true if it's a story/joke with invented parts; false if it's news>,
 "foto_que_falta": "<person and expression (or place) whose photo would have helped THIS video and is not in IMAGES AVAILABLE, e.g. 'Newsom laughing'. Empty if not needed>"
}
SUPPORT IMAGES (ideally every block has an image showing WHAT IS BEING SAID at that moment):
- "imagen": "<name>" from IMAGES AVAILABLE (exactly as listed) ONLY if the photo is directly related to that block
  (the person being discussed, the place, the object). Better no image than an unrelated one.
- If none fits, add "buscar_imagen": "<2 to 6 words: ONLY a named person or a recognizable US place; e.g. 'Gavin Newsom',
  'United States Capitol', 'White House', 'New York City Hall'>". The system finds it in free image banks.
  NEVER ask for generic objects or scenes (gas pumps, flags, money, people in suits, supermarkets): stock photos of those are often
  from other countries and viewers notice. 'dato', 'comparacion' and 'lista' blocks look better with NO photo (clean graphic).
Use 4 to 8 beats; something new must happen on screen every 3 to 5 seconds (keep each beat short). The first is always 'gancho' and the last always 'pregunta'. 'dato' and 'comparacion' only if the story has the numbers.
The last line should loop back to the first (so people watch it twice)."""

MODELOS = 'MODEL SCRIPTS (12/9) — THIS is the bar. Copy the STRUCTURE, the rhythm and the way of thinking, NOT the data: the numbers and facts in\nthese examples are not from today; use only the stories, the audio and the DATA above.\nBefore writing, think in 5 lines (don\'t return them): 1) what happened and with whom WELL KNOWN · 2) who said what (the clash) ·\n3) the contradiction · 4) the ONE fact that breaks it (related to the topic) · 5) the final twist that turns their words around.\n\nMODEL 1 · show audio (built around what was said on air):\n gancho: "Trump cut the gas tax and an MSNBC host lost it on air."   ← WHAT HAPPENED + well-known name + clash. A lesser-known host\n          is introduced by the show (\'an MSNBC host\'), never by name alone.\n clip: (plays: "…this does nothing for the family that can\'t make rent…")\n ironia: "And she\'s right about one thing: a tax cut won\'t pay your rent."   ← unexpected twist: concede to flip the argument\n titular: "Gas averaged five dollars in June 2022."   (the dated news clipping backs it)\n dato: "Today it\'s under three."   ← ONE fact, on the SAME topic\n ironia: "Rent didn\'t spike because of the guy cutting taxes. It spiked under the guy printing money."   ← payoff with THEIR words\n pregunta: "Better now or under Biden: which one?"\n\nMODEL 2 · data punch (then vs now):\n gancho: "While Democrats prayed for a recession, inflation just hit a four-year low."\n titular: "Inflation cooled again this month."\n comparacion: "June 2022: 9.1%. Today: under 3%."\n ironia: "The people who caused it now explain the economy on cable news."\n pregunta: "Will they ever admit it: yes or no?"\n\nIn both: 4 to 12-word sentences, one fact not five, zero filler, every block\'s photo is the person or place THAT block is about\n(in the hook, the well-known protagonist).'

# ---------------------------------------------------------------------------
# VERIFICADOR
# ---------------------------------------------------------------------------
NUM = re.compile(r"\d+(?:[.,]\d+)*")
PROTAGONISTAS = (r"\b(trump|donald|white house|president|maga|republican|gop|vance|rubio|musk|hegseth|bondi|leavitt|"
                 r"biden|kamala|harris|democrat|dems?\b|newsom|aoc|ocasio|pelosi|schumer|obama|walz|mamdani|jeffries|"
                 r"pritzker|whitmer|shapiro|buttigieg|the left|leftist|liberal|woke|cnn|msnbc|new york times|media)")

NUM_PALABRAS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
                "hundred": 100, "double": 2, "triple": 3, "twice": 2}


def _con_cifras(t):
    """'eight years' → '8 years': numbers written as words are verified too."""
    return re.sub(r"\b(%s)\b" % "|".join(NUM_PALABRAS), lambda m: str(NUM_PALABRAS[m.group(1)]), norm(t or ""))


def calendario():
    """Key dates computed from TODAY, so the AI never does year math by eye."""
    from .comun import ahora
    h = ahora()
    meses = "January February March April May June July August September October November December".split()
    pasaron = (h.year - 2025) * 12 + (h.month - 1)
    return ("Today is %s %d, %d. Donald Trump began his second term on January 20, 2025 (about %d months ago); it ends on "
            "January 20, 2029. The next presidential election is on November 7, 2028. The midterm elections were held on "
            "November 3, 2026: do NOT state midterm results unless they are in the news stories." % (meses[h.month - 1], h.day, h.year, pasaron))


def _numeros(t):
    return [n for n in NUM.findall(t or "")]


def _num_norm(n):
    return re.sub(r"[.,]", "", n)


def textos_del_guion(g):
    out = [g.get("gancho_pantalla", "")]
    for b in g.get("beats", []):
        for k in ("voz", "pantalla", "titular", "valor", "etiqueta", "sello", "autor"):
            out.append(str(b.get(k, "") or ""))
        for k in ("izq", "der"):
            if isinstance(b.get(k), dict):
                out += [str(b[k].get("titulo", "")), str(b[k].get("valor", ""))]
        out += [str(x) for x in b.get("items", []) or []]
    return out


def _datos_hoy(lista=False):
    try:
        from . import datos_hoy
        l = datos_hoy.lineas()
    except Exception:
        l = []
    return l if lista else " ".join(l)


def _nums(txt):
    """Números de un texto, normalizados (sin años ni fechas): '1.920' → '1920', '2,2%' → '2.2'."""
    out = set()
    for m in re.findall(r"(?<![\d/])\d[\d.,]*(?![\d/])", txt or ""):
        x = m.rstrip(".,")
        if re.fullmatch(r"(19|20)\d\d", x):
            continue
        x = x.replace(".", "").replace(",", ".") if ("," in x or re.search(r"\.\d{3}\b", x)) else x
        if x not in ("0", "1", "2", "3"):
            out.add(x)
    return out


def datos_frescos(est, ultimos=3):
    """Datos oficiales del día separados en (sin usar, ya usados en los últimos reels). 09/12: la inflación de octubre salía
    en cada reel; ahora un dato que ya salió en uno de los últimos 3 reels no se ofrece de nuevo."""
    lineas = _datos_hoy(lista=True)
    usados = set()
    for r in sorted((r for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado") and not r.get("prueba")),
                    key=lambda r: r.get("programado") or "")[-ultimos:]:
        usados |= _nums(" ".join(str(b.get("voz", "")) for b in (r.get("guion") or {}).get("beats", [])))
    frescos, gastados = [], []
    for l in lineas:
        (gastados if _nums(l) & usados else frescos).append(l)
    return frescos, gastados


# problemas de FORMA: restan nota pero no impiden publicar. Todo lo demás (datos, citas, idioma, palabras prohibidas,
# estructura técnica) sigue frenando el reel.
_FORMA = re.compile(r"La voz tiene \d+ palabras|The voice(over)? has \d+ words|El audio ajeno|Someone else's audio|La primera frase tiene que nombrar|"
                    r"The first sentence must name|Elegiste la noticia|You picked story|Hay un clip mucho mejor|There's a much better clip|There is a much better clip|You chose story|"
                    r"Este reel es de AUDIO REAL|This is a REAL-AUDIO reel|No hay nota de diario|There is no news article", re.I)


def _de_hechos(problema):
    """True si el problema impide publicar (datos, citas, idioma, palabras prohibidas, estructura). False si es solo de forma."""
    return not _FORMA.search(problema)


def aprendido(est, minimo_usos=3):
    """Qué técnicas rinden en NUESTRA página (medido con vistas, retención y comentarios de cada reel)."""
    b = (est.get("brazos") or {}).get("tecnica") or {}
    filas = [(k, v["ok"] / max(0.01, v["ok"] + v["mal"]), int(v.get("usos", 0))) for k, v in b.items() if v.get("usos", 0) >= minimo_usos and (v["ok"] + v["mal"]) > 0]
    if len(filas) < 2:
        return ""
    filas.sort(key=lambda x: -x[1])
    mej = ", ".join("%s (%d%%)" % (k, round(100 * t)) for k, t, _ in filas[:3])
    peo = ", ".join("%s (%d%%)" % (k, round(100 * t)) for k, t, _ in filas[3:][-2:]) or "-"
    return 'WHAT PERFORMS BEST ON OUR PAGE (measured on our reels; use it more): %s. WHAT PERFORMS WORST (avoid it): %s.' % (mej, peo)


def humor_al_aire(horas=30, maximo=6):
    """Ironías y chistes que hicieron reír hoy en las radios/podcasts (para aprender el mecanismo, no para copiarlos)."""
    try:
        from . import temario
        import datetime
        lim = (ahora() - datetime.timedelta(hours=horas)).isoformat()[:19]
        out = []
        for x in reversed(json.load(open(temario.AGENDA, encoding="utf-8"))):
            if str(x.get("fecha", ""))[:19] >= lim:
                out += ["%s (%s)" % (h, x.get("canal", "")) for h in x.get("humor", [])]
            if len(out) >= maximo:
                break
        return out[:maximo]
    except Exception:
        return []


CEBO_FRASE = re.compile(r"\b(comment (below|down|yes|no|if)|drop a comment|smash (the|that) like|hit (the|that) like|share (this|if)|tag a|follow (us|the page|for more)|like and share|send this to|save this|type (yes|1))\b")


def _sin_cebo(txt):
    """Saca del texto de la publicación las frases que piden comentar, compartir, etiquetar o seguir (Meta las castiga
    como 'engagement bait' y baja el alcance de toda la página). El resto queda igual, con sus saltos de línea."""
    if not CEBO_FRASE.search(norm(txt)):
        return txt
    lineas = []
    for lin in txt.split("\n"):
        frases = re.split(r"(?<=[.!?…])\s+", lin)
        quedan = [f for f in frases if not CEBO_FRASE.search(norm(f))]
        if quedan or not lin.strip():
            lineas.append(" ".join(quedan))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip() or txt


def verificar(g, noticia, dur_tipo, c):
    """Devuelve lista de problemas (vacía = guion aprobado)."""
    prob = []
    beats = g.get("beats") or []
    if len(beats) < 3:
        return ["El guion necesita al menos 3 beats."]
    if beats[0].get("visual") != "gancho":
        prob.append("The first beat must be 'gancho'.")
    if beats[-1].get("visual") != "pregunta":
        prob.append("The last beat must be 'pregunta'.")
    fuente = " ".join([noticia["titulo"], noticia.get("resumen", "")] + noticia.get("otros_titulos", []))
    _cc = {}
    try:
        from . import clips as _cl
        _cc = _cl.catalogo()
        fuente += " " + " ".join(" ".join([_cc[b["clip"]]["texto"], _cc[b["clip"]].get("contexto_antes", ""), _cc[b["clip"]].get("contexto_despues", "")])
                                 for b in beats if b.get("visual") == "clip" and b.get("clip") in _cc)
        # 09/12: el nombre del programa y de la radio ("AM 750", "107.9") y todo lo dicho al aire del fragmento elegido cuentan
        # como fuente: antes un número del nombre de la radio hacía rechazar el guion y el reel de las 21:30 no salió
        _ids = {b.get("clip") for b in beats if b.get("visual") == "clip"} | {noticia.get("clip_obligatorio")}
        fuente += " " + " ".join(" ".join(str(_cc[k].get(x, "")) for x in ("canal", "tema", "texto", "contexto_antes", "contexto_despues"))
                                 for k in _ids if k in _cc)
    except Exception:
        pass
    if noticia.get("clip_obligatorio") and not any(b.get("visual") == "clip" and b.get("clip") == noticia["clip_obligatorio"] for b in beats):
        prob.append("This is a REAL-AUDIO reel: it must use clip %s (block {\"visual\": \"clip\", \"clip\": \"%s\"}, with all its parts)." % (noticia["clip_obligatorio"], noticia["clip_obligatorio"]))
    if noticia.get("de_radio") and any(b.get("visual") == "titular" for b in beats):
        prob.append("There is no news article on this topic: don't use the 'titular' block.")
    fuente += " " + " ".join(x[1] for x in (noticia.get("otro_lado") or []))     # lo dicho al aire por el otro lado (atribuido)
    # 09/12 (regla fija): nada de poner palabras en boca de alguien aunque sea SIN comillas ("Cristina decía que…")
    _fn = norm(fuente + " " + " ".join(x[1] for x in (noticia.get("otro_lado") or [])))
    for _t in textos_del_guion(g):
        for _m in re.finditer(r"\b(said|says|claimed|claims|promised|admitted|insisted|swore|argued)\s+that\s+([^.?!]{8,160})", norm(_t)):
            _pal = [w for w in re.findall(r"[a-z]{5,}", _m.group(2))]
            _fw = {w[:5] for w in re.findall(r"[a-z]{5,}", _fn)}
            if len(_pal) >= 2 and sum(1 for w in _pal if w[:5] in _fw) < 0.7 * len(_pal):
                prob.append("You attribute something to someone that isn't in the story or the audio: «%s». Drop it or use something that is in the source." % _m.group(0)[:90])
    hechos = " ".join(c["ia"].get("hechos_historicos", [])) + " " + calendario() + " " + _datos_hoy()
    nums_fuente = {_num_norm(n) for n in _numeros(_con_cifras(fuente + " " + hechos))}
    g0 = norm(str(beats[0].get("voz", "")) + " " + str(g.get("gancho_pantalla", "")))
    if not re.search(PROTAGONISTAS, g0):
        prob.append("The first sentence must name a well-known figure (Trump, the White House, Biden, Kamala, the Democrats, AOC, Newsom, the left, CNN…).")
    # el texto de la publicación y el título de YouTube también se publican: mismas reglas (números, citas, palabras).
    # Los pedidos de interacción ahí se limpian solos (se saca la frase) en vez de tirar el guion.
    if g.get("caption"):
        g["caption"] = _sin_cebo(str(g["caption"]))
    textos = textos_del_guion(g) + [str(g.get("caption", "") or ""), str(g.get("titulo_youtube", "") or "")]
    todo = " ".join(textos)
    _t = tema_ok(g, noticia)
    if _t:
        prob.append(_t)
    # expresiones con números que no son datos ("100% seguro", "24/7", "9/11", "1600 Pennsylvania"): no se verifican.
    # (el 08/12 el episodio de Liberty se rechazó 4 veces por un "100" que era una forma de hablar)
    todo_cifras = _con_cifras(re.sub(r"(?i)\b(1600 pennsylvania|24/7|9/11|50/50|50-50|101\b|100 ?(%|percent|por ciento) (sure|right|wrong|correct|true|honest|seguro|segura|cierto|claro)|"
                                     r"(a|un|al) 100 ?(%|percent|por ciento))", " ", todo))
    for m in NUM.finditer(todo_cifras):
        n = m.group(0)
        suelto = len(n) == 1 and not todo_cifras[m.end():m.end() + 2].strip().startswith("%") and \
                 not re.match(r"\s*(anos|meses|dias|semanas|veces|millones|mil)\b", todo_cifras[m.end():m.end() + 12])
        if _num_norm(n) not in nums_fuente and not suelto:   # 0-9 sueltos se permiten ("3 cosas", "1 de cada 2")
            prob.append("The number '%s' is not in the story or the verified data (careful with year math: use CALENDAR): remove it or use one that is." % n)
    for cita in re.findall(r"[\"“«]([^\"”»]{8,})[\"”»]", todo):
        if norm(cita) not in norm(fuente + " " + hechos):
            prob.append("The quote \"%s\" is not verbatim in the story: don't use quotation marks." % cita[:60])
    from .comun import idioma_mal
    _mal = idioma_mal(todo)
    if _mal:
        prob.append("Everything must be in ENGLISH (no Spanish words at all, not even on screen or in the caption): %s." % ", ".join(_mal[:6]))
    t = " " + norm(todo) + " "
    for p in c["ia"]["palabras_prohibidas"]:
        if re.search(r"\b%s(s|es)?\b" % re.escape(norm(p)), t):
            prob.append("Banned word: '%s'." % p)
    for p in (r"\bcomment (below|down)\b", r"\bdrop a comment\b", r"\bsmash (the|that) like\b", r"\bhit (the|that) like\b",
              r"\bshare this\b", r"\btag a\b", r"\bfollow (us|the page|for more)\b", r"\blike and share\b",
              r"\bsend this to\b", r"\bsave this\b", r"\bcomment (yes|no|if)\b", r"\bshare if\b", r"\btype (yes|1)\b"):
        if re.search(p, t):
            p = p.replace("\\b", "")
            prob.append("Don't ask people to '%s' (Meta cuts reach for that)." % p)
    _usados = {b.get("clip") for b in beats if b.get("visual") == "clip" and b.get("clip") in _cc}
    _pal_clip = sum(int(2.4 * _cc[k].get("dur", 0)) for k in _usados)
    palabras = sum(len(str(b.get("voz", "")).split()) for b in beats)       # solo nuestra voz
    if _pal_clip and _pal_clip > palabras * 1.4:     # 09/12: con frases cortas, un fragmento largo no puede frenar el reel
        prob.append("Someone else's audio can't run longer than our answer: add more of our own take between the parts.")
    for k in _usados:
        n = _cl.partes(_cc[k])
        hay = [b.get("parte") for b in beats if b.get("visual") == "clip" and b.get("clip") == k]
        if n > 1 and hay != list(range(1, n + 1)):
            prob.append("Clip %s has %d parts: use them all in order ('parte': 1 … %d), each in its own block, with your answer in between." % (k, n, n))
        if n == 1 and len(hay) != 1:
            prob.append("Clip %s goes in a single block, without 'parte'." % k)
    lo, hi = DUR_PALABRAS[dur_tipo]
    if _usados:   # con audio real el reel se estira lo que haga falta: no se corta lo bueno
        hi = max(hi, int(_pal_clip * 1.3))
        lo = max(int(lo * 0.45), lo - _pal_clip)     # el audio real ocupa tiempo: nuestra voz necesita menos palabras
    if palabras < lo * 0.75 or palabras > hi * 1.15:
        prob.append("The voiceover has %d words and a '%s' reel needs between %d and %d." % (palabras, dur_tipo, lo, hi))
    from . import clips as _clips
    _disp = _clips.catalogo()
    try:   # siempre el MEJOR material: no se usa un clip mucho peor que el #1 del ranking
        _rk = _clips.ranking()
        _usados_ids = {b.get("clip") for b in beats if b.get("visual") == "clip"}
        _pts = {k: p for k, _, p in _rk}
        _mios = [_pts[x] for x in _usados_ids if x in _pts]
        if _rk and _mios and _rk[0][2] - min(_mios) > 1.5:
            prob.append("There is a much better clip available: #1 %s (score %.1f) vs. the one you used (%.1f). Use #1, or one within 1 point of it." % (_rk[0][0], _rk[0][2], min(_mios)))
    except Exception:
        pass
    for b in beats:
        if b.get("visual") == "clip":
            if b.get("clip") not in _disp:
                prob.append("The 'clip' block must use an id from CLIPS AVAILABLE (this one doesn't exist: %s)." % b.get("clip"))
            b["voz"] = ""
            continue
        if b.get("visual") == "cita":
            cita = str(b.get("cita", "")).strip().strip('"“”«»')
            if len(cita.split()) < 3 or norm(cita) not in norm(fuente):
                prob.append("The 'cita' must be a VERBATIM sentence from the story, copied exactly (this one isn't there: \"%s\")." % cita[:60])
            if not str(b.get("autor", "")).strip():
                prob.append("The 'cita' needs 'autor' (who said it).")
        if not str(b.get("voz", "")).strip():
            prob.append("There's a beat without 'voz'.")
        if b.get("visual") not in VISUALES + ["gancho", "pregunta"]:
            b["visual"] = "ironia"
        if b.get("visual") == "dato" and not b.get("valor"):
            b["visual"] = "ironia"
        if b.get("visual") == "comparacion" and not (isinstance(b.get("izq"), dict) and isinstance(b.get("der"), dict)):
            b["visual"] = "ironia"
        if b.get("visual") == "lista" and not b.get("items"):
            b["visual"] = "ironia"
    return sorted(set(prob), key=prob.index)


# ---------------------------------------------------------------------------
# IA (Gemini, gratis)
# ---------------------------------------------------------------------------
def _gemini(prompt, c, sistema=None):
    """Prueba cada modelo con cada una de las 3 claves gratis: antes usaba solo la primera y, cuando se le acababa el cupo
    del día (09/12), no salía ningún reel aunque las otras dos claves estaban sin usar."""
    claves = [k for k in dict.fromkeys(os.environ.get(n, "").strip() for n in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")) if k]
    if not claves:
        raise RuntimeError("sin GEMINI_API_KEY")
    errores = []
    for n_clave, key in enumerate(claves, 1):
     for modelo in c["ia"]["modelos_gemini"]:
      for vuelta in range(2):   # si el modelo está saturado (503/500) se reintenta una vez
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
        body = {"systemInstruction": {"parts": [{"text": sistema or SISTEMA}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": c["ia"].get("temperatura", 0.9), "responseMimeType": "application/json"}}
        try:
            r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=120)
            if r.status_code in (404, 400) and "model" in r.text.lower():
                errores.append("%s no existe" % modelo); break
            if r.status_code == 429:
                errores.append("%s: cupo gratis agotado (clave %d)" % (modelo, n_clave)); break
            if r.status_code in (500, 502, 503) and vuelta == 0:
                errores.append("%s: saturado (%d), reintento" % (modelo, r.status_code))
                import time; time.sleep(20); continue
            r.raise_for_status()
            partes = r.json()["candidates"][0]["content"]["parts"]
            txt = "".join(p.get("text", "") for p in partes if not p.get("thought"))
            txt = re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip()
            return json.loads(txt), modelo
        except Exception as e:
            errores.append("%s: %s" % (modelo, str(e)[:160])); break
    raise RuntimeError(" | ".join(errores) or "Gemini no respondió")


def _aprendido_para_prompt(est):
    pub = [r for r in est["reels"].values() if r.get("estado") == "publicado" and r.get("puntaje") is not None and r.get("guion")]
    pub.sort(key=lambda r: -r["puntaje"])
    lin = []
    if len(pub) >= 4:
        lin.append("HOOKS THAT WORKED BEST ON THE PAGE (copy the energy, not the words):")
        lin += ['- "%s" (score %.2f, %s comments)' % (r["guion"]["beats"][0]["voz"], r["puntaje"],
                (r.get("metricas_72h") or r.get("metricas_24h") or {}).get("comments", "?")) for r in pub[:5]]
        lin.append("HOOKS THAT WORKED WORST (avoid that style):")
        lin += ['- "%s" (score %.2f)' % (r["guion"]["beats"][0]["voz"], r["puntaje"]) for r in pub[-3:]]
    desc = [r for r in est["reels"].values() if r.get("estado") == "descartado" and r.get("motivo_descarte")]
    if desc:
        lin.append("THE PAGE OWNER REJECTED THESE SCRIPTS (keep this in mind):")
        for r in desc[-6:]:
            lin.append('- "%s" → reason: %s' % ((r.get("guion") or {}).get("beats", [{}])[0].get("voz", "?"), r["motivo_descarte"][:150]))
    return "\n".join(lin)


def hechos_frescos(est, c, ultimos=6, minimo=4):
    """Los hechos históricos que NO salieron en los últimos reels (el 08 y 09/12, 3 de 4 reels volvían a los bolsos de
    José López). Un hecho cuenta como usado si 3 de sus palabras distintivas aparecen en un guion reciente."""
    import re as _re
    hechos = list(c["ia"].get("hechos_historicos") or [])
    recientes = sorted((r for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado")
                        and r.get("guion") and not r.get("prueba")), key=lambda r: r.get("programado") or "")[-ultimos:]
    texto = norm(" ".join(json.dumps(r["guion"], ensure_ascii=False) for r in recientes))
    _gen = {"ultimo", "segun", "mientras", "durante", "antes", "contra", "resto", "poder", "amigos", "causa", "causas",
            "millones", "dolares", "oficial", "volvio", "general", "cuatro", "entre", "ningun", "anual", "gobierno", "fueron",
            "president", "during", "after", "their", "which", "where", "while", "about", "years", "million", "billion"}
    toks = {h: {w for w in _re.findall(r"[a-z0-9ñ]{5,}", norm(h))} - _gen for h in hechos}
    df = {}
    for ws in toks.values():
        for w in ws:
            df[w] = df.get(w, 0) + 1
    def usado(h):      # sus palabras PROPIAS (las que no tiene ningún otro hecho): bolsos, convento, ciccone, vacunatorio…
        propias = [w for w in toks[h] if df[w] == 1]
        return sum(1 for w in propias if w in texto) >= 2
    gastados = [h for h in hechos if usado(h)]
    frescos = [h for h in hechos if h not in gastados]
    if len(frescos) < minimo:          # siempre quedan opciones: vuelven los menos recientes
        frescos += gastados[:minimo - len(frescos)]
        gastados = [h for h in gastados if h not in frescos]
    return frescos, gastados


def _prompt(cands, elec, est, problemas=None, previo=None):
    lo, hi = DUR_PALABRAS[elec["duracion"]]
    from .comun import cfg as _cfg
    c = _cfg()
    opos = set(c["noticias"].get("medios_opositores", []))
    partes = ["ANGLE FOR THIS REEL: " + ANGULOS[elec.get("angulo", "noticia")], "",
              ("ARGENTINA IN THIS REEL: allowed ONE short line only if the story is about economy/spending/inflation; otherwise leave it out."
               if elec.get("argentina") else "ARGENTINA IN THIS REEL: do NOT mention Argentina, Milei or Argentines at all."), "",
              "TODAY'S NEWS. RULE: pick the story with the HIGHEST POTENTIAL score (it already combines freshness, coverage, controversy, what's trending and what angers people on the big channels). Pick a lower one ONLY if the top one can't make a good, factual reel:"]
    for i, n in enumerate(cands):
        marca = " [OPPOSITION]" if any(f in opos for f in n["fuentes"]) else ""
        partes.append("[%d]%s POTENTIAL %.2f · %s · %s (%d outlets) · topic: %s\n    Summary: %s\n    Other headlines: %s" % (
            i, marca, n.get("puntaje", 0), n["titulo"], ", ".join(n["fuentes"][:4]), len(n["fuentes"]), n["tema"], n.get("resumen") or "-", " | ".join(n.get("otros_titulos", [])) or "-"))
        if n.get("en_radio"):
            partes.append("    BEING DISCUSSED ON SHOWS TODAY: " + ", ".join(n["en_radio"]) + " (people have this on their minds)")
        if n.get("pista_video"):
            partes.append("    VIRAL VIDEO ON THIS TOPIC (watched by our AI; use it ONLY to pick the angle and the hook, NOT as a source: "
                          "facts and quotes must come from the story): " + n["pista_video"][:900])
    if elec.get("angulo") == "clip":
        from . import clips
        _ob = cands[0].get("clip_obligatorio") if cands else None
        _cat_cl = clips.catalogo()
        if _ob in _cat_cl:
            _cx = _cat_cl[_ob]
            if _cx.get("contexto_antes") or _cx.get("contexto_despues"):
                partes += ["", "ON-AIR CONTEXT (what was being said before and right after; use it to understand the argument and enrich the script: who was fighting whom, what was at stake. Attribute anything you take from here: 'they said on air that…'; verbatim quotes ONLY from the clip):", "Before: " + (_cx.get("contexto_antes") or "-"), "After: " + (_cx.get("contexto_despues") or "-")]
            partes += ["", clips.para_el_guion({_ob: _cat_cl[_ob]}),
                       "MANDATORY: this reel is built AROUND this clip (%s): it must play, all its parts, and the rest of the script answers it." % _ob]
            if cands[0].get("otro_lado"):
                partes += ["", "WHAT THE OTHER SIDE SAID ABOUT THIS SAME TOPIC (automatic transcript of other shows/podcasts; may contain recognition errors). Pick the strongest thing they said and REBUT IT with concrete facts from TODAY (TODAY'S OFFICIAL DATA and numbers from today's stories). Attribute it to the show ('on <show> they claimed…'); don't quote it verbatim unless it's exactly here:"] + ["- %s: %s" % (x[0], x[1]) for x in cands[0]["otro_lado"]]
            if cands[0].get("de_radio"):
                partes += ["There is no news article about this: the only known facts are what was said on air (in the clip text). "
                           "Don't make up facts that aren't there or in the FACTS/DATA below, and do NOT use the 'titular' block (there's no article to show)."]
        else:
            partes += ["", clips.para_el_guion(clips.disponibles())]
    partes += ["", "CALENDAR (don't do year math yourself; use this): " + calendario()]
    _dh, _dg = datos_frescos(est)
    if _dh:
        partes += ["", "TODAY'S OFFICIAL DATA (verified; you may use these exactly as written, with the exact numbers). Use a data point ONLY if it "
                   "relates to the reel's topic: if the topic isn't economic, don't stuff in inflation, gas or jobs numbers as filler:"] + ["- " + x for x in _dh]
    if _dg:
        partes += ["DO NOT REPEAT these data points: they were already in recent reels and viewers get tired of them: " + " · ".join(_dg)]
    if c["ia"].get("hechos_historicos"):
        frescos, gastados = hechos_frescos(est, c)
        partes += ["", "VERIFIED HISTORICAL FACTS (the only past facts you may use, exactly as written):"]
        partes += ["- " + h for h in frescos]
        if gastados:
            partes += ["(DO NOT use these, they already appeared in the latest reels and people get tired of the same thing: "
                       + " | ".join(h[:70] + "…" for h in gastados) + ")"]
    partes += ["",
               "STYLE FOR THIS REEL (chosen by the system based on what has been working):",
               "- Tone: " + TONOS[elec["tono"]],
               "- Hook: " + GANCHOS[elec["gancho"]],
               "- Ending: " + CIERRES[elec["cierre"]],
               "- Length: between %d and %d words of voiceover in total." % (lo, hi), ""]
    if True:   # el primer bloque siempre lleva foto: el catálogo va en todos los guiones
        from . import imagenes
        bl = imagenes.para_el_guion(imagenes.catalogo())
        if bl:
            partes += [bl, ""]
    from . import termometro
    tm = termometro.para_el_guion()
    if tm:
        partes += [tm, ""]
    try:
        from . import estudio
        es = estudio.para_el_guion(c=c)
        if es:
            partes += [es, ""]
    except Exception:
        pass
    ap = _aprendido_para_prompt(est)
    if ap:
        partes += [ap, ""]
    _ap = aprendido(est)
    if _ap:
        partes += ["", _ap]
    _hu = humor_al_aire()
    if _hu:
        partes += ["", 'IRONIES AND JOKES THAT GOT LAUGHS ON AIR TODAY (learn the MECHANISM: exaggeration, absurd comparison, flipping their words; do NOT copy or attribute them):'] + ["- " + x for x in _hu]
    partes.append(MODELOS)
    partes.append(FORMATO)
    if problemas:
        partes += ["", "YOUR PREVIOUS SCRIPT WAS REJECTED BY THE FACT-CHECKER. Fix this and return the full JSON:"] + ["- " + p for p in problemas]
        partes += ["Previous script:", json.dumps(previo, ensure_ascii=False)[:4000]]
    return "\n".join(partes)


# ---------------------------------------------------------------------------
# PLANTILLAS (si no hay IA)
# ---------------------------------------------------------------------------
REMATES = {
    "economia": ["Somewhere, a cable-news economist is quietly deleting last year's recession forecast.",
                 "The people who said this was impossible are awfully quiet today.",
                 "Funny how the numbers never make the evening news when they look like this."],
    "democratas": ["Same playbook, new talking points.",
                   "The memory is selective. The archives are not.",
                   "The strange part isn't the news. It's that they still act surprised."],
    "inmigracion": ["Turns out enforcing the law was an option all along.",
                    "Four years of 'nothing can be done'. And then something was done."],
    "seguridad": ["Law and order. Two words some people still find offensive.",
                  "Turns out enforcing the law works. Who knew?"],
    "cultura": ["Most people just want common sense back. Wild concept, apparently.",
                "The outrage cycle lasted about as long as the hashtag."],
    "politica": ["Washington is nervous. And it shows.",
                 "While some people govern, others write press releases.",
                 "And not long ago, nobody gave this a chance."],
}
GANCHOS_PLANTILLA = {
    "pregunta_incomoda": "Should someone tell the Democrats about this?",
    "dato_shock": "This one is going to sting in Washington.",
    "mientras_tanto": "While they complain, others get to work.",
    "te_acordas": "Remember when they said this would never happen?",
    "spoiler": "Spoiler: the establishment won't like this.",
}
PREGUNTAS = {
    "pregunta_directa": ("So what do you think? Are we heading in the right direction?", "RIGHT DIRECTION OR NOT?"),
    "eleccion_binaria": ("Common sense or back to the old ways. Which side are you on?", "COMMON SENSE OR OLD WAYS?"),
    "desafio_dato": ("If you've got a fact that says otherwise, I'm listening.", "GOT A BETTER FACT?"),
    "dedicatoria": ("This one's for everyone who said it couldn't be done. Still think so?", "STILL THINK SO?"),
}


def plantilla(n, elec):
    remates = REMATES.get(n["tema"], REMATES["politica"])
    voz_p, pant_p = PREGUNTAS[elec["cierre"]]
    beats = [{"visual": "gancho", "voz": GANCHOS_PLANTILLA[elec["gancho"]]},
             {"visual": "titular", "voz": "%s. Reported by %s." % (n["titulo"].rstrip("."), n["fuente"]), "titular": n["titulo"]}]
    if len(n["fuentes"]) > 1:
        beats.append({"visual": "lista", "voz": "And it's not just one outlet: %d of them picked it up." % min(9, len(n["fuentes"])),
                      "items": n["fuentes"][:3]})
    beats.append({"visual": "ironia", "voz": random.choice(remates), "pantalla": "MEANWHILE…", "sello": "OOPS"})
    beats.append({"visual": "pregunta", "voz": voz_p, "pantalla": pant_p})
    return {"elegida": 0, "gancho_pantalla": GANCHOS_PLANTILLA[elec["gancho"]].upper()[:48], "beats": beats,
            "caption": "%s 👀\n\n%s\n\n%s 👇" % (n["titulo"], random.choice(remates), voz_p), "hashtags": [],
            "titulo_youtube": n["titulo"][:80], "_plantilla": True}


# ---------------------------------------------------------------------------
def _hay_clips():
    try:
        from . import clips
        return bool(clips.disponibles())
    except Exception:
        return False


def elegir_estilo(est, c, forzar=None):
    durs = list(c["video"]["duraciones"])
    for k, v in c["video"].get("ventaja_inicial", {}).items():   # ventaja de arranque (una sola vez)
        b = aprender._brazo(est, "duracion", k)
        if not b.get("sembrado"):
            b["ok"] += v; b["sembrado"] = True
    # el audio real (radio/podcast) arranca con ventaja: "¿escuchaste lo que dijo…?" retiene y genera debate.
    # Si después rinde peor que los otros ángulos, el aprendizaje lo baja solo.
    for k, v in c["video"].get("ventaja_angulo", {"clip": 2.0}).items():
        b = aprender._brazo(est, "angulo", k)
        if not b.get("sembrado"):
            b["ok"] += v; b["sembrado"] = True
    e = {"tono": aprender.elegir(est, "tono", list(TONOS)),
         "gancho": aprender.elegir(est, "gancho_tipo", list(GANCHOS)),
         "cierre": aprender.elegir(est, "cierre", list(CIERRES)),
         "duracion": aprender.elegir(est, "duracion", durs),
         "angulo": aprender.elegir(est, "angulo", [a for a in ANGULOS if (a != "clip" or _hay_clips()) and (a != "antes_ahora" or _datos_hoy())])}
    import random
    e["argentina"] = random.random() < float(c.get("ia", {}).get("prob_argentina", 0.1))
    # a VERY good (8+) and fresh (under 6 h) podcast/radio clip doesn't get to expire: the next reel uses it
    if not (forzar or {}).get("angulo"):
        try:
            from . import clips
            lim = (ahora() - __import__("datetime").timedelta(hours=6)).isoformat()[:19]
            disp = clips.disponibles().values()
            if any(float(v.get("nota") or 0) >= float(c["video"].get("clip_nota_urgente", 9)) and str(v.get("fecha", ""))[:19] >= lim for v in disp):
                e["angulo"] = "clip"
            # LA RADIO PRIMERO (decisión del dueño, 09/12): si hay un fragmento bueno sin usar, el reel se arma con él
            elif c["video"].get("radio_primero", True) and any(float(v.get("nota") or 0) >= float(c["video"].get("clip_nota_rotacion", 7)) for v in disp):
                e["angulo"] = "clip"
            # VARIEDAD: el audio real (radio/podcast) es lo más atractivo y lo que menos se repite. Si en los últimos
            # 3 reels no hubo ninguno con clip y hay un fragmento bueno (nota 7+), este reel se arma con audio real.
            elif any(float(v.get("nota") or 0) >= float(c["video"].get("clip_nota_rotacion", 7)) for v in disp):
                ult = sorted((r for r in est.get("reels", {}).values()
                              if r.get("estado") in ("pendiente", "aprobado", "publicado") and not r.get("prueba")),
                             key=lambda r: r.get("programado") or "")[-3:]
                if len(ult) == 3 and not any(b.get("visual") == "clip" for r in ult for b in (r.get("guion") or {}).get("beats", [])):
                    e["angulo"] = "clip"
                    log("Variedad: 3 reels seguidos sin audio real → este va con un clip de radio/podcast")
        except Exception:
            pass
    e.update(forzar or {})
    return e


# ---------------------------------------------------------------------------
# CONTROL DE CALIDAD (09/12): el guion se pone nota antes de publicarse; si saca menos de 7, se reescribe
# ---------------------------------------------------------------------------
JUEZ = 'You are the toughest editor of political short-form video in America. Here\'s the script of a 30-90 second vertical reel.\nScore it from 1 to 10 with this rubric (10 = impossible to stop watching, like the best channels):\n1. HOOK (0-2): max 14 words, names someone well known, sets up a clash and opens a question that pays off at the end.\n2. SPINE (0-2): built around what was said on air or a named conflict; NOT a news-article summary.\n3. PACE (0-2): one idea per block, short sentences, zero filler, no empty or repeated block; each block raises the stakes.\n4. COMEBACK (0-2): rebuts or lands with concrete, current facts (not the same old story), with irony that\'s actually funny.\n5. ENDING (0-2): the strongest beat near the end, the last line loops back to the first, and the question is easy to answer on a phone.\nBe harsh: a correct but flat script is a 5. Return ONLY JSON:\n{"nota": <number>, "fallas": ["<specific flaw>", ...], "arreglos": ["<how to fix it, concretely: which line to change and why>", ...], "tecnicas": [<from this list, the ones the script REALLY uses: curiosidad, sentencia, directo, repeticion, chicana, giro, audio_respuesta, cierre_sentencia, comparacion_datos, humor_absurdo>]}'


def _calidad(g, n, elec, c):
    """Lista de problemas de calidad (vacía = aprobado). Primero controles fijos (gratis); después la nota de la IA.
    Si la IA no responde, el guion pasa igual: el control nunca deja sin reel."""
    beats = g.get("beats") or []
    prob = []
    voz0 = str(beats[0].get("voz", "")) if beats else ""
    if len(voz0.split()) > 16:
        prob.append('The hook has %d words: max 14. Open on the punch: a name, a clash, a promise.' % len(voz0.split()))
    for b in beats:
        v = str(b.get("voz", "") or "")
        for fr in re.split(r"(?<=[.!?…])\s+", v):
            if len(fr.split()) > 24:
                prob.append('Sentence too long in block \'%s\' ("%s..."): split it into 4-12 word sentences.' % (b.get("visual"), fr[:60])); break
        if b.get("visual") == "lista" and len(b.get("items") or []) < 2:
            prob.append("The 'lista' block needs at least 2 items; if there aren't any, drop it.")
        if b.get("visual") == "comparacion" and not ((b.get("izq") or {}).get("valor") and (b.get("der") or {}).get("valor")):
            prob.append("The 'comparacion' block needs both values (izq and der); if there's no data, drop it.")
    for b in beats:
        _r = re.search(r"\b(so,|basically|today i'?m bringing you|as we all know|as we know|look what happened|let me tell you|hold up|hold on a second|wait a second|^pause\b)", str(b.get("voz", "")).lower())
        if _r:
            prob.append('Filler that wastes seconds: «%s». Open straight on the punch.' % _r.group(0))
    if beats and (str(beats[-1].get("voz", "")).count("?") > 1 or str(beats[-1].get("voz", "")).count("¿") > 1):
        prob.append('The final question must be ONE question, easy to answer (yes/no or pick one).')
    _sin_foto = [b.get("visual") for b in beats if b.get("visual") not in ("clip",) and not b.get("imagen")]
    if len(_sin_foto) > 1:
        prob.append("Photos missing in %d blocks (%s): every block gets the photo of the person or place it's about." % (len(_sin_foto), ", ".join(_sin_foto[:4])))
    if beats and not beats[0].get("imagen"):
        prob.append("The hook has no photo: it must show the well-known protagonist being discussed.")
    # 12/10 MEASURED on US talk shows (not opinion): ~4.4 'you' per minute and ~1 question per minute.
    _all = " ".join(str(b.get("voz", "")) for b in beats if b.get("visual") != "clip")
    if beats and len(re.findall(r"\byou\b", _all, re.I)) < 3:
        prob.append("Talk to the viewer: say 'you' at least 3 times ('Look at this number', 'You paid for that'). Top hosts do it 4-5 times a minute (measured); this script does it %d times." % len(re.findall(r"\byou\b", _all, re.I)))
    if _all.count("?") > 2:
        prob.append("Too many questions (%d): top hosts ask about 1 a minute (measured). Keep at most the hook question and the final one; turn the rest into statements." % _all.count("?"))
    if beats and len(str(beats[-1].get("voz", "")).split()) > 18:
        prob.append('The final question is too long: max 18 words, easy to answer (yes/no or pick one).')
    if prob:
        g["_nota_calidad"] = max(3.0, 6.5 - 0.5 * len(prob))     # aproximada: no llega a 7 mientras tenga estas fallas
        return prob[:5]
    if not c["ia"].get("control_calidad", True):
        return []
    minima = float(c["ia"].get("nota_minima_guion", 7))
    try:
        txt = json.dumps({"noticia": n.get("titulo", ""), "angulo": elec.get("angulo"),
                          "beats": [{k: b.get(k) for k in ("visual", "voz", "pantalla", "items", "valor", "etiqueta", "clip") if b.get(k)} for b in beats]},
                         ensure_ascii=False)
        r, _m = _gemini(txt, c, sistema=JUEZ)
        nota = float(r.get("nota") or 0)
        g["_nota_calidad"] = nota
        g["_tecnicas"] = [t for t in (r.get("tecnicas") or []) if t in ['curiosidad', 'sentencia', 'directo', 'repeticion', 'chicana', 'giro', 'audio_respuesta', 'cierre_sentencia', 'comparacion_datos', 'humor_absurdo']][:6]     # para medir qué técnica rinde
        log('Script quality check: %.1f/10 · %s' % (nota, "; ".join(r.get("fallas") or [])[:300]))
        if nota >= minima:
            return []
        return ['QUALITY %.1f/10 (minimum %.0f). Rewrite it fixing this: %s' % (nota, minima, " | ".join((r.get("arreglos") or r.get("fallas") or [])[:5]))]
    except Exception as e:
        log('Quality check unavailable (%s): the script passes anyway' % str(e)[:150])
        return []


class SinIA(RuntimeError):
    pass


def _reparar(g, problemas):
    """Si el verificador solo objetó números o citas sueltas, arregla el guion en vez de tirarlo (y quedarse sin reel):
    saca los bloques del medio que los tienen y, en la apertura y el cierre, SOLO la frase con el dato sin respaldo.
    (09/12: un "60" en el gancho hizo caer los 3 guiones de la ola y la tarea terminó en error.)"""
    import copy
    nums = re.findall(r"(?:El número|The number) '([^']+)'", " ".join(problemas))
    citas = re.findall(r"(?:La cita|The quote) \"([^\"]+)\"", " ".join(problemas))
    otros = [p for p in problemas if not re.match(r"(El número|The number|La cita|The quote|La voz tiene|The voiceover has)", p)]
    if otros or not (nums or citas):
        return None
    malo = lambda t: any(re.search(r"(?<![\w.,])%s(?![\w])" % re.escape(n), str(t)) for n in nums) or any(ci[:40] in str(t) for ci in citas)
    g2 = copy.deepcopy(g)
    beats = g2.get("beats", [])
    fuera = set()
    for i, b in enumerate(beats):
        if not malo(json.dumps(b, ensure_ascii=False)):
            continue
        if 0 < i < len(beats) - 1:
            fuera.add(i); continue
        frases = re.split(r"(?<=[.!?…])\s+", str(b.get("voz", "")))
        quedan = [f for f in frases if not malo(f)]
        if not quedan or len(" ".join(quedan).split()) < 6:
            return None
        b["voz"] = " ".join(quedan)
        for k in ("pantalla", "titular", "valor", "etiqueta"):
            if b.get(k) and malo(b[k]):
                b.pop(k, None)
        if b.get("items"):
            b["items"] = [x for x in b["items"] if not malo(x)]
        if malo(json.dumps(b, ensure_ascii=False)):
            return None
    if len(fuera) > max(2, len(beats) // 3):
        return None
    g2["beats"] = [b for i, b in enumerate(beats) if i not in fuera]
    for k in ("gancho_pantalla", "caption", "titulo_youtube"):
        v = str(g2.get(k, ""))
        if v and malo(v):
            if k == "caption":   # línea por línea: se saca solo la frase con el dato, el resto queda con su formato
                v = "\n".join(" ".join(f for f in re.split(r"(?<=[.!?…])\s+", lin) if not malo(f)) for lin in v.split("\n")).strip()
                v = re.sub(r"\n{3,}", "\n\n", v)
            else:
                v = " ".join(w for w in v.split() if not malo(w))
            if len(v.split()) < 2:
                return None
            g2[k] = v
    return g2


def _corto_aceptable(problemas):
    """Un guion apenas corto (80% del mínimo o más) se acepta si es lo único que falta."""
    for p in problemas:
        m = re.match(r"(?:La voz tiene|The voiceover has) (\d+) .*?(\d+) (?:y|and) (\d+)", p)
        if not m or int(m.group(1)) < 0.8 * int(m.group(2)):
            return False
    return True


# nombres que la IA a veces escribe mal (09/12: salió "KITCHNERISMO" en una portada)
ORTOGRAFIA = [(r"(?i)\bkitch?ne?r", "Kirchner"), (r"(?i)\bkichner", "Kirchner"), (r"(?i)\bkirchnner", "Kirchner"),
              (r"(?i)\bkicil+of+\b", "Kicillof"), (r"(?i)\bmiley\b", "Milei"), (r"(?i)\bvillaruel\b", "Villarruel"),
              (r"(?i)\bbulrich\b", "Bullrich"), (r"(?i)\bocasio[- ]cortes\b", "Ocasio-Cortez"), (r"(?i)\bshumer\b", "Schumer")]


def _ortografia(g):
    def arreglar(s):
        for pat, bien in ORTOGRAFIA:
            s = re.sub(pat, lambda m: bien.upper() if m.group(0).isupper() else bien, s)
        return s
    def rec(x):
        if isinstance(x, str):
            return arreglar(x)
        if isinstance(x, list):
            return [rec(y) for y in x]
        if isinstance(x, dict):
            return {k: (rec(v) if k not in ("imagen", "extras", "clip", "visual") else v) for k, v in x.items()}
        return x
    return rec(g)


VACIAS = set("""el la los las un una unos unas del al de en con por para sin sobre tras entre que como pero mas muy ya hoy este esta estos
estas ese esa eso fue era son ser tiene tienen hace dijo dice segun nuevo nueva nuevos nuevas otra otro tambien despues antes
the and for with from that this these those after before over into about says said will would could have has had their they
them were been being new news what when where which while just than then more most should next here latest""".split())
ALIAS = {"aoc": "alexandria ocasio cortez", "cfk": "cristina kirchner", "rfk": "robert kennedy", "potus": "trump", "lla": "libertad avanza"}


def tema_ok(g, n):
    """El guion tiene que hablar de la noticia elegida (09/12: la noticia era el riesgo país y el guion contó lo de José López:
    fuente, portada y video no tenían nada que ver). Devuelve el problema o None."""
    titulo = norm(str(n.get("titulo", "")))
    claves = [w for w in re.findall(r"[a-z0-9]+", titulo) if len(w) >= 4 and w not in VACIAS]
    if len(claves) < 2:
        return None
    texto = norm(" ".join(textos_del_guion(g)) + " " + str(g.get("gancho_pantalla", "")) + " " + str(g.get("caption", "")))
    texto += " " + " ".join(v for k, v in ALIAS.items() if re.search(r"\b%s\b" % k, texto))
    pal = set(re.findall(r"[a-z0-9]+", texto))
    raiz = lambda w: w[:5] if len(w) > 5 else w
    raices = {raiz(w) for w in pal}
    hits = [w for w in dict.fromkeys(claves) if w in pal or raiz(w) in raices]
    if not hits:
        return ("El guion no habla de la noticia elegida («%s»): contá ESA noticia (podés compararla con otra cosa, pero el tema "
                "central tiene que ser ese)." % n.get("titulo", "")[:120])
    return None


def escribir(est, cands, elec, c=None, permitir_plantilla=True):
    """Devuelve (guion, noticia, info). Si no hay IA: plantilla, o SinIA si no se permite (en producción
    un reel de plantilla rinde poco: es mejor esperar al próximo turno)."""
    c = c or cfg()
    if not cands:
        raise RuntimeError("No hay noticias candidatas (¿corrió el radar?)")
    problemas, previo = None, None
    mejor = None      # (nota, guion, noticia, info): el mejor guion VERIFICADO de todos los intentos
    _n_int = int(c["ia"].get("intentos_guion", 4))
    for intento in range(_n_int):
        try:
            g, modelo = _gemini(_prompt(cands, elec, est, problemas, previo), c)
        except RuntimeError as e:
            if not permitir_plantilla:
                raise SinIA(str(e))
            log("IA no disponible (%s): uso plantilla" % e)
            break
        idx = g.get("elegida", 0)
        try:
            idx = int(idx)          # la IA a veces devuelve "2" (texto): antes caía en la noticia [0] y el guion no coincidía
        except (TypeError, ValueError):
            idx = 0
        g["elegida"] = idx
        n = cands[idx] if 0 <= idx < len(cands) else cands[0]
        problemas = verificar(g, n, elec["duracion"], c)
        try:   # LO MEJOR: no se elige una noticia mucho más floja que la de mayor potencial (menos del 75 % de la mejor)
            _mejor = max(range(len(cands)), key=lambda i: cands[i].get("puntaje", 0))
            _pm, _pe = cands[_mejor].get("puntaje", 0), n.get("puntaje", 0)
            if intento < _n_int - 1 and n is not cands[_mejor] and _pm > 0 and _pe < 0.75 * _pm:
                problemas.append("You picked story [%d] (potential %.2f) but [%d] has much more potential (%.2f): pick [%d] or one close to it, unless it truly cannot make a good reel with facts." % (idx, _pe, _mejor, _pm, _mejor))
        except Exception:
            pass
        if not elec.get("argentina") and re.search(r"argentin|milei", " ".join(b.get("voz", "") for b in g.get("beats", [])), re.I):
            problemas.append("Don't mention Argentina, Milei or Argentines in this reel: stick to US politics.")
        from . import imagenes
        _cat = imagenes.catalogo()
        imagenes.validar(g, _cat if elec.get("imagenes") == "con" else {})
        if elec.get("imagenes") == "con":
            try:
                from . import bancos
                _cat = bancos.completar_guion(g, _cat)
            except Exception as e:
                log("Bancos de imágenes no disponibles:", e)
        else:
            for _b in g.get("beats", []):
                _b.pop("buscar_imagen", None)
        imagenes.foto_en_gancho(g, _cat)
        if elec.get("imagenes") == "con":
            try:
                _cat = imagenes.mejorar(g, _cat)
            except Exception as e:
                log("Comparación de fotos no disponible:", e)
            try:
                _cat = imagenes.coherencia(g, _cat, n.get("titulo", "") + " " + n.get("resumen", ""))
            except Exception as e:
                log("Revisión de coherencia de fotos no disponible:", e)
            try:
                _cat = imagenes.variar(g, _cat)
            except Exception as e:
                log("Variedad de fotos no disponible:", e)
        if g.get("es_humor") or elec.get("angulo") == "cuento":
            g["es_humor"] = True
        if not problemas and not g.get("_plantilla"):
            # 09/12: no se publica "el que pasó el verificador en el último intento", sino el de MEJOR nota; y se sigue
            # optimizando mientras no llegue a la mínima (nunca se deja de publicar por la nota: solo por datos falsos)
            problemas = _calidad(g, n, elec, c)
            _nota = g.get("_nota_calidad", 10.0 if not problemas else 0.0)
            if mejor is None or _nota > mejor[0]:
                mejor = (_nota, g, n, {"motor": modelo, "intentos": intento + 1, "nota": _nota})
            if problemas:
                log('Quality check asks for a rewrite: ' + "; ".join(problemas)[:300])
                previo = g
                continue
        if not problemas:
            log("Guion aprobado por el verificador (%s, intento %d)" % (modelo, intento + 1))
            try:
                from . import fotos
                fotos.registrar_pedido(est, g.get("foto_que_falta"))
            except Exception as e:
                log("Pedido de foto no registrado:", e)
            return _ortografia(g), n, {"motor": modelo, "intentos": intento + 1}
        # 09/12: SOLO los problemas de DATOS (cifras, citas o frases sin respaldo) impiden publicar. Los de FORMA (largo, nombre
        # en la primera frase, audio largo, noticia elegida…) restan nota: el guion queda como candidato y, si ninguno es
        # perfecto, sale el de mejor nota. Antes un problema de forma en los 4 intentos dejaba el horario sin reel.
        if not g.get("_plantilla") and not [p for p in problemas if _de_hechos(p)]:
            _calidad(g, n, elec, c)
            _nota = float(g.get("_nota_calidad", 6.0)) - 1.0 * len(problemas)
            if mejor is None or _nota > mejor[0]:
                mejor = (_nota, g, n, {"motor": modelo, "intentos": intento + 1, "nota": _nota, "forma": problemas[:4]})
        g2 = _reparar(g, problemas)
        if g2 is not None:
            p2 = verificar(g2, n, elec["duracion"], c)
            if not p2 or _corto_aceptable(p2):
                log("Guion reparado: saqué los datos sin respaldo (%s, intento %d)" % (modelo, intento + 1))
                return _ortografia(g2), n, {"motor": modelo, "intentos": intento + 1, "reparado": True}
        log("Verificador rechazó el guion (intento %d): %s" % (intento + 1, "; ".join(problemas[:4])))
        previo = g
    _piso = float(c["ia"].get("nota_piso", 6))
    if mejor is not None and mejor[0] < _piso:
        # 09/12, pedido del dueño: "un puntaje así no puede salir". Por debajo del piso no se publica: se reintenta en la
        # próxima pasada (con noticias y audio más frescos) en vez de sacar un reel flojo.
        log('The best script scored %.1f/10, below the %.1f floor: not published, retrying on the next pass' % (mejor[0], _piso))
        mejor = None
        if not permitir_plantilla:
            raise SinIA('ningún guion llegó al puntaje mínimo para publicar')
    if mejor is not None:
        log('None reached the minimum score: publishing the BEST verified script (%.1f/10, attempt %d)' % (mejor[0], mejor[3]["intentos"]))
        try:
            from . import fotos
            fotos.registrar_pedido(est, mejor[1].get("foto_que_falta"))
        except Exception:
            pass
        return _ortografia(mejor[1]), mejor[2], mejor[3]
    if not permitir_plantilla:
        raise SinIA("el verificador rechazó todos los guiones de la IA (datos sin respaldo)")
    n = cands[0]
    g = plantilla(n, elec)
    pr = [p for p in verificar(g, n, elec["duracion"], c) if "palabras" not in p]
    if pr:
        log("Aviso plantilla:", pr)
    return g, n, {"motor": "plantilla", "intentos": 0}
