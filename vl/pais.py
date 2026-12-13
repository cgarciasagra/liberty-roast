# -*- coding: utf-8 -*-
"""
PAÍS DEL CANAL · pone en cada módulo los datos del país del canal (vl/pais_us.py) sin tocar los de Vara
=====================================================================================================
Cada módulo con datos de un país llama, después de definirlos:   pais.aplicar(globals(), "fotos")
  · Vara (Argentina): no cambia nada.
  · Canal de EE.UU.: personas, lugares, gobierno, fuentes de noticias y tendencias pasan a ser los de EE.UU.
    Los gestos de las fotos se SUMAN (los nombres de archivo pueden estar en castellano o en inglés).
  · Canal en inglés: además, las palabras y textos visibles en inglés.
"""
import json, os

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SUMAR = {"GESTOS", "GESTO_GANA", "GESTO_PIERDE"}


def _canal():
    try:
        from fx import canal
        c = json.load(open(os.path.join(_RAIZ, "config.json"), encoding="utf-8"))
        return canal.pais(c), canal.idioma(c)
    except Exception:
        return "ar", "es"


def _sumar(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return "(?:%s)|(?:%s)" % (a, b)
    if isinstance(a, dict) and isinstance(b, dict) and len(a) == len(b):
        return {k: _sumar(v, w) for (k, v), w in zip(a.items(), b.values())}
    return b


def aplicar(g, modulo):
    pais, idioma = _canal()
    if pais == "ar":
        return
    from . import pais_us as P
    cambios = dict(P.PAIS.get(modulo) or {})
    if idioma == "en":
        cambios.update(P.INGLES.get(modulo) or {})
    for k, v in cambios.items():
        g[k] = _sumar(g[k], v) if (k in _SUMAR and k in g) else v
