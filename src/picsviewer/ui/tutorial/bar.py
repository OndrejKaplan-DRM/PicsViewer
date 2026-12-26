"""Pruh s titulkem dole v okně: kapitola, piktogramy, psaný text, štítek klávesy, čas, postup a ovládání.

Vzhled i tempo psaní jsou stejné jako v průvodci Paint-Boye. Společné jádro tutoriálů (viz pict.py).
"""
import time

from PySide6.QtCore import QEvent, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

from . import pict

BG, LINE, TRACK = QColor(22, 33, 59), QColor(52, 68, 104), QColor(37, 52, 87)
ACCENT, MUTED, WHITE = pict.ACCENT, pict.MUTED, QColor('#ffffff')
HIGH, LOW = 98, 84                      # výška pruhu; nižší platí v malém okně
LEFT, RIGHT = 204, 214
CHAR_MS = 22                            # krok psaní (Sluneční soustava 200): ceil(délka / 45) znaků za krok
TIPS = {'prev': 'Předchozí kapitola (←)', 'pause': 'Pauza (mezerník)', 'next': 'Další kapitola (→)', 'close': 'Konec (Esc)'}


def fmt(seconds):
    s = max(0, round(seconds))
    return f'{s // 60}:{s % 60:02d}'


class Bar(QWidget):
    pressed = Signal(str)               # 'prev', 'pause', 'next', 'close'

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.head = self.chapter = self.text = self.key = self.hint = ''
        self.icons, self.ticks, self.zones = (), (), {}
        self.now, self.total, self.paused, self.hot = 0.0, 1.0, False, None
        self.controls, self.free = True, False          # free = okno patří divákovi, místo přehrávání tlačítka
        self._typed, self._t0, self._key0 = 0, 0.0, 0.0
        base = QApplication.font()
        family, pt = base.family(), 9.0
        self.big, self.small, self.bold = QFont(family), QFont(family), QFont(family)
        self.big.setPointSizeF(pt * 1.5)
        self.big.setBold(True)
        self.small.setPointSizeF(pt)
        self.bold.setPointSizeF(pt * 1.14)
        self.bold.setBold(True)
        self._timer = QTimer(self, interval=CHAR_MS, timeout=self._tick)

    # ---------- co se ukazuje ----------
    def say(self, text, icons=(), instant=False):
        self.text, self.icons, self.key = text, tuple(icons), ''
        self._typed, self._t0 = (len(text) if instant else 0), time.monotonic()
        if not instant:
            self._timer.start()
        self.update()

    def show_key(self, label):
        self.key, self._key0 = label, time.monotonic()
        self._timer.start()
        self.update()

    def clock(self, now, total, paused=False):
        old = (fmt(self.now), self.paused, int(self.now * 4))
        self.now, self.total, self.paused = now, max(.001, total), paused
        if old != (fmt(now), paused, int(now * 4)):
            self.update()

    def _tick(self):
        now = time.monotonic()
        step = max(1, -(-len(self.text) // 45))
        self._typed = max(self._typed, min(len(self.text), int((now - self._t0) * 1000 / CHAR_MS + 1) * step))
        if self._typed >= len(self.text) and now - self._key0 > .3:
            self._timer.stop()
        self.update()

    def fits(self, text, width=None):
        """Vejde se titulek do dvou řádků? Zkouška to hlídá pro nejužší okno."""
        w = (width or self.width()) - LEFT - RIGHT - 34
        r = QFontMetrics(self.big).boundingRect(QRect(0, 0, w, 999), Qt.TextFlag.TextWordWrap, text)
        return r.height() <= QFontMetrics(self.big).lineSpacing() * 2 + 2

    # ---------- myš ----------
    def mouseMoveEvent(self, ev):
        hot = next((k for k, r in self.zones.items() if r.contains(ev.position().toPoint())), None)
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.CursorShape.PointingHandCursor if hot else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, _ev):
        self.hot = None
        self.update()

    def mousePressEvent(self, ev):
        self.mouseMoveEvent(ev)
        if self.hot or not self.free:
            self.pressed.emit(self.hot or 'pause')

    def event(self, ev):
        if ev.type() == QEvent.Type.ToolTip:
            hit = next((k for k, r in self.zones.items() if r.contains(ev.pos())), None)
            QToolTip.showText(ev.globalPos(), TIPS.get(hit, ''), self)
            return True
        return super().event(ev)

    # ---------- kreslení ----------
    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), BG)
        wrap = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop
        p.setPen(MUTED)
        p.setFont(self.small)
        p.drawText(QRect(14, 10, LEFT - 22, 17), Qt.AlignmentFlag.AlignVCenter, self.head)
        p.setPen(WHITE)
        p.setFont(self.bold)
        p.drawText(QRect(14, 30, LEFT - 24, h - 40), wrap, self.chapter)
        right = w - RIGHT if self.controls else w
        p.setPen(QPen(LINE, 1))
        p.drawLine(LEFT, 12, LEFT, h - 16)
        if self.controls:
            p.drawLine(right, 12, right, h - 16)
        self._caption(p, right, h)
        if self.free:
            self._words(p, right, h)
            p.end()
            return
        if self.controls:
            self._controls(p, right, h)
        p.fillRect(0, h - 5, w, 5, TRACK)
        p.fillRect(QRectF(0, h - 5, w * min(1, self.now / self.total), 5), ACCENT)
        for t in self.ticks:
            p.fillRect(QRectF(w * min(1, t / self.total) - 1, h - 5, 2, 5), BG)
        p.end()

    def _caption(self, p, right, h):
        x, y, size = LEFT + 16, (10 if h >= HIGH else 6), 24
        p.setFont(self.bold)
        fm = QFontMetrics(self.bold)
        for item in self.icons:
            name, _, note = item.partition('|')
            if pict.draw(p, name, x, y, size):
                x += size + 5
            else:                       # „→“, „+“ nebo jiný krátký text mezi ikonami
                p.setPen(MUTED)
                p.drawText(QRect(x, y, 400, size), Qt.AlignmentFlag.AlignVCenter, name)
                x += fm.horizontalAdvance(name) + 6
            if note:
                p.setPen(WHITE)
                p.drawText(QRect(x, y, 400, size), Qt.AlignmentFlag.AlignVCenter, note)
                x += fm.horizontalAdvance(note) + 10
        if self.key:
            pop = 1 + .18 * max(0.0, 1 - (time.monotonic() - self._key0) / .22)
            kw, kh = (fm.horizontalAdvance(self.key) + 20) * pop, 26 * pop
            r = QRectF(x + (12 if self.icons else 0), y + (size - kh) / 2, kw, kh)
            p.setPen(QPen(ACCENT, 2))
            p.setBrush(QColor('#f5f5f5'))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(BG)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.key)
        p.setPen(WHITE)
        p.setFont(self.big)
        top = (42 if h >= HIGH else 33) if self.icons or self.key else 22
        p.drawText(QRect(LEFT + 16, top, right - LEFT - 34, h - top - 6), Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignTop,
                   self.text[:self._typed])

    def _controls(self, p, right, h):
        p.setFont(self.bold)
        p.setPen(ACCENT if self.paused else WHITE)
        time_ = 'Pauza' if self.paused else f'{fmt(self.now)} / {fmt(self.total)}'
        p.drawText(QRect(right + 14, 8, RIGHT - 20, 20), Qt.AlignmentFlag.AlignVCenter, time_)
        self.zones, x = {}, right + 10
        for name in ('prev', 'pause', 'next', 'close'):
            r = QRect(x, 31, 44, 28)
            self.zones[name] = r
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(70, 90, 138) if self.hot == name else TRACK)
            p.drawRoundedRect(r, 5, 5)
            self._sign(p, name, r)
            x += 49
        p.setFont(self.small)
        p.setPen(MUTED)
        p.drawText(QRect(right + 12, h - 32, RIGHT - 14, 18), Qt.AlignmentFlag.AlignVCenter, self.hint)

    def _words(self, p, right, h):
        """Tlačítka při zkoušení: přehrát znovu, seznam, zavřít."""
        self.zones, step = {}, (h - 14) // 3
        p.setFont(self.bold)
        for i, (name, text) in enumerate((('again', 'Přehrát díl znovu'), ('list', 'Seznam dílů'), ('close', 'Zavřít okno'))):
            r = QRect(right + 10, 7 + i * step, RIGHT - 22, step - 4)
            self.zones[name] = r
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(70, 90, 138) if self.hot == name else TRACK)
            p.drawRoundedRect(r, 5, 5)
            p.setPen(WHITE)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def _sign(self, p, name, r):
        c = r.center()
        x, y = c.x() + .5, c.y() + .5
        p.setBrush(WHITE)
        tri = lambda d: [(x - 4 * d, y - 6), (x + 5 * d, y), (x - 4 * d, y + 6)]      # noqa: E731
        if name == 'close':
            p.setPen(QPen(WHITE, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(int(x - 5), int(y - 5), int(x + 5), int(y + 5))
            p.drawLine(int(x + 5), int(y - 5), int(x - 5), int(y + 5))
        elif name == 'pause' and not self.paused:
            p.drawRect(QRectF(x - 5, y - 6, 3.4, 12))
            p.drawRect(QRectF(x + 1.6, y - 6, 3.4, 12))
        else:
            d = -1 if name == 'prev' else 1
            p.drawPolygon(pict._polygon([v for q in tri(d) for v in q]))
            if name != 'pause':
                p.drawRect(QRectF(x + (6 if d > 0 else -8), y - 6, 2, 12))
