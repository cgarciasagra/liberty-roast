# -*- coding: utf-8 -*-
"""ESCENAS Y TONOS: que la imagen acompañe lo que se dice, como en un noticiero bien editado.
  · si se habla de cárcel, se ve una celda; de un juicio, un tribunal; de inflación, una góndola...
  · si se habla del pasado, la imagen va en sepia; de muerte, cárcel o tragedia, en blanco y negro.
  · el resto alterna tonos suaves (cálido, frío, vivo) para que el ojo no se canse.
Los patrones sirven en castellano y en inglés (los usan los dos canales). 'q' es la búsqueda en bancos libres."""
import re
from .comun import norm

ESCENAS = [
    {"clave": "carcel", "q": "prison cell bars", "patron": r"carcel|prision\b|\bpres[oa]s?\b|tras las rejas|celda|\bprison|\bjail|behind bars|inmate|locked up"},
    {"clave": "tribunal", "q": "courtroom judge gavel", "patron": r"juicio|tribunal|\bjuez|jueza|\bel fiscal\b|\bla fiscal\b|fiscales|sentencia|indagatori|procesad|\bcourt\b|courtroom|\bjudge|\btrial\b|indict|prosecutor|lawsuit"},
    {"clave": "corrupcion", "q": "cash money briefcase", "patron": r"corrupci|coima|soborno|lavado de|bolsos?\b|ruta del dinero|cuadernos|\bbribe|corruption|money laundering|kickback"},
    {"clave": "policia", "q": "police car lights night", "patron": r"policia|allanamiento|operativo|arrest|\bpolice|\braid\b|\bfbi\b"},
    {"clave": "delito", "q": "crime scene tape night", "patron": r"delito|robo|asesin|crimen|narco|homicid|\bcrime|murder|shooting|cartel|fentanyl"},
    {"clave": "supermercado", "q": "supermarket aisle shopping cart", "patron": r"inflaci|precios?\b|supermerc|gondola|canasta|inflation|grocer|\bprices?\b|\beggs\b"},
    {"clave": "billetes", "q": "dollar bills money counting", "patron": r"\bdolar|billete|reservas|devalua|emision|\bdollars?\b|\bcash\b|money printing"},
    {"clave": "impuestos", "q": "tax forms calculator", "patron": r"impuesto|\bafip\b|\barca\b|recaudaci|\btax(es)?\b|\birs\b"},
    {"clave": "bolsa", "q": "stock market trading screen", "patron": r"riesgo pais|bonos|\bacciones (argentinas|de (ypf|los bancos|empresas))|merval|wall street|\bstocks?\b|nasdaq|\bdow\b|s&p"},
    {"clave": "deuda", "q": "financial charts debt", "patron": r"\bfmi\b|deuda|default|\bimf\b|\bdebt\b|deficit|shutdown"},
    {"clave": "fabrica", "q": "factory workers industry", "patron": r"desemple|despid|fabrica|industri|pymes|unemploy|layoff|factor(y|ies)|manufactur|jobs report"},
    {"clave": "protesta", "q": "protest crowd street march", "patron": r"\bparo\b|(?<!en )\bmarchas?\b|protesta|piquete|movilizaci|huelga|\bstrike|protest|\brally|\briots?\b"},
    {"clave": "elecciones", "q": "ballot box voting election", "patron": r"eleccion|votaci|\burnas?\b|boleta|balotaje|election|ballot|voters|\bpolls?\b|midterm"},
    {"clave": "frontera", "q": "border wall fence", "patron": r"frontera|inmigra|migrant|\bborder|deport|\bice\b"},
    {"clave": "guerra", "q": "military soldiers tanks", "patron": r"guerra|militar|ejercito|misil|bombarde|\bwar\b|military|troops|missile|airstrike"},
    {"clave": "hospital", "q": "hospital corridor doctors", "patron": r"hospital|salud|medic[oa]s?\b|\bpami\b|vacuna|health|medicaid|medicare|vaccine|obamacare"},
    {"clave": "escuela", "q": "classroom students school", "patron": r"escuela|docente|educaci|universidad|alumn|\bschools?\b|teachers?|education|college|student loan"},
    {"clave": "energia", "q": "oil pump field", "patron": r"petrole|vaca muerta|nafta|combustible|\bgas\b|\bypf\b|\boil\b|gasoline|energy|drilling"},
    {"clave": "campo", "q": "wheat field harvest tractor", "patron": r"\bcampo\b|soja|trigo|retenciones|cosecha|farm|crops|tractor"},
    {"clave": "puerto", "q": "cargo port containers ship", "patron": r"exportaci|importaci|\bexports?\b|\bimports?\b|aranceles|comercio exterior|tariff|trade war"},
    {"clave": "pobreza", "q": "homeless poverty street", "patron": r"pobreza|indigencia|comedor|poverty|homeless|food stamps"},
    {"clave": "tecnologia", "q": "data center servers technology", "patron": r"inteligencia artificial|tecnolog|\bai\b|artificial intelligence|\bchips?\b|big tech"},
    {"clave": "vivienda", "q": "apartment buildings city", "patron": r"alquiler|vivienda|inquilin|hipotec|\brent\b|housing|mortgage"},
    {"clave": "transporte", "q": "train station commuters", "patron": r"colectivo|\btren|subte|boleto|transporte|transit|\btrains?\b|subway|airline"},
    {"clave": "clima", "q": "storm flood disaster", "patron": r"tormenta|inundaci|incendio|hurac|\bstorm|flood|wildfire|hurricane"},
]

PASADO = (r"\b(18|19)\d\d\b|\b200[0-9]\b|decada del|\blos (60|70|80|90|sesenta|setenta|ochenta|noventa)\b|hace \d+ anos|\bhistoria\b|"
          r"\bperon\b|\bevita\b|dictadura|malvinas|alfonsin|de la rua|corralito|convertibilidad|"
          r"\bhistory\b|founding fathers|reagan|nixon|\bjfk\b|great depression|decades ago|back in the (day|\d)|\bthe (60|70|80|90)s\b|\bin the (sixties|seventies|eighties|nineties)\b")
GRAVE = r"muert|fallec|tragedia|velorio|\bluto\b|murio|\bdied\b|\bdeath|killed|tragedy|mourn|funeral|carcel|prision\b|\bprison|\bjail|condena|sentenced"


def escena(texto):
    """La escena (celda, tribunal, góndola...) que corresponde a lo que se dice, o None."""
    t = norm(texto or "")
    for e in ESCENAS:
        if re.search(e["patron"], t):
            return e
    return None


def tono(texto):
    """'sepia' si habla del pasado, 'byn' si es grave (muerte, cárcel); si no, None (el motor alterna tonos suaves)."""
    t = norm(texto or "")
    if re.search(PASADO, t):
        return "sepia"
    if re.search(GRAVE, t):
        return "byn"
    return None
