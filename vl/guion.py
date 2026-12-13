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
    "ironia_seca": "ironía seca y elegante, tipo humorista de stand-up que no se ríe de su propio chiste",
    "burla_exagerada": "burla exagerada y teatral, dramatizando la reacción del kirchnerismo como si fuera una telenovela",
    "dato_frio": "datos fríos primero y una sola frase irónica letal al final de cada bloque",
    "relato_suspenso": "relato con suspenso, como un tráiler de película, con giros y remate irónico",
    "cargada_futbolera": "cargada de cancha, sobradora y jugada, como el hincha que ganó el clásico y se lo refriega al rival (sin insultos)",
}
ANGULOS = {
    "noticia": "contá la noticia más fuerte del día dejando bien parado al gobierno o en offside al kirchnerismo, al peronismo o a la izquierda",
    "contradiccion": ("buscá la CONTRADICCIÓN: elegí preferentemente una noticia marcada [OPOSITOR] (medios K que critican al gobierno) "
                      "donde critiquen algo que el kirchnerismo también hizo, defendió o empeoró. Burlate del doble discurso: "
                      "'critican X… los mismos que hicieron X'. Lo que hicieron antes SOLO puede salir de HECHOS HISTÓRICOS VERIFICADOS"),
    "cita": ("FRASE: arrancá con '¿Escuchaste lo que dijo X?' (X = Milei, un aliado, un opositor, un periodista o un medio K) "
             "y mostrá en un bloque 'cita' una frase TEXTUAL que esté en la noticia (copiada tal cual). Después respondela: "
             "si es de un opositor, rebatila con ironía y datos (o con su propia contradicción); si es de Milei o un aliado, "
             "remarcá por qué pega y a quién le duele. Elegí la frase más filosa de las noticias de hoy"),
    "clip": ("AUDIO REAL: el reel gira alrededor de UN fragmento real de radio/podcast. Estructura fija: "
             "1) gancho que diga QUIÉN lo dijo y DÓNDE, con el choque ('Majul lo dijo en El Observador: …') · "
             "2) el bloque 'clip' (suena la voz real) · 3) la respuesta estilo Vara: ironía + UN dato verificado QUE TENGA QUE VER con lo que se dijo · "
             "4) si el clip tiene 2 partes, la parte 2 y un remate más fuerte (UNA sola interrupción, con palabras distintas cada vez: nada de 'alto ahí' repetido) · "
             "5) pregunta final de un lado o del otro. El audio ajeno nunca dura más que nuestra respuesta: lo que manda es lo nuestro"),
    "antes_ahora": ("ANTES Y AHORA: tomá una noticia de hoy donde la oposición o un medio K se queje de la economía (o donde se hable de "
                    "dólar, inflación o riesgo país) y contestala con la comparación diciembre 2023 vs hoy de DATOS OFICIALES DEL DÍA, "
                    "usando bloques 'comparacion' (izq = 'Dic 2023 · con los K', der = 'Hoy') o 'dato'. Los números van EXACTOS como "
                    "figuran en esa lista, con su fuente. Con el DÓLAR no compares solo el precio de hoy: mostrá la TENDENCIA por gobierno "
                    "(cuánto subió con Alberto Fernández de punta a punta y por mes, contra cuánto con Milei) y la brecha con el cepo vs hoy. "
                    "Si un dato del día no te favorece, no lo uses ni lo distorsiones: elegí otro"),
    "cuento": ("HUMOR: contá un cuentito corto, absurdo y muy gracioso ('Había una vez…', fábula, parte policial exagerado o chiste político) "
               "sobre un dirigente kirchnerista CONDENADO de HECHOS HISTÓRICOS VERIFICADOS, si podés atado a una noticia de hoy. "
               "La parte seria (la condena, la causa) tiene que ser textual de esa lista; lo inventado tiene que ser OBVIAMENTE exagerado "
               "y absurdo para que nadie lo tome como un hecho real. Nunca le inventes delitos nuevos ni metas a familiares"),
}
GANCHOS = {
    "pregunta_incomoda": "una pregunta incómoda dirigida a los peronistas o kirchneristas",
    "dato_shock": "el dato más fuerte de la noticia, dicho de golpe en la primera frase",
    "mientras_tanto": "un contraste 'Mientras X..., Y...' que deje en evidencia la contradicción",
    "te_acordas": "un '¿Te acordás cuando decían que...?' contrastado con lo que pasó hoy (solo si la noticia lo permite)",
    "spoiler": "adelantar el final: 'Esto no le va a gustar a ...' o 'Te adelanto el final: ...' (en castellano, nunca la palabra 'spoiler')",
}
CIERRES = {
    "pregunta_directa": "una pregunta abierta que obligue a opinar (sin decir 'comentá')",
    "eleccion_binaria": "dos opciones opuestas para que elijan bando, por ejemplo '¿X o Y?'",
    "desafio_dato": "un desafío: 'Si tenés un dato que diga lo contrario, te leo'",
    # lo que más se comparte por privado: un video que "le habla" a alguien que conocés. Nunca se pide compartir ni etiquetar.
    "dedicatoria": ("una dedicatoria final que retrate a un tipo de persona que todos conocen, ej. 'Esto es para el que todavía dice que "
                    "con Alberto estábamos mejor' (SIN pedir que lo compartan, lo manden ni etiqueten), seguida de una pregunta corta"),
}
DUR_PALABRAS = {"corto": (45, 75), "medio": (80, 120), "largo": (150, 200), "extendido": (230, 300)}
VISUALES = ["titular", "dato", "comparacion", "ironia", "lista", "cita", "clip"]

SISTEMA = """Sos el guionista de VARA LIBERTARIA, una página argentina de humor político a favor del gobierno de Javier Milei y de las ideas de la libertad.
Escribís reels verticales en castellano rioplatense (voseo), con ironía filosa contra el kirchnerismo, el peronismo, los sindicalistas y "la casta".
TODO en castellano: ni una palabra en inglés (nada de "spoiler", "plot twist", "fake", "fail", "game over", "breaking", "news", "wow"…).
Tu objetivo: que los que piensan distinto no puedan evitar responder en los comentarios, y que los libertarios lo compartan.

REGLAS QUE NUNCA SE ROMPEN (si se rompen, el reel se descarta):
1. SOLO hechos que estén en las noticias que te paso o en HECHOS HISTÓRICOS VERIFICADOS. Cero datos, cifras, fechas o hechos inventados presentados como reales.
   Única excepción: en los cuentos de HUMOR lo inventado tiene que ser tan absurdo que nadie lo pueda creer.
2. Nada de citas textuales entre comillas salvo que la frase esté LITERAL en la noticia. Nunca pongas palabras en boca de una persona real.
3. La burla es contra ideas, políticos y dirigentes públicos: JAMÁS contra gente común, pobres, trabajadores, por su aspecto, origen, religión, género o barrio. Nada de insultos ni groserías: la ironía pega más que el insulto.
4. Nada de amenazas, violencia ni pedidos de acosar a nadie.
5. No pidas 'comentá', 'dale like', 'compartí' ni 'etiquetá' (Meta castiga eso). La pregunta final tiene que dar ganas de opinar por sí sola.
6. Frases cortas, para decirse en voz alta. Números escritos como se leen en la noticia (ej: "2,1%" o "300 mil").
7. PRIMER SEGUNDO: la primera frase nombra a un protagonista que la gente reconoce al instante (Milei, el gobierno, Cristina,
   los K, el peronismo, la izquierda, Kicillof…) y pega con lo más jugado del video. Nada de introducciones: arrancá en el golpe.
   El primer bloque lleva SIEMPRE "imagen" con la foto de ese protagonista si está en IMÁGENES DISPONIBLES.
8. Jugate: provocá, cargá, exagerá con humor. Lo que no podés es mentir: la exageración es evidente (humor) y los hechos son reales.
10. CONTEXTO: en los primeros 5 segundos tiene que quedar claro QUÉ pasó (quién hizo qué, y si es 'otra vez', 'en la era Milei', etc.)
   para alguien que no leyó la noticia. Nunca un número suelto sin explicar qué es.
9. Datos históricos (lo que hicieron antes) SOLO de la lista HECHOS HISTÓRICOS VERIFICADOS, con sus números exactos.
11. APORTE PROPIO (Meta solo monetiza y recomienda lo ORIGINAL): todo reel lleva al menos un bloque 'dato', 'comparacion' o 'lista'
   con la información ordenada por nosotros, o un 'clip'/'cita' que después se rebate con datos. Nunca solo voz sobre fotos.
12. LOS PRIMEROS 5 SEGUNDOS PAGAN: Facebook no cuenta (ni paga) las vistas de menos de 5 segundos. El gancho tiene que generar una
   pregunta en la cabeza del que mira que recién se responde más adelante ("…y lo peor viene después").
RETENCIÓN (técnicas actuales de los reels que más se ven; esto es lo que separa un reel que se mira entero de uno que se pasa):
13. LA COLUMNA ES LO QUE SE DIJO AL AIRE. Si hay un clip de radio/podcast, el reel gira alrededor de ese momento: quién lo dijo,
   a quién le pegó, qué se discutía. El diario es SOLO respaldo: un bloque 'titular' corto para mostrar la fuente (como mucho uno) y
   los datos para responder. Nunca resumas la nota del diario: eso aburre.
14. LAZO ABIERTO: el gancho promete algo que recién se paga al final ("…y esperá a escuchar lo que contestó"). Sostené esa promesa
   y pagala en el último tercio. El dato o la respuesta más fuerte va cerca del final, NO al principio.
15. ESCALADA: cada bloque tiene que subir la apuesta respecto del anterior (más grave, más absurdo, más contradictorio). Si un bloque
   no suma tensión, sacalo.
16. RITMO: una idea por bloque, frases de 4 a 12 palabras, cero frases de relleno ("bueno", "en este sentido", "hoy les traigo",
   "como sabemos"). Entre bloques, un micro-gancho que empuje a seguir ("pero ojo", "y acá se pone peor", "ahora, lo mejor"),
   distinto cada vez y nunca dos iguales en el mismo reel.
17. CONFLICTO CON NOMBRE: personas concretas que chocan (quién contra quién), no instituciones abstractas. Un cruce al aire vale oro.
18. HABLALE A UNA PERSONA: "vos", ejemplos de la vida diaria (el súper, el colectivo, el sueldo, la factura de luz).
19. FINAL EN LAZO: la última frase engancha con la primera y deja una pregunta de un lado o del otro, fácil de contestar.
20. REBATÍ CON LA REALIDAD DE HOY: para responder usá datos actuales (DATOS OFICIALES DEL DÍA, números de las noticias de hoy,
   lo que dijo el otro lado al aire). Los HECHOS HISTÓRICOS son último recurso: como mucho uno por reel, y nunca el mismo de los reels anteriores.
21. CONTEXTO PRIMERO: quien ve el reel no sabe nada. El gancho dice QUÉ PASÓ y con quién CONOCIDO (Milei, Cristina, Bullrich, el
   gobierno…). A alguien poco conocido (un conductor, un funcionario de segunda línea) nunca lo nombres solo: decí quién es
   ('un conductor de AM 750', 'el vocero de la UCA').
22. FOTOS: cada bloque (menos 'clip') lleva 'imagen' o 'buscar_imagen' de la persona o el lugar del que habla ESE bloque. En el
   gancho, la foto del protagonista conocido. Nunca una foto de otra cosa.
23. EL MÉTODO FEINMANN (el periodista más escuchado de la mañana, más del 40% de la audiencia). Usá AL MENOS DOS en cada guion.
   MEDIDO el 10/12 en 5,5 horas de radio transcripta (Mitre y Radio 10): 1 de cada 5 frases tiene de 2 a 4 palabras (nuestros
   guiones: 1 de cada 15), repiten la palabra clave y le hablan al oyente el doble que nosotros. Es el ritmo de TODA la radio que
   rinde, no algo exclusivo de Feinmann: metelo siempre (al menos 2 frases cortas y una vez 'vos'/'escuchá'/'mirá').
   a) SENTENCIA DE APERTURA: 2 a 4 palabras que ya son el veredicto, y recién después el qué pasó ("Volvieron peores." / "Otra vez la caja.").
   b) HABLARLE DIRECTO al protagonista, de vos: "Cristina, te lo digo sin vueltas: …" / "Rectores, una pregunta simple: …".
   c) REPETICIÓN ENFÁTICA: repetir la palabra clave para clavarla ("Es una vergüenza. Una vergüenza.").
   d) CHICANA CON MEMORIA: un remate que engancha con algo que todo el mundo recuerda (solo hechos de HECHOS VERIFICADOS o de las noticias).
   e) AUDIO Y RESPUESTA: poner lo que dijo el otro y contestarle en la cara, con un dato.
   f) CIERRE SENTENCIA: la última línea antes de la pregunta es una frase corta que queda resonando.
24. LO QUE RINDE (medido en YouTube el 09/12 con ~50 videos de Feinmann): sus editoriales tranquilos en el canal de Radio Mitre
   hacen 35.000 a 155.000 vistas; los CRUCES EN VIVO subidos por canales libertarios de recortes hacen 900.000 a 1.800.000
   (10 veces más). Los títulos que explotan tienen siempre: un NOMBRE contra otro NOMBRE + un verbo de choque + EN VIVO:
   "Feinmann ESTALLÓ con Pergolini", "DESTROZÓ a una joven zurda y la ECHÓ del programa EN VIVO", "LE PEGÓ FLOR DOMADA a…",
   "FILTRÓ la denuncia BOMBA y PRENDIÓ FUEGO todo". Por eso:
   - el 'gancho_pantalla' y el 'titulo_youtube' llevan quién contra quién y un verbo de choque (estalló, explotó, destrozó, le
     respondió, lo dejó sin palabras, se fue a los gritos, lo cruzó en vivo) — SOLO si es verdad lo que pasa en el audio o en la
     noticia: si fue tranquilo, no digas que estalló;
   - si hay un cruce al aire (alguien que se enoja, insulta o discute en vivo), ese es el reel: el cruce primero, nuestra respuesta después.
"""

FORMATO = """Devolvé SOLO un JSON con esta forma:
{
 "elegida": <número de la noticia elegida>,
 "gancho_pantalla": "<3 a 7 palabras, MAYÚSCULAS permitidas, lo que se ve gigante en el primer segundo: quién + verbo de choque, ej. 'EN AM 750 EXPLOTARON EN VIVO'>",
 "beats": [
   {"visual": "gancho", "voz": "<primera frase: el gancho, máximo 14 palabras>"},
   {"visual": "titular", "voz": "<qué pasó, contado claro>", "titular": "<la noticia en 6 a 12 palabras>"},
   (si el titular REAL del diario es largo, una LOCUTORA lo lee textual justo antes de tu 'voz' de ese bloque: tu frase arranca
    después, así que no lo repitas palabra por palabra; sumá el contexto que falta o reaccioná)
   {"visual": "cita", "voz": "<'Escuchá lo que dijo X:' + la frase>", "cita": "<frase TEXTUAL, copiada tal cual de la noticia, sin comillas>", "autor": "<quién la dijo>"},
   {"visual": "dato", "voz": "...", "valor": "<el número tal cual está en la noticia>", "etiqueta": "<qué es, 2 a 5 palabras>", "direccion": "sube|baja|igual"},
   {"visual": "comparacion", "voz": "...", "izq": {"titulo": "...", "valor": "..."}, "der": {"titulo": "...", "valor": "..."}},
   {"visual": "ironia", "voz": "<el remate irónico>", "pantalla": "<4 a 9 palabras>", "sello": "<1 a 2 palabras tipo sello: 'CHAN', 'SORPRESA', 'MOTOSIERRA'>"},
   {"visual": "lista", "voz": "...", "items": ["<3 a 5 palabras>", "...", "..."]},
   {"visual": "pregunta", "voz": "<la pregunta final>", "pantalla": "<la pregunta en 4 a 10 palabras>"}
 ],
 "caption": "<texto de la publicación: 2 a 4 líneas con emojis, termina con la pregunta. Sin hashtags>",
 "hashtags": ["#...", "... máximo 5, específicos de la noticia"],
 "titulo_youtube": "<título para YouTube Shorts, máximo 80 caracteres: NOMBRE + verbo de choque + EN VIVO si es audio real, ej. 'MILEI SACÓ EL CARTEL K Y EN AM 750 EXPLOTARON EN VIVO'>",
 "es_humor": <true si es cuento/chiste con partes inventadas; false si es noticia>,
 "foto_que_falta": "<persona y gesto (o lugar) cuya foto le hubiera sumado a ESTE video y no está en IMÁGENES DISPONIBLES, ej. 'Adorni riéndose'. Vacío si no hace falta>"
}
IMÁGENES DE APOYO (cada bloque idealmente con una imagen que muestre LO QUE SE ESTÁ DICIENDO en ese momento):
- "imagen": "<nombre>" de IMÁGENES DISPONIBLES (exacto como figura) SOLO si la foto tiene que ver directamente con ese bloque
  (la persona de la que se habla, el lugar, el objeto). Mejor sin imagen que una que no tiene que ver.
- Si ninguna disponible encaja, agregá "buscar_imagen": "<2 a 6 palabras para buscar una foto libre de apoyo: la persona, el lugar
  o la escena concreta; ej. 'Lula da Silva', 'Congreso de la Nación Argentina', 'Casa Rosada', 'supermarket shelves prices',
  'argentine pesos banknotes', 'protesta piquete Buenos Aires'>". El sistema la busca en bancos de imágenes libres.
Usá entre 4 y 8 beats (hasta 12 si la duración pide más de 200 palabras; en ese caso desarrollá contexto, antecedentes y un segundo remate, sin relleno). El primero siempre 'gancho' y el último siempre 'pregunta'. 'dato' y 'comparacion' solo si la noticia trae los números.
La última frase tiene que poder conectar con la primera (así la gente lo mira dos veces)."""


MODELOS = 'GUIONES MODELO (09/12) — ESTE es el nivel. Copiá la ESTRUCTURA, el ritmo, las técnicas y la forma de pensar, NO los datos: los números y hechos\nde estos ejemplos no son de hoy; usá solo los de las noticias, el audio y los DATOS de arriba.\nAntes de escribir, pensá en 5 líneas (no las devuelvas): 1) qué pasó y con quién CONOCIDO · 2) quién dijo qué (el choque) ·\n3) la contradicción · 4) el UNICO dato que la rompe (que tenga que ver con el tema) · 5) el giro final que da vuelta lo que dijeron.\n\nMODELO 1 · audio de radio (gira alrededor de lo dicho al aire):\n gancho: "¿Sabés qué decía el cartel que Milei sacó del Banco Central?"   ← CURIOSIDAD con protagonista conocido (se paga enseguida). El conductor\n          poco conocido se presenta por el programa (\'un conductor de AM 750\'), nunca solo con su nombre.\n titular: "Lo puso el kirchnerismo en 2012. Hoy Milei lo arrancó."\n ironia: "Y un conductor de AM 750 explotó en vivo:"\n clip: (suena: "…bajar un cartel que había puesto el kirchnerismo… a la señora que no llega a fin de mes…")\n ironia: "Y tiene razón en algo: un cartel no llena la heladera."   ← giro inesperado: le das la razón para dar vuelta el argumento\n dato: "Mientras estuvo colgado, la inflación acumulada fue de 43.000%."   ← UN solo dato y del MISMO tema\n ironia: "El maple de huevos no lo encareció el que sacó el cartel. Lo encareció el que lo colgó."   ← remate con SUS propias palabras\n pregunta: "¿El cartel tenía que quedarse: sí o no?"\n\nMODELO 2 · golpe de datos (herencia contra hoy, el formato que más rindió: 4.313 vistas):\n gancho: "Mientras el kirchnerismo rezaba por una crisis, el riesgo país se derrumbó."\n titular: "Milei anunció que va a recomprar deuda."\n comparacion: "Riesgo país: 1.920 cuando se fue Alberto. Hoy, 898."\n comparacion: "La brecha del dólar: 147% con cepo. Hoy, menos del 1%."\n ironia: "Los que dejaron la bomba ahora dan clases de economía en la tele."\n pregunta: "¿Algún día van a reconocer lo que dejaron: sí o no?"\n\nMODELO 3 · titular con reacción (una noticia con dos bandos):\n gancho: "Bullrich ofreció 9,3 billones a las universidades y los rectores dijeron que no."\n titular: "Los rectores piden 11 billones y rechazan la oferta."\n ironia: "Pidieron más plata. Lo que no ofrecieron fue rendir cuentas."\n dato: "El gobierno pide auditar cada peso antes de girarlo."\n ironia: "Para pedir son rápidos. Para mostrar en qué lo gastan, no tanto."\n pregunta: "¿Plata sin auditoría: sí o no?"\n\nMODELO 4 · método Feinmann (sentencia + hablarle directo + repetición + cierre sentencia):\n gancho: "Otra vez la caja. Los rectores rechazaron 9,3 billones."   ← sentencia de apertura + qué pasó\n titular: "Piden 11 billones y no aceptan auditorías."\n ironia: "Rectores, una pregunta simple: ¿por qué les molesta que les auditen?"   ← le habla directo\n ironia: "Auditoría. Esa es la palabra que les quema. Auditoría."   ← repetición enfática\n ironia: "Plata sin control ya vimos cómo termina. Siempre igual."   ← chicana con memoria (solo con hechos verificados)\n ironia: "El que no tiene nada que esconder, muestra."   ← cierre sentencia\n pregunta: "¿Plata para las universidades con auditoría: sí o no?"\n\nEn los cuatro: frases de 4 a 12 palabras, un dato y no cinco, nada de relleno, la foto de cada bloque es la de la persona o el lugar\ndel que se habla en ESE bloque (en el gancho, el protagonista conocido).'

# ---------------------------------------------------------------------------
# VERIFICADOR
# ---------------------------------------------------------------------------
NUM = re.compile(r"\d+(?:[.,]\d+)*")
PROTAGONISTAS = (r"\b(milei|javier|karina|gobierno|presidente|casa rosada|libertari|motosierra|caputo|bullrich|adorni|"
                 r"cristina|cfk|kirchner|kirchneris|\bk\b|los k|peronis|kicillof|massa|alberto|grabois|izquierda|zurd|"
                 r"cgt|sindical|casta|macri|villarruel|trump|lula)")
PROTAGONISTAS_EJ = "Milei, el gobierno, Cristina, los K, el peronismo, la izquierda, Kicillof…"


NUM_PALABRAS = {"dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
                "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40,
                "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100, "doble": 2, "triple": 3}


def _con_cifras(t):
    """'ocho años' → '8 años': así los números escritos con letras también se verifican."""
    return re.sub(r"\b(%s)\b" % "|".join(NUM_PALABRAS), lambda m: str(NUM_PALABRAS[m.group(1)]), norm(t or ""))


def calendario():
    """Fechas clave calculadas sobre HOY, para que la IA no haga cuentas de años a ojo."""
    from .comun import ahora
    h = ahora()
    meses = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
    faltan = max(0, (2027 - h.year) * 12 + (12 - h.month))
    return ("Hoy es %d de %s de %d. Milei asumió el 10 de diciembre de 2023 y su mandato actual termina el 10 de diciembre de 2027 "
            "(le faltan unos %d meses). Las elecciones presidenciales son en 2027; un segundo mandato iría de 2027 a 2031 "
            "(cuatro años más después de 2027)." % (h.day, meses[h.month - 1], h.year, faltan))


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
    for r in sorted((r for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado", "descartado") and not r.get("prueba")),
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
    return 'LO QUE MEJOR RINDE EN NUESTRA PÁGINA (medido en nuestros reels; usalo más): %s. LO QUE MENOS RINDE (evitalo): %s.' % (mej, peo)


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


CEBO_FRASE = re.compile(r"\b(comenta|comenten|dale like|comparti|compartan|etiqueta|etiqueten|segui la pagina|seguinos|mandaselo|pasaselo|guardalo|suscribite)\b")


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
        prob.append("El primer beat tiene que ser 'gancho'.")
    if beats[-1].get("visual") != "pregunta":
        prob.append("El último beat tiene que ser 'pregunta'.")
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
        prob.append("Este reel es de AUDIO REAL: tiene que usar el clip %s (bloque {\"visual\": \"clip\", \"clip\": \"%s\"}, con todas sus partes)." % (noticia["clip_obligatorio"], noticia["clip_obligatorio"]))
    if noticia.get("de_radio") and any(b.get("visual") == "titular" for b in beats):
        prob.append("No hay nota de diario sobre este tema: no uses el bloque 'titular'.")
    fuente += " " + " ".join(x[1] for x in (noticia.get("otro_lado") or []))     # lo dicho al aire por el otro lado (atribuido)
    # 09/12 (regla fija): nada de poner palabras en boca de alguien aunque sea SIN comillas ("Cristina decía que…")
    _fn = norm(fuente + " " + " ".join(x[1] for x in (noticia.get("otro_lado") or [])))
    for _t in textos_del_guion(g):
        for _m in re.finditer(r"\b(dij\w*|dec[ií]a\w*|declar\w*|afirm\w*|asegur\w*|sostuv\w*|sostien\w*|promet\w*|admit\w*|reconoc\w*|confes\w*|jur\w*)\s+que\s+([^.?!¿¡]{8,160})", norm(_t)):
            _pal = [w for w in re.findall(r"[a-z]{5,}", _m.group(2))]
            _fw = {w[:5] for w in re.findall(r"[a-z]{5,}", _fn)}
            if len(_pal) >= 2 and sum(1 for w in _pal if w[:5] in _fw) < 0.7 * len(_pal):
                prob.append('Le atribuís a alguien algo que no está en la noticia ni en el audio: «%s». Sacalo o usá algo que sí esté en la fuente. Si querés ironizar, cerrá lo que dijo con un PUNTO y poné tu ironía en otra frase.' % _m.group(0)[:90])
    hechos = " ".join(c["ia"].get("hechos_historicos", [])) + " " + calendario() + " " + _datos_hoy()
    nums_fuente = {_num_norm(n) for n in _numeros(_con_cifras(fuente + " " + hechos))}
    g0 = norm(str(beats[0].get("voz", "")) + " " + str(g.get("gancho_pantalla", "")))
    if not re.search(PROTAGONISTAS, g0):
        prob.append("La primera frase tiene que nombrar a un protagonista conocido (%s)." % PROTAGONISTAS_EJ)
    # el texto de la publicación y el título de YouTube también se publican: mismas reglas (números, citas, palabras).
    # Los pedidos de interacción ahí se limpian solos (se saca la frase) en vez de tirar el guion.
    if g.get("caption"):
        g["caption"] = _sin_cebo(str(g["caption"]))
    textos = textos_del_guion(g) + [str(g.get("caption", "") or ""), str(g.get("titulo_youtube", "") or "")]
    todo = " ".join(textos)
    _en = sorted(set(m.group(0).lower() for m in INGLES.finditer(todo)))
    if _en:
        prob.append("Vara Libertaria es solo en castellano: sacá estas palabras en inglés: %s." % ", ".join("'%s'" % w for w in _en[:6]))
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
            prob.append("El número '%s' no está en la noticia ni en los datos verificados (ojo con las cuentas de años: usá CALENDARIO): sacalo o usá uno que esté." % n)
    for cita in re.findall(r"[\"“«]([^\"”»]{8,})[\"”»]", todo):
        if norm(cita) not in norm(fuente + " " + hechos):
            prob.append("La cita \"%s\" no está literal en la noticia: no uses comillas." % cita[:60])
    from .comun import idioma_mal
    _mal = idioma_mal(todo)
    if _mal:
        prob.append("Todo tiene que estar en CASTELLANO (ni una palabra en inglés, tampoco en pantalla ni en el texto de la publicación): %s." % ", ".join(_mal[:6]))
    t = " " + norm(todo) + " "
    from . import insultos     # 11/12: mira el contexto; los insultos a personas llevan pip (no tumban el guion)
    prob += insultos.problemas(todo, c)
    for p in (r"\bcomenta(me|lo)?\b", r"\bdale like\b", r"\bcompartilo\b", r"\bcomparti\b", r"\betiqueta a\b", r"\bsegui la pagina\b", r"\bseguinos\b",
              r"\bcomenten\b", r"\bcompartan\b", r"\betiqueten\b", r"\bmandaselo\b", r"\bpasaselo\b", r"\bguardalo\b", r"\bsuscribite\b"):
        if re.search(p, t):
            p = p.replace("\\b", "").replace("(me|lo)?", "")
            prob.append("No pidas '%s' (Meta baja el alcance de eso)." % p)
    _usados = {b.get("clip") for b in beats if b.get("visual") == "clip" and b.get("clip") in _cc}
    _pal_clip = sum(int(2.4 * _cc[k].get("dur", 0)) for k in _usados)
    palabras = sum(len(str(b.get("voz", "")).split()) for b in beats)       # solo nuestra voz
    if _pal_clip and _pal_clip > palabras * 1.4:     # 09/12: con frases cortas, un fragmento largo no puede frenar el reel
        prob.append("El audio ajeno no puede durar más que nuestra respuesta: agregá más respuesta propia entre las partes.")
    for k in _usados:
        n = _cl.partes(_cc[k])
        hay = [b.get("parte") for b in beats if b.get("visual") == "clip" and b.get("clip") == k]
        if n > 1 and hay != list(range(1, n + 1)):
            prob.append("El clip %s tiene %d partes: usalas todas en orden ('parte': 1 … %d), cada una en su bloque, con una respuesta tuya entre medio." % (k, n, n))
        if n == 1 and len(hay) != 1:
            prob.append("El clip %s va en un solo bloque, sin 'parte'." % k)
    lo, hi = DUR_PALABRAS[dur_tipo]
    if _usados:   # con audio real el reel se estira lo que haga falta: no se corta lo bueno
        hi = max(hi, int(_pal_clip * 1.3))
        lo = max(int(lo * 0.45), lo - _pal_clip)     # el audio real ocupa tiempo: nuestra voz necesita menos palabras
    if palabras < lo * 0.75 or palabras > hi * 1.15:
        prob.append("La voz tiene %d palabras y para un reel '%s' tienen que ser entre %d y %d." % (palabras, dur_tipo, lo, hi))
    from . import clips as _clips
    _disp = _clips.catalogo()
    try:   # siempre el MEJOR material: no se usa un clip mucho peor que el #1 del ranking
        _rk = _clips.ranking()
        _usados_ids = {b.get("clip") for b in beats if b.get("visual") == "clip"}
        _pts = {k: p for k, _, p in _rk}
        _mios = [_pts[x] for x in _usados_ids if x in _pts]
        if _rk and _mios and _rk[0][2] - min(_mios) > 1.5:
            prob.append("Hay un clip mucho mejor disponible: el #1 %s (puntaje %.1f) contra el que usaste (%.1f). Usá el #1, o uno a 1 punto o menos." % (_rk[0][0], _rk[0][2], min(_mios)))
    except Exception:
        pass
    for b in beats:
        if b.get("visual") == "clip":
            if b.get("clip") not in _disp:
                prob.append("El bloque 'clip' tiene que usar un id de CLIPS DISPONIBLES (este no existe: %s)." % b.get("clip"))
            b["voz"] = ""
            continue
        if b.get("visual") == "cita":
            cita = str(b.get("cita", "")).strip().strip('"“”«»')
            if len(cita.split()) < 3 or norm(cita) not in norm(fuente):
                prob.append("La 'cita' tiene que ser una frase TEXTUAL de la noticia, copiada tal cual (esta no aparece: \"%s\")." % cita[:60])
            if not str(b.get("autor", "")).strip():
                prob.append("La 'cita' necesita 'autor' (quién la dijo).")
        if not str(b.get("voz", "")).strip():
            prob.append("Hay un beat sin 'voz'.")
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
        lin.append("GANCHOS QUE MEJOR FUNCIONARON EN LA PÁGINA (imitá la energía, no el texto):")
        lin += ['- "%s" (puntaje %.2f, %s comentarios)' % (r["guion"]["beats"][0]["voz"], r["puntaje"],
                (r.get("metricas_72h") or r.get("metricas_24h") or {}).get("comments", "?")) for r in pub[:5]]
        lin.append("GANCHOS QUE PEOR FUNCIONARON (evitá ese estilo):")
        lin += ['- "%s" (puntaje %.2f)' % (r["guion"]["beats"][0]["voz"], r["puntaje"]) for r in pub[-3:]]
    desc = [r for r in est["reels"].values() if r.get("estado") == "descartado" and r.get("motivo_descarte")]
    if desc:
        lin.append("EL DUEÑO DE LA PÁGINA RECHAZÓ ESTOS GUIONES (tenelo en cuenta):")
        for r in desc[-6:]:
            lin.append('- "%s" → motivo: %s' % ((r.get("guion") or {}).get("beats", [{}])[0].get("voz", "?"), _motivo(r["motivo_descarte"])[:150]))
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
    partes = ["ÁNGULO DE ESTE REEL: " + ANGULOS[elec.get("angulo", "noticia")], "",
              "NOTICIAS DE HOY. REGLA: elegí la de MAYOR POTENCIAL (el puntaje ya combina frescura, cuántos diarios la cubren, polémica, lo que está en auge y lo que indigna en los canales de referencia). Elegí otra SOLO si la de mayor potencial no da para un buen reel con datos:"]
    for i, n in enumerate(cands):
        marca = " [OPOSITOR]" if any(f in opos for f in n["fuentes"]) else ""
        partes.append("[%d]%s POTENCIAL %.2f · %s · %s (%d diarios) · tema: %s\n    Bajada: %s\n    Otros títulos: %s" % (
            i, marca, n.get("puntaje", 0), n["titulo"], ", ".join(n["fuentes"][:4]), len(n["fuentes"]), n["tema"], n.get("resumen") or "-", " | ".join(n.get("otros_titulos", [])) or "-"))
        if n.get("en_radio"):
            partes.append("    SUENA EN LA RADIO HOY: " + ", ".join(n["en_radio"]) + " (se está hablando de esto al aire: la gente lo tiene presente)")
        if n.get("pista_video"):
            partes.append("    VIDEO VIRAL SOBRE ESTE TEMA (lo miró nuestra IA; usalo SOLO para elegir el ángulo y el gancho, NO como fuente: "
                          "los datos y las citas salen de la noticia): " + n["pista_video"][:900])
    if elec.get("angulo") == "clip":
        from . import clips
        _ob = cands[0].get("clip_obligatorio") if cands else None
        _cat_cl = clips.catalogo()
        if _ob in _cat_cl:
            _cx = _cat_cl[_ob]
            if _cx.get("contexto_antes") or _cx.get("contexto_despues"):
                partes += ["", "CONTEXTO DE LA CHARLA AL AIRE (lo que se venía diciendo antes y lo que siguió; usalo para entender la discusión y enriquecer el guion: quién discutía con quién, qué estaba en juego. Lo que tomes de acá atribuilo: 'al aire dijeron que…'; las citas textuales SOLO del clip):", "Antes: " + (_cx.get("contexto_antes") or "-"), "Después: " + (_cx.get("contexto_despues") or "-")]
            partes += ["", clips.para_el_guion({_ob: _cat_cl[_ob]}),
                       "OBLIGATORIO: este reel se arma ALREDEDOR de este clip (%s): tiene que sonar, todas sus partes, y el resto del guion le responde." % _ob]
            if cands[0].get("otro_lado"):
                partes += ["", "QUÉ DIJO EL OTRO LADO SOBRE ESTE MISMO TEMA (transcripción automática de otros programas de radio; puede tener errores de reconocimiento). Elegí lo más fuerte que dijeron y REBATILO con datos concretos de HOY (DATOS OFICIALES DEL DÍA y números de las noticias). Atribuilo al programa ('en <programa> dijeron que…'); no lo cites textual salvo que esté igual acá:"] + ["- %s: %s" % (x[0], x[1]) for x in cands[0]["otro_lado"]]
            if cands[0].get("de_radio"):
                partes += ["No hay nota de diario sobre esto: lo único que se sabe es lo que se dijo al aire (está en el texto del clip). "
                           "No inventes datos que no estén ahí ni en los HECHOS/DATOS de abajo, y NO uses el bloque 'titular' (no hay diario que mostrar)."]
        else:
            try:
                clips.evaluar_linea()
            except Exception:
                pass
            partes += ["", clips.para_el_guion(clips.disponibles())]
    partes += ["", "CALENDARIO (no hagas cuentas de años por tu cuenta; usá esto): " + calendario()]
    _dh, _dg = datos_frescos(est)
    if _dh:
        partes += ["", "DATOS OFICIALES DEL DÍA (verificados; podés usarlos tal cual, con los números exactos). Usá un dato SOLO si tiene que ver "
                   "con el tema del reel: si el tema no es de economía, no metas dólar, inflación ni riesgo país de relleno:"] + ["- " + x for x in _dh]
    if _dg:
        partes += ["NO REPITAS estos datos: ya salieron en los últimos reels y la gente se cansa: " + " · ".join(_dg)]
    if c["ia"].get("hechos_historicos"):
        frescos, gastados = hechos_frescos(est, c)
        partes += ["", "HECHOS HISTÓRICOS VERIFICADOS (último recurso: como mucho UNO por reel; primero los datos de hoy). Los únicos datos del pasado que podés usar, tal cual:"]
        partes += ["- " + h for h in frescos]
        if gastados:
            partes += ["(NO uses estos, ya salieron en los últimos reels y la gente se cansa de lo mismo: "
                       + " | ".join(h[:70] + "…" for h in gastados) + ")"]
    partes += ["",
               "ESTILO PARA ESTE REEL (lo eligió el sistema según lo que viene funcionando):",
               "- Tono: " + TONOS[elec["tono"]],
               "- Gancho: " + GANCHOS[elec["gancho"]],
               "- Cierre: " + CIERRES[elec["cierre"]],
               "- Duración: entre %d y %d palabras de voz en total." % (lo, hi), ""]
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
        partes += ["", 'IRONÍAS Y CHISTES QUE HOY HICIERON REÍR AL AIRE (aprendé el MECANISMO: exageración, comparación absurda, dar vuelta la frase del otro; NO los copies ni los atribuyas):'] + ["- " + x for x in _hu]
    partes.append(MODELOS)
    partes.append(FORMATO)
    if problemas:
        partes += ["", "TU GUION ANTERIOR FUE RECHAZADO POR EL VERIFICADOR. Corregí esto y devolvé el JSON completo:"] + ["- " + p for p in problemas]
        partes += ["Guion anterior:", json.dumps(previo, ensure_ascii=False)[:4000]]
    return "\n".join(partes)


# ---------------------------------------------------------------------------
# PLANTILLAS (si no hay IA)
# ---------------------------------------------------------------------------
REMATES = {
    "economia": ["Y en algún lugar, un economista K está recalculando su pronóstico de hiperinflación. Por décima vez.",
                 "Los que decían que esto era imposible hoy están muy callados.",
                 "Te adelanto el final: no hizo falta emitir un solo peso para esto."],
    "kirchnerismo": ["Veinte años explicándonos cómo se hacía. Y mirá.",
                     "Lo raro no es la noticia. Lo raro es que todavía les sorprenda.",
                     "La memoria es selectiva, pero los archivos no."],
    "gremios": ["Paran para defender a los trabajadores. Los trabajadores, mientras tanto, quieren trabajar.",
                "Curioso: los mismos dirigentes desde hace treinta años.",
                "Nunca un paro por la inflación del 200%. Qué casualidad."],
    "estado": ["Si cerrás algo y nadie lo extraña, quizás no hacía falta.",
               "Motosierra, capítulo nuevo. Y la casta, nerviosa.",
               "Cada peso que no gasta el Estado es un peso que no te sacan a vos."],
    "seguridad": ["Orden. Una palabra que a algunos todavía les da alergia.",
                  "Protocolo cumplido. Lloriqueo también."],
    "politica": ["La casta tiene miedo. Y se nota.",
                 "Mientras unos gobiernan, otros hacen comunicados.",
                 "Y pensar que hace poco nadie daba dos pesos por esto."],
}
GANCHOS_PLANTILLA = {
    "pregunta_incomoda": "¿Alguien le avisa al kirchnerismo de esto?",
    "dato_shock": "Ojo: a más de uno esta noticia le va a doler.",
    "mientras_tanto": "Mientras unos lloran, otros trabajan. Mirá esto.",
    "te_acordas": "¿Te acordás cuando decían que esto no pasaba?",
    "spoiler": "Te adelanto el final: a la casta no le gusta.",
}
PREGUNTAS = {
    "pregunta_directa": ("¿Vos qué pensás? ¿Vamos bien o vamos mal?", "¿VAMOS BIEN O VAMOS MAL?"),
    "eleccion_binaria": ("Motosierra o volver al pasado. ¿Vos de qué lado estás?", "¿MOTOSIERRA O PASADO?"),
    "desafio_dato": ("Si tenés un dato que diga lo contrario, te leo.", "¿TENÉS UN DATO MEJOR?"),
    "dedicatoria": ("Esto va para el que todavía dice que con los K estábamos mejor. ¿Seguís pensando lo mismo?", "¿SEGUÍS PENSANDO LO MISMO?"),
}


def plantilla(n, elec):
    remates = REMATES.get(n["tema"], REMATES["politica"])
    voz_p, pant_p = PREGUNTAS[elec["cierre"]]
    beats = [{"visual": "gancho", "voz": GANCHOS_PLANTILLA[elec["gancho"]]},
             {"visual": "titular", "voz": "%s. Lo publicó %s." % (n["titulo"].rstrip("."), n["fuente"]), "titular": n["titulo"]}]
    if len(n["fuentes"]) > 1:
        beats.append({"visual": "lista", "voz": "Y no lo dice un solo diario: lo levantaron %d medios." % min(9, len(n["fuentes"])),
                      "items": n["fuentes"][:3]})
    beats.append({"visual": "ironia", "voz": random.choice(remates), "pantalla": "MIENTRAS TANTO…", "sello": "CHAN"})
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
    # un fragmento de radio MUY bueno (nota 8+) y fresco (menos de 6 h) no se deja vencer: el próximo reel lo usa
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
                              if r.get("estado") in ("pendiente", "aprobado", "publicado", "descartado") and not r.get("prueba")),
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
JUEZ = 'Sos el editor más exigente de reels políticos de Argentina. Te paso el guion de un reel vertical de 30 a 90 segundos.\nPonele una nota del 1 al 10 con este criterio (10 = imposible de dejar de mirar, como los mejores canales):\n1. GANCHO (0-2): máximo 14 palabras, nombra a alguien conocido, plantea un choque y abre una pregunta que se paga al final.\n2. COLUMNA (0-2): gira alrededor de lo que se dijo al aire o de un conflicto con nombres; NO es un resumen de diario.\n3. RITMO (0-2): una idea por bloque, frases cortas, cero relleno, ningún bloque vacío o repetido; cada bloque sube la apuesta.\n4. RESPUESTA (0-2): rebate o remata con UN dato concreto que tenga que ver, con ironía que tenga gracia, y usa al menos DOS técnicas del\n   método Feinmann (sentencia de apertura, hablarle directo al protagonista, repetición enfática, chicana con memoria, cierre sentencia).\n   Si no usa ninguna, este punto vale 0.\n5. CIERRE (0-2): lo más fuerte cerca del final, la última frase engancha con la primera y la pregunta se contesta fácil desde el celular.\nSé duro: un guion correcto pero chato es un 5. Devolvé SOLO JSON:\n{"nota": <número>, "fallas": ["<falla concreta>", ...], "arreglos": ["<cómo arreglarla, concreto: qué frase cambiar y por qué>", ...], "tecnicas": [<de esta lista, las que el guion USA de verdad: curiosidad, sentencia, directo, repeticion, chicana, giro, audio_respuesta, cierre_sentencia, comparacion_datos, humor_absurdo>]}'


def _calidad(g, n, elec, c):
    """Lista de problemas de calidad (vacía = aprobado). Primero controles fijos (gratis); después la nota de la IA.
    Si la IA no responde, el guion pasa igual: el control nunca deja sin reel."""
    beats = g.get("beats") or []
    prob = []
    voz0 = str(beats[0].get("voz", "")) if beats else ""
    if len(voz0.split()) > 16:
        prob.append('El gancho tiene %d palabras: máximo 14. Arrancá en el golpe: un nombre, un choque, una promesa.' % len(voz0.split()))
    for b in beats:
        v = str(b.get("voz", "") or "")
        for fr in re.split(r"(?<=[.!?…])\s+", v):
            if len(fr.split()) > 24:
                prob.append('Frase demasiado larga en el bloque \'%s\' ("%s…"): partila en frases de 4 a 12 palabras.' % (b.get("visual"), fr[:60])); break
        if b.get("visual") == "lista" and len(b.get("items") or []) < 2:
            prob.append("El bloque 'lista' necesita al menos 2 ítems; si no los hay, sacalo.")
        if b.get("visual") == "comparacion" and not ((b.get("izq") or {}).get("valor") and (b.get("der") or {}).get("valor")):
            prob.append("El bloque 'comparacion' necesita los dos valores (izq y der); si no hay datos, sacalo.")
    for b in beats:
        _r = re.search(r"\b(bueno,|en este sentido|hoy les traigo|hoy te traigo|como sabemos|como todos sabemos|mir[aá] lo que pas[oó]|ac[aá] les cuento|les cuento que|alto ah[ií]|par[aá] un poco|esper[aá] un segundo|^pausa\b)", str(b.get("voz", "")).lower())
        if _r:
            prob.append('Relleno que hace perder segundos: «%s». Arrancá directo con el golpe.' % _r.group(0))
    if beats and (str(beats[-1].get("voz", "")).count("?") > 1 or str(beats[-1].get("voz", "")).count("¿") > 1):
        prob.append('La pregunta final tiene que ser UNA sola pregunta, fácil de contestar (sí/no o elegir entre dos).')
    _sin_foto = [b.get("visual") for b in beats if b.get("visual") not in ("clip",) and not b.get("imagen")]
    if len(_sin_foto) > 1:
        prob.append("Faltan fotos en %d bloques (%s): cada bloque lleva la foto de la persona o el lugar del que habla." % (len(_sin_foto), ", ".join(_sin_foto[:4])))
    if beats and not beats[0].get("imagen"):
        prob.append("El gancho no tiene foto: tiene que mostrar al protagonista conocido del que se habla.")
    # 10/12 MEDIDO en la radio (no opinión): 1 de cada 5 frases es de 2 a 4 palabras y se le habla al oyente; nosotros, 1 de cada 15.
    _frs = [f for b in beats[:-1] if b.get("visual") != "clip" for f in re.split(r"(?<=[.!?])\s+", str(b.get("voz", ""))) if f.strip()]
    _cortas = sum(1 for f in _frs if 2 <= len(f.split()) <= 4)
    if len(_frs) >= 4 and _cortas < 2:
        prob.append("Faltan frases cortas de 2 a 4 palabras que peguen ('Otra vez la caja.', 'Volvieron peores.'): la radio que rinde usa 1 de cada 5 (medido); este guion tiene %d. Meté al menos 2." % _cortas)
    if beats and not re.search(r"\b(vos|escuch[aá]|mir[aá]|sab[eé]s|fijate|te digo|decime|pens[aá])\b", " ".join(str(b.get("voz", "")) for b in beats), re.I):
        prob.append("No le hablás a nadie: la radio que rinde le habla al oyente o al protagonista ('Mirá este dato', 'Cristina, escuchá'). Hacelo al menos una vez.")
    if beats and len(str(beats[-1].get("voz", "")).split()) > 18:
        prob.append('La pregunta final es larga: máximo 18 palabras, que se conteste fácil (sí/no o elegir entre dos).')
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
        log('Control de calidad del guion: %.1f/10 · %s' % (nota, "; ".join(r.get("fallas") or [])[:300]))
        if nota >= minima:
            return []
        return ['CALIDAD %.1f/10 (mínimo %.0f). Reescribilo mejorando esto: %s' % (nota, minima, " | ".join((r.get("arreglos") or r.get("fallas") or [])[:5]))]
    except Exception as e:
        log('Control de calidad no disponible (%s): el guion pasa igual' % str(e)[:150])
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
    g = rec(g)
    try:   # 11/12 (dueño): un insulto no tumba el reel: tachado en pantalla y "piiip" en la voz (motor de respaldo)
        from . import insultos
        insultos.censurar(g, cfg(), voz="texto")
    except Exception as e:
        log("No pude preparar el pip:", str(e)[:120])
    return g


VACIAS = set("""el la los las un una unos unas del al de en con por para sin sobre tras entre que como pero mas muy ya hoy este esta estos
estas ese esa eso fue era son ser tiene tienen hace dijo dice segun nuevo nueva nuevos nuevas otra otro tambien despues antes
the and for with from that this these those after before over into about says said will would could have has had their they
them were been being new news what when where which while just than then more most should next here latest""".split())
ALIAS = {"aoc": "alexandria ocasio cortez", "cfk": "cristina kirchner", "rfk": "robert kennedy", "potus": "trump", "lla": "libertad avanza"}


# palabras en inglés que la IA mete en pantalla o en la voz (09/12: "SPOILER" en un reel). Vara es 100 % en castellano.
INGLES = re.compile(r"(?i)\b(spoiler|plot twist|fake( news)?|breaking|game over|fail|epic|wow|lol|bro|sorry|update|live|cringe|haters?|"
                    r"trending|the|and|from|with|of|news|boomer|mood|shock|winner|loser|lies|truth|money|power|deal|crash|bullish|bearish)\b")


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
        try:   # 10/12: tope DURO contra repetir datos (antes solo se pedía en el prompt y la IA lo ignoraba)
            _, _gast = datos_frescos(est)
            _ng = set().union(*[_nums(x) for x in _gast]) if _gast else set()
            _ng -= _nums(" ".join(str(n.get(k, "")) for k in ("titulo", "resumen", "texto")))   # si la noticia ES ese dato, vale
            _rep = sorted(_nums(" ".join(str(b.get("voz", "")) for b in g.get("beats", []))) & _ng)
            if _rep:
                problemas.append("Repetís datos que ya salieron en los últimos reels (%s): la gente se cansa y lo marcó el dueño. Usá OTRO dato de hoy o ninguno." % ", ".join(_rep))
        except Exception:
            pass
        try:   # LO MEJOR: no se elige una noticia mucho más floja que la de mayor potencial (menos del 75 % de la mejor)
            _mejor = max(range(len(cands)), key=lambda i: cands[i].get("puntaje", 0))
            _pm, _pe = cands[_mejor].get("puntaje", 0), n.get("puntaje", 0)
            if intento < _n_int - 1 and n is not cands[_mejor] and _pm > 0 and _pe < 0.75 * _pm:
                problemas.append("Elegiste la noticia [%d] (potencial %.2f) pero la [%d] tiene mucho más potencial (%.2f): elegí la [%d] o una cercana, salvo que de verdad no dé para un buen reel con datos." % (idx, _pe, _mejor, _pm, _mejor))
        except Exception:
            pass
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
                log('Control de calidad pide reescribir: ' + "; ".join(problemas)[:300])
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
                log("Guion reparado: saqué %d bloque(s) con datos sin respaldo (%s, intento %d)"
                    % (len(g["beats"]) - len(g2["beats"]), modelo, intento + 1))
                return _ortografia(g2), n, {"motor": modelo, "intentos": intento + 1, "reparado": True}
        log("Verificador rechazó el guion (intento %d): %s" % (intento + 1, "; ".join(problemas[:4])))
        previo = g
    _piso = float(c["ia"].get("nota_piso", 6))
    if mejor is not None and mejor[0] < _piso:
        # 09/12, pedido del dueño: "un puntaje así no puede salir". Por debajo del piso no se publica: se reintenta en la
        # próxima pasada (con noticias y audio más frescos) en vez de sacar un reel flojo.
        log('El mejor guion sacó %.1f/10, debajo del piso de %.1f: no se publica, se reintenta en la próxima pasada' % (mejor[0], _piso))
        mejor = None
        if not permitir_plantilla:
            raise SinIA('ningún guion llegó al puntaje mínimo para publicar')
    if mejor is not None:
        log('Ninguno llegó a la nota mínima: publico el MEJOR guion verificado (%.1f/10, intento %d)' % (mejor[0], mejor[3]["intentos"]))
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


def _motivo(t):
    """El motivo del descarte sin el mail citado (las respuestas por mail lo traen pegado)."""
    from vl import github
    return github.motivo(t)


# 13/12: canal de otro país → sus protagonistas (antes una placa de Roasted se rechazaba por no nombrar a Milei)
from . import pais as _pais
_pais.aplicar(globals(), "guion")
