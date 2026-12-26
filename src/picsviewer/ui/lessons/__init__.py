"""Dvacet dvouminutových tutoriálů PicsVieweru. Spouští je `--tutorial [N]` ve vlastním okně nad cvičnými soubory.

Scénáře jsou v modulech `photos`, `edits`, `tidy` a `special`, cvičné okno v `window.py`, cvičné soubory v `practice.py`,
záznam čtení textu v `reading.py`. Jeviště, titulky a přehrávač jsou společné pro celou řadu Boy (`ui/tutorial/`).
"""
from ..tutorial.host import Lesson, course
from . import edits, photos, special, tidy
from .practice import PAPERS
from .times import TIMES

LESSONS = course([
    Lesson('listovani', 'Otevřít složku a listovat', 'Najít složku s fotkami a pohodlně ji celou projít.', 'folder', photos.browse,
           'Dvojklikněte na fotku a listujte kolečkem myši. Esc vrátí na seznam.'),
    Lesson('hledani', 'Najít fotku ve velké složce', 'Podle kusu jména, podle data, a příště rovnou z oblíbených.', 'search', photos.find,
           'Do pole Filtr napište kus jména, třeba smrk. Křížek v poli filtr zruší.', lambda w: w.practice.year()),
    Lesson('zblizka', 'Podívat se zblízka', 'Poznat ostrou fotku od rozmazané dřív, než se vytiskne.', 'zoom', photos.close,
           'Otevřete fotku dvojklikem, mezerník ji ukáže ve skutečné velikosti a klávesa Z je lupa.'),
    Lesson('vyber', 'Vybrat nejlepší snímek ze série', 'Porovnat vedle sebe, ohodnotit a nechat jen to nejlepší.', 'star', photos.best,
           'Vyberte s klávesou Ctrl dvě fotky a stiskněte Ctrl+K. Alt a číslice 1 až 5 dá hvězdičky.'),
    Lesson('popis', 'Popsat fotky, aby se daly najít', 'Štítky, barvy a poznámky, podle kterých se fotka najde i za pět let.', 'tag', photos.describe,
           'Vyberte fotku, stiskněte Ctrl+T a připište štítek. Filtr pak hledá zápisem #štítek.'),
    Lesson('otoceni', 'Otočit, narovnat a oříznout', 'Fotky na boku, šikmý obzor a kus, který na fotce nemá co dělat.', 'crop', edits.turn,
           'Otevřete fotku, pravým tlačítkem natáhněte obdélník a stiskněte C. Vrátí to Ctrl+Z.'),
    Lesson('tmava', 'Zachránit tmavou fotku', 'Prosvětlit stíny, vrátit barvy a porovnat předtím a potom.', 'sun', edits.rescue,
           'Otevřete fotku Tmava, stiskněte Shift+G a potáhněte jezdec Gama doprava.'),
    Lesson('zmenseni', 'Zmenšit fotky do mailu', 'Jedna fotka pod daný limit a pak celá složka naráz.', 'resize', edits.shrink,
           'Stiskněte Ctrl+B, zapněte změnu velikosti a spusťte dávku. Vrátí ji jedno Ctrl+Z.'),
    Lesson('verze', 'Uložit a nic nepřepsat', 'Verze vedle originálu, dotaz při odchodu a schované zahozené úpravy.', 'disk', edits.keep,
           'Upravte otevřenou fotku a stiskněte Ctrl+S. V seznamu pak přibude druhá verze.'),
    Lesson('omyl', 'Vrátit omyl a najít zmizelý soubor', 'Zpět funguje i na soubory a deník ví, kam se který přesunul.', 'undo', edits.undo,
           'Smažte nebo přejmenujte fotku a vraťte to přes Ctrl+Z. Kam co zmizelo, ukáže Shift+F1.',
           lambda w: w.s.push_recent('targets', w.practice.dir(PAPERS))),
    Lesson('trideni', 'Roztřídit fotky do složek', 'Jedna fotka, jedna klávesa. A přesun celé skupiny najednou.', 'folder', tidy.sort,
           'Otevřete fotku, stiskněte T a pak číslici složky. Nula fotku přeskočí a Ctrl+Z ji vrátí.',
           lambda w: w.practice.folders(*tidy.BOXES)),
    Lesson('prejmenovani', 'Přejmenovat celou složku', 'Fotky ze dvou telefonů srovnat podle času a pojmenovat naráz.', 'rename', tidy.rename,
           'Vyberte víc fotek, stiskněte F2 a zkuste šablonu {datum}_{n:3}. Vrátí to jedno Ctrl+Z.', lambda w: w.practice.walk()),
    Lesson('duplicity', 'Zbavit se duplicit', 'Najít kopie, i když mají jiné jméno a velikost, a nechat tu nejlepší.', 'copy', tidy.twins,
           'Otevřete Nástroje, Najít duplicity a zkuste, co udělá jezdec Přísnost.', lambda w: w.practice.add_copies()),
    Lesson('udaje', 'Co fotka prozradí', 'Kdy a kde vznikla, jak to před zveřejněním smazat a jak poznat obrázek z AI.', 'place', tidy.secrets,
           'Vyberte fotku a v panelu Informace najděte GPS. F9 bez metadat uloží čistou kopii.', lambda w: w.practice.fake(tidy.FAKE)),
    Lesson('arch', 'Víc fotek na jeden papír', 'Přehled celé složky, dvě fotky na list a jedna přes celý papír.', 'printer', tidy.sheet,
           'Vyberte pár fotek a stiskněte Ctrl+Shift+K. Počet sloupců a řádků se hned ukáže v náhledu.'),
    Lesson('promitani', 'Promítnout fotky', 'Prezentace přes celou obrazovku, jen nejlepší fotky a archiv ZIP bez rozbalování.', 'screen', tidy.present,
           'Stiskněte F12 a fotky poběží samy. Další F12 je zastaví a Esc vrátí okno.', lambda w: w.practice.pack(tidy.PACK)),
    Lesson('album', 'Staré fotky z alba', 'Z jedné naskenované strany alba udělat samostatné, narovnané a popsané fotky.', 'album', special.prints,
           'Ve složce Staré album vyberte sken a stiskněte Ctrl+Shift+G. Rámečky jde chytit za rohy i za strany.'),
    Lesson('text', 'Přečíst text z fotky', 'Z vyfocené faktury udělat Word a tabulku v Excelu, bez opisování.', 'text', special.read,
           'Ve složce Domácnost otevřete fakturu a stiskněte Ctrl+Shift+T. Ke čtení je potřeba OCR-boy.'),
    Lesson('vykres', 'Ze skenu výkres', 'Schéma a plán z papíru převést na čáry, upravit je a doplnit skutečné rozměry.', 'draw', special.draw,
           'Ve složce Domácnost vyberte schéma a stiskněte Ctrl+Shift+V. Součástky jde táhnout myší.'),
    Lesson('funkce', 'Najít každou funkci', 'Hledání podle obyčejného slova, vlastní ikony na panelu, klávesy a pomoc.', 'search', special.find,
           'Stiskněte Ctrl+Shift+F a napište, co chcete udělat.'),
], TIMES)
