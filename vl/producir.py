# -*- coding: utf-8 -*-
"""
PRODUCIR · arma el reel del próximo horario
===========================================
1. Busca el próximo horario libre (y si conviene usarlo: la frecuencia se aprende).
2. Si el radar tiene más de 3 horas, lo actualiza.
3. El guionista elige la noticia y escribe el guion (verificado).
4. Graba la voz frase por frase (gratis), suma música suave, efectos de sonido y normaliza el volumen.
5. Renderiza el video 1080×1920 con animaciones (motor/vara.html) y la portada.
6. Lo deja pendiente de aprobación (o aprobado, en modo automático).
Uso:  python -m vl.producir            → el próximo horario
      python -m vl.producir ahora      → uno para ya (pruebas)
      python -m vl.producir muestra    → uno real (noticia, IA y voz reales) que NUNCA se publica: para ver cómo sale
      python -m vl.producir prueba     → uno sin internet (noticia y voz de ejemplo), para ver cómo queda
"""
import os, re, sys, json, random, subprocess, time, glob, datetime
from .comun import RAIZ, MOTOR, SALIDA, NOTICIAS, cfg, leer_estado, guardar_estado, leer_json, ahora, iso, desde_iso, duracion, slug, log, norm
from . import aprender, guion, noticias

FPS = 30
TAGS = ["ÚLTIMO MOMENTO", "ATENCIÓN", "OJO CON ESTO", "LO QUE NO TE CUENTAN", "AHORA"]


# ---------------------------------------------------------------------------
# HORARIOS
# ---------------------------------------------------------------------------
def horarios_activos(c, est):
    """Cuántos reels por día (aprendido) y cuáles horarios usar: los que mejor rinden."""
    por_dia = est["frecuencia"].setdefault("por_dia", c["frecuencia"]["inicial"])
    hs = list(c["horarios"])
    if por_dia >= len(hs):
        return hs
    from . import agenda   # una sola regla para elegir horarios (la de la red de seguridad)
    return agenda.horarios_activos(c, est)


def proximo_horario(c, est):
    try:   # 12/12 (dueño): si un descarte de último momento dejó vacío un horario, el reemplazo va primero (vl/agenda.rescate)
        from . import agenda
        rs = agenda.rescate(c, est)
        if rs:
            slot, dt = rs
            est.setdefault("rescates", {})[slot] = iso()
            log("Rescate: el horario de las %s quedó vacío por un descarte; produzco el reemplazo ya" % dt.strftime("%H:%M"))
            return dt.strftime("%H:%M"), max(dt, ahora() + datetime.timedelta(minutes=10))
    except Exception as e:
        log("Rescate no revisado:", str(e)[:120])
    try:   # 13/12: horario que GitHub dejó pasar (arrancó tarde) → se recupera ya, sale apenas esté listo
        from . import agenda
        at = agenda.atrasado(c, est)
        if at:
            h, dt = at
            log("Recupero el horario de las %s: la tarea programada arrancó tarde y quedó sin reel" % h)
            return h, max(dt, ahora() + datetime.timedelta(minutes=10))
    except Exception as e:
        log("Horarios atrasados no revisados:", str(e)[:120])
    from . import agenda
    ocupados = {r["programado"][:16] for r in est["reels"].values() if r["estado"] in ("pendiente", "aprobado", "publicado")}
    base = ahora() + datetime.timedelta(minutes=25)
    for dias in range(2):
        d = (ahora() + datetime.timedelta(days=dias)).date()
        for h in horarios_activos(c, est):
            hh, mm = map(int, h.split(":"))
            dt = datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=ahora().tzinfo)
            if dt >= base and iso(dt)[:16] not in ocupados and not agenda.cubierto(est, dt):   # 13/12: un urgente ya ocupó ese lugar
                return h, dt
    return None, None


# ---------------------------------------------------------------------------
# AUDIO
# ---------------------------------------------------------------------------
def efectos():
    """Efectos de sonido propios (generados con ffmpeg: sin derechos de autor)."""
    d = os.path.join(RAIZ, "sfx")
    os.makedirs(d, exist_ok=True)
    fx = {
        "whoosh": "anoisesrc=d=0.45:c=pink:a=0.9,highpass=f=600,lowpass=f=6000,afade=t=in:d=0.18,afade=t=out:st=0.18:d=0.27",
        "golpe": "sine=f=58:d=0.6,volume=2.2,afade=t=out:st=0.03:d=0.57",
        "pop": "sine=f=880:d=0.09,afade=t=out:st=0.01:d=0.08",
        "pip": "sine=f=1320:d=0.07,volume=0.6,afade=t=in:d=0.005,afade=t=out:st=0.02:d=0.05",
        "aire": "anoisesrc=d=0.38:c=pink:a=0.7,highpass=f=500,lowpass=f=3200,afade=t=in:d=0.16,afade=t=out:st=0.16:d=0.22",
    }
    out = {}
    for k, f in fx.items():
        p = os.path.join(d, k + ".wav")
        if not os.path.exists(p):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f, "-ar", "48000", "-ac", "1", p], check=True)
        out[k] = p
    return out


def armar_audio(partes, eventos, fin, destino, c):
    """partes: [(mp3, inicio)] de la voz · eventos: [(efecto, momento)] · música de fondo con 'ducking'."""
    ins, flt = [], []
    for i, (a, t) in enumerate(partes):
        ins += ["-i", a]
        ms = int(t * 1000)
        flt.append("[%d:a]aresample=48000,aformat=channel_layouts=mono,adelay=%d|%d[a%d]" % (i, ms, ms, i))
    n = len(partes)
    flt.append("".join("[a%d]" % i for i in range(n)) + "amix=inputs=%d:normalize=0,apad[voz]" % n)
    capas = ["voz"]
    if c["video"].get("efectos", True) and eventos:
        fx = efectos()
        for j, (k, t) in enumerate(eventos):
            ins += ["-i", fx[k]]
            ms = int(max(0, t) * 1000)
            vol = {"whoosh": 0.35, "golpe": 0.55, "pop": 0.25, "pip": 0.22, "aire": 0.11}.get(k, 0.3)
            flt.append("[%d:a]aresample=48000,aformat=channel_layouts=mono,volume=%.2f,adelay=%d|%d[e%d]" % (n + j, vol, ms, ms, j))
        flt.append("".join("[e%d]" % j for j in range(len(eventos))) + "amix=inputs=%d:normalize=0,apad[fx]" % len(eventos))
        flt.append("[voz][fx]amix=inputs=2:normalize=0:duration=first[vozfx]")
        capas = ["vozfx"]
    k = len(ins) // 2
    musicas = glob.glob(os.path.join(RAIZ, "musica", "*.mp3"))
    musica = None
    if musicas and c["video"].get("musica"):
        musica = random.choice(musicas)
        largo = duracion(musica)
        desde = random.uniform(2, max(2, largo - fin - 3)) if largo > fin + 6 else 0
        ins += ["-ss", "%.2f" % desde, "-stream_loop", "-1", "-i", musica]
        flt.append("[%s]asplit=2[v1][vk]" % capas[0])
        flt.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=%s:TP=-8:LRA=7,afade=t=in:d=0.5,afade=t=out:st=%.2f:d=1.0[m0]"
                   % (k, c["video"].get("musica_lufs", -30), max(0, fin - 1.1)))
        flt.append("[m0][vk]sidechaincompress=threshold=0.015:ratio=5:attack=12:release=350:makeup=1[md]")
        flt.append("[v1]aformat=channel_layouts=stereo[v2]")
        flt.append("[v2][md]amix=inputs=2:normalize=0:duration=first[mx]")
        ult = "mx"
    else:
        ult = capas[0]
    # fundido final de 0,3 s: el reel se repite en bucle y un corte seco se oye como un golpe al volver a empezar
    flt.append("[%s]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,afade=t=out:st=%.2f:d=0.3[o]" % (ult, max(0, fin - 0.32)))
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + ins + ["-filter_complex", ";".join(flt), "-map", "[o]", "-t", "%.2f" % fin,
                    "-ar", "48000", "-c:a", "aac", "-b:a", "160k", destino], check=True)
    return os.path.basename(musica) if musica else None


def _cortes_clip(ruta, n, pal):
    """n-1 puntos de corte en las pausas naturales, cerca de 1/n, 2/n… del clip (formato 'pausa y rebate')."""
    d = duracion(ruta)
    if n <= 1:
        return []
    pausas = []
    for umbral, minimo in (("-35dB", 0.18), ("-30dB", 0.12), ("-26dB", 0.08)):
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", ruta, "-af", "silencedetect=n=%s:d=%s" % (umbral, minimo), "-f", "null", "-"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        ini = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
        fin = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
        pausas = [(a + z) / 2 for a, z in zip(ini, fin) if 1.5 < (a + z) / 2 < d - 1.5]
        if len(pausas) >= n - 1:
            break
    finales = [y for _, _, y in pal]
    cortes, prev = [], 0.0
    for k in range(1, n):
        meta, tol = k * d / n, 0.3 * d / n
        cand = [x for x in pausas if abs(x - meta) <= tol and x > prev + 2]
        x = min(cand, key=lambda x: abs(x - meta)) if cand else \
            min((y for y in finales if y > prev + 2), key=lambda y: abs(y - meta), default=meta)   # entre dos palabras
        cortes.append(x)
        prev = x
    return cortes


def _nombrados(sel, t, d, quien):
    """Personas que se nombran en el clip, con el segundo del video en que se dicen: [(segundo, clave)].
    Así la foto de cada uno aparece justo cuando el entrevistado lo menciona."""
    from .fotos import PERSONAS
    texto, pos = "", []
    for w, x, _ in sel:
        pos.append((len(texto), x))
        texto += norm(w) + " "
    out, vistos = [], set()
    for nombre, (clave, pats) in PERSONAS.items():
        if clave in vistos or (quien and (norm(nombre) in norm(quien) or any(re.search(norm(p), norm(quien)) for p in pats))):
            continue
        m = min((mm for p in pats for mm in [re.search(norm(p), texto)] if mm), key=lambda mm: mm.start(), default=None)
        if m:
            x = max(x for c, x in pos if c <= m.start())
            out.append((round(t + max(0.0, min(d - 0.5, x)), 2), clave))
            vistos.add(clave)
    # nombres propios que no están en la lista de personas conocidas ("Diana Mondino"): se buscan por nombre
    NO = r"^(Casa|Banco|Radio|Plaza|Congreso|Corte|Senado|Estado|Gobierno|Ministerio|Partido|Frente|Unión|Buenos|La|El|Los|Las|San|Santa|Mar|Río)$"
    for k in range(len(sel) - 1):
        w1, w2 = [re.sub(r"[^\wáéíóúñÁÉÍÓÚÑ]", "", x) for x in (sel[k][0], sel[k + 1][0])]
        if re.search(r"[.,;:!?]$", sel[k][0]):      # "Diputados. Por" no es un nombre
            continue
        if not (re.match(r"^[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}$", w1) and re.match(r"^[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}$", w2)) or re.match(NO, w1):
            continue
        nom = w1 + " " + w2
        import difflib    # "Javier Milé" (error de transcripción) es Javier Milei
        parecido = max(((difflib.SequenceMatcher(None, norm(nom), norm(n.split(" (")[0])).ratio(), k2) for n, (k2, _) in PERSONAS.items()),
                       default=(0, None))
        if parecido[0] >= 0.82:
            if parecido[1] not in vistos and not (quien and parecido[1] in slug(quien)):
                out.append((round(t + max(0.0, min(d - 0.5, sel[k][1])), 2), parecido[1])); vistos.add(parecido[1])
            continue
        if (quien and norm(w2) in norm(quien)) or any(norm(w2) in norm(c) for _, c in out):
            continue
        out.append((round(t + max(0.0, min(d - 0.5, sel[k][1])), 2), "nombre:" + nom))
        if sum(1 for _, c in out if c.startswith("nombre:")) >= 2:
            break
    return sorted(out)


def _foto_de(nombre_o_clave, cat):
    """Nombre de catálogo de una foto de esa persona (clave de PERSONAS o nombre y apellido), o None."""
    from .fotos import PERSONAS
    from . import imagenes
    q = nombre_o_clave
    for nom, (clave, pats) in PERSONAS.items():
        if clave == q or norm(nom.split(" (")[0]) == norm(q) or any(re.search(norm(p), norm(q)) for p in pats):
            f = imagenes._fotos_de(clave, cat)
            f = [x for x in f if cat[x].get("tipo") != "recorte"] or f   # foto completa antes que recorte
            if f:
                return imagenes.menos_usada(f) if hasattr(imagenes, "menos_usada") else f[0]
            q = nom.split(" (")[0]
            break
    if "-" in q and " " not in q:
        q = q.replace("-", " ").title()
    from . import bancos
    n = bancos.foto_persona(q)
    if n:
        cat.update({n: bancos.catalogo()[n]})
    return n


def _fotos_clip(rid, b, cat):
    """Las caras del clip: quien habla (fija), quien pregunta (en un recuadro) y cada persona que nombra,
    que aparece en el momento justo en que la menciona."""
    from . import imagenes
    cat = dict(cat)
    usar = []
    principal = []
    if b.get("quien"):
        from .fotos import PERSONAS
        for nom, (clave, pats) in PERSONAS.items():
            if any(re.search(norm(p), norm(b["quien"])) for p in pats) or norm(nom) in norm(b["quien"]):
                fs = imagenes._fotos_de(clave, cat)
                principal = ([f for f in fs if cat[f].get("tipo") != "recorte"] or fs)[:3]   # fotos completas primero
                break
        if not principal:
            n = _foto_de(b["quien"], cat)
            principal = [n] if n else []
    usar += principal
    host = _foto_de(b["entrevistador"], cat) if b.get("entrevistador") else None
    if host:
        usar.append(host)
    nomb = []
    for seg, clave in b.get("_nombrados", [])[:4]:
        n = _foto_de(clave[7:] if clave.startswith("nombre:") else clave, cat)
        if n and n not in principal:
            from .fotos import PERSONAS
            etiqueta = clave[7:] if clave.startswith("nombre:") else next(
                (nom.split(" (")[0] for nom, (k, _) in PERSONAS.items() if k == clave), clave)
            nomb.append((seg, n, etiqueta))
            usar.append(n)
    # las caras del clip se agregan después de la verificación del guion: se verifican acá (doble revisión, o no salen)
    if not os.environ.get("VL_PRUEBA"):
        ok_f = {}
        for x in dict.fromkeys(usar):
            ok_f[x] = imagenes.verificada(x, cat, imagenes.persona_de(x, cat), b.get("texto", "")[:300])
        principal = [x for x in principal if ok_f.get(x)]
        host = host if host and ok_f.get(host) else None
        nomb = [(sg, x, et) for sg, x, et in nomb if ok_f.get(x)]
        usar = [x for x in usar if ok_f.get(x)]
    r2 = imagenes.copiar_al_motor(rid, {"beats": [{"imagen": x} for x in usar]}, cat)
    b["imgs"] = [r2[x] for x in principal if x in r2]
    # el círculo fijo de quien habla: mejor una foto de cara (no un recorte de cuerpo entero)
    caras_q = [x for x in principal if x in r2 and cat.get(x, {}).get("tipo") != "recorte"] or [x for x in principal if x in r2]
    if caras_q:
        b["habla_img"] = r2[caras_q[0]]
    if host and host in r2:
        b["host_img"] = r2[host]
    b["nombrados"] = [{"t": seg, "src": r2[n], "nombre": et} for seg, n, et in nomb if n in r2]
    creditos = [cat[x].get("credito", "") for x in usar if x in r2 and cat.get(x, {}).get("credito")]
    if creditos:
        b["credito"] = " · ".join([b.get("credito", "")] + sorted(set(creditos))[:2]).strip(" ·")
    try:
        imagenes.marcar_usadas({"beats": [{"imagen": x} for x in usar if x in r2]})
    except Exception:
        pass
    return cat


def _parte_clip(b, rid, i, t):
    """Bloque con audio REAL (clip): se normaliza el volumen y las palabras salen de la transcripción.
    Con 'parte' k se usa solo ese pedazo; los cortes caen en las pausas naturales, así no se pierde nada."""
    from . import clips, voz
    cl = clips.catalogo()[b["clip"]]
    orig = os.path.join(RAIZ, cl["archivo"])
    dt = duracion(orig)
    pal = clips.palabras_de(b["clip"]) or voz.tiempos_palabras(cl["texto"], [], dt)   # tiempos reales si los hay
    a, z = 0.0, dt
    n = clips.partes(cl)
    if b.get("parte") and n > 1:
        lim = [0.0] + _cortes_clip(orig, n, pal) + [dt]
        k = max(1, min(n, int(b["parte"])))
        a, z = lim[k - 1], lim[k]
    _en = [(x, y) for w, x, y in pal if (x + y) / 2 >= a and (x + y) / 2 < z]
    if _en:     # 09/12: sin el silencio de la pausa natural al principio y al final (se notaba un hueco de 2-3 segundos)
        a, z = max(a, _en[0][0] - 0.12), min(z, _en[-1][1] + 0.2)
    mp3 = os.path.join(SALIDA, "%s-b%02d.mp3" % (rid, i))
    rango = (["-ss", "%.3f" % a] if a > 0 else []) + (["-to", "%.3f" % z] if z < dt - 0.05 else [])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", orig] + rango + [   # recorte después de -i: con loudnorm, antes cuelga
                    "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "48000", mp3], check=True, stdin=subprocess.DEVNULL, timeout=120)
    d = duracion(mp3)
    sel = [(w, x - a, y - a) for w, x, y in pal if (x + y) / 2 >= a and (x + y) / 2 < z]
    b["texto_parte"] = " ".join(w for w, _, _ in sel)
    b["_nombrados"] = _nombrados(sel, t, d, cl.get("quien", ""))
    return mp3, d, [{"w": w, "a": round(t + max(0, x), 3), "b": round(t + min(d, y), 3)} for w, x, y in sel]


def cortar_bloque(wav, a, z, destino):
    """Recorta un bloque de la toma de voz con fundidos cortos de entrada y salida: un corte seco en medio de la onda
    suena como un 'clic' (y en el último bloque, como un golpe al final del video)."""
    a0 = max(0, a - 0.04)
    largo = max(0.05, (z + 0.06) - a0)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % a0, "-t", "%.3f" % largo, "-i", wav,
                    "-af", "afade=t=in:d=0.012,afade=t=out:st=%.3f:d=0.03" % max(0, largo - 0.03),
                    "-ar", "48000", destino], check=True)


def marcar_titular(g, n, c):
    """Si el titular REAL del diario es largo, lo muestra textual en la tarjeta del diario y lo lee la locutora
    (voz femenina expresiva, distinta del comentarista). Solo el primer bloque 'titular' y solo noticias de verdad."""
    from .voz import conf_titular
    from .comun import idioma_mal
    T = conf_titular(c)
    if not T.get("activo") or g.get("es_humor") or not n.get("titulo") or n.get("id") in (None, "", "largo") or n.get("de_radio"):
        return
    real = re.sub(r"\s+[-|–]\s+[^-|–]{2,40}$", "", str(n["titulo"])).strip()      # "… - Infobae" → sin el medio
    np_ = len(real.split())
    if np_ < int(T.get("min_palabras", 8)) or np_ > int(T.get("max_palabras", 30)) or idioma_mal(real):
        return
    for b in g.get("beats", []):
        if b.get("visual") == "titular":
            b["titular"], b["lee_titular"] = real, True
            if g.get("_plantilla"):     # la plantilla repetía el titular: con la locutora alcanza con decir quién lo publicó
                b["voz"] = "Lo publicó %s." % (n.get("fuente") or "el diario")
            return


def _locutora(b, rid, i, t, c, sin_voz, narrador=None):
    """Graba la lectura del titular. Devuelve (mp3, duración) o None si no se pudo (el reel sigue sin ella)."""
    if not b.get("lee_titular"):
        return None
    from . import voz
    mp3 = os.path.join(SALIDA, "%s-t%02d.mp3" % (rid, i))
    try:
        if sin_voz:
            d = max(1.5, len(b["titular"].split()) / 2.6)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "%.2f" % d, mp3], check=True)
            return mp3, d
        return mp3, voz.lectura_titular(b["titular"], mp3, c, narrador=narrador)
    except Exception as e:
        log("Locutora del titular no disponible (%s): sigue sin ella" % str(e)[:150])
        b.pop("lee_titular", None)
        return None


def grabar(g, voz_id, rid, c, sin_voz=False):
    """Graba cada beat. Devuelve (partes, palabras, tiempos_de_beats, fin). Los bloques 'clip' usan el audio real."""
    from . import voz
    t = c["video"]["inicio"]
    gap = c["video"]["pausa_entre_frases"]
    partes, palabras, tiempos = [], [], []
    habla = [b for b in g["beats"] if b.get("visual") != "clip"]
    if voz_id.startswith("gemini:") and not sin_voz:
        try:
            wav = voz.guion_actuado(habla, voz_id.split(":", 1)[1], os.path.join(SALIDA, rid + "-voz.wav"), c)
            cortes = iter(voz.cortar_en_bloques(wav, habla))
            for i, b in enumerate(g["beats"]):
                if b.get("visual") == "clip":
                    mp3, d, pw = _parte_clip(b, rid, i, t)
                    partes.append((mp3, t)); palabras += pw; tiempos.append((t, d)); t += d + gap
                    continue
                a, z = next(cortes)
                t_bloque, loc = t, _locutora(b, rid, i, t, c, sin_voz, voz_id.split(":", 1)[-1])
                if loc:                                   # primero la locutora lee el titular, después habla el comentarista
                    partes.append((loc[0], t)); t += loc[1] + gap
                mp3 = os.path.join(SALIDA, "%s-b%02d.mp3" % (rid, i))
                cortar_bloque(wav, a, z, mp3)
                d = duracion(mp3)
                pal = voz.tiempos_palabras(b["voz"], [], d)
                partes.append((mp3, t))
                palabras += [{"w": w, "a": round(t + x, 3), "b": round(t + y, 3)} for w, x, y in pal]
                tiempos.append((t_bloque, t + d - t_bloque))
                t += d + gap
            os.remove(wav)
            return partes, palabras, tiempos, round(t - gap + c["video"]["final"], 2)
        except Exception as e:
            if not os.environ.get("VL_PRUEBA"):   # regla del dueño: nunca se publica con voz robótica
                raise voz.VozNoNatural("no hubo voz actuada natural (%s)" % str(e)[:200])
            log("Voz actuada no disponible (%s): PRUEBA con la voz de Microsoft" % str(e)[:200])
            voz_id = c["voz"]["voces"][0]
            partes, palabras, tiempos, t = [], [], [], c["video"]["inicio"]
    for i, b in enumerate(g["beats"]):
        if b.get("visual") == "clip":
            mp3, d, pw = _parte_clip(b, rid, i, t)
            partes.append((mp3, t)); palabras += pw; tiempos.append((t, d)); t += d + gap
            continue
        t_bloque, loc = t, _locutora(b, rid, i, t, c, sin_voz, voz_id.split(":", 1)[-1])
        if loc:                                           # primero la locutora lee el titular, después habla el comentarista
            partes.append((loc[0], t)); t += loc[1] + gap
        mp3 = os.path.join(SALIDA, "%s-b%02d.mp3" % (rid, i))
        if sin_voz:   # modo prueba sin internet: silencio del largo aproximado de la frase
            d = max(1.2, len(b["voz"].split()) / 2.7)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "%.2f" % d, mp3], check=True)
            pal = voz.tiempos_palabras(b["voz"], [], d)
        else:
            d, pal = voz.frase(b["voz"], voz_id, mp3, c, visual=b.get("visual"))
        partes.append((mp3, t))
        palabras += [{"w": w, "a": round(t + a, 3), "b": round(t + z, 3)} for w, a, z in pal]
        tiempos.append((t_bloque, t + d - t_bloque))
        t += d + gap
    fin = t - gap + c["video"]["final"]
    return partes, palabras, tiempos, round(fin, 2)


# ---------------------------------------------------------------------------
# VIDEO
# ---------------------------------------------------------------------------
def armar_spec(rid, g, noticia, tiempos, palabras, fin, tema, c):
    beats = []
    for i, (b, (t0, d)) in enumerate(zip(g["beats"], tiempos)):
        x = dict(b)
        x["t0"] = -1 if i == 0 else round(t0 - 0.06, 3)   # el gancho ya está en pantalla en el cuadro 0
        x["t1"] = round(tiempos[i + 1][0] if i + 1 < len(tiempos) else fin, 3)
        if i == 0:
            x["t0r"] = 0
            x["pantalla"] = g.get("gancho_pantalla") or b.get("voz")
            x["tag"] = b.get("tag") or ("" if g.get("es_humor") else random.choice(TAGS))   # humor: sin recuadro (pedido del dueño)
        if x["visual"] == "titular":
            x["medio"] = noticia["fuente"]
            try:     # la fecha de la nota en el recorte del diario: más creíble (pedido del dueño, 09/12)
                from .comun import desde_iso as _di
                _f = _di(noticia["fecha"]) if noticia.get("fecha") else ahora()
            except Exception:
                _f = ahora()
            _M = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]
            x["fecha_nota"] = "%d %s %d" % (_f.day, _M[_f.month - 1], _f.year)
        if x["visual"] == "clip":
            from . import clips
            cl = clips.catalogo().get(b.get("clip"), {})
            x.update(quien=cl.get("quien", ""), canal=cl.get("canal", ""), texto=b.get("texto_parte") or cl.get("texto", ""),
                     entrevistador=cl.get("entrevistador", ""), _nombrados=b.get("_nombrados", []),
                     credito=clips.credito(cl) + (" (YouTube)" if cl.get("url") else ""))   # programa + fecha
        beats.append(x)
    # el bloque 0 empieza "antes" del video: para el motor usa t0 = -1 pero mostramos sus animaciones como ya hechas
    otros = len(noticia.get("fuentes", [])) - 1
    fuente = noticia["fuente"] + (" y %d más" % otros if otros > 0 else "")
    return {"id": rid, "dur": fin, "tema": tema, "marca": c["marca"], "fuente": fuente, "gancho_pantalla": g.get("gancho_pantalla", ""),
            "serie": g.get("_serie", ""),
            "estilo": c["video"].get("estilo", "serio"),
            "words": palabras, "beats": beats}


def eventos_sonido(spec):
    ev = []
    if spec.get("estilo") == "serio":
        # un sonido, un propósito: un "pip" corto SOLO cuando entra un dato, una cifra o una comparación; nada en cada corte
        ult = -99
        for b in spec["beats"][1:]:
            if b.get("visual") in ("dato", "comparacion") and b["t0"] - ult > 6:
                ev.append(("pip", b["t0"] + 0.05)); ult = b["t0"]
        # un soplido muy suave acompaña cada cambio de imagen (el oído "ve" la transición; no compite con la voz)
        ult = -99
        for b in spec["beats"]:
            if not b.get("img") or b.get("visual") == "clip":
                continue
            a0, n = max(0.0, b["t0"]), 1 + len(b.get("extra") or [])
            for k in range(n):
                t = a0 + (b["t1"] - a0) * k / n
                if t > 0.3 and t - ult > 1.2 and len(ev) < 100 and not any(abs(t - x) < 0.4 for _, x in ev):
                    ev.append(("aire", t - 0.1)); ult = t
        return sorted(ev, key=lambda e: e[1])
    for b in spec["beats"][1:]:
        ev.append(("whoosh", b["t0"] - 0.12))
        if b.get("visual") == "ironia" and b.get("sello"):
            d = max(.5, b["t1"] - b["t0"])
            ev.append(("golpe", b["t0"] + min(d * .55, 1.4)))
        if b.get("visual") == "lista":
            n = len(b.get("items", [])[:4]); d = max(.5, b["t1"] - b["t0"])
            ev += [("pop", b["t0"] + i * min(.7, d * .8 / max(1, n))) for i in range(n)]
    return ev



def _cara_rival(rid, g, c):
    """Ruta (relativa a motor/) de una foto libre y verificada de la figura pública que representa al OTRO LADO de la
    noticia (quien la critica o la sufre), o None. La IA elige el nombre; la foto sale de fx.caras (Wikidata/Commons)."""
    try:
        from .portadas import _gemini_vision
        n = g.get("noticia") or {}
        tema = "%s. %s" % (n.get("titulo", "") if isinstance(n, dict) else str(n), g.get("tesis", ""))
        ya = ", ".join(g.get("personas") or [])
        pedido = ("Noticia argentina: «%s». Ya aparece: %s.\nPara la portada del video necesito la CARA DEL OTRO LADO: la figura "
                  "pública argentina más conocida que encarna a quienes critican, resisten o sufren esta medida (por ejemplo, para "
                  "los gremios docentes, Roberto Baradel; para la CGT, su secretario general). Tiene que ser una persona real, "
                  "conocida y directamente relacionada con ESTE tema. Si no hay una clara, NADIE.\nRespondé SOLO un JSON "
                  "{\"nombre\": \"Nombre Apellido\" o \"NADIE\", \"motivo\": \"...\"}" % (tema[:400], ya or "nadie"))
        txt = _gemini_vision([{"text": pedido}], c)
        m = re.search(r"\{.*\}", txt or "", re.S)
        nombre = (json.loads(m.group(0)).get("nombre") or "").strip() if m else ""
        if not nombre or nombre.upper() == "NADIE" or len(nombre.split()) < 2:
            return None
        if any(norm(nombre.split()[-1]) in norm(p) for p in (g.get("personas") or [])):
            return None
        from fx import caras
        from . import bancos
        k = caras.buscar(nombre)
        v = bancos.catalogo().get(k) if k else None
        ruta = os.path.join(RAIZ, v["archivo"]) if v else ""
        if not ruta or not os.path.exists(ruta):
            log("Portada: no encontré foto libre de %s" % nombre)
            return None
        import shutil
        os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
        dest = os.path.join(MOTOR, "spec", "rival_%s%s" % (rid, os.path.splitext(ruta)[1].lower() or ".jpg"))
        shutil.copyfile(ruta, dest)
        log("Portada: abajo va %s (el otro lado de la noticia)" % nombre)
        return "spec/" + os.path.basename(dest)
    except Exception as e:
        log("Portada: sin cara del otro lado (%s)" % str(e)[:100])
        return None


def portada_reel(rid, spec, g, c, destino, _intento=0, _evitar=()):
    """PORTADA VERTICAL DEL REEL (Instagram, Facebook y YouTube Shorts): la misma lógica que las miniaturas de YouTube de
    los canales que más crecen. Foto REAL grande de la persona con emoción, la otra persona o la escena del tema, flecha
    amarilla, texto gigante (amarillo + blanco) en la franja del medio (la que se ve también en la grilla 4:5 del perfil)
    y el marco del color del canal. Varía según el reel: cara arriba o abajo, flecha o círculo."""
    import hashlib, pathlib, html as H
    from playwright.sync_api import sync_playwright
    sl = []
    for b in spec.get("beats", []):
        if b.get("img") and b.get("visual") != "clip":
            sl.append((b["img"], b.get("img_persona", True)))
        for e in b.get("extra") or []:
            if e.get("tipo") != "toma":
                sl.append((e["src"], e.get("persona", True)))
    sl = [(s, pe) for s, pe in sl if s not in _evitar]
    caras = [s for s, pe in sl if pe]
    escenas = [s for s, pe in sl if not pe]
    if _intento:   # segunda vuelta (la IA objetó la primera): solo una cara de la biblioteca propia, sin escena ni fotos bajadas
        caras = [s for s in caras if not os.path.basename(s).startswith("auto-")] or caras
        escenas = []
    if not caras:
        return False
    cara = caras[0]
    # no siempre dos caras: muchas veces va la cara + lo que se nombra en el video (la celda, los billetes, el Congreso)
    segunda = next((s for s in caras[1:] if s != cara), None)
    if not segunda and not _intento:
        # 10/12 (dueño): las portadas con DOS imágenes (arriba y abajo) son las que más vistas sacan ("Cristina y su ancla"
        # 1.874, "¿Atletismo olímpico…?" 1.403 contra 98 de una sola cara). Si el guion no trae otra persona, va la cara
        # del OTRO LADO de la noticia (los gremios docentes → Baradel), con foto libre verificada.
        segunda = _cara_rival(rid, g, c)
    k0 = int(hashlib.md5((rid + "x").encode()).hexdigest(), 16)
    if escenas and not segunda:
        otro = escenas[0]
    else:
        otro = segunda or (escenas[0] if escenas else None)
    if _intento:
        otro = None
    gb = next((b for b in spec.get("beats", []) if b.get("visual") == "gancho"), {})
    texto = str(gb.get("pantalla") or g.get("gancho_pantalla") or "").upper()[:48]
    sub = str(gb.get("tag") or "").upper()[:34]
    if not texto:
        return False
    L = c.get("largo") or {}
    acento, marco = L.get("mini_acento", "#FFD400"), L.get("mini_marco", "#FFD400")
    k = int(hashlib.md5(rid.encode()).hexdigest(), 16)
    estilo = ["arriba", "abajo"][k % 2] if otro else "sola"
    marca = ["flecha", "circulo"][(k // 2) % 2] if otro else ""
    if marca == "circulo" and otro in escenas and estilo != "abajo":
        marca = "flecha"
    a, bb = (cara, otro) if estilo != "abajo" else (otro, cara)
    css = """@font-face{font-family:Anton;src:url(fuentes/anton.ttf)}
*{margin:0;padding:0;box-sizing:border-box}html,body{width:1080px;height:1920px;overflow:hidden;background:#0a0a0a}
.ph{position:absolute;left:0;right:0;overflow:hidden}.ph i{position:absolute;inset:0;background-size:cover;background-position:50% 22%;
 filter:saturate(1.35) contrast(1.15) brightness(1.05);transform:scale(1.08);transform-origin:50% 25%}
#a{top:0;height:1080px;-webkit-mask-image:linear-gradient(180deg,#000 80%,transparent)}
#b{top:1200px;height:720px;-webkit-mask-image:linear-gradient(0deg,#000 82%,transparent)}
#fondo{position:absolute;inset:0;background-size:cover;background-position:center;filter:blur(14px) brightness(.4) saturate(1.3);transform:scale(1.1)}
#banda{position:absolute;left:0;right:0;top:760px;height:600px;background:linear-gradient(180deg,transparent,rgba(0,0,0,.82) 30%,rgba(0,0,0,.82) 70%,transparent)}
#t{position:absolute;left:60px;right:60px;top:850px;text-align:center;font-family:Anton;text-transform:uppercase;line-height:1;
 -webkit-text-stroke:16px #000;paint-order:stroke fill;text-shadow:0 12px 0 rgba(0,0,0,.7)}
#t .x{display:block;color:ACENTO;font-size:170px}#t .y{display:block;color:#fff;font-size:86px;margin-top:14px}
#marco{position:absolute;inset:0;border:16px solid MARCO}
#logo{position:absolute;right:44px;top:44px;width:120px;height:120px;border-radius:50%;border:5px solid #fff;box-shadow:0 6px 18px rgba(0,0,0,.6)}
#fl{position:absolute;width:300px;height:180px;filter:drop-shadow(0 10px 0 rgba(0,0,0,.55))}
#circ{position:absolute;left:290px;width:500px;height:500px;border-radius:50%;border:18px solid #E3141B;box-shadow:0 0 0 7px #000,inset 0 0 0 7px #000}"""
    css = css.replace("ACENTO", acento).replace("MARCO", marco)
    if marca == "flecha":   # señala la foto de abajo desde la franja del texto
        mk = ('<svg id="fl" style="right:90px;top:1230px;transform:rotate(55deg)" viewBox="0 0 250 150"><path d="M10 40 L170 70 L160 30 L240 95 '
              'L145 140 L155 100 L5 75 Z" fill="%s" stroke="#000" stroke-width="9" stroke-linejoin="round"/></svg>' % acento)
    elif marca == "circulo":
        mk = '<div id="circ" style="top:1310px"></div>'
    else:
        mk = ""
    from . import imagenes
    from .largo import ENCUADRE_JS
    def dc(src, ty, z=.40):   # dónde está la cara: el encuadre la pone arriba del texto (panel de arriba) o abajo de él (panel de abajo)
        f = imagenes.cara(os.path.join(MOTOR, src)) if src else None
        return (' data-f="%s" data-ty="%s" data-z="%s"' % (",".join(str(x) for x in f), ty, z)) if f else ""
    cuerpo = ('<div id="fondo" style="background-image:url(%s)"></div>' % (bb or a)) + ('<div class="ph" id="a"><i style="background-image:url(%s)"%s></i></div>' % (a, dc(a, .40))) + \
        (('<div class="ph" id="b"><i style="background-image:url(%s)"%s></i></div>' % (bb, dc(bb, .50))) if bb else "") + \
        '<div id="banda"></div>' + mk + '<div id="t"><span class="x">%s</span>%s</div>' % (H.escape(texto), ('<span class="y">%s</span>' % H.escape(sub)) if sub else "") + \
        '<img id="logo" src="logo.png"><div id="marco"></div>'
    js = """<script>const t=document.getElementById('t'),x=t.querySelector('.x');let f=170;while(f>90&&x.offsetHeight>380){f-=6;x.style.fontSize=f+'px'}
const y=t.querySelector('.y');if(y){let g=86;y.style.whiteSpace='nowrap';while(g>44&&y.scrollWidth>t.clientWidth){g-=4;y.style.fontSize=g+'px'}}
""" + ENCUADRE_JS + "</script>"
    pag = os.path.join(MOTOR, "_portada_%s.html" % rid)
    open(pag, "w", encoding="utf-8").write('<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body class="%s">%s%s</body></html>'
                                           % (css, estilo, cuerpo, js))
    try:
        with sync_playwright() as p:
            chrome = os.environ.get("CHROME", "/usr/bin/google-chrome")
            br = p.chromium.launch(executable_path=chrome if os.path.exists(chrome) else None, args=["--allow-file-access-from-files"])
            pg = br.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto(pathlib.Path(pag).resolve().as_uri())
            pg.wait_for_timeout(900)
            pg.screenshot(path=destino, type="jpeg", quality=90)
            br.close()
    finally:
        os.remove(pag)
    ok, motivo = revisar_portada(destino, texto, c)
    if ok is True:      # doble verificación: una segunda revisión independiente (otro modelo) tiene que estar de acuerdo
        ok, motivo = revisar_portada(destino, texto, c, salto=1)
    if ok is not True:  # objetada o sin poder revisarse: no se publica una portada sin confirmar
        log("🚫 Portada %s (%s)%s" % ("objetada por la IA" if ok is False else "sin confirmar", motivo, ": pruebo una más simple" if not _intento else ": va sin portada propia"))
        if not _intento:
            return portada_reel(rid, spec, g, c, destino, 1, set(_evitar) | {a, bb})
        try:
            os.remove(destino)
        except OSError:
            pass
        return False
    log("Portada del reel: %s · %s" % (estilo, marca or "sin marca"))
    return True


def revisar_portada(ruta, texto, c, salto=0):
    """La IA mira la portada terminada antes de publicarla (09/12: salió una con el cartel de desaparecidos de 'Nunca Más'
    y un homónimo en un reel de humor). (True|False|None, motivo)."""
    try:
        import base64
        from PIL import Image
        from io import BytesIO
        from .portadas import _gemini_vision
        im = Image.open(ruta).convert("RGB"); im.thumbnail((540, 960))
        buf = BytesIO(); im.save(buf, "JPEG", quality=82)
        pedido = ("Sos el editor de una página de humor político. Esta es la portada de un video. Texto de la portada: «%s».\n"
                  "Respondé SOLO un JSON {\"ok\": true|false, \"motivo\": \"...\"}. ok=false si: muestra víctimas, desaparecidos, "
                  "carteles de derechos humanos o de 'Nunca Más', memoriales, fotos de gente fallecida, muerte, heridos, tragedias, "
                  "niños, desnudos o símbolos de odio; si puede resultar ofensiva o de mal gusto para un público general; si el texto "
                  "tiene errores de ortografía en nombres conocidos; si alguna foto está espejada o al revés (carteles o letras invertidas); o si la cara marcada no corresponde a lo que dice el texto. "
                  "Una crítica política dura a un político con su foto real SÍ está bien." % texto)
        txt = _gemini_vision([{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
                              {"text": pedido}], c, salto=salto)
        m = re.search(r"\{.*\}", txt, re.S)
        j = json.loads(m.group(0)) if m else {}
        if "ok" not in j:
            return None, "sin respuesta clara"
        return bool(j["ok"]), str(j.get("motivo", ""))[:160]
    except Exception as e:
        log("No pude revisar la portada: %s" % str(e)[:120])
        return None, str(e)[:80]

def render(rid, spec, audio, destino, ancho=1080, alto=1920, fps=None):
    fps = fps or FPS
    from playwright.sync_api import sync_playwright
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    if "idioma" not in spec:          # 12/12: el motor pone sus textos y números en el idioma del canal
        from fx import canal
        c0 = cfg()
        spec = dict(spec, idioma=canal.idioma(c0), marca=spec.get("marca") or c0.get("marca", ""))
    with open(os.path.join(MOTOR, "spec", rid + ".js"), "w", encoding="utf-8") as f:
        f.write("window.SPEC=" + json.dumps(spec, ensure_ascii=False) + ";")
    pagina = os.path.join(MOTOR, "_%s.html" % rid)
    open(pagina, "w", encoding="utf-8").write(open(os.path.join(MOTOR, "vara.html"), encoding="utf-8").read().replace("__ID__", rid))
    chrome = os.environ.get("CHROME", "/usr/bin/google-chrome")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-i", "-"]
    cmd += (["-i", audio, "-map", "0:v", "-map", "1:a", "-c:a", "copy", "-shortest"] if audio else [])
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "6000k", "-bufsize", "12000k",
            "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart", destino]
    errores = []
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome if os.path.exists(chrome) else None, args=["--allow-file-access-from-files"])
        pg = b.new_page(viewport={"width": ancho, "height": alto})
        pg.on("pageerror", lambda e: errores.append(str(e)))
        pg.goto(__import__("pathlib").Path(pagina).resolve().as_uri())
        pg.wait_for_function("window.__ready === true", timeout=30000)
        if errores:
            b.close()
            raise RuntimeError("Error en el motor: %s" % errores[:3])
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for i in range(int(spec["dur"] * fps) + 1):
            pg.evaluate("render(%f)" % (i / fps))
            ff.stdin.write(pg.screenshot(type="jpeg", quality=90))
        pg.evaluate("render(0.4)")
        pg.screenshot(path=destino.replace(".mp4", ".jpg"), type="jpeg", quality=88)
        ff.stdin.close(); ff.wait()
        b.close()
    os.remove(pagina)
    if errores:
        raise RuntimeError("Error en el motor: %s" % errores[:3])
    if ff.returncode:
        raise RuntimeError("ffmpeg falló al armar el video")


# ---------------------------------------------------------------------------
def caption(g, noticia, c):
    from .comun import hashtags_finales
    tags = hashtags_finales(g.get("hashtags"), c["hashtags"], c.get("marca"))   # máximo 5 (Instagram), siempre con el de la marca
    otros = [f for f in noticia.get("fuentes", []) if f != noticia["fuente"]][:2]
    fuente = noticia["fuente"] + (", " + ", ".join(otros) if otros else "")
    audios = []
    try:
        from . import clips
        cc = clips.catalogo()
        for b in g.get("beats", []):
            if b.get("visual") == "clip" and b.get("clip") in cc:
                x = cc[b["clip"]]
                audios.append(clips.credito(x, "🎧 Audio: ") + ((" · " + x["url"]) if x.get("url") else ""))   # programa + fecha
    except Exception:
        pass
    rot = _rotulos(c)
    audios = [a.replace("🎧 Audio: ", rot["audio"], 1) for a in audios]
    return "\n".join([g.get("caption", "").strip()] + _promo_largo(noticia) + ["", rot["fuente"] + fuente] + audios + ["", " ".join(tags[:5])])


def _rotulos(c):
    """Rótulos del texto de la publicación en el idioma del canal (13/12: Roasted salía con «Fuente:» en castellano)."""
    try:
        from fx import canal
        if canal.idioma(c) == "en":
            return {"fuente": "📰 Source: ", "audio": "🎧 Audio: "}
    except Exception:
        pass
    return {"fuente": "📰 Fuente: ", "audio": "🎧 Audio: "}


def _promo_largo(noticia):
    """Si hoy sale un episodio largo que cuenta esta misma historia, el reel lo anuncia (el largo paga mucho más por vista).
    No pide compartir ni comentar: solo avisa dónde está la historia completa."""
    try:
        from . import largo
        from .comun import desde_iso
        pal = lambda t: {w for w in re.findall(r"[a-z]{5,}", norm(t))}
        mia = pal(noticia.get("titulo", ""))
        for v in largo.leer().get("videos", {}).values():
            cuando = v.get("programado")
            if not cuando or v.get("prueba") or not v.get("facebook_id"):
                continue
            t = desde_iso(cuando)
            if t.date() != ahora().date() or t <= ahora():
                continue
            for h in v.get("historias", []):
                otra = pal(h)
                if mia and otra and len(mia & otra) / min(len(mia), len(otra)) >= 0.4:
                    otras = len(v.get("historias", [])) - 1
                    return ["", "🎬 La historia completa%s, hoy a las %s en el video largo de nuestra página de Facebook."
                            % ((" (y otras %d)" % otras) if otras > 0 else "", t.strftime("%H:%M"))]
    except Exception as e:
        log("Promo del episodio largo no disponible:", str(e)[:100])
    return []


def noticia_prueba():
    return [{"id": "prueba", "titulo": "La inflación de noviembre fue de 1,9% y acumula 24,8% en el año, la más baja desde 2017",
             "resumen": "El INDEC informó que el índice de precios al consumidor subió 1,9% en noviembre. La CGT y el kirchnerismo cuestionaron el dato.",
             "fuente": "Infobae", "fuentes": ["Infobae", "La Nación", "Clarín", "Ámbito", "Perfil"], "link": "https://www.infobae.com",
             "fecha": iso(), "tema": "economia", "otros_titulos": ["Inflación: 1,9% en noviembre según el INDEC"], "puntaje": 0.9}]


def producir_uno(c, est, hora, programado, prueba=False, muestra=False, forzar_cands=None, guion_dado=None, extra=None):
    """forzar_cands: usar esas noticias (modo ola). guion_dado: (guion, noticia, info) ya escrito (resumen semanal)."""
    if prueba or muestra:        # prueba/muestra no se publican: no gastan verificaciones de fotos de los clips
        os.environ["VL_PRUEBA"] = "1"
    else:
        os.environ.pop("VL_PRUEBA", None)
    if forzar_cands or guion_dado:
        cands = list(forzar_cands or [guion_dado[1]])
    elif prueba:
        cands = noticia_prueba()
    else:
        datos = leer_json(NOTICIAS, {"items": []})
        # cada reel sale con las noticias de la última hora: si la búsqueda tiene más de 75 minutos, se rehace ANTES de elegir.
        # (antes el límite era 3 h: el reel de la tarde podía salir con lo que se sabía a media mañana)
        frescura = float(c.get("noticias", {}).get("max_minutos", 75)) * 60
        if not datos.get("actualizado") or (ahora() - desde_iso(datos["actualizado"])).total_seconds() > frescura:
            noticias.main()
        cands = noticias.candidatas(est)
        try:     # lo que suena en las radios sube; lo que ya se repitió baja (antes solo contaban los diarios)
            from . import temario
            cands = temario.ajustar(cands, est, c)
        except Exception as e:
            log("Temario no aplicado:", str(e)[:150])
    if not prueba:
        try:     # fragmentos cuya ficha se perdió por un guardado simultáneo: se reponen desde el historial
            from . import fusionar
            fusionar.recuperar()
        except Exception as e:
            log("Recuperación de fragmentos no aplicada:", str(e)[:120])
    from . import imagenes
    try:
        cat = imagenes.preparar()
    except Exception as e:
        log("Imágenes no disponibles:", e); cat = {}
    try:
        from . import clips
        clips.propios(c)
        if not prueba:
            clips.buscar_nuevos(c, maximo=1, presupuesto_seg=240)
    except Exception as e:
        log("Clips no disponibles:", str(e)[:150])
    elec = guion.elegir_estilo(est, c)
    # 09/12: un formato fijo por horario (mañana = golpe de datos, mediodía = audio real) en vez de una sola fórmula para todo
    _fmt = os.environ.get("VL_FORMATO") or ((c["video"].get("formato_por_horario") or {}).get(hora) if not (forzar_cands or guion_dado) else None)
    if _fmt:
        _ok = True
        if _fmt == "clip" and not guion._hay_clips():
            _ok = False
        if _fmt == "antes_ahora" and not guion.datos_frescos(est)[0]:
            _ok = False
        if _ok:
            elec["angulo"] = _fmt
            log("Formato del horario %s: %s" % (hora, _fmt))
    if forzar_cands and not guion_dado:
        # modo ola: si trae fragmento del mismo tema, va con audio real; si no, nunca se marca como 'clip' (antes salía
        # marcado como audio real sin ningún fragmento)
        if cands and cands[0].get("clip_obligatorio"):
            elec["angulo"] = "clip"
        elif elec.get("angulo") == "clip":
            elec["angulo"] = "noticia"
    if elec.get("angulo") == "clip" and not (forzar_cands or guion_dado or prueba):
        try:     # reel de audio real: se arma ALREDEDOR del mejor fragmento (antes el tema ya estaba elegido y el clip quedaba afuera)
            from . import temario
            cc = temario.con_clip(cands, c)
            if cc:
                cands = cc
        except Exception as e:
            log("Temario con clip no aplicado:", str(e)[:150])
    elec["imagenes"] = "con"   # decisión del dueño: siempre con imágenes de apoyo (propias o de bancos libres)
    # día flojo de noticias: en vez de un reel tibio, (11/12, dueño) lo mejor que se dijo al aire en las radios y la TV
    # desde anoche (los programas políticos nocturnos); si tampoco hay un fragmento bueno, humor (cuentito o chiste sobre un condenado K)
    flojas = not (forzar_cands or guion_dado) and (not cands or max(n.get("puntaje", 0) for n in cands) < c["noticias"].get("puntaje_minimo_noticia", 0.35))
    # 11/12 (dueño), REGLA: lo PRIORITARIO sale de la radio y la TV (el guion sobre audio real sale mejor y se aprende);
    # los diarios quedan de respaldo. Va primero lo mejor de la franja anterior (anoche → mañana, mañana → siesta,
    # tarde → noche); si no hay nada de esa franja, lo mejor de las últimas 24 h. Solo material de nota 7 o más (las radios
    # con cámara, solo con su video: lo filtra clips.ranking). Entre los fragmentos, sube lo que más le funcionó a su canal.
    if not (forzar_cands or guion_dado or prueba) and elec.get("angulo") != "clip":
        try:
            from . import clips as _cl, temario
            ventana = float((c.get("clips") or {}).get("ventana_franja_horas", 10))
            rk = [x for x in _cl.ranking() if float(x[1].get("nota") or 0) >= 7]
            top = [x for x in rk if _cl.edad_horas(x[1]) <= ventana][:1] or [x for x in rk if _cl.edad_horas(x[1]) <= 24][:1]
            if top:
                cc = temario.con_clip(cands, c)
                if cc:
                    v = top[0][1]
                    cands, elec["angulo"], flojas = cc, "clip", False
                    log("Radio/TV primero: el reel sale de lo dicho al aire (%s · nota %s%s)" % (
                        v.get("canal", "")[:40], v.get("nota"), (" · x%.1f en su canal" % float(v["rinde"])) if v.get("rinde") else ""))
            else:
                log("Radio/TV primero: no hay fragmento de nota 7+ disponible → noticia de los diarios")
        except Exception as e:
            log("Radio/TV primero no aplicado:", str(e)[:120])
    if flojas and not prueba:
        try:
            from . import temario
            cc = temario.con_clip(cands, c)
            if cc:
                cands, elec["angulo"], flojas = cc, "clip", False
                log("Noticias flojas: este reel sale de lo que se dijo al aire (radio/TV desde anoche)")
        except Exception as e:
            log("Sin fragmento de radio/TV para el día flojo:", str(e)[:120])
    if flojas:
        elec["angulo"] = "cuento"
        log("Noticias flojas: este reel va de humor (cuento/chiste)")
        if not cands:
            cands = [{"id": "humor-" + ahora().strftime("%Y%m%d%H"), "titulo": "Vara Libertaria", "fuente": "Vara Libertaria",
                      "fuentes": ["Vara Libertaria"], "tema": "kirchnerismo", "resumen": "", "otros_titulos": [], "link": "", "puntaje": 0}]
    if guion_dado:
        g, n, info = guion_dado
        elec["angulo"] = (extra or {}).get("tipo", "semanal")
    elif prueba and os.environ.get("VL_GUION_JSON"):      # guion de ejemplo para ver todas las animaciones
        g = json.load(open(os.environ["VL_GUION_JSON"], encoding="utf-8"))
        n, info = cands[0], {"motor": "ejemplo"}
        pr = guion.verificar(g, n, elec["duracion"], c)
        log("Verificador del ejemplo:", pr or "OK")
    elif prueba and not os.environ.get("GEMINI_API_KEY"):
        g, n, info = guion.plantilla(cands[0], elec), cands[0], {"motor": "plantilla"}
    else:
        g, n, info = guion.escribir(est, cands, elec, c, permitir_plantilla=prueba or muestra)
    rid = ahora().strftime("%Y%m%d-%H%M%S") + "-" + slug(n["titulo"], 30)
    os.makedirs(SALIDA, exist_ok=True)
    from . import voz as _voz
    voces = list(c["voz"]["voces"])
    if _voz.gemini_disponible(c) and not prueba:
        voces = ["gemini:" + v for v in c["voz"]["gemini_tts"].get("voces", [])] or voces
    voz_id = aprender.elegir(est, "voz", voces) if len(voces) > 1 else voces[0]
    if not prueba and not muestra and not voz_id.startswith("gemini:"):
        from .voz import VozNoNatural
        raise VozNoNatural("no hay voz actuada de Google disponible (sin clave o desactivada): no se publica con voz robótica")
    tema = os.environ.get("VL_TEMA") or aprender.elegir(est, "tema_visual", c["video"]["temas_visuales"])
    ep = None
    if not (guion_dado or forzar_cands or muestra):   # el capítulo diario de la serie fija (sello, cierre y número)
        try:
            from . import serie
            ep = serie.episodio(c, est, hora, prueba)
            if ep:
                serie.aplicar(g, ep, c)
                log("Serie: este reel es %s Nº %d" % (ep["nombre"], ep["n"]))
        except Exception as e:
            ep = None
            log("Serie no aplicada:", str(e)[:150])
    if not guion_dado:
        marcar_titular(g, n, c)
    partes, palabras, tiempos, fin = grabar(g, voz_id, rid, c, sin_voz=prueba and not _hay_tts())
    if not prueba and not muestra:
        # último control: cada foto la confirman DOS revisiones independientes (que sea la persona correcta, que tenga que ver
        # con lo que se dice, nada ofensivo). Regla del dueño: lo que no está corroborado NO se publica. Si la verificación
        # no se puede hacer, el reel sale sin fotos (las tomas de video ya vienen aprobadas por la IA y por el dueño).
        try:
            from . import imagenes as _im
            if not os.environ.get("GEMINI_API_KEY"):
                raise RuntimeError("sin clave de IA para verificar")
            _im.verificar_fotos(g, _im.catalogo(), c, n.get("titulo", ""))
        except Exception as e:
            log("🔍 Verificación de fotos no disponible (%s): el reel sale SIN fotos" % str(e)[:150])
            for _b in g.get("beats", []):
                if not str(_b.get("imagen", "")).startswith("toma-"):
                    _b.pop("imagen", None)
                _b["extras"] = [x for x in (_b.get("extras") or []) if str(x).startswith("toma-")] or None
                if not _b["extras"]:
                    _b.pop("extras")
    if not prueba:
        # 09/12 (pedido del dueño): un bloque sin foto buena recibe un dibujo profesional verificado (escenas y objetos,
        # nunca caras de personas reales) en vez de repetir la foto del bloque anterior.
        try:
            from . import dibujos
            dibujos.rellenar(g, c, n.get("titulo", ""))
        except Exception as e:
            log("🎨 Dibujos no disponibles:", str(e)[:150])
    spec = armar_spec(rid, g, n, tiempos, palabras, fin, tema, c)
    cat = imagenes.catalogo()   # incluye las fotos de apoyo que se bajaron para este guion
    rutas = imagenes.copiar_al_motor(rid, g, cat) if cat else {}
    if not prueba and not muestra:
        try:
            imagenes.marcar_usadas(g)
        except Exception as e:
            log("No pude anotar las fotos usadas:", e)
    for b in spec["beats"]:
        if b.get("imagen") in rutas:
            b["img"], b["img_tipo"] = rutas[b["imagen"]], cat[b["imagen"]]["tipo"]
            b["extra"] = imagenes.extras_spec(b, rutas, cat)
            b["img_persona"] = bool(imagenes.persona_de(b["imagen"], cat))   # personas en marco; escenas y lugares a pantalla completa
            b["img_cara"] = imagenes.cara(os.path.join(MOTOR, b["img"])) if b["img_persona"] else None   # encuadre centrado en la cara
            if cat[b["imagen"]].get("credito"):
                b["credito"] = cat[b["imagen"]]["credito"]
    # 09/12: ningún bloque queda con el fondo vacío: si no tiene foto propia, sigue la del bloque anterior (o la del siguiente)
    _conf = [b for b in spec["beats"] if b.get("visual") != "clip"]
    _campos = ("img", "img_tipo", "img_persona", "img_cara", "credito")
    for k, b in enumerate(_conf):
        if not b.get("img"):
            src = next((x for x in reversed(_conf[:k]) if x.get("img")), None) or next((x for x in _conf[k + 1:] if x.get("img")), None)
            if src:
                for f in _campos:
                    if src.get(f) is not None:
                        b[f] = src[f]
    for b in spec["beats"]:
        if b.get("visual") != "clip":
            continue
        try:
            cat = _fotos_clip(rid, b, cat)
        except Exception as e:
            log("Fotos del clip: %s" % str(e)[:150])
        b.pop("_nombrados", None)
    if not prueba and not muestra:
        try:
            from . import clips
            for b in g["beats"]:
                if b.get("visual") == "clip":
                    clips.marcar_usado(b.get("clip"))
        except Exception:
            pass
    audio = os.path.join(SALIDA, rid + ".m4a")
    musica = armar_audio(partes, eventos_sonido(spec), fin, audio, c)
    video = os.path.join(SALIDA, rid + ".mp4")
    t0 = time.time()
    render(rid, spec, audio, video)
    try:   # portada del reel con la misma lógica que las miniaturas de YouTube (reemplaza el cuadro suelto)
        portada_ok = portada_reel(rid, spec, g, c, video.replace(".mp4", ".jpg"))
    except Exception as e:
        portada_ok = False
        log("Portada del reel no armada:", str(e)[:150])
    for p, _ in partes:
        os.remove(p)
    os.remove(audio)
    dur_real = aprender.bucket_duracion(fin, c)
    brazos = [["tema", n["tema"]], ["tono", elec["tono"]], ["gancho_tipo", elec["gancho"]], ["cierre", elec["cierre"]],
              ["duracion", dur_real], ["hora", hora], ["voz", voz_id], ["tema_visual", tema],
              ["angulo", elec.get("angulo", "noticia")]]
    if cat:
        brazos.append(["imagenes", "con" if rutas else "sin"])
    brazos += [["tecnica", t] for t in (g.get("_tecnicas") or [])]     # 09/12: qué técnica rinde (aprender → aplicar → medir)
    if guion_dado:   # el resumen semanal no ensucia el aprendizaje de los reels comunes
        brazos = [["angulo", elec["angulo"]]]
    for gr, k in brazos:
        aprender.marcar_uso(est, gr, k)
    trial = c["trial_reels"]["activo"] and random.SystemRandom().random() < c["trial_reels"]["proporcion"]
    modo = c["aprobacion"]["modo"]
    est["reels"][rid] = {
        "id": rid, "estado": "muestra" if muestra else ("aprobado" if modo == "automatico" else "pendiente"), "creado": iso(), "programado": iso(programado),
        "hora": hora, "noticia": {k: n.get(k) for k in ("id", "titulo", "fuente", "fuentes", "link", "tema")},
        "guion": g, "estilo": elec, "motor_guion": info.get("motor"), "voz": voz_id, "tema_visual": tema, "duracion": fin,
        "potencial": n.get("puntaje"), "caption": caption(g, n, c), "titulo_youtube": (g.get("titulo_youtube") or n["titulo"])[:95], "trial": trial, "plan_b": True,
        "musica": musica, "brazos": brazos, "prueba": prueba, "portada": bool(portada_ok),
    }
    if ep:
        from . import serie
        est["reels"][rid].update(serie=ep["n"], caption=serie.caption(est["reels"][rid]["caption"], ep, c),
                                 titulo_youtube=serie.titulo_yt(est["reels"][rid]["titulo_youtube"], ep, c))
    if extra:
        est["reels"][rid].update(extra)
    if n.get("id") and not muestra:
        est["usadas"] = (est.get("usadas", []) + [n["id"]])[-300:]
    log("Reel %s listo (%.1f s, render %d s, guion: %s) para las %s · %s" % (rid, fin, time.time() - t0, info.get("motor"), hora, n["titulo"][:80]))
    return rid


def _hay_tts():
    try:
        import edge_tts  # noqa
        return True
    except ImportError:
        return False


def main():
    c, est = cfg(), leer_estado()
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if c.get("pausado") and arg != "prueba":
        log("Sistema en pausa (config.json → \"pausado\": true)."); return None
    if arg in ("ahora", "prueba", "muestra"):
        hora, dt = ahora().strftime("%H:%M"), ahora() + datetime.timedelta(minutes=5)
    else:
        hora, dt = proximo_horario(c, est)
        if not hora:
            log("No hay horarios libres en las próximas horas."); return None
        from .agenda import TOPE_HORAS
        if (dt - ahora()).total_seconds() > TOPE_HORAS * 3600:
            log("El próximo horario (%s) está lejos: lo produzco más tarde, con noticias más frescas." % dt.strftime("%d/%m %H:%M")); return None
    from . import voz as voz_mod
    try:
        rid = producir_uno(c, est, hora, dt, prueba=(arg == "prueba"), muestra=(arg == "muestra"))
    except voz_mod.VozNoNatural as e:
        log("🎙️ Sin voz natural confirmada (%s). No publico un reel con voz robótica: se reintenta en el próximo turno." % e)
        est.setdefault("avisos", []).append({"fecha": iso(), "tipo": "sin_voz_natural", "detalle": str(e)[:300]})
        est["avisos"] = est["avisos"][-50:]
        guardar_estado(est)
        return None
    except guion.SinIA as e:
        log("La IA de guiones no respondió (%s). No publico un reel de plantilla: se reintenta en el próximo turno." % e)
        est.setdefault("avisos", []).append({"fecha": iso(), "tipo": "sin_ia", "detalle": str(e)[:300]})
        est["avisos"] = est["avisos"][-50:]
        guardar_estado(est)
        return None
    guardar_estado(est)
    return rid


if __name__ == "__main__":
    main()
