# -*- coding: utf-8 -*-
"""
Conexión con Meta (Instagram y Facebook) usando la API oficial y gratuita.
Las claves se leen de los "Secrets" de GitHub (variables de entorno), nunca del código:
  META_APP_SECRET   clave secreta de la app de Vara Libertaria
  META_USER_TOKEN   token largo (60 días) del Depurador de token
Con el token largo se obtiene un TOKEN DE PÁGINA que no vence; se guarda cifrado en datos/pagina.token
para que el sistema siga funcionando aunque el token largo caduque.
"""
import os, time, json, base64, hashlib, requests
from .comun import RAIZ, cfg, log

GRAPH = "https://graph.facebook.com"
RUPLOAD = "https://rupload.facebook.com"
TOKEN_FILE = os.path.join(RAIZ, "datos", "pagina.token")


class ErrorMeta(Exception):
    pass


def _v():
    return cfg()["meta"]["version"]


def _clave():
    s = os.environ.get("META_APP_SECRET", "")
    if not s:
        raise ErrorMeta("Falta el secret META_APP_SECRET en GitHub")
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("vara-libertaria:" + s).encode()).digest()))


HUELLA_FILE = os.path.join(RAIZ, "datos", "pagina.huella")


def _huella_usuario():
    u = os.environ.get("META_USER_TOKEN", "")
    return hashlib.sha256(u.encode()).hexdigest()[:16] if u else ""


def _guardar_token_pagina(tok):
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    with open(TOKEN_FILE, "wb") as f:
        f.write(_clave().encrypt(tok.encode()))
    h = _huella_usuario()
    if h:
        open(HUELLA_FILE, "w").write(h)


def _leer_token_pagina():
    if not os.path.exists(TOKEN_FILE):
        return None
    try:
        return _clave().decrypt(open(TOKEN_FILE, "rb").read()).decode()
    except Exception:
        return None


def llamar(metodo, ruta, token, params=None, data=None, json_body=None, intentos=3, base=None):
    url = ruta if ruta.startswith("http") else "%s/%s/%s" % (base or GRAPH, _v(), ruta.lstrip("/"))
    params = dict(params or {})
    params["access_token"] = token
    ultimo = None
    for i in range(intentos):
        try:
            r = requests.request(metodo, url, params=params, data=data, json=json_body, timeout=120)
            j = r.json() if r.content else {}
            if r.status_code < 400 and "error" not in j:
                return j
            err = j.get("error", {}) if isinstance(j, dict) else {}
            ultimo = "%s %s: %s (code %s/%s)" % (metodo, ruta.split("?")[0], err.get("message", r.text[:300]), err.get("code"), err.get("error_subcode"))
            # errores que no se arreglan reintentando
            if err.get("code") in (100, 190, 200, 10, 803) or r.status_code in (400, 401, 403):
                break
        except requests.RequestException as e:
            ultimo = str(e)
        time.sleep(3 * (i + 1))
    raise ErrorMeta(ultimo)


def token_pagina():
    """Devuelve un token de página válido. Usa el guardado; si no sirve, lo genera con el token largo."""
    c = cfg()["meta"]
    tok = _leer_token_pagina()
    h = _huella_usuario()
    if tok and h and (not os.path.exists(HUELLA_FILE) or open(HUELLA_FILE).read().strip() != h):
        log("Token largo de Meta nuevo: renuevo el token de página (así toma los permisos nuevos)")
        tok = None
    if tok:
        try:
            llamar("GET", "me", tok, {"fields": "id"}, intentos=1)
            return tok
        except ErrorMeta as e:
            log("El token de página guardado no sirve:", e)
    user = os.environ.get("META_USER_TOKEN", "")
    if not user:
        raise ErrorMeta("Falta el secret META_USER_TOKEN y no hay token de página guardado")
    # si el token es corto (1 hora), se cambia solo por uno largo: así no hace falta el "Depurador de token"
    sec = os.environ.get("META_APP_SECRET", "")
    if c.get("app_id") and sec:
        try:
            ex = llamar("GET", "oauth/access_token", user, {"grant_type": "fb_exchange_token", "client_id": c["app_id"],
                                                             "client_secret": sec, "fb_exchange_token": user}, intentos=1)
            if ex.get("access_token"):
                user = ex["access_token"]
                log("Token de Meta extendido automáticamente")
        except ErrorMeta as e:
            log("No pude extender el token (sigo con el que hay):", e)
    j = llamar("GET", c["pagina_id"], user, {"fields": "access_token,name"})
    tok = j.get("access_token")
    if not tok:
        raise ErrorMeta("Meta no devolvió el token de la página %s. ¿El token tiene pages_show_list?" % c["pagina_id"])
    _guardar_token_pagina(tok)
    log("Token de página nuevo guardado (no vence)")
    return tok


# ---------------------------------------------------------------------------
# PUBLICAR
# ---------------------------------------------------------------------------
def publicar_instagram(video, caption, token, trial=False, ia=False, thumb_ms=1500, url_publica=None, cover_url=None, estricto=False,
                       graduar=True):
    """graduar=False (13/12, gancho B): el reel de prueba NUNCA pasa solo a tus seguidores ni a tu perfil (si rinde bien,
    Instagram lo "gradúa" y quedarían dos videos casi iguales en tu muro).
    estricto (13/12, prueba de dos ganchos): si Instagram no acepta el reel de prueba, NO se publica como reel normal
    (sería un segundo reel casi igual en el perfil): se avisa con un error y listo."""
    from .comun import limitar_hashtags
    caption = limitar_hashtags(caption)   # Instagram: máximo 5 hashtags
    c = cfg()["meta"]
    ig = c["instagram_id"]
    size = os.path.getsize(video)
    params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
              "share_to_feed": "true", "thumb_offset": str(int(thumb_ms))}
    if ia:
        params["is_ai_generated"] = "true"
    if cover_url:   # portada diseñada (la misma lógica que las miniaturas de YouTube) en vez de un cuadro suelto del video
        params["cover_url"] = cover_url
        params.pop("thumb_offset", None)
    if trial:
        params["trial_params"] = json.dumps({"graduation_strategy": "SS_PERFORMANCE" if graduar else "MANUAL"})
    try:
        cont = llamar("POST", "%s/media" % ig, token, params)
    except ErrorMeta as e:
        if "cover_url" in params and "cover" in str(e).lower():
            log("Instagram no aceptó la portada, sigo con un cuadro del video:", e)
            params.pop("cover_url", None); params["thumb_offset"] = str(int(thumb_ms))
            cont = llamar("POST", "%s/media" % ig, token, params)
        elif trial and estricto and "is_ai_generated" not in str(e):
            raise ErrorMeta("Instagram no aceptó el reel de prueba: %s" % str(e)[:200])
        elif trial or ia:
            log("Instagram rechazó una opción (trial/IA), reintento sin ella:", e)
            params.pop("trial_params", None)
            if "is_ai_generated" in str(e):
                params.pop("is_ai_generated", None)
            cont = llamar("POST", "%s/media" % ig, token, params)
            trial = False
        else:
            raise
    cid = cont["id"]
    uri = cont.get("uri") or "%s/ig-api-upload/%s/%s" % (RUPLOAD, _v(), cid)
    with open(video, "rb") as f:
        r = requests.post(uri, data=f, timeout=600, headers={"Authorization": "OAuth " + token, "offset": "0", "file_size": str(size)})
    if r.status_code >= 400:
        if not url_publica:
            raise ErrorMeta("Subida a Instagram falló: %s" % r.text[:300])
        # plan B: que Instagram baje el video él mismo desde la copia pública en GitHub
        log("La subida directa a Instagram falló (%s); pruebo con el enlace público del video" % r.text[:150])
        p2 = {k: v for k, v in params.items() if k != "upload_type"}
        p2["video_url"] = url_publica
        cid = llamar("POST", "%s/media" % ig, token, p2)["id"]
    # esperar a que Instagram procese el video
    for _ in range(60):
        st = llamar("GET", cid, token, {"fields": "status_code,status"})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise ErrorMeta("Instagram no pudo procesar el video: %s" % st.get("status"))
        time.sleep(10)
    else:
        raise ErrorMeta("Instagram tardó demasiado en procesar el video")
    pub = llamar("POST", "%s/media_publish" % ig, token, {"creation_id": cid})
    mid = pub["id"]
    # ya está publicado: si falla pedir el enlace no hay que tirar error (se reintentaría y saldría DUPLICADO)
    try:
        info = llamar("GET", mid, token, {"fields": "permalink,media_product_type"}, intentos=2)
    except ErrorMeta as e:
        log("Publicado en Instagram, pero no obtuve el enlace:", e); info = {}
    return {"id": mid, "permalink": info.get("permalink"), "trial": trial}


def publicar_facebook(video, descripcion, token):
    c = cfg()["meta"]
    pid = c["pagina_id"]
    size = os.path.getsize(video)
    ini = llamar("POST", "%s/video_reels" % pid, token, {"upload_phase": "start"})
    vid = ini["video_id"]
    url = ini.get("upload_url") or "%s/video-upload/%s/%s" % (RUPLOAD, _v(), vid)
    with open(video, "rb") as f:
        r = requests.post(url, data=f, timeout=600, headers={"Authorization": "OAuth " + token, "offset": "0", "file_size": str(size)})
    if r.status_code >= 400:
        raise ErrorMeta("Subida a Facebook falló: %s" % r.text[:300])
    fin = llamar("POST", "%s/video_reels" % pid, token, {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED", "description": descripcion})
    post = (fin or {}).get("post_id")
    if post and "_" not in str(post):
        post = "%s_%s" % (pid, post)      # Facebook solo acepta el posteo como PÁGINA_POSTEO (el número solo da error #12)
    return {"id": vid, "post_id": post}


def subir_reel_borrador(video, descripcion, token):
    """13/12 (prueba de ganchos en Facebook): sube el reel a la página SIN publicarlo (borrador) y devuelve su id."""
    pid = cfg()["meta"]["pagina_id"]
    size = os.path.getsize(video)
    ini = llamar("POST", "%s/video_reels" % pid, token, {"upload_phase": "start"})
    vid = ini["video_id"]
    url = ini.get("upload_url") or "%s/video-upload/%s/%s" % (RUPLOAD, _v(), vid)
    with open(video, "rb") as f:
        r = requests.post(url, data=f, timeout=600, headers={"Authorization": "OAuth " + token, "offset": "0", "file_size": str(size)})
    if r.status_code >= 400:
        raise ErrorMeta("Subida a Facebook falló: %s" % r.text[:300])
    llamar("POST", "%s/video_reels" % pid, token, {"upload_phase": "finish", "video_id": vid, "video_state": "DRAFT", "description": descripcion})
    return vid


def crear_prueba_ab(control_id, otros, token, nombre, minutos=30):
    """La prueba A/B oficial de Facebook: muestra cada versión a una parte del público y publica sola la ganadora.
    Optimiza por tiempo visto (lo que mide un gancho). Devuelve el id de la prueba."""
    pid = cfg()["meta"]["pagina_id"]
    j = llamar("POST", "%s/ab_tests" % pid, token, {"name": nombre[:90], "description": "Prueba de ganchos (fx/ganchos.py)",
                                                    "optimization_goal": "AVG_TIME_WATCHED", "control_video_id": str(control_id),
                                                    "experiment_video_ids": json.dumps([str(x) for x in otros]),
                                                    "duration": str(max(1800, int(minutos * 60)))})
    return j["id"]


def leer_prueba_ab(prueba_id, token):
    return llamar("GET", str(prueba_id), token, {"fields": "name,publish_status,control_video_id,experiment_video_ids,test_insights"}, intentos=1)


def fb_alternativas(video_id, token, descripcion="", ya=()):
    """Otros identificadores del MISMO reel de Facebook. Pasó el 09/12: el reel más visto (3 mil reacciones, 112 comentarios)
    no dejaba leer sus comentarios por el id del video ('does not exist'). Se prueba el id del posteo y se busca el reel
    en la lista de reels de la página (por id o por el comienzo del texto)."""
    pid = cfg()["meta"]["pagina_id"]
    out = ["%s_%s" % (pid, video_id)]
    try:
        j = llamar("GET", "%s/video_reels" % pid, token, {"fields": "id,post_id,description", "limit": 50}, intentos=1)
        ini = (descripcion or "").strip()[:60]
        for x in j.get("data", []):
            if x.get("id") == video_id or (ini and (x.get("description") or "").strip()[:60] == ini):
                out += [y for y in (x.get("post_id"), x.get("id"), x.get("post_id") and "%s_%s" % (pid, x["post_id"])) if y]
    except ErrorMeta:
        pass
    vistos, res = set(ya) | {video_id}, []
    for y in out:
        if y and y not in vistos:
            vistos.add(y); res.append(y)
    return res


def portada_facebook(video_id, jpg, token):
    """Pone la portada diseñada en un reel de Facebook (si falla, queda la que eligió Facebook)."""
    with open(jpg, "rb") as f:
        r = requests.post("%s/%s/%s/thumbnails" % (GRAPH, _v(), video_id), params={"access_token": token, "is_preferred": "true"},
                          files={"source": ("portada.jpg", f, "image/jpeg")}, timeout=120)
    if r.status_code >= 400:
        raise ErrorMeta("Portada de Facebook: %s" % r.text[:200])


# ---------------------------------------------------------------------------
# MÉTRICAS Y COMENTARIOS
# ---------------------------------------------------------------------------
METRICAS = ["reach", "views", "saved", "shares", "comments", "likes", "total_interactions", "ig_reels_avg_watch_time", "reels_skip_rate"]


def metricas(media_id, token):
    out = {}
    try:
        j = llamar("GET", "%s/insights" % media_id, token, {"metric": ",".join(METRICAS)}, intentos=1)
        for d in j.get("data", []):
            v = d.get("values", [{}])[0].get("value") if d.get("values") else d.get("total_value", {}).get("value")
            out[d["name"]] = v
    except ErrorMeta:
        # alguna métrica no existe en esta versión: se piden de a una
        for m in METRICAS:
            try:
                j = llamar("GET", "%s/insights" % media_id, token, {"metric": m}, intentos=1)
                d = j.get("data", [{}])[0]
                out[m] = d.get("values", [{}])[0].get("value") if d.get("values") else d.get("total_value", {}).get("value")
            except ErrorMeta:
                pass
    return out


def metricas_facebook(video_id, token):
    """Métricas del reel en la página de Facebook: reproducciones, alcance, tiempo visto, reacciones, comentarios y compartidos."""
    out = {}
    try:
        j = llamar("GET", "%s/video_insights" % video_id, token, {}, intentos=1)
        for d in j.get("data", []):
            v = (d.get("values") or [{}])[0].get("value")
            out[d.get("name")] = v
    except ErrorMeta as e:
        out["_error"] = str(e)[:200]
    try:
        j = llamar("GET", str(video_id), token, {"fields": "likes.summary(true).limit(0),comments.summary(true).limit(0)"}, intentos=1)
        out["_likes"] = ((j.get("likes") or {}).get("summary") or {}).get("total_count")
        out["_comments"] = ((j.get("comments") or {}).get("summary") or {}).get("total_count")
    except ErrorMeta:
        pass
    def num(*ks):
        for k in ks:
            v = out.get(k)
            if isinstance(v, (int, float)):
                return v
        return 0
    soc = out.get("post_video_social_actions") or {}
    soc = soc if isinstance(soc, dict) else {}
    reac = out.get("post_video_likes_by_reaction_type") or {}
    reac_total = sum(v for v in reac.values() if isinstance(v, (int, float))) if isinstance(reac, dict) else 0
    likes = reac_total or num("_likes")
    comentarios = soc.get("COMMENT") or soc.get("comment") or num("_comments")
    compartidos = soc.get("SHARE") or soc.get("share") or 0
    return {"views": num("blue_reels_play_count", "fb_reels_total_plays", "total_video_views"),
            "reach": num("post_impressions_unique", "total_video_impressions_unique"),
            "likes": likes, "comments": comentarios or 0, "shares": compartidos, "saved": 0,
            "avg_ms": num("post_video_avg_time_watched", "total_video_avg_time_watched"),
            "_error": out.get("_error")}


def comentarios(media_id, token):
    j = llamar("GET", "%s/comments" % media_id, token, {"fields": "id,text,username,timestamp", "limit": 100})
    return j.get("data", [])




def limite_publicacion(token):
    c = cfg()["meta"]
    return llamar("GET", "%s/content_publishing_limit" % c["instagram_id"], token, {"fields": "quota_usage,config"}, intentos=1)


# ---------------------------------------------------------------------------
# RESPUESTAS A COMENTARIOS (Instagram y Facebook)
# permisos: instagram_manage_comments · pages_read_user_content · pages_manage_engagement
# ---------------------------------------------------------------------------
CAMPOS_IG_COMENT = "id,text,username,timestamp,like_count"


def ig_comentarios(media_id, token, faltantes=None):
    """Comentarios de un reel/foto de Instagram. La API de Meta a veces OMITE comentarios en /comments (pasó el 09/12:
    un comentario visible en Instagram nunca llegó y quedó sin respuesta 12 h). Por eso se lee por dos caminos
    (/comments y el campo 'comments' del propio medio), se juntan, y si el total de Instagram sigue siendo mayor
    a lo que se pudo leer, se anota en 'faltantes' para avisar."""
    vistos, out = set(), []

    def _sumar(lista):
        for x in lista or []:
            if x.get("id") and x["id"] not in vistos:
                vistos.add(x["id"])
                out.append({"id": x["id"], "texto": x.get("text", ""), "autor": x.get("username", ""), "likes": x.get("like_count", 0),
                            "respuestas": int((x.get("replies") or {}).get("summary", {}).get("total_count", 0) or len((x.get("replies") or {}).get("data", [])))})
    j = llamar("GET", "%s/comments" % media_id, token, {"fields": CAMPOS_IG_COMENT + ",replies{id}", "limit": 100}, intentos=1)
    _sumar(j.get("data"))
    total = None
    try:
        m = llamar("GET", media_id, token, {"fields": "comments_count,comments.limit(100){%s,replies{id}}" % CAMPOS_IG_COMENT}, intentos=1)
        _sumar((m.get("comments") or {}).get("data"))
        total = m.get("comments_count")
    except ErrorMeta:
        pass
    if faltantes is not None and total is not None:
        leidos = len(out) + sum(len_r for len_r in (x["respuestas"] for x in out))
        if total > leidos:
            faltantes.append((media_id, total - leidos, total, len(out), leidos - len(out)))
    return out


def ig_respuestas(comment_id, token):
    j = llamar("GET", "%s/replies" % comment_id, token, {"fields": "id,text,username,timestamp", "limit": 50}, intentos=1)
    return [{"id": x["id"], "texto": x.get("text", ""), "autor": x.get("username", "")} for x in j.get("data", [])]


def ig_responder(comment_id, texto, token):
    return llamar("POST", "%s/replies" % comment_id, token, {"message": texto}, intentos=1)


def fb_comentarios(video_id, token):
    j = llamar("GET", "%s/comments" % video_id, token, {"fields": "id,message,from{id,name},like_count", "filter": "toplevel", "limit": 100}, intentos=1)
    return [{"id": x["id"], "texto": x.get("message", ""), "autor": (x.get("from") or {}).get("name", ""),
             "autor_id": (x.get("from") or {}).get("id", ""), "likes": x.get("like_count", 0)} for x in j.get("data", [])]


def fb_respuestas(comment_id, token):
    j = llamar("GET", "%s/comments" % comment_id, token, {"fields": "id,message,from{id,name}", "limit": 50}, intentos=1)
    return [{"id": x["id"], "texto": x.get("message", ""), "autor": (x.get("from") or {}).get("name", ""),
             "autor_id": (x.get("from") or {}).get("id", "")} for x in j.get("data", [])]


def fb_responder(comment_id, texto, token):
    return llamar("POST", "%s/comments" % comment_id, token, {"message": texto}, intentos=1)


# ---------------------------------------------------------------------------
# PLACAS (imágenes)
# ---------------------------------------------------------------------------
def _subir_foto_fb(imagen, token, texto="", publicada=True):
    c = cfg()["meta"]
    url = "%s/%s/%s/photos" % (GRAPH, _v(), c["pagina_id"])
    data = {"access_token": token, "published": "true" if publicada else "false"}
    if texto:
        data["message"] = texto
    with open(imagen, "rb") as f:
        r = requests.post(url, data=data, files={"source": (os.path.basename(imagen), f, "image/png")}, timeout=180)
    j = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in j:
        raise ErrorMeta("Facebook no aceptó la imagen: %s" % (j.get("error", {}).get("message") or r.text[:300]))
    return j["id"]


def publicar_foto_facebook(imagen, texto, token):
    return {"id": _subir_foto_fb(imagen, token, texto, True)}


def publicar_foto_instagram(imagen, caption, token, ia=False):
    from .comun import limitar_hashtags
    caption = limitar_hashtags(caption)   # Instagram: máximo 5 hashtags
    """Instagram necesita la imagen en una dirección pública: se sube primero a Facebook como foto oculta
    (no aparece en la página) y se usa esa dirección."""
    c = cfg()["meta"]
    oculta = _subir_foto_fb(imagen, token, publicada=False)
    imgs = llamar("GET", oculta, token, {"fields": "images"}).get("images") or []
    if not imgs:
        raise ErrorMeta("No obtuve la dirección de la imagen")
    url = max(imgs, key=lambda x: x.get("width", 0))["source"]
    params = {"image_url": url, "caption": caption}
    if ia:
        params["is_ai_generated"] = "true"
    try:
        cont = llamar("POST", "%s/media" % c["instagram_id"], token, params)
    except ErrorMeta as e:
        if "is_ai_generated" in str(e):
            params.pop("is_ai_generated"); cont = llamar("POST", "%s/media" % c["instagram_id"], token, params)
        else:
            raise
    for _ in range(20):
        st = llamar("GET", cont["id"], token, {"fields": "status_code"})
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise ErrorMeta("Instagram no pudo procesar la imagen")
        time.sleep(3)
    pub = llamar("POST", "%s/media_publish" % c["instagram_id"], token, {"creation_id": cont["id"]})
    try:
        llamar("DELETE", oculta, token, intentos=1)
    except ErrorMeta:
        pass
    info = llamar("GET", pub["id"], token, {"fields": "permalink"})
    return {"id": pub["id"], "permalink": info.get("permalink")}


def interacciones_basicas(media_id, token):
    """Comentarios y me gusta de una publicación de Instagram (sirve para fotos y reels)."""
    j = llamar("GET", media_id, token, {"fields": "comments_count,like_count"}, intentos=1)
    return {"comments": j.get("comments_count", 0), "likes": j.get("like_count", 0)}


# ---------------------------------------------------------------------------
# VIDEO LARGO (horizontal) en la página de Facebook: subida por partes, con título, descripción y miniatura
# ---------------------------------------------------------------------------
def publicar_video_largo(video, titulo, descripcion, token, miniatura=None, publicar_a=None):
    pid = cfg()["meta"]["pagina_id"]
    url = "https://graph-video.facebook.com/%s/%s/videos" % (_v(), pid)
    size = os.path.getsize(video)

    def post(data, files=None):
        for i in range(4):
            try:
                r = requests.post(url, data=dict(data, access_token=token), files=files, timeout=900)
                j = r.json() if r.content else {}
                if r.status_code < 400 and "error" not in j:
                    return j
                ult = (j.get("error") or {}).get("message", r.text[:300])
                if r.status_code in (400, 401, 403):
                    break
            except requests.RequestException as e:
                ult = str(e)
            time.sleep(5 * (i + 1))
        raise ErrorMeta("Facebook (video largo): %s" % ult)

    ini = post({"upload_phase": "start", "file_size": str(size)})
    ses, vid = ini["upload_session_id"], ini["video_id"]
    a, z = int(ini["start_offset"]), int(ini["end_offset"])
    with open(video, "rb") as f:
        while a < z:
            f.seek(a)
            parte = f.read(z - a)
            j = post({"upload_phase": "transfer", "upload_session_id": ses, "start_offset": str(a)},
                     files={"video_file_chunk": ("parte.mp4", parte, "application/octet-stream")})
            a, z = int(j["start_offset"]), int(j["end_offset"])
    fin = {"upload_phase": "finish", "upload_session_id": ses, "title": titulo[:250], "description": descripcion[:5000], "published": "true"}
    if publicar_a is not None:   # programado (Facebook acepta entre 10 minutos y 75 días)
        fin.update(published="false", scheduled_publish_time=str(int(publicar_a.timestamp())))
    post(fin)
    if miniatura and os.path.exists(miniatura):
        try:
            with open(miniatura, "rb") as f:
                r = requests.post("%s/%s/%s/thumbnails" % (GRAPH, _v(), vid), data={"access_token": token, "is_preferred": "true"},
                                  files={"source": ("mini.jpg", f, "image/jpeg")}, timeout=120)
            if r.status_code >= 400:
                log("Facebook no aceptó la miniatura:", r.text[:200])
        except Exception as e:
            log("Miniatura de Facebook:", str(e)[:150])
    return {"id": vid}
