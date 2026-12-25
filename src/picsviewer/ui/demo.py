"""Cvičná složka pro ukázky: obrázky si program nakreslí sám, nic nestahuje a uživatelových souborů se nedotkne."""
import math
import os
import random
import shutil

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QTransform

W, H = 1200, 800
RADKY = [('Faktura č. 2026-0147', 150, 34, True), ('Dodavatel: Truhlářství Dub, Lesní 12, Říčany', 235, 20, False),
         ('Odběratel: Jana Vzorová, Květná 7, Žďár', 275, 20, False), ('Police dubová 120 × 30 cm|2 ks|3 480 Kč', 380, 20, False),
         ('Montáž a doprava|1 ks|1 250 Kč', 420, 20, False), ('Celkem k úhradě||4 730 Kč', 500, 24, True),
         ('Splatnost: 15. 1. 2027', 560, 20, False)]


def _paint(fn, w=W, h=H, bg='#ffffff'):
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor(bg))
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    fn(p)
    p.end()
    return img


def _sky(p, top, bottom, h=H):
    g = QLinearGradient(0, 0, 0, h * .75)
    g.setColorAt(0, QColor(top))
    g.setColorAt(1, QColor(bottom))
    p.fillRect(QRectF(0, 0, W, h), g)


def _hills(p, seed, base, amp, color):
    r = random.Random(seed)
    waves = [(r.uniform(.6, 1) * amp / (k + 1), r.uniform(.8, 1.4) * (k + 1), r.uniform(0, 6.3)) for k in range(5)]
    path = QPainterPath(QPointF(0, H))
    for x in range(0, W + 9, 8):
        path.lineTo(x, base - sum(a * math.sin(x / W * 6.3 * f + s) for a, f, s in waves))
    path.lineTo(W, H)
    p.fillPath(path, QColor(color))


def _round(p, x, y, r, color):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(x, y), r, r)


def _house(p, x, y, s, wall='#e8d9b8', roof='#a4432c'):
    p.fillRect(QRectF(x, y, s, s * .7), QColor(wall))
    path = QPainterPath(QPointF(x - s * .1, y))
    for q in ((x + s / 2, y - s * .5), (x + s * 1.1, y)):
        path.lineTo(*q)
    p.fillPath(path, QColor(roof))
    for dx in (.15, .6):
        p.fillRect(QRectF(x + s * dx, y + s * .2, s * .22, s * .22), QColor('#4f6f8f'))


def _tree(p, x, y, s):
    p.fillRect(QRectF(x - s * .06, y - s * .3, s * .12, s * .3), QColor('#5b3a21'))
    for k in range(3):
        path = QPainterPath(QPointF(x, y - s * (1.15 - .2 * k)))
        path.lineTo(x + s * (.24 + .09 * k), y - s * (.7 - .2 * k))
        path.lineTo(x - s * (.24 + .09 * k), y - s * (.7 - .2 * k))
        p.fillPath(path, QColor('#2e6b3a'))


def hory(seed=1, top='#4b8fd6', near='#3d7a44'):
    def fn(p):
        _sky(p, top, '#dcecf7')
        _round(p, 930, 150, 55, '#ffe27a')
        _hills(p, seed, 430, 120, '#8ea6bd')
        _hills(p, seed + 7, 540, 60, '#6d9a78')
        _hills(p, seed + 9, 640, 34, near)
        _house(p, 300, 590, 120)
        for x, s in ((520, 170), (610, 130), (900, 210), (1010, 150)):
            _tree(p, x, 720, s)
    return _paint(fn)


def more(top='#3f86d8', low='#cfe8f5', water='#1f6f9e', sun='#fff2b0'):
    def fn(p):
        _sky(p, top, low)
        _round(p, 600, 330, 60, sun)
        p.fillRect(QRectF(0, 430, W, 370), QColor(water))
        p.setPen(QPen(QColor(255, 255, 255, 90), 4))
        r = random.Random(3)
        for _ in range(60):
            x, y = r.uniform(0, W), r.uniform(450, 780)
            p.drawLine(QPointF(x, y), QPointF(x + (y - 400) * .25, y))
        boat = QPainterPath(QPointF(760, 520))
        for q in ((960, 520), (920, 570), (800, 570)):
            boat.lineTo(*q)
        p.fillPath(boat, QColor('#7a2f22'))
        sail = QPainterPath(QPointF(850, 330))
        for q in ((850, 505), (950, 505)):
            sail.lineTo(*q)
        p.fillPath(sail, QColor('#fbf7ea'))
    return _paint(fn)


def portret():
    """Strom na výšku; ukládá se otočený na bok, aby bylo co narovnat."""
    def fn(p):
        _sky(p, '#6fb1e8', '#eaf5fb')
        _hills(p, 4, 640, 30, '#4e8a52')
    base = _paint(fn).copy(200, 0, 533, H)
    p = QPainter(base)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _tree(p, 266, 720, 520)
    p.end()
    return base


def tmava():
    img = hory(12, '#33566f')
    p = QPainter(img)
    p.fillRect(img.rect(), QColor(0, 0, 0, 165))
    p.end()
    return img


def nakrivo():
    t = QTransform().rotate(6)
    img = hory(21).transformed(t, Qt.TransformationMode.SmoothTransformation)
    return img.copy((img.width() - 940) // 2, (img.height() - 600) // 2, 940, 600)


def sken_alba():
    """Sken stránky alba se třemi vybledlými fotkami, každá jinak nakřivo."""
    def fn(p):
        for img, x, y, w, a in ((hory(5), 60, 70, 520, -4), (more(), 660, 110, 470, 5), (hory(33), 330, 560, 480, 2.5)):
            p.save()
            p.translate(x + w / 2, y + w / 3)
            p.rotate(a)
            box = QRectF(-w / 2, -w / 3, w, w * 2 / 3)
            p.fillRect(box.adjusted(-12, -12, 12, 12), QColor('#efe6d2'))
            p.drawImage(box, img)
            p.fillRect(box, QColor(214, 170, 100, 120))
            p.restore()
    return _paint(fn, 1200, 1000, '#fbfbf9')


def _bunky(row):
    """[(text, x zleva, šířka)] jednoho řádku faktury: popis vlevo, množství a cena zarovnané doprava."""
    text, _y, px, bold = row
    f = QFont('Tahoma')
    f.setPixelSize(px)
    f.setBold(bold)
    fm = QFontMetricsF(f)
    out = [(t, right, fm.horizontalAdvance(t)) for t, right in zip(text.split('|'), (0, 600, 830))]
    return f, [(t, right - w if right else 90, w) for t, right, w in out if t]


def radek(i, jen_cena=False):
    """Obdélník řádku faktury (nebo jen jeho ceny) v poměrných souřadnicích obrázku: x, y, šířka, výška."""
    _t, y, px, _b = RADKY[i]
    cells = _bunky(RADKY[i])[1][-1 if jen_cena else 0:]
    x, end = cells[0][1] - 8, cells[-1][1] + cells[-1][2] + 8
    return x / 920, (y - px) / 640, (end - x) / 920, px * 1.45 / 640


def faktura():
    def fn(p):
        for row in RADKY:
            f, cells = _bunky(row)
            p.setFont(f)
            p.setPen(QColor('#1a1a1a'))
            for text, x, _w in cells:
                p.drawText(QPointF(x, row[1]), text)
        p.setPen(QPen(QColor('#444444'), 2))
        for y in (335, 455):
            p.drawLine(90, y, 830, y)
    return _paint(fn, 920, 640, '#fdfdfb')


def plan():
    def fn(p):
        p.setPen(QPen(QColor('#202020'), 6))
        for r in ((120, 90, 960, 600), (120, 90, 420, 330), (540, 90, 540, 260), (120, 420, 300, 270)):
            p.drawRect(*r)
        f = QFont('Tahoma')
        f.setPixelSize(30)
        p.setFont(f)
        for t, x, y in (('Pokoj 18 m²', 240, 260), ('Kuchyň 14 m²', 720, 230), ('Koupelna', 200, 560), ('Chodba', 700, 530)):
            p.drawText(QPointF(x, y), t)
    return _paint(fn)


def schema():
    """Obvod se třemi stejnými odpory (jeden na výšku) a žárovkou."""
    def fn(p):
        p.setPen(QPen(QColor('#1c1c1c'), 5))
        for pts in (((120, 180), (240, 180)), ((360, 180), (560, 180)), ((680, 180), (960, 180), (960, 340)),
                    ((960, 460), (960, 640), (585, 640)), ((495, 640), (120, 640), (120, 180))):
            p.drawPolyline([QPointF(x, y) for x, y in pts])
        for r in ((240, 158, 120, 44), (560, 158, 120, 44), (938, 340, 44, 120)):
            p.drawRect(*r)
        p.drawEllipse(QPointF(540, 640), 45, 45)
        f = QFont('Tahoma')
        f.setPixelSize(30)
        p.setFont(f)
        for t, x, y in (('R1', 282, 290), ('R2', 602, 290), ('R3', 840, 410), ('Žárovka 12 V', 450, 745)):
            p.drawText(QPointF(x, y), t)
    return _paint(fn, 1080, 800, '#fcfcf8')


SCENES = [('Hory_01.jpg', lambda: hory(1)), ('Hory_02.jpg', lambda: hory(2, '#5a9be0')), ('More_01.jpg', more),
          ('Zapad_slunce.jpg', lambda: more('#5b2a6b', '#ff9a4a', '#5a3557', '#ffd23e')), ('Na_boku.jpg', None),
          ('Tmava.jpg', tmava), ('Nakrivo.jpg', nakrivo), ('Sken_alba.jpg', sken_alba), ('Faktura.png', faktura),
          ('Plan_bytu.png', plan), ('Schema.png', schema)]


def make(folder):
    """Nakreslí cvičné obrázky do `folder`; vrátí seznam jmen."""
    os.makedirs(folder, exist_ok=True)
    out = []
    for i, (name, fn) in enumerate(SCENES):
        img = fn() if fn else portret().transformed(QTransform().rotate(90))
        path = os.path.join(folder, name)
        img.save(path, None, 88 if name.endswith('.jpg') else -1)
        os.utime(path, (1.79e9 + i * 86400, 1.79e9 + i * 86400))
        out.append(name)
    shutil.copy2(os.path.join(folder, 'Hory_02.jpg'), os.path.join(folder, 'Hory_02 - kopie.jpg'))
    return out + ['Hory_02 - kopie.jpg']


class Practice:
    """Cvičná složka se zálohou: `restore()` ji po každém tipu vrátí do původního stavu."""

    def __init__(self, root):
        self.root = root
        self.folder = os.path.join(root, 'Cvicne_fotky')
        self.master = os.path.join(root, 'predloha')
        self.names = make(self.master)
        shutil.copytree(self.master, self.folder)

    def path(self, name):
        return os.path.join(self.folder, name)

    def restore(self):
        """Smaže, co ukázka přidala, a vrátí, co změnila. Vrátí True, když se něco měnilo."""
        changed = False
        for name in os.listdir(self.folder):
            if name not in self.names:
                p = self.path(name)
                shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
                changed = True
        for name in self.names:
            a, b = os.path.join(self.master, name), self.path(name)
            sa = os.stat(a)
            if not os.path.exists(b) or (os.stat(b).st_size, int(os.stat(b).st_mtime)) != (sa.st_size, int(sa.st_mtime)):
                shutil.copy2(a, b)
                changed = True
        return changed
