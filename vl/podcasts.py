"""
PODCASTS → CLIPS REALES, AUTOMÁTICO
==================================
Los programas más escuchados de EE.UU. (a favor y en contra de Trump) publican cada episodio como podcast, con el audio
abierto para descargar desde su feed RSS. Cada pocas horas el sistema:
  1. mira los feeds de config.json → "podcasts" y toma los episodios nuevos (de las últimas 36 h) que todavía no vio,
  2. escucha un tramo de 20 minutos de cada uno (saltea el arranque, que suele ser publicidad),
  3. lo pasa a texto con marcas de tiempo en el servidor (sin gastar IA),
  4. la IA elige la mejor frase política (nota 7 o más sobre 10), se recorta entera y queda en el catálogo de clips.
Se acredita al programa ("what was said on The Megyn Kelly Show"); a una persona solo si en el audio queda clarísimo.
No se esquiva ningún control: se usa el mismo feed público que usan Apple Podcasts o Spotify.

⚠️ Derechos: los dueños de los programas pueden reclamar. Fragmentos cortos, comentario propio y crédito en pantalla.

Uso:  python -m vl.podcasts            (revisa los feeds y deja clips listos)
"""
import os, re, sys, json, time, random, datetime, subprocess
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
import requests
from .comun import DATOS, cfg, log, slug
from . import radio

VISTOS = os.path.join(DATOS, "podcasts_vistos.json")
UA = {"User-Agent": "LibertyRoast/1.0 (podcast reader)"}


def _vistos():
    try:
        return json.load(open(VISTOS, encoding="utf-8"))
    except Exception:
        return []


def episodios(p, horas=36):
    r = requests.get(p["feed"], headers=UA, timeout=40)
    r.raise_for_status()
    raiz = ET.fromstring(r.content)
    out = []
    for it in raiz.iter("item"):
        enc = it.find("enclosure")
        if enc is None or not enc.get("url"):
            continue
        try:
            fecha = parsedate_to_datetime(it.findtext("pubDate") or "")
        except Exception:
            continue
        if (datetime.datetime.now(datetime.timezone.utc) - fecha).total_seconds() > horas * 3600:
            continue
        out.append({"guid": (it.findtext("guid") or enc.get("url")).strip(), "titulo": (it.findtext("title") or "").strip(),
                    "url": enc.get("url"), "fecha": fecha})
    return out


def _tramo(url, desde, seg, destino):
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-user_agent", "Mozilla/5.0", "-ss", str(desde), "-i", url, "-t", str(seg),
                        "-vn", "-ac", "1", "-ar", "44100", "-b:a", "96k", destino],
                       timeout=seg + 240, capture_output=True, stdin=subprocess.DEVNULL)
    except Exception:
        return False
    return os.path.exists(destino) and radio.duracion(destino) > 120


def revisar(c=None, maximo=None, presupuesto_seg=1800):
    c = c or cfg()
    lista = list(c.get("podcasts") or [])
    if not lista or not os.environ.get("GEMINI_API_KEY"):
        log("Podcasts: no hay feeds configurados o falta GEMINI_API_KEY"); return 0
    maximo = maximo or int(c.get("clips", {}).get("podcasts_por_vuelta", 4))
    vistos, t0, hechos = _vistos(), time.time(), 0
    random.shuffle(lista)
    lista.sort(key=lambda p: p.get("bando") != "opositor")      # alterna: primero algún opositor, después afines
    os.makedirs(radio.TMP, exist_ok=True)
    for p in lista:
        if hechos >= maximo or time.time() - t0 > presupuesto_seg:
            break
        try:
            eps = [e for e in episodios(p) if e["guid"] not in vistos]
        except Exception as e:
            log("Podcast %s: no pude leer el feed (%s)" % (p["nombre"], str(e)[:100])); continue
        if not eps:
            continue
        ep = max(eps, key=lambda e: e["fecha"])
        vistos.append(ep["guid"])
        desde = random.choice([300, 900, 1500])            # se saltea el arranque (publicidad) y se varía el tramo
        ruta = os.path.join(radio.TMP, "%s-pod.mp3" % slug(p["nombre"], 20))
        if not _tramo(ep["url"], desde, 1200, ruta) and not _tramo(ep["url"], 0, 1200, ruta):
            log("Podcast %s: no pude bajar el audio del episodio" % p["nombre"]); continue
        r = {"id": slug(p["nombre"], 20), "radio": p["nombre"], "programa": p["nombre"], "conductor": p.get("conductor", ""),
             "bando": p.get("bando", "afin")}
        log("Podcast %s: escucho \"%s\"" % (p["nombre"], ep["titulo"][:80]))
        if radio.procesar_tramo(r, ruta, 1, c):
            hechos += 1
    json.dump(vistos[-800:], open(VISTOS, "w", encoding="utf-8"), indent=0)
    log("Podcasts: %d clips nuevos" % hechos)
    return hechos


if __name__ == "__main__":
    revisar()
