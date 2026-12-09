"""
AUDITORÍA DE FOTOS · la IA revisa TODA la biblioteca de fotos de personas: compara cada foto con otra foto segura de la
misma persona (o con lo que sabe de ella) y bloquea las que muestran a otra persona, a un homónimo o algo ofensivo.
Sirve sobre todo para Liberty, donde no conocemos a todos los personajes de EE.UU.
Uso: python -m vl.auditar   (tarea "auditar-fotos" en GitHub Actions). Resultado en datos/auditoria_fotos.json.
"""
import os, json, time
from .comun import RAIZ, cfg, log, leer_json, guardar_json, iso
from . import imagenes

BLOQ = os.path.join(RAIZ, "datos", "fotos_bloqueadas.json")
INFORME = os.path.join(RAIZ, "datos", "auditoria_fotos.json")


def main():
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY_2")):
        log("Sin claves de Gemini no puedo auditar las fotos."); return
    c, cat = cfg(), imagenes.catalogo()
    from .fotos import PERSONAS
    memo = leer_json(imagenes._VERIF, {})
    tope = int(os.environ.get("VL_AUDITAR_MAX", "400"))
    cuenta = [tope]
    malas, buenas, vistas = [], 0, set()
    t0 = time.time()
    for clave in dict.fromkeys(k for k, _ in PERSONAS.values()):
        fotos = [k for k in imagenes._fotos_de(clave, cat) if cat[k].get("tipo") != "recorte"]
        for k in fotos:
            b = imagenes._base(k)
            if b in vistas:
                continue
            vistas.add(b)
            ok = imagenes._mirar(k, cat, "", clave, c, memo, cuenta)
            if ok is False:      # una sola respuesta negativa no alcanza (09/12: bloqueó una foto real de Milei): se pregunta otra vez
                memo.pop("%s|%s" % (k, clave), None)
                ok = imagenes._mirar(k, cat, "", clave, c, memo, cuenta)
            if ok is False:
                malas.append({"foto": k, "persona": clave, "archivo": cat[k].get("archivo"), "credito": cat[k].get("credito", "")})
            elif ok:
                buenas += 1
        guardar_json(imagenes._VERIF, memo)          # se guarda el avance: si la tarea se corta, la próxima sigue desde acá
        if time.time() - t0 > float(os.environ.get("VL_AUDITAR_SEG", "1800")):
            log("Auditoría: se terminó el tiempo de esta vuelta; la próxima sigue donde quedó"); break
        if cuenta[0] <= 0:
            log("Auditoría: se terminó el cupo de esta vuelta (%d revisiones); la próxima sigue donde quedó" % tope)
            break
    guardar_json(imagenes._VERIF, memo)
    bloq = leer_json(BLOQ, {})
    for m in malas:
        b = imagenes._base(m["foto"])
        for k in (b, b + "-foto"):
            bloq[k] = {"persona": m["persona"], "fecha": iso(), "motivo": "la IA dice que no es esa persona o es inapropiada"}
    guardar_json(BLOQ, bloq)
    try:   # las bajadas automáticamente se sacan del índice del banco
        from . import bancos
        ind = bancos.catalogo()
        for m in malas:
            ind.pop(m["foto"], None)
        bancos._guardar(ind)
    except Exception as e:
        log("No pude limpiar el banco de fotos:", e)
    guardar_json(INFORME, {"fecha": iso(), "revisadas": tope - cuenta[0], "correctas": buenas, "bloqueadas": malas})
    log("🔍 Auditoría de fotos: %d revisadas · %d correctas · %d bloqueadas" % (tope - cuenta[0], buenas, len(malas)))
    for m in malas:
        log("   ✗ %s → no es %s (%s)" % (m["foto"], m["persona"], m["credito"][:60]))


if __name__ == "__main__":
    main()
