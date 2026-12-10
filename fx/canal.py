# -*- coding: utf-8 -*-
"""
CANAL · la personalidad de cada página. Un solo código para los dos canales: lo que cambia está acá
(y se puede pisar desde config.json → "fx").
"""
import copy

PERSONAS = {
    "es": {
        "idioma": "es",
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
    "en": {
        "idioma": "en",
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


def idioma(c):
    return (c.get("fx") or {}).get("idioma") or ((c.get("youtube") or {}).get("idioma")) or "es"


def persona(c):
    p = copy.deepcopy(PERSONAS["en" if idioma(c) == "en" else "es"])
    p.update({k: v for k, v in ((c.get("fx") or {}).get("persona") or {}).items()})
    p["marca"] = c.get("marca") or p["nombre"].upper()
    return p
