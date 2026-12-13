# -*- coding: utf-8 -*-
"""
INSULTOS · qué se rechaza, qué lleva PIP y qué se permite (11/12, dueño)
========================================================================
Antes el verificador rechazaba el guion entero si aparecía una palabra de la lista, sin mirar el contexto:
"caja negra", "mercado negro" o "parásitos" (como los llama el Presidente) tiraban un reel o un episodio de 10 minutos.
Ahora hay tres grupos, todos en config.json → ia:
  - palabras_prohibidas: discurso de odio contra un grupo y amenazas (planero, villero, negro dicho de una persona,
    matar, fusilar…). Esas sí rechazan el guion: Meta lo toma como odio y corta la monetización.
  - insultos_pip: insultos a una persona (rata, lacra, basura, mugre…). NO se descarta el video: en la voz suena un
    PIP y en pantalla la palabra sale tachada (r**a). El chiste se entiende y no queda un insulto escrito.
  - palabras_permitidas: se usan libres (parásito, parasitario: lenguaje del Presidente contra la casta y el Estado).
Además, CONTEXTOS_OK: usos que no son insulto ("caja negra", "trabajo en negro", "camión de la basura").
"""
import re
from .comun import norm

INSULTOS_PIP = ["rata", "basura", "lacra", "mugre", "zurdo de mierda", "mierda", "inútil de mierda"]
PERMITIDAS = ["parásito", "parasito", "parásitos", "parasitos", "parasitario", "parasitaria"]
# usos de la palabra que NO son insulto (se comparan sin acentos y en minúsculas)
CONTEXTOS_OK = [
    r"caja negr[ao]s?", r"mercado negro", r"d[oó]lar(es)? negros?", r"en negro", r"blanco y negro", r"lista negra",
    r"agujeros? negros?", r"humor negro", r"oro negro", r"viernes negro", r"lunes negro", r"martes negro", r"jueves negro",
    r"cuenta negra", r"plata negra", r"dinero negro", r"econom[ií]a negra", r"campa[nñ]a negra", r"leyenda negra",
    r"(recoleccion|recolectores?|camion(es)?|tasa|bolsas?|contenedor(es)?|recolecci[oó]n) de (la )?basura", r"basura electronica",
    r"colgar (el telefono|la camiseta|los botines|los guantes)", r"matar el tiempo",
]
def _cfg(c):
    ia = (c or {}).get("ia") or {}
    pip = ia.get("insultos_pip") or INSULTOS_PIP
    ok = set(norm(x) for x in (ia.get("palabras_permitidas") or PERMITIDAS))
    pip_n = set(norm(p) for p in pip)
    proh = [w for w in ia.get("palabras_prohibidas", []) if norm(w) not in ok and norm(w) not in pip_n]
    return proh, pip


def _plano(texto):
    """Minúsculas y sin acentos, letra por letra, SIN cambiar el largo (así las posiciones sirven en el original)."""
    out = []
    for ch in texto or "":
        n = norm(ch)
        out.append(n[0] if n else ch.lower())
    return "".join(out)


def _patron(frase):
    """Palabra o frase entera (sin acentos), también en plural."""
    return re.compile(r"(?<![a-z0-9])%s(s|es)?(?![a-z0-9])" % r"\s+".join(re.escape(x) for x in norm(frase).split()))


_CTX = [re.compile(r"(?<![a-z0-9])(%s)(?![a-z0-9])" % p) for p in CONTEXTOS_OK]


def _sin_contextos(texto):
    """Texto plano con los usos inocentes tapados (mismo largo que el original)."""
    t = _plano(texto)
    for rx in _CTX:
        t = rx.sub(lambda m: " " * len(m.group(0)), t)
    return t


def problemas(texto, c, en=False):
    """Palabras que SÍ rechazan el guion (odio contra grupos, amenazas). Mira el contexto."""
    proh, _ = _cfg(c)
    t = _sin_contextos(texto or "")
    out = []
    for w in proh:
        if _patron(w).search(t):
            out.append(("forbidden word: '%s'" if en else "Palabra prohibida: '%s'.") % w)
    return out


def tramos_pip(texto, c):
    """[(inicio, fin)] en caracteres de los insultos que llevan pip."""
    _, pip = _cfg(c)
    t = _sin_contextos(texto or "")
    tramos = []
    for w in sorted(pip, key=len, reverse=True):          # "zurdo de mierda" antes que "mierda"
        for m in _patron(w).finditer(t):
            if not any(a <= m.start() < b for a, b in tramos):
                tramos.append((m.start(), m.end()))
    return sorted(tramos)


def _tachada(p):
    letras = [i for i, ch in enumerate(p) if ch.isalpha()]
    if len(letras) <= 2:
        return p[:1] + "*" * (len(p) - 1)
    q = list(p)
    for i in letras[1:-1]:
        q[i] = "*"
    return "".join(q)


def tachar(texto, c):
    """r**a: la palabra queda tachada en pantalla, en los subtítulos y en el texto de la publicación."""
    if not texto or not isinstance(texto, str):
        return texto
    tr = tramos_pip(texto, c)
    for a, b in reversed(tr):
        texto = texto[:a] + _tachada(texto[a:b]) + texto[b:]
    return texto


def palabras_pip(texto, c):
    """Índices de las palabras (texto.split()) que caen dentro de un insulto con pip."""
    tr = tramos_pip(texto, c)
    if not tr:
        return []
    idx, pos = [], 0
    for i, w in enumerate((texto or "").split()):
        a = texto.index(w, pos); b = a + len(w); pos = b
        if any(a < z and b > x for x, z in tr):
            idx.append(i)
    return idx


def _tachar_todo(x, c):
    if isinstance(x, str):
        return tachar(x, c)
    if isinstance(x, list):
        return [_tachar_todo(v, c) for v in x]
    if isinstance(x, dict):
        return {k: _tachar_todo(v, c) for k, v in x.items()}
    return x


# campos que son nombres de archivo, ids o ajustes (no se leen en pantalla): no se tocan
NO_SE_LEEN = {"imagen", "imagenes", "extras", "clip", "visual", "buscar_imagen", "toma", "tomas", "foto", "fotos", "hd", "fondo",
              "estilo", "efecto", "efectos", "sonido", "musica", "id", "tipo", "persona", "quien_clave", "transicion", "camara"}


def censurar(g, c, voz="pip"):
    """Prepara un guion aprobado: tacha los insultos en TODO lo que se lee (pantalla, sellos, titulares, caption, título).
    voz="pip": la voz dice la palabra y después se le pone el pip encima (fx/voz.py) → marca b["_pip"].
    voz="texto": motores sin tiempos exactos por palabra (episodio largo, motor de respaldo): la voz dice "piiip".
    Devuelve cuántos insultos encontró."""
    n = 0
    for i, b in enumerate(g.get("beats", []) or []):
        for k, v in list(b.items()):
            if k == "voz" or k.startswith("_") or k in NO_SE_LEEN:
                continue
            b[k] = _tachar_todo(v, c)
        if isinstance(b.get("voz"), str) and tramos_pip(b["voz"], c):
            n += len(tramos_pip(b["voz"], c))
            if voz == "pip":
                b["_pip"] = palabras_pip(b["voz"], c)
                if i == 0 and not b.get("pantalla"):     # el primer cuadro muestra la voz si no hay texto de pantalla
                    b["pantalla"] = tachar(b["voz"], c)
            else:
                v = b["voz"]
                for a, z in reversed(tramos_pip(v, c)):
                    v = v[:a] + "piiip" + v[z:]
                b["voz"] = v
    for k in ("caption", "titulo_youtube", "gancho_pantalla", "titulo", "tesis", "descripcion", "titular", "frase", "pregunta"):
        if isinstance(g.get(k), str):
            g[k] = tachar(g[k], c)
    return n
