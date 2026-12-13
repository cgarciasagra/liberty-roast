# -*- coding: utf-8 -*-
"""
STOCK DE CARAS · muchas fotos libres de cada político, aprobadas a mano por el dueño, para no repetir
====================================================================================================
11/12 (dueño): "usás siempre las mismas imágenes de Milei". Había 9 fotos propias de Milei y 2 videos. Ahora:
  1. BAJAR (gratis, sin IA): fotos con licencia libre de Wikimedia Commons (muchas son de Casa Rosada, CC BY 2.5 AR)
     de cada persona de la LISTA, a stock/revisar/<clave>/. Créditos en stock/creditos.json.
  2. El dueño las revisa en su PC y BORRA las que no le gustan o no son esa persona.
  3. APLICAR: las que quedaron (stock/aprobadas.json) pasan a fotos/ con su gesto en el nombre
     (la IA mira cada una y elige el gesto: así la portada sigue eligiendo "sonriendo" para los nuestros y "enojado"
     para el rival), y su crédito queda en fotos/creditos.json. Las borradas nunca vuelven.
Regla 1 del dueño: las personas, siempre con foto real (Commons o cuadro de su propio video). Nunca imagen generada.

TURRO LIST (12/12, dueño: "mejoramos las fotos: que estén enojados y en un plano más cercano"). Tanda aparte para los
rivales de la Turro list: solo fotos ACTUALES (2022 en adelante, según la fecha de la foto en Commons), a
stock/revisar/<clave>/<clave>-turro-NN.jpg. El dueño las ve numeradas en un aviso y responde cuáles quedan ("1, 4, 7",
"todas" o "ninguna"). Las elegidas pasan a fotos/ como <clave>-<gesto>-actual-cNN (la Turro list las prefiere, y entre
ellas las de cara de enojado).

Uso:  python -m fx.stock bajar          (solo las personas que todavía no tienen tanda para revisar ni revisada)
      python -m fx.stock aplicar        (lee stock/aprobadas.json; no toca la tanda de la Turro list)
      python -m fx.stock turro          (baja la tanda de la Turro list y manda el aviso con las fotos numeradas)
      python -m fx.stock turro-aplicar  (lee la respuesta del dueño y pasa las elegidas a fotos/; sale con 3 si no había nada)
"""
import os, re, sys, json, time, base64
from io import BytesIO
from vl.comun import RAIZ, norm, log, cfg

BASE = os.path.join(RAIZ, "stock")
REVISAR = os.path.join(BASE, "revisar")
CREDITOS = os.path.join(BASE, "creditos.json")
LISTA_OK = os.path.join(BASE, "aprobadas.json")
DESCARTADAS = os.path.join(BASE, "descartadas.json")
REVISADOS = os.path.join(BASE, "revisados.json")
FOTOS = os.path.join(RAIZ, "fotos")
CRED_FOTOS = os.path.join(FOTOS, "creditos.json")

# clave (la misma de vl/fotos.py → PERSONAS) : (búsqueda en Commons, cuántas candidatas)
LISTA = {
    "javier-milei": ("Javier Milei", 45),
    "kicillof": ("Axel Kicillof", 18),
    "cristina-kirchner": ("Cristina Fernández de Kirchner", 18),
    "caputo": ("Luis Caputo", 12),
    "bullrich": ("Patricia Bullrich", 12),
    "adorni": ("Manuel Adorni", 12),
    "villarruel": ("Victoria Villarruel", 12),
    "karina-milei": ("Karina Milei", 10),
    "massa": ("Sergio Massa", 10),
    "macri": ("Mauricio Macri", 10),
    "alberto-fernandez": ("Alberto Fernández", 10),
    "grabois": ("Juan Grabois", 8),
    "maximo-kirchner": ("Máximo Kirchner", 8),
    "sturzenegger": ("Federico Sturzenegger", 8),
    "pettovello": ("Sandra Pettovello", 10),
}
# rivales de la Turro list a los que se les buscan fotos actuales: clave → búsquedas en Commons (la primera es el nombre
# que se muestra). Si con fotos de 2022 en adelante no se juntan TURRO_MINIMO, se completa con fotos desde TURRO_DESDE_2.
TURRO = {"kicillof": ["Axel Kicillof"], "cristina-kirchner": ["Cristina Fernández de Kirchner", "Cristina Kirchner"],
         "massa": ["Sergio Massa"], "alberto-fernandez": ["Alberto Fernández"], "grabois": ["Juan Grabois"],
         "maximo-kirchner": ["Máximo Kirchner"], "mayans": ["José Mayans"], "baradel": ["Roberto Baradel"],
         "pablo-moyano": ["Pablo Moyano"], "hugo-moyano": ["Hugo Moyano"], "mayra-mendoza": ["Mayra Mendoza"],
         "anibal-fernandez": ["Aníbal Fernández"], "victoria-tolosa-paz": ["Victoria Tolosa Paz"],
         "leandro-santoro": ["Leandro Santoro"], "juan-manzur": ["Juan Manzur"]}
from vl import pais as _pais
_pais.aplicar(globals(), "stock")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)
TURRO_POR_PERSONA = 10
TURRO_MINIMO = 4
TURRO_DESDE, TURRO_DESDE_2 = 2022, 2020
REV_TURRO = os.path.join(BASE, "revision_turro.json")
GESTOS = ["sonriendo", "festejando", "saludando", "hablando", "serio", "enojado", "pensativo", "sorprendido", "senalando", "arenga"]


def _leer(ruta, defecto):
    try:
        return json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return defecto


def _guardar(ruta, d):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _fotos(carpeta):
    try:
        return sorted(f for f in os.listdir(carpeta) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    except FileNotFoundError:
        return []


def _anio(meta):
    """El año en que se sacó la foto (DateTimeOriginal o, si no hay, DateTime), o 0 si no se sabe."""
    for k in ("DateTimeOriginal", "DateTime"):
        m = re.search(r"(19|20)\d\d", str((meta.get(k) or {}).get("value", "")))
        if m:
            return int(m.group(0))
    return 0


def _commons(nombre, n, vistas, desde=0, con_nombre=False):
    """Hasta n fotos libres de Commons de ESA persona (el apellido tiene que estar en el título del archivo).
    Con desde: solo fotos sacadas ese año o después (las de fecha desconocida, no). Con con_nombre: también el nombre de
    pila en el título (que "Máximo Kirchner" no traiga fotos de Cristina)."""
    import requests
    from vl import bancos
    ap = norm(nombre).split()[-1]
    pila = norm(nombre).split()[0]
    out, cont = [], None
    for _ in range(6):
        params = {"action": "query", "generator": "search", "gsrsearch": '"%s" filetype:bitmap' % nombre, "gsrnamespace": 6,
                  "gsrlimit": 50, "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1400, "format": "json"}
        if cont:
            params.update(cont)
        j = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers=bancos.UA, timeout=40).json()
        for p in sorted((j.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 999)):
            ii = (p.get("imageinfo") or [{}])[0]
            meta = ii.get("extmetadata") or {}
            lic = bancos._limpiar((meta.get("LicenseShortName") or {}).get("value", ""), 40)
            titulo = p.get("title", "")
            desc = bancos._limpiar((meta.get("ImageDescription") or {}).get("value", ""), 400)
            url = ii.get("thumburl") or ii.get("url")
            if not url or url in vistas or not bancos.LICENCIAS_OK.match(lic):
                continue
            if bancos.EVITAR.search(titulo) or bancos.SENSIBLE.search(titulo + " " + desc) or ap not in norm(titulo):
                continue
            if con_nombre and pila not in norm(titulo):
                continue
            if min(ii.get("width", 0), ii.get("height", 0)) < 800:
                continue
            if desde and _anio(meta) < desde:
                continue
            autor = bancos._limpiar((meta.get("Artist") or {}).get("value", ""), 40) or "autor desconocido"
            out.append({"url": url, "pagina": ii.get("descriptionurl"), "credito": "Foto: %s · Wikimedia Commons (%s)" % (autor, lic)})
            if len(out) >= n:
                return out
        cont = j.get("continue")
        if not cont:
            break
    return out


def bajar():
    import requests
    from PIL import Image
    from vl import bancos
    cred = _leer(CREDITOS, {})
    vistas = {v.get("url") for v in cred.values()} | set(_leer(DESCARTADAS, []))
    revisados = set(_leer(REVISADOS, []))
    total = 0
    for clave, (nombre, n) in LISTA.items():
        if clave in revisados or _fotos(os.path.join(REVISAR, clave)):
            continue
        try:
            cands = _commons(nombre, n, vistas)
        except Exception as e:
            log("Stock: Commons no respondió para %s (%s)" % (nombre, str(e)[:80])); continue
        k = 0
        for c in cands:
            try:
                r = requests.get(c["url"], headers=bancos.UA, timeout=60)
                r.raise_for_status()
                im = Image.open(BytesIO(r.content)).convert("RGB")
            except Exception:
                continue
            im.thumbnail((1400, 1400))
            k += 1
            f = "%s-%02d.jpg" % (clave, k)
            os.makedirs(os.path.join(REVISAR, clave), exist_ok=True)
            im.save(os.path.join(REVISAR, clave, f), quality=88)
            cred[f] = {"clave": clave, "credito": c["credito"], "pagina": c["pagina"], "url": c["url"]}
            vistas.add(c["url"])
        total += k
        log("Stock: %s → %d foto(s) para revisar" % (nombre, k))
    _guardar(CREDITOS, cred)
    log("Stock: %d fotos nuevas en stock/revisar/ (el dueño borra las que no sirven)" % total)


def _gesto(ruta, c, reintento=True):
    """Una palabra con el gesto de la cara (para que el sistema elija bien: 'sonriendo' para los nuestros, 'enojado' para el rival).
    11/12: el proyecto del estudio tiene tope de pedidos POR MINUTO. Antes, al primer "sin cupo" la clave quedaba marcada como
    agotada para toda la corrida y 42 fotos quedaron sin gesto. Ahora se espera un minuto y se reintenta una vez."""
    try:
        from fx import ia
        from PIL import Image
        im = Image.open(ruta).convert("RGB"); im.thumbnail((640, 640))
        buf = BytesIO(); im.save(buf, "JPEG", quality=80)
        # con la clave del estudio (proyecto aparte): clasificar fotos no le saca cupo a los guiones
        txt, _ = ia.llamar(c, [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
                               {"text": "Elegí UNA palabra para el gesto principal de la persona de esta foto, de esta lista: %s. "
                                        "Respondé solo la palabra." % ", ".join(GESTOS)}],
                           tipo="rapido", temperatura=0.1, json_out=False, solo=ia.claves_estudio() or None)
        g = norm(txt or "").strip().split()[0] if (txt or "").strip() else ""
        return g if g in GESTOS else "hablando"
    except Exception as e:
        if reintento:
            from fx import ia
            time.sleep(60)
            ia._agotadas.clear()          # el tope es por minuto: pasado el minuto la clave vuelve a andar
            return _gesto(ruta, c, reintento=False)
        log("Stock: sin gesto para %s (%s)" % (os.path.basename(ruta), str(e)[:60]))
        return "foto"


def regestos(tope=60):
    """11/12: la primera carga dejó 42 fotos con 'foto' en vez del gesto (la IA no contestó: demasiados pedidos seguidos).
    Se vuelven a clasificar de a una, con pausa, y se renombran (el crédito se mueve con el nombre)."""
    c = cfg()
    cred = _leer(CRED_FOTOS, {})
    hechas = 0
    for f in sorted(os.listdir(FOTOS)) if os.path.isdir(FOTOS) else []:
        m = re.match(r"^(.+)-foto-c(\d\d)\.jpg$", f)
        if not m or hechas >= tope:
            continue
        g = _gesto(os.path.join(FOTOS, f), c)
        time.sleep(3)
        if g == "foto":
            continue
        clave, i = m.group(1), 1
        while any(os.path.exists(os.path.join(FOTOS, "%s-%s-c%02d%s" % (clave, g, i, e))) for e in (".jpg", ".png", ".jpeg")):
            i += 1
        nuevo = "%s-%s-c%02d" % (clave, g, i)
        os.replace(os.path.join(FOTOS, f), os.path.join(FOTOS, nuevo + ".jpg"))
        viejo = f[:-4]
        if viejo in cred:
            cred[nuevo] = cred.pop(viejo)
        hechas += 1
    _guardar(CRED_FOTOS, cred)
    if hechas:
        log("Stock: %d fotos sin gesto ya tienen su gesto en el nombre" % hechas)
    return hechas


def aplicar(ok=None, turro=False, alcance=None):
    """Pasa a fotos/ las aprobadas y borra el resto. turro=False: la tanda de siempre (stock/aprobadas.json), sin tocar
    la de la Turro list; turro=True: solo la tanda de la Turro list, con las elegidas por el dueño en su aviso (alcance:
    solo los archivos de ese aviso; los de otro aviso que todavía espera respuesta no se tocan)."""
    if not turro:
        regestos()
    ok = set(ok if ok is not None else _leer(LISTA_OK, []))
    if not ok and not turro:
        log("Stock: no hay stock/aprobadas.json todavía"); return
    c = cfg()
    cred = _leer(CREDITOS, {})
    cred_fotos = _leer(CRED_FOTOS, {})
    descartadas = _leer(DESCARTADAS, [])
    revisados = set(_leer(REVISADOS, []))
    movidas = borradas = 0
    for clave in sorted(os.listdir(REVISAR)) if os.path.isdir(REVISAR) else []:
        for f in _fotos(os.path.join(REVISAR, clave)):
            if ("-turro-" in f) != turro or (alcance is not None and f not in alcance):   # cada tanda por su lado
                continue
            src = os.path.join(REVISAR, clave, f)
            info = cred.pop(f, None) or {}
            if f in ok:
                g = _gesto(src, c)
                time.sleep(4)                      # sin ráfagas: el estudio tiene tope de pedidos por minuto
                i = 1
                while True:
                    nombre = ("%s-%s-actual-c%02d" if turro else "%s-%s-c%02d") % (clave, g, i)
                    if not any(os.path.exists(os.path.join(FOTOS, nombre + e)) for e in (".jpg", ".png", ".jpeg")):
                        break
                    i += 1
                os.replace(src, os.path.join(FOTOS, nombre + ".jpg"))
                cred_fotos[nombre] = info.get("credito", "")
                movidas += 1
            else:
                os.remove(src)
                if info.get("url"):
                    descartadas.append(info["url"])
                borradas += 1
        if not turro:
            revisados.add(clave)
        try:
            os.rmdir(os.path.join(REVISAR, clave))
        except OSError:
            pass
    _guardar(CREDITOS, cred)
    _guardar(CRED_FOTOS, cred_fotos)
    _guardar(DESCARTADAS, sorted(set(descartadas)))
    _guardar(REVISADOS, sorted(revisados))
    if not turro and os.path.exists(LISTA_OK):
        os.remove(LISTA_OK)
    log("Stock%s: %d fotos aprobadas pasaron a fotos/, %d descartadas" % (" (Turro list)" if turro else "", movidas, borradas))
    return movidas


# ---------------------------------------------------------------------------------------------------------------------
# TURRO LIST: fotos actuales de los rivales, elegidas por el dueño desde un aviso
# ---------------------------------------------------------------------------------------------------------------------
def _rev_turro():
    """Los avisos de fotos de la Turro list: {"pendientes": [{"issue", "items", "creado"}], "hechas": [...]}."""
    rv = _leer(REV_TURRO, {})
    if "issue" in rv:                      # formato viejo (un solo aviso)
        rv = {"pendientes": [] if rv.get("leida") else [{k: rv[k] for k in ("issue", "items", "creado") if k in rv}],
              "hechas": [rv] if rv.get("leida") else []}
    rv.setdefault("pendientes", []); rv.setdefault("hechas", [])
    return rv


def turro_bajar():
    """Fotos actuales de cada rival hasta tener TURRO_POR_PERSONA esperando elección (las ya elegidas o descartadas no
    vuelven). Primero desde TURRO_DESDE; si no alcanza TURRO_MINIMO, se completa desde TURRO_DESDE_2."""
    import requests
    from PIL import Image
    from vl import bancos
    cred = _leer(CREDITOS, {})
    vistas = {v.get("url") for v in cred.values()} | set(_leer(DESCARTADAS, []))
    total = 0
    for clave, busquedas in TURRO.items():
        ya = [f for f in _fotos(os.path.join(REVISAR, clave)) if "-turro-" in f]
        aprobadas = [f for f in (_fotos(FOTOS)) if f.startswith(clave + "-") and "-actual-" in f]
        falta = TURRO_POR_PERSONA - len(ya) - len(aprobadas)
        if falta <= 0:
            continue
        cands = []
        for desde in (TURRO_DESDE, TURRO_DESDE_2):
            for q in busquedas:
                if len(cands) >= falta:
                    break
                try:
                    cands += _commons(q, falta - len(cands), vistas | {c["url"] for c in cands}, desde=desde, con_nombre=True)
                except Exception as e:
                    log("Stock turro: Commons no respondió para %s (%s)" % (q, str(e)[:80]))
            if len(cands) + len(ya) + len(aprobadas) >= TURRO_MINIMO:
                break
        # 12/12: nunca se repite un nombre (con números reusados el dueño creyó que le mandaban las mismas fotos)
        tanda = time.strftime("%m%d%H%M")
        k = 0
        for c in cands:
            try:
                r = requests.get(c["url"], headers=bancos.UA, timeout=60)
                r.raise_for_status()
                im = Image.open(BytesIO(r.content)).convert("RGB")
            except Exception:
                continue
            im.thumbnail((1400, 1400))
            f = "%s-turro-%s-%02d.jpg" % (clave, tanda, k + 1)
            os.makedirs(os.path.join(REVISAR, clave), exist_ok=True)
            im.save(os.path.join(REVISAR, clave, f), quality=88)
            cred[f] = {"clave": clave, "credito": c["credito"], "pagina": c["pagina"], "url": c["url"], "turro": True}
            vistas.add(c["url"])
            k += 1
        total += k
        if k:
            log("Stock turro: %s → %d foto(s) actuales para elegir" % (busquedas[0], k))
    _guardar(CREDITOS, cred)
    return total


def turro_pedir():
    """Un aviso con las fotos nuevas (las que no están en otro aviso esperando respuesta), numeradas."""
    from vl import github
    rv = _rev_turro()
    en_aviso = {it for p in rv["pendientes"] for it in p.get("items", [])}
    items = []
    for clave in TURRO:
        items += [it for it in ("%s/%s" % (clave, f) for f in _fotos(os.path.join(REVISAR, clave)) if "-turro-" in f)
                  if it not in en_aviso]
    if not items:
        log("Stock turro: no hay fotos nuevas para elegir"); return None
    repo = github.repo() if github.activo() else "cgarciasagra/vara-libertaria"
    cuerpo = ["### 📸 Fotos para la Turro list", "",
              "Son fotos **actuales** de los rivales. Mirá cada una y elegí las que van: **de cerca, con cara de enojado o serio, "
              "y que se vea bien la cara**. La placa las recorta y las pone sobre fondo gris.", "",
              "**Respondé este mail con los números de las que quedan**, por ejemplo: `1, 4, 7, 12`. También: `todas` o `ninguna`. "
              "Las que no elijas no vuelven a aparecer.", ""]
    actual = None
    for n, it in enumerate(items, 1):
        clave = it.split("/")[0]
        if clave != actual:
            cuerpo += ["", "#### %s" % TURRO[clave][0].split()[0]]
            actual = clave
        cuerpo.append('**%d.** <img src="https://raw.githubusercontent.com/%s/main/stock/revisar/%s" width="220">' % (n, repo, it))
    if not github.activo():
        log("\n".join(cuerpo)); return None
    iss = github.crear_issue("📸 Turro list: elegí las fotos de los rivales (%d)" % len(items), "\n".join(cuerpo), ["aviso"])
    rv["pendientes"].append({"issue": iss.get("number"), "items": items, "creado": time.strftime("%Y-%m-%d %H:%M")})
    _guardar(REV_TURRO, rv)
    log("📸 Stock turro: aviso #%s con %d fotos para elegir" % (iss.get("number"), len(items)))
    return iss.get("number")


def _sin_mail_citado(texto):
    """Solo lo que escribió el dueño. 12/12: la respuesta "7,11,26,29,33,35" traía abajo "El sáb, 12 dic 2026, 19:21,
    github-actions escribió:" y el 12, el 19 y el 21 se tomaron como fotos elegidas. Se corta en ese encabezado (aunque
    venga partido en dos renglones) y en la primera línea citada con ">"."""
    t = re.split(r"(?:^|\n)\s*(?:El|On)\s[^\n]*?\d{4}[^\n]*(?:\n[^\n]*)?(?:escribi[oó]|wrote)\s*:", texto or "", maxsplit=1, flags=re.I)[0]
    t = re.split(r"(?:^|\n)\s*>", t, maxsplit=1)[0]
    return "\n".join(t.splitlines()[:6])


def _elegidas(texto, n):
    """'1, 4, 7' · 'todas' · 'ninguna' → índices (desde 0). Solo lo que escribió el dueño (sin el mail citado)."""
    t = norm(_sin_mail_citado(texto))
    if re.search(r"\btodas\b", t):
        return set(range(n))
    if re.search(r"\bninguna\b", t):
        return set()
    sel = set()
    for a, b in re.findall(r"\b(\d+)\s*(?:-|a|al)\s*(\d+)\b", t):
        sel |= set(range(int(a) - 1, int(b)))
    sel |= {int(m) - 1 for m in re.findall(r"\b(\d+)\b", t)}
    return {i for i in sel if 0 <= i < n}


def turro_aplicar():
    """Lee la respuesta del dueño en cada aviso pendiente y pasa las elegidas a fotos/. True si aplicó algo."""
    from vl import github
    rv = _rev_turro()
    if not rv["pendientes"] or not github.activo():
        return False
    algo, quedan = False, []
    for p in rv["pendientes"]:
        resp = None
        for com in github.comentarios(p["issue"]):
            if com.get("author_association") in ("OWNER", "MEMBER", "COLLABORATOR") and re.search(r"\d|todas|ninguna", norm(com.get("body", ""))):
                resp = com.get("body", "")
                break
        if resp is None:
            quedan.append(p); continue
        idx = _elegidas(resp, len(p["items"]))
        ok = {p["items"][i].split("/")[1] for i in idx}
        movidas = aplicar(ok=ok, turro=True, alcance={it.split("/")[1] for it in p["items"]})
        rv["hechas"].append(dict(p, elegidas=sorted(ok)))
        algo = algo or bool(movidas)
        try:
            github.comentar(p["issue"], "✅ Listo: %d foto(s) quedaron para la Turro list y el resto no vuelve." % (movidas or 0))
            github.cerrar(p["issue"], ["aviso"])
        except Exception as e:
            log("Stock turro: no pude cerrar el aviso (%s)" % str(e)[:100])
    rv["pendientes"] = quedan
    _guardar(REV_TURRO, rv)
    return algo


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "bajar"
    if arg == "turro":
        turro_aplicar(); turro_bajar(); turro_pedir()
    elif arg == "turro-aplicar":
        sys.exit(0 if turro_aplicar() else 3)
    else:
        {"bajar": bajar, "aplicar": aplicar}.get(arg, bajar)()
