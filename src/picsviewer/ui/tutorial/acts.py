"""Co smí scénář dílu: titulek, kliknutí, nabídka, klávesa, psaní, tažení, kulisa.

Scénář je generátor `def dil(s)`. Každé `yield` předá přehrávači jeden krok: číslo = čekat tolik sekund, generátor = dílčí
scénář (tak jsou udělané všechny metody tady), `READ` = dočíst titulek, `IDLE` = počkat, až program dokončí akci,
`Anim` = pohyb řízený časem, `Until` = počkat na podmínku. Společné jádro tutoriálů (viz pict.py).
"""
import math
from contextlib import contextmanager

from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QAction, QContextMenuEvent, QKeyEvent, QKeySequence, QMouseEvent
from PySide6.QtWidgets import QAbstractButton, QAbstractItemView, QApplication

from .pict import ACCENT, BLUE

READ, IDLE = 'dočíst', 'dokončit akci'
LEFT, NONE = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
PLAIN = Qt.KeyboardModifier.NoModifier


class LessonError(RuntimeError):
    """Díl nemohl ukázat, co slibuje (něco chybí, není vidět nebo dopadlo jinak)."""


class Anim:
    def __init__(self, seconds, fn, steps=0):
        self.seconds, self.fn, self.steps = seconds, fn, steps       # steps: kolik mezikroků musí proběhnout i při přeskoku


class Until:
    def __init__(self, cond, limit, estimate, what):
        self.cond, self.limit, self.estimate, self.what = cond, limit, estimate, what


def reading(text):
    """Jak dlouho má titulek zůstat (s): kolem 12 znaků za sekundu, protože se vedle čtení sleduje i ukazatel."""
    return max(2.6, 1.6 + len(text) * .062)


def smooth(k):
    return k * k * (3 - 2 * k)


class Acts:
    """Metody pro scénář. Ve `Stage` jsou k dispozici `win` (okno programu), `host` (přizpůsobení) a `player` (čas)."""

    # ---------- text ----------
    def say(self, text, *icons, lead=None):
        """Titulek dole. Nejdřív se dočte ten předchozí; děj začne, až je kus nového přečtený."""
        yield READ
        self.target_ = None
        self.update()
        self.player.caption(text, icons)
        yield min(1.9, reading(text) * .36) if lead is None else lead

    def chapter(self, title):
        yield READ
        yield .35
        self.player.chapter(title)

    def rest(self):
        """Dočíst titulek teď (než se obraz změní)."""
        yield READ

    # ---------- spouštění akcí programu ----------
    def launch(self, fn, *args):
        """Spustí akci programu z časovače: smí otevřít okno s vlastní smyčkou a scénář přitom běží dál."""
        self.calls += 1

        def run():
            try:
                fn(*args)
            except Exception as ex:      # noqa: BLE001 – výjimku převezme přehrávač, tady by zmizela
                self.error = self.error or ex
            finally:
                self.calls -= 1
        QTimer.singleShot(0, run)

    def do(self, fn, *args, wait=.35):
        """Provede akci programu bez ukazatele a počká, až doběhne."""
        self.launch(fn, *args)
        yield IDLE
        yield wait

    @contextmanager
    def passes(self):
        """Klávesy a myš poslané scénářem se dostanou k programu (jinak je spolkne ovládání přehrávače)."""
        self.passing += 1
        try:
            yield
        finally:
            self.passing -= 1

    # ---------- ukazatel ----------
    def go(self, point, seconds=None):
        a, b = QPointF(self.pos_), QPointF(point)
        far = math.hypot(b.x() - a.x(), b.y() - a.y())
        dur = seconds if seconds is not None else min(.85, .32 + far / 1700)
        yield Anim(dur, lambda k: self.move_to(a + (b - a) * smooth(k)))

    def point(self, target, mark=True, spot=None):
        """Ukazatel dojede na cíl a orámuje ho. `spot` = kam v cíli (poměrně), jinak na střed."""
        r = self.where(target)
        if not r.isValid() or not self.area().adjusted(-4, -4, 4, 4).intersects(r):
            raise LessonError(f'cíl leží mimo okno: {r}')
        x, y = spot or (.5, .5)
        self.target_ = None
        self.update()
        yield self.go(QPointF(r.x() + r.width() * x, r.y() + r.height() * y))
        if mark:
            self.target_ = r.adjusted(-3, -3, 3, 3)
            self.update()

    def tap(self, right=False, double=False):
        """Kroužek kliknutí (samotný; kliknutí do programu posílá `click`)."""
        self.ring_color = BLUE if right else ACCENT
        self.companion = 'right' if right else 'click' if double else ''
        for _ in range(2 if double else 1):
            yield Anim(.2 if double else .26, self._ring)
        self.ring = 0.0
        self.companion = ''
        self.update(self.spot())

    def _ring(self, k):
        self.ring = max(.02, k)
        self.update(self.spot())

    def click(self, target, do=None, double=False, spot=None, mark=True, wait=.35, mods=PLAIN):
        """Ukazatel dojede na cíl a klikne. Tlačítko se stiskne, akce spustí, jinam jde skutečná myš."""
        action = self._as_action(target)
        if action is not None and self.button_of(action) is None:
            yield self.menu(action, wait=wait)
            return
        yield self.point(target if action is None else action, mark, spot)
        widget = target if isinstance(target, QAbstractButton) else None
        if widget is not None:
            self._enabled(widget)
            widget.setDown(True)
        yield self.tap(double=double)
        if widget is not None:
            widget.setDown(False)
        if do is not None:
            self.launch(do)
        elif widget is not None:
            self.launch(widget.click)
        elif action is not None:
            self._enabled(action)
            self.launch(action.trigger)
        else:
            self.launch(self.press_mouse, self.pos_.toPoint(), LEFT, double, mods)
        yield IDLE
        self.target_ = None
        self.update()
        yield wait

    def press_mouse(self, point, button=LEFT, double=False, mods=PLAIN):
        """Skutečné kliknutí do prvku pod bodem okna."""
        w = self.widget_at(point)
        view = w.parentWidget()
        if mods == Qt.KeyboardModifier.ShiftModifier and isinstance(view, QAbstractItemView) and w is view.viewport():
            self._range(view, w.mapFrom(self.win, point))
            return
        T = QEvent.Type
        self.mouse(w, T.MouseButtonPress, point, button, mods)
        self.mouse(w, T.MouseButtonRelease, point, button, mods)
        if double:
            self.mouse(w, T.MouseButtonDblClick, point, button, mods)
            self.mouse(w, T.MouseButtonRelease, point, button, mods)

    @staticmethod
    def _range(view, point):
        """Kliknutí s klávesou Shift do seznamu. Qt se tu ptá skutečné klávesnice, proto výběr udělá jeviště samo."""
        first, last, F = view.currentIndex(), view.indexAt(point), QItemSelectionModel.SelectionFlag
        rows = sorted((first.row(), last.row()))
        ends = [first.siblingAtRow(r).siblingAtColumn(0) for r in rows]
        view.selectionModel().setCurrentIndex(last, F.NoUpdate)
        view.selectionModel().select(QItemSelection(*ends), F.ClearAndSelect | F.Rows)

    def mouse(self, widget, kind, point, button=LEFT, mods=PLAIN):
        """Událost myši v bodě okna `point` pro daný prvek."""
        p = QPointF(widget.mapFrom(self.win, QPointF(point).toPoint()) if self.win.isAncestorOf(widget) else point)
        T = QEvent.Type
        down = NONE if kind == T.MouseButtonRelease else button
        which = NONE if kind == T.MouseMove else button
        with self.passes():
            QApplication.sendEvent(widget, QMouseEvent(kind, p, QPointF(widget.mapToGlobal(p.toPoint())), which, down, mods))

    @staticmethod
    def _enabled(thing):
        if not thing.isEnabled():
            raise LessonError(f'„{thing.text()}“ teď nejde použít')

    def _as_action(self, target):
        if isinstance(target, QAction):
            return target
        if isinstance(target, str):
            found = self.host.find(target)
            return found if isinstance(found, QAction) else None
        return None

    # ---------- nabídky ----------
    def menu(self, target, wait=.4):
        """Rozbalí nabídku tak, jak by to udělal člověk, a vybere v ní akci."""
        action = self._as_action(target)
        if action is None:
            raise LessonError(f'„{target}“ není příkaz z nabídky')
        anchor, path = self.host.menu_path(action)
        path = [(menu, self.item(menu, item)) for menu, item in path]
        yield self.point(anchor)
        yield self.tap()
        yield self._browse(path, anchor.bottomLeft() + QPoint(0, 1))
        self._enabled(action)
        self.launch(action.trigger)
        yield IDLE
        yield wait

    def _browse(self, path, at):
        """Ukáže nabídky podél cesty [(nabídka, položka), …]; ukazatel projede položky až k poslední."""
        try:
            for i, (menu, item) in enumerate(path):
                pic = self.picture(menu, at, menu.actionGeometry(item) if menu.sizeHint().isValid() else None)
                yield .22
                g = menu.actionGeometry(item).translated(pic.at)
                yield self.go(QPointF(g.x() + min(g.width() / 2, 90), g.center().y()), .5)
                pic.hot = g
                self.update()
                yield .42
                if i == len(path) - 1:
                    yield self.tap()
                at = QPoint(g.right() + 1, g.y())
        finally:
            self.pics, self.target_ = [], None
            self.update()

    def drop(self, button, target, wait=.4):
        """Tlačítko, které samo otevírá nabídku (šipka vedle něj nebo celé)."""
        r = self.where(button)
        menu = button.menu()
        item = self.item(menu, target)
        yield self.point(r)
        yield self.tap()
        yield self._browse([(menu, item)], r.bottomLeft() + QPoint(0, 1))
        self._enabled(item)
        self.launch(item.trigger)
        yield IDLE
        yield wait

    @staticmethod
    def item(menu, text):
        """Položka nabídky: příkaz sám, začátek textu, nebo s hvězdičkou vpředu kus textu kdekoli.

        Nabídka se přitom naplní jako při otevření; víckrát se to dělat nesmí, nabídka plněná až při otevření by položku zrušila."""
        menu.aboutToShow.emit()
        if isinstance(text, QAction):
            return text
        for a in menu.actions():
            label = a.text().replace('&', '').split('\t')[0]
            if text[1:] in label if text.startswith('*') else label.startswith(text):
                return a
        raise LessonError(f'v nabídce není „{text}“ (je tam {[a.text() for a in menu.actions()][:12]})')

    def context(self, target, text, spot=None, wait=.4):
        """Pravé tlačítko na cíli a výběr z místní nabídky. `text` smí být i dvojice (podnabídka, položka)."""
        yield self.point(target, spot=spot)
        yield self.tap(right=True)
        self.launch(self._right_click, self.pos_.toPoint())
        yield IDLE
        if self.popup is None:
            raise LessonError('místní nabídka se neotevřela')
        yield self.choose(text, wait)

    def _right_click(self, at):
        """Stisk a uvolnění (seznam tím vybere položku) a žádost o nabídku, když ji prvek neotevřel už sám."""
        w, before = self.widget_at(at), self.menus
        for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            self.mouse(w, kind, at, Qt.MouseButton.RightButton)
        if self.menus == before:
            p = w.mapFrom(self.win, at)
            QApplication.sendEvent(w, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, p, w.mapToGlobal(p)))

    def choose(self, text, wait=.4):
        """Vybere položku místní nabídky, kterou program právě otevřel."""
        popup, path = self.popup, []
        menu = popup.menu
        for part in (text if isinstance(text, tuple) else (text,)):
            item = self.item(menu, part)
            path.append((menu, item))
            menu = item.menu() or menu
        yield self._browse(path, popup.pos)
        self._enabled(path[-1][1])
        self.popup = None
        self.launch(popup.choose, path[-1][1])
        yield IDLE
        yield wait

    # ---------- klávesnice ----------
    def press(self, target, wait=.45, label=None):
        """Klávesová zkratka: ukáže se štítek a spustí se příkaz, kterému patří."""
        action = self._as_action(target)
        if action is None:
            raise LessonError(f'„{target}“ není příkaz')
        self._enabled(action)
        yield self.cap_(label or self.host.keys(target))
        self.launch(action.trigger)
        yield IDLE
        yield wait

    def cap_(self, label):
        if not label:
            raise LessonError('příkaz nemá klávesu')
        self.show_cap(label)
        self.player.key(label)
        yield .5

    def strike(self, keys, widget=None, times=1, label=None, wait=.35, pace=.28):
        """Klávesa poslaná přímo prvku (šipky, Enter, písmena, která okno čte samo)."""
        seq = QKeySequence(keys)[0]
        key, held = seq.key(), seq.keyboardModifiers()
        text = chr(key).lower() if held == PLAIN and 0x30 <= key <= 0x5a else ''        # písmeno a číslice nesou i znak
        yield self.cap_(label or keys.replace('Return', 'Enter'))
        for _ in range(times):
            w = widget or QApplication.focusWidget() or self.win
            self.launch(self.send_key, w, key, held, text)
            yield IDLE
            yield pace
        yield wait

    def send_key(self, widget, key, mods=PLAIN, text=''):
        with self.passes():
            for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                QApplication.sendEvent(widget, QKeyEvent(kind, key, mods, text))

    def type(self, widget, text, clear=True, click=True, pace=None, wait=.35):
        """Klikne do políčka a píše po písmenech skutečnými klávesami."""
        widget = self.widget(widget)
        if click:
            yield self.point(widget, spot=(min(.5, 60 / max(1, widget.width())), .5))
            yield self.tap()
        widget.setFocus()
        if clear and hasattr(widget, 'selectAll'):
            widget.selectAll()
        pace = pace or min(.07, 2.2 / max(1, len(text)))
        for ch in text:
            self._char(widget, ch)
            yield pace
        self.target_ = None
        self.update()
        yield wait

    def _char(self, widget, ch):
        key = Qt.Key.Key_Return if ch == '\n' else Qt.Key(ord(ch.upper())) if ch.isascii() and ch.isprintable() else Qt.Key.Key_unknown
        self.send_key(widget, key, PLAIN, '\r' if ch == '\n' else ch)
