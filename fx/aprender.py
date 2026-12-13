# -*- coding: utf-8 -*-
"""
APRENDER · con pocos reels, contar "tasas de éxito" por tono u horario es ruido. Lo que sí sirve desde el día 1:
mostrarle al guionista los reels REALES que mejor y peor rindieron, ENTEROS, con sus números (vistas, % que se quedó,
% que lo pasó en los primeros segundos, comentarios, compartidos). La IA imita la estructura de lo que funcionó y
evita lo que no. A medida que hay más reels, el bandido de formatos (vl.aprender) va ganando precisión.
"""
from vl.comun import log


def _m(r):
    return r.get("metricas_72h") or r.get("metricas_24h") or {}


def ficha(r):
    m = _m(r)
    if not m:
        return None
    dur = float(r.get("duracion") or 0) or 1
    vistas = float(m.get("views") or m.get("plays") or 0)
    alcance = float(m.get("reach") or 0)
    seg = float(m.get("ig_reels_avg_watch_time") or 0) / 1000.0
    skip = m.get("reels_skip_rate")
    com, sh, lk = float(m.get("comments") or 0), float(m.get("shares") or 0), float(m.get("likes") or 0)
    ret = min(1.5, seg / dur) if dur else 0
    # puntaje simple y legible: alcance manda (es lo que paga), corregido por retención y conversación
    import math
    p = math.log10(1 + vistas) * (0.6 + ret) * (1 + 0.04 * com + 0.08 * sh) * (1.15 - (float(skip) / 100 if skip is not None else 0.35))
    return {"vistas": int(vistas), "alcance": int(alcance), "seg": round(seg, 1), "dur": round(dur, 1), "ret": round(ret * 100),
            "skip": skip, "com": int(com), "sh": int(sh), "likes": int(lk), "p": round(p, 3)}


def ranking(est):
    out = []
    for rid, r in est.get("reels", {}).items():
        if r.get("estado") != "publicado" or not r.get("guion"):
            continue
        f = ficha(r)
        if f:
            out.append((f["p"], rid, r, f))
    return sorted(out, key=lambda x: -x[0])


def _guion_plano(g):
    L = []
    for b in g.get("beats", []):
        if b.get("visual") == "clip":
            L.append("  [CLIP REAL %s]" % b.get("clip", ""))
        else:
            L.append("  [%s] %s" % (b.get("visual", ""), b.get("voz", "")))
    return "\n".join(L)


def adn_para_el_prompt(est, idioma="es"):
    rk = ranking(est)
    if len(rk) < 3:
        return ""
    en = idioma == "en"
    L = [("WHAT ACTUALLY WORKED ON THIS CHANNEL (real numbers; copy the STRUCTURE and energy, never the words):" if en else
          "LO QUE DE VERDAD FUNCIONÓ EN ESTE CANAL (números reales; copiá la ESTRUCTURA y la energía, nunca las palabras):")]
    for _, rid, r, f in rk[:3]:
        L.append(("- %d views · %d%% of the video watched on average · %s%% swiped away at the start · %d comments · %d shares:" if en else
                  "- %d vistas · se vio el %d%% del video en promedio · %s%% lo pasó al principio · %d comentarios · %d compartidos:")
                 % (f["vistas"], f["ret"], f["skip"] if f["skip"] is not None else "?", f["com"], f["sh"]))
        L.append(_guion_plano(r["guion"]))
    if len(rk) >= 5:
        L.append("WHAT FAILED (avoid that kind of opening):" if en else "LO QUE FRACASÓ (evitá ese tipo de arranque):")
        for _, rid, r, f in rk[-3:]:
            L.append(('- "%s" → %d views, %s%% swiped away' if en else '- "%s" → %d vistas, %s%% lo pasó')
                     % (r["guion"]["beats"][0].get("voz", "")[:120], f["vistas"], f["skip"] if f["skip"] is not None else "?"))
    desc = [r for r in est.get("reels", {}).values() if r.get("estado") == "descartado" and r.get("motivo_descarte")][-5:]
    if desc:
        L.append("THE OWNER REJECTED (take it into account):" if en else "EL DUEÑO RECHAZÓ (tenelo en cuenta):")
        for r in desc:
            L.append('- "%s" → %s' % ((r.get("guion") or {}).get("beats", [{}])[0].get("voz", "?")[:100], _motivo(r["motivo_descarte"])[:150]))
    return "\n".join(L)


def informe(est):
    """Texto corto para el resumen: los mejores y peores con su retención."""
    rk = ranking(est)
    L = ["| Reel | Vistas | Vio el % | Lo pasaron | Coment. | Compart. |", "|---|---|---|---|---|---|"]
    for _, rid, r, f in rk[:10]:
        L.append("| %s | %d | %d%% | %s%% | %d | %d |" % (r["guion"]["beats"][0].get("voz", "")[:60].replace("|", "/"), f["vistas"],
                                                           f["ret"], f["skip"], f["com"], f["sh"]))
    return "\n".join(L)


def _motivo(t):
    """El motivo del descarte sin el mail citado (las respuestas por mail lo traen pegado)."""
    from vl import github
    return github.motivo(t)


def angulos_para_el_estratega(est, idioma="es"):
    """13/12: qué ÁNGULOS (a quién le pegamos y con qué chicana) rindieron en ESTE canal, con sus números reales.
    El estratega decide el ángulo de cada reel; así aprende de los propios resultados y no solo de reglas."""
    rk = [x for x in ranking(est) if (x[2].get("guion") or {}).get("angulo")]
    if len(rk) < 3:
        return ""
    en = idioma == "en"
    L = [("ANGLES THAT WORKED ON THIS CHANNEL (real numbers; repeat the TYPE of target and jab, never the words):" if en else
          "ÁNGULOS QUE FUNCIONARON EN ESTE CANAL (números reales; repetí el TIPO de blanco y de chicana, nunca las palabras):")]
    for _, rid, r, f in rk[:4]:
        a = r["guion"]["angulo"]
        L.append(("- vs %s · jab: %s → %d views, %d%% watched, %d comments, %d shares" if en else
                  "- contra %s · chicana: %s → %d vistas, %d%% visto, %d comentarios, %d compartidos")
                 % (a.get("blanco"), a.get("chicana"), f["vistas"], f["ret"], f["com"], f["sh"]))
    if len(rk) >= 6:
        L.append("ANGLES THAT FLOPPED (avoid that type):" if en else "ÁNGULOS QUE NO RINDIERON (evitá ese tipo):")
        for _, rid, r, f in rk[-3:]:
            a = r["guion"]["angulo"]
            L.append("- %s · %s → %d %s" % (a.get("blanco"), a.get("chicana"), f["vistas"], "views" if en else "vistas"))
    return "\n".join(L)
