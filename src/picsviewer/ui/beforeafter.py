"""Porovnání PŘED / PO v prohlížeči (klávesa O): příčná čára přes jeden snímek, nebo dva snímky vedle sebe.

PŘED = stav na disku před úpravami (historie úprav, krok 0), nebo originál, když je otevřená verze Foto_vNN.
Čára se táhne myší; když se úpravou změnil rozměr (ořez, otočení), čára nedává smysl a ukážou se dva snímky.
Mixin pro ImageView: drží jen stav a kreslení, obsah dodá prohlížeč (`set_before`).
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

MODES = (None, 'split', 'side')
LABELS = {'split': 'Před / po: čára (táhni myší)', 'side': 'Před / po: vedle sebe', None: 'Před / po vypnuto'}


class BeforeAfterMixin:
    def _ba_init(self):
        self.ba_mode = None
        self.ba_img = None
        self.ba_title = 'PŘED'
        self.ba_x = 0.5
        self._ba_drag = False
        self._ba_cache = None     # (zoom, QImage) zmenšená kopie PŘED pro rychlé tažení čáry

    # ---------- stav ----------
    def set_before(self, img, title='PŘED'):
        self.ba_img, self.ba_title, self._ba_cache = img, title, None
        if img is None:
            self.ba_mode = None
        self.update()

    def ba_cycle(self):
        """Vypnuto → čára → vedle sebe → vypnuto. Vrátí nový režim."""
        if self.ba_img is None:
            self.ba_mode = None
            return None
        i = MODES.index(self.ba_mode)
        self.ba_mode = MODES[(i + 1) % len(MODES)]
        if self.ba_mode == 'split' and not self._ba_same_size():
            self.ba_mode = 'side'
        self.update()
        return self.ba_mode

    def ba_off(self):
        self.ba_mode, self.ba_img, self._ba_cache, self._ba_drag = None, None, None, False
        self.update()

    def _ba_same_size(self):
        return self.img is not None and self.ba_img is not None and self.ba_img.size() == self.img.size()

    def ba_active(self):
        return self.ba_mode is not None and self.ba_img is not None and self.img is not None

    # ---------- kreslení ----------
    def ba_line_x(self):
        return self.width() * self.ba_x

    def ba_paint_split(self, p: QPainter):
        r = self.image_rect()
        lx = self.ba_line_x()
        p.save()
        p.setClipRect(QRectF(0, 0, lx, self.height()))
        p.fillRect(QRectF(0, 0, lx, self.height()), self.bg)
        img = self._ba_scaled(r)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if img is self.ba_img:
            vis = r.intersected(QRectF(self.rect()))
            k = self.ba_img.width() / r.width()
            src = QRectF((vis.x() - r.x()) * k, (vis.y() - r.y()) * k, vis.width() * k, vis.height() * k)
            p.drawImage(vis, self.ba_img, src)
        else:
            p.drawImage(r, img)
        p.restore()
        # čára s úchytem
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(QColor(0, 0, 0, 150), 4))
        p.drawLine(QPointF(lx, 0), QPointF(lx, self.height()))
        p.setPen(QPen(QColor('#ffffff'), 2))
        p.drawLine(QPointF(lx, 0), QPointF(lx, self.height()))
        cy = self.height() / 2
        p.setBrush(QColor('#c62828'))
        p.setPen(QPen(QColor('#ffffff'), 2))
        p.drawEllipse(QPointF(lx, cy), 13, 13)
        p.setBrush(QColor('#ffffff'))
        p.setPen(Qt.PenStyle.NoPen)
        for d in (-1, 1):
            path = QPainterPath(QPointF(lx + d * 3, cy - 5))
            path.lineTo(QPointF(lx + d * 9, cy))
            path.lineTo(QPointF(lx + d * 3, cy + 5))
            path.closeSubpath()
            p.drawPath(path)
        self._ba_tag(p, self.ba_title, QPointF(10, 10), left=True)
        self._ba_tag(p, 'PO (úpravy)', QPointF(self.width() - 10, 10), left=False)

    def ba_paint_side(self, p: QPainter):
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), self.bg)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        for i, (img, title) in enumerate(((self.ba_img, self.ba_title), (self.img, 'PO (úpravy)'))):
            cell = QRectF(i * w / 2 + 6, 34, w / 2 - 12, h - 44)
            k = min(cell.width() / img.width(), cell.height() / img.height(), 1.0 if img.width() > 64 else 4.0)
            dw, dh = img.width() * k, img.height() * k
            tr = QRectF(cell.center().x() - dw / 2, cell.center().y() - dh / 2, dw, dh)
            if self.checker and img.hasAlphaChannel():
                p.fillRect(tr, self._checker_pm)
            p.drawImage(tr, img)
            self._ba_tag(p, f'{title}  {img.width()} × {img.height()}', QPointF(i * w / 2 + 10, 6), left=True,
                         color='#ffeb3b' if i == 0 else '#a5d6a7')
        p.setPen(QPen(QColor('#ffffff'), 1, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(w / 2, 0), QPointF(w / 2, h))

    def _ba_scaled(self, r):
        if self.zoom >= 1 or self.ba_img is None:
            return self.ba_img
        if self._ba_cache and abs(self._ba_cache[0] - self.zoom) < 1e-9:
            return self._ba_cache[1]
        sc = self.ba_img.scaled(max(1, int(r.width() * self.dpr())), max(1, int(r.height() * self.dpr())),
                                Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        sc.setDevicePixelRatio(1.0)
        self._ba_cache = (self.zoom, sc)
        return sc

    def _ba_tag(self, p, text, at, left=True, color=None):
        f = QFont(self.font())
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        tw, th = fm.horizontalAdvance(text) + 14, fm.height() + 6
        x = at.x() if left else at.x() - tw
        box = QRectF(x, at.y(), tw, th)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(box, 4, 4)
        p.setPen(QColor(color or ('#ffeb3b' if left else '#a5d6a7')))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    # ---------- myš ----------
    def ba_press(self, pos):
        """True = stisk patří čáře (táhne se čára, ne obrázek)."""
        if self.ba_active() and self.ba_mode == 'split' and abs(pos.x() - self.ba_line_x()) <= 14:
            self._ba_drag = True
            self.setCursor(Qt.CursorShape.SplitHCursor)
            return True
        return False

    def ba_move(self, pos):
        if self._ba_drag:
            self.ba_x = max(0.0, min(1.0, pos.x() / max(1, self.width())))
            self.update()
            return True
        if self.ba_active() and self.ba_mode == 'split':
            if abs(pos.x() - self.ba_line_x()) <= 14:
                self.setCursor(Qt.CursorShape.SplitHCursor)
            elif self.cursor().shape() == Qt.CursorShape.SplitHCursor:
                self.unsetCursor()
        return False

    def ba_release(self):
        if self._ba_drag:
            self._ba_drag = False
            self.unsetCursor()
            return True
        return False
