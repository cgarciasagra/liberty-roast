# -*- coding: utf-8 -*-
"""Avisos y aprobaciones por GitHub (gratis): cada reel nuevo abre un "Issue" con el video.
GitHub te manda un mail / notificación al celular. Respondés en el Issue:
  publicar   → se publica en su horario
  ahora      → se publica en la próxima pasada
  descartar  → no se publica (podés agregar el motivo: "descartar: muy largo")
"""
import os, requests, mimetypes
from .comun import log

API = "https://api.github.com"


def _h():
    tok = os.environ.get("GITHUB_TOKEN")
    if not tok:
        return None
    return {"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}


def repo():
    return os.environ.get("GITHUB_REPOSITORY", "")


def activo():
    return bool(_h() and repo())


def _req(m, ruta, **kw):
    # 10/12: una caída de GitHub ("no healthy upstream", 502/503) tiraba abajo la corrida entera.
    # Ahora se reintenta hasta 4 veces con espera creciente antes de rendirse (solo errores del servidor o de red).
    import time
    for intento in range(4):
        try:
            r = requests.request(m, API + ruta, headers=_h(), timeout=120, **kw)
        except requests.RequestException as e:
            if intento == 3:
                raise RuntimeError("GitHub %s %s: %s" % (m, ruta, str(e)[:300]))
            time.sleep(5 * (intento + 1)); continue
        if (r.status_code >= 500 or "no healthy upstream" in r.text[:200]) and intento < 3:
            time.sleep(5 * (intento + 1)); continue
        if r.status_code >= 400:
            raise RuntimeError("GitHub %s %s: %s" % (m, ruta, r.text[:300]))
        return r.json() if r.content else {}


def asegurar_etiquetas():
    for nombre, color in (("pendiente", "e3c06a"), ("publicado", "2aa39a"), ("descartado", "9fb2cc"), ("aviso", "f06a6a")):
        try:
            _req("POST", "/repos/%s/labels" % repo(), json={"name": nombre, "color": color})
        except RuntimeError:
            pass


def release_videos():
    try:
        return _req("GET", "/repos/%s/releases/tags/videos" % repo())
    except RuntimeError as e:
        if "Not Found" not in str(e):      # solo se crea si de verdad no existe (no por una caída momentánea)
            raise
        return _req("POST", "/repos/%s/releases" % repo(), json={"tag_name": "videos", "name": "Videos de Vara Libertaria",
                    "body": "Videos generados por el sistema. Se borran solos después de publicarse.", "prerelease": True})


def subir_asset(ruta):
    rel = release_videos()
    nombre = os.path.basename(ruta)
    url = rel["upload_url"].split("{")[0] + "?name=" + nombre
    with open(ruta, "rb") as f:
        r = requests.post(url, headers=dict(_h(), **{"Content-Type": mimetypes.guess_type(ruta)[0] or "application/octet-stream"}), data=f, timeout=600)
    if r.status_code >= 400:
        raise RuntimeError("No se pudo subir %s: %s" % (nombre, r.text[:200]))
    return r.json()


def bajar_asset(nombre, destino):
    rel = release_videos()
    for a in rel.get("assets", []):
        if a["name"] == nombre:
            r = requests.get(a["url"], headers=dict(_h(), Accept="application/octet-stream"), timeout=600, stream=True)
            r.raise_for_status()
            with open(destino, "wb") as f:
                for ch in r.iter_content(1 << 20):
                    f.write(ch)
            return destino
    return None


def url_asset(nombre):
    """Enlace público de descarga del video (el repositorio es público)."""
    for a in release_videos().get("assets", []):
        if a["name"] == nombre:
            return a.get("browser_download_url")
    return None


def borrar_asset(nombre):
    rel = release_videos()
    for a in rel.get("assets", []):
        if a["name"] == nombre:
            _req("DELETE", "/repos/%s/releases/assets/%s" % (repo(), a["id"]))


def crear_issue(titulo, cuerpo, etiquetas):
    # se asigna al dueño y lo menciona: así GitHub le manda el mail de aviso (los Issues de un robot no avisan solos)
    duenio = repo().split("/")[0]
    accion = (" · respondé **publicar**, **ahora** o **descartar: motivo** (también podés responder este mail)."
              if "pendiente" in (etiquetas or []) else " · podés responder este mail.")
    cuerpo = cuerpo + "\n\n---\n📩 @" + duenio + accion
    try:
        return _req("POST", "/repos/%s/issues" % repo(), json={"title": titulo, "body": cuerpo, "labels": etiquetas, "assignees": [duenio]})
    except Exception:
        return _req("POST", "/repos/%s/issues" % repo(), json={"title": titulo, "body": cuerpo, "labels": etiquetas})


def comentar(num, texto):
    return _req("POST", "/repos/%s/issues/%s/comments" % (repo(), num), json={"body": texto})


def motivo(texto):
    """11/12: el motivo de un descarte respondido POR MAIL trae pegado el mail citado ("El vie, 11 dic… escribió: > …").
    Deja solo lo que escribió el dueño, en una línea, sin la palabra "descartar"."""
    import re
    t = re.split(r"\n\s*(?:El (?:lun|mar|mi[eé]|jue|vie|s[aá]b|dom)\b.*|On .{0,120}wrote:|>|-{2,}|_{2,})", texto or "", maxsplit=1)[0]
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^(?:(?:descartar|descartalo|rechazar|borrar)\b\s*[:,.-]?|no\s*[:,.-])\s*", "", t, flags=re.I)
    return t[:300]


def comentarios(num):
    return _req("GET", "/repos/%s/issues/%s/comments?per_page=100" % (repo(), num))


def cerrar(num, etiquetas):
    return _req("PATCH", "/repos/%s/issues/%s" % (repo(), num), json={"state": "closed", "labels": etiquetas})


def editar(num, **kw):
    return _req("PATCH", "/repos/%s/issues/%s" % (repo(), num), json=kw)


def avisar_o_sumar(titulo, texto):
    """Como avisar(), pero si ya hay un aviso abierto con ese título le agrega un comentario (así te llega otro mail)."""
    if not activo():
        log("AVISO:", titulo, texto); return
    abiertos = _req("GET", "/repos/%s/issues?state=open&labels=aviso&per_page=50" % repo())
    for i in abiertos:
        if i["title"] == titulo:
            comentar(i["number"], texto); return
    crear_issue(titulo, texto, ["aviso"])


def avisar(titulo, texto):
    """Abre un aviso (problemas que necesitan tu atención). No repite avisos abiertos con el mismo título."""
    if not activo():
        log("AVISO:", titulo, texto); return
    abiertos = _req("GET", "/repos/%s/issues?state=open&labels=aviso&per_page=50" % repo())
    if any(i["title"] == titulo for i in abiertos):
        return
    crear_issue(titulo, texto, ["aviso"])
