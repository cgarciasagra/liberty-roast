# -*- coding: utf-8 -*-
"""DIAGNÓSTICO · revisa que todo esté conectado: diarios, IA, voz, Meta y YouTube. GitHub → Actions → Run workflow → diagnostico."""
import os, json, tempfile
from .comun import cfg, log, iso, DATOS
from . import noticias, meta, youtube


R = {}


def marca(clave, estado, detalle=""):
    """Guarda cada chequeo para el panel (estado: ok / mal / falta / off)."""
    R[clave] = {"estado": estado, "detalle": str(detalle)[:200]}


def _guardar():
    os.makedirs(DATOS, exist_ok=True)
    json.dump({"fecha": iso(), "chequeos": R}, open(os.path.join(DATOS, "diagnostico.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    try:
        _main()
    finally:
        _guardar()


def _main():
    c = cfg()
    ok = True
    print("== Diarios ==")
    notas, estado = noticias.recolectar(c)
    for k, v in estado.items():
        print(("  ✓ " if isinstance(v, int) and v else "  ✗ ") + k + ": " + str(v))
    grupos = noticias.agrupar(notas, c)
    print("Noticias relevantes agrupadas:", len(grupos))
    for g in grupos[:3]:
        print("  ·", g["titulo"][:100], "(%d diarios)" % len(g["fuentes"]))
    if not grupos:
        ok = False; print("  ERROR: no llegó ninguna noticia")
    marca("noticias", "ok" if grupos else "mal", "%d noticias agrupadas" % len(grupos))

    print("\n== Termómetro (YouTube y Google Tendencias) ==")
    from . import termometro
    try:
        t = termometro.medir(c)
        for k, v in t["estado"].items():
            print(("  ✓ " if isinstance(v, int) else "  ✗ ") + k + ": " + str(v))
    except Exception as e:
        print("  ✗", e)

    print("\n== IA (Gemini) ==")
    if os.environ.get("GEMINI_API_KEY"):
        from . import guion
        try:
            r, modelo = guion._gemini('Respondé solo {"ok": true}', c)
            print("  ✓ responde el modelo", modelo); marca("gemini", "ok", modelo)
        except Exception as e:
            print("  ✗", e, "→ se van a usar plantillas"); marca("gemini", "mal", e)
    else:
        print("  — sin GEMINI_API_KEY: se usan plantillas (funciona, pero menos creativo)"); marca("gemini", "falta")
    import requests as _rq
    for _n, _k in (("segunda", "GEMINI_API_KEY_2"), ("tercera", "GEMINI_API_KEY_3")):
        _v = os.environ.get(_k)
        if _v:
            _r = _rq.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": _v}, timeout=30)
            print("  %s %s clave (%s): %s" % ("✓" if _r.status_code == 200 else "✗", _n, _k, "anda" if _r.status_code == 200 else "error %s" % _r.status_code))
        else:
            print("  — sin %s (opcional: más cupo gratis)" % _k)

    print("\n== Dibujos (Cloudflare) ==")
    try:
        from . import dibujos
        if not dibujos.activo():
            print("  — sin CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN: los bloques sin foto usan la del bloque anterior")
        else:
            d = dibujos.escena_en_ingles('Congress passed another spending bill while grocery prices keep climbing')
            print("  ✓ escena:", d)
            k = dibujos.dibujar(d) if d else None
            if k:
                from . import bancos, github
                ruta = os.path.join(bancos.RAIZ, bancos.catalogo()[k]["archivo"])
                print("  ✓ dibujo generado:", k)
                if github.activo():
                    a = github.subir_asset(ruta)
                    github.avisar("🎨 Prueba de dibujo (no se publica)", "![dibujo](%s)\n\nEscena: %s" % (a["browser_download_url"], d))
            else:
                print("  ✗ no se pudo generar el dibujo")
    except Exception as e:
        print("  ✗ dibujos:", e)

    print("\n== Voz ==")
    try:
        from . import voz
        p = os.path.join(tempfile.gettempdir(), "prueba.mp3")
        for v in c["voz"]["voces"]:
            d, _ = voz.frase("Hi, this is Roasted by Liberty.", v, p, c, intentos=2)
            print("  ✓ %s (%.1f s)" % (v, d))
        marca("voz", "ok", ", ".join(c["voz"]["voces"]))
    except Exception as e:
        ok = False; print("  ✗", e); marca("voz", "mal", e)

    print("\n== IA de apoyo gratis (Groq / Cloudflare) ==")
    try:
        from . import ia_aux
        print("  GROQ_API_KEY", "OK" if os.environ.get("GROQ_API_KEY") else "FALTA")
        t = ia_aux.texto("Reply only with the word OK.", max_tokens=5)
        print("  %s texto de apoyo: %s" % ("✓" if t else "✗", (t or "sin respuesta")[:40]))
        p = os.path.join(tempfile.gettempdir(), "prueba.mp3")
        if os.environ.get("GROQ_API_KEY") and os.path.exists(p):
            sg = ia_aux.transcribir(p, "en")
            print("  %s Whisper grande: %s" % ("✓" if sg else "✗", " ".join(x[2] for x in (sg or []))[:80] or "sin respuesta"))
    except Exception as e:
        print("  ✗ IA de apoyo:", e)

    print("\n== Meta ==")
    for s in ("META_APP_SECRET", "META_USER_TOKEN"):
        print(" ", s, "OK" if os.environ.get(s) else "FALTA")
        marca(s.lower(), "ok" if os.environ.get(s) else "falta")
    try:
        tok = meta.token_pagina()
        p = meta.llamar("GET", c["meta"]["pagina_id"], tok, {"fields": "name,instagram_business_account{username}"})
        ig = p.get("instagram_business_account", {}).get("username")
        print("  ✓ Página:", p.get("name"), "· Instagram:", ig)
        print("  Límite de publicación:", meta.limite_publicacion(tok))
        marca("meta", "ok" if ig else "mal", "%s · IG: %s" % (p.get("name"), ig or "no vinculado"))
    except Exception as e:
        ok = False; print("  ✗", e); marca("meta", "mal" if os.environ.get("META_USER_TOKEN") else "falta", e)

    print("\n== YouTube ==")
    if c.get("youtube", {}).get("activo"):
        try:
            youtube._token(); print("  ✓ conectado")
            canal = youtube.mi_canal()   # que el permiso sea del canal correcto, no de otra cuenta de Google
            esperado = c.get("youtube", {}).get("canal_id")
            if not canal:
                ok = False; print("  ✗ el permiso no tiene ningún canal de YouTube")
            elif esperado and canal != esperado:
                ok = False; print("  ✗ el permiso es de OTRO canal (%s); el de la marca es %s" % (canal, esperado))
            else:
                print("  ✓ canal", canal); marca("youtube", "ok")
        except Exception as e:
            ok = False; print("  ✗", e); marca("youtube", "mal", e)
    else:
        print("  — desactivado (config.json → youtube.activo)"); marca("youtube", "off")

    marca("general", "ok" if ok else "mal")
    print("\nRESULTADO:", "✅ Todo en orden" if ok else "❌ Hay que revisar lo de arriba")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
