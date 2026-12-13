# -*- coding: utf-8 -*-
"""
YOUTUBE SHORTS (opcional, gratis) · sube el mismo reel a tu canal
=================================================================
Se activa en config.json → "youtube": {"activo": true} y con 3 secrets en GitHub:
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN   (se sacan una sola vez con: python -m vl.youtube_token)
Límite gratis: 100 subidas por día (sobra).
IMPORTANTE: YouTube deja en PRIVADO los videos subidos por API desde proyectos que no pasaron su auditoría (gratis,
con un formulario). Si pasa, el sistema te avisa en GitHub y deja de subir hasta que la auditoría esté aprobada.
El video se declara como "contenido alterado o sintético" (voz generada por IA), como pide YouTube.
"""
import os, json, requests
from .comun import cfg, log, DATOS, leer_json, guardar_json


# ---------------------------------------------------------------------------
# CUPO DIARIO DE LA API (12/12): Google da 10.000 unidades por día a cada proyecto y se reinicia a la medianoche de
# California (05:00 de Argentina). Subir un video cuesta 1.600, cada respuesta a un comentario 50, leer 1. En un día
# lleno (3 Shorts + el episodio largo con su avance + 30 respuestas) se pasaba del tope y fallaba una SUBIDA.
# Ahora se anota lo que se gasta (datos/youtube_cupo.json) y las respuestas solo usan lo que sobra después de
# reservar las subidas que todavía faltan en el día. Las subidas nunca se frenan por las respuestas.
# ---------------------------------------------------------------------------
CUPO_DIA = 10000
COSTO = {"subir": 1600, "miniatura": 50, "lista": 50, "responder": 50, "leer": 1}
CUPO_ARCH = os.path.join(DATOS, "youtube_cupo.json")


def _dia_google():
    import datetime
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")


def gastado():
    return int((leer_json(CUPO_ARCH, {}) or {}).get(_dia_google(), 0))


def _gastar(que, veces=1):
    try:
        d = leer_json(CUPO_ARCH, {}) or {}
        hoy = _dia_google()
        d = {hoy: int(d.get(hoy, 0)) + COSTO[que] * veces}      # solo el día de hoy (el resto no sirve)
        guardar_json(CUPO_ARCH, d)
    except Exception:
        pass


def reserva_subidas():
    """Unidades que hay que guardar para las subidas que todavía faltan hoy: los Shorts que quedan (hasta
    config.json → youtube.max_shorts_dia) y el episodio largo con su avance, si todavía no salió."""
    import datetime
    from .comun import leer_estado, ahora, desde_iso
    c = cfg()
    hoy = ahora().date()
    try:
        est = leer_estado()
        subidos = sum(1 for r in est.get("reels", {}).values()
                      if r.get("youtube_t") and desde_iso(r["youtube_t"]).date() == hoy)
    except Exception:
        subidos = 0
    faltan = max(0, int((c.get("youtube") or {}).get("max_shorts_dia", 3)) - subidos)
    reserva = faltan * (COSTO["subir"] + COSTO["miniatura"] + COSTO["lista"])
    try:
        largos = (leer_json(os.path.join(DATOS, "largos.json"), {}) or {}).get("videos", {})
        salio = any(v.get("youtube_id") and str(v.get("creado", ""))[:10] == hoy.isoformat() and not v.get("prueba")
                    for v in largos.values())
        if (c.get("largo") or {}).get("activo", True) and not salio:
            reserva += 2 * COSTO["subir"] + COSTO["miniatura"] + COSTO["lista"]
    except Exception:
        pass
    return reserva


def respuestas_posibles(margen=300):
    """Cuántas respuestas de YouTube entran hoy sin poner en riesgo ninguna subida."""
    libre = CUPO_DIA - gastado() - reserva_subidas() - margen
    return max(0, libre // COSTO["responder"])


def activo():
    return cfg().get("youtube", {}).get("activo") and all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET")) \
        and (os.environ.get("YT_REFRESH_TOKEN") or os.path.exists(os.path.join(DATOS, "youtube.token")))


_TOK = {}


def _permiso():
    """El permiso renovado desde el navegador (vl/autorizar.py, guardado cifrado) o, si no hay, el YT_REFRESH_TOKEN."""
    try:
        from . import autorizar
        nuevo = autorizar.guardado()
        if nuevo:
            return nuevo
    except Exception:
        pass
    return os.environ["YT_REFRESH_TOKEN"]


def _token():
    import time
    if _TOK.get("v") and time.time() < _TOK.get("hasta", 0):
        return _TOK["v"]
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": _permiso(), "grant_type": "refresh_token"}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError("YouTube no aceptó el permiso (¿se venció el YT_REFRESH_TOKEN?): %s" % r.text[:200])
    _TOK.update(v=r.json()["access_token"], hasta=time.time() + 2400)
    return _TOK["v"]


def _yt_texto(s, max_bytes):
    """YouTube rechaza '<' y '>' en títulos y descripciones, y la descripción admite 5000 BYTES (no caracteres:
    los acentos y emojis ocupan más de uno). Se recorta sin romper un carácter."""
    s = str(s or "").replace("<", "‹").replace(">", "›")
    b = s.encode("utf-8")
    return s if len(b) <= max_bytes else b[:max_bytes].decode("utf-8", "ignore").rstrip()


def _yt_tags(etiquetas):
    """Etiquetas sin '#', sin repetir y con el tope de YouTube (500 caracteres en total)."""
    out, total = [], 0
    for t in etiquetas:
        t = _yt_texto(str(t).lstrip("#").strip(), 100)
        if t and t.lower() not in [x.lower() for x in out] and total + len(t) + 1 <= 480:
            out.append(t); total += len(t) + 1
    return out[:15]


def subir(video, titulo, descripcion, etiquetas, corto=True, publicar_a=None):
    _gastar("subir")
    y = cfg()["youtube"]
    tok = _token()
    titulo = _yt_texto(titulo, 400)
    meta = {"snippet": {"title": ((titulo[:90] + " #Shorts") if corto else titulo)[:100], "description": _yt_texto(descripcion, 4900),
                        "tags": _yt_tags(etiquetas), "categoryId": y.get("categoria", "25"), "defaultLanguage": y.get("idioma", "es"), "defaultAudioLanguage": y.get("idioma", "es")},
            "status": {"privacyStatus": y.get("privacidad", "public"), "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    if publicar_a is not None:   # programado: YouTube lo pide privado con fecha de publicación y lo hace público solo
        meta["status"]["privacyStatus"] = "private"
        meta["status"]["publishAt"] = publicar_a.astimezone(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    ini = requests.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                        headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json; charset=UTF-8",
                                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(os.path.getsize(video))},
                        data=json.dumps(meta), timeout=60)
    if ini.status_code >= 400:
        raise RuntimeError("YouTube rechazó la subida: %s" % ini.text[:300])
    with open(video, "rb") as f:
        r = requests.put(ini.headers["Location"], data=f, headers={"Authorization": "Bearer " + tok, "Content-Type": "video/mp4"}, timeout=900 if corto else 5400)
    if r.status_code >= 400:
        raise RuntimeError("Falló la subida a YouTube: %s" % r.text[:300])
    j = r.json()
    vid = j["id"]
    priv = (j.get("status") or {}).get("privacyStatus")
    if publicar_a is None and y.get("privacidad", "public") == "public" and priv == "private":
        raise BloqueoPrivado(vid)
    log("Subido a YouTube: " + ("https://youtube.com/shorts/" if corto else "https://youtu.be/") + vid)
    return vid


class BloqueoPrivado(Exception):
    """YouTube dejó el video en privado porque el proyecto de la API todavía no pasó la auditoría."""


def metricas(video_id):
    """Vistas, me gusta y comentarios públicos del Short (no gasta casi cuota)."""
    _gastar("leer")
    tok = _token()
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", params={"part": "statistics", "id": video_id},
                     headers={"Authorization": "Bearer " + tok}, timeout=60)
    it = (r.json().get("items") or [{}])[0].get("statistics", {})
    return {k: int(v) for k, v in it.items() if str(v).isdigit()}


def analitica(video_id, desde):
    """Impresiones, CTR de la miniatura y retención de un video (YouTube Analytics). {} si el token no tiene ese permiso."""
    tok = _token()
    r = requests.get("https://youtubeanalytics.googleapis.com/v2/reports", headers={"Authorization": "Bearer " + tok}, timeout=60,
                     params={"ids": "channel==MINE", "startDate": desde[:10], "endDate": __import__("datetime").date.today().isoformat(),
                             "metrics": "videoThumbnailImpressions,videoThumbnailImpressionsClickRate,averageViewPercentage,views",
                             "filters": "video==" + video_id})
    if r.status_code >= 400:
        return {}
    j = r.json()
    fila = (j.get("rows") or [[]])[0]
    return {h["name"]: v for h, v in zip(j.get("columnHeaders", []), fila)}


def a_lista(video_id, titulo, descripcion=""):
    """Agrega el video a una lista del canal (la crea si no existe). Las listas encadenan un episodio con el siguiente
    y suman tiempo de sesión, que es lo que YouTube premia. Necesita el permiso youtube.force-ssl en el token."""
    _gastar("lista")
    tok = _token()
    h = {"Authorization": "Bearer " + tok}
    estado = leer_json(os.path.join(DATOS, "listas_yt.json"), {})
    lid = estado.get(titulo)
    if not lid:
        r = requests.post("https://www.googleapis.com/youtube/v3/playlists", params={"part": "snippet,status"}, headers=h, timeout=60,
                          json={"snippet": {"title": titulo, "description": descripcion}, "status": {"privacyStatus": "public"}})
        if r.status_code >= 400:
            raise RuntimeError(r.text[:200])
        lid = r.json()["id"]
        estado[titulo] = lid
        guardar_json(os.path.join(DATOS, "listas_yt.json"), estado)
    ya = requests.get("https://www.googleapis.com/youtube/v3/playlistItems", headers=h, timeout=60,
                      params={"part": "id", "playlistId": lid, "videoId": video_id, "maxResults": 1})
    if ya.status_code < 400 and ya.json().get("items"):
        return   # ya estaba en la lista
    for intento in range(3):   # YouTube a veces contesta 409 "operation aborted" justo después de subir: se reintenta
        r = requests.post("https://www.googleapis.com/youtube/v3/playlistItems", params={"part": "snippet"}, headers=h, timeout=60,
                          json={"snippet": {"playlistId": lid, "position": 0, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
        if r.status_code < 400 or (r.status_code != 409 and r.status_code < 500):
            break
        import time
        time.sleep(20 * (intento + 1))
    if r.status_code >= 400:
        raise RuntimeError(r.text[:200])
    log("Agregado a la lista '%s'" % titulo)


def miniatura(video_id, jpg):
    """Miniatura propia (necesita el canal verificado por teléfono: youtube.com/verify)."""
    _gastar("miniatura")
    tok = _token()
    with open(jpg, "rb") as f:
        r = requests.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": video_id},
                          headers={"Authorization": "Bearer " + tok, "Content-Type": "image/jpeg"}, data=f, timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(r.text[:300])
    log("Miniatura puesta en", video_id)


def cambiar_titulo(video_id, titulo):
    """12/12: corrige el título de un video ya publicado (lo usa vl/corregir.py). Lee el snippet y cambia solo el título."""
    _gastar("leer")
    tok = _token()
    h = {"Authorization": "Bearer " + tok}
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", params={"part": "snippet", "id": video_id}, headers=h, timeout=60)
    items = r.json().get("items") or [] if r.status_code < 400 else []
    if not items:
        raise RuntimeError("No encontré el video %s: %s" % (video_id, r.text[:200]))
    sn = items[0]["snippet"]
    nuevo = {"title": _yt_texto(titulo, 400)[:100], "description": sn.get("description", ""), "categoryId": sn.get("categoryId", "25")}
    if sn.get("tags"):
        nuevo["tags"] = sn["tags"]
    _gastar("lista")      # actualizar cuesta 50 unidades, igual que agregar a una lista
    r = requests.put("https://www.googleapis.com/youtube/v3/videos", params={"part": "snippet"}, headers=h, timeout=60,
                     json={"id": video_id, "snippet": nuevo})
    if r.status_code >= 400:
        raise RuntimeError(r.text[:300])
    log("Título de YouTube corregido:", nuevo["title"])


# ---------------------------------------------------------------------------
# COMENTARIOS (para conversar con la gente, igual que en Instagram y Facebook)
# ---------------------------------------------------------------------------
_CANAL = {}


def mi_canal():
    _gastar("leer")
    if "id" not in _CANAL:
        tok = _token()
        r = requests.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "id", "mine": "true"},
                         headers={"Authorization": "Bearer " + tok}, timeout=60).json()
        _CANAL["id"] = ((r.get("items") or [{}])[0]).get("id", "")
    return _CANAL["id"]


def _c(s):
    sn = s.get("snippet", s)
    return {"id": s["id"], "texto": sn.get("textOriginal") or sn.get("textDisplay") or "", "likes": sn.get("likeCount", 0),
            "autor": sn.get("authorDisplayName", ""), "autor_id": (sn.get("authorChannelId") or {}).get("value", "")}


def comentarios(video_id, tok=None):
    _gastar("leer")
    tok = _token()
    r = requests.get("https://www.googleapis.com/youtube/v3/commentThreads",
                     params={"part": "snippet", "videoId": video_id, "order": "relevance", "maxResults": 50, "textFormat": "plainText"},
                     headers={"Authorization": "Bearer " + tok}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(r.text[:200])
    return [_c(it["snippet"]["topLevelComment"]) for it in r.json().get("items", [])]


def respuestas(comment_id, tok=None):
    _gastar("leer")
    tok = _token()
    r = requests.get("https://www.googleapis.com/youtube/v3/comments",
                     params={"part": "snippet", "parentId": comment_id, "maxResults": 50, "textFormat": "plainText"},
                     headers={"Authorization": "Bearer " + tok}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(r.text[:200])
    return [_c(it) for it in r.json().get("items", [])]


def responder(comment_id, texto, tok=None):
    _gastar("responder")
    tok = _token()
    r = requests.post("https://www.googleapis.com/youtube/v3/comments", params={"part": "snippet"},
                      headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"},
                      data=json.dumps({"snippet": {"parentId": comment_id, "textOriginal": texto}}), timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(r.text[:200])
    return r.json().get("id")
