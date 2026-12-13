"""
TEMARIO DEL DÍA: qué tema va en cada reel (09/12, pedido del dueño)
==================================================================
Antes el tema salía solo de los titulares de los diarios (gana lo que más diarios publican) y la radio se miraba
después: si el fragmento de radio no coincidía con el tema ya elegido, el guion lo dejaba afuera. Resultado: 14
fragmentos buenos grabados en un día y ninguno en los reels.

Ahora:
  1. Lo que se habla en las radios SUBE el puntaje de la noticia (cuantos más programas distintos lo tocan, más sube).
  2. Lo que ya salió en los últimos reels BAJA (la misma figura o el mismo tema en los últimos 4 reels cansa).
  3. Si el reel es de audio real, se elige el mejor fragmento, se lo junta con la noticia del mismo tema (si existe)
     y el reel se arma alrededor de ese fragmento, sí o sí.
Nada de esto gasta IA: es comparar palabras.
"""
import os, re, json
from .comun import RAIZ, cfg, log, norm, iso, ahora

AGENDA = os.path.join(RAIZ, "clips", "_auto", "agenda_radio.json")
VACIAS = set("""sobre entre desde hasta porque aunque cuando donde quien quienes tiene tienen tenia habia hacer hecho
dijo dice decir segun contra tambien ademas mismo misma otros otras todos todas puede pueden sigue nuevo nueva
gobierno presidente nacion argentina argentino pais politica politico semana ayer manana tarde noche gente
about their there would could should after before people today""".split())


def _raices(texto):
    """Raíces (6 letras) de las palabras con contenido: 'universidades' y 'universitario' coinciden."""
    t = norm(texto or "")
    return {w[:6] for w in re.findall(r"[a-z0-9]{5,}", t) if w not in VACIAS}


def _parecido(a, b):
    ra, rb = (_raices(a), _raices(b)) if isinstance(a, str) else (a, b)
    return len(ra & rb)


def _hoy(v):
    return str(v.get("fecha", ""))[:10] == iso()[:10]


def de_radio(horas=14):
    """[(programa, raíces, nota, id_clip|None)] de lo que se habló hoy en las radios: fragmentos y temas del tramo."""
    out = []
    try:
        from . import clips
        for k, v in clips.catalogo().items():
            if clips.edad_horas(v) <= horas and v.get("texto"):     # radio en vivo, podcasts y videos: todo lo que se dijo al aire
                out.append((v.get("canal", ""), _raices("%s %s" % (v.get("tema", ""), v.get("texto", "")[:400])), float(v.get("nota") or 7), k))
    except Exception:
        pass
    try:
        for x in json.load(open(AGENDA, encoding="utf-8")):
            if _hoy(x):
                for t in x.get("temas", []):
                    out.append((x.get("canal", ""), _raices(t), 6.0, None))
    except Exception:
        pass
    return out


ARRANQUES = set(norm(x) for x in """Tras Para Pero Desde Cómo Cuál Quién Nuevo Nueva Tres Otro Otra Cuando Según Ahora Hoy Ayer Fuerte
Polémica Presupuesto Dólar Riesgo Reaparecen Exclusivo Última Último Momento Gobierno Inflación Milei Javier Trump Donald""".split())
from . import pais as _pais
_pais.aplicar(globals(), "temario")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)


def _protagonistas(titulo):
    """Nombres propios del título (palabras con mayúscula), sin las que solo arrancan la oración."""
    return {norm(p)[:6] for p in re.findall(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{3,}", titulo or "") if norm(p) not in ARRANQUES}


def ajustar(cands, est, c=None):
    """Reordena las noticias: suben las que suenan en las radios, bajan las de figuras que ya se repitieron."""
    c = c or cfg()
    t = c.get("temario") or {}
    por_prog, tope = float(t.get("bonus_por_programa", 0.07)), float(t.get("bonus_maximo", 0.2))
    castigo = float(t.get("castigo_repetido", 0.1))
    radio = de_radio()
    ult = [r.get("noticia", {}).get("titulo", "") for r in sorted(
        (r for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado") and not r.get("prueba")),
        key=lambda r: r.get("programado") or "")[-4:]]
    for n in cands:
        n.setdefault("puntaje_diarios", n.get("puntaje", 0))
        rn = _raices("%s %s %s" % (n.get("titulo", ""), n.get("resumen", ""), " ".join(n.get("otros_titulos", [])[:3])))
        progs = sorted({p for p, rr, _, _ in radio if len(rn & rr) >= 3})
        menciones = sum(1 for p, rr, _, _ in radio if len(rn & rr) >= 3)
        bonus = min(tope, por_prog * len(progs) + 0.02 * max(0, menciones - len(progs)))
        pr = _protagonistas(n.get("titulo", ""))
        rep = sum(1 for x in ult if (pr & _protagonistas(x)) or len(_raices(n.get("titulo", "")) & _raices(x)) >= 2)
        pena = min(castigo * 1.5, castigo / 2 * rep)      # cada reel reciente con la misma figura o tema le resta
        n["puntaje"] = round(n["puntaje_diarios"] + bonus - pena, 3)
        if progs:
            n["en_radio"] = progs[:4]
        if pena:
            n["repetido"] = True
    # REGLA DEL DUEÑO (10/12): nunca dos reels seguidos del mismo tema, aunque sea con otro enfoque (salieron dos del DNU
    # de las pruebas Aprender uno atrás del otro). La noticia que repite el tema del ÚLTIMO reel va al fondo de la lista:
    # solo se usa si no queda ninguna otra.
    if ult:
        previo = ult[-1]
        rp = _raices(previo)
        for n in cands:
            rn = _raices("%s %s" % (n.get("titulo", ""), " ".join(n.get("otros_titulos", [])[:3])))
            if len(rn & rp) >= 2 or (n.get("id") and n.get("id") == _id_ultimo(est)):
                n["puntaje"] = round(n["puntaje"] - 10, 3)
                n["mismo_tema_que_el_anterior"] = True
                log("Temario: «%s» es el mismo tema que el reel anterior («%s»): va al final" % (n.get("titulo", "")[:60], previo[:50]))
    cands.sort(key=lambda n: -n.get("puntaje", 0))
    for n in cands[:5]:
        log("Temario: %.2f (diarios %.2f%s%s) · %s" % (n["puntaje"], n["puntaje_diarios"],
            (" · radio: " + ", ".join(n["en_radio"])) if n.get("en_radio") else "", " · ya repetido" if n.get("repetido") else "", n["titulo"][:80]))
    return cands


def _id_ultimo(est):
    rs = sorted((r for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado")
                 and not r.get("prueba")), key=lambda r: r.get("programado") or "")
    return (rs[-1].get("noticia") or {}).get("id") if rs else None


def con_clip(cands, c=None):
    """Para un reel de audio real: el mejor fragmento disponible y la noticia que lo respalda.
    Devuelve la lista de candidatas con UNA sola noticia (la del fragmento), marcada con 'clip_obligatorio'."""
    from . import clips
    disp = clips.ranking()
    if not disp:
        return None
    mejor = None
    for k, v, p in disp[:12]:
        rv = _raices("%s %s" % (v.get("tema", ""), v.get("texto", "")[:500]))
        par = max(((len(rv & _raices("%s %s" % (n.get("titulo", ""), n.get("resumen", "")))), i) for i, n in enumerate(cands)), default=(0, -1))
        # un fragmento que coincide con una noticia de hoy vale más: hay datos de diarios para responderle
        s = p + (1.0 if par[0] >= 3 else 0) + 0.3 * min(par[0], 6) / 6
        if mejor is None or s > mejor[0]:
            mejor = (s, k, v, par)
    s, k, v, (coinc, i) = mejor
    if coinc >= 3:
        n = dict(cands[i])
    else:       # no hay diario con el tema: el reel se arma con lo que se dijo al aire (es audio real, grabado por nosotros)
        n = {"id": "radio-" + k, "titulo": v.get("tema") or "Lo que se dijo en la radio", "fuente": v.get("canal", ""),
             "fuentes": [v.get("canal", "")], "tema": "politica", "resumen": v.get("texto", "")[:700], "otros_titulos": [],
             "link": "", "puntaje": round(float(v.get("nota") or 7) / 10, 2), "de_radio": True}
    n["clip_obligatorio"] = k
    try:
        n["otro_lado"] = otro_lado(v)
        if n["otro_lado"]:
            log("Temario: lo que dijo el otro lado → " + ", ".join(x[0] for x in n["otro_lado"]))
    except Exception as e:
        log("Temario: no pude buscar el otro lado (%s)" % str(e)[:100])
    log("Temario: reel de audio real con %s (nota %s, %s) · %s" % (k, v.get("nota"), v.get("canal", ""),
        ("noticia: " + n["titulo"][:70]) if coinc >= 3 else "sin noticia de diario: se arma con lo dicho al aire"))
    return [n]


def guardar_temas(canal, temas, humor=None):
    """Lo que se habló en un tramo de radio (aunque no haya fragmento para recortar): suma al temario del día."""
    temas = [str(x).strip()[:80] for x in (temas or []) if str(x).strip()][:6]
    humor = [str(x).strip()[:160] for x in (humor or []) if str(x).strip()][:3]
    if not temas and not humor:
        return
    try:
        lista = json.load(open(AGENDA, encoding="utf-8"))
    except Exception:
        lista = []
    lim = (ahora().date().toordinal() - 2)
    lista = [x for x in lista if _fecha_ord(x) >= lim]
    lista.append({"fecha": iso(), "canal": canal, "temas": temas, "humor": humor})
    os.makedirs(os.path.dirname(AGENDA), exist_ok=True)
    json.dump(lista[-400:], open(AGENDA, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


def _fecha_ord(x):
    import datetime
    try:
        return datetime.date.fromisoformat(str(x.get("fecha", ""))[:10]).toordinal()
    except Exception:
        return 0


TRANS = os.path.join(RAIZ, "clips", "_auto", "transcripciones")


def guardar_transcripcion(canal, bando, rid, segs, dias=3):
    """Guarda la media hora completa (texto con segundos) y borra las de más de 'dias' días."""
    import time, glob
    os.makedirs(TRANS, exist_ok=True)
    nombre = "%s-%s.json" % (rid, ahora().strftime("%Y%m%d-%H%M"))
    json.dump({"canal": canal, "bando": bando, "fecha": iso(), "segs": [[round(a, 1), round(b, 1), t] for a, b, t in segs]},
              open(os.path.join(TRANS, nombre), "w", encoding="utf-8"), ensure_ascii=False)
    for f in glob.glob(os.path.join(TRANS, "*.json")):
        if time.time() - os.path.getmtime(f) > dias * 86400:
            os.remove(f)


def otro_lado(v, maximo=3, ventana=100.0):
    """Lo que dijeron sobre el MISMO tema los programas del bando contrario (si no hay, otros programas):
    [(canal, texto)] con los pasajes que más coinciden con el tema del fragmento."""
    import glob
    clave = _raices("%s %s" % (v.get("tema", ""), v.get("texto", "")[:600]))
    if len(clave) < 3:
        return []
    mio, bando = v.get("canal", ""), v.get("bando", "")
    cands = []
    for f in glob.glob(os.path.join(TRANS, "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if d.get("canal") == mio:
            continue
        segs = d.get("segs") or []
        for i in range(0, len(segs)):
            a0 = segs[i][0]
            bloque = [x for x in segs[i:i + 60] if x[0] < a0 + ventana]
            txt = " ".join(x[2] for x in bloque)
            k = len(clave & _raices(txt))
            if k >= 3:
                contrario = 1 if (bando and d.get("bando") and d.get("bando") != bando) else 0
                cands.append((contrario, k, d.get("canal", ""), txt[:1300], d.get("fecha", "")))
    cands.sort(key=lambda x: (-x[0], -x[1]))
    out, vistos = [], set()
    for contrario, k, canal, txt, fecha in cands:
        if canal in vistos:
            continue
        vistos.add(canal)
        out.append((canal + (" (del otro bando)" if contrario else ""), txt))
        if len(out) >= maximo:
            break
    return out


def _ultimos_titulos(est, n=3):
    return [r.get("noticia", {}).get("titulo", "") for r in sorted(
        (r for r in est.get("reels", {}).values() if r.get("estado") in ("pendiente", "aprobado", "publicado") and not r.get("prueba")),
        key=lambda r: r.get("programado") or "")[-n:]]


def repetido(n, est, ultimos=3):
    """True si el tema (misma figura o mismas palabras clave) ya salió en 2 de los últimos 'ultimos' reels."""
    pr, rt = _protagonistas(n.get("titulo", "")), _raices(n.get("titulo", ""))
    veces = sum(1 for x in _ultimos_titulos(est, ultimos) if (pr & _protagonistas(x)) or len(rt & _raices(x)) >= 2)
    return veces >= 2


def clip_para(n, minimo=3):
    """El mejor fragmento de radio/podcast sin usar que habla del MISMO tema que la noticia (o None)."""
    from . import clips
    rn = _raices("%s %s %s" % (n.get("titulo", ""), n.get("resumen", ""), " ".join(n.get("otros_titulos", [])[:3])))
    mejor = None
    for k, v, p in clips.ranking()[:20]:
        coinc = len(rn & _raices("%s %s" % (v.get("tema", ""), v.get("texto", "")[:500])))
        if coinc >= minimo and (mejor is None or (coinc, p) > (mejor[0], mejor[1])):
            mejor = (coinc, p, k, v)
    return mejor
