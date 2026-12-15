# -*- coding: utf-8 -*-
"""
IA · una sola puerta a Gemini para todo el sistema v2.
- Rota las 3 claves gratis (GEMINI_API_KEY, _2, _3) y la lista de modelos de config.json: si una se agota, sigue con otra.
- json_(): pide JSON y lo devuelve ya parseado (repara respuestas con texto alrededor).
- audio_json(): le pasa un audio (hasta ~20 min a 32 kbps) y pide JSON: así la IA ESCUCHA el tono, no solo lee.
"""
import os, re, json, time, base64, random
import requests

URL = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
_agotadas = set()          # (clave, modelo) sin cupo en esta corrida


def claves():
    """Claves de producción. En modo pago (VL_TOPE_USD) se usa UNA sola: no se rotan claves de otras cuentas.
    Las del estudio no entran acá."""
    from . import gasto
    nombres = ("GEMINI_API_KEY",) if gasto.modo_pago() else ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")
    return [k for k in dict.fromkeys((os.environ.get(n) or "").strip() for n in nombres) if k]


def modelos(c, tipo="texto"):
    """Presupuesto: las tareas livianas (escuchar, elegir, revisar) van con los modelos LITE (unas 3 veces más baratos);
    solo el guion final usa el modelo completo."""
    ia = c.get("ia", {})
    fx = c.get("fx", {})
    lista = list(ia.get("modelos_gemini", []))
    lite = [m for m in lista if "lite" in m]
    full = [m for m in lista if "lite" not in m]
    if tipo == "escucha":
        return fx.get("modelos_escucha") or (lite + full)
    if tipo == "estudio":
        return fx.get("modelos_estudio") or (lite + full)
    if tipo == "rapido":
        return fx.get("modelos_rapidos") or (lite + full)
    return fx.get("modelos_guion") or (full + lite)


def _texto(r):
    cand = (r.json().get("candidates") or [{}])[0]
    return "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))


def _a_json(txt):
    txt = (txt or "").strip()
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt)
    try:
        return json.loads(txt)
    except Exception:
        pass
    a, b = min([i for i in (txt.find("{"), txt.find("[")) if i >= 0] or [0]), max(txt.rfind("}"), txt.rfind("]"))
    return json.loads(txt[a:b + 1])


def llamar(c, partes, sistema=None, tipo="texto", temperatura=None, json_out=True, timeout=240, max_tokens=None, extra_gen=None, primero=None, solo=None):
    """Devuelve (respuesta, modelo). Lanza RuntimeError si ninguna clave/modelo respondió.
    primero: clave que se prueba antes que las demás (ej. la clave paga del estudio)."""
    ks = list(solo) if solo else claves()
    if primero:
        ks = [primero] + [k for k in ks if k != primero]
    if not ks:
        raise RuntimeError("falta GEMINI_API_KEY")
    if not ks:
        raise RuntimeError("falta GEMINI_API_KEY")
    errores = []
    combos = [(k, m) for m in modelos(c, tipo) for k in ks]
    for k, m in combos:
        if (k, m) in _agotadas:
            continue
        gen = {"temperature": temperatura if temperatura is not None else c.get("ia", {}).get("temperatura", 0.9)}
        if json_out:
            gen["responseMimeType"] = "application/json"
        if max_tokens:
            gen["maxOutputTokens"] = max_tokens
        if extra_gen:
            gen.update(extra_gen)
        body = {"contents": [{"role": "user", "parts": partes}], "generationConfig": gen}
        if sistema:
            body["systemInstruction"] = {"parts": [{"text": sistema}]}
        for vuelta in range(2):
            try:
                r = requests.post(URL % m, json=body, headers={"x-goog-api-key": k}, timeout=timeout)
            except Exception as e:
                errores.append("%s: %s" % (m, str(e)[:100])); break
            if r.status_code == 429:
                _agotadas.add((k, m)); errores.append("%s: sin cupo" % m); break
            if r.status_code in (400, 404) and ("model" in r.text.lower() or "not found" in r.text.lower()):
                for kk in ks:
                    _agotadas.add((kk, m))
                errores.append("%s: no existe" % m); break
            if r.status_code >= 500:
                errores.append("%s: %d" % (m, r.status_code)); time.sleep(6 + 6 * vuelta); continue
            if r.status_code != 200:
                errores.append("%s: %d %s" % (m, r.status_code, r.text[:120])); break
            txt = _texto(r)
            try:
                return (_a_json(txt) if json_out else txt), m
            except Exception as e:
                errores.append("%s: JSON roto (%s)" % (m, str(e)[:60])); break
    raise RuntimeError(" | ".join(errores[-6:]) or "Gemini no respondió")


def json_(c, prompt, sistema=None, tipo="texto", temperatura=None):
    return llamar(c, [{"text": prompt}], sistema=sistema, tipo=tipo, temperatura=temperatura)


def audio_json(c, ruta_audio, prompt, sistema=None, mime="audio/mp3"):
    datos = base64.b64encode(open(ruta_audio, "rb").read()).decode()
    return llamar(c, [{"inlineData": {"mimeType": mime, "data": datos}}, {"text": prompt}],
                  sistema=sistema, tipo="escucha", temperatura=0.4, timeout=600)


def video_json(c, url_youtube, prompt, hasta_seg=None, desde_seg=0, fps=None):
    """La IA mira un video PÚBLICO de YouTube (Google lo lee directo de YouTube: no se baja nada).
    Usa primero GEMINI_API_KEY_ESTUDIO si existe. 14/12 (dueño): TODAS las claves son gratis (ninguna paga): la de
    estudio es una gratis más, separada para que el estudio no le coma el cupo a la producción."""
    parte = {"fileData": {"fileUri": url_youtube}}
    if hasta_seg:
        parte["videoMetadata"] = {"startOffset": "%ds" % int(desde_seg or 0), "endOffset": "%ds" % int(hasta_seg)}
    if fps:   # 15/12: para transcribir alcanza con pocas imágenes (lo que importa es el audio): mucho menos cupo
        parte.setdefault("videoMetadata", {})["fps"] = fps
    propias = claves_estudio()
    return llamar(c, [parte, {"text": prompt}], tipo="estudio", temperatura=0.3, timeout=600,
                  extra_gen={"mediaResolution": "MEDIA_RESOLUTION_LOW"}, solo=propias or None)


def claves_estudio():
    """Claves DEDICADAS al estudio (GEMINI_API_KEY_ESTUDIO, _ESTUDIO_2, _ESTUDIO_3). Si hay alguna, el estudio usa SOLO
    esas y nunca toca las de producción (y la producción nunca toca estas).
    13/12 (dueño): MIENTRAS EL CANAL ESTÁ EN PAUSA (config.json → "pausado": true) las de producción no se usan, así que
    el estudio (Bendita, archivo, biblioteca) sigue con ellas cuando se le agotan las propias. Al reactivar, vuelven a
    quedar solo para la producción."""
    propias = [k for k in dict.fromkeys((os.environ.get(n) or "").strip() for n in
                                        ("GEMINI_API_KEY_ESTUDIO", "GEMINI_API_KEY_ESTUDIO_2", "GEMINI_API_KEY_ESTUDIO_3")) if k]
    try:
        from vl.comun import cfg
        pausado = bool(cfg().get("pausado"))
    except Exception:
        pausado = False
    if pausado and propias:
        prod = [k for k in dict.fromkeys((os.environ.get(n) or "").strip() for n in
                                         ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")) if k]
        # 14/12 (dueño: "aprovechá todo desde ya"): en pausa van PRIMERO las de producción y después las del estudio
        # (todas gratis: ninguna es paga), así se estudia todo lo posible.
        return [k for k in prod if k not in propias] + propias
    return propias
