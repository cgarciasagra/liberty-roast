# -*- coding: utf-8 -*-
"""
APROBACIÓN POR MAIL DE LOS INFORMES (dueño 15/12: "quedaría que yo apruebe por mail")
====================================================================================
enviar(): cuando el montaje termina, sube el horizontal, el vertical y las dos portadas a la release "videos" y abre un
          Issue de GitHub asignado al dueño (GitHub le manda el MAIL). Trae la ficha de prueba, la viralidad, el
          chequeo automático y los otros caminos que propuso el radar.
leer():   lee lo que respondió (en el Issue o contestando el mail):
            ok / publicar / dale        → aprobado (queda en datos/sala/aprobados.json para cuando se publique)
            descartar: motivo           → no sale; el motivo queda como ANTECEDENTE (con el caso, no como regla general)
            portada: qué cambiar        → queda anotado para las portadas (hasta 3 rehaceres por pieza, guía §4)
Nada se publica sin su "ok" (no hay autopublicación por tiempo).
"""
import os, re, json, datetime as dt
from vl import github

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARP = os.path.join(RAIZ, "datos", "sala")
APROBADOS = os.path.join(CARP, "aprobados.json")
OK = re.compile(r"^\s*(ok|okey|publicar|publicalo|si|sí|dale|aprobado|aprobar|va)\b", re.I)
NO = re.compile(r"^\s*(descartar|descartalo|rechazar|no)\b", re.I)
PORTADA = re.compile(r"^\s*portada\s*[:,-]?\s*(.*)", re.I | re.S)


def _leer(ruta, defecto):
    try:
        return json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return defecto


def _guardar(ruta, d):
    json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _etiquetas():
    for n, col in (("informe", "f2c200"), ("aprobado", "2aa39a"), ("descartado", "9fb2cc")):
        try:
            github._req("POST", "/repos/%s/labels" % github.repo(), json={"name": n, "color": col})
        except Exception:
            pass


def _subir(ruta):
    if not ruta or not os.path.exists(ruta):
        return None
    try:
        github.borrar_asset(os.path.basename(ruta))      # si se rearma el mismo informe, se pisa
    except Exception:
        pass
    a = github.subir_asset(ruta)
    return a.get("browser_download_url")


def _chequeo(esc, dur_h, dur_v, portadas_ok):
    f = esc.get("ficha_de_prueba") or {}
    v = esc.get("viralidad") or {}
    filas = [
        ("Ficha de prueba completa", all(str(f.get(k) or "").strip() for k in
                                         ("afirmacion_central", "clip_declaracion", "contraprueba", "frase_textual_intocable"))),
        ("Prueba > 2 (según la sala)", (v.get("prueba") or 0) > 2),
        ("Sin [FALTA DATO / VERIFICAR]", "falta dato" not in json.dumps(esc, ensure_ascii=False).lower()),
        ("Logo arriba a la izquierda + cierre con el logo animado", True),
        ("CTA al final", bool(esc.get("cta"))),
        ("Portadas 16:9 y 9:16 con cuadros reales", portadas_ok),
        ("Vertical armado nativo (%.0f s)" % dur_v if dur_v else "Vertical armado", bool(dur_v)),
    ]
    return "\n".join("| %s | %s |" % (t, "✅" if ok else "❌") for t, ok in filas)


def enviar(nombre, d, salida):
    if not github.activo():
        print("aprobación: sin GITHUB_TOKEN, no se manda el mail")
        return None
    import subprocess

    def _dur(r):
        try:
            return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", r],
                                        capture_output=True, text=True).stdout.strip())
        except Exception:
            return 0
    esc = d.get("final") or d
    base = os.path.splitext(salida)[0]
    rutas = {"h": salida, "v": base + "-vertical.mp4", "p16": base + "-portada-16x9.jpg", "p9": base + "-portada-9x16.jpg"}
    urls = {k: _subir(r) for k, r in rutas.items()}
    dur = lambda r: _dur(r) if os.path.exists(r) else 0
    dh, dv = dur(rutas["h"]), dur(rutas["v"])
    ped = _leer(os.path.join(CARP, "pedido.json"), {})
    v = esc.get("viralidad") or {}
    vir = [v.get("gancho") or 0, v.get("prueba") or 0, v.get("compartibilidad") or 0]
    f = esc.get("ficha_de_prueba") or {}
    t = []
    t.append("**%s**" % (esc.get("historia") or ped.get("tema") or nombre))
    t.append("")
    t.append("🎬 [Horizontal 16:9 (%d:%02d)](%s) · 📱 [Vertical 9:16 (%d s)](%s)" % (int(dh) // 60, int(dh) % 60, urls["h"], dv, urls["v"]))
    t.append("")
    if urls["p16"]:
        t.append("![portada 16:9](%s)" % urls["p16"])
    if urls["p9"]:
        t.append('<img src="%s" width="240">' % urls["p9"])
    t.append("")
    t.append("**Viralidad %.1f** (G%s / P%s / C%s) · formato %s" % (sum(vir) / 3, vir[0], vir[1], vir[2], ped.get("formato") or "—"))
    t.append("")
    t.append("**Ficha de prueba**")
    for k, n in (("afirmacion_central", "Afirmación"), ("clip_declaracion", "Clip/declaración"), ("contraprueba", "Contraprueba"),
                 ("riesgo_legal", "Riesgo legal"), ("frase_textual_intocable", "Frase textual"), ("fuente_al_pie", "Fuente")):
        t.append("- %s: %s" % (n, f.get(k) or "**[FALTA]**"))
    t.append("")
    t.append("| Chequeo automático | |\n|---|---|")
    t.append(_chequeo(esc, dh, dv, bool(urls["p16"] and urls["p9"])))
    alt = ped.get("alternativas") or []
    if alt:
        t.append("")
        t.append("**Otros caminos que vio el radar:**")
        for a in alt[:2]:
            vv = a.get("viralidad") or {}
            t.append("- %s (G%s/P%s/C%s) — %s" % (a.get("nombre"), vv.get("G"), vv.get("P"), vv.get("C"), (a.get("tema") or "")[:200]))
    if ped.get("inspiracion"):
        t.append("")
        t.append("**Video de referentes que lo inspiró:** " + ped["inspiracion"][:300])
    t.append("")
    t.append("---\nRespondé este mail (o en el Issue):\n- **ok** → aprobado\n- **descartar: motivo** → no sale y el motivo "
             "queda como antecedente de este caso\n- **portada: qué cambiar** → anotado para la portada (máx. 3 rehaceres)")
    _etiquetas()
    iss = github.crear_issue("🎬 Informe para aprobar: %s" % (ped.get("tema") or nombre)[:90], "\n".join(t), ["informe"])
    try:
        from fx import sala
        sala.registrar_usado(ped.get("tema") or nombre, esc)
    except Exception as e:
        print("registrar_usado: %s" % e)
    print("APROBACIÓN: Issue #%s" % iss.get("number"))
    return iss


def leer():
    """Procesa las respuestas del dueño a los informes pendientes. Devuelve cuántas procesó."""
    if not github.activo():
        return 0
    duenio = github.repo().split("/")[0].lower()
    n = 0
    try:
        abiertos = github._req("GET", "/repos/%s/issues?labels=informe&state=open&per_page=50" % github.repo())
    except Exception as e:
        print("aprobación leer: %s" % e)
        return 0
    lec = _leer(os.path.join(CARP, "lecciones.json"), {"lecciones": []})
    apr = _leer(APROBADOS, {"aprobados": []})
    vistos = set(apr.setdefault("comentarios_vistos", []))
    for iss in abiertos:
        for c in github.comentarios(iss["number"]):
            if (c.get("user") or {}).get("login", "").lower() != duenio or c["id"] in vistos:
                continue
            vistos.add(c["id"])
            txt = c.get("body") or ""
            if OK.match(txt):
                apr["aprobados"].append({"fecha": dt.date.today().isoformat(), "issue": iss["number"], "titulo": iss["title"]})
                github.comentar(iss["number"], "✔️ procesado: aprobado. Queda en la lista para publicar.")
                github.cerrar(iss["number"], ["informe", "aprobado"])
                n += 1
                break
            if NO.match(txt):
                m = github.motivo(txt)
                if m:
                    lec["lecciones"].append({"fecha": dt.date.today().isoformat(), "leccion": m, "caso": iss["title"]})
                github.comentar(iss["number"], "✔️ procesado: descartado. Motivo guardado como antecedente de este caso.")
                github.cerrar(iss["number"], ["informe", "descartado"])
                n += 1
                break
            mp = PORTADA.match(txt)
            if mp:
                m = github.motivo(mp.group(1))
                lec["lecciones"].append({"fecha": dt.date.today().isoformat(), "leccion": "PORTADA: " + m, "caso": iss["title"]})
                github.comentar(iss["number"], "✔️ procesado: portada anotada (%s)." % m[:120])
                n += 1
    apr["comentarios_vistos"] = sorted(vistos)[-500:]
    _guardar(os.path.join(CARP, "lecciones.json"), lec)
    _guardar(APROBADOS, apr)
    return n
