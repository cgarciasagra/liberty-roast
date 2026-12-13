# -*- coding: utf-8 -*-
"""
TERMÓMETRO · de qué se está hablando HOY (para elegir mejor la noticia y el ángulo)
==================================================================================
- Canales de YouTube AFINES (Agarrá la Pala, Carajo, Neura, La Derecha Diario TV…): qué temas empuja tu público.
- Canales OPOSITORES (Gelatina, Blender, C5N…): qué los tiene enojados o a la defensiva → es lo que más comentarios genera.
- Búsquedas en tendencia de Google en Argentina.
Todo gratis y sin claves (feeds públicos). Los títulos se usan SOLO como termómetro y para inspirar el ángulo:
los datos del guion siempre salen de los diarios (el verificador lo controla).
Los canales se cargan en config.json → termometro, con su @usuario o su ID (UC…). Si un @ no se encuentra, el diagnóstico lo marca.
"""
import re, datetime, collections
import xml.etree.ElementTree as ET
import requests
from .comun import DATOS, cfg, leer_json, guardar_json, ahora, iso, desde_iso, norm, log
from . import noticias

ARCHIVO = DATOS + "/termometro.json"
YT_RSS = "https://www.youtube.com/feeds/videos.xml?channel_id=%s"
TRENDS = "https://trends.google.com/trending/rss?geo=AR"
VACIAS = noticias.VACIAS | set("milei video completo programa vivo stream streaming hoy ahora todo nada esto todos cuando porque donde quien "
                               "tiene hace dijo dice mira mira esta este vos sos solo bien mal parte nuevo nueva manana pasa responde sobre contra despues antes"
                               # 11/12: palabras comunes que se colaban como "calientes" y le daban calor 1,00 a TODAS las noticias
                               " estado estan estas estos gran grande serias serio seria serie vez mas menos muy anos dia dias semana"
                               " gente pais hacer tener puede pueden quiere quieren".split())
from . import pais as _pais
_pais.aplicar(globals(), "termometro")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)


def _id_canal(ref, cache):
    """Acepta 'UC…' (ID), '@usuario' o el NOMBRE del canal (13/12, Sin Pelos USA: se configura por nombre y el sistema
    busca el canal en YouTube; así no se depende de adivinar el @). Busca el ID una sola vez y lo recuerda."""
    if re.fullmatch(r"UC[\w-]{22}", ref):
        return ref
    if ref in cache:
        return cache[ref]
    if not ref.startswith(("@", "/", "channel/", "c/", "user/")):
        h = requests.get("https://www.youtube.com/results", params={"search_query": ref, "sp": "EgIQAg=="},
                         headers=noticias.UA, timeout=25, cookies={"CONSENT": "YES+1"}).text
        m = re.search(r'"channelId":"(UC[\w-]{22})"', h)
        if not m:
            raise RuntimeError("no encontré el canal " + ref)
        cache[ref] = m.group(1)
        return cache[ref]
    h = requests.get("https://www.youtube.com/" + ref.lstrip("/"), headers=noticias.UA, timeout=25,
                     cookies={"CONSENT": "YES+1"}).text
    m = re.search(r'"externalId":"(UC[\w-]{22})"', h) or re.search(r'channel_id=(UC[\w-]{22})', h) or re.search(r'"channelId":"(UC[\w-]{22})"', h)
    if not m:
        raise RuntimeError("no encontré el canal " + ref)
    cache[ref] = m.group(1)
    return cache[ref]


def _videos(cid, horas):
    r = requests.get(YT_RSS % cid, headers=noticias.UA, timeout=25)
    r.raise_for_status()
    ns = {"a": "http://www.w3.org/2005/Atom"}
    lim = ahora() - datetime.timedelta(hours=horas)
    out = []
    for e in ET.fromstring(r.content).findall("a:entry", ns):
        t = (e.findtext("a:title", namespaces=ns) or "").strip()
        f = noticias._fecha(e.findtext("a:published", namespaces=ns))
        if t and (not f or f >= lim):
            out.append(t)
    return out


def _tendencias():
    r = requests.get(TRENDS, headers=noticias.UA, timeout=25)
    r.raise_for_status()
    return [i.findtext("title") for i in ET.fromstring(r.content).findall(".//item") if i.findtext("title")][:25]


def palabras(t):
    return [w for w in re.findall(r"[a-z0-9]+", norm(t)) if len(w) > 2 and w not in VACIAS]


def medir(c=None):
    c = c or cfg()
    T = c.get("termometro", {})
    previo = leer_json(ARCHIVO, {})
    cache = previo.get("ids", {})
    res = {"actualizado": iso(), "ids": cache, "afines": [], "opositores": [], "tendencias": [], "estado": {}}
    for lado in ("afines", "opositores"):
        for nombre, ref in T.get(lado, {}).items():
            try:
                vs = _videos(_id_canal(ref, cache), T.get("horas", 36))
                res[lado] += [{"canal": nombre, "titulo": v} for v in vs[:8]]
                res["estado"][nombre] = len(vs)
            except Exception as e:
                res["estado"][nombre] = "ERROR " + str(e)[:80]
    try:
        res["tendencias"] = _tendencias(); res["estado"]["Google Tendencias"] = len(res["tendencias"])
    except Exception as e:
        res["estado"]["Google Tendencias"] = "ERROR " + str(e)[:80]
    # palabras calientes: cuánto se repite cada palabra (los opositores y las búsquedas pesan más)
    cont = collections.Counter()
    for v in res["afines"]:
        cont.update({w: 0.8 for w in set(palabras(v["titulo"]))})
    for v in res["opositores"]:
        cont.update({w: 1.0 for w in set(palabras(v["titulo"]))})
    for t in res["tendencias"]:
        cont.update({w: 1.2 for w in set(palabras(t))})
    res["calientes"] = {w: round(n, 2) for w, n in cont.most_common(80) if n >= 1.5}
    guardar_json(ARCHIVO, res)
    ok = sum(1 for v in res["estado"].values() if isinstance(v, int))
    log("Termómetro: %d de %d fuentes · palabras calientes: %s" % (ok, len(res["estado"]), ", ".join(list(res["calientes"])[:12])))
    return res


def leer():
    t = leer_json(ARCHIVO, {})
    if not t.get("actualizado") or (ahora() - desde_iso(t["actualizado"])).total_seconds() > 12 * 3600:
        return {}
    return t


def calor(texto, t=None):
    """0 a 1: cuánto coincide una noticia con lo que se habla hoy."""
    t = t if t is not None else leer()
    cal = t.get("calientes") or {}
    if not cal:
        return 0.0
    tope = max(cal.values())
    s = sum(cal.get(w, 0) for w in set(palabras(texto)))
    return round(min(1.0, s / (tope * 1.5)), 3)


def para_el_guion(t=None):
    """Bloque de texto para la IA: qué se habla hoy (solo para el ángulo, nunca como fuente de datos)."""
    t = t if t is not None else leer()
    if not t:
        return ""
    lin = ["LO QUE SE ESTÁ HABLANDO HOY (solo para elegir el ángulo y el gancho; NO es fuente de datos, no copies estos títulos):"]
    if t.get("afines"):
        lin.append("- En canales afines: " + " | ".join(v["titulo"][:90] for v in t["afines"][:8]))
    if t.get("opositores"):
        lin.append("- En canales opositores (lo que les preocupa o enoja): " + " | ".join(v["titulo"][:90] for v in t["opositores"][:8]))
    if t.get("tendencias"):
        lin.append("- Búsquedas en tendencia en Google Argentina: " + ", ".join(t["tendencias"][:15]))
    return "\n".join(lin)


if __name__ == "__main__":
    medir()
