"""
BORRAR una publicación ya hecha (placa o reel) de Facebook e Instagram.
Uso (desde el panel o Actions): tarea "borrar" con objetivo = número de issue (ej. 9) o id de la placa/reel.
Facebook se borra por la API. Instagram: Meta no siempre lo permite por API; si no se puede, avisa para borrarlo a mano.
"""
import os, sys
from .comun import leer_estado, guardar_estado, iso, log
from . import meta, github


def buscar(est, obj):
    obj = str(obj).strip().lstrip("#")
    for grupo in ("placas", "reels"):
        for k, x in est.get(grupo, {}).items():
            if k == obj or str(x.get("issue")) == obj:
                return grupo, x
    return None, None


def main():
    obj = (sys.argv[1] if len(sys.argv) > 1 else "") or os.environ.get("VL_OBJETIVO", "")
    est = leer_estado()
    grupo, x = buscar(est, obj)
    if not x:
        raise SystemExit("No encontré la publicación '%s'." % obj)
    tok = meta.token_pagina()
    res = []
    fb = x.get("facebook_id") or x.get("fb_id")
    if fb:
        try:
            meta.llamar("DELETE", fb, tok)
            res.append("Facebook: borrada ✅"); x["borrado_fb"] = iso()
        except Exception as e:
            res.append("Facebook: no se pudo borrar (%s)" % str(e)[:150])
    ig = x.get("media_id") or x.get("ig_id")
    if ig:
        try:
            meta.llamar("DELETE", ig, tok)
            res.append("Instagram: borrada ✅"); x["borrado_ig"] = iso()
        except Exception as e:
            res.append("Instagram: Meta no deja borrarla por la API; hay que borrarla a mano desde la app (%s)" % (x.get("permalink") or ig))
    x["estado"] = "borrado"
    guardar_estado(est)
    log(" · ".join(res))
    if x.get("issue") and github.activo():
        github.comentar(x["issue"], "🗑️ Publicación borrada a pedido del dueño.\n\n" + "\n".join("- " + r for r in res))
        github.cerrar(x["issue"], ["borrado"])


if __name__ == "__main__":
    main()
