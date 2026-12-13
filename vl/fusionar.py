"""
GUARDADO SIN PISARSE (09/12)
============================
Varias tareas corren a la vez (dos radios, el reel, los podcasts) y cada una guarda el catálogo de fragmentos.
Antes, la que guardaba última pisaba lo de la otra: el 09/12 se perdieron del catálogo 3 fragmentos de Majul
(los audios quedaron, las fichas no). Ahora:
  - fusionar(): antes de guardar, junta el catálogo propio con el que ya está en el repositorio (no se pierde nada).
  - recuperar(): si hay un audio sin ficha, la busca en el historial y la repone.
Uso: python -m vl.fusionar
"""
import os, json, subprocess
from .comun import RAIZ, log

INDICE = "clips/_auto/indice.json"
AGENDA = "clips/_auto/agenda_radio.json"


def _git(*a):
    return subprocess.run(["git"] + list(a), cwd=RAIZ, capture_output=True, text=True)


def _remota():
    r = _git("rev-parse", "--abbrev-ref", "origin/HEAD")
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "origin/main"


def _leer(ruta, defecto):
    try:
        return json.load(open(os.path.join(RAIZ, ruta), encoding="utf-8"))
    except Exception:
        return defecto


def _version(ref, ruta, defecto):
    r = _git("show", "%s:%s" % (ref, ruta))
    if r.returncode != 0:
        return defecto
    try:
        return json.loads(r.stdout)
    except Exception:
        return defecto


def _escribir(ruta, datos):
    p = os.path.join(RAIZ, ruta)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(datos, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _unir_indice(mio, otro):
    out = dict(otro)
    for k, v in mio.items():
        if k not in out:
            out[k] = v
        else:
            m = dict(out[k]); m.update(v)
            if out[k].get("usado") and not v.get("usado"):     # si otra tarea ya lo usó, queda usado
                m["usado"] = out[k]["usado"]
            if out[k].get("video") and not v.get("video") and not v.get("usado"):
                # el ayudante de la notebook le puso video a un clip de radio: una copia vieja del catálogo no lo borra
                for c in out[k]:
                    if c.startswith("video") or c in ("falta_video", "audio_de"):
                        m[c] = out[k][c]
            out[k] = m
    return out


def fusionar():
    if _git("fetch", "-q", "origin").returncode != 0:
        return False
    ref = _remota()
    if os.path.exists(os.path.join(RAIZ, INDICE)):
        mio, otro = _leer(INDICE, {}), _version(ref, INDICE, {})
        if isinstance(mio, dict) and isinstance(otro, dict) and otro:
            u = _unir_indice(mio, otro)
            if u != mio:
                _escribir(INDICE, u)
                log("Catálogo de fragmentos unido con el del repositorio (%d → %d)" % (len(mio), len(u)))
    if os.path.exists(os.path.join(RAIZ, AGENDA)):
        mio, otro = _leer(AGENDA, []), _version(ref, AGENDA, [])
        if isinstance(mio, list) and isinstance(otro, list) and otro:
            vistos = {(x.get("fecha"), x.get("canal")) for x in mio}
            u = mio + [x for x in otro if (x.get("fecha"), x.get("canal")) not in vistos]
            if len(u) != len(mio):
                u.sort(key=lambda x: str(x.get("fecha", "")))
                _escribir(AGENDA, u[-400:])
    return True


def recuperar(maximo_commits=80):
    """Audios sin ficha en el catálogo: busca la ficha en el historial y la repone."""
    ind = _leer(INDICE, {})
    if not isinstance(ind, dict):
        return 0
    carpeta = os.path.join(RAIZ, "clips", "_auto")
    try:
        con_ficha = {os.path.basename(v.get("archivo", "")) for v in ind.values()}
        huerfanos = [f[:-4] for f in os.listdir(carpeta) if f.endswith(".mp3") and f not in con_ficha and f[:-4] not in ind]
    except Exception:
        return 0
    if not huerfanos:
        return 0
    commits = _git("log", "--format=%H", "-n", str(maximo_commits), "--", INDICE).stdout.split()
    faltan, puestos = set(huerfanos), 0
    for h in commits:
        if not faltan:
            break
        viejo = _version(h, INDICE, {})
        for k in list(faltan):
            if isinstance(viejo, dict) and k in viejo:
                ind[k] = viejo[k]; faltan.discard(k); puestos += 1
    if puestos:
        _escribir(INDICE, ind)
        log("Recuperé %d ficha(s) de fragmentos que se habían perdido del catálogo" % puestos)
    return puestos


if __name__ == "__main__":
    fusionar()
    recuperar()
