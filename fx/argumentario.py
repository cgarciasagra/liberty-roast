# -*- coding: utf-8 -*-
"""
ARGUMENTARIO · lo que se discutió en radio y TV, ordenado por tema, para que el guion sepa de qué se habla
=========================================================================================================
11/12 (dueño): "de las radios no quiero que solo saque citas: que aprenda los argumentos y se nutra de todo".
Antes, al guionista le llegaban 30 tesis sueltas de las últimas 36 h, sin orden ni contexto. Ahora, cada pocas horas,
la IA lee TODO lo escuchado (los tramos del mapa de radio/podcasts y los cortes de radio y TV del catálogo) y arma,
por tema:
  · qué pasó (el hecho, en 2 líneas),
  · los argumentos de la oposición y los del oficialismo, con quién los dijo y dónde,
  · los datos que se dijeron al aire (atribuidos: "lo dijo X en Y", no son datos verificados),
  · contradicciones y puntos flojos del rival, y cómo se los rebate con hechos,
  · qué indigna a cada bando y cuánto se habló del tema.
Usa la clave del ESTUDIO (GEMINI_API_KEY_ESTUDIO) si existe, así no le saca cupo a los guiones.
Se rehace solo cuando tiene más de 3 horas (lo llama el guionista al armar el material).
Uso: python -m fx.argumentario        (rehace ahora y muestra el resultado)
"""
import os, re, json, datetime
from vl.comun import DATOS, cfg, log, iso, ahora, desde_iso, leer_json, guardar_json, norm
from . import ia

ARCHIVO = os.path.join(DATOS, "argumentario.json")
VIGENCIA_H = 3
HORAS = 36

PEDIDO = """Sos el jefe de investigación de %(canal)s, un canal político argentino a favor del gobierno de Javier Milei.
Abajo está TODO lo que se dijo en las últimas %(horas)d horas en radios, streams y TV (de los dos bandos), tramo por tramo.
Tu trabajo: ordenarlo POR TEMA para que el guionista sepa qué se discute, con qué argumentos y cómo responder.

Devolvé SOLO este JSON:
{"temas": [{
  "tema": "<3 a 7 palabras>",
  "claves": ["<4 a 8 palabras o nombres propios para reconocer el tema: personas, lugares, leyes>"],
  "que_paso": "<el hecho en 1-2 líneas, tal como surge de lo escuchado>",
  "cuanto_se_hablo": <cantidad de tramos o cortes en que apareció>,
  "oposicion": [{"argumento": "<la idea, en 1 línea>", "quien": "<nombre o rol>", "medio": "<programa/medio>"}],
  "oficialismo": [{"argumento": "...", "quien": "...", "medio": "..."}],
  "datos_al_aire": [{"dato": "<cifra o hecho, COPIADO TAL CUAL de lo escuchado>", "quien": "...", "medio": "..."}],
  "contradicciones": ["<dónde el rival se contradice, exagera u omite algo, según lo escuchado>"],
  "como_rebatir": ["<respuesta con HECHOS que aparezcan acá, sin insultos ni acusaciones sin prueba>"],
  "indigna_a_los_nuestros": "<qué de este tema enoja a los votantes del gobierno>",
  "indigna_a_los_rivales": "<qué de este tema enoja a la oposición>"
}]}

Reglas:
- De 4 a 10 temas, del más discutido al menos. Solo política, economía y gestión: nada de deportes, clima ni espectáculos.
- NO inventes nada: cada argumento, dato y nombre tiene que estar en el texto de abajo. Si no sabés quién lo dijo, poné el rol.
- Los datos van COPIADOS como se dijeron; no los redondees ni los corrijas.
- Máximo 5 argumentos por bando y 5 datos por tema.

LO QUE SE DIJO:
%(material)s"""


def _material(horas=HORAS):
    """Texto compacto con todo lo escuchado: tramos del mapa y cortes del catálogo (sin repetir)."""
    from . import escucha
    from vl import clips
    L, vistos, fuentes = [], set(), set()
    for r in escucha.leer_mapa(horas):
        fuentes.add(r.get("medio", ""))
        L.append("== %s · %s (%s) · %s" % (r.get("programa", ""), r.get("medio", ""), r.get("bando", ""), r.get("cuando", "")))
        if r.get("resumen"):
            L.append("Resumen: " + r["resumen"][:500])
        for a in r.get("argumentos") or []:
            L.append("Argumento (%s, %s): %s%s" % (a.get("quien", ""), a.get("postura", ""), a.get("tesis", "")[:300],
                                                   (" · datos: " + "; ".join(a.get("datos_citados") or [])[:300]) if a.get("datos_citados") else ""))
        for m in r.get("momentos") or []:
            vistos.add(norm(m.get("cita", ""))[:60])
            L.append('Dicho (%s, %s): "%s"' % (m.get("quien", ""), m.get("tipo", ""), m.get("cita", "")[:400]))
    try:
        desde = ahora() - datetime.timedelta(hours=horas)
        for k, v in clips.catalogo().items():
            if not v.get("texto") or norm(v["texto"])[:60] in vistos:
                continue
            try:
                if desde_iso(v.get("creado") or v.get("fecha") or "") < desde:
                    continue
            except Exception:
                continue
            fuentes.add(v.get("fuente") or v.get("canal", ""))
            L.append('== Corte de %s (%s, %s): "%s"%s' % (v.get("canal", ""), v.get("bando", ""), v.get("tipo_fuente", "") or "radio",
                                                          v["texto"][:600], (" · quien: " + v["quien"]) if v.get("quien") else ""))
    except Exception as e:
        log("Argumentario: cortes no disponibles:", str(e)[:100])
    return "\n".join(L), len([f for f in fuentes if f])


def _numeros(t):
    return set(re.findall(r"\d+(?:[.,]\d+)?", t or ""))


def _limpiar(temas, fuente):
    """Saca los datos con cifras que NO están en lo escuchado (la IA no puede agregar números)."""
    nums = _numeros(fuente)
    for t in temas:
        ok = []
        for d in t.get("datos_al_aire") or []:
            if isinstance(d, dict) and d.get("dato") and _numeros(d["dato"]) <= nums:
                ok.append(d)
        t["datos_al_aire"] = ok[:5]
        for k in ("oposicion", "oficialismo"):
            t[k] = [a for a in (t.get(k) or []) if isinstance(a, dict) and a.get("argumento")][:5]
    return [t for t in temas if isinstance(t, dict) and t.get("tema")]


def leer():
    return leer_json(ARCHIVO, {})


def armar(c=None, forzar=False):
    """Rehace el argumentario si tiene más de VIGENCIA_H horas. Devuelve el diccionario guardado (o el anterior)."""
    c = c or cfg()
    viejo = leer()
    try:
        if not forzar and viejo.get("fecha") and ahora() - desde_iso(viejo["fecha"]) < datetime.timedelta(hours=VIGENCIA_H):
            return viejo
    except Exception:
        pass
    texto, n_fuentes = _material()
    if len(texto) < 1500:
        log("Argumentario: todavía hay poco escuchado (%d caracteres); queda el anterior" % len(texto))
        return viejo
    texto = texto[:180000]
    pedido = PEDIDO % {"canal": c.get("marca", "Vara Libertaria"), "horas": HORAS, "material": texto}
    try:
        r, modelo = ia.llamar(c, [{"text": pedido}], tipo="texto", temperatura=0.3, timeout=300, solo=ia.claves_estudio() or None)
    except Exception as e:
        log("Argumentario: la IA no respondió (%s); queda el anterior" % str(e)[:150])
        return viejo
    temas = _limpiar((r or {}).get("temas") or [], texto)
    if not temas:
        return viejo
    res = {"fecha": iso(), "modelo": modelo, "fuentes": n_fuentes, "caracteres_leidos": len(texto), "temas": temas[:10]}
    guardar_json(ARCHIVO, res)
    log("🧭 Argumentario: %d temas de %d medios (%s)" % (len(res["temas"]), n_fuentes, modelo))
    return res


def _relevantes(temas, texto, n=3):
    t = norm(texto or "")
    def peso(x):
        claves = [norm(k) for k in (x.get("claves") or []) + [x.get("tema", "")] if k]
        return sum(1 for k in claves if k and k in t)
    con = sorted(temas, key=lambda x: (-peso(x), -int(x.get("cuanto_se_hablo") or 0)))
    return con[:n]


def para_el_guion(c=None, texto="", n=3):
    """Bloque corto para el guionista: los temas que tienen que ver con el material de hoy (y los más discutidos)."""
    try:
        a = armar(c)
    except Exception as e:
        log("Argumentario no disponible:", str(e)[:100])
        a = leer()
    temas = a.get("temas") or []
    if not temas:
        return "", []
    L = []
    for x in _relevantes(temas, texto, n):
        L.append("■ %s (se habló en %s tramos): %s" % (x["tema"], x.get("cuanto_se_hablo", "?"), x.get("que_paso", "")))
        for lado, nombre in (("oposicion", "Oposición"), ("oficialismo", "Oficialismo")):
            for y in x.get(lado) or []:
                L.append("  %s: %s (%s, %s)" % (nombre, y["argumento"][:220], y.get("quien", ""), y.get("medio", "")))
        for d in x.get("datos_al_aire") or []:
            L.append("  Dato dicho al aire: %s (lo dijo %s en %s)" % (d["dato"][:200], d.get("quien", ""), d.get("medio", "")))
        for k, nombre in (("contradicciones", "Punto flojo del rival"), ("como_rebatir", "Cómo se rebate")):
            for y in (x.get(k) or [])[:3]:
                L.append("  %s: %s" % (nombre, str(y)[:220]))
        for k, nombre in (("indigna_a_los_nuestros", "Indigna a los nuestros"), ("indigna_a_los_rivales", "Indigna a los rivales")):
            if x.get(k):
                L.append("  %s: %s" % (nombre, str(x[k])[:200]))
    datos = ["%s %s" % (d["dato"], d.get("quien", "")) for x in temas for d in (x.get("datos_al_aire") or [])]
    return "\n".join(L), datos


if __name__ == "__main__":
    r = armar(forzar=True)
    print(json.dumps(r, ensure_ascii=False, indent=1)[:6000])
