"""Nástroje plátna výkresu: čára, lomená čára, obdélník, kružnice, oblouk, text, kóta, komentář, měření, ořez, vzor.
Výběr a úchopy jsou ve `vekselect`.

Kreslit jde klikáním i tažením. Při kreslení stačí napsat číslo: délka, `délka<úhel`, u obdélníku `šířka x výška`.
"""
import math
import re
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF

from ...core import vekedit, vekgeo as geo
from ...core.vektor import DIMS, NOTES, TEXT, Shape, number
from .vekcanvas import SEL, label
from .vekpaint import fit_text

CROSS = Qt.CursorShape.CrossCursor


def parse(text):
    """'1500' → (1500, '', 0); '1500<45' → (1500, '<', 45); '300x200' → (300, 'x', 200). None, když to není číslo."""
    m = re.fullmatch(r'\s*(-?[\d.,\s]+?)\s*(?:([<x×*])\s*(-?[\d.,\s]+?))?\s*°?\s*', text or '')
    try:
        return (number(m[1]), '<' if m[2] == '<' else 'x' if m[2] else '', number(m[3]) if m[3] else 0.0) if m else None
    except ValueError:
        return None


def rewrite(c, i, text):
    """Nový obsah textu, kóty nebo komentáře. Prázdný text z předlohy = zase obrys písma, prázdný komentář zmizí."""
    s = c.d.shapes.get(i)
    if s is None or text == s.text:
        return
    if s.kind == 'text' and text and not s.text and s.cut:
        c.do(f'Přepsaný text: {text[:30]}', {i: fit_text(s, text)})
    elif s.kind == 'text' and not text and s.cut in c.d.origin_cuts():
        c.do('Text zpět na písmo z předlohy', {i: replace(c.d.origin_cuts()[s.cut], id=i)})
    elif not text and s.kind != 'kota':
        c.do('Smazaný text' if s.kind == 'text' else 'Smazaný komentář', {i: None})
    else:
        what = {'text': 'Upravený text', 'kota': 'Přepsaná kóta', 'poznamka': 'Upravený komentář'}[s.kind]
        c.do(f'{what}: {text[:30]}' if text else 'Kóta podle skutečné délky', {i: replace(s, text=text)})


class Tool:
    key, hint, cursor = '', '', CROSS
    base = None                                                  # odkud se počítá délka, kolmice a směr
    skip = ()                                                    # tvary, na které se nepřichytává
    shift = (0.0, 0.0)                                           # o kolik uživatel chytil vedle bodu, který táhne

    def __init__(self, canvas):
        self.c, self.now = canvas, None

    def press(self, p, ev):
        pass

    def move(self, p, ev):
        self.now = p

    def release(self, p, ev):
        pass

    def double(self, p, ev):
        return self.finish()

    def typed(self, text):
        return False

    def finish(self):
        """Pravé tlačítko, Enter, dvojklik: True, když bylo co dokončit."""
        return False

    def cancel(self):
        """Esc: True, když bylo co zrušit."""
        busy, self.base = self.base is not None, None
        return busy

    def stop(self):
        self.base = None

    def quiet(self):
        return False

    def paint(self, p):
        pass

    # ---------- pomoc pro kreslení ----------
    def rubber(self, p, a, b, text=''):
        va, vb = self.c.to_view(*a), self.c.to_view(*b)
        p.setPen(QPen(SEL, 1.6))
        p.drawLine(va, vb)
        if self.c.entry is None:
            label(p, vb + QPointF(14, 22), text or self.measure(a, b))

    def measure(self, a, b):
        return f'{self.c.d.label(geo.dist(a, b))}   {geo.angle(a, b):.1f}°'.replace('.', ',')


# ---------- kreslení ----------
class DrawTool(Tool):
    """Základ: první bod kliknutím, další klikáním, tažením nebo napsáním délky."""

    def __init__(self, canvas):
        super().__init__(canvas)
        self.down = None

    def press(self, p, ev):
        self.down = ev.position()
        if self.base is None:
            self.base = self.now = p
            self.begin(p)
        else:
            self.down = None
            self.next(p)

    def release(self, p, ev):
        if self.down is not None and (ev.position() - self.down).manhattanLength() > 10:
            self.next(p)
            self.finish()
        self.down = None

    def begin(self, p):
        pass

    def next(self, p):
        pass

    def finish(self):
        busy, self.base = self.base is not None, None
        return busy

    def typed(self, text):
        q = parse(text)
        if self.base is None or q is None or q[1] == 'x' or q[0] <= 0:
            return False
        deg = q[2] if q[1] == '<' else geo.angle(self.base, self.now or self.base)
        self.next(geo.polar(self.base, self.c.d.pixels(q[0]), deg))
        return True

    def look(self, **k):
        return {**self.c.style, **k}


class LineTool(DrawTool):
    key = 'cara'
    hint = ('Čára: klik na začátek a na konec, další klik navazuje. Napsané číslo = délka, 1500<45 = délka a úhel. '
            'Esc nebo pravé tlačítko končí.')

    def next(self, p):
        if geo.dist(self.base, p) > .01:
            self.c.do('Nakreslená čára', [Shape('cara', (self.base, p), **self.look())])
            self.base = p

    def paint(self, p):
        if self.base and self.now:
            self.rubber(p, self.base, self.now)


class PolyTool(DrawTool):
    key, hint = 'lomena', 'Lomená čára: klikat body, klik na první bod ji uzavře, Enter nebo pravé tlačítko ukončí.'

    def begin(self, p):
        self.pts = [p]

    def next(self, p):
        if geo.dist(self.pts[-1], p) < .01:
            return
        if len(self.pts) > 2 and geo.dist(self.pts[0], p) * self.c.zoom < 6:
            self.close(True)
            return
        self.pts.append(p)
        self.base = p

    def release(self, p, ev):
        self.down = None

    def close(self, closed):
        pts, self.base = self.pts, None
        if len(pts) > 1:
            kind = 'cara' if len(pts) == 2 else 'lomena'
            self.c.do('Nakreslená lomená čára', [Shape(kind, tuple(pts), closed=closed, **self.look())])

    def finish(self):
        if self.base is None:
            return False
        self.close(False)
        return True

    def paint(self, p):
        if self.base and self.now:
            p.setPen(QPen(SEL, 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(QPolygonF([self.c.to_view(*q) for q in self.pts]))
            self.rubber(p, self.base, self.now)


class RectTool(DrawTool):
    key, hint = 'obdelnik', 'Obdélník: dva protější rohy, nebo napsat rozměry 300x200. Shift = čtverec.'

    def next(self, p):
        (x0, y0), (x1, y1) = self.base, p
        self.base = None
        if abs(x1 - x0) > .1 and abs(y1 - y0) > .1:
            self.c.do('Nakreslený obdélník', [Shape('lomena', ((x0, y0), (x1, y0), (x1, y1), (x0, y1)), closed=True, **self.look())])

    def typed(self, text):
        q = parse(text)
        if self.base is None or q is None or q[1] == '<' or q[0] <= 0 or q[1] and q[2] <= 0:
            return False
        w, h = self.c.d.pixels(q[0]), self.c.d.pixels(q[2] if q[1] else q[0])
        x, y = self.now or self.base
        self.next((self.base[0] + (w if x >= self.base[0] else -w), self.base[1] + (h if y >= self.base[1] else -h)))
        return True

    def paint(self, p):
        if self.base and self.now:
            a, b = self.c.to_view(*self.base), self.c.to_view(*self.now)
            p.setPen(QPen(SEL, 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(a, b).normalized())
            w, h = abs(self.now[0] - self.base[0]), abs(self.now[1] - self.base[1])
            label(p, b + QPointF(14, 22), f'{self.c.d.label(w)} × {self.c.d.label(h)}')


class CircleTool(DrawTool):
    key, hint = 'kruznice', 'Kružnice: střed a pak okraj, nebo napsat poloměr.'

    def next(self, p):
        r, c = geo.dist(self.base, p), self.base
        self.base = None
        if r > .1:
            self.c.do('Nakreslená kružnice', [Shape('kruh', (c,), r=r, **self.look())])

    def paint(self, p):
        if self.base and self.now:
            r = geo.dist(self.base, self.now)
            p.setPen(QPen(SEL, 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(self.c.to_view(*self.base), r * self.c.zoom, r * self.c.zoom)
            label(p, self.c.to_view(*self.now) + QPointF(14, 22), f'r = {self.c.d.label(r)}')


def arc3(a, b, m):
    """Oblouk z a do b přes m, nebo None (body v přímce): (střed, r, od, do)."""
    d = 2 * (a[0] * (b[1] - m[1]) + b[0] * (m[1] - a[1]) + m[0] * (a[1] - b[1]))
    if abs(d) < 1e-6:
        return None
    sa, sb, sm = (p[0] ** 2 + p[1] ** 2 for p in (a, b, m))
    c = ((sa * (b[1] - m[1]) + sb * (m[1] - a[1]) + sm * (a[1] - b[1])) / d,
         (sa * (m[0] - b[0]) + sb * (a[0] - m[0]) + sm * (b[0] - a[0])) / d)
    qa, qb, qm = (math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) for p in (a, b, m))
    if (qm - qa) % 360 > (qb - qa) % 360:
        qa, qb = qb, qa
    return c, geo.dist(a, c), qa, qa + ((qb - qa) % 360 or 360)


class ArcTool(DrawTool):
    key, hint = 'oblouk', 'Oblouk: začátek, konec a pak bod, kterým prochází.'

    def begin(self, p):
        self.pts = [p]

    def next(self, p):
        self.pts.append(p)
        if len(self.pts) == 3:
            q, self.base = arc3(*self.pts), None
            if q:
                self.c.do('Nakreslený oblouk', [Shape('oblouk', (q[0],), r=q[1], a0=q[2], a1=q[3], **self.look())])

    def release(self, p, ev):
        self.down = None

    def paint(self, p):
        if not (self.base and self.now):
            return
        q = arc3(*self.pts, self.now) if len(self.pts) == 2 else None
        if q is None:
            self.rubber(p, self.pts[0], self.now)
            return
        s = Shape('oblouk', (q[0],), r=q[1], a0=q[2], a1=q[3])
        n = 40
        p.setPen(QPen(SEL, 1.6))
        p.drawPolyline(QPolygonF([self.c.to_view(*geo.arc_point(s, s.a0 + (s.a1 - s.a0) * i / n)) for i in range(n + 1)]))
        label(p, self.c.to_view(*self.now) + QPointF(14, 22), f'r = {self.c.d.label(s.r)}')


class TextTool(Tool):
    key, hint, cursor = 'text', 'Text: klik na místo a psát. Enter potvrdí, Shift+Enter je nový řádek.', Qt.CursorShape.IBeamCursor

    def press(self, p, ev):
        c, size = self.c, self.c.text_size

        def done(t):
            if t:
                c.do(f'Nový text: {t[:30]}', [Shape('text', (p,), layer=TEXT, size=size, text=t, color=c.style.get('color', ''))],
                     select=True)
        c.edit_text('', *p, size, done)


class NoteTool(Tool):
    key, hint = 'poznamka', 'Komentář: klik na místo a napsat, co je potřeba doplnit nebo ověřit.'

    def press(self, p, ev):
        c = self.c

        def done(t):
            if t:
                c.do(f'Komentář: {t[:30]}', [Shape('poznamka', (p,), layer=NOTES, size=c.text_size, text=t)])
        c.edit_text('', p[0] + c.text_size, p[1], c.text_size, done)


class DimTool(Tool):
    key, hint = 'kota', 'Kóta: klik na čáru, nebo na dva body, a potom kam kótu umístit.'

    def __init__(self, canvas):
        super().__init__(canvas)
        self.pts = []

    def press(self, p, ev):
        c = self.c
        if len(self.pts) == 2:
            c.do('Nová kóta', [self.shape(p)])
            self.pts, self.base = [], None
            return
        if not self.pts and (c.snap_at is None or c.snap_at[2] in ('na', 'pulka')):
            s = c.d.shapes.get(c.pick(*c.to_doc(ev.position())))
            if s is not None and s.kind in ('cara', 'lomena'):
                self.pts = list(min(geo.segments(s), key=lambda q: geo.dist(p, geo.on_segment(p, *q))))
                self.base, self.now = self.pts[0], p
                return
        if not self.pts or geo.dist(self.pts[0], p) > .1:
            self.pts.append(p)
            self.base = p

    def shape(self, p):
        (x1, y1), (x2, y2) = self.pts
        s = Shape('kota', (self.pts[0], self.pts[1]), layer=DIMS, size=.85 * self.c.text_size, w=max(1.0, .5 * self.c.style.get('w', 2)))
        off = geo.set_point(s, 'odsun', *p).off
        return replace(s, off=off if abs(off) * self.c.zoom > 3 else 0.0)

    def typed(self, text):
        return False

    def cancel(self):
        busy, self.pts, self.base = bool(self.pts), [], None
        return busy

    stop = finish = cancel

    def quiet(self):
        return len(self.pts) == 2

    def paint(self, p):
        if len(self.pts) == 2 and self.now:
            c = self.c
            p.save()
            c._world(p)
            c.pt.draw(p, self.shape(self.now), 1 / c.zoom, SEL)
            p.restore()
        elif self.pts and self.now:
            self.rubber(p, self.pts[0], self.now)


class MeasureTool(DrawTool):
    key, hint = 'mereni', 'Měření: dva body. Ukáže délku, úhel a rozdíl vodorovně a svisle; do výkresu nic nepřidá.'

    def __init__(self, canvas, done=None):
        super().__init__(canvas)
        self.kept, self.done = None, done

    def begin(self, p):
        self.kept = None

    def next(self, p):
        a, self.base = self.base, None
        self.kept = a, p
        d = self.c.d
        self.c.said.emit(f'Délka {self.measure(a, p)}   vodorovně {d.label(abs(p[0] - a[0]))}   svisle {d.label(abs(p[1] - a[1]))}')
        if self.done:
            self.done(a, p)

    def cancel(self):
        busy = self.base is not None or self.kept is not None
        self.base = self.kept = None
        return busy

    def paint(self, p):
        q = (self.base, self.now) if self.base and self.now else self.kept
        if q:
            self.rubber(p, *q)
            p.setBrush(SEL)
            for v in q:
                p.drawEllipse(self.c.to_view(*v), 3, 3)


class CutTool(Tool):
    """Oříznout, protáhnout, rozdělit: klik na čáru."""
    MODES = {'orez': ('Oříznout: klik na kus čáry mezi kříženími ho odstřihne.', vekedit.trim, 'Oříznutá čára'),
             'protahnout': ('Protáhnout: klik blíž ke konci čáry ho dotáhne k první čáře v cestě.', vekedit.extend, 'Protažená čára'),
             'rozdelit': ('Rozdělit: klik na čáru ji v tom místě rozdělí na dvě.', vekedit.split, 'Rozdělená čára')}

    def __init__(self, canvas, key):
        super().__init__(canvas)
        self.key = key
        self.hint, self.fn, self.text = self.MODES[key]

    def move(self, p, ev):
        self.c.hot = self.c.pick(*self.c.to_doc(ev.position()))

    def press(self, p, ev):
        x, y = p if self.key == 'rozdelit' else self.c.to_doc(ev.position())
        i = self.c.pick(*self.c.to_doc(ev.position()))
        new = self.fn(self.c.d, i, x, y) if i else {}
        if new:
            self.c.do(self.text, new)
        else:
            self.c.said.emit('Tady není rovná čára, se kterou by to šlo udělat.')

    def quiet(self):
        return self.key != 'rozdelit'


class SampleTool(Tool):
    """Rámeček kolem vzoru, který se má ve výkresu najít; klik na nalezené místo ho vyřadí nebo vrátí."""
    key, hint = 'vzor', 'Najít podobné: rámečkem označit jeden výskyt (značku, součástku, okno). Klik na nalezené místo ho vyřadí nebo vrátí.'

    def __init__(self, canvas, done=None, pick=None):
        super().__init__(canvas)
        self.done, self.pick, self.from_ = done, pick, None

    def press(self, p, ev):
        self.from_ = self.now = self.c.to_doc(ev.position())

    def move(self, p, ev):
        self.now = self.c.to_doc(ev.position())

    def release(self, p, ev):
        if self.from_ is None:
            return
        (x0, y0), (x1, y1), self.from_ = self.from_, self.now, None
        if min(abs(x1 - x0), abs(y1 - y0)) * self.c.zoom >= 6:
            self.done(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        else:
            self.pick(x1, y1)

    def cancel(self):
        busy, self.from_ = self.from_ is not None, None
        return busy

    def quiet(self):
        return True

    def paint(self, p):
        if self.from_:
            p.setPen(QPen(QColor(200, 0, 160), 2))
            p.setBrush(QColor(200, 0, 160, 30))
            p.drawRect(QRectF(self.c.to_view(*self.from_), self.c.to_view(*self.now)).normalized())


TOOLS = {t.key: t for t in (LineTool, PolyTool, RectTool, CircleTool, ArcTool, TextTool, DimTool, NoteTool, MeasureTool)}


def make(canvas, key):
    if key == 'vyber':
        from .vekselect import SelectTool
        return SelectTool(canvas)
    return CutTool(canvas, key) if key in CutTool.MODES else TOOLS[key](canvas)


def hint(key):
    from .vekselect import SelectTool
    return CutTool.MODES[key][0] if key in CutTool.MODES else (SelectTool if key == 'vyber' else TOOLS[key]).hint
