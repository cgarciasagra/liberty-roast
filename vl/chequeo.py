"""
CHEQUEO AUTOMÁTICO · corre en GitHub cada vez que se sube un cambio (workflow chequeo.yml) y también a mano.

Para qué: que un error de programación NO llegue a producción. Hasta ahora los errores aparecían recién cuando una tarea
programada fallaba (a veces horas después de subir un cambio). Este chequeo los encuentra en el momento, sin red ni IA:
  1. que todos los archivos compilen y se puedan importar;
  2. que no se use ningún nombre que no exista (ej. el 'OBJ' que dejó sin respuestas a Liberty el 07/12);
  3. que cada llamada entre módulos use funciones y argumentos que existen;
  4. que config.json sea válido y tenga lo que el código necesita;
  5. que los workflows sean YAML válido, sin claves repetidas, y que cada tarea tenga su rama;
  6. que el motor de video (motor/vara.html) no tenga errores de JavaScript;
  7. pruebas de las piezas clave con datos de ejemplo (verificador de guiones, reparación de episodios, comentarios,
     sincronía de subtítulos, portadas).
Si algo falla, el workflow queda en rojo y abre un aviso en Issues con el detalle.
"""
import os, re, sys, ast, glob, json, builtins, importlib, subprocess, traceback

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBLEMAS = []


def mal(msg):
    PROBLEMAS.append(msg)
    print("✗", msg)


def ok(msg):
    print("✓", msg)


# ---------------------------------------------------------------------------
def _arboles():
    return {os.path.basename(f)[:-3]: (f, ast.parse(open(f, encoding="utf-8").read(), f))
            for f in sorted(glob.glob(os.path.join(RAIZ, "vl", "*.py")))}


def compilar_e_importar(arb):
    for n in arb:
        if n == "__init__":
            continue
        try:
            importlib.import_module("vl." + n)
        except Exception as e:
            mal("vl/%s.py no se puede importar: %s" % (n, str(e)[:200]))
    ok("%d módulos importados" % (len(arb) - 1))


def nombres_indefinidos(arb):
    for n, (f, t) in arb.items():
        definidos = set(dir(builtins)) | {"__file__", "__name__", "__doc__"}
        for x in ast.walk(t):
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                definidos.add(x.name)
            elif isinstance(x, ast.arg):
                definidos.add(x.arg)
            elif isinstance(x, ast.Name) and isinstance(x.ctx, (ast.Store, ast.Del)):
                definidos.add(x.id)
            elif isinstance(x, (ast.Import, ast.ImportFrom)):
                for a in x.names:
                    definidos.add((a.asname or a.name).split(".")[0])
            elif isinstance(x, ast.ExceptHandler) and x.name:
                definidos.add(x.name)
            elif isinstance(x, (ast.Global, ast.Nonlocal)):
                definidos.update(x.names)
        for x in ast.walk(t):
            if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load) and x.id not in definidos:
                mal("vl/%s.py línea %d: usa '%s', que no está definido en ningún lado" % (n, x.lineno, x.id))
    ok("nombres revisados")


def nombres_por_funcion(arb):
    """Un nombre importado DENTRO de otra función no existe en esta (ej. 'time' en voz.py, 08/12)."""
    def ligados(nodo, raiz=False):
        out = set()
        cuerpo = nodo.body if raiz else [nodo]
        for x in ast.walk(nodo) if not raiz else []:
            pass
        pila = list(cuerpo) if raiz else list(ast.iter_child_nodes(nodo))
        while pila:
            x = pila.pop()
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out.add(x.name)
                if not raiz:
                    continue   # lo de adentro de una función anidada es de ella
                continue
            if isinstance(x, ast.Lambda):
                continue
            if isinstance(x, ast.Name) and isinstance(x.ctx, (ast.Store, ast.Del)):
                out.add(x.id)
            elif isinstance(x, ast.arg):
                out.add(x.arg)
            elif isinstance(x, (ast.Import, ast.ImportFrom)):
                for al in x.names:
                    out.add((al.asname or al.name).split(".")[0])
            elif isinstance(x, ast.ExceptHandler) and x.name:
                out.add(x.name)
            elif isinstance(x, (ast.Global, ast.Nonlocal)):
                out.update(x.names)
            pila.extend(ast.iter_child_nodes(x))
        return out
    base = set(dir(builtins)) | {"__file__", "__name__", "__doc__"}
    for n, (f, t) in arb.items():
        modulo = ligados(t, raiz=True) | base

        def revisar(fn, afuera):
            propios = ligados(fn) | {a.arg for a in ast.walk(fn.args) if isinstance(a, ast.arg)} if not isinstance(fn, ast.Lambda) else set()
            visibles = afuera | propios
            pila = list(ast.iter_child_nodes(fn))
            while pila:
                x = pila.pop()
                if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    revisar(x, visibles); continue
                if isinstance(x, ast.Lambda):
                    revisar_lambda(x, visibles); continue
                if isinstance(x, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                    comp = {y.id for g in x.generators for y in ast.walk(g.target) if isinstance(y, ast.Name)}
                    for y in ast.walk(x):
                        if isinstance(y, ast.Name) and isinstance(y.ctx, ast.Load) and y.id not in visibles | comp | modulo:
                            mal("vl/%s.py línea %d: '%s' no existe en la función %s()" % (n, y.lineno, y.id, getattr(fn, "name", "lambda")))
                    continue
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load) and x.id not in visibles | modulo:
                    mal("vl/%s.py línea %d: '%s' no existe en la función %s()" % (n, x.lineno, x.id, getattr(fn, "name", "lambda")))
                pila.extend(ast.iter_child_nodes(x))

        def revisar_lambda(lm, afuera):
            vis = afuera | {a.arg for a in ast.walk(lm.args) if isinstance(a, ast.arg)}
            for y in ast.walk(lm.body):
                if isinstance(y, ast.Name) and isinstance(y.ctx, ast.Load) and y.id not in vis | modulo:
                    if not any(isinstance(z, (ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)) for z in ast.walk(lm.body)):
                        mal("vl/%s.py línea %d: '%s' no existe en una lambda" % (n, y.lineno, y.id))

        for x in t.body:
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
                revisar(x, set())
            elif isinstance(x, ast.ClassDef):
                for y in x.body:
                    if isinstance(y, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        revisar(y, set())
            elif isinstance(x, (ast.If, ast.Try)):
                for y in ast.walk(x):
                    if isinstance(y, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(y in getattr(x, k, []) for k in ("body", "orelse", "finalbody")):
                        revisar(y, set())
    ok("nombres por función revisados")


def firmas(arb):
    defs = {}
    for n, (f, t) in arb.items():
        d = {}
        for x in t.body:
            if isinstance(x, ast.FunctionDef):
                a = x.args
                pos = [p.arg for p in a.posonlyargs + a.args]
                d[x.name] = (pos, len(pos) - len(a.defaults), {k.arg for k in a.kwonlyargs}, a.vararg is not None, a.kwarg is not None)
            elif isinstance(x, ast.ClassDef):
                d[x.name] = None
            elif isinstance(x, ast.Assign):
                for tg in x.targets:
                    if isinstance(tg, ast.Name):
                        d.setdefault(tg.id, None)
            elif isinstance(x, (ast.Import, ast.ImportFrom)):
                for al in x.names:
                    d[(al.asname or al.name).split(".")[0]] = None
            elif isinstance(x, (ast.If, ast.Try)):   # definiciones condicionales: se aceptan sin chequear la firma
                for y in ast.walk(x):
                    if isinstance(y, (ast.FunctionDef, ast.ClassDef)):
                        d.setdefault(y.name, None)
                    elif isinstance(y, ast.Name) and isinstance(y.ctx, ast.Store):
                        d.setdefault(y.id, None)
        defs[n] = d
    for n, (f, t) in arb.items():
        alias = {}
        for x in ast.walk(t):
            if isinstance(x, ast.ImportFrom) and x.level == 1:
                if x.module is None:
                    for al in x.names:
                        alias[al.asname or al.name] = al.name
                elif x.module in defs:
                    for al in x.names:
                        if al.name != "*" and al.name not in defs[x.module]:
                            mal("vl/%s.py: 'from .%s import %s' pero eso no existe en vl/%s.py" % (n, x.module, al.name, x.module))
            elif isinstance(x, ast.Import):
                for al in x.names:
                    if al.name.startswith("vl."):
                        alias[al.asname or al.name] = al.name[3:]
        for x in ast.walk(t):
            if not (isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and isinstance(x.func.value, ast.Name)):
                continue
            m = alias.get(x.func.value.id)
            if not m or m not in defs:
                continue
            fn = x.func.attr
            if fn not in defs[m]:
                mal("vl/%s.py línea %d: llama a %s.%s(), que no existe" % (n, x.lineno, m, fn)); continue
            sig = defs[m][fn]
            if not sig or any(isinstance(a, ast.Starred) for a in x.args) or any(k.arg is None for k in x.keywords):
                continue
            pos, req, kwo, va, kw = sig
            if len(x.args) > len(pos) and not va:
                mal("vl/%s.py línea %d: %s.%s() recibe %d argumentos y acepta %d" % (n, x.lineno, m, fn, len(x.args), len(pos)))
            for k in x.keywords:
                if k.arg not in pos and k.arg not in kwo and not kw:
                    mal("vl/%s.py línea %d: %s.%s() no tiene el argumento '%s'" % (n, x.lineno, m, fn, k.arg))
            dados = set(pos[:len(x.args)]) | {k.arg for k in x.keywords}
            faltan = [p for p in pos[:req] if p not in dados]
            if faltan:
                mal("vl/%s.py línea %d: a %s.%s() le faltan %s" % (n, x.lineno, m, fn, faltan))
    ok("llamadas entre módulos revisadas")


def configuracion():
    try:
        c = json.load(open(os.path.join(RAIZ, "config.json"), encoding="utf-8"))
    except Exception as e:
        mal("config.json no es JSON válido: %s" % e); return
    for clave in ("marca", "horarios", "voz", "video", "ia", "noticias", "largo", "youtube", "respuestas"):
        if clave not in c:
            mal("config.json: falta '%s'" % clave)
    for h in c.get("horarios", []):
        if not re.match(r"^\d{2}:\d{2}$", h):
            mal("config.json: horario inválido '%s'" % h)
    temas = c.get("video", {}).get("temas_visuales", [])
    motor = open(os.path.join(RAIZ, "motor", "vara.html"), encoding="utf-8").read()
    for t in temas:
        if ".t-%s{" % t not in motor:
            mal("config.json: el tema visual '%s' no existe en motor/vara.html" % t)
    if not c.get("ia", {}).get("modelos_gemini"):
        mal("config.json: ia.modelos_gemini vacío")
    ok("config.json revisado")


def workflows():
    import yaml

    class SinRepetidas(yaml.SafeLoader):
        pass

    def mapa(loader, node, deep=False):
        claves = [loader.construct_object(k, deep=deep) for k, _ in node.value]
        rep = sorted({str(k) for k in claves if claves.count(k) > 1})
        if rep:
            raise ValueError("claves repetidas: %s" % rep)
        return yaml.SafeLoader.construct_mapping(loader, node, deep)
    SinRepetidas.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapa)
    modulos = {os.path.basename(f)[:-3] for f in glob.glob(os.path.join(RAIZ, "vl", "*.py"))}
    for f in sorted(glob.glob(os.path.join(RAIZ, ".github", "workflows", "*.yml"))):
        nombre = os.path.basename(f)
        texto = open(f, encoding="utf-8").read()
        try:
            y = yaml.load(texto, Loader=SinRepetidas)
        except Exception as e:
            mal(".github/workflows/%s inválido: %s" % (nombre, str(e)[:200])); continue
        for m in re.findall(r"python -m vl\.(\w+)", texto):
            if m not in modulos:
                mal("%s ejecuta vl.%s, que no existe" % (nombre, m))
        on = y.get(True) or y.get("on") or {}
        opciones = (((on.get("workflow_dispatch") or {}).get("inputs") or {}).get("tarea") or {}).get("options") or []
        bloque = re.search(r"- name: Ejecutar.*?(?=\n      - name:|\Z)", texto, re.S)
        if opciones and bloque:
            for o in opciones:
                if o == "diagnostico":
                    continue
                if not re.search(r"(^|\s|\|)%s(\s*\||\))" % re.escape(o), bloque.group(0), re.M):
                    mal("%s: la tarea '%s' aparece en el menú pero no tiene qué ejecutar" % (nombre, o))
        for cron in re.findall(r'cron:\s*"([^"]+)"', texto):
            if len(cron.split()) != 5:
                mal("%s: cron inválido '%s'" % (nombre, cron))
            elif "Elegir tarea" in texto and '"%s"' % cron not in texto.split("Elegir tarea", 1)[1]:
                mal("%s: el horario '%s' no tiene tarea asignada (correría el diagnóstico)" % (nombre, cron))
        for linea in re.findall(r"^\s*git add ([^\n|;&]+?)\s*(?:2>/dev/null)?\s*\|\|\s*true", texto, re.M):
            if len(linea.split()) > 1:
                mal("%s: 'git add %s' junta varias rutas: si una no existe no se guarda ninguna" % (nombre, linea.strip()))
    ok("workflows revisados")


def motor_js():
    html = open(os.path.join(RAIZ, "motor", "vara.html"), encoding="utf-8").read()
    js = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    tmp = "/tmp/_motor_chequeo.js"
    open(tmp, "w", encoding="utf-8").write(js)
    try:
        r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            mal("motor/vara.html tiene un error de JavaScript: %s" % (r.stderr.strip().splitlines() or ["?"])[-1][:200])
        else:
            ok("motor de video sin errores de JavaScript")
    except FileNotFoundError:
        ok("node no disponible: salteo el chequeo de JavaScript")


# ---------------------------------------------------------------------------
def pruebas():
    from vl import comun, guion, largo, comentarios, clips, imagenes, portadas, producir
    c = comun.cfg()
    # verificador de guiones: un guion con un número inventado tiene que ser rechazado
    try:
        g = {"beats": [{"visual": "gancho", "voz": "Trump dijo que hay 999999 empleos nuevos."}, {"visual": "ironia", "voz": "Claro que sí."},
                       {"visual": "pregunta", "voz": "¿Qué opinás?"}]}
        noticia = {"titulo": "Trump habla de empleo", "resumen": "Trump habló de empleo.", "fuente": "x", "fuentes": ["x"]}
        probs = guion.verificar(g, noticia, "corto", c)
        if not any("999999" in p for p in probs):
            mal("guion.verificar no detectó un número inventado")
        else:
            ok("verificador de guiones")
    except Exception:
        mal("guion.verificar falló: %s" % traceback.format_exc().splitlines()[-1][:200])
    # reparación de episodios largos
    try:
        ep = {"capitulos": [{"beats": [{"voz": "Big news today, 100 things. Second sentence with enough words to stay alive here."},
                                       {"voz": "They spent 100 million."}, {"voz": "Ok."}]}]}
        r = largo.reparar(ep, ["The number '100' is not in the story"])
        if not r or "100" in json.dumps(r):
            mal("largo.reparar no sacó el dato rechazado")
        else:
            ok("reparación de episodios")
    except Exception:
        mal("largo.reparar falló: %s" % traceback.format_exc().splitlines()[-1][:200])
    # comentarios: clasificación
    try:
        for txt in ("hola", "great video", "te voy a matar", "I hope you die"):
            comentarios._clase(txt)
        if not hasattr(comentarios, "OBJ") and "OBJ" in open(comentarios.__file__, encoding="utf-8").read():
            mal("comentarios.py usa OBJ y no lo define")
        ok("clasificación de comentarios")
    except Exception:
        mal("comentarios._clase falló: %s" % traceback.format_exc().splitlines()[-1][:200])
    # sincronía de subtítulos de clips
    try:
        pal = clips.alinear("Hola a todos los presentes hoy.", [("hola", 0.0, 0.3), ("todos", 0.6, 0.9), ("hoy", 2.0, 2.3)])
        if len(pal) != 6 or pal[0][1] != 0.0 or pal[-1][2] != 2.3:
            mal("clips.alinear devolvió tiempos incorrectos: %s" % pal)
        else:
            ok("sincronía de subtítulos")
    except Exception:
        mal("clips.alinear falló: %s" % traceback.format_exc().splitlines()[-1][:200])
    # personas nombradas en un clip
    try:
        sel = [(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate("Ayer habló Donald Trump y después Javier Milei con la prensa".split())]
        producir._nombrados(sel, 10.0, 20.0, "")
        ok("personas nombradas en clips")
    except Exception:
        mal("producir._nombrados falló: %s" % traceback.format_exc().splitlines()[-1][:200])
    # portadas: reglas y HTML de las 3 composiciones
    try:
        b = portadas.leer(c)
        for lay in ("cara", "versus", "dato"):
            largo._mini_html(lay, b, "HE SAID WHAT", ("spec/a.png", False), ("spec/b.jpg", True), "$2T")
        portadas.para_prompt(c)
        ok("portadas")
    except Exception:
        mal("portadas/miniaturas fallaron: %s" % traceback.format_exc().splitlines()[-1][:200])
    try:
        imagenes.personas_en("Trump y Milei se reunieron")
        ok("detección de personas")
    except Exception:
        mal("imagenes.personas_en falló: %s" % traceback.format_exc().splitlines()[-1][:200])


def main():
    sys.path.insert(0, RAIZ)
    os.environ.setdefault("VL_SIN_RED", "1")
    arb = _arboles()
    compilar_e_importar(arb)
    nombres_indefinidos(arb)
    nombres_por_funcion(arb)
    firmas(arb)
    configuracion()
    try:
        workflows()
    except ImportError:
        ok("pyyaml no disponible: salteo los workflows")
    motor_js()
    pruebas()
    print()
    if PROBLEMAS:
        print("❌ %d problema(s)" % len(PROBLEMAS))
        if os.environ.get("GITHUB_ACTIONS") and os.environ.get("GITHUB_TOKEN"):
            try:
                from vl import github
                github.avisar_o_sumar("❌ El chequeo automático encontró errores", "\n".join("- " + p for p in PROBLEMAS[:40]))
            except Exception:
                pass
        sys.exit(1)
    print("✅ Todo en orden")


if __name__ == "__main__":
    main()
