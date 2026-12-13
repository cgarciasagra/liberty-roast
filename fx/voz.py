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


def _pitar(mp3, pal, indices, d):
    """Tapa con un pip (1 kHz) las palabras indicadas y las tacha en los subtítulos. Devuelve pal con las palabras tachadas.
    Con márgenes de 60 ms: si la alineación vino estimada, igual tapa la palabra entera."""
    from vl.insultos import _tachada
    ventanas = [(max(0.0, pal[i][1] - 0.06), min(d, pal[i][2] + 0.06)) for i in indices if 0 <= i < len(pal)]
    if not ventanas:
        return pal
    cond = "+".join("between(t,%.3f,%.3f)" % v for v in ventanas)
    tmp = mp3 + ".pip.mp3"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-filter_complex",
                        "[0:a]aresample=48000,volume=enable='%s':volume=0[v];"
                        "sine=f=1000:sample_rate=48000:d=%.3f,volume=0.9,volume=enable='not(%s)':volume=0[s];"
                        "[v][s]amix=inputs=2:duration=first:normalize=0" % (cond, d + 0.5, cond),
                        "-ac", "1", "-b:a", "192k", tmp], check=True, timeout=120)
        os.replace(tmp, mp3)
    except Exception as e:
        log("No pude poner el pip:", str(e)[:150])
        return pal
    return [(_tachada(w) if i in indices else w, x, y) for i, (w, x, y) in enumerate(pal)]


def grabar(g, rid, c, sin_voz=False):
    """Graba el guion. Devuelve (partes [(mp3, inicio)], palabras [{w,a,b,ajena}], tiempos [(inicio, dur)] por bloque, fin)."""
    from vl import voz as vv, producir as vp
    p = canal.persona(c)
    voz_id = ((c.get("fx") or {}).get("voz") or p["voz_tts"])
    # ESTILO DE VOZ APROBADO (10/12, muestra 3 de Vara): Fenrir + gemini-3.8-flash-tts + la dirección del personaje.
    # Se prueba primero ese modelo y, si una toma no pasa el control de naturalidad, se repite con EL MISMO modelo
    # antes de caer a otro (otro modelo suena a otra persona).
    fija = (c.get("fx") or {}).get("voz_modelo", "gemini-3.8-flash-tts")
    gt = c.setdefault("voz", {}).setdefault("gemini_tts", {})
    resto = [m for m in gt.get("modelos", ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]) if m != fija]
    gt["modelos"] = [fija, fija] + resto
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
            mp3, d, pw = _clip_corto(b, rid, i, t, c)
            if not sin_voz:     # 13/12 (dueño): clip en otro idioma → doblaje de noticiero (original bajo, traducción arriba)
                try:
                    from . import doblaje
                    txt = b.get("texto_parte") or " ".join(w["w"] for w in pw)
                    if doblaje.hace_falta(c, p["idioma"], txt):
                        r = doblaje.doblar(c, mp3, txt, p["idioma"], voz_id, rid, i, b.get("quien", ""))
                        if r:
                            d, tr, wavd = r
                            pal = _tiempos_reales(wavd, tr, duracion(wavd))
                            pw = [{"w": w, "a": round(t + doblaje.RETRASO_S + x, 3), "b": round(t + doblaje.RETRASO_S + y, 3)}
                                  for w, x, y in pal]
                            b["doblado"] = {"original": txt, "traduccion": tr}
                            os.remove(wavd)
                except Exception as e:
                    log("🌐 Doblaje no aplicado (va el audio original con subtítulos):", str(e)[:120])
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
        if b.get("_pip"):              # 11/12 (dueño): insulto → pip encima de la palabra y tachada en los subtítulos
            pal = _pitar(mp3, pal, b["_pip"], d)
        partes.append((mp3, t))
        palabras += [{"w": w, "a": round(t + x, 3), "b": round(t + y, 3)} for w, x, y in pal]
        tiempos.append((t, d))
        t += d + gap
    ref = _lufs(wav) if (cortes is not None and os.path.exists(wav)) else None   # la voz se mide ENTERA (en pedacitos daba mal)
    if cortes is not None and os.path.exists(wav):
        os.remove(wav)
    _igualar_clips(partes, g, ref)
    for (mp3, _), b in zip(partes, g["beats"]):
        if not sin_voz and mudo(mp3):
            raise RuntimeError("audio mudo en el bloque '%s' (%s): no se arma el reel" % (b.get("visual"), os.path.basename(mp3)))
    fin = round(t - gap + float((c.get("fx") or {}).get("final", 1.7)), 2)   # 1,7 s de cierre de marca (antes se cortaba seco)
    return partes, palabras, tiempos, fin, voz_id


def _clip_corto(b, rid, i, t, c):
    """Un clip del rival se escucha como mucho ~11 s (antes sonaban 20-50 s y la gente se iba).
    Si el guion trae 'frase' (las palabras textuales que tienen que sonar), la ventana se centra ahí; si no,
    se toma desde el principio y se corta en la pausa más natural antes del máximo."""
    import difflib
    from vl import clips
    from vl import producir as vp
    from vl.comun import norm
    maximo = float((c.get("fx") or {}).get("clip_max_s", 11))
    cl = clips.catalogo()[b["clip"]]
    orig = os.path.join(RAIZ, cl["archivo"])
    dt = duracion(orig)
    if b.get("tramo"):                       # la idea se pasa ENTERA, en sus tramos naturales (nunca a mitad de frase)
        r = _tramo(b, rid, i, t, c, cl, orig, dt)
        if r:
            return r
    pal = clips.palabras_de(b["clip"]) or []
    if dt <= maximo + 2 or len(pal) < 6:
        return vp._parte_clip(b, rid, i, t)
    ws = [norm(w).strip(" .,;:¿?¡!\"'") for w, _, _ in pal]
    ini = 0
    frase = [norm(x).strip(" .,;:¿?¡!\"'") for x in (b.get("frase") or "").split() if x.strip()]
    if len(frase) >= 3:
        mejor, k = 0.0, 0
        for j in range(0, max(1, len(ws) - len(frase) + 1)):
            r = difflib.SequenceMatcher(None, frase, ws[j:j + len(frase)]).ratio()
            if r > mejor:
                mejor, k = r, j
        if mejor >= 0.5:
            ini = k
            # arrancar en el comienzo de la oración (pausa o punto antes), sin irse más de 3 s para atrás
            for j in range(k, 0, -1):
                if pal[k][1] - pal[j][1] > 3:
                    break
                if pal[j][1] - pal[j - 1][2] > 0.35 or pal[j - 1][0].rstrip().endswith((".", "?", "!")):
                    ini = j
                    break
    a = max(0.0, pal[ini][1] - 0.12)
    fin_idx = ini
    candidatos = []
    for j in range(ini, len(pal)):
        if pal[j][2] - a > maximo:
            break
        fin_idx = j
        pausa = (pal[j + 1][1] - pal[j][2]) if j + 1 < len(pal) else 1.0
        if pausa > 0.3 or pal[j][0].rstrip().endswith((".", "?", "!", ",", ";")):
            candidatos.append((pal[j][2] - a, pal[j][0].rstrip().endswith((".", "?", "!")), j))
    # preferir: cierre de oración después de ~4.5 s > cualquier pausa después de ~4.5 s > cierre de oración después de 3 s
    for filtro in (lambda x: x[0] >= maximo * 0.4 and x[1], lambda x: x[0] >= maximo * 0.4, lambda x: x[0] >= 3 and x[1]):
        ok = [x for x in candidatos if filtro(x)]
        if ok:
            fin_idx = ok[-1][2]
            break
    z = min(dt, pal[fin_idx][2] + 0.2)
    mp3 = os.path.join(SALIDA, "%s-b%02d.mp3" % (rid, i))
    # 10/12 13:50 — BUG que dejó mudo un reel publicado: con -ss DESPUÉS de -i, los filtros ven el tiempo del audio
    # ORIGINAL, y el fundido de salida (pensado para el segundo ~10 del recorte) caía en el segundo ~10 del original:
    # si el recorte arrancaba en el 21, salía todo en silencio. Ahora se busca ANTES de -i (el recorte empieza en 0).
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % a, "-t", "%.3f" % (z - a), "-i", orig,
                    "-af", "loudnorm=I=-15:TP=-1.5,afade=t=out:st=%.3f:d=0.15" % max(0, z - a - 0.15), "-ar", "48000", mp3],
                   check=True, stdin=subprocess.DEVNULL, timeout=120)
    if mudo(mp3):
        log("⚠️ El recorte del clip %s salió mudo: uso el corte clásico" % b["clip"])
        return vp._parte_clip(b, rid, i, t)
    d = duracion(mp3)
    sel = [(w, x - a, y - a) for w, x, y in pal[ini:fin_idx + 1]]
    b["texto_parte"] = " ".join(w for w, _, _ in sel)
    b["_corte"] = [round(a, 3), round(z, 3)]
    try:
        b["_nombrados"] = vp._nombrados(sel, t, d, cl.get("quien", ""))
    except Exception:
        pass
    log("✂️ Clip %s: %.1f s de %.1f s (%s…)" % (b["clip"], d, dt, b["texto_parte"][:60]))
    return mp3, d, [{"w": w, "a": round(t + max(0, x), 3), "b": round(t + min(d, y), 3)} for w, x, y in sel]


def _tramo(b, rid, i, t, c, cl, orig, dt):
    """Un tramo exacto de la cita, o un rango de tramos seguidos que suena de corrido ("1-3"; ver vl.clips.tramos).
    Deja en b['_corte'] = [a, z] para que el video muestre ESE momento."""
    from vl import clips
    tr = clips.tramos(b["clip"], float((c.get("fx") or {}).get("tramo_max_s", 8.5)))
    r = clips.rango_tramos(b["tramo"])
    sel_tr = [x for x in tr if r and r[0] <= int(x["n"]) <= r[1]]
    if not sel_tr:
        log("⚠️ El clip %s no tiene tramo %s: uso el corte clásico" % (b["clip"], b["tramo"]))
        return None
    x = {"texto": " ".join(t["texto"] for t in sel_tr)}
    a, z = float(sel_tr[0]["a"]), min(dt, float(sel_tr[-1]["z"]))
    mp3 = os.path.join(SALIDA, "%s-b%02d.mp3" % (rid, i))
    fundido = "afade=t=in:st=0:d=0.05,afade=t=out:st=%.3f:d=0.12" % max(0, z - a - 0.12)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % a, "-t", "%.3f" % (z - a), "-i", orig,
                    "-af", "loudnorm=I=-15:TP=-1.5," + fundido, "-ar", "48000", mp3],
                   check=True, stdin=subprocess.DEVNULL, timeout=120)
    if mudo(mp3):
        log("⚠️ El tramo %s del clip %s salió mudo: uso el corte clásico" % (b["tramo"], b["clip"]))
        return None
    d = duracion(mp3)
    sel = [(w, x0 - a, y0 - a) for w, x0, y0 in (clips.palabras_de(b["clip"]) or []) if a <= (x0 + y0) / 2 < z]
    b["texto_parte"] = " ".join(w for w, _, _ in sel) or x["texto"]
    b["_corte"] = [round(a, 3), round(z, 3)]
    try:
        from vl import producir as vp
        b["_nombrados"] = vp._nombrados(sel, t, d, cl.get("quien", ""))
    except Exception:
        pass
    log("🎬 Clip %s, tramo %s/%d: %.1f s (%s…)" % (b["clip"], b["tramo"], len(tr), d, b["texto_parte"][:60]))
    return mp3, d, [{"w": w, "a": round(t + max(0, x0), 3), "b": round(t + min(d, y0), 3)} for w, x0, y0 in sel]


def _lufs(mp3):
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", mp3, "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        return float(re.findall(r'"input_i"\s*:\s*"(-?[\d.]+)"', r.stderr)[-1])
    except Exception:
        return None


def _igualar_clips(partes, g, ref=None):
    """El audio de la radio se escuchaba 6-9 dB más bajo que el locutor y la música lo tapaba (muestra 3).
    Ahora cada clip queda al MISMO volumen percibido que la voz (+1 dB), con un filtro que realza la palabra
    (corta graves y agudos de transmisión) y un compresor suave para que no haya sílabas perdidas."""
    clips_mp3 = [mp3 for (mp3, _), b in zip(partes, g["beats"]) if b.get("visual") == "clip"]
    voces = [mp3 for (mp3, _), b in zip(partes, g["beats"]) if b.get("visual") != "clip"]
    if not clips_mp3 or not voces:
        return
    if ref is None:
        medidas = [x for x in (_lufs(v) for v in voces if duracion(v) >= 3) if x is not None]
        ref = (sum(medidas) / len(medidas)) if medidas else None
    # el clip va 1,5 dB por ENCIMA de la voz: la radio tiene menos graves y, a igual medida, se percibe más baja
    objetivo = (ref + 1.5) if ref is not None else -12.0
    objetivo = max(-14.0, min(-7.0, objetivo))
    for mp3 in clips_mp3:
        tmp = mp3 + ".eq.mp3"
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-af",
                            "highpass=f=110,lowpass=f=7800,acompressor=threshold=0.08:ratio=3:attack=8:release=120:makeup=1.6,"
                            "loudnorm=I=%.1f:TP=-1.2:LRA=7" % objetivo, "-ar", "48000", tmp],
                           check=True, timeout=120, stdin=subprocess.DEVNULL)
            os.replace(tmp, mp3)
            log("🔊 Clip al volumen de la voz (%.1f LUFS)" % objetivo)
        except Exception as e:
            log("No pude igualar el volumen del clip:", str(e)[:100])


def mudo(mp3, umbral=-45.0):
    """True si el audio está en silencio (o casi): nunca puede salir un reel con un tramo mudo."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", mp3, "-af", "volumedetect", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
        return (float(m.group(1)) < umbral) if m else False
    except Exception:
        return False
