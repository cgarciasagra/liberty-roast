"""
AUTORIZAR YOUTUBE SIN TERMINAL · renovar el permiso del canal desde el navegador.

Paso 1 (tarea "autorizar-youtube"): arma el link de Google con todos los permisos que usa el sistema y lo deja en
         datos/AUTORIZAR_YOUTUBE.md. (El "client id" que va en el link no es secreto: Google lo muestra en cualquier
         pantalla de permisos. El "client secret" NUNCA sale de los secrets de GitHub.)
Paso 2: el dueño abre el link, elige el canal y acepta. Google lo manda a la página "OAuth 2.0 Playground" con una
         dirección que empieza con https://developers.google.com/oauthplayground/?code=... Se copia esa dirección entera.
Paso 3 (tarea "autorizar-youtube-codigo", pegando la dirección en el campo de texto): se canjea por el permiso
         nuevo y se guarda CIFRADO en datos/youtube.token (la clave para descifrarlo sale del YT_CLIENT_SECRET, que solo
         existe en los secrets de GitHub). Desde ese momento youtube.py usa este permiso en vez del YT_REFRESH_TOKEN viejo.
"""
import os, re, sys, base64, hashlib, urllib.parse
import requests
from .comun import RAIZ, DATOS, log, iso

REDIR = os.environ.get("YT_REDIRECT", "https://developers.google.com/oauthplayground")   # la dirección permitida en la app de Google Cloud
PERMISOS = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly",
            "https://www.googleapis.com/auth/youtube.force-ssl", "https://www.googleapis.com/auth/yt-analytics.readonly"]
ARCHIVO = os.path.join(DATOS, "youtube.token")
INSTRUCCIONES = os.path.join(DATOS, "AUTORIZAR_YOUTUBE.md")


def _fernet():
    s = os.environ.get("YT_CLIENT_SECRET", "")
    if not s:
        raise RuntimeError("Falta el secret YT_CLIENT_SECRET en GitHub")
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("youtube-permiso:" + s).encode()).digest()))


def guardado():
    """El permiso renovado (descifrado), o None si todavía no se renovó."""
    try:
        if os.path.exists(ARCHIVO) and os.environ.get("YT_CLIENT_SECRET"):
            return _fernet().decrypt(open(ARCHIVO, "rb").read().strip()).decode()
    except Exception as e:
        log("No pude leer el permiso de YouTube guardado:", str(e)[:120])
    return None


def link():
    cid = os.environ.get("YT_CLIENT_ID", "")
    if not cid:
        raise RuntimeError("Falta el secret YT_CLIENT_ID en GitHub")
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": REDIR, "response_type": "code", "access_type": "offline", "prompt": "consent",
        "include_granted_scopes": "true", "scope": " ".join(PERMISOS)})
    os.makedirs(DATOS, exist_ok=True)
    open(INSTRUCCIONES, "w", encoding="utf-8").write(
        "# Renovar el permiso de YouTube\n\n"
        "1. Abrí este link y elegí la cuenta del canal: [AUTORIZAR](%s)\n"
        "2. Si aparece \"Google no verificó esta app\": Avanzado → Ir a… (es tu propia app). Marcá todos los permisos y Continuar.\n"
        "3. Te va a llevar a la página \"OAuth 2.0 Playground\". No toques nada ahí: copiá la dirección ENTERA de arriba (empieza con https://developers.google.com/oauthplayground/?code=).\n"
        "4. En GitHub → Actions → el flujo principal → Run workflow: tarea `autorizar-youtube-codigo` y pegá la dirección en el campo de texto.\n\n"
        "El link vence en unos minutos después de aceptar: hacé el paso 4 enseguida.\n\nGenerado: %s\n" % (url, iso()))
    log("Link de autorización listo en datos/AUTORIZAR_YOUTUBE.md")


def canjear(direccion):
    direccion = (direccion or "").strip()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(direccion).query) if "?" in direccion else {}
    codigo = (q.get("code") or [direccion if re.match(r"^4/[\w-]+$", direccion) else ""])[0]
    if not codigo:
        raise RuntimeError("En lo que pegaste no hay ningún código (tiene que ser la dirección que empieza con https://developers.google.com/oauthplayground/?code=)")
    r = requests.post("https://oauth2.googleapis.com/token", timeout=60, data={
        "code": codigo, "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "redirect_uri": REDIR, "grant_type": "authorization_code"}).json()
    if "refresh_token" not in r:
        raise RuntimeError("Google no dio el permiso (%s). Si pasaron más de unos minutos, repetí desde el paso 1."
                           % (r.get("error_description") or r.get("error") or str(r)[:150]))
    faltan = [p.rsplit("/", 1)[-1] for p in PERMISOS if p not in r.get("scope", "")]
    open(ARCHIVO, "wb").write(_fernet().encrypt(r["refresh_token"].encode()))
    if os.path.exists(INSTRUCCIONES):
        open(INSTRUCCIONES, "w", encoding="utf-8").write("# Permiso de YouTube renovado ✓\n\n%s\n" % iso())
    if faltan:
        log("⚠️ Permiso guardado, pero sin: %s (al aceptar hay que marcar todas las casillas)" % ", ".join(faltan))
    else:
        log("✅ Permiso de YouTube renovado con todos los permisos (subir, listas, comentarios y estadísticas)")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "codigo":
        canjear(os.environ.get("VL_OBJETIVO", ""))
    else:
        link()
