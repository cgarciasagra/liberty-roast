# -*- coding: utf-8 -*-
"""
REBATIR · a lo que tira el rival se le contesta con hechos buscados en la web, con fuente y fecha
================================================================================================
12/12 (dueño): "ante chicanas de ellos contestar con datos, por ejemplo lo de Libra: que busque cómo salió la causa
judicial y que la rebata".

1. Toma lo más fuerte que dijo el rival en los últimos días: las chicanas de la biblioteca con bando "opositor" y los
   dichos de la hemeroteca (fx/biblioteca.py), de la radio, la tele y YouTube.
2. Para cada una, la IA arma búsquedas y el sistema trae las notas de GOOGLE NOTICIAS (gratis, sin cupo) sobre en qué
   quedó de verdad: causas judiciales (archivo, sobreseimiento, imputación, fallo), datos oficiales (INDEC, BCRA,
   Economía), lo que dijo la Justicia. La IA saca los hechos SOLO de esas notas y cada hecho queda atado a su nota (medio,
   fecha y enlace). Un hecho sin nota que lo respalde se tira.
3. Si los hechos le dan la razón al rival, NO se fuerza nada: se marca "cierto" y no se usa para rebatir.
4. El guionista recibe las respuestas como material (para_el_guion) y el verificador acepta esos hechos (corpus),
   porque vienen con fuente. Se guardan en datos/biblioteca/respuestas/.

Uso:  python -m fx.rebatir          (busca respuestas para lo nuevo del rival; corre con el radar)
      python -m fx.rebatir estado   (cuántas hay)
"""
import os, re, sys, json, glob, datetime
import requests
from vl.comun import DATOS, cfg, log, iso, ahora, desde_iso, leer_json, guardar_json, norm, slug
from . import ia

CARPETA = os.path.join(DATOS, "biblioteca", "respuestas")
POR_CORRIDA = int(os.environ.get("VL_REBATIR", "4"))
DIAS = 14
SEG = int(os.environ.get("VL_REBATIR_SEG", "240"))   # tope de tiempo por corrida: nunca frena la publicación


def _clave(x):
    return slug("%s-%s-%s" % (x.get("autor") or x.get("quien") or "", x.get("fecha") or "", (x.get("texto") or "")[:60]), 90)


def pendientes(tope=None):
    """Lo del rival de los últimos días que todavía no tiene respuesta buscada, de lo más fuerte a lo más débil."""
    from . import biblioteca
    hoy = ahora().date()
    items = []
    for x in biblioteca.chicanas():
        if x.get("bando") == "opositor":
            items.append(dict(x, _origen="chicana"))
    try:
        for x in biblioteca.dichos():
            if x.get("bando", "opositor") != "opositor":
                continue
            items.append(dict(x, autor=x.get("autor") or x.get("quien", ""), _origen="dicho"))
    except Exception:
        pass
    out = []
    for x in items:
        try:
            f = datetime.date.fromisoformat(str(x.get("fecha", ""))[:10])
        except Exception:
            continue
        if (hoy - f).days > DIAS or len((x.get("texto") or "").split()) < 6:
            continue
        if os.path.exists(os.path.join(CARPETA, _clave(x) + ".json")):
            continue
        out.append(x)
    out.sort(key=lambda x: (float(x.get("fuerza") or 5), str(x.get("fecha", ""))), reverse=True)
    return out[:tope] if tope else out


BUSQUEDAS = """Sos el chequeador de datos de un canal político argentino afín al gobierno de Javier Milei. Hoy es %(hoy)s.
Un opositor dijo esto al aire:
«%(texto)s»
Quién: %(autor)s · Dónde: %(fuente)s · Cuándo: %(fecha)s · Contexto: %(contexto)s

Escribí 3 búsquedas cortas para Google Noticias (de 2 a 6 palabras, en castellano) que traigan EN QUÉ QUEDÓ de verdad lo
que afirma o insinúa: si es una causa judicial, cómo sigue o cómo terminó (archivo, sobreseimiento, imputación, fallo);
si es un número, el dato oficial más reciente (INDEC, BCRA, Economía); si es una acusación, qué dijo la Justicia.
Devolvé SOLO JSON: {"busquedas": ["...", "...", "..."]}"""

PROMPT = """Sos el chequeador de datos de un canal político argentino afín al gobierno de Javier Milei. Hoy es %(hoy)s.
Un opositor dijo esto al aire:
«%(texto)s»
Quién: %(autor)s · Dónde: %(fuente)s · Cuándo: %(fecha)s

Estas son las NOTAS que encontramos en Google Noticias (numeradas). Usá SOLO lo que dicen estas notas: nada de memoria,
nada inventado. Cada hecho tiene que decir de qué nota sale. Si las notas le dan la razón al opositor, decilo (veredicto
"cierto"): no fuerces una respuesta. Si no alcanzan para contestar, veredicto "sin_datos".

NOTAS:
%(notas)s

Devolvé SOLO JSON:
{"tema": "<2 a 5 palabras>",
 "veredicto": "<rebatible | discutido | cierto | sin_datos>",
 "hechos": [{"hecho": "<una oración con fecha y números exactos, tal como lo dice la nota>", "nota": <número de la nota>}],
 "respuesta": "<cómo darlo vuelta en 1 o 2 frases cortas, con ironía, usando SOLO esos hechos>",
 "cuidado": "<lo que NO se puede afirmar con estas notas (para no mentir ni exponerse a una denuncia)>"}"""


def _noticias(q, n=6):
    """Google Noticias (RSS público y gratis, el mismo que usa el radar)."""
    import xml.etree.ElementTree as ET
    r = requests.get("https://news.google.com/rss/search", params={"q": q, "hl": "es-419", "gl": "AR", "ceid": "AR:es-419"},
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
        src = it.find("source")
        titulo = it.findtext("title") or ""
        medio = (src.text if src is not None else "") or (titulo.rsplit(" - ", 1)[-1] if " - " in titulo else "")
        out.append({"titulo": titulo, "medio": medio.strip(), "fecha": (it.findtext("pubDate") or "")[:16],
                    "link": it.findtext("link") or "",
                    "resumen": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", it.findtext("description") or "")).strip()[:300]})
        if len(out) >= n:
            break
    return out


def _datos(x):
    return {"hoy": ahora().strftime("%d/%m/%Y"), "texto": (x.get("texto") or "")[:500],
            "autor": x.get("autor") or "no identificado", "fuente": x.get("fuente") or "-",
            "fecha": x.get("fecha") or "-", "contexto": (x.get("contexto") or x.get("tema") or x.get("dato") or "-")[:200]}


def _buscar(c, x):
    """1) la IA arma las búsquedas · 2) Google Noticias trae las notas · 3) la IA saca los hechos SOLO de esas notas.
    Devuelve (json, notas_citadas, modelo)."""
    d = _datos(x)
    q, _ = ia.llamar(c, [{"text": BUSQUEDAS % d}], tipo="rapido", temperatura=0.2, timeout=60)
    notas, vistos = [], set()
    for b in (q.get("busquedas") or [])[:3]:
        try:
            for n in _noticias(str(b)):
                k = norm(n["titulo"])[:80]
                if k not in vistos:
                    vistos.add(k); notas.append(n)
        except Exception as e:
            log("Rebatir: Google Noticias falló con '%s': %s" % (b, str(e)[:80]))
    if not notas:
        return {"veredicto": "sin_datos", "hechos": []}, [], ""
    notas = notas[:14]
    d["notas"] = "\n".join("[%d] %s · %s · %s\n    %s" % (i, n["titulo"], n["medio"], n["fecha"], n["resumen"]) for i, n in enumerate(notas))
    j, modelo = ia.llamar(c, [{"text": PROMPT % d}], tipo="texto", temperatura=0.2, timeout=90)
    hechos = []
    for h in j.get("hechos") or []:
        try:
            n = notas[int(h.get("nota"))]
        except Exception:
            continue                      # un hecho sin nota que lo respalde no entra
        if len(str(h.get("hecho", ""))) > 15:
            hechos.append({"hecho": h["hecho"], "fuente": n["medio"], "fecha": n["fecha"], "url": n["link"], "titular": n["titulo"]})
    j["hechos"] = hechos
    return j, [{"titulo": n["titulo"], "medio": n["medio"], "url": n["link"]} for n in notas], modelo


def buscar_tanda(c=None, n=None):
    c = c or cfg()
    os.makedirs(CARPETA, exist_ok=True)
    hechas = 0
    import time
    t0 = time.time()
    for x in pendientes(n or POR_CORRIDA):
        if time.time() - t0 > SEG:
            log("Rebatir: se terminó el tiempo de esta corrida (sigue en la próxima)"); break
        try:
            j, notas, modelo = _buscar(c, x)
        except RuntimeError as e:
            log("Rebatir: sin respuesta de la IA (%s)" % str(e)[:300]); break
        hechos = j.get("hechos") or []
        ver = str(j.get("veredicto") or "sin_datos").lower()
        if len({h["fuente"] for h in hechos if h.get("fuente")}) < 2 and ver in ("rebatible", "discutido"):
            ver = "discutido" if hechos else "sin_datos"     # con un solo medio, se usa con más cuidado
        if not hechos:
            ver = "sin_datos"
        guardar_json(os.path.join(CARPETA, _clave(x) + ".json"), {
            "rival": {"texto": x.get("texto", ""), "autor": x.get("autor", ""), "fuente": x.get("fuente", ""),
                      "fecha": x.get("fecha", ""), "origen": x.get("_origen", "")},
            "tema": j.get("tema", ""), "veredicto": ver, "hechos": hechos[:5], "respuesta": j.get("respuesta", ""),
            "cuidado": j.get("cuidado", ""), "notas": notas, "modelo": modelo, "buscada": iso()})
        hechas += 1
        log("🔎 Rebatir [%s] %s — %s" % (ver, (x.get("autor") or "?")[:30], (x.get("texto") or "")[:90]))
        for h in hechos[:3]:
            log("     · %s (%s)" % (h["hecho"][:160], h["fuente"]))
    return hechas


def todas(dias=21):
    out = []
    for f in glob.glob(os.path.join(CARPETA, "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        try:
            if (ahora() - desde_iso(d["buscada"])).days > dias:
                continue
        except Exception:
            continue
        out.append(d)
    return out


def para_el_guion(tema="", tope=5):
    """(bloque para el pedido a la IA, lista de hechos para el verificador)."""
    rs = [d for d in todas() if d.get("veredicto") in ("rebatible", "discutido") and d.get("hechos")]
    if not rs:
        return "", []
    tt = set(re.findall(r"[a-z]{5,}", norm(tema)))
    rs.sort(key=lambda d: (len(tt & set(re.findall(r"[a-z]{5,}", norm(d["rival"]["texto"] + " " + d.get("tema", ""))))),
                           d.get("buscada", "")), reverse=True)
    rs = rs[:tope]
    L = ["RESPUESTAS VERIFICADAS A LO QUE DICE EL RIVAL (hechos buscados en la web, con fuente y fecha; podés usarlos tal cual. "
         "Si el reel toca alguno de estos temas, la chicana del rival se contesta con ESTOS hechos y con ironía. Nunca afirmes "
         "más de lo que dicen: respetá 'cuidado'):"]
    corpus = []
    for d in rs:
        r = d["rival"]
        L.append('- Rival: "%s" — %s (%s, %s)' % (r["texto"][:220], r.get("autor", ""), r.get("fuente", ""), r.get("fecha", "")))
        for h in d["hechos"]:
            L.append("    · %s (%s, %s)" % (h.get("hecho", ""), h.get("fuente", ""), h.get("fecha", "")))
            corpus.append(str(h.get("hecho", "")))
        if d.get("respuesta"):
            L.append("    cómo darlo vuelta: " + d["respuesta"])
        if d.get("cuidado"):
            L.append("    cuidado: " + d["cuidado"])
    return "\n".join(L), corpus

def fuentes_de(g, minimo=0.6):
    """Qué respuestas verificadas usó un guion, con su respaldo (para que el dueño lo revise en el aviso en 5 segundos).
    Un hecho cuenta como usado si sus cifras aparecen en el guion, o si el guion repite la mayoría de sus palabras clave."""
    texto = norm(" ".join([str(b.get(k) or "") for b in (g.get("beats") or []) for k in ("voz", "pantalla")] +
                          [str(x) for x in (g.get("datos_usados") or [])]))
    if not texto:
        return []
    cifras_guion = set(re.findall(r"\d+(?:[.,]\d+)?", texto))
    out = []
    for d in todas():
        if d.get("veredicto") not in ("rebatible", "discutido"):
            continue
        for h in d.get("hechos") or []:
            nh = norm(h.get("hecho", ""))
            cifras = {c for c in re.findall(r"\d+(?:[.,]\d+)?", nh) if not re.match(r"^(19|20)\d\d$", c) and len(c) > 1}
            claves = set(re.findall(r"[a-z]{6,}", nh))
            usado = (cifras and cifras <= cifras_guion) or (claves and len([w for w in claves if w in texto]) >= minimo * len(claves))
            if usado:
                out.append({"rival": d["rival"].get("texto", "")[:160], "autor": d["rival"].get("autor", ""), "hecho": h.get("hecho", ""),
                            "fuente": h.get("fuente", ""), "titular": h.get("titular", ""), "url": h.get("url", ""),
                            "veredicto": d.get("veredicto")})
    return out



def estado():
    t = todas(dias=3650)
    from collections import Counter
    return {"respuestas": len(t), "por_veredicto": dict(Counter(d.get("veredicto") for d in t)), "pendientes": len(pendientes())}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "estado":
        print(json.dumps(estado(), ensure_ascii=False, indent=1))
    else:
        log("Rebatir: %d respuestas nuevas buscadas" % buscar_tanda())
