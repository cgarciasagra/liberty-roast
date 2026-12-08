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
    "Donald Trump": ("donald-trump", [r"\btrump\b"]),
    "JD Vance": ("jd-vance", [r"\bvance\b"]),
    "Marco Rubio": ("marco-rubio", [r"\brubio\b"]),
    "Karoline Leavitt": ("karoline-leavitt", [r"\bleavitt\b"]),
    "Pete Hegseth": ("pete-hegseth", [r"\bhegseth\b"]),
    "Pam Bondi": ("pam-bondi", [r"\bbondi\b"]),
    "Scott Bessent": ("scott-bessent", [r"\bbessent\b"]),
    "Kristi Noem": ("kristi-noem", [r"\bnoem\b"]),
    "Tom Homan": ("tom-homan", [r"\bhoman\b"]),
    "Mike Johnson (Speaker)": ("mike-johnson", [r"\bspeaker johnson\b", r"\bmike johnson\b"]),
    "Elon Musk": ("elon-musk", [r"\bmusk\b"]),
    "Robert F. Kennedy Jr.": ("robert-f-kennedy", [r"\brfk\b", r"\bkennedy jr\b"]),
    "Joe Biden": ("joe-biden", [r"\bbiden\b"]),
    "Kamala Harris": ("kamala-harris", [r"\bkamala\b", r"\bharris\b"]),
    "Barack Obama": ("barack-obama", [r"\bobama\b"]),
    "Hillary Clinton": ("hillary-clinton", [r"\bhillary\b"]),
    "Gavin Newsom": ("gavin-newsom", [r"\bnewsom\b"]),
    "Alexandria Ocasio-Cortez": ("alexandria-ocasio-cortez", [r"\baoc\b", r"\bocasio-cortez\b"]),
    "Nancy Pelosi": ("nancy-pelosi", [r"\bpelosi\b"]),
    "Chuck Schumer": ("chuck-schumer", [r"\bschumer\b"]),
    "Hakeem Jeffries": ("hakeem-jeffries", [r"\bjeffries\b"]),
    "Zohran Mamdani": ("zohran-mamdani", [r"\bmamdani\b"]),
    "JB Pritzker": ("jb-pritzker", [r"\bpritzker\b"]),
    "Tim Walz": ("tim-walz", [r"\bwalz\b"]),
    "Pete Buttigieg": ("pete-buttigieg", [r"\bbuttigieg\b"]),
    "Josh Shapiro": ("josh-shapiro", [r"\bjosh shapiro\b"]),
    "Gretchen Whitmer": ("gretchen-whitmer", [r"\bwhitmer\b"]),
    "Bernie Sanders": ("bernie-sanders", [r"\bbernie\b", r"\bsanders\b"]),
    "Elizabeth Warren": ("elizabeth-warren", [r"\bwarren\b"]),
    "Jasmine Crockett": ("jasmine-crockett", [r"\bcrockett\b"]),
    "Ilhan Omar": ("ilhan-omar", [r"\bilhan\b", r"\bomar\b"]),
    "Hunter Biden": ("hunter-biden", [r"\bhunter biden\b"]),
    "Andrew Cuomo": ("andrew-cuomo", [r"\bcuomo\b"]),
    "Javier Milei": ("javier-milei", [r"\bmilei\b"]),
    # --- AMPLIACIÓN: figuras con más búsquedas y apariciones en noticias (fotos libres se buscan solas) ---
    # Administration and White House
    'Howard Lutnick': ('howard-lutnick', [r"\bhoward lutnick\b", r"\blutnick\b"]),
    'Doug Burgum': ('doug-burgum', [r"\bdoug burgum\b", r"\bburgum\b"]),
    'Chris Wright (Energy)': ('chris-wright', [r"\bchris wright\b", r"\benergy secretary chris wright\b"]),
    'Brooke Rollins': ('brooke-rollins', [r"\bbrooke rollins\b"]),
    'Linda McMahon': ('linda-mcmahon', [r"\blinda mcmahon\b", r"\bmcmahon\b"]),
    'Sean Duffy': ('sean-duffy', [r"\bsean duffy\b"]),
    'Lori Chavez-DeRemer': ('lori-chavez-deremer', [r"\blori chavez-deremer\b", r"\bchavez-deremer\b", r"\bchavez deremer\b"]),
    'Doug Collins': ('doug-collins', [r"\bdoug collins\b"]),
    'Scott Turner': ('scott-turner', [r"\bscott turner\b"]),
    'Tulsi Gabbard': ('tulsi-gabbard', [r"\btulsi gabbard\b", r"\bgabbard\b", r"\btulsi\b"]),
    'Kash Patel': ('kash-patel', [r"\bkash patel\b", r"\bkash\b"]),
    'Dan Bongino': ('dan-bongino', [r"\bdan bongino\b", r"\bbongino\b"]),
    'John Ratcliffe': ('john-ratcliffe', [r"\bjohn ratcliffe\b", r"\bratcliffe\b"]),
    'Lee Zeldin': ('lee-zeldin', [r"\blee zeldin\b", r"\bzeldin\b"]),
    'Russ Vought': ('russ-vought', [r"\bruss vought\b", r"\bvought\b"]),
    'Jamieson Greer': ('jamieson-greer', [r"\bjamieson greer\b"]),
    'Susie Wiles': ('susie-wiles', [r"\bsusie wiles\b"]),
    'Stephen Miller': ('stephen-miller', [r"\bstephen miller\b"]),
    'Mike Waltz': ('mike-waltz', [r"\bmike waltz\b", r"\bwaltz\b"]),
    'Steve Witkoff': ('steve-witkoff', [r"\bsteve witkoff\b", r"\bwitkoff\b"]),
    'Elise Stefanik': ('elise-stefanik', [r"\belise stefanik\b", r"\bstefanik\b"]),
    'Kelly Loeffler': ('kelly-loeffler', [r"\bkelly loeffler\b", r"\bloeffler\b"]),
    'Mehmet Oz': ('mehmet-oz', [r"\bmehmet oz\b", r"\bdr\. oz\b"]),
    'Marty Makary': ('marty-makary', [r"\bmarty makary\b", r"\bmakary\b"]),
    'Jay Bhattacharya': ('jay-bhattacharya', [r"\bjay bhattacharya\b", r"\bbhattacharya\b"]),
    'Todd Blanche': ('todd-blanche', [r"\btodd blanche\b"]),
    'Kevin Hassett': ('kevin-hassett', [r"\bkevin hassett\b", r"\bhassett\b"]),
    'Kevin Warsh': ('kevin-warsh', [r"\bkevin warsh\b", r"\bwarsh\b"]),
    'Jerome Powell': ('jerome-powell', [r"\bjerome powell\b", r"\bpowell\b"]),
    'Stephen Miran': ('stephen-miran', [r"\bstephen miran\b", r"\bmiran\b"]),
    'Peter Navarro': ('peter-navarro', [r"\bpeter navarro\b", r"\bnavarro\b"]),
    'Sergio Gor': ('sergio-gor', [r"\bsergio gor\b"]),
    'Steve Bannon': ('steve-bannon', [r"\bsteve bannon\b", r"\bbannon\b"]),
    'Melania Trump': ('melania-trump', [r"\bmelania trump\b", r"\bmelania\b"]),
    'Donald Trump Jr.': ('donald-trump-jr', [r"\bdonald trump jr.\b", r"\btrump jr\b", r"\bdon jr\b"]),
    'Eric Trump': ('eric-trump', [r"\beric trump\b"]),
    'Ivanka Trump': ('ivanka-trump', [r"\bivanka trump\b", r"\bivanka\b"]),
    'Jared Kushner': ('jared-kushner', [r"\bjared kushner\b", r"\bkushner\b"]),
    'Lara Trump': ('lara-trump', [r"\blara trump\b"]),
    # Congress — Republicans
    'John Thune': ('john-thune', [r"\bjohn thune\b", r"\bthune\b"]),
    'Steve Scalise': ('steve-scalise', [r"\bsteve scalise\b", r"\bscalise\b"]),
    'Tom Emmer': ('tom-emmer', [r"\btom emmer\b", r"\bemmer\b"]),
    'Mitch McConnell': ('mitch-mcconnell', [r"\bmitch mcconnell\b", r"\bmcconnell\b"]),
    'Ted Cruz': ('ted-cruz', [r"\bted cruz\b", r"\bsenator cruz\b"]),
    'Rand Paul': ('rand-paul', [r"\brand paul\b"]),
    'Josh Hawley': ('josh-hawley', [r"\bjosh hawley\b", r"\bhawley\b"]),
    'Lindsey Graham': ('lindsey-graham', [r"\blindsey graham\b"]),
    'Tom Cotton': ('tom-cotton', [r"\btom cotton\b"]),
    'Tim Scott': ('tim-scott', [r"\btim scott\b"]),
    'Marsha Blackburn': ('marsha-blackburn', [r"\bmarsha blackburn\b", r"\bblackburn\b"]),
    'Rick Scott': ('rick-scott', [r"\brick scott\b"]),
    'Mike Lee': ('mike-lee', [r"\bmike lee\b", r"\bsenator mike lee\b"]),
    'Ron Johnson': ('ron-johnson', [r"\bron johnson\b", r"\bsenator ron johnson\b"]),
    'John Kennedy (Senator)': ('john-kennedy', [r"\bjohn kennedy\b", r"\bsenator john kennedy\b", r"\bsen\. john kennedy\b"]),
    'Lisa Murkowski': ('lisa-murkowski', [r"\blisa murkowski\b", r"\bmurkowski\b"]),
    'Susan Collins': ('susan-collins', [r"\bsusan collins\b"]),
    'Thom Tillis': ('thom-tillis', [r"\bthom tillis\b", r"\btillis\b"]),
    'Tommy Tuberville': ('tommy-tuberville', [r"\btommy tuberville\b", r"\btuberville\b"]),
    'Jim Jordan': ('jim-jordan', [r"\bjim jordan\b"]),
    'Marjorie Taylor Greene': ('marjorie-taylor-greene', [r"\bmarjorie taylor greene\b", r"\bmtg\b"]),
    'Lauren Boebert': ('lauren-boebert', [r"\blauren boebert\b", r"\bboebert\b"]),
    'Matt Gaetz': ('matt-gaetz', [r"\bmatt gaetz\b", r"\bgaetz\b"]),
    'Nancy Mace': ('nancy-mace', [r"\bnancy mace\b"]),
    'Anna Paulina Luna': ('anna-paulina-luna', [r"\banna paulina luna\b"]),
    'Thomas Massie': ('thomas-massie', [r"\bthomas massie\b", r"\bmassie\b"]),
    'Byron Donalds': ('byron-donalds', [r"\bbyron donalds\b"]),
    'Chip Roy': ('chip-roy', [r"\bchip roy\b"]),
    'James Comer': ('james-comer', [r"\bjames comer\b", r"\bcomer\b"]),
    # Republican governors and figures
    'Ron DeSantis': ('ron-desantis', [r"\bron desantis\b", r"\bdesantis\b"]),
    'Greg Abbott': ('greg-abbott', [r"\bgreg abbott\b"]),
    'Sarah Huckabee Sanders': ('sarah-huckabee-sanders', [r"\bsarah huckabee sanders\b", r"\bhuckabee sanders\b"]),
    'Glenn Youngkin': ('glenn-youngkin', [r"\bglenn youngkin\b", r"\byoungkin\b"]),
    'Brian Kemp': ('brian-kemp', [r"\bbrian kemp\b", r"\bkemp\b"]),
    'Vivek Ramaswamy': ('vivek-ramaswamy', [r"\bvivek ramaswamy\b", r"\bramaswamy\b", r"\bvivek\b"]),
    'Nikki Haley': ('nikki-haley', [r"\bnikki haley\b"]),
    'Mike Pence': ('mike-pence', [r"\bmike pence\b", r"\bpence\b"]),
    'Chris Christie': ('chris-christie', [r"\bchris christie\b", r"\bchristie\b"]),
    'Kari Lake': ('kari-lake', [r"\bkari lake\b"]),
    'Ken Paxton': ('ken-paxton', [r"\bken paxton\b", r"\bpaxton\b"]),
    'Charlie Kirk': ('charlie-kirk', [r"\bcharlie kirk\b"]),
    'Erika Kirk': ('erika-kirk', [r"\berika kirk\b"]),
    'Rudy Giuliani': ('rudy-giuliani', [r"\brudy giuliani\b", r"\bgiuliani\b"]),
    # Congress and party — Democrats
    'Dick Durbin': ('dick-durbin', [r"\bdick durbin\b", r"\bdurbin\b"]),
    'Adam Schiff': ('adam-schiff', [r"\badam schiff\b", r"\bschiff\b"]),
    'Cory Booker': ('cory-booker', [r"\bcory booker\b", r"\bbooker\b"]),
    'Chris Murphy': ('chris-murphy', [r"\bchris murphy\b"]),
    'Amy Klobuchar': ('amy-klobuchar', [r"\bamy klobuchar\b", r"\bklobuchar\b"]),
    'Raphael Warnock': ('raphael-warnock', [r"\braphael warnock\b", r"\bwarnock\b"]),
    'Jon Ossoff': ('jon-ossoff', [r"\bjon ossoff\b", r"\bossoff\b"]),
    'John Fetterman': ('john-fetterman', [r"\bjohn fetterman\b", r"\bfetterman\b"]),
    'Mark Kelly': ('mark-kelly', [r"\bmark kelly\b", r"\bsenator mark kelly\b"]),
    'Ruben Gallego': ('ruben-gallego', [r"\bruben gallego\b", r"\bgallego\b"]),
    'Elissa Slotkin': ('elissa-slotkin', [r"\belissa slotkin\b", r"\bslotkin\b"]),
    'Chris Van Hollen': ('chris-van-hollen', [r"\bchris van hollen\b", r"\bvan hollen\b"]),
    'Katherine Clark': ('katherine-clark', [r"\bkatherine clark\b"]),
    'Pete Aguilar': ('pete-aguilar', [r"\bpete aguilar\b"]),
    'Ro Khanna': ('ro-khanna', [r"\bro khanna\b", r"\bkhanna\b"]),
    'Rashida Tlaib': ('rashida-tlaib', [r"\brashida tlaib\b", r"\btlaib\b"]),
    'Ayanna Pressley': ('ayanna-pressley', [r"\bayanna pressley\b", r"\bpressley\b"]),
    'Maxine Waters': ('maxine-waters', [r"\bmaxine waters\b"]),
    'Jamie Raskin': ('jamie-raskin', [r"\bjamie raskin\b", r"\braskin\b"]),
    'Eric Swalwell': ('eric-swalwell', [r"\beric swalwell\b", r"\bswalwell\b"]),
    'Ritchie Torres': ('ritchie-torres', [r"\britchie torres\b"]),
    'Wes Moore': ('wes-moore', [r"\bwes moore\b"]),
    'Andy Beshear': ('andy-beshear', [r"\bandy beshear\b", r"\bbeshear\b"]),
    'Kathy Hochul': ('kathy-hochul', [r"\bkathy hochul\b", r"\bhochul\b"]),
    'Phil Murphy': ('phil-murphy', [r"\bphil murphy\b"]),
    'Mikie Sherrill': ('mikie-sherrill', [r"\bmikie sherrill\b", r"\bsherrill\b"]),
    'Abigail Spanberger': ('abigail-spanberger', [r"\babigail spanberger\b", r"\bspanberger\b"]),
    'Karen Bass': ('karen-bass', [r"\bkaren bass\b"]),
    'Brandon Johnson': ('brandon-johnson', [r"\bbrandon johnson\b", r"\bmayor brandon johnson\b"]),
    'Eric Adams': ('eric-adams', [r"\beric adams\b"]),
    'Michelle Obama': ('michelle-obama', [r"\bmichelle obama\b"]),
    'Bill Clinton': ('bill-clinton', [r"\bbill clinton\b"]),
    'Merrick Garland': ('merrick-garland', [r"\bmerrick garland\b", r"\bgarland\b"]),
    'Alvin Bragg': ('alvin-bragg', [r"\balvin bragg\b", r"\bbragg\b"]),
    'Letitia James': ('letitia-james', [r"\bletitia james\b", r"\btish james\b"]),
    'Jack Smith': ('jack-smith', [r"\bjack smith\b"]),
    'Anthony Fauci': ('anthony-fauci', [r"\banthony fauci\b", r"\bfauci\b"]),
    'Liz Cheney': ('liz-cheney', [r"\bliz cheney\b"]),
    'Adam Kinzinger': ('adam-kinzinger', [r"\badam kinzinger\b", r"\bkinzinger\b"]),
    'Rahm Emanuel': ('rahm-emanuel', [r"\brahm emanuel\b", r"\brahm\b"]),
    # Supreme Court
    'John Roberts (Chief Justice)': ('john-roberts', [r"\bjohn roberts\b", r"\bchief justice roberts\b"]),
    'Clarence Thomas': ('clarence-thomas', [r"\bclarence thomas\b"]),
    'Samuel Alito': ('samuel-alito', [r"\bsamuel alito\b", r"\balito\b"]),
    'Sonia Sotomayor': ('sonia-sotomayor', [r"\bsonia sotomayor\b", r"\bsotomayor\b"]),
    'Elena Kagan': ('elena-kagan', [r"\belena kagan\b", r"\bkagan\b"]),
    'Neil Gorsuch': ('neil-gorsuch', [r"\bneil gorsuch\b", r"\bgorsuch\b"]),
    'Brett Kavanaugh': ('brett-kavanaugh', [r"\bbrett kavanaugh\b", r"\bkavanaugh\b"]),
    'Amy Coney Barrett': ('amy-coney-barrett', [r"\bamy coney barrett\b", r"\bconey barrett\b"]),
    'Ketanji Brown Jackson': ('ketanji-brown-jackson', [r"\bketanji brown jackson\b", r"\bketanji\b", r"\bbrown jackson\b"]),
    # Media and culture
    'Tucker Carlson': ('tucker-carlson', [r"\btucker carlson\b", r"\btucker\b"]),
    'Sean Hannity': ('sean-hannity', [r"\bsean hannity\b", r"\bhannity\b"]),
    'Laura Ingraham': ('laura-ingraham', [r"\blaura ingraham\b", r"\bingraham\b"]),
    'Jesse Watters': ('jesse-watters', [r"\bjesse watters\b", r"\bwatters\b"]),
    'Greg Gutfeld': ('greg-gutfeld', [r"\bgreg gutfeld\b", r"\bgutfeld\b"]),
    'Megyn Kelly': ('megyn-kelly', [r"\bmegyn kelly\b", r"\bmegyn\b"]),
    'Joe Rogan': ('joe-rogan', [r"\bjoe rogan\b", r"\brogan\b"]),
    'Ben Shapiro': ('ben-shapiro', [r"\bben shapiro\b"]),
    'Candace Owens': ('candace-owens', [r"\bcandace owens\b", r"\bcandace\b"]),
    'Bill Maher': ('bill-maher', [r"\bbill maher\b", r"\bmaher\b"]),
    'Jon Stewart': ('jon-stewart', [r"\bjon stewart\b"]),
    'Stephen Colbert': ('stephen-colbert', [r"\bstephen colbert\b", r"\bcolbert\b"]),
    'Jimmy Kimmel': ('jimmy-kimmel', [r"\bjimmy kimmel\b", r"\bkimmel\b"]),
    'Rachel Maddow': ('rachel-maddow', [r"\brachel maddow\b", r"\bmaddow\b"]),
    'Anderson Cooper': ('anderson-cooper', [r"\banderson cooper\b"]),
    'Jake Tapper': ('jake-tapper', [r"\bjake tapper\b", r"\btapper\b"]),
    'Don Lemon': ('don-lemon', [r"\bdon lemon\b"]),
    'Joy Reid': ('joy-reid', [r"\bjoy reid\b"]),
    'Piers Morgan': ('piers-morgan', [r"\bpiers morgan\b"]),
    'Dave Portnoy': ('dave-portnoy', [r"\bdave portnoy\b", r"\bportnoy\b"]),
    'Theo Von': ('theo-von', [r"\btheo von\b"]),
    'Tim Pool': ('tim-pool', [r"\btim pool\b"]),
    'Matt Walsh': ('matt-walsh', [r"\bmatt walsh\b"]),
    'Glenn Beck': ('glenn-beck', [r"\bglenn beck\b"]),
    'Mark Levin': ('mark-levin', [r"\bmark levin\b"]),
    'Jen Psaki': ('jen-psaki', [r"\bjen psaki\b", r"\bpsaki\b"]),
    'Joe Scarborough': ('joe-scarborough', [r"\bjoe scarborough\b", r"\bscarborough\b"]),
    'George Stephanopoulos': ('george-stephanopoulos', [r"\bgeorge stephanopoulos\b", r"\bstephanopoulos\b"]),
    'Bari Weiss': ('bari-weiss', [r"\bbari weiss\b"]),
    'Taylor Swift': ('taylor-swift', [r"\btaylor swift\b"]),
    # Business and tech
    'Mark Zuckerberg': ('mark-zuckerberg', [r"\bmark zuckerberg\b", r"\bzuckerberg\b"]),
    'Jeff Bezos': ('jeff-bezos', [r"\bjeff bezos\b", r"\bbezos\b"]),
    'Sam Altman': ('sam-altman', [r"\bsam altman\b", r"\baltman\b"]),
    'Peter Thiel': ('peter-thiel', [r"\bpeter thiel\b", r"\bthiel\b"]),
    'David Sacks': ('david-sacks', [r"\bdavid sacks\b"]),
    'Jensen Huang': ('jensen-huang', [r"\bjensen huang\b"]),
    'Tim Cook': ('tim-cook', [r"\btim cook\b"]),
    'Bill Gates': ('bill-gates', [r"\bbill gates\b"]),
    'George Soros': ('george-soros', [r"\bgeorge soros\b", r"\bsoros\b"]),
    'Alex Soros': ('alex-soros', [r"\balex soros\b"]),
    'Warren Buffett': ('warren-buffett', [r"\bwarren buffett\b", r"\bbuffett\b"]),
    'Jamie Dimon': ('jamie-dimon', [r"\bjamie dimon\b", r"\bdimon\b"]),
    'Bill Ackman': ('bill-ackman', [r"\bbill ackman\b", r"\backman\b"]),
    # World leaders
    'Vladimir Putin': ('vladimir-putin', [r"\bvladimir putin\b", r"\bputin\b"]),
    'Volodymyr Zelensky': ('volodymyr-zelensky', [r"\bvolodymyr zelensky\b", r"\bzelensky\b"]),
    'Xi Jinping': ('xi-jinping', [r"\bxi jinping\b", r"\bxi\b"]),
    'Benjamin Netanyahu': ('benjamin-netanyahu', [r"\bbenjamin netanyahu\b", r"\bnetanyahu\b", r"\bbibi\b"]),
    'Keir Starmer': ('keir-starmer', [r"\bkeir starmer\b", r"\bstarmer\b"]),
    'Emmanuel Macron': ('emmanuel-macron', [r"\bemmanuel macron\b", r"\bmacron\b"]),
    'Friedrich Merz': ('friedrich-merz', [r"\bfriedrich merz\b", r"\bmerz\b"]),
    'Giorgia Meloni': ('giorgia-meloni', [r"\bgiorgia meloni\b", r"\bmeloni\b"]),
    'Mark Carney': ('mark-carney', [r"\bmark carney\b", r"\bcarney\b"]),
    'Claudia Sheinbaum': ('claudia-sheinbaum', [r"\bclaudia sheinbaum\b", r"\bsheinbaum\b"]),
    'Nicolás Maduro': ('nicolas-maduro', [r"\bnicolas maduro\b", r"\bmaduro\b"]),
    'María Corina Machado': ('maria-corina-machado', [r"\bmaria corina machado\b", r"\bcorina machado\b"]),
    'Kim Jong Un': ('kim-jong-un', [r"\bkim jong un\b"]),
    'Ali Khamenei': ('ali-khamenei', [r"\bali khamenei\b", r"\bkhamenei\b"]),
    'Narendra Modi': ('narendra-modi', [r"\bnarendra modi\b", r"\bmodi\b"]),
    'Pope Leo XIV': ('pope-leo-xiv', [r"\bpope leo xiv\b", r"\bpope leo\b"]),
    'Nigel Farage': ('nigel-farage', [r"\bnigel farage\b", r"\bfarage\b"]),
    'Nayib Bukele': ('nayib-bukele', [r"\bnayib bukele\b", r"\bbukele\b"]),
    'Ursula von der Leyen': ('ursula-von-der-leyen', [r"\bursula von der leyen\b", r"\bvon der leyen\b"]),
    'Mark Rutte': ('mark-rutte', [r"\bmark rutte\b", r"\brutte\b"]),
    'Gustavo Petro': ('gustavo-petro', [r"\bgustavo petro\b", r"\bpetro\b"]),
    'Lula da Silva': ('lula-da-silva', [r"\blula da silva\b", r"\blula\b"]),
    # --- figuras históricas (las fotos de ellos van en sepia cuando se habla del pasado) ---
    'Ronald Reagan': ('ronald-reagan', [r"\breagan\b"]),
    'Richard Nixon': ('richard-nixon', [r"\bnixon\b"]),
    'John F. Kennedy': ('john-f-kennedy', [r"\bjfk\b", r"\bjohn f\.? kennedy\b"]),
    'Abraham Lincoln': ('abraham-lincoln', [r"\blincoln\b"]),
    'Franklin D. Roosevelt': ('franklin-d-roosevelt', [r"\bfdr\b", r"\bfranklin (d\.? )?roosevelt\b"]),
    'George Washington': ('george-washington', [r"\bgeorge washington\b"]),
    'Thomas Jefferson': ('thomas-jefferson', [r"\bjefferson\b"]),
    'George W. Bush': ('george-w-bush', [r"\bgeorge w\.? bush\b", r"\bbush\b"]),
    'Jimmy Carter': ('jimmy-carter', [r"\bjimmy carter\b"]),
    'Dick Cheney': ('dick-cheney', [r"\bdick cheney\b"]),
    'Martin Luther King Jr.': ('martin-luther-king', [r"\bmlk\b", r"\bmartin luther king\b"]),
    'Winston Churchill': ('winston-churchill', [r"\bchurchill\b"]),
}
LUGARES = {
    "White House": ("white-house", [r"\bwhite house\b"]),
    "US Capitol / Congress": ("capitol", [r"\bcapitol\b", r"\bcongress\b", r"\bsenate\b", r"\bhouse vote\b"]),
    "Protest / rally": ("protest", [r"\bprotest", r"\brally\b", r"\briot"]),
    "Money / dollars": ("money", [r"\bdollars?\b", r"\bdebt\b", r"\bspending\b"]),
    "Supermarket / prices": ("supermarket", [r"\bprices\b", r"\binflation\b", r"\bgroceries\b"]),
    "Southern border": ("border", [r"\bborder\b", r"\bmigrants?\b"]),
}
GESTOS = {
    "happy / celebrating": r"smil|happy|thumbs|cheer|laugh|wave|fist|win|celebr|clap",
    "angry / serious": r"angry|upset|serious|frown|disgust|yell|furious|mad",
    "thoughtful / worried": r"think|worried|confus|sad|cry|doubt",
    "surprised": r"surpris|shock|mouth-open|stunned",
    "speaking / pointing": r"speak|speech|point|podium|mic|rally|talk|address",
}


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
            if bancos.buscar(f["nombre"].split(" (")[0]):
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
