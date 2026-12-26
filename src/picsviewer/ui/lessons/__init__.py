"""Dvacet dvouminutových tutoriálů PicsVieweru. Spouští je `--tutorial [N]` ve vlastním okně nad cvičnými soubory.

Scénáře jsou v modulech `photos`, `edits`, `tidy` a `special`, cvičné okno v `window.py`, cvičné soubory v `practice.py`
a `papers.py`. Jeviště, titulky a přehrávač jsou společné pro celou řadu Boy (`ui/tutorial/`).
"""
from ..tutorial.host import Lesson, course
from . import photos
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
], TIMES)
