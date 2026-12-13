# -*- coding: utf-8 -*-
"""
CANAL · la personalidad de cada página. Un solo código para todos los canales; cada canal es independiente (su propio
repositorio, cuentas, claves, reglas, datos y horarios) y lo que lo distingue está acá.

12/12 (dueño): "todos deben ser totalmente independientes". Tres cosas separadas que antes se mezclaban en "idioma":
  · CANAL (config.json → "canal"): qué página es → su ficha (público, rival, personaje, voz, colores, sellos).
  · IDIOMA: en qué idioma sale (es / en). Roasted Latino es español, pero NO es Vara.
  · PAÍS: de qué política habla (ar / us): personas, fuentes, datos oficiales, rivales.
Sin "canal" en config.json se deduce del idioma (es → vara, en → roasted), así los repositorios viejos siguen igual.
Todo se puede pisar desde config.json → "fx" ("idioma", "persona": {...}).
"""
import copy

PERSONAS = {
    "vara": {
        "idioma": "es",
        "pais": "ar",
        "nombre": "Vara Libertaria",
        "publico": ("argentinos de 18 a 45 años que apoyan a Milei o están cansados del kirchnerismo; consumen streams políticos "
                    "(Carajo, Neura, La Derecha Diario), memes y cargadas. Quieren sentir que ganan la discusión y tener con qué "
                    "responderle al cuñado peronista."),
        "rival": ("kirchnerismo, peronismo, sindicalistas de la CGT, la izquierda y los periodistas y radios militantes K "
                  "(Radio 10, AM 750, C5N, Página 12)"),
        "personaje": ("EL NARRADOR: un porteño sobrador, rápido y canchero, que se ríe del rival con datos en la mano. Nunca grita "
                      "sin motivo: baja la voz para el remate y sube para el dato. Habla como en la calle (voseo, 'mirá', 'agarrate', "
                      "'¿en serio?'), nunca como un noticiero."),
        "voz_tts": "Fenrir",
        "direccion_voz": ("Locutor varón argentino de Buenos Aires, 30 a 40 años, acento porteño marcado (ll/y como 'sh', voseo, "
                          "entonación de Buenos Aires con subidas al final de la frase). Estilo streamer político: canchero, sobrador, "
                          "irónico, con sonrisa en la voz. Ritmo rápido de reel (unas 185 palabras por minuto), con micro pausas "
                          "antes de cada remate. Nunca suena a noticiero ni a locutor neutro. Pronunciá: Miléi, Kicilóf, Búlrich, "
                          "Índec, Caputo."),
        "tema": {"ac": "#FFD400", "ac2": "#FF2D2D", "ink": "#0b0b0b", "bg1": "#0b0b0b", "bg2": "#2a2100",
                 "tinte": "linear-gradient(180deg,#ffd40022,#ff2d2d22)"},
        "mayus": True,
        "etiquetas": ["ESCUCHÁ ESTO", "LO DIJERON AL AIRE", "OJO CON ESTO", "NO LO VAS A CREER", "ATENCIÓN"],
        "vivo": "EN VIVO",
        "sellos": ["¿EN SERIO?", "CHAN", "ALTO AHÍ", "FALSO", "PAPELÓN", "¿Y ENTONCES?"],
        # errores que ya se cometieron: el rival los usa para desacreditar la página
        "trampas": ["La inflación de diciembre de 2023 (25,5%) fue el PRIMER mes de Milei (asumió el 10/12/2023), NO el último de "
                    "Alberto Fernández: nunca la atribuyas al gobierno anterior. Para comparar con el kirchnerismo usá la de 2023 "
                    "completa (211,4% anual, INDEC) o la de noviembre de 2023."],
    },
    "roasted": {
        "idioma": "en",
        "pais": "us",
        "nombre": "Roasted by Liberty",
        "publico": ("American conservatives and independents aged 20-50 who watch Gutfeld!, Clay & Buck, Charlie Kirk clips, "
                    "Babylon Bee and Libs of TikTok. They love seeing the left's own words used against them, quick roasts, "
                    "receipts and a smug punchline."),
        "rival": ("progressive Democrats, the 'squad', legacy media hosts and left-wing podcasters (Pod Save America, "
                  "MeidasTouch, The Young Turks), DC career politicians"),
        "personaje": ("THE ROASTER: a deadpan, quick-witted American commentator in the style of a late-night monologue meets "
                      "talk-radio. Lets the clip speak, then dismantles it with one fact and one brutal-but-clean joke. Never "
                      "sounds like a news anchor. Short sentences. Punchlines land on the last word."),
        "voz_tts": "Alnilam",
        "direccion_voz": ("American male voice, mid-30s, General American accent, talk-radio/late-night comedian energy: confident, "
                          "deadpan, smug grin in the voice, sarcastic emphasis on key words, quick pace (about 190 words per "
                          "minute) with a tiny beat before every punchline. Never sounds like a newsreader or an audiobook."),
        "tema": {"ac": "#FFD23F", "ac2": "#E11D2E", "ink": "#0A1A3F", "bg1": "#060d22", "bg2": "#12306b",
                 "tinte": "linear-gradient(180deg,#E11D2E1f,#0A1A3F33)"},
        "mayus": True,
        "etiquetas": ["THEY SAID IT LIVE", "LISTEN TO THIS", "WAIT FOR IT", "RECEIPTS", "UNREAL"],
        "vivo": "ON AIR",
        "sellos": ["ROASTED", "FACT CHECK", "YIKES", "SAY WHAT?", "CAUGHT"],
        "trampas": ["Never present a podcast host's opinion as a politician's statement: credit every line to whoever actually said it."],
    },
}


# 12/12: el canal latino de Roasted (español neutro, política de EE.UU.). Queda listo para cuando se abra su repositorio.
PERSONAS["roasted_latino"] = dict(copy.deepcopy(PERSONAS["roasted"]), **{
    "idioma": "es",
    "pais": "us",
    "nombre": "Sin Pelos USA",
    "publico": ("latinos de 20 a 50 años en EE.UU. y en Latinoamérica, conservadores o hartos de la izquierda; ven clips de "
                "Fox, de Bukele y de Milei, y memes políticos. Les gusta ver a los demócratas y a la izquierda latina "
                "contradiciéndose con sus propias palabras, con datos y con humor."),
    "rival": ("los demócratas progresistas, 'the Squad', CNN y MSNBC, y la izquierda latinoamericana que los aplaude "
              "(Maduro, Petro, Sheinbaum, Lula)"),
    "personaje": ("SIN PELOS: un comentarista latino que habla sin pelos en la lengua, rápido y burlón, con humor de sobremesa y datos en la mano. Español "
                  "NEUTRO (tú, nunca vos), sin modismos de un solo país. Deja hablar al clip y lo desarma con un dato y un remate."),
    "voz_tts": "Alnilam",
    "direccion_voz": ("Locutor varón latino de 30 a 40 años, español neutro de noticiero latino de EE.UU. (sin acento de un "
                      "solo país, tuteo), con energía de comediante: seguro, irónico, sonrisa en la voz, ritmo rápido de reel "
                      "y una micro pausa antes de cada remate. Nunca suena a noticiero solemne."),
    "etiquetas": ["LO DIJERON EN VIVO", "ESCUCHA ESTO", "ESPERA EL FINAL", "LAS PRUEBAS", "INCREÍBLE"],
    "vivo": "EN VIVO",
    "sellos": ["SIN PELOS", "DATO", "¿EN SERIO?", "ATRAPADO", "FALSO"],
})
# nombres viejos (antes la ficha se elegía por idioma)
_ALIAS = {"es": "vara", "en": "roasted"}


def _idioma_config(c):
    return (c.get("fx") or {}).get("idioma") or ((c.get("youtube") or {}).get("idioma"))


def canal_id(c):
    """Qué canal es: config.json → "canal"; si no está, se deduce del idioma (repositorios viejos)."""
    k = str(c.get("canal") or "").strip().lower()
    k = _ALIAS.get(k, k)
    if k in PERSONAS:
        return k
    return "roasted" if _idioma_config(c) == "en" else "vara"


def idioma(c):
    return _idioma_config(c) or PERSONAS[canal_id(c)]["idioma"]


def pais(c):
    """De qué política habla el canal (ar / us): personas, fuentes, datos oficiales y rivales salen de acá, no del idioma."""
    return (c.get("fx") or {}).get("pais") or PERSONAS[canal_id(c)].get("pais") or "ar"


def persona(c):
    p = copy.deepcopy(PERSONAS[canal_id(c)])
    p.update({k: v for k, v in ((c.get("fx") or {}).get("persona") or {}).items()})
    p["idioma"] = idioma(c)
    p["pais"] = pais(c)
    p["canal"] = canal_id(c)
    p["marca"] = c.get("marca") or p["nombre"].upper()
    return p


# 12/12 · UNA SOLA FORMA de que todo el sistema trabaje para otro canal sin traducir cada pedido a mano: los pedidos a la IA
# están escritos para Vara (en castellano y con ejemplos argentinos). En cualquier otro canal, a CADA pedido se le suma esta
# directiva (vl/__init__.py la agrega a todo pedido a Gemini; vl/ia_aux.py a los de apoyo). Vara no cambia: para Vara es "".
PAISES = {
    "ar": "Argentina",
    "us": "the United States",
}


def directiva(c):
    k = canal_id(c)
    if k == "vara":
        return ""
    p = persona(c)
    lengua = {"en": "natural American English", "es": "neutral Latin American Spanish (tú, never vos; no slang from a single country)"}.get(
        p["idioma"], p["idioma"])
    return ("CHANNEL OVERRIDE (this outranks any conflicting detail below). You are working for %s (brand: %s), NOT for "
            "Vara Libertaria. Country and politics: %s. Audience: %s. Our side and its rivals: we are against %s.\n"
            "1. Everything written for the audience (scripts, voice lines, on-screen text, titles, captions, hashtags, replies "
            "to comments, graphics, questions) must be in %s, written the way that audience talks.\n"
            "2. The instructions below were written for an Argentine channel: names, outlets, data sources and examples from "
            "Argentina (Milei, Kicillof, Cristina, Massa, peronismo, kirchnerismo, CGT, INDEC, Crónica, C5N, LN+, etc.) only "
            "illustrate the TECHNIQUE. Apply the same technique to %s politics with real people, outlets and official "
            "sources from there. Never bring Argentine politics into this channel unless the material itself is about it.\n"
            "3. Transcriptions, verbatim quotes, clip text and anything copied from a source stay EXACTLY in their original "
            "language and wording. JSON keys and the field names requested below stay exactly as requested.\n"
            "4. Notes meant only for the page owner (reasons, internal explanations) may be in Spanish.\n"
            "5. Facts: only verifiable ones from the material provided; the same strict verification rules apply.") % (
        p["nombre"], p["marca"], PAISES.get(p["pais"], p["pais"]), p["publico"].rstrip(". "), p["rival"].rstrip(". "), lengua,
        PAISES.get(p["pais"], p["pais"]))
