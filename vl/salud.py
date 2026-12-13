"""
SALUD DE LAS CUENTAS · revisa todos los días, con llamadas reales, que cada API siga andando y que nada esté por vencer
=====================================================================================================================
12/12 (dueño): "quiero que todas las APIs funcionen sin riesgo de cancelación; quedarme tranquilo de que todo fluye".
Antes un permiso vencido se descubría recién cuando fallaba una publicación. Ahora, cada mañana (tarea "medir"):

  · Meta (Instagram y Facebook): el token de la página sigue siendo válido y cuándo vence el ACCESO A LOS DATOS
    (Meta lo corta a los 90 días si la app no se renueva). Avisa con 20 días de anticipación.
  · YouTube: el permiso del canal se renueva bien, y cuánto del cupo diario de la API se gastó ayer.
  · Gemini: cada clave (producción y estudio) responde; una clave rechazada se avisa (el cupo agotado no: se repone solo).
  · Cloudflare (imágenes) y Groq: el token sigue activo.
  · GitHub: el tamaño del repositorio (GitHub pide no pasar de 1 GB; arriba de eso puede pedir que se reduzca).

Si algo falla o está por vencer, abre UN aviso en GitHub (te llega por mail) con qué pasó y cómo se arregla.
No gasta cupo de IA: solo pide la lista de modelos. Uso: python -m vl.salud
"""
import os, time, datetime, requests
from .comun import cfg, log, ahora

AVISO_DIAS_META = 20
REPO_AVISO_MB = 900


def _meta(c):
    from . import meta
    app, sec = c["meta"].get("app_id"), os.environ.get("META_APP_SECRET", "")
    tok = meta.token_pagina()                                   # si no sirve, intenta regenerarlo con el token largo
    meta.llamar("GET", "me", tok, {"fields": "id"}, intentos=2)
    if not (app and sec):
        return "token de página válido (sin APP_SECRET no puedo ver los vencimientos)", None
    d = meta.llamar("GET", "debug_token", "%s|%s" % (app, sec), {"input_token": tok}, intentos=2).get("data") or {}
    if not d.get("is_valid", True):
        return None, "Meta dice que el token de la página ya no es válido"
    partes, problema = [], None
    for campo, nombre in (("expires_at", "el token"), ("data_access_expires_at", "el acceso a los datos")):
        t = int(d.get(campo) or 0)
        if not t:
            partes.append("%s no vence" % nombre); continue
        dias = (t - time.time()) / 86400
        partes.append("%s vence en %d días" % (nombre, dias))
        if dias < AVISO_DIAS_META:
            problema = ("En Meta, %s vence en %d días (%s). Para renovarlo: entrá a developers.facebook.com → tu app → "
                        "Herramientas → Explorador de la API Graph, generá un token nuevo con los mismos permisos, pasalo por "
                        "el Depurador de token (\"Ampliar token de acceso\") y pegalo en el secret META_USER_TOKEN de GitHub. "
                        "El sistema arma solo el token de página nuevo." % (nombre, dias,
                        datetime.datetime.fromtimestamp(t).strftime("%d/%m/%Y")))
    return " · ".join(partes), problema


def _youtube(c):
    from . import youtube
    if not youtube.activo():
        return "no está activo", None
    youtube._token()
    return "permiso del canal OK · cupo de la API gastado hoy: %d de %d" % (youtube.gastado(), youtube.CUPO_DIA), None


def _gemini(c):
    nombres = [n for n in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3", "GEMINI_API_KEY_ESTUDIO",
                           "GEMINI_API_KEY_ESTUDIO_2", "GEMINI_API_KEY_ESTUDIO_3") if os.environ.get(n)]
    malas, ok = [], 0
    for n in nombres:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": os.environ[n], "pageSize": 1},
                         timeout=30)
        if r.status_code in (400, 401, 403):
            malas.append("%s (%s)" % (n, r.json().get("error", {}).get("message", r.text)[:120]))
        else:
            ok += 1                                             # 429 = cupo del día agotado: se repone solo
    if malas:
        return None, ("Google rechazó estas claves de Gemini: %s. Creá una clave nueva en aistudio.google.com/apikey "
                      "y pegala en el secret de GitHub con ese mismo nombre." % "; ".join(malas))
    return "%d claves responden" % ok, None


def _cloudflare(c):
    cuenta, tok = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not (cuenta and tok):
        return "sin configurar", None
    r = requests.get("https://api.cloudflare.com/client/v4/user/tokens/verify", headers={"Authorization": "Bearer " + tok}, timeout=30)
    if r.status_code >= 400 or not r.json().get("success") or (r.json().get("result") or {}).get("status") != "active":
        return None, ("El token de Cloudflare (imágenes hiperrealistas) no está activo: %s. Creá uno nuevo en "
                      "dash.cloudflare.com → My Profile → API Tokens (permiso Workers AI) y pegalo en CLOUDFLARE_API_TOKEN." % r.text[:150])
    exp = (r.json().get("result") or {}).get("expires_on")
    return "token activo" + (" (vence %s)" % exp[:10] if exp else ", no vence"), None


def _groq(c):
    k = os.environ.get("GROQ_API_KEY")
    if not k:
        return "sin configurar", None
    r = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization": "Bearer " + k}, timeout=30)
    if r.status_code in (401, 403):
        return None, "Groq rechazó la clave GROQ_API_KEY: creá una nueva en console.groq.com/keys y pegala en GitHub."
    return "clave OK", None


def _github(c):
    from . import github
    if not github.activo():
        return "sin token", None
    mb = github._req("GET", "/repos/%s" % github.repo()).get("size", 0) / 1024
    if mb > REPO_AVISO_MB:
        return None, ("El repositorio ya pesa %.0f MB (GitHub pide no pasar de 1 GB). Hay que sacar del historial los "
                      "videos y audios de clips viejos." % mb)
    return "repositorio de %.0f MB" % mb, None


CHEQUEOS = (("Meta (Instagram y Facebook)", _meta), ("YouTube", _youtube), ("Gemini", _gemini),
            ("Cloudflare", _cloudflare), ("Groq", _groq), ("GitHub", _github))


def revisar():
    c = cfg()
    informe, problemas = [], []
    for nombre, f in CHEQUEOS:
        try:
            bien, mal = f(c)
        except Exception as e:
            bien, mal = None, "no respondió: %s" % str(e)[:200]
        if mal:
            problemas.append((nombre, mal))
            informe.append("❌ %s: %s" % (nombre, mal))
        else:
            informe.append("✅ %s: %s" % (nombre, bien))
    for l in informe:
        log("Salud ·", l)
    if problemas:
        from . import github
        github.avisar_o_sumar("⚠️ Una cuenta necesita atención",
                              "Revisión automática del %s:\n\n%s\n\nEl resto:\n\n%s" % (
                                  ahora().strftime("%d/%m %H:%M"),
                                  "\n".join("- **%s**: %s" % p for p in problemas), "\n".join("- " + l for l in informe)))
    return not problemas


if __name__ == "__main__":
    revisar()
