# -*- coding: utf-8 -*-
"""DIAGNÓSTICO · revisa que todo esté conectado: diarios, IA, voz, Meta y YouTube. GitHub → Actions → Run workflow → diagnostico."""
import os, tempfile
from .comun import cfg, log
from . import noticias, meta, youtube


def main():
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
            print("  ✓ responde el modelo", modelo)
        except Exception as e:
            print("  ✗", e, "→ se van a usar plantillas")
    else:
        print("  — sin GEMINI_API_KEY: se usan plantillas (funciona, pero menos creativo)")
    k2 = os.environ.get("GEMINI_API_KEY_2")
    if k2:
        import requests
        r2 = requests.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": k2}, timeout=30)
        print("  %s segunda clave (comentarios, radio, estudio y respaldo si se agota el cupo): %s"
              % ("✓" if r2.status_code == 200 else "✗", "anda" if r2.status_code == 200 else "error %s" % r2.status_code))
    else:
        print("  — sin GEMINI_API_KEY_2: todo usa una sola clave (cargala para duplicar el cupo gratis)")
    k3 = os.environ.get("GEMINI_API_KEY_3")
    if k3:
        import requests
        r3 = requests.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": k3}, timeout=30)
        print("  %s tercera clave (respaldo de todo, sobre todo de la voz): %s"
              % ("✓" if r3.status_code == 200 else "✗", "anda" if r3.status_code == 200 else "error %s" % r3.status_code))

    print("\n== Dibujos (Cloudflare) ==")
    try:
        from . import dibujos
        if not dibujos.activo():
            print("  — sin CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN: los bloques sin foto usan la del bloque anterior")
        else:
            d = dibujos.escena_en_ingles('Milei sacó el cartel del Banco Central y dijo que un cartel no llena la heladera')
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
            d, _ = voz.frase("Hola, esto es Vara Libertaria.", v, p, c, intentos=2)
            print("  ✓ %s (%.1f s)" % (v, d))
    except Exception as e:
        ok = False; print("  ✗", e)

    print("\n== IA de apoyo gratis (Groq / Cloudflare) ==")
    try:
        from . import ia_aux
        print("  GROQ_API_KEY", "OK" if os.environ.get("GROQ_API_KEY") else "FALTA")
        t = ia_aux.texto("Reply only with the word OK.", max_tokens=5)
        print("  %s texto de apoyo: %s" % ("✓" if t else "✗", (t or "sin respuesta")[:40]))
        p = os.path.join(tempfile.gettempdir(), "prueba.mp3")
        if os.environ.get("GROQ_API_KEY") and os.path.exists(p):
            sg = ia_aux.transcribir(p, "es")
            print("  %s Whisper grande: %s" % ("✓" if sg else "✗", " ".join(x[2] for x in (sg or []))[:80] or "sin respuesta"))
    except Exception as e:
        print("  ✗ IA de apoyo:", e)

    print("\n== Meta ==")
    for s in ("META_APP_SECRET", "META_USER_TOKEN"):
        print(" ", s, "OK" if os.environ.get(s) else "FALTA")
    try:
        tok = meta.token_pagina()
        p = meta.llamar("GET", c["meta"]["pagina_id"], tok, {"fields": "name,instagram_business_account{username}"})
        print("  ✓ Página:", p.get("name"), "· Instagram:", p.get("instagram_business_account", {}).get("username"))
        print("  Límite de publicación:", meta.limite_publicacion(tok))
    except Exception as e:
        ok = False; print("  ✗", e)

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
                print("  ✓ canal", canal)
        except Exception as e:
            ok = False; print("  ✗", e)
    else:
        print("  — desactivado (config.json → youtube.activo)")

    print("\nRESULTADO:", "✅ Todo en orden" if ok else "❌ Hay que revisar lo de arriba")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
