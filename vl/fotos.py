"""
FOTOS QUE FALTAN · el sistema te avisa qué fotos le sumarían más
================================================================
Cruza tres cosas:
  1. Quién aparece en las noticias calientes (radar) de los últimos 14 días.
  2. Qué fotos ya hay en fotos/ (y de qué gestos: contento, enojado, pensativo, sorprendido, hablando).
  3. Lo que la IA pidió al escribir los guiones ("foto_que_falta").
Con eso arma una lista priorizada en un Issue fijo "📸 Fotos que necesito" (te llega mail cuando aparece
alguien urgente) y en el panel.

Uso:  python -m vl.fotos informe      (rápido, sin recortar: corre después de cada radar)
      python -m vl.fotos preparar     (recorta las fotos nuevas y actualiza el informe)
"""
import os, re, sys, json, datetime
from .comun import RAIZ, NOTICIAS, leer_estado, guardar_estado, leer_json, ahora, iso, desde_iso, norm, log

FOTOS = os.path.join(RAIZ, "fotos")
EXT = (".jpg", ".jpeg", ".png", ".webp")
TITULO_ISSUE = "📸 Fotos que necesito"

# persona: (clave en el nombre de archivo, [cómo aparece en los titulares])
PERSONAS = {
    "Javier Milei": ("javier-milei", [r"\bmilei\b(?! karina)", r"\bjavier milei\b"]),
    "Karina Milei": ("karina-milei", [r"\bkarina\b"]),
    "Luis Caputo": ("caputo", [r"\bcaputo\b", r"\btoto\b"]),
    "Patricia Bullrich": ("bullrich", [r"\bbullrich\b"]),
    "Victoria Villarruel": ("villarruel", [r"\bvillarruel\b"]),
    "Manuel Adorni": ("adorni", [r"\badorni\b"]),
    "Federico Sturzenegger": ("sturzenegger", [r"\bsturzenegger\b"]),
    "Guillermo Francos": ("francos", [r"\bfrancos\b"]),
    "Sandra Pettovello": ("pettovello", [r"\bpettovello\b"]),
    "Diego Santilli": ("santilli", [r"\bsantilli\b"]),
    "Pablo Quirno": ("quirno", [r"\bquirno\b"]),
    "Alejandra Monteoliva": ("monteoliva", [r"\bmonteoliva\b"]),
    "Carlos Presti": ("presti", [r"\bpresti\b"]),
    "Mario Lugones": ("lugones", [r"\blugones\b"]),
    "Luis Petri": ("petri", [r"\bpetri\b"]),
    "Martín Menem": ("martin-menem", [r"\bmart[ií]n menem\b"]),
    "Mariano Cúneo Libarona": ("cuneo-libarona", [r"\bc[uú]neo libarona\b"]),
    "José Luis Espert": ("espert", [r"\bespert\b"]),
    "Horacio Marín": ("horacio-marin", [r"\bhoracio mar[ií]n\b"]),
    "Mauricio Macri": ("macri", [r"\bmacri\b"]),
    "Luis Juez": ("juez", [r"\bluis juez\b", r"\bjuez\b(?= (dijo|apunt|critic|respond|cruz))"]),
    "Cristina Kirchner": ("cristina-kirchner", [r"\bcristina\b", r"\bcfk\b", r"\bla ex ?presidenta\b"]),
    "Máximo Kirchner": ("maximo-kirchner", [r"\bm[aá]ximo kirchner\b"]),
    "Axel Kicillof": ("kicillof", [r"\bkicillof\b"]),
    "Sergio Massa": ("massa", [r"\bmassa\b"]),
    "Alberto Fernández": ("alberto-fernandez", [r"\balberto fern[aá]ndez\b"]),
    "Juan Grabois": ("grabois", [r"\bgrabois\b"]),
    "Hugo Moyano": ("hugo-moyano", [r"\bhugo moyano\b", r"(?<!pablo )\bmoyano\b"]),
    "Pablo Moyano": ("pablo-moyano", [r"\bpablo moyano\b"]),
    "Roberto Baradel": ("baradel", [r"\bbaradel\b"]),
    "José Mayans": ("mayans", [r"\bmayans\b"]),
    "Germán Martínez": ("german-martinez", [r"\bgerm[aá]n mart[ií]nez\b"]),
    "Jorge Taiana": ("taiana", [r"\btaiana\b"]),
    "Gildo Insfrán": ("insfran", [r"\binsfr[aá]n\b"]),
    "Ricardo Quintela": ("quintela", [r"\bquintela\b"]),
    "Myriam Bregman": ("bregman", [r"\bbregman\b"]),
    "Donald Trump": ("trump", [r"\btrump\b"]),
    "Alejandro Fantino": ("fantino", [r"\bfantino\b"]),
    "Eduardo Feinmann": ("feinmann", [r"\bfeinmann\b"]),
    "Jonatan Viale": ("viale", [r"\bjonatan viale\b", r"\bviale\b"]),
    "Pablo Rossi": ("pablo-rossi", [r"\bpablo rossi\b"]),
    "Pedro Sánchez": ("pedro-sanchez", [r"\bpedro s[aá]nchez\b"]),
    "Lázaro Báez": ("lazaro-baez", [r"\bl[aá]zaro b[aá]ez\b", r"\bb[aá]ez\b"]),
    "José López": ("jose-lopez", [r"\bjos[eé] l[oó]pez\b"]),
    "Amado Boudou": ("boudou", [r"\bboudou\b"]),
    "Julio De Vido": ("de-vido", [r"\bde vido\b"]),
    "Lula da Silva": ("lula", [r"\blula\b"]),
    "Nayib Bukele": ("bukele", [r"\bbukele\b"]),
    "Papa León XIV": ("papa-leon", [r"\bpapa\b", r"\ble[oó]n xiv\b"]),
    "Kristalina Georgieva (FMI)": ("georgieva", [r"\bgeorgieva\b"]),
    # --- AMPLIACIÓN: figuras con más búsquedas y apariciones en noticias (fotos libres se buscan solas) ---
    # Gobierno, LLA y aliados
    'Santiago Caputo': ('santiago-caputo', [r"\bsantiago caputo\b"]),
    "Eduardo 'Lule' Menem": ('eduardo-menem', [r"\beduardo menem\b", r"\blule menem\b"]),
    'Daniel Scioli': ('daniel-scioli', [r"\bdaniel scioli\b", r"\bscioli\b"]),
    'Diana Mondino': ('diana-mondino', [r"\bdiana mondino\b", r"\bmondino\b"]),
    'Gerardo Werthein': ('gerardo-werthein', [r"\bgerardo werthein\b", r"\bwerthein\b"]),
    'Nicolás Posse': ('nicolas-posse', [r"\bnicolas posse\b"]),
    'Santiago Bausili': ('santiago-bausili', [r"\bsantiago bausili\b", r"\bbausili\b"]),
    'Alberto Benegas Lynch': ('alberto-benegas-lynch', [r"\balberto benegas lynch\b", r"\bbenegas lynch\b", r"\bbertie\b"]),
    'Lilia Lemoine': ('lilia-lemoine', [r"\blilia lemoine\b", r"\blemoine\b"]),
    'Ramiro Marra': ('ramiro-marra', [r"\bramiro marra\b"]),
    'Gabriel Bornoroni': ('gabriel-bornoroni', [r"\bgabriel bornoroni\b", r"\bbornoroni\b"]),
    'Karen Reichardt': ('karen-reichardt', [r"\bkaren reichardt\b", r"\breichardt\b"]),
    'Pilar Ramírez': ('pilar-ramirez', [r"\bpilar ramirez\b"]),
    'Juan Bautista Mahiques': ('juan-bautista-mahiques', [r"\bjuan bautista mahiques\b", r"\bmahiques\b"]),
    'Lisandro Catalán': ('lisandro-catalan', [r"\blisandro catalan\b"]),
    'Javier Lanari': ('javier-lanari', [r"\bjavier lanari\b", r"\blanari\b"]),
    'Agustín Laje': ('agustin-laje', [r"\bagustin laje\b"]),
    'Daniel Parisini (Gordo Dan)': ('daniel-parisini', [r"\bdaniel parisini\b", r"\bgordo dan\b", r"\bparisini\b"]),
    'Nicolás Márquez': ('nicolas-marquez', [r"\bnicolas marquez\b"]),
    'Iñaki Gutiérrez': ('inaki-gutierrez', [r"\binaki gutierrez\b"]),
    'Alejandro Fargosi': ('alejandro-fargosi', [r"\balejandro fargosi\b", r"\bfargosi\b"]),
    'Agustín Romo': ('agustin-romo', [r"\bagustin romo\b"]),
    'Ezequiel Atauche': ('ezequiel-atauche', [r"\bezequiel atauche\b", r"\batauche\b"]),
    'Florencia Arietto': ('florencia-arietto', [r"\bflorencia arietto\b", r"\barietto\b"]),
    'Peter Lamelas': ('peter-lamelas', [r"\bpeter lamelas\b", r"\blamelas\b"]),
    # PRO, UCR y provincias
    'Horacio Rodríguez Larreta': ('horacio-rodriguez-larreta', [r"\bhoracio rodriguez larreta\b", r"\blarreta\b"]),
    'Jorge Macri': ('jorge-macri', [r"\bjorge macri\b"]),
    'María Eugenia Vidal': ('maria-eugenia-vidal', [r"\bmaria eugenia vidal\b"]),
    'Cristian Ritondo': ('cristian-ritondo', [r"\bcristian ritondo\b", r"\britondo\b"]),
    'Fernando de Andreis': ('fernando-de-andreis', [r"\bfernando de andreis\b", r"\bde andreis\b"]),
    'Elisa Carrió': ('elisa-carrio', [r"\belisa carrio\b", r"\bcarrio\b", r"\blilita\b"]),
    'Ricardo López Murphy': ('ricardo-lopez-murphy', [r"\bricardo lopez murphy\b", r"\blopez murphy\b"]),
    'Miguel Ángel Pichetto': ('miguel-angel-pichetto', [r"\bmiguel angel pichetto\b", r"\bpichetto\b"]),
    'Emilio Monzó': ('emilio-monzo', [r"\bemilio monzo\b", r"\bmonzo\b"]),
    'Nicolás Massot': ('nicolas-massot', [r"\bnicolas massot\b", r"\bmassot\b"]),
    'Facundo Manes': ('facundo-manes', [r"\bfacundo manes\b"]),
    'Martín Lousteau': ('martin-lousteau', [r"\bmartin lousteau\b", r"\blousteau\b"]),
    'Gerardo Morales': ('gerardo-morales', [r"\bgerardo morales\b"]),
    'Rodrigo de Loredo': ('rodrigo-de-loredo', [r"\brodrigo de loredo\b", r"\bde loredo\b"]),
    'Florencio Randazzo': ('florencio-randazzo', [r"\bflorencio randazzo\b", r"\brandazzo\b"]),
    'Juan Schiaretti': ('juan-schiaretti', [r"\bjuan schiaretti\b", r"\bschiaretti\b"]),
    'Martín Llaryora': ('martin-llaryora', [r"\bmartin llaryora\b", r"\bllaryora\b"]),
    'Maximiliano Pullaro': ('maximiliano-pullaro', [r"\bmaximiliano pullaro\b", r"\bpullaro\b"]),
    'Alfredo Cornejo': ('alfredo-cornejo', [r"\balfredo cornejo\b", r"\bcornejo\b"]),
    'Rogelio Frigerio': ('rogelio-frigerio', [r"\brogelio frigerio\b", r"\bfrigerio\b"]),
    'Ignacio Torres': ('ignacio-torres', [r"\bignacio torres\b", r"\bnacho torres\b"]),
    'Leandro Zdero': ('leandro-zdero', [r"\bleandro zdero\b", r"\bzdero\b"]),
    'Claudio Poggi': ('claudio-poggi', [r"\bclaudio poggi\b", r"\bpoggi\b"]),
    'Marcelo Orrego': ('marcelo-orrego', [r"\bmarcelo orrego\b", r"\borrego\b"]),
    'Raúl Jalil': ('raul-jalil', [r"\braul jalil\b", r"\bjalil\b"]),
    'Osvaldo Jaldo': ('osvaldo-jaldo', [r"\bosvaldo jaldo\b", r"\bjaldo\b"]),
    'Gustavo Sáenz': ('gustavo-saenz', [r"\bgustavo saenz\b"]),
    'Carlos Sadir': ('carlos-sadir', [r"\bcarlos sadir\b", r"\bsadir\b"]),
    'Hugo Passalacqua': ('hugo-passalacqua', [r"\bhugo passalacqua\b", r"\bpassalacqua\b"]),
    'Rolando Figueroa': ('rolando-figueroa', [r"\brolando figueroa\b"]),
    'Alberto Weretilneck': ('alberto-weretilneck', [r"\balberto weretilneck\b", r"\bweretilneck\b"]),
    'Gustavo Valdés': ('gustavo-valdes', [r"\bgustavo valdes\b"]),
    'Juan Pablo Valdés': ('juan-pablo-valdes', [r"\bjuan pablo valdes\b"]),
    'Sergio Ziliotto': ('sergio-ziliotto', [r"\bsergio ziliotto\b", r"\bziliotto\b"]),
    'Gerardo Zamora': ('gerardo-zamora', [r"\bgerardo zamora\b"]),
    'Claudio Vidal': ('claudio-vidal', [r"\bclaudio vidal\b"]),
    'Gustavo Melella': ('gustavo-melella', [r"\bgustavo melella\b", r"\bmelella\b"]),
    'Juan Manzur': ('juan-manzur', [r"\bjuan manzur\b", r"\bmanzur\b"]),
    'Jorge Capitanich': ('jorge-capitanich', [r"\bjorge capitanich\b", r"\bcapitanich\b", r"\bcoqui\b"]),
    # Kirchnerismo, peronismo e izquierda
    "Eduardo 'Wado' de Pedro": ('eduardo-de-pedro', [r"\beduardo de pedro\b", r"\bwado de pedro\b", r"\bwado\b"]),
    'Sergio Berni': ('sergio-berni', [r"\bsergio berni\b", r"\bberni\b"]),
    'Aníbal Fernández': ('anibal-fernandez', [r"\banibal fernandez\b"]),
    "Andrés 'Cuervo' Larroque": ('andres-larroque', [r"\bandres larroque\b", r"\blarroque\b"]),
    'Mayra Mendoza': ('mayra-mendoza', [r"\bmayra mendoza\b"]),
    'Victoria Tolosa Paz': ('victoria-tolosa-paz', [r"\bvictoria tolosa paz\b", r"\btolosa paz\b"]),
    'Agustín Rossi': ('agustin-rossi', [r"\bagustin rossi\b"]),
    'Juliana Di Tullio': ('juliana-di-tullio', [r"\bjuliana di tullio\b", r"\bdi tullio\b"]),
    'Leopoldo Moreau': ('leopoldo-moreau', [r"\bleopoldo moreau\b", r"\bmoreau\b"]),
    'Itai Hagman': ('itai-hagman', [r"\bitai hagman\b", r"\bhagman\b"]),
    'Carlos Bianco': ('carlos-bianco', [r"\bcarlos bianco\b"]),
    'Leandro Santoro': ('leandro-santoro', [r"\bleandro santoro\b", r"\bsantoro\b"]),
    'Mariano Recalde': ('mariano-recalde', [r"\bmariano recalde\b"]),
    'Oscar Parrilli': ('oscar-parrilli', [r"\boscar parrilli\b", r"\bparrilli\b"]),
    'Teresa García': ('teresa-garcia', [r"\bteresa garcia\b"]),
    'Julio Alak': ('julio-alak', [r"\bjulio alak\b", r"\balak\b"]),
    'Fernando Espinoza': ('fernando-espinoza', [r"\bfernando espinoza\b"]),
    'Jorge Ferraresi': ('jorge-ferraresi', [r"\bjorge ferraresi\b", r"\bferraresi\b"]),
    'Martín Insaurralde': ('martin-insaurralde', [r"\bmartin insaurralde\b", r"\binsaurralde\b"]),
    "Luis D'Elía": ('luis-d-elia', [r"\bluis d'elia\b", r"\bd'elia\b", r"\bdelia\b"]),
    'Guillermo Moreno': ('guillermo-moreno', [r"\bguillermo moreno\b"]),
    'Milagro Sala': ('milagro-sala', [r"\bmilagro sala\b"]),
    'Estela de Carlotto': ('estela-de-carlotto', [r"\bestela de carlotto\b", r"\bcarlotto\b"]),
    'Eduardo Belliboni': ('eduardo-belliboni', [r"\beduardo belliboni\b", r"\bbelliboni\b"]),
    'Emilio Pérsico': ('emilio-persico', [r"\bemilio persico\b", r"\bpersico\b"]),
    'Nicolás del Caño': ('nicolas-del-cano', [r"\bnicolas del cano\b", r"\bdel cano\b"]),
    'Gabriel Solano': ('gabriel-solano', [r"\bgabriel solano\b"]),
    'Romina del Plá': ('romina-del-pla', [r"\bromina del pla\b", r"\bdel pla\b"]),
    # Sindicalismo
    'Héctor Daer': ('hector-daer', [r"\bhector daer\b", r"\bdaer\b"]),
    'Carlos Acuña': ('carlos-acuna', [r"\bcarlos acuna\b"]),
    'Jorge Sola': ('jorge-sola', [r"\bjorge sola\b"]),
    'Cristian Jerónimo': ('cristian-jeronimo', [r"\bcristian jeronimo\b"]),
    'Octavio Argüello': ('octavio-arguello', [r"\boctavio arguello\b"]),
    'Hugo Yasky': ('hugo-yasky', [r"\bhugo yasky\b", r"\byasky\b"]),
    'Rodolfo Aguiar': ('rodolfo-aguiar', [r"\brodolfo aguiar\b"]),
    'Luis Barrionuevo': ('luis-barrionuevo', [r"\bluis barrionuevo\b", r"\bbarrionuevo\b"]),
    'Gerardo Martínez (UOCRA)': ('gerardo-martinez', [r"\bgerardo martinez\b"]),
    'Abel Furlán': ('abel-furlan', [r"\babel furlan\b", r"\bfurlan\b"]),
    'Sergio Palazzo': ('sergio-palazzo', [r"\bsergio palazzo\b", r"\bpalazzo\b"]),
    'Omar Maturano': ('omar-maturano', [r"\bomar maturano\b", r"\bmaturano\b"]),
    "Rubén 'Pollo' Sobrero": ('ruben-sobrero', [r"\bruben sobrero\b", r"\bsobrero\b"]),
    # Justicia
    'Horacio Rosatti': ('horacio-rosatti', [r"\bhoracio rosatti\b", r"\brosatti\b"]),
    'Carlos Rosenkrantz': ('carlos-rosenkrantz', [r"\bcarlos rosenkrantz\b", r"\brosenkrantz\b"]),
    'Ricardo Lorenzetti': ('ricardo-lorenzetti', [r"\bricardo lorenzetti\b", r"\blorenzetti\b"]),
    'Ariel Lijo': ('ariel-lijo', [r"\bariel lijo\b", r"\blijo\b"]),
    'Manuel García-Mansilla': ('manuel-garcia-mansilla', [r"\bmanuel garcia-mansilla\b", r"\bgarcia mansilla\b"]),
    'Julián Ercolini': ('julian-ercolini', [r"\bjulian ercolini\b", r"\bercolini\b"]),
    'Diego Luciani': ('diego-luciani', [r"\bdiego luciani\b", r"\bluciani\b"]),
    'Sebastián Casanello': ('sebastian-casanello', [r"\bsebastian casanello\b", r"\bcasanello\b"]),
    'María Romilda Servini': ('maria-romilda-servini', [r"\bmaria romilda servini\b", r"\bservini\b"]),
    'Gerardo Pollicita': ('gerardo-pollicita', [r"\bgerardo pollicita\b", r"\bpollicita\b"]),
    'Carlos Stornelli': ('carlos-stornelli', [r"\bcarlos stornelli\b", r"\bstornelli\b"]),
    # Periodistas y comunicadores
    'Luis Majul': ('luis-majul', [r"\bluis majul\b", r"\bmajul\b"]),
    'Marcelo Longobardi': ('marcelo-longobardi', [r"\bmarcelo longobardi\b", r"\blongobardi\b"]),
    'Diego Leuco': ('diego-leuco', [r"\bdiego leuco\b"]),
    'Alfredo Leuco': ('alfredo-leuco', [r"\balfredo leuco\b"]),
    'Nelson Castro': ('nelson-castro', [r"\bnelson castro\b"]),
    'Cristina Pérez': ('cristina-perez', [r"\bcristina perez\b"]),
    'Esteban Trebucq': ('esteban-trebucq', [r"\besteban trebucq\b", r"\btrebucq\b"]),
    'Antonio Laje': ('antonio-laje', [r"\bantonio laje\b"]),
    'Baby Etchecopar': ('baby-etchecopar', [r"\bbaby etchecopar\b", r"\betchecopar\b"]),
    'Mirtha Legrand': ('mirtha-legrand', [r"\bmirtha legrand\b", r"\bmirtha\b"]),
    'Víctor Hugo Morales': ('victor-hugo-morales', [r"\bvictor hugo morales\b", r"\bvictor hugo\b"]),
    'Roberto Navarro': ('roberto-navarro', [r"\broberto navarro\b"]),
    'Gustavo Sylvestre': ('gustavo-sylvestre', [r"\bgustavo sylvestre\b", r"\bsylvestre\b"]),
    'Pablo Duggan': ('pablo-duggan', [r"\bpablo duggan\b", r"\bduggan\b"]),
    'Mario Pergolini': ('mario-pergolini', [r"\bmario pergolini\b", r"\bpergolini\b"]),
    'Alejandro Bercovich': ('alejandro-bercovich', [r"\balejandro bercovich\b", r"\bbercovich\b"]),
    'Carlos Pagni': ('carlos-pagni', [r"\bcarlos pagni\b", r"\bpagni\b"]),
    'Joaquín Morales Solá': ('joaquin-morales-sola', [r"\bjoaquin morales sola\b", r"\bmorales sola\b"]),
    'Laura Di Marco': ('laura-di-marco', [r"\blaura di marco\b", r"\bdi marco\b"]),
    'Jorge Asís': ('jorge-asis', [r"\bjorge asis\b"]),
    'Marcelo Bonelli': ('marcelo-bonelli', [r"\bmarcelo bonelli\b", r"\bbonelli\b"]),
    'Ernesto Tenembaum': ('ernesto-tenembaum', [r"\bernesto tenembaum\b", r"\btenembaum\b"]),
    'Reynaldo Sietecase': ('reynaldo-sietecase', [r"\breynaldo sietecase\b", r"\bsietecase\b"]),
    'Jorge Rial': ('jorge-rial', [r"\bjorge rial\b"]),
    'Fernando Iglesias': ('fernando-iglesias', [r"\bfernando iglesias\b"]),
    'Javier Negre': ('javier-negre', [r"\bjavier negre\b"]),
    'Fernando Carnota': ('fernando-carnota', [r"\bfernando carnota\b", r"\bcarnota\b"]),
    # Empresarios, deporte y sociedad
    'Marcos Galperin': ('marcos-galperin', [r"\bmarcos galperin\b", r"\bgalperin\b"]),
    'Paolo Rocca': ('paolo-rocca', [r"\bpaolo rocca\b"]),
    'Eduardo Eurnekian': ('eduardo-eurnekian', [r"\beduardo eurnekian\b", r"\beurnekian\b"]),
    'Héctor Magnetto': ('hector-magnetto', [r"\bhector magnetto\b", r"\bmagnetto\b"]),
    "Claudio 'Chiqui' Tapia": ('claudio-tapia', [r"\bclaudio tapia\b", r"\bchiqui tapia\b"]),
    'Juan Román Riquelme': ('juan-roman-riquelme', [r"\bjuan roman riquelme\b", r"\briquelme\b"]),
    'Lionel Messi': ('lionel-messi', [r"\blionel messi\b", r"\bmessi\b"]),
    # Internacionales (vistos desde Argentina)
    'Elon Musk': ('elon-musk', [r"\belon musk\b", r"\bmusk\b"]),
    'Scott Bessent': ('scott-bessent', [r"\bscott bessent\b", r"\bbessent\b"]),
    'Marco Rubio': ('marco-rubio', [r"\bmarco rubio\b"]),
    'JD Vance': ('jd-vance', [r"\bjd vance\b", r"\bvance\b"]),
    'Gustavo Petro': ('gustavo-petro', [r"\bgustavo petro\b", r"\bpetro\b"]),
    'Nicolás Maduro': ('nicolas-maduro', [r"\bnicolas maduro\b", r"\bmaduro\b"]),
    'María Corina Machado': ('maria-corina-machado', [r"\bmaria corina machado\b", r"\bcorina machado\b"]),
    'Gabriel Boric': ('gabriel-boric', [r"\bgabriel boric\b", r"\bboric\b"]),
    'José Antonio Kast': ('jose-antonio-kast', [r"\bjose antonio kast\b", r"\bkast\b"]),
    'Santiago Peña': ('santiago-pena', [r"\bsantiago pena\b"]),
    'Yamandú Orsi': ('yamandu-orsi', [r"\byamandu orsi\b", r"\borsi\b"]),
    'Luis Lacalle Pou': ('luis-lacalle-pou', [r"\bluis lacalle pou\b", r"\blacalle pou\b"]),
    'Daniel Noboa': ('daniel-noboa', [r"\bdaniel noboa\b", r"\bnoboa\b"]),
    'Rodrigo Paz': ('rodrigo-paz', [r"\brodrigo paz\b"]),
    'Claudia Sheinbaum': ('claudia-sheinbaum', [r"\bclaudia sheinbaum\b", r"\bsheinbaum\b"]),
    'Giorgia Meloni': ('giorgia-meloni', [r"\bgiorgia meloni\b", r"\bmeloni\b"]),
    'Santiago Abascal': ('santiago-abascal', [r"\bsantiago abascal\b", r"\babascal\b"]),
    'Isabel Díaz Ayuso': ('isabel-diaz-ayuso', [r"\bisabel diaz ayuso\b", r"\bayuso\b"]),
    'Benjamín Netanyahu': ('benjamin-netanyahu', [r"\bbenjamin netanyahu\b", r"\bnetanyahu\b"]),
    'Volodímir Zelenski': ('volodimir-zelenski', [r"\bvolodimir zelenski\b", r"\bzelenski\b", r"\bzelensky\b"]),
    'Vladimir Putin': ('vladimir-putin', [r"\bvladimir putin\b", r"\bputin\b"]),
    'Xi Jinping': ('xi-jinping', [r"\bxi jinping\b"]),
    'Emmanuel Macron': ('emmanuel-macron', [r"\bemmanuel macron\b", r"\bmacron\b"]),
    # --- figuras históricas (las fotos de ellos van en sepia cuando se habla del pasado) ---
    'Fernando de la Rúa': ('fernando-de-la-rua', [r"\bde la rua\b"]),
    'Domingo Cavallo': ('domingo-cavallo', [r"\bcavallo\b"]),
    'Carlos Menem': ('carlos-menem', [r"\bcarlos (saul )?menem\b", r"\bel menemismo\b"]),
    'Eduardo Duhalde': ('eduardo-duhalde', [r"\bduhalde\b"]),
    'Raúl Alfonsín': ('raul-alfonsin', [r"\balfonsin\b"]),
    'Juan Domingo Perón': ('juan-domingo-peron', [r"\bperon\b"]),
    'Eva Perón': ('eva-peron', [r"\bevita\b", r"\beva peron\b"]),
    'Néstor Kirchner': ('nestor-kirchner', [r"\bnestor( kirchner)?\b"]),
    'Mauricio Macri (presidente 2015-2019)': ('mauricio-macri-2015', [r"\bmacrismo\b"]),
    'Arturo Frondizi': ('arturo-frondizi', [r"\bfrondizi\b"]),
    'José Alfredo Martínez de Hoz': ('martinez-de-hoz', [r"\bmartinez de hoz\b"]),
    'Juan Bautista Alberdi': ('juan-bautista-alberdi', [r"\balberdi\b"]),
    'Domingo Faustino Sarmiento': ('domingo-sarmiento', [r"\bsarmiento\b"]),
    'Julio Argentino Roca': ('julio-argentino-roca', [r"\bjulio a(rgentino)?\.? roca\b"]),
}
LUGARES = {
    "Casa Rosada": ("casa-rosada", [r"\bcasa rosada\b"]),
    "Dirigentes de la CGT": ("cgt", [r"\bcgt\b"]),
    "Congreso (fachada o recinto)": ("congreso", [r"\bcongreso\b", r"\bdiputados\b", r"\bsenado\b"]),
    "Marcha / piquete": ("marcha", [r"\bmarcha\b", r"\bpiquete\b", r"\bparo\b", r"\bmovilizaci[oó]n\b"]),
    "Billetes / dólar": ("dolar", [r"\bd[oó]lar\b", r"\bbilletes?\b"]),
    "Supermercado / precios": ("supermercado", [r"\bprecios\b", r"\binflaci[oó]n\b", r"\bsupermercado\b"]),
}
GESTOS = {
    "contento / festejando": r"sonr|feliz|content|festej|brazos|pulgar|bravo|riendo|risa|guin|aplaud|saluda|\bv\b|victoria",
    "enojado / serio": r"enoj|serio|seria|decepcion|callar|frunc|asco|bronca|diciendo-no|furios|comisura",
    "pensativo / preocupado": r"pensativ|preocup|dedos|manos-entrel|duda|llor|triste",
    "sorprendido": r"sorprend|asombr|boca-abierta|shock",
    "hablando / señalando": r"diserta|discurso|senal|explic|habl|oratoria|arenga|microfono|estrado|marcando|levantando",
}
from . import pais as _pais
_pais.aplicar(globals(), "fotos")   # 12/12: canal de otro país → sus datos (vl/pais_us.py)


def _archivos():
    if not os.path.isdir(FOTOS):
        return []
    return [re.sub(r"[^a-z0-9]+", "-", norm(os.path.splitext(f)[0])).strip("-")
            for f in os.listdir(FOTOS) if f.lower().endswith(EXT)]


def _de(clave, archivos):
    partes = clave.split("-")
    return [a for a in archivos if all(p in a.split("-") for p in partes)
            and not (clave == "javier-milei" and "karina" in a)]


def registrar_menciones(est, items):
    """Guarda quién aparece en las noticias del radar (cada noticia cuenta una vez)."""
    dem = est.setdefault("fotos_demanda", {})
    hoy = ahora().strftime("%Y-%m-%d")
    for it in items[:40]:
        txt = norm(" ".join([it.get("titulo", "")] + it.get("otros_titulos", [])[:5]))
        nid = str(it.get("id") or it.get("titulo", ""))[:60]
        for nombre, (clave, pats) in list(PERSONAS.items()) + list(LUGARES.items()):
            if any(re.search(norm(p), txt) for p in pats):
                d = dem.setdefault(nombre, {})
                if nid not in d:
                    d[nid] = hoy
    corte = (ahora() - datetime.timedelta(days=14)).strftime("%Y-%m-%d")
    for nombre in list(dem):
        dem[nombre] = {k: v for k, v in dem[nombre].items() if v >= corte}
        if not dem[nombre]:
            dem.pop(nombre)


def registrar_pedido(est, texto):
    """La IA, al escribir un guion, dice qué foto le hubiera servido y no estaba."""
    texto = (texto or "").strip()
    if not texto or len(texto) > 80:
        return
    p = est.setdefault("fotos_pedidas", {})
    k = norm(texto)
    p[k] = {"texto": texto, "n": p.get(k, {}).get("n", 0) + 1, "ultima": iso()}
    if len(p) > 60:
        for k2 in sorted(p, key=lambda x: p[x]["ultima"])[:len(p) - 60]:
            p.pop(k2)


def informe(est):
    archivos = _archivos()
    dem = est.get("fotos_demanda", {})
    filas = []
    for nombre, (clave, _) in list(PERSONAS.items()) + list(LUGARES.items()):
        n_men = len(dem.get(nombre, {}))
        es_persona = nombre in PERSONAS
        fotos = _de(clave, archivos) if es_persona else [a for a in archivos if a.startswith(clave)]
        gestos_ok = {g for g, pat in GESTOS.items() if any(re.search(pat, f) for f in fotos)} if es_persona else set()
        faltan = [g for g in GESTOS if g not in gestos_ok] if es_persona else []
        if not fotos and n_men >= 2:
            nivel = "urgente"
        elif es_persona and fotos and n_men >= 3 and len(faltan) >= 2:
            nivel = "sumaria"
        elif not fotos and n_men == 1:
            nivel = "pronto"
        else:
            continue
        filas.append({"nombre": nombre, "clave": clave, "menciones": n_men, "fotos": len(fotos),
                      "faltan": faltan[:3], "nivel": nivel, "persona": es_persona})
    orden = {"urgente": 0, "sumaria": 1, "pronto": 2}
    filas.sort(key=lambda f: (orden[f["nivel"]], -f["menciones"]))
    pedidos = sorted(est.get("fotos_pedidas", {}).values(), key=lambda x: -x["n"])[:8]
    est["fotos_informe"] = {"actualizado": iso(), "total_fotos": len(archivos), "filas": filas[:25],
                            "pedidos": pedidos}
    return est["fotos_informe"]


def _cuerpo(inf):
    sug = lambda f: ("%s-%s.jpg" % (f["clave"], f["faltan"][0].split(" /")[0].replace(" ", "-"))) if f["faltan"] \
        else "%s.jpg" % f["clave"]
    L = ["Lista armada sola con las noticias de los últimos 14 días. Se actualiza después de cada radar.",
         "**Cómo pasarlas:** subilas a la carpeta [fotos](../tree/main/fotos) (Add file → Upload files) o mandáselas a Claude.",
         "Fotos nítidas, de la cintura para arriba, con buena luz. Nombre = quién + gesto (ej. `karina-milei-riendo.jpg`).", ""]
    tit = {"urgente": "🔴 Urgente: salen seguido en las noticias y no hay ninguna foto",
           "sumaria": "🟡 Sumaría variedad de gestos (salen mucho y hay pocos gestos)",
           "pronto": "⚪ Por si acaso: aparecieron una vez"}
    for nivel in ("urgente", "sumaria", "pronto"):
        fs = [f for f in inf["filas"] if f["nivel"] == nivel]
        if not fs:
            continue
        L.append("### " + tit[nivel])
        for f in fs:
            extra = (" · faltan gestos: " + ", ".join(f["faltan"])) if f["faltan"] and f["fotos"] else \
                    (" · ideal 3 gestos: contento, enojado y hablando" if f["persona"] else "")
            L.append("- **%s** — %d %s · %d %s%s · nombre sugerido: `%s`" % (f["nombre"], f["menciones"], "noticia" if f["menciones"] == 1 else "noticias",
                     f["fotos"], "foto" if f["fotos"] == 1 else "fotos", extra, sug(f)))
        L.append("")
    if inf["pedidos"]:
        L.append("### 🤖 Fotos que la IA hubiera usado y no encontró")
        L += ["- %s (%d %s)" % (p["texto"], p["n"], "vez" if p["n"] == 1 else "veces") for p in inf["pedidos"]]
        L.append("")
    L.append("_Hoy hay %d fotos en el sistema._" % inf["total_fotos"])
    return "\n".join(L)


def publicar_informe(est):
    """Ya NO pide fotos por mail: las que faltan se bajan solas de Wikimedia Commons (fotos libres) y el panel muestra el estado."""
    inf = informe(est)
    faltan = [f for f in inf["filas"] if f["persona"] and f["fotos"] == 0][:8]
    bajadas = []
    for f in faltan:
        try:
            from . import bancos
            if bancos.foto_persona(f["nombre"].split(" (")[0]):
                bajadas.append(f["nombre"])
                f["libre"] = True
        except Exception as e:
            log("Foto libre de %s: %s" % (f["nombre"], str(e)[:120]))
    if bajadas:
        log("Fotos bajadas solas de Commons: " + ", ".join(bajadas))
    # se cierra el aviso viejo de GitHub (era el que mandaba los mails pidiendo fotos)
    try:
        from . import github
        if github.activo() and not est.get("fotos_issue_cerrado"):
            for it in github._req("GET", "/repos/%s/issues?state=open&labels=fotos&per_page=20" % github.repo()):
                if it["title"] == TITULO_ISSUE:
                    github.cerrar(it["number"], ["fotos"])
            est["fotos_issue_cerrado"] = True
    except Exception as e:
        log("No pude cerrar el aviso de fotos:", str(e)[:120])
    log("Informe de fotos: %d sin foto propia (%d resueltas con fotos libres)" % (len(faltan), len(bajadas)))


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "informe"
    est = leer_estado()
    if arg == "preparar":
        from . import imagenes
        cat = imagenes.preparar()
        log("Catálogo de imágenes: %d (%d recortes)" % (len(cat), sum(1 for v in cat.values() if v["tipo"] == "recorte")))
    registrar_menciones(est, leer_json(NOTICIAS, {"items": []}).get("items", []))
    try:
        publicar_informe(est)
    except Exception as e:
        log("No pude actualizar el informe de fotos:", e)
    guardar_estado(est)


if __name__ == "__main__":
    main()
