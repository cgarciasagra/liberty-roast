"""
DATOS OFICIALES DEL DÍA · para rebatir con números reales, no inventados
=======================================================================
Trae de fuentes públicas y gratuitas los números que más se discuten y los compara con diciembre de 2023
(cuando asumió Milei). Así cada respuesta irónica puede decir "el dólar estaba X y hoy está Y" sin riesgo de
inventar: el verificador de guiones acepta estos números porque vienen de acá.

Fuentes: dolarapi.com (cotizaciones) y api.argentinadatos.com (inflación del INDEC y riesgo país).
Si alguna no responde, simplemente no se usa ese dato.
"""
import os, json, datetime
import requests
from .comun import DATOS, log, ahora

CACHE = os.path.join(DATOS, "datos_hoy.json")
H = {"User-Agent": "VaraLibertaria/1.0"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _get(url):
    r = requests.get(url, timeout=25, headers=H)
    r.raise_for_status()
    return r.json()


def _mes(fecha):
    d = datetime.date.fromisoformat(fecha[:10])
    return "%s de %d" % (MESES[d.month - 1], d.year)


def _fmt(x, dec=0):
    s = ("{:,.%df}" % dec).format(x)
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _cerca(serie, fecha):
    """Valor de la serie más cercano a una fecha (yyyy-mm-dd), sin pasarse."""
    previos = [p for p in serie if p.get("fecha", "")[:10] <= fecha]
    return previos[-1] if previos else None


def _por_gobierno(serie, nombre):
    """El dólar al empezar y al terminar el gobierno de Alberto Fernández, y en el de Milei hasta hoy,
    con la suba total y el ritmo promedio por mes: así se ve la tendencia, no solo el precio de hoy."""
    a0, a1, hoy = _cerca(serie, "2019-12-10"), _cerca(serie, "2023-12-09"), serie[-1] if serie else None
    if not (a0 and a1 and hoy):
        return []

    def meses(x, y):
        dx, dy = datetime.date.fromisoformat(x["fecha"][:10]), datetime.date.fromisoformat(y["fecha"][:10])
        return max(1, (dy.year - dx.year) * 12 + dy.month - dx.month)

    def tramo(x, y):
        tot = (y["venta"] / x["venta"] - 1) * 100
        mens = ((y["venta"] / x["venta"]) ** (1 / meses(x, y)) - 1) * 100
        return tot, mens

    t1, m1 = tramo(a0, a1)
    t2, m2 = tramo(a1, hoy)
    return ["%s con Alberto Fernández: $%s al asumir (10/12/2019) y $%s al irse (9/12/2023): subió %s%% en %d meses, "
            "un promedio de %s%% por mes" % (nombre.capitalize(), _fmt(a0["venta"]), _fmt(a1["venta"]), _fmt(t1), meses(a0, a1), _fmt(m1, 1)),
            "%s con Milei: de $%s (9/12/2023) a $%s hoy: subió %s%% en %d meses, un promedio de %s%% por mes"
            % (nombre.capitalize(), _fmt(a1["venta"]), _fmt(hoy["venta"]), _fmt(t2), meses(a1, hoy), _fmt(m2, 1))]


def juntar():
    out = []
    try:
        for d in _get("https://dolarapi.com/v1/dolares"):
            if d.get("casa") in ("oficial", "blue", "bolsa") and d.get("venta"):
                nombre = {"oficial": "dólar oficial", "blue": "dólar blue", "bolsa": "dólar MEP"}[d["casa"]]
                out.append("%s hoy: $%s para la venta" % (nombre.capitalize(), _fmt(d["venta"])))
        series = {}
        for casa, nombre in (("blue", "dólar blue"), ("oficial", "dólar oficial")):
            try:
                series[casa] = _get("https://api.argentinadatos.com/v1/cotizaciones/dolares/" + casa)
                out += _por_gobierno(series[casa], nombre)
            except Exception:
                pass
        if len(series) == 2:   # la brecha: cuánto más caro el blue que el oficial (el cepo)
            def brecha(f):
                b, o = (_cerca(series["blue"], f), _cerca(series["oficial"], f)) if f else (series["blue"][-1], series["oficial"][-1])
                return (b["venta"] / o["venta"] - 1) * 100 if b and o else None
            b23, bhoy = brecha("2023-12-09"), brecha(None)
            if b23 is not None and bhoy is not None:
                out.append("Brecha entre el dólar blue y el oficial: %s%% el 9/12/2023 (con cepo, al irse Alberto Fernández) y %s%% hoy"
                           % (_fmt(b23), _fmt(bhoy, 1)))
    except Exception as e:
        log("Datos: dólar no disponible (%s)" % str(e)[:80])
    try:
        inf = _get("https://api.argentinadatos.com/v1/finanzas/indices/inflacion")
        if inf:
            u = inf[-1]
            out.append("Inflación mensual de %s (INDEC): %s%%" % (_mes(u["fecha"]), _fmt(u["valor"], 1)))
            d23 = [p for p in inf if p["fecha"][:7] == "2023-12"]
            if d23:
                out.append("Inflación mensual de diciembre de 2023 (INDEC), el mes que asumió Milei: %s%%" % _fmt(d23[0]["valor"], 1))
            ult12 = inf[-12:]
            if len(ult12) == 12:
                acum = 1.0
                for p in ult12:
                    acum *= 1 + p["valor"] / 100
                out.append("Inflación acumulada de los últimos 12 meses (de %s a %s, INDEC): %s%%"
                           % (_mes(ult12[0]["fecha"]), _mes(u["fecha"]), _fmt((acum - 1) * 100, 1)))
    except Exception as e:
        log("Datos: inflación no disponible (%s)" % str(e)[:80])
    try:
        rp = _get("https://api.argentinadatos.com/v1/finanzas/indices/riesgo-pais")
        if rp:
            out.append("Riesgo país hoy: %s puntos" % _fmt(rp[-1]["valor"]))
            p = _cerca(rp, "2023-12-09")
            if p:
                out.append("Riesgo país el 9 de diciembre de 2023, antes de que asumiera Milei: %s puntos" % _fmt(p["valor"]))
    except Exception as e:
        log("Datos: riesgo país no disponible (%s)" % str(e)[:80])
    return out


def lineas():
    """Datos del día (se buscan una vez cada 6 horas)."""
    try:
        j = json.load(open(CACHE, encoding="utf-8"))
        if (ahora() - datetime.datetime.fromisoformat(j["fecha"])).total_seconds() < 6 * 3600 and j["lineas"]:
            return j["lineas"]
    except Exception:
        pass
    out = juntar()
    if out:
        os.makedirs(DATOS, exist_ok=True)
        json.dump({"fecha": ahora().isoformat(), "lineas": out}, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def texto():
    return " ".join(lineas())


# 12/12 · canal de EE.UU.: los datos oficiales salen de la Oficina de Estadísticas Laborales (BLS) → vl/datos_hoy_us.py
try:
    from fx import canal as _canal
    from .comun import cfg as _cfg
    if _canal.pais(_cfg()) == "us":
        from .datos_hoy_us import juntar, lineas, texto   # noqa: F811
except Exception as _e:
    log("Datos oficiales: no pude elegir el país del canal (%s)" % str(_e)[:100])


if __name__ == "__main__":
    print("\n".join(juntar()))

