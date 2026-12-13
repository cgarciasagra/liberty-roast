"""
PODCASTS → CLIPS REALES · EPISODIOS COMPLETOS, AUTOMÁTICO
========================================================
Los programas más escuchados de EE.UU. (a favor y en contra de Trump) publican cada episodio como podcast, con el audio
abierto para descargar desde su feed RSS (el mismo que usan Apple Podcasts o Spotify). Cada 6 horas el sistema:
  1. mira los feeds de config.json → "podcasts" y toma los episodios nuevos (últimas 36 h) que todavía no escuchó,
  2. baja el episodio ENTERO y lo escucha de punta a punta, en tramos de 30 minutos,
  3. pasa cada tramo a texto con marcas de tiempo en el servidor (sin gastar IA),
  4. la IA elige la mejor frase de cada tramo y le pone nota; del episodio se quedan las 2 mejores (7 o más sobre 10),
  5. se recortan enteras (sin cortar la idea) y quedan en el catálogo de clips.
El trabajo se reparte entre varios procesos en paralelo (VL_SHARD / VL_SHARDS), así se escucha todo sin demoras.
Se acredita al programa; a una persona solo si en el propio audio queda clarísimo quién habla.

⚠️ Derechos: los dueños de los programas pueden reclamar. Fragmentos cortos, comentario propio y crédito en pantalla.

Uso:  python -m vl.podcasts
"""
import os, sys, json, time, datetime, subprocess
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
import requests
from .comun import RAIZ, DATOS, cfg, log, slug, iso, duracion
from . import radio, clips

UA = {"User-Agent": "LibertyRoast/1.0 (podcast reader)"}
TRAMO = 1800
SHARD, SHARDS = int(os.environ.get("VL_SHARD", 0)), max(1, int(os.environ.get("VL_SHARDS", 1)))
VISTOS = os.path.join(DATOS, "podcasts_vistos_%d.json" % SHARD)


def _vistos():
    try:
        return json.load(open(VISTOS, encoding="utf-8"))
    except Exception:
        return []


FEEDS = os.path.join(DATOS, "podcasts_feeds.json")


def feed(p):
    """La dirección del feed. 13/12 (Sin Pelos USA): un programa se puede configurar por NOMBRE ("buscar": "...") y el
    sistema encuentra su feed en el directorio de Apple Podcasts (el mismo que usan Spotify y las apps), una sola vez."""
    if p.get("feed"):
        return p["feed"]
    q = (p.get("buscar") or p.get("nombre") or "").strip()
    try:
        cache = json.load(open(FEEDS, encoding="utf-8"))
    except Exception:
        cache = {}
    if q in cache:
        return cache[q]
    r = requests.get("https://itunes.apple.com/search", params={"entity": "podcast", "limit": 8, "term": q}, headers=UA, timeout=30)
    r.raise_for_status()
    res = [x for x in r.json().get("results", []) if x.get("feedUrl")]
    from .comun import norm
    exactos = [x for x in res if norm(q) in norm(x.get("collectionName", "")) or norm(x.get("collectionName", "")) in norm(q)]
    if not (exactos or res):
        raise RuntimeError("no encontré el podcast " + q)
    url = (exactos or res)[0]["feedUrl"]
    cache[q] = url
    os.makedirs(DATOS, exist_ok=True)
    json.dump(cache, open(FEEDS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("🎧 Feed encontrado para %s: %s" % (q, (exactos or res)[0].get("collectionName")))
    return url


def episodios(p, horas=36):
    r = requests.get(feed(p), headers=UA, timeout=40)
    r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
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


def _bajar(url, destino):
    """Baja el episodio entero (mono, calidad buena para el reel)."""
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-user_agent", "Mozilla/5.0", "-i", url, "-vn", "-ac", "1",
                        "-ar", "44100", "-b:a", "96k", destino], timeout=40 * 60, capture_output=True, stdin=subprocess.DEVNULL)
    except Exception:
        pass
    return os.path.exists(destino) and duracion(destino) > 300


def _cortar(origen, desde, hasta, destino, br="96k"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", origen, "-ss", "%.2f" % max(0, desde), "-to", "%.2f" % hasta,
                    "-ac", "1", "-b:a", br, destino], check=True, stdin=subprocess.DEVNULL, timeout=600)


def escuchar(p, ep, c, t_limite):
    """Escucha el episodio completo y guarda sus mejores clips. Devuelve cuántos guardó (None si no se pudo escuchar)."""
    base = os.path.join(radio.TMP, slug(p["nombre"], 20))
    os.makedirs(radio.TMP, exist_ok=True)
    full = base + "-full.mp3"
    if not _bajar(ep["url"], full):
        log("Podcast %s: no pude bajar el episodio" % p["nombre"]); return None
    total = duracion(full)
    r = {"id": slug(p["nombre"], 20), "radio": p["nombre"], "programa": p["nombre"], "conductor": p.get("conductor", ""),
         "bando": p.get("bando", "afin")}
    cuando = ep["fecha"].strftime("%B %d, %Y")
    minima = float(c.get("clips", {}).get("nota_minima_radio", 7))
    candidatos, k = [], 0
    log("Podcast %s: escucho entero \"%s\" (%d min)" % (p["nombre"], ep["titulo"][:70], total / 60))
    while k * TRAMO < total and time.time() < t_limite:
        tramo = "%s-t%02d.mp3" % (base, k)
        try:
            _cortar(full, k * TRAMO, min(total, (k + 1) * TRAMO + 45), tramo, "64k")   # 45 s de solape: no se corta una frase en el borde
            segs = radio._transcribir_largo(tramo)
            if len(segs) >= 15:
                elec, prog = radio._elegir(r, segs, cuando, c)
                try:     # full transcript (3 days) + topics of this segment: what each side said about every topic
                    from . import temario
                    temario.guardar_transcripcion(prog if r["radio"] in prog else "%s, %s" % (prog, r["radio"]), r["bando"], "%s-%02d" % (r["id"], k), segs)
                    if isinstance(elec, dict) and (elec.get("temas_del_tramo") or elec.get("humor_del_tramo")):
                        temario.guardar_temas(prog, elec.get("temas_del_tramo") or [], humor=elec.get("humor_del_tramo"))
                except Exception as e:
                    log("  tramo %d: transcript not saved (%s)" % (k + 1, str(e)[:100]))
                for f in radio._fragmentos(elec, minima):     # TODOS los buenos del tramo, no solo el mejor
                    candidatos.append((float(f["nota"]), k, f, segs, prog))
                    log("  tramo %d: candidato nota %s · %s" % (k + 1, f.get("nota"), f.get("tema", "")))
        except Exception as e:
            log("  tramo %d: falló (%s)" % (k + 1, str(e)[:150]))
        finally:
            if os.path.exists(tramo):
                os.remove(tramo)
        k += 1
    guardados, tomados = 0, []
    # del episodio se guardan los MEJORES (hasta clips.por_episodio, 4 por defecto; antes 2 y el 3º se perdía aunque fuera
    # casi igual de bueno). Todos entran al ranking general con los de los demás programas: se usa siempre el mejor.
    for j, (nota, k, elec, segs, prog) in enumerate(sorted(candidatos, key=lambda x: -x[0])):
        if guardados >= int(c.get("clips", {}).get("por_episodio", 4)):
            break
        a, b = float(elec["inicio"]), float(elec["fin"])
        fin_frase = [f for s, f, _ in segs if s <= b <= f + 0.5]
        if fin_frase:
            b = max(b, fin_frase[0])
        if not (5 <= b - a <= 65):
            continue
        ab = (k * TRAMO + a, k * TRAMO + b)               # los tramos se solapan 45 s: no guardar dos veces lo mismo
        if any(ab[0] < y and ab[1] > x for x, y in tomados):
            continue
        tomados.append(ab)
        cid = "clip-%s-%s-%d-%d" % (r["id"], ep["fecha"].strftime("%Y%m%d"), k, j)
        mp3 = os.path.join(clips.AUTO, cid + ".mp3")
        os.makedirs(clips.AUTO, exist_ok=True)
        _cortar(full, k * TRAMO + a - 0.25, k * TRAMO + b + 0.5, mp3)
        texto = " ".join(t for s, f, t in segs if f > a and s < b) or elec.get("texto", "")
        try:
            texto = clips.transcribir(mp3, c) or texto
        except Exception:
            pass
        canal = prog if r["radio"] in prog else "%s, %s" % (prog, r["radio"])
        clips.guardar_ficha(cid, dict(radio.datos_clip(mp3, texto, elec, r), **{"archivo": os.path.relpath(mp3, RAIZ), "quien": (elec.get("quien") or "").strip(), "canal": canal,
                                  "bando": r["bando"], "titulo": "%s · %s" % (canal, ep["titulo"][:90]), "url": "", "texto": texto,
                                  "tema": elec.get("tema", ""), "nota": nota, "dur": round(duracion(mp3), 1), "fecha": iso(),
                                  "emitido": iso(ep["fecha"].astimezone(datetime.timezone(datetime.timedelta(hours=-3)))),
                                  "licencia": "podcast · fragmento con comentario",
                                  # the conversation around the clip: the script understands the argument
                                  "contexto_antes": " ".join(t for s, f, t in segs if s >= a - 480 and f <= a + 0.5)[-4500:],
                                  "contexto_despues": " ".join(t for s, f, t in segs if b - 0.5 <= s <= b + 300)[:3000]}))
        radio._subir("Clip de podcast: " + canal)
        guardados += 1
        log("Clip listo (nota %s): %s → \"%s\"" % (nota, canal, texto[:100]))
    os.remove(full)
    return guardados


def revisar(c=None):
    c = c or cfg()
    lista = [p for i, p in enumerate(c.get("podcasts") or []) if i % SHARDS == SHARD and p.get("activo", True) is not False]
    if not lista or not os.environ.get("GEMINI_API_KEY"):
        log("Podcasts: nada para escuchar en este proceso (o falta GEMINI_API_KEY)"); return 0
    t_limite = time.time() + int(os.environ.get("VL_MINUTOS", 100)) * 60
    vistos, total = _vistos(), 0
    pendientes = []
    for p in lista:
        try:
            pendientes += [(p, e) for e in episodios(p) if e["guid"] not in vistos]
        except Exception as e:
            log("Podcast %s: no pude leer el feed (%s)" % (p["nombre"], str(e)[:100]))
    pendientes.sort(key=lambda x: x[1]["fecha"])          # del más viejo al más nuevo: no se acumulan atrasos
    for p, ep in pendientes:
        if time.time() > t_limite - 15 * 60:
            log("Podcasts: se acabó el tiempo de esta vuelta; el resto sigue en la próxima"); break
        n = escuchar(p, ep, c, t_limite)
        if n is not None:
            vistos.append(ep["guid"])
            total += n
            json.dump(vistos[-800:], open(VISTOS, "w", encoding="utf-8"), indent=0)
    log("Podcasts (proceso %d de %d): %d clips nuevos" % (SHARD + 1, SHARDS, total))
    return total


if __name__ == "__main__":
    revisar()
