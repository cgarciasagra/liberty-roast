# -*- coding: utf-8 -*-
"""
ESCUCHA · radio en vivo y podcasts → MAPA DE ARGUMENTOS + clips reales
=======================================================================
Antes: de cada media hora de radio se guardaba UNA frase y la transcripción se tiraba. Los guiones salían de titulares.
Ahora: la IA ESCUCHA el audio (oye el tono, la ironía, quién interrumpe a quién) y de cada tramo de 20 minutos saca:
  · RESUMEN del tramo,
  · MOMENTOS: frases fuertes, peleas, contradicciones, confesiones, datos, chicanas, con el minuto exacto, quién lo dijo,
    a quién indigna y una nota de 1 a 10,
  · ARGUMENTOS: las tesis que se discutieron, a favor y en contra, con los datos que se citaron.
Todo queda guardado en datos/mapa/AAAA-MM-DD.jsonl (14 días): es la "sala de material" de la que salen los guiones.
Los momentos de nota alta se recortan como clips (con los tiempos de cada palabra, para los subtítulos) y entran al
mismo catálogo de clips de siempre (clips/_auto/indice.json): lo demás del sistema los sigue usando igual.
Si la IA no tiene cupo, se usa el método anterior (Whisper + elegir frase) para no perder el programa.

Uso:  python -m fx.escucha radio        (graba completos los programas que empiezan ahora)
      python -m fx.escucha podcasts     (episodios nuevos de los podcasts, repartidos en VL_SHARD/VL_SHARDS)
      python -m fx.escucha archivo RUTA.mp3 "Programa" "Medio" afin|opositor   (analiza un audio suelto)
"""
import os, sys, json, time, glob, threading, subprocess, datetime
from vl.comun import RAIZ, DATOS, cfg, log, iso, ahora, duracion, slug
from vl import clips
from . import ia, canal

MAPA = os.path.join(DATOS, "mapa")


class SinPalabras(RuntimeError):
    pass
TRAMO = 20 * 60
_lock = threading.Lock()

PEDIDO_ES = """Escuchá este tramo de %(prog)s (%(medio)s), emitido %(cuando)s. Línea editorial del medio: %(bando)s.
Sos el productor jefe de %(canal)s. Tu trabajo: encontrar el MATERIAL que hace explotar un reel político.
Escuchá TODO el audio (no solo leas): registrá el tono, la ironía, quién interrumpe, quién se enoja, quién se contradice.

Devolvé SOLO este JSON:
{"resumen": "<de qué se habló en este tramo, 2-3 líneas>",
 "hablantes": ["<nombre y rol de cada voz identificable: conductor, columnista, entrevistado, oyente>"],
 "momentos": [{
    "inicio": "MM:SS", "fin": "MM:SS",
    "quien": "<nombre SOLO si en el audio queda clarísimo (se presenta o lo nombran); si no, el rol: 'el conductor', 'un columnista', 'una oyente'>",
    "cita": "<lo que se dice, TEXTUAL, palabra por palabra>",
    "tipo": "confesion|contradiccion|dato|pelea|chicana|anuncio|exageracion|indignacion|humor|domada  (domada = alguien le da vuelta la pregunta al conductor o al invitado opositor y lo deja sin respuesta: vale oro)",
    "tema": "<3 a 8 palabras>",
    "por_que_explota": "<por qué esto genera comentarios: a quién indigna y por qué>",
    "respuesta_posible": "<cómo se le puede responder o reforzar desde %(canal)s, en 1 línea>",
    "nota": <1-10: 9-10 = se va a compartir solo; 7-8 = muy bueno; menos = relleno>,
    {{LINEA}},
    "se_entiende_solo": true|false
 }],
 "argumentos": [{"tesis": "<idea que se defendió>", "quien": "...", "postura": "a_favor_gobierno|en_contra_gobierno|neutral",
                 "datos_citados": ["<cifra o hecho que se mencionó, textual>"]}]}

{{FIN_CANAL}}
Reglas: entre 0 y 6 momentos, del mejor al peor, de 6 a 55 segundos cada uno, empezando y terminando en frase completa
(si es un ida y vuelta entre dos personas, incluí las dos voces). NADA de tandas, publicidad, música, deportes, tránsito o clima.
La "cita" tiene que ser exactamente lo que se oye: si no estás seguro de una palabra, no inventes. Si no hay nada que valga
la pena, devolvé "momentos": []."""

PEDIDO_EN = """Listen to this segment of %(prog)s (%(medio)s), published %(cuando)s. Editorial line: %(bando)s.
You are the head producer of %(canal)s. Your job: find the MATERIAL that makes a political reel explode.
Listen to ALL of the audio (don't just read it): note tone, sarcasm, interruptions, who gets angry, who contradicts themselves.

Return ONLY this JSON:
{"resumen": "<what was discussed, 2-3 lines>",
 "hablantes": ["<name and role of each identifiable voice>"],
 "momentos": [{
    "inicio": "MM:SS", "fin": "MM:SS",
    "quien": "<name ONLY if it is crystal clear in the audio (introduced or named); otherwise the role: 'the host', 'a guest', 'a caller'>",
    "cita": "<exact words, verbatim>",
    "tipo": "confession|contradiction|stat|fight|jab|announcement|exaggeration|outrage|humor|domada  (domada = someone flips a hostile host's question and leaves them speechless: gold)",
    "tema": "<3-8 words>",
    "por_que_explota": "<why this drives comments: who it outrages and why>",
    "respuesta_posible": "<how %(canal)s could answer or amplify it, 1 line>",
    "nota": <1-10: 9-10 = will be shared on its own; 7-8 = very good; lower = filler>,
    {{LINEA}},
    "se_entiende_solo": true|false
 }],
 "argumentos": [{"tesis": "<idea defended>", "quien": "...", "postura": "pro_trump|anti_trump|neutral",
                 "datos_citados": ["<number or fact mentioned, verbatim>"]}]}

{{FIN_CANAL}}
Rules: 0 to 6 moments, best first, 6 to 55 seconds each, starting and ending on full sentences (if it is a back-and-forth,
include both voices). NO ads, music, sports, traffic or weather. "cita" must be exactly what is heard: never invent words.
If nothing is worth it, return "momentos": []."""


def _seg(x):
    try:
        if isinstance(x, (int, float)):
            return float(x)
        p = [float(v) for v in str(x).strip().split(":")]
        return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else p[0] * 60 + p[1] if len(p) == 2 else p[0]
    except Exception:
        return None


def _liviano(ruta, destino):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta, "-ac", "1", "-ar", "16000", "-b:a", "32k", destino],
                   check=True, stdin=subprocess.DEVNULL, timeout=600)


def guardar_mapa(reg):
    """Un archivo por tramo (datos/mapa/AAAA-MM-DD/<id>.json): varias radios guardan a la vez sin pisarse."""
    dia = os.path.join(MAPA, ahora().strftime("%Y-%m-%d"))
    os.makedirs(dia, exist_ok=True)
    json.dump(reg, open(os.path.join(dia, reg["id"] + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    limite = (ahora() - datetime.timedelta(days=14)).strftime("%Y-%m-%d")
    for v in glob.glob(os.path.join(MAPA, "*")):
        if os.path.basename(v)[:10] < limite:
            subprocess.run(["rm", "-rf", v])


def leer_mapa(horas=36):
    """Todos los registros de las últimas N horas (lo más nuevo primero)."""
    desde = (ahora() - datetime.timedelta(hours=horas)).isoformat()[:19]
    out = []
    for dia in sorted(glob.glob(os.path.join(MAPA, "*")), reverse=True)[:3]:
        for v in glob.glob(os.path.join(dia, "*.json")):
            try:
                r = json.load(open(v, encoding="utf-8"))
            except Exception:
                continue
            if str(r.get("fecha", ""))[:19] >= desde:
                out.append(r)
    return sorted(out, key=lambda r: r.get("fecha", ""), reverse=True)


def subir(msg):
    """Guarda mapa y clips en el repositorio al instante (el próximo reel ya los tiene)."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    from vl import radio
    subprocess.run(["git", "add", "datos/mapa/"], cwd=RAIZ, capture_output=True)
    radio._subir(msg)


def _cortar_clip(origen, a, b, destino):
    largo = (b + 0.45) - max(0, a - 0.2)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % max(0, a - 0.2), "-t", "%.2f" % largo, "-i", origen,
                    "-ac", "1", "-b:a", "128k", "-af", "afade=t=in:d=0.06,afade=t=out:st=%.2f:d=0.25,loudnorm=I=-16:TP=-1.5" % max(0, largo - 0.25),
                    destino], check=True, stdin=subprocess.DEVNULL, timeout=300)


def _ajustar_bordes(origen, a, b, cita):
    """Afina inicio y fin con Whisper sobre una ventana de ±4 s: arranca y termina en palabra, nunca a la mitad."""
    ven = origen + ".ven.wav"
    try:
        v0 = max(0, a - 4)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % v0, "-t", "%.2f" % (b - a + 8), "-i", origen,
                        "-ac", "1", "-ar", "16000", ven], check=True, stdin=subprocess.DEVNULL, timeout=120)
        oid = clips.oir_palabras(ven)
        if not oid:
            return a, b
        al = clips.alinear(cita, oid)
        if al and len(al) >= 3:
            na, nb = v0 + al[0][1], v0 + al[-1][2]
            if 3 <= nb - na <= 70 and abs(na - a) < 6 and abs(nb - b) < 8:
                return na, nb
    except Exception as e:
        log("  bordes sin afinar (%s)" % str(e)[:80])
    finally:
        if os.path.exists(ven):
            os.remove(ven)
    return a, b


def analizar(ruta, fuente, c=None, desfase=0.0, minima=None, tope=4):
    """Analiza un tramo de audio. fuente = {id, programa, medio, bando, conductor, cuando}. Devuelve ids de clips guardados."""
    c = c or cfg()
    p = canal.persona(c)
    minima = float(minima if minima is not None else (c.get("fx") or {}).get("nota_minima_clip", 7))
    pedido = (PEDIDO_EN if p["idioma"] == "en" else PEDIDO_ES) % {
        "prog": fuente["programa"], "medio": fuente["medio"], "cuando": fuente.get("cuando", ""), "canal": p["nombre"],
        "bando": fuente.get("bando", "")}
    from vl.criterio import en_pedido       # 12/12: el criterio del canal sale de vl/criterio.py
    pedido = en_pedido(pedido, en=p["idioma"] == "en")
    if (c.get("fx") or {}).get("escucha_audio"):
        # la IA oye el audio (capta mejor el tono, pero cuesta unas 15 veces más)
        lite = ruta + ".lite.mp3"
        _liviano(ruta, lite)
        try:
            res, modelo = ia.audio_json(c, lite, pedido)
        finally:
            os.remove(lite)
    else:
        # PRESUPUESTO: Whisper transcribe gratis (Groq o el servidor) y la IA liviana LEE la transcripción con tiempos
        from vl import radio
        segs = radio._transcribir_largo(ruta)
        if len(segs) < 15:
            raise SinPalabras("casi no hay palabras (música o tanda)")
        texto = "\n".join("[%02d:%02d] %s" % (int(a // 60), int(a % 60), t) for a, _, t in segs)[:90000]
        intro = ("This is the automatic transcript (it may have recognition errors; each line starts with [MM:SS]). "
                 "Treat it as if you were listening.\n\n" if p["idioma"] == "en" else
                 "Esta es la transcripción automática (puede tener errores de reconocimiento; cada línea empieza con [MM:SS]). "
                 "Tomala como si estuvieras escuchando.\n\n")
        res, modelo = ia.llamar(c, [{"text": intro + pedido.replace("Escuchá TODO el audio (no solo leas): registrá el tono, la ironía, quién interrumpe, quién se enoja, quién se contradice.",
                                                                     "Leé TODO: deducí el tono, la ironía, quién interrumpe, quién se enoja, quién se contradice.")
                                     .replace("Listen to ALL of the audio (don't just read it): note tone, sarcasm, interruptions, who gets angry, who contradicts themselves.",
                                              "Read ALL of it: infer tone, sarcasm, interruptions, who gets angry, who contradicts themselves.")
                                     + "\n\nTRANSCRIPCIÓN / TRANSCRIPT:\n" + texto}], tipo="escucha", temperatura=0.4, timeout=300)
    if not isinstance(res, dict):
        raise RuntimeError("respuesta inesperada de la IA")
    momentos = [m for m in (res.get("momentos") or []) if isinstance(m, dict)]
    reg = {"id": "%s-%s" % (fuente["id"], ahora().strftime("%Y%m%d-%H%M%S")), "fecha": iso(), "programa": fuente["programa"],
           "medio": fuente["medio"], "bando": fuente.get("bando", ""), "conductor": fuente.get("conductor", ""),
           "cuando": fuente.get("cuando", ""), "resumen": res.get("resumen", ""), "hablantes": res.get("hablantes", []),
           "argumentos": res.get("argumentos", [])[:12], "momentos": [], "modelo": modelo}
    hechos = []
    for j, m in enumerate(sorted(momentos, key=lambda m: -float(m.get("nota") or 0))):
        a, b = _seg(m.get("inicio")), _seg(m.get("fin"))
        mm = dict(m)
        mm["inicio_s"], mm["fin_s"] = a, b
        try:
            nota = float(m.get("nota") or 0)
        except Exception:
            nota = 0
        if a is not None and b is not None and nota >= minima and len(hechos) < tope and m.get("se_entiende_solo", True) is not False:
            if b - a < 4:
                b = a + 8
            try:
                a2, b2 = _ajustar_bordes(ruta, a, b, m.get("cita", ""))
                cid = "clip-%s-%s-%d" % (fuente["id"], ahora().strftime("%Y%m%d-%H%M"), j)
                os.makedirs(clips.AUTO, exist_ok=True)
                mp3 = os.path.join(clips.AUTO, cid + ".mp3")
                _cortar_clip(ruta, a2, b2, mp3)
                pal = []
                try:
                    pal = clips.alinear(m.get("cita", ""), clips.oir_palabras(mp3))
                except Exception:
                    pass
                with _lock:
                    ind = clips.catalogo()
                    ind[cid] = {"archivo": os.path.relpath(mp3, RAIZ), "quien": m.get("quien", ""), "entrevistador": "",
                                "palabras": [list(x) for x in pal], "canal": "%s, %s" % (fuente["programa"], fuente["medio"]),
                                "bando": fuente.get("bando", ""), "titulo": "%s · %s" % (fuente["programa"], fuente.get("cuando", "")),
                                "url": "", "texto": m.get("cita", ""), "tema": m.get("tema", ""), "nota": nota, "linea": m.get("linea"), "cruce": m.get("cruce"),
                                "tipo": m.get("tipo", ""), "por_que": m.get("por_que_explota", ""),
                                "respuesta": m.get("respuesta_posible", ""), "dur": round(duracion(mp3), 1), "fecha": iso(),
                                "emitido": fuente.get("emitido") or iso(), "licencia": "fragmento breve con comentario",
                                "mapa": reg["id"]}
                    if fuente.get("radio_vivo"):      # radio grabada en vivo: falta el video (lo busca el ayudante en YouTube)
                        ind[cid].update(clips.datos_aire(fuente["id"], fuente.get("grabado_desde"), max(0, a2 - 0.2)))
                    clips._guardar(ind)
                mm["clip"] = cid
                hechos.append(cid)
                log("  🎯 momento %.0f/10 (%s): \"%s\"" % (nota, m.get("tipo", ""), m.get("cita", "")[:90]))
            except Exception as e:
                log("  no pude recortar el momento (%s)" % str(e)[:120])
        reg["momentos"].append(mm)
    guardar_mapa(reg)
    log("Mapa: %s · %d momentos (%d clips) · %d argumentos" % (fuente["programa"], len(reg["momentos"]), len(hechos), len(reg["argumentos"])))
    return hechos


# ---------------------------------------------------------------------------
# RADIO EN VIVO
# ---------------------------------------------------------------------------
def _procesar_tramo_radio(r, ruta, n, c):
    from vl import radio
    fuente = {"id": r["id"], "programa": r["programa"] + (" (%s)" % r["conductor"] if r.get("conductor") else ""),
              "medio": r["radio"], "bando": r.get("bando", ""), "conductor": r.get("conductor", ""),
              "cuando": radio.hora_ar().strftime("el %d/%m a las %H:%M"),
              # hora real en que arrancó la grabación: con ella el ayudante encuentra el MISMO momento en el video de YouTube
              "grabado_desde": radio.inicio_grabacion(ruta), "radio_vivo": True}
    try:
        analizar(ruta, fuente, c)
        subir("Mapa y clips: %s" % r["radio"])
    except SinPalabras:
        log("Radio %s tramo %d: tanda o música, nada que analizar" % (r["radio"], n))
    except Exception as e:
        log("Radio %s tramo %d: la IA no pudo escuchar (%s) → método anterior" % (r["radio"], n, str(e)[:150]))
        try:
            radio.procesar_tramo(r, ruta, n, c)      # Whisper + elegir frase (borra el audio al terminar)
            return
        except Exception as e2:
            log("  también falló el método anterior: %s" % str(e2)[:150])
    if os.path.exists(ruta):
        os.remove(ruta)


def escuchar_radio(r, c, fin, t_limite):
    from vl import radio
    urls = radio._candidatas(r)
    if not urls:
        log("Radio %s: no encontré la transmisión" % r["radio"]); return 0
    os.makedirs(radio.TMP, exist_ok=True)
    hilos, n, fallos = [], 0, 0
    while True:
        quedan = min((fin - radio.hora_ar()).total_seconds(), t_limite - time.time())
        if quedan < 120:
            break
        seg = int(min(TRAMO, quedan))
        n += 1
        ruta = os.path.join(radio.TMP, "%s-%02d.mp3" % (r["id"], n))
        if not radio.grabar_tramo(r, seg, ruta, urls):
            fallos += 1
            log("Radio %s tramo %d: no se pudo grabar" % (r["radio"], n))
            if fallos >= 3:
                break
            time.sleep(30); continue
        h = threading.Thread(target=_procesar_tramo_radio, args=(r, ruta, n, c))
        h.start(); hilos.append(h)
    for h in hilos:
        h.join()
    return n


def radio_ahora(c=None):
    from vl import radio
    c = c or cfg()
    t0 = time.time()
    a_mano = os.environ.get("VL_RADIO")
    if a_mano:
        lista = [r for r in radio.radios(c) if r["id"] == a_mano]
        mins = int(os.environ.get("VL_MINUTOS") or 30)
        fines = {r["id"]: radio.hora_ar() + datetime.timedelta(minutes=mins) for r in lista}
    else:
        lista = radio.empiezan_ahora(c)
        fines = {r["id"]: radio._hoy_a(r["hasta"]) for r in lista}
    if not lista:
        log("Radio: ningún programa empieza ahora"); return 0
    espera = (min(radio._hoy_a(r["desde"]) for r in lista) - radio.hora_ar()).total_seconds()
    if espera > 0 and not a_mano:
        time.sleep(espera)
    log("Escucho completo (la IA oye el audio): " + ", ".join("%s (%s)" % (r["radio"], r["programa"]) for r in lista))
    hilos = [threading.Thread(target=escuchar_radio, args=(r, c, fines[r["id"]], t0 + radio.TOPE)) for r in lista]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return len(lista)


# ---------------------------------------------------------------------------
# PODCASTS (episodios completos)
# ---------------------------------------------------------------------------
def podcasts_ahora(c=None):
    from vl import podcasts as P, radio
    c = c or cfg()
    t_limite = time.time() + int(os.environ.get("VL_MINUTOS", 110)) * 60
    lista = [p for i, p in enumerate(c.get("podcasts") or []) if i % P.SHARDS == P.SHARD and p.get("activo", True) is not False]
    # primero los que más material dan para responder (opositores), después neutrales y afines
    lista.sort(key=lambda p: {"opositor": 0, "neutral": 1}.get(p.get("bando"), 2))
    vistos = P._vistos()
    for p in lista:
        if time.time() > t_limite - 600:
            break
        try:
            eps = [e for e in P.episodios(p) if e["guid"] not in vistos][:2]
        except Exception as e:
            log("Podcast %s: feed no disponible (%s)" % (p.get("nombre"), str(e)[:100])); continue
        for ep in eps:
            base = os.path.join(radio.TMP, slug(p["nombre"], 20))
            os.makedirs(radio.TMP, exist_ok=True)
            full = base + "-full.mp3"
            if not P._bajar(ep["url"], full):
                log("Podcast %s: no pude bajar el episodio" % p["nombre"]); continue
            total, k = duracion(full), 0
            log("Podcast %s: escucho entero \"%s\" (%d min)" % (p["nombre"], ep["titulo"][:70], total / 60))
            fuente = {"id": slug(p["nombre"], 20), "programa": p["nombre"], "medio": "podcast", "bando": p.get("bando", ""),
                      "conductor": p.get("conductor", ""), "cuando": ep["fecha"].strftime("%B %d, %Y"),
                      "emitido": ep["fecha"].isoformat()}
            from . import gasto
            # presupuesto: de los podcasts AFINES se escuchan los primeros 40 minutos (ahí suelen estar los momentos fuertes);
            # de los opositores y neutrales, el episodio entero (es el material para contestar)
            max_tramos = 2 if (gasto.modo_pago() and p.get("bando") == "afin") else 999
            while k * TRAMO < total and time.time() < t_limite and k < max_tramos:
                tramo = "%s-t%02d.mp3" % (base, k)
                try:
                    P._cortar(full, k * TRAMO, min(total, (k + 1) * TRAMO + 30), tramo, "96k")
                    analizar(tramo, dict(fuente, id="%s-%d" % (fuente["id"], k)), c, tope=2)
                except Exception as e:
                    log("  tramo %d: %s" % (k + 1, str(e)[:150]))
                finally:
                    if os.path.exists(tramo):
                        os.remove(tramo)
                k += 1
            if os.path.exists(full):
                os.remove(full)
            vistos.append(ep["guid"])
            json.dump(vistos[-400:], open(P.VISTOS, "w", encoding="utf-8"))
            subir("Podcast: " + p["nombre"])


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "radio"
    if a == "radio":
        radio_ahora()
    elif a == "podcasts":
        podcasts_ahora()
    elif a == "archivo":
        analizar(sys.argv[2], {"id": slug(sys.argv[3], 20), "programa": sys.argv[3], "medio": sys.argv[4],
                               "bando": sys.argv[5] if len(sys.argv) > 5 else "", "cuando": ahora().strftime("%d/%m/%Y")})
