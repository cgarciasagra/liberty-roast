# -*- coding: utf-8 -*-
"""
CHEQUEO v2 · corre solo cada vez que se sube código (Actions → Chequeo automático).
Revisa que todo el sistema nuevo cargue y que el motor de video dibuje un reel de prueba de 2 segundos sin errores,
con las cifras exactas. Si algo falla, termina en rojo con el motivo.
"""
import os, sys, json, importlib, tempfile, traceback


def main():
    errores = []
    for m in ("ia", "canal", "memoria", "aprender", "escucha", "guionista", "voz", "visual", "render", "producir", "biblioteca", "informe", "gasto"):
        try:
            importlib.import_module("fx." + m)
        except Exception as e:
            errores.append("fx.%s no carga: %s" % (m, e))
    try:
        from fx import render, canal, visual
        from vl.comun import cfg
        c = cfg()
        p = canal.persona(c)
        print("Canal:", p["nombre"], "· idioma", p["idioma"], "· voz", (c.get("fx") or {}).get("voz") or p["voz_tts"])
        print("Tomas HD habilitadas:", len(visual.tomas_hd()))
        from fx import gasto
        print("Presupuesto:", "modo pago, tope USD %s por mes, gastado USD %.2f" % (gasto.tope(), gasto.del_mes()) if gasto.modo_pago() else "modo gratis")
        from fx import biblioteca
        print("Biblioteca:", json.dumps(biblioteca.estado(), ensure_ascii=False))
        valor = "21.4%" if p["idioma"] == "en" else "25,5%"
        spec = {"id": "chequeo", "dur": 2.0, "words": [{"w": "prueba", "a": 0.1, "b": 0.6}],
                "canal": {"marca": p["marca"], "mayus": True, "tema": p["tema"], "idioma": p["idioma"]},
                "beats": [{"tipo": "gancho", "t0": -1, "t1": 1.0, "pantalla": "Prueba del motor", "etiqueta": "OK", "media": []},
                          {"tipo": "dato", "t0": 1.0, "t1": 2.0, "dato": {"valor": valor, "label": "prueba"}, "media": []}]}
        out = os.path.join(tempfile.gettempdir(), "chequeo.mp4")
        seg = render.render("chequeo", spec, None, out, fps=10)
        print("Motor de video OK (%.1f s)" % seg)
    except Exception as e:
        errores.append("el motor de video falló: %s" % e)
        traceback.print_exc()
    if errores:
        print("\n".join("❌ " + x for x in errores))
        sys.exit(1)
    print("✅ Sistema v2 en orden")


if __name__ == "__main__":
    main()
