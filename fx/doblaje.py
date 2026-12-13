"""
DOBLAJE DE CLIPS EN OTRO IDIOMA (13/12, dueño, para Sin Pelos USA)
==================================================================
Cuando un clip está en otro idioma que el canal (Trump en inglés en un canal en español), se dobla como en los
noticieros: la voz ORIGINAL queda sonando muy bajo de fondo (se nota que es él y que es real) y ENCIMA, más fuerte, va
la traducción con una voz DISTINTA a la del locutor del canal (para que se entienda que no es el canal hablando, sino
lo que dijo él). Nunca se imita la voz de la persona: sería una voz falsa de alguien real (las redes lo castigan).

  1. se detecta el idioma del clip por sus palabras;
  2. una IA traduce fiel y natural; una SEGUNDA IA revisa que no cambie el sentido (si lo cambia, se corrige o no se dobla);
  3. se graba la traducción con la voz de doblaje (config.json → fx.doblaje.voz; por defecto una distinta a la del canal);
  4. se mezcla: original a ~-20 dB de fondo, doblaje arriba, arrancando medio segundo después (se lo escucha a él primero).

Si algo falla, el clip va con su audio original y subtítulos (nunca se cae el reel por el doblaje).
"""
import os, re, subprocess
from vl.comun import SALIDA, log, duracion

EN = {"the", "and", "is", "you", "that", "we", "they", "to", "of", "it", "this", "have", "not", "are", "was", "what",
      "will", "be", "he", "she", "our", "their", "with", "for", "people", "very", "going", "i'm", "don't"}
ES = {"el", "la", "que", "de", "y", "los", "las", "es", "no", "un", "una", "por", "con", "para", "se", "lo", "pero",
      "muy", "está", "están", "como", "más", "del", "al", "nos", "ellos"}

VOCES_DOBLAJE = ["Charon", "Orus", "Iapetus", "Algenib"]     # voces de Gemini graves y claras, de noticiero
RETRASO_S = 0.5
VOLUMEN_ORIGINAL = 0.10    # ≈ -20 dB: se oye que está hablando, pero no compite con la traducción


def idioma_de(texto):
    w = re.findall(r"[a-záéíóúñ']+", (texto or "").lower())
    en, es = sum(1 for x in w if x in EN), sum(1 for x in w if x in ES)
    if en >= 3 and en > es * 1.5:
        return "en"
    if es >= 3 and es > en * 1.5:
        return "es"
    return None


def hace_falta(c, idioma_canal, texto):
    if not ((c.get("fx") or {}).get("doblaje") or {}).get("activo", False):
        return False
    i = idioma_de(texto)
    return bool(i) and i != idioma_canal


def traducir(c, texto, idioma_canal, quien=""):
    """Traducción fiel + revisión de una segunda IA. Devuelve el texto traducido o None."""
    from . import ia
    destino = {"es": "español neutro latinoamericano", "en": "English"}.get(idioma_canal, idioma_canal)
    try:
        r = ia.json_(c, "Traducí al %s esta frase dicha por %s, para doblarla en un video. Tiene que ser FIEL (mismo "
                        "sentido, mismas cifras, mismo tono, sin suavizar ni exagerar) y sonar natural dicha en voz alta; "
                        "largo parecido al original. Devolvé {\"traduccion\": \"...\"}.\n\nFRASE: %s"
                     % (destino, quien or "la persona del clip", texto), tipo="rapido", temperatura=0.2)
        r = r[0] if isinstance(r, tuple) else r
        tr = (r or {}).get("traduccion", "").strip()
        if not tr:
            return None
        v = ia.json_(c, "Sos el revisor de traducciones de un canal de noticias. ¿Esta traducción es FIEL al original "
                        "(no cambia el sentido, no agrega ni saca nada importante, mismas cifras)? Si tiene un error, "
                        "corregila. Devolvé {\"fiel\": true|false, \"corregida\": \"...\"}.\n\nORIGINAL: %s\n\nTRADUCCIÓN: %s"
                     % (texto, tr), tipo="rapido", temperatura=0.0)
        v = v[0] if isinstance(v, tuple) else v
        if isinstance(v, dict) and v.get("fiel") is False:
            tr = (v.get("corregida") or "").strip()
            log("🌐 Traducción corregida por el revisor")
        return tr or None
    except Exception as e:
        log("🌐 Traducción no disponible:", str(e)[:120])
        return None


def voz_doblaje(c, voz_canal):
    v = ((c.get("fx") or {}).get("doblaje") or {}).get("voz")
    if v and v != voz_canal:
        return v
    return next(x for x in VOCES_DOBLAJE if x != voz_canal)


def doblar(c, mp3, texto, idioma_canal, voz_canal, rid, i, quien=""):
    """Reemplaza el audio del clip por la mezcla (original bajo + doblaje arriba). Devuelve (duración, texto, wav_doblaje)
    o None si no se pudo (el clip queda como estaba)."""
    from vl import voz as vv
    tr = traducir(c, texto, idioma_canal, quien)
    if not tr:
        return None
    voz = voz_doblaje(c, voz_canal)
    wav = os.path.join(SALIDA, "%s-b%02d-doblaje.wav" % (rid, i))
    original = vv.direccion_para
    vv.direccion_para = lambda _v: ("Doblaje de noticiero: traducción en off, voz clara y firme, ritmo ágil, sin actuar "
                                    "ni imitar a nadie.")
    try:
        vv.guion_actuado([{"voz": tr}], voz, wav, c)
    except Exception as e:
        log("🌐 Voz de doblaje no disponible:", str(e)[:120])
        return None
    finally:
        vv.direccion_para = original
    dd, do = duracion(wav), duracion(mp3)
    total = max(do, dd + RETRASO_S + 0.2)
    tmp = mp3 + ".doblado.mp3"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-i", wav, "-filter_complex",
                        "[0:a]volume=%.2f,apad=whole_dur=%.3f[o];[1:a]loudnorm=I=-14:TP=-1.5,adelay=%d:all=1[d];"
                        "[o][d]amix=inputs=2:duration=longest:normalize=0[m]" % (VOLUMEN_ORIGINAL, total, int(RETRASO_S * 1000)),
                        "-map", "[m]", "-t", "%.3f" % total, "-ar", "48000", tmp],
                       check=True, timeout=120, stdin=subprocess.DEVNULL)
        os.replace(tmp, mp3)
    except Exception as e:
        log("🌐 No pude mezclar el doblaje:", str(e)[:120])
        return None
    log("🌐 Clip doblado al %s con la voz %s (original de fondo): %s" % (idioma_canal, voz, tr[:80]))
    return duracion(mp3), tr, wav
