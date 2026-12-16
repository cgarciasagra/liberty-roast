# -*- coding: utf-8 -*-
"""IA DE APOYO GRATIS (09/12): lo que NO es el guion sale de servicios gratuitos aparte, así el cupo del mejor modelo de
Gemini queda entero para escribir y juzgar guiones (antes, a la noche, se agotaba y los guiones salían con el modelo flojo).
  · transcribir(): Whisper GRANDE de Groq (mucho más exacto que el Whisper chico del servidor) → citas y fragmentos de radio
    más fieles. Si no hay clave o se acaba el cupo gratis, se usa el Whisper del servidor como siempre.
  · texto(): tareas menores (traducciones para el dueño, descripciones de escenas) con Groq, Gemini liviano o Cloudflare.
Nada de esto escribe guiones ni decide qué se publica.
Secretos (opcionales): GROQ_API_KEY, CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN."""
import os, subprocess, tempfile
import requests
from .comun import log

GROQ = "https://api.groq.com/openai/v1"
WHISPER = "whisper-large-v3"
GROQ_TXT = "openai/gpt-oss-120b"   # 11/12: llama-3.3-70b-versatile se retiró el 16/08/2026 (daba 404); reemplazo que indica Groq
CF_TXT = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
TRAMO_MAX = 20 * 60          # los audios largos se mandan en partes de 20 minutos (límite de tamaño del plan gratis)
_sin_cupo = {"groq_audio": False}


def _dur(ruta):
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ruta],
                                    capture_output=True, text=True, timeout=60).stdout.strip())
    except Exception:
        return 0.0


def transcribir(ruta, idioma="es"):
    """[(inicio, fin, texto)] con Whisper grande de Groq, o None (y se usa el Whisper del servidor)."""
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key or _sin_cupo["groq_audio"]:
        return None
    total = _dur(ruta)
    if total <= 0:
        return None
    segs = []
    desde = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        while desde < total - 0.5:
            parte = os.path.join(tmp, "p.mp3")
            largo = min(TRAMO_MAX, total - desde)
            try:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(desde), "-t", str(largo), "-i", ruta, "-ac", "1",
                                "-ar", "16000", "-b:a", "32k", parte], check=True, timeout=300, stdin=subprocess.DEVNULL)
                with open(parte, "rb") as f:
                    r = requests.post(GROQ + "/audio/transcriptions", headers={"Authorization": "Bearer " + key},
                                      files={"file": ("p.mp3", f, "audio/mpeg")},
                                      data={"model": WHISPER, "language": idioma, "response_format": "verbose_json",
                                            "temperature": "0"}, timeout=300)
                if r.status_code == 429:
                    _sin_cupo["groq_audio"] = True
                    log("Whisper grande (Groq): cupo gratis de la hora/día agotado → Whisper del servidor")
                    return None
                r.raise_for_status()
                for s in r.json().get("segments") or []:
                    t = (s.get("text") or "").strip()
                    if t:
                        segs.append((desde + float(s["start"]), desde + float(s["end"]), t))
            except Exception as e:
                log("Whisper grande (Groq) no disponible (%s) → Whisper del servidor" % str(e)[:120])
                return None
            desde += largo
    if segs:
        log("🎧 Transcripción con Whisper grande (Groq): %d frases, %.0f min" % (len(segs), total / 60))
    return segs or None


def palabras_exactas(ruta, idioma="es"):
    """15/12 (hoja de ruta v2: la frase clave entera, cortada justo): [(palabra, inicio, fin)] medidos por Whisper de Groq
    sobre el audio real del clip. None si no hay cupo o clave (se usan los tiempos del catálogo)."""
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key or _sin_cupo["groq_audio"]:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        parte = os.path.join(tmp, "p.mp3")
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ruta, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", parte],
                           check=True, timeout=300, stdin=subprocess.DEVNULL)
            with open(parte, "rb") as f:
                r = requests.post(GROQ + "/audio/transcriptions", headers={"Authorization": "Bearer " + key},
                                  files={"file": ("p.mp3", f, "audio/mpeg")},
                                  data=[("model", WHISPER), ("language", idioma), ("response_format", "verbose_json"),
                                        ("temperature", "0"), ("timestamp_granularities[]", "word"),
                                        ("timestamp_granularities[]", "segment")], timeout=300)
            if r.status_code == 429:
                _sin_cupo["groq_audio"] = True
                return None
            r.raise_for_status()
            ws = r.json().get("words") or []
            out = [(str(w.get("word") or "").strip(), float(w["start"]), float(w["end"])) for w in ws if str(w.get("word") or "").strip()]
            return out or None
        except Exception as e:
            log("Whisper por palabra (Groq) no disponible (%s)" % str(e)[:120])
            return None


def texto(pedido, sistema="", max_tokens=1200):
    """Respuesta de texto de apoyo, o None. Orden (10/12): Groq (gratis, cupo propio) → Gemini liviano (pocos tokens) →
    Cloudflare al final. Antes Cloudflare iba primero con un modelo de 70B que gasta el MISMO cupo diario que las imágenes
    IA: cada descripción de escena se comía una imagen y a la noche ya no quedaba cupo (muestra #343: 429)."""
    try:      # 12/12: canales que no son Vara → la directiva del canal va primero (vl/__init__.py → _directiva)
        from . import _directiva
        d = _directiva()
        if d:
            sistema = d + ("\n\n" + sistema if sistema else "")
    except Exception:
        pass
    msgs = ([{"role": "system", "content": sistema}] if sistema else []) + [{"role": "user", "content": pedido}]
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if key:
        try:
            r = requests.post(GROQ + "/chat/completions", headers={"Authorization": "Bearer " + key},
                              json={"model": GROQ_TXT, "messages": msgs, "temperature": 0.3, "reasoning_effort": "low",
                                    "max_completion_tokens": max_tokens + 600}, timeout=90)   # gpt-oss piensa antes de contestar: margen para eso
            r.raise_for_status()
            t = r.json()["choices"][0]["message"]["content"]
            if t and t.strip():
                return t.strip()
        except Exception as e:
            log("IA de apoyo (Groq) no respondió:", str(e)[:100])
    try:
        from fx import ia
        from .comun import cfg
        t, _ = ia.llamar(cfg(), [{"text": pedido}], sistema=sistema or None, tipo="rapido", temperatura=0.3,
                         json_out=False, timeout=60, max_tokens=max_tokens)
        if t and str(t).strip():
            return str(t).strip()
    except Exception as e:
        log("IA de apoyo (Gemini liviano) no respondió:", str(e)[:100])
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID") and os.environ.get("CLOUDFLARE_API_TOKEN"):
        try:
            r = requests.post("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s"
                              % (os.environ["CLOUDFLARE_ACCOUNT_ID"].strip(), CF_TXT),
                              headers={"Authorization": "Bearer " + os.environ["CLOUDFLARE_API_TOKEN"].strip()},
                              json={"messages": msgs, "max_tokens": max_tokens}, timeout=90)
            r.raise_for_status()
            t = ((r.json().get("result") or {}).get("response") or "")
            t = t if isinstance(t, str) else str(t)
            if t.strip():
                return t.strip()
        except Exception as e:
            log("IA de apoyo (Cloudflare) no respondió:", str(e)[:100])
    return None
