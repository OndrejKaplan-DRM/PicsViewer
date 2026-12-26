"""Co smí scénář dílu s prvky oken: políčka, seznamy, jezdce, záložky, tažení, kolečko, kulisy a výběr souboru.

Pokračování `acts.py`, stejná pravidla pro `yield`. Společné jádro tutoriálů (viz pict.py).
"""
import math

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QPainter, QPixmap, QWheelEvent
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication, QComboBox, QDialog,
                               QDialogButtonBox, QTabWidget, QWidget)

from .acts import IDLE, LEFT, NONE, PLAIN, Anim, LessonError, Until, smooth
from .pict import ACCENT


class Gestures:
    """Druhá polovina metod pro scénář (první je `Acts`)."""

    # ---------- prvky oken ----------
    def button(self, text, inside=None):
        """Tlačítko nebo zaškrtávátko podle začátku textu v okně, které je navrchu."""
        root = inside or (self.boxes[-1] if self.boxes else self.win)
        for b in root.findChildren(QAbstractButton):
            if b.isVisible() and b.text().replace('&', '').startswith(text):
                return b
        raise LessonError(f'tlačítko „{text}“ tu není')

    def ok(self, wait=.5):
        """Potvrdí okno, které je navrchu (OK, Uložit… podle toho, jaké tlačítko má výchozí)."""
        d = self.dlg
        box = d.findChild(QDialogButtonBox)
        roles = QDialogButtonBox.ButtonRole
        found = [b for b in (box.buttons() if box else []) if box.buttonRole(b) in (roles.AcceptRole, roles.YesRole)]
        found = found or [b for b in d.findChildren(QAbstractButton) if getattr(b, 'isDefault', lambda: False)()]
        if not found:
            raise LessonError('okno nemá potvrzovací tlačítko')
        yield self.click(found[0], wait=wait)

    def pick(self, combo, text, wait=.35):
        """Vybere v rozbalovacím seznamu položku podle začátku textu."""
        combo = self.widget(combo)
        i = next((k for k in range(combo.count()) if combo.itemText(k).startswith(text)), None)
        if i is None:
            raise LessonError(f'v seznamu není „{text}“ (je tam {[combo.itemText(k) for k in range(combo.count())]})')
        yield self.point(combo)
        yield self.tap()
        px, height, first = self._list_picture(combo, i)
        r = self.where(combo)
        pal = combo.palette()
        pic = self.add_picture(px, r.bottomLeft() + QPoint(0, 1), pal.color(pal.ColorRole.Highlight))
        yield .25
        row = QRect(pic.at.x(), pic.at.y() + 1 + (i - first) * height, r.width(), height)
        yield self.go(QPointF(row.x() + min(70, row.width() / 2), row.center().y()), .45)
        pic.hot = row
        self.update()
        yield .35
        yield self.tap()
        self.pics, self.target_ = [], None
        self.update()

        def choose():
            combo.setCurrentIndex(i)
            combo.activated.emit(i)
            combo.textActivated.emit(combo.itemText(i))
        self.launch(choose)
        yield IDLE
        yield wait

    def _list_picture(self, combo: QComboBox, chosen, most=11):
        height, n = max(20, combo.fontMetrics().height() + 7), combo.count()
        first = max(0, min(chosen - most // 2, n - most))
        rows = range(first, min(n, first + most))
        dpr = self.devicePixelRatioF()
        px = QPixmap(math.ceil(combo.width() * dpr), math.ceil((len(rows) * height + 2) * dpr))
        px.setDevicePixelRatio(dpr)
        pal = combo.palette()
        px.fill(pal.color(pal.ColorRole.Base))
        p = QPainter(px)
        p.setFont(combo.font())
        p.setPen(pal.color(pal.ColorRole.Text))
        for k, row in enumerate(rows):
            p.drawText(QRect(7, 1 + k * height, combo.width() - 10, height), Qt.AlignmentFlag.AlignVCenter, combo.itemText(row))
        p.end()
        return px, height, first

    def check(self, box, on=True, wait=.35):
        """Zaškrtne nebo odškrtne; když už tak je, jen na to ukáže."""
        if box.isChecked() == on:
            yield self.point(box)
            yield wait
        else:
            yield self.click(box, spot=(min(.5, 10 / max(1, box.width())), .5), wait=wait)

    def tab(self, tabs: QTabWidget, which, wait=.4):
        bar = tabs.tabBar() if isinstance(tabs, QTabWidget) else tabs
        i = which if isinstance(which, int) else next((k for k in range(bar.count()) if bar.tabText(k).replace('&', '').startswith(which)), -1)
        if i < 0:
            raise LessonError(f'záložka „{which}“ tu není')
        yield self.click((bar, bar.tabRect(i)), do=lambda: bar.setCurrentIndex(i), wait=wait)

    def slide(self, slider, value, seconds=1.1, wait=.3):
        """Potáhne jezdec na hodnotu; program dostává průběžné hodnoty jako při skutečném tažení."""
        a, lo, span = slider.value(), slider.minimum(), max(1, slider.maximum() - slider.minimum())
        flat = slider.orientation() == Qt.Orientation.Horizontal
        r = self.where(slider)

        def spot(v):
            k = (v - lo) / span
            return QPointF(r.x() + 7 + (r.width() - 14) * k, r.center().y()) if flat else \
                QPointF(r.center().x(), r.bottom() - 7 - (r.height() - 14) * k)
        self.target_ = None
        yield self.go(spot(a))
        self.companion = 'click'
        slider.setSliderDown(True)

        def move(k):
            v = round(a + (value - a) * smooth(k))
            slider.setValue(v)
            self.move_to(spot(a + (value - a) * smooth(k)))
        yield Anim(seconds, move, 8)
        slider.setSliderDown(False)
        self.companion = ''
        self.update(self.spot())
        yield wait

    def spin(self, box: QAbstractSpinBox, value, wait=.35):
        """Přepíše číslo v políčku s šipkami."""
        yield self.type(box, str(value).replace('.', box.locale().decimalPoint()), wait=.1)
        box.interpretText()
        yield wait

    @staticmethod
    def row(view: QAbstractItemView, what, column=0):
        """Řádek seznamu, tabulky nebo stromu jako cíl: číslo, text (začátek) nebo index modelu."""
        model = view.model()
        index = what
        if isinstance(what, int):
            index = model.index(what, column)
        elif isinstance(what, str):
            role = Qt.ItemDataRole.DisplayRole
            hits = model.match(model.index(0, column), role, what, 1, Qt.MatchFlag.MatchStartsWith | Qt.MatchFlag.MatchRecursive)
            if not hits:
                raise LessonError(f'v seznamu není „{what}“')
            index = hits[0]
        view.scrollTo(index)
        return view.viewport(), view.visualRect(index)

    # ---------- tažení ----------
    def drag(self, a, b, seconds=1.0, button=LEFT, mods=PLAIN, wait=.35, via=()):
        """Tažení skutečnou myší z cíle do cíle (`via` = body mezi tím)."""
        start = QPointF(self.where(a).center())
        pts = [start] + [QPointF(self.where(v).center()) for v in (*via, b)]
        self.target_ = None
        yield self.go(start)
        w = self.widget_at(start.toPoint())
        self.companion = 'click'
        self.launch(self.mouse, w, QEvent.Type.MouseButtonPress, start, button, mods)
        yield IDLE
        yield .15
        last = [0.0]

        def move(k):
            while last[0] < k:              # i při přeskoku a na pomalém stroji projde myš celou dráhu
                last[0] = min(k, last[0] + .04)
                q = smooth(last[0]) * (len(pts) - 1)
                i = min(int(q), len(pts) - 2)
                p = pts[i] + (pts[i + 1] - pts[i]) * (q - i)
                self.move_to(p)
                self.mouse(w, QEvent.Type.MouseMove, p, button, mods)
        yield Anim(seconds, move, 1)
        yield .12
        self.companion = ''
        self.launch(self.mouse, w, QEvent.Type.MouseButtonRelease, pts[-1], button, mods)
        yield IDLE
        self.update()
        yield wait

    def carry(self, a, b, picture, do, seconds=1.1, wait=.45):
        """Přetažení, které obstarává systém (soubory, strany): ukazatel nese obrázek a po puštění se provede `do`."""
        yield self.point(a)
        self.target_ = None
        px = picture if isinstance(picture, QPixmap) else self.label_picture(str(picture))
        self.ghost, self.companion = (px, QPoint(14, 10)), 'click'
        yield .2
        r = self.where(b)
        yield self.go(QPointF(r.center()), seconds)
        self.target_ = r.adjusted(-3, -3, 3, 3)
        self.update()
        yield .35
        self.ghost, self.companion, self.target_ = None, '', None
        self.launch(do)
        yield IDLE
        self.update()
        yield wait

    def label_picture(self, text):
        fm = self.fontMetrics()
        w, h, dpr = fm.horizontalAdvance(text) + 22, fm.height() + 12, self.devicePixelRatioF()
        px = QPixmap(math.ceil(w * dpr), math.ceil(h * dpr))
        px.setDevicePixelRatio(dpr)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(Qt.GlobalColor.white)
        p.drawRoundedRect(QRect(0, 0, w - 1, h - 1), 5, 5)
        p.drawText(QRect(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, text)
        p.end()
        return px

    def wheel(self, target, steps, mods=PLAIN, pace=.16, wait=.35):
        """Kolečko nad cílem: kladné kroky od sebe (nahoru, přiblížit)."""
        yield self.point(target, mark=False)
        self.companion = 'wheel'
        self.update(self.spot())
        for _ in range(abs(steps)):
            at = self.pos_.toPoint()
            w = self.widget_at(at)
            p = QPointF(w.mapFrom(self.win, at))
            ev = QWheelEvent(p, QPointF(w.mapToGlobal(p.toPoint())), QPoint(), QPoint(0, 120 if steps > 0 else -120), NONE, mods,
                             Qt.ScrollPhase.NoScrollPhase, False)
            self.launch(QApplication.sendEvent, w, ev)
            yield IDLE
            yield pace
        self.companion = ''
        self.update(self.spot())
        yield wait

    # ---------- zvýraznění a kulisy ----------
    def shut(self, wait=.4):
        """Křížek v titulku okna, které je navrchu."""
        box = self.boxes[-1]
        yield self.click(box.cross(), do=box.widget.close, wait=wait)

    def frame(self, target, label='', color=None, wait=.3):
        """Rámeček s popiskem, který zůstane do `unframe()`."""
        self.frames.append((self.where(target), color or ACCENT, label))
        self.update()
        yield wait

    def unframe(self):
        self.frames = []
        self.update()

    def prop(self, widget, part=None, at='center', title='', wait=.9):
        """Kulisa (mail, složka, web) jako okno v jevišti."""
        self.put(widget, title, part, at)
        yield wait

    def unprop(self, wait=.3):
        if self.boxes and not isinstance(self.boxes[-1].widget, QDialog):
            self.take(self.boxes[-1])
        yield wait

    def show_window(self, make, part=None, at='center', wait=.7):
        """Okno, které program otevírá bez čekání (vlastní okno modulu): vloží se do jeviště."""
        made = []
        self.launch(lambda: made.append(make()))
        yield IDLE
        if made and isinstance(made[0], QWidget) and all(b.widget is not made[0] for b in self.boxes):
            self.put(made[0], '', part, at)
        yield wait

    def until(self, cond, limit=15, estimate=.5, what='program to nestihl'):
        yield Until(cond, limit, estimate, what)

    def need(self, ok, what):
        """Díl předvádí skutečný výsledek; když se nepovedl, nemá smysl pokračovat a říkat, že ano."""
        if not ok:
            raise LessonError(what)

    # ---------- cvičný výběr souboru ----------
    def pick_file(self, *names, ok=True):
        """Ve cvičném výběru klikne na soubory a potvrdí."""
        d = self.dlg
        for k, name in enumerate(names):
            it = next((d.list.item(i) for i in range(d.list.count()) if d.list.item(i).text() == name), None)
            if it is None:
                raise LessonError(f've výběru není „{name}“')
            d.list.scrollToItem(it)
            mods = Qt.KeyboardModifier.ControlModifier if k else PLAIN
            yield self.click((d.list.viewport(), d.list.visualItemRect(it)), spot=(.12, .5), mods=mods, wait=.15)
        if ok:
            yield self.click(d.ok)

    def save_as(self, name=None):
        """Ve cvičném „Uložit jako“ případně přepíše jméno a uloží."""
        d = self.dlg
        if name:
            yield self.type(d.name, name)
        yield self.click(d.ok)
