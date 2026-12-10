# -*- coding: utf-8 -*-
"""
VOZ v2 · UN solo narrador por canal (la gente reconoce la voz: eso fideliza) y dirección de actuación FRASE POR FRASE.
- La IA de voz recibe la ficha del personaje + una "hoja de actuación": párrafo 1 → cómo se dice, párrafo 2 → ...
  (las indicaciones no se leen; el contenido es solo el guion).
- Ritmo de reel: si la toma salió lenta, se acelera sin cambiar el tono (hasta 15 %).
- Subtítulos pegados a la voz: cada bloque se escucha con Whisper y cada palabra toma su tiempo real
  (antes se repartían parejo y quedaban adelantados o atrasados).
"""
import os, re, subprocess
from vl.comun import RAIZ, SALIDA, log, duracion
from . import canal

OBJETIVO_PPS = {"es": 3.05, "en": 3.15}      # palabras por segundo de voz (ritmo de reel)


def hoja_de_actuacion(p, habla):
    en = p["idioma"] == "en"
    L = [("You are the narrator of %s. " if en else "Sos el narrador de %s. ") % p["nombre"], p["direccion_voz"], "",
         ("Read ONLY the script text, paragraph by paragraph, with a clear one-second silence between paragraphs. "
          "These are the delivery notes for each paragraph (do NOT read them aloud):" if en else
          "Leé SOLO el texto del guion, párrafo por párrafo, con un silencio claro de un segundo entre párrafos. "
          "Estas son las indicaciones de actuación de cada párrafo (NO se leen en voz alta):")]
    for i, b in enumerate(habla, 1):
        act = (b.get("actuacion") or "").strip()
        if not act:
            act = {"gancho": "strong, urgent start" if en else "arranque fuerte, urgente, incrédulo",
                   "golpe": "slow down, deadpan, beat before the last word" if en else "bajá el ritmo, sobrador, pausa antes de la última palabra",
                   "cierre": "challenging, half smile" if en else "desafiante, media sonrisa",
                   "dato": "firm, let the number land" if en else "firme, que el número pegue"}.get(b.get("visual"), "")
        primeras = " ".join((b.get("voz") or "").split()[:5])
        L.append(("%d. (\"%s…\"): %s" % (i, primeras, act or ("natural" if en else "natural, canchero"))))
    return "\n".join(L)


def _acelerar(wav, n_palabras, idioma):
    """Si la voz quedó lenta para un reel, la acelera sin cambiar el tono (máx. 15 %)."""
    try:
        d = duracion(wav)
        pps = n_palabras / max(1.0, d - 0.8 * 1.0)
        obj = OBJETIVO_PPS.get(idioma, 3.0)
        if pps < obj * 0.97:
            f = min(1.15, obj / pps)
            tmp = wav + ".rap.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-af", "atempo=%.3f" % f, tmp], check=True)
            os.replace(tmp, wav)
            log("🎙️ Ritmo: %.2f → %.2f palabras/s (x%.2f)" % (pps, pps * f, f))
    except Exception as e:
        log("No pude ajustar el ritmo:", str(e)[:100])


def _tiempos_reales(mp3, texto, d):
    from vl import clips, voz as vv
    try:
        oid = clips.oir_palabras(mp3)
        al = clips.alinear(texto, oid) if oid else []
        if al and len(al) == len(texto.split()):
            return [(w, max(0.0, min(d, x)), max(0.0, min(d, y))) for w, x, y in al]
    except Exception as e:
        log("Alineación de subtítulos no disponible:", str(e)[:100])
    return vv.tiempos_palabras(texto, [], d)


def grabar(g, rid, c, sin_voz=False):
    """Graba el guion. Devuelve (partes [(mp3, inicio)], palabras [{w,a,b,ajena}], tiempos [(inicio, dur)] por bloque, fin)."""
    from vl import voz as vv, producir as vp
    p = canal.persona(c)
    voz_id = ((c.get("fx") or {}).get("voz") or p["voz_tts"])
    t = float((c.get("fx") or {}).get("inicio", 0.05))
    gap = float((c.get("fx") or {}).get("pausa", 0.06))
    habla = [b for b in g["beats"] if b.get("visual") != "clip"]
    partes, palabras, tiempos = [], [], []
    os.makedirs(SALIDA, exist_ok=True)
    cortes = None
    if not sin_voz:
        hoja = hoja_de_actuacion(p, habla)
        original = vv.direccion_para
        vv.direccion_para = lambda _v: hoja           # la dirección del personaje reemplaza a la genérica
        try:
            wav = vv.guion_actuado(habla, voz_id, os.path.join(SALIDA, rid + "-voz.wav"), c)
        finally:
            vv.direccion_para = original
        _acelerar(wav, sum(len(b["voz"].split()) for b in habla), p["idioma"])
        cortes = iter(vv.cortar_en_bloques(wav, habla))
    for i, b in enumerate(g["beats"]):
        if b.get("visual") == "clip":
            mp3, d, pw = vp._parte_clip(b, rid, i, t)
            partes.append((mp3, t))
            palabras += [dict(w, ajena=True) for w in pw]
            tiempos.append((t, d))
            t += d + gap + 0.08
            continue
        mp3 = os.path.join(SALIDA, "%s-b%02d.mp3" % (rid, i))
        if cortes is not None:
            a, z = next(cortes)
            vp.cortar_bloque(wav, a, z, mp3)
            d = duracion(mp3)
            pal = _tiempos_reales(mp3, b["voz"], d)
        else:      # prueba sin internet: silencio del largo aproximado
            d = max(1.0, len(b["voz"].split()) / OBJETIVO_PPS.get(p["idioma"], 3.0))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "%.2f" % d, mp3], check=True)
            pal = vv.tiempos_palabras(b["voz"], [], d)
        partes.append((mp3, t))
        palabras += [{"w": w, "a": round(t + x, 3), "b": round(t + y, 3)} for w, x, y in pal]
        tiempos.append((t, d))
        t += d + gap
    if cortes is not None and os.path.exists(wav):
        os.remove(wav)
    fin = round(t - gap + float((c.get("fx") or {}).get("final", 0.6)), 2)
    return partes, palabras, tiempos, fin, voz_id
