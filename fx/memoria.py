# -*- coding: utf-8 -*-
"""
MEMORIA · lo que el canal ya dijo, para no repetirse nunca.
Guarda de cada reel: gancho, tesis, argumentos, datos y personas. Antes de aceptar un guion nuevo se compara contra
los últimos 60: si el gancho o la idea central se parecen demasiado, el guion vuelve a la IA con el motivo.
"""
import os, re, json
from vl.comun import DATOS, iso, norm, leer_json, guardar_json

ARCH = os.path.join(DATOS, "memoria.json")
VACIAS = set(("el la los las un una unos unas de del al a en y o que se lo le les su sus con por para es son fue era "
              "como mas más pero si no ya muy este esta esto eso hoy vos te tu mi me nos ahi ahí the a an of to in and or is "
              "are was were it this that on for with you your they he she his her just what").split())


def _toks(t):
    return [w for w in re.findall(r"[a-z0-9áéíóúñü%]+", norm(t or "")) if w not in VACIAS and len(w) > 2]


def _tri(t):
    w = _toks(t)
    return {" ".join(w[i:i + 2]) for i in range(len(w) - 1)} | set(w)


def parecido(a, b):
    x, y = _tri(a), _tri(b)
    return len(x & y) / max(1, min(len(x), len(y))) if x and y else 0.0


def leer():
    return leer_json(ARCH, {"reels": []})


def anotar(rid, g, estado="producido"):
    m = leer()
    m["reels"] = [r for r in m["reels"] if r.get("id") != rid]
    m["reels"].append({"id": rid, "fecha": iso(), "estado": estado, "gancho": g.get("beats", [{}])[0].get("voz", ""),
                       "tesis": g.get("tesis", ""), "argumentos": g.get("argumentos", [])[:6],
                       "datos": g.get("datos_usados", [])[:8], "personas": g.get("personas", [])[:6],
                       "formato": g.get("formato", ""), "fuente": g.get("fuente_id", ""),
                       "tipos": [b.get("visual", "") for b in g.get("beats", [])],
                       "clips": [b.get("clip") for b in g.get("beats", []) if b.get("visual") == "clip" and b.get("clip")]})
    m["reels"] = m["reels"][-200:]
    guardar_json(ARCH, m)


def marcar(rid, estado):
    m = leer()
    for r in m["reels"]:
        if r.get("id") == rid:
            r["estado"] = estado
    guardar_json(ARCH, m)


def clips_usados(n=8):
    """Audios ya usados en los últimos n reels (muestras incluidas): no se repiten."""
    return {c for r in leer()["reels"][-n:] for c in (r.get("clips") or [])}


def ultimos(n=3):
    """Los últimos n reels hechos (muestras incluidas): para no repetir formato, gancho ni tipo de bloque."""
    return leer()["reels"][-n:]


def recientes(n=40):
    # las muestras también cuentan: si no, cada muestra repetía el mismo audio y el mismo ángulo
    return leer()["reels"][-n:]


def para_el_prompt(idioma="es", n=40):
    rs = recientes(n)
    if not rs:
        return ""
    if idioma == "en":
        cab = ("WHAT WE ALREADY SAID (FORBIDDEN to repeat: no same hook, no same thesis, no same argument or punchline. "
               "Same topic is OK only with a NEW angle and NEW facts):")
    else:
        cab = ("LO QUE YA DIJIMOS (PROHIBIDO repetir: ni el mismo gancho, ni la misma tesis, ni el mismo argumento o remate. "
               "El mismo tema solo vale con un ÁNGULO NUEVO y DATOS NUEVOS):")
    lin = [cab]
    for r in reversed(rs):
        lin.append('- [%s] gancho: "%s" · tesis: %s · argumentos: %s' % (
            r["fecha"][:10], r.get("gancho", "")[:110], r.get("tesis", "")[:120], " / ".join(a[:70] for a in r.get("argumentos", [])[:3])))
    usados = {}
    for r in rs[-15:]:
        for d in r.get("datos", []):
            usados[d] = usados.get(d, 0) + 1
    gastados = [d for d, k in usados.items() if k >= 2]
    if gastados:
        lin.append(("OVERUSED FACTS (do not lead with these): " if idioma == "en" else "DATOS GASTADOS (no los uses como eje): ")
                   + " | ".join(gastados[:12]))
    return "\n".join(lin)


def choques(g, idioma="es", umbral_gancho=0.55, umbral_tesis=0.6):
    """Problemas de repetición del guion contra la memoria (lista vacía = ok)."""
    pr = []
    gancho = g.get("beats", [{}])[0].get("voz", "")
    tesis = g.get("tesis", "")
    for r in recientes(60):
        if gancho and parecido(gancho, r.get("gancho", "")) >= umbral_gancho:
            pr.append(("hook too similar to a previous reel: \"%s\"" if idioma == "en" else
                       "el gancho es casi igual a uno ya publicado: \"%s\"") % r.get("gancho", "")[:100]); break
    for r in recientes(30):
        if tesis and parecido(tesis, r.get("tesis", "")) >= umbral_tesis:
            pr.append(("same thesis as a previous reel: \"%s\". Find a NEW angle" if idioma == "en" else
                       "misma tesis que un reel anterior: \"%s\". Buscá un ángulo NUEVO") % r.get("tesis", "")[:100]); break
    # muletillas de arranque que el público ya detecta
    ini = norm(gancho)[:40]
    mul = ["did you hear", "escuchaste lo que", "te acordas cuando", "spoiler", "mientras el kirchnerismo"]
    for x in mul:
        if ini.startswith(x) and sum(1 for r in recientes(8) if norm(r.get("gancho", "")).startswith(x)) >= 1:
            pr.append(("the hook starts with a worn-out phrase (\"%s...\"): open differently" if idioma == "en" else
                       "el gancho arranca con una muletilla gastada (\"%s...\"): arrancá distinto") % x)
    return pr
