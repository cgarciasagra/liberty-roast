"""Caras de quien habla, solo de fuentes con licencia libre y verificadas.

Orden de búsqueda (todas libres para reutilizar con crédito):
  1. fotos/ propias del repo (las que pone el dueño, p. ej. fotos/pablo-duggan.jpg)
  2. Wikidata: la foto oficial de la persona (propiedad P18), si la entidad es un periodista/político
  3. Commons: la categoría con su nombre ("Category:Pablo Duggan")
  4. Openverse: fotos libres de Flickr (organismos públicos, fotógrafos), Wikimedia y otros, en una sola búsqueda
  5. Wikipedia y búsqueda en Commons (lo que ya hacía vl.bancos.foto_persona)
Cada candidata la mira la IA y tiene que confirmar que es ESA persona; si no confirma, no se usa.

NO se sacan fotos de Instagram, X, Facebook ni LinkedIn: tienen derechos de autor del fotógrafo o del medio, y
LinkedIn prohíbe la descarga automática. Una denuncia de derechos baja el reel y suma advertencias a la cuenta
(lo que pone en riesgo la monetización). Si el dueño consigue una foto que puede usar, la deja en fotos/ con el
nombre de la persona y el sistema la toma sola.
"""
import os, re
import requests
from vl.comun import DATOS, norm, log, iso, leer_json, guardar_json

FALTANTES = os.path.join(DATOS, "caras_faltantes.json")


def anotar_faltante(nombre):
    """Lleva la cuenta de quién habla seguido y no tiene foto libre: el informe semanal te lo lista,
    así no tenés que adivinar qué foto conseguir."""
    try:
        d = leer_json(FALTANTES, {})
        x = d.setdefault(nombre, {"veces": 0})
        x["veces"] += 1
        x["ultima"] = iso()
        guardar_json(FALTANTES, d)
    except Exception:
        pass


def faltantes(minimo=1):
    d = leer_json(FALTANTES, {})
    return sorted(((k, v) for k, v in d.items() if v.get("veces", 0) >= minimo), key=lambda kv: -kv[1]["veces"])

OFICIOS = re.compile(r"periodist|journalist|presentador|conductor|locutor|columnist|politic|diputad|senador|gobernador|"
                     r"ministr|intendent|sindical|economist|abogad|activist|host|commentator|pundit|broadcaster|"
                     r"congress|representative|governor|mayor|secretary|anchor", re.I)


def _limpio(q):
    """vl.bancos busca primero "Nombre Argentina": el país no es parte del nombre."""
    return re.sub(r"\s+argentina$", "", (q or "").strip(), flags=re.I)


def _info_archivo(nombre_archivo, bancos):
    """URL, página y crédito de un archivo de Commons, solo si la licencia es libre."""
    j = requests.get("https://commons.wikimedia.org/w/api.php", headers=bancos.UA, timeout=30,
                     params={"action": "query", "titles": "File:" + nombre_archivo, "prop": "imageinfo",
                             "iiprop": "url|extmetadata|size", "iiurlwidth": 1400, "format": "json"}).json()
    p = next(iter((j.get("query") or {}).get("pages", {}).values()), {})
    ii = (p.get("imageinfo") or [{}])[0]
    meta = ii.get("extmetadata") or {}
    lic = bancos._limpiar((meta.get("LicenseShortName") or {}).get("value", ""), 40)
    if not ii.get("url") or not bancos.LICENCIAS_OK.match(lic) or re.search(r"(?i)\.svg$|logo|firma|signature", nombre_archivo):
        return None
    autor = bancos._limpiar((meta.get("Artist") or {}).get("value", ""), 40) or "autor desconocido"
    return {"url": ii.get("thumburl") or ii.get("url"), "pagina": ii.get("descriptionurl"),
            "credito": "Foto: %s · Wikimedia Commons (%s)" % (autor, lic)}


def motor_wikidata(bancos):
    def _wikidata(q):
        q = _limpio(q)
        for lang in ("es", "en"):
            r = requests.get("https://www.wikidata.org/w/api.php", headers=bancos.UA, timeout=30,
                             params={"action": "wbsearchentities", "search": q, "language": lang, "format": "json", "limit": 4}).json()
            for e in r.get("search", []):
                if norm(q).split()[-1] not in norm(e.get("label", "")) or not OFICIOS.search(e.get("description", "") or ""):
                    continue
                ent = requests.get("https://www.wikidata.org/wiki/Special:EntityData/%s.json" % e["id"], headers=bancos.UA,
                                   timeout=30).json()["entities"][e["id"]]
                for c in (ent.get("claims") or {}).get("P18", [])[:2]:
                    archivo = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                    info = _info_archivo(archivo, bancos) if archivo else None
                    if info:
                        return [info]
        return None
    return _wikidata


def motor_categoria(bancos):
    def _categoria(q):
        q = _limpio(q)
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=bancos.UA, timeout=30,
                         params={"action": "query", "list": "categorymembers", "cmtitle": "Category:" + q.strip(),
                                 "cmtype": "file", "cmlimit": 12, "format": "json"}).json()
        out = []
        for m in (r.get("query") or {}).get("categorymembers", []):
            info = _info_archivo(m["title"].split(":", 1)[1], bancos)
            if info:
                out.append(info)
            if len(out) >= 4:
                break
        return out or None
    return _categoria


def motor_openverse(bancos):
    """Openverse (Creative Commons / WordPress): fotos libres de Flickr, Wikimedia y otros sitios en una sola búsqueda.
    Solo licencias que permiten uso comercial y modificación (el canal monetiza y el video recorta la foto):
    CC0, dominio público, CC BY y CC BY-SA. El apellido tiene que estar en el título o las etiquetas de la foto."""
    def _openverse(q):
        q = _limpio(q)
        r = requests.get("https://api.openverse.org/v1/images/", headers=bancos.UA, timeout=30,
                         params={"q": q, "license_type": "commercial,modification", "page_size": 20, "mature": "false"})
        if r.status_code != 200:
            return None
        apellido = norm(q).split()[-1]
        out = []
        for x in r.json().get("results", []):
            texto = norm(" ".join([x.get("title") or ""] + [t.get("name", "") for t in (x.get("tags") or []) if isinstance(t, dict)]))
            if apellido not in texto or min(x.get("width") or 0, x.get("height") or 0) < 500:
                continue
            lic = ("%s %s" % ((x.get("license") or "").upper(), x.get("license_version") or "")).strip()
            if not re.match(r"^(CC0|PDM|BY|BY-SA)\b", lic):
                continue
            autor = bancos._limpiar(x.get("creator") or "", 40) or "autor desconocido"
            out.append({"url": x.get("url"), "pagina": x.get("foreign_landing_url"),
                        "credito": "Foto: %s · %s vía Openverse (CC %s)" % (autor, (x.get("provider") or "").capitalize(), lic)})
            if len(out) >= 4:
                break
        return out or None
    return _openverse


def buscar(nombre):
    """Clave del catálogo de vl.bancos con una foto verificada de la persona, o None."""
    from vl import bancos
    nombre = re.sub(r"\s+", " ", (nombre or "").strip())
    if len(nombre.split()) < 2:
        return None
    hechas = bancos.variantes(nombre)
    if hechas:
        try:
            d = leer_json(FALTANTES, {})
            if d.pop(nombre, None) is not None:
                guardar_json(FALTANTES, d)
        except Exception:
            pass
        from vl.imagenes import menos_usada
        return menos_usada(hechas)
    for motores in ((motor_wikidata(bancos), motor_categoria(bancos), motor_openverse(bancos)), None):
        try:
            if motores:
                k = bancos._bajar(nombre, bancos.catalogo(), motores=motores, persona=nombre)
            else:
                k = bancos.foto_persona(nombre)
            if k:
                return k
        except Exception as e:
            log("Caras (%s): %s" % (nombre, str(e)[:120]))
    log("🙈 Sin foto libre y verificada de %s: se muestra su nombre con monograma" % nombre)
    anotar_faltante(nombre)
    return None
