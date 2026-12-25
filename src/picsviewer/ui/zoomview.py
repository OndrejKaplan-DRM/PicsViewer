"""Plátno s obrázkem na pozadí, které jde přiblížit kolečkem a posouvat (prostřední tlačítko nebo mezerník).

Společný základ okna Výkres (`vekcanvas`) a okna Staré fotky (`oldphotoview`). Souřadnice obsahu mají jednotky, jaké vrací
`page_size`; na obrazovku je převádí `to_view`, zpátky `to_doc`.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget

STEP = 1.3                                   # tlačítka + a −: o kolik se pohled zvětší
SPACE = 'mezernik'                           # drží se mezerník, další tažení levým tlačítkem posouvá pohled


class ZoomView(QWidget):
    def __init__(self):
        super().__init__()
        self.bg, self._mips = None, []
        self.zoom, self.off, self.rev = 1.0, QPointF(0, 0), 0
        self._pan, self._pos, self._fitted = None, QPointF(), False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320, 240)

    def page_size(self):
        """Šířka a výška obsahu v jeho jednotkách."""
        raise NotImplementedError

    def set_background(self, img):
        """Předloha (QImage) i s menšími kopiemi, aby zmenšený pohled nezrnil a kreslil se rychle."""
        self.bg, self._mips = img, []
        while img is not None and not img.isNull():
            self._mips.append(QPixmap.fromImage(img))
            if max(img.width(), img.height()) < 900:
                break
            img = img.scaled(max(1, img.width() // 2), max(1, img.height() // 2), Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        self.rev += 1
        self.update()

    # ---------- pohled ----------
    def to_doc(self, p):
        return (p.x() - self.off.x()) / self.zoom, (p.y() - self.off.y()) / self.zoom

    def to_view(self, x, y):
        return QPointF(x * self.zoom + self.off.x(), y * self.zoom + self.off.y())

    def fit(self, box=None, margin=24):
        """Celý obsah (nebo `box`) do okna."""
        x0, y0, x1, y1 = box or (0, 0, *self.page_size())
        w, h = max(x1 - x0, 1), max(y1 - y0, 1)
        z = min((self.width() - 2 * margin) / w, (self.height() - 2 * margin) / h)
        self.zoom = max(.02, min(z, 40 if box is None else 8))
        self.off = QPointF(self.width() / 2 - (x0 + x1) / 2 * self.zoom, self.height() / 2 - (y0 + y1) / 2 * self.zoom)
        self._fitted = True
        self.update()

    def zoom_by(self, k, at=None):
        at = at if at is not None else QPointF(self.width() / 2, self.height() / 2)
        x, y = self.to_doc(at)
        self.zoom = max(.02, min(64.0, self.zoom * k))
        self.off = QPointF(at.x() - x * self.zoom, at.y() - y * self.zoom)
        self.update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if not self._fitted and self.isVisible():
            self.fit()
            self._fitted = False                                  # první zobrazení mění velikost několikrát

    def wheelEvent(self, ev):
        n = ev.angleDelta().y() or ev.angleDelta().x()
        self.zoom_by(1.0015 ** n, ev.position())

    # ---------- posouvání pohledu: vrací True, když si událost vzalo ----------
    def pan_press(self, ev):
        b = ev.button()
        if b != Qt.MouseButton.MiddleButton and not (b == Qt.MouseButton.LeftButton and self._pan == SPACE):
            return False
        self._pan = ev.position() - self.off
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        return True

    def pan_move(self, ev):
        if not isinstance(self._pan, QPointF):
            return False
        self.off = ev.position() - self._pan
        self.update()
        return True

    def pan_release(self, cursor):
        if not isinstance(self._pan, QPointF):
            return False
        self._pan = None
        self.setCursor(cursor)
        return True

    def pan_key(self, ev, cursor=None):
        """Mezerník stisknutý (`cursor` None), nebo puštěný (`cursor` = na co se ukazatel vrátí)."""
        if ev.key() != Qt.Key.Key_Space or ev.isAutoRepeat():
            return False
        if cursor is None:
            self._pan = SPACE
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        elif self._pan == SPACE:
            self._pan = None
            self.setCursor(cursor)
        return True

    # ---------- kreslení ----------
    def paint_background(self, p, page, dpr):
        """Předloha do obdélníku `page` (malíř je v souřadnicích obsahu), z kopie nejbližší skutečné velikosti."""
        if not self._mips:
            return
        k = self.zoom * dpr * page.width() / max(1, self._mips[0].width())
        m = self._mips[min(len(self._mips) - 1, max(0, int(math.log2(1 / k)) if k < 1 else 0))]
        p.drawPixmap(page, m, QRectF(0, 0, m.width(), m.height()))
