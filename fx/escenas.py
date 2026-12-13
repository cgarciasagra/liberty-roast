# -*- coding: utf-8 -*-
"""
BIBLIOTECA DE ESCENAS · fotos libres de lo que aparece siempre en los reels, aprobadas a mano por el dueño
==========================================================================================================
11/12 (pedido del dueño): las escenas clásicas (escuela, colectivo, taxi, supermercado, billetes, familia…) se repiten
en casi todos los reels. Pedirlas como imagen IA cada vez gasta el cupo de Cloudflare (una muestra se comía 55-70
imágenes). Ahora:
  1. BAJAR (gratis, sin IA): para cada tema de la LISTA se bajan hasta 6 fotos con licencia libre (Wikimedia Commons,
     buscando en Argentina, y Pexels) a escenas/revisar/<tema>/. Los créditos quedan en escenas/creditos.json.
  2. El dueño las revisa en su PC y BORRA las que no le gustan.
  3. APLICAR: con la lista de las que quedaron (escenas/aprobadas.json) se pasan a escenas/aprobadas/<tema>/ y se borra
     el resto. Las aprobadas no se vuelven a verificar: ya las miró una persona.
  4. En cada reel, Elector.escena usa PRIMERO estas fotos si la escena coincide con un tema; la imagen IA queda para lo
     que la biblioteca no tiene.
Nunca fotos de diarios, ni de personas reconocibles como protagonistas (regla 1: las personas van con su foto real).

Uso:  python -m fx.escenas bajar      (solo los temas que todavía no tienen fotos para revisar ni aprobadas)
      python -m fx.escenas aplicar    (lee escenas/aprobadas.json)
"""
import os, sys, json, random
from vl.comun import RAIZ, norm, log

BASE = os.path.join(RAIZ, "escenas")
REVISAR = os.path.join(BASE, "revisar")
APROBADAS = os.path.join(BASE, "aprobadas")
CREDITOS = os.path.join(BASE, "creditos.json")
LISTA_OK = os.path.join(BASE, "aprobadas.json")
DESCARTADAS = os.path.join(BASE, "descartadas.json")   # direcciones de las fotos que el dueño borró: nunca vuelven
REVISADOS = os.path.join(BASE, "revisados.json")       # temas ya revisados: no se vuelven a buscar solos
POR_TEMA = 6

# tema: (búsquedas en Commons, con lugar argentino · búsqueda en Pexels, en inglés · claves en inglés que trae la escena)
# Las claves se comparan con la descripción en inglés que arma la IA para cada frase del guion (Elector.describir).
LISTA = {
    "aula":               (["aula escuela Argentina", "escuela Buenos Aires"], "empty classroom desks", "school classroom desks teacher education"),
    "pizarron":           (["pizarrón aula"], "chalkboard classroom", "blackboard chalkboard"),
    "universidad":        (["Universidad de Buenos Aires", "Ciudad Universitaria Buenos Aires"], "university lecture hall", "university college campus students lecture"),
    "colectivo":          (["colectivo Buenos Aires", "colectivos Buenos Aires"], "city bus street", "bus colectivo public transport"),
    "subte":              (["Subte de Buenos Aires"], "subway train platform", "subway metro underground"),
    "tren":               (["tren Buenos Aires estación", "Constitución estación tren"], "commuter train station", "train railway station commuter"),
    "taxi":               (["taxi Buenos Aires"], "taxi city street", "taxi cab"),
    "transito":           (["tránsito Buenos Aires", "autopista Buenos Aires"], "traffic jam city", "traffic jam highway cars congestion"),
    "casa":               (["casa barrio Buenos Aires"], "house exterior suburb", "house home"),
    "familia_mesa":       ([], "family dinner table", "family dinner table kitchen meal"),
    "cocina":             ([], "home kitchen", "kitchen stove cooking"),
    "supermercado":       (["supermercado Argentina", "supermercado góndola"], "supermarket aisle shelves", "supermarket grocery aisle shelves shopping"),
    "changuito":          ([], "shopping cart supermarket", "shopping cart trolley groceries"),
    "precios":            (["precios supermercado Argentina"], "price tags store", "price tag prices inflation receipt"),
    "pesos":              (["billetes pesos argentinos", "peso argentino billete"], "argentine pesos banknotes", "pesos banknotes money cash bills"),
    "dolares":            (["dólar billetes"], "us dollar bills", "dollar dollars bills currency exchange"),
    "casa_de_cambio":     (["casa de cambio Buenos Aires", "calle Florida Buenos Aires"], "currency exchange office", "currency exchange cambio"),
    "cajero":             (["cajero automático Argentina"], "atm machine", "atm cash machine bank"),
    "banco":              (["Banco Central República Argentina", "Banco Nación edificio"], "bank building facade", "bank banking central"),
    "factura_luz":        ([], "electricity bill paper", "bill invoice utility electricity tariff"),
    "medidor":            (["medidor de luz"], "electric meter", "electric meter energy power"),
    "garrafa":            (["garrafa gas"], "gas cylinder", "gas cylinder propane heating"),
    "surtidor":           (["YPF estación de servicio", "estación de servicio Argentina"], "gas station pump", "gas station fuel pump gasoline nafta"),
    "campo":              (["campo pampa Argentina", "cosecha soja Argentina"], "soybean field harvest", "field farm countryside crops soybean harvest"),
    "tractor":            (["tractor Argentina campo"], "tractor field", "tractor farmer agriculture"),
    "vacas":              (["ganado vacuno Argentina", "vacas pampa"], "cattle pasture", "cattle cows livestock beef"),
    "puerto":             (["Puerto de Buenos Aires contenedores", "puerto Rosario"], "shipping containers port", "port containers ship export import"),
    "fabrica":            (["fábrica Argentina industria"], "factory workers industry", "factory industry plant manufacturing"),
    "obra":               (["obra construcción Buenos Aires"], "construction site crane", "construction site building works"),
    "ruta":               (["Ruta Nacional Argentina"], "highway road", "road highway route"),
    "petroleo":           (["Vaca Muerta", "Añelo pozo petrolero"], "oil drilling rig", "oil gas rig drilling vaca muerta energy"),
    "marcha":             (["manifestación Plaza de Mayo", "marcha Buenos Aires"], "street protest crowd", "protest march demonstration crowd rally"),
    "corte_de_calle":     (["piquete Buenos Aires", "corte de calle Buenos Aires"], "road blockade protest", "blockade picket roadblock"),
    "bombos_gremio":      (["marcha CGT", "sindicato manifestación Argentina"], "union protest drums", "union strike workers drums"),
    "oficina_publica":    ([], "office desk paperwork", "office paperwork bureaucracy desk documents"),
    "expedientes":        ([], "stack of files documents", "files documents folders paperwork court"),
    "tribunales":         (["Palacio de Justicia Buenos Aires", "Tribunales Buenos Aires"], "courtroom", "court courthouse justice judge tribunal"),
    "valijas_dinero":     ([], "suitcase full of money", "suitcase bag money cash corruption"),
    "urna":               (["elecciones Argentina urna", "urna electoral"], "ballot box voting", "ballot vote election voting"),
    "jubilados":          (["jubilados Argentina"], "elderly people park bench", "retirees elderly pension pensioners"),
    "aeropuerto":         (["Aeroparque Jorge Newbery", "Aeropuerto Ezeiza"], "airport terminal", "airport plane flight airline terminal"),
    "estadio":            (["estadio fútbol Argentina", "Estadio Monumental"], "football stadium crowd", "stadium football soccer"),
    "asado":              (["asado argentino parrilla"], "barbecue grill meat", "barbecue asado grill"),
    "mate":               (["mate yerba"], "mate gourd", "mate yerba"),
    "edificios":          (["edificios Buenos Aires", "departamentos Buenos Aires"], "apartment buildings city", "apartment building rent housing"),
    "alquiler":           (["se alquila cartel"], "for rent sign", "rent rental landlord"),
    "television":         ([], "tv studio news set", "television studio tv news"),
    "radio_estudio":      ([], "radio studio microphone", "radio microphone studio broadcast podcast"),
    "celular":            ([], "hand holding smartphone", "phone smartphone mobile social"),
    "patrullero":         (["patrullero policía Argentina", "policía Federal Argentina auto"], "police car lights", "police patrol security"),
}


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


def bajar():
    import requests
    from io import BytesIO
    from PIL import Image
    from vl import bancos
    cred = _leer(CREDITOS, {})
    vistas = {v.get("url") for v in cred.values()} | set(_leer(DESCARTADAS, []))
    revisados = set(_leer(REVISADOS, []))
    total = 0
    for tema, (commons, pexels, _claves) in LISTA.items():
        if tema in revisados or _fotos(os.path.join(REVISAR, tema)) or _fotos(os.path.join(APROBADAS, tema)):
            continue          # ya tiene para revisar o el dueño ya lo revisó (aunque haya borrado todas)
        cands = []
        for q in commons:
            try:
                cands += bancos._commons(q) or []
            except Exception as e:
                log("Commons (%s): %s" % (q, str(e)[:80]))
        try:
            cands += bancos._pexels(pexels) or []
            if len(cands) < POR_TEMA:     # Pexels da 3 por búsqueda: otra tanda con la búsqueda corta
                cands += bancos._pexels(" ".join(pexels.split()[:2])) or []
        except Exception as e:
            log("Pexels (%s): %s" % (pexels, str(e)[:80]))
        n = 0
        for c in cands:
            if n >= POR_TEMA or not c.get("url") or c["url"] in vistas:
                continue
            if bancos.SENSIBLE.search((c.get("pagina") or "") + " " + (c.get("credito") or "")):
                continue
            try:
                r = requests.get(c["url"], headers=bancos.UA, timeout=60)
                r.raise_for_status()
                im = Image.open(BytesIO(r.content)).convert("RGB")
            except Exception as e:
                log("No pude bajar %s: %s" % (c["url"][:80], str(e)[:60]))
                continue
            if min(im.size) < 600:
                continue
            im.thumbnail((1600, 1600))
            n += 1
            nombre = "%s-%02d.jpg" % (tema, n)
            os.makedirs(os.path.join(REVISAR, tema), exist_ok=True)
            im.save(os.path.join(REVISAR, tema, nombre), quality=86)
            cred[nombre] = {"tema": tema, "credito": c.get("credito", ""), "pagina": c.get("pagina"), "url": c["url"]}
            vistas.add(c["url"])
        total += n
        log("Escenas: %s → %d foto(s) para revisar" % (tema, n))
    _guardar(CREDITOS, cred)
    log("Escenas: %d fotos nuevas en escenas/revisar/ (el dueño borra las que no sirven)" % total)


def aplicar():
    """Pasa a aprobadas/ las fotos que el dueño dejó (escenas/aprobadas.json = lista de nombres de archivo) y borra el resto."""
    ok = set(_leer(LISTA_OK, []))
    if not ok:
        log("Escenas: no hay escenas/aprobadas.json todavía")
        return
    cred = _leer(CREDITOS, {})
    descartadas = _leer(DESCARTADAS, [])
    revisados = set(_leer(REVISADOS, []))
    movidas = borradas = 0
    for tema in sorted(os.listdir(REVISAR)) if os.path.isdir(REVISAR) else []:
        for f in _fotos(os.path.join(REVISAR, tema)):
            src = os.path.join(REVISAR, tema, f)
            if f in ok:
                os.makedirs(os.path.join(APROBADAS, tema), exist_ok=True)
                os.replace(src, os.path.join(APROBADAS, tema, f))
                movidas += 1
            else:
                os.remove(src)
                u = (cred.pop(f, None) or {}).get("url")
                if u:
                    descartadas.append(u)
                borradas += 1
        revisados.add(tema)
        try:
            os.rmdir(os.path.join(REVISAR, tema))
        except OSError:
            pass
    _guardar(CREDITOS, cred)
    _guardar(DESCARTADAS, sorted(set(descartadas)))
    _guardar(REVISADOS, sorted(revisados))
    os.remove(LISTA_OK)
    log("Escenas: %d aprobadas, %d descartadas" % (movidas, borradas))


def _toks(s):
    import re
    return {t for t in re.findall(r"[a-z0-9]+", norm(s or "")) if len(t) > 2}


def elegir(desc, usados=(), n=1):
    """Hasta n fotos aprobadas para la escena (rutas + crédito), o []. Elige el tema con más claves en común.
    12/12 (dueño): en el reel del PAMI, una escena de farmacia salió con la foto de un supermercado Disco porque alcanzaba
    UNA palabra en común con la escena pedida. Ahora el tema tiene que estar nombrado en la escena o compartir al menos 2 claves; y
    después Elector._biblioteca le pregunta a la IA si la foto ilustra lo que dice el bloque."""
    pal = _toks(desc)
    if not pal or not os.path.isdir(APROBADAS):
        return []
    mejor, puntos = None, 0
    for tema, (_c, _p, claves) in LISTA.items():
        p = len(pal & _toks(claves + " " + tema.replace("_", " ")))
        nombrado = _toks(tema.replace("_", " ")) <= pal or _toks(claves.split()[0]) <= pal
        if (p >= 2 or nombrado) and p > puntos and _fotos(os.path.join(APROBADAS, tema)):
            mejor, puntos = tema, p
    if not mejor:
        return []
    cred = _leer(CREDITOS, {})
    libres = [f for f in _fotos(os.path.join(APROBADAS, mejor)) if os.path.join(APROBADAS, mejor, f) not in usados]
    random.shuffle(libres)
    return [{"src": os.path.join(APROBADAS, mejor, f), "credito": (cred.get(f) or {}).get("credito", ""), "tema": mejor}
            for f in libres[:n]]


if __name__ == "__main__":
    {"bajar": bajar, "aplicar": aplicar}.get(sys.argv[1] if len(sys.argv) > 1 else "bajar", bajar)()
