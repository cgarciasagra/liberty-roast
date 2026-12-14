# -*- coding: utf-8 -*-
"""
ESTUDIO DE EDICIÓN GRACIOSA · desarma los informes de Bendita (y de quien se cargue en config.json → estudio_edicion)
====================================================================================================================
13/12 (dueño): "si desarma todos los informes de una forma completa podrá incorporar la edición, que es el 90 % de la gracia".

Qué hace, de a poco y retomando donde quedó (cada tanda mira `videos_por_tanda` videos):
  1. LISTAR: todos los videos del canal de los últimos `meses` (YouTube Data API, gratis), de `dur_min` a `dur_max` segundos.
     Primero los que más vistas tuvieron: lo que más le funcionó al programa se estudia antes.
  2. MIRAR: la IA ve cada informe completo y escribe su PARTITURA: cada chiste con su segundo, qué lo dispara, cómo se
     prepara, qué recursos de edición usa (rebobinar, zoom, congelar…), qué suena, qué texto aparece y por qué da gracia.
     Ficha por video en datos/edicion/fichas/<id>.json.
  3. CATÁLOGO: junta todas las fichas en datos/edicion/catalogo.json: qué recursos se usan más, cuánto duran, con qué
     sonido van, cuántos chistes por minuto, cómo arrancan y cierran los informes, y ejemplos con link al segundo exacto.
     Es lo que después usa la caja de chistes del episodio diario.

Se aprende el MÉTODO. Nunca se baja ni se usa material de estos canales.
Uso:  python -m fx.edicion [auto | listar | catalogo | estado]
"""
import os, sys, json, glob, statistics, collections
from vl.comun import DATOS, cfg, log, iso, leer_json, guardar_json
from . import ia

BASE = os.path.join(DATOS, "edicion")
FICHAS = os.path.join(BASE, "fichas")
COLA = os.path.join(BASE, "cola.json")
CATALOGO = os.path.join(BASE, "catalogo.json")
FALLAS = os.path.join(BASE, "fallas.json")

DEFECTO = {"canales": {"Bendita": "@benditaTV"}, "meses": 24, "dur_min": 90, "dur_max": 1500, "videos_por_tanda": 8,
           "excluir_titulos": ["BenditoStream"]}


def _excluido(v, o):
    """13/12: los clips del stream y del panel charlando no son informes editados: no se estudian."""
    t = (v.get("titulo") or "").lower()
    return any(x.lower() in t for x in (o.get("excluir_titulos") or []))

# Lista cerrada de recursos: así se pueden contar y comparar entre informes. Lo que no entre va como "otro" + descripción.
RECURSOS = {
    "rebobinar": "vuelve atrás la imagen (y el sonido) para repetir algo",
    "repetir": "repite el mismo tramo dos o más veces seguidas",
    "zoom_in": "se acerca a la cara, los ojos, la boca o un detalle",
    "zoom_brusco": "acercamiento de golpe, sin transición",
    "congelar": "imagen congelada en un gesto",
    "camara_lenta": "ralentiza la imagen y el sonido",
    "acelerar": "acelera la imagen o la voz",
    "cartel": "texto grande en pantalla que comenta o titula",
    "subtitulo_ironico": "subtítulo que dice otra cosa de lo que se escucha, o lo exagera",
    "traduccion": "'lo que quiso decir' debajo de lo que dijo",
    "sello": "sello o estampa que cae sobre la imagen",
    "efecto_sonido": "sonido cómico agregado (golpe, bocina, grillos, risas, rayón de disco, 'boing'…)",
    "musica_contraste": "música que contrasta con la situación (épica, romántica, de suspenso, infantil…)",
    "silencio": "se corta todo el sonido para remarcar",
    "corte_a_reaccion": "corte a la cara de otra persona que reacciona",
    "corte_a_archivo": "corte a otro momento de la misma persona (lo contrario, lo de antes)",
    "pantalla_dividida": "dos imágenes lado a lado para comparar",
    "contador": "cuenta en pantalla cuántas veces dice o hace algo",
    "grafico_sobreimpreso": "flecha, círculo, emoji, sticker o dibujo sobre la imagen",
    "filtro_color": "blanco y negro, sepia, rojo, distorsión de imagen",
    "voz_modificada": "voz más grave, más aguda o con eco",
    "censura": "pip, tachado o pixelado cómico",
    "voz_en_off": "un narrador comenta encima",
    "otro": "cualquier otro recurso (describirlo)",
}

# 13/12 (dueño): "que sepa trasladar la estructura de Bendita a la mía, sin perder de vista que es política partidaria:
# el blanco de las burlas es SIEMPRE la oposición". Bendita se ríe de todos; nosotros, solo del otro bando.
def linea(c=None):
    """La línea editorial del canal (config.json → linea_editorial): a favor de quién y de quién nos reímos."""
    le = (c or cfg()).get("linea_editorial") or {}
    return LINEA_MOLDE % {"a_favor": le.get("a_favor", "del gobierno"), "blanco": le.get("blanco", "la oposición"),
                          "nunca": le.get("nunca", "el gobierno ni los periodistas afines")}


LINEA_MOLDE = """NUESTRO FORMATO (al que hay que trasladar todo): informes diarios de humor político PARTIDARIO, a favor %(a_favor)s.
- El BLANCO de la burla es SIEMPRE la oposición: %(blanco)s. Nunca %(nunca)s.
- Lo que en Bendita es reírse de cualquiera, acá es reírse del rival: de sus contradicciones, sus furcios, sus exageraciones
  y lo que dijeron antes.
- Un fragmento de un periodista o un dirigente de nuestro lado NO se ridiculiza: se usa para darle la razón, sumar el dato o
  como el contraste que deja mal parado al rival.
- Se ridiculiza lo que dicen y hacen en público. Nunca el cuerpo, la salud ni una forma de hablar que sea una condición."""

PEDIDO = """Sos editor jefe de un programa de humor que edita fragmentos de TV (el estilo de Bendita). Mirá este video COMPLETO
(canal: %(canal)s · título: "%(titulo)s" · %(vistas)s vistas) y desarmá su EDICIÓN como si tuvieras que enseñarle a otro editor
a hacer lo mismo con otros fragmentos. No importa el tema: importa CÓMO se edita para que dé gracia.

Para CADA chiste o momento gracioso del video anotá su partitura. RECURSOS posibles (usá estos nombres exactos):
%(recursos)s

Devolvé SOLO este JSON:
{"es_informe": <true SOLO si es un INFORME: un montaje de fragmentos de TV/streaming editado con humor (rebobinados, zooms,
   carteles, efectos, música). false si es el panel del programa charlando en el piso o en el stream, una entrevista, una
   anécdota contada, o cualquier tramo sin edición de humor sobre material de otros>,
 "tema": "<de qué trata, 3 a 8 palabras>",
 "estructura": [{"t": <segundo>, "tramo": "<apertura | presentacion | desarrollo | escalada | remate | cierre>", "que_pasa": "<1 línea>"}],
 "apertura": "<cómo arranca los primeros 10 segundos y por qué engancha>",
 "cierre": "<cómo termina y por qué>",
 "chistes": [{"t": <segundo en que empieza>, "dur": <segundos que dura>,
              "disparador": "<qué dice o hace la persona que motiva el chiste>",
              "preparacion": "<cómo se arma antes del golpe: qué se muestra, qué se deja ver, qué se repite>",
              "recursos": ["<recurso>", "..."], "otro": "<si usaste 'otro', qué es>",
              "sonido": "<qué suena exactamente (efecto, música, silencio)>",
              "texto_pantalla": "<texto que aparece, textual si se lee>",
              "repeticiones": <cuántas veces se repite el tramo, 0 si no se repite>,
              "funcion": "<ridiculizar | contradiccion | enfasis | remate | callback | sorpresa | exageracion>",
              "por_que_da_gracia": "<1 línea concreta>",
              "intensidad": <1 a 5, cuánta gracia da>}],
 "musica": "<qué música de fondo usa y cuándo cambia>",
 "ritmo": "<cada cuántos segundos cambia algo en pantalla; si se acelera hacia el final>",
 "patrones": ["<patrones que se repiten: regla de tres, escalada, callback al principio, contraste dicho/hecho…>"],
 "lo_mejor": "<el mejor momento de edición del video y por qué funciona>",
 "traslado": [{"recurso": "<recurso o combinación>", "en_nuestro_formato": "<cómo se usa en un informe político nuestro, con un
   ejemplo concreto inventado de un opositor (sin datos falsos: el ejemplo es de forma, no de contenido)>",
   "con_un_afin": "<qué hacer si el fragmento es de alguien de nuestro lado: cómo se usa la misma técnica para darle la razón
   o para dejar mal al rival, sin burlarse de él>"}]}
Los segundos son del video. Sé exhaustivo con los chistes: todos, no solo los primeros.

%(linea)s"""


def conf(c):
    o = dict(DEFECTO)
    o.update((c or {}).get("estudio_edicion") or {})
    return o


def _ficha(vid):
    return os.path.join(FICHAS, vid + ".json")


def listar(c=None):
    """Arma (o completa) la cola con todos los videos de los canales, del más visto al menos visto."""
    c = c or cfg()
    o = conf(c)
    from . import biblioteca as bib
    cola = leer_json(COLA, {"videos": [], "fecha": ""})
    ya = {v["id"] for v in cola.get("videos", [])}
    nuevos = 0
    for nombre, ref in (o.get("canales") or {}).items():
        try:
            cid = bib._id_de(ref)
            if not cid:
                log("Edición: no encontré el canal %s (%s)" % (nombre, ref)); continue
            vids = bib.videos_de(cid, meses=int(o["meses"]), tope=2000)
        except Exception as e:
            log("Edición: no pude listar %s: %s" % (nombre, str(e)[:150])); continue
        for v in vids:
            if v["id"] in ya or _excluido(v, o) or not (int(o["dur_min"]) <= int(v.get("dur") or 0) <= int(o["dur_max"])):
                continue
            cola["videos"].append(dict(v, canal=nombre)); ya.add(v["id"]); nuevos += 1
    cola["videos"].sort(key=lambda v: -int(v.get("vistas") or 0))
    cola["fecha"] = iso()
    os.makedirs(BASE, exist_ok=True)
    guardar_json(COLA, cola)
    log("Edición: %d videos nuevos en la cola (%d en total)" % (nuevos, len(cola["videos"])))
    return cola


def pendientes(cola=None, o=None):
    cola = cola or leer_json(COLA, {"videos": []})
    o = o or conf(cfg())
    fallas = leer_json(FALLAS, {})
    out = [v for v in cola.get("videos", []) if not os.path.exists(_ficha(v["id"])) and fallas.get(v["id"], 0) < 2
           and not _excluido(v, o) and int(o["dur_min"]) <= int(v.get("dur") or 0) <= int(o["dur_max"])]
    # 13/12 (dueño): primero los que el canal titula como informe ("#Bendita Informe - El nueve"); después el resto.
    # sort estable: dentro de cada grupo se mantiene el orden por vistas.
    prioridad = [x.lower() for x in (o.get("priorizar_titulos") or ["informe"])]
    out.sort(key=lambda v: 0 if any(x in (v.get("titulo") or "").lower() for x in prioridad) else 1)
    return out


def mirar(v, c):
    pedido = PEDIDO % {"canal": v.get("canal", ""), "titulo": (v.get("titulo") or "")[:150], "vistas": v.get("vistas", "?"),
                       "recursos": "\n".join("- %s: %s" % kv for kv in RECURSOS.items()), "linea": linea(c)}
    f, modelo = ia.video_json(c, "https://www.youtube.com/watch?v=" + v["id"], pedido)
    if not isinstance(f, dict):
        raise RuntimeError("respuesta inesperada de la IA")
    f.update({k: v.get(k) for k in ("id", "canal", "titulo", "fecha", "vistas", "likes", "comentarios", "dur")})
    f["url"] = "https://www.youtube.com/watch?v=" + v["id"]
    f["analizado"], f["modelo"] = iso(), modelo
    os.makedirs(FICHAS, exist_ok=True)
    guardar_json(_ficha(v["id"]), f)
    return f


def tanda(c=None, n=None):
    c = c or cfg()
    o = conf(c)
    cola = leer_json(COLA, {})
    if not cola.get("videos"):
        cola = listar(c)
    pend = pendientes(cola)[: int(n or os.environ.get("VL_EDICION_VIDEOS") or o["videos_por_tanda"])]
    fallas = leer_json(FALLAS, {})
    hechos = 0
    for v in pend:
        try:
            f = mirar(v, c)
            hechos += 1
            log("🎬 Edición: %s · %d chistes · %s" % ((v.get("titulo") or "")[:60], len(f.get("chistes") or []),
                                                     "informe" if f.get("es_informe") else "no es informe"))
        except Exception as e:
            fallas[v["id"]] = fallas.get(v["id"], 0) + 1
            log("Edición: no pude mirar %s: %s" % (v["id"], str(e)[:160]))
            if "cupo" in str(e).lower() or "quota" in str(e).lower() or "429" in str(e):
                break
    guardar_json(FALLAS, fallas)
    catalogo()
    return hechos


def _num(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def catalogo():
    """Junta todas las fichas en el catálogo de recursos de edición."""
    fichas = []
    for p in glob.glob(os.path.join(FICHAS, "*.json")):
        try:
            f = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if f.get("es_informe") is False:
            continue
        fichas.append(f)
    rec = collections.defaultdict(lambda: {"usos": 0, "informes": set(), "dur": [], "intensidad": [], "sonidos": collections.Counter(),
                                           "funciones": collections.Counter(), "ejemplos": []})
    combos = collections.Counter()
    gpm, aperturas, cierres, patrones, traslados = [], [], [], collections.Counter(), []
    for f in fichas:
        ch = [x for x in (f.get("chistes") or []) if isinstance(x, dict)]
        dur = _num(f.get("dur"), 0)
        if dur >= 30 and ch:
            gpm.append(len(ch) / (dur / 60.0))
        for x in ch:
            rs = [r for r in (x.get("recursos") or []) if isinstance(r, str)]
            rs = [r if r in RECURSOS else "otro" for r in rs]
            if len(rs) > 1:
                combos[" + ".join(sorted(set(rs)))] += 1
            for r in set(rs):
                d = rec[r]
                d["usos"] += 1
                d["informes"].add(f.get("id"))
                d["dur"].append(_num(x.get("dur"), 0))
                d["intensidad"].append(_num(x.get("intensidad"), 0))
                if x.get("sonido"):
                    d["sonidos"][str(x["sonido"])[:60].lower()] += 1
                if x.get("funcion"):
                    d["funciones"][str(x["funcion"]).lower()] += 1
                d["ejemplos"].append({"intensidad": _num(x.get("intensidad"), 0), "disparador": x.get("disparador", ""),
                                      "preparacion": x.get("preparacion", ""), "por_que": x.get("por_que_da_gracia", ""),
                                      "sonido": x.get("sonido", ""), "texto": x.get("texto_pantalla", ""), "otro": x.get("otro", ""),
                                      "url": "%s&t=%ds" % (f.get("url", ""), int(_num(x.get("t"), 0)))})
        for t in f.get("traslado") or []:
            if isinstance(t, dict) and t.get("recurso") and t.get("en_nuestro_formato"):
                traslados.append({"recurso": str(t["recurso"])[:60], "uso": t["en_nuestro_formato"], "afin": t.get("con_un_afin", ""),
                                  "de": f.get("url", "")})
        if f.get("apertura"):
            aperturas.append(f["apertura"])
        if f.get("cierre"):
            cierres.append(f["cierre"])
        for p in f.get("patrones") or []:
            patrones[str(p)[:80].lower()] += 1
    n = max(1, len(fichas))
    out = {"fecha": iso(), "informes": len(fichas),
           "chistes_por_minuto": round(statistics.median(gpm), 2) if gpm else None,
           "recursos": {}, "combinaciones": combos.most_common(15), "patrones": patrones.most_common(15),
           "aperturas": aperturas[-12:], "cierres": cierres[-12:], "linea": linea()}
    por_rec = collections.defaultdict(list)
    for t in traslados:
        por_rec[t["recurso"].lower()].append(t)
    out["traslado"] = {r: ts[-4:] for r, ts in sorted(por_rec.items(), key=lambda kv: -len(kv[1]))[:20]}
    for r, d in sorted(rec.items(), key=lambda kv: -kv[1]["usos"]):
        out["recursos"][r] = {"que_es": RECURSOS.get(r, ""), "usos": d["usos"], "en_el_%_de_informes": round(100 * len(d["informes"]) / n),
                              "dur_media": round(statistics.median(d["dur"]), 1) if d["dur"] else None,
                              "intensidad_media": round(statistics.mean(d["intensidad"]), 2) if d["intensidad"] else None,
                              "sonidos": d["sonidos"].most_common(5), "funciones": d["funciones"].most_common(4),
                              "mejores_ejemplos": sorted(d["ejemplos"], key=lambda e: -e["intensidad"])[:6]}
    os.makedirs(BASE, exist_ok=True)
    guardar_json(CATALOGO, out)
    return out


def para_el_guion(n=10):
    """Resumen corto del catálogo para el guionista y la caja de chistes."""
    cat = leer_json(CATALOGO, {})
    if not cat.get("recursos"):
        return ""
    lin = [linea(), "",
           "CÓMO EDITA UN PROGRAMA DE HUMOR QUE FUNCIONA (aprendido de %d informes; se copia el MÉTODO, nunca el material):" % cat["informes"]]
    if cat.get("chistes_por_minuto"):
        lin.append("- Ritmo: %.1f chistes por minuto." % cat["chistes_por_minuto"])
    for r, d in list(cat["recursos"].items())[:n]:
        ej = (d.get("mejores_ejemplos") or [{}])[0]
        lin.append("- %s (%s): en el %s%% de los informes, dura ~%ss, suena %s. Ej.: %s → %s" % (
            r, d["que_es"], d["en_el_%_de_informes"], d.get("dur_media"), (d.get("sonidos") or [["—"]])[0][0],
            (ej.get("preparacion") or "")[:90], (ej.get("por_que") or "")[:90]))
    if cat.get("combinaciones"):
        lin.append("- Combinaciones que más se usan: " + "; ".join("%s (%d)" % tuple(kv) for kv in cat["combinaciones"][:5]))
    if cat.get("patrones"):
        lin.append("- Patrones: " + "; ".join(p for p, _ in cat["patrones"][:6]))
    tr = list((cat.get("traslado") or {}).items())[:6]
    if tr:
        lin.append("CÓMO SE TRASLADA A NUESTRO FORMATO (el blanco es la oposición):")
        for r, ts in tr:
            lin.append("- %s: %s | Si es de nuestro lado: %s" % (r, (ts[-1].get("uso") or "")[:160], (ts[-1].get("afin") or "")[:120]))
    return "\n".join(lin)


def estado():
    cola = leer_json(COLA, {"videos": []})
    hechas = len(glob.glob(os.path.join(FICHAS, "*.json")))
    cat = leer_json(CATALOGO, {})
    log("Edición: %d videos en la cola · %d desarmados · %d pendientes · %s informes en el catálogo" % (
        len(cola.get("videos", [])), hechas, len(pendientes(cola)), cat.get("informes", 0)))
    print(para_el_guion() or "(todavía no hay catálogo)")


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "auto"
    c = cfg()
    if arg == "listar":
        listar(c)
    elif arg == "catalogo":
        catalogo(); estado()
    elif arg == "estado":
        estado()
    else:
        cola = leer_json(COLA, {})
        if not cola.get("videos") or len(pendientes(cola)) < 3:
            listar(c)      # se completa con los videos nuevos del canal
        tanda(c)
        estado()


if __name__ == "__main__":
    main()
