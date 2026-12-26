"""Dvacet dvouminutových tutoriálů PicsVieweru. Spouští je `--tutorial [N]` ve vlastním okně nad cvičnými soubory.

Scénáře jsou v modulech `photos`, `edits`, `tidy` a `special`, cvičné okno v `window.py`, cvičné soubory v `practice.py`
a `papers.py`. Jeviště, titulky a přehrávač jsou společné pro celou řadu Boy (`ui/tutorial/`).
"""
from ..tutorial.host import Lesson, course
from . import edits, photos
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
], TIMES)
