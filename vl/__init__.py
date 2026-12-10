# Liberty Roast (copia adaptada de Vara Libertaria)
#
# DOS CLAVES DE GEMINI (para que no se acabe el cupo gratis)
# ---------------------------------------------------------
# Cada clave de un proyecto distinto de Google AI Studio tiene su propio cupo diario.
#   GEMINI_API_KEY    → lo importante: guiones, voz, placas, episodio largo.
#   GEMINI_API_KEY_2  → lo de fondo: comentarios, radio, clips, estudio de referentes, ola, transcripciones.
# Si una clave se queda sin cupo (error 429) o la rechaza, el pedido se repite solo con la otra.
# Si GEMINI_API_KEY_2 no está cargada, todo sigue funcionando con una sola clave, como antes.
# No hace falta tocar cada módulo: acá se intercepta todo pedido a la API de Gemini.
import os as _os
import sys as _sys

_DE_FONDO = {"comentarios", "radio", "podcasts", "clips", "estudio", "ola", "termometro", "semanal", "medir", "bancos", "portadas"}
_HOST = "generativelanguage.googleapis.com"


def _modulo_llamador():
    # todo lo que pasa dentro del episodio largo (guion, voz, fotos) cuenta como "largo", aunque lo llame otro módulo
    g = _sys._getframe(2)
    while g is not None:
        if g.f_globals.get("__name__", "") == "vl.largo" and g.f_code.co_name != "arranca_bien":
            return "largo"
        g = g.f_back
    f = _sys._getframe(2)
    while f is not None:
        mod = f.f_globals.get("__name__", "")
        if mod.startswith("vl.") and mod != __name__:
            nombre = mod.split(".", 1)[1]
            if nombre == "voz" and f.f_code.co_name == "arranca_bien":
                return "comentarios"          # escuchar si la voz arranca bien es una transcripción: va a la de fondo
            return nombre
        f = f.f_back
    return ""


def _pago():
    """Modo pago: VL_TOPE_USD o el archivo presupuesto.json del repositorio con un tope mayor a 0."""
    try:
        if float(_os.environ.get("VL_TOPE_USD") or 0) > 0:
            return True
        import json as _json
        ruta = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "presupuesto.json")
        return float(_json.load(open(ruta, encoding="utf-8")).get("tope_usd") or 0) > 0
    except Exception:
        return False


def _estudio():
    return {(_os.environ.get(n) or "").strip() for n in ("GEMINI_API_KEY_ESTUDIO", "GEMINI_API_KEY_ESTUDIO_2", "GEMINI_API_KEY_ESTUDIO_3")} - {""}


def _claves(modulo):
    if modulo == "estudio" and _estudio():   # v2 · el estudio de referentes va al proyecto del estudio (gratis, aparte)
        return sorted(_estudio())[:1]
    if _pago():                # v2 · modo pago: UNA sola clave de producción, sin rotar claves de otras cuentas
        k = (_os.environ.get("GEMINI_API_KEY") or "").strip()
        return [k] if k else []
    k1 = (_os.environ.get("GEMINI_API_KEY") or "").strip()
    k2 = (_os.environ.get("GEMINI_API_KEY_2") or "").strip()
    k3 = (_os.environ.get("GEMINI_API_KEY_3") or "").strip()   # opcional: tercera clave, de respaldo para todo (sobre todo la voz)
    if modulo == "largo":      # el episodio largo usa primero la 3ª clave: así la voz no compite con el cupo que gastan los reels
        orden = [k3, k2, k1]
    else:
        orden = [k2, k3, k1] if modulo in _DE_FONDO else [k1, k3, k2]
    return [k for i, k in enumerate(orden) if k and k not in orden[:i]]


def _instalar():
    try:
        import requests.sessions as _rs
    except Exception:
        return
    if getattr(_rs.Session.request, "_dos_claves", False):
        return
    original = _rs.Session.request

    def request(self, method, url, *a, **kw):
        if _HOST not in str(url):
            return original(self, method, url, *a, **kw)
        h = kw.get("headers") or {}
        if (h.get("x-goog-api-key") or h.get("X-Goog-Api-Key") or "").strip() in _estudio():
            return original(self, method, url, *a, **kw)      # v2 · el estudio usa SOLO sus claves (proyecto aparte)
        modulo = _modulo_llamador()
        if modulo == "largo" and _pago():   # v2 · el episodio largo puede usar como mucho el 30 % del presupuesto: los reels primero
            try:
                from fx import gasto as _g
                if _g.del_mes() >= 0.3 * _g.tope():
                    return _g._Falsa()
            except Exception:
                pass
        claves = _claves(modulo)
        if len(claves) == 1:      # una sola clave elegida (modo pago o estudio): se usa esa, sin rotar
            headers = {h: v for h, v in (kw.get("headers") or {}).items() if h.lower() != "x-goog-api-key"}
            headers["x-goog-api-key"] = claves[0]
            return original(self, method, url, *a, **dict(kw, headers=headers))
        if len(claves) < 2:
            return original(self, method, url, *a, **kw)
        resp = None
        for k in claves:
            headers = dict(kw.get("headers") or {})
            params = kw.get("params")
            if any(h.lower() == "x-goog-api-key" for h in headers):
                headers = {h: v for h, v in headers.items() if h.lower() != "x-goog-api-key"}
                headers["x-goog-api-key"] = k
            elif isinstance(params, dict) and "key" in params:
                params = dict(params, key=k)
            else:
                headers["x-goog-api-key"] = k
            kw2 = dict(kw, headers=headers)
            if params is not None:
                kw2["params"] = params
            resp = original(self, method, url, *a, **kw2)
            if resp.status_code not in (429, 403, 401) and not (resp.status_code == 400 and "API key" in resp.text[:300]):   # 401: clave inválida → la siguiente
                return resp
        return resp

    request._dos_claves = True
    _rs.Session.request = request


# v2 · freno de gasto: cuenta lo que cuesta cada pedido y corta al llegar al tope mensual (VL_TOPE_USD).
# Se instala ANTES que la rotación, así cuenta cada pedido real con la clave que de verdad se usó.
try:
    from fx import gasto as _gasto
    _gasto.instalar()
except Exception:
    pass

_instalar()
