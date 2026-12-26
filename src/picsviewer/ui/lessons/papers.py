"""Kreslené cvičné listiny: účtenka, schéma zapojení, plán bytu a kousek mapy. Jména, částky i adresy jsou vymyšlené."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

ROWS = [('Faktura č. 2026-0147', 150, 34, True), ('Dodavatel: Truhlářství Dub, Lesní 12, Říčany', 235, 20, False),
        ('Odběratel: Jana Vzorová, Květná 7, Žďár', 275, 20, False), ('Police dubová 120 × 30 cm|2 ks|3 480 Kč', 380, 20, False),
        ('Montáž a doprava|1 ks|1 250 Kč', 420, 20, False), ('Celkem k úhradě||4 730 Kč', 500, 24, True),
        ('Splatnost: 15. 1. 2027', 560, 20, False)]
W, H = 920, 640


def paint(fn, w, h, paper):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor(paper))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    fn(p)
    p.end()
    return img


def font(px, bold=False):
    f = QFont('Tahoma')
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def _cells(row):
    """[(text, x zleva, šířka)] jednoho řádku: popis vlevo, množství a cena zarovnané doprava."""
    text, _y, px, bold = row
    f = font(px, bold)
    fm = QFontMetricsF(f)
    out = [(t, right, fm.horizontalAdvance(t)) for t, right in zip(text.split('|'), (0, 600, 830))]
    return f, [(t, right - w if right else 90, w) for t, right, w in out if t]


def line_box(i, last_only=False):
    """Obdélník řádku účtenky (nebo jen jeho poslední buňky) v poměru k obrázku: x, y, šířka, výška."""
    _t, y, px, _b = ROWS[i]
    cells = _cells(ROWS[i])[1][-1 if last_only else 0:]
    x, end = cells[0][1] - 8, cells[-1][1] + cells[-1][2] + 8
    return x / W, (y - px) / H, (end - x) / W, px * 1.45 / H


def bill():
    def fn(p):
        for row in ROWS:
            f, cells = _cells(row)
            p.setFont(f)
            p.setPen(QColor('#1a1a1a'))
            for text, x, _w in cells:
                p.drawText(QPointF(x, row[1]), text)
        p.setPen(QPen(QColor('#444444'), 2))
        for y in (335, 455):
            p.drawLine(90, y, 830, y)
    return paint(fn, W, H, '#fdfdfb')


def plan():
    def fn(p):
        p.setPen(QPen(QColor('#202020'), 6))
        for r in ((120, 90, 960, 600), (120, 90, 420, 330), (540, 90, 540, 260), (120, 420, 300, 270)):
            p.drawRect(*r)
        p.setFont(font(30))
        for t, x, y in (('Pokoj 18 m²', 240, 260), ('Kuchyň 14 m²', 720, 230), ('Koupelna', 200, 560), ('Chodba', 700, 530)):
            p.drawText(QPointF(x, y), t)
    return paint(fn, 1200, 800, '#ffffff')


def scheme():
    """Obvod se třemi stejnými odpory (jeden na výšku) a žárovkou."""
    def fn(p):
        p.setPen(QPen(QColor('#1c1c1c'), 5))
        for pts in (((120, 180), (240, 180)), ((360, 180), (560, 180)), ((680, 180), (960, 180), (960, 340)),
                    ((960, 460), (960, 640), (585, 640)), ((495, 640), (120, 640), (120, 180))):
            p.drawPolyline([QPointF(x, y) for x, y in pts])
        for r in ((240, 158, 120, 44), (560, 158, 120, 44), (938, 340, 44, 120)):
            p.drawRect(*r)
        p.drawEllipse(QPointF(540, 640), 45, 45)
        p.setFont(font(30))
        for t, x, y in (('R1', 282, 290), ('R2', 602, 290), ('R3', 840, 410), ('Žárovka 12 V', 450, 745)):
            p.drawText(QPointF(x, y), t)
    return paint(fn, 1080, 800, '#fcfcf8')


def text_page(lines, w, h, paper='#ffffff', px=22, margin=60):
    """Obyčejný list s textem (dopis, cedule); prázdný řádek dělá mezeru."""
    def fn(p):
        p.setPen(QColor('#1a1a1a'))
        y = margin
        for t in lines:
            big = t.startswith('# ')
            p.setFont(font(round(px * 1.6) if big else px, big))
            box = p.boundingRect(QRectF(margin, y, w - 2 * margin, h), Qt.TextFlag.TextWordWrap, t.removeprefix('# ') or ' ')
            p.drawText(box, Qt.TextFlag.TextWordWrap, t.removeprefix('# '))
            y += box.height() + px * .45
    return paint(fn, w, h, paper)


def chart():
    """Kousek turistické mapy se špendlíkem na vrcholu (jen názorná, ne podle skutečných vrstevnic)."""
    def fn(p):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#cfe3bd'))
        for x, y, a, b in ((60, 420, 420, 260), (760, 60, 360, 240), (700, 470, 420, 260)):
            p.drawRoundedRect(QRectF(x, y, a, b), 90, 90)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(8):
            p.setPen(QPen(QColor('#b98f5f'), 3 if i % 4 == 0 else 1.4))
            p.drawEllipse(QPointF(500 + i * 7, 330 + i * 5), 40 + i * 62, 24 + i * 40)
        p.setPen(QPen(QColor('#c62f2f'), 5, Qt.PenStyle.DashLine))
        p.drawPolyline([QPointF(x, y) for x, y in ((40, 610), (210, 500), (330, 420), (500, 330), (680, 300), (850, 190), (1010, 150))])
        p.setPen(QPen(QColor('#2f7d3a'), 5, Qt.PenStyle.DashLine))
        p.drawPolyline([QPointF(x, y) for x, y in ((500, 330), (560, 470), (690, 560), (760, 700))])
        p.setPen(QColor('#3a2c1c'))
        p.setFont(font(34, True))
        p.drawText(QPointF(570, 385), 'Sněžka 1603 m')
        p.setPen(QPen(QColor('#7a1010'), 3))
        p.setBrush(QColor('#e23b2e'))
        path = QPainterPath(QPointF(500, 330))
        path.cubicTo(440, 250, 450, 190, 500, 190)
        path.cubicTo(550, 190, 560, 250, 500, 330)
        p.drawPath(path)
        p.setBrush(QColor('#ffffff'))
        p.drawEllipse(QPointF(500, 235), 15, 15)
    return paint(fn, 1080, 720, '#eef3e2')
