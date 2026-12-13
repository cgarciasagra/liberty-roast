# -*- coding: utf-8 -*-
"""
PULSO DEL PÚBLICO PROPIO · qué gusta y qué indigna en los comentarios de NUESTROS reels y placas
================================================================================================
11/12 (pedido del dueño): lo que indigna es lo que hace comentar, y el comentario es lo que mueve las vistas.
El estudio de mercado (vl/estudio.py) ya lee los comentarios de los REFERENTES todos los días. Esto hace lo mismo con
los nuestros: lee los comentarios de lo publicado en las últimas 72 h (Instagram, Facebook y YouTube), y la IA liviana
saca conclusiones: qué publicación movió más, qué gustó, qué indignó (y a quién), qué preguntas se repiten y las
frases con las que habla la gente. Queda en datos/pulso.json y le llega al guion de los reels y de las placas
(a través de estudio.para_el_guion), junto con lo de los referentes.
No se guarda el texto ni el nombre de nadie: solo las conclusiones y frases cortas anónimas del público.
Corre una vez por día con el radar (o a mano: tarea "pulso").
"""
import json
from .comun import DATOS, cfg, leer_estado, leer_json, guardar_json, ahora, iso, desde_iso, log

ARCHIVO = DATOS + "/pulso.json"
HORAS = 72
POR_PUBLICACION = 40

SISTEMA = ("Sos analista de audiencias de una página argentina de humor político a favor de Milei. Leés los comentarios "
           "de NUESTRAS publicaciones y sacás conclusiones útiles para la próxima. No inventes nada que no esté en los "
           "comentarios. Respondés solo JSON, en español rioplatense, frases cortas.")
PEDIDO = """Publicaciones de las últimas 72 h, con su texto principal y los comentarios más votados (sin nombres; los de la página ya están sacados):

%s

Devolvé este JSON:
{"lo_que_mas_movio": [{"publicacion": "<id>", "por_que": "..."}],
 "gusta": ["qué celebra nuestro público (tema, tono, recurso)"],
 "indigna": [{"tema": "...", "nivel": 1-10, "a_quien": "nuestro público | opositores que nos comentan", "que_los_enoja": "...", "frases_del_publico": ["frases cortas tal cual"]}],
 "preguntas_repetidas": ["dudas o pedidos que aparecen varias veces"],
 "criticas_a_la_pagina": ["si algo de NUESTRO contenido molestó (error, tono, dato flojo): qué fue"],
 "para_la_proxima": ["3 a 5 ideas concretas para la próxima placa o reel, siempre con datos reales y sin insultos"]}"""


def _comentarios(r, tok, yo):
    from . import meta, youtube
    out = []
    pedidos = []
    if r.get("media_id"):
        pedidos.append(("ig", lambda: meta.ig_comentarios(r["media_id"], tok, [])))
    fb = r.get("facebook_post_id") or r.get("facebook_id")
    if fb:
        pedidos.append(("fb", lambda: meta.fb_comentarios(str(fb), tok)))
    if r.get("youtube_id") and not r.get("youtube_privado") and youtube.activo():
        pedidos.append(("yt", lambda: youtube.comentarios(r["youtube_id"])))
    for red, f in pedidos:
        try:
            for x in f() or []:
                if (x.get("autor") or "").lower().lstrip("@") in yo or not (x.get("texto") or "").strip():
                    continue
                out.append({"red": red, "texto": x["texto"][:300], "likes": x.get("likes") or 0})
        except Exception as e:
            log("Pulso: no pude leer %s de %s (%s)" % (red, r.get("id"), str(e)[:100]))
    return sorted(out, key=lambda x: -x["likes"])[:POR_PUBLICACION]


def medir(c=None):
    c = c or cfg()
    est = leer_estado()
    from . import meta
    try:
        tok = meta.token_pagina()
    except Exception as e:
        log("Pulso: sin token de Meta (%s)" % str(e)[:80]); return
    yo = {c.get("usuario_instagram", "").lstrip("@").lower(), str(c.get("meta", {}).get("pagina_id", "")).lower(),
          str(c.get("marca", "")).lower()} - {""}
    pubs = []
    for tipo, coleccion in (("reel", est.get("reels", {})), ("placa", est.get("placas", {}))):
        for r in coleccion.values():
            if r.get("estado") != "publicado" or not r.get("publicado") or r.get("prueba"):
                continue
            if (ahora() - desde_iso(r["publicado"])).total_seconds() > HORAS * 3600:
                continue
            pubs.append((tipo, r))
    bloques, total = [], 0
    for tipo, r in pubs:
        cms = _comentarios(r, tok, yo)
        if not cms:
            continue
        total += len(cms)
        texto = (r.get("noticia") or {}).get("titulo") or (r.get("placa") or {}).get("titulo") or r.get("caption", "")[:200]
        bloques.append("[%s · %s · %d comentarios leídos] %s\n%s" % (
            tipo, r["id"], len(cms), texto, "\n".join("- (%s, %d me gusta) %s" % (x["red"], x["likes"], x["texto"]) for x in cms)))
    if total < 5:
        log("Pulso: muy pocos comentarios en las últimas %d h (%d): no hay conclusiones nuevas" % (HORAS, total)); return
    from fx import ia
    try:
        a, modelo = ia.llamar(c, [{"text": PEDIDO % "\n\n".join(bloques)[:60000]}], sistema=SISTEMA, tipo="rapido", temperatura=0.3)
        if isinstance(a, str):
            a = json.loads(a)
    except Exception as e:
        log("Pulso: la IA no respondió (%s)" % str(e)[:120]); return
    guardar_json(ARCHIVO, {"fecha": iso(), "publicaciones": len(bloques), "comentarios": total, "modelo": modelo, "analisis": a})
    log("📣 Pulso del público: %d comentarios de %d publicaciones → %d cosas que indignan, %d ideas para la próxima"
        % (total, len(bloques), len(a.get("indigna") or []), len(a.get("para_la_proxima") or [])))


def _saltos_del_rival(n=4):
    """Las publicaciones nuestras que más hicieron saltar a los opositores (por cada mil alcanzados) y qué les molestó."""
    try:
        from .comun import leer_estado
        est = leer_estado()
    except Exception:
        return []
    filas = []
    for r in list((est.get("reels") or {}).values()) + list((est.get("placas") or {}).values()):
        pc = r.get("publico_comentarios") or {}
        opo = pc.get("opositor", 0) + pc.get("agresivo", 0)
        if opo < 3:
            continue
        m = r.get("metricas_72h") or r.get("metricas_24h") or {}
        alcance = float(m.get("reach") or 0) or 1000.0
        tema = (r.get("guion") or {}).get("gancho_pantalla") or ((r.get("placa") or {}).get("titulo")) or (r.get("noticia") or {}).get("titulo", "")
        filas.append((1000.0 * opo / alcance, opo, str(tema).replace("*", "")[:110], r.get("molestias") or []))
    filas.sort(key=lambda x: -x[0])
    return ["«%s» → %d opositores comentaron%s" % (t, o, (". Les molestó: " + " | ".join(m[:3])) if m else "") for _, o, t, m in filas[:n]]


def para_el_guion():
    """Bloque para la IA del guion y de las placas (solo si tiene menos de 3 días)."""
    p = leer_json(ARCHIVO, {})
    a = p.get("analisis") or {}
    saltos = _saltos_del_rival()
    if not a or (ahora() - desde_iso(p["fecha"])).total_seconds() > 3 * 86400:
        return ("LO QUE MÁS HIZO SALTAR AL RIVAL en nuestras publicaciones (pista de ángulo, nunca de datos):\n- " + "\n- ".join(saltos)) if saltos else ""
    lin = ["LO QUE DICE NUESTRO PROPIO PÚBLICO en los comentarios (%s, %d comentarios; PISTA para elegir ángulo y gancho, "
           "nunca fuente de datos; las frases del público son para captar el tono: NUNCA repitas acusaciones sin pruebas, insultos "
           "ni apodos ofensivos que aparezcan ahí):" % (p["fecha"][:10], p.get("comentarios", 0))]
    if a.get("indigna"):
        lin.append("Indigna: " + " | ".join("%s → %s (%s/10) «%s»" % (x.get("tema", ""), x.get("que_los_enoja", ""), x.get("nivel", "?"),
                                                                    " / ".join((x.get("frases_del_publico") or [])[:2]))
                                            for x in sorted(a["indigna"], key=lambda x: -float(x.get("nivel") or 0))[:5]))
    for k, t in (("gusta", "Gusta"), ("preguntas_repetidas", "Preguntan"), ("criticas_a_la_pagina", "Les molestó de NOSOTROS (no repetir)"),
                 ("para_la_proxima", "Para la próxima")):
        if a.get(k):
            lin.append(t + ": " + " | ".join(str(x) for x in a[k][:5]))
    if saltos:
        lin.append("Lo que más hizo saltar al rival (opositores que comentaron): " + " || ".join(saltos))
    return "\n".join(lin)


def calor(texto):
    """0 a 1: cuánto se parece una noticia a lo que indigna o gusta a NUESTRO público (suma al puntaje del radar)."""
    p = leer_json(ARCHIVO, {})
    a = p.get("analisis") or {}
    if not a or not p.get("fecha") or (ahora() - desde_iso(p["fecha"])).total_seconds() > 3 * 86400:
        return 0.0
    from . import termometro
    pal = set(termometro.palabras(texto))
    temas = [(x.get("tema", "") + " " + x.get("que_los_enoja", ""), min(1.0, float(x.get("nivel") or 5) / 10)) for x in a.get("indigna", [])]
    temas += [(x, 0.5) for x in a.get("gusta", []) if isinstance(x, str)]
    best = 0.0
    for tema, peso in temas:
        tp = set(termometro.palabras(tema))
        if tp:
            best = max(best, peso * len(pal & tp) / min(len(tp), 4))
    return round(min(1.0, best), 3)


if __name__ == "__main__":
    medir()
