# -*- coding: utf-8 -*-
"""
PLACAS (guía maestra v5.2): pantallas propias del canal, animadas, con dato y fuente al pie.
  placa_prontuario  → formato B "¿Desde dónde habla?": ficha tipo expediente con la cara (cuadro del propio clip, en gris),
                      puntos con fecha que se tipean de a uno y la fuente al pie. Única excepción a la foto fija de un
                      opositor: siempre con zoom lento y datos en pantalla.
  placa_fecha       → formato C "Archivo mata relato": salto temporal con la fecha en grande (rebobinado VHS).
  placa_texto       → placa simple (pronóstico, dato, "lo que quiso decir…") con su fuente.
Todas devuelven un .mp4 1280x720 25 fps con sus efectos de sonido (la música la pone el montaje).
Regla 🔒: en una placa solo van hechos con fuente; la chicana va en locución o globos (guía §5).
"""
import os, math, random, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUENTES = os.path.join(RAIZ, "motor", "fuentes")
W, H, FPS, SR = 1280, 720, 25, 44100
AMA, ROJO, BLA, NEG = (255, 212, 0, 255), (200, 25, 35, 255), (255, 255, 255, 255), (0, 0, 0, 255)
PAPEL, TINTA = (232, 220, 190, 255), (40, 34, 28, 255)


def f(nombre, z):
    return ImageFont.truetype(os.path.join(FUENTES, nombre), z)


def ease(x):
    x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3


def back(x):
    x = max(0.0, min(1.0, x)); return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def lectura(texto, minimo=2.2):
    return max(minimo, len(texto.split()) / 3.0 + 1.0)


def partir(d, texto, fuente, ancho):
    out, l = [], ""
    for w in texto.split():
        if d.textlength((l + " " + w).strip(), font=fuente) > ancho and l:
            out.append(l); l = w
        else:
            l = (l + " " + w).strip()
    return out + ([l] if l else [])


# ------------------------------------------------------------------ sonido
def _wav(path, y):
    y = np.clip(y, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((y * 32767).astype(np.int16).tobytes())
    return path


def sonido(path, dur, eventos):
    """eventos: [(segundo, tipo)] con tipo 'sello' | 'tecla' | 'whoosh' | 'rebobina'."""
    y = np.zeros(int(SR * dur) + 1)
    rng = np.random.default_rng(3)
    for t0, tipo in eventos:
        i = int(t0 * SR)
        if tipo == "sello":
            tt = np.arange(int(SR * 0.35)) / SR
            s = 0.9 * np.sin(2 * np.pi * (85 - 40 * tt) * tt) * np.exp(-14 * tt) + 0.25 * rng.standard_normal(len(tt)) * np.exp(-40 * tt)
        elif tipo == "tecla":
            tt = np.arange(int(SR * 0.04)) / SR
            s = 0.22 * rng.standard_normal(len(tt)) * np.exp(-120 * tt)
        elif tipo == "whoosh":
            tt = np.arange(int(SR * 0.5)) / SR
            s = 0.3 * np.convolve(rng.standard_normal(len(tt)), np.ones(25) / 25, "same") * np.sin(np.pi * tt / 0.5) ** 2
        elif tipo == "rebobina":
            tt = np.arange(int(SR * 0.8)) / SR
            s = 0.22 * np.sin(2 * np.pi * (300 + 1600 * tt) * tt) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 28 * tt)))
        else:
            continue
        j = min(len(y), i + len(s))
        y[i:j] += s[:j - i]
    return _wav(path, y)


def _video(carpeta, n, wav, destino):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(carpeta, "%04d.jpg"), "-i", wav,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
                    "-c:a", "aac", "-ar", str(SR), "-ac", "2", "-b:a", "160k", "-shortest", destino], check=True)
    return destino


# ------------------------------------------------------------------ cara desde un cuadro del clip
def cara_de_cuadro(video, seg, destino, recorte=None):
    """Saca el cuadro del clip en ese segundo (la expresión elegida). recorte = (x, y, w, h) en proporciones del cuadro."""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % seg, "-i", video, "-frames:v", "1", destino], check=True)
    im = Image.open(destino).convert("RGB")
    if recorte:
        x, y, w, h = recorte
        im = im.crop((int(x * im.width), int(y * im.height), int((x + w) * im.width), int((y + h) * im.height)))
        im.save(destino)
    return destino


# ------------------------------------------------------------------ prontuario
def placa_prontuario(destino, foto, nombre, cargo, puntos, fuentes, titulo="A VER QUIÉN HABLA…", expediente=None):
    """puntos: [(fecha, texto)]; fuentes: texto corto al pie. La foto va en gris (es la oposición)."""
    carp = destino + "_cuadros"; os.makedirs(carp, exist_ok=True)
    rng = random.Random(7)
    # fondo: escritorio oscuro con viñeta y la carpeta de papel
    fondo = Image.new("RGBA", (W, H), (22, 20, 24, 255))
    ruido = Image.effect_noise((W, H), 18).convert("L")
    fondo = Image.composite(Image.new("RGBA", (W, H), (34, 30, 34, 255)), fondo, ruido.point(lambda v: 60 if v > 128 else 0))
    d = ImageDraw.Draw(fondo)
    d.rounded_rectangle((60, 58, W - 60, H - 46), 14, fill=PAPEL)
    d.rectangle((60, 58, 380, 92), fill=(214, 198, 160, 255))
    d.text((76, 62), expediente or "EXPEDIENTE N° %03d/2026" % rng.randint(1, 999), font=f("bitter.ttf", 22), fill=TINTA)
    for y in range(130, H - 80, 34):          # renglones del papel
        d.line((470, y, W - 90, y), fill=(210, 196, 165, 255), width=1)
    # foto en gris, con borde blanco y clip
    ph = ImageOps.grayscale(Image.open(foto)).convert("RGBA")
    ph = ImageOps.fit(ph, (330, 410), centering=(0.5, 0.35))
    marco = Image.new("RGBA", (350, 430), (245, 245, 240, 255)); marco.paste(ph, (10, 10))
    marco = marco.rotate(-3, resample=Image.BICUBIC, expand=True)
    # textos
    f_nom, f_car, f_pt, f_fe, f_pie = f("anton.ttf", 66), f("montserrat.ttf", 27), f("bitter.ttf", 33), f("anton.ttf", 32), f("montserrat.ttf", 21)
    x_txt, ancho_txt = 480, W - 90 - 480
    # que todo entre en el papel: se achica la letra de los puntos si hace falta (y la de las fuentes)
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    for z in range(33, 21, -1):
        f_pt = f("bitter.ttf", z)
        alto = 240
        for fe, tx in puntos:
            tw = d0.textlength(fe, font=f_fe)
            alto += max(len(partir(d0, tx, f_pt, ancho_txt - tw - 40)) * (z + 9), 46) + 16
        if alto < H - 112:
            break
    paso = f_pt.size + 9
    zp = 21
    while d0.textlength("Fuentes: " + fuentes, font=f("montserrat.ttf", zp)) > W - 90 - x_txt and zp > 13:
        zp -= 1
    f_pie = f("montserrat.ttf", zp)
    # tiempos: sello, nombre, y cada punto con su tiempo de lectura
    t_sello, t_nom, t = 0.35, 0.9, 1.7
    tiempos = []
    for fe, tx in puntos:
        tiempos.append(t)
        t += 0.25 + len(tx) * 0.022 + lectura(tx) * 0.55
    total = t + 1.6
    eventos = [(0.0, "whoosh"), (t_sello, "sello")]
    for (fe, tx), t0 in zip(puntos, tiempos):
        for k in range(0, len(tx), 3):
            eventos.append((t0 + 0.25 + k * 0.022, "tecla"))
    n = int(total * FPS)
    for i in range(n):
        ti = i / FPS
        im = fondo.copy(); dd = ImageDraw.Draw(im)
        # la foto entra deslizándose y queda con zoom lento
        kx = ease(ti / 0.45)
        z = 1.0 + 0.05 * (ti / total)
        m = marco.resize((int(marco.width * z), int(marco.height * z)))
        im.alpha_composite(m, (int(-400 + (95 + 400) * kx), 120 - int((m.height - marco.height) / 2)))
        dd.rounded_rectangle((105 + int((kx - 1) * 400), 104, 135 + int((kx - 1) * 400), 170), 8, outline=(150, 150, 160, 255), width=5)
        # nombre y cargo
        if ti >= t_nom:
            a = ease((ti - t_nom) / 0.3)
            dd.text((x_txt, 104 - int(20 * (1 - a))), nombre.upper(), font=f_nom, fill=(20, 20, 20, int(255 * a)))
            dd.text((x_txt + 2, 188), cargo, font=f_car, fill=(40, 34, 28, int(255 * a)), stroke_width=1, stroke_fill=(40, 34, 28, int(255 * a)))
        # puntos: se tipean
        y = 240
        for (fe, tx), t0 in zip(puntos, tiempos):
            if ti < t0:
                break
            tw = dd.textlength(fe, font=f_fe)
            dd.rectangle((x_txt, y + 2, x_txt + tw + 20, y + 40), fill=(20, 20, 20, 255))
            dd.text((x_txt + 10, y), fe, font=f_fe, fill=AMA)
            hasta = int(max(0, (ti - t0 - 0.25)) / 0.022)
            lineas = partir(dd, tx, f_pt, ancho_txt - tw - 40)
            restante = hasta
            yy = y + 4
            for l in lineas:
                vis = l[:max(0, restante)]
                restante -= len(l) + 1
                dd.text((x_txt + tw + 34, yy), vis, font=f_pt, fill=TINTA, stroke_width=1, stroke_fill=TINTA)
                yy += paso
            y = max(yy, y + 46) + 16
        # fuente al pie
        dd.text((x_txt, H - 92), "Fuentes: " + fuentes, font=f_pie, fill=(60, 52, 44, 255), stroke_width=1, stroke_fill=(60, 52, 44, 255))
        # sello rojo que cae
        if ti >= t_sello:
            k = back((ti - t_sello) / 0.22)
            s = 1.8 - 0.8 * min(1.0, k)
            sello = Image.new("RGBA", (560, 110), (0, 0, 0, 0)); ds = ImageDraw.Draw(sello)
            ds.rounded_rectangle((6, 6, 554, 104), 10, outline=ROJO, width=7)
            fs = f("anton.ttf", 64)
            ds.text(((560 - ds.textlength(titulo, font=fs)) / 2, 10), titulo, font=fs, fill=ROJO)
            sello = sello.rotate(6, resample=Image.BICUBIC, expand=True)
            sello = sello.resize((int(sello.width * s * 0.72), int(sello.height * s * 0.72)))
            im.alpha_composite(sello, (70 - int((s - 1) * 60), H - 200 - int((s - 1) * 40)))
        im.convert("RGB").save(os.path.join(carp, "%04d.jpg" % i), quality=92)
    wav = sonido(destino + ".wav", total, eventos)
    return _video(carp, n, wav, destino)


# ------------------------------------------------------------------ salto temporal (formato C)
def placa_fecha(destino, fecha, subtitulo="", dur=1.8, fondo=None):
    """Rebobinado VHS con la fecha en grande ('OCTUBRE 2022')."""
    carp = destino + "_cuadros"; os.makedirs(carp, exist_ok=True)
    base = Image.open(fondo).convert("RGB").resize((W, H)) if fondo else Image.new("RGB", (W, H), (10, 10, 14))
    base = ImageOps.grayscale(base).convert("RGBA")
    n = int(dur * FPS)
    rng = random.Random(1)
    for i in range(n):
        ti = i / FPS
        im = base.copy(); d = ImageDraw.Draw(im)
        for _ in range(14):                        # rayas de VHS
            y = rng.randint(0, H); d.rectangle((0, y, W, y + rng.randint(1, 4)), fill=(255, 255, 255, rng.randint(30, 90)))
        im = Image.alpha_composite(im, Image.new("RGBA", (W, H), (0, 0, 0, 120)))
        d = ImageDraw.Draw(im)
        d.text((60, 50), "◀◀ REW", font=f("anton.ttf", 54), fill=BLA)
        k = back(ti / 0.3)
        sz = max(1, int(130 * min(1.1, k)))
        fz = f("anton.ttf", sz)
        tw = d.textlength(fecha.upper(), font=fz)
        d.text(((W - tw) / 2, H / 2 - sz / 2 - 30), fecha.upper(), font=fz, fill=AMA, stroke_width=8, stroke_fill=NEG)
        if subtitulo and ti > 0.4:
            fs = f("anton.ttf", 46)
            sw = d.textlength(subtitulo, font=fs)
            d.text(((W - sw) / 2, H / 2 + 90), subtitulo, font=fs, fill=BLA, stroke_width=3, stroke_fill=NEG)
        im.convert("RGB").save(os.path.join(carp, "%04d.jpg" % i), quality=92)
    wav = sonido(destino + ".wav", dur, [(0.0, "rebobina"), (0.3, "sello")])
    return _video(carp, n, wav, destino)


# ------------------------------------------------------------------ placa simple
def placa_texto(destino, titulo, texto, fuente="", dur=None, color_titulo=AMA):
    """Placa de dato o de pronóstico: título chico arriba, el texto grande, la fuente al pie."""
    carp = destino + "_cuadros"; os.makedirs(carp, exist_ok=True)
    dur = dur or lectura(texto) + 0.8
    n = int(dur * FPS)
    ft, fx = f("anton.ttf", 46), f("anton.ttf", 76)
    for i in range(n):
        ti = i / FPS
        im = Image.new("RGBA", (W, H), (16, 16, 22, 255)); d = ImageDraw.Draw(im)
        d.rectangle((0, 0, W, 8), fill=color_titulo)
        a = ease(ti / 0.3)
        d.text((70, 90 - int(20 * (1 - a))), titulo.upper(), font=ft, fill=color_titulo)
        lineas = partir(d, texto.upper(), fx, W - 140)
        y = 200
        for j, l in enumerate(lineas):
            if ti >= 0.25 + j * 0.15:
                k = back((ti - 0.25 - j * 0.15) / 0.25)
                d.text((70 - int(60 * (1 - min(1, k))), y), l, font=fx, fill=BLA)
            y += 92
        if fuente:
            d.text((70, H - 50), "Fuente: " + fuente, font=f("montserrat.ttf", 20), fill=(180, 180, 180, 255))
        im.convert("RGB").save(os.path.join(carp, "%04d.jpg" % i), quality=92)
    wav = sonido(destino + ".wav", dur, [(0.0, "whoosh"), (0.25, "sello")])
    return _video(carp, n, wav, destino)
