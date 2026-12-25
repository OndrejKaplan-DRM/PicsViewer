"""Výběr na plátně výkresu: klik, rámeček, posun, úchopy bodů a stran, zvětšení a otočení výběru za rámeček."""
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen

from ...core import vekedit, vekgeo as geo
from ...core.vekkolmo import Wires
from ...core.vektor import KINDS, fmt, many
from .vekcanvas import SEL, label
from .vektools import Tool

ARROW = Qt.CursorShape.ArrowCursor
PAD, ARM = 7, 24                                                 # odsazení rámečku a délka ramínka k otáčení (body obrazovky)
CORNERS = ((0, 1), (2, 1), (2, 3), (0, 3))                       # rohy rámečku jako indexy do (x0, y0, x1, y1)


def name(s):
    return 'obdélník' if geo.is_rect(s) else KINDS[s.kind]


class SelectTool(Tool):
    key, cursor = 'vyber', ARROW
    hint = 'Klik vybere, tažení posune, tažení po ploše vybere víc (doleva i to, co rámeček jen protne). Dvojklik přepíše text.'

    def __init__(self, canvas):
        super().__init__(canvas)
        self.mode, self.what, self.new, self.start, self.from_ = '', None, {}, None, None
        self.say, self._box, self.wires = '', (None, None), None

    # ---------- úchopy ----------
    def shapes(self):
        c = self.c
        return [c.d.shapes[i] for i in c.sel if i in c.d.shapes and i not in c.hidden]

    def box(self):
        """Rámeček s rohy a otáčením: pro víc tvarů, text a uzavřený tvar. (x0, y0, x1, y1) ve výkresu, nebo None."""
        key = self.c.rev, frozenset(self.c.sel), len(self.c.hidden)
        if key != self._box[0]:
            s = self.shapes()
            framed = len(s) > 1 or s and (s[0].kind == 'text' or s[0].kind == 'lomena' and s[0].closed)
            self._box = key, geo.bounds(s) if framed else None
        return self._box[1]

    def frame(self):
        b = self.box()
        return None if b is None else QRectF(self.c.to_view(b[0], b[1]), self.c.to_view(b[2], b[3])).adjusted(-PAD, -PAD, PAD, PAD)

    def grips(self):
        """[(místo na obrazovce, číslo tvaru nebo 0 = celý výběr, co)]"""
        c, s, r = self.c, self.shapes(), self.frame()
        out = []
        if len(s) == 1 and s[0].kind != 'text':                  # krátká strana úchop nemá, ať zbude místo na posun
            sides = geo.segments(s[0]) if s[0].kind == 'lomena' else []
            out = [(c.to_view(x, y), s[0].id, what) for x, y, what in geo.grips(s[0])
                   if not isinstance(what, tuple) or geo.dist(*sides[what[1]]) * c.zoom > 44]
        if r is not None:
            if len(s) > 1 or s[0].kind == 'text':
                out += [(p, 0, n) for n, p in enumerate((r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()))]
            out.append((QPointF(r.center().x(), r.top() - ARM), 0, 'otoc'))
        return out

    def grip_at(self, pos):
        near = [(QLineF(v, pos).length(), i, what) for v, i, what in self.grips()]
        near = [q for q in near if q[0] <= 8]
        return min(near, key=lambda q: q[0] + 3 * (q[2] == 'stred'))[1:] if near else None

    # ---------- myš ----------
    def press(self, p, ev):
        c, self.start = self.c, ev.position()
        x, y = c.to_doc(ev.position())
        self.new = {}
        more = bool(ev.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier))
        g = None if more else self.grip_at(ev.position())
        if g and g[0] == 0:
            self._grab_frame(g[1], x, y)
            return
        if g and g[1] != 'stred':
            self._grab_point(*g, x, y)
            return
        i = c.pick(x, y) or (g[0] if g else 0)
        if not i:
            self.mode, self.from_, self.now = 'ramecek', (x, y), (x, y)
            if not more:
                c.select([])
            return
        if more:
            group = c.d.group_of({i})
            c.sel = c.sel - group if i in c.sel else c.sel | group
            c.selected.emit()
            return
        if i not in c.sel:
            c.select([i])
        near = c.snap(x, y)                                      # chycený bod se pak umí přesně položit na jiný
        self.mode, self.from_ = 'posun', near[:2] if near else (x, y)
        self.shift = self.from_[0] - x, self.from_[1] - y
        self.skip = self._company(c.sel)
        self.base = None

    def _company(self, ids):
        """Vybrané tvary a co jde s nimi: na ty se nepřichytává. Zapnuté kolmé přívody se k tažení připraví předem."""
        self.wires = Wires(self.c.d, ids) if self.c.square else None
        return set(ids) | {q[0] for q in vekedit.attached(self.c.d, ids)}

    def _grab_point(self, i, what, x, y):
        s = self.c.d.shapes[i]
        self.mode, self.what = 'uchop', (i, what)
        self.base = s.pts[0]
        if isinstance(what, int) and len(s.pts) > 1:
            self.base = s.pts[(what + 2) % 4] if geo.is_rect(s) else s.pts[what - 1]
        self.skip = self._company({i})
        at = next(q for q in geo.grips(s) if q[2] == what)
        self.shift = at[0] - x, at[1] - y

    def _grab_frame(self, what, x, y):
        b = self.box()
        self.what, self.skip = what, self._company(self.c.sel)
        if what == 'otoc':
            self.mode, self.from_ = 'otoceni', ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            self.turn0 = geo.angle(self.from_, (x, y))
        else:
            i, j = CORNERS[what]
            self.mode, self.from_, self.corner = 'velikost', (b[2 - i], b[4 - j]), (b[i], b[j])
            self.shift = b[i] - x, b[j] - y

    def move(self, p, ev):
        c = self.c
        if not self.mode:
            pos = ev.position()
            g = self.grip_at(pos)
            c.hot = 0 if g else c.pick(*c.to_doc(pos))
            shape = {0: Qt.CursorShape.SizeFDiagCursor, 1: Qt.CursorShape.SizeBDiagCursor, 2: Qt.CursorShape.SizeFDiagCursor,
                     3: Qt.CursorShape.SizeBDiagCursor, 'otoc': Qt.CursorShape.PointingHandCursor}.get(g[1]) if g and not g[0] else None
            c.setCursor(shape or (Qt.CursorShape.SizeAllCursor if g or c.hot and c.hot in c.sel else ARROW))
            return
        if self.mode == 'ramecek':
            self.now = c.to_doc(ev.position())
            return
        if (ev.position() - self.start).manhattanLength() < 4 and not self.new:
            return
        alone, self.now = bool(ev.modifiers() & Qt.KeyboardModifier.AltModifier), p
        if self.mode == 'posun':
            self.base, by = self.from_, (p[0] - self.from_[0], p[1] - self.from_[1])
            self.new = self.wires.move(*by) if self.wires and not alone else vekedit.move(c.d, c.sel, *by, alone)
            self.say = self.measure(self.from_, p)
        elif self.mode == 'uchop':
            self.new = self._square(vekedit.grip(c.d, *self.what, *p, alone), alone)
            self.say = self._grip_text(self.new.get(self.what[0]) or c.d.shapes[self.what[0]])
        elif self.mode == 'velikost':
            (x, y), (ox, oy), (cx, cy) = p, self.from_, self.corner
            dx, dy = cx - ox, cy - oy
            k = max(.02, ((x - ox) * dx + (y - oy) * dy) / ((dx * dx + dy * dy) or 1))
            self.new, self.say = self._square(vekedit.resize(c.d, c.sel, k, self.from_, alone), alone), f'{fmt(100 * k, 1)} %'
        else:
            a = (geo.angle(self.from_, c.to_doc(ev.position())) - self.turn0 + 180) % 360 - 180
            near = round(a / 15) * 15                            # po 15°, když je ukazatel blízko nebo se drží Shift
            if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier or abs(a - near) < 2 and c.snap_on:
                a = near
            self.new, self.say = vekedit.turn(c.d, c.sel, a, self.from_, alone), f'{fmt(a, 1)}°'
        c.hidden, c.ghost, c.hot = set(self.new), list(self.new.values()), 0

    def _square(self, new, alone):
        return self.wires.fix(new, slip=True) if self.wires and not alone else new

    def _grip_text(self, s):
        d, what = self.c.d, self.what[1]
        if s.kind in ('kruh', 'oblouk'):
            return f'r = {d.label(s.r)}'
        if geo.is_rect(s):
            return f'{d.label(geo.dist(*s.pts[:2]))} × {d.label(geo.dist(*s.pts[1:3]))}'
        if isinstance(what, tuple):
            return d.label(geo.dist(*geo.segments(s)[what[1]]))
        return self.measure(self.base, self.now)

    def release(self, p, ev):
        c, mode, new, frm, now, turn, k = self.c, self.mode, self.new, self.from_, self.now, self.say, len(self.c.sel)
        self.cancel()
        if mode == 'ramecek':
            (x0, y0), (x1, y1) = frm, now or frm
            if abs(x1 - x0) * c.zoom > 4 or abs(y1 - y0) * c.zoom > 4:
                ids = c.in_box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), x1 < x0)
                c.select(ids, add=bool(ev.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        elif new:
            who = name(c.d.shapes[next(iter(c.sel))]) if k == 1 else many(k, 'tvar', 'tvary', 'tvarů')
            what = {'posun': 'Posun', 'uchop': 'Tažení', 'velikost': f'Velikost {turn}', 'otoceni': f'Otočení o {turn}'}[mode]
            c.do(f'{what}: {who}', new)
            c.selected.emit()

    def double(self, p, ev):
        i = self.c.pick(*p)
        return bool(i) and self.c.edit_shape(i)

    def cancel(self):
        busy = bool(self.mode)
        self.mode, self.new, self.base, self.skip, self.shift, self.wires = '', {}, None, (), (0.0, 0.0), None
        self.c.hidden, self.c.ghost = set(), []
        return busy

    stop = cancel

    def quiet(self):
        return self.mode not in ('posun', 'uchop') or not self.new

    # ---------- kreslení ----------
    def paint(self, p):
        c = self.c
        if self.mode == 'ramecek' and self.now:
            a, b = c.to_view(*self.from_), c.to_view(*self.now)
            color = QColor(0, 150, 60) if b.x() < a.x() else QColor(SEL)
            p.setPen(QPen(color, 1, Qt.PenStyle.DashLine if b.x() < a.x() else Qt.PenStyle.SolidLine))
            color.setAlpha(30)
            p.setBrush(color)
            p.drawRect(QRectF(a, b).normalized())
            return
        if self.new and self.now:                                # popisek pod tažené tvary, ne přes ně
            b = geo.bounds([self.new[i] for i in c.sel if i in self.new] or list(self.new.values()))
            v = c.to_view(b[2], b[3]) + QPointF(8, 20)
            label(p, QPointF(max(4, min(v.x(), c.width() - 130)), max(16, min(v.y(), c.height() - 10))), self.say)
            return
        if self.mode:
            return
        r = self.frame()
        if r is not None:
            p.setPen(QPen(SEL, 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)
            p.setPen(QPen(SEL, 1))
            p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.top() - ARM))
        for v, _, what in self.grips():
            p.setPen(QPen(Qt.GlobalColor.white, 1))
            p.setBrush(QColor(0, 150, 60) if what == 'otoc' else SEL)
            q = 5 if what == 'otoc' else 3 if isinstance(what, tuple) else 4
            square = QRectF(v.x() - q, v.y() - q, 2 * q, 2 * q)
            p.drawEllipse(square) if what in ('stred', 'otoc') else p.drawRect(square)
