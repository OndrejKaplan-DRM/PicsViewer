"""Piktogramy tutoriálů: kreslené kódem na mřížce 24 × 24, stejné ve všech programech řady Boy.

Společné jádro tutoriálů (pict, bar, stage, boxes, player, props, chooser, theatre) je v PicsVieweru, PDF-boyi
a OCR-boyi stejné. Opravuje se v PicsVieweru a do ostatních se kopíruje.

Zápis ikony: kroky oddělené středníkem, první písmeno je druh, dál čísla.
  p x y …   lomená čára        z x y …   uzavřená čára         f x y …   plný mnohoúhelník
  c x y r   kružnice           d x y r   plný kruh             a x y r začátek délka   oblouk (stupně)
  r x y š v [zaoblení]         b x y š v [zaoblení]   plný obdélník
  t x y velikost text          písmo na střed
Hvězdička před písmenem = oranžově, vlnovka = tlumeně.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap, QPolygonF

ACCENT, MUTED, BLUE = QColor(255, 138, 61), QColor(160, 174, 200), QColor(37, 99, 235)

FILE = 'p 14 2.5 5.5 2.5 5.5 21.5 18.5 21.5 18.5 7 14 2.5 14 7 18.5 7'
MOUSE = 'r 6.5 2.5 11 19 5.5; p 12 2.5 12 9.5; p 6.5 9.5 17.5 9.5'

ICONS = {
    # myš a klávesnice
    'mouse': MOUSE, 'click': MOUSE + '; *f 7.2 8.8 7.2 6 9 3.8 11.3 3.2 11.3 8.8',
    'right': MOUSE + '; *f 16.8 8.8 16.8 6 15 3.8 12.7 3.2 12.7 8.8', 'wheel': MOUSE + '; *b 10.8 4.5 2.4 4.6 1.2',
    'drag': 'f 4 3 4 16.5 7.3 13.6 9.8 19 12 18 9.6 12.8 14 12.8; *p 15.5 19.5 21.5 19.5; *p 19 17 21.5 19.5 19 22',
    'pointer': 'f 6 2.5 6 18 9.9 14.6 12.8 21 15.4 19.8 12.6 13.6 17.8 13.6',
    'keyboard': 'r 2 6 20 12.5 2; p 5.5 9.7 5.6 9.7; p 9 9.7 9.1 9.7; p 12.5 9.7 12.6 9.7; p 16 9.7 16.1 9.7; p 19 9.7 19.1 9.7; '
                '*p 7.5 14.7 16.5 14.7',
    # soubory a místa
    'file': FILE, 'folder': 'z 2.5 19.5 2.5 5 9 5 11 7.5 21.5 7.5 21.5 19.5',
    'folder+': 'z 2.5 19.5 2.5 5 9 5 11 7.5 21.5 7.5 21.5 19.5; *p 12 10.5 12 16.5; *p 9 13.5 15 13.5',
    'pdf': FILE + '; *t 12 15 5.6 PDF', 'word': FILE + '; *t 12 14.8 9.5 W', 'excel': FILE + '; *t 12 14.8 9.5 X',
    'txt': FILE + '; *t 12 15 5.6 TXT', 'zip': FILE + '; *t 12 15 5.6 ZIP', 'files': 'p 8 18.5 3.5 18.5 3.5 2.5 12 2.5; '
    'z 8 6 16.5 6 20.5 10 20.5 21.5 8 21.5; p 16.5 6 16.5 10 20.5 10',
    'photo': 'r 2.5 4.5 19 15 2; *d 8 9.3 1.9; p 3.2 17.5 9 12.5 12.5 15.5 16 11.5 21 16.5',
    'photos': 'r 2 7.5 15.5 12.5 1.5; p 6.5 7.5 6.5 4 22 4 22 16 17.5 16; p 2.6 18.3 7 14.2 10 16.8 12.6 13.8 17 17.6; *d 6.8 11.4 1.5',
    'camera': 'z 2.5 7 7.5 7 9 4.3 15 4.3 16.5 7 21.5 7 21.5 19.5 2.5 19.5; *c 12 13 3.7',
    'scan': 'p 3 8 3 3 8 3; p 16 3 21 3 21 8; p 21 16 21 21 16 21; p 8 21 3 21 3 16; *p 4.5 12 19.5 12; ~p 7 7.5 17 7.5; ~p 7 16.5 14 16.5',
    'album': 'r 3 3 18 18 1.5; z 6 7 12.5 6 13.2 10.6 6.7 11.6; z 11 13.5 17.5 13 18 17.5 11.4 18; *p 17 6 17 9',
    'mail': 'r 2.5 5 19 14 1.5; p 3 6 12 13.5 21 6', 'clip': 'p 16.7 7 16.7 16.3; a 12.1 16.3 4.6 180 180; p 7.5 16.3 7.5 6.3; a 10.4 6.3 2.9 0 180; p 13.3 6.3 13.3 15.3; a 12 15.3 1.3 180 180; p 10.7 15.3 10.7 9',
    'screen': 'r 2.5 3.5 19 13 1.5; p 12 16.5 12 20.5; p 7.5 20.5 16.5 20.5; *p 7 10 17 10; *p 14.5 7.5 17 10 14.5 12.5; *p 9.5 7.5 7 10 9.5 12.5',
    'phone': 'r 6.5 2 11 20 2.2; p 10.8 18.8 13.2 18.8', 'web': 'c 12 12 9.2; p 2.8 12 21.2 12; a 24 12 15.2 142.8 74.4; a 0 12 15.2 322.8 74.4',
    'disk': 'z 3.5 3.5 17 3.5 20.5 7 20.5 20.5 3.5 20.5; r 7.5 13 9 7.5; p 8 3.5 8 8.5 15 8.5 15 3.5',
    'trash': 'p 4 6.5 20 6.5; p 9 6.5 9 3.5 15 3.5 15 6.5; p 6 6.5 7 21 17 21 18 6.5; p 10 10.5 10.3 17; p 14 10.5 13.7 17',
    'clipboard': 'r 4.5 4.5 15 17 1.5; b 8.5 2.5 7 4 1; p 8 11 16 11; p 8 15 13.5 15', 'copy': 'r 8.5 8.5 12.5 12.5 1.5; p 5.5 15.5 3 15.5 3 3 15.5 3 15.5 5.5',
    'printer': 'p 7 8.5 7 3 17 3 17 8.5; r 2.5 8.5 19 8 1.5; z 7 13.5 17 13.5 17 21 7 21; *d 18.3 11.4 .9',
    # děje
    'ok': '*p 4 12.8 9.7 18.5 20.5 6.5', 'cancel': '*p 6 6 18 18; *p 18 6 6 18', 'warn': '*z 12 3.5 21.7 20.3 2.3 20.3; p 12 10 12 14.4; d 12 17.3 1.1',
    'info': 'c 12 12 9.2; p 12 11 12 17; d 12 7.4 1.2', 'help': 'c 12 12 9.2; a 12 9.6 2.7 -20 200; p 14.5 10.5 12 13.4 12 14.6; d 12 17.6 1.1',
    'undo': 'p 8.5 4 3.8 8.7 8.5 13.4; p 3.8 8.7 14.5 8.7; a 14.5 14.1 5.4 90 -180; p 14.5 19.5 8 19.5',
    'redo': 'p 15.5 4 20.2 8.7 15.5 13.4; p 20.2 8.7 9.5 8.7; a 9.5 14.1 5.4 90 180; p 9.5 19.5 16 19.5',
    'history': 'a 12.5 12 8.7 170 -320; p 1.6 9.6 4 13.4 7.6 10.8; p 12.5 7 12.5 12.4 16.4 14.6', 'clock': 'c 12 12 9.2; p 12 6.5 12 12.2 16 14.6',
    'search': 'c 10.3 10.3 6.6; p 15.3 15.3 21 21', 'zoom': 'c 10.3 10.3 6.6; p 15.3 15.3 21 21; *p 7.4 10.3 13.2 10.3; *p 10.3 7.4 10.3 13.2',
    'eye': 'a 12 17.5 11 30 120; a 12 6.5 11 210 120; *d 12 12 2.9', 'filter': 'z 3 4 21 4 14 12.5 14 20 10 17.6 10 12.5',
    'sort': 'p 7 4 7 20; p 3.5 16.5 7 20 10.5 16.5; p 13.5 6 21 6; p 13.5 11 19 11; p 13.5 16 17 16', 'list': 'p 8 6 21 6; p 8 12 21 12; p 8 18 21 18; *d 4 6 1.3; *d 4 12 1.3; *d 4 18 1.3',
    'grid': 'r 3 3 7.6 7.6 1; r 13.4 3 7.6 7.6 1; r 3 13.4 7.6 7.6 1; r 13.4 13.4 7.6 7.6 1', 'panels': 'r 2.5 4 19 16 1.5; p 8.5 4 8.5 20; *p 4.6 8 6.4 8; *p 4.6 11.5 6.4 11.5',
    'star': '*f 12 2.8 14.8 9 21.5 9.7 16.5 14.2 18 20.8 12 17.4 6 20.8 7.5 14.2 2.5 9.7 9.2 9', 'tag': 'z 3 3 12.2 3 21 11.8 11.8 21 3 12.2; *d 7.7 7.7 1.6',
    'note': 'z 3.5 3.5 20.5 3.5 20.5 14.5 14.5 20.5 3.5 20.5; p 20.5 14.5 14.5 14.5 14.5 20.5; p 7 8 17 8; p 7 12 12 12',
    'pin': 'p 12 14.5 12 21.5; *z 8.5 3 15.5 3 14.5 9 17.5 14.5 6.5 14.5 9.5 9', 'place': 'p 12 21.8 6 13.2; p 12 21.8 18 13.2; a 12 9.3 7.1 -34 248; *c 12 9.3 2.4',
    'person': 'c 12 7.8 4.2; a 12 22 8.6 14 152', 'chat': 'z 2.5 4 21.5 4 21.5 16.5 11 16.5 6 21 6 16.5 2.5 16.5; *d 7.8 10.3 1.2; *d 12 10.3 1.2; *d 16.2 10.3 1.2',
    'lock': 'r 4.5 10.5 15 10.5 1.5; a 12 10.5 4.6 0 180; *p 12 14.2 12 17.4', 'bulb': 'a 12 9.5 6.6 -50 280; p 9 16 9 14.8; p 15 16 15 14.8; *p 9 18.4 15 18.4; *p 10.2 21.2 13.8 21.2',
    'gear': 'c 12 12 3.4; c 12 12 7; p 12 2.4 12 5; p 12 19 12 21.6; p 2.4 12 5 12; p 19 12 21.6 12; p 5.2 5.2 7 7; p 17 17 18.8 18.8; p 5.2 18.8 7 17; p 17 7 18.8 5.2',
    'book': 'z 2.5 5 9.5 4.2 12 6 14.5 4.2 21.5 5 21.5 19 14.5 18.3 12 20 9.5 18.3 2.5 19; p 12 6 12 20', 'app': 'r 2.5 4 19 16 1.5; p 2.5 8.5 21.5 8.5; *d 5.4 6.3 .9; *d 8.3 6.3 .9',
    # úpravy obrázku
    'crop': 'p 6.5 2 6.5 17.5 22 17.5; *p 2 6.5 17.5 6.5 17.5 22', 'rotate': 'a 12 12.5 8 70 -290; *p 10.8 1.6 14.9 4.9 11.2 8.6', 'level': 'z 3.5 8 18.5 4 21 15 6 19; *p 2 21.5 22 21.5',
    'resize': 'r 3 3 18 18 1.5; *p 7 17 17 7; *p 12 7 17 7 17 12; *p 12 17 7 17 7 12', 'sliders': 'p 3 6.5 21 6.5; p 3 12 21 12; p 3 17.5 21 17.5; *d 8 6.5 2.3; *d 15.5 12 2.3; *d 10.5 17.5 2.3',
    'sun': 'c 12 12 4; *p 12 2 12 4.6; *p 12 19.4 12 22; *p 2 12 4.6 12; *p 19.4 12 22 12; *p 4.9 4.9 6.8 6.8; *p 17.2 17.2 19.1 19.1; *p 4.9 19.1 6.8 17.2; *p 17.2 6.8 19.1 4.9',
    'palette': 'c 12 12 9.2; *d 8 8.2 1.6; *d 14 6.9 1.6; *d 17.4 11.6 1.6; c 13.5 16.4 2.2', 'compare': 'r 2.5 4 8 16 1; r 13.5 4 8 16 1; *p 5 9 8 9; *p 16 9 19 9; *p 5 12.5 7 12.5; *p 16 12.5 19 12.5',
    'curtain': 'r 2.5 4 19 16 1.5; *p 12 2 12 22; f 12.6 4.6 20.9 4.6 20.9 19.4 12.6 19.4', 'move': 'p 12 3 12 21; p 3 12 21 12; p 9.5 5.5 12 3 14.5 5.5; p 9.5 18.5 12 21 14.5 18.5; p 5.5 9.5 3 12 5.5 14.5; p 18.5 9.5 21 12 18.5 14.5',
    'erase': 'z 9 20 3.5 14.5 13.5 4.5 20.5 11.5 12 20; p 8.5 9.5 15.5 16.5; *p 12 20 21 20', 'ai': '*f 11 3 13.2 9.8 20 12 13.2 14.2 11 21 8.8 14.2 2 12 8.8 9.8; f 19 2.5 19.9 5.1 22.5 6 19.9 6.9 19 9.5 18.1 6.9 15.5 6 18.1 5.1',
    # text a dokument
    'text': 'p 4 6 4 4 20 4 20 6; p 12 4 12 20; p 9 20 15 20', 'lines': 'p 4 5 20 5; p 4 10 20 10; p 4 15 20 15; p 4 20 13 20', 'table': 'r 3 4 18 16 1; p 3 9.3 21 9.3; p 3 14.7 21 14.7; p 9 4 9 20; p 15 4 15 20',
    'sum': '*p 18 7 18 4 6 4 13 12 6 20 18 20 18 17', 'rename': 'r 2.5 6.5 19 11 1.5; *p 7 9.3 7 14.7; p 10.5 12 17.5 12', 'form': 'r 3 3 18 18 1.5; p 6.5 8 9 8; r 11 6 7 4; p 6.5 14 9 14; r 11 12 7 4; *p 12.3 7.9 14 9.2 16.6 6.3',
    'sign': 'p 2.5 19.5 6 13.5 7.5 9.5 6.5 8 5.5 12 7.5 17.5 10.5 13 11.5 17 14 14.5 15.5 17 21.5 16.5; ~p 2.5 21.7 21.5 21.7', 'pen': 'z 3 21 4.2 15.8 16.3 3.7 20.3 7.7 8.2 19.8; p 13.8 6.2 17.8 10.2',
    'marker': 'z 8 15.5 5.5 13 15.8 2.8 20.2 7.2 10 17.5; *f 5.2 14 9 17.8 4 19.5; *p 3 21.7 21 21.7', 'stamp': 'c 12 6 3.2; p 10.6 9 9.6 14; p 13.4 9 14.4 14; r 5 14 14 4.2 1; *p 4 21.5 20 21.5', 'redact': 'p 3 5 21 5; b 3 9.5 13 5 .6; p 18.5 12 21 12; p 3 19 15 19',
    'scissors': 'c 6 18.3 2.9; c 18 18.3 2.9; p 7.8 16 17.5 3; p 16.2 16 6.5 3', 'merge': 'r 2.5 3 7 9 1; r 2.5 14 7 7.5 1; *p 11 12 21 12; *p 17 8 21 12 17 16', 'split': 'r 14.5 3 7 7.5 1; r 14.5 13.5 7 7.5 1; r 2.5 7 7 10 1; *p 11 12 13 12',
    'pages': 'r 3 3 8 11 1; r 13 3 8 11 1; *p 5 18.5 19 18.5; *p 16.5 16 19 18.5 16.5 21', 'swap': 'p 3 8 20 8; p 16 4 20 8 16 12; *p 21 16 4 16; *p 8 12 4 16 8 20', 'link': 'a 8.2 15.8 4.4 60 255; a 15.8 8.2 4.4 240 255; *p 9.3 14.7 14.7 9.3',
    'outline': 'p 3 5 14 5; p 7 10 20 10; p 7 15 18 15; p 3 20 12 20', 'read': 'p 3 6.5 3 3 6.5 3; p 17.5 3 21 3 21 6.5; p 21 17.5 21 21 17.5 21; p 6.5 21 3 21 3 17.5; *t 12 12 11 Aa', 'shrink': FILE + '; *p 12 9 12 17; *p 9.3 14.3 12 17 14.7 14.3',
    'chart': 'p 3.5 3.5 3.5 20.5 21 20.5; *b 6.5 12 3 7; *b 11.5 8 3 11; *b 16.5 5 3 14', 'draw': 'p 3 18 7 8 11 15 15 5 21 12; *d 3 18 1.5; *d 21 12 1.5', 'play': 'r 2.5 4 19 13 1.5; *f 10 7.3 10 13.7 15.4 10.5; p 8 21 16 21',
}


def _polygon(v):
    return QPolygonF([QPointF(x, y) for x, y in zip(v[::2], v[1::2])])


def _step(p, kind, v, text, width, ink):
    """Jeden krok ikony; štětec i pero už mají barvu."""
    p.setPen(QPen(ink, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QBrush(ink) if kind in 'fdb' else Qt.BrushStyle.NoBrush)
    if kind in 'fdbt':
        p.setPen(ink if kind == 't' else Qt.PenStyle.NoPen)
    if kind == 'p':
        p.drawPolyline(_polygon(v))
    elif kind in 'zf':
        p.drawPolygon(_polygon(v))
    elif kind in 'cd':
        p.drawEllipse(QPointF(v[0], v[1]), v[2], v[2])
    elif kind in 'rb':
        round_ = v[4] if len(v) > 4 else 0
        p.drawRoundedRect(QRectF(*v[:4]), round_, round_)
    elif kind == 'a':
        x, y, r, start, span = v
        p.drawArc(QRectF(x - r, y - r, 2 * r, 2 * r), round(start * 16), round(span * 16))
    elif kind == 't':
        f = QFont(p.font())
        f.setPixelSize(max(1, round(v[2])))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(v[0] - 24, v[1] - 24, 48, 48), Qt.AlignmentFlag.AlignCenter, text)


def draw(p, name, x, y, size, color='#ffffff', accent=ACCENT):
    """Nakreslí ikonu do čtverce (x, y, size). Neznámé jméno nekreslí nic a vrátí False."""
    src = ICONS.get(name)
    if src is None:
        return False
    p.save()
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.translate(x, y)
    p.scale(size / 24, size / 24)
    width = max(1.5, 1.9 - (size - 24) * .02)
    for step in src.split(';'):
        step = step.strip()
        ink = QColor(color)
        if step[0] in '*~':
            ink, step = QColor(accent if step[0] == '*' else MUTED), step[1:]
        kind, parts = step[0], step[1:].split()
        text = parts.pop() if kind == 't' else ''
        _step(p, kind, [float(v) for v in parts], text, width, ink)
    p.restore()
    return True


def pixmap(name, size, color='#ffffff', accent=ACCENT, dpr=1.0):
    px = QPixmap(math.ceil(size * dpr), math.ceil(size * dpr))
    px.setDevicePixelRatio(dpr)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    draw(p, name, 0, 0, size, color, accent)
    p.end()
    return px
