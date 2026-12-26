"""Jeviště tutoriálu: průhledná vrstva nad oknem programu s ukazatelem, zvýrazněním, obrázky nabídek a štítky kláves.

Tady je, co je vidět a kde co leží. Co smí scénář dílu (`say`, `click`, `menu`, `type`…), je v `acts.py`, čas a ovládání
v `player.py`. Program se chová normálně: ukazatel jede na skutečné prvky a akce spouští program sám.
Společné jádro tutoriálů (viz pict.py).
"""
import math
import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QScrollArea, QToolBar, QWidget

from . import pict
from .acts import Acts, LessonError
from .boxes import Box
from .gestures import Gestures

ARROW = [(0, 0), (0, 17), (4.2, 13.2), (7.2, 19.8), (10, 18.6), (7.2, 12.2), (12.6, 12.2)]      # jako v Paint-Boyi
SCALE = 1.35


class Picture:
    """Obrázek otevřené nabídky nebo seznamu; `hot` je řádek pod ukazatelem (souřadnice okna)."""

    def __init__(self, px, at, color):
        self.px, self.at, self.hot, self.color = px, at, None, QColor(color)

    def rect(self):
        s = self.px.deviceIndependentSize()
        return QRect(self.at, s.toSize())


class Stage(Acts, Gestures, QWidget):
    def __init__(self, win, bar, host):
        super().__init__(win)
        self.win, self.bar, self.host = win, bar, host
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.player = None
        self.boxes = []                 # vložená okna, poslední je navrchu
        self.popup = None               # místní nabídka, kterou program čeká vybrat
        self.calls = self.blocked = self.closing = 0
        self.takeover = None                    # vkládání oken programu do jeviště, doplní `Theatre`
        self.menus = 0                  # kolik místních nabídek už program otevřel
        self.error = None
        self.passing = 0                # > 0: klávesy posílá scénář, ne divák
        self.pos_ = QPointF(win.width() / 2, win.height() / 2)
        self.clear()
        self.fade = QTimer(self, interval=40, timeout=self._fade)
        win.installEventFilter(self)
        self.lay_out()
        self.show()
        self.raise_()

    def clear(self):
        """Smaže všechno nakreslené (ne vložená okna)."""
        self.ring, self.ring_color = 0.0, pict.ACCENT
        self.target_ = None             # zvýrazněný cíl
        self.frames = []                # [(obdélník, barva, popisek)]
        self.pics = []                  # otevřené nabídky a seznamy
        self.ghost = None               # co ukazatel nese: (obrázek, posun)
        self.companion = ''             # malá myš u ukazatele: right, wheel, click
        self.cap = ('', 0.0)            # stisknutá klávesa a kdy
        self.curtain = ''               # opona při přeskoku kapitoly
        self.card = None                # úvodní karta dílu
        self.follow = None              # volá se s každou polohou ukazatele (lupa a jiné věci, které jinak čtou skutečnou myš)
        self.update()

    # ---------- rozložení ----------
    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QEvent.Type.Resize:
            self.lay_out()
        elif obj is self.win and ev.type() == QEvent.Type.ChildAdded:
            QTimer.singleShot(0, self.raise_)
        return False

    def lay_out(self):
        w, h = self.win.width(), self.bar.height() if self.bar is not None else 0
        self.setGeometry(self.win.rect())
        if self.bar is not None:
            self.bar.setGeometry(0, self.win.height() - h, w, h)
            self.bar.raise_()
        for b in self.boxes:
            b.fit()

    def area(self):
        """Plocha programu nad pruhem s titulkem."""
        low = self.bar.height() if self.bar is not None and not self.bar.isHidden() else 0
        return QRect(0, 0, self.win.width(), self.win.height() - low)

    # ---------- vložená okna ----------
    @property
    def dlg(self):
        """Okno programu, které je teď navrchu."""
        if not self.boxes:
            raise LessonError('není otevřené žádné okno')
        return self.boxes[-1].widget

    def put(self, widget, title='', part=None, at='center'):
        box = Box(self, widget, title, part, at)
        self.boxes.append(box)
        self.target_, self.pics = None, []
        self.raise_()
        self.update()
        return box

    def take(self, box):
        if box in self.boxes:
            self.boxes.remove(box)
            box.release()
            self.target_ = None
            self.update()

    def close_all(self):
        """Zavře všechno, co je otevřené: nabídku a vložená okna od posledního."""
        if self.popup is not None:
            self.popup.choose(None)
            self.popup = None
        for box in reversed(list(self.boxes)):
            w = box.widget
            if hasattr(w, 'reject') and not box.done:
                w.reject()
            if box in self.boxes and box.done and not self.blocked:
                self.take(box)
            elif box in self.boxes and not hasattr(w, 'reject'):
                self.take(box)

    # ---------- kde co je ----------
    def at(self, widget, point=QPoint(0, 0)):
        """Bod prvku v souřadnicích hlavního okna."""
        if widget is self.win:
            return QPoint(point)
        if self.win.isAncestorOf(widget):
            return widget.mapTo(self.win, point)
        return self.win.mapFromGlobal(widget.mapToGlobal(point))

    def where(self, target):
        """Obdélník cíle v okně. Cíl: prvek, akce, její id, bod, funkce, co zná `host.find`, nebo dvojice (cíl, část).

        Část je obdélník nebo bod uvnitř prvku, případně dvojice čísel 0 až 1 = místo v poměru k velikosti cíle."""
        if target is None:
            return self.area()
        if isinstance(target, str):
            found = self.host.find(target)
            if found is None:
                raise LessonError(f'nevím, co je „{target}“')
            return self.where(found)
        if isinstance(target, QRect):
            return target
        if isinstance(target, QRectF):
            return target.toRect()
        if isinstance(target, (QPoint, QPointF)):
            p = target.toPoint() if isinstance(target, QPointF) else target
            return QRect(p - QPoint(5, 5), p + QPoint(5, 5))
        if isinstance(target, QAction):
            r = self.button_of(target)
            if r is None:
                raise LessonError(f'akce „{target.text()}“ nemá tlačítko')
            return r
        if isinstance(target, tuple):
            widget, part = target
            if isinstance(part, tuple):
                r = self.where(widget)
                return self.where(QPointF(r.x() + r.width() * part[0], r.y() + r.height() * part[1]))
            widget = self.widget(widget)
            self._seen(widget)
            if isinstance(part, (QPoint, QPointF)):
                p = part.toPoint() if isinstance(part, QPointF) else part
                part = QRect(p - QPoint(5, 5), p + QPoint(5, 5))
            part = part.toRect() if isinstance(part, QRectF) else part
            return QRect(self.at(widget, part.topLeft()), part.size())
        if isinstance(target, QWidget):
            self._seen(target)
            return QRect(self.at(target), target.size())
        if callable(target):
            return self.where(target())
        raise LessonError(f'nevím, kde je {target!r}')

    def widget(self, target):
        """Prvek podle jména, které zná `host.find` (třeba „@filter“); prvek samotný vrátí beze změny."""
        found = self.host.find(target) if isinstance(target, str) else target
        if not isinstance(found, QWidget):
            raise LessonError(f'„{target}“ není prvek okna')
        return found

    def _seen(self, widget):
        """Cíl musí být vidět; co je odrolované, se doroluje."""
        if not widget.isVisible():
            raise LessonError(f'cíl není vidět: {type(widget).__name__} „{getattr(widget, "text", str)()}“')
        up = widget.parentWidget()
        while up is not None and up is not self.win:
            if isinstance(up, QScrollArea):
                up.ensureWidgetVisible(widget, 20, 20)
            up = up.parentWidget()

    def button_of(self, action):
        """Obdélník viditelného tlačítka akce v některém panelu nástrojů, nebo None."""
        for tb in self.win.findChildren(QToolBar):
            b = tb.widgetForAction(action) if tb.isVisible() else None
            if b is not None and b.isVisible() and tb.rect().contains(b.geometry().center()):
                return QRect(self.at(b), b.size())
        return self.host.button_of(action)

    def widget_at(self, point):
        """Skutečný prvek programu pod bodem (jeviště samo se nepočítá)."""
        t = Qt.WidgetAttribute.WA_TransparentForMouseEvents
        self.setAttribute(t, True)
        try:
            return self.win.childAt(point) or self.win
        finally:
            self.setAttribute(t, False)

    # ---------- obrázky nabídek a seznamů ----------
    def picture(self, widget, at, keep=None):
        """Přidá obrázek nabídky u bodu `at` tak, aby se vešla do okna; `keep` = řádek, který musí zůstat vidět."""
        widget.ensurePolished()
        size = widget.sizeHint()
        widget.resize(size)
        dpr = self.devicePixelRatioF()
        px = QPixmap(math.ceil(size.width() * dpr), math.ceil(size.height() * dpr))
        px.setDevicePixelRatio(dpr)
        px.fill(widget.palette().color(widget.backgroundRole()))
        widget.render(px)
        pal = widget.palette()
        return self.add_picture(px, at, pal.color(pal.ColorRole.Highlight), keep)

    def add_picture(self, px, at, color, keep=None):
        area, s = self.area(), px.deviceIndependentSize().toSize()
        x = max(0, min(at.x(), area.right() - s.width() - 2))
        y = at.y() if at.y() + s.height() <= area.bottom() else max(0, area.bottom() - s.height())
        if keep is not None and y + keep.bottom() > area.bottom() - 6:          # vyšší než okno: ukáže se část s řádkem
            y = area.bottom() - 6 - keep.bottom()
        pic = Picture(px, QPoint(x, y), color)
        self.pics.append(pic)
        self.update()
        return pic

    # ---------- kreslení ----------
    def spot(self):
        """Kam sahá ukazatel s kroužkem, myší a neseným obrázkem."""
        r = QRectF(self.pos_.x() - 42, self.pos_.y() - 42, 100, 100)
        if self.ghost:
            s = self.ghost[0].deviceIndependentSize()
            r = r.united(QRectF(self.pos_ + QPointF(self.ghost[1]), s))
        return r.toAlignedRect().adjusted(-2, -2, 2, 2)

    def move_to(self, p):
        old = self.spot()
        self.pos_ = QPointF(p)
        self.update(old.united(self.spot()))
        if self.follow is not None:
            self.follow(self.pos_)

    def show_cap(self, label):
        self.cap = (label, time.monotonic())
        self.fade.start()
        self.update()

    def _fade(self):
        if time.monotonic() - self.cap[1] > 1.1 / self.player.speed:
            self.cap = ('', 0.0)
            self.fade.stop()
        self.update(self._cap_rect().adjusted(-4, -4, 4, 4) if self.cap[0] else self.rect())

    def _cap_font(self):
        f = QFont(self.font())
        f.setPixelSize(26)
        f.setBold(True)
        return f

    def _cap_rect(self):
        w = QFontMetrics(self._cap_font()).horizontalAdvance(self.cap[0]) + 44
        area = self.area()
        return QRect((area.width() - w) // 2, area.height() - 74, w, 50)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if self.curtain:
            self._paint_curtain(p)
            return
        for r, color, label in self.frames:
            self._frame(p, QRectF(r), QColor(color), label)
        if self.target_ is not None:
            self._frame(p, QRectF(self.target_), pict.ACCENT, '')
        for pic in self.pics:
            r = pic.rect()
            p.fillRect(r.translated(4, 4), QColor(0, 0, 0, 60))
            p.drawPixmap(pic.at, pic.px)
            p.setPen(QPen(QColor(90, 90, 90), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)
            if pic.hot is not None:
                hot = QColor(pic.color)
                hot.setAlpha(70)
                p.fillRect(pic.hot, hot)
                p.setPen(QPen(pict.ACCENT, 2))
                p.drawRect(pic.hot.adjusted(1, 1, -1, -1))
        if self.card:
            self._paint_card(p)
            return
        self._pointer(p)
        if self.cap[0]:
            r = QRectF(self._cap_rect())
            p.setPen(QPen(pict.ACCENT, 3))
            p.setBrush(QColor(255, 255, 255, 240))
            p.drawRoundedRect(r, 9, 9)
            p.setPen(QColor(22, 33, 59))
            p.setFont(self._cap_font())
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.cap[0])
        p.end()

    def _frame(self, p, r, color, label):
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 90), 5))
        p.drawRoundedRect(r, 5, 5)
        p.setPen(QPen(color, 3))
        p.drawRoundedRect(r, 5, 5)
        if label:
            f = QFont(self.font())
            f.setBold(True)
            p.setFont(f)
            w = QFontMetrics(f).horizontalAdvance(label) + 14
            tag = QRectF(r.x(), r.y() - 22 if r.y() > 26 else r.bottom() + 4, w, 19)
            if r.height() > 90:         # velký rámeček má popisek uvnitř dole, nahoře by zakryl, co je nad ním
                tag.moveTopLeft(QPointF(r.x() + 6, r.bottom() - 26))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(tag, 4, 4)
            p.setPen(QColor('#ffffff') if color.lightness() < 150 else QColor(22, 33, 59))
            p.drawText(tag, Qt.AlignmentFlag.AlignCenter, label)

    def _pointer(self, p):
        if self.ghost:
            px, off = self.ghost
            p.setOpacity(.82)
            p.drawPixmap(self.pos_ + QPointF(off), px)
            p.setOpacity(1)
        if 0 < self.ring <= 1:
            r = 8 + self.ring * 20
            c = QColor(self.ring_color)
            c.setAlpha(int(255 * (1 - self.ring * .7)))
            p.setPen(QPen(c, 4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(self.pos_, r, r)
        if self.companion:
            r = QRectF(self.pos_.x() + 18, self.pos_.y() + 20, 32, 32)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(22, 33, 59, 225))
            p.drawRoundedRect(r, 7, 7)
            pict.draw(p, self.companion, r.x() + 4, r.y() + 4, 24)
        p.save()
        p.translate(self.pos_)
        p.scale(SCALE, SCALE)
        p.setPen(QPen(QColor('#000000'), 1.2))
        p.setBrush(QColor('#ffffff'))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ARROW]))
        p.restore()

    def _paint_curtain(self, p):
        area = self.area()
        p.fillRect(area, QColor(22, 33, 59))
        f = QFont(self.font())
        f.setPixelSize(22)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor('#ffffff'))
        p.drawText(area, Qt.AlignmentFlag.AlignCenter, self.curtain)

    def _paint_card(self, p):
        """Úvodní karta dílu: číslo, název a k čemu to je."""
        number, title, what, icon = self.card
        area = self.area()
        p.fillRect(area, QColor(12, 18, 34, 150))
        w, h = min(760, area.width() - 80), 190
        r = QRectF((area.width() - w) / 2, (area.height() - h) * .42, w, h)
        p.setPen(QPen(pict.ACCENT, 2))
        p.setBrush(QColor(22, 33, 59))
        p.drawRoundedRect(r, 12, 12)
        pict.draw(p, icon, r.x() + 34, r.y() + 52, 84)
        f = QFont(self.font())
        x, tw = r.x() + 150, w - 176
        f.setPixelSize(15)
        p.setFont(f)
        p.setPen(pict.MUTED)
        p.drawText(QRectF(x, r.y() + 26, tw, 22), Qt.AlignmentFlag.AlignVCenter, number)
        f.setPixelSize(27)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor('#ffffff'))
        box = QFontMetrics(f).boundingRect(QRect(0, 0, int(tw), 80), Qt.TextFlag.TextWordWrap, title)
        p.drawText(QRectF(x, r.y() + 50, tw, 80), Qt.TextFlag.TextWordWrap, title)
        f.setPixelSize(17)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(207, 216, 234))
        p.drawText(QRectF(x, r.y() + 58 + box.height(), tw, 70), Qt.TextFlag.TextWordWrap, what)
