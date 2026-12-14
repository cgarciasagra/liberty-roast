# -*- coding: utf-8 -*-
"""
SELECCIÓN DE LA NOCHE · de todo lo que capturó el sistema, ¿qué vale para el episodio y los reels?
==================================================================================================
13/12 (dueño): "durante el día el sistema captura un montón de clips: debe elegir los mejores, los que vea con potencial".

Problema que resuelve: cada fragmento recibía una nota suelta del 1 al 10 y la IA ponía 8 o 9 a casi todo
(de 178 fragmentos, 139 tenían 8 o 9). Con todos "buenos", el ranking era casi al azar.
Ahora, una vez por noche, la IA ve TODOS los candidatos de las últimas `horas` JUNTOS y elige los `elegir` mejores
COMPARÁNDOLOS entre sí, con criterios de informe (contexto en 15 s, un MOMENTO, cara conocida, video, respuesta posible,
variedad). Después mira el video de los primeros finalistas para encontrar el segundo exacto del momento (un gesto,
una tentada, un silencio: lo visual no está en la transcripción).

Sale datos/casting.json: los elegidos en orden, con el momento, el contexto y la idea de chiste o de dato para cada uno.
Uso:  python -m vl.casting [elegir | estado]
"""
import os, sys, json, re
from .comun import DATOS, cfg, log, iso, ahora, leer_json, guardar_json
from . import clips

ARCHIVO = os.path.join(DATOS, "casting.json")
DEFECTO = {"horas": 36, "elegir": 8, "max_candidatos": 70, "mirar_finalistas": 4}

CRITERIOS = """CRITERIOS (en este orden de importancia):
1. Tiene un MOMENTO: un furcio, una contradicción, un cruce o pelea al aire, una frase indefendible, una tentada, una exageración
   o un dato que se puede rebatir. Una opinión prolija sin momento NO sirve.
2. Se entiende con 15 segundos de contexto: alguien que no vio nada lo capta enseguida.
3. Habla una cara conocida (político, periodista famoso). Un oyente o un panelista desconocido vale mucho menos.
4. Tiene video (marcado [VIDEO]). Sin video solo entra si el momento es excepcional.
5. Se le puede contestar con un dato verificable o con un chiste de edición (rebobinar, congelar, archivo, contador).
6. Variedad: no elijas dos del mismo tema ni dos de la misma persona, salvo que sean un cruce entre ellos.
7. Lo de las últimas horas vale más que lo de ayer.
8. EL BLANCO DE LA BURLA ES SIEMPRE LA OPOSICIÓN (%(blanco)s). Si el momento gracioso es de %(nunca)s,
   NO se elige para burla. Un fragmento afín solo entra para darle la razón, sumar el dato o hacer de contraste
   que deja mal al rival (uso "amplificar" o "contraste")."""

PEDIDO = """Sos el productor de un programa diario de humor político estilo Bendita, partidario (a favor %(a_favor)s, en contra de:
%(blanco)s). Cada episodio son informes de ~95 segundos armados con fragmentos de radio y TV, con chistes de edición
y chicanas o datos. Esta noche elegís el material.

Te paso TODOS los fragmentos capturados en las últimas %(horas)d horas. Elegí los %(n)d MEJORES comparándolos ENTRE SÍ
(no les pongas nota a todos: elegí). Ordenalos del mejor al peor.

%(criterios)s

FRAGMENTOS:
%(lista)s

Devolvé SOLO JSON:
{"elegidos": [{"id": "<id exacto del fragmento>",
               "momento": "<qué pasa exactamente, en 1 línea>",
               "tipo_momento": "<furcio | contradiccion | cruce | frase_indefendible | tentada | exageracion | dato_rebatible>",
               "contexto": "<lo que hay que decir ANTES para que se entienda: quién es, dónde, qué se discutía (1 o 2 frases)>",
               "idea_chiste": "<qué recurso de edición usar y dónde: rebobinar la frase X, congelar en Y, contador de Z, archivo…>",
               "respuesta": "<la chicana o el tipo de dato que lo contesta (sin inventar números)>",
               "titulo_informe": "<título gracioso de 3 a 7 palabras, estilo cartel de Bendita>",
               "bando_de_quien_habla": "<opositor | oficialista | afin | neutral>",
               "uso": "<burla (al opositor) | amplificar (al afín) | contraste (el afín deja mal al rival)>",
               "blanco": "<de quién nos reímos en este informe: nombre de un opositor>",
               "para_reel": <true si sirve solo como reel>,
               "por_que": "<por qué le gana a los que quedaron afuera>"}],
 "descartados_notables": [{"id": "<id>", "por_que": "<por qué quedó afuera>"}]}"""

MIRAR = """Este es un fragmento de %(quien)s (%(medio)s). Lo elegimos para un informe de humor político porque: %(momento)s
Miralo y encontrá el SEGUNDO EXACTO de los mejores momentos para editar con humor (un gesto, una mirada, una trabada,
una tentada, un silencio incómodo, la frase clave). Devolvé SOLO JSON:
{"momentos": [{"t": <segundo>, "dur": <segundos>, "que_se_ve": "<qué se ve y se oye>", "recurso": "<rebobinar | congelar | zoom_in |
camara_lenta | repetir | corte_a_reaccion | contador | cartel>", "por_que": "<por qué da gracia>"}],
 "se_ve_quien_habla": <true/false>, "calidad_imagen": "<buena | regular | mala>"}"""


def conf(c):
    o = dict(DEFECTO)
    o.update((c or {}).get("casting") or {})
    return o


def candidatos(c, o):
    """Los fragmentos vigentes y sin usar de las últimas horas, con lo que la IA necesita para comparar."""
    out = []
    for k, v, p in clips.ranking(horas=o["horas"], reel=False):
        texto = re.sub(r"\s+", " ", str(v.get("texto") or "")).strip()
        if len(texto) < 25:
            continue
        out.append({"id": k, "ficha": v, "puntaje": p, "texto": texto})
    return out[: int(o["max_candidatos"])]


def _linea(x):
    v = x["ficha"]
    return '- %s [%s%s] %s · %s · %s · %.0f s · hace %.0f h: "%s"' % (
        x["id"], "VIDEO" if v.get("video") else "solo audio", " · " + str(v.get("tipo")) if v.get("tipo") else "",
        v.get("quien") or "¿quién?", v.get("canal") or v.get("titulo") or "", v.get("tema") or "",
        float(v.get("dur") or 0), clips.edad_horas(v), x["texto"][:420])


def elegir(c=None):
    c = c or cfg()
    o = conf(c)
    from fx import ia
    cands = candidatos(c, o)
    if not cands:
        log("Selección: no hay fragmentos en las últimas %d horas" % o["horas"])
        return None
    n = min(int(o["elegir"]), len(cands))
    le = {"a_favor": "del gobierno", "blanco": "la oposición", "nunca": "alguien del gobierno o un periodista afín"}
    le.update({k: v for k, v in (c.get("linea_editorial") or {}).items() if not k.startswith("_")})
    pedido = PEDIDO % {"horas": int(o["horas"]), "n": n, "criterios": CRITERIOS % le, "lista": "\n".join(_linea(x) for x in cands),
                       "a_favor": le["a_favor"], "blanco": le["blanco"]}
    r, modelo = ia.json_(c, pedido, tipo="texto", temperatura=0.4)
    por_id = {x["id"]: x for x in cands}
    elegidos = []
    for e in (r or {}).get("elegidos") or []:
        if not isinstance(e, dict):
            continue
        k = str(e.get("id") or "").strip().strip("[]\"'")
        if k not in por_id or any(x["id"] == k for x in elegidos):
            continue                       # la IA inventó o repitió un id: no entra
        if not blanco_valido(e):
            log("Selección: %s queda afuera: el blanco de la burla sería alguien de nuestro lado (%s)" % (k, e.get("bando_de_quien_habla")))
            continue
        v = por_id[k]["ficha"]
        elegidos.append(dict(e, id=k, quien=v.get("quien"), canal=v.get("canal"), video=v.get("video"), texto=por_id[k]["texto"],
                             dur=v.get("dur"), url=v.get("url"), puntaje_viejo=por_id[k]["puntaje"]))
    # los primeros finalistas con video: la IA mira el video para encontrar el segundo exacto del momento
    for e in [x for x in elegidos if x.get("video")][: int(o["mirar_finalistas"])]:
        try:
            e["mirado"] = mirar(c, e)
        except Exception as ex:
            log("Selección: no pude mirar %s: %s" % (e["id"], str(ex)[:120]))
    res = {"fecha": iso(), "modelo": modelo, "candidatos": len(cands), "elegidos": elegidos,
           "descartados_notables": (r or {}).get("descartados_notables") or [],
           "sin_video": [e["id"] for e in elegidos if not e.get("video")]}
    guardar_json(ARCHIVO, res)
    log("🎯 Selección de la noche: %d elegidos de %d candidatos (%d sin video)" % (len(elegidos), len(cands), len(res["sin_video"])))
    for i, e in enumerate(elegidos, 1):
        log("  %d. %s · %s · %s" % (i, e.get("titulo_informe", ""), e.get("tipo_momento", ""), (e.get("momento") or "")[:90]))
    return res


def blanco_valido(e):
    """13/12 (dueño): el producto de las burlas es SIEMPRE la oposición. Si habla alguien del gobierno o un afín, solo puede
    usarse para amplificarlo o como contraste, nunca para burlarse de él."""
    bando = str(e.get("bando_de_quien_habla") or "").lower()
    uso = str(e.get("uso") or "").lower()
    if bando.startswith(("oficial", "afin", "afín")) and uso.startswith("burla"):
        return False
    return True


def mirar(c, e):
    """La IA mira el VIDEO del fragmento (archivo local) y marca los segundos con potencial de edición."""
    from fx import ia
    ruta = e["video"] if os.path.isabs(str(e["video"])) else os.path.join(os.path.dirname(DATOS), str(e["video"]).replace("\\", "/"))
    if not os.path.exists(ruta):
        raise RuntimeError("no está el archivo de video")
    import base64
    datos = base64.b64encode(open(ruta, "rb").read()).decode()
    if len(datos) > 18_000_000:
        raise RuntimeError("video demasiado pesado para mandarlo entero")
    partes = [{"inlineData": {"mimeType": "video/mp4", "data": datos}},
              {"text": MIRAR % {"quien": e.get("quien") or "alguien", "medio": e.get("canal") or "radio/TV", "momento": e.get("momento") or ""}}]
    r, _ = ia.llamar(c, partes, tipo="texto", temperatura=0.3, timeout=300)
    return r if isinstance(r, dict) else None


def para_el_episodio():
    """Los elegidos de esta noche, para el motor del episodio (si son de las últimas 24 h)."""
    d = leer_json(ARCHIVO, {})
    return d.get("elegidos") or []


def estado():
    d = leer_json(ARCHIVO, {})
    if not d:
        print("Todavía no hubo selección."); return
    print("Selección del %s: %d elegidos de %d candidatos" % (d.get("fecha", "")[:16], len(d.get("elegidos", [])), d.get("candidatos", 0)))
    for i, e in enumerate(d.get("elegidos", []), 1):
        print("%d. [%s] %s — %s\n   contexto: %s\n   chiste: %s\n   respuesta: %s" % (
            i, e.get("tipo_momento"), e.get("titulo_informe"), e.get("momento"), e.get("contexto"), e.get("idea_chiste"), e.get("respuesta")))


if __name__ == "__main__":
    (estado if (sys.argv[1:] or ["elegir"])[0] == "estado" else elegir)()
