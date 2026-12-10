# -*- coding: utf-8 -*-
"""
GASTO · freno propio de presupuesto para la IA paga de Google
=============================================================
El presupuesto de Google Cloud AVISA cuando te pasás, pero no corta solo. Este módulo sí corta:
- Se engancha a TODAS las llamadas a Gemini del sistema (las nuevas y las viejas: guiones, voz, radio, comentarios),
  lee cuántos tokens usó cada una (Google lo informa en cada respuesta) y calcula lo que costó.
- Lleva la cuenta del mes en datos/gasto/AAAA-MM/ (un archivo por corrida, así varias tareas a la vez no se pisan).
- Si el mes llega al tope (variable VL_TOPE_USD de GitHub, por canal), las llamadas pagas siguientes reciben
  "sin cupo" y el sistema reacciona como siempre: usa Whisper gratis, se saltea el turno o espera al mes siguiente.
  Al 80 % abre un aviso en GitHub.
- En modo pago se usa UNA sola clave de producción (GEMINI_API_KEY). Las claves extra (_2, _3) quedan bloqueadas:
  rotar claves gratis de varias cuentas es lo que Google puede considerar evadir sus límites.
- Las claves del ESTUDIO (proyecto gratis aparte) no se cuentan ni se frenan acá: tienen su propio techo diario.

Precios por millón de tokens (USD): por defecto los de 2027, que son los más caros, así la cuenta nunca se queda corta.
Se pueden cambiar en config.json → fx → precios.

Uso:  python -m fx.gasto      (muestra el gasto del mes)
"""
import os, re, json, glob, time, threading, datetime

_lock = threading.Lock()
_corrida = {"usd": 0.0, "llamadas": 0, "por_modelo": {}}
_activo = False
_avisado = False

# Precios oficiales (ai.google.dev/gemini-api/docs/pricing, diciembre 2026), USD por millón de tokens:
# (entrada texto/imagen/video, entrada audio, salida incluido "thinking"). Se busca del más específico al más general;
# lo que no se reconoce se cuenta al precio más caro de su familia, así la cuenta nunca se queda corta.
PRECIOS = [
    ("2.5-flash-preview-tts", (0.50, 0.50, 10.00)), ("2.5-flash-tts", (0.50, 0.50, 10.00)), ("tts", (1.00, 1.00, 20.00)),
    ("2.5-flash-lite", (0.10, 0.30, 0.40)), ("3.1-flash-lite", (0.25, 0.50, 1.50)), ("lite", (0.25, 0.50, 1.50)),
    ("2.5-flash", (0.30, 1.00, 2.50)), ("3-flash-preview", (0.50, 1.00, 3.00)),
    ("pro", (4.00, 4.00, 18.00)), ("flash", (2.70, 2.70, 13.50)),
]

# MODO ECONÓMICO (solo con VL_TOPE_USD): los modelos caros se cambian por su equivalente barato. La calidad para
# guiones de 40 segundos y voz en off es muy parecida; el costo baja entre 5 y 10 veces. Se puede ajustar o apagar en
# config.json → fx → economia ({"activo": false} lo apaga; "mapa" cambia los reemplazos).
ECONOMICO = {
    "tts": "gemini-2.5-flash-preview-tts",
    "lite": "gemini-2.5-flash-lite",
    "flash": "gemini-2.5-flash",
}


def _raiz():
    from vl.comun import RAIZ
    return RAIZ


def _carpeta(mes=None):
    from vl.comun import DATOS, ahora
    return os.path.join(DATOS, "gasto", mes or ahora().strftime("%Y-%m"))


def tope():
    """Tope mensual en USD de ESTE canal: variable VL_TOPE_USD o, si no está, el archivo presupuesto.json del repositorio
    ({"tope_usd": 10}). Lo leen todos los procesos (reels, radio, podcasts, episodio largo, tomas, comentarios)."""
    try:
        v = float(os.environ.get("VL_TOPE_USD") or 0)
        if v > 0:
            return v
        ruta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "presupuesto.json")
        return float(json.load(open(ruta, encoding="utf-8")).get("tope_usd") or 0)
    except Exception:
        return 0.0


def modo_pago():
    return tope() > 0


def _estudio():
    return {(os.environ.get(n) or "").strip() for n in ("GEMINI_API_KEY_ESTUDIO", "GEMINI_API_KEY_ESTUDIO_2", "GEMINI_API_KEY_ESTUDIO_3")} - {""}


def _precios(modelo):
    try:
        from vl.comun import cfg
        extra = ((cfg().get("fx") or {}).get("precios") or {})
    except Exception:
        extra = {}
    m = (modelo or "").lower()
    for clave, precio in PRECIOS:
        if clave in m:
            return tuple(extra.get(clave) or precio)
    return tuple(extra.get("flash") or dict(PRECIOS)["flash"])


def _economia():
    try:
        from vl.comun import cfg
        return (cfg().get("fx") or {}).get("economia") or {}
    except Exception:
        return {}


VOZ_FIJA = {"modelo": "gemini-3.8-flash-tts"}


def reemplazo(modelo):
    """Modelo barato equivalente (o None si ya es barato o el modo económico está apagado)."""
    e = _economia()
    if not modo_pago() or e.get("activo") is False:
        return None
    m = (modelo or "").lower()
    # la voz aprobada por el dueño (10/12: Fenrir con gemini-3.8-flash-tts) NO se cambia por una más barata:
    # otro modelo de voz suena a otra persona. Para abaratar la voz hay que decidirlo a mano en presupuesto.json.
    fija = (VOZ_FIJA.get("modelo") or "").lower()
    if fija and m == fija and not e.get("abaratar_voz"):
        return None
    mapa = dict(ECONOMICO, **(e.get("mapa") or {}))
    if m in mapa:                       # reemplazo explícito por nombre
        return mapa[m] if mapa[m] != m else None
    fam = "tts" if "tts" in m else ("lite" if "lite" in m else ("flash" if "flash" in m else None))
    if not fam or "pro" in m:
        return None
    nuevo = mapa[fam]
    return None if nuevo == m or m.startswith(nuevo) else nuevo


def costo(modelo, uso):
    """USD de una llamada a partir de usageMetadata."""
    if not isinstance(uso, dict):
        return 0.0
    p_in, p_audio, p_out = _precios(modelo)
    entrada = float(uso.get("promptTokenCount") or 0)
    audio = 0.0
    for d in uso.get("promptTokensDetails") or []:
        if str(d.get("modality", "")).upper() == "AUDIO":
            audio += float(d.get("tokenCount") or 0)
    salida = float(uso.get("candidatesTokenCount") or 0) + float(uso.get("thoughtsTokenCount") or 0)
    return ((entrada - audio) * p_in + audio * p_audio + salida * p_out) / 1e6


def del_mes(mes=None):
    tot = 0.0
    for f in glob.glob(os.path.join(_carpeta(mes), "*.json")):
        try:
            tot += float(json.load(open(f, encoding="utf-8")).get("usd") or 0)
        except Exception:
            pass
    return round(tot, 4)


def _guardar():
    from vl.comun import ahora
    os.makedirs(_carpeta(), exist_ok=True)
    nombre = "%s-%s-%d.json" % (os.environ.get("GITHUB_WORKFLOW", "local").replace(" ", "_")[:30],
                                os.environ.get("GITHUB_RUN_ID", "0"), os.getpid())
    json.dump(dict(_corrida, actualizado=ahora().isoformat()[:19]), open(os.path.join(_carpeta(), re.sub(r"[^\w.-]", "_", nombre)), "w"),
              ensure_ascii=False)


def _avisar(gastado, limite):
    global _avisado
    if _avisado:
        return
    _avisado = True
    try:
        from vl import github
        github.avisar_o_sumar("💲 Gasto de IA al %d%% del tope" % (100 * gastado / limite),
                              "Este mes se gastaron **USD %.2f** de un tope de **USD %.2f** en la IA de Google.\n\n"
                              "Al llegar al tope, el sistema deja de usar la IA paga hasta el mes que viene: la radio sigue con Whisper "
                              "gratis y los turnos que no se puedan hacer se saltean. Para cambiar el tope: editá el archivo "
                              "presupuesto.json del repositorio." % (gastado, limite))
    except Exception:
        pass


class _Falsa:
    """Respuesta 'sin cupo' que el resto del sistema ya sabe manejar."""
    status_code = 429
    ok = False
    text = '{"error": {"code": 429, "message": "tope de gasto mensual alcanzado (VL_TOPE_USD)", "status": "RESOURCE_EXHAUSTED"}}'
    content = text.encode()
    headers = {}
    reason = "Too Many Requests"
    url = ""

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        import requests
        raise requests.HTTPError("429 tope de gasto mensual alcanzado", response=self)


def _clave_de(kwargs, url):
    h = kwargs.get("headers") or {}
    k = h.get("x-goog-api-key") or h.get("X-Goog-Api-Key")
    if not k:
        m = re.search(r"[?&]key=([^&]+)", url or "")
        k = m.group(1) if m else (kwargs.get("params") or {}).get("key", "")
    return (k or "").strip()


def instalar():
    """Engancha requests una sola vez por proceso (lo llama vl/__init__.py y fx/__init__.py)."""
    global _activo
    if _activo:
        return
    _activo = True
    try:
        import requests
    except Exception:
        return
    original = requests.sessions.Session.request

    def request(self, method, url, *a, **kw):
        if "generativelanguage.googleapis.com" not in str(url):
            return original(self, method, url, *a, **kw)
        clave = _clave_de(kw, str(url))
        if clave and clave in _estudio():
            return original(self, method, url, *a, **kw)            # proyecto gratis del estudio: no se cuenta
        if modo_pago():
            principal = (os.environ.get("GEMINI_API_KEY") or "").strip()
            if clave and principal and clave != principal:
                return _Falsa()                                     # en modo pago, sin rotar claves de otras cuentas
            limite = tope()
            gastado = del_mes()
            if gastado >= limite:
                return _Falsa()
            if gastado >= 0.8 * limite:
                _avisar(gastado, limite)
        m0 = re.search(r"models/([^:]+):", str(url))
        nuevo = reemplazo(m0.group(1)) if m0 else None
        if nuevo:
            url2 = str(url).replace("models/%s:" % m0.group(1), "models/%s:" % nuevo)
            kw2 = dict(kw)
            if "2.5-flash" in nuevo and "lite" not in nuevo and "tts" not in nuevo and isinstance(kw.get("json"), dict):
                j = json.loads(json.dumps(kw["json"]))           # pensamiento acotado: la salida "pensada" también se cobra
                gc = j.setdefault("generationConfig", {})
                gc.setdefault("thinkingConfig", {"thinkingBudget": 1024})
                kw2["json"] = j
            r = original(self, method, url2, *a, **kw2)
            if r.status_code in (400, 404):                      # el modelo barato no existe o no acepta algo: el original
                r = original(self, method, url, *a, **kw)
            else:
                url = url2
        else:
            r = original(self, method, url, *a, **kw)
        try:
            if r.status_code == 200 and ":generateContent" in str(url):
                modelo = re.search(r"models/([^:]+):", str(url)).group(1)
                c = costo(modelo, (r.json() or {}).get("usageMetadata"))
                with _lock:
                    _corrida["usd"] = round(_corrida["usd"] + c, 6)
                    _corrida["llamadas"] += 1
                    pm = _corrida["por_modelo"].setdefault(modelo, {"usd": 0.0, "llamadas": 0})
                    pm["usd"] = round(pm["usd"] + c, 6)
                    pm["llamadas"] += 1
                    _guardar()
        except Exception:
            pass
        return r

    requests.sessions.Session.request = request


def resumen():
    from vl.comun import ahora
    mes = ahora().strftime("%Y-%m")
    por = {}
    for f in glob.glob(os.path.join(_carpeta(mes), "*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for m, v in (d.get("por_modelo") or {}).items():
            x = por.setdefault(m, {"usd": 0.0, "llamadas": 0})
            x["usd"] += v.get("usd", 0)
            x["llamadas"] += v.get("llamadas", 0)
    return {"mes": mes, "usd": del_mes(mes), "tope": tope() or None, "por_modelo": por}


if __name__ == "__main__":
    print(json.dumps(resumen(), ensure_ascii=False, indent=1))
