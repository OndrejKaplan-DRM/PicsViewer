"""Divadlo tutoriálů: spojí okno programu, jeviště, pruh, přehrávač a výběr dílů.

Běží vždy v samostatném procesu s vlastní cvičnou složkou, takže rozdělané práce v hlavním okně se netýká.
Společné jádro tutoriálů (viz pict.py).
"""
from PySide6.QtCore import QEvent, QObject, QTimer, Signal

from .bar import HIGH, LOW, Bar
from .boxes import Takeover
from .chooser import Chooser, EndCard
from .player import Player
from .stage import Stage


class Theatre(QObject):
    over = Signal(int, bool)            # díl skončil: pořadí a zda dohrál (zkoušky)

    def __init__(self, win, host, lessons, speed=1.0, strict=False):
        super().__init__(win)
        self.win, self.host, self.lessons = win, host, lessons
        self.bar = Bar(win)
        self.stage = Stage(win, self.bar, host)
        host.stage = self.stage
        self.stage.takeover = Takeover(self.stage)
        self.player = Player(self.stage, self.bar, speed, strict)
        self.player.finished.connect(self._over)
        self.bar.pressed.connect(self._pressed)
        self.page = None                # výběr dílů nebo karta po dílu
        self.now, self.free = -1, False
        win.installEventFilter(self)
        self._size()
        self.bar.hide()
        self.stage.hide()

    # ---------- okno ----------
    def eventFilter(self, obj, ev):
        if obj is self.win:
            if ev.type() == QEvent.Type.Resize:
                self._size()
            elif ev.type() == QEvent.Type.Close and self.player.running:
                self.player.stop()
        return False

    def _size(self):
        h = HIGH if self.win.height() >= 700 else LOW
        self.bar.setFixedHeight(h)
        self.win.setContentsMargins(0, 0, 0, 0 if self.bar.isHidden() else h)
        self.stage.lay_out()
        if isinstance(self.page, Chooser):
            self.page.setGeometry(self.win.rect())

    def _show(self, on):
        """Pruh a jeviště jsou vidět jen při dílu (a pruh i při zkoušení)."""
        self.bar.setVisible(on)
        self.stage.setVisible(on and not self.free)
        self._size()
        if on:
            self.bar.raise_()
            self.stage.raise_()

    def _turn(self, page):
        if self.page is not None:
            self.page.hide()
            self.page.deleteLater()
        self.page = page
        if page is not None:
            page.show()
            page.raise_()
            page.setFocus()

    # ---------- výběr ----------
    def choose(self):
        self.free = False
        self._show(False)
        page = Chooser(self.win, self.host, self.lessons)
        page.now = max(0, min(self.now + 1 if self.now >= 0 else 0, len(self.lessons) - 1))
        page.chosen.connect(self.play)
        page.closed.connect(self.win.close)
        self._turn(page)

    def play(self, i, chapter=0):
        self.now, self.free = i, False
        self._turn(None)
        self.stage.takeover.install()
        self.stage.move_to(self.win.rect().center())
        self.bar.free = False
        self._show(True)
        self.player.again = None
        self.player.play(self.lessons[i], chapter)

    def _over(self, completed):
        """Díl skončil. Po skoku zpět se hraje znovu od kapitoly, jinak se nabídne, co dál."""
        self.stage.takeover.restore()
        if self.player.again is not None:
            again, self.player.again = self.player.again, None
            QTimer.singleShot(0, lambda: self.play(self.now, again))
            return
        error = self.player.error
        if completed:
            self.host.mark_seen(self.lessons[self.now].key)
        self.over.emit(self.now, completed)
        if not self.win.isVisible():
            return
        if not completed and error is None:
            self.choose()
            return
        self.ending(str(error) if error is not None else '')

    def ending(self, trouble=''):
        self._show(False)
        i = self.now
        following = self.lessons[i + 1] if i + 1 < len(self.lessons) else None
        text = f'Díl se nepovedlo dohrát: {trouble}' if trouble else ''
        card = EndCard(self.win, self.lessons[i], following, text)
        card.chosen.connect(self._next)
        self._turn(card)
        next(iter(card.buttons.values())).setFocus()

    def _next(self, what):
        if what == 'next':
            self.play(self.now + 1)
        elif what == 'again':
            self.play(self.now)
        elif what == 'try':
            self.practise()
        elif what == 'list':
            self.choose()
        else:
            self.win.close()

    # ---------- vyzkoušet si to ----------
    def practise(self):
        """Okno patří divákovi: skutečný program nad cvičnými soubory, dole věta, co zkusit."""
        lesson = self.lessons[self.now]
        self.free = True
        self._turn(None)
        self.host.prepare(lesson)
        self.bar.head, self.bar.chapter = f'{self.host.name.upper()} · DÍL {lesson.number}', 'Vyzkoušet si to'
        self.bar.free = True
        self.bar.say(lesson.tryit, ('bulb',), instant=True)
        self._show(True)
        self.win.setFocus()

    def _pressed(self, name):
        if not self.free:
            return
        if name == 'list':
            self.bar.free = False
            self.choose()
        elif name == 'close':
            self.win.close()
        elif name == 'again':
            self.bar.free = False
            self.play(self.now)
