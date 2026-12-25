"""Výkres → DXF (R12, čte ho AutoCAD, LibreCAD, QCAD, CorelDraw i Inkscape). Osa y míří nahoru, délky jsou ve skutečných
jednotkách (bez měřítka v bodech obrázku). Tloušťku čar R12 neumí: rozlišují ji vrstvy, plné tvary jsou z výplní SOLID.
"""
import math

from . import vekgeo
from .vektor import ASCENT

ACI = {1: (255, 0, 0), 2: (255, 255, 0), 3: (0, 255, 0), 4: (0, 255, 255), 5: (0, 0, 255), 6: (255, 0, 255), 7: (0, 0, 0),
       8: (128, 128, 128), 9: (192, 192, 192), 30: (255, 127, 0), 34: (153, 76, 0), 94: (0, 127, 0), 174: (0, 0, 127),
       14: (127, 0, 0), 214: (127, 0, 127), 42: (204, 153, 0)}


def aci(color):
    """Nejbližší barva z palety AutoCADu (černá = 7, na tmavém pozadí se ukáže bíle)."""
    c = color.lstrip('#')
    rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) if len(c) == 6 else (0, 0, 0)
    return min(ACI, key=lambda k: sum((a - b) ** 2 for a, b in zip(ACI[k], rgb)))


def _f(v):
    t = f'{v:.6f}'.rstrip('0')
    return t + '0' if t.endswith('.') else t


def _str(text):
    """Text pro DXF: znaky mimo cp1250 jako \\U+XXXX, stupně a průměr zvláštními značkami."""
    out = []
    for c in text.replace('\r', ' ').replace('\n', ' '):
        try:
            c.encode('cp1250')
            out.append(c)
        except UnicodeEncodeError:
            out.append(f'\\U+{ord(c):04X}' if ord(c) < 0x10000 else '?')
    return ''.join(out).strip() or ' '


def triangles(poly):
    """Mnohoúhelník bez děr → trojúhelníky (odřezávání uší)."""
    p = [q for i, q in enumerate(poly) if q != poly[i - 1]]
    if len(p) < 3:
        return []
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) < 0:
        p.reverse()

    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    out, guard = [], 0
    while len(p) > 3 and guard < 4 * len(poly) + 20:
        guard += 1
        for i in range(len(p)):
            a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
            if turn(a, b, c) <= 1e-12:
                if abs(turn(a, b, c)) <= 1e-12:                   # zbytečný bod na rovné hraně
                    del p[i]
                    break
                continue
            if not any(turn(a, b, q) >= 0 and turn(b, c, q) >= 0 and turn(c, a, q) >= 0 for q in p if q not in (a, b, c)):
                out.append((a, b, c))
                del p[i]
                break
        else:
            break
    return out + ([tuple(p)] if len(p) == 3 else [])


class _Writer:
    def __init__(self, d):
        self.d, self.k, self.h, self.rows = d, d.per_px or 1.0, d.size[1], []
        self.types = {}
        for s in d.shapes.values():
            if s.dash and s.dash not in self.types:
                self.types[s.dash] = f'CARKY{len(self.types) + 1}'

    def add(self, *pairs):
        for code, value in pairs:
            self.rows += [str(code), _f(value) if isinstance(value, float) else str(value)]

    def xy(self, p, code=10):
        return (code, float(p[0] * self.k)), (code + 10, float((self.h - p[1]) * self.k)), (code + 20, 0.0)

    def head(self, s, kind):
        out = [(0, kind), (8, _str(s.layer))]
        if s.color:
            out.append((62, aci(s.color)))
        if s.dash:
            out.append((6, self.types[s.dash]))
        return out

    # ---------- tvary ----------
    def line(self, s, a, b):
        self.add(*self.head(s, 'LINE'), *self.xy(a), *self.xy(b, 11))

    def poly(self, s, pts, closed, width=0.0):
        w = float(width * self.k)
        self.add(*self.head(s, 'POLYLINE'), (66, 1), *self.xy((0, self.h)), (70, int(closed)), (40, w), (41, w))
        for p in pts:
            self.add((0, 'VERTEX'), (8, _str(s.layer)), *self.xy(p))
        self.add((0, 'SEQEND'), (8, _str(s.layer)))

    def solid(self, s, pts):
        for a, b, c in triangles(pts):
            self.add(*self.head(s, 'SOLID'), *self.xy(a), *self.xy(b, 11), *self.xy(c, 12), *self.xy(c, 13))

    def disk(self, s):
        """Plný kruh: lomená čára ze dvou půlkruhů široká jako poloměr."""
        (x, y), w = s.pts[0], float(s.r * self.k)
        self.add(*self.head(s, 'POLYLINE'), (66, 1), *self.xy((0, self.h)), (70, 1), (40, w), (41, w))
        for dx in (-.5, .5):
            self.add((0, 'VERTEX'), (8, _str(s.layer)), *self.xy((x + dx * s.r, y)), (42, 1.0))
        self.add((0, 'SEQEND'), (8, _str(s.layer)))

    def text(self, s, x, y, rot, size, text):
        """Řádky textu; DXF chce levý dolní roh účaří a výšku velkých písmen."""
        c, q = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        for i, row in enumerate(text.split('\n')):
            up = (ASCENT + vekgeo.LINE_H * i) * size
            self.add(*self.head(s, 'TEXT'), *self.xy((x - up * q, y + up * c)), (40, float(size * .716 * self.k)), (1, _str(row)),
                     (50, float(-rot % 360)))

    def shape(self, s):
        d = self.d
        if s.kind == 'cara':
            self.line(s, *s.pts)
        elif s.kind == 'lomena':
            if s.fill and s.closed:
                self.solid(s, list(s.pts))
            if s.w or not s.fill:
                self.poly(s, s.pts, s.closed)
        elif s.kind == 'kruh':
            if s.fill:
                self.disk(s)
            else:
                self.add(*self.head(s, 'CIRCLE'), *self.xy(s.pts[0]), (40, float(s.r * self.k)))
        elif s.kind == 'oblouk':
            self.add(*self.head(s, 'ARC'), *self.xy(s.pts[0]), (40, float(s.r * self.k)), (50, float(-s.a1 % 360)),
                     (51, float(-s.a0 % 360)))
        elif s.kind == 'text' and not s.text and s.cut in d.cuts:
            h, polys = d.cuts[s.cut]
            k, r = s.size * vekgeo.LINE_H / (h or 1), math.radians(s.rot)
            c, q, (x0, y0) = k * math.cos(r), k * math.sin(r), s.pts[0]
            for p in polys:
                self.poly(s, [(x0 + x * c - y * q, y0 + x * q + y * c) for x, y in p], True)
        elif s.kind == 'text' and s.text:
            self.text(s, *s.pts[0], s.rot, s.size, s.text)
        elif s.kind == 'kota':
            segs, arrows, (x, y, rot) = vekgeo.dim_parts(s, d.dim_text(s))
            for a, b in segs:
                self.line(s, a, b)
            for p in arrows:
                self.solid(s, p)
            self.text(s, x, y, rot, s.size or vekgeo.DIM_SIZE, d.dim_text(s))
        elif s.kind == 'poznamka':
            r = .6 * (s.size or vekgeo.NOTE_SIZE)
            self.add(*self.head(s, 'CIRCLE'), *self.xy(s.pts[0]), (40, float(r * self.k)))
            self.text(s, s.pts[0][0] + 1.6 * r, s.pts[0][1] - r, 0.0, s.size or vekgeo.NOTE_SIZE, s.text)

    # ---------- soubor ----------
    def run(self):
        d, k = self.d, self.k
        w, h = float(d.size[0] * k), float(d.size[1] * k)
        unit = {'mm': 4, 'cm': 5, 'm': 6, 'km': 7}.get(d.unit, 0) if d.per_px else 0
        self.add((0, 'SECTION'), (2, 'HEADER'), (9, '$ACADVER'), (1, 'AC1009'), (9, '$DWGCODEPAGE'), (3, 'ANSI_1250'),
                 (9, '$INSUNITS'), (70, unit), (9, '$EXTMIN'), (10, 0.0), (20, 0.0), (30, 0.0), (9, '$EXTMAX'), (10, w), (20, h),
                 (30, 0.0), (9, '$LTSCALE'), (40, 1.0), (0, 'ENDSEC'))
        self.add((0, 'SECTION'), (2, 'TABLES'), (0, 'TABLE'), (2, 'LTYPE'), (70, 1 + len(self.types)))
        self.add((0, 'LTYPE'), (2, 'CONTINUOUS'), (70, 0), (3, 'Solid line'), (72, 65), (73, 0), (40, 0.0))
        for dash, name in self.types.items():
            on, off = (float(v * k) for v in dash)
            self.add((0, 'LTYPE'), (2, name), (70, 0), (3, '_ _ _ _'), (72, 65), (73, 2), (40, on + off), (49, on), (49, -off))
        self.add((0, 'ENDTAB'), (0, 'TABLE'), (2, 'LAYER'), (70, 1 + len(d.layers)))
        self.add((0, 'LAYER'), (2, '0'), (70, 0), (62, 7), (6, 'CONTINUOUS'))
        for q in d.layers:
            self.add((0, 'LAYER'), (2, _str(q.name)), (70, 4 if q.locked else 0), (62, aci(q.color) * (1 if q.visible else -1)),
                     (6, 'CONTINUOUS'))
        self.add((0, 'ENDTAB'), (0, 'TABLE'), (2, 'STYLE'), (70, 1), (0, 'STYLE'), (2, 'STANDARD'), (70, 0), (40, 0.0), (41, 1.0),
                 (50, 0.0), (71, 0), (42, 2.5), (3, 'arial.ttf'), (4, ''), (0, 'ENDTAB'), (0, 'ENDSEC'))
        self.add((0, 'SECTION'), (2, 'BLOCKS'), (0, 'ENDSEC'), (0, 'SECTION'), (2, 'ENTITIES'))
        for s in d.shapes.values():
            self.shape(s)
        self.add((0, 'ENDSEC'), (0, 'EOF'))
        return ('\r\n'.join(self.rows) + '\r\n').encode('cp1250', 'replace')


def dumps(d):
    return _Writer(d).run()


def needs_outline(d):
    """Kolik textů z předlohy ještě nikdo nepřepsal: do DXF jdou jen jako obrysy písmen."""
    return sum(1 for s in d.shapes.values() if s.kind == 'text' and not s.text and s.cut in d.cuts)
