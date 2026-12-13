# -*- coding: utf-8 -*-
"""
REVISIÓN SEMANAL DE LOS NÚMEROS · la IA saca reglas de lo que más rindió y se aplican solas
==========================================================================================
12/12 (dueño): "que aprenda y cada reel sea cada vez mejor" y "no quiero que nada dependa de mi revisión semanal: mi
revisión es diaria, con cada reel".

Cada domingo (con el resumen semanal) la IA compara los reels que MÁS rindieron de la semana con los que MENOS rindieron
(sin mezclar reels de prueba con normales), mira los descartes del dueño y las lecciones vigentes, y:
  · guarda 0 a 5 REGLAS NUEVAS de los números ("Siempre…" / "Nunca…"), cada una con al menos 2 reels normales de evidencia.
  · borra las reglas DE LOS NÚMEROS que la semana desmintió. Las lecciones del dueño no se tocan: los números nunca pisan
    lo que él corrigió.
  · después vl/lecciones.ordenar() reescribe toda la lista en limpio.
Se aplica solo; el aviso es informativo (no hace falta responder).

Uso:  python -m vl.revision           (corre con el resumen semanal del domingo)
      python -m vl.revision forzar    (la vuelve a hacer aunque ya se haya hecho esta semana)
"""
import sys
from .comun import cfg, leer_estado, guardar_estado, ahora, iso, desde_iso, log
from . import lecciones

MINIMO = 4      # con menos reels medidos en la semana no hay con qué comparar


def _vistas(r):
    from .semanal import _vistas as v
    return v(r)


def _ficha(r):
    m = r.get("metricas_72h") or r.get("metricas_24h") or ((r.get("vivo") or {}).get("ig")) or {}
    beats = (r.get("guion") or {}).get("beats") or []
    voz = [str(b.get("voz") or "") for b in beats if b.get("voz")]
    est = r.get("estilo") or {}
    return {"id": r["id"], "vistas": _vistas(r), "puntaje": r.get("puntaje"), "formato": est.get("formato"), "tono": est.get("tono"),
            "duracion_s": round(float(r.get("duracion") or 0)), "salteo_%": m.get("reels_skip_rate"),
            "seg_vistos": round(float(m.get("ig_reels_avg_watch_time") or 0) / 1000, 1),
            "compartidos": m.get("shares"), "comentarios": m.get("comments"), "prueba": bool(r.get("trial")),
            "noticia": ((r.get("noticia") or {}).get("titulo") or "")[:120], "gancho": (voz[0] if voz else "")[:160],
            "guion": " / ".join(voz)[:700]}


PEDIDO = """Sos el director de contenido de Vara Libertaria, un canal partidario de humor político en reels.
OBJETIVO DEL CANAL: máximas visualizaciones para la mejor monetización (lo que paga son las reproducciones y el tiempo visto;
los compartidos traen gente nueva). Partidario, con chicana, que el rival salte, temas del día, datos verificados.

Abajo están los reels de esta semana que MÁS rindieron, los que MENOS rindieron, los que el dueño DESCARTÓ (con su motivo)
y las LECCIONES VIGENTES (reglas que el guionista ya cumple).

1. Compará los mejores con los peores: ¿qué tienen los mejores que los peores no? (gancho, tema, quién aparece, formato,
   duración, tono, filo, dónde va la cita). Basate en los números, no en gustos.
   OJO: los reels con "prueba": true se mostraron SOLO a gente que no sigue la página (reels de prueba de Instagram):
   tienen menos vistas por eso, no por el contenido. Nunca saques una regla comparando un reel de prueba con uno normal.
2. Sacá entre 0 y 5 REGLAS NUEVAS (se aplican solas, sin que nadie las revise: sé exigente). Cada una: general (sirve
   para TODOS los reels que vienen, no para uno), accionable, empezando con "Siempre…" o "Nunca…", y con la evidencia
   corta que la respalda: AL MENOS 2 reels normales (no de prueba) que la muestren. No repitas una lección vigente y
   nunca contradigas una lección del DUEÑO. Si no hay evidencia suficiente, no inventes: devolvé menos o ninguna.
3. Revisá las lecciones vigentes de fuente NUMEROS y marcá para BORRAR las que los números de esta semana desmienten.
   Las de fuente DUEÑO no se borran nunca (no las pongas en "borrar"). Repetidas no hace falta marcarlas: se unen solas.

MEJORES:
%(mejores)s

PEORES:
%(peores)s

DESCARTES DEL DUEÑO:
%(descartes)s

LECCIONES VIGENTES (número · fuente · texto):
%(vigentes)s

Devolvé SOLO JSON:
{"resumen": "<3 líneas: qué funcionó y qué no esta semana, con números>",
 "nuevas": [{"regla": "Siempre…/Nunca…", "por_que": "<evidencia corta>"}],
 "borrar": [{"n": <número de la lección vigente>, "por_que": "<corto>"}]}"""


def _lista(fichas):
    import json
    return "\n".join(json.dumps(f, ensure_ascii=False) for f in fichas) or "-"


def proponer(c, est, forzar=False):
    semana = ahora().strftime("%G-%V")
    rv = est.get("revision") or {}
    if rv.get("semana") == semana and not forzar:
        log("La revisión de esta semana ya se hizo."); return None
    h = ahora()
    pubs = [r for r in est["reels"].values() if r.get("estado") == "publicado" and r.get("tipo") != "semanal"
            and r.get("guion") and r.get("publicado") and (h - desde_iso(r["publicado"])).total_seconds() < 7.5 * 86400
            and _vistas(r) > 0]
    if len(pubs) < MINIMO:
        log("Revisión semanal: solo %d reels medidos esta semana; todavía no alcanza para comparar." % len(pubs)); return None
    orden = sorted(pubs, key=lambda r: -_vistas(r))
    k = min(3, len(orden) // 2)
    mejores, peores = orden[:k], orden[-k:]
    descartes = [{"id": r["id"], "motivo": r.get("motivo_descarte"), "gancho": _ficha(r)["gancho"]}
                 for r in est["reels"].values() if r.get("estado") == "descartado" and r.get("motivo_descarte")
                 and r.get("creado") and (h - desde_iso(r["creado"])).total_seconds() < 7.5 * 86400]
    vigentes = lecciones.todas()
    prompt = PEDIDO % {"mejores": _lista([_ficha(r) for r in mejores]), "peores": _lista([_ficha(r) for r in peores]),
                       "descartes": _lista(descartes),
                       "vigentes": "\n".join("%d · %s · %s" % (i + 1, lecciones.fuente_de(x), x["regla"])
                                              for i, x in enumerate(vigentes)) or "-"}
    from fx import ia
    r, modelo = ia.json_(c, prompt, tipo="texto", temperatura=0.3)
    r = r if isinstance(r, dict) else {}
    nuevas = [x for x in (r.get("nuevas") or []) if isinstance(x, dict) and len(str(x.get("regla") or "")) >= 15
              and str(x.get("por_que") or "").strip()][:5]
    borrar = []
    for x in (r.get("borrar") or [])[:8]:
        try:
            n = int(x.get("n"))
        except Exception:
            continue
        if 1 <= n <= len(vigentes) and lecciones.fuente_de(vigentes[n - 1]) == "numeros" \
                and vigentes[n - 1]["regla"] not in [b["regla"] for b in borrar]:
            borrar.append({"regla": vigentes[n - 1]["regla"], "por_que": str(x.get("por_que") or "")})
    etiqueta = "números de la semana %s" % semana
    hechas = [x for x in nuevas if lecciones.agregar(x["regla"].strip(), etiqueta, fuente="numeros")]
    quitadas = [x for x in borrar if lecciones.quitar(x["regla"], "%s: %s" % (etiqueta, x["por_que"]))]
    ordenada = None
    try:
        ordenada = lecciones.ordenar(c)
    except Exception as e:
        log("No pude ordenar las lecciones:", str(e)[:150])
    linea = lambda r: "- %s vistas · %s · _«%s»_" % (format(_vistas(r), ",").replace(",", "."), ((r.get("noticia") or {}).get("titulo") or "")[:70],
                                                    _ficha(r)["gancho"][:90])
    cuerpo = ["### 📋 Revisión de la semana %s" % semana, "", str(r.get("resumen") or "").strip(), "",
              "**Lo que mejor anduvo:**"] + [linea(x) for x in mejores] + ["", "**Lo que peor anduvo:**"] + [linea(x) for x in peores]
    cuerpo += ["", "---", "#### ✅ Reglas nuevas que aprendió de los números (ya aplicadas)"]
    cuerpo += ["- %s  \n   _por qué: %s_" % (x["regla"].strip(), str(x.get("por_que") or "").strip()) for x in hechas] or ["_ninguna: no hubo evidencia suficiente_"]
    cuerpo += ["", "#### 🗑️ Reglas de los números que la semana desmintió (ya borradas)"]
    cuerpo += ["- ~~%s~~  \n   _por qué: %s_" % (x["regla"], x["por_que"]) for x in quitadas] or ["_ninguna_"]
    if ordenada:
        cuerpo += ["", "🧹 Lista ordenada: %s." % ordenada]
    cuerpo += ["", "---", "**Ya está aplicado: no hace falta que respondas.** Tus lecciones (descartes y `aprender:`) no se "
               "tocan: los números nunca pisan lo que corregiste vos. Si una regla de acá no te gusta, respondé en el aviso "
               "de cualquier reel `aprender: nunca …` y gana la tuya."]
    from . import github
    titulo = "📋 Revisión semanal %s · lo que aprendió de los números" % semana
    numero = None
    if github.activo():
        iss = github.crear_issue(titulo, "\n".join(cuerpo), ["aviso"])
        numero = iss.get("number")
        try:
            github.cerrar(numero, ["aviso"])
        except Exception as e:
            log("No pude cerrar el aviso informativo:", str(e)[:120])
    else:
        log("\n".join(cuerpo))
    est["revision"] = {"semana": semana, "issue": numero, "creada": iso(), "modelo": modelo, "aplicada": iso(),
                       "nuevas": [x["regla"].strip() for x in hechas], "borradas": [x["regla"] for x in quitadas]}
    guardar_estado(est)
    log("📋 Revisión semanal aplicada: %d reglas nuevas y %d borradas (aviso #%s)" % (len(hechas), len(quitadas), numero))
    return numero


def main(forzar=False):
    c, est = cfg(), leer_estado()
    try:
        proponer(c, est, forzar)
    except RuntimeError as e:
        log("Revisión semanal: la IA no respondió (%s); se reintenta la próxima." % str(e)[:200])


if __name__ == "__main__":
    main(forzar="forzar" in sys.argv)
