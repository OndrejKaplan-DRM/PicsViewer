"""Rozhraní mezi společným jádrem tutoriálů a programem: kde je která akce, jaká má klávesa, co připravit před dílem.

Každý program má vlastní podtřídu `Host` a vlastní díly. Společné jádro tutoriálů (viz pict.py).
"""
import os

from PySide6.QtCore import QRect
from PySide6.QtGui import QAction, QKeySequence

from .acts import LessonError


class Lesson:
    """Jeden díl. `script` je generátor scénáře, `tryit` věta, co si na cvičných souborech zkusit, `setup(okno)` připraví
    navíc, co potřebuje jen tento díl."""

    def __init__(self, key, title, what, icon, script, tryit, setup=None):
        self.key, self.title, self.what, self.icon, self.script, self.tryit = key, title, what, icon, script, tryit
        self.setup = setup
        self.number, self.seconds, self.ticks = 0, 120.0, (0.0,)

    def play(self, stage):
        """Úvodní karta (za ní se připraví cvičná data) a scénář."""
        stage.card = (f'Díl {self.number}', self.title, self.what, self.icon)
        stage.update()
        stage.bar.head, stage.bar.chapter = f'{stage.host.name.upper()} · DÍL {self.number}', self.title
        stage.bar.say('', ())
        yield .1
        yield stage.do(stage.host.prepare, self)
        yield stage.until(stage.host.ready, 30, 0, 'program neukázal cvičné soubory')
        yield 2.1
        stage.card = None
        stage.update()
        yield self.script(stage)


def course(lessons, times):
    """Očísluje díly a přidá k nim změřené délky (`times` vyrábí zkouška, viz testy tutoriálů)."""
    for i, one in enumerate(lessons):
        one.number = i + 1
        one.seconds, one.ticks = times.get(one.key, (120.0, (0.0,)))
    return lessons


class Host:
    name = 'Boy'
    TITLE = 'Tutoriály'
    home = ''               # cvičná složka, kterou výběr souboru nabídne místo domovské složky uživatele

    def __init__(self, win):
        self.win, self.stage = win, None

    def start(self, path):
        """Kde má začít cvičný výběr souboru, když program nabídl `path`."""
        home = os.path.normpath(os.path.expanduser('~'))
        if not self.home or path and home not in (os.path.normpath(path), os.path.normpath(os.path.dirname(path))):
            return path
        return self.home if not path or os.path.normpath(path) == home else os.path.join(self.home, os.path.basename(path))

    # ---------- co doplní program ----------
    def find(self, target):
        """Cíl podle jména: akce, prvek, obdélník… Neznámé jméno = None."""
        return None

    def keys(self, target):
        """Popisek klávesy příkazu, jak ho ukazuje program."""
        action = self.find(target) if isinstance(target, str) else target
        seq = action.shortcut() if isinstance(action, QAction) else QKeySequence()
        return seq.toString(QKeySequence.SequenceFormat.NativeText)

    def button_of(self, action):
        """Tlačítko akce mimo panely nástrojů (obdélník v okně), nebo None."""
        return None

    def prepare(self, lesson):
        """Cvičné soubory a výchozí stav okna před dílem."""

    def ready(self):
        """Ukazuje už okno všechno, co `prepare` připravilo? Dokud ne, zůstává úvodní karta."""
        return True

    def tidy(self):
        """Konec dílu: vrátit, co by překáželo závěrečné kartě (třeba celou obrazovku)."""

    def busy(self):
        """Pracuje program na pozadí (načítá miniatury, náhled…)? Ptá se jen zrychlená zkouška."""
        return False

    def trouble(self, lesson, error):
        """Díl se zasekl: zapsat, ať se to dá dohledat."""

    def seen(self):
        """Klíče dílů, které už divák viděl."""
        return set()

    def mark_seen(self, key):
        """Díl dohrál do konce."""

    # ---------- společné ----------
    def menu_path(self, action):
        """(obdélník tlačítka hlavní nabídky, [(nabídka, položka), …]) – cesta, kterou by člověk akci našel."""
        bar = self.win.menuBar()
        for top in bar.actions():
            path = self.search(top.menu(), action) if top.menu() is not None and top.isVisible() else None
            if path:
                r = bar.actionGeometry(top)
                return QRect(self.stage.at(bar, r.topLeft()), r.size()), path
        raise LessonError(f'„{action.text()}“ není v žádné nabídce')

    def search(self, menu, action):
        for a in menu.actions():
            if a is action:
                return [(menu, a)]
            if a.menu() is not None:
                deeper = self.search(a.menu(), action)
                if deeper:
                    return [(menu, a), *deeper]
        return None
