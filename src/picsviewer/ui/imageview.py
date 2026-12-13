"""Plátno prohlížeče: zvětšení a posun, výběr pro ořez, lupa, informace o pixelu, šachovnice, popisky.

Zvětšení 100 % = 1 pixel obrázku na 1 pixel obrazovky (i na HiDPI). Při zmenšení se kreslí
předem vyhlazená kopie (kvalita jako IrfanView), při zvětšení nad 100 % ostré pixely.
"""
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .beforeafter import BeforeAfterMixin
from .keys import event_to_seq

ZOOMS = [1 / 32, 1 / 24, 1 / 16, 1 / 12, 1 / 8, 1 / 6, 1 / 4, 1 / 3, 0.5, 2 / 3, 0.75, 1, 1.25, 1.5, 2, 3, 4,
         6, 8, 12, 16, 24, 32, 48, 64]


CZ_DIGITS = {'+': 1, 'ě': 2, 'š': 3, 'č': 4, 'ř': 5, 'ž': 6, 'ý': 7, 'á': 8, 'í': 9, 'é': 0}


def key_digit(ev):
    """Číslice 0–9 z klávesy bez ohledu na rozložení: horní řada (i česká +ěščřžýáíé) a numerická klávesnice."""
    mods = ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier & ~Qt.KeyboardModifier.ShiftModifier
    if mods != Qt.KeyboardModifier.NoModifier:
        return None
    k = ev.key()
    if Qt.Key.Key_0 <= k <= Qt.Key.Key_9:
        return k - Qt.Key.Key_0
    vk = ev.nativeVirtualKey()
    if 0x30 <= vk <= 0x39 or 0x60 <= vk <= 0x69:     # Windows VK_0–VK_9, VK_NUMPAD0–9
        return vk & 0x0F
    t = ev.text().lower()
    return CZ_DIGITS.get(t) if t else None


class ImageView(BeforeAfterMixin, QWidget):
    action = Signal(str)                 # id akce (kontext v:)
    pixel_info = Signal(object)          # (x, y, QColor) nebo None
    zoom_changed = Signal(float)
    selection_changed = Signal(object)   # QRect v souřadnicích obrázku nebo None
    view_changed = Signal()              # zvětšení nebo posun (synchronizace v porovnání)

    def __init__(self, keymap, parent=None):
        super().__init__(parent)
        self.keymap = keymap
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.img = None          # QImage plného rozlišení
        self.fit_img = None      # předem zmenšená kopie z dekodéru
        self._scaled = None      # (zoom, QImage)
        self.zoom = 1.0
        self.fit_mode = 'fit_big'
        self.offset = QPointF(0, 0)   # posun středu obrázku vůči středu okna (device px)
        self.bg = QColor('#3a3a3a')
        self.checker = True
        self.smooth_up = False
        self.wheel_mode = 'navigate'
        self.loupe_zoom = 3
        self.message = ''
        self.overlay = []
        self.sel = None
        self._drag = None
        self._sel_start = None
        self._loupe = False
        self._mouse = None
        self._user_zoomed = False
        self._smooth_timer = QTimer(self, singleShot=True, interval=120, timeout=self._make_smooth)
        self.hide_cursor = False      # na celé obrazovce schovat kurzor po 2 s klidu
        self._cursor_timer = QTimer(self, singleShot=True, interval=2000,
                                    timeout=lambda: self.hide_cursor and self.setCursor(Qt.CursorShape.BlankCursor))
        self._right_press = None
        self._checker_pm = self._make_checker()
        self.digit_handler = None     # rychlé třídění: číslice 0–9 jdou sem místo zkratek
        self._ba_init()

    # ---------- obsah ----------
    def set_image(self, img: QImage | None, fit_img: QImage | None = None, keep_view=False):
        self.img = img
        self.fit_img = fit_img
        self._scaled = None
        self.message = ''
        if not keep_view or img is None:
            self.sel = None
            self.selection_changed.emit(None)
            self._user_zoomed = False
            self.offset = QPointF(0, 0)
            self.apply_fit()
        else:
            self._clamp()
            self.update()

    def set_message(self, text):
        self.message = text
        self.update()

    def dpr(self):
        return self.devicePixelRatioF() or 1.0

    def view_size_px(self):
        d = self.dpr()
        return QSize(int(self.width() * d), int(self.height() * d))

    def fit_zoom(self, mode=None):
        if self.img is None or self.img.isNull():
            return 1.0
        mode = mode or self.fit_mode
        vs = self.view_size_px()
        zx, zy = vs.width() / self.img.width(), vs.height() / self.img.height()
        if mode == 'width':
            return zx
        if mode == 'actual':
            return 1.0
        z = min(zx, zy)
        if mode == 'fit_big':
            return min(1.0, z)
        return z

    def apply_fit(self, mode=None):
        if mode:
            self.fit_mode = mode
        self._user_zoomed = False
        self.set_zoom(self.fit_zoom())

    def fit_width_top(self):
        """Dokument na výšku: na šířku okna a od horního okraje (jako čtečky PDF); výchozí režim se nemění."""
        if self.img is None:
            return
        z = min(self.fit_zoom('width'), 2.0)
        self.zoom = z
        vh = self.height() * self.dpr()
        self.offset = QPointF(0, max(0.0, (self.img.height() * z - vh) / 2))
        self._clamp()
        self._scaled = None
        if z < 1:
            self._smooth_timer.start()
        self.zoom_changed.emit(z)
        self.update()

    def set_zoom(self, z, anchor=None):
        if self.img is None:
            return
        z = max(ZOOMS[0], min(ZOOMS[-1], z))
        if anchor is not None:   # bod pod kurzorem zůstane na místě
            d = self.dpr()
            ax, ay = anchor.x() * d - self.width() * d / 2, anchor.y() * d - self.height() * d / 2
            k = z / self.zoom
            self.offset = QPointF(ax - (ax - self.offset.x()) * k, ay - (ay - self.offset.y()) * k)
        self.zoom = z
        self._clamp()
        self._scaled = None
        if z < 1:
            self._smooth_timer.start()
        self.zoom_changed.emit(z)
        self.view_changed.emit()
        self.update()

    def view_rel(self):
        """Pohled nezávislý na rozlišení: (zvětšení vůči přizpůsobení, posun jako podíl velikosti obrázku)."""
        if self.img is None or self.img.isNull():
            return None
        w, h = self.img.width() * self.zoom, self.img.height() * self.zoom
        return self.zoom / self.fit_zoom('fit'), self.offset.x() / w, self.offset.y() / h

    def set_view_rel(self, rel):
        if self.img is None or self.img.isNull() or rel is None:
            return
        rz, rx, ry = rel
        z = max(ZOOMS[0], min(ZOOMS[-1], rz * self.fit_zoom('fit')))
        self.zoom = z
        self._user_zoomed = True
        self.offset = QPointF(rx * self.img.width() * z, ry * self.img.height() * z)
        self._clamp()
        self._scaled = None
        if z < 1:
            self._smooth_timer.start()
        self.zoom_changed.emit(z)
        self.update()

    def zoom_step(self, direction, anchor=None):
        self._user_zoomed = True
        if direction > 0:
            nxt = next((v for v in ZOOMS if v > self.zoom * 1.001), ZOOMS[-1])
        else:
            nxt = next((v for v in reversed(ZOOMS) if v < self.zoom / 1.001), ZOOMS[0])
        self.set_zoom(nxt, anchor)

    def toggle_zoom(self):
        """Mezerník: přizpůsobit ↔ 100 % (u malých obrázků přizpůsobit ↔ zvětšit na okno)."""
        fz = self.fit_zoom('fit')
        if abs(self.zoom - 1.0) < 1e-6 and abs(fz - 1.0) > 1e-3:
            self.apply_fit('fit' if fz > 1 else self.fit_mode if self.fit_mode != 'actual' else 'fit')
        elif abs(self.zoom - 1.0) > 1e-6:
            self._user_zoomed = True
            anchor = self.mapFromGlobal(QCursor.pos()) if self.rect().contains(self.mapFromGlobal(QCursor.pos())) else None
            self.set_zoom(1.0, anchor)
        else:
            self.apply_fit('fit')

    def image_rect(self):
        """Obdélník obrázku v logických souřadnicích widgetu."""
        if self.img is None:
            return QRectF()
        d = self.dpr()
        w, h = self.img.width() * self.zoom / d, self.img.height() * self.zoom / d
        cx = self.width() / 2 + self.offset.x() / d
        cy = self.height() / 2 + self.offset.y() / d
        return QRectF(cx - w / 2, cy - h / 2, w, h)

    def _clamp(self):
        if self.img is None:
            return
        d = self.dpr()
        w, h = self.img.width() * self.zoom, self.img.height() * self.zoom
        vw, vh = self.width() * d, self.height() * d
        mx, my = max(0.0, (w - vw) / 2), max(0.0, (h - vh) / 2)
        self.offset = QPointF(max(-mx, min(mx, self.offset.x())), max(-my, min(my, self.offset.y())))

    def can_pan(self):
        if self.img is None:
            return False, False
        d = self.dpr()
        return (self.img.width() * self.zoom > self.width() * d + 1,
                self.img.height() * self.zoom > self.height() * d + 1)

    def pan(self, dx, dy):
        self.offset += QPointF(dx, dy)
        self._clamp()
        self.view_changed.emit()
        self.update()

    def to_image(self, pos):
        r = self.image_rect()
        if r.width() <= 0:
            return None
        return QPointF((pos.x() - r.x()) / r.width() * self.img.width(), (pos.y() - r.y()) / r.height() * self.img.height())

    # ---------- kreslení ----------
    def _make_checker(self):
        pm = QPixmap(16, 16)
        pm.fill(QColor('#ffffff'))
        p = QPainter(pm)
        p.fillRect(0, 0, 8, 8, QColor('#cccccc'))
        p.fillRect(8, 8, 8, 8, QColor('#cccccc'))
        p.end()
        return pm

    def _make_smooth(self):
        if self.img is None or self.zoom >= 1:
            return
        w, h = max(1, round(self.img.width() * self.zoom)), max(1, round(self.img.height() * self.zoom))
        if self.fit_img is not None and abs(self.fit_img.width() - w) <= 1 and abs(self.fit_img.height() - h) <= 1:
            self._scaled = (self.zoom, self.fit_img)
        else:
            self._scaled = (self.zoom, self.img.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                                                       Qt.TransformationMode.SmoothTransformation))
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.fillRect(self.rect(), self.bg)
        if self.ba_active() and self.ba_mode == 'side':
            self.ba_paint_side(p)
        elif self.img is not None and not self.img.isNull():
            r = self.image_rect()
            if self.checker and self.img.hasAlphaChannel():
                p.fillRect(r.intersected(QRectF(self.rect())), QBrush(self._checker_pm))
            if self.zoom < 1:
                sc = self._scaled[1] if self._scaled and abs(self._scaled[0] - self.zoom) < 1e-9 else None
                if sc is None and self.fit_img is not None and abs(self.fit_img.width() - r.width() * self.dpr()) <= 1.5:
                    sc = self.fit_img
                if sc is not None:
                    p.drawImage(r, sc)
                else:
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                    p.drawImage(r, self.img)
                    if not self._smooth_timer.isActive():
                        self._smooth_timer.start()
            else:
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.smooth_up and self.zoom > 1)
                self._draw_visible(p, r)
            if self.ba_active() and self.ba_mode == 'split':
                self.ba_paint_split(p)
            self._paint_selection(p)
            if self._loupe and self._mouse is not None:
                self._paint_loupe(p)
        if self.message:
            self._paint_text(p, self.message, center=True)
        if self.overlay:
            self._paint_text(p, '\n'.join(self.overlay), center=False)
        p.end()

    def _draw_visible(self, p, r):
        vis = r.intersected(QRectF(self.rect()))
        if vis.isEmpty():
            return
        k = self.img.width() / r.width()
        src = QRectF((vis.x() - r.x()) * k, (vis.y() - r.y()) * k, vis.width() * k, vis.height() * k)
        p.drawImage(vis, self.img, src)

    def _paint_selection(self, p):
        if not self.sel:
            return
        r = self.image_rect()
        kx, ky = r.width() / self.img.width(), r.height() / self.img.height()
        sr = QRectF(r.x() + self.sel.x() * kx, r.y() + self.sel.y() * ky, self.sel.width() * kx, self.sel.height() * ky)
        p.setPen(QPen(QColor('white'), 1, Qt.PenStyle.SolidLine))
        p.drawRect(sr)
        p.setPen(QPen(QColor('black'), 1, Qt.PenStyle.DashLine))
        p.drawRect(sr)
        label = f'{self.sel.width()} × {self.sel.height()}'
        f = QFont(self.font())
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(label) + 8
        tr = QRectF(sr.x(), sr.y() - p.fontMetrics().height() - 2, tw, p.fontMetrics().height() + 2)
        p.fillRect(tr, QColor(0, 0, 0, 160))
        p.setPen(QColor('white'))
        p.drawText(tr, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_loupe(self, p):
        ip = self.to_image(self._mouse)
        if ip is None:
            return
        rad = 90
        z = self.zoom * self.loupe_zoom
        src_half = rad * self.dpr() / z
        src = QRectF(ip.x() - src_half, ip.y() - src_half, 2 * src_half, 2 * src_half)
        dst = QRectF(self._mouse.x() - rad, self._mouse.y() - rad, 2 * rad, 2 * rad)
        p.save()
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addEllipse(dst)
        p.setClipPath(path)
        p.fillRect(dst, self.bg)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(dst, self.img, src)
        p.restore()
        p.setPen(QPen(QColor('white'), 2))
        p.drawEllipse(dst)

    def _paint_text(self, p, text, center):
        f = QFont(self.font())
        f.setPointSizeF(f.pointSizeF() + (3 if center else 1))
        p.setFont(f)
        fm = p.fontMetrics()
        lines = text.split('\n')
        w = max(fm.horizontalAdvance(s) for s in lines) + 16
        h = fm.height() * len(lines) + 10
        if center:
            box = QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)
        else:
            box = QRect(8, 8, w, h)
        p.fillRect(box, QColor(0, 0, 0, 170))
        p.setPen(QColor('white'))
        p.drawText(box.adjusted(8, 5, -8, -5), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)

    # ---------- myš ----------
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.img is not None and not self._user_zoomed:
            self.set_zoom(self.fit_zoom())
        else:
            self._clamp()

    def wheelEvent(self, ev):
        ctrl = bool(ev.modifiers() & Qt.KeyboardModifier.ControlModifier)
        zoom = (self.wheel_mode == 'zoom') != ctrl
        dy = ev.angleDelta().y()
        if not dy:
            return
        if zoom:
            self.zoom_step(1 if dy > 0 else -1, ev.position())
        else:
            self.action.emit('prev' if dy > 0 else 'next')

    def mousePressEvent(self, ev):
        self.setFocus()
        shift = bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if ev.button() == Qt.MouseButton.RightButton:
            self._right_press = ev.position()
        if ev.button() == Qt.MouseButton.RightButton or (ev.button() == Qt.MouseButton.LeftButton and shift):
            ip = self.to_image(ev.position())
            if ip is not None:
                self._sel_start = ip
                self.sel = None
        elif ev.button() == Qt.MouseButton.LeftButton:
            if self.ba_press(ev.position()):
                return
            if ev.modifiers() & Qt.KeyboardModifier.AltModifier:
                self._copy_color(ev.position())
                return
            self._drag = ev.position()
            if any(self.can_pan()):
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif ev.button() == Qt.MouseButton.MiddleButton:
            self.action.emit('back_to_list')

    def mouseMoveEvent(self, ev):
        pos = ev.position()
        self._mouse = pos
        if self.hide_cursor:
            if self.cursor().shape() == Qt.CursorShape.BlankCursor:
                self.unsetCursor()
            self._cursor_timer.start()
        if self.ba_move(pos):
            return
        if self._drag is not None:
            d = self.dpr()
            delta = pos - self._drag
            self._drag = pos
            self.pan(delta.x() * d, delta.y() * d)
        elif self._sel_start is not None:
            ip = self.to_image(pos)
            if ip is not None:
                x0, y0 = self._sel_start.x(), self._sel_start.y()
                x1 = max(0.0, min(self.img.width(), ip.x()))
                y1 = max(0.0, min(self.img.height(), ip.y()))
                x0, y0 = max(0.0, min(self.img.width(), x0)), max(0.0, min(self.img.height(), y0))
                self.sel = QRect(int(min(x0, x1)), int(min(y0, y1)), int(abs(x1 - x0)), int(abs(y1 - y0)))
                self.selection_changed.emit(self.sel)
                self.update()
        if self._loupe:
            self.update()
        self._emit_pixel(pos)

    def mouseReleaseEvent(self, ev):
        if self.ba_release():
            return
        if ev.button() == Qt.MouseButton.RightButton and self._right_press is not None:
            moved = (ev.position() - self._right_press).manhattanLength()
            self._right_press = None
            if moved < 4:   # pravé tlačítko bez tažení = kontextové menu, s tažením = výběr
                self._sel_start = None
                self.action.emit('ctxmenu')
                return
        if self._sel_start is not None:
            self._sel_start = None
            if self.sel is not None and (self.sel.width() < 2 or self.sel.height() < 2):
                self.sel = None
                self.selection_changed.emit(None)
                self.update()
        self._drag = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.action.emit('fullscreen')

    def leaveEvent(self, ev):
        self._mouse = None
        self.pixel_info.emit(None)
        super().leaveEvent(ev)

    def _emit_pixel(self, pos):
        ip = self.to_image(pos) if self.img is not None else None
        if ip is None or not (0 <= ip.x() < self.img.width() and 0 <= ip.y() < self.img.height()):
            self.pixel_info.emit(None)
            return
        x, y = int(ip.x()), int(ip.y())
        self.pixel_info.emit((x, y, QColor(self.img.pixel(x, y))))

    def _copy_color(self, pos):
        ip = self.to_image(pos)
        if ip is None or not (0 <= ip.x() < self.img.width() and 0 <= ip.y() < self.img.height()):
            return
        from PySide6.QtWidgets import QApplication
        c = QColor(self.img.pixel(int(ip.x()), int(ip.y())))
        QApplication.clipboard().setText(c.name().upper())
        self.action.emit('status:Barva ' + c.name().upper() + ' zkopírována do schránky')

    def clear_selection(self):
        if self.sel is not None:
            self.sel = None
            self.selection_changed.emit(None)
            self.update()
            return True
        return False

    def select_all(self):
        if self.img is not None:
            self.sel = QRect(0, 0, self.img.width(), self.img.height())
            self.selection_changed.emit(self.sel)
            self.update()

    # ---------- klávesy ----------
    def keyPressEvent(self, ev):
        if self.digit_handler is not None:
            d = key_digit(ev)
            if d is not None:
                self.digit_handler(d)
                return
        seq = event_to_seq(ev)
        if seq == 'Z' and not ev.isAutoRepeat():
            self._loupe = True
            self._mouse = self.mapFromGlobal(QCursor.pos()).toPointF()
            self.update()
            return
        if seq == 'Esc' and self.clear_selection():
            return
        if seq in ('Up', 'Down'):
            px, py = self.can_pan()
            if py:
                self.pan(0, self.height() * self.dpr() * (0.15 if seq == 'Up' else -0.15))
                return
            self.action.emit('prev' if seq == 'Up' else 'next')
            return
        if seq in ('Left', 'Right') and self._ctrl_pan(ev):
            return
        aid = self.keymap.lookup('v', seq) if seq else None
        if aid:
            self.action.emit(aid)
            return
        super().keyPressEvent(ev)

    def _ctrl_pan(self, ev):
        if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.can_pan()[0]:
            self.pan(self.width() * self.dpr() * (0.15 if ev.key() == Qt.Key.Key_Left else -0.15), 0)
            return True
        return False

    def keyReleaseEvent(self, ev):
        if ev.key() == Qt.Key.Key_Z and not ev.isAutoRepeat():
            self._loupe = False
            self.update()
            return
        super().keyReleaseEvent(ev)
