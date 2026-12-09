# -*- coding: utf-8 -*-
"""
RANKING DE LA SEMANA (formato "tierlist") · una placa (sábados, config.json → placas.tierlist) con filas por puesto.
En Vara todo va en castellano (puestos 1° a 4°); en Roasted, en inglés (S / A / B / C).
Copiado de lo que mejor les funciona a los referentes (las tierlists de Carajo rindieron 6 veces su promedio): la gente
comenta para discutir el ORDEN ("esto tendría que estar en S").
Reglas para que sea propio y verificado:
  · el orden NO lo decide la IA: sale de los comentarios y compartidos REALES de nuestras publicaciones de los últimos 7 días
    (Instagram + Facebook);
  · cada casillero se escribe SOLO con lo que ya dijo ese reel o placa (ya verificado): ningún nombre ni número nuevo;
  · sin fotos de nadie (solo texto): nada que corroborar ni derechos de imagen.
"""
import re, json
from .comun import ahora, desde_iso, norm, log, idioma_mal

TXT = {
    "es": {"titulo": "EL RANKING DE LA *SEMANA*",
           "letras": {"S": "1°", "A": "2°", "B": "3°", "C": "4°"}, "contexto": "Ordenado por lo que *más comentaron* ustedes en los últimos 7 días",
           "filas": {"S": "PRENDIÓ FUEGO", "A": "PICANTE", "B": "DIO QUE HABLAR", "C": "TIBIO"},
           "pregunta": "¿Qué cambiarías de lugar?", "fuente": "comentarios y compartidos de @varalibertaria", "medio": "Vara Libertaria",
           "pedido": "Armá los casilleros del RANKING DE LA SEMANA de nuestra página. El ORDEN ya está decidido (sale de los "
                     "comentarios reales): vos solo escribís el texto de cada casillero.\nREGLAS:\n- 'etiqueta': 2 a 6 palabras, "
                     "quién + qué hizo (ej. 'Kicillof y el impuestazo', 'La CGT y su paro número 9'), con ironía.\n- Usá SOLO nombres, "
                     "números y hechos que estén en el texto de ESA publicación. Nada nuevo, nada inventado, sin insultos.\n- 'caption': 2 a 3 "
                     "líneas con emojis, invitando a discutir el orden; termina con la pregunta '¿Qué cambiarías de lugar?'. Sin hashtags.\n"
                     "- 'hashtags': 1 a 3 específicos.\nDevolvé SOLO un JSON: {\"etiquetas\": {\"0\": \"...\", \"1\": \"...\"}, \"caption\": \"...\", "
                     "\"hashtags\": [\"...\"]}\n\nPUBLICACIONES (de la más comentada a la menos):\n%s"},
    "en": {"titulo": "THIS WEEK'S *TIER LIST*",
           "letras": {"S": "S", "A": "A", "B": "B", "C": "C"}, "contexto": "Ranked by what *you commented on most* in the last 7 days",
           "filas": {"S": "SET IT ON FIRE", "A": "SPICY", "B": "GOT PEOPLE TALKING", "C": "LUKEWARM"},
           "pregunta": "What would you move?", "fuente": "comments and shares on @roastedbyliberty", "medio": "Roasted by Liberty",
           "pedido": "Write the boxes for our page's WEEKLY TIER LIST. The ORDER is already decided (it comes from real comments): "
                     "you only write each box's text.\nRULES:\n- 'etiqueta': 2 to 6 words, who + what they did (e.g. 'Newsom and the gas tax', "
                     "'AOC's ninth meltdown'), with irony.\n- Use ONLY names, numbers and facts found in THAT post's text. Nothing new, nothing "
                     "made up, no insults.\n- 'caption': 2 to 3 lines with emojis inviting people to argue about the order; end with the question "
                     "'What would you move?'. No hashtags.\n- 'hashtags': 1 to 3 specific ones.\nReturn ONLY a JSON: {\"etiquetas\": {\"0\": \"...\", "
                     "\"1\": \"...\"}, \"caption\": \"...\", \"hashtags\": [\"...\"]}\n\nPOSTS (most commented first):\n%s"},
}
COMUNES = {"el", "la", "los", "las", "una", "uno", "otra", "otro", "del", "sus", "the", "and", "his", "her", "their", "another",
           "con", "por", "para", "que", "como", "with", "for", "from", "who", "how", "new", "nuevo", "nueva"}
REPARTO = [("S", 2), ("A", 2), ("B", 2), ("C", 2)]   # 8 casilleros como máximo


def _idioma(c):
    return "en" if ((c.get("youtube") or {}).get("idioma") or "es") == "en" else "es"


def conf(c):
    return {"activo": True, "dia": 5, **((c.get("placas") or {}).get("tierlist") or {})}


def toca(c, est, dt):
    """¿La placa de este horario es la tierlist? Solo el día elegido, una por semana."""
    t = conf(c)
    if not t.get("activo") or not dt or dt.weekday() != int(t.get("dia", 5)):
        return False
    for x in est.get("placas", {}).values():
        if x.get("tipo") == "tierlist" and x.get("estado") not in ("descartado", "vencido", "error") and not x.get("prueba"):
            try:
                if (dt - desde_iso(x["programado"])).total_seconds() < 6 * 86400:
                    return False
            except Exception:
                pass
    return True


def _texto(x):
    """Todo lo que ya dijo (verificado) una publicación nuestra."""
    if x.get("placa"):
        p = x["placa"]
        partes = [str(p.get(k, "")) for k in ("contexto", "titulo", "titular", "frase", "valor", "etiqueta", "opcion_a", "opcion_b", "pregunta")]
        partes += [json.dumps(p.get(k), ensure_ascii=False) for k in ("izq", "der") if p.get(k)]
    else:
        g = x.get("guion") or {}
        partes = [g.get("gancho_pantalla", "")] + [str(b.get("voz", "")) + " " + " ".join(str(b.get(k, "")) for k in ("titular", "pantalla", "valor", "etiqueta"))
                                                    for b in g.get("beats", [])]
    partes.append((x.get("noticia") or {}).get("titulo", ""))
    return re.sub(r"\s+", " ", " ".join(partes)).replace("*", "").strip()


def _peso(x):
    v = x.get("vivo") or {}
    ig, fb = v.get("ig") or {}, v.get("fb") or {}
    return (ig.get("comments") or 0) + (fb.get("comments") or 0) + 0.5 * ((ig.get("shares") or 0) + (fb.get("shares") or 0))


def candidatos(est, dias=7, ref=None):
    ref = ref or ahora()
    out = []
    for grupo in ("reels", "placas"):
        for x in est.get(grupo, {}).values():
            if x.get("estado") != "publicado" or x.get("prueba") or x.get("tipo") in ("semanal", "tierlist") or not x.get("publicado"):
                continue
            try:
                edad = (ref - desde_iso(x["publicado"])).total_seconds()
            except Exception:
                continue
            if 0 <= edad <= dias * 86400:
                out.append({"id": x["id"], "peso": _peso(x), "texto": _texto(x), "noticia": x.get("noticia") or {}})
    out.sort(key=lambda y: -y["peso"])
    # una sola por noticia (un reel y una placa del mismo tema ocuparían dos casilleros)
    vistas, unicas = set(), []
    for y in out:
        k = norm(y["noticia"].get("titulo", ""))[:60] or y["id"]
        if k not in vistas:
            vistas.add(k); unicas.append(y)
    return unicas[:sum(n for _, n in REPARTO)]


def verificar_etiqueta(et, texto, idioma):
    """Problema (texto) o None. Números y nombres propios tienen que estar en lo que ya dijo esa publicación."""
    et = str(et or "").strip()
    pal = et.split()
    if not 2 <= len(pal) <= 7:
        return "tiene que tener 2 a 6 palabras"
    base = " " + norm(texto) + " "
    for num in re.findall(r"\d+(?:[.,]\d+)*", et):
        if num not in texto and num.replace(".", "").replace(",", "") not in re.sub(r"[.,]", "", texto):
            return "el número %s no está en la publicación" % num
    for w in pal:
        w2 = re.sub(r"'s$|’s$", "", re.sub(r"[^\wÁÉÍÓÚÑÜáéíóúñü'’-]", "", w))
        if w2[:1].isupper() and len(w2) > 2 and norm(w2) not in COMUNES and norm(w2) not in base:
            return "'%s' no aparece en la publicación" % w2
    if idioma_mal(et, idioma):
        return "mezcla idiomas"
    return None


def armar(est, c, cands=None):
    """(placa, noticia_resumen) o None si no hay material o la IA no da casilleros verificados."""
    idi = _idioma(c)
    t = TXT[idi]
    cands = cands if cands is not None else candidatos(est)
    cands = [x for x in cands if x["peso"] > 0] or cands
    if len(cands) < 4:
        log("Tierlist: pocas publicaciones medidas esta semana (%d): no se arma" % len(cands)); return None
    from . import guion
    lista = "\n".join("[%d] (%d comentarios+) %s" % (i, round(x["peso"]), x["texto"][:900]) for i, x in enumerate(cands))
    etiquetas, extra, prob = {}, {}, []
    for intento in range(3):
        pedido = t["pedido"] % lista
        if prob:
            pedido += "\n\nCORREGÍ ESTO (casilleros rechazados):\n- " + "\n- ".join(prob)
        try:
            r, _ = guion._gemini(pedido, c)
        except RuntimeError as e:
            log("Tierlist: IA no disponible (%s)" % e); return None
        prob = []
        for k, v in (r.get("etiquetas") or {}).items():
            try:
                i = int(k)
            except (TypeError, ValueError):
                continue
            if not 0 <= i < len(cands) or i in etiquetas:
                continue
            e = verificar_etiqueta(v, cands[i]["texto"], idi)
            if e:
                prob.append("[%d] %s: %s" % (i, v, e))
            else:
                etiquetas[i] = str(v).strip()
        if r.get("caption") and not idioma_mal(r["caption"], idi):
            extra = r
        if len(etiquetas) == len(cands) and extra:
            break
    usables = [i for i in range(len(cands)) if i in etiquetas]
    if len(usables) < 4 or not extra:
        log("Tierlist: la IA no dio casilleros verificados suficientes (%d)" % len(usables)); return None
    filas, k = [], 0
    for tier, n in REPARTO:
        items = [etiquetas[i] for i in usables[k:k + n]]
        k += n
        if items:
            filas.append({"tier": tier, "letra": t["letras"][tier], "nombre": t["filas"][tier], "items": items})
    fuentes = []
    for i in usables:
        for f in cands[i]["noticia"].get("fuentes") or [cands[i]["noticia"].get("fuente")]:
            if f and f not in fuentes:
                fuentes.append(f)
    p = {"tipo": "tierlist", "titulo": t["titulo"], "contexto": t["contexto"], "filas": filas, "pregunta": t["pregunta"],
         "caption": str(extra.get("caption", "")).strip(), "hashtags": extra.get("hashtags") or [], "medio": t["medio"]}
    n = {"id": None, "titulo": t["titulo"].replace("*", ""), "fuente": t["fuente"], "fuentes": [t["fuente"]] + fuentes[:2],
         "link": "", "tema": "semanal"}
    return p, n


def ejemplo(c):
    """Publicaciones de muestra (solo para 'python -m vl.placas prueba' con VL_PLACA_TIPO=tierlist)."""
    if _idioma(c) == "en":
        base = [("Newsom signed a 12 cent gas tax hike in California", 41), ("AOC called the border plan cruel for the third time", 33),
                ("Biden-era agency lost 2 billion dollars in an audit", 25), ("Schumer blocked the vote again in the Senate", 19),
                ("The Fed cut rates and Wall Street hit a record", 12), ("Harvard cut its DEI office after the funding fight", 8)]
    else:
        base = [("Kicillof subió el impuesto inmobiliario un 45 por ciento en Buenos Aires", 41), ("La CGT anunció su paro número 9 en la era Milei", 33),
                ("Cristina Kirchner sigue presa en San José 1111 por la causa Vialidad", 25), ("El riesgo país perforó los 900 puntos", 19),
                ("Grabois cortó la Panamericana con 300 militantes", 12), ("La inflación de noviembre fue 1,9 por ciento según el INDEC", 8)]
    return [{"id": "ej%d" % i, "peso": p, "texto": t, "noticia": {"titulo": t, "fuente": "Ejemplo", "fuentes": ["Ejemplo"]}} for i, (t, p) in enumerate(base)]
