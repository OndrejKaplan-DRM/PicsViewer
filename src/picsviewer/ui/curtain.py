"""PŘED a PO přes sebe v jednom obrázku: levá část ukazuje PŘED, pravá PO a čára mezi nimi jde táhnout myší."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget


class Curtain(QWidget):
    def __init__(self):
        super().__init__()
        self.a, self.b, self.rim, self.cut, self.note = None, None, (0, 0, 0, 0), .5, ''
        self.setMinimumSize(200, 130)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setToolTip('Čáru mezi PŘED a PO jde táhnout myší.')

    def show_pair(self, a, b=None, rim=(0, 0, 0, 0), note=''):
        """`a`, `b` jsou QImage; `rim` = kolik bodů z `a` se v `b` ořízlo (vlevo, nahoře, vpravo, dole)."""
        self.a, self.b = (None if q is None else QPixmap.fromImage(q) for q in (a, b))
        self.rim, self.note = rim, note
        self.update()

    def _place(self):
        """Obdélník obrázku PŘED v okénku."""
        w, h = self.a.width(), self.a.height()
        k = min((self.width() - 4) / w, (self.height() - 4) / h)
        return QRectF((self.width() - w * k) / 2, (self.height() - h * k) / 2, w * k, h * k), k

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(58, 58, 62))
        if self.a is None:
            p.setPen(QColor(200, 200, 200))
            p.drawText(self.rect().adjusted(12, 8, -12, -8), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), self.note)
            return
        p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        r, k = self._place()
        p.drawPixmap(r, self.a, QRectF(self.a.rect()))
        x = r.left() + self.cut * r.width()
        if self.b is not None:
            p.save()
            p.setClipRect(QRectF(x, r.top(), r.right() - x, r.height()))
            if any(self.rim):                                    # oříznutý okraj papíru
                p.fillRect(r, QColor(58, 58, 62))
                p.fillRect(r, QBrush(QColor(150, 150, 155), Qt.BrushStyle.BDiagPattern))
            a, b, c, d = (v * k for v in self.rim)
            p.drawPixmap(r.adjusted(a, b, -c, -d), self.b, QRectF(self.b.rect()))
            p.restore()
            for color, wide in ((QColor(20, 20, 20), 3.6), (QColor(255, 255, 255), 1.6)):
                p.setPen(QPen(color, wide))
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(QPen(QColor(20, 20, 20), 1.2))
            p.setBrush(QColor(255, 255, 255))
            p.drawEllipse(QPointF(x, r.center().y()), 7, 7)
        self._mark(p, r, 'PŘED', left=True)
        if self.b is not None:
            self._mark(p, r, 'PO', left=False)

    def _mark(self, p, r, text, left):
        w = p.fontMetrics().horizontalAdvance(text) + 10
        box = QRectF(r.left() + 5 if left else r.right() - w - 5, r.bottom() - 23, w, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 20, 20, 170))
        p.drawRoundedRect(box, 4, 4)
        p.setPen(QColor(255, 255, 255))
        p.drawText(box, int(Qt.AlignmentFlag.AlignCenter), text)

    def slide_to(self, cut):
        """Čára na díl šířky obrázku: 0 = všechno PO, 1 = všechno PŘED."""
        self.cut = max(0.0, min(1.0, cut))
        self.update()

    def _slide(self, ev):
        r = self._place()[0]
        self.slide_to((ev.position().x() - r.left()) / max(1.0, r.width()))

    def mousePressEvent(self, ev):
        if self.b is not None and ev.button() == Qt.MouseButton.LeftButton:
            self._slide(ev)

    def mouseMoveEvent(self, ev):
        self.setCursor(Qt.CursorShape.SplitHCursor if self.b is not None else Qt.CursorShape.ArrowCursor)
        if self.b is not None and ev.buttons() & Qt.MouseButton.LeftButton:
            self._slide(ev)
