"""Výběr dílu a karta po dílu: tmavá stránka přes celé okno tutoriálu. Společné jádro tutoriálů (viz pict.py)."""
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import pict
from .bar import BG, LINE, MUTED, TRACK, WHITE, fmt

BUTTON = ('QPushButton { background: %s; color: %s; border: none; border-radius: 5px; padding: 8px 16px; font-weight: bold; }'
          'QPushButton:hover { background: %s; } QPushButton:focus { border: 2px solid #ffffff; padding: 6px 14px; }')
MAIN, PLAIN = BUTTON % ('#ff8a3d', '#16213b', '#ffa262'), BUTTON % ('#34446a', '#ffffff', '#465a8a')


def plain_button(text, main=False):
    b = QPushButton(text)
    b.setStyleSheet(MAIN if main else PLAIN)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


class Chooser(QWidget):
    """Seznam dílů ve dvou sloupcích; Enter nebo klik přehraje."""
    chosen, closed = Signal(int), Signal()

    def __init__(self, win, host, lessons):
        super().__init__(win)
        self.host, self.lessons, self.now, self.rows = host, lessons, 0, []
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.close_ = plain_button('Zavřít')
        self.close_.setParent(self)
        self.close_.clicked.connect(self.closed)
        self.done = host.seen()
        self.setGeometry(win.rect())

    def _font(self, px, bold=False):
        f = QFont(self.font())
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    def resizeEvent(self, _ev):
        self.close_.adjustSize()
        self.close_.move(self.width() - self.close_.width() - 24, 22)
        half = -(-len(self.lessons) // 2)
        top, gap = 88, 5
        h = min(64, (self.height() - top - 18) // max(1, half) - gap)
        w = (self.width() - 48 - 14) // 2
        self.rows = [QRect(24 + (i // half) * (w + 14), top + (i % half) * (h + gap), w, h) for i in range(len(self.lessons))]

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.fillRect(self.rect(), BG)
        p.setPen(WHITE)
        p.setFont(self._font(24, True))
        p.drawText(QRect(24, 16, self.width() - 200, 34), Qt.AlignmentFlag.AlignVCenter, f'{self.host.TITLE} · {self.host.name}')
        p.setPen(MUTED)
        p.setFont(self._font(14))
        n = len(self.lessons)
        p.drawText(QRect(24, 50, self.width() - 200, 22), Qt.AlignmentFlag.AlignVCenter,
                   f'{n} dílů po dvou minutách. Přehrávají se nad cvičnými soubory, vlastních souborů ani nastavení se nedotknou.')
        for i, (one, r) in enumerate(zip(self.lessons, self.rows)):
            self._row(p, one, r, i == self.now)
        p.end()

    def _row(self, p, one, r, on):
        p.setPen(QPen(pict.ACCENT, 2) if on else QPen(LINE, 1))
        p.setBrush(QColor(44, 61, 102) if on else TRACK)
        p.drawRoundedRect(QRectF(r).adjusted(1, 1, -1, -1), 7, 7)
        size = min(30, r.height() - 14)
        p.setFont(self._font(15, True))
        p.setPen(MUTED)
        p.drawText(QRect(r.x() + 6, r.y(), 28, r.height()), Qt.AlignmentFlag.AlignCenter, str(one.number))
        pict.draw(p, one.icon, r.x() + 42, r.y() + (r.height() - size) / 2, size)
        x, right = r.x() + 86, r.right() - 64
        roomy = r.height() >= 42
        p.setPen(WHITE)
        title = self._font(15, True)
        p.setFont(title)
        fm = QFontMetrics(title)
        p.drawText(QRect(x, r.y() + (4 if roomy else 0), right - x, r.height() // 2 if roomy else r.height()),
                   Qt.AlignmentFlag.AlignVCenter, fm.elidedText(one.title, Qt.TextElideMode.ElideRight, right - x))
        if roomy:
            small = self._font(13)
            p.setFont(small)
            p.setPen(QColor(190, 201, 222))
            p.drawText(QRect(x, r.y() + r.height() // 2, right - x, r.height() // 2 - 3), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetrics(small).elidedText(one.what, Qt.TextElideMode.ElideRight, right - x))
        p.setFont(self._font(13))
        p.setPen(MUTED)
        box = QRect(r.right() - 62, r.y(), 52, r.height())
        if one.key in self.done:
            pict.draw(p, 'ok', box.right() - 20, r.y() + 5, 17)
            box.translate(0, r.height() // 5)
        p.drawText(box, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, fmt(one.seconds))

    def _hit(self, pos):
        return next((i for i, r in enumerate(self.rows) if r.contains(pos)), None)

    def mouseMoveEvent(self, ev):
        i = self._hit(ev.position().toPoint())
        self.setCursor(Qt.CursorShape.PointingHandCursor if i is not None else Qt.CursorShape.ArrowCursor)
        if i is not None and i != self.now:
            self.now = i
            self.update()

    def mousePressEvent(self, ev):
        i = self._hit(ev.position().toPoint())
        if i is not None and ev.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(i)

    def keyPressEvent(self, ev):
        k, n = ev.key(), len(self.lessons)
        half = -(-n // 2)
        step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_Right: half, Qt.Key.Key_Left: -half}.get(k)
        if step is not None:
            if 0 <= self.now + step < n:
                self.now += step
                self.update()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.chosen.emit(self.now)
        elif k == Qt.Key.Key_Escape:
            self.closed.emit()
        else:
            super().keyPressEvent(ev)


class EndCard(QFrame):
    """Po dílu: co si vyzkoušet a kam dál."""
    chosen = Signal(str)                # 'next', 'try', 'again', 'list', 'close'

    def __init__(self, win, lesson, following, trouble=''):
        super().__init__(win)
        self.setObjectName('endcard')
        self.setStyleSheet('QFrame#endcard { background: #16213b; border: 2px solid #ff8a3d; border-radius: 12px; } QLabel { color: #ffffff; }')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(12)
        for text, px, color, bold in ((f'Díl {lesson.number} · {"přerušeno" if trouble else "hotovo"}', 14, '#a0aec8', False),
                                      (lesson.title, 23, '#ffffff', True), (trouble or lesson.tryit, 16, '#cfd8ea', False)):
            lab = QLabel(text)
            lab.setWordWrap(True)
            f = QFont(self.font())
            f.setPixelSize(px)
            f.setBold(bold)
            lab.setFont(f)
            lab.setStyleSheet(f'color: {color}')
            lay.addWidget(lab)
        row = QHBoxLayout()
        row.setSpacing(8)
        buttons = ([('next', f'Další díl: {following.title}')] if following is not None else []) + [
            ('try', 'Vyzkoušet si to'), ('again', 'Přehrát znovu'), ('list', 'Seznam dílů'), ('close', 'Zavřít')]
        self.buttons = {}
        for key, text in buttons:
            b = plain_button(text, main=key == buttons[0][0])
            b.clicked.connect(lambda _=False, k=key: self.chosen.emit(k))
            self.buttons[key] = b
            if key == 'next':
                lay.addSpacing(4)
                lay.addWidget(b)
            else:
                row.addWidget(b)
        lay.addLayout(row)
        self.setFixedWidth(min(680, win.width() - 60))
        self.adjustSize()
        self.move(QPoint((win.width() - self.width()) // 2, max(20, (win.height() - self.height()) * 2 // 5)))

    def keyPressEvent(self, ev):
        k = ev.key()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            b = self.focusWidget()
            (b if isinstance(b, QPushButton) else next(iter(self.buttons.values()))).click()
        elif k == Qt.Key.Key_Escape:
            self.chosen.emit('list')
        else:
            super().keyPressEvent(ev)
