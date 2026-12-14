# -*- coding: utf-8 -*-
"""
PLACAS · imágenes que desatan debate (Instagram y Facebook)
==========================================================
El formato que funciona en X (encuestas y placas polémicas), pero con diseño PROPIO y datos de los diarios:
copiar publicaciones ajenas hace que Meta corte la monetización de la página.
Tipos (el sistema aprende cuál trae más comentarios):
  versus       "¿A o B?" — dos opciones enfrentadas, para que cada uno elija bando
  dato         un número de la noticia, gigante, con una pregunta
  comparacion  antes / ahora (solo con números que estén en la noticia)
  titular      el titular del diario con una pregunta que divide
  frase        una frase propia de la página, filosa, con el dato de fondo (nunca una cita inventada)
"¿A o B?" (versus) sale solo sábados y domingos.
FOTOS: si subís fotos PROPIAS (o que tengas derecho a usar) a la carpeta fotos/ del repositorio, el sistema las usa de
fondo en algunas placas y aprende si rinden más con foto o sin foto. El nombre del archivo ayuda a elegirla
(ej: "casa-rosada.jpg", "motosierra.jpg"). No usa fotos de diarios: tienen derechos de autor y Meta castiga el contenido ajeno.
Pasa por el mismo verificador (números y citas solo de la noticia, sin insultos) y por la misma aprobación que los reels.
Uso:  python -m vl.placas producir   ·   python -m vl.placas publicar   ·   python -m vl.placas prueba
"""
import os, sys, json, random, re, datetime
from .comun import MOTOR, SALIDA, NOTICIAS, cfg, leer_estado, guardar_estado, leer_json, guardar_json, ahora, iso, desde_iso, slug, log
from . import guion, noticias, aprender, github, meta

TIPOS = ["versus", "dato", "comparacion", "titular", "frase"]
TIPOS_SEMANA = ["dato", "comparacion", "titular", "frase"]     # lunes a viernes
TIPOS_FINDE = ["versus", "frase", "dato"]                         # sábado y domingo: "¿A o B?" + los que más rinden
TAGS = ["¿VOS QUÉ DECÍS?", "ELEGÍ", "DEBATE", "OPINÁ SIN MIEDO", "¿DE QUÉ LADO ESTÁS?"]
from . import pais as _pais
_pais.aplicar(globals(), "placas")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)

SISTEMA_P = guion.SISTEMA.replace("Escribís reels verticales", "Diseñás placas (imágenes) para redes y antes escribías reels verticales") + """
PARA PLACAS: el texto se lee en 3 segundos. Frases cortísimas. La pregunta tiene que obligar a elegir o a opinar, sin decir 'comentá'.
NUNCA tono neutral de agencia de noticias ("de acuerdo con reportes", "genera posturas diversas"): la placa tiene postura, ironía y picante.
El título no describe la noticia: dice la ironía o la contradicción (ej. con un HECHO HISTÓRICO VERIFICADO).
Un 'dato' solo si el número pega solo y se entiende sin leer la noticia; si no, usá 'frase' o 'titular'.
En un 'dato' el TÍTULO dice qué es el número y con postura (la etiqueta no se ve en la placa simple).
SIEMPRE con contexto: quien ve la placa 3 segundos tiene que entender qué pasó y por qué es noticia (ej. 'otra vez', 'en la era Milei', 'a los X días').
PLACAS QUE FUNCIONAN (las de los referentes, 09/12): FOTO GRANDE de la persona + UNA SOLA FRASE corta abajo + el logo. Nada más.
Nadie lee una placa con varios bloques de texto: la imagen lleva como mucho 12 palabras en total. La pregunta va en el TEXTO
de la publicación (caption), no en la imagen. El 'titulo' es esa única frase: con postura, ironía o el dato que pega, y se entiende sola.
TÉCNICA DE LA INDIGNACIÓN (11/12, dueño: así salió la placa de más de 100 mil vistas): placa = EL HECHO de la noticia +
LO QUE MÁS INDIGNA a la gente sobre ese tema, según los comentarios reales (abajo, "MAPA DE INDIGNACIÓN"). Elegí el
disparador que mejor encaje con la noticia y poné ESO en primer plano en la frase: lo que hace que el votante propio la
comparta con bronca y que el rival salte a discutir. Siempre con hechos verdaderos de la noticia: indignación sí, mentira no,
sin insultos ni acusaciones sin prueba.
DUELO (11/12, dueño): si la noticia es UNA PERSONA CONTRA OTRA (Milei apuntó contra Kicillof), completá 'dijo' y 'contra': la placa
sale partida con las dos caras y una grieta en el medio, y un cartel chico 'LO DIJO <APELLIDO>'. Por ese cartel, el 'titulo' y la
'frase' tienen que decir LO MISMO que esa persona dijo según la noticia (mejor con sus propias palabras, sin comillas): nunca algo
que no dijo ni una exageración de lo que dijo."""

# 13/12 (dueño, placa de Roasted "73% desaprueba a Trump"): las reglas de arriba están escritas para Vara (Milei, ejemplos
# argentinos). Un canal de otro país recibe las mismas reglas de placa pero con SU lado y SUS rivales, y la regla clave:
# una noticia que perjudica a nuestro lado nunca sale tal cual.
SISTEMA_P_OTRO = {
    "en": """You design viral political image posts (1080x1350) for %(n)s. OUR SIDE: %(pub)s RIVALS: %(riv)s
We are a PARTISAN page, not a news outlet. Every post takes OUR side: it makes our audience share it angrily and makes the rival
jump in to argue. NEVER neutral wire tone ("according to reports", "sparks debate", "X discussed Y").
CRUCIAL: if a news item HURTS our side (a bad poll for Trump, a criticism of him), never publish it as it is. Either flip it with
VERIFIED facts from the news (who caused the problem, the rival's hypocrisy or record), or pick another news item. A post that the
rival would share happily is a failure.
The image is read in 3 seconds: BIG photo of the person + ONE short line (max 12 words in the whole image) + the logo. The title is
that single line: stance, irony or the number that hits, understandable on its own. No repeated words between title and label. In a 'dato' post the TITLE says what the number is, with our stance (the label is not shown).
The question goes in the caption, not in the image. Every number and fact must be in the news or the verified data: outrage yes,
lies never, no insults, no unproven accusations. All text in ENGLISH.
TONE (13/12, owner): sharp editorial column, not internet trolling. NEVER internet slang, old memes or childish jabs ("cry harder",
"owned", "mic drop", "cope", "seethe", "snowflake", "libtard", "triggered", "L", "ratio"). The jab is INTELLIGENT IRONY or a CONTRAST
that hits in 2 seconds: promise vs reality, what they said vs what happened, who wins vs who pays. Plain standard English, no
insider references. The line has 8 to 11 words in 2 or 3 lines; mark with *asterisks* only 1 or 2 key words (they go in yellow).
CAPTION: first line takes our side with the context in one sentence; it CLOSES with an open, tense question that pushes people to
argue in the comments (either-or works best).""",
    "es": """Diseñás placas políticas virales (1080x1350) para %(n)s. NUESTRO LADO: %(pub)s RIVALES: %(riv)s
Somos una página PARTIDARIA, no un medio. Cada placa toma NUESTRO partido: que los nuestros la compartan con bronca y que el rival
salte a discutir. NUNCA tono neutral de agencia ("según reportes", "genera debate", "X habló de Y").
CLAVE: si una noticia PERJUDICA a nuestro lado (una mala encuesta para Trump, una crítica), nunca sale tal cual. O la das vuelta con
hechos VERIFICADOS de la noticia (quién causó el problema, la hipocresía o el historial del rival), o elegís otra noticia. Una placa
que el rival compartiría feliz es un fracaso.
La imagen se lee en 3 segundos: FOTO GRANDE de la persona + UNA frase corta (máximo 12 palabras en toda la imagen) + el logo. El
título es esa única frase: postura, ironía o el número que pega, y se entiende sola. Sin palabras repetidas entre título y etiqueta. En un 'dato' el TÍTULO dice qué es el número, con postura (la etiqueta no se ve).
La pregunta va en el texto de la publicación, no en la imagen. Todo número y hecho tiene que estar en la noticia o en los datos
verificados: indignación sí, mentira nunca, sin insultos ni acusaciones sin prueba. Español neutro, tuteo.
TONO (13/12, dueño): columna editorial filosa, no troleo de internet. NUNCA jerga de internet, memes viejos ni burlas infantiles
("lloren", "ardidos", "chillen", "zurdos llorones", "owned", "jaque mate"). La chicana es IRONÍA INTELIGENTE o un CONTRASTE que se
entiende en 2 segundos: promesa vs realidad, lo que dijeron vs lo que pasó, quién gana vs quién paga. Español claro, sin referencias
internas. La frase tiene de 8 a 11 palabras en 2 o 3 líneas; marcá con *asteriscos* solo 1 o 2 palabras clave (van en amarillo).
TEXTO DE LA PUBLICACIÓN: la primera línea toma partido y da el contexto en una oración; CIERRA con una pregunta abierta y tensa que
empuje a discutir en los comentarios (la de "¿esto o aquello?" es la que mejor funciona).""",
}


def _sistema(c):
    """Las reglas de placa con el lado y los rivales del canal (Vara: las de siempre)."""
    from fx import canal
    per = canal.persona(c)
    if per.get("pais", "ar") == "ar":
        return SISTEMA_P
    return SISTEMA_P_OTRO["en" if per.get("idioma") == "en" else "es"] % {"n": per["nombre"], "pub": per["publico"], "riv": per["rival"]}


def _dar_postura(c, p, k, prob):
    """13/12 (muestra de Roasted: 3 placas tibias seguidas y ninguna salió): cuando el editor la rechaza por neutral, ya no
    se le pide al mismo redactor que la escriba de nuevo (repetía el mismo tono): un editor de postura reescribe SOLO lo que
    lleva la postura (título, opciones, pregunta, texto) con el ángulo acordado, sin tocar los hechos."""
    en = _ingles()
    ang = ("blanco: %s · hecho: %s · chicana: %s · tesis: %s" % (k.get("blanco"), k.get("hecho"), k.get("chicana"), k.get("tesis"))) if k else "-"
    pr = (("You are the STANCE EDITOR of a partisan page (%s). This image post was rejected for:\n%s\n\nAGREED ANGLE: %s\n\n"
           "Fix EVERY listed problem with the smallest change (word limits: cut; a claim or attribution that is not in the news: remove "
           "it; the first sentence must name a known protagonist) and make sure it takes our side. "
           "Rewrite ONLY the fields that carry the stance (contexto, titulo, titular, frase, opcion_a, opcion_b, pregunta, caption) so it "
           "clearly takes our side and hits the target with the jab: title = our stance or the jab, never 'supporters say / critics say'; "
           "versus options are LOADED (ours sounds right, the rival's sounds bad); the question is either-or and loaded; the caption's "
           "first line takes our side. Keep the same facts and numbers (never invent), the same tipo and the same lengths. "
           "Return the COMPLETE post in the same JSON.\n\nPOST:\n%s") if en else
          ("Sos el EDITOR DE POSTURA de una página partidaria (%s). Esta placa se rechazó por:\n%s\n\nÁNGULO ACORDADO: %s\n\n"
           "Arreglá CADA problema de la lista con el cambio más chico (límites de palabras: recortá; algo atribuido a alguien que no "
           "está en la noticia: sacalo; la primera frase nombra a un protagonista conocido) y asegurate de que tome partido. "
           "Reescribí SOLO los campos que llevan la postura (contexto, titulo, titular, frase, opcion_a, opcion_b, pregunta, caption) para "
           "que tome partido claro y le pegue al blanco con la chicana: título = nuestra postura o la chicana, nunca 'unos dicen / otros "
           "dicen'; las opciones de un versus van CARGADAS (la nuestra suena bien, la del rival suena mal); la pregunta es de A o B y "
           "cargada; la primera línea del texto toma partido. Mismos hechos y números (nunca inventes), mismo tipo y mismos largos. "
           "Devolvé la placa COMPLETA en el mismo JSON.\n\nPLACA:\n%s"))
    try:
        from fx import ia, canal
        r = ia.json_(c, pr % (canal.persona(c)["nombre"], "\n".join(prob[:3]), ang, json.dumps(p, ensure_ascii=False)[:4000]),
                     tipo="rapido", temperatura=0.4)
        r = r[0] if isinstance(r, tuple) else r
    except Exception as e:
        log("Editor de postura no disponible:", str(e)[:120])
        return None
    if not isinstance(r, dict):
        return None
    return dict(p, **{x: r[x] for x in ("contexto", "titulo", "titular", "frase", "opcion_a", "opcion_b", "pregunta", "caption") if r.get(x)})


def _postura(c, p, contrato=None):
    """13/12: el mismo editor de postura que los reels (fx/guionista.revision_postura) lee la placa entera."""
    try:
        from fx import canal, guionista
        g = {"beats": [{"visual": k, "voz": str(p.get(k))} for k in ("titulo", "titular", "frase", "contexto", "etiqueta", "valor", "opcion_a", "opcion_b")
                       if p.get(k)] + [{"visual": "pregunta", "voz": str(p.get("pregunta") or "")}],
             "caption": p.get("caption", "")}
        nota = ("FORMAT: a social image post. It always ends with a question for the comments: that is NOT neutrality if the question is "
                "loaded toward our side (e.g. 'Workers first or globalists first?'). Judge the stance of the title, the options and the caption."
                if _ingles() else
                "FORMATO: una placa para redes. Siempre termina con una pregunta para los comentarios: eso NO es neutralidad si la pregunta "
                "está cargada hacia nuestro lado (ej. '¿Primero los que trabajan o la casta?'). Juzgá la postura del título, las opciones y el texto.")
        return guionista.revision_postura(c, canal.persona(c), g, contrato, nota)
    except Exception as e:
        log("Postura de la placa no revisada:", str(e)[:150])
        return []


# 13/12 (placa de muestra de Roasted: el editor rechazó 3 placas neutrales seguidas): igual que en los reels, el ÁNGULO lo
# decide un estratega ANTES de escribir (qué noticia, a quién le pegamos, con qué hecho), y la placa se escribe sobre ese contrato.
ESTRATEGA_P = {
    "en": ("You are the political strategist of %(n)s. OUR SIDE: %(pub)s RIVALS: %(riv)s\n"
           "From the news below, pick the ONE where we can hit a rival hardest with a VERIFIED fact from that same news (never invent). "
           "A story that only hurts our side is skipped unless a fact in it flips it. You only decide; you do not write the post.\n"
           "Return ONLY JSON: {\"viable\": true|false, \"elegida\": <news number>, \"blanco\": \"<who we hit>\", "
           "\"hecho\": \"<the exact fact from that news>\", \"chicana\": \"<the jab, max 11 words: intelligent irony or promise-vs-reality "
           "contrast, NEVER internet slang like cry harder/owned/cope>\", \"tesis\": \"<our stance, 1 sentence>\", "
           "\"disparo_propios\": \"<why our side shares it proudly, 1 line>\", \"disparo_rivales\": \"<why rivals feel forced to reply, 1 line>\", "
           "\"dilema_cierre\": \"<either-or question for the caption, max 12 words>\", "
           "\"neutral_si\": \"<the neutral version to avoid>\", \"motivo\": \"<if not viable>\"}\n\nNEWS:\n%(lista)s"),
    "es": ("Sos el estratega político de %(n)s. NUESTRO LADO: %(pub)s RIVALES: %(riv)s\n"
           "De las noticias de abajo, elegí LA que permite pegarle más fuerte a un rival con un hecho VERIFICADO de esa misma noticia "
           "(nunca inventes). Una noticia que solo perjudica a los nuestros se saltea, salvo que un hecho de ella la dé vuelta. "
           "Solo decidís; no escribís la placa.\n"
           "Devolvé SOLO JSON: {\"viable\": true|false, \"elegida\": <número de noticia>, \"blanco\": \"<a quién le pegamos>\", "
           "\"hecho\": \"<el hecho exacto de esa noticia>\", \"chicana\": \"<el golpe, máx 11 palabras: ironía inteligente o contraste "
           "promesa vs realidad, NUNCA jerga de internet tipo lloren/ardidos>\", \"tesis\": \"<nuestra postura, 1 oración>\", "
           "\"disparo_propios\": \"<por qué los nuestros la comparten con orgullo, 1 línea>\", \"disparo_rivales\": \"<por qué el rival salta "
           "a discutir, 1 línea>\", \"dilema_cierre\": \"<pregunta disyuntiva para el texto de la publicación, máx 12 palabras>\", "
           "\"neutral_si\": \"<la versión neutral a evitar>\", \"motivo\": \"<si no es viable>\"}\n\nNOTICIAS:\n%(lista)s"),
}


def _estratega(c, cands):
    """El contrato de ángulo de la placa (dict con 'elegida'), o None si la IA no respondió."""
    try:
        from fx import canal, ia
        per = canal.persona(c)
        lista = "\n".join("[%d] %s · %s" % (i, n["titulo"], str(n.get("resumen") or "-")[:400]) for i, n in enumerate(cands))
        r = ia.json_(c, ESTRATEGA_P["en" if per.get("idioma") == "en" else "es"] % {
            "n": per["nombre"], "pub": per["publico"], "riv": per["rival"], "lista": lista}, tipo="rapido", temperatura=0.4)
        r = r[0] if isinstance(r, tuple) else r
        return r if isinstance(r, dict) else None
    except Exception as e:
        log("Estratega de placa no disponible:", str(e)[:150])
        return None


FORMATO_P = """Devolvé SOLO un JSON:
{
 "elegida": <número de la noticia>,
 "tipo": "%s",
 "contexto": "<6 a 12 palabras que cuentan QUÉ PASÓ y le dan el marco, para alguien que no leyó la noticia; con postura. Ej: 'La CGT convoca *otra vez* a un paro en la era Milei'>",
 "titulo": "<3 a 9 palabras; marcá entre *asteriscos* 1 o 2 palabras clave>",
 "opcion_a": "<solo versus: 1 a 5 palabras>", "opcion_b": "<solo versus: 1 a 5 palabras>",
 "valor": "<solo dato: el número tal cual está en la noticia>", "etiqueta": "<solo dato: 2 a 5 palabras>",
 "izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."},
 "titular": "<solo titular: la noticia en 8 a 14 palabras>",
 "frase": "<solo frase: una frase PROPIA de la página, 5 a 12 palabras, filosa; marcá 1 o 2 palabras con *asteriscos*. Nunca entre comillas ni atribuida a nadie>",
 "pregunta": "<4 a 12 palabras, la pregunta que divide>",
 "dijo": "<APELLIDO de la persona que DIJO o HIZO lo que cuenta la placa (ej. 'Milei' en 'Milei apuntó contra Kicillof'), o '' si la noticia no es de alguien hablando de otro>",
 "contra": "<APELLIDO de a quién apunta esa persona (ej. 'Kicillof'), o ''>",
 "choque": "<'critica' si UNO habla de OTRO (Milei apuntó contra Kicillof) · 'enfrentamiento' si los DOS chocan de igual a igual (una votación dividida, un cruce de ida y vuelta, un debate, un bando contra otro) · '' si no hay rival>",
 "lugar": "<2 a 5 palabras del LUGAR o la ESCENA donde pasa la noticia, para el fondo de la imagen (ej. 'Congreso', 'supermercado', 'tribunales', 'Mar del Plata', 'Casa Rosada'); nunca una persona>",
 "disparador": "<qué indignación del MAPA usaste y de dónde salió (ej. 'comentarios: que la provincia gaste en pauta y no en seguridad'), 1 línea>",
 "buscar_imagen": "<2 a 6 palabras para buscar una foto libre de fondo que muestre el tema (persona, lugar o escena), ej. 'Lula da Silva', 'Congreso de la Nación Argentina'>",
 "caption": "<2 a 3 líneas con emojis; termina repitiendo la pregunta. Sin hashtags>"
}
Usá el tipo indicado. 'dato' y 'comparacion' SOLO si la noticia trae los números; si no los trae, usá 'versus'."""


def _un_acento(t):
    """Solo el PRIMER resaltado queda en amarillo (13/12: 1 o 2 palabras clave guían la vista; más, compiten)."""
    vistos = []
    return re.sub(r"\*([^*]+)\*", lambda m: ("*%s*" % m.group(1)) if not vistos.append(1) and len(vistos) == 1 else m.group(1), t)


def verificar(p, n, c):
    # 11/12: la frase principal de una placa "titular" o "frase" va en esos campos (el título suele ir vacío): antes el control
    # de "nombrar a un protagonista conocido" miraba solo el título y rechazaba placas que sí nombraban a Milei
    _principal = " ".join(str(p.get(k) or "") for k in ("titulo", "titular", "frase", "opcion_a", "opcion_b")).replace("*", "")
    g = {"gancho_pantalla": _principal, "beats": [
        {"visual": "gancho", "voz": "x " * 50},
        {"visual": "ironia", "voz": " ".join(str(p.get(k, "")) for k in ("pregunta", "opcion_a", "opcion_b", "titular", "frase", "caption")),
         "valor": p.get("valor", ""), "etiqueta": p.get("etiqueta", ""), "izq": p.get("izq") if isinstance(p.get("izq"), dict) else None,
         "der": p.get("der") if isinstance(p.get("der"), dict) else None},
        {"visual": "pregunta", "voz": "x " * 30}]}
    prob = [x for x in guion.verificar(g, n, "medio", c) if "palabras" not in x]
    if not p.get("pregunta"):
        prob.append("Falta la pregunta.")
    _linea = str(p.get("frase") if p.get("tipo") == "frase" else (p.get("titulo") or p.get("titular") or "")).replace("*", "")
    if p.get("tipo") in ("frase", "titular") and not (4 <= len(_linea.split()) <= 12):
        prob.append("La placa lleva UNA sola frase de 4 a 12 palabras (esta tiene %d): cortala, que se lea en 2 segundos." % len(_linea.split()))
    # 13/12 (devolución del dueño sobre "CRY HARDER, DAVOS"): jerga de internet y burlas infantiles bajan la placa a troleo
    if re.search(r"\b(cry harder|owned|mic drop|cope|seethe|snowflakes?|libtards?|triggered|ratio'?d?|lloren( m[aá]s)?|ardid[oa]s|"
                 r"chillen|zurdos? llorones?|jaque mate)\b", " ".join(str(p.get(k) or "") for k in ("titulo", "titular", "frase", "caption", "opcion_a", "opcion_b")), re.I):
        prob.append("Jerga de internet o burla infantil (ej. 'cry harder', 'lloren'): cambiala por ironía inteligente o un contraste "
                    "promesa vs realidad que se entienda en 2 segundos.")
    if len(re.findall(r"\*[^*]+\*", str(p.get("frase") or p.get("titulo") or p.get("titular") or ""))) > 1:
        p["frase" if p.get("frase") else ("titulo" if p.get("titulo") else "titular")] = _un_acento(
            str(p.get("frase") or p.get("titulo") or p.get("titular")))
    if p.get("tipo") in ("dato", "comparacion", "versus") and len(str(p.get("titulo", "")).replace("*", "").split()) > 8:
        prob.append("El título de la placa tiene que tener como mucho 8 palabras.")
    todo = " ".join(str(p.get(k, "")) for k in ("titulo", "titular", "frase", "pregunta", "caption", "etiqueta")).lower()
    # 11/12 (dueño: "no tiene picante alguno"): el texto de agencia se detecta por la FORMA, no por una lista de frases exactas
    TIBIO = (r"\bde acuerdo con\b", r"\bseg[uú]n (reportes|informes|fuentes|medios|la prensa|infobae|clar[ií]n|la naci[oó]n|el destape|p[aá]gina ?12|tn|perfil)",
             r"\b(infobae|clar[ií]n|el destape|p[aá]gina ?12|perfil|tn|la naci[oó]n) (inform[oó]|report[oó]|inform(aron|an)|public[oó])",
             r"\breportes? de prensa\b", r"\bposturas diversas\b", r"\bgenera (debate|posturas)\b", r"\bqu[eé] impacto (tendr[aá]|tienen|tiene|podr[ií]a)",
             r"\bdiversas opiniones\b", r"\bse(ñ|n)alan que\b", r"\bse pronunci[oó] (sobre|tras)\b")
    # ("presunta" NO va acá: es lo que protege de una denuncia cuando hay una causa abierta)
    for pat in TIBIO:
        m = re.search(pat, todo)
        if m:
            prob.append("Texto neutro de agencia ('%s'): la placa tiene que tener POSTURA, un choque (quién contra quién) y una "
                        "pregunta que divida en dos (¿A o B?, ¿sí o no?), no una pregunta de seminario." % m.group(0)); break
    t = p.get("tipo")
    if t == "versus" and not (p.get("opcion_a") and p.get("opcion_b")):
        prob.append("Un 'versus' necesita opcion_a y opcion_b.")
    if t == "dato" and not p.get("valor"):
        prob.append("Un 'dato' necesita valor.")
    if t == "frase" and not p.get("frase"):
        prob.append("Una 'frase' necesita el campo frase.")
    if t == "versus" and (ahora().weekday() < 5) and not os.environ.get("VL_PLACA_TIPO"):
        prob.append("'versus' (¿A o B?) solo se usa sábados y domingos: elegí otro tipo.")
    if t == "comparacion" and not (isinstance(p.get("izq"), dict) and isinstance(p.get("der"), dict)):
        prob.append("Una 'comparacion' necesita izq y der.")
    return prob


def plantilla(n):
    return {"elegida": 0, "tipo": "titular", "titular": n["titulo"], "titulo": "",
            "pregunta": random.choice(["¿Vamos bien o vamos mal?", "¿Mérito del gobierno o casualidad?", "¿Esto te parece bien o mal?"]),
            "caption": ("%s 👀\n\nWhat do you think? 👇" if _ingles() else "%s 👀\n\n¿Vos qué decís? 👇") % n["titulo"], "_plantilla": True}


def exitosas(est, c=None, n=3):
    """11/12 (dueño): las placas propias que más funcionaron, como modelo para la próxima. Mandan las que el dueño marcó en
    config.json → placas.exitos (ej. la de la maquinita K del 10/12, con más de 100 mil vistas); después, las de más
    comentarios + compartidos a las 24 h."""
    c = c or cfg()
    marcadas = (c.get("placas") or {}).get("exitos") or {}
    pubs = [x for x in est.get("placas", {}).values() if x.get("estado") == "publicado" and x.get("placa")]

    def peso(x):
        m = x.get("metricas_24h") or (x.get("vivo") or {}).get("ig") or {}
        return (m.get("comments") or 0) + (m.get("fb_comments") or 0) + 2 * (m.get("shares") or 0) + (m.get("views") or 0) / 1000
    orden = [x for x in sorted(pubs, key=lambda x: (x["id"] not in marcadas, -peso(x))) if x["id"] in marcadas or peso(x) >= 20]
    out = []
    for x in orden[:n]:
        pl = x["placa"]
        m = x.get("metricas_24h") or (x.get("vivo") or {}).get("ig") or {}
        nota = marcadas.get(x["id"]) or "%d vistas, %d comentarios, %d compartidos en Instagram" % (
            m.get("views") or 0, (m.get("comments") or 0) + (m.get("fb_comments") or 0), m.get("shares") or 0)
        out.append("- [%s · %s] título: «%s» · frase: «%s» · pregunta: «%s» · foto: %s" % (
            pl.get("tipo", ""), nota, str(pl.get("titulo") or pl.get("titular") or "").replace("*", ""),
            str(pl.get("frase") or "").replace("*", ""), pl.get("pregunta", ""), "sí" if x.get("fondo") == "foto" else "no"))
    return out


def rechazadas(est, n=6):
    """11/12: las últimas placas que el dueño descartó, con su motivo (antes se guardaba y nadie lo leía)."""
    from . import github
    xs = [x for x in est.get("placas", {}).values() if x.get("estado") == "descartado" and x.get("motivo_descarte")
          and x["motivo_descarte"] != "sin motivo"]
    out = []
    for x in sorted(xs, key=lambda x: x.get("creado", ""))[-n:]:
        pl = x.get("placa") or {}
        texto = str(pl.get("frase") or pl.get("titular") or pl.get("titulo") or "").replace("*", "")
        out.append("- «%s» (pregunta: «%s») → %s" % (texto[:140], str(pl.get("pregunta", ""))[:100], github.motivo(x["motivo_descarte"])))
    return out


def mapa_indignacion(cands, c):
    """11/12: TODO lo que indigna, junto y en un solo lugar, para la técnica de la indignación:
    lo que discute la radio y la TV por tema (argumentario), lo que indigna en los comentarios reales de los videos de los
    referentes (biblioteca) y lo que hizo saltar al rival en NUESTRAS publicaciones (pulso). Lo del estudio diario ya llega
    en el bloque de referentes."""
    L = []
    texto = " ".join(n.get("titulo", "") for n in cands[:8])
    try:
        from fx import argumentario
        temas = argumentario.leer().get("temas") or []
        for x in argumentario._relevantes(temas, texto, 4):
            ind = [y for y in (x.get("indigna_a_los_nuestros"), x.get("indigna_a_los_rivales")) if y]
            if ind:
                L.append("- %s (radio/TV): a los nuestros los indigna %s · a los rivales, %s" % (
                    x.get("tema", ""), x.get("indigna_a_los_nuestros") or "-", x.get("indigna_a_los_rivales") or "-"))
    except Exception:
        pass
    try:
        from fx import biblioteca
        for x in (biblioteca.manual().get("indignacion") or [])[:5]:
            if isinstance(x, dict) and x.get("que_los_enoja"):
                L.append("- comentarios de los referentes (%s): %s → %s" % (x.get("bando", ""), x["que_los_enoja"], x.get("como_usarlo", "")))
    except Exception:
        pass
    try:
        from . import pulso
        for x in pulso._saltos_del_rival(3):
            L.append("- nuestras publicaciones: " + x)
    except Exception:
        pass
    if not L:
        return ""
    return "MAPA DE INDIGNACIÓN (de comentarios reales y de lo que se discutió al aire; usalo para elegir el disparador):\n" + "\n".join(L)


def escribir(est, cands, tipo, c):
    prob, previo = None, None
    k = _estratega(c, cands)
    if k is not None and k.get("viable") is False:
        log("🧭 Estratega: ninguna noticia da para pegarle a un rival ahora (%s)" % str(k.get("motivo") or "")[:150])
        return plantilla(cands[0]), cands[0], "plantilla"
    ct = ""
    if k:
        try:
            ke = int(k.get("elegida", 0))
        except (TypeError, ValueError):
            ke = 0
        ke = ke if 0 <= ke < len(cands) else 0
        log("🧭 Ángulo de la placa: [%d] contra %s · %s" % (ke, str(k.get("blanco"))[:60], str(k.get("chicana"))[:100]))
        ct = (("ANGLE ALREADY DECIDED (non-negotiable): use news [%d]. We hit: %s. Verified fact: %s. The jab: %s. Our stance: %s. "
               "Do NOT write the neutral version: %s. FORMAT RULES THAT KEEP THE STANCE: the title says our stance or the jab, never "
               "'supporters say / critics say'; in a 'versus' the two options are LOADED (ours sounds right, the rival's sounds bad, e.g. "
               "'American workers' vs 'Globalist donors'); the question is either-or and loaded, never 'what do you think?'; the caption's "
               "first line takes our side." if _ingles() else
               "ÁNGULO YA DECIDIDO (innegociable): usá la noticia [%d]. Le pegamos a: %s. Hecho verificado: %s. La chicana: %s. "
               "Nuestra postura: %s. NO escribas la versión neutral: %s. REGLAS DE FORMATO QUE SOSTIENEN LA POSTURA: el título dice "
               "nuestra postura o la chicana, nunca 'unos dicen / otros dicen'; en un 'versus' las dos opciones van CARGADAS (la nuestra "
               "suena bien y la del rival suena mal, ej. 'Los que laburan' contra 'La casta'); la pregunta es de A o B y cargada, nunca "
               "'¿vos qué opinás?'; la primera línea del texto de la publicación toma partido.")
              % (ke, k.get("blanco"), k.get("hecho"), k.get("chicana"), k.get("tesis"), k.get("neutral_si")))
        if k.get("dilema_cierre"):     # 13/12: la pregunta de debate del texto ya la propone el estratega
            ct += ((" Close the caption with this question (or a sharper one): %s" if _ingles() else
                    " Cerrá el texto de la publicación con esta pregunta (o una más filosa): %s") % k["dilema_cierre"])
    for intento in range(3):
        partes = ["NOTICIAS, ordenadas por POTENCIAL (frescura, cuántos diarios la cubren, polémica, lo que está en auge). "
                  "Elegí la que más debate genere empezando por las de arriba: bajá en la lista solo si otra genera claramente más debate:"]
        for i, n in enumerate(cands):
            partes.append("[%d] POTENCIAL %.2f · %s · %s · Bajada: %s · Otros títulos: %s" % (i, n.get("puntaje", 0), n["titulo"], ", ".join(n["fuentes"][:3]), n.get("resumen") or "-", " | ".join(n.get("otros_titulos", [])) or "-"))
        partes += ["", "CALENDARIO (no hagas cuentas de años por tu cuenta; usá esto): " + guion.calendario()]
        rech = rechazadas(est)
        if rech:
            partes += ["", "PLACAS QUE EL DUEÑO RECHAZÓ Y POR QUÉ (no repitas esos errores; es lo más importante de este pedido):"] + rech
        try:   # 12/12: lo que el dueño corrigió en reels y placas publicados (vl/lecciones.py)
            from . import lecciones
            _lec = lecciones.para_pedido()
            if _lec:
                partes += ["", _lec.strip()]
        except Exception:
            pass
        ex = exitosas(est, c)
        if ex:
            partes += ["", "NUESTRAS PLACAS QUE MEJOR FUNCIONARON (copiá la MECÁNICA: tipo de título, postura, ironía, a quién le pega, "
                           "la pregunta del final; nunca las palabras ni el tema):"] + ex
        try:
            from . import datos_hoy
            _dh = datos_hoy.lineas()
        except Exception:
            _dh = []
        _hh = list(c["ia"].get("hechos_historicos") or [])
        try:   # 13/12 (dueño): datos y hechos solo si son del tema de las noticias de este pedido y no se usaron hace poco
            from fx.guionista import datos_pertinentes
            _tm = "\n".join(str(x) for x in partes)
            _dh, _hh = datos_pertinentes(_dh, _tm), datos_pertinentes(_hh, _tm)
        except Exception as e:
            log("Placas: filtro de datos pertinentes no aplicado:", str(e)[:100])
        if _dh:
            partes += ["", "DATOS OFICIALES DEL DÍA (verificados; si usás números, que sean exactos de acá):"] + ["- " + x for x in _dh]
        if _hh:
            partes += ["", "HECHOS HISTÓRICOS VERIFICADOS (para marcar contradicciones; usalos tal cual):"] + ["- " + h for h in _hh]
        from . import termometro
        tm = termometro.para_el_guion()
        if tm:
            partes += ["", tm]
        try:
            from . import estudio
            es = estudio.para_el_guion(c=c, formato="placa")
            if es:
                partes += ["", es]
        except Exception:
            pass
        mapa = mapa_indignacion(cands, c)
        if mapa:
            partes += ["", mapa]
        if ct:      # el ángulo va primero y último: es lo que el redactor lee antes de escribir
            partes = [ct, ""] + partes + ["", ct]
        partes += ["", FORMATO_P % tipo]
        if prob:
            partes += ["", "TU PLACA ANTERIOR FUE RECHAZADA. Corregí esto:"] + ["- " + x for x in prob] + [json.dumps(previo, ensure_ascii=False)[:2000]]
        try:
            p, modelo = guion._gemini("\n".join(partes), c, _sistema(c))
        except RuntimeError as e:
            log("IA no disponible (%s): placa con plantilla" % e)
            break
        try:
            i = int(p.get("elegida", 0))     # "2" como texto ya no cae en la noticia [0]
        except (TypeError, ValueError):
            i = 0
        p["elegida"] = i
        n = cands[i] if 0 <= i < len(cands) else cands[0]
        prob = verificar(p, n, c)
        if not prob:
            prob = _postura(c, p, k)
        if prob:          # 13/12: con problemas (detalles o tibia) → la corrige el editor (no el mismo redactor) y se vuelve a revisar
            p2 = _dar_postura(c, p, k, prob)
            if p2 is not None:
                prob2 = verificar(p2, n, c) or _postura(c, p2, k)
                if not prob2:
                    log("🩹 Editor de placas: corregida sin escribirla de nuevo (%s)" % prob[0][:80])
                    p, prob = p2, []
        if not prob:
            try:   # 11/12 (dueño): un insulto no descarta la placa: va tachado (r**a)
                from . import insultos
                for k in ("titulo", "titular", "frase", "pregunta", "caption", "opcion_a", "opcion_b", "etiqueta", "izq", "der"):
                    if p.get(k):
                        p[k] = insultos._tachar_todo(p[k], c)
            except Exception as e:
                log("No pude tachar:", str(e)[:120])
            return p, n, modelo
        log("Placa rechazada (intento %d): %s" % (intento + 1, "; ".join(prob[:3])))
        previo = p
    return plantilla(cands[0]), cands[0], "plantilla"


def elegir_foto(est, n, p=None):
    """Foto de fondo SOLO si es del protagonista de la noticia (persona o lugar que se nombra).
    Si no hay foto que corresponda, va sin foto: nunca una cara al azar."""
    from . import imagenes
    cat = imagenes.catalogo()
    p = p or {}
    textos = " ".join([n.get("titulo", "")] + [str(p.get(k, "")) for k in ("contexto", "titulo", "titular", "frase", "pregunta", "opcion_a", "opcion_b")])
    g = {"gancho_pantalla": "", "beats": [{"visual": "gancho", "voz": textos}]}
    imagenes.foto_en_gancho(g, cat, solo_si_nombra=True, preferir_rival=True)
    try:
        cat = imagenes.mejorar(g, cat)
    except Exception as e:
        log("Comparación de fotos no disponible:", e)
    elegida = g["beats"][0].get("imagen")
    if not elegida and p.get("buscar_imagen") and imagenes.personas_en(p["buscar_imagen"]):
        # 11/12 (dueño): de la web solo PERSONAS reales (Wikipedia/Commons, verificadas); cosas y lugares, no
        try:
            from . import bancos
            elegida = bancos.foto_persona(p["buscar_imagen"])
        except Exception as e:
            log("Bancos de imágenes no disponibles:", e)
        if elegida:
            cat = imagenes.catalogo()
    if elegida and not os.environ.get("VL_PRUEBA"):
        # regla del dueño: ninguna foto sin corroborar. Doble revisión independiente; si no pasa, se prueban otras de la
        # misma persona y si ninguna queda confirmada, la placa va sin foto.
        cat = imagenes.catalogo()
        clave = imagenes.persona_de(elegida, cat)
        opciones = [elegida] + ([k for k in imagenes.alternativas(clave, cat) if k != elegida][:3] if clave else [])
        elegida = next((k for k in opciones if k in cat and imagenes.verificada(k, cat, clave, textos[:300])), None)
    if not elegida:
        log("Placa sin foto: ninguna foto corresponde a esta noticia o quedó confirmada por la doble verificación")
        return None, None
    import glob, shutil
    cat = imagenes.catalogo()
    d = os.path.join(os.path.dirname(MOTOR), "fotos")
    orig = glob.glob(os.path.join(d, elegida + ".*")) or [os.path.join(os.path.dirname(MOTOR), cat.get(elegida, {}).get("archivo", "-"))]
    if not os.path.exists(orig[0]):
        return None, None
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    dest = os.path.join(MOTOR, "spec", "fondo" + os.path.splitext(orig[0])[1].lower())
    shutil.copy(orig[0], dest)
    if not os.environ.get("VL_PRUEBA"):
        # antes las placas nunca anotaban la foto usada: "la menos usada" era siempre la misma y se repetía
        imagenes.marcar_usadas({"beats": [{"imagen": elegida}]})
    log("Placa con foto de", elegida)
    return "spec/" + os.path.basename(dest), cat.get(elegida, {}).get("credito")


ATAQUE = (r"senal|apunt", r"enoj|bravo|frunc", r"serio|seria", r"arenga|disert")   # el que habla: apuntando, si no enojado...


def _foto_duelo(clave, cat, patrones, texto):
    """Una foto COMPLETA (no recorte) de la persona, con el gesto pedido (en orden de preferencia), verificada y la menos usada."""
    from . import imagenes
    ops = [k for k in imagenes._fotos_de(clave, cat) if (cat[k].get("tipo") != "recorte")]
    grupos = [[k for k in ops if re.search(pt, k)] for pt in ((patrones,) if isinstance(patrones, str) else patrones)]
    orden = []
    for grupo in grupos + [ops]:
        resto = [k for k in grupo if k not in orden]
        while resto:
            k = imagenes.menos_usada(resto)
            orden.append(k); resto.remove(k)
    for k in orden[:4]:
        ruta = os.path.join(os.path.dirname(MOTOR), cat[k].get("archivo", "-"))
        if os.path.exists(ruta) and (os.environ.get("VL_PRUEBA") or imagenes.verificada(k, cat, clave, texto[:300])):
            return k, ruta
    return None, None


def elegir_duelo(n, p):
    """11/12 (dueño): 'Milei apuntó contra Kicillof' → placa partida: el que habla (apuntando, enojado) de un lado, a quien
    apunta del otro, una grieta en el medio y 'LO DIJO MILEI' en chico. Solo si hay foto libre de los dos."""
    from . import imagenes
    from .imagenes import OFICIALISMO, GESTO_GANA, GESTO_PIERDE
    a = (imagenes.personas_en(p.get("dijo") or "") or [None])[0]
    b = (imagenes.personas_en(p.get("contra") or "") or [None])[0]
    if not (a and b):          # la IA no lo marcó: alcanza con el título si trae a los dos y un verbo de ataque
        t = n.get("titulo", "")
        ps = imagenes.personas_en(t)
        if len(ps) >= 2 and re.search(r"apunt|cruz|critic|acus|contra|atac|respond|disparo|liquid|apret|chican|fulmin|denunci", t, re.I):
            a, b = ps[0], ps[1]
    if not (a and b) or a == b:
        return None
    cat = imagenes.catalogo()
    texto = " ".join([n.get("titulo", ""), str(p.get("titulo", "")), str(p.get("frase", ""))])
    ka, ra = _foto_duelo(a, cat, ATAQUE if a in OFICIALISMO else GESTO_PIERDE, texto)
    kb, rb = _foto_duelo(b, cat, GESTO_GANA if b in OFICIALISMO else GESTO_PIERDE, texto)
    if not (ka and kb):
        log("Duelo %s vs %s sin foto de los dos: placa con una sola foto" % (a, b))
        return None
    import shutil
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    lados = []
    for lado, k, ruta in (("a", ka, ra), ("b", kb, rb)):
        dest = os.path.join(MOTOR, "spec", "duelo-%s%s" % (lado, os.path.splitext(ruta)[1].lower()))
        shutil.copy(ruta, dest)
        lados.append({"foto": "spec/" + os.path.basename(dest), "cara": imagenes.cara(ruta)})
    apellido = (p.get("dijo") or "").strip().split(" ")[-1] or a.split("-")[-1]
    creditos = list(dict.fromkeys(x for x in (cat[ka].get("credito"), cat[kb].get("credito")) if x))
    if not os.environ.get("VL_PRUEBA"):
        imagenes.marcar_usadas({"beats": [{"imagen": ka}, {"imagen": kb}]})
    log("Placa en duelo: %s (%s) contra %s (%s)" % (a, ka, b, kb))
    return {"a": lados[0], "b": lados[1], "etiqueta": "LO DIJO " + apellido.upper(), "credito": " · ".join(creditos)}


# ---------------------------------------------------------------------------------------------------------------------
# COMPOSICIONES (11/12, idea del dueño): la imagen cuenta el chiste.
#   protagonista → la persona recortada adelante (sin el fondo de su foto) sobre el LUGAR de la noticia.
#   escena       → "Milei critica a Kicillof": Milei adelante con gesto de ataque y Kicillof atrás, más chico y apagado,
#                  con cara de distraído / descolocado. El que habla manda; el otro "aparece".
#   grieta       → cuando los dos chocan de igual a igual: placa partida en dos por una grieta (ver duelo en placa.html).
# NORMAS: solo fotos libres o propias (las de siempre); nunca a nadie en una situación que no pasó (esposas, rejas,
# uniforme, armas, gestos obscenos), nunca deformado ni ridiculizado en el cuerpo: el chiste lo hacen el gesto y la
# composición. El fondo siempre se ve como DISEÑO (oscuro, desenfocado y con el color de la marca), nunca como una foto
# real del lugar con la persona puesta adentro. Ninguna cara bajo el texto ni bajo los créditos (los créditos, abajo).
DISTRAIDO = (r"pensativ|distra|mirando|costado|duda|preocup|aburr|serio|seria|decepcion", r"sorprend|asombr|boca")


def _recorte_listo(k, cat, destino, alto_min=380):
    """Prepara un recorte para la placa: limpia los restos semitransparentes del fondo, se queda con cabeza y torso y
    funde la parte de abajo (así no se ven atriles ni cortes). None si el recorte no tiene calidad (fantasmas, chico)."""
    from PIL import Image
    import numpy as np
    ruta = os.path.join(os.path.dirname(MOTOR), cat[k].get("archivo", "-"))
    if not os.path.exists(ruta):
        return None
    im = Image.open(ruta).convert("RGBA")
    a = np.array(im.getchannel("A")).astype(np.float32)
    opaco = (a > 230).sum()
    medio = ((a > 25) & (a <= 230)).sum()
    if opaco < 20000 or medio > 0.35 * opaco:          # recorte con "fantasmas" del fondo: se nota el montaje
        return None
    a[a < 40] = 0                                       # restos casi invisibles del fondo viejo
    ys, xs = np.nonzero(a > 40)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    alto, ancho = y1 - y0, x1 - x0
    if alto < alto_min * 0.8 or ancho > 1.25 * alto:   # chico, o una escena ancha (no una persona sola)
        return None
    if (a[y0:y1, x0:x1] > 230).mean() > 0.82:           # casi sin transparencia: el fondo quedó pegado
        return None
    try:   # UNA sola cara: un recorte con dos o tres personas no sirve (11/12: salían grupos y escenas)
        import cv2
        bgr = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
        g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        mn = max(24, int(0.07 * min(g.shape)))
        det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        caras = [f for f in det.detectMultiScale(g, 1.1, 5, minSize=(mn, mn))]
        grandes = [f for f in caras if f[2] >= 0.45 * max(x[2] for x in caras)] if caras else []
        if len(grandes) != 1:
            return None
        fx_, fy_, fw_, fh_ = [int(v) for v in grandes[0]]
        cxf, mitad = fx_ + fw_ // 2, int(fw_ * 1.9)     # centrado en la cara: hombros sí, atriles y micrófonos del costado no
        corte_izq, corte_der = cxf - mitad > x0, cxf + mitad < x1
        x0, x1 = max(x0, cxf - mitad), min(x1, cxf + mitad)
        y0 = max(0, min(y0, fy_ - int(fh_ * 0.6)))
    except ImportError:
        corte_izq = corte_der = False
    y1 = y0 + int(alto * (0.82 if alto > 1.1 * (x1 - x0) else 0.95))   # cabeza y torso (lo de abajo suele ser atril o mesa)
    rgba = np.array(im)[y0:y1, x0:x1 + 1].copy()
    al = a[y0:y1, x0:x1 + 1]
    h = al.shape[0]
    fade = int(h * 0.22)
    if fade > 0:
        al[h - fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.4
    W0 = a.shape[1]
    lado = max(8, int(al.shape[1] * 0.14))              # fundido ancho y suave: el borde de luz no dibuja una línea recta
    if x0 <= 2 or corte_izq:                            # corte recto (borde de la foto o recorte nuestro) → fundido
        al[:, :lado] *= (np.linspace(0, 1, lado) ** 2.2)[None, :]
        al[:, :max(2, lado // 6)] = 0
    if x1 >= W0 - 3 or corte_der:
        al[:, -lado:] *= (np.linspace(1, 0, lado) ** 2.2)[None, :]
        al[:, -max(2, lado // 6):] = 0
    rgba[..., 3] = al.clip(0, 255).astype(np.uint8)
    Image.fromarray(rgba).save(destino)
    return destino


def _recorte_de(clave, cat, patrones, texto, destino, evitar=()):
    from . import imagenes
    ops = [k for k in imagenes._fotos_de(clave, cat) if cat[k].get("tipo") == "recorte" and k not in evitar]
    orden = []
    for grupo in [[k for k in ops if re.search(pt, k)] for pt in patrones] + [ops]:
        resto = [k for k in grupo if k not in orden]
        while resto:
            k = imagenes.menos_usada(resto)
            orden.append(k); resto.remove(k)
    for k in orden[:8]:
        if not (os.environ.get("VL_PRUEBA") or imagenes.verificada(k, cat, clave, texto[:300])):
            continue
        if _recorte_listo(k, cat, destino) and (os.environ.get("VL_PRUEBA") or _solo_y_limpio(k, destino)):
            return k
    return None


_LIMPIOS = os.path.join(os.path.dirname(MOTOR), "datos", "recortes_placa.json")


def _solo_y_limpio(k, ruta):
    """La IA mira el recorte ya preparado: UNA sola persona reconocible, sin logos, carteles de partidos o eventos ni
    textos grandes (11/12: se colaban atriles con logos y caras de otros). Se recuerda por recorte. Sin IA → no se usa."""
    from .portadas import _gemini_vision
    from .imagenes import _b64
    memo = leer_json(_LIMPIOS, {})
    if k in memo:
        return memo[k]
    pedido = ("Esta figura recortada va adelante en una placa de redes sociales. Respondé SOLO un JSON "
              "{\"una_persona\": true|false, \"logos_o_texto\": true|false, \"bien_recortada\": true|false}: "
              "una_persona = se ve UNA sola persona reconocible (otra de espaldas, borrosa o cortada en el borde cuenta como otra); "
              "logos_o_texto = hay un logo, un cartel, una bandera de partido, el nombre de un evento o letras grandes; "
              "bien_recortada = la silueta es limpia (sin pedazos del fondo viejo pegados, sin cortes raros en la cabeza o el pelo).")
    try:
        r = _gemini_vision([{"inlineData": {"mimeType": "image/jpeg", "data": _b64(ruta)}},
                            {"text": pedido}], cfg())
        j = json.loads(re.search(r"\{.*\}", r, re.S).group(0))
        ok = bool(j.get("una_persona")) and not j.get("logos_o_texto") and bool(j.get("bien_recortada"))
    except Exception as e:
        log("No pude revisar el recorte %s: %s" % (k, str(e)[:100]))
        return False
    memo[k] = ok
    guardar_json(_LIMPIOS, memo)
    if not ok:
        log("Recorte descartado (%s): %s" % (k, json.dumps(j, ensure_ascii=False)))
    return ok


def _ingles():
    try:
        from fx import canal
        return canal.idioma(cfg()) == "en"
    except Exception:
        return False


def _nombra_persona(texto):
    """¿El texto nombra a una persona conocida del país del canal (vl/fotos.py → PERSONAS)? Un lugar nunca es una persona."""
    from .fotos import PERSONAS
    t = str(texto or "").lower()
    return any(re.search(pt, t) for _, pats in PERSONAS.values() for pt in pats)


def _fondo_lugar(p, n, cat):
    """Foto del LUGAR de la noticia para el fondo (escenas aprobadas → fondo de cine con IA → color de la marca). (ruta, crédito) o (None, '')."""
    lugar = str(p.get("lugar") or "").strip()
    try:
        from fx import escenas
        el = escenas.elegir(" ".join([lugar, n.get("titulo", ""), str(p.get("buscar_imagen") or "")]))
        if el:
            return el[0]["src"], el[0].get("credito", "")
    except Exception as e:
        log("Escenas no disponibles:", str(e)[:120])
    if lugar and not _nombra_persona(lugar):
        # 11/12 (dueño): si no hay escena aprobada del lugar, Cloudflare arma un fondo cinematográfico (gratis, cupo diario).
        # Se reutiliza el del mismo lugar si ya existe. Sin personas ni letras; el crédito dice "Imagen generada con IA".
        try:
            from . import dibujos, bancos
            clave_l = slug(lugar, 30)
            # 11/12 (dueño: "hay que variar siempre"): hasta 3 fondos distintos por lugar (otro encuadre y otra luz cada uno);
            # después rotan, el menos usado primero. Así el mismo lugar no repite siempre la misma imagen.
            from . import imagenes as _im
            previos = [k for k, v in bancos.catalogo().items() if v.get("dibujo") and v.get("lugar_placa") == clave_l]
            previo = None
            if len(previos) < 3 and dibujos.activo():
                desc = dibujos.escena_en_ingles("Lugar: %s (Argentina). Noticia: %s" % (lugar, n.get("titulo", "")))
                if desc:
                    toma = ("wide establishing shot, golden hour light", "medium shot from a low angle, dramatic evening light",
                            "detail shot with shallow depth of field, cool morning light")[len(previos)]
                    previo = dibujos.dibujar(desc + ", " + toma + ", empty center for a portrait in the foreground")
                    if previo:
                        ind = bancos.catalogo(); ind[previo]["lugar_placa"] = clave_l; bancos._guardar(ind)
            if not previo and previos:
                previo = _im.menos_usada(previos)
            if previo and not os.environ.get("VL_PRUEBA"):
                try:
                    _im.marcar_usadas({"beats": [{"imagen": previo}]})
                except Exception:
                    pass
            if previo:
                v = bancos.catalogo().get(previo) or {}
                ruta = os.path.join(os.path.dirname(MOTOR), v.get("archivo", "-"))
                if os.path.exists(ruta):
                    return ruta, v.get("credito", "")
        except Exception as e:
            log("Fondo con IA no disponible:", str(e)[:120])
        # 11/12 (dueño): sin foto al azar de la web; si no hay escena aprobada ni fondo de IA, va el color de la marca
    return None, ""


def elegir_escena(n, p):
    """Protagonista recortado (y, si critica a alguien, el criticado atrás con cara de distraído) sobre el lugar."""
    from . import imagenes
    from .imagenes import OFICIALISMO, GESTO_GANA, GESTO_PIERDE
    textos = " ".join([n.get("titulo", "")] + [str(p.get(k, "")) for k in ("titulo", "titular", "frase", "contexto")])
    a = (imagenes.personas_en(p.get("dijo") or "") or imagenes.personas_en(textos) or [None])[0]
    if not a:
        return None
    b = (imagenes.personas_en(p.get("contra") or "") or [None])[0]
    if b == a:
        b = None
    cat = imagenes.catalogo()
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    pat_a = ATAQUE + (GESTO_GANA,) if (b and a in OFICIALISMO) else ((GESTO_GANA,) if a in OFICIALISMO else (GESTO_PIERDE,))
    ka = _recorte_de(a, cat, pat_a, textos, os.path.join(MOTOR, "spec", "esc-a.png"))
    if not ka:
        log("Escena: no hay un recorte de calidad de %s" % a); return None
    kb = _recorte_de(b, cat, DISTRAIDO, textos, os.path.join(MOTOR, "spec", "esc-b.png")) if b else None
    fondo, cred_f = _fondo_lugar(p, n, cat)
    if fondo:
        import shutil
        dest = os.path.join(MOTOR, "spec", "esc-fondo" + os.path.splitext(fondo)[1].lower())
        shutil.copy(fondo, dest); fondo = "spec/" + os.path.basename(dest)
    creditos = [cat[k].get("credito") for k in (ka, kb) if k] + [cred_f]
    if not os.environ.get("VL_PRUEBA"):
        imagenes.marcar_usadas({"beats": [{"imagen": k} for k in (ka, kb) if k]})
    log("Placa en escena: %s (%s)%s · fondo: %s" % (a, ka, (" con %s atrás (%s)" % (b, kb)) if kb else "", fondo or "color de marca"))
    return {"a": "spec/esc-a.png", "b": "spec/esc-b.png" if kb else None, "fondo": fondo,
            "credito": " · ".join(dict.fromkeys(x for x in creditos if x))}


def render(pid, spec, destino):
    from playwright.sync_api import sync_playwright
    import pathlib
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    if "idioma" not in spec:          # 12/12: la placa pone sus textos en el idioma del canal
        from fx import canal
        spec = dict(spec, idioma=canal.idioma(cfg()))
    open(os.path.join(MOTOR, "spec", pid + ".js"), "w", encoding="utf-8").write("window.SPEC=" + json.dumps(spec, ensure_ascii=False) + ";")
    pagina = os.path.join(MOTOR, "_%s.html" % pid)
    open(pagina, "w", encoding="utf-8").write(open(os.path.join(MOTOR, "placa.html"), encoding="utf-8").read().replace("__ID__", pid))
    chrome = os.environ.get("CHROME", "/usr/bin/google-chrome")
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=chrome if os.path.exists(chrome) else None, args=["--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        err = []
        pg.on("pageerror", lambda e: err.append(str(e)))
        pg.goto(pathlib.Path(pagina).resolve().as_uri())
        pg.wait_for_function("window.__ready === true", timeout=30000)
        pg.screenshot(path=destino, type="png")
        b.close()
    os.remove(pagina)
    if err:
        raise RuntimeError("Error en la placa: %s" % err[:2])


def producir(prueba=False, muestra=False, ya=False):
    c, est = cfg(), leer_estado()
    if prueba or muestra:
        os.environ["VL_PRUEBA"] = "1"
    else:
        os.environ.pop("VL_PRUEBA", None)
    P = c.get("placas", {})
    if (c.get("pausado") or not P.get("activo", True)) and not (prueba or muestra):   # 13/12: las muestras salen aunque el canal esté pausado (nunca se publican)
        log("Placas desactivadas."); return None
    est.setdefault("placas", {})
    if muestra:
        hora, dt = ahora().strftime("%H:%M"), ahora()
        datos = leer_json(NOTICIAS, {"items": []})
        if not datos.get("actualizado") or (ahora() - desde_iso(datos["actualizado"])).total_seconds() > 3 * 3600:
            noticias.main()
        cands = noticias.candidatas(est)
    elif prueba:
        from .producir import noticia_prueba
        cands = noticia_prueba()
        hora, dt = ahora().strftime("%H:%M"), ahora()
    else:
        hora, dt = None, None
        if ya:      # 12/12 (dueño): "publicala ahora para probar": sale en 10 minutos, con el aviso de siempre
            dt = (ahora() + datetime.timedelta(minutes=10)).replace(second=0, microsecond=0)
            hora = dt.strftime("%H:%M")
        from . import agenda as _ag
        # 13/12 (dueño: "si la rechazo, que vuelva a generar hasta 3"): una placa descartada (o fallida, o de muestra) ya
        # no ocupa su horario, igual que en vl/agenda.placa_falta; con 3 rechazos ese horario se da por perdido.
        ocupados = {x["programado"][:16] for x in est["placas"].values()
                    if x.get("estado") not in ("descartado", "borrado", "error", "muestra")}
        for h in ([] if ya else P.get("horarios", [])):
            hh, mm = map(int, h.split(":"))
            d = ahora().replace(hour=hh, minute=mm, second=0, microsecond=0)
            if ahora() + datetime.timedelta(minutes=20) <= d <= ahora() + datetime.timedelta(hours=3) and iso(d)[:16] not in ocupados \
                    and _ag.rechazos_placa(est, d) < _ag.MAX_RECHAZOS_PLACA:
                hora, dt = h, d; break
        if not hora and not ya:    # 13/12: la placa que GitHub dejó pasar (arrancó tarde) se recupera y sale en 10 minutos
            try:
                from . import agenda
                at = agenda.placa_atrasada(c, est)
                if at:
                    hora, dt = at[0], max(at[1], (ahora() + datetime.timedelta(minutes=10)).replace(second=0, microsecond=0))
                    log("Recupero la placa de las %s: la tarea programada arrancó tarde" % at[0])
            except Exception as e:
                log("Placas atrasadas no revisadas:", str(e)[:120])
        if not hora:
            log("No hay horario de placa en las próximas 3 horas."); return None
        datos = leer_json(NOTICIAS, {"items": []})
        if not datos.get("actualizado") or (ahora() - desde_iso(datos["actualizado"])).total_seconds() > 3 * 3600:
            noticias.main()
        cands = noticias.candidatas(est)
    tl = None
    from . import tierlist
    if os.environ.get("VL_PLACA_TIPO") == "tierlist" or (not (prueba or muestra) and tierlist.toca(c, est, dt)):
        try:   # sábados: la tierlist de la semana (orden por comentarios REALES, casilleros solo con lo ya verificado)
            tl = tierlist.armar(est, c, cands=tierlist.ejemplo(c) if prueba else None)
        except Exception as e:
            log("Tierlist no armada:", str(e)[:200])
        if not tl:
            log("Tierlist no disponible: esta placa sale con el formato de siempre")
    if ya and not tl:
        log("Turro list: no se pudo armar ahora (mirá arriba por qué); no se publica otra cosa en su lugar"); return None
    if not cands and not tl:
        log("No hay noticias para la placa."); return None
    finde = (dt or ahora()).weekday() >= 5
    tipo = os.environ.get("VL_PLACA_TIPO") or aprender.elegir(est, "placa_tipo", TIPOS_FINDE if finde else TIPOS_SEMANA)
    if tl:
        (p, n), motor, tipo = tl, "tierlist", "tierlist"
    else:
        p, n, motor = (plantilla(cands[0]), cands[0], "plantilla") if prueba and not os.environ.get("GEMINI_API_KEY") else escribir(est, cands, tipo, c)
    if motor == "plantilla" and muestra:
        # 13/12 (dueño): una muestra de plantilla (el titular pelado) no muestra nada del sistema y confunde: no se arma
        log("Muestra de placa: la IA no logró una placa válida (arriba, por qué). No mando una de plantilla."); return None
    if motor == "plantilla" and not (prueba or muestra):
        # una placa genérica de plantilla no genera debate y suma "contenido repetido" (Meta y YouTube bajan el alcance y la
        # monetización de las páginas que publican plantillas). Mejor no publicar: la red de seguridad reintenta más tarde.
        log("La IA no dio una placa válida: no publico una de plantilla (se reintenta en la próxima vuelta)."); return None
    if prueba and os.environ.get("VL_PLACA_JSON"):
        p, motor = json.load(open(os.environ["VL_PLACA_JSON"], encoding="utf-8")), "ejemplo"
        log("Verificador:", verificar(p, n, c) or "OK")
    tema = os.environ.get("VL_TEMA") or aprender.elegir(est, "tema_visual", c["video"]["temas_visuales"])
    duelo = escena = None
    if not tl and p.get("tipo") in ("frase", "titular", "dato"):
        # 11/12 (dueño): la grieta solo cuando los dos chocan de igual a igual; si uno critica al otro, va en escena
        if str(p.get("choque") or "").lower().startswith("enfrent"):
            try:
                duelo = elegir_duelo(n, p)
            except Exception as e:
                log("Duelo no disponible:", str(e)[:200])
        # 1 de cada 5 placas sale con la foto completa (variedad, y el aprendizaje compara: el tipo de fondo queda anotado)
        prob = float((c.get("placas") or {}).get("escenas_prob", 0.8))
        if not duelo and (c.get("placas") or {}).get("escenas", True) and (random.random() < prob or os.environ.get("VL_PRUEBA")):
            try:
                escena = elegir_escena(n, p)
            except Exception as e:
                log("Escena no disponible:", str(e)[:200])
    foto, credito = (None, "") if (tl or duelo or escena) else elegir_foto(est, n, p)
    fondo = "diseno"
    if foto:
        fondo = "foto"
    if duelo:
        fondo, credito = "duelo", duelo["credito"]
    if escena:
        fondo, credito = ("escena" if escena.get("b") else "protagonista"), escena["credito"]
    otros = len(n.get("fuentes", [])) - 1
    foto_cara = None
    if foto:      # 13/12: la cara de la foto, para dejarle aire arriba (antes se cortaba la frente)
        try:
            from . import imagenes
            foto_cara = imagenes.cara(os.path.join(MOTOR, foto))
        except Exception:
            pass
    spec = dict(p, tema=tema, foto=foto, foto_cara=foto_cara, duelo=duelo, escena=escena, credito=credito, marca=c["marca"], usuario=c.get("usuario_instagram", ""), tag=random.choice(TAGS), medio=n["fuente"],
                fuente=n["fuente"] + (" y %d más" % otros if otros > 0 and not _ingles() else ""))
    if tl:
        spec["fuente"] = n["fuente"]
        if p.get("creditos"):          # turro list: los créditos de las 4 fotos, abajo de todo
            spec["credito"] = p["creditos"]
    pid = "placa-" + ahora().strftime("%Y%m%d-%H%M%S") + "-" + slug(n["titulo"], 24)
    spec.setdefault("id", pid)          # la grieta se dibuja distinta en cada placa (semilla = id)
    os.makedirs(SALIDA, exist_ok=True)
    img = os.path.join(SALIDA, pid + ".png")
    render(pid, spec, img)
    from .comun import hashtags_finales
    tags = " ".join(hashtags_finales(p.get("hashtags"), c["hashtags"], c.get("marca")))
    cap = "%s\n\n" + ("📰 Source: " if _ingles() else "📰 Fuente: ") + "%s\n\n%s"
    cap = cap % (p.get("caption", "").strip(), ", ".join(n.get("fuentes", [n["fuente"]])[:3]), tags)
    modo = c["aprobacion"]["modo"]
    est["placas"][pid] = {"id": pid, "estado": "muestra" if muestra else ("aprobado" if modo == "automatico" else "pendiente"), "creado": iso(), "programado": iso(dt),
                          "hora": hora, "tipo": p.get("tipo", tipo), "motor": motor, "placa": p, "caption": cap, "prueba": prueba,
                          "noticia": {k: n.get(k) for k in ("id", "titulo", "fuente", "fuentes", "link", "tema")},
                          "brazos": [["placa_tipo", p.get("tipo", tipo)], ["placa_fondo", fondo], ["placa_dia", "finde" if finde else "semana"],
                                     ["tema", n["tema"]], ["tema_visual", tema]], "fondo": fondo}
    if tl:
        est["placas"][pid]["brazos"] = []
    if n.get("id") and not muestra:
        est["usadas"] = (est.get("usadas", []) + [n["id"]])[-300:]
    if not muestra and not tl:   # la tierlist es un formato fijo de los sábados: no entra en lo que aprende el sistema
        aprender.marcar_uso(est, "placa_tipo", p.get("tipo", tipo))
    guardar_estado(est)
    log("Placa %s lista (%s, %s) para las %s" % (pid, p.get("tipo"), motor, hora))
    return pid


def subir():
    est = leer_estado()
    if not github.activo():
        return
    for x in est.get("placas", {}).values():
        if x.get("issue") or x["estado"] not in ("pendiente", "aprobado", "muestra"):
            continue
        png = os.path.join(SALIDA, x["id"] + ".png")
        if not os.path.exists(png):
            continue
        a = github.subir_asset(png)
        c = cfg()
        nota = "Si no respondés en %d minutos, se publica sola." % c["aprobacion"]["minutos_silencio"] if c["aprobacion"]["modo"] == "silencio" else ""
        es_muestra = x["estado"] == "muestra"
        if es_muestra:
            nota = "Es una muestra: no se publica nunca."
        cuerpo = "\n".join(["![placa](%s)" % a["browser_download_url"], "",
                            "**Sale:** %s · **Tipo:** %s · **Noticia:** [%s](%s)" % (desde_iso(x["programado"]).strftime("%d/%m %H:%M"), x["tipo"],
                                                                              x["noticia"]["titulo"], x["noticia"].get("link") or "#"),
                            "", "**Texto:**", "```", x["caption"], "```"] + ([] if es_muestra else ["Respondé: `publicar` · `ahora` · `descartar: motivo`"]) + ["", "_%s_" % nota])
        titulo = ("🧪 MUESTRA placa (no se publica) · %s" % x["noticia"]["titulo"][:60]) if es_muestra else \
                 ("🖼️ Placa %s · %s" % (desde_iso(x["programado"]).strftime("%d/%m %H:%M"), x["noticia"]["titulo"][:60]))
        iss = github.crear_issue(titulo, cuerpo, ["aviso"] if es_muestra else ["pendiente"])
        x["issue"] = iss["number"]
        guardar_estado(est)


def publicar():
    from .publicar import APROBAR, DESCARTAR
    c, est = cfg(), leer_estado()
    if c.get("pausado"):
        return
    for x in est.get("placas", {}).values():
        if x["estado"] != "pendiente":
            continue
        dec = None
        if x.get("issue") and github.activo():
            for com in github.comentarios(x["issue"]):
                if com.get("author_association") in ("OWNER", "MEMBER", "COLLABORATOR"):
                    t = com.get("body", "")
                    dec = "descartar" if DESCARTAR.search(t) else ("ahora" if re.match(r"^\s*ahora", t, re.I) else "publicar") if APROBAR.search(t) else dec
                    if dec == "descartar":
                        x["motivo_descarte"] = github.motivo(t) or "sin motivo"
        if dec == "descartar":
            x["estado"] = "descartado"
            # 11/12: el descarte también cuenta para aprender qué tipo de placa no te gusta (como en los reels)
            try:
                est.setdefault("brazos", {}).setdefault("placa_tipo", {}).setdefault(
                    x.get("tipo") or (x.get("placa") or {}).get("tipo", ""), {"ok": 0, "mal": 0, "usos": 0})["mal"] += 0.5
            except Exception:
                pass
            github.comentar(x["issue"], "🗑️ Descartada. La IA lo va a tener en cuenta en las próximas placas "
                            "(si quedan intentos, se arma otra para ese horario).")
            github.cerrar(x["issue"], ["descartado"])
            try:   # 13/12 (dueño): el motivo de un descarte es una regla para siempre, no solo para las 6 últimas placas
                m_ = github.motivo(x.get("motivo_descarte") or "")
                if m_ and m_ != "sin motivo":
                    from . import lecciones
                    lecciones.agregar("El dueño descartó una placa por esto (no repetir este error): " + m_, "descarte de " + x["id"])
            except Exception as e:
                log("Descarte de placa no guardado como lección:", str(e)[:120])
        elif dec:
            x["estado"] = "aprobado"
            if dec == "ahora":
                x["programado"] = iso()
        elif c["aprobacion"]["modo"] == "silencio" and (ahora() - desde_iso(x["creado"])).total_seconds() / 60 >= c["aprobacion"]["minutos_silencio"]:
            x["estado"] = "aprobado"
    for x in est.get("placas", {}).values():
        if x["estado"] in ("pendiente", "aprobado") and (ahora() - desde_iso(x["programado"])).total_seconds() > 3 * 3600:
            x["estado"] = "vencido"
    listas = [x for x in est.get("placas", {}).values() if x["estado"] == "aprobado" and desde_iso(x["programado"]) <= ahora() + datetime.timedelta(minutes=15)]
    if not listas:
        guardar_estado(est); return
    tok = meta.token_pagina()
    x = sorted(listas, key=lambda y: y["programado"])[0]
    png = os.path.join(SALIDA, x["id"] + ".png")
    if not os.path.exists(png):
        os.makedirs(SALIDA, exist_ok=True)
        if not (github.activo() and github.bajar_asset(x["id"] + ".png", png)):
            x["estado"] = "error"; guardar_estado(est); return
    # cada red por separado: si Instagram falla, la placa igual sale en Facebook (que también paga por fotos)
    errores = {}
    if not x.get("media_id"):
        try:
            r = meta.publicar_foto_instagram(png, x["caption"], tok, ia=False)
            x.update({"media_id": r["id"], "permalink": r.get("permalink")})
            log("Placa publicada en Instagram:", r.get("permalink"))
        except Exception as e:
            errores["Instagram"] = str(e)[:300]; log("Placa: Instagram falló:", e)
    if c["meta"]["publicar_en_facebook"] and not x.get("facebook_id"):
        try:
            x["facebook_id"] = meta.publicar_foto_facebook(png, x["caption"], tok)["id"]
            log("Placa publicada en Facebook:", x["facebook_id"])
        except Exception as e:
            errores["Facebook"] = str(e)[:300]; log("Placa: Facebook falló:", e)
    if x.get("media_id") or x.get("facebook_id"):
        x["estado"] = "publicado"; x.setdefault("publicado", iso())
        if errores:
            x["errores_publicacion"] = errores
        if x.get("issue"):
            enl = " · ".join(y for y in (x.get("permalink") or x.get("media_id"), x.get("facebook_id") and "Facebook " + x["facebook_id"]) if y)
            github.comentar(x["issue"], "🚀 Publicada: %s%s" % (enl, ("\n\n⚠️ No salió en: " + ", ".join(errores)) if errores else ""))
            github.cerrar(x["issue"], ["publicado"])
    else:
        x["intentos"] = x.get("intentos", 0) + 1
        log("Error publicando placa:", errores)
        if x["intentos"] >= 3:
            x["estado"] = "error"; github.avisar("⚠️ No se pudo publicar una placa", "`%s`: %s" % (x["id"], errores))
    guardar_estado(est)


def medir():
    """A las 24 h compara los comentarios de cada placa con las anteriores y aprende qué tipo rinde más."""
    est = leer_estado()
    pub = [x for x in est.get("placas", {}).values() if x["estado"] == "publicado" and x.get("media_id")]
    if not pub:
        return
    tok = meta.token_pagina()
    for x in pub:
        if (ahora() - desde_iso(x["publicado"])).total_seconds() < 7 * 86400:
            try:
                x["vivo"] = {"ig": meta.metricas(x["media_id"], tok), "t": iso()}
            except Exception:
                pass
        if "metricas_24h" in x or (ahora() - desde_iso(x["publicado"])).total_seconds() < 24 * 3600:
            continue
        x["metricas_24h"] = dict(meta.metricas(x["media_id"], tok)) or meta.interacciones_basicas(x["media_id"], tok)
        x["metricas_24h"].setdefault("comments", meta.interacciones_basicas(x["media_id"], tok).get("comments", 0))
        if x.get("facebook_id"):   # los comentarios de Facebook también cuentan (Facebook paga por la interacción en fotos)
            try:
                j = meta.llamar("GET", str(x["facebook_id"]), tok, {"fields": "comments.summary(true).limit(0)"}, intentos=1)
                x["metricas_24h"]["fb_comments"] = ((j.get("comments") or {}).get("summary") or {}).get("total_count") or 0
            except Exception:
                pass
        tot = lambda y: (y["metricas_24h"].get("comments") or 0) + (y["metricas_24h"].get("fb_comments") or 0)
        hist = [tot(y) for y in pub if y is not x and y.get("metricas_24h")]
        if len(hist) >= 3:
            v = tot(x)
            p = (sum(1 for h in hist if h < v) + 0.5 * sum(1 for h in hist if h == v)) / len(hist)
            for g, k in x["brazos"]:
                b = est["brazos"].setdefault(g, {}).setdefault(k, {"ok": 0, "mal": 0, "usos": 0})
                w = 1.0 if g == "placa_tipo" else 0.3
                b["ok"] += round(w * p, 4); b["mal"] += round(w * (1 - p), 4)
        log("Placa %s: %s" % (x["id"], x["metricas_24h"]))
    guardar_estado(est)


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "producir"
    if a == "producir":
        producir() and subir()
    elif a == "prueba":
        producir(prueba=True)
    elif a == "muestra":
        producir(muestra=True) and subir()
    elif a == "turro-ya":       # la Turro list de esta semana, ya (sale en 10 minutos con su aviso)
        os.environ["VL_PLACA_TIPO"] = "tierlist"
        producir(ya=True) and subir()
    elif a == "subir":
        subir()
    elif a == "publicar":
        publicar()
    elif a == "medir":
        medir()
