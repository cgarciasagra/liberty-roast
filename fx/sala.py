# -*- coding: utf-8 -*-
"""
SALA DE GUIONISTAS (14/12, pedido del dueño): el guion de cada informe no lo escribe una sola IA.
  1. Dos guionistas (modelos distintos) escriben cada uno una ESCALETA con el mismo contexto.
  2. Críticos de OTRAS IAs (Groq: Kimi / GPT-OSS / Qwen; Gemini) puntúan cada escaleta con la rúbrica del dueño y
     proponen arreglos y chistes mejores.
  3. Un editor junta lo mejor de todo en la escaleta final, usando SOLO el material que existe.
  4. Un control en código rechaza lo que rompe reglas (clips inexistentes, opositor sin video, voz en off larga, etc.).
El dueño no revisa cada guion: recibe el video. Sus correcciones se guardan en LECCIONES y entran en todos los pedidos.
Todo queda en datos/sala/<nombre>.json (rondas, críticas y final) para aprender.
"""
import os, json, re, time
import requests

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARP = os.path.join(RAIZ, "datos", "sala")
LECCIONES = os.path.join(CARP, "lecciones.json")
GROQ = "https://api.groq.com/openai/v1"
DIAG = []
GROQ_PREF = ["moonshotai/kimi-k2-instruct-0905", "moonshotai/kimi-k2-instruct", "openai/gpt-oss-120b", "qwen/qwen3.8-27b", "qwen/qwen3-32b",
             "meta-llama/llama-4-maverick-17b-128e-instruct", "openai/gpt-oss-20b"]

RUBRICA = {
    "se_entiende_solo": "alguien que no sabe nada entiende la historia sin explicación",
    "gracia": "¿da risa de verdad a un argentino oficialista? ¿se comparte?",
    "gancho": "los primeros segundos atrapan y se entienden",
    "chicana_pertinente": "cada chicana tiene que ver con el tema; si hay que explicar la conexión, no va",
    "remate": "termina arriba, con la última risa",
    "veracidad": "nada inventado: todo sale de los clips o de hechos con fuente; palabra legal exacta",
    "ritmo": "no se hace largo, la voz en off no tapa a los protagonistas",
}


def leer(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


USADOS = os.path.join(CARP, "usados.json")  # temas y chicanas de informes recientes (para no repetir)


def usados(dias=10):
    import datetime as dt
    lim = (dt.date.today() - dt.timedelta(days=dias)).isoformat()
    return [u for u in leer(USADOS, {"usados": []})["usados"] if u.get("fecha", "") >= lim]


def registrar_usado(tema, escaleta):
    import datetime as dt
    d = leer(USADOS, {"usados": []})
    d["usados"].append({"fecha": dt.date.today().isoformat(), "tema": tema,
                        "chicanas": [x.get("texto", "") for x in (escaleta.get("chicanas") or [])],
                        "titular": (escaleta.get("miniatura") or {}).get("titular", "")})
    json.dump(d, open(USADOS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def lecciones():
    return leer(LECCIONES, {"lecciones": []})["lecciones"]


# --------------------------------------------------------------------- modelos
def _groq_modelos():
    k = os.environ.get("GROQ_API_KEY", "").strip()
    if not k:
        return []
    try:
        r = requests.get(GROQ + "/models", headers={"Authorization": "Bearer " + k}, timeout=30)
        ids = {m["id"] for m in r.json().get("data", [])}
        DIAG.append("groq %s: %s" % (r.status_code, sorted(ids)[:40]))
        return [m for m in GROQ_PREF if m in ids]
    except Exception as e:
        DIAG.append("groq error: %s" % str(e)[:200]); return []


def _a_json(t):
    t = re.sub(r"<think>.*?</think>", "", t or "", flags=re.S).strip()
    t = re.sub(r"^```(?:json)?|```$", "", t.strip(), flags=re.M).strip()
    i, j = t.find("{"), t.rfind("}")
    return json.loads(t[i:j + 1])


def groq(modelo, sistema, pedido, temperatura=0.7, max_tokens=6000):
    k = os.environ["GROQ_API_KEY"].strip()
    body = {"model": modelo, "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pedido}],
            "temperature": temperatura, "max_completion_tokens": max_tokens}
    if "gpt-oss" in modelo:
        body["reasoning_effort"] = "medium"
    for intento in range(3):
        r = requests.post(GROQ + "/chat/completions", headers={"Authorization": "Bearer " + k}, json=body, timeout=240)
        if r.status_code == 429:
            time.sleep(20 * (intento + 1)); continue
        r.raise_for_status()
        return _a_json(r.json()["choices"][0]["message"]["content"])
    raise RuntimeError("Groq %s sin cupo" % modelo)


def cloudflare(sistema, pedido, temperatura=0.6):
    cuenta, tok = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(), os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    r = requests.post("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast" % cuenta,
                      headers={"Authorization": "Bearer " + tok}, timeout=240,
                      json={"messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pedido}],
                            "temperature": temperatura, "max_tokens": 4000})
    r.raise_for_status()
    return _a_json(r.json()["result"]["response"] if isinstance(r.json()["result"]["response"], str) else json.dumps(r.json()["result"]["response"]))


# GitHub Models se retiró el 30/07/2026. La tercera empresa entra por OpenRouter (clave gratis, sin tarjeta; 50 pedidos/día).
OR = "https://openrouter.ai/api/v1"
OR_PREF = ["moonshotai/kimi", "deepseek/deepseek", "qwen/qwen3", "nvidia/nemotron-3-ultra", "z-ai/glm"]


def _or_modelos():
    k = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not k:
        DIAG.append("openrouter: falta el secreto OPENROUTER_API_KEY"); return []
    try:
        ids = [m["id"] for m in requests.get(OR + "/models", timeout=30).json().get("data", []) if m["id"].endswith(":free")]
        DIAG.append("openrouter gratis: %s" % ids[:40])
        out = []
        for pref in OR_PREF:  # una por empresa, en orden de preferencia
            m = next((x for x in ids if x.startswith(pref) and "coder" not in x), None)
            if m:
                out.append(m)
        return out + ["openrouter/free"]
    except Exception as e:
        DIAG.append("openrouter error: %s" % str(e)[:200]); return []


def openrouter(modelo, sistema, pedido, temperatura=0.7):
    k = os.environ["OPENROUTER_API_KEY"].strip()
    body = {"model": modelo, "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pedido}],
            "temperature": temperatura, "max_tokens": 6000}
    for intento in range(3):
        r = requests.post(OR + "/chat/completions", json=body, timeout=300,
                          headers={"Authorization": "Bearer " + k, "X-Title": "Vara Libertaria sala"})
        if r.status_code == 429:
            time.sleep(25 * (intento + 1)); continue
        try:
            return _a_json(r.json()["choices"][0]["message"]["content"])
        except Exception:
            raise RuntimeError("OpenRouter %s: %s %s" % (modelo, r.status_code, r.text[:300]))
    raise RuntimeError("OpenRouter %s sin cupo" % modelo)


def gemini(c, sistema, pedido, temperatura=0.8):
    from fx import ia
    j, m = ia.llamar(c, [{"text": pedido}], sistema=sistema, tipo="texto", temperatura=temperatura, timeout=300)
    return j


def equipo(c):
    """Quién escribe y quién critica: siempre modelos de empresas distintas."""
    gente = [("gemini", lambda s, p, t=0.85: gemini(c, s, p, t))]
    orm = _or_modelos()
    # tercera empresa: Kimi (o DeepSeek si Kimi no está gratis hoy) vía OpenRouter
    for m in orm[:1]:
        gente.append((m, (lambda mm: (lambda s, p, t=0.8: openrouter(mm, s, p, t)))(m)))
    gq = [m for m in _groq_modelos() if not m.endswith("-20b")]  # el 20b escribe flojo
    for m in gq[:2]:
        gente.append((m, (lambda mm: (lambda s, p, t=0.7: groq(mm, s, p, t)))(m)))
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID") and os.environ.get("CLOUDFLARE_API_TOKEN"):
        gente.append(("cloudflare-llama-3.3-70b", lambda s, p, t=0.6: cloudflare(s, p, t)))
    return gente


# --------------------------------------------------------------------- quién suma y quién resta
APORTES = os.path.join(CARP, "aportes.json")
ROL_INICIAL = {"gemini": ["escribe", "critica", "edita"], "openrouter": ["escribe", "critica", "edita"],
               "groq": ["escribe", "critica"], "cloudflare": ["critica"]}


def _familia(n):
    return "gemini" if n == "gemini" else "cloudflare" if n.startswith("cloudflare") else \
        "openrouter" if n.endswith(":free") or n.startswith("openrouter/") else "groq"


def plantel(gente):
    """Aplica lo que decidió el juez en sesiones anteriores: rol de cada IA y quién queda en el banco.
    Criterio, no reglamento: una IA en el banco vuelve a probar como crítica cada 5 sesiones (los modelos gratis cambian)."""
    ap = leer(APORTES, {"modelos": {}, "sesiones": 0})
    out = []
    for n, fn in gente:
        m = ap["modelos"].get(n)
        rol = (m or {}).get("rol") or ROL_INICIAL[_familia(n)]
        if m and m.get("banco"):
            if (ap.get("sesiones", 0) - m.get("banco_desde", 0)) % 5 != 4:
                continue
            rol = ["critica"]  # vuelve a prueba
        out.append((n, fn, rol))
    if not any("edita" in r for _, _, r in out):
        out = [(n, fn, r + ["edita"] if n == "gemini" else r) for n, fn, r in out]
    return out


def juez_aportes(c, gente_roles, log):
    """Una IA mira la sesión entera y decide, con criterio, qué aportó y qué restó cada una, y qué rol le conviene."""
    resumen = {
        "propuestas": {k: {"historia": v.get("historia"), "gancho": v.get("gancho"), "chicanas": v.get("chicanas"),
                           "remate": v.get("remate")} for k, v in log["propuestas"].items() if isinstance(v, dict)},
        "criticas": {k: {x: v.get(x) for x in ("total", "no_funciona", "chistes_mejores")} for k, v in log["criticas"].items()
                     if isinstance(v, dict)},
        "finales": {k: {"escaleta": v["escaleta"], "observaciones": v.get("observaciones")} for k, v in log.get("finales", {}).items()},
        "ganador": log.get("ganador"), "votos": log.get("votos"), "errores": log["errores"],
        "roles": {n: r for n, _, r in gente_roles},
    }
    pedido = ("Esta es una sesión completa de la sala de guionistas (propuestas, críticas, versiones finales, votos y errores):\n" +
              json.dumps(resumen, ensure_ascii=False, indent=1)[:60000] +
              "\n\nSos el jefe de la sala. Con CRITERIO (no con fórmulas), decidí para cada IA si SUMA o RESTA al resultado: "
              "¿sus ideas mejoraron el guion final? ¿sus críticas detectaron problemas reales o metieron ruido? ¿introdujo errores "
              "(datos falsos, clips de otro tema, tono de noticiero, chistes que no dan risa)? ¿falló mucho técnicamente? "
              "Si resta en un rol pero sirve en otro, sugerí el rol (escribe / critica / edita). Si no aporta nada, mandala al banco. "
              "Y proponé cómo mejorar la sala. JSON:\n"
              '{"ias": {"<nombre>": {"veredicto": "suma|neutral|resta", "aporto": ["..."], "resto": ["..."], '
              '"rol": ["escribe","critica","edita"], "banco": false, "por_que": "..."}}, "mejorar_sala": ["..."]}')
    try:
        return gemini(c, SISTEMA.split("TONO:")[0], pedido, 0.3)
    except Exception as e:
        log["errores"].append("juez: %s" % str(e)[:200])
        return None


def registrar_aportes(juicio):
    import datetime as dt
    ap = leer(APORTES, {"modelos": {}, "sesiones": 0})
    ap["sesiones"] = ap.get("sesiones", 0) + 1
    for n, j in ((juicio or {}).get("ias") or {}).items():
        m = ap["modelos"].setdefault(n, {"historial": []})
        m["historial"] = (m["historial"] + [{"fecha": dt.date.today().isoformat(), **{k: j.get(k) for k in
                                                                                       ("veredicto", "aporto", "resto", "por_que")}}])[-20:]
        if j.get("rol"):
            m["rol"] = [r for r in j["rol"] if r in ("escribe", "critica", "edita")] or m.get("rol")
        # al banco solo si el juez lo pide y además no sumó en las últimas sesiones (una mala tarde no alcanza)
        ult = [h.get("veredicto") for h in m["historial"][-3:]]
        if j.get("banco") and "suma" not in ult and len(ult) >= 2:
            m["banco"], m["banco_desde"] = True, ap["sesiones"]
        elif j.get("veredicto") == "suma":
            m["banco"] = False
    if juicio and juicio.get("mejorar_sala"):
        ap["mejorar_sala"] = juicio["mejorar_sala"]
    json.dump(ap, open(APORTES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


# --------------------------------------------------------------------- pedidos
SISTEMA = """Sos parte de la sala de guionistas de VARA LIBERTARIA, un canal argentino oficialista (a favor del gobierno de
Javier Milei) que hace INFORMES de humor político: fragmentos reales de TV y radio, editados con gracia
(rebobinados, repeticiones, zoom, contraste), una voz en off rioplatense mínima y chicanas. El blanco de la burla es SIEMPRE
la oposición (kirchnerismo, peronismo opositor, izquierda, sindicalistas y periodistas/medios opositores); nunca el gobierno
ni los periodistas afines. También se muestran logros de la gestión. Todo lo que se afirma es verdad y sale del material o de
hechos verificados con fuente. Escribís en castellano rioplatense. Respondés SOLO JSON válido.

TONO: esto NO es un noticiero ni un informe neutral. Nada de "según coberturas", "el mandatario", "perspectivas balanceadas",
"momento internacional adverso". Es humor de TV argentino: canchero, picante, corto, con remate. Los carteles tienen 2 a 6 palabras
y pegan ("FOTO CONSEGUIDA ✔", "SPOILER: LA TIENE"). La gracia sale de SU propia frase contrastada con la realidad, repetida en el
momento justo (rebobinado), no de explicar.

EJEMPLO DE TONO (otro tema, inventado, solo para mostrar el ritmo):
 gancho: opositor en video: "el dólar en marzo explota" (gris) → corte a pizarra de cotización quieta + cartel "MARZO: PRESENTE ✔" (color).
 coral: tres periodistas distintos diciendo "el dólar está planchado" / "no se movió" / "récord de calma"; entre cada uno, rebobinado
 a "en marzo explota". Remate: su frase una última vez, zoom brusco a su cara, cartel "ABRIL TAMBIÉN TE ESPERA"."""

FORMATO_ESCALETA = """{
 "historia": "una línea: '<opositor> dijo X; la realidad le contestó Y'",
 "duracion_estimada_seg": <60-120>,
 "gancho": {"planteo": {"clip": "<id>", "desde": <s>, "hasta": <s>, "frase": "<lo que dice>"},
            "golpe": {"clip": "<id o null>", "desde": <s>, "hasta": <s>, "texto_en_color": "<lo nuestro, corto>"},
            "por_que": "..."},
 "bloques": [
   {"tipo": "clip|voz|rebobinar|aparicion", "clip": "<id si es clip/rebobinar>", "desde": <s>, "hasta": <s>,
    "texto": "<voz en off (máx 20 palabras) o texto de la aparición>", "aparicion": "<modo_pauta|antes_despues|ultimo_momento|subtitulo_ironico|zoom_brusco|contador|lupa|hipocresimetro|null>",
    "por_que": "<qué aporta a la risa o a la historia>"}
 ],
 "chicanas": [{"texto": "...", "tema": "<de qué hecho del informe habla>", "fuente": "<clip id o fuente del hecho>"}],
 "remate": {"como": "<callback a su propia frase>", "texto": "..."},
 "miniatura": {"titular": "<3-5 palabras, sin doble sentido>", "composicion": "<quién adelante, quién atrás>"},
 "falta_material": ["<lo que haría falta conseguir para que sea perfecto, si algo>"]
}"""


def manual_comedia(n=8):
    cat = leer(os.path.join(RAIZ, "datos", "edicion", "catalogo.json"), {})
    if not cat:
        return []
    L = ["- patrones que más se repiten: " + ", ".join(p for p, _ in (cat.get("patrones") or [])[:8])]
    L.append("- combinaciones de recursos más usadas: " + ", ".join(p for p, _ in (cat.get("combinaciones") or [])[:6]))
    ej = []
    for rec, v in (cat.get("recursos") or {}).items():
        for e in (v.get("mejores_ejemplos") or [])[:2]:
            if e.get("intensidad", 0) >= 4.5 and e.get("por_que"):
                ej.append("- [%s] %s → por qué da risa: %s" % (rec, e.get("disparador", "")[:120], e["por_que"][:160]))
    L += ej[:n]
    for k, v in list((cat.get("traslado") or {}).items())[:4]:
        if v:
            L.append("- traslado de '%s': %s" % (k, v[0].get("uso", "")[:200]))
    return L


def ganchos_retencion(n=10):
    """15/12 (dueño): el gancho y la retención se aprenden de los referentes del MISMO rubro (política) a los que les va bien,
    no de Bendita. Sale de los videos políticos estudiados (datos/biblioteca/fichas: 'x' = veces sobre su propio canal)."""
    import glob, statistics as st
    F = []
    for f in glob.glob(os.path.join(RAIZ, "datos", "biblioteca", "fichas", "*.json")):
        d = leer(f, {})
        if d.get("es_politico") and isinstance(d.get("x"), (int, float)) and isinstance(d.get("gancho"), dict):
            F.append(d)
    if not F:
        return []
    F.sort(key=lambda d: -d["x"])
    L = ["- %s (%s, %.0fx): gancho \"%s\" [%s] → %s" % ((d.get("titulo") or "")[:60], d.get("canal"), d["x"],
                                                     d["gancho"].get("texto", "")[:90], d["gancho"].get("tipo", ""),
                                                     d["gancho"].get("por_que_engancha", "")[:120]) for d in F[:n]]
    # retención: en qué segundo llegan la prueba y el giro en los que mejor rinden, y cuánto cortan
    top = F[:40]
    def seg_de(d, fun):
        for e in d.get("estructura") or []:
            if isinstance(e, dict) and e.get("funcion") == fun:
                return e.get("seg")
    out = []
    for fun in ("contexto", "prueba", "giro", "remate"):
        v = [seg_de(d, fun) for d in top]
        v = [x for x in v if isinstance(x, (int, float))]
        if len(v) >= 5:
            out.append("%s ~%ds" % (fun, st.median(v)))
    cortes = [((d.get("ritmo") or {}).get("cortes_por_10s")) for d in top]
    cortes = [x for x in cortes if isinstance(x, (int, float))]
    if out:
        L.append("- RETENCIÓN en los 40 que mejor rinden (mediana): " + ", ".join(out) +
                 ("; %.1f cortes cada 10 s" % st.median(cortes) if cortes else ""))
    man = leer(os.path.join(RAIZ, "datos", "biblioteca", "manual.json"), {})
    for g in (man.get("ganchos") or [])[:6]:
        L.append("- patrón de gancho medido (fuerza %.0f): %s" % (g.get("fuerza") or 0, g.get("patron", "")[:160]))
    return L


def archivo_para(ctx, por_persona=3):
    """15/12 (dueño): el archivo se usa de la mejor forma. Busca a las personas del archivo que aparecen en el tema o en los
    clips y trae lo que dijeron antes sobre el tema; y siempre las promesas de Milei sobre el tema (noticias positivas)."""
    try:
        from fx import archivo
        from vl.comun import norm
    except Exception:
        return []
    tema = ctx.get("tema", "")
    texto = norm(tema + " " + " ".join("%s %s" % (c_.get("quien", ""), c_.get("texto_con_tiempos", "")[:3000]) for c_ in ctx.get("clips", [])))
    L = []
    for pid in sorted(os.listdir(archivo.PERSONAS)) if os.path.isdir(archivo.PERSONAS) else []:
        pid = pid[:-5]
        if pid == "javier-milei":
            continue
        apellido = pid.split("-")[-1]
        if len(apellido) > 3 and apellido in texto:
            for d in archivo.contrastes(pid, tema, por_persona):
                L.append("- [%s · %s · %s] \"%s\" (tipo %s; %s) video: %s t=%ss" % (d.get("quien", pid), d.get("fecha", ""), d.get("tema", ""),
                         d.get("texto", "")[:200], d.get("tipo", ""), (d.get("por_que") or "")[:120], d.get("url", "").split("&")[0], d.get("t")))
    for d in archivo.promesas_cumplidas(tema):
        L.append("- [PROMESA DE MILEI · %s · %s] \"%s\" video: %s t=%ss" % (d.get("fecha", ""), d.get("tema", ""), d.get("texto", "")[:200],
                 d.get("url", "").split("&")[0], d.get("t")))
    return L


def contexto_texto(ctx):
    L = ["TEMA: " + ctx["tema"], "", "HECHOS VERIFICADOS (con fuente; podés usarlos):"]
    L += ["- %s (fuente: %s)" % (h["hecho"], h["fuente"]) for h in ctx.get("hechos", [])]
    L += ["", "CLIPS DISPONIBLES (solo podés usar estos; 'video: NO' = NO se puede mostrar a esa persona hablando):"]
    for cl in ctx["clips"]:
        L.append("· %s | %s | %s | bando: %s | video: %s | dura %.0fs" % (cl["id"], cl["medio"], cl["quien"], cl["bando"],
                                                                        "SÍ" if cl["video"] else "NO", cl["dur"]))
        L.append("  " + cl["texto_con_tiempos"])
    arch = archivo_para(ctx)
    if arch:
        L += ["", "ARCHIVO (lo que dijeron antes, con video y segundo exacto; usalo de la mejor forma: 'lo que dijo antes vs. lo que "
                  "dice hoy' para la oposición, y 'LO DIJO Y LO HIZO' cuando hay una promesa de Milei que hoy se cumple):"] + arch
    if ctx.get("prontuarios"):
        L += ["", "PRONTUARIOS (chicanas con fuente; usar SOLO si son del mismo tema):"]
        for p in ctx["prontuarios"]:
            L.append("· " + p["persona"])
            L += ["   - [%s] %s (fuente: %s)" % (c_["tema"], c_["dato"], c_["fuente"]) for c_ in p["chicanas"]]
    try:   # 15/12 (dueño): qué tipo de momento se viraliza más, medido en los referentes; la sala elige el ángulo con eso
        from vl import criterio
        v = criterio.que_viraliza(8)
        if v:
            L += [v.strip().replace("Si en el material hay uno de los primeros de esta lista, ese va primero y vale más nota. Marcá en \"tipo\" cuál es.",
                                    "Usalo para elegir el ÁNGULO del informe: si el material permite contarlo como uno de los que más rinden, contalo así.")]
    except Exception:
        pass
    gr = ganchos_retencion()
    if gr:
        L += ["", "GANCHOS Y RETENCIÓN (aprendidos de referentes POLÍTICOS a los que les va bien; esta es la guía del gancho y del ritmo):"] + gr
    man = manual_comedia()
    if man:
        L += ["", "RECURSOS DE EDICIÓN (de Bendita TV: SOLO cómo editar para que aparezcan cosas graciosas; NO es la guía de "
                  "ganchos ni de retención):"] + man
    L += ["", "REGLAS DEL DUEÑO (guía para aplicar con criterio; innegociable solo no mentir y la palabra legal exacta):"] + ["- %s: %s" % (k, v) for k, v in RUBRICA.items()]
    for k, v in (ctx.get("reglas_extra") or {}).items():
        L.append("- %s: %s" % (k, v))
    us = usados()
    if us:
        L += ["", "YA USADO EN LOS ÚLTIMOS DÍAS (no repetir estas chicanas ni ángulos; cansan):"]
        L += ["- %s · %s · chicanas: %s" % (u["fecha"], u["tema"][:80], "; ".join(u["chicanas"])[:200]) for u in us[-15:]]
    lec = lecciones()
    if lec:
        L += ["", "ANTECEDENTES: devoluciones del dueño sobre videos concretos. NO son reglas para todos los informes: muestran su "
                  "criterio. Usalas solo si el caso de hoy se parece y tiene sentido:"]
        L += ["- [%s] %s" % (x.get("caso") or x.get("fecha", ""), x["leccion"]) for x in lec[-30:]]
    return "\n".join(L)


def escribir(autor, fn, ctx_txt):
    pedido = (ctx_txt + "\n\nEscribí la ESCALETA del informe (lo más gracioso posible y que se entienda solo) en este JSON:\n" + FORMATO_ESCALETA)
    return fn(SISTEMA, pedido)


def criticar(fn, ctx_txt, escaleta):
    pedido = (ctx_txt + "\n\nESCALETA A CRITICAR:\n" + json.dumps(escaleta, ensure_ascii=False, indent=1) +
              "\n\nSos crítico/a de comedia política. Puntuá de 1 a 10 cada criterio de la guía, señalá lo que NO funciona "
              "(sé duro: si una chicana no es del mismo tema o algo no se entiende, decilo) y proponé arreglos CONCRETOS con el "
              "material disponible (ids y segundos) y chistes mejores. JSON:\n"
              '{"puntajes": {"<criterio>": <1-10>}, "total": <promedio>, "no_funciona": ["..."], '
              '"arreglos": ["..."], "chistes_mejores": ["..."], "gancho_alternativo": "..."}')
    return fn(SISTEMA, pedido, 0.4)


def editar(fn, ctx_txt, escaletas, criticas):
    # Groq gratis tiene tope de tokens por pedido: a los editores les llega la crítica resumida
    criticas = {k: {x: v.get(x) for x in ("total", "no_funciona", "arreglos", "chistes_mejores", "gancho_alternativo")}
                for k, v in criticas.items() if isinstance(v, dict)}
    pedido = (ctx_txt + "\n\nESCALETAS PROPUESTAS:\n" + json.dumps(escaletas, ensure_ascii=False, indent=1) +
              "\n\nCRÍTICAS DE LA SALA:\n" + json.dumps(criticas, ensure_ascii=False, indent=1) +
              "\n\nSos el EDITOR FINAL. Armá la mejor escaleta posible tomando lo mejor de cada propuesta y aplicando los arreglos "
              "y chistes de la sala que mejoren la risa SIN romper reglas. Usá SOLO clips existentes y segundos reales. Si la "
              "historia necesita mostrar al opositor y su clip no tiene video, NO lo disfraces: ponelo en falta_material y armá la "
              "mejor versión posible con lo que hay. Mismo JSON de escaleta, más \"decisiones\": [\"qué tomaste de quién y por qué\"].\n"
              + FORMATO_ESCALETA)
    return fn(SISTEMA, pedido, 0.5)


def control(esc, ctx):
    """Lo que el código puede verificar. Devuelve problemas que BLOQUEAN (imposibles o falsos: clip inexistente, sin video,
    segundos fuera del clip). Las observaciones de criterio (dosis, largo, tono) quedan en control.obs y se le pasan al editor
    como sugerencia: decide él con criterio."""
    clips = {c["id"]: c for c in ctx["clips"]}
    prob = []
    obs = control.obs = []
    def ver_clip(cid, d, h, donde):
        if cid not in clips:
            prob.append("%s: el clip %s no existe" % (donde, cid)); return
        if not clips[cid]["video"] and not clips[cid].get("video_pendiente"):
            prob.append("%s: %s no tiene video (no se puede mostrar)" % (donde, cid))
        try:
            if d is not None and h is not None and (float(d) < 0 or float(h) > clips[cid]["dur"] + 0.5 or float(h) <= float(d)):
                prob.append("%s: segundos fuera del clip %s (%s-%s de %.0f)" % (donde, cid, d, h, clips[cid]["dur"]))
        except Exception:
            prob.append("%s: segundos inválidos" % donde)
    g = esc.get("gancho") or {}
    if g.get("planteo", {}).get("clip"):
        ver_clip(g["planteo"]["clip"], g["planteo"].get("desde"), g["planteo"].get("hasta"), "gancho")
        if clips.get(g["planteo"]["clip"], {}).get("bando") != "opositor":
            obs.append("gancho: el planteo no es del opositor; ¿se entiende igual el contraste? (en noticias positivas puede estar bien)")
    else:
        obs.append("gancho: falta el planteo (la frase del opositor)")
    apar = 0
    for i, b in enumerate(esc.get("bloques") or []):
        if b.get("tipo") in ("clip", "rebobinar") and b.get("clip"):
            ver_clip(b["clip"], b.get("desde"), b.get("hasta"), "bloque %d" % (i + 1))
        if b.get("tipo") == "voz" and len(str(b.get("texto", "")).split()) > 28:
            obs.append("bloque %d: voz en off larga (%d palabras)" % (i + 1, len(str(b.get("texto", "")).split())))
        if b.get("aparicion") and str(b.get("aparicion")).lower() not in ("null", "none", ""):
            apar += 1
    todo = json.dumps(esc, ensure_ascii=False).lower()
    for w in ("según coberturas", "el mandatario", "balancead", "perspectiva", "momento internacional adverso"):
        if w in todo:
            obs.append("suena a noticiero ('%s'): ¿hay una forma más graciosa?" % w)
    dur = float(esc.get("duracion_estimada_seg") or 90)
    if apar > max(2, round(2 * dur / 60)):
        obs.append("dosis: %d apariciones en %.0f s (máx. 2 por minuto)" % (apar, dur))
    if len(str((esc.get("miniatura") or {}).get("titular", "")).split()) > 6:
        obs.append("miniatura: titular largo (¿se lee de un vistazo?)")
    if re.search(r"\bindependiente\b", str((esc.get("miniatura") or {}).get("titular", "")), re.I):
        obs.append("miniatura: 'independiente' (remite al club)")
    return prob


def sesion(c, ctx, nombre):
    """Corre la sala completa y guarda todo. Devuelve la escaleta final."""
    os.makedirs(CARP, exist_ok=True)
    ctx_txt = contexto_texto(ctx)
    gente_roles = plantel(equipo(c))
    gente = [(n, fn) for n, fn, _ in gente_roles]
    escriben = [(n, fn) for n, fn, r in gente_roles if "escribe" in r]
    critican = [(n, fn) for n, fn, r in gente_roles if "critica" in r]
    editan = [(n, fn) for n, fn, r in gente_roles if "edita" in r]
    log = {"nombre": nombre, "diag": DIAG, "equipo": [n for n, _ in gente], "propuestas": {}, "criticas": {}, "errores": []}
    # 1) tres guionistas de empresas distintas (Google, OpenAI vía GitHub, Groq)
    for n, fn in escriben[:3]:
        try:
            log["propuestas"][n] = escribir(n, fn, ctx_txt)
        except Exception as e:
            log["errores"].append("%s escribiendo: %s" % (n, str(e)[:200]))
    # 2) cada propuesta la critican los OTROS
    for autor, esc in log["propuestas"].items():
        for n, fn in critican:
            if n == autor:
                continue
            try:
                log["criticas"]["%s→%s" % (n, autor)] = criticar(fn, ctx_txt, esc)
            except Exception as e:
                log["errores"].append("%s criticando: %s" % (n, str(e)[:200]))
    # 3) editor final (Gemini) y control; si el control encuentra problemas, una vuelta de corrección
    finales = {}
    for n, fn in editan[:2]:
        try:
            f = editar(fn, ctx_txt, log["propuestas"], log["criticas"])
            probs = control(f, ctx)
            for vuelta in range(2):
                if not probs:
                    break
                pedido = (ctx_txt + "\n\nESCALETA:\n" + json.dumps(f, ensure_ascii=False, indent=1) +
                          "\n\nEl control automático encontró estos problemas que NO se pueden dejar (material inexistente o sin video); "
                          "corregilos sin perder la gracia (mismo JSON):\n- " + "\n- ".join(probs) +
                          ("\n\nObservaciones de criterio (no obligatorias, decidí vos):\n- " + "\n- ".join(control.obs) if control.obs else ""))
                f = fn(SISTEMA, pedido, 0.3)
                probs = control(f, ctx)
            finales[n] = {"escaleta": f, "control": probs, "observaciones": list(control.obs)}
        except Exception as e:
            log["errores"].append("%s editando: %s" % (n, str(e)[:200]))
    # votación: cada IA puntúa todas las finales (no se vota a sí misma); gana el promedio más alto sin problemas de control
    votos = {n: [] for n in finales}
    for n, fn in critican:
        for autor, f in finales.items():
            if autor == n:
                continue
            try:
                cr = criticar(fn, ctx_txt, f["escaleta"])
                pts = [float(x) for x in (cr.get("puntajes") or {}).values() if isinstance(x, (int, float))]
                if pts:
                    votos[autor].append(round(sum(pts) / len(pts), 2))
                log["criticas"]["final:%s→%s" % (n, autor)] = cr
            except Exception as e:
                log["errores"].append("%s votando: %s" % (n, str(e)[:200]))
    def nota(a):
        v = votos[a]
        return (len(finales[a]["control"]) == 0, sum(v) / len(v) if v else 0)
    gana = max(finales, key=nota)
    log["votos"] = votos
    log["ganador"] = gana
    final, probs = finales[gana]["escaleta"], finales[gana]["control"]
    log["finales"] = finales
    log["control_final"] = probs
    log["final"] = final
    log["roles"] = {n: r for n, _, r in gente_roles}
    log["juicio"] = juez_aportes(c, gente_roles, log)
    registrar_aportes(log["juicio"])
    json.dump(log, open(os.path.join(CARP, nombre + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return final, log
