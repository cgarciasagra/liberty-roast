# -*- coding: utf-8 -*-
"""
RADAR DE NOTICIAS · recorre los diarios digitales varias veces por día
=====================================================================
- Lee Google Noticias (que junta TODOS los diarios argentinos) con varias búsquedas, y además
  los feeds RSS directos de Infobae, La Nación, Clarín, Perfil, Ámbito, El Cronista, La Gaceta y Página 12.
- Une las notas que hablan de lo mismo (aunque las publiquen diarios distintos): cuantos más diarios
  cubren un tema, más "caliente" está.
- Le pone puntaje a cada tema: frescura + cuántos diarios lo cubren + qué tan polémico es + lo que el
  sistema aprendió que rinde (economía, kirchnerismo, gremios, etc.).
- Guarda las candidatas en datos/noticias.json. Nunca copia el texto de las notas: solo título, bajada corta y link.
Uso:  python -m vl.noticias
"""
import re, html, hashlib, datetime, email.utils, urllib.parse
import xml.etree.ElementTree as ET
import requests
from .comun import NOTICIAS, cfg, leer_json, guardar_json, ahora, iso, desde_iso, norm, log

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
      "Accept-Language": "es-AR,es;q=0.9"}
GNEWS = "https://news.google.com/rss/search?q=%s+when:1d&hl=es-419&gl=AR&ceid=AR:es-419"

# palabras que suelen generar debate (más comentarios = más alcance)
POLEMICAS = ["kirchner", "cristina", "kicillof", "cgt", "paro", "peronis", "motosierra", "despid", "subsidio", "planes",
             "inflacion", "superavit", "riesgo pais", "record", "baja", "cae", "derrumbe", "escandalo", "denuncia",
             "casta", "privatiz", "dnu", "veto", "corrupcion", "grabois", "massa", "la campora", "piquete", "marcha"]
VACIAS = set("de la el los las un una y o a en por para con sin del al que se su sus es lo como mas más pero ya tras ante "
             "sobre entre hasta desde este esta esto fue son ser hay muy le les nos".split())
from . import pais as _pais
_pais.aplicar(globals(), "noticias")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)


def _limpiar(t):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    return re.sub(r"\s+", " ", t).strip()


def _fecha(txt):
    if not txt:
        return None
    try:
        d = email.utils.parsedate_to_datetime(txt)
    except Exception:
        try:
            d = datetime.datetime.fromisoformat(txt.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d


def _parsear(xml_bytes, fuente_defecto):
    """RSS 2.0 o Atom → lista de notas."""
    out = []
    try:
        raiz = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return out
    ns = {"a": "http://www.w3.org/2005/Atom"}
    items = raiz.findall(".//item") or raiz.findall(".//a:entry", ns)
    for it in items:
        g = lambda tag: (it.findtext(tag) or it.findtext("a:" + tag, namespaces=ns) or "")
        titulo = _limpiar(g("title"))
        link = g("link")
        if not link:
            l = it.find("a:link", ns)
            link = l.get("href") if l is not None else ""
        fuente = _limpiar(it.findtext("source") or "") or fuente_defecto
        # Google Noticias pone " - Diario" al final del título
        if fuente_defecto == "Google Noticias" and " - " in titulo:
            titulo, f2 = titulo.rsplit(" - ", 1)
            fuente = fuente if fuente != "Google Noticias" else f2
        resumen = _limpiar(g("description") or g("summary"))
        if fuente_defecto == "Google Noticias":
            resumen = ""   # en Google Noticias la bajada es una lista de links, no sirve
        fecha = _fecha(g("pubDate") or g("published") or g("updated"))
        # títulos genéricos de coberturas en vivo ("Here's the latest.", "Últimas noticias") no dicen nada: se descartan
        if re.match(r"^(here.s the latest|the latest|live updates?|latest news|what to know|[uú]ltimas noticias|en vivo|minuto a minuto|lo [uú]ltimo)\W*$", titulo.strip(), re.I):
            continue
        if titulo and len(titulo) > 15:
            out.append({"titulo": titulo, "resumen": resumen[:400], "fuente": fuente.strip(), "link": link.strip(), "fecha": fecha})
    return out


def _bajar(url, fuente):
    r = requests.get(url, headers=UA, timeout=25)
    r.raise_for_status()
    return _parsear(r.content, fuente)


def _palabras(t):
    return {w for w in re.findall(r"[a-z0-9]+", norm(t)) if len(w) > 2 and w not in VACIAS}


def _parecidas(a, b):
    pa, pb = _palabras(a), _palabras(b)
    if not pa or not pb:
        return False
    return len(pa & pb) / min(len(pa), len(pb)) >= 0.5


def tema_de(texto, c):
    t = " " + norm(texto) + " "
    mejor, n = "politica", 0
    for tema, claves in c["temas"].items():
        k = sum(1 for p in claves if norm(p) in t)
        if k > n:
            mejor, n = tema, k
    return mejor


def _relevante(texto, c):
    t = " " + norm(texto) + " "
    return any(norm(p) in t for claves in c["temas"].values() for p in claves)


def recolectar(c=None, solo_probar=False):
    """Baja todas las fuentes. Devuelve (notas, estado_de_cada_fuente)."""
    c = c or cfg()
    N = c["noticias"]
    notas, estado = [], {}
    for q in N["busquedas_google_news"]:
        url = GNEWS % urllib.parse.quote(q)
        try:
            n = _bajar(url, "Google Noticias")
            notas += n; estado["Google: " + q] = len(n)
        except Exception as e:
            estado["Google: " + q] = "ERROR " + str(e)[:80]
        if solo_probar:
            break
    for nombre, url in N.get("feeds_directos", {}).items():
        try:
            n = _bajar(url, nombre)
            notas += n; estado[nombre] = len(n)
        except Exception as e:
            estado[nombre] = "ERROR " + str(e)[:80]
    return notas, estado


GRANDES = ["Infobae", "La Nación", "LA NACION", "Clarín", "Perfil", "Ámbito", "El Cronista", "TN", "Todo Noticias", "La Gaceta",
           "Página 12", "Página|12", "La Derecha Diario", "Noticias Argentinas", "Télam", "Chequeado", "El Destape", "Infocielo", "MDZ", "Los Andes", "La Voz"]


def _peso_medio(f):
    f2 = norm(f)
    for i, g in enumerate(GRANDES):
        if norm(g) in f2:
            return len(GRANDES) - i
    return 0


def agrupar(notas, c, aprendido=None, termo=None):
    """Une las notas del mismo tema y les pone puntaje."""
    lim = ahora() - datetime.timedelta(hours=c["noticias"]["horas_maximas"])
    grupos = []
    for n in sorted(notas, key=lambda x: x["fecha"] or lim, reverse=True):
        if n["fecha"] and n["fecha"] < lim:
            continue
        if not _relevante(n["titulo"] + " " + n["resumen"], c):
            continue
        for g in grupos:
            if _parecidas(g["titulo"], n["titulo"]):
                g["_notas"].append((n["fuente"], n["fecha"]))
                if n["fuente"] not in g["fuentes"]:
                    g["fuentes"].append(n["fuente"])
                    g["otros_titulos"].append(n["titulo"])
                    if _peso_medio(n["fuente"]) > _peso_medio(g["fuente"]):   # la fuente que se muestra: el diario más conocido
                        g.update({"fuente": n["fuente"], "link": n["link"]})
                if not g["resumen"] and n["resumen"]:
                    g["resumen"] = n["resumen"]
                break
        else:
            grupos.append({"titulo": n["titulo"], "resumen": n["resumen"], "fuente": n["fuente"], "link": n["link"],
                           "fecha": (n["fecha"] or ahora()).astimezone(ahora().tzinfo).isoformat(timespec="seconds"),
                           "fuentes": [n["fuente"]], "otros_titulos": [], "_notas": [(n["fuente"], n["fecha"])]})
    hace3 = ahora() - datetime.timedelta(hours=3)
    for g in grupos:
        # 13/12 (noticia bomba, vl/bomba.py): cuándo salió la PRIMERA nota del tema y cuántos medios distintos lo
        # publicaron en las últimas 3 horas. Un tema nuevo que muchos medios cubren a la vez es lo que explota.
        ns = g.pop("_notas", [])
        fs = [f for _, f in ns if f]
        g["primera"] = min(fs).astimezone(ahora().tzinfo).isoformat(timespec="seconds") if fs else g["fecha"]
        g["medios_3h"] = len({norm(fu) for fu, f in ns if f and f >= hace3})
        g["fuentes"].sort(key=lambda f: -_peso_medio(f))
        txt = g["titulo"] + " " + g["resumen"] + " " + " ".join(g["otros_titulos"])
        g["id"] = hashlib.sha1(norm(g["titulo"]).encode()).hexdigest()[:10]
        g["tema"] = tema_de(txt, c)
        horas = max(0.0, (ahora() - desde_iso(g["fecha"])).total_seconds() / 3600)
        frescura = max(0.0, 1 - horas / c["noticias"]["horas_maximas"])
        cobertura = min(1.0, (len(g["fuentes"]) - 1) / 4)
        polemica = min(1.0, sum(1 for p in POLEMICAS if p in norm(txt)) / 3)
        tema_w = (aprendido or {}).get(g["tema"], 0.5)
        from . import termometro
        g["calor"] = termometro.calor(txt, termo if termo is not None else {})
        try:   # temas que rinden / indignan en otros canales (estudio de mercado)
            from . import estudio
            g["calor"] = round(min(1.0, g["calor"] + 0.6 * estudio.calor(txt)), 3)
        except Exception:
            pass
        try:   # 11/12 (dueño): lo que indigna o gusta a NUESTRO público en los comentarios (vl/pulso.py) también suma
            from . import pulso
            g["calor"] = round(min(1.0, g["calor"] + 0.6 * pulso.calor(txt)), 3)
        except Exception:
            pass
        g["puntaje"] = round(0.28 * frescura + 0.24 * cobertura + 0.16 * polemica + 0.12 * tema_w + 0.20 * g["calor"], 4)
        # una nota que solo publicó un medio partidario es más riesgosa (puede no estar confirmada): baja un poco
        if len(g["fuentes"]) == 1 and g["fuentes"][0] in c["noticias"].get("medios_partidarios", []):
            g["puntaje"] = round(g["puntaje"] * 0.8, 4)
        g["otros_titulos"] = g["otros_titulos"][:4]
    return sorted(grupos, key=lambda g: -g["puntaje"])


def tasas_por_tema(est):
    """Lo que aprendió el sistema: tasa de éxito de cada tema (0-1)."""
    b = est.get("brazos", {}).get("tema", {})
    return {k: (v["ok"] + 1) / (v["ok"] + v["mal"] + 2) for k, v in b.items()}


def candidatas(est, cuantas=None):
    """Las mejores noticias todavía no usadas."""
    c = cfg()
    datos = leer_json(NOTICIAS, {"items": []})
    usadas = set(est.get("usadas", []))
    usados_titulos = [r.get("noticia", {}).get("titulo", "") for r in est["reels"].values()][-60:]
    out = []
    for g in datos["items"]:
        if g["id"] in usadas or any(_parecidas(g["titulo"], t) for t in usados_titulos if t):
            continue
        out.append(g)
    return out[: (cuantas or c["noticias"]["candidatas_para_la_ia"])]


def main():
    from .comun import leer_estado
    c, est = cfg(), leer_estado()
    from . import termometro
    try:
        termo = termometro.medir(c)
    except Exception as e:
        log("Termómetro no disponible:", e); termo = {}
    notas, estado = recolectar(c)
    grupos = agrupar(notas, c, tasas_por_tema(est), termo)
    ok = sum(1 for v in estado.values() if isinstance(v, int) and v > 0)
    log("Fuentes que respondieron: %d de %d · notas: %d · temas agrupados: %d" % (ok, len(estado), len(notas), len(grupos)))
    for k, v in estado.items():
        if not isinstance(v, int):
            log("  ✗", k, v)
    if not grupos:
        anteriores = leer_json(NOTICIAS, {"items": []})
        log("No encontré noticias nuevas: conservo las anteriores (%d)" % len(anteriores["items"]))
        return anteriores["items"]
    guardar_json(NOTICIAS, {"actualizado": iso(), "fuentes": estado, "items": grupos[:80]})
    for g in grupos[:5]:
        log("  %.2f · %s · calor %.2f · %s (%d diarios)" % (g["puntaje"], g["tema"], g.get("calor", 0), g["titulo"][:90], len(g["fuentes"])))
    return grupos


if __name__ == "__main__":
    main()
