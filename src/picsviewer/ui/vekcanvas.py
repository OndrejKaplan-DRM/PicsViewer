"""Plátno editoru výkresu: předloha pod vektory, zvětšení kolečkem, výběr, přichytávání na body, psaní délek a textů.

Co se děje při tažení a klikání, řeší nástroje ve `vektools`; plátno jim dává body výkresu a zapisuje kroky (`do`).
Nehybná část se kreslí do mezipaměti a přes ni jen výběr a rozdělaný tvar, takže pohyb myši je plynulý i u map.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

from ..core import vekedit, vekgeo as geo, vekkolmo
from ..core.vektor import MAIN, Drawing, Shape
from .vekpaint import Painter

SEL, HOT, SNAP = QColor(0, 90, 220), QColor(255, 140, 0), QColor(200, 0, 160)
NEW, CHANGED, GONE = QColor(0, 150, 60), QColor(225, 110, 0), QColor(215, 30, 30)
DRUHY = {'konec': 'konec', 'pulka': 'půlka', 'stred': 'střed', 'kvadrant': 'okraj', 'prusecik': 'průsečík',
         'kolmice': 'kolmice', 'na': 'na čáře', 'smer': 'rovně', 'uhel': 'po 45°'}


class LengthEntry(QLineEdit):
    """Políčko u ukazatele: napsaná délka, úhel nebo rozměry místo kliknutí."""

    def __init__(self, canvas, text, pos):
        super().__init__(canvas)
        self.setText(text)
        self.setFixedWidth(130)
        self.setToolTip('Délka, délka<úhel (1500<45), u obdélníku šířka x výška (300x200)')
        self.move(min(int(pos.x()) + 16, canvas.width() - 140), min(int(pos.y()) + 16, canvas.height() - 40))
        self.returnPressed.connect(self._done)
        self.show()
        self.setFocus()

    def _done(self):
        c = self.parentWidget()
        if c.tool.typed(self.text()):
            self.close_()
        else:
            self.setStyleSheet('background: #ffd0d0')

    def close_(self):
        c = self.parentWidget()
        c.entry = None
        self.hide()
        self.deleteLater()
        c.setFocus()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close_()
        else:
            super().keyPressEvent(ev)


class TextEntry(QPlainTextEdit):
    """Psaní textu přímo na plátně. Enter potvrdí, Shift+Enter nový řádek, Tab potvrdí a jde na další nepřepsaný text."""

    def __init__(self, canvas, text, pos, size, done):
        super().__init__(canvas)
        self.done = done
        f = QFont('Arial')
        f.setPixelSize(int(max(13, min(30, size))))
        self.setFont(f)
        self.setPlainText(text)
        self.selectAll()
        w = max(200, min(520, 40 + int(.62 * f.pixelSize() * max(12, len(text) + 6))))
        self.setGeometry(int(max(0, min(pos.x(), canvas.width() - w))), int(max(0, min(pos.y(), canvas.height() - 60))), w,
                         int(f.pixelSize() * 1.5 * (text.count('\n') + 1) + 16))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.show()
        self.setFocus()

    def finish(self, ok=True, more=False):
        done, self.done = self.done, None
        if done is None:
            return
        c = self.parentWidget()
        c.editor = None
        text = self.toPlainText().strip()
        self.hide()
        self.deleteLater()
        c.setFocus()
        if ok:
            done(text)
        if more:
            c.next_text()

    def keyPressEvent(self, ev):
        k = ev.key()
        if k == Qt.Key.Key_Escape:
            self.finish(False)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.finish()
        elif k == Qt.Key.Key_Tab:
            self.finish(more=True)
        else:
            super().keyPressEvent(ev)

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        if ev.reason() != Qt.FocusReason.PopupFocusReason:
            self.finish()


class VekCanvas(QWidget):
    changed = Signal()                       # výkres se změnil
    selected = Signal()                      # jiný výběr
    moved = Signal(float, float)             # ukazatel ve výkresu
    said = Signal(str)                       # věta do stavového řádku
    tool_changed = Signal(str)
    menu = Signal(QPointF)                   # pravé tlačítko

    def __init__(self):
        super().__init__()
        self.d, self.pt = Drawing(1000, 700), None
        self.bg, self._mips, self.bg_alpha = None, [], .35
        self.zoom, self.off, self.rev = 1.0, QPointF(0, 0), 0
        self.sel, self.hot = set(), 0
        self.hidden, self.ghost, self.found = set(), [], []
        self.live = None                     # průběžné kreslení při rozpoznávání: fn(painter, px)
        self.snap_on, self.square, self.show_changes = True, True, False
        self.snap_at = None
        self.style, self.text_size = {'layer': MAIN, 'w': 2.0}, 16.0       # s čím se kreslí nové tvary
        self.entry = self.editor = None
        self._text_at = (-1, 0)              # kde se naposled přepisoval text
        self._still = self._key = self._index = None
        self._pan, self._pos, self._fitted = None, QPointF(), False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320, 240)
        self.pt = Painter(self.d)
        from .vekselect import SelectTool
        self.tool = SelectTool(self)

    # ---------- obsah ----------
    def set_drawing(self, d, background=None, keep_view=False):
        self.d = d
        self.pt.reset(d)
        if background is not None:
            self.set_background(background)
        self.sel, self.hot, self.found = set(), 0, []
        self.hidden, self.ghost = set(), []
        self.style['w'], self.text_size = d.habits()
        if not keep_view:
            self._fitted = False
        self.touch()

    def set_background(self, img):
        """Předloha (QImage) i s menšími kopiemi, aby zmenšený pohled nezrnil a kreslil se rychle."""
        self.bg, self._mips = img, []
        while img is not None and not img.isNull():
            self._mips.append(QPixmap.fromImage(img))
            if max(img.width(), img.height()) < 900:
                break
            img = img.scaled(max(1, img.width() // 2), max(1, img.height() // 2), Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        self.touch(False)

    def touch(self, tell=True):
        """Obsah se změnil: překreslit a obnovit výběr."""
        self.rev += 1
        self.sel = {i for i in self.sel if i in self.d.shapes}
        if self.hot not in self.d.shapes:
            self.hot = 0
        if tell:
            self.changed.emit()
        self.update()

    def do(self, text, new, merge=False, select=False):
        """Jeden vratný krok z {číslo: tvar nebo None} (viz `vekedit`) nebo ze seznamu nových tvarů. Vrací čísla tvarů."""
        with self.d.step(text, merge=merge) as k:
            if isinstance(new, dict):
                vekedit.put(k, new)
                ids = [i for i, s in new.items() if s is not None]
            else:
                ids = [k.put(s).id for s in new]
        if select:
            self.select(ids)
        self.touch()
        return ids

    def select(self, ids, add=False):
        ids = self.d.group_of(ids)
        new = self.sel | ids if add else ids
        if new != self.sel:
            self.sel = new
            self.selected.emit()
        self.update()

    def undo(self):
        c = self.d.undo()
        self._told(c, 'Zpět')

    def redo(self):
        c = self.d.redo()
        self._told(c, 'Znovu')

    def _told(self, c, word):
        if c is None:
            self.said.emit(f'{word}: už není co.')
            return
        self.said.emit(f'{word}: {c.text}')
        self.touch()
        self.selected.emit()

    # ---------- pohled ----------
    def to_doc(self, p):
        return (p.x() - self.off.x()) / self.zoom, (p.y() - self.off.y()) / self.zoom

    def to_view(self, x, y):
        return QPointF(x * self.zoom + self.off.x(), y * self.zoom + self.off.y())

    def fit(self, box=None, margin=24):
        """Celý výkres (nebo `box`) do okna."""
        x0, y0, x1, y1 = box or (0, 0, *self.d.size)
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
        self._place_editor()
        self.update()

    def show_shape(self, ids):
        """Přesune pohled na tvary a vybere je."""
        ids = [i for i in ids if i in self.d.shapes]
        if ids:
            b = geo.bounds([self.d.shapes[i] for i in ids])
            pad = 60 / self.zoom
            view = (*self.to_doc(QPointF(0, 0)), *self.to_doc(QPointF(self.width(), self.height())))
            if not (view[0] < b[0] and view[1] < b[1] and b[2] < view[2] and b[3] < view[3]):
                self.fit((b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad))
            self.select(ids)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if not self._fitted and self.isVisible():
            self.fit()
            self._fitted = False                                  # první zobrazení mění velikost několikrát

    def _place_editor(self):
        if self.editor is not None:
            self.editor.finish()

    # ---------- hledání tvarů pod ukazatelem ----------
    def _near(self, x, y, r):
        import numpy as np
        if self._index is None or self._index[0] != self.rev:
            shapes = [s for s in self.d.visible() if s.id not in self.hidden]
            self._index = self.rev, shapes, np.array([geo.bbox(s) for s in shapes], float).reshape(-1, 4)
        _, shapes, b = self._index
        hit = np.flatnonzero((b[:, 0] - r <= x) & (b[:, 2] + r >= x) & (b[:, 1] - r <= y) & (b[:, 3] + r >= y))
        return [shapes[i] for i in hit]

    def pick(self, x, y):
        """Tvar pod ukazatelem (číslo, nebo 0). Čára má přednost před plochou, ve které leží."""
        tol, best = 6 / self.zoom, None
        for s in self._near(x, y, tol + 40):
            if not self.d.editable(s):
                continue
            r = .6 * (s.size or 14) if s.kind == 'poznamka' else s.w / 2
            d = max(0.0, geo.nearest(s, x, y)[0] - r)
            if d <= tol:
                b = geo.bbox(s)
                area = s.kind == 'text' or bool(s.fill)
                k = (d + (.5 * tol if area else 0), (b[2] - b[0]) * (b[3] - b[1]))
                if best is None or k < best[0]:
                    best = k, s.id
        return best[1] if best else 0

    def in_box(self, x0, y0, x1, y1, crossing):
        """Tvary v rámečku: celé uvnitř, nebo i ty, které jen protíná."""
        out, frame = [], None
        for s in self.d.visible():
            if not self.d.editable(s):
                continue
            b = geo.bbox(s)
            if x0 <= b[0] and y0 <= b[1] and b[2] <= x1 and b[3] <= y1:
                out.append(s.id)
            elif crossing and b[0] <= x1 and b[2] >= x0 and b[1] <= y1 and b[3] >= y0:
                if frame is None:
                    frame = Shape('lomena', ((x0, y0), (x1, y0), (x1, y1), (x0, y1)), closed=True)
                inside = any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 for p in geo.points(s)) and s.kind != 'kruh'
                if inside or geo.crossings(s, frame) or s.kind in ('text', 'kota', 'poznamka'):
                    out.append(s.id)
        return out

    # ---------- přichytávání ----------
    def snap(self, x, y, base=None, skip=()):
        """Význačný bod u ukazatele: (x, y, druh) nebo None."""
        r = 11 / self.zoom
        near = [s for s in self._near(x, y, r) if s.id not in skip][:60]
        found = [(geo.dist((x, y), q[:2]), q) for s in near for q in geo.snaps(s)]
        close = [s for s in near if s.kind not in ('text', 'poznamka', 'kota') and geo.nearest(s, x, y)[0] <= r][:12]
        found += [(geo.dist((x, y), p) - .01, (*p, 'prusecik')) for i, s in enumerate(close) for z in close[i + 1:]
                  for p in geo.crossings(s, z)]
        found = [q for q in found if q[0] <= r]
        if found:                                                # konec a střed mají přednost před půlkou vedle
            return min(found, key=lambda q: q[0] + (.35 * r if q[1][2] in ('pulka', 'kvadrant') else 0))[1]
        if base is not None:
            feet = [geo.foot(base, a, b) for s in close for a, b in geo.segments(s)]
            feet = [(geo.dist((x, y), p), (*p, 'kolmice')) for p in feet if p]
            if feet and min(feet)[0] <= r:
                return min(feet)[1]
        if close:
            d, p = min(geo.nearest(s, x, y) for s in close)
            if d <= .7 * r:
                return (*p, 'na')
        return None

    def point(self, ev, base=None, skip=()):
        """Bod výkresu pro událost myši s přichycením. Shift = směry po 45°, Ctrl = bez přichycení."""
        x, y = self.to_doc(ev.position())
        x, y = x + self.tool.shift[0], y + self.tool.shift[1]
        mods = ev.modifiers()
        self.snap_at = None
        if mods & Qt.KeyboardModifier.ShiftModifier and base is not None:
            a = math.radians(round(geo.angle(base, (x, y)) / 45) * 45)
            ux, uy = math.cos(a), -math.sin(a)
            t = (x - base[0]) * ux + (y - base[1]) * uy
            x, y = base[0] + t * ux, base[1] + t * uy
            self.snap_at = x, y, 'uhel'
            return x, y
        if not self.snap_on or mods & Qt.KeyboardModifier.ControlModifier:
            return x, y
        self.snap_at = self.snap(x, y, base, skip)
        if self.snap_at is None and base is not None and geo.dist(base, (x, y)) * self.zoom > 20:
            a = geo.angle(base, (x, y)) % 90
            if min(a, 90 - a) < 1.6:                             # skoro vodorovně nebo svisle = přesně
                x, y = (x, base[1]) if abs(x - base[0]) > abs(y - base[1]) else (base[0], y)
                self.snap_at = x, y, 'smer'
        return self.snap_at[:2] if self.snap_at else (x, y)

    # ---------- nástroj ----------
    def set_tool(self, tool):
        self._place_editor()
        if self.entry is not None:
            self.entry.close_()
        self.tool.stop()
        self.tool, self.snap_at = tool, None
        self.hidden, self.ghost = set(), []
        self.setCursor(tool.cursor)
        self.said.emit(tool.hint)
        self.tool_changed.emit(tool.key)
        self.touch(False)

    def edit_text(self, text, x, y, size, done):
        """Otevře psaní na místě; `done(text)` po potvrzení."""
        self._place_editor()
        self.editor = TextEntry(self, text, self.to_view(x, y), size * self.zoom, done)

    def edit_shape(self, i):
        """Dvojklik: přepsat text, kótu nebo komentář."""
        from .vektools import rewrite
        s = self.d.shapes.get(i)
        if s is None or s.kind not in ('text', 'kota', 'poznamka'):
            return False
        b = geo.bbox(s)
        self._text_at = _reading(s)
        self.edit_text(s.text, b[0], b[3] + 4 / self.zoom, s.size, lambda t: rewrite(self, i, t))
        return True

    def waiting_texts(self):
        """Texty z předlohy, které ještě nikdo nepřepsal, v pořadí čtení."""
        t = [s for s in self.d.visible() if s.kind == 'text' and not s.text and self.d.editable(s)]
        return [s.id for s in sorted(t, key=_reading)]

    def next_text(self):
        """Další nepřepsaný text za tím posledním: přiblíží ho a otevře psaní."""
        todo = self.waiting_texts()
        if not todo:
            self.said.emit('Všechny texty jsou přepsané.')
            return False
        s = self.d.shapes[next((i for i in todo if _reading(self.d.shapes[i]) > self._text_at), todo[0])]
        self.look_at(s)
        self.select([s.id])
        return self.edit_shape(s.id)

    def look_at(self, s):
        """Text zblízka: když není celý vidět nebo je moc malý ke čtení, přiblíží se."""
        b = geo.bbox(s)
        seen = self.rect().adjusted(8, 8, -8, -40)
        if s.size * self.zoom < 14 or not all(seen.contains(self.to_view(x, b[3]).toPoint()) for x in (b[0], b[2])):
            z = min(max(self.zoom, 22 / max(s.size, 1)), (self.width() - 60) / max(b[2] - b[0], 1))
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            w, h = self.width() / z / 2, self.height() / z / 2
            self.fit((cx - w, cy - h, cx + w, cy + h), 0)

    # ---------- myš a klávesy ----------
    def mousePressEvent(self, ev):
        self._place_editor()
        self.setFocus()
        b = ev.button()
        if b == Qt.MouseButton.MiddleButton or b == Qt.MouseButton.LeftButton and self._pan == 'mezernik':
            self._pan = ev.position() - self.off
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif b == Qt.MouseButton.RightButton:
            if not self.tool.finish():
                x, y = self.to_doc(ev.position())
                i = self.pick(x, y)
                if i and i not in self.sel:
                    self.select([i])
                self.menu.emit(ev.position())
        elif b == Qt.MouseButton.LeftButton:
            self.tool.press(self.point(ev, self.tool.base, self.tool.skip), ev)
        self.update()

    def mouseMoveEvent(self, ev):
        self._pos = ev.position()
        if isinstance(self._pan, QPointF):
            self.off = ev.position() - self._pan
            self.update()
            return
        p = self.point(ev, self.tool.base, self.tool.skip)
        self.moved.emit(*p)
        self.tool.move(p, ev)
        self.update()

    def mouseReleaseEvent(self, ev):
        if isinstance(self._pan, QPointF):
            self._pan = None
            self.setCursor(self.tool.cursor)
        elif ev.button() == Qt.MouseButton.LeftButton:
            self.tool.release(self.point(ev, self.tool.base, self.tool.skip), ev)
        self.update()

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and not self.tool.double(self.to_doc(ev.position()), ev):
            self.mousePressEvent(ev)

    def wheelEvent(self, ev):
        n = ev.angleDelta().y() or ev.angleDelta().x()
        self.zoom_by(1.0015 ** n, ev.position())

    def leaveEvent(self, ev):
        self.hot, self.snap_at = 0, None
        self.update()

    def keyPressEvent(self, ev):
        k, mods = ev.key(), ev.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        arrows = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if k == Qt.Key.Key_Escape:
            if not self.tool.cancel():
                from .vekselect import SelectTool
                if not isinstance(self.tool, SelectTool):
                    self.set_tool(SelectTool(self))
                elif self.sel or self.found:
                    self.found = []
                    self.select([])
                    self.selected.emit()                         # i bez výběru: karta Hledat uklidí nálezy
                else:
                    ev.ignore()
            self.update()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not self.tool.finish() and len(self.sel) == 1:
                self.edit_shape(next(iter(self.sel)))
        elif k == Qt.Key.Key_Space and not ev.isAutoRepeat():
            self._pan = 'mezernik'
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        elif k in arrows and self.sel and not ctrl:
            n = (10 if mods & Qt.KeyboardModifier.ShiftModifier else 1) * (1 if not self.d.per_px else max(1, self.d.pixels(1)))
            dx, dy = arrows[k]
            alone = bool(mods & Qt.KeyboardModifier.AltModifier)
            self.do('Posun šipkami', vekkolmo.shift(self.d, self.sel, dx * n, dy * n, alone, self.square), merge=True)
        elif self.tool.base is not None and not ctrl and ev.text() and ev.text() in '0123456789,.@':
            self.entry = LengthEntry(self, ev.text(), self._pos)
        else:
            super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev):
        if ev.key() == Qt.Key.Key_Space and not ev.isAutoRepeat() and self._pan == 'mezernik':
            self._pan = None
            self.setCursor(self.tool.cursor)
        super().keyReleaseEvent(ev)

    # ---------- kreslení ----------
    def _world(self, p):
        p.translate(self.off)
        p.scale(self.zoom, self.zoom)

    def _paint_still(self):
        dpr = self.devicePixelRatioF()
        pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(QColor(128, 128, 128))
        p = QPainter(pm)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self._world(p)
        page, px = QRectF(0, 0, *self.d.size), 1 / self.zoom
        p.fillRect(page, Qt.GlobalColor.white)
        if self._mips and self.bg_alpha > 0:
            k = self.zoom * dpr * page.width() / max(1, self._mips[0].width())
            n = min(len(self._mips) - 1, max(0, int(math.log2(1 / k)) if k < 1 else 0))
            p.setOpacity(self.bg_alpha)
            m = self._mips[n]
            p.drawPixmap(page, m, QRectF(0, 0, m.width(), m.height()))
            p.setOpacity(1)
            p.setPen(QPen(Qt.GlobalColor.white, 4))              # pod přepsaným textem by písmo z předlohy jen dvojilo
            p.setBrush(Qt.GlobalColor.white)
            for i, s in self.d.origin.items():
                if s.cut and not s.text and i in self.d.shapes and self.d.shapes[i].text:
                    p.drawPolygon(QPolygonF([QPointF(*q) for q in geo.text_box(s)]))
        for s in self.d.visible():
            if s.id not in self.hidden:
                color = {'nove': NEW, 'zmenene': CHANGED}.get(self.d.mark(s)) if self.show_changes else None
                self.pt.draw(p, s, px, color, boxes=True)
        if self.show_changes:
            p.setOpacity(.8)
            gone = Painter(self.d)
            for s in self.d.removed():
                gone.draw(p, s, px, GONE)
            p.setOpacity(1)
        p.end()
        self._still = pm

    def paintEvent(self, ev):
        if not self._fitted:
            self.fit()
        key = (self.zoom, self.off.x(), self.off.y(), self.width(), self.height(), self.rev, frozenset(self.hidden), self.bg_alpha,
               self.show_changes, self.devicePixelRatioF())
        if key != self._key:
            self._key = key
            self._paint_still()
        p = QPainter(self)
        p.drawPixmap(0, 0, self._still)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        px = 1 / self.zoom
        p.save()
        self._world(p)
        if self.live is not None:
            self.live(p, px)
        for i in self.sel - self.hidden:
            self.pt.draw(p, self.d.shapes[i], px, SEL, 1.4 * px)
        if self.hot and self.hot not in self.sel and self.hot not in self.hidden:
            self.pt.draw(p, self.d.shapes[self.hot], px, HOT, 1.2 * px)
        fresh = Painter(self.d)
        for s in self.ghost:
            fresh.draw(p, s, px, SEL)
        p.restore()
        for n, q in enumerate(self.found):                       # první je vzor, dál nalezená místa s pořadím
            edge = QPolygonF([self.to_view(*c) for c in q.box])
            p.setPen(QPen(SNAP if not n else NEW if q.ok else GONE, 2, Qt.PenStyle.SolidLine if q.ok else Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(edge)
            label(p, edge.boundingRect().topLeft() + QPointF(0, -4), str(n) if n else 'vzor', p.pen().color())
        self.tool.paint(p)
        self._paint_snap(p)

    def _paint_snap(self, p):
        if self.snap_at is None or self.tool.quiet():
            return
        x, y, kind = self.snap_at
        c, r = self.to_view(x, y), 6
        p.setPen(QPen(SNAP, 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == 'konec':
            p.drawRect(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))
        elif kind == 'pulka':
            p.drawPolygon(QPolygonF([QPointF(c.x(), c.y() - r), QPointF(c.x() + r, c.y() + r), QPointF(c.x() - r, c.y() + r)]))
        elif kind in ('stred', 'kvadrant'):
            p.drawEllipse(c, r, r)
        elif kind == 'prusecik':
            p.drawLine(c + QPointF(-r, -r), c + QPointF(r, r))
            p.drawLine(c + QPointF(-r, r), c + QPointF(r, -r))
        elif kind == 'kolmice':
            p.drawPolyline(QPolygonF([c + QPointF(-r, -r), c + QPointF(-r, r), c + QPointF(r, r)]))
        elif kind == 'na':
            p.drawEllipse(c, 3, 3)
        if self.tool.base is not None and kind in ('smer', 'uhel'):
            p.setPen(QPen(SNAP, 1, Qt.PenStyle.DashLine))
            p.drawLine(self.to_view(*self.tool.base), c)
        label(p, c + QPointF(12, -10), DRUHY[kind], SNAP)


def _reading(s):
    """Pořadí čtení: shora dolů, v řádku zleva."""
    return round(s.pts[0][1] / 40), s.pts[0][0]


def label(p, at, text, color=QColor(40, 40, 40)):
    """Malý popisek na světlém podkladu (délka, druh přichycení)."""
    f = QFont(p.font())
    f.setPixelSize(12)
    p.setFont(f)
    r = QRectF(p.fontMetrics().boundingRect(text)).translated(at).adjusted(-4, -2, 4, 2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 235, 225))
    p.drawRoundedRect(r, 3, 3)
    p.setPen(color)
    p.drawText(at, text)
