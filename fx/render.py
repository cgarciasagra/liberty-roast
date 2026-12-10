# -*- coding: utf-8 -*-
"""
RENDER · convierte un "spec" (escenas + palabras con tiempo + medios) en el video final 1080x1920.
Cada cuadro lo dibuja el motor (fx/motor/reel.html) en el segundo exacto y ffmpeg lo codifica.
"""
import os, json, shutil, subprocess, pathlib, time

AQUI = os.path.dirname(os.path.abspath(__file__))
MOTOR = os.path.join(AQUI, "motor")


def preparar_medios(rid, spec):
    """Copia cada medio a motor/_media/<rid>/ (rutas relativas para el navegador)."""
    base = os.path.join(MOTOR, "_media", rid)
    os.makedirs(base, exist_ok=True)
    n = 0

    def copia(m):
        nonlocal n
        src = m.get("src")
        if not src or src.startswith(("http", "data:", "_media/")):
            return
        if not os.path.exists(src):
            m["src"] = ""; return
        n += 1
        ext = os.path.splitext(src)[1].lower() or ".bin"
        dst = os.path.join(base, "m%03d%s" % (n, ext))
        shutil.copyfile(src, dst)
        m["src"] = "_media/%s/%s" % (rid, os.path.basename(dst))

    for b in spec["beats"]:
        if (b.get("clip") or {}).get("cara"):
            copia(b["clip"]["cara"])
        for m in b.get("media") or []:
            copia(m)
            if m.get("fondo"):
                copia(m["fondo"])
        b["media"] = [m for m in (b.get("media") or []) if m.get("src")]
    logo = spec.get("canal", {}).get("logo")
    if logo and os.path.exists(logo):
        dst = os.path.join(base, "logo" + os.path.splitext(logo)[1])
        shutil.copyfile(logo, dst)
        spec["canal"]["logo"] = "_media/%s/%s" % (rid, os.path.basename(dst))
    return base


def render(rid, spec, audio, destino, fps=30, calidad=20, portada=None, t_portada=0.35):
    from playwright.sync_api import sync_playwright
    spec = json.loads(json.dumps(spec))
    spec["fps"] = fps
    base = preparar_medios(rid, spec)
    os.makedirs(os.path.join(MOTOR, "spec"), exist_ok=True)
    js = os.path.join(MOTOR, "spec", rid + ".js")
    open(js, "w", encoding="utf-8").write("window.SPEC=" + json.dumps(spec, ensure_ascii=False) + ";")
    pagina = os.path.join(MOTOR, "_%s.html" % rid)
    open(pagina, "w", encoding="utf-8").write(open(os.path.join(MOTOR, "reel.html"), encoding="utf-8").read().replace("__ID__", rid))
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", audio, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(calidad), "-maxrate", "9000k", "-bufsize", "18000k",
            "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart", destino]
    errores = []
    chrome = os.environ.get("CHROME", "/usr/bin/google-chrome")
    t0 = time.time()
    try:
        with sync_playwright() as p:
            nav = p.chromium.launch(executable_path=chrome if os.path.exists(chrome) else None,
                                    args=["--allow-file-access-from-files", "--autoplay-policy=no-user-gesture-required"])
            pg = nav.new_page(viewport={"width": 1080, "height": 1920})
            pg.on("pageerror", lambda e: errores.append(str(e)))
            pg.goto(pathlib.Path(pagina).resolve().as_uri())
            pg.wait_for_function("window.__ready === true", timeout=90000)
            if errores:
                raise RuntimeError("Error en el motor: %s" % errores[:3])
            ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
            total = int(spec["dur"] * fps) + 1
            for i in range(total):
                pg.evaluate("t => render(t)", i / fps)
                ff.stdin.write(pg.screenshot(type="jpeg", quality=92))
            if portada:
                pg.evaluate("t => render(t)", t_portada)
                pg.screenshot(path=portada, type="jpeg", quality=92)
            ff.stdin.close(); ff.wait()
            nav.close()
            if ff.returncode:
                raise RuntimeError("ffmpeg falló al armar el video")
    finally:
        for x in (pagina, js):
            if os.path.exists(x):
                os.remove(x)
        shutil.rmtree(base, ignore_errors=True)
    if errores:
        raise RuntimeError("Error en el motor: %s" % errores[:3])
    return time.time() - t0
