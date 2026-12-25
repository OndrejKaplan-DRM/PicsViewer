"""Kreslení výkresu z vektorů: společné pro plátno editoru, PDF, PNG a tisk. Souřadnice výkresu, měřítko řeší QPainter."""
import math
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPolygonF

from ...core import vekgeo
from ...core.vektor import ASCENT, NOTE_COLOR

FONT = 'Arial'
CAP = Qt.PenCapStyle.RoundCap


def font(size):
    """Písmo ve velikosti 100 bodů a měřítko k němu (malé velikosti by Qt zaokrouhlilo)."""
    f = QFont(FONT)
    f.setPixelSize(100)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f, size / 100


def text_width(text, size):
    f, k = font(size)
    m = QFontMetricsF(f)
    return max((m.horizontalAdvance(t) for t in text.split('\n')), default=0) * k


def fit_text(s, text):
    """Přepsaný text na místo písma z předlohy: stejná výška, a když je předloha širší nebo užší, trochu se jí přizpůsobí."""
    f, _ = font(100)
    r = QFontMetricsF(f).tightBoundingRect(text)
    if '\n' in text or r.height() <= 0 or not s.box_w:
        return replace(s, text=text, box_w=0.0)
    h = s.size * vekgeo.LINE_H
    tall, wide = h / r.height(), s.box_w / max(r.width(), 1)
    over = 1 + min(.1, .5 * s.size / s.box_w)                              # kolik smí text přečnívat; dlouhý řádek skoro nic
    k = min(1.1 * tall, wide) if wide > tall else min(tall, over * wide)   # široké písmo ať nepřeteče přes sousední čáry
    a = math.radians(s.rot)
    dx, dy = -r.left() * k, h / 2 - (100 * ASCENT + r.center().y()) * k
    x, y = s.pts[0]
    return replace(s, text=text, size=round(100 * k, 2), box_w=0.0,
                   pts=((x + dx * math.cos(a) - dy * math.sin(a), y + dx * math.sin(a) + dy * math.cos(a)),))


class Painter:
    """Kreslí tvary; cesty si pamatuje, dokud se tvar nezmění."""

    def __init__(self, drawing):
        self.d, self._cache = drawing, {}

    def reset(self, drawing):
        self.d, self._cache = drawing, {}

    def color(self, s):
        if s.color:
            return QColor(s.color)
        lay = self.d.layer(s.layer)
        return QColor(lay.color if lay else '#000000')

    def path(self, s):
        """Obrys tvaru bez textu (čáry, kružnice, oblouky, obrysy písma)."""
        hit = self._cache.get(s.id)
        if hit is not None and hit[0] is s:
            return hit[1]
        p = QPainterPath()
        if s.kind in ('cara', 'lomena'):
            p.moveTo(*s.pts[0])
            for q in s.pts[1:]:
                p.lineTo(*q)
            if s.closed:
                p.closeSubpath()
        elif s.kind == 'kruh':
            p.addEllipse(QPointF(*s.pts[0]), s.r, s.r)
        elif s.kind == 'oblouk':
            x, y = s.pts[0]
            r = QRectF(x - s.r, y - s.r, 2 * s.r, 2 * s.r)
            p.arcMoveTo(r, -s.a0)
            p.arcTo(r, -s.a0, s.a0 - s.a1)
        elif s.kind == 'text' and s.cut in self.d.cuts:
            p.setFillRule(Qt.FillRule.OddEvenFill)
            for poly in self.d.cuts[s.cut][1]:
                p.addPolygon(QPolygonF([QPointF(x, y) for x, y in poly]))
                p.closeSubpath()
        self._cache[s.id] = (s, p)
        return p

    def pen(self, s, color, px):
        """Pero tvaru; `px` = nejmenší tloušťka (velikost bodu obrazovky ve výkresu)."""
        w = max(s.w, px)
        pen = QPen(color, w)
        pen.setCapStyle(CAP)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if s.dash and sum(s.dash) > 0:
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setDashPattern([max(v / w, .01) for v in s.dash])
        return pen

    def draw(self, p, s, px=0.0, color=None, extra=0.0, boxes=False):
        """Jeden tvar. `color` = jiná barva (výběr, změny), `extra` = o kolik silněji, `boxes` = rámeček kolem nepřepsaného textu."""
        c = color or self.color(s)
        if s.kind == 'text':
            self._text(p, s, c, px, boxes)
        elif s.kind == 'kota':
            segs, arrows, (x, y, rot) = vekgeo.dim_parts(s, self.d.dim_text(s))
            p.setPen(self.pen(s, c, px + extra))
            for a, b in segs:
                p.drawLine(QPointF(*a), QPointF(*b))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            for t in arrows:
                p.drawPolygon(QPolygonF([QPointF(*q) for q in t]))
            text = self.d.dim_text(s)
            size = s.size or vekgeo.DIM_SIZE
            over = (size * vekgeo.text_len(text) - text_width(text, size)) / 2     # šířka z tabulky × skutečná: vystředit
            self._rows(p, x, y, rot, size, text, c, over)
        elif s.kind == 'poznamka':
            r = .6 * (s.size or vekgeo.NOTE_SIZE)
            p.setPen(QPen(color or QColor(s.color or NOTE_COLOR), max(r / 5, px)))
            p.setBrush(QColor('#ffe08a'))
            p.drawEllipse(QPointF(*s.pts[0]), r, r)
            n = 1 + [z.id for z in self.d.shapes.values() if z.kind == 'poznamka'].index(s.id) if s.id in self.d.shapes else 0
            t = str(n or '+')
            self._rows(p, s.pts[0][0] - text_width(t, 1.4 * r) / 2, s.pts[0][1] - .85 * r, 0, 1.4 * r, t, QColor('#603800'))
        else:
            fill = QColor(s.fill) if s.fill else None
            if fill is not None and (s.fill == '#000000' or color is not None):
                fill = c                                          # černá výplň = barva vrstvy
            p.setBrush(fill if fill is not None else Qt.BrushStyle.NoBrush)
            if s.w or fill is None or extra:
                pen = self.pen(s, c, px)
                if extra:
                    pen.setWidthF(pen.widthF() + extra)
                p.setPen(pen)
            else:
                p.setPen(Qt.PenStyle.NoPen)
            p.drawPath(self.path(s))

    def _rows(self, p, x, y, rot, size, text, color, dx=0.0):
        f, k = font(size)
        p.save()
        p.translate(x, y)
        p.rotate(rot)
        p.scale(k, k)
        p.setFont(f)
        p.setPen(color)
        for i, row in enumerate(text.split('\n')):
            p.drawText(QPointF(dx / k, 100 * (ASCENT + vekgeo.LINE_H * i)), row)
        p.restore()

    def _text(self, p, s, color, px, boxes):
        if s.text:
            self._rows(p, *s.pts[0], s.rot, s.size, s.text, color)
            return
        if s.cut in self.d.cuts:
            k = s.size * vekgeo.LINE_H / (self.d.cuts[s.cut][0] or 1)
            p.save()
            p.translate(*s.pts[0])
            p.rotate(s.rot)
            p.scale(k, k)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawPath(self.path(s))
            p.restore()
        if boxes:
            p.setPen(QPen(QColor(230, 170, 0), px, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            m = 3 * px
            box = vekgeo.text_box(s)
            if s.rot:
                p.drawPolygon(QPolygonF([QPointF(*q) for q in box]))
            else:
                p.drawRect(QRectF(QPointF(*box[0]), QPointF(*box[2])).adjusted(-m, -m, m, m))

    def draw_all(self, p, shapes=None, px=0.0, boxes=False):
        for s in self.d.visible() if shapes is None else shapes:
            self.draw(p, s, px, boxes=boxes)


# ---------- výstupy ----------
def paper(d):
    """Velikost papíru v milimetrech: podle rozlišení skenu, jinak na A4."""
    w, h = d.size
    if d.dpi >= 50:
        return w / d.dpi * vekgeo.MM_INCH, h / d.dpi * vekgeo.MM_INCH
    k = min(210 / min(w, h), 297 / max(w, h))
    return w * k, h * k


def to_pdf(d, path, title=''):
    """Vektorové PDF ve velikosti předlohy."""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter
    w, h = paper(d)
    out = QPdfWriter(path)
    out.setTitle(title)
    out.setCreator('PicsViewer')
    out.setResolution(1200)
    out.setPageLayout(QPageLayout(QPageSize(QSizeF(min(w, h), max(w, h)), QPageSize.Unit.Millimeter, 'Výkres',
                                            QPageSize.SizeMatchPolicy.ExactMatch),
                                  QPageLayout.Orientation.Landscape if w > h else QPageLayout.Orientation.Portrait, QMarginsF()))
    p = QPainter(out)
    if not p.isActive():
        raise OSError('PDF nejde zapsat.')
    p.scale(out.width() / d.size[0], out.height() / d.size[1])
    Painter(d).draw_all(p, px=.05 * d.size[0] / w)               # nejtenčí čára 0,05 mm
    if not p.end():
        raise OSError('PDF nejde zapsat.')


def to_image(d, side=0, background=None):
    """Obrázek výkresu (QImage), `side` = delší strana v bodech (0 = velikost předlohy)."""
    w, h = d.size
    k = side / max(w, h) if side else 1.0
    img = QImage(max(1, round(w * k)), max(1, round(h * k)), QImage.Format.Format_RGB32)
    img.fill(Qt.GlobalColor.white)
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    if background is not None:
        p.drawImage(QRectF(img.rect()), background)
    p.scale(k, k)
    Painter(d).draw_all(p, px=.6 / k)
    p.end()
    if d.dpi:
        img.setDotsPerMeterX(round(d.dpi * k / .0254))
        img.setDotsPerMeterY(round(d.dpi * k / .0254))
    return img
