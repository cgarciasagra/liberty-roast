"""
LECCIONES DEL DUEÑO · lo que el dueño corrige queda registrado para siempre y el guionista lo lee en cada guion
==============================================================================================================
12/12 (dueño): "tomá en cuenta lo que te digo para que quede registrado y el sistema aprenda". Y: "no quiero que nada
dependa de mi revisión semanal: mi revisión es diaria, con cada reel".

  · datos/lecciones.json guarda cada lección (fecha, regla, de dónde vino y su FUENTE: "dueño" o "numeros").
  · Del dueño, todos los días, con cada reel: los motivos de "descartar: ..." (vl/publicar.py) y las respuestas a un aviso
    que empiezan con "aprender:", "regla:" o "corregir:".
  · De los números, cada domingo (vl/revision.py): reglas sacadas de comparar los reels que más y menos rindieron. Se
    aplican solas, sin esperar respuesta.
  · ORDENAR (ordenar): cada vez que entra una lección nueva, la IA reescribe la lista entera en limpio: une las repetidas
    sin perder ningún detalle, saca la basura del mail citado, y si dos se contradicen gana la más nueva del dueño. Lo del
    dueño NUNCA se pierde (se verifica una por una antes de guardar; si no se cumple, la lista queda como estaba) y una
    regla de los números nunca pisa una del dueño. Cada versión anterior queda guardada ("versiones") por si hay que volver.
  · El guionista (fx/guionista.py), las placas (vl/placas.py) y las correcciones las reciben en cada pedido: primero las
    del dueño (no se negocian), después las de los números.
"""
import os, re, json, hashlib
from .comun import DATOS, log, iso, leer_json, guardar_json, norm

ARCH = os.path.join(DATOS, "lecciones.json")
PATRON = re.compile(r"^\s*(aprender|aprend[eé]|regla|corregir|correg[ií])\s*:\s*(.+)", re.I | re.S)
TOPE = 25            # más reglas que esto y el guionista deja de cumplirlas todas: se unen, no se tiran
BASURA = re.compile(r"escribi[oó]\s*:|github-actions|\*\*\*@|<https?://|reply to this email|assigned #\d", re.I)


def fuente_de(x):
    """'dueño' (sus descartes, sus "aprender:") o 'numeros' (la revisión de cada domingo)."""
    if x.get("fuente") in ("dueño", "numeros"):
        return x["fuente"]
    o = norm(x.get("origen") or "")
    return "numeros" if o.startswith(("revision semanal", "numeros")) else "dueño"


def todas():
    return list((leer_json(ARCH, {}) or {}).get("lecciones") or [])


def agregar(regla, origen, fuente="dueño"):
    regla = re.sub(r"\s+", " ", (regla or "")).strip()
    if len(regla) < 8:
        return False
    d = leer_json(ARCH, {}) or {}
    ls = d.setdefault("lecciones", [])
    if any(norm(x["regla"]) == norm(regla) for x in ls):
        return False
    ls.append({"fecha": iso(), "regla": regla, "origen": origen, "fuente": fuente})
    guardar_json(ARCH, d)
    log("📝 Lección registrada (%s):" % fuente, regla[:160])
    return True


def quitar(regla, motivo=""):
    """Borra una lección (la deja en el historial "borradas", por si hay que recuperarla)."""
    d = leer_json(ARCH, {}) or {}
    ls = d.get("lecciones") or []
    quedan = [x for x in ls if norm(x["regla"]) != norm(regla)]
    if len(quedan) == len(ls):
        return False
    d["lecciones"] = quedan
    d.setdefault("borradas", []).append({"fecha": iso(), "regla": regla, "motivo": motivo})
    guardar_json(ARCH, d)
    log("🗑️ Lección borrada:", regla[:160])
    return True


def para_pedido(tope=TOPE + 5):
    """El bloque que va en el pedido a la IA: primero lo del dueño, después lo aprendido de los números."""
    ls = todas()[-tope:]
    if not ls:
        return ""
    duenio = [x["regla"] for x in ls if fuente_de(x) == "dueño"]
    nums = [x["regla"] for x in ls if fuente_de(x) == "numeros"]
    out = ""
    if duenio:
        out += ("\nLECCIONES DEL DUEÑO (las corrigió él mismo después de ver reels; cumplilas al pie de la letra):\n" +
                "\n".join("- " + r for r in duenio))
    if nums:
        out += ("\nAPRENDIDO DE LOS NÚMEROS DEL CANAL (lo que más rindió; cumplilo salvo que choque con una lección del dueño):\n" +
                "\n".join("- " + r for r in nums))
    return out


PEDIDO_ORDEN = """Sos el editor de las reglas que sigue el guionista de Vara Libertaria (reels partidarios de humor político,
pro Milei, para máximas visualizaciones). Abajo está la lista de reglas tal como se fueron cargando: algunas repetidas, otras
con texto del mail pegado, otras escritas como queja de un reel puntual. Reescribila ENTERA en limpio.

CÓMO:
1. Cada regla: clara, general (sirve para todos los reels que vienen), que el guionista pueda cumplir, en castellano
   rioplatense, idealmente empezando con "Siempre…" o "Nunca…". Sin ids de reels, sin fechas, sin restos del mail.
   Convertí las quejas en regla: "descartó porque no aparece Dugan en el video" → "Siempre que nombres a alguien, que se
   vea su cara cuando se lo nombra".
2. Uní las que dicen lo mismo o se pisan, en UNA regla que conserve TODOS los detalles concretos de cada una (nombres,
   ejemplos, cifras: si una dice "la bandera argentina tiene franjas horizontales", eso queda).
3. Las del DUEÑO no se pierden nunca: cada número del dueño tiene que aparecer en "de" de alguna regla, salvo que una
   regla MÁS NUEVA del dueño diga lo contrario; ahí va a "fuera" con "pisada_por" = el número de la más nueva.
4. Las de los NÚMEROS van igual, pero si chocan con una del dueño, gana la del dueño (la de los números va a "fuera" con
   "pisada_por" = el número del dueño). Si una de los números dice lo mismo que una del dueño, se unen.
5. "fuente" de cada regla: "dueño" si une al menos una del dueño; si no, "numeros".
6. UN TEMA POR REGLA: nunca mezcles en una misma regla cosas que no tienen que ver (el tono y la bandera, la sincronía y
   las fuentes). Si una lección vieja trae dos temas, partila en dos reglas (las dos con el mismo número en "de").
7. Una regla que ya está en limpio y no se une con ninguna otra queda EXACTAMENTE igual (no la reescribas: cada vez que se
   reescribe algo bien escrito, se pierde un matiz).
8. Como mucho %(tope)d reglas en total (si hay más, uní las parecidas; no tires ninguna del dueño).

REGLAS ACTUALES (número · fuente · fecha · texto):
%(lista)s

Devolvé SOLO JSON:
{"reglas": [{"regla": "Siempre…/Nunca…", "fuente": "dueño|numeros", "de": [<números que une>]}],
 "fuera": [{"n": <número>, "pisada_por": <número>, "por_que": "<corto>"}]}"""


def _huella(ls):
    return hashlib.sha1(json.dumps([(x["regla"], fuente_de(x)) for x in ls], ensure_ascii=False).encode("utf-8")).hexdigest()


def _validar(ls, r):
    """Devuelve (reglas nuevas, fuera) o lanza ValueError con el motivo. Nada del dueño puede perderse."""
    if not isinstance(r, dict) or not isinstance(r.get("reglas"), list) or not r["reglas"]:
        raise ValueError("la IA no devolvió reglas")
    n = len(ls)
    nuevas, cubiertas = [], set()
    for x in r["reglas"]:
        t = re.sub(r"\s+", " ", str((x or {}).get("regla") or "")).strip()
        de = sorted({int(k) for k in ((x or {}).get("de") or []) if str(k).strip().lstrip("-").isdigit() and 1 <= int(k) <= n})
        if not de:
            raise ValueError("una regla no dice de cuáles sale: %s" % t[:80])
        if not (15 <= len(t) <= 450) or BASURA.search(t):
            raise ValueError("regla vacía, larguísima o con restos del mail: %s" % t[:80])
        f = "dueño" if any(fuente_de(ls[k - 1]) == "dueño" for k in de) else "numeros"
        nuevas.append({"regla": t, "fuente": f, "de": de})
        cubiertas |= set(de)
    if len(nuevas) > TOPE:
        raise ValueError("%d reglas: más que el tope de %d" % (len(nuevas), TOPE))
    fuera = {}
    for x in r.get("fuera") or []:
        try:
            k, por = int(x.get("n")), int(x.get("pisada_por"))
        except Exception:
            continue
        if 1 <= k <= n and 1 <= por <= n and k != por:
            fuera[k] = {"por": por, "por_que": str(x.get("por_que") or "")[:200]}
    for k in range(1, n + 1):
        if k in cubiertas:
            continue
        f, fz = fuente_de(ls[k - 1]), fuera.get(k)
        if not fz:
            raise ValueError("la regla %d quedó afuera sin explicación" % k)
        pisa = ls[fz["por"] - 1]
        if f == "dueño" and not (fuente_de(pisa) == "dueño" and str(pisa.get("fecha", "")) >= str(ls[k - 1].get("fecha", ""))):
            raise ValueError("la regla %d del dueño solo la puede reemplazar una más nueva del dueño" % k)
        if f == "numeros" and fz["por"] not in cubiertas and fuera.get(fz["por"]):
            raise ValueError("la regla %d se reemplaza por otra que también quedó afuera" % k)
    return nuevas, {k: v for k, v in fuera.items() if k not in cubiertas}


def ordenar(c=None, forzar=False):
    """Reescribe la lista en limpio si cambió desde la última vez. Devuelve un resumen o None si no hizo falta / falló."""
    from .comun import cfg
    d = leer_json(ARCH, {}) or {}
    ls = list(d.get("lecciones") or [])
    h = _huella(ls)
    if not forzar and (d.get("ordenado") or {}).get("huella") == h:
        return None
    if len(ls) < 2:
        d["ordenado"] = {"huella": h, "fecha": iso()}
        guardar_json(ARCH, d)
        return None
    lista = "\n".join("%d · %s · %s · %s" % (i + 1, fuente_de(x), str(x.get("fecha", ""))[:10], x["regla"][:600]) for i, x in enumerate(ls))
    try:
        from fx import ia
        r, modelo = ia.json_(c or cfg(), PEDIDO_ORDEN % {"tope": TOPE, "lista": lista}, tipo="texto", temperatura=0.2)
        nuevas, fuera = _validar(ls, r)
    except (RuntimeError, ValueError) as e:
        log("Lecciones sin ordenar (quedan como estaban): %s" % str(e)[:200])
        d["ordenado"] = {"huella": h, "fecha": iso(), "fallo": str(e)[:200]}     # no reintenta hasta que entre otra lección
        guardar_json(ARCH, d)
        return None
    ahora_ = iso()
    d.setdefault("versiones", []).append({"fecha": ahora_, "lecciones": ls})
    d["versiones"] = d["versiones"][-15:]
    d["lecciones"] = [{"fecha": max(str(ls[k - 1].get("fecha", "")) for k in x["de"]), "regla": x["regla"], "fuente": x["fuente"],
                       "origen": "ordenada el %s (une %d)" % (ahora_[:10], len(x["de"])),
                       "une": [ls[k - 1]["regla"][:300] for k in x["de"]]} for x in nuevas]
    for k, v in fuera.items():
        d.setdefault("borradas", []).append({"fecha": ahora_, "regla": ls[k - 1]["regla"],
                                             "motivo": "la reemplaza una más nueva: %s" % ls[v["por"] - 1]["regla"][:200]})
    d["ordenado"] = {"huella": _huella(d["lecciones"]), "fecha": ahora_, "modelo": modelo}
    guardar_json(ARCH, d)
    res = "%d lecciones → %d reglas en limpio (%d reemplazadas por una más nueva)" % (len(ls), len(nuevas), len(fuera))
    log("🧹 Lecciones ordenadas: " + res)
    return res


def leer_de_avisos(est):
    """Busca en los avisos de reels y placas de los últimos días las respuestas del dueño que empiezan con
    'aprender:' / 'regla:' / 'corregir:' y las registra. Cada comentario se lee una sola vez."""
    from . import github
    from .comun import ahora, desde_iso
    if not github.activo():
        return 0
    leidos = set(est.setdefault("lecciones_leidas", []))
    n = 0
    items = list(est.get("reels", {}).values()) + list(est.get("placas", {}).values())
    for r in items:
        if not r.get("issue"):
            continue
        try:
            if (ahora() - desde_iso(str(r.get("creado") or r.get("programado")))).days > 4:
                continue
        except Exception:
            continue
        try:
            coms = github.comentarios(r["issue"])
        except Exception:
            continue
        for com in coms:
            cid = str(com.get("id"))
            if cid in leidos or com.get("author_association") not in ("OWNER", "MEMBER", "COLLABORATOR"):
                continue
            leidos.add(cid)
            texto = github.motivo(com.get("body", "")) if hasattr(github, "motivo") else com.get("body", "")
            for linea in (com.get("body", "").splitlines() + [texto]):
                m = PATRON.match(linea)
                if m and agregar(m.group(2), "respuesta al aviso de %s" % r.get("id", "")):
                    n += 1
    est["lecciones_leidas"] = sorted(leidos)[-500:]
    return n


if __name__ == "__main__":
    import sys
    print(ordenar(forzar="forzar" in sys.argv) or "No hizo falta ordenar (o no se pudo: mirá el registro).")
