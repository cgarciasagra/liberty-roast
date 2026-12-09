# -*- coding: utf-8 -*-
"""ESCENAS Y TONOS: que la imagen acompañe lo que se dice, como en un noticiero bien editado.
  · si se habla de cárcel, se ve una celda; de un juicio, un tribunal; de inflación, una góndola...
  · si se habla del pasado, la imagen va en sepia; de muerte, cárcel o tragedia, en blanco y negro.
  · el resto alterna tonos suaves (cálido, frío, vivo) para que el ojo no se canse.
Los patrones sirven en castellano y en inglés (los usan los dos canales). 'q' es la búsqueda en bancos libres."""
import re
from .comun import norm

ESCENAS = [
    {"clave": "carcel", "q": "prison cell bars", "alt": ["prison corridor guard", "handcuffs arrest close up", "prison yard fence"], "patron": r"carcel|prision\b|\bpres[oa]s?\b|tras las rejas|celda|\bprison|\bjail|behind bars|inmate|locked up"},
    {"clave": "tribunal", "q": "courtroom judge gavel", "alt": ["courthouse columns building", "law books scales of justice", "judge bench empty courtroom"], "patron": r"juicio|tribunal|\bjuez|jueza|\bel fiscal\b|\bla fiscal\b|fiscales|sentencia|indagatori|procesad|\bcourt\b|courtroom|\bjudge|\btrial\b|indict|prosecutor|lawsuit"},
    {"clave": "corrupcion", "q": "cash money briefcase", "alt": ["envelope cash bribe hand", "shredded documents office", "money hidden suitcase car trunk", "safe vault cash stacks"], "patron": r"corrupci|coima|soborno|lavado de|bolsos?\b|ruta del dinero|cuadernos|\bbribe|corruption|money laundering|kickback"},
    {"clave": "policia", "q": "police car lights night", "alt": ["police officers patrol street", "police tape barrier", "detectives investigation evidence"], "patron": r"policia|allanamiento|operativo|arrest|\bpolice|\braid\b|\bfbi\b"},
    {"clave": "delito", "q": "crime scene tape night", "alt": ["broken window burglary", "security camera street night", "forensic evidence investigation"], "patron": r"delito|robo|asesin|crimen|narco|homicid|\bcrime|murder|shooting|cartel|fentanyl"},
    {"clave": "supermercado", "q": "supermarket aisle shopping cart", "alt": ["price tags supermarket shelf", "grocery receipt total", "empty shopping cart store", "market vegetables prices"], "patron": r"inflaci|precios?\b|supermerc|gondola|canasta|inflation|grocer|\bprices?\b|\beggs\b"},
    {"clave": "billetes", "q": "dollar bills money counting", "alt": ["argentine pesos banknotes", "currency exchange board", "printing press banknotes", "wallet empty money"], "patron": r"\bdolar|billete|reservas|devalua|emision|\bdollars?\b|\bcash\b|money printing"},
    {"clave": "impuestos", "q": "tax forms calculator", "alt": ["accountant desk receipts", "tax office paperwork", "calculator bills stack"], "patron": r"impuesto|\bafip\b|\barca\b|recaudaci|\btax(es)?\b|\birs\b"},
    {"clave": "bolsa", "q": "stock market trading screen", "alt": ["stock exchange traders floor", "financial graph rising screen", "bull market statue", "bonds certificates finance"], "patron": r"riesgo pais|bonos|\bacciones (argentinas|de (ypf|los bancos|empresas))|merval|wall street|\bstocks?\b|nasdaq|\bdow\b|s&p"},
    {"clave": "deuda", "q": "financial charts debt", "alt": ["piggy bank broken coins", "loan contract signing", "red arrow economy chart"], "patron": r"\bfmi\b|deuda|default|\bimf\b|\bdebt\b|deficit|shutdown"},
    {"clave": "fabrica", "q": "factory workers industry", "alt": ["closed factory gates", "assembly line workers", "industrial warehouse empty"], "patron": r"desemple|despid|fabrica|industri|pymes|unemploy|layoff|factor(y|ies)|manufactur|jobs report"},
    {"clave": "protesta", "q": "protest crowd street march", "alt": ["protest banners flags street", "drums protesters march", "crowd megaphone rally"], "patron": r"\bparo\b|(?<!en )\bmarchas?\b|protesta|piquete|movilizaci|huelga|\bstrike|protest|\brally|\briots?\b"},
    {"clave": "elecciones", "q": "ballot box voting election", "alt": ["voting booth", "election poll workers counting", "polling station queue"], "patron": r"eleccion|votaci|\burnas?\b|boleta|balotaje|election|ballot|voters|\bpolls?\b|midterm"},
    {"clave": "frontera", "q": "border wall fence", "alt": ["border patrol checkpoint", "migrants walking road", "customs passport control"], "patron": r"frontera|inmigra|migrant|\bborder|deport|\bice\b"},
    {"clave": "guerra", "q": "military soldiers tanks", "alt": ["warship navy sea", "fighter jets sky", "military parade soldiers"], "patron": r"guerra|militar|ejercito|misil|bombarde|\bwar\b|military|troops|missile|airstrike"},
    {"clave": "hospital", "q": "hospital corridor doctors", "alt": ["emergency room ambulance", "doctor stethoscope patient", "pharmacy medicine shelves"], "patron": r"hospital|salud|medic[oa]s?\b|\bpami\b|vacuna|health|medicaid|medicare|vaccine|obamacare"},
    {"clave": "escuela", "q": "classroom students school", "alt": ["university lecture hall", "empty classroom desks", "graduation caps"], "patron": r"escuela|docente|educaci|universidad|alumn|\bschools?\b|teachers?|education|college|student loan"},
    {"clave": "energia", "q": "oil pump field", "alt": ["oil refinery night", "gas station pumps", "drilling rig sunset"], "patron": r"petrole|vaca muerta|nafta|combustible|\bgas\b|\bypf\b|\boil\b|gasoline|energy|drilling"},
    {"clave": "campo", "q": "wheat field harvest tractor", "alt": ["cattle ranch pampas", "grain silos farm", "soybean field rows"], "patron": r"\bcampo\b|soja|trigo|retenciones|cosecha|farm|crops|tractor"},
    {"clave": "puerto", "q": "cargo port containers ship", "alt": ["container ship crane", "cargo trucks highway", "shipping port aerial"], "patron": r"exportaci|importaci|\bexports?\b|\bimports?\b|aranceles|comercio exterior|tariff|trade war"},
    {"clave": "pobreza", "q": "homeless poverty street", "alt": ["soup kitchen line", "shanty town houses", "old man bench city"], "patron": r"pobreza|indigencia|comedor|poverty|homeless|food stamps"},
    {"clave": "tecnologia", "q": "data center servers technology", "alt": ["computer code screen", "robot artificial intelligence", "smartphone apps hand"], "patron": r"inteligencia artificial|tecnolog|\bai\b|artificial intelligence|\bchips?\b|big tech"},
    {"clave": "vivienda", "q": "apartment buildings city", "alt": ["for rent sign window", "construction crane building", "keys new home"], "patron": r"alquiler|vivienda|inquilin|hipotec|\brent\b|housing|mortgage"},
    {"clave": "transporte", "q": "train station commuters", "alt": ["bus stop commuters", "subway train platform", "airport departures board"], "patron": r"colectivo|\btren|subte|boleto|transporte|transit|\btrains?\b|subway|airline"},
    {"clave": "clima", "q": "storm flood disaster", "alt": ["lightning storm city", "flooded street cars", "firefighters wildfire"], "patron": r"tormenta|inundaci|incendio|hurac|\bstorm|flood|wildfire|hurricane"},
]

PASADO = (r"\b(18|19)\d\d\b|\b200[0-9]\b|decada del|\blos (60|70|80|90|sesenta|setenta|ochenta|noventa)\b|hace \d+ anos|\bhistoria\b|"
          r"\bperon\b|\bevita\b|dictadura|malvinas|alfonsin|de la rua|corralito|convertibilidad|"
          r"\bhistory\b|founding fathers|reagan|nixon|\bjfk\b|great depression|decades ago|back in the (day|\d)|\bthe (60|70|80|90)s\b|\bin the (sixties|seventies|eighties|nineties)\b")
GRAVE = r"muert|fallec|tragedia|velorio|\bluto\b|murio|\bdied\b|\bdeath|killed|tragedy|mourn|funeral|carcel|prision\b|\bprison|\bjail|condena|sentenced"


def escena(texto):
    """La escena (celda, tribunal, góndola...) que corresponde a lo que se dice, o None.
    Cada escena tiene VARIAS búsquedas ('q' y 'alt'): antes toda nota de plata terminaba con el mismo maletín con billetes
    en todos los reels. Ahora se usa la búsqueda cuyas fotos menos se vieron últimamente."""
    t = norm(texto or "")
    for e in ESCENAS:
        if re.search(e["patron"], t):
            return dict(e, q=_menos_vista([e["q"]] + list(e.get("alt") or [])))
    return None


def _menos_vista(opciones):
    """La búsqueda cuyas fotos salieron hace más tiempo (o nunca). Sin datos, la primera."""
    try:
        from .bancos import variantes
        from .imagenes import _uso
        uso = _uso()
        def ultima(q):
            vs = variantes(q)
            return max([(uso.get(k) or {}).get("t", "") for k in vs] or [""])
        return min(opciones, key=lambda q: (ultima(q), opciones.index(q)))
    except Exception:
        return opciones[0]


def tono(texto):
    """'sepia' si habla del pasado, 'byn' si es grave (muerte, cárcel); si no, None (el motor alterna tonos suaves)."""
    t = norm(texto or "")
    if re.search(PASADO, t):
        return "sepia"
    if re.search(GRAVE, t):
        return "byn"
    return None
