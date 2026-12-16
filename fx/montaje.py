# -*- coding: utf-8 -*-  (montaje)
"""
EDITOR DESDE LA ESCALETA (15/12): arma el informe a partir de la escaleta final de la sala de guionistas (fx/sala.py),
sin un programa hecho a mano para cada tema. Horizontal 1280x720 (YouTube / Facebook).

Piezas que sabe armar (las mismas que la sala puede pedir):
  gancho   → planteo en GRIS (la frase de él) + golpe en COLOR con un sello chico en la esquina
  clip     → fragmento con zócalo (los primeros segundos), subtítulo karaoke y, si se pide, una aparición:
             modo_pauta (se prende sobre el que habla), subtitulo_ironico, zoom_brusco, sello
  rebobinar→ efecto de rebobinado y se repite SU frase
  voz      → voz en off (Fenrir) sobre el video de un clip, con karaoke
  cartel   → ultimo_momento / antes_despues sobre un fondo
  remate   → fragmento final + cartel chico, y el logo animado
Música abajo de todo (se baja sola cuando hay voz). El video nunca se frena.
Uso: python -m fx.montaje datos/sala/<nombre>.json [salida.mp4]
"""
import os, re, sys, json, math, hashlib, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "tools"))
sys.path.insert(0, RAIZ)
import prueba_informe as P
from fx import apariciones as A

W, H, FPS, SR, F = P.W, P.H, P.FPS, P.SR, P.F
P.MARCA = "null"      # guía v5.2 §3: la marca ya no va abajo a la derecha; el logo va arriba a la izquierda (al final, en una pasada)
LOGO_TAM, LOGO_X, LOGO_Y = 78, 22, 18
AMA = (255, 212, 0, 255); ROJO = (215, 25, 35, 255); NEG = (0, 0, 0, 255); BLA = (255, 255, 255, 255); VERDE = (40, 200, 90, 255)
CROP = "crop=iw:ih*0.84:0:0"          # sin la franja de abajo del canal de origen (sus letras chocan con nuestros subtítulos)
ZOC_SEG = 3.2


def limpio(t):
    """La fuente del canal no tiene emojis ni símbolos raros (salían cuadraditos): se sacan."""
    import re
    t = re.sub(r"[^\w\s¿?¡!.,:;'\"«»%$\-+/()|&#]", "", t or "", flags=re.UNICODE)
    return re.sub(r"\s+", " ", t).strip()


def fA(z):
    return ImageFont.truetype(F, z)


def ease(x):
    x = max(0, min(1, x)); return 1 - (1 - x) ** 3


def back(x):
    x = max(0, min(1, x)); return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def tt(s):
    return np.arange(int(SR * s)) / SR


class Montaje:
    def __init__(self, esc, nombre):
        from vl import clips
        self.esc, self.nombre = esc, nombre
        self.tmp = os.path.join(RAIZ, "_montaje", nombre)
        os.makedirs(self.tmp, exist_ok=True)
        P.TMP = self.tmp
        P.segs.clear()
        self.cat = clips.catalogo()
        self.norm = {}
        rng = np.random.default_rng(5)
        w = lambda n, y: (A._wav(os.path.join(self.tmp, n + ".wav"), y), os.path.join(self.tmp, n + ".wav"))[1]
        self.snd = {
            "golpe": w("golpe", 0.8 * np.sin(2 * np.pi * (70 - 30 * tt(0.35)) * tt(0.35)) * np.exp(-10 * tt(0.35))),
            "whoosh": w("whoosh", 0.35 * np.convolve(rng.standard_normal(len(tt(0.5))), np.ones(20) / 20, "same") * np.sin(np.pi * tt(0.5) / 0.5) ** 2),
            "rebobina": w("rebobina", 0.25 * np.sin(2 * np.pi * (300 + 1800 * tt(0.6)) * tt(0.6)) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 30 * tt(0.6))))),
            "jingle": w("jingle", np.concatenate([0.3 * np.sin(2 * np.pi * fr * tt(0.16)) * np.exp(-6 * tt(0.16)) for fr in (784, 988, 1175, 1568)])),
            "pip": A.pip_wav(os.path.join(self.tmp, "pip.wav")),
            "ding": w("ding", 0.3 * (np.sin(2 * np.pi * 1320 * tt(0.8)) + 0.5 * np.sin(2 * np.pi * 2640 * tt(0.8))) * np.exp(-4 * tt(0.8))),
        }

    # ------------------------------------------------------------------ material
    def video(self, cid):
        """El clip normalizado (1280x720, 25 fps, sin la franja de abajo del canal)."""
        if cid in self.norm:
            return self.norm[cid]
        cl = self.cat[cid]
        dst = os.path.join(self.tmp, "n_" + cid + ".mp4")
        if not os.path.exists(dst):
            P.sh(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(RAIZ, cl["video"]), "-vf",
                  "%s,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d" % (CROP, W, H, W, H, FPS),
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", "-ar", str(SR), "-ac", "2", "-b:a", "192k", dst])
        self.norm[cid] = dst
        return dst

    ARREGLOS = {"miley": "Milei", "milley": "Milei", "mileí": "Milei", "mile": "Milei", "kichiloff": "Kicillof",
                "kiciloff": "Kicillof", "kicilof": "Kicillof", "caputto": "Caputo", "bulrrich": "Bullrich"}

    def palabras(self, cid):
        """Los tiempos de cada palabra; con los nombres que la transcripción escribe mal, corregidos.
        15/12 (hoja de ruta v2): si hay cupo, los tiempos se vuelven a medir con Whisper sobre el audio real del clip
        (los del catálogo a veces ponen varias palabras en el mismo segundo y la frase clave salía cortada)."""
        import re
        if not hasattr(self, "_exactas"):
            self._exactas = {}
        if cid not in self._exactas:
            cache = os.path.join(RAIZ, "_montaje", "_palabras", cid + ".json")
            pal = None
            if os.path.exists(cache):
                pal = json.load(open(cache, encoding="utf-8"))
            else:
                try:
                    from vl import ia_aux
                    pal = ia_aux.palabras_exactas(self.video(cid))
                except Exception:
                    pal = None
                if pal:
                    os.makedirs(os.path.dirname(cache), exist_ok=True)
                    json.dump(pal, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
            self._exactas[cid] = pal
        fuente = self._exactas[cid] or self.cat[cid].get("palabras") or []
        out = []
        for p in fuente:
            w = p[0]
            m = re.match(r"^([¿¡\"'(]*)(.*?)([.,;:!?\"')]*)$", w)
            if m and m.group(2).lower() in self.ARREGLOS:
                w = m.group(1) + self.ARREGLOS[m.group(2).lower()] + m.group(3)
            out.append((w, p[1], p[2]))
        return out

    def rango(self, cid, d, h):
        dur = float(self.cat[cid].get("dur") or P.dur(self.video(cid)))
        d = max(0.0, float(d or 0)); h = min(dur, float(h if h is not None else dur))
        if h - d < 0.8:
            h = min(dur, d + 3)
        # que no corte una palabra por la mitad
        for w_, a, b in self.palabras(cid):
            if a < h < b and b - h < 1.0:
                h = min(dur, b + 0.12)
                break
        return d, h

    # ---- dueño 15/12: "crítica corta, se refuta y no se repite varias veces" -------------------------------------
    def _oido_ya(self, cid, d, h):
        """Cuánto (0-1) de ese tramo de la oposición ya se escuchó en el video."""
        tot = 0.0
        for c, a, b in getattr(self, "_oido", []):
            if c == cid:
                tot += max(0.0, min(h, b) - max(d, a))
        return tot / max(0.1, h - d)

    def _oir(self, cid, d, h):
        if not hasattr(self, "_oido"):
            self._oido = []
        self._oido.append((cid, d, h))

    def corte_natural(self, cid, d, h, tope=10.0, minimo=3.0):
        """Si el tramo pasa de 'tope' segundos, se corta en la última pausa (o punto) antes del tope: la crítica corta."""
        if h - d <= tope:
            return d, h
        pal = [x for x in self.palabras(cid) if d <= x[1] < d + tope]
        mejor = None
        for i, (w, a, b) in enumerate(pal):
            if b - d < minimo:
                continue
            sig = pal[i + 1][1] if i + 1 < len(pal) else b + 1
            if w.rstrip().endswith((".", "?", "!", ",")) or sig - b >= 0.3:
                mejor = b
        return d, min(h, (mejor + 0.15) if mejor else d + tope)

    def frase_rango(self, cid, frase):
        """Si la frase viene en partes ('A... B'), va desde el comienzo de la primera hasta el final de la última
        (si entra en 12 s); si no, la última parte, que es la del remate."""
        partes = [x.strip() for x in re.split(r"\.\.\.|…", frase or "") if len(x.strip().split()) >= 2]
        if len(partes) > 1:
            rs = [self._frase_rango(cid, x) for x in partes]
            rs = [r for r in rs if r]
            if rs:
                a, b = min(r[0] for r in rs), max(r[1] for r in rs)
                return (a, b) if b - a <= 12 else rs[-1]
        return self._frase_rango(cid, frase)

    def _frase_rango(self, cid, frase):
        """Dónde está la frase en el clip: la ventana de palabras que más coincide, estirada hasta la pausa anterior y la
        siguiente (la oración entera, nunca cortada por segundos)."""
        import re, unicodedata
        def n(t):
            t = unicodedata.normalize("NFD", t.lower())
            return "".join(ch for ch in t if ch.isalnum() or ch == " ")
        pal = self.palabras(cid)
        objetivo = [w for w in n(frase or "").split() if w]
        if not pal or not objetivo:
            return None
        ws = [n(w) for w, _, _ in pal]
        k = len(objetivo)
        mejor, imej = 0, 0
        for i in range(max(1, len(ws) - k + 1)):
            ventana = ws[i:i + k]
            pts = sum(1 for w in ventana if w in objetivo)
            if pts > mejor:
                mejor, imej = pts, i
        if mejor < max(2, k // 2):
            return None
        i0, i1 = imej, min(len(pal) - 1, imej + k - 1)
        while i0 > 0 and pal[i0][1] - pal[i0 - 1][2] < 0.35 and imej - i0 < 6:
            i0 -= 1
        while i1 < len(pal) - 1 and pal[i1 + 1][1] - pal[i1][2] < 0.35 and i1 - (imej + k - 1) < 4:
            i1 += 1
        return max(0.0, pal[i0][1] - 0.15), pal[i1][2] + 0.25

    def quien(self, cid):
        cl = self.cat[cid]
        q = (cl.get("quien") or "").strip()
        canal = (cl.get("canal") or "").split(",")[-1].strip() or cl.get("fuente") or ""
        generico = (not q) or q.lower().startswith(("el ", "la ", "un ", "una ", "—"))
        fecha = (cl.get("fecha") or "")[8:10] + "/" + (cl.get("fecha") or "")[5:7]
        return ((canal if generico else q).upper(), ("%s · %s" % (canal, fecha)).upper() if not generico else fecha)

    def cara(self, cid, seg):
        """Centro y ancho de la cara de QUIEN HABLA en ese segundo (para el modo pauta, el zoom y los globos).
        Primero el detector de caras; en planos abiertos (estudios de radio con la cámara lejos) le pregunta a Gemini."""
        if not hasattr(self, "_caras"):
            self._caras = {}
        clave = (cid, int(seg))
        if clave in self._caras:
            return self._caras[clave]
        jpg = os.path.join(self.tmp, "cara_%s_%d.jpg" % (cid, int(seg * 10)))
        res = None
        try:
            P.sh(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % seg, "-i", self.video(cid), "-frames:v", "1", jpg])
            import cv2
            im = cv2.imread(jpg, cv2.IMREAD_GRAYSCALE)
            cc = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
            caras = cc.detectMultiScale(im, 1.1, 5, minSize=(70, 70))
            if len(caras) == 1:
                x, y, w, h = caras[0]
                res = (int(x + w / 2), int(y + h / 2), int(w))
        except Exception:
            pass
        if res is None:
            try:
                import base64
                from fx import ia
                from vl.comun import cfg
                q = (self.cat[cid].get("quien") or "la persona que está hablando")
                j, _ = ia.llamar(cfg(), [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(open(jpg, "rb").read()).decode()}},
                                         {"text": ('Cuadro de un programa de radio/TV. Marcá la CARA de %s (si no sabés quién es, '
                                                   'la de quien parece estar hablando al micrófono) en el formato box_2d de siempre: '
                                                   '[ymin, xmin, ymax, xmax] normalizado a 0-1000. JSON: {"box_2d": [ymin, xmin, ymax, xmax]}') % q}],
                                  tipo="texto", temperatura=0.1, timeout=60)
                if isinstance(j, list):
                    j = j[0]
                y0_, x0_, y1_, x1_ = [float(v) / 1000 for v in j["box_2d"]]
                x, y, a = (x0_ + x1_) / 2 * W, (y0_ + y1_) / 2 * H, (x1_ - x0_) * W
                if 0 < x < W and 0 < y < H and 15 < a < W:
                    res = (int(x), int(y), int(a))
            except Exception as e:
                print("cara: %s" % str(e)[:120])
        res = res or (W // 2, int(H * 0.38), 180)
        self._caras[clave] = res
        return res

    # ------------------------------------------------------------------ capas animadas
    def capas(self, nombre, dur, dibujar):
        carp = os.path.join(self.tmp, "c_%02d_%s" % (len(P.segs), nombre)); os.makedirs(carp, exist_ok=True)
        for i in range(int(dur * FPS) + 1):
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dibujar(im, ImageDraw.Draw(im), i / FPS)
            im.save(os.path.join(carp, "%03d.png" % i), compress_level=1)
        return os.path.join(carp, "%03d.png")

    def pieza(self, nombre, ins, vfiltro, capa=None, sonidos=(), audio="0:a", dur=None):
        """ins: entradas; vfiltro: cadena sobre [0:v] que termina en [b]; capa: PNGs encima; sonidos [(clave, seg)]."""
        out = os.path.join(self.tmp, "s%02d-%s.mp4" % (len(P.segs), nombre))
        args = list(ins)
        if capa:
            args += ["-framerate", str(FPS), "-i", capa]
        nk = args.count("-i")
        for k, _ in sonidos:
            args += ["-i", self.snd[k]]
        fc = vfiltro
        fc += (";[b][%d:v]overlay=0:0:eof_action=pass[v]" % (nk - 1)) if capa else ";[b]null[v]"
        if sonidos:
            fc += A.mezcla_sonidos(audio, [(nk + j, s) for j, (_, s) in enumerate(sonidos)], nk)
        else:
            fc += ";[%s]aresample=%d[a]" % (audio, SR)
        # 15/12 (dueño: "al final hay desfasaje"): si el audio de una pieza es más corto que su video, en el concat todo lo
        # que viene después se corre; se rellena con silencio y se corta al largo del video
        P.sh(["ffmpeg", "-v", "error", "-y"] + args + ["-filter_complex", fc, "-map", "[v]", "-map", "[a]"] +
             (["-t", "%.2f" % dur] if dur else []) + P.ENC + [out])
        self.igualar(out)
        P.segs.append(out)
        return out

    @staticmethod
    def largo(f, tipo):
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", tipo, "-show_entries", "stream=duration", "-of", "csv=p=0", f],
                           capture_output=True, text=True).stdout.strip()
        try:
            return float(r.split()[0])
        except Exception:
            return 0.0

    def igualar(self, f):
        """Audio exactamente del largo del video (si no, en el concat todo lo de después se corre)."""
        v, a = self.largo(f, "v"), self.largo(f, "a")
        if v and abs(v - a) > 0.04:
            tmp = f.replace(".mp4", "-ig.mp4")
            P.sh(["ffmpeg", "-v", "error", "-y", "-i", f, "-af", "apad", "-t", "%.3f" % v, "-c:v", "copy", "-c:a", "aac",
                  "-ar", str(SR), "-ac", "2", "-b:a", "160k", tmp])
            os.replace(tmp, f)

    def zocalo(self, cid):
        n, c = self.quien(cid)
        en = ":enable='lt(t,%.1f)'" % ZOC_SEG
        # el logo ocupa la esquina de arriba a la izquierda: el zócalo del nombre va debajo
        return ("drawbox=x=0:y=110:w=%d:h=78:color=0xFFD400@1:t=fill%s,drawbox=x=0:y=188:w=%d:h=40:color=black@0.85:t=fill%s,"
                "drawtext=fontfile=%s:textfile=%s:expansion=none:fontsize=50:fontcolor=black:x=24:y=120%s,"
                "drawtext=fontfile=%s:textfile=%s:expansion=none:fontsize=24:fontcolor=white:x=24:y=196%s" % (
                    min(W, 60 + 30 * len(n)), en, min(W, 60 + 13 * len(c)), en, F, P.tf(n), en, P.FM, P.tf(c), en))

    # ------------------------------------------------------------------ piezas
    def sello_png(self, texto, color=VERDE):
        """Sello CHICO en una esquina (15/12, dueño: nunca tapa la prueba)."""
        def dib(im, d, t):
            if t < 0.15:
                return
            s = back((t - 0.15) / 0.22)
            sz = int(46 * (1.6 - 0.6 * min(1, s)))
            w_ = d.textlength(texto, font=fA(sz))
            capa = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dc = ImageDraw.Draw(capa)
            x0, y0 = W - w_ - 70, 40
            dc.rounded_rectangle((x0 - 18, y0 - 10, x0 + w_ + 18, y0 + sz + 20), 12, outline=color, width=7, fill=(0, 0, 0, 150))
            dc.text((x0, y0), texto, font=fA(sz), fill=color)
            im.alpha_composite(capa.rotate(-5, resample=Image.BICUBIC, center=(x0 + w_ / 2, y0 + sz / 2)))
        return dib

    def gancho(self, g):
        pl, go = g.get("planteo") or {}, g.get("golpe") or {}
        if pl.get("clip") in self.cat:
            d, h = self.rango(pl["clip"], pl.get("desde"), pl.get("hasta"))
            # hoja de ruta v2: la frase clave ENTERA (de pausa a pausa), nunca cortada por segundos
            fr = self.frase_rango(pl["clip"], pl.get("frase"))
            if fr:
                d, h = fr
            capa, son = None, []
            if self.opositor(pl["clip"]) and not self.politico(pl["clip"]):
                cx, cy, cw = self.cara(pl["clip"], d + 0.5)
                px, py = self.lugar_pauta(cx, cy, cw)
                capa = self.capas("pauta-g", h - d, lambda im, dd, t: self.caja_pauta(dd, t - 0.4, px, py))
                son = [("pip", 0.4)]
            self._oir(pl["clip"], d, h)
            self.pieza("gancho-planteo", ["-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(pl["clip"])],
                       "[0:v]hue=s=0,eq=contrast=1.08,%s,%s[b]" % (P.MARCA, P.karaoke(self.palabras(pl["clip"]), d, h, size=56)), capa, son)
        if go.get("clip") in self.cat:
            d, h = self.rango(go["clip"], go.get("desde"), go.get("hasta"))
            texto = limpio(go.get("texto_en_color")).upper()[:28]
            capa = self.capas("golpe", h - d, self.sello_png(texto)) if texto else None
            self.pieza("gancho-golpe", ["-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(go["clip"])],
                       "[0:v]%s,%s[b]" % (P.MARCA, P.karaoke(self.palabras(go["clip"]), d, h, size=56)), capa,
                       [("golpe", 0.12)] if texto else [])

    def en_camara(self, cid, seg):
        """15/12 (dueño: 'muestra a Feinmann como tildado'): si el que habla NO está en cámara (por teléfono, en un
        recuadro chico), no se muestra el estudio de otro: va su audio sobre imágenes del tema. Lo mira Gemini en un cuadro."""
        cl = self.cat[cid]
        q = (cl.get("quien") or "").strip()
        if not q or q.lower().startswith(("el ", "la ", "un ", "una ")):
            return True
        clave = (cid, int(seg))
        if not hasattr(self, "_camara"):
            self._camara = {}
        if clave in self._camara:
            return self._camara[clave]
        ok = True
        try:
            import base64
            from fx import ia
            from vl.comun import cfg
            d0, h0 = float(self.cat[cid].get("dur") or seg * 2), seg
            votos = []
            for k, t_ in enumerate((max(0.5, seg - 3), seg, min(d0 - 0.3, seg + 3))):
                jpg = os.path.join(self.tmp, "cam_%s_%d_%d.jpg" % (cid, int(seg), k))
                P.sh(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % t_, "-i", self.video(cid), "-frames:v", "1", "-vf", "scale=640:-2", jpg])
                pedido = ('Cuadro de un programa de radio/TV en el que habla %s. ¿Esa persona se ve en cámara (aunque sea en una '
                          'pantalla dividida con otros)? Respondé false SOLO si es claro que no está: se ve un estudio con otros '
                          'conductores y él/ella habla por teléfono, o solo aparece en una foto chica. Ante la duda, true. '
                          'JSON: {"en_camara": true|false, "seguro": true|false}' % q)
                j, _ = ia.llamar(cfg(), [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(open(jpg, "rb").read()).decode()}},
                                         {"text": pedido}], tipo="texto", temperatura=0.1, timeout=60)
                votos.append((bool((j or {}).get("en_camara", True)), bool((j or {}).get("seguro", False))))
            # por teléfono solo si los tres cuadros dicen que no, y al menos dos con seguridad
            ok = not (all(not v for v, _ in votos) and sum(1 for v, s_ in votos if not v and s_) >= 2)
        except Exception as e:
            print("en_camara: %s" % str(e)[:120])
        self._camara[clave] = ok
        return ok

    def politico(self, cid):
        """¿El que habla es un político (no periodista)? Por la lista de personas del archivo (tipo 'politica')."""
        try:
            from vl.comun import cfg, norm
            q = norm(self.cat[cid].get("quien") or "")
            for pid, p in ((cfg().get("archivo") or {}).get("personas") or {}).items():
                if isinstance(p, dict) and p.get("tipo") == "politica" and pid.split("-")[-1] in q:
                    return True
        except Exception:
            pass
        return False

    def opositor(self, cid):
        return (self.cat[cid].get("bando") or "").startswith("opos")

    def clip(self, b, primera_vez):
        cid = b["clip"]; d, h = self.rango(cid, b.get("desde"), b.get("hasta"))
        ap = b.get("aparicion") if b.get("aparicion") not in (None, "null", "") else None
        gris = self.opositor(cid)
        if gris:
            # dueño 15/12: la crítica va corta (se corta en una pausa) y lo que ya se escuchó no se vuelve a pasar
            if self._oido_ya(cid, d, h) > 0.5:
                print("clip %s %.1f-%.1f: ya se escuchó, no se repite" % (cid, d, h))
                return
            d, h = self.corte_natural(cid, d, h, tope=10.0)
            self._oir(cid, d, h)
        if not hasattr(self, "_pauta_vista"):
            self._pauta_vista = set()
        quien_p = (self.cat[cid].get("quien") or cid)
        if gris and ap not in ("zoom_brusco",) and not self.politico(cid) and quien_p not in self._pauta_vista:
            ap = "modo_pauta"      # la primera vez que aparece cada periodista/medio (no en cada clip: cansa)
        if ap == "modo_pauta":
            if quien_p in self._pauta_vista:
                ap = None
            self._pauta_vista.add(quien_p)      # hoja de ruta v2: periodistas y medios opositores en gris + MODO PAUTA; políticos, solo gris y cargo
        en = max(d, min(h - 1.0, float(b.get("en_seg") if b.get("en_seg") is not None else d + 0.8)))
        t_ap = en - d
        texto = limpio(b.get("texto_aparicion"))
        filtro = "[0:v]%s%s%s,%s" % ("hue=s=0,eq=contrast=1.08," if gris else "", self.zocalo(cid) + "," if primera_vez else "",
                                      P.MARCA, P.karaoke(self.palabras(cid), d, h))
        capa, sonidos = None, []
        if ap == "zoom_brusco":
            cx, cy, _ = self.cara(cid, en)
            z = 1.55
            wz, hz = int(W / z) // 2 * 2, int(H / z) // 2 * 2
            x, y = max(0, min(W - wz, cx - wz // 2)), max(0, min(H - hz, cy - hz // 2))
            filtro = ("[0:v]split[n][z];[z]crop=%d:%d:%d:%d,scale=%d:%d,setsar=1[zz];[n][zz]overlay=0:0:enable='gte(t,%.2f)'"
                      % (wz, hz, x, y, W, H, t_ap)) + "," + filtro[len("[0:v]"):]
            sonidos = [("whoosh", max(0, t_ap - 0.15))]
        elif ap == "modo_pauta":
            cx, cy, cw = self.cara(cid, en)
            px, py = self.lugar_pauta(cx, cy, cw)
            capa = self.capas("pauta", h - d, lambda im, dd, t: self.caja_pauta(dd, t - t_ap, px, py))
            sonidos = [("pip", t_ap)]
        elif ap == "subtitulo_ironico" and texto:
            lect = A.tiempo_lectura(texto)
            def dib(im, dd, t):
                if t_ap <= t <= t_ap + lect:
                    k = back((t - t_ap) / 0.2)
                    sz = int(60 * min(1, k)) or 1
                    while dd.textlength(texto.upper(), font=fA(sz)) > W - 60 and sz > 24:
                        sz -= 2
                    tw = dd.textlength(texto.upper(), font=fA(sz))
                    dd.text(((W - tw) / 2, 200), texto.upper(), font=fA(sz), fill=AMA, stroke_width=6, stroke_fill=NEG)
            capa = self.capas("ironico", h - d, dib)
            sonidos = [("pip", t_ap)]
        elif ap == "sello" and texto:
            dib0 = self.sello_png(texto.upper()[:24], AMA)
            capa = self.capas("sello", h - d, lambda im, dd, t: dib0(im, dd, t - t_ap) if t >= t_ap else None)
            sonidos = [("golpe", t_ap + 0.1)]
        g = b.get("globo") if isinstance(b.get("globo"), dict) else None
        tel = (not gris) and not self.en_camara(cid, (d + h) / 2)
        if g and g.get("texto") and not tel:
            dib_g, son_g = self.globo(cid, g, d, h)
            if dib_g:
                if capa is None:
                    capa = self.capas("globo", h - d, dib_g)
                else:   # ya hay una aparición: se dibujan las dos en la misma capa
                    import glob as _g
                    carpeta = os.path.dirname(capa)
                    for i, fpng in enumerate(sorted(_g.glob(os.path.join(carpeta, "*.png")))):
                        im = Image.open(fpng).convert("RGBA"); dib_g(im, ImageDraw.Draw(im), i / FPS); im.save(fpng, compress_level=1)
                sonidos = list(sonidos) + son_g
        if tel:
            # el que habla no está en cámara: su voz sobre imágenes de lo que dice; el cartel aclara que es por teléfono
            n, c_ = self.quien(cid)
            # imágenes del HECHO: el tramo del golpe del gancho (la realidad) y tomas de los nombrados; nunca otro estudio
            gol = ((self.esc.get("gancho") or {}).get("golpe") or {})
            imgs = []
            if gol.get("clip") in self.cat:
                imgs.append("clip:%s@%s-%s" % (gol["clip"], gol.get("desde") or 0, gol.get("hasta") or ""))
            imgs += [x for x in self.esc_imagenes if not x.startswith("clip:")] or ["Milei hablando", "Trump"]
            fondo_v = self.broll(imgs, h - d, "tel%02d" % len(P.segs))
            nom = n + " (POR TELÉFONO)"
            en_z = ":enable='lt(t,%.1f)'" % ZOC_SEG
            zoc = ("drawbox=x=0:y=36:w=%d:h=78:color=0xFFD400@1:t=fill%s,drawtext=fontfile=%s:textfile=%s:expansion=none:fontsize=46:fontcolor=black:x=24:y=48%s"
                   % (min(W, 60 + 26 * len(nom)), en_z, F, P.tf(nom), en_z))
            self.pieza("clip-tel", ["-i", fondo_v, "-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(cid)],
                       "[0:v]%s,%s,%s[b]" % (zoc, P.MARCA, P.karaoke(self.palabras(cid), d, h)), capa, sonidos, audio="1:a", dur=h - d)
            return
        self.pieza("clip", ["-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(cid)], filtro + "[b]", capa, sonidos)

    @staticmethod
    def lugar_pauta(cx, cy, cw):
        """15/12 (dueño): el MODO PAUTA centrado en la persona, a la altura del micrófono: debajo de la cara (sin taparla)
        y arriba de los subtítulos (sin taparlos). La caja mide 290x112; los subtítulos arrancan en y≈560."""
        bh = 112
        x = min(W - 160, max(160, cx))
        y_min = cy + int(cw * 0.62) + bh // 2 + 6        # el borde de arriba, debajo del mentón
        y_max = 560 - 12 - bh // 2                        # el borde de abajo, arriba de los subtítulos
        return x, int(min(y_max, max(y_min, cy + int(cw * 1.05))))

    def caja_pauta(self, d, t, x0, y0):
        """MODO PAUTA: chico, entra con rebote, el interruptor se prende. Sin cifra, sin globo (reglas del dueño)."""
        if t < 0:
            return
        s = back(t / 0.25)
        bw, bh = int(290 * s), int(112 * s)
        if bw < 20:
            return
        d.rounded_rectangle((x0 - bw // 2, y0 - bh // 2, x0 + bw // 2, y0 + bh // 2), 16, fill=(15, 15, 15, 225), outline=AMA, width=4)
        if s < 0.95:
            return
        xa, ya = x0 - 135, y0 - 50
        d.text((xa + 12, ya + 4), "MODO PAUTA", font=fA(38), fill=BLA)
        on = t > 0.7
        k = ease((t - 0.7) / 0.2) if on else 0
        sx, sy = xa + 12, ya + 54
        d.rounded_rectangle((sx, sy, sx + 92, sy + 40), 20, fill=VERDE if on else (120, 120, 120, 255))
        cx = sx + 20 + 52 * k
        d.ellipse((cx - 16, sy + 4, cx + 16, sy + 36), fill=BLA)
        d.text((sx + 106, sy - 2), "ACTIVADO" if on else "OFF", font=fA(36), fill=VERDE if on else (150, 150, 150, 255))

    def momento_clave(self, m):
        """Hoja de ruta v2 (tratamiento fijo): la frase central ENTERA → rebobinado corto con sonido → zoom a la cara →
        la frase otra vez con subtítulo grande. Si es de la oposición, todo en gris."""
        cid = m.get("clip")
        if cid not in self.cat:
            return
        fr = self.frase_rango(cid, m.get("frase")) or self.rango(cid, m.get("desde"), m.get("hasta"))
        d, h = fr
        gris = "hue=s=0,eq=contrast=1.08," if self.opositor(cid) else ""
        # dueño 15/12 ("dejaste que vuelva a repetir la frase y es muy larga"): entera UNA sola vez en todo el video;
        # la repetición con zoom es solo el remate de la frase (máx. 4 s)
        ya = m.get("ya_en_gancho") or self._oido_ya(cid, d, h) > 0.5
        rep_d = max(d, h - 4.0)
        if self.opositor(cid):
            self._oir(cid, d, h)
        # 1) entera (si el gancho ya la mostró entera, se salta: queda el rebobinado y la repetición)
        if not ya:
            self.pieza("clave", ["-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(cid)],
                       "[0:v]%s%s,%s[b]" % (gris, P.MARCA, P.karaoke(self.palabras(cid), d, h, size=60)))
        # 2) rebobinado
        rd = min(2.8, h - rep_d)
        self.pieza("clave-rebobina", ["-ss", "%.2f" % rep_d, "-t", "%.2f" % rd, "-i", self.video(cid), "-f", "lavfi", "-t", "0.7", "-i",
                                      "anullsrc=r=%d:cl=stereo" % SR],
                   "[0:v]reverse,setpts=PTS/4,fps=%d,%seq=saturation=0.4:contrast=1.3,noise=alls=25:allf=t,"
                   "drawtext=fontfile=%s:text='◀◀':fontsize=90:fontcolor=white:borderw=6:bordercolor=black:x=60:y=60[b]" % (FPS, gris, F),
                   None, [("rebobina", 0.0)], audio="1:a", dur=0.7)
        # 3) zoom a la cara + la frase otra vez, subtítulo grande
        d = rep_d
        cx, cy, cw = self.cara(cid, (d + h) / 2)
        z = 1.7
        wz, hz = int(W / z) // 2 * 2, int(H / z) // 2 * 2
        x, y = max(0, min(W - wz, cx - wz // 2)), max(0, min(H - hz, cy - hz // 2))
        self.pieza("clave-zoom", ["-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(cid)],
                   "[0:v]%scrop=%d:%d:%d:%d,scale=%d:%d,setsar=1,%s,%s[b]" % (gris, wz, hz, x, y, W, H, P.MARCA,
                                                                          P.karaoke(self.palabras(cid), d, h, size=78, y="h-190")),
                   None, [("whoosh", 0.0)])

    def globo(self, cid, g, d, h):
        """Globo de pensamiento o de diálogo que sale de la cabeza (pip, tiempo de lectura, sin tapar la prueba)."""
        texto = limpio(g.get("texto")).upper()
        if not texto:
            return None, []
        t0 = max(0.3, min(h - d - 1.0, float(g.get("en_seg", d + 1.0)) - d))
        lect = min(h - d - t0, A.tiempo_lectura(texto) + 0.3)
        cx, cy, cw = self.cara(cid, d + t0)
        cabeza = (cx + int(cw * 0.35), max(40, cy - int(cw * 0.55)))
        lineas = [(l, 34, (20, 20, 20, 255)) for l in self._partir(texto, 18)]
        png, punta = A.globo_en_cabeza(os.path.join(self.tmp, "globo_%d.png" % len(P.segs)), g.get("tipo") or "pensamiento",
                                       lineas, cabeza, W, H)
        gi = Image.open(png).convert("RGBA")
        gw, gh = gi.size

        def dib(im, dd, t):
            if not (t0 <= t <= t0 + lect):
                return
            k = back((t - t0) / 0.25) if t < t0 + 0.25 else (max(0.05, (t0 + lect - t) / 0.18) if t > t0 + lect - 0.18 else 1.0)
            k = max(0.05, min(1.15, k))
            sw, sh = max(2, int(gw * k)), max(2, int(gh * k))
            g2 = gi.resize((sw, sh))
            im.alpha_composite(g2, (int(cabeza[0] - punta[0] * k), int(cabeza[1] - punta[1] * k)))
        return dib, [("pip", t0)]

    def rebobinar(self, b):
        cid = b["clip"]; d, h = self.rango(cid, b.get("desde"), b.get("hasta"))
        # 0,7 s de rebobinado (el tramo al revés, rápido, con rayas) y después SU frase otra vez
        rd = min(2.8, h - d)
        self.pieza("rebobina", ["-ss", "%.2f" % d, "-t", "%.2f" % rd, "-i", self.video(cid), "-f", "lavfi", "-t", "0.7", "-i",
                                "anullsrc=r=%d:cl=stereo" % SR],
                   "[0:v]reverse,setpts=PTS/4,fps=%d,eq=saturation=0.4:contrast=1.3,noise=alls=25:allf=t,"
                   "drawtext=fontfile=%s:text='◀◀':fontsize=90:fontcolor=white:borderw=6:bordercolor=black:x=60:y=60[b]" % (FPS, F),
                   None, [("rebobina", 0.0)], audio="1:a", dur=0.7)
        self.pieza("repite", ["-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(cid)],
                   "[0:v]%s%s,%s[b]" % ("hue=s=0,eq=contrast=1.08," if self.opositor(cid) else "", P.MARCA,
                                        P.karaoke(self.palabras(cid), d, h, size=60)))

    def voz(self, b, k):
        texto = (b.get("texto") or "").strip()
        if not texto:
            return
        clave = "v%02d" % k
        P.LOCUCION = {clave: texto}
        vo, ti = P.voces()
        dv = P.dur(vo[clave])
        imgs = [x for x in (b.get("imagenes") or []) if isinstance(x, str) and x.strip()]
        if imgs:
            # 15/12 (dueño): la refutación va sobre imágenes de lo que dice el guion, cambiando cada ~3 s
            fondo_v = self.broll(imgs, dv, clave)
            # dueño 15/12 ("se corta la voz en off"): si el fondo queda corto, se congela el último cuadro; la voz nunca se corta
            self.pieza("voz", ["-i", fondo_v, "-i", vo[clave]],
                       "[0:v]tpad=stop_mode=clone:stop_duration=%.2f,%s,%s[b]" % (dv, P.MARCA, P.karaoke(ti[clave], 0, dv + 1, size=54)),
                       None, [], audio="1:a", dur=dv + 0.25)
            return
        fondo = b.get("fondo_clip") if b.get("fondo_clip") in self.cat else self.ultimo
        if fondo:
            seg = max(0.0, float(self.cat[fondo].get("dur") or 6) / 2 - dv / 2)
            ins = ["-ss", "%.2f" % seg, "-i", self.video(fondo), "-i", vo[clave]]
            vf = "[0:v]trim=duration=%.2f,setpts=PTS-STARTPTS,eq=brightness=-0.06:saturation=0.8,%s,%s[b]" % (dv, P.MARCA, P.karaoke(ti[clave], 0, dv + 1, size=54))
            # si el fondo es más corto que la voz, se congela el último cuadro (tpad), el video no queda negro
            vf = vf.replace("setpts=PTS-STARTPTS,", "setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=%.2f," % dv)
        else:
            ins = ["-f", "lavfi", "-i", "color=c=0x101018:s=%dx%d:r=%d" % (W, H, FPS), "-i", vo[clave]]
            vf = "[0:v]%s,%s[b]" % (P.MARCA, P.karaoke(ti[clave], 0, dv + 1, size=54))
        self.pieza("voz", ins, vf, None, [], audio="1:a", dur=dv)

    # ------------------------------------------------------------------ imágenes para la voz en off
    PERSONAS_TOMAS = {"milei": "javier-milei", "trump": "donald-trump", "caputo": "luis-caputo", "bullrich": "patricia-bullrich",
                      "kicillof": "axel-kicillof", "cristina": "cristina-kirchner", "massa": "sergio-massa"}

    def _toma(self, desc):
        """Video HD de la persona que se nombra (tomas_hd/, solo las aprobadas)."""
        import glob, random
        from vl.comun import norm
        idx = {}
        try:
            idx = json.load(open(os.path.join(RAIZ, "tomas_hd", "indice.json"), encoding="utf-8"))
        except Exception:
            pass
        n = norm(desc)
        for clave, pid in self.PERSONAS_TOMAS.items():
            if clave in n:
                ops = [f for f in glob.glob(os.path.join(RAIZ, "tomas_hd", pid + "__*.mp4"))
                       if not (idx.get(os.path.basename(f)[:-4]) or {}).get("bloqueada")]
                if ops:
                    return random.Random(desc).choice(ops)
        return None

    def _escena(self, desc):
        """Foto aprobada de la biblioteca de escenas (escenas/aprobadas/<tema>/)."""
        import glob, random
        from vl.comun import norm
        n = norm(desc)
        for carp in sorted(glob.glob(os.path.join(RAIZ, "escenas", "aprobadas", "*"))):
            tema = os.path.basename(carp).replace("_", " ")
            if os.path.isdir(carp) and tema in n:
                fs = glob.glob(os.path.join(carp, "*.jpg"))
                if fs:
                    return random.Random(desc).choice(fs)
        return None

    def _generar(self, desc):
        """Foto creada con IA (Cloudflare FLUX), estilo foto periodística; queda guardada para no repetir el gasto."""
        import base64, requests
        carp = os.path.join(RAIZ, "_montaje", "_broll"); os.makedirs(carp, exist_ok=True)
        dst = os.path.join(carp, hashlib.sha1(desc.encode()).hexdigest()[:16] + ".jpg")
        if os.path.exists(dst):
            return dst
        cuenta, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(), os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
        if not cuenta or not token:
            return None
        from fx.caricaturas import MODELO
        # hoja de ruta v2: nunca personas inventadas: lo generado es solo el lugar o el objeto, sin gente
        prompt = (desc + ". Professional news photograph of the place or object only, NO people, no faces, no hands, "
                  "photorealistic, natural light, sharp focus, 16:9, no text, no watermark, no logos, no flags")
        try:
            r = requests.post("https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s" % (cuenta, MODELO),
                              headers={"Authorization": "Bearer " + token}, timeout=120,
                              files={"prompt": (None, prompt), "width": (None, "1024"), "height": (None, "576")})
            if r.status_code >= 400:
                print("broll: Cloudflare %d %s" % (r.status_code, r.text[:120])); return None
            if r.headers.get("content-type", "").startswith("image/"):
                datos = r.content
            else:
                j = r.json(); datos = base64.b64decode((j.get("result") or {}).get("image") or j.get("image"))
            open(dst, "wb").write(datos)
            return dst
        except Exception as e:
            print("broll: %s" % str(e)[:150]); return None

    def broll(self, descs, dur, clave, paso=3.0):
        """Fondo de la voz en off: una imagen o toma por cada ~3 s (video de la persona si la hay; si no, escena aprobada;
        si no, foto creada con IA; si no, una foto de Milei). Zoom lento en las fotos; cortes secos."""
        import glob
        n = max(1, int(math.ceil(dur / paso)))
        partes = []
        for i in range(n):
            desc = descs[i % len(descs)]
            if re.match(r"^clip-[\w-]+@", desc):          # a veces la sala lo escribe sin el "clip:"
                desc = "clip:" + desc
            seg = min(paso, dur - i * paso) + 0.04
            out = os.path.join(self.tmp, "br_%s_%02d.mp4" % (clave, i))
            if desc.startswith("clip:"):
                # imagen real del hecho (el propio material del tema): prioridad 1 de la hoja de ruta
                try:
                    ref, _, tramo = desc[5:].partition("@")
                    a_, _, b_ = tramo.partition("-")
                    a_ = float(a_ or 0) + (i // len(descs)) * paso
                    P.sh(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % a_, "-i", self.video(ref.strip()), "-t", "%.2f" % seg, "-an",
                          "-vf", "tpad=stop_mode=clone:stop_duration=%.2f,%s" % (seg, "hue=s=0" if self.opositor(ref.strip()) else "null"),
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])
                    partes.append(out)
                    continue
                except Exception as ex:
                    print("broll clip: %s" % str(ex)[:120])
            toma = self._toma(desc)
            img = None if toma else self._escena(desc)
            if not toma and not img:
                # 15/12: lugares genéricos creados por IA no dicen nada; va una escena real del propio tema
                # dueño 15/12: la refutación nunca va sobre el estudio opositor: solo clips en color (afines/realidad)
                tema = [c for c in (self.esc_clips_tema or []) if c in self.cat and not self.opositor(c)]
                if tema:
                    ref = tema[i % len(tema)]
                    a_ = 1.0 + 3.0 * (i // len(tema))
                    P.sh(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % a_, "-i", self.video(ref), "-t", "%.2f" % seg, "-an",
                          "-vf", "tpad=stop_mode=clone:stop_duration=%.2f" % seg, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])
                    partes.append(out)
                    continue
            if not toma and not img:
                fs = sorted(glob.glob(os.path.join(RAIZ, "fotos", "_auto", "auto-javier-milei*.jpg")))
                img = fs[i % len(fs)] if fs else None
            if toma:
                dtoma = self.largo(toma, "v") or 6.0
                ini = (0.5 + 3.1 * i) % max(0.5, dtoma - seg - 0.2) if dtoma > seg + 0.7 else 0.0
                P.sh(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % ini, "-i", toma, "-t", "%.2f" % seg, "-an", "-vf",
                      "crop=iw:ih*0.80:0:0,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d" % (W, H, W, H, FPS),
                      "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])
                if self.largo(out, "v") < seg - 0.3:      # toma corta: se repite
                    P.sh(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", toma, "-t", "%.2f" % seg, "-an", "-vf",
                          "crop=iw:ih*0.80:0:0,scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d" % (W, H, W, H, FPS),
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])
            elif img:
                fr = int(seg * FPS) + 1
                z0, z1 = (1.0, 1.12) if i % 2 == 0 else (1.12, 1.0)
                P.sh(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", img, "-t", "%.2f" % seg, "-vf",
                      "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
                      "zoompan=z='%.3f+(%.3f)*on/%d':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=%dx%d:fps=%d,setsar=1"
                      % (W * 2, H * 2, W * 2, H * 2, z0, z1 - z0, fr, W, H, FPS),
                      "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", out])
            else:
                P.sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x101018:s=%dx%d:r=%d" % (W, H, FPS),
                      "-t", "%.2f" % seg, "-c:v", "libx264", out])
            partes.append(out)
        lista = os.path.join(self.tmp, "br_%s.txt" % clave)
        open(lista, "w").write("".join("file '%s'\n" % x for x in partes))
        dst = os.path.join(self.tmp, "br_%s.mp4" % clave)
        P.sh(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-t", "%.2f" % dur,
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", dst])
        return dst

    def placa(self, b):
        """Placas de la guía v5.2 (fx/placas.py): prontuario (formato B), salto de fecha (formato C) o dato/pronóstico."""
        from fx import placas as PL
        out = os.path.join(self.tmp, "placa_%02d.mp4" % len(P.segs))
        tipo = b.get("placa")
        if tipo == "prontuario":
            cid = b.get("cara_clip")
            if cid not in self.cat:
                return
            seg = float(b.get("cara_seg") or 1.0)
            foto = out + ".jpg"
            im = None
            try:   # dueño 15/12 ("la foto de Duggan no se ve bien"): Gemini elige el cuadro con la cara nítida y la encuadra
                from fx import portadas as PO
                im = PO._cuadro_de({"clip": cid, "persona": b.get("nombre") or self.quien(cid)[0], "retrato": True,
                                    "expresion": "la cara de frente o de tres cuartos, nítida, sin micrófono ni manos tapándola"},
                                   "cara nítida", self.cat, self.video)
            except Exception as ex:
                print("placa cara: %s" % str(ex)[:120])
            if im is not None:
                im.save(foto)
            else:
                PL.cara_de_cuadro(self.video(cid), seg, foto)
                cx, cy, cw = self.cara(cid, seg)
                im = Image.open(foto)                       # recorte alrededor de la cara elegida
                x0, y0 = max(0, cx - int(cw * 1.6)), max(0, cy - int(cw * 1.3))
                im.crop((x0, y0, min(im.width, x0 + int(cw * 3.2)), min(im.height, y0 + int(cw * 4.0)))).save(foto)
            PL.placa_prontuario(out, foto, b.get("nombre") or self.quien(cid)[0], b.get("cargo") or "",
                                [(str(x[0]), str(x[1])) for x in (b.get("puntos") or []) if len(x) >= 2][:2 if b.get("corta") else 4],
                                b.get("fuentes") or "")
        elif tipo == "fecha":
            fondo = None
            if b.get("fondo_clip") in self.cat:
                fondo = PL.cara_de_cuadro(self.video(b["fondo_clip"]), float(b.get("fondo_seg") or 1.0), out + ".jpg")
            PL.placa_fecha(out, b.get("fecha") or "", b.get("subtitulo") or "", fondo=fondo)
        else:
            PL.placa_texto(out, b.get("titulo") or "", b.get("texto") or "", b.get("fuente") or "")
        dst = os.path.join(self.tmp, "s%02d-placa.mp4" % len(P.segs))
        lectura = b.get("voz") or (("%s. %s" % (b.get("titulo") or "", b.get("texto") or "")).replace("\n", ". ") if tipo == "texto" else "")
        if lectura.strip(" ."):
            # dueño 15/12: la placa de texto (la última redacción) la lee la voz en off
            clave = "pl%02d" % len(P.segs)
            P.LOCUCION = {clave: limpio(lectura)}
            vo, _ti = P.voces()
            dv = P.dur(vo[clave]) + 0.4
            P.sh(["ffmpeg", "-v", "error", "-y", "-i", out, "-i", vo[clave], "-filter_complex",
                  "[0:v]scale=%d:%d,setsar=1,fps=%d,tpad=stop_mode=clone:stop_duration=%.2f[v];[1:a]apad[a]" % (W, H, FPS, dv),
                  "-map", "[v]", "-map", "[a]", "-t", "%.2f" % max(dv, P.dur(out))] + P.ENC + [dst])
            self.igualar(dst)
            P.segs.append(dst)
            return
        P.sh(["ffmpeg", "-v", "error", "-y", "-i", out, "-vf", "scale=%d:%d,setsar=1,fps=%d" % (W, H, FPS)] + P.ENC + [dst])
        self.igualar(dst)
        P.segs.append(dst)

    def cartel(self, b):
        ap = b.get("aparicion"); texto = limpio(b.get("texto_aparicion"))
        if not texto:
            return
        fondo = b.get("fondo_clip") if b.get("fondo_clip") in self.cat else self.ultimo
        lect = A.tiempo_lectura(texto) + 0.8
        if ap == "antes_despues":
            izq, _, der = texto.partition("|")
            def dib(im, d, t):
                k = ease(t / 0.4)
                d.rectangle((0, 0, int(W / 2 * k), H), fill=(25, 25, 25, 235))
                d.rectangle((W - int(W / 2 * k), 0, W, H), fill=(20, 20, 20, 200))
                if k >= 1:
                    d.rectangle((W // 2 - 4, 0, W // 2 + 4, H), fill=AMA)
                    d.text((50, 120), "ANTES", font=fA(60), fill=(170, 170, 170, 255))
                    d.text((W // 2 + 50, 120), "AHORA", font=fA(60), fill=AMA)
                    for col, x, txt_, c_ in ((0, 50, izq, ROJO), (1, W // 2 + 50, der, VERDE)):
                        y = 240
                        for linea in self._partir(txt_.strip().upper(), 15):
                            d.text((x, y), linea, font=fA(58), fill=c_, stroke_width=4, stroke_fill=NEG); y += 72
            sonidos = [("whoosh", 0.0), ("golpe", 0.45)]
        else:   # ultimo_momento
            def dib(im, d, t):
                k = ease(t / 0.4)
                x = int(-W + W * k)
                d.rectangle((x, 470, x + W, 610), fill=(200, 20, 30, 240))
                d.rectangle((x, 470, x + 330, 525), fill=BLA)
                d.text((x + 16, 473), "ÚLTIMO MOMENTO", font=fA(44), fill=(200, 20, 30, 255))
                linea = texto.upper()
                sz = 52
                while d.textlength(linea, font=fA(sz)) > W - 60 and sz > 28:
                    sz -= 2
                d.text((x + 22, 534), linea, font=fA(sz), fill=BLA)
            sonidos = [("jingle", 0.3)]
        capa = self.capas("cartel", lect, dib)
        if fondo:
            ins = ["-ss", "%.2f" % max(0.0, float(self.cat[fondo].get("dur") or 4) - lect - 0.5), "-i", self.video(fondo)]
            vf = "[0:v]tpad=stop_mode=clone:stop_duration=%.2f,%s[b]" % (lect, P.MARCA)
            audio = "0:a"
        else:
            ins = ["-f", "lavfi", "-i", "color=c=0x101018:s=%dx%d:r=%d" % (W, H, FPS)]
            vf = "[0:v]%s[b]" % P.MARCA
            ins += ["-f", "lavfi", "-t", "%.2f" % lect, "-i", "anullsrc=r=%d:cl=stereo" % SR]
            audio = "1:a"
        self.pieza("cartel", ins, vf, capa, sonidos, audio=audio if fondo is None else "0:a", dur=lect)

    @staticmethod
    def _partir(texto, n):
        out, l = [], ""
        for w in texto.split():
            if len(l) + len(w) + 1 > n and l:
                out.append(l); l = w
            else:
                l = (l + " " + w).strip()
        return out + ([l] if l else [])

    def remate(self, r):
        cid = r.get("clip")
        if cid not in self.cat:
            return
        d, h = self.rango(cid, r.get("desde"), r.get("hasta"))
        texto = limpio(r.get("texto_cartel")).upper()[:40]
        extra = 1.6 if texto else 0.4
        capa = None
        if texto:
            t0 = h - d + 0.1
            def dib(im, dd, t):
                if t < t0:
                    return
                k = back((t - t0) / 0.25)
                sz = max(1, int(54 * min(1, k)))
                tw = dd.textlength(texto, font=fA(sz))
                dd.rounded_rectangle(((W - tw) / 2 - 24, 190 - 14, (W + tw) / 2 + 24, 190 + sz + 22), 14, fill=(0, 0, 0, 190))
                dd.text(((W - tw) / 2, 190), texto, font=fA(sz), fill=AMA)
            capa = self.capas("remate", h - d + extra, dib)
        self.pieza("remate", ["-ss", "%.2f" % d, "-t", "%.2f" % (h - d), "-i", self.video(cid)],
                   "[0:v]%stpad=stop_mode=clone:stop_duration=%.2f,%s,%s[b]" % ("hue=s=0," if self.opositor(cid) else "", extra, P.MARCA,
                                                                    P.karaoke(self.palabras(cid), d, h, size=60)),
                   capa, [("ding", h - d + 0.1)] if texto else [], audio="0:a", dur=h - d + extra)
        # el audio del clip es más corto que el video (tpad): se rellena para el concat
        pass

    # ------------------------------------------------------------------ todo
    def recortar_critica(self, e, tope=0.40):
        """Dueño 15/12: no dejar que critiquen largamente al gobierno. Si los clips de la oposición pasan el 40 % de lo
        planeado, salen primero los bloques opositores más largos (nunca el gancho ni el momento clave)."""
        bl = e.get("bloques") or []

        def dur(b):
            try:
                return min(10.0, float(b.get("hasta") or 0) - float(b.get("desde") or 0))
            except Exception:
                return 0.0
        def es_op(b):
            return b.get("tipo") == "clip" and b.get("clip") in self.cat and self.opositor(b["clip"])
        total = lambda: sum(dur(b) if b.get("tipo") in ("clip", "rebobinar") else 4.0 for b in bl) + 12.0
        while True:
            ops = [b for b in bl if es_op(b)]
            if len(ops) <= 1 or sum(dur(b) for b in ops) <= tope * total():
                break
            sale = max(ops, key=dur)
            print("crítica larga: sale el bloque %s %s-%s" % (sale.get("clip"), sale.get("desde"), sale.get("hasta")))
            bl.remove(sale)
        e["bloques"] = bl

    def armar(self, salida):
        P.recursos()
        e = self.esc
        self.recortar_critica(e)
        self.ultimo = None
        vistos = set()
        self.esc_imagenes = [x for b in (e.get("bloques") or []) for x in (b.get("imagenes") or []) if isinstance(x, str)]
        g0 = e.get("gancho") or {}
        self.esc_clips_tema = [x for x in [(g0.get("golpe") or {}).get("clip")] + [b.get("clip") for b in (e.get("bloques") or [])] if x]
        self.gancho(e.get("gancho") or {})
        g = (e.get("gancho") or {})
        if isinstance(e.get("momento_clave"), dict):
            try:
                self.momento_clave(e["momento_clave"])
            except Exception as ex:
                print("momento clave no se pudo armar: %s" % str(ex)[:300])
        self.ultimo = ((g.get("golpe") or {}).get("clip")) or ((g.get("planteo") or {}).get("clip"))
        for k, b in enumerate(e.get("bloques") or []):
            try:
                t = b.get("tipo")
                if t == "clip" and b.get("clip") in self.cat:
                    self.clip(b, b["clip"] not in vistos); vistos.add(b["clip"]); self.ultimo = b["clip"]
                elif t == "rebobinar" and b.get("clip") in self.cat:
                    self.rebobinar(b)
                elif t == "voz":
                    self.voz(b, k)
                elif t == "cartel":
                    self.cartel(b)
                elif t == "placa":
                    self.placa(b)
            except Exception as ex:
                print("bloque %d (%s) no se pudo armar: %s" % (k + 1, b.get("tipo"), str(ex)[:300]))
        self.remate(e.get("remate") or {})
        # guía v5.2 §2.4: CTA en texto fijo (2,5 s) sobre el último cuadro, y después el logo animado
        cta = limpio(e.get("cta"))
        if cta:
            P.sh(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % max(0.0, P.dur(P.segs[-1]) * 0.3), "-i", P.segs[-1], "-frames:v", "1",
                  os.path.join(self.tmp, "fondo_cta.jpg")])
            lineas = self._partir(cta.upper(), 26)

            def dib(im, d, t):
                k = back(t / 0.3)
                d.rectangle((0, 0, W, H), fill=(0, 0, 0, 170))
                y = H // 2 - len(lineas) * 40
                for i, l in enumerate(lineas):
                    sz = max(1, int(62 * min(1, k)))
                    tw = d.textlength(l, font=fA(sz))
                    d.text(((W - tw) / 2, y), l, font=fA(sz), fill=AMA if i == 0 else BLA, stroke_width=5, stroke_fill=NEG)
                    y += 80
            capa = self.capas("cta", 2.6, dib)
            self.pieza("cta", ["-loop", "1", "-i", os.path.join(self.tmp, "fondo_cta.jpg"), "-f", "lavfi", "-t", "2.6", "-i",
                               "anullsrc=r=%d:cl=stereo" % SR], "[0:v]scale=%d:%d,setsar=1,fps=%d,%s[b]" % (W, H, FPS, P.MARCA),
                       capa, [("ding", 0.1)], audio="1:a", dur=2.6)
        # cierre: el logo animado
        P.sh(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.5", "-i", P.segs[-1], "-frames:v", "1", os.path.join(self.tmp, "fondo_fin.jpg")])
        P.cierre_logo(os.path.join(self.tmp, "fin"), 2.4, os.path.join(self.tmp, "fondo_fin.jpg"))
        P.run("cierre", ["-framerate", str(FPS), "-i", os.path.join(self.tmp, "fin_f/%03d.jpg"), "-f", "lavfi", "-t", "2.4", "-i",
                         "anullsrc=r=%d:cl=stereo" % SR, "-map", "0:v", "-map", "1:a", "-t", "2.4"])
        segs = list(P.segs)
        inp = []
        for x in segs:
            inp += ["-i", x]
        n = len(segs)
        from fx import portadas as PO
        logo_png = os.path.join(self.tmp, "logo_esquina.png")
        PO.logo_redondo(LOGO_TAM).save(logo_png)
        hasta_logo = sum(P.dur(x) for x in segs[:-1])        # todo menos el cierre (que ya es el logo animado)
        fc = ("".join("[%d:v][%d:a]" % (i, i) for i in range(n)) + "concat=n=%d:v=1:a=1[v0][a0];" % n +
              "[v0][%d:v]overlay=%d:%d:enable='lt(t,%.2f)'[v];" % (n + 1, LOGO_X, LOGO_Y, hasta_logo) +
              "[a0]asplit=2[voz][llave];[%d:a]aresample=%d,volume=0.30[mus];"
              "[mus][llave]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[musd];"
              "[voz][musd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]" % (n, SR))
        os.makedirs(os.path.dirname(salida), exist_ok=True)
        # guía v5.2 §4: portadas 16:9 y 9:16 con caras de cuadros de los clips (las elige Gemini por la expresión)
        try:
            from fx import portadas as PO
            mini = e.get("miniatura") or {}
            if isinstance(mini, dict) and mini.get("opositor"):
                print("PORTADAS", PO.portadas_del_video(os.path.dirname(salida), os.path.splitext(os.path.basename(salida))[0],
                                                        mini, self.video, self.cat))
        except Exception as ex:
            print("portadas: %s" % str(ex)[:200])
        P.sh(["ffmpeg", "-v", "error", "-y"] + inp + ["-stream_loop", "-1", "-i", P.MUSICA, "-loop", "1", "-i", logo_png,
                                                       "-filter_complex", fc, "-map", "[v]", "-map", "[a]"] + P.ENC +
             ["-movflags", "+faststart", "-t", "%.2f" % sum(P.dur(x) for x in segs), salida])
        return salida


def cara_pieza(m, video):
    """Centro y ancho (en el cuadro 1280x720) de la cara principal de una pieza: detector de caras y, si hay varias o
    ninguna, Gemini marca la de quien habla (box_2d)."""
    jpg = video + ".cara.jpg"
    try:
        P.sh(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % (P.dur(video) / 2), "-i", video, "-frames:v", "1", jpg])
        import cv2
        im = cv2.imread(jpg, cv2.IMREAD_GRAYSCALE)
        cc = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
        caras = cc.detectMultiScale(im, 1.1, 5, minSize=(60, 60))
        if len(caras) == 1:
            x, y, w, h = caras[0]
            return int(x + w / 2), int(y + h / 2), int(w)
        import base64
        from fx import ia
        from vl.comun import cfg
        j, _ = ia.llamar(cfg(), [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(open(jpg, "rb").read()).decode()}},
                                 {"text": "Cuadro de un video. Marcá la CARA de la persona principal (la que habla o la protagonista) "
                                          'en box_2d [ymin, xmin, ymax, xmax] normalizado 0-1000. Si no hay personas: {"box_2d": null}. '
                                          'JSON: {"box_2d": [...]}'}], tipo="texto", temperatura=0.1, timeout=60)
        if isinstance(j, list):
            j = j[0]
        if j.get("box_2d"):
            y0, x0, y1, x1 = [float(v) / 1000 for v in j["box_2d"]]
            return int((x0 + x1) / 2 * W), int((y0 + y1) / 2 * H), int((x1 - x0) * W)
    except Exception as e:
        print("cara_pieza: %s" % str(e)[:120])
    return W // 2, int(H * 0.4), 140


def armar_vertical(esc, nombre, salida, portada=None, tope=75.0):
    """Guía v5.1 §3: vertical 9:16 de 45-75 s, armada para el celular (no el horizontal recortado):
    las piezas se vuelven a armar SIN subtítulos y se componen en 1080x1920: título fijo arriba (el gancho de la portada),
    ventana con la escena centrada en la cara de quien habla, subtítulo karaoke GRANDE debajo, franja de abajo libre
    (botones de la app). Si pasa de 'tope', salen primero los clips más largos del medio (nunca gancho, momento clave,
    placa, remate ni el cierre). Arranca con la portada 9:16 (0,9 s)."""
    m = Montaje(esc, nombre + "-v")
    kar = {"ult": None}
    original = P.karaoke

    def capturar(pal, desde=0.0, hasta=None, por=4, size=58, y=None):
        kar["ult"] = (pal, desde, hasta)
        return "null"
    meta = {}
    pieza_orig = m.pieza

    def pieza(nombre_p, *a, **k):
        # el karaoke se pide al armar el filtro, ANTES de llamar a pieza: se toma lo último capturado y se limpia después
        out = pieza_orig(nombre_p, *a, **k)
        meta[out] = {"kar": kar["ult"], "tipo": nombre_p}
        kar["ult"] = None
        return out
    m.pieza = pieza
    P.karaoke = capturar
    try:
        m.armar(os.path.join(m.tmp, "horizontal-sin-subtitulos.mp4"))
    finally:
        P.karaoke = original
    segs = list(P.segs)
    durs = {x: P.dur(x) for x in segs}
    fijos = ("gancho", "clave", "placa", "remate", "cta", "cierre")
    elegibles = [x for x in segs if not any(k in os.path.basename(x) for k in fijos)]
    while sum(durs.values()) > tope and len(elegibles) > 2:
        mayor = max(elegibles, key=lambda x: durs[x])
        elegibles.remove(mayor); segs.remove(mayor); durs.pop(mayor)
    # composición vertical de cada pieza
    VW, VH = 1080, 1920
    mini = esc.get("miniatura") or {}
    g = [mini["texto"]] if mini.get("texto") else (mini.get("gancho") or [mini.get("titular") or ""])
    pal_t = limpio(g[0] if g else "").upper().split()
    if len(g) == 1 and len(pal_t) > 3:     # una sola frase: se parte en dos renglones parejos
        corte = min(range(1, len(pal_t)), key=lambda i: abs(len(" ".join(pal_t[:i])) - len(" ".join(pal_t[i:]))))
        titulo, sub = " ".join(pal_t[:corte]), " ".join(pal_t[corte:])
    else:
        titulo = " ".join(pal_t)
        sub = limpio(g[1] if len(g) > 1 else "").upper()
    t1, t2 = P.tf(titulo or " "), P.tf(sub or " ")
    from fx import portadas as PO
    logo_v = os.path.join(m.tmp, "logo_v.png")
    PO.logo_redondo(130).save(logo_v)
    vsegs = []
    tarjetas = ("placa", "cartel", "cta", "cierre", "logo", "fecha", "texto", "remate")
    for i, x in enumerate(segs):
        k = (meta.get(x) or {}).get("kar")
        tipo = (meta.get(x) or {}).get("tipo") or os.path.basename(x)
        P.W, P.H = VW, VH                      # el karaoke se centra en el ancho del celular
        try:
            sub_f = original(k[0], k[1], k[2], size=80, y=1500) if k else "null"   # debajo del pecho (modo pauta) y arriba de los botones
        finally:
            P.W, P.H = W, H
        out = os.path.join(m.tmp, "v%02d.mp4" % i)
        cierre = "cierre" in os.path.basename(x)
        es_tarjeta = any(t in tipo for t in tarjetas) or not (meta.get(x) or {}).get("tipo")
        titulo_f = ("drawbox=x=0:y=150:w=%d:h=200:color=black@0.55:t=fill,"
                    "drawtext=fontfile=%s:textfile=%s:expansion=none:fontsize=96:fontcolor=0xFFD400:borderw=7:bordercolor=black:"
                    "x=(w-text_w)/2:y=165,"
                    "drawtext=fontfile=%s:textfile=%s:expansion=none:fontsize=84:fontcolor=0xFFD400:borderw=7:bordercolor=black:"
                    "x=(w-text_w)/2:y=262" % (VW, F, t1, F, t2))
        if es_tarjeta:
            # placas, carteles y cierre: pensados en 16:9 → entran enteros, sobre su propio fondo desenfocado
            base = ("[0:v]split[a][b];[a]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,boxblur=30:2,eq=brightness=-0.3[bg];"
                    "[b]crop=iw*0.86:ih*0.86,scale=1080:-2[fg];[bg][fg]overlay=0:(H-h)/2" % (VW, VH, VW, VH))
            fc = base + ("" if cierre else "," + titulo_f) + ",%s[v1];%s,setsar=1,fps=%d[v]" % (
                sub_f, "[v1]null" if cierre else "[v1][1:v]overlay=34:34", FPS)
        else:
            # dueño 15/12 ("es un mal recorte"): pantalla completa 9:16 centrada en la cara de quien habla, no una ventanita
            cx, cy, cw = cara_pieza(m, x)
            ch = int(max(440, min(720, cw * 5.2)))
            cwid = int(ch * 9 / 16)
            x0 = int(max(0, min(W - cwid, cx - cwid / 2)))
            y0 = int(max(0, min(H - ch, cy - ch * 0.40)))
            fc = ("[0:v]crop=%d:%d:%d:%d,scale=%d:%d:flags=lanczos,eq=contrast=1.04:saturation=1.05,%s,%s[v1];"
                  "[v1][1:v]overlay=34:34,setsar=1,fps=%d[v]" % (cwid, ch, x0, y0, VW, VH, titulo_f, sub_f, FPS))
        extra = [] if cierre else ["-loop", "1", "-i", logo_v]      # guía v5.2: logo arriba a la izquierda (no en el cierre)
        P.sh(["ffmpeg", "-v", "error", "-y", "-i", x] + extra + ["-filter_complex", fc, "-map", "[v]", "-map", "0:a",
              "-t", "%.3f" % P.dur(x)] + P.ENC + [out])
        vsegs.append(out)
    if portada and os.path.exists(portada):
        pv = os.path.join(m.tmp, "v_portada.mp4")
        P.sh(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", "0.9", "-i", portada, "-f", "lavfi", "-t", "0.9", "-i",
              "anullsrc=r=%d:cl=stereo" % SR, "-vf", "scale=%d:%d,setsar=1,fps=%d" % (VW, VH, FPS), "-shortest"] + P.ENC + [pv])
        vsegs.insert(0, pv)
    inp = []
    for x in vsegs:
        inp += ["-i", x]
    n = len(vsegs)
    fc = ("".join("[%d:v][%d:a]" % (i, i) for i in range(n)) + "concat=n=%d:v=1:a=1[v][a0];" % n +
          "[a0]asplit=2[voz][llave];[%d:a]aresample=%d,volume=0.30[mus];"
          "[mus][llave]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[musd];"
          "[voz][musd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]" % (n, SR))
    P.sh(["ffmpeg", "-v", "error", "-y"] + inp + ["-stream_loop", "-1", "-i", P.MUSICA, "-filter_complex", fc,
                                                   "-map", "[v]", "-map", "[a]"] + P.ENC + ["-movflags", "+faststart", salida])
    return salida


def ultima_sala():
    """La escaleta del último pedido a la sala (datos/sala/pedido.json); en un checkout de GitHub las fechas de los
    archivos son todas iguales, así que no sirve buscar 'el más nuevo'."""
    import glob
    ped = os.path.join(RAIZ, "datos", "sala", "pedido.json")
    if os.path.exists(ped):
        f = os.path.join(RAIZ, "datos", "sala", json.load(open(ped, encoding="utf-8"))["nombre"] + ".json")
        if os.path.exists(f):
            return f
    fs = [f for f in glob.glob(os.path.join(RAIZ, "datos", "sala", "*.json"))
          if os.path.basename(f) not in ("lecciones.json", "aportes.json", "usados.json", "pedido.json")]
    return max(fs, key=os.path.getmtime) if fs else None


def main():
    ruta = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != "ultima" else ultima_sala()
    d = json.load(open(ruta, encoding="utf-8"))
    esc = d.get("final") or d
    if d.get("control_final"):
        # guía v5.2 §8: si algo no pasa el control, no se arma (y menos se manda)
        print("NO SE ARMA: la escaleta no pasó el control: %s" % "; ".join(d["control_final"]))
        return
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    salida = sys.argv[2] if len(sys.argv) > 2 else os.path.join(RAIZ, "datos", "pruebas", "informe-%s.mp4" % nombre)
    out = Montaje(esc, nombre).armar(salida)
    print("LISTO", out, "%.1f s" % P.dur(out))
    try:   # guía v5.2: las dos versiones
        vert = salida.replace(".mp4", "-vertical.mp4")
        portada = os.path.join(os.path.dirname(salida), os.path.splitext(os.path.basename(salida))[0] + "-portada-9x16.jpg")
        armar_vertical(esc, nombre, vert, portada)
        print("LISTO VERTICAL", vert, "%.1f s" % P.dur(vert))
    except Exception as ex:
        import traceback; traceback.print_exc()
        print("vertical: %s" % str(ex)[:300])
    try:   # dueño 15/12: él aprueba por mail (un Issue de GitHub con los videos y las portadas; responde el mail)
        from fx import aprobacion
        aprobacion.enviar(nombre, d, salida)
    except Exception as ex:
        import traceback; traceback.print_exc()
        print("aprobación: %s" % str(ex)[:300])


if __name__ == "__main__":
    main()
