"""
CRITERIO EDITORIAL · la única fuente de verdad de qué fragmento vale más para Vara Libertaria
=============================================================================================
12/12 (dueño): "todo debe estar bien estructurado para que el sistema cumpla al pie de la letra". Antes el criterio
estaba repetido en tres pedidos a la IA (radio grabada, cortes de YouTube, escucha en vivo) y "quién habla" se decidía
en dos lugares distintos (el puntaje y la imagen). Ahora vive acá y todo el sistema lo usa:

  1. FIN DEL CANAL: defender y apoyar al gobierno de Milei y generar indignación en los opositores. La IA le pone a cada
     fragmento una nota de "línea" (1-10). Lo que no sirve a eso (consejos personales, autoayuda, temas sin bando) no
     puede pasar de 6 de nota y además resta en el ranking.
  2. QUIÉN HABLA: vale más un periodista o una figura reconocida que un panelista o un oyente que nadie conoce
     ("no sé quién es Caro Cabrera y eso no retiene"). Reconocidos = vl/fotos.py → PERSONAS (políticos y periodistas),
     los conductores de los programas que se graban y config.json → clips.reconocidos.
  3. CRUCES: dos personas que se contestan o se pelean al aire rinden casi 4 veces más (medido en los canales de
     referencia de los dos bandos, 09/12): +1.
  4. VARIEDAD, INTERCALADA (dueño, 12/12: "cuando hable Milei pueden salir reels seguidos; de los periodistas, que no
     salgan 2 seguidos, intercalados, porque si el reel es realmente bueno puede perder vigencia"): quien habló en el
     reel ANTERIOR no puede volver en el siguiente (−3); en el que sigue ya compite con todo su puntaje. El mismo
     programa del reel anterior −0,5. Milei (config.json → clips.sin_limite_seguidos) no tiene límite.
  4b. FIN DE SEMANA: del sábado al lunes 10:00 los fragmentos del viernes con nota 9 o más siguen compitiendo
      (las radios no salen el fin de semana). La Cornisa (domingo 20:30, LN+) se revisa primero.
  5. PUNTAJE (desglose): nota de la IA − antigüedad + rendimiento en YouTube + quién habla + línea del canal + cruce + variedad.
     Cada reel guarda el desglose de los fragmentos que tuvo para elegir (est["reels"][id]["ranking_clips"]).

Para cambiar el criterio, se cambia ACÁ (los textos de los pedidos a la IA salen de FIN_CANAL y LINEA_CAMPO).
"""
import re, json, os
from .comun import cfg, norm

FIN_CANAL = ("CRITERIO CLAVE DEL CANAL: el fin de Vara Libertaria es DEFENDER Y APOYAR al gobierno de Milei y GENERAR "
             "INDIGNACIÓN en los opositores. Si el fragmento no sirve a eso (consejos personales, autoayuda, temas sin bando), "
             "la nota NO puede pasar de 6 aunque esté bien dicho. Y vale MÁS si habla un periodista o una figura reconocida "
             "que si habla un panelista o un oyente que nadie conoce.")
FIN_CANAL_EN = ("KEY CHANNEL RULE: the channel exists to BACK the side it supports and to OUTRAGE the other side. If the "
                "fragment doesn't serve that (personal advice, self-help, topics with no side), its nota can't go above 6. "
                "A well-known journalist or public figure is worth MORE than an unknown panelist or caller.")
LINEA_CAMPO = ('"linea": <1-10: cuánto sirve al fin del canal (9-10 = un oficialista que pega fuerte o un opositor que dice '
               'algo indignante o fácil de rebatir; 5 = político pero tibio; 1-3 = no tiene que ver: entonces la nota no pasa de 6)>, '
               '"cruce": <true si es un ida y vuelta entre dos personas que se contestan, se chicanean o se pelean al aire; si no, false>')
LINEA_CAMPO_EN = ('"linea": <1-10: how much it serves the channel goal (9-10 = our side hitting hard or the other side saying '
                  'something outrageous or easy to rebut; 5 = political but lukewarm; 1-3 = unrelated: then nota cannot exceed 6)>, '
                  '"cruce": <true if two people answer, needle or fight each other on air; else false>')


def que_viraliza(n=6):
    """15/12 (dueño): qué TIPO de momento se viraliza más, medido en los videos de los referentes (tools/que_viraliza.py)."""
    try:
        from .comun import DATOS
        d = json.load(open(os.path.join(DATOS, "biblioteca", "que_viraliza.json"), encoding="utf-8"))
    except Exception:
        return ""
    filas = [s for s in d.get("ranking", []) if s["tipo"] != "otro"][:n]
    if not filas:
        return ""
    L = ["\n\nLO QUE MÁS SE VIRALIZA (medido en %d videos políticos de los referentes; 'x' = veces que superó lo normal de su canal):" % d.get("videos", 0)]
    for s in filas:
        ej = (s.get("ejemplos") or [{}])[0]
        L.append("- %s (%.0fx): %s. Ej.: \"%s\"" % (s["tipo"], s["x_mediana"], s["que_es"], (ej.get("titulo") or "")[:80]))
    L.append("Si en el material hay uno de los primeros de esta lista, ese va primero y vale más nota. Marcá en \"tipo\" cuál es.")
    return "\n".join(L)


def en_pedido(prompt, en=False):
    """Completa las marcas {{FIN_CANAL}} y {{LINEA}} de un pedido a la IA (así el texto sale siempre de acá).
    15/12: si el pedido trae transcripción para elegir fragmentos, se le suma lo que se viraliza (medido)."""
    prompt = prompt.replace("{{FIN_CANAL}}", FIN_CANAL_EN if en else FIN_CANAL).replace("{{LINEA}}", LINEA_CAMPO_EN if en else LINEA_CAMPO)
    if not en and "\n\nTRANSCRIP" in prompt:
        k = prompt.rfind("\n\nTRANSCRIP")
        prompt = prompt[:k] + que_viraliza() + prompt[k:]
    return prompt


# ---------------------------------------------------------------------------
# QUIÉN HABLA
# ---------------------------------------------------------------------------
_ROL = re.compile(r"\b(columnista|panelista|oyente|invitad[oa]|entrevistad[oa]|especialista|analista|periodista|"
                  r"movilero|cronista|guest|caller|panelist|un|una)\b")
_reconocidos = None


def reconocidos():
    """{nombre_normalizado: nombre_para_mostrar} de las figuras que el público reconoce."""
    global _reconocidos
    if _reconocidos is None:
        out = {}

        def sumar(n):
            n = re.sub(r"\s+", " ", re.sub(r"'[^']*'", "", n.split(" (")[0])).strip()
            if len(n.split()) >= 2:
                out.setdefault(norm(n), n)
        try:
            from .fotos import PERSONAS
            for n in PERSONAS:
                sumar(n)
        except Exception:
            pass
        try:
            from . import radio
            for r in radio.radios(cfg()):
                if r.get("conductor"):
                    sumar(r["conductor"])
        except Exception:
            pass
        for n in ((cfg().get("clips") or {}).get("reconocidos") or []):
            sumar(n)
        _reconocidos = out
    return _reconocidos


def quien_es(v):
    """(tipo, nombre_para_mostrar) de quien habla en un fragmento del catálogo:
      'figura'    alguien reconocido ("el presidente Javier Milei" → Javier Milei)
      'nombre'    tiene nombre pero no es conocido (Caro Cabrera)
      'conductor' "el conductor": la IA no supo quién habla (puede ser un panelista): sin nombre ni cara
      'rol'       columnista, oyente, invitado… sin nombre
      ''          no se sabe."""
    crudo = re.sub(r"\s+", " ", (v.get("quien") or "").strip())
    q = norm(crudo)
    if not q:
        return "", ""
    rec = reconocidos()
    for n, mostrar in rec.items():
        if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", q):
            return "figura", mostrar
    if re.search(r"\b(conductor|conductora|host)\b", q):
        # 12/12 (dueño): "pusiste la imagen de Eduardo Feinmann pero no es él quien habla sino uno de sus panelistas".
        # "el conductor" lo escribe la IA cuando NO sabe quién habla: no se le pone el nombre ni la cara del conductor
        # del programa. Solo cuenta un nombre que esté en el audio.
        return "conductor", ""
    if _ROL.search(q) or len(q.split()) < 2:
        return "rol", ""
    return "nombre", crudo


def bono_quien(v):
    """Figura reconocida +1,5 · nombre que nadie conoce o conductor sin nombre cargado 0 · panelista, oyente o rol sin
    nombre −1 · sin dato −0,5."""
    return {"figura": 1.5, "nombre": 0.0, "conductor": 0.0, "rol": -1.0}.get(quien_es(v)[0], -0.5)


def ajuste_linea(v):
    """'linea' (1-10): 8 o más +0,5 · 6-7 igual · 4-5 −1,5 · 3 o menos −3 (sin dato todavía: 0)."""
    try:
        l = float(v.get("linea"))
    except (TypeError, ValueError):
        return 0.0
    return 0.5 if l >= 8 else 0.0 if l >= 6 else -1.5 if l >= 4 else -3.0


def bono_cruce(v):
    """Un ida y vuelta entre dos personas (+1): es lo que más rinde en los canales de referencia."""
    return 1.0 if v.get("cruce") is True else 0.0


def sin_limite(c=None):
    """Quienes pueden salir en reels seguidos (por defecto, Milei)."""
    return {norm(x) for x in (((c or cfg()).get("clips") or {}).get("sin_limite_seguidos") or ["Javier Milei"])}


def recientes(catalogo, ref=None):
    """(personas, programas) del reel ANTERIOR: los fragmentos con la marca 'usado' más nueva del catálogo
    (los de un mismo reel se marcan juntos, con segundos de diferencia)."""
    from .comun import desde_iso
    usados = []
    for v in catalogo.values():
        try:
            usados.append((desde_iso(str(v["usado"])).timestamp(), v))
        except Exception:
            continue
    if not usados:
        return set(), set()
    ultimo = max(t for t, _ in usados)
    del_ultimo = [v for t, v in usados if ultimo - t <= 600]
    libres = sin_limite()
    personas = {norm(quien_es(v)[1]) for v in del_ultimo if quien_es(v)[1]} - libres
    programas = {norm((v.get("canal") or "").split(",")[0]) for v in del_ultimo}
    return personas, programas


def ajuste_variedad(v, rec):
    """−3 si habla quien ya habló en el reel anterior (salvo Milei) · −0,5 si es el mismo programa del reel anterior."""
    if not rec:
        return 0.0
    personas, programas = rec
    nombre = norm(quien_es(v)[1])
    out = -3.0 if nombre and nombre in personas else 0.0
    if norm((v.get("canal") or "").split(",")[0]) in programas:
        out -= 0.5
    return out


def vigente(v, edad, ref, horas):
    """¿El fragmento sigue compitiendo? Lo normal: hasta 'horas' (36). 12/12 (dueño): el fin de semana las radios no
    salen y el domingo los reels se quedaban sin citas: del sábado al lunes 10:00, los mejores del viernes (nota 9 o
    más) siguen compitiendo, con el descuento de antigüedad de siempre (un 10 del viernes le gana a un reel sin cita)."""
    if edad <= horas:
        return True
    try:
        nota = float(v.get("nota") or 0)
    except (TypeError, ValueError):
        nota = 0
    finde = ref.weekday() in (5, 6) or (ref.weekday() == 0 and ref.hour < 10)
    if not finde or nota < 9:
        return False
    dias_desde_viernes = (ref.weekday() - 4) % 7          # sábado 1, domingo 2, lunes 3
    inicio_viernes = ref.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() - dias_desde_viernes * 86400
    return ref.timestamp() - edad * 3600 >= inicio_viernes


def vigencia_horas(c=None):
    """Cuántas horas compite un fragmento (una sola para todo el sistema: config.json → clips.vigencia_horas)."""
    return float(((c or cfg()).get("clips") or {}).get("vigencia_horas", 36))
