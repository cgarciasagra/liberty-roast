# -*- coding: utf-8 -*-
"""
MEDIR · lee las métricas de cada reel y aprende
===============================================
A las 24 h, 72 h y 7 días de publicado pide a Instagram: alcance, vistas, comentarios, compartidos, guardados,
me gusta, tiempo promedio visto y tasa de salteo. Con eso puntúa el reel y le enseña al sistema.
Cada 'dias_para_evaluar' días ajusta cuántos reels por día conviene publicar.
Escribe datos/RESUMEN.md con lo aprendido, en castellano.
"""
import os, statistics, datetime
from .comun import RAIZ, cfg, leer_estado, guardar_estado, ahora, iso, desde_iso, log
from . import meta, aprender, youtube


def ajustar_frecuencia(c, est):
    f = est["frecuencia"]
    dias = c["frecuencia"]["dias_para_evaluar"]
    if f.get("ultimo_ajuste") and (ahora() - desde_iso(f["ultimo_ajuste"])).days < dias:
        return
    # alcance total (Instagram + Facebook): Facebook es la red que paga, no puede quedar afuera de la decisión
    alc = lambda r: ((r.get("metricas_72h") or {}).get("reach") or 0) + ((r.get("fb_72h") or {}).get("reach") or (r.get("fb_72h") or {}).get("views") or 0)
    medidos = [r for r in est["reels"].values() if (r.get("metricas_72h") or r.get("fb_72h")) and r.get("publicado")]
    lim = ahora() - datetime.timedelta(days=dias)
    lim2 = lim - datetime.timedelta(days=dias)
    rec = [alc(r) for r in medidos if desde_iso(r["publicado"]) >= lim]
    ant = [alc(r) for r in medidos if lim2 <= desde_iso(r["publicado"]) < lim]
    actual = f.get("por_dia", c["frecuencia"]["inicial"])
    if len(rec) < 6:
        return
    if not ant:
        f.update({"ultimo_ajuste": iso(), "mediana_alcance": statistics.median(rec)}); return
    m_rec, m_ant = statistics.median(rec), statistics.median(ant)
    nuevo = actual
    if m_rec >= 0.85 * m_ant and actual < c["frecuencia"]["maximo"]:
        nuevo = actual + 1
    elif m_rec < 0.65 * m_ant and actual > c["frecuencia"]["minimo"]:
        nuevo = actual - 1
    f.update({"por_dia": nuevo, "ultimo_ajuste": iso(), "mediana_alcance": m_rec, "mediana_anterior": m_ant})
    if nuevo != actual:
        log("Frecuencia: %d → %d reels por día (alcance mediano %d vs %d)" % (actual, nuevo, m_rec, m_ant))


def _etapas_de(est, r, h, tok):
    """Mide y acredita las etapas que ya vencieron (24 h, 72 h, 7 días) de UN reel. Devuelve cuántas midió."""
    n = 0
    for etapa, horas in (("24h", 24), ("72h", 72), ("7d", 168)):
        k = "metricas_" + etapa
        if h >= horas and k not in r:
            r[k] = meta.metricas(r["media_id"], tok) if r.get("media_id") else {}
            if isinstance(r[k], dict) and r[k]:   # vacío = no salió en Instagram (no se inventan métricas)
                r[k]["respuestas_pagina"] = r.get("respuestas", 0)
            if r.get("facebook_id"):
                try:
                    r["fb_" + etapa] = meta.metricas_facebook(r["facebook_id"], tok)
                except Exception as e:
                    log("Facebook métricas:", e)
            if r.get("youtube_id") and youtube.activo():
                try:
                    r["youtube_" + etapa] = youtube.metricas(r["youtube_id"])
                except Exception as e:
                    log("YouTube métricas:", e)
                if etapa == "24h" and r.get("youtube_gancho"):    # 13/12: el aprendizaje de ganchos de YouTube (video contra video)
                    try:
                        from fx import ganchos
                        an = youtube.analitica(r["youtube_id"], r.get("youtube_t") or r.get("publicado") or iso())
                        nota = an.get("averageViewPercentage")
                        if nota is None:
                            nota = (r.get("youtube_24h") or {}).get("viewCount")
                        ganchos.registrar_yt(est, r, float(nota) if nota is not None else None)
                    except Exception as e:
                        log("Gancho de YouTube no registrado:", str(e)[:120])
            vb = r.get("variante_b") or {}
            if vb.get("media_id") and k not in vb:     # 13/12: el gancho B (reel de prueba) se mide igual que el A
                try:
                    vb[k] = meta.metricas(vb["media_id"], tok) or {}
                except Exception as e:
                    log("Métricas del gancho B:", str(e)[:120]); vb[k] = {}
                if etapa == "24h":
                    try:
                        from fx import ganchos
                        ganchos.evaluar(est, r)
                    except Exception as e:
                        log("Prueba de ganchos no evaluada:", str(e)[:120])
            log("Métricas %s de %s: %s" % (etapa, r["id"], r[k]))
            n += 1
            if etapa in ("24h", "72h"):
                log("Puntaje %s: %.2f" % (etapa, aprender.acreditar(est, r, etapa)))
    return n


def etapas():
    """13/12 (dueño: "debe aprender y mejorar a cada minuto"): antes las etapas se medían una vez por día (la de 24 h podía
    llegar a las 47 h). Ahora la red de seguridad (cada 30 minutos) llama a esto: mide SOLO lo que venció y lo acredita
    enseguida, así el aprendizaje usa los números apenas existen. Es liviano: si no venció nada, no consulta a Meta."""
    est = leer_estado()
    pub = [r for r in est["reels"].values() if r["estado"] == "publicado" and (r.get("media_id") or r.get("facebook_id") or r.get("youtube_id"))]
    hs = lambda r: (ahora() - desde_iso(r["publicado"])).total_seconds() / 3600
    vencidas = [r for r in pub if any(hs(r) >= x and "metricas_" + et not in r for et, x in (("24h", 24), ("72h", 72), ("7d", 168)))]
    if not vencidas:
        return 0
    tok = meta.token_pagina()
    n = sum(_etapas_de(est, r, hs(r), tok) for r in vencidas)
    guardar_estado(est)
    log("📈 Etapas medidas y acreditadas al momento: %d" % n)
    return n


def main():
    c, est = cfg(), leer_estado()
    # también los que salieron solo en Facebook o YouTube (si Instagram falló ese día)
    pub = [r for r in est["reels"].values() if r["estado"] == "publicado" and (r.get("media_id") or r.get("facebook_id") or r.get("youtube_id"))]
    if not pub:
        log("Todavía no hay reels publicados para medir."); resumen(est); return
    tok = meta.token_pagina()
    for r in sorted(pub, key=lambda x: x["publicado"]):
        h = (ahora() - desde_iso(r["publicado"])).total_seconds() / 3600
        _etapas_de(est, r, h, tok)
        if h < 168 and not r.get("metricas_7d"):
            try:
                r["vivo"] = {"ig": meta.metricas(r["media_id"], tok) if r.get("media_id") else {}, "t": iso()}
                if r.get("youtube_id") and youtube.activo():
                    try:
                        r["vivo"]["yt"] = youtube.metricas(r["youtube_id"])
                    except Exception as e:
                        log("YouTube métricas en vivo:", str(e)[:100])
                if r.get("facebook_id"):
                    r["vivo"]["fb"] = meta.metricas_facebook(r["facebook_id"], tok)
            except Exception as e:
                log("Métricas en vivo:", e)
    if aprender.recalcular(est):
        log("🧠 Aprendizaje recalculado con la forma de puntuar v%d (sin ventajas regaladas de arranque)" % aprender.VERSION)
    aprender.reacreditar_pendientes(est)
    ajustar_frecuencia(c, est)
    guardar_estado(est)
    resumen(est)


TITULOS = (("tema", "Temas de noticia"), ("tono", "Tono"), ("gancho_tipo", "Tipo de gancho"), ("cierre", "Cierre"),
           ("duracion", "Duración"), ("hora", "Horarios"), ("voz", "Voz"), ("tema_visual", "Estilo visual"),
           ("hablante", "Quién habla en el fragmento (figura reconocida / nombre desconocido / panelista)"),
           ("pos_clip", "Dónde va el fragmento en el reel"))


def resumen(est):
    lin = ["# Lo que aprendió Vara Libertaria", "", "_Actualizado: %s_" % ahora().strftime("%d/%m/%Y %H:%M"), ""]
    pub = [r for r in est["reels"].values() if r["estado"] == "publicado"]
    lin += ["**Reels publicados:** %d · **Reels por día ahora:** %s" % (len(pub), est["frecuencia"].get("por_dia", "-")), ""]
    for grupo, titulo in TITULOS:
        b = est["brazos"].get(grupo, {})
        if not b:
            continue
        lin += ["## " + titulo, "", "| Opción | Usos | Tasa de éxito |", "|---|---|---|"]
        for k, v in sorted(b.items(), key=lambda kv: -(kv[1]["ok"] + 1) / (kv[1]["ok"] + kv[1]["mal"] + 2)):
            lin.append("| %s | %d | %.0f%% |" % (k, v["usos"], 100 * (v["ok"] + 1) / (v["ok"] + v["mal"] + 2)))
        lin.append("")
    mejores = sorted([r for r in pub if r.get("puntaje") is not None], key=lambda r: -r["puntaje"])[:5]
    if mejores:
        lin += ["## Los 5 mejores reels", ""]
        for r in mejores:
            m = r.get("metricas_72h") or r.get("metricas_24h") or {}
            lin.append("- **%.2f** · \"%s\" · alcance %s · comentarios %s · compartidos %s · [ver](%s)" % (
                r["puntaje"], r["guion"]["beats"][0]["voz"], m.get("reach"), m.get("comments"), m.get("shares"), r.get("permalink")))
    os.makedirs(os.path.join(RAIZ, "datos"), exist_ok=True)
    open(os.path.join(RAIZ, "datos", "RESUMEN.md"), "w", encoding="utf-8").write("\n".join(lin) + "\n")


if __name__ == "__main__":
    import sys
    etapas() if sys.argv[1:2] == ["etapas"] else main()
