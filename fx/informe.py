# -*- coding: utf-8 -*-
"""
INFORME SEMANAL PARA EL DUEÑO · cada lunes, un aviso en GitHub (te llega por mail) con lo que pasó y qué conviene hacer.
No gasta IA: todo sale de los datos guardados. También queda en datos/INFORME.md.

Uso:  python -m fx.informe          (lo genera ya)
"""
import os, json, datetime
from vl.comun import DATOS, cfg, log, iso, ahora, desde_iso, leer_estado, leer_json, guardar_json
from . import aprender, canal

ARCH = os.path.join(DATOS, "INFORME.md")
MARCA = os.path.join(DATOS, "biblioteca", "informe.json")


def _ranking_brazos(est, grupo, minimo=1):
    out = []
    for k, b in (est.get("brazos", {}).get(grupo) or {}).items():
        n = b.get("ok", 0) + b.get("mal", 0)
        if b.get("usos", 0) >= minimo:
            out.append((k, b.get("usos", 0), (b.get("ok", 0) + 1) / (n + 2)))
    return sorted(out, key=lambda x: -x[2])


def armar(c=None):
    c = c or cfg()
    p = canal.persona(c)
    est = leer_estado()
    desde = (ahora() - datetime.timedelta(days=7)).isoformat()[:19]
    semana = [r for r in est.get("reels", {}).values() if r.get("estado") == "publicado" and str(r.get("publicado", ""))[:19] >= desde]
    fichas = [(aprender.ficha(r), r) for r in semana]
    fichas = [(f, r) for f, r in fichas if f]
    L = ["# Informe semanal · %s" % p["nombre"], "_%s_" % ahora().strftime("%d/%m/%Y"), ""]
    tot_v = sum(f["vistas"] for f, _ in fichas)
    L += ["## La semana en números", "",
          "- Reels publicados: **%d** (v2: %d)" % (len(semana), sum(1 for r in semana if (r.get("estilo") or {}).get("motor") == "v2")),
          "- Vistas en Instagram (24-72 h de cada reel): **%s**" % format(tot_v, ",").replace(",", "."),
          "- Comentarios: **%d** · Compartidos: **%d**" % (sum(f["com"] for f, _ in fichas), sum(f["sh"] for f, _ in fichas))]
    if fichas:
        ret = sum(f["ret"] for f, _ in fichas) / len(fichas)
        skips = [float(f["skip"]) for f, _ in fichas if f["skip"] is not None]
        L.append("- Se vio en promedio el **%d%%** de cada video%s" % (ret, (" · lo pasaron al principio: **%d%%**" % (sum(skips) / len(skips))) if skips else ""))
        fb = sum(int((r.get("fb_24h") or {}).get("views") or 0) for r in semana)
        L.append("- Vistas en Facebook (la red que paga): **%d**" % fb)
    L += ["", "## Los mejores y los peores de la semana", ""]
    if fichas:
        orden = sorted(fichas, key=lambda x: -x[0]["p"])
        L.append("| | Gancho | Vistas | Vio el % | Lo pasaron | Coment. | Estructura |")
        L.append("|---|---|---|---|---|---|---|")
        for i, (f, r) in enumerate(orden[:3] + ([] if len(orden) <= 3 else orden[-2:])):
            g = r.get("guion") or {}
            L.append("| %s | %s | %d | %d%% | %s%% | %d | %s |" % ("🏆" if i < 3 else "⚠️", g.get("beats", [{}])[0].get("voz", "")[:70].replace("|", "/"),
                                                         f["vistas"], f["ret"], f["skip"], f["com"], g.get("estructura") or g.get("formato") or "-"))
    else:
        L.append("Todavía no hay métricas de esta semana.")
    for grupo, titulo in (("estructura", "Estructuras (las del manual) que mejor le rinden a ESTE canal"),
                          ("formato", "Formatos"), ("hora", "Horarios")):
        rk = _ranking_brazos(est, grupo)
        if rk:
            L += ["", "## " + titulo, ""] + ["- %s · usada %d veces · rendimiento %d%%" % (k, n, t * 100) for k, n, t in rk[:6]]
    try:
        from . import biblioteca
        e = biblioteca.estado()
        L += ["", "## Biblioteca de éxitos", "",
              "- Videos de referentes desarmados: **%d** (en cola: %d)" % (e["fichas"], e["en_cola"]),
              "- Estructuras comprobadas en el manual: **%d**" % e["estructuras"],
              "- Chicanas históricas guardadas: **%d** · Afirmaciones de la oposición archivadas: **%d**" % (e["chicanas"], e.get("dichos_oposicion", 0))]
        nuevas = [x for x in biblioteca.chicanas() if str(x.get("guardada", ""))[:19] >= desde][:5]
        if nuevas:
            L += ["", "**Chicanas nuevas más fuertes:**"] + ['- "%s" — %s (%s)' % (x.get("texto", "")[:160], x.get("autor", ""), x.get("fuente", "")) for x in nuevas]
    except Exception:
        pass
    try:
        from . import gasto
        g = gasto.resumen()
        if g["usd"] or g["tope"]:
            L += ["", "## Gasto de IA del mes", "",
                  "- **USD %.2f** de un tope de **USD %s** (%s)" % (g["usd"], g["tope"] or "—", g["mes"])]
            L += ["- %s: USD %.2f en %d pedidos" % (m, v["usd"], v["llamadas"]) for m, v in sorted(g["por_modelo"].items(), key=lambda x: -x[1]["usd"])[:6]]
    except Exception:
        pass
    avisos = [a for a in est.get("avisos", []) if str(a.get("fecha", ""))[:19] >= desde]
    if avisos:
        tipos = {}
        for a in avisos:
            tipos[a.get("tipo", "?")] = tipos.get(a.get("tipo", "?"), 0) + 1
        L += ["", "## Turnos que no salieron", ""] + ["- %s: %d" % (k, v) for k, v in tipos.items()]
    # recomendaciones concretas, calculadas de los números (no opiniones)
    rec = []
    if fichas:
        skips = [float(f["skip"]) for f, _ in fichas if f["skip"] is not None]
        if skips and sum(skips) / len(skips) > 35:
            rec.append("Más de un tercio pasa el video en los primeros segundos: revisá los ganchos de la tabla. Respondé `descartar: gancho flojo` en los que no te frenen a vos.")
        fb = sum(int((r.get("fb_24h") or {}).get("views") or 0) for r in semana)
        if fb < max(50, tot_v * 0.05):
            rec.append("Facebook casi no recibe vistas: compartí a mano 1 o 2 reels por día en grupos grandes afines. Es lo que hace arrancar el alcance de una página nueva.")
        mejor = max(fichas, key=lambda x: x[0]["p"])[1]
        if (mejor.get("guion") or {}).get("estructura"):
            rec.append("La estructura de tu mejor reel fue **%s**: el aprendizaje ya la está priorizando." % mejor["guion"]["estructura"])
    rk = _ranking_brazos(est, "hora", 2)
    if len(rk) >= 3:
        rec.append("Tu mejor horario por ahora es las **%s**." % rk[0][0])
    try:
        from . import caras
        fl = caras.faltantes(1)[:10]
        if fl:
            rec.append("Voces que sonaron y no tienen foto libre (salen con sus iniciales): " +
                       ", ".join("**%s** (%d)" % (k, v["veces"]) for k, v in fl) +
                       ". Si conseguís una foto que puedas usar, subila a `fotos/` con el nombre en minúsculas y guiones "
                       "(ej. `pablo-duggan.jpg`) y el sistema la usa sola.")
    except Exception:
        pass
    if rec:
        L += ["", "## Qué conviene hacer esta semana", ""] + ["- " + x for x in rec]
    return "\n".join(L)


def si_toca(c=None, forzar=False):
    """Los lunes (una vez por semana): guarda el informe y abre un aviso en GitHub."""
    c = c or cfg()
    m = leer_json(MARCA, {})
    if not forzar:
        if ahora().weekday() != 0:
            return False
        if m.get("ultimo") and (ahora() - desde_iso(m["ultimo"])).total_seconds() < 5 * 86400:
            return False
    txt = armar(c)
    os.makedirs(os.path.dirname(MARCA), exist_ok=True)
    open(ARCH, "w", encoding="utf-8").write(txt)
    guardar_json(MARCA, {"ultimo": iso()})
    try:
        from vl import github
        if github.activo():
            github._req("POST", "/repos/%s/issues" % github.repo(),
                        json={"title": "📊 Informe semanal · %s" % ahora().strftime("%d/%m"), "body": txt,
                              "labels": ["informe"], "assignees": [github.repo().split("/")[0]]})
    except Exception as e:
        log("Informe: no pude abrir el aviso en GitHub (%s); quedó en datos/INFORME.md" % str(e)[:120])
    log("📊 Informe semanal generado")
    return True


if __name__ == "__main__":
    print(armar())
    si_toca(forzar=True)
