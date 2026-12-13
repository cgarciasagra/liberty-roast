"""
GRABADOR EN VIVO · la notebook graba el directo de YouTube de cada radio MIENTRAS el programa está al aire
==========================================================================================================
12/12 (dueño): antes el ayudante salía a buscar el video HORAS después de que GitHub grababa el audio, y casi nunca lo
encontraba (YouTube deja volver atrás solo ~11 h en un directo, muchas radios no suben el programa y el tramo no
coincidía): 230 búsquedas, 0 videos, y los mejores fragmentos quedaban trabados esperando.

Ahora, en el mismo horario en que GitHub graba el audio (vl/radio.py → RADIOS), la notebook graba el directo de
YouTube de esa radio en calidad liviana (360p), en pedazos de 10 minutos con la hora en el nombre:
    <carpeta>/<radio_id>/20261212-150000.ts
Cuando llega un fragmento de esa radio, vl/radio_video.py busca su audio en la grabación de la PC (todo el programa,
no una ventana de 10 minutos) y corta video y audio juntos. Si no coincide de verdad, no se usa.

Cuidado del disco: no graba si quedan menos de 15 GB libres, y borra lo que tiene más de 36 horas.
No usa cookies ni la cuenta de YouTube; si YouTube pide "no soy un robot", deja de grabar ese día.

Uso (lo lanza el ayudante):  python -m vl.vivo dia <carpeta>     (corre de 05:50 a 19:15 y graba lo que toque)
                             python -m vl.vivo estado <carpeta>
"""
import os, re, sys, json, glob, time, shutil, datetime, subprocess

from .comun import log, ahora, cfg, norm

LIBRE_MIN_GB = 15
GUARDAR_H = 36
TROZO_S = 600
ANTES_MIN, DESPUES_MIN = 5, 10          # se arranca 5 minutos antes del programa y se sigue 10 después
CALIDAD = "best[height<=360][protocol*=m3u8]/best[height<=480][protocol*=m3u8]/best[protocol*=m3u8]"


def carpeta_por_defecto():
    return os.environ.get("VL_VIVO_DIR") or ""


def programas(c=None):
    """[(radio, url_youtube_streams)] de los programas que tienen canal de YouTube habilitado."""
    from . import radio, radio_video
    c = c or cfg()
    out = []
    for r in radio.radios(c):
        try:
            url = radio_video.canal_youtube({"radio_id": r["id"]}, c)
        except Exception:
            url = None
        if url:
            out.append((r, url))
    return out


def _hm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def al_aire(r, cuando=None):
    """(inicio, fin) datetime del programa si 'cuando' cae dentro (con los márgenes), o None."""
    t = cuando or ahora()
    if t.weekday() not in (r.get("dias") or [0, 1, 2, 3, 4]):
        return None
    base = t.replace(hour=0, minute=0, second=0, microsecond=0)
    ini = base + datetime.timedelta(minutes=_hm(r["desde"]) - ANTES_MIN)
    fin = base + datetime.timedelta(minutes=_hm(r["hasta"]) + DESPUES_MIN)
    return (ini, fin) if ini <= t < fin else None


def libre_gb(carpeta):
    try:
        return shutil.disk_usage(carpeta).free / 1e9
    except Exception:
        return 0.0


def limpiar(carpeta, horas=GUARDAR_H):
    n = 0
    lim = time.time() - horas * 3600
    for f in glob.glob(os.path.join(carpeta, "*", "*.ts")):
        try:
            if os.path.getmtime(f) < lim:
                os.remove(f); n += 1
        except OSError:
            pass
    if n:
        log("Grabador: borré %d pedazos de más de %d horas" % (n, horas))
    return n


def _url_directo(url_canal):
    """La lista HLS (m3u8) del directo que la radio tiene al aire ahora mismo. None si no está transmitiendo."""
    from . import clips
    vivo = re.sub(r"/(streams|videos|featured)/?$", "", url_canal.rstrip("/")) + "/live"
    try:
        out = clips._ytdlp(["-g", "-f", CALIDAD, vivo], 120).strip().splitlines()
        return out[0] if out else None
    except clips.Bloqueado:
        raise
    except Exception as e:
        log("Grabador: %s no tiene directo ahora (%s)" % (url_canal, str(e)[-120:]))
        return None


def grabar(r, url_canal, carpeta, hasta):
    """Graba el directo hasta 'hasta' (datetime), en pedazos de 10 min. Si ffmpeg se corta (la lista HLS vence a las
    pocas horas, o se cae internet), vuelve a pedir el directo y sigue: nunca se pierde más de un minuto."""
    from . import clips
    dest = os.path.join(carpeta, r["id"])
    os.makedirs(dest, exist_ok=True)
    fallos = 0
    while ahora() < hasta:
        if libre_gb(carpeta) < LIBRE_MIN_GB:
            log("Grabador: quedan menos de %d GB libres: no grabo %s" % (LIBRE_MIN_GB, r["id"])); return
        try:
            m3u8 = _url_directo(url_canal)
        except clips.Bloqueado:
            log("Grabador: YouTube pide verificación 'no soy un robot': no se esquiva, dejo de grabar hoy")
            raise
        if not m3u8:
            fallos += 1
            time.sleep(min(600, 60 * fallos)); continue
        falta = max(30, int((hasta - ahora()).total_seconds()))
        log("Grabador: grabando %s (%s) %d min" % (r["programa"], r["radio"], falta // 60))
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", m3u8, "-t", str(falta), "-map", "0:v:0?", "-map", "0:a:0", "-c", "copy",
               "-f", "segment", "-segment_time", str(TROZO_S), "-reset_timestamps", "1", "-strftime", "1",
               os.path.join(dest, "%Y%m%d-%H%M%S.ts")]
        t0 = time.time()
        try:
            subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=falta + 300,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            pass
        except Exception as e:
            log("Grabador: ffmpeg falló en %s (%s)" % (r["id"], str(e)[:120]))
        fallos = 0 if time.time() - t0 > 300 else fallos + 1
        if ahora() < hasta:
            time.sleep(min(300, 20 * max(1, fallos)))


def dia(carpeta, hasta_h=19.25):
    """Corre todo el día: en cada momento graba (en hilos) los programas que están al aire. Un solo proceso."""
    import threading
    from . import clips
    os.makedirs(carpeta, exist_ok=True)
    marca = os.path.join(carpeta, "grabador_vivo.txt")
    limpiar(carpeta)
    hilos, lanzado = {}, {}
    frenado = {"si": False}

    def correr(r, url, fin):
        try:
            grabar(r, url, carpeta, fin)
        except clips.Bloqueado:
            frenado["si"] = True
        except Exception as e:
            log("Grabador: %s se detuvo (%s)" % (r["id"], str(e)[:150]))

    progs = programas()
    log("Grabador del día: %d programas con canal de YouTube (%s)" % (len(progs), ", ".join(r["id"] for r, _ in progs)))
    while not frenado["si"]:
        t = ahora()
        open(marca, "w").write(t.isoformat())         # latido: el ayudante sabe que el grabador está vivo
        if t.hour + t.minute / 60 > hasta_h and not any(h.is_alive() for h in hilos.values()):
            break
        for r, url in progs:
            ventana = al_aire(r, t)
            if ventana and not (r["id"] in hilos and hilos[r["id"]].is_alive()) \
                    and time.time() - lanzado.get(r["id"], 0) > 600:      # si se cortó solo, se reintenta cada 10 min
                h = threading.Thread(target=correr, args=(r, url, ventana[1]), daemon=True)
                h.start(); hilos[r["id"]] = h; lanzado[r["id"]] = time.time()
        time.sleep(30)
    limpiar(carpeta)
    log("Grabador del día: terminado")


def vivo_reciente(carpeta, minutos=3):
    try:
        t = datetime.datetime.fromisoformat(open(os.path.join(carpeta, "grabador_vivo.txt")).read().strip())
        return (ahora() - t).total_seconds() < minutos * 60
    except Exception:
        return False


def tramos(carpeta, rid, desde, hasta):
    """Pedazos grabados de esa radio que cubren [desde, hasta] (epoch): [(archivo, inicio_epoch)] en orden."""
    out = []
    for f in sorted(glob.glob(os.path.join(carpeta, rid, "*.ts"))):
        m = re.search(r"(\d{8}-\d{6})\.ts$", f)
        if not m:
            continue
        ini = datetime.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=ahora().tzinfo).timestamp()
        if ini <= hasta and ini + TROZO_S + 60 >= desde:
            out.append((f, ini))
    return out


def unir(partes, destino):
    """Pega los pedazos en un solo archivo (sin recomprimir)."""
    lista = destino + ".txt"
    with open(lista, "w", encoding="utf-8") as f:
        for p, _ in partes:
            f.write("file '%s'\n" % p.replace("\\", "/").replace("'", "'\\''"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", destino],
                   check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=900,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    os.remove(lista)
    return destino


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    carpeta = (sys.argv[2] if len(sys.argv) > 2 else "") or carpeta_por_defecto()
    if not carpeta:
        print("Falta la carpeta de grabaciones"); return
    if arg == "dia":
        dia(carpeta)
    elif arg == "estado":
        print(json.dumps({"vivo": vivo_reciente(carpeta), "libre_gb": round(libre_gb(carpeta), 1),
                          "pedazos": {os.path.basename(d): len(glob.glob(os.path.join(d, "*.ts")))
                                      for d in glob.glob(os.path.join(carpeta, "*")) if os.path.isdir(d)}}, ensure_ascii=False))
    elif arg == "limpiar":
        limpiar(carpeta)


if __name__ == "__main__":
    main()
