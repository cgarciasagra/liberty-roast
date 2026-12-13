# -*- coding: utf-8 -*-
"""
PAÍS: ESTADOS UNIDOS · lo que cambia cuando el canal habla de política de EE.UU. (Roasted by Liberty, Roasted Latino)
=======================================================================================================================
12/12 (dueño): un solo código para todos los canales, cada uno independiente. Lo que es de Argentina vive en cada módulo
(es lo de Vara); lo de EE.UU. vive ACÁ y vl/pais.py lo pone en su lugar cuando config.json → "canal" es de EE.UU.
  · PAIS[modulo]: personas, lugares, gobierno y sus aliados, fuentes de noticias, tendencias (vale en cualquier idioma).
  · INGLES[modulo]: palabras y textos visibles en inglés (solo si el canal sale en inglés; Roasted Latino usa los de Vara).
Los pedidos a la IA NO se traducen: van iguales para todos y fx/canal.py → directiva() le dice a la IA para qué canal trabaja.
"""
import re
from .comun import norm

_fotos_PERSONAS = {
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
_fotos_LUGARES = {
    "White House": ("white-house", [r"\bwhite house\b"]),
    "US Capitol / Congress": ("capitol", [r"\bcapitol\b", r"\bcongress\b", r"\bsenate\b", r"\bhouse vote\b"]),
    "Protest / rally": ("protest", [r"\bprotest", r"\brally\b", r"\briot"]),
    "Money / dollars": ("money", [r"\bdollars?\b", r"\bdebt\b", r"\bspending\b"]),
    "Supermarket / prices": ("supermarket", [r"\bprices\b", r"\binflation\b", r"\bgroceries\b"]),
    "Southern border": ("border", [r"\bborder\b", r"\bmigrants?\b"]),
}
_fotos_GESTOS = {
    "happy / celebrating": r"smil|happy|thumbs|cheer|laugh|wave|fist|win|celebr|clap",
    "angry / serious": r"angry|upset|serious|frown|disgust|yell|furious|mad",
    "thoughtful / worried": r"think|worried|confus|sad|cry|doubt",
    "surprised": r"surpris|shock|mouth-open|stunned",
    "speaking / pointing": r"speak|speech|point|podium|mic|rally|talk|address",
}
_imagenes_ES_FONDO = re.compile(r"^(auto-|fondo|background|protest|rally|supermarket|capitol|congress|white-house|dollar|money|street|city|border)")
_imagenes_OFICIALISMO = ("donald-trump", "jd-vance", "marco-rubio", "karoline-leavitt", "pete-hegseth", "pam-bondi", "elon-musk",
               "scott-bessent", "kristi-noem", "tom-homan", "mike-johnson", "javier-milei", "nayib-bukele")
_imagenes_GESTO_GANA = r"smil|happy|thumbs|cheer|laugh|wave|fist|win|celebr|rally"
_imagenes_GESTO_PIERDE = r"angry|upset|sad|serious|frown|cry|confus|shock|worried|disgust|yell"
_imagenes_GOBIERNO = r"\bwhite house\b|\badministration\b|\bpresident\b|\boval office\b|\bmaga\b|\btrump team\b"
_noticias_GNEWS = "https://news.google.com/rss/search?q=%s+when:1d&hl=en-US&gl=US&ceid=US:en"
_termometro_TRENDS = "https://trends.google.com/trending/rss?geo=US"
_imagenes_ASOCIADOS = [   # faces that stand for a topic even when nobody is named
    (_imagenes_GOBIERNO, ["donald-trump", "karoline-leavitt", "jd-vance"]),
    (r"\bdemocrats?\b|\bdems\b|\bthe left\b|\bprogressives?\b", ["chuck-schumer", "hakeem-jeffries", "nancy-pelosi"]),
    (r"\bsquad\b|\bsocialis", ["alexandria-ocasio-cortez", "bernie-sanders"]),
    (r"\bcalifornia\b|\bsacramento\b", ["gavin-newsom"]),
    (r"\bnew york city\b|\bnyc\b", ["zohran-mamdani"]),
    (r"\btariffs?\b|\btreasury\b|\binflation\b|\bthe economy\b", ["scott-bessent", "donald-trump"]),
    (r"\bborder\b|\bice\b|\bdeport", ["tom-homan", "kristi-noem"]),
    (r"\bpentagon\b|\bmilitary\b", ["pete-hegseth"]),
    (r"\bjustice department\b|\bdoj\b|\battorney general\b", ["pam-bondi"]),
]
_noticias_POLEMICAS_en = ["trump", "biden", "kamala", "harris", "newsom", "aoc", "democrat", "republican", "tariff", "border", "immigration",
             "deport", "ice ", "inflation", "prices", "gas", "jobs", "crime", "woke", "dei", "scandal", "indict", "impeach",
             "shutdown", "veto", "fraud", "corruption", "protest", "riot", "record", "plunge", "surge", "slam", "blast"]
_noticias_VACIAS_en = set("the a an and or of to in on for with without from by at as is are was were be been this that these those it its "
             "his her their they he she we you i not but after over into about than more most new says said will would can could "
             "has have had just after amid".split())
_temario_VACIAS_en = set("""sobre entre desde hasta porque aunque cuando donde quien quienes tiene tienen tenia habia hacer hecho
dijo dice decir segun contra tambien ademas mismo misma otros otras todos todas puede pueden sigue nuevo nueva
gobierno presidente nacion argentina argentino pais politica politico semana ayer manana tarde noche gente
about their there would could should after before people today which while where these those being since
trump donald president white house america american states united political politics years still against""".split())
_temario_ARRANQUES_en = set(norm(x) for x in """Tras Para Pero Desde Cómo Cuál Quién Nuevo Nueva Tres Otro Otra Cuando Según Ahora Hoy Ayer Fuerte
Polémica Presupuesto Dólar Riesgo Reaparecen Exclusivo Última Último Momento Gobierno Inflación Milei Javier Trump Donald
After Before Breaking Watch With Here What Why How Inside Report Exclusive President White House America Americans New""".split())
_termometro_VACIAS_en = _noticias_VACIAS_en | set("milei video completo programa vivo stream streaming hoy ahora todo nada esto todos cuando porque donde quien "
                               "tiene hace dijo dice mira mira esta este vos sos solo bien mal parte nuevo nueva manana pasa responde sobre contra despues antes".split())
_comentarios_AMENAZAS_en = ["kill you", "kill yourself", "kys", "i hope you die", "hope you die", "shoot", "hang them", "should be shot"]
_comentarios_PUTEADAS_en = ["fuck", "f***", "shit", "piece of shit", "bitch", "retard", "asshole", "bastard", "scum", "dumbass", "idiots", "morons"]
_comentarios_A_LA_PAGINA_en = r"\b(you|your|youre|admin|page|bot|liberty|roasted)\b"
_placas_TAGS_en = ["WHAT DO YOU THINK?", "PICK ONE", "DEBATE", "SAY IT", "WHICH SIDE ARE YOU ON?"]
_dibujos_CREDITO_en = "Illustration"

PAIS = {
    "fotos": {"PERSONAS": _fotos_PERSONAS, "LUGARES": _fotos_LUGARES, "GESTOS": _fotos_GESTOS},
    "imagenes": {"ES_FONDO": _imagenes_ES_FONDO, "OFICIALISMO": _imagenes_OFICIALISMO, "GESTO_GANA": _imagenes_GESTO_GANA, "GESTO_PIERDE": _imagenes_GESTO_PIERDE, "GOBIERNO": _imagenes_GOBIERNO, "ASOCIADOS": _imagenes_ASOCIADOS},
    "noticias": {"GNEWS": _noticias_GNEWS},
    "termometro": {"TRENDS": _termometro_TRENDS},
}

INGLES = {
    "noticias": {"POLEMICAS": _noticias_POLEMICAS_en, "VACIAS": _noticias_VACIAS_en},
    "temario": {"VACIAS": _temario_VACIAS_en, "ARRANQUES": _temario_ARRANQUES_en},
    "termometro": {"VACIAS": _termometro_VACIAS_en},
    "comentarios": {"AMENAZAS": _comentarios_AMENAZAS_en, "PUTEADAS": _comentarios_PUTEADAS_en, "A_LA_PAGINA": _comentarios_A_LA_PAGINA_en},
    "placas": {"TAGS": _placas_TAGS_en},
    "dibujos": {"CREDITO": _dibujos_CREDITO_en},
}

# ---------------------------------------------------------------------------------------------------------------------
# 12/12 · fotos de stock (fx/stock.py), caras oficiales (fx/caras_oficiales.py) y la lista semanal (vl/tierlist.py)
# ---------------------------------------------------------------------------------------------------------------------
# clave : (búsqueda en Wikimedia Commons, cuántas candidatas). Las fotos oficiales del gobierno de EE.UU. son de dominio público.
_stock_LISTA = {
    "donald-trump": ("Donald Trump", 45), "jd-vance": ("JD Vance", 18), "karoline-leavitt": ("Karoline Leavitt", 12),
    "marco-rubio": ("Marco Rubio", 12), "pete-hegseth": ("Pete Hegseth", 10), "pam-bondi": ("Pam Bondi", 10),
    "kristi-noem": ("Kristi Noem", 10), "mike-johnson": ("Mike Johnson (Louisiana politician)", 10),
    "scott-bessent": ("Scott Bessent", 8), "tom-homan": ("Tom Homan", 8), "kash-patel": ("Kash Patel", 8),
    "kamala-harris": ("Kamala Harris", 15), "joe-biden": ("Joe Biden", 15), "gavin-newsom": ("Gavin Newsom", 12),
    "alexandria-ocasio-cortez": ("Alexandria Ocasio-Cortez", 12), "nancy-pelosi": ("Nancy Pelosi", 10),
    "chuck-schumer": ("Chuck Schumer", 10), "hakeem-jeffries": ("Hakeem Jeffries", 10), "zohran-mamdani": ("Zohran Mamdani", 10),
    "jb-pritzker": ("JB Pritzker", 8), "tim-walz": ("Tim Walz", 8), "jasmine-crockett": ("Jasmine Crockett", 8),
    "ilhan-omar": ("Ilhan Omar", 8), "bernie-sanders": ("Bernie Sanders", 8), "elizabeth-warren": ("Elizabeth Warren", 8),
    "pete-buttigieg": ("Pete Buttigieg", 8), "adam-schiff": ("Adam Schiff", 8), "barack-obama": ("Barack Obama", 10),
}
# THE CLOWN LIST · solo rivales (demócratas y aliados), nunca de nuestro lado
_stock_TURRO = {
    "kamala-harris": ["Kamala Harris"], "gavin-newsom": ["Gavin Newsom"], "alexandria-ocasio-cortez": ["Alexandria Ocasio-Cortez"],
    "nancy-pelosi": ["Nancy Pelosi"], "chuck-schumer": ["Chuck Schumer"], "hakeem-jeffries": ["Hakeem Jeffries"],
    "zohran-mamdani": ["Zohran Mamdani"], "jb-pritzker": ["JB Pritzker"], "tim-walz": ["Tim Walz"],
    "jasmine-crockett": ["Jasmine Crockett"], "ilhan-omar": ["Ilhan Omar"], "joe-biden": ["Joe Biden"],
    "bernie-sanders": ["Bernie Sanders"], "elizabeth-warren": ["Elizabeth Warren"], "adam-schiff": ["Adam Schiff"],
    "pete-buttigieg": ["Pete Buttigieg"], "rashida-tlaib": ["Rashida Tlaib"], "maxine-waters": ["Maxine Waters"],
}
_caras_OFICIALISMO = ["donald-trump", "jd-vance", "karoline-leavitt", "marco-rubio", "pete-hegseth", "scott-bessent", "pam-bondi"]
_caras_CANALES = [
    {"nombre": "The White House", "url": "https://www.youtube.com/@WhiteHouse/videos", "personas": _caras_OFICIALISMO},
    {"nombre": "Speaker Mike Johnson", "url": "https://www.youtube.com/@SpeakerJohnson/videos", "personas": ["mike-johnson"]},
    {"nombre": "Senate Republicans", "url": "https://www.youtube.com/@SenateGOP/videos", "personas": "titulo"},
    {"nombre": "House Republicans", "url": "https://www.youtube.com/@HouseGOP/videos", "personas": "titulo"},
    {"nombre": "Senate Democrats", "url": "https://www.youtube.com/@SenateDems/videos", "personas": "titulo"},
    {"nombre": "House Democrats", "url": "https://www.youtube.com/@HouseDemocrats/videos", "personas": "titulo"},
    {"nombre": "Governor Gavin Newsom", "url": "https://www.youtube.com/@GavinNewsom/videos", "personas": ["gavin-newsom"]},
]
_caras_FRECUENTES = ["donald-trump", "jd-vance", "karoline-leavitt", "mike-johnson", "chuck-schumer", "hakeem-jeffries",
                     "alexandria-ocasio-cortez", "nancy-pelosi", "gavin-newsom", "kamala-harris", "zohran-mamdani",
                     "jasmine-crockett", "ilhan-omar", "bernie-sanders", "elizabeth-warren", "john-thune", "ted-cruz", "josh-hawley"]
_tierlist_RIVALES = list(_stock_TURRO) + ["chris-murphy", "cory-booker", "ro-khanna", "ayanna-pressley", "jamie-raskin",
                                          "eric-swalwell", "kathy-hochul", "karen-bass", "brandon-johnson", "letitia-james",
                                          "alvin-bragg", "hillary-clinton", "joy-reid", "rachel-maddow", "jimmy-kimmel",
                                          "stephen-colbert", "jen-psaki", "nicolas-maduro", "gustavo-petro"]
PAIS.update({
    "stock": {"LISTA": _stock_LISTA, "TURRO": _stock_TURRO},
    "caras_oficiales": {"OFICIALISMO": _caras_OFICIALISMO, "CANALES": _caras_CANALES, "FRECUENTES": _caras_FRECUENTES},
    "tierlist": {"RIVALES": _tierlist_RIVALES},
})

# THE CLOWN LIST OF THE WEEK (la Turro List de Vara, para EE.UU. en inglés): mismo diseño, solo rivales, por nombre de pila.
_tierlist_TURRO_en = {
    "titulo": "THE CLOWN LIST OF THE WEEK", "subtitulo": "PATRIOTS, *CAST YOUR VOTE* 👇",
    "voto": "💬 COMMENT THE NUMBER OF THE BIGGEST CLOWN:",
    "fuente": "most commented", "medio": "Roasted by Liberty",
    "pedido": "Write THE CLOWN LIST OF THE WEEK for our page (partisan political humor, pro-Trump, pro-liberty). The ORDER is "
              "already decided: it comes from real comments. For each person, write the FACT from this week that earned them the "
              "spot.\nRULES:\n- 'hechos': 3 to 7 words per person, sharp irony, ONLY with names, numbers and facts that are in the "
              "text of THEIR posts (below). Nothing new, nothing invented, no insults or accusations those posts don't make. "
              "Don't repeat their name (it already goes above the fact).\n- Call each one ONLY by first name (Kamala, Gavin, "
              "Chuck), NEVER by last name, anywhere.\n- 'caption': 2 to 3 lines with emojis, spicy, inviting people to argue "
              "about the ranking; ends with 'Who was the biggest clown this week?'. No hashtags.\n- 'hashtags': 1 to 3 "
              "specific ones.\nReturn ONLY JSON: {\"hechos\": {\"1\": \"...\", \"2\": \"...\", \"3\": \"...\", "
              "\"4\": \"...\"}, \"caption\": \"...\", \"hashtags\": [\"...\"]}\n\nTHE RANKING (spot · who · their posts):\n%s"}
INGLES["tierlist"] = {"TURRO": _tierlist_TURRO_en}

# voz del sistema viejo y del episodio largo (vl/voz.py) en inglés americano
_voz_PRONUNCIA_en = {r"\bGOP\b": "G O P", r"\bAOC\b": "A O C", r"\bDOGE\b": "Doge", r"\bDNC\b": "D N C"}
_voz_DIRECCION_en = """You are the voice of an American political humor page: think a sharp, charismatic US podcast host roasting the news.
ACCENT: native General American English, like a host born and raised in the Midwest. Absolutely no foreign, Latin American,
Spanish or British accent, no rolled R's, American vowels and American intonation throughout. Warm, confident, slightly low register.
Natural, conversational American English with real attitude, NOT a newsreader. Vary your pace and pitch all the time:
punch the hook fast and urgent, slow down and stress the key words of each fact, drop to a dry, sarcastic tone for the irony
with a tiny beat of silence right before the punchline, let a hint of a smirk or laugh come through, and end with a direct,
provocative challenge to the viewer. Short, snappy pauses between paragraphs (half a second), never long gaps. Never monotone.
Read ONLY the text you are given, without adding anything."""
_voz_TITULAR_DEF_en = {"activo": True, "voz_gemini": "Zephyr", "voz_microsoft": "en-US-AriaNeural", "velocidad": "+6%", "min_palabras": 8, "max_palabras": 30}
_voz_DIRECCION_TITULAR_en = """You are an expressive American female TV news anchor with a native General American accent (no foreign, Latin or British accent). Read the newspaper HEADLINE aloud exactly as written, like quoting it on air: lively, punchy emphasis on the key word, a hint of surprise, good pace, never mocking. Read ONLY the headline, nothing added or removed."""
_voz_PEDIDO_NATURAL_en = ('Listen to this voice-over from a social media video. It is an AI-generated voice: that is NOT penalized (they all are); '
                  'what matters is how an ordinary viewer experiences it. Answer ONLY JSON: {"robotica": true|false, "natural": <1-10>, '
                  '"expresiva": <1-10>, "acento": "americano"|"neutro"|"otro", "motivo": "..."}. robotica=true ONLY if an ordinary viewer '
                  'would notice it as robotic: sounds like a GPS, phone menu or old computer, monotone, choppy, metallic or with words glued '
                  'together. natural = how fluent and human it feels (7 = good social media host, 10 = indistinguishable from a person). '
                  'expresiva = energy, emphasis and attitude. acento: "americano" for a native General American accent, "neutro" for a '
                  'neutral English with no strong regional mark, "otro" if clearly British, Australian, Indian, etc.')
_voz_ACENTO_OK_en = 'americano'
_voz_ACENTO_ACEPTABLE_en = ('americano',)
INGLES["voz"] = {"PRONUNCIA": _voz_PRONUNCIA_en, "DIRECCION": _voz_DIRECCION_en, "TITULAR_DEF": _voz_TITULAR_DEF_en, "DIRECCION_TITULAR": _voz_DIRECCION_TITULAR_en, "PEDIDO_NATURAL": _voz_PEDIDO_NATURAL_en, "ACENTO_OK": _voz_ACENTO_OK_en, "ACENTO_ACEPTABLE": _voz_ACENTO_ACEPTABLE_en}
INGLES["dibujos"]["CREDITO"] = "AI-generated image"

# 13/12: protagonistas conocidos de la política de EE.UU. (control de la primera frase de placas y guiones)
PAIS["guion"] = {
    "PROTAGONISTAS": (r"\b(trump|vance|maga|republican|gop|white house|casa blanca|president|presidente|administration|gobierno|"
                      r"democrat|dem[oó]crat|biden|harris|kamala|newsom|pelosi|schumer|jeffries|aoc|ocasio|sanders|bernie|warren|"
                      r"the squad|el squad|obama|clinton|congress|congreso|senate|senado|house|c[aá]mara|speaker|johnson|"
                      r"rubio|hegseth|leavitt|desantis|musk|ice|border|frontera|liberal|progressive|progresista|the left|la izquierda|"
                      r"cnn|msnbc|mainstream media|los medios|mamdani|walz|massie|mcconnell)"),
    "PROTAGONISTAS_EJ": "Trump, Vance, los demócratas, Newsom, AOC, la izquierda, CNN…",
}
INGLES["guion"] = {"INGLES": re.compile(r"(?!x)x"),       # en un canal en inglés el inglés no es un error
                   "PROTAGONISTAS_EJ": "Trump, Vance, the Democrats, Newsom, AOC, the left, CNN…"}

# 13/12 (dueño): Trump hablando en vivo es la prioridad de armado rápido (vl/lider.py). La Casa Blanca sube también las
# conferencias de la vocera: todos los canales van con el filtro del título (tiene que nombrar a Trump).
PAIS["lider"] = {"LIDER": {
    "nombre": "Donald Trump",
    "slug": "donald-trump",
    "patron": r"\btrump\b|\bpresident trump\b|\bpresidente trump\b",
    "propios": {},
    "canales": {"White House": "@WhiteHouse", "Forbes Breaking News": "@ForbesBreakingNews", "RSBN": "@RSBNetwork",
                "Fox News": "@FoxNews", "Fox Business": "@FoxBusiness", "C-SPAN": "@cspan", "NBC News": "@NBCNews",
                "Benny Johnson": "@BennyJohnson"},
}}
