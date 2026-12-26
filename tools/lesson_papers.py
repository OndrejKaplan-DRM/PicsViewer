"""Kreslené cvičné listiny pro tutoriály → `src/picsviewer/resources/cvicne/` (jen vývoj, hotový program je jen načte).

    python tools/lesson_papers.py

Kreslí se jednou tady, ne za běhu: ve Windows je jiné písmo, takže by neseděl záznam čtení ani souřadnice, na které
tutoriál ukazuje. Písmo je Inter (SIL OFL). Jména, částky i adresy jsou vymyšlené, mapa je jen názorná.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'src', 'picsviewer', 'resources', 'cvicne')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QFontInfo, QFontMetricsF, QGuiApplication, QImage, QPainter, QPainterPath, QPen  # noqa: E402

FAMILY = 'Inter'
PHOTO = 1200, 884                                  # fotka faktury z mobilu
ROWS = [('Faktura č. 2026-0147', 150, 34, True), ('Dodavatel: Truhlářství Dub, Lesní 12, Říčany', 235, 20, False),
        ('Odběratel: Jana Vzorová, Květná 7, Žďár', 275, 20, False), ('Police dubová 120 × 30 cm|2 ks|3 480 Kč', 380, 20, False),
        ('Montáž a doprava|1 ks|1 250 Kč', 420, 20, False), ('Celkem k úhradě||4 730 Kč', 500, 24, True),
        ('Splatnost: 15. 1. 2027', 560, 20, False)]


def paint(fn, w, h, paper, k=1):
    img = QImage(w * k, h * k, QImage.Format.Format_RGB888)
    img.fill(QColor(paper))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(k, k)
    fn(p)
    p.end()
    return img


def font(px, bold=False):
    f = QFont(FAMILY)
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def pixels(img):
    a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())
    return a[:, :img.width() * 3].reshape(img.height(), img.width(), 3).copy()


def bill(k=2):
    def fn(p):
        for text, y, px, bold in ROWS:
            f = font(px, bold)
            p.setFont(f)
            p.setPen(QColor('#1a1a1a'))
            for t, right in zip(text.split('|'), (0, 600, 830)):         # popis vlevo, množství a cena zarovnané doprava
                p.drawText(QPointF(right - QFontMetricsF(f).horizontalAdvance(t) if right else 90, y), t)
        p.setPen(QPen(QColor('#444444'), 2))
        for y in (335, 455):
            p.drawLine(90, y, 830, y)
    return paint(fn, 920, 640, '#fdfdfb', k)


def table(w, h):
    """Dřevěná deska stolu: prkna s podélnou kresbou."""
    import cv2
    rng = np.random.default_rng(26)
    wood = np.zeros((h, w), np.float32)
    for cells, power in (((9, 260), 15), ((5, 90), 10), ((26, 520), 7)):
        noise = rng.normal(0, 1, (cells[1], cells[0])).astype(np.float32)
        wood += cv2.resize(noise, (w, h), interpolation=cv2.INTER_CUBIC) * power
    for i, y in enumerate(range(0, h, h // 4)):
        wood[y:y + h // 4] += (-9, 7, -3, 10, 0)[i]
        wood[max(0, y - 2):y + 2] -= 46
    base = np.array((150, 108, 70), np.float32)
    return np.clip(base + wood[..., None] * np.array((1, .82, .62), np.float32), 0, 255)


def snapshot(sheet, w=1900, h=1400):
    """Fotka listu ležícího na stole: mírně z úhlu, se stínem, okrajem do šera, zrnem a ne úplně ostrá.

    Rozmazání je schválně: nad ostrou fotkou by si čtení bylo jisté vším a nebylo by co kontrolovat."""
    import cv2
    back = table(w, h)
    sh, sw = sheet.shape[:2]
    src = np.float32([(0, 0), (sw, 0), (sw, sh), (0, sh)])
    dst = np.float32([(236, 196), (1702, 128), (1764, 1186), (152, 1230)])
    m = cv2.getPerspectiveTransform(src, dst)
    flat = cv2.warpPerspective(sheet, m, (w, h), flags=cv2.INTER_AREA).astype(np.float32)
    mask = cv2.warpPerspective(np.full((sh, sw), 255, np.uint8), m, (w, h), flags=cv2.INTER_LINEAR).astype(np.float32) / 255
    shade = cv2.GaussianBlur(np.roll(mask, (16, 12), (0, 1)), (0, 0), 16)
    out = back * (1 - .55 * shade[..., None]) * (1 - mask[..., None]) + flat * mask[..., None]
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    light = 1.03 - .17 * np.hypot((x - w * .42) / w, (y - h * .38) / h) - .05 * (x / w)
    out = cv2.GaussianBlur(out * light[..., None] * np.array((1, .985, .95), np.float32), (0, 0), .7)
    out += np.random.default_rng(7).normal(0, 2.2, out.shape)
    im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).resize(PHOTO, Image.Resampling.LANCZOS)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(1.0)))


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


def main():
    _app = QGuiApplication(sys.argv)
    if QFontInfo(font(20)).family() != FAMILY:
        sys.exit(f'Chybí písmo {FAMILY}, listiny by vypadaly jinak a neseděl by záznam čtení.')
    for name, a, lossy in (('faktura', snapshot(pixels(bill())), True), ('plan', pixels(plan()), False),
                           ('schema', pixels(scheme()), False), ('mapa', pixels(chart()), False)):
        path = os.path.join(OUT, name + '.webp')
        Image.fromarray(a).save(path, **({'quality': 60, 'method': 4} if lossy else {'lossless': True, 'method': 6}))
        print(f'{name}.webp: {a.shape[1]} × {a.shape[0]}, {os.path.getsize(path) / 1024:.0f} kB')


if __name__ == '__main__':
    main()
