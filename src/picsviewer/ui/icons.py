"""Ikony: Material Design Icons z přibalené podmnožiny písma (resources/mdi6-subset.ttf), barevně podle skupin.

Záložní ikony jsou funkce nad QPainter v souřadnicích 0–16 (klasický styl); použijí se, když písmo ikon chybí.
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

C = {'k': '#000000', 'w': '#ffffff', 'g': '#808080', 'lg': '#c0c0c0', 'b': '#0a3cc8', 'lb': '#5a8ce6',
     'r': '#c81e1e', 'y': '#ffd21e', 'dy': '#c89600', 'gr': '#1e961e', 'f': '#f0c850', 'df': '#b48c28',
     'sky': '#78b4f0', 'paper': '#fffff4'}
_cache = {}


def _pen(p, color='k', w=1.0):
    p.setPen(QPen(QColor(C.get(color, color)), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap,
                  Qt.PenJoinStyle.MiterJoin))


def _fill(p, color):
    p.setBrush(QBrush(QColor(C.get(color, color))) if color else Qt.BrushStyle.NoBrush)


def rect(p, x, y, w, h, fill='w', line='k'):
    _pen(p, line) if line else p.setPen(Qt.PenStyle.NoPen)
    _fill(p, fill)
    p.drawRect(QRectF(x + .5, y + .5, w - 1, h - 1))


def poly(p, pts, fill='k', line='k', w=1.0):
    _pen(p, line, w) if line else p.setPen(Qt.PenStyle.NoPen)
    _fill(p, fill)
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pts]))


def line(p, x0, y0, x1, y1, color='k', w=1.0):
    _pen(p, color, w)
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))


def arrow(p, direction, color='gr', cx=8, cy=8, s=6):
    d = {'l': [(cx - s, cy), (cx, cy - s), (cx, cy - 2), (cx + s, cy - 2), (cx + s, cy + 2), (cx, cy + 2), (cx, cy + s)],
         'r': [(cx + s, cy), (cx, cy - s), (cx, cy - 2), (cx - s, cy - 2), (cx - s, cy + 2), (cx, cy + 2), (cx, cy + s)],
         'u': [(cx, cy - s), (cx - s, cy), (cx - 2, cy), (cx - 2, cy + s), (cx + 2, cy + s), (cx + 2, cy), (cx + s, cy)],
         'd': [(cx, cy + s), (cx - s, cy), (cx - 2, cy), (cx - 2, cy - s), (cx + 2, cy - s), (cx + 2, cy), (cx + s, cy)]}
    poly(p, d[direction], color, 'k')


def folder(p, x=1, y=3, open_=False):
    poly(p, [(x, y + 1), (x + 5, y + 1), (x + 6, y + 2), (x + 13, y + 2), (x + 13, y + 11), (x, y + 11)], 'f', 'df')
    if open_:
        poly(p, [(x + 2, y + 5), (x + 15, y + 5), (x + 13, y + 11), (x, y + 11)], 'y', 'df')


def picture(p, x=1, y=2, w=14, h=12):
    rect(p, x, y, w, h, 'sky', 'k')
    poly(p, [(x + 1, y + h - 1), (x + 5, y + h - 6), (x + 8, y + h - 3), (x + 10, y + h - 5), (x + w - 1, y + h - 1)],
         'gr', None)
    _pen(p, 'y')
    _fill(p, 'y')
    p.drawEllipse(QRectF(x + w - 5, y + 2, 3, 3))


def page(p, x=3, y=1, w=10, h=14):
    poly(p, [(x, y), (x + w - 3, y), (x + w, y + 3), (x + w, y + h), (x, y + h)], 'paper', 'k')
    line(p, x + w - 3, y, x + w - 3, y + 3)
    line(p, x + w - 3, y + 3, x + w, y + 3)


def magnifier(p, sign=''):
    _pen(p, 'k', 1.5)
    _fill(p, 'w')
    p.drawEllipse(QRectF(1.5, 1.5, 9, 9))
    line(p, 9.5, 9.5, 14.5, 14.5, 'k', 2.5)
    if sign:
        line(p, 3.5, 6, 8.5, 6, 'b', 1.5)
        if sign == '+':
            line(p, 6, 3.5, 6, 8.5, 'b', 1.5)


def curved(p, cw=True):
    _pen(p, 'b', 2)
    _fill(p, None)
    p.drawArc(QRectF(2.5, 3.5, 11, 10), (200 if cw else -20) * 16, (-250 if cw else 250) * 16)
    if cw:
        poly(p, [(13, 2), (14.5, 7), (9.5, 6)], 'b', 'b')
    else:
        poly(p, [(3, 2), (1.5, 7), (6.5, 6)], 'b', 'b')


def _star(p):
    import math
    pts = []
    for i in range(10):
        r = 7 if i % 2 == 0 else 3
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((8 + r * math.cos(a), 8.5 + r * math.sin(a)))
    poly(p, pts, 'y', 'dy')


DRAW = {
    'open': lambda p: (folder(p, open_=True)),
    'folder': lambda p: folder(p),
    'newfolder': lambda p: (folder(p), line(p, 12, 0, 12, 6, 'r', 1.5), line(p, 9, 3, 15, 3, 'r', 1.5)),
    'save': lambda p: (rect(p, 1, 1, 14, 14, 'b', 'k'), rect(p, 4, 1, 8, 5, 'w', 'k'), rect(p, 4, 9, 8, 6, 'lg', 'k'),
                       rect(p, 9, 2, 2, 3, 'k', None)),
    'convert': lambda p: (picture(p, 0, 0, 10, 9), page(p, 7, 5, 8, 10), arrow(p, 'r', 'r', 9, 12, 3)),
    'batch': lambda p: (picture(p, 4, 0, 11, 9), picture(p, 2, 3, 11, 9), picture(p, 0, 6, 11, 9)),
    'print': lambda p: (rect(p, 4, 1, 8, 6, 'w'), rect(p, 1, 6, 14, 6, 'lg'), rect(p, 4, 10, 8, 5, 'w'),
                        line(p, 5, 12, 11, 12, 'g'), rect(p, 12, 8, 2, 1, 'gr', None)),
    'rename': lambda p: (rect(p, 1, 5, 14, 7, 'w'), line(p, 4, 7, 4, 10, 'k'), line(p, 6, 8, 11, 8, 'g'),
                         line(p, 6, 10, 9, 10, 'g')),
    'copy': lambda p: (page(p, 1, 1, 9, 11), page(p, 6, 4, 9, 11)),
    'move': lambda p: (page(p, 1, 1, 9, 12), arrow(p, 'r', 'gr', 10, 10, 5)),
    'delete': lambda p: (line(p, 3, 3, 13, 13, 'r', 3), line(p, 13, 3, 3, 13, 'r', 3)),
    'edit': lambda p: (page(p, 1, 1, 10, 14), poly(p, [(7, 13), (8, 10), (14, 4), (15, 5), (9, 11)], 'y', 'k')),
    'undo': lambda p: curved(p, False),
    'redo': lambda p: curved(p, True),
    'filter': lambda p: poly(p, [(1, 2), (15, 2), (10, 8), (10, 14), (6, 12), (6, 8)], 'lb', 'k'),
    'rotl': lambda p: curved(p, False),
    'rotr': lambda p: curved(p, True),
    'fliph': lambda p: (poly(p, [(7, 2), (7, 14), (1, 14)], 'lb', 'k'), poly(p, [(9, 2), (9, 14), (15, 14)], 'w', 'k')),
    'flipv': lambda p: (poly(p, [(2, 7), (14, 7), (14, 1)], 'lb', 'k'), poly(p, [(2, 9), (14, 9), (14, 15)], 'w', 'k')),
    'crop': lambda p: (line(p, 4, 0, 4, 12, 'k', 2), line(p, 4, 12, 16, 12, 'k', 2), line(p, 0, 4, 12, 4, 'k', 2),
                       line(p, 12, 4, 12, 16, 'k', 2)),
    'resize': lambda p: (rect(p, 1, 6, 9, 9, 'sky'), rect(p, 1, 1, 14, 14, None, 'g'), arrow(p, 'u', 'r', 12, 5, 3)),
    'gray': lambda p: (rect(p, 1, 2, 7, 12, 'g'), rect(p, 8, 2, 7, 12, 'lg')),
    'depth': lambda p: (rect(p, 1, 2, 5, 12, 'r', None), rect(p, 6, 2, 5, 12, 'gr', None), rect(p, 11, 2, 4, 12, 'b', None),
                        rect(p, 1, 2, 14, 12, None, 'k')),
    'enhance': lambda p: (_sun(p)),
    'view': lambda p: picture(p),
    'list': lambda p: [line(p, 2, y, 14, y, 'k', 1.5) for y in (3, 6, 9, 12)],
    'fullscreen': lambda p: (rect(p, 1, 2, 14, 12, 'w'), [arrow(p, d, 'b', x, y, 3) for d, x, y in
                                                          (('u', 8, 5), ('d', 8, 11))]),
    'slideshow': lambda p: (rect(p, 1, 2, 14, 10, 'w'), poly(p, [(6, 4), (11, 7), (6, 10)], 'gr', 'k'),
                            line(p, 8, 12, 8, 15), line(p, 5, 15, 11, 15)),
    'zoomin': lambda p: magnifier(p, '+'),
    'zoomout': lambda p: magnifier(p, '-'),
    'fit': lambda p: (rect(p, 1, 1, 14, 14, None, 'g'), rect(p, 4, 4, 8, 8, 'sky'), arrow(p, 'u', 'b', 8, 3, 2)),
    'actual': lambda p: (rect(p, 1, 1, 14, 14, 'w'), _text(p, '1:1')),
    'thumbs': lambda p: [rect(p, x, y, 6, 6, 'sky') for x in (1, 9) for y in (1, 9)],
    'details': lambda p: [(rect(p, 1, y, 3, 3, 'sky'), line(p, 6, y + 1.5, 15, y + 1.5)) for y in (1, 6, 11)],
    'listview': lambda p: [(rect(p, x, y, 2, 2, 'sky', None), line(p, x + 3, y + 1, x + 6, y + 1))
                           for x in (1, 9) for y in (2, 7, 12)],
    'refresh': lambda p: (curved(p, True)),
    'next': lambda p: arrow(p, 'r'), 'prev': lambda p: arrow(p, 'l'),
    'first': lambda p: (arrow(p, 'l', 'gr', 9), line(p, 2, 2, 2, 14, 'k', 2)),
    'last': lambda p: (arrow(p, 'r', 'gr', 7), line(p, 14, 2, 14, 14, 'k', 2)),
    'up': lambda p: (folder(p), arrow(p, 'u', 'gr', 8, 9, 4)),
    'back': lambda p: arrow(p, 'l', 'b'), 'forward': lambda p: arrow(p, 'r', 'b'),
    'star': lambda p: _star(p),
    'info': lambda p: (_circle(p, 'b'), _text(p, 'i', 'w', bold=True)),
    'settings': lambda p: _gear(p),
    'help': lambda p: (_circle(p, 'y'), _text(p, '?', 'k', bold=True)),
    'problem': lambda p: (_circle(p, 'r'), _text(p, '!', 'w', bold=True)),
    'note': lambda p: (rect(p, 3, 1, 10, 14, 'y'), line(p, 5, 5, 11, 5, 'k', 1), line(p, 5, 8, 11, 8, 'k', 1)),
    'oldphoto': lambda p: (rect(p, 2, 3, 12, 10, 'lg'), line(p, 2, 13, 14, 3, 'r', 2)),
    'beforeafter': lambda p: (rect(p, 1, 2, 7, 12, 'lg'), rect(p, 8, 2, 7, 12, 'sky'), line(p, 8, 0, 8, 16, 'r', 2)),
    'app': lambda p: (rect(p, 0, 1, 16, 14, 'w', 'k'), picture(p, 2, 3, 12, 10)),
}


def _text(p, s, color='k', bold=False):
    f = p.font()
    f.setPixelSize(9 if len(s) > 1 else 11)
    f.setBold(bold or len(s) > 1)
    p.setFont(f)
    _pen(p, color)
    p.drawText(QRectF(0, 0, 16, 16), Qt.AlignmentFlag.AlignCenter, s)


def _circle(p, color):
    _pen(p, 'k')
    _fill(p, color)
    p.drawEllipse(QRectF(1.5, 1.5, 13, 13))


def _sun(p):
    import math
    _pen(p, 'dy', 1.5)
    for i in range(8):
        a = i * math.pi / 4
        line(p, 8 + 4.5 * math.cos(a), 8 + 4.5 * math.sin(a), 8 + 7 * math.cos(a), 8 + 7 * math.sin(a), 'dy', 1.5)
    _pen(p, 'dy')
    _fill(p, 'y')
    p.drawEllipse(QRectF(4.5, 4.5, 7, 7))


def _gear(p):
    import math
    pts = []
    for i in range(16):
        r = 7 if i % 2 == 0 else 5.2
        a = i * math.pi / 8
        pts.append((8 + r * math.cos(a), 8 + r * math.sin(a)))
    poly(p, pts, 'lg', 'k')
    _pen(p, 'k')
    _fill(p, 'w')
    p.drawEllipse(QRectF(5.5, 5.5, 5, 5))


NAV, VIEW, EDIT, FILE, OK, BAD, GRAY, GOLD, AI = ('#1a5fb4', '#0b7a75', '#c4581a', '#2b59a6', '#2e7d32', '#c62828',
                                                 '#4f5b66', '#d49b00', '#7b1fa2')
MDI = {   # název ikony -> (Material Design Icons 6, barva)
    'open': ('folder-open-outline', GOLD), 'folder': ('folder-outline', GOLD), 'newfolder': ('folder-plus-outline', GOLD),
    'save': ('content-save-outline', FILE), 'convert': ('file-replace-outline', FILE), 'batch': ('image-multiple-outline', FILE),
    'print': ('printer-outline', GRAY), 'rename': ('rename-box-outline', GRAY), 'copy': ('content-copy', FILE),
    'move': ('file-move-outline', FILE), 'delete': ('delete-outline', BAD), 'edit': ('pencil-outline', EDIT),
    'undo': ('undo', EDIT), 'redo': ('redo', EDIT), 'history': ('history', EDIT), 'filter': ('filter-outline', GRAY),
    'rotl': ('rotate-left', EDIT), 'rotr': ('rotate-right', EDIT), 'fliph': ('flip-horizontal', EDIT),
    'flipv': ('flip-vertical', EDIT), 'crop': ('crop', EDIT), 'resize': ('resize', EDIT),
    'gray': ('image-filter-black-white', EDIT), 'depth': ('palette-outline', EDIT), 'enhance': ('brightness-6', EDIT),
    'view': ('image-outline', VIEW), 'list': ('view-list-outline', GRAY), 'fullscreen': ('fullscreen', VIEW),
    'slideshow': ('presentation-play', VIEW), 'zoomin': ('magnify-plus-outline', GRAY), 'zoomout': ('magnify-minus-outline', GRAY),
    'fit': ('fit-to-screen-outline', GRAY), 'actual': ('numeric-1-box-outline', GRAY), 'thumbs': ('view-grid-outline', GRAY),
    'details': ('view-list-outline', GRAY), 'listview': ('format-list-bulleted', GRAY), 'refresh': ('refresh', NAV),
    'next': ('chevron-right', NAV), 'prev': ('chevron-left', NAV), 'first': ('page-first', NAV), 'last': ('page-last', NAV),
    'down': ('chevron-down', GRAY), 'up': ('folder-arrow-up-outline', NAV), 'back': ('arrow-left', NAV), 'forward': ('arrow-right', NAV),
    'star': ('star', GOLD), 'info': ('information-outline', NAV), 'settings': ('cog-outline', GRAY),
    'help': ('help-circle-outline', NAV), 'compare': ('compare', VIEW), 'dupes': ('content-duplicate', VIEW),
    'sort': ('tag-arrow-right-outline', OK), 'ai': ('robot-outline', AI), 'assoc': ('open-in-app', GRAY),
    'tag': ('tag-outline', GOLD), 'sheet': ('view-dashboard-outline', VIEW),
    'beforeafter': ('compare-horizontal', EDIT), 'problem': ('lifebuoy', BAD),
    'note': ('note-text-outline', GOLD), 'describe': ('image-text', GOLD), 'oldphoto': ('image-auto-adjust', EDIT),
    'search': ('magnify', NAV), 'ocr': ('text-recognition', VIEW), 'tips': ('lightbulb-on-outline', GOLD),
    'pin': ('pin-outline', GRAY),
    'vektor': ('vector-polyline-edit', EDIT), 'v_vyber': ('cursor-default-outline', GRAY), 'v_cara': ('vector-line', NAV),
    'v_lomena': ('vector-polyline', NAV), 'v_obdelnik': ('vector-rectangle', NAV), 'v_kruznice': ('vector-circle-variant', NAV),
    'v_oblouk': ('vector-curve', NAV), 'v_text': ('format-text', NAV), 'v_kota': ('arrow-expand-horizontal', VIEW),
    'v_poznamka': ('comment-text-outline', GOLD), 'v_mereni': ('ruler', VIEW), 'v_meritko': ('ruler-square', VIEW),
    'v_orez': ('content-cut', EDIT), 'v_protahnout': ('arrow-expand-right', EDIT), 'v_rozdelit': ('ray-start-end', EDIT),
    'v_vzor': ('image-search-outline', AI),
}
ICON_PX = 18           # panel nástrojů (o ~10 % víc než klasických 16 px)


SIZES = (16, 18, 20, 24, 32, 48)
_family = []


def _font_family():
    """Rodina písma MDI z přibalené podmnožiny (jen pro tento proces, nic se neinstaluje do systému)."""
    if not _family:
        import os
        from PySide6.QtGui import QFontDatabase
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'resources', 'mdi6-subset.ttf')
        try:
            with open(path, 'rb') as fh:
                fid = QFontDatabase.addApplicationFontFromData(fh.read())
            fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        except OSError:
            fams = []
        _family.append(fams[0] if fams else '')
    return _family[0]


def _glyph(family, code, color, size, dpr):
    from PySide6.QtGui import QColor, QFont
    pm = QPixmap(round(size * dpr), round(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    f = QFont(family)
    f.setPixelSize(size)
    f.setStyleStrategy(QFont.StyleStrategy.NoFontMerging)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QRectF(0, 0, size, size), int(Qt.AlignmentFlag.AlignCenter), chr(code))
    p.end()
    return pm


def _mdi(name):
    """Barevná ikona z písma Material Design Icons: hotové obrázky pro běžné velikosti (žádný engine v Pythonu)."""
    spec = MDI.get(name)
    if spec is None:
        return None
    from .mdi_codes import CODES
    family = _font_family()
    code = CODES.get(spec[0])
    if not family or code is None:
        return None
    from PySide6.QtGui import QGuiApplication
    scr = QGuiApplication.primaryScreen()
    dpr = max(1.0, scr.devicePixelRatio() if scr else 1.0)
    ic = QIcon()
    for size in SIZES:
        ic.addPixmap(_glyph(family, code, spec[1], size, dpr), QIcon.Mode.Normal)
        ic.addPixmap(_glyph(family, code, '#a8a8a8', size, dpr), QIcon.Mode.Disabled)
    return ic


def icon(name: str) -> QIcon:
    if name in _cache:
        return _cache[name]
    ic = _mdi(name)
    if ic is not None:
        _cache[name] = ic
        return ic
    fn = DRAW.get(name)
    ic = QIcon()
    if fn:
        for size in (16, 24, 32, 48):
            pm = QPixmap(size, size)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, size > 16)
            p.scale(size / 16, size / 16)
            fn(p)
            p.end()
            ic.addPixmap(pm)
    _cache[name] = ic
    return ic


def app_pixmap(size=256) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 16, size / 16)
    DRAW['app'](p)
    p.end()
    return pm
