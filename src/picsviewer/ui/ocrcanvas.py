"""Plátno okna Čtení textu: obraz strany a barevné rámečky – při čtení živý průběh, po dočtení slova podle jistoty.

Barvy: šedá čeká / rukopis, červená se právě čte (a vybrané slovo), oranžová bliká = čte se znovu, zelená jisté,
žlutá sporné, fialová schválené uživatelem, modrá linky a buňky tabulek.
"""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QScrollArea, QWidget

from . import ocrjob

ZELENA, ZLUTA, SEDA = QColor(40, 160, 60), QColor(240, 180, 0), QColor(130, 130, 130)
CERVENA, ORANZ, FIALA, MODRA = QColor(215, 25, 25), QColor(240, 120, 0), QColor(140, 60, 200), QColor(40, 110, 220)


def qimage(pil):
    pil = pil if pil.mode == 'RGB' else pil.convert('RGB')
    data = pil.tobytes()
    return QImage(data, pil.width, pil.height, 3 * pil.width, QImage.Format.Format_RGB888).copy()


class OcrCanvas(QWidget):
    picked = Signal(str)             # klíč slova, na které se kliklo

    def __init__(self):
        super().__init__()
        self.img = None
        self.k = 1.0                 # jednotky rámečků → obrazové body
        self.zoom = 1.0
        self.job = None
        self.live = True
        self.words = []              # (klíč, box, barva, výrazné?) při kontrole
        self.current = None          # box vybraného slova
        self._pm = None
        self._heat = ('', None)
        self._drag = None
        self.setMouseTracking(True)

    # ---------- obraz a měřítko ----------
    def set_image(self, qimg, k=1.0):
        self.img, self.k, self._pm = qimg, k, None
        self._apply()

    def _apply(self):
        if self.img is not None:
            self.setFixedSize(max(1, round(self.img.width() * self.zoom)), max(1, round(self.img.height() * self.zoom)))
        self.update()

    def set_zoom(self, z):
        z = max(0.03, min(6.0, z))
        if abs(z - self.zoom) > 1e-6:
            self.zoom, self._pm = z, None
        self._apply()

    def rect_of(self, b, grow=0.0):
        s = self.k * self.zoom
        return QRectF(b[0] * s, b[1] * s, (b[2] - b[0]) * s, (b[3] - b[1]) * s).adjusted(-grow, -grow, grow, grow)

    # ---------- kreslení ----------
    def paintEvent(self, ev):
        p = QPainter(self)
        if self.img is None:
            p.fillRect(self.rect(), QColor(128, 128, 128))
            return
        if self._pm is None:
            dpr = self.devicePixelRatioF()
            pm = QPixmap.fromImage(self.img.scaled(round(self.width() * dpr), round(self.height() * dpr),
                                                   Qt.AspectRatioMode.IgnoreAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
            pm.setDevicePixelRatio(dpr)
            self._pm = pm
        clip = ev.rect()
        dpr = self._pm.devicePixelRatio()
        p.drawPixmap(QRectF(clip), self._pm, QRectF(clip.x() * dpr, clip.y() * dpr, clip.width() * dpr, clip.height() * dpr))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.live and self.job is not None:
            self._paint_live(p)
        else:
            self._paint_words(p)

    def _frame(self, p, b, color, width=1.0, fill=0, grow=1.0):
        r = self.rect_of(b, grow)
        if fill:
            c = QColor(color)
            c.setAlpha(fill)
            p.fillRect(r, c)
        if width:
            p.setPen(QPen(color, width))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)

    def _paint_live(self, p):
        j = self.job
        if j.heat:
            if self._heat[0] != j.heat:
                self._heat = (j.heat, QImage(j.heat))
            if self._heat[1] is not None and not self._heat[1].isNull():
                p.setOpacity(0.35)
                p.drawImage(QRectF(self.rect()), self._heat[1])
                p.setOpacity(1.0)
        if j.sheet:
            s = self.k * self.zoom
            p.setPen(QPen(CERVENA, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(QPolygonF([QPointF(x * s, y * s) for x, y in j.sheet]))
        for r in j.rules:
            self._frame(p, r, MODRA, 0, 110, 0)
        for c in j.cells:
            self._frame(p, c, MODRA, 0.8)
        for m in j.marks:
            self._frame(p, m, FIALA, 2, 30)
        blink = int(time.monotonic() * 5) % 2
        for i, b in enumerate(j.lines):
            st = j.lstate[i]
            if st == ocrjob.HOTOVO:
                for box, unsure in j.lwords.get(i, ()):
                    self._frame(p, box, ZLUTA if unsure else ZELENA, 1.6 if unsure else 0, 90 if unsure else 50)
            elif st == ocrjob.ZNOVU:
                self._frame(p, b, ORANZ, 2.5 if blink else 1, 70 if blink else 20)
            elif st == ocrjob.CTENO:
                self._frame(p, b, ZELENA, 1, 22)
            else:
                self._frame(p, b, SEDA, 1)
        if 0 <= j.now < len(j.lines):
            self._frame(p, j.lines[j.now], CERVENA, 2.5, 0, 3)
            r = self.rect_of(j.lines[j.now], 3)
            y, x, a = r.center().y(), r.left() - 4, 9
            p.setBrush(CERVENA)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - a * 1.4, y - a * 0.7), QPointF(x - a * 1.4, y + a * 0.7)]))

    def _paint_words(self, p):
        for _key, box, color, strong in self.words:
            self._frame(p, box, color, 1.6 if strong else 0, 80 if strong else 38)
        if self.current is not None:
            self._frame(p, self.current, CERVENA, 3, 0, 4)

    # ---------- myš ----------
    def _hit(self, pos):
        best = None
        for key, box, _c, _s in self.words:
            r = self.rect_of(box, 2)
            if r.contains(pos) and (best is None or r.width() * r.height() < best[1]):
                best = (key, r.width() * r.height())
        return best[0] if best else ''

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._drag = (ev.globalPosition(), False)

    def mouseMoveEvent(self, ev):
        area = self.parent().parent() if self.parent() else None
        if self._drag and isinstance(area, QScrollArea):
            d = ev.globalPosition() - self._drag[0]
            if self._drag[1] or d.manhattanLength() > 5:
                area.horizontalScrollBar().setValue(area.horizontalScrollBar().value() - round(d.x()))
                area.verticalScrollBar().setValue(area.verticalScrollBar().value() - round(d.y()))
                self._drag = (ev.globalPosition(), True)
        elif not self.live:
            hit = self._hit(ev.position())
            self.setCursor(Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.OpenHandCursor)

    def mouseReleaseEvent(self, ev):
        moved = self._drag and self._drag[1]
        self._drag = None
        if not moved and not self.live:
            key = self._hit(ev.position())
            if key:
                self.picked.emit(key)


class OcrScroll(QScrollArea):
    """Plocha s plátnem: Ctrl + kolečko mění měřítko kolem kurzoru, `follow` drží čtený řádek na očích."""

    def __init__(self, canvas):
        super().__init__()
        self.canvas = canvas
        self.setWidget(canvas)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet('QScrollArea { background: #808080 }')
        self._manual = 0.0

    def fit(self):
        if self.canvas.img is not None and self.canvas.img.width():
            self.canvas.set_zoom((self.viewport().width() - 4) / self.canvas.img.width())

    def zoom_by(self, f, pos=None):
        c = self.canvas
        if c.img is None:
            return
        at = c.mapFrom(self.viewport(), pos) if pos is not None else c.mapFrom(self.viewport(), self.viewport().rect().center())
        before = c.zoom
        c.set_zoom(c.zoom * f)
        k = c.zoom / before
        self._manual = time.monotonic()
        self.horizontalScrollBar().setValue(round(self.horizontalScrollBar().value() + at.x() * (k - 1)))
        self.verticalScrollBar().setValue(round(self.verticalScrollBar().value() + at.y() * (k - 1)))

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_by(1.2 if ev.angleDelta().y() > 0 else 1 / 1.2, ev.position().toPoint())
            ev.accept()
            return
        self._manual = time.monotonic()
        super().wheelEvent(ev)

    def follow(self, box, force=False):
        if box is None or (not force and time.monotonic() - self._manual < 4):
            return
        c = self.canvas.rect_of(box).center()
        self.ensureVisible(round(c.x()), round(c.y()), min(260, self.viewport().width() // 3), self.viewport().height() // 3)
