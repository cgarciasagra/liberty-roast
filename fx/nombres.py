"""Nombres propios bien escritos y caras de quien habla.

La escucha transcribe nombres de oído ("Pablo Dugan"): acá se corrigen contra una lista de periodistas y políticos
conocidos (más los que el dueño agregue en datos/periodistas.json) antes de buscar su foto o ponerlos en pantalla.
"""
import os, re, json, difflib
from vl.comun import RAIZ, norm, log

CONOCIDOS = {
    "es": [
        # radio / TV / streaming (todos los bandos: la lista sirve para escribir bien el nombre, no para elegir a quién responder)
        "Pablo Duggan", "Víctor Hugo Morales", "Roberto Navarro", "Gustavo Sylvestre", "Alejandro Bercovich", "Jorge Rial",
        "Ari Lijalad", "Diego Brancatelli", "Julia Mengolini", "Gisela Marziotta", "Reynaldo Sietecase", "Ernesto Tenembaum",
        "María O'Donnell", "Mariano Navarro", "Cynthia García", "Pedro Brieger", "Gustavo Campana", "Néstor Dib",
        "Marcelo Longobardi", "Luis Novaresio", "Eduardo Feinmann", "Jonatan Viale", "Esteban Trebucq", "Luis Majul",
        "Alfredo Leuco", "Diego Leuco", "Jorge Lanata", "Carlos Pagni", "Joaquín Morales Solá", "Fernando Iglesias",
        "Antonio Laje", "Baby Etchecopar", "Viviana Canosa", "Agustín Laje", "Nicolás Márquez", "Fran Fijap", "Tomás Jurado",
        "Gordo Dan", "Daniel Parisini", "Mario Pergolini", "Alejandro Fantino", "Tomás Rebord", "Matías Martin",
        # política
        "Javier Milei", "Karina Milei", "Victoria Villarruel", "Luis Caputo", "Patricia Bullrich", "Guillermo Francos",
        "Manuel Adorni", "Federico Sturzenegger", "Sandra Pettovello", "Martín Menem", "Mauricio Macri",
        "Cristina Fernández de Kirchner", "Máximo Kirchner", "Axel Kicillof", "Sergio Massa", "Alberto Fernández",
        "Juan Grabois", "Myriam Bregman", "Nicolás del Caño", "Leandro Santoro", "Germán Martínez", "Mayra Mendoza",
        "Wado de Pedro", "Jorge Capitanich", "Ricardo Quintela", "Juan Manzur", "José Mayans", "Hugo Moyano", "Pablo Moyano",
    ],
    "en": [
        "Jon Favreau", "Jon Lovett", "Tommy Vietor", "Dan Pfeiffer", "Rachel Maddow", "Joy Reid", "Jen Psaki", "Chris Hayes",
        "Joe Scarborough", "Mika Brzezinski", "Don Lemon", "Jim Acosta", "Jake Tapper", "Anderson Cooper", "Hasan Piker",
        "Brian Tyler Cohen", "Michael Smerconish", "Stephen Colbert", "Jimmy Kimmel", "Seth Meyers", "John Oliver", "Bill Maher",
        "Joe Biden", "Kamala Harris", "Gavin Newsom", "Alexandria Ocasio-Cortez", "Bernie Sanders", "Chuck Schumer",
        "Nancy Pelosi", "Hakeem Jeffries", "Pete Buttigieg", "Tim Walz", "JB Pritzker", "Zohran Mamdani", "Jasmine Crockett",
        "Ilhan Omar", "Elizabeth Warren", "Adam Schiff", "Barack Obama", "Hillary Clinton",
        "Donald Trump", "JD Vance", "Marco Rubio", "Karoline Leavitt", "Pete Hegseth", "Elon Musk", "Ben Shapiro",
        "Charlie Kirk", "Tucker Carlson", "Megyn Kelly", "Sean Hannity", "Greg Gutfeld", "Jesse Watters", "Matt Walsh",
    ],
}


def _lista(idioma):
    out = list(CONOCIDOS.get(idioma, []))
    try:
        extra = json.load(open(os.path.join(RAIZ, "datos", "periodistas.json"), encoding="utf-8"))
        out += [x for x in (extra if isinstance(extra, list) else extra.get("nombres", [])) if isinstance(x, str)]
    except Exception:
        pass
    return out


def corregir(nombre, idioma="es"):
    """'Pablo Dugan' → 'Pablo Duggan'. Solo corrige si hay UN candidato muy parecido (y con el mismo nombre de pila
    o apellido casi igual); si no, devuelve el nombre tal cual."""
    n = re.sub(r"\s+", " ", (nombre or "").strip())
    if len(n.split()) < 2:
        return n
    nn = norm(n)
    lista = _lista(idioma)
    exactos = [x for x in lista if norm(x) == nn]
    if exactos:
        return exactos[0]
    puntos = sorted(((difflib.SequenceMatcher(None, nn, norm(x)).ratio(), x) for x in lista), reverse=True)
    if puntos and puntos[0][0] >= 0.86 and (len(puntos) < 2 or puntos[0][0] - puntos[1][0] >= 0.06):
        x = puntos[0][1]
        a, b = nn.split(), norm(x).split()
        if a[0] == b[0] or difflib.SequenceMatcher(None, a[-1], b[-1]).ratio() >= 0.8:
            if x != n:
                log("✏️ Nombre corregido: %s → %s" % (n, x))
            return x
    return n


def legible(slug_persona):
    """'pablo-duggan' → 'Pablo Duggan' (para buscar su foto en Wikipedia)."""
    partes = [p for p in re.split(r"[-_ ]+", slug_persona or "") if p and not p.isdigit()]
    if not partes:
        return ""
    t = " ".join(p.capitalize() if p not in ("de", "del", "la") else p for p in partes)
    return t
