# -*- coding: utf-8 -*-
"""IA DE APOYO GRATIS (09/12): lo que NO es el guion sale de servicios gratuitos aparte, así el cupo del mejor modelo de
Gemini queda entero para escribir y juzgar guiones (antes, a la noche, se agotaba y los guiones salían con el modelo flojo).
  · transcribir(): Whisper GRANDE de Groq (mucho más exacto que el Whisper chico del servidor) → citas y fragmentos de radio
    más fieles. Si no hay clave o se acaba el cupo gratis, se usa el Whisper del servidor como siempre.
  · texto(): tareas menores (traducciones para el dueño, descripciones para dibujos) con Cloudflare o Groq.
Nada de esto escribe guiones ni decide qué se publica.
Secretos (opcionales): GROQ_API_KEY, CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN."""
import os, subprocess, tempfile
import requests
from .comun import log

GROQ = "https://api.groq.com/openai/v1"
WHISPER = "whisper-large-v3"
GROQ_TXT = "llama-3.3-70b-versatile"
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


def texto(pedido, sistema="", max_tokens=1200):
    """Respuesta de texto de un modelo gratuito de apoyo (Cloudflare → Groq), o None."""
    msgs = ([{"role": "system", "content": sistema}] if sistema else []) + [{"role": "user", "content": pedido}]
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
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if key:
        try:
            r = requests.post(GROQ + "/chat/completions", headers={"Authorization": "Bearer " + key},
                              json={"model": GROQ_TXT, "messages": msgs, "max_tokens": max_tokens, "temperature": 0.3}, timeout=90)
            r.raise_for_status()
            t = r.json()["choices"][0]["message"]["content"]
            if t and t.strip():
                return t.strip()
        except Exception as e:
            log("IA de apoyo (Groq) no respondió:", str(e)[:100])
    return None
