# -*- coding: utf-8 -*-
"""
RESUMEN SEMANAL · un video más largo (2 a 3 minutos) con las noticias que MEJOR anduvieron en nuestra página esa semana,
en cuenta regresiva del 5 al 1. Usa solo los datos y las citas que ya estaban verificados en esos reels.
Sale el domingo a la noche. Al durar más de 1 minuto, además suma para la monetización de Facebook.
"""
import re, json, datetime
from .comun import cfg, leer_estado, guardar_estado, ahora, iso, desde_iso, log
from . import guion, estudio

TXT = {
    "es": {"pedido": "Escribí el RESUMEN SEMANAL de nuestra página: una cuenta regresiva del puesto 5 al 1 con las noticias que más "
                     "anduvieron esta semana (el 1 es la que más vistas tuvo). Abajo están los guiones que ya publicamos, con sus datos "
                     "y citas YA VERIFICADOS.\nREGLAS:\n- Usá SOLO datos, números y citas que estén en esos guiones (copialos exactos). "
                     "Nada nuevo.\n- Primer bloque 'gancho' que NOMBRE al protagonista del puesto 1 (ej. 'Kicillof, Cristina y los K: lo que más los hizo enojar esta semana'), después para cada puesto "
                     "1 'titular' ('Puesto 5: …') y 1 o 2 bloques con lo más fuerte de ese reel (cita, dato o ironía), y al final una "
                     "'pregunta' que divida (cuál fue la peor de la semana), sin pedir que comenten.\n- Entre %d y %d palabras de voz en total. "
                     "Ritmo ágil: algo nuevo en pantalla cada 3 a 5 segundos.\n- En el JSON, 'elegida' va en 0.\n\nREELS DE LA SEMANA:\n%s\n\n%s",
           "fuente": "Resumen semanal", "titulo": "Resumen semanal: lo que más anduvo"},
    "en": {"pedido": "Write our page's WEEKLY ROUNDUP: a countdown from #5 to #1 of the stories that performed best this week "
                     "(#1 = most views). Below are the scripts we already published, with their ALREADY VERIFIED facts and quotes.\n"
                     "RULES:\n- Use ONLY facts, numbers and quotes found in those scripts (copy them exactly). Nothing new.\n"
                     "- First block 'gancho' that NAMES the #1 story's main character (e.g. 'Newsom, AOC and the Democrats: the week's biggest meltdowns, ranked'), then for each spot 1 'titular' ('Number 5: …') "
                     "and 1 or 2 blocks with the strongest bit of that reel (quote, number or irony), and at the end a 'pregunta' asking "
                     "which one was the worst of the week.\n- Between %d and %d spoken words in total. Fast pace: something new on screen "
                     "every 3 to 5 seconds.\n- In the JSON, 'elegida' is 0.\n\nTHIS WEEK'S REELS:\n%s\n\n%s",
           "fuente": "Weekly roundup", "titulo": "Weekly roundup: this week's top stories"},
}
PALABRAS = {"es": (330, 430), "en": (300, 400)}


def _vistas(r):
    """Vistas de Instagram + Facebook (lo último medido)."""
    ig = [((r.get("vivo") or {}).get("ig") or {}).get("views") or 0] + [(r.get(k) or {}).get("views") or 0 for k in ("metricas_7d", "metricas_72h", "metricas_24h")]
    fb = [((r.get("vivo") or {}).get("fb") or {}).get("views") or 0] + [(r.get(k) or {}).get("views") or 0 for k in ("fb_7d", "fb_72h", "fb_24h")]
    return max(ig) + max(fb)


def main(forzar=False):
    c, est = cfg(), leer_estado()
    if c.get("pausado") and not forzar:
        log("Sistema en pausa: no hay resumen semanal."); return
    idi = estudio._idioma(c)
    t = TXT[idi]
    semana = ahora().strftime("%G-%V")
    if any(r.get("tipo") == "semanal" and r.get("semana") == semana for r in est["reels"].values()) and not forzar:
        log("El resumen de esta semana ya se hizo."); return
    h = ahora()
    pubs = [r for r in est["reels"].values() if r.get("estado") == "publicado" and r.get("tipo") != "semanal" and r.get("guion")
            and r.get("publicado") and (h - desde_iso(r["publicado"])).total_seconds() < 7.5 * 86400]
    if len(pubs) < 4:
        log("Resumen semanal: solo %d reels publicados esta semana, todavía no alcanza." % len(pubs)); return
    top = sorted(pubs, key=lambda r: -_vistas(r))[:5]
    bloques, fuente = [], []
    for i, r in enumerate(reversed(top)):
        voz = " ".join(b.get("voz", "") for b in r["guion"]["beats"])
        extra = " ".join(str(b.get(k, "")) for b in r["guion"]["beats"] for k in ("cita", "valor", "titular", "etiqueta"))
        bloques.append("PUESTO %d · %s vistas · noticia: %s\nGUION: %s" % (5 - i if len(top) == 5 else len(top) - i, _vistas(r),
                                                                          r["noticia"]["titulo"], voz))
        fuente += [r["noticia"]["titulo"], voz, extra]
    lo, hi = PALABRAS[idi]
    pseudo = {"id": "semanal-" + semana, "titulo": t["titulo"], "fuente": t["fuente"], "fuentes": [t["fuente"]], "link": "",
              "tema": top[0]["noticia"].get("tema") or "politica", "resumen": " ".join(fuente)[:20000], "otros_titulos": []}
    problemas, g, modelo = None, None, None
    for intento in range(3):
        prompt = t["pedido"] % (lo, hi, "\n\n".join(bloques), guion.FORMATO)
        if problemas:
            prompt += "\n\n" + ("TU GUION ANTERIOR FUE RECHAZADO. Corregí esto:\n- " if idi == "es" else "YOUR PREVIOUS SCRIPT WAS REJECTED. Fix this:\n- ") + "\n- ".join(problemas)
        try:
            g, modelo = guion._gemini(prompt, c)
        except RuntimeError as e:
            log("Resumen semanal: la IA no respondió (%s); se reintenta la próxima." % e); return
        problemas = [p for p in guion.verificar(g, pseudo, "medio", c) if not re.search(r"palabra|word", p, re.I)]
        n_pal = sum(len(b.get("voz", "").split()) for b in g.get("beats", []))
        if n_pal < lo * 0.8:
            problemas.append(("Muy corto: %d palabras, tienen que ser entre %d y %d." if idi == "es" else
                              "Too short: %d words, it must be between %d and %d.") % (n_pal, lo, hi))
        if not problemas:
            break
        log("Resumen semanal, intento %d rechazado:" % (intento + 1), problemas)
    if problemas:
        log("Resumen semanal: no pasó el verificador; no se publica esta semana."); return
    for b in g.get("beats", []):
        if b.get("visual") in ("dato", "comparacion", "lista"):
            b.pop("buscar_imagen", None)
    try:
        from . import imagenes
        imagenes.validar(g, imagenes.catalogo())
    except Exception:
        pass
    from . import producir, publicar
    elec = guion.elegir_estilo(est, c)
    from .voz import VozNoNatural
    try:
        rid = producir.producir_uno(c, est, ahora().strftime("%H:%M"), ahora(), guion_dado=(g, pseudo, {"motor": modelo}),
                                    extra={"tipo": "semanal", "semana": semana, "top": [r["id"] for r in top]})
    except VozNoNatural as e:
        log("🎙️ Resumen semanal NO producido: %s (nunca con voz robótica; se reintenta en la próxima corrida)" % e)
        return None
    r = est["reels"][rid]
    if c["aprobacion"]["modo"] != "aprobar":
        r["estado"], r["programado"] = "aprobado", iso()
    guardar_estado(est)
    log("Resumen semanal listo: %s (%.0f s)" % (rid, r.get("duracion", 0)))
    publicar.subir_pendientes()
    publicar.publicar_listos()


if __name__ == "__main__":
    import sys
    main(forzar="forzar" in sys.argv)
