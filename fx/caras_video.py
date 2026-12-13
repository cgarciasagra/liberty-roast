"""
CARAS DE QUIEN HABLA · para las citas de solo audio (TV en solo audio, radios sin video)
=======================================================================================
Cuando una cita no tiene video, en pantalla va la CARA de quien habla (nunca video en movimiento de otro momento:
la boca no coincidiría con lo que se escucha y parecería editado para engañar). Para que no quede quieta, se juntan
VARIAS fotos fijas de esa persona y el motor las va rotando, cada una con su movimiento de cámara:

  · fotos libres verificadas (catálogo propio, Wikipedia/Commons): las da fx.visual (Elector.foto / foto_web);
  · CUADROS CONGELADOS de otros clips con video de ESA MISMA persona (radios y streams que ya bajó el ayudante):
    se sacan varios cuadros, se recorta la única cara de cada uno y la IA confirma que es la misma persona que la
    foto de referencia (o, sin referencia, que todos son la misma persona). Si duda, no se usa ninguno.

Los recortes quedan guardados en clips/_auto/caras/<persona>/ para no gastar IA la próxima vez.
"""
import os, re, glob, base64, subprocess
from vl.comun import RAIZ, norm, slug, log

CARPETA = os.path.join(RAIZ, "clips", "_auto", "caras")

VERIFICAR = """Sos el control de identidad de un canal de noticias. Quien habla en el audio es {nombre}.
{ref}Estas {n} caras salen de cuadros de videos de programas donde habla {nombre} (en esos estudios a veces la cámara
muestra al compañero de mesa o a un invitado). Indicá SOLO las caras que son claramente {quien}.
Descartá caras borrosas, de perfil, tapadas, con la boca deformada o de otra persona. Ante la mínima duda, descartala.
Respondé SOLO este JSON: {{"misma_persona": [<índices empezando en 0, la mejor primero>], "seguro": true/false, "motivo": "..."}}"""


def _cuadro(video, seg):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.2f" % seg, "-i", video, "-frames:v", "1", "-f", "image2pipe",
                        "-vcodec", "mjpeg", "-q:v", "3", "-"], capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    return r.stdout if r.returncode == 0 and len(r.stdout) > 3000 else None


def _misma(nombre, quien):
    a, b = norm(nombre or ""), norm(quien or "")
    return bool(a) and (a == b or (len(a.split()) >= 2 and a in b) or (len(b.split()) >= 2 and b in a))


def guardadas(nombre):
    return sorted(glob.glob(os.path.join(CARPETA, slug(nombre, 40), "*.png")))


def de_videos(nombre, cat, c, referencia=None, n=3):
    """Hasta n recortes (rutas PNG) de la cara de 'nombre' sacados de otros clips con video donde habla esa persona,
    verificados por la IA. referencia = ruta de una foto verificada de la persona (opcional)."""
    ya = guardadas(nombre)
    if ya:
        return ya[:n]
    if len((nombre or "").split()) < 2:
        return []            # solo con nombre y apellido: "el conductor" no es nadie
    from . import caricaturas
    fuentes = []
    for k, v in cat.items():
        rel = v.get("video") or ""
        ruta = os.path.join(RAIZ, rel) if rel else ""
        if ruta and os.path.exists(ruta) and _misma(nombre, v.get("quien", "")):
            fuentes.append(ruta)
    if not fuentes:
        return []
    cands = []
    for ruta in fuentes[:3]:
        try:
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ruta],
                                       capture_output=True, text=True, timeout=30).stdout.strip() or 0)
        except Exception:
            continue
        for f in (0.12, 0.3, 0.5, 0.7, 0.88):
            jpg = _cuadro(ruta, dur * f)
            if not jpg:
                continue
            try:
                cara = caricaturas.recorte_cara(jpg, minimo=60)   # SOLO cuadros con una única cara
            except Exception:
                cara = None
            if cara:
                cands.append(cara)
        if len(cands) >= 8:
            break
    if not cands:
        return []
    partes = []
    ref_txt = ""
    if referencia and os.path.exists(referencia):
        try:
            ref = caricaturas.recorte_cara(open(referencia, "rb").read())
        except Exception:
            ref = None
        if ref:
            partes += [{"text": "REFERENCIA (foto verificada de %s):" % nombre},
                       {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(ref).decode()}}]
            ref_txt = "La primera imagen es una foto VERIFICADA de %s (referencia). " % nombre
    for i, cara in enumerate(cands):
        partes += [{"text": "Cara %d:" % i}, {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(cara).decode()}}]
    quien = ("la MISMA persona que la referencia" if ref_txt else
             "la persona que más se repite (quien habla); si no hay un grupo claro de al menos 2, devolvé []")
    partes.append({"text": VERIFICAR.format(nombre=nombre, ref=ref_txt, n=len(cands), quien=quien)})
    try:
        from . import ia
        j, _ = ia.llamar(c, partes, tipo="rapido", temperatura=0.1)
    except Exception as e:
        log("Caras de %s: la IA no pudo verificar (%s)" % (nombre, str(e)[:80]))
        return []
    idx = [i for i in (j.get("misma_persona") or []) if isinstance(i, int) and 0 <= i < len(cands)]
    if not j.get("seguro") or len(idx) < (1 if ref_txt else 2):
        log("Caras de %s: sin cuadros seguros (%s)" % (nombre, str(j.get("motivo", ""))[:80]))
        return []
    destino = os.path.join(CARPETA, slug(nombre, 40))
    os.makedirs(destino, exist_ok=True)
    out = []
    for k, i in enumerate(idx[:n]):
        ruta = os.path.join(destino, "%d.png" % k)
        open(ruta, "wb").write(cands[i])
        out.append(ruta)
    log("🧑 Caras de %s sacadas de sus propios videos: %d" % (nombre, len(out)))
    return out
