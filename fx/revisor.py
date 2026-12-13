# -*- coding: utf-8 -*-
"""
REVISOR DEL VIDEO TERMINADO · una IA MIRA y ESCUCHA el reel armado antes de que te llegue
==========================================================================================
13/12 (dueño): todos los controles revisaban el GUION; nadie miraba el VIDEO final. Una cara tapada por el texto, una imagen
que no corresponde a lo que se dice, la persona equivocada, una bandera o un cartel mal dibujados, un subtítulo que no
coincide, un corte de voz o la música tapando la voz se colaban y los veías vos.

Ahora, con el video ya renderizado, se arma una copia liviana (360p) y una IA que entiende video la mira entera con el guion
al lado y una lista de control. Devuelve una nota y los problemas con su segundo exacto.
- Problema GRAVE (persona equivocada, cara tapada en el gancho, imagen que contradice lo que se dice, texto ilegible,
  audio cortado o tapado): el reel NO sale solo aunque el canal esté en automático; te llega el aviso con el detalle y sale
  si respondés `publicar`.
- Problemas leves: van en el aviso, para que aprendas qué mirar y el sistema también (quedan en el reel).
Si la IA no responde, el reel sigue como siempre (el revisor nunca frena por falta de servicio).
"""
import os, re, json, base64, subprocess, tempfile
from vl.comun import log

PEDIDO = {
    "en": """You are the final quality reviewer of %(n)s. WATCH and LISTEN to this vertical short video carefully, frame by frame,
with the approved script next to it. Check:
1. Every face matches the person the script names at that moment (a WRONG PERSON is grave).
2. The hook (first 3 s): the protagonist's face is visible and NOT covered by text (covered face in the hook is grave).
3. Text on screen is readable (size, contrast), spelled correctly (no typos or missing spaces) and not cut off at the edges.
4. Each image and each on-screen date/headline matches what is being said at that exact moment; no unrelated agency, uniform,
   official or scene (a person from an unrelated office shown as part of the story, or a date that contradicts the voice, is grave).
5. No garbled flags, emblems, maps, letters or signs in AI images; no distorted faces or hands.
6. Subtitles stay synced with the voice and do NOT disappear before the last spoken word ends (an early cut is grave).
7. Audio: no cuts, no silence gaps, music never covers the voice (a cut or covered voice is grave).
8. The final brand/outro frame is clean (no leftover "AI-generated image" labels or B-roll captions).
9. The real clip (quote) plays complete and with its speaker.
Be strict but fair: report only real problems you can SEE or HEAR, with the second.
Return ONLY JSON: {"nota": <0-10 overall quality>, "problemas": [{"t": <second>, "tipo": "<persona|cara_tapada|texto|imagen|ia_mal|subtitulo|audio|cierre_sucio|clip>", "grave": true|false, "detalle": "<1 line>"}], "lo_mejor": "<1 line>"}

SCRIPT (block times in seconds):
%(guion)s""",
    "es": """Sos el revisor final de calidad de %(n)s. MIRÁ y ESCUCHÁ con atención este video vertical, cuadro por cuadro, con el
guion aprobado al lado. Controlá:
1. Cada cara corresponde a la persona que el guion nombra en ese momento (PERSONA EQUIVOCADA es grave).
2. El gancho (primeros 3 s): se ve la cara del protagonista y el texto NO la tapa (cara tapada en el gancho es grave).
3. El texto en pantalla se lee (tamaño, contraste), no tiene errores de ortografía ni palabras pegadas y no queda cortado en los bordes.
4. Cada imagen y cada cartel de fecha o titular corresponde exactamente a lo que se dice en ese segundo; sin organismos, uniformes,
   funcionarios ni escenas sin relación (alguien de otro organismo mostrado como parte de la historia, o una fecha que contradice la
   voz, es grave).
5. Sin banderas, escudos, mapas, letras ni carteles mal dibujados en las imágenes IA; sin caras o manos deformes.
6. Los subtítulos van sincronizados con la voz y NO desaparecen antes de que termine la última palabra hablada (cortado antes es grave).
7. Audio: sin cortes, sin silencios, la música nunca tapa la voz (voz cortada o tapada es grave).
8. El cuadro final de la marca/cierre está limpio (sin etiquetas sueltas como "Imagen generada con IA" ni textos de apoyo).
9. La cita real (clip) suena completa y con quien la dice.
Sé exigente pero justo: solo problemas reales que VEAS o ESCUCHES, con el segundo.
Devolvé SOLO JSON: {"nota": <0-10 calidad general>, "problemas": [{"t": <segundo>, "tipo": "<persona|cara_tapada|texto|imagen|ia_mal|subtitulo|audio|cierre_sucio|clip>", "grave": true|false, "detalle": "<1 línea>"}], "lo_mejor": "<1 línea>"}

GUION (segundos de cada bloque):
%(guion)s""",
}


def _liviano(video):
    """Copia de 360p y 12 cuadros por segundo: alcanza para ver todo y entra en un pedido (pocos MB)."""
    tmp = tempfile.mktemp(suffix=".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", "scale=360:-2", "-r", "12", "-c:v", "libx264", "-preset",
                    "veryfast", "-crf", "32", "-c:a", "aac", "-b:a", "48k", "-ac", "1", tmp], check=True, stdin=subprocess.DEVNULL,
                   timeout=300)
    return tmp


def revisar(c, p, g, video, tiempos=None):
    """{"nota", "problemas", "graves", "lo_mejor"} o None si no se pudo revisar."""
    import requests
    if not os.environ.get("GEMINI_API_KEY") or not os.path.exists(video):
        return None
    en = p["idioma"] == "en"
    lineas = []
    for i, b in enumerate(g.get("beats") or []):
        t = ("%.1f s" % tiempos[i][0]) if tiempos and i < len(tiempos) else "-"
        im = b.get("imagen") or {}
        quien = im.get("persona") or ""
        lineas.append("[%s · %s] %s%s" % (t, b.get("visual"), b.get("voz") or ("CLIP " + str(b.get("clip"))),
                                         (" (face: %s)" % quien if en else " (cara: %s)" % quien) if quien else ""))
    liv = None
    try:
        liv = _liviano(video)
        if os.path.getsize(liv) > 18 * 1024 * 1024:
            log("Revisor: el video liviano pesa demasiado para revisarlo de una vez"); return None
        datos = base64.b64encode(open(liv, "rb").read()).decode()
    except Exception as e:
        log("Revisor: no pude preparar el video (%s)" % str(e)[:120]); return None
    finally:
        if liv and os.path.exists(liv):
            os.remove(liv)
    pedido = PEDIDO["en" if en else "es"] % {"n": p["nombre"], "guion": "\n".join(lineas)}
    for modelo in c["ia"]["modelos_gemini"]:
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % modelo
        body = {"contents": [{"parts": [{"inlineData": {"mimeType": "video/mp4", "data": datos}}, {"text": pedido}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}}
        try:
            r = requests.post(url, json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=300)
        except Exception as e:
            log("Revisor (%s): %s" % (modelo, str(e)[:100])); continue
        if r.status_code != 200:
            continue
        try:
            txt = "".join(x.get("text", "") for x in r.json()["candidates"][0]["content"]["parts"] if not x.get("thought"))
            j = json.loads(re.sub(r"^```(?:json)?|```$", "", txt.strip()).strip())
        except Exception:
            continue
        probs = [x for x in (j.get("problemas") or []) if isinstance(x, dict) and x.get("detalle")]
        out = {"nota": j.get("nota"), "problemas": probs[:10], "graves": sum(1 for x in probs if x.get("grave") is True),
               "lo_mejor": str(j.get("lo_mejor") or "")[:200], "modelo": modelo}
        log("👁️ Revisor del video: nota %s · %d problema(s), %d grave(s)%s" % (
            out["nota"], len(probs), out["graves"], (" → " + " | ".join("%ss %s" % (x.get("t"), x["detalle"][:60]) for x in probs[:3])) if probs else ""))
        return out
    log("Revisor: la IA no respondió; el reel sigue sin revisión del video")
    return None


def seccion_aviso(r):
    """Lo que el revisor vio, para el aviso al dueño."""
    rv = r.get("revision_video")
    if not rv:
        return []
    out = ["", "**👁️ Revisor del video terminado:** nota %s/10%s" % (rv.get("nota", "?"), (" · lo mejor: " + rv["lo_mejor"]) if rv.get("lo_mejor") else "")]
    if r.get("frenado_por_revisor"):
        out.append("⛔ **No sale solo:** el revisor encontró un problema grave. Miralo; si igual te sirve, respondé `publicar`.")
    for x in rv.get("problemas") or []:
        out.append("- %s %ss · %s: %s" % ("🔴" if x.get("grave") else "🟡", x.get("t", "?"), x.get("tipo", ""), x.get("detalle", "")))
    if not rv.get("problemas"):
        out.append("- Sin problemas a la vista.")
    return out
