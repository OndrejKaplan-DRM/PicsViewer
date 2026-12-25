"""Plátno okna Staré fotky: sken s rámečky fotek, které jde chytit a opravit rukou.

Barva říká, co s rámečkem: zelený je jistý, žlutý je dobré si prohlédnout (nejistá strana je čárkovaně), modrý upravil uživatel,
šedý se neuloží, uložený je tmavě zelený s fajfkou. Vybraný má úchyty. Co se neuloží, je ztmavené.

Rámečky jsou neměnné (`core.oldphoto.Frame`): během tažení se kreslí `ghost`, hotová úprava jde ven signálem `step` jako nový
seznam a okno si ji zapíše jako jeden krok Zpět.
"""
import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from ...core import oldphoto
from ..theme import CERVENA, MODRA, SEDA, ZELENA, ZLUTA
from ..thumbloader import pil_to_qimage
from ..zoomview import SPACE, ZoomView

HANDLE, EDGE, STEM = 9, 6, 30                # dosah úchytu rohu, strany a vzdálenost úchytu pro natočení (body obrazovky)
START = 5                                    # o kolik se musí myš pohnout, než klepnutí začne být tažení
LENS = 78                                    # poloměr lupy
HOTOVO = QColor(72, 128, 92)
NOTE = {'roh': 'Roh {0}: strany drží směr. S klávesou Ctrl se hne jen tenhle roh.', 'strana': 'Strana {0}: posune se rovnoběžně.',
        'posun': 'Posun celého rámečku.', 'natoceni': 'Natočení: {1:+.1f}°. Výřez se narovná.',
        'novy': 'Nový rámeček: po puštění se přitáhne na hrany fotky. S klávesou Alt zůstane, jak je nakreslený.'}


class FrameView(ZoomView):
    step = Signal(str, object, bool)         # hotová úprava: popis, nové rámečky, spojit s předchozím krokem
    picked = Signal(int)                     # vybraný rámeček (id), 0 = žádný
    dragged = Signal(object)                 # rámeček během tažení, pro živý náhled
    asked = Signal(float, float)             # klepnutí mimo rámečky: bod skenu, kde má být fotka
    said = Signal(str)
    menu = Signal(object)                    # pravé tlačítko: místo na obrazovce

    def __init__(self):
        super().__init__()
        self.pil, self.size_, self.frames, self.sel, self.saved = None, (1, 1), (), 0, set()
        self.scene = None                                        # nálezy pro přitažení k hranám, až je hledání hotové
        self.look, self.shown = (), None                         # návrhy během hledání; kolik nalezených rámečků už je vidět
        self.work = None                                         # (rámeček, díl hotové práce) během ukládání
        self.draw_new = False                                    # další tažení nakreslí rámeček i přes jiné
        self.ghost, self._grab, self._hot, self._tile = None, None, None, None
        self.at = (0.0, 0.0)                                     # poslední bod skenu pod ukazatelem

    # ---------- obsah ----------
    def page_size(self):
        return self.size_

    def set_scan(self, pil, bg, size):
        """Nový sken. `bg` je zmenšený obraz na plátno, podrobnosti se při přiblížení berou z `pil`."""
        self.pil, self.size_, self.scene, self.look, self._tile = pil, size, None, (), None
        self.cancel()
        self.set_background(bg)

    def set_frames(self, frames, sel=None):
        self.frames = tuple(frames)
        have = {f.id for f in self.frames}
        now = self.sel if sel is None else sel
        self.select(now if now in have else 0)
        self.update()

    def frame(self, fid=None):
        fid = self.sel if fid is None else fid
        return next((f for f in self.frames if f.id == fid), None)

    def select(self, fid):
        if fid != self.sel:
            self.sel = fid
            self.picked.emit(fid)
        self.update()

    def put(self, frame, what, merge=False):
        """Upravený rámeček místo původního (stejné id) jako jeden krok."""
        old = self.frame(frame.id)
        if old is None or old == frame:
            return False
        self.step.emit(what, tuple(frame if f.id == frame.id else f for f in self.frames), merge)
        return True

    def cancel(self):
        """Zahodí rozdělané tažení."""
        self.ghost, self._grab, self.draw_new = None, None, False
        self._cursor()
        self.update()

    # ---------- co je pod myší ----------
    def _view(self, quad):
        return [self.to_view(*p) for p in quad]

    def _stem(self, f):
        """Úchyt pro natočení: nad horní stranou, u kraje plátna uvnitř rámečku. Vrací (pata, úchyt)."""
        a, b, c, d = self._view(f.quad)
        foot, inner = (a + b) / 2, (c + d) / 2
        far = math.hypot(inner.x() - foot.x(), inner.y() - foot.y()) or 1
        up = (foot - inner) / far * STEM
        top = foot + up
        return foot, top if self.rect().adjusted(8, 8, -8, -8).contains(top.toPoint()) else foot - up

    def _part(self, p):
        """Úchyt vybraného rámečku pod bodem obrazovky: ('roh' | 'strana', číslo), ('natoceni', 0) nebo None."""
        f = self.frame()
        if f is None:
            return None
        q = self._view(f.quad)
        if _far(p, self._stem(f)[1]) <= HANDLE + 2:
            return 'natoceni', 0
        near = min(range(4), key=lambda i: _far(p, q[i]))
        if _far(p, q[near]) <= HANDLE:
            return 'roh', near
        near = min(range(4), key=lambda i: _off(p, q[i], q[(i + 1) % 4]))
        return ('strana', near) if _off(p, q[near], q[(near + 1) % 4]) <= EDGE else None

    def _under(self, x, y):
        """Rámeček pod bodem skenu: vybraný má přednost, jinak nejmenší. Celý sken bez nalezené fotky je jen podklad."""
        now = self.frame()
        if now is not None and not now.whole and now.inside(x, y):
            return now
        here = [f for f in self.frames if not f.whole and f.inside(x, y)]
        return min(here, key=lambda f: f.size[0] * f.size[1]) if here else None

    def _cursor(self, part=None, over=None):
        c = Qt.CursorShape
        if self._pan == SPACE:
            return
        if part is None:
            self.setCursor(c.CrossCursor if over is None or self.draw_new else c.SizeAllCursor if over.id == self.sel else c.PointingHandCursor)
            return
        f, (kind, i) = self.ghost or self.frame(), part
        if kind == 'natoceni':
            self.setCursor(c.OpenHandCursor)
            return
        q = f.quad
        if kind == 'roh':
            (cx, cy), (x, y) = f.center, q[i]
        else:
            (cx, cy), (x, y) = f.center, ((q[i][0] + q[(i + 1) % 4][0]) / 2, (q[i][1] + q[(i + 1) % 4][1]) / 2)
        way = math.degrees(math.atan2(y - cy, x - cx)) % 180
        self.setCursor((c.SizeHorCursor, c.SizeFDiagCursor, c.SizeVerCursor, c.SizeBDiagCursor)[round(way / 45) % 4])

    # ---------- myš ----------
    def mousePressEvent(self, ev):
        self.setFocus()
        if self.pan_press(ev) or self.pil is None:
            return
        p = ev.position()
        x, y = self.to_doc(p)
        if ev.button() == Qt.MouseButton.RightButton:
            over = self._under(x, y)
            self.at = x, y
            if over is not None:
                self.select(over.id)
            self.menu.emit(ev.globalPosition().toPoint())
            return
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        part = None if self.draw_new else self._part(p)
        if part is not None:
            f = self.frame()
            q = f.quad[part[1]]
            off = (0.0, 0.0) if part[0] == 'strana' else (q[0] - x, q[1] - y)      # chycený roh neposkočí pod ukazatel
            self._grab = (part[0], part[1], f, p, off)
            return
        over = None if self.draw_new else self._under(x, y)
        self._grab = ('novy' if over is None else 'posun', 0, over, p, (x, y))
        if over is not None:
            self.select(over.id)

    def mouseMoveEvent(self, ev):
        if self.pan_move(ev):
            return
        p = ev.position()
        x, y = self.at = self.to_doc(p)
        self._pos = p
        if self._grab is None:
            part = None if self.draw_new or self.pil is None else self._part(p)
            over = self._under(x, y)
            hot = part, over.id if over else 0
            if hot != self._hot:
                self._hot = hot
                self._cursor(part, over)
                self.update()
            return
        kind, i, f, start, off = self._grab
        if self.ghost is None and kind in ('posun', 'novy') and _far(p, start) < START:
            return
        mods = ev.modifiers()
        if kind == 'roh':
            self.ghost = f.with_corner(i, x + off[0], y + off[1], free=bool(mods & Qt.KeyboardModifier.ControlModifier))
        elif kind == 'strana':
            self.ghost = f.with_side(i, x, y)
        elif kind == 'posun':
            self.ghost = f.moved(x - off[0], y - off[1])
        elif kind == 'natoceni':
            cx, cy = f.center
            foot = (f.quad[0][0] + f.quad[1][0]) / 2, (f.quad[0][1] + f.quad[1][1]) / 2
            turn = math.degrees(math.atan2(y - cy, x - cx) - math.atan2(foot[1] - cy, foot[0] - cx))
            self.ghost = f.tilted((turn + 180) % 360 - 180)
        else:
            self.ghost = oldphoto.box(*off, x, y)
        name = i + 1 if kind == 'roh' else oldphoto.STRANY[i]
        self.said.emit(NOTE[kind].format(name, self.ghost.angle))
        self._cursor((kind, i) if kind in ('roh', 'strana', 'natoceni') else None, None if kind == 'novy' else self.ghost)
        self.dragged.emit(self.ghost)
        self.update()

    def mouseReleaseEvent(self, ev):
        if self.pan_release(Qt.CursorShape.CrossCursor) or ev.button() != Qt.MouseButton.LeftButton or self._grab is None:
            return
        kind, i, f, start, off = self._grab
        new, self.ghost, self._grab = self.ghost, None, None
        self.said.emit('')
        if new is None:
            if kind == 'novy' and not self.draw_new:
                self.select(0)
                self.asked.emit(*off)
            self.draw_new = False
        elif kind == 'novy':
            self.draw_new = False
            self.add(new.quad, snap=not ev.modifiers() & Qt.KeyboardModifier.AltModifier)
        else:
            text = {'roh': 'Posun rohu', 'strana': 'Posun strany', 'posun': 'Posun rámečku', 'natoceni': 'Natočení rámečku'}[kind]
            if not self.put(new, text):
                self.dragged.emit(None)
        self._hot = None
        self.update()

    def mouseDoubleClickEvent(self, ev):
        """Dvojklik přiblíží fotku, dvojklik vedle ukáže celý sken."""
        if ev.button() != Qt.MouseButton.LeftButton or self.pil is None:
            return
        f = self._under(*self.to_doc(ev.position()))
        self._grab = None
        self.fit() if f is None else self.show_frame(f)

    def add(self, quad, snap=True):
        """Nový rámeček podle čtyř rohů, přitažený na hrany fotky, když tam nějaké jsou."""
        sides = (0.0,) * 4
        if snap and self.scene is not None:
            shot = self.scene.snap(quad)
            quad, sides = shot.quad, shot.sides
        f = oldphoto.Frame(tuple(quad), tuple(sides), hand=True)
        if min(f.size) < 4 * oldphoto.SMALL:
            self.said.emit('Tak malý rámeček by z fotky nic neuložil.')
            return
        rest = tuple(g for g in self.frames if not g.whole)      # rámeček kolem celého skenu byl jen z nouze
        self.sel = f.id
        self.step.emit('Nový rámeček', oldphoto.in_order([*rest, f], self.size_), False)
        self.picked.emit(f.id)

    def show_frame(self, f):
        xs, ys = [p[0] for p in f.quad], [p[1] for p in f.quad]
        self.fit((min(xs), min(ys), max(xs), max(ys)), margin=60)

    # ---------- klávesnice ----------
    def keyPressEvent(self, ev):
        k, f = ev.key(), self.frame()
        way = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}.get(k)
        if k == Qt.Key.Key_Escape and (self._grab is not None or self.draw_new):
            self.cancel()
            self.dragged.emit(None)
        elif self.pan_key(ev):
            pass
        elif way and f is not None:
            n = 10 if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            if ev.modifiers() & Qt.KeyboardModifier.ControlModifier:         # Ctrl+šipky do stran: natočení po desetině stupně
                self.put(f.tilted(.1 * n * way[0]), 'Natočení rámečku', True)
            else:
                self.put(f.moved(n * way[0], n * way[1]), 'Posun rámečku', True)
        else:
            super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev):
        self.pan_key(ev, Qt.CursorShape.CrossCursor)
        super().keyReleaseEvent(ev)

    def leaveEvent(self, ev):
        self._hot = None
        self.update()
        super().leaveEvent(ev)

    # ---------- kreslení ----------
    def color(self, f):
        if not f.on:
            return HOTOVO if f.id in self.saved else SEDA
        return MODRA if f.hand else ZLUTA if f.doubt else ZELENA

    def meaning(self, f):
        """Slova k barvě, do vysvětlivek."""
        if not f.on:
            return 'uložená' if f.id in self.saved else 'neuloží se'
        return 'upravená' if f.hand else 'ke kontrole' if f.doubt else 'jistý okraj'

    def paintEvent(self, _ev):
        p, dpr = QPainter(self), self.devicePixelRatioF()
        p.fillRect(self.rect(), QColor(58, 58, 62))
        if self.pil is None:
            return
        w, h = self.size_
        page = QRectF(0, 0, w, h)
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(self.off)
        p.scale(self.zoom, self.zoom)
        self.paint_background(p, page, dpr)
        self._paint_sharp(p, dpr)
        p.restore()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frames = [self.ghost if self.ghost is not None and f.id == self.ghost.id else f for f in self.frames]
        if self.shown is not None:
            frames = frames[:self.shown]
        if self.look:
            p.setPen(QPen(QColor(CERVENA.red(), CERVENA.green(), CERVENA.blue(), 150), 1.4))
            for q in self.look:
                p.drawPolygon(QPolygonF(self._view(q)))
        elif self.frames:
            self._paint_shade(p, page, frames)
        for n, f in enumerate(frames, 1):
            self._paint_frame(p, f, n)
        if self.ghost is not None and self.ghost.id not in {f.id for f in frames}:
            p.setPen(QPen(MODRA, 2, Qt.PenStyle.DashLine))
            p.drawPolygon(QPolygonF(self._view(self.ghost.quad)))
        if self.ghost is not None and self._grab is not None and self._grab[0] in ('roh', 'strana', 'novy'):
            self._paint_lens(p, dpr)

    def _paint_sharp(self, p, dpr):
        """Při přiblížení je obraz na plátně hrubý: viditelná část se vezme z plného skenu."""
        k = self.zoom * dpr
        if not self._mips or k * self.size_[0] < 1.05 * self._mips[0].width():
            return
        (x0, y0), (x1, y1) = self.to_doc(QPointF(0, 0)), self.to_doc(QPointF(self.width(), self.height()))
        box = max(0, math.floor(x0)), max(0, math.floor(y0)), min(self.size_[0], math.ceil(x1)), min(self.size_[1], math.ceil(y1))
        if box[2] <= box[0] or box[3] <= box[1]:
            return
        pm = self._cut(box, max(1, int(1 / k)))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, k < 3)
        p.drawPixmap(QRectF(box[0], box[1], box[2] - box[0], box[3] - box[1]), pm, QRectF(pm.rect()))

    def _cut(self, box, n):
        """Výřez plného skenu zmenšený n×; poslední si plátno pamatuje, ať se při tažení nepočítá znovu."""
        if self._tile is None or self._tile[0] != (box, n):
            from ...core.imageio import to_display
            part = self.pil.crop(box)
            part.info = {k: v for k, v in self.pil.info.items() if k == 'icc_profile'}
            self._tile = (box, n), QPixmap.fromImage(pil_to_qimage(to_display(part.reduce(n) if n > 1 else part)))
        return self._tile[1]

    def _paint_shade(self, p, page, frames):
        """Ztmaví všechno, co se neuloží."""
        path = QPainterPath()
        path.addRect(QRectF(self.to_view(0, 0), self.to_view(page.width(), page.height())))
        keep = QPainterPath()
        for f in frames:
            if f.on:
                one = QPainterPath()
                one.addPolygon(QPolygonF(self._view((*f.quad, f.quad[0]))))
                keep = keep.united(one)
        p.fillPath(path.subtracted(keep), QColor(15, 15, 20, 96))

    def _paint_frame(self, p, f, n):
        q, col, mine = self._view(f.quad), self.color(f), f.id == self.sel
        hot = self._hot is not None and self._hot[1] == f.id
        for i in range(4):
            pen = QPen(col, 3.2 if mine else 2.6 if hot else 2)
            if f.on and not f.hand and not f.whole and f.sides[i] < oldphoto.SURE:
                pen.setDashPattern([4, 3])
            p.setPen(QPen(QColor(0, 0, 0, 90), pen.widthF() + 2))        # tmavý lem, ať je čára vidět i na světlé fotce
            p.drawLine(q[i], q[(i + 1) % 4])
            p.setPen(pen)
            p.drawLine(q[i], q[(i + 1) % 4])
        self._paint_badge(p, f, n, q, col)
        if f.turn or mine:                                       # která strana bude ve výsledku nahoře
            i = -f.turn % 4
            a, b, mid = q[i], q[(i + 1) % 4], self.to_view(*f.center)
            foot = (a + b) / 2
            far = math.hypot(foot.x() - mid.x(), foot.y() - mid.y()) or 1
            up = (foot - mid) / far
            side = QPointF(-up.y(), up.x())
            tip = foot - up * 8
            p.setPen(QPen(QColor(0, 0, 0, 120), 1))
            p.setBrush(col)
            p.drawPolygon(QPolygonF([tip, tip - up * 13 + side * 9, tip - up * 13 - side * 9]))
            p.setBrush(Qt.BrushStyle.NoBrush)
        if mine:
            self._paint_handles(p, f, q)

    def _paint_badge(self, p, f, n, q, col):
        """Číslo fotky v levém horním rohu; uložená má fajfku."""
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(14)
        p.setFont(font)
        text = f'{n} ✓' if f.id in self.saved else str(n)
        w = p.fontMetrics().horizontalAdvance(text) + 12
        mid = sum((v.x() for v in q)) / 4, sum((v.y() for v in q)) / 4
        r = QRectF(0, 0, w, 20)
        far = math.hypot(mid[0] - q[0].x(), mid[1] - q[0].y()) or 1
        r.moveCenter(QPointF(q[0].x() + (mid[0] - q[0].x()) / far * 26, q[0].y() + (mid[1] - q[0].y()) / far * 26))
        p.setPen(QPen(QColor(255, 255, 255, 200), 1))
        p.setBrush(col)
        p.drawRoundedRect(r, 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(0, 0, 0) if col == ZLUTA else QColor(255, 255, 255))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
        if self.work and self.work[0] == f.id:                   # právě se ukládá: ukazatel pod číslem
            rail = QRectF(r.left(), r.bottom() + 5, 64, 7)
            p.setPen(QPen(QColor(255, 255, 255), 1))
            p.setBrush(QColor(30, 30, 34))
            p.drawRoundedRect(rail, 3, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(CERVENA)
            p.drawRoundedRect(rail.adjusted(1.5, 1.5, -1.5 - (rail.width() - 9) * (1 - self.work[1]), -1.5), 2, 2)
            p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_handles(self, p, f, q):
        foot, top = self._stem(f)
        p.setPen(QPen(QColor(255, 255, 255), 1.5))
        p.drawLine(foot, top)
        p.setPen(QPen(QColor(20, 20, 20), 1.2))
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(top, 6.5, 6.5)
        for i in range(4):
            a, b = q[i], q[(i + 1) % 4]
            far = _far(a, b)
            if far > 60:                                         # úchyt uprostřed strany
                mid, way = (a + b) / 2, (b - a) / far
                p.setPen(QPen(QColor(20, 20, 20), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(mid - way * 9, mid + way * 9)
                p.setPen(QPen(QColor(255, 255, 255), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(mid - way * 9, mid + way * 9)
                p.setPen(QPen(QColor(20, 20, 20), 1.2))
            p.drawRect(QRectF(a.x() - 5, a.y() - 5, 10, 10))
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_lens(self, p, dpr):
        """Lupa nad tím, co se právě táhne: je v ní vidět, jestli čára leží na kraji fotky."""
        kind, i = self._grab[:2]
        k = min(8.0, max(1.0, 4 * self.zoom))
        if k < 1.8 * self.zoom:
            return                                               # přiblížené plátno ukáže totéž
        q = self.ghost.quad
        x, y = q[i] if kind == 'roh' else self.at
        if kind == 'strana':                                     # bod na čáře nejblíž ukazateli
            (ax, ay), (bx, by) = q[i], q[(i + 1) % 4]
            t = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
            x, y = ax + t * (bx - ax), ay + t * (by - ay)
        mid = QPointF(self._pos)
        mid += QPointF(LENS + 40 if mid.x() < self.width() / 2 else -LENS - 40, LENS + 40 if mid.y() < self.height() / 2 else -LENS - 40)
        r = LENS / k
        box = QRect(math.floor(x - r), math.floor(y - r), math.ceil(2 * r) + 1, math.ceil(2 * r) + 1)
        from ...core.imageio import to_display
        part = to_display(self.pil.crop((box.left(), box.top(), box.right() + 1, box.bottom() + 1)))
        p.save()
        round_ = QPainterPath()
        round_.addEllipse(mid, LENS, LENS)
        p.setClipPath(round_)
        p.fillPath(round_, QColor(58, 58, 62))
        p.translate(mid)
        p.scale(k, k)
        p.translate(-x, -y)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, k * dpr < 3)
        p.drawImage(QRectF(box), pil_to_qimage(part))
        p.setPen(QPen(QColor(255, 255, 255, 220), 2.4 / k))
        p.drawPolygon(QPolygonF([QPointF(*v) for v in q]))
        p.setPen(QPen(MODRA, 1.2 / k))
        p.drawPolygon(QPolygonF([QPointF(*v) for v in q]))
        p.restore()
        p.setPen(QPen(QColor(20, 20, 20), 3))
        p.drawEllipse(mid, LENS, LENS)
        p.setPen(QPen(QColor(255, 255, 255), 1.4))
        p.drawEllipse(mid, LENS, LENS)


def _far(a, b):
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def _off(p, a, b):
    """Vzdálenost bodu od úsečky."""
    way = b - a
    n = way.x() ** 2 + way.y() ** 2
    t = 0.0 if not n else max(0.0, min(1.0, QPointF.dotProduct(p - a, way) / n))
    return _far(p, a + way * t)
