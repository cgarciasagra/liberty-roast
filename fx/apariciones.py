# -*- coding: utf-8 -*-
"""
APARICIONES · los elementos que "saltan" encima del video (globos, pensamientos, stickers, flechas, medidores)
===========================================================================================================
Reglas del dueño (14/12):
  1. El globo de la pauta y la nube de pensamiento SALEN DE LA CABEZA del que habla: la punta de la colita (o la última
     burbujita) se clava en un punto de su cabeza, y el globo crece DESDE ese punto. Nunca le tapa la cara.
  2. Toda aparición suena: un "pip" (o su sonido propio) en el instante en que aparece.
  3. Entran con rebote (crecen de 0 a 110% y vuelven a 100% en 0,25 s), laten suave mientras están y se van achicándose.
  5. TIEMPO PARA LEER: todo texto que aparece queda en pantalla lo suficiente para leerlo (ver tiempo_lectura).
  4. Nada sale del cuadro: si el globo no entra del lado pedido, se da vuelta (colita del otro lado).

Uso (ffmpeg):
    png, punta = globo_png(destino, "dialogo", lineas, ...)      # punta = (x, y) de la colita dentro del PNG
    filtro = overlay_pop(idx_entrada, png, punta, cabeza=(x, y), t0, t1, ancho_cuadro, alto_cuadro)
    sonido = pip_en(t0)   → lista de (wav, segundo) para mezclar
"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = os.path.join(RAIZ, "motor/fuentes/anton.ttf")
AMARILLO, ROJO, NEGRO, BLANCO = (255, 212, 0, 255), (208, 30, 30, 255), (0, 0, 0, 255), (255, 255, 255, 255)
SR = 44100


def tiempo_lectura(texto, minimo=2.5):
    """Segundos que un texto tiene que quedar en pantalla para que se lea tranquilo: ~3 palabras por segundo
    + 1,2 s para que el ojo lo encuentre (regla del dueño, 14/12: "debe dejarse tiempo para que se lo lea")."""
    return max(minimo, round(len(str(texto).split()) / 3.0 + 1.2, 2))


def _f(z):
    return ImageFont.truetype(F, z)


def globo_png(destino, tipo, lineas, etiqueta=None, fuente=None, ancho=340, lado="izquierda", escala=1.0):
    """Dibuja el globo y devuelve (ruta, (x_punta, y_punta)).
    tipo: "dialogo" (cuadro amarillo, colita en punta) o "pensamiento" (nube blanca con burbujitas).
    lado = dónde está la cabeza respecto del globo:
      "izquierda": abajo a la izquierda (el globo queda arriba a la derecha de la cabeza)
      "derecha":   abajo a la derecha
      "costado_izq": a la izquierda, a la altura del globo (el globo queda AL COSTADO, para cuando arriba no hay lugar)
      "costado_der": a la derecha, a la altura del globo"""
    ancho = int(ancho * escala)
    lineas = [(t, int(z * escala), c) for t, z, c in lineas]
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    for i, (t, z, c) in enumerate(lineas):                       # que cada renglón entre en el globo
        while d0.textlength(t, font=_f(z)) > ancho - 40 and z > 12:
            z -= 2
        lineas[i] = (t, z, c)
    alto = 22 + (int(36 * escala) if etiqueta else 0) + sum(z + 6 for _, z, _ in lineas) + (int(24 * escala) if fuente else 0) + 8
    cola = int(100 * escala)
    x0 = y0 = cola + 12
    W_, H_ = ancho + 2 * cola + 24, alto + 2 * cola + 24
    im = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fondo = BLANCO if tipo == "pensamiento" else AMARILLO
    # punta de la colita y su base sobre el borde del globo
    if lado == "izquierda":
        punta, b1, b2 = (x0 - cola * .8, y0 + alto + cola * .85), (x0 + 30, y0 + alto - 4), (x0 + 80, y0 + alto - 4)
    elif lado == "derecha":
        punta, b1, b2 = (x0 + ancho + cola * .8, y0 + alto + cola * .85), (x0 + ancho - 80, y0 + alto - 4), (x0 + ancho - 30, y0 + alto - 4)
    elif lado == "costado_izq":
        punta, b1, b2 = (x0 - cola, y0 + alto * .8 + cola * .25), (x0 + 4, y0 + alto * .45), (x0 + 4, y0 + alto * .8)
    else:
        punta, b1, b2 = (x0 + ancho + cola, y0 + alto * .8 + cola * .25), (x0 + ancho - 4, y0 + alto * .45), (x0 + ancho - 4, y0 + alto * .8)
    if tipo == "pensamiento":
        d.ellipse((x0 - 18, y0 - 4, x0 + ancho + 18, y0 + alto + 8), fill=fondo, outline=NEGRO, width=5)
        ox, oy = (b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2          # de la nube hacia la cabeza, burbujas cada vez más chicas
        for f_, r in ((0.32, 15), (0.64, 11), (0.92, 7)):
            cx, cy = ox + (punta[0] - ox) * f_, oy + (punta[1] - oy) * f_
            r = int(r * escala)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fondo, outline=NEGRO, width=4)
        tx = x0 + 20
    else:
        d.polygon([b1, b2, punta], fill=fondo, outline=NEGRO)
        d.line([b1, punta], fill=NEGRO, width=5); d.line([b2, punta], fill=NEGRO, width=5)
        d.rounded_rectangle((x0, y0, x0 + ancho, y0 + alto), int(16 * escala), fill=fondo, outline=NEGRO, width=5)
        # tapa la línea del borde donde nace la colita (para que se vea una sola pieza)
        if lado in ("izquierda", "derecha"):
            d.rectangle((min(b1[0], b2[0]) + 6, y0 + alto - 8, max(b1[0], b2[0]) - 6, y0 + alto + 2), fill=fondo)
        else:
            xx = x0 if lado == "costado_izq" else x0 + ancho
            d.rectangle((xx - 3, b1[1] + 8, xx + 3, b2[1] - 8), fill=fondo)
        tx = x0 + 16
    y = y0 + 12
    if etiqueta:
        z = int(22 * escala)
        w = d.textlength(etiqueta, font=_f(z))
        d.rounded_rectangle((tx - 4, y, tx + w + 12, y + z + 8), 6, fill=ROJO)
        d.text((tx + 4, y + 1), etiqueta, font=_f(z), fill=BLANCO); y += z + 14
    for t, z, c in lineas:
        d.text((tx, y), t, font=_f(z), fill=c); y += z + 6
    if fuente:
        z = int(16 * escala)
        d.text((x0 + ancho - 12 - d.textlength(fuente, font=_f(z)), y + 2), fuente, font=_f(z), fill=(70, 70, 70, 255))
    caja = im.getbbox()
    im = im.crop(caja)
    im.save(destino)
    return destino, (int(punta[0] - caja[0]), int(punta[1] - caja[1]))


def colocar(png, punta, cabeza, ancho_cuadro, alto_cuadro, margen=20):
    """Posición (x, y) del PNG para que la punta caiga en la cabeza. Si se sale del cuadro, devuelve None
    (hay que dibujarlo del otro lado o más chico)."""
    w, h = Image.open(png).size
    x, y = cabeza[0] - punta[0], cabeza[1] - punta[1]
    if x < margen or y < margen or x + w > ancho_cuadro - margen or y + h > alto_cuadro - margen:
        return None
    return x, y


def globo_en_cabeza(destino, tipo, lineas, cabeza, ancho_cuadro, alto_cuadro, **kw):
    """Arma el globo del lado que entre en el cuadro (primero arriba a la derecha de la cabeza, si no a la izquierda,
    si no más chico). Devuelve (png, punta)."""
    for escala in (1.0, 0.85, 0.7, 0.6):
        for lado in ("izquierda", "costado_izq", "derecha", "costado_der"):   # primero arriba-derecha de la cabeza, después al costado
            png, punta = globo_png(destino, tipo, lineas, lado=lado, escala=escala, **kw)
            if colocar(png, punta, cabeza, ancho_cuadro, alto_cuadro):
                return png, punta
    return png, punta


def overlay_pop(idx, png, punta, cabeza, t0, t1, etiqueta="g"):
    """Filtro ffmpeg: el globo CRECE DESDE LA CABEZA (la punta queda fija en la cabeza), rebota, late y se va.
    Se usa como:  ...[base]  +  overlay_pop(...)  →  sigue la cadena (la salida no lleva etiqueta)."""
    w0, h0 = Image.open(png).size
    fx, fy = punta[0] / w0, punta[1] / h0
    ent, sal = 0.25, 0.18
    # escala en el tiempo: rebote de entrada (back-out), latido suave, salida achicándose
    s = ("if(lt(t,{a}),0.02,if(lt(t,{a}+{e}),max(0.02,1+2.7*pow((t-{a})/{e}-1,3)+1.7*pow((t-{a})/{e}-1,2)),"
         "if(lt(t,{b}-{s_}),1+0.035*abs(sin(2*PI*1.6*(t-{a}))),max(0.02,({b}-t)/{s_}))))").format(a=t0, e=ent, b=t1, s_=sal)
    return ("[{e}0];[{i}:v]format=rgba,scale=w='max(2,trunc({w}*{s}/2)*2)':h='max(2,trunc({h}*{s}/2)*2)':eval=frame[{e}p];"
            "[{e}0][{e}p]overlay=x='{cx}-overlay_w*{fx}':y='{cy}-overlay_h*{fy}':enable='between(t,{a},{b})':eval=frame"
            ).format(e=etiqueta, i=idx, w=w0, h=h0, s=s, cx=cabeza[0], cy=cabeza[1], fx=round(fx, 4), fy=round(fy, 4), a=t0, b=t1)


def pip_wav(destino, tono=1400, dur=0.11):
    """El "pip" de cada aparición (propio, sin derechos): dos tonos cortos, el segundo más agudo."""
    t = np.arange(int(SR * dur)) / SR
    a = np.sin(2 * np.pi * tono * t) * np.exp(-18 * t)
    b = np.sin(2 * np.pi * tono * 1.5 * t) * np.exp(-18 * t)
    y = 0.18 * np.concatenate([a, np.zeros(int(SR * 0.02)), b])      # 14/12 (dueño): más bajo, que acompañe y no moleste
    _wav(destino, y)
    return destino


def pop_wav(destino):
    """Sonido de burbuja para la nube de pensamiento."""
    t = np.arange(int(SR * 0.16)) / SR
    f = 300 + 1500 * t / 0.16
    y = 0.25 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-12 * t)
    _wav(destino, y)
    return destino


def _wav(path, y):
    import wave
    y = np.clip(y, -1, 1)
    s = (np.stack([y, y], 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(s.tobytes())


def mezcla_sonidos(base, sonidos, primera_entrada):
    """Filtro de audio: suma a [base] cada (n_entrada, segundo). Devuelve el texto que termina en [a]."""
    if not sonidos:
        return ";[%s]anull[a]" % base
    partes, etiquetas = [], []
    for k, (n, seg) in enumerate(sonidos):
        partes.append("[%d:a]aresample=%d,adelay=%d|%d[s%d]" % (n, SR, int(seg * 1000), int(seg * 1000), k))
        etiquetas.append("[s%d]" % k)
    return ";" + ";".join(partes) + ";[%s]%samix=inputs=%d:duration=first:normalize=0[a]" % (base, "".join(etiquetas), len(sonidos) + 1)


# 14/12 (dueño): aprobadas TODAS menos el sticker/emoji que rebota ("poco logrado": no se usa).
# Y siempre: en el momento justo, del tamaño justo y medidas, para que no sature (ver DOSIS).
DOSIS = {
    "max_por_minuto": 2,          # Bendita: ~1,4 chistes por minuto; las apariciones acompañan, no tapan
    "nunca_dos_a_la_vez": True,   # una aparición por vez en pantalla (el karaoke no cuenta)
    "max_misma_por_informe": 1,   # cada recurso una vez por informe (el zoom brusco y el pensamiento, hasta 2)
    "excepciones": {"zoom_brusco": 2, "pensamiento": 2},
    "solo_si_suma": "cada aparición tiene que remarcar UN momento concreto (lo que dijo, la contradicción, el dato); si no hay ese momento, no va",
    "tamaño": "lo justo para leerse en el celular sin tapar caras: globos y medidores hasta 1/3 del ancho; las franjas, hasta 1/5 del alto",
}

# Catálogo de apariciones para la caja de chistes (las que suman sonido y movimiento, estilo Bendita):
CATALOGO = {
    "globo_pauta": "la pauta del medio del periodista afín, con fuente. VARÍA entre informes (elegir_variante('pauta')): globo de diálogo que sale de su cabeza (pip), etiqueta de precio colgando del hombro, franja de 'auspiciado por', caja registradora que cuenta (ka-ching) o ticket que se imprime",
    "pensamiento": "nube blanca con burbujitas desde la cabeza: lo que 'piensa' el que habla, en chicana (pop de burbuja)",
    "flecha_circulo": "círculo rojo que se dibuja a mano alrededor de un detalle + flecha (sonido de marcador)",
    "zoom_brusco": "acercamiento de golpe a la cara con un golpe seco (el recurso más usado por Bendita: 74% de sus informes)",
    "subtitulo_ironico": "el subtítulo se tacha y se reescribe con lo que 'quiso decir' (sonido de tachón)",
    "contador": "contador que suma cada vez que repite una palabra ('veces que dijo independiente: 3') con ding",
    "hipocresimetro": "medidor tipo velocímetro que sube a rojo cuando el opositor dice lo contrario de lo que hizo (alarma)",
    "antes_despues": "pantalla dividida con barrido: lo que dice hoy contra lo que decía antes (archivo), con 'whoosh'",
    "lupa": "lupa que agranda un dato de la ficha (cargo, causa, pauta) con sonido de lente",
    "cartel_breaking": "franja roja de 'ÚLTIMO MOMENTO' irónica que entra de costado (jingle de noticiero corto)",
}


# 14/12 (dueño): "lo de la pauta no debe hacerse de la misma forma en todos: debe ir variando".
# Mismo dato verificado (con fuente siempre), distinta presentación. Se rota: nunca la misma que en los últimos 3 informes.
VARIANTES = {
    # 14/12 (dueño): "no siempre poner la pauta con el dinero": la mayoría de las veces va SIN cifra (la alusión alcanza)
    # 14/12 (dueño): "contenido patrocinado" NO (no le gustó). Modo pauta y cargando pauta van CON PAUSA: justo cuando el
    # periodista va a hablar el video se congela, se prende el modo / se carga la pauta al 100%, y recién ahí sigue (el
    # chiste es la espera). Ver tools/demo_pauta3.py (base_con_pausa). Van SIN colita de globo ("molesta a la vista") y
    # justo ANTES DE UNA LOCUCIÓN EN CONTRA del gobierno: no en cualquier frase, en la que le pega a Milei.
    "pauta": ["modo_pauta", "cargando_pauta",                                                   # sin cifra, con pausa
              "globo_dialogo", "etiqueta_precio", "auspicio", "caja_registradora", "ticket"],     # con cifra (y fuente)
    "pensamiento": ["nube"],
}
USADAS = os.path.join(RAIZ, "datos", "edicion", "variantes_usadas.json")


SIN_CIFRA = {"modo_pauta", "cargando_pauta"}
CON_PAUSA = set()      # 14/12 (dueño): retiró lo de pausar: el video NUNCA se frena, todo pasa mientras corre


def elegir_variante(tipo, no_repetir=3):
    """La variante de 'tipo' que menos se usó y no está entre las últimas 'no_repetir'. La anota como usada."""
    import json, random
    try:
        h = json.load(open(USADAS, encoding="utf-8"))
    except Exception:
        h = {}
    hist = h.get(tipo, [])
    opciones = [v for v in VARIANTES.get(tipo, []) if v not in hist[-no_repetir:]] or VARIANTES.get(tipo, [])
    if tipo == "pauta":     # con cifra, como mucho 1 de cada 3 veces
        con = [v for v in hist[-2:] if v not in SIN_CIFRA]
        if con:
            opciones = [v for v in opciones if v in SIN_CIFRA] or opciones
    cuenta = {v: hist.count(v) for v in opciones}
    menor = min(cuenta.values()) if cuenta else 0
    v = random.choice([o for o in opciones if cuenta[o] == menor])
    h[tipo] = (hist + [v])[-30:]
    os.makedirs(os.path.dirname(USADAS), exist_ok=True)
    json.dump(h, open(USADAS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return v
