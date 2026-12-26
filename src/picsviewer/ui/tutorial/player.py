"""Přehrávač dílu: čas, pauza, kapitoly a ovládání z klávesnice.

Díl je generátor (viz acts.py). Přehrávač drží zásobník generátorů a mezi kroky vrací řízení programu, takže se program
normálně překresluje a jeho okna mohou mít vlastní smyčku. Čas se počítá dvakrát: `clock` je ideální čas scénáře (stejný při
zkoušce i naostro, ukazuje ho pruh) a `due` skutečný konec posledního čekání. Další čekání navazuje na `due`, ne na „teď“,
jinak by se díl o krok časovače Windows protáhl při každém z několika set čekání (lekce z Paint-Boye).
Společné jádro tutoriálů (viz pict.py).
"""
import time
from types import GeneratorType

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QWidget

from .acts import IDLE, READ, Anim, LessonError, Until, reading
from .pict import ICONS

FRAME = 15                              # ms mezi snímky pohybu
SLACK = .25                             # kolik zpoždění se smí dohnat (s)
FAST = 15                               # od této rychlosti se titulky nepíší po písmenech (zkoušky)
CLOSING = 8.0                           # jak dlouho smí program po konci dílu zavírat okna (s)


class Player(QObject):
    finished = Signal(bool)             # True = dohráno do konce
    captioned = Signal(str)             # nový titulek (zkoušky a snímky)
    before = Signal()                   # titulek je dočtený, obraz se bude měnit (zkoušky a snímky)

    def __init__(self, stage, bar, speed=1.0, strict=False):
        super().__init__(stage)
        self.stage, self.bar, self.speed, self.strict = stage, bar, speed, strict
        stage.player = self
        self.timer = QTimer(self, singleShot=True, timeout=self._step)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.stack, self.running, self.paused, self.ending = [], False, False, None
        self.error, self.clock, self.read_at, self.due = None, 0.0, 0.0, 0.0
        self.texts, self.told = [], 0   # titulky a kolika z nich už skončil čas (viz `before`)
        self.rush = -1                  # kapitola, na kterou se právě přeskakuje
        self.chapters = []              # [(název, začátek v ideálním čase)]
        self.anim = self.waiting = None
        self.lesson = self.again = None  # again = kapitola, od které se má díl po skoku zpět přehrát znovu
        bar.pressed.connect(self.command)
        stage.mousePressEvent = lambda _ev: self.command('pause')
        QApplication.instance().applicationStateChanged.connect(self._left)

    # ---------- spuštění a konec ----------
    def play(self, lesson, chapter=0):
        """Začne díl; `chapter` > 0 = rychle dojet na začátek té kapitoly."""
        self.lesson, self.running, self.paused, self.ending, self.error = lesson, True, False, None, None
        self.clock = self.read_at = 0.0
        self.due = time.monotonic()
        self.chapters, self.texts, self.told, self.anim, self.waiting = [], [], 0, None, None
        self.rush = chapter if chapter > 0 else -1
        self.stage.curtain = 'Přesouvám se na kapitolu…' if self.rush >= 0 else ''
        self.stage.error = None
        self.bar.ticks = tuple(lesson.ticks[1:])
        self.bar.hint = 'mezerník · ← kapitola → · Esc'
        self.stack = [lesson.play(self.stage)]
        QApplication.instance().installEventFilter(self)
        self.timer.start(0)

    def stop(self):
        """Konec na přání (Esc, křížek)."""
        if self.running:
            self._end(False)

    def _end(self, completed):
        """Díl končí: scénář se zavře, okna programu taky a teprve potom se ohlásí konec."""
        if self.ending is not None:
            return
        self.ending = completed
        self.anim = self.waiting = None
        for g in reversed(self.stack):
            g.close()
        self.stack = []
        self.stage.takeover.quiet = True
        self.closing_since = time.monotonic()
        self.timer.start(0)

    def _wind_up(self):
        """Zavírá, co zůstalo otevřené, dokud program nedokončí všechny spuštěné akce."""
        st = self.stage
        if st.calls or st.boxes or st.popup:
            if time.monotonic() - self.closing_since < CLOSING:
                if not st.closing:
                    st.close_all()
                self.timer.start(10)
                return
            self.error = self.error or LessonError('po dílu zůstalo otevřené okno programu')
        self.running = False
        st.takeover.quiet = False
        QApplication.instance().removeEventFilter(self)
        st.clear()
        st.host.tidy()
        self.finished.emit(bool(self.ending) and self.error is None)

    # ---------- krok ----------
    def _step(self):
        if self.ending is not None:
            self._wind_up()
            return
        if self.paused:
            return
        if self.anim is not None:
            self._animate()
            return
        st = self.stage
        if st.calls > st.blocked or st.closing:         # program ještě pracuje (nebo právě zavírá okno)
            self.timer.start(5)
            return
        if self.waiting is not None and not self._until():
            return
        try:
            if st.error is not None:
                error, st.error = st.error, None
                raise error
            item = next(self.stack[-1])
        except StopIteration:
            self.stack.pop()
            if self.stack:
                self.timer.start(0)
            else:
                self._last()
            return
        except Exception as ex:          # noqa: BLE001 – chyba dílu nesmí shodit okno; zkouška ji hodí dál přes `error`
            self.error = ex
            self.stage.host.trouble(self.lesson, ex)
            self._end(False)
            return
        self._take(item)

    def _take(self, item):
        if isinstance(item, GeneratorType):
            self.stack.append(item)
            self.timer.start(0)
        elif isinstance(item, (int, float)):
            self.wait(item)
        elif item == READ:
            if self.texts and self.speed >= FAST and self.rush < 0 and self.stage.host.busy():
                self.stack.append(self._settle())       # při zrychlené zkoušce by snímek zachytil rozdělané načítání
                self.timer.start(0)
            else:
                self._read_out()
        elif item == IDLE:
            self.timer.start(0)         # `_step` sám počká, až program doběhne
        elif isinstance(item, Anim):
            self._start_anim(item)
        elif isinstance(item, Until):
            self.waiting = (item, time.monotonic())
            self.timer.start(0)
        elif item is None:
            self.timer.start(0)
        else:
            raise TypeError(f'scénář vrátil {item!r}')

    def _settle(self):
        yield Until(lambda: not self.stage.host.busy(), 5, 0, 'program nedokončil práci na pozadí')
        yield READ

    def _read_out(self):
        if self.texts:
            self.wait(max(0.0, self.read_at - self.clock))
            self._about_to_change()
        else:
            self.timer.start(0)

    def _about_to_change(self):
        """Ohlásí konec titulku, a to jen jednou, i když ho scénář dočetl dřív (`rest`)."""
        if self.told < len(self.texts):
            self.told = len(self.texts)
            self.before.emit()

    def _last(self):
        """Poslední titulek dočíst a chvíli nechat výsledek na očích."""
        if self.read_at > self.clock + .001:
            self.wait(self.read_at - self.clock)
            self.stack = [iter_none()]
            return
        self._about_to_change()
        self._end(True)

    # ---------- čas ----------
    def _mark(self):
        now = time.monotonic()
        if now - self.due > SLACK:
            self.due = now - SLACK
        return self.due

    def wait(self, seconds):
        self.clock += seconds
        self._show_clock()
        if self.rush >= 0:
            self.timer.start(0)
            return
        self.due = self._mark() + seconds / self.speed
        self.timer.start(max(0, round((self.due - time.monotonic()) * 1000)))

    def _until(self):
        """Čekání na program: do ideálního času se počítá odhad, ne skutečná doba na tomto počítači."""
        item, since = self.waiting
        if item.cond():
            self.waiting = None
            self.clock += item.estimate
            self.due = time.monotonic()
            return True
        if time.monotonic() - since > item.limit:
            self.waiting = None
            self.stage.error = LessonError(item.what)
            return True
        self.timer.start(20)
        return False

    def _start_anim(self, anim):
        if self.rush >= 0:
            for i in range(anim.steps):
                anim.fn((i + 1) / (anim.steps + 1))
            anim.fn(1.0)
            self.clock += anim.seconds
            self.timer.start(0)
            return
        start = self._mark()
        self.anim = (anim, start, max(.001, anim.seconds / self.speed))
        self._animate()

    def _animate(self):
        anim, start, length = self.anim
        k = min(1.0, max(0.0, (time.monotonic() - start) / length))
        anim.fn(k)
        if self.anim is None:           # mezitím konec dílu
            return
        if k >= 1:
            self.anim, self.due = None, start + length
            self.clock += anim.seconds
            self._show_clock()
            self.timer.start(0)
        else:
            self.timer.start(FRAME)

    def _show_clock(self):
        self.bar.clock(self.clock, self.lesson.seconds, self.paused)

    # ---------- co hlásí scénář ----------
    def caption(self, text, icons):
        unknown = [i for i in icons if i.split('|')[0] not in ICONS and len(i) > 1]
        if self.strict and unknown:
            raise LessonError(f'titulek má neznámé piktogramy: {unknown}')
        self.texts.append(text)
        self.read_at = self.clock + reading(text)
        self.bar.say(text, icons, self.speed >= FAST or self.rush >= 0)
        self.captioned.emit(text)

    def key(self, label):
        self.bar.show_key(label)

    def chapter(self, title):
        self.chapters.append((title, self.clock))
        n = len(self.chapters)
        self.bar.chapter = title
        self.bar.head = f'{self.stage.host.name.upper()} · DÍL {self.lesson.number} · {n}/{max(n, len(self.lesson.ticks))}'
        self.bar.update()
        if 0 <= self.rush <= n - 1:
            self.rush = -1
            self.due = time.monotonic()
            self.stage.curtain = ''
            self.stage.update()

    # ---------- ovládání ----------
    def command(self, name):
        if not self.running or self.ending is not None:
            return
        if name == 'pause':
            self.pause(not self.paused)
        elif name == 'close':
            self.stop()
        elif name == 'next':
            self.jump(len(self.chapters))
        elif name == 'prev':
            now = len(self.chapters) - 1
            start = self.chapters[now][1] if self.chapters else 0
            self.jump(now if self.clock - start > 4 else max(0, now - 1))

    def jump(self, chapter):
        """Skok na kapitolu. Dopředu se scénář rychle dohraje, dozadu začne znovu a dojede na místo."""
        if self.rush >= 0:
            return
        self.pause(False)
        if chapter >= len(self.chapters):
            if chapter >= len(self.lesson.ticks):       # za poslední kapitolou je konec dílu
                self._end(True)
                return
            self.rush = chapter
            self.stage.curtain = 'Přesouvám se na další kapitolu…'
            self.stage.update()
            if self.anim is not None:                   # rozjetý pohyb dokončit hned
                anim = self.anim[0]
                self.anim = None
                anim.fn(1.0)
                self.clock += anim.seconds
            self.timer.start(0)
        else:
            self.again = chapter
            self._end(None)

    def pause(self, on):
        if on == self.paused or not self.running:
            return
        self.paused = on
        if on:
            self.left = self.timer.remainingTime() / 1000 if self.timer.isActive() else 0
            self.held = time.monotonic()
            self.timer.stop()
        else:
            gone = time.monotonic() - self.held
            self.due += gone
            if self.anim is not None:
                anim, start, length = self.anim
                self.anim = (anim, start + gone, length)
            if self.waiting is not None:
                self.waiting = (self.waiting[0], self.waiting[1] + gone)
            self.timer.start(max(0, round(self.left * 1000)))
        self._show_clock()

    def _left(self, state):
        """Divák odešel do jiného programu: díl počká (klávesy by mezitím nedošly tam, kam mají). Pokračuje kliknutím."""
        if state != Qt.ApplicationState.ApplicationActive and not self.strict:
            self.pause(True)

    def eventFilter(self, obj, ev):
        """Klávesy během dílu patří přehrávači; k programu projdou jen ty, které posílá scénář."""
        kind = ev.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride) or self.stage.passing:
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.stage.win:
            return False
        if kind == QEvent.Type.ShortcutOverride:
            ev.accept()
            return True
        if kind == QEvent.Type.KeyPress and not ev.isAutoRepeat():
            name = {Qt.Key.Key_Space: 'pause', Qt.Key.Key_Escape: 'close', Qt.Key.Key_Right: 'next', Qt.Key.Key_Left: 'prev'}.get(ev.key())
            if name:
                self.command(name)
        return True


def iter_none():
    """Prázdný scénář: po posledním čekání dovede přehrávač ke konci."""
    return
    yield
