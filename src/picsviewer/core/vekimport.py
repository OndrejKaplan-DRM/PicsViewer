"""Prvky libovolného SVG → tvary výkresu: čáry, cesty, křivky, kružnice, texty, vrstvy, transformace a styly.

Vrací `Item`y s absolutními souřadnicemi; vlastní soubory z nich `veksvg` pozná podle čísel tvarů v `id`.
"""
import math
import re
from dataclasses import dataclass

from . import vekgeo, vektor
from .vektor import Shape

INK = '{http://www.inkscape.org/namespaces/inkscape}'
SODI = '{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}'
HREF = '{http://www.w3.org/1999/xlink}href'
NUM = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')
CMD = re.compile(r'([MmLlHhVvCcSsQqTtAaZz])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)')
KEEP = ('stroke', 'stroke-width', 'stroke-dasharray', 'fill', 'font-size', 'text-anchor', 'display', 'visibility', 'color')
SKIP = ('defs', 'metadata', 'symbol', 'clipPath', 'mask', 'marker', 'pattern', 'style', 'linearGradient', 'radialGradient',
        'filter', 'script', 'title', 'desc', 'namedview')
ONE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
NAMES = {'black': '#000000', 'white': '#ffffff', 'red': '#ff0000', 'green': '#008000', 'blue': '#0000ff', 'yellow': '#ffff00',
         'gray': '#808080', 'grey': '#808080', 'orange': '#ffa500', 'brown': '#a52a2a', 'purple': '#800080', 'navy': '#000080',
         'silver': '#c0c0c0', 'maroon': '#800000', 'lime': '#00ff00', 'cyan': '#00ffff', 'magenta': '#ff00ff'}


@dataclass
class Item:
    key: str                         # nejbližší id tvaru („t12“), nebo ''
    layer: str
    shape: Shape
    note: str = ''
    outline: tuple = ()              # obrysy písma, když je tvar složená vyplněná cesta


def nums(text):
    return [float(v) for v in NUM.findall(text or '')]


def mul(a, b):
    """Složení transformací: nejdřív b, pak a."""
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def transform(text):
    m = ONE
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', text or ''):
        v = nums(args)
        if name == 'matrix' and len(v) == 6:
            t = tuple(v)
        elif name == 'translate' and v:
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale' and v:
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == 'rotate' and v:
            r = math.radians(v[0])
            t = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
            if len(v) == 3:
                t = mul(mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == 'skewX' and v:
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == 'skewY' and v:
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            continue
        m = mul(m, t)
    return m


def scale_of(m):
    return math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))


def similar(m):
    """Zachovává transformace kružnice?"""
    k = scale_of(m)
    return abs(math.hypot(m[0], m[1]) - k) < 1e-3 * k and abs(math.hypot(m[2], m[3]) - k) < 1e-3 * k


def color(v, current=''):
    """Barva jako #rrggbb, '' = žádná."""
    v = (v or '').strip().lower()
    if v in ('', 'none', 'transparent'):
        return ''
    if v == 'currentcolor':
        return color(current) or '#000000'
    if re.fullmatch(r'#[0-9a-f]{6}', v):
        return v
    if re.fullmatch(r'#[0-9a-f]{3}', v):
        return '#' + ''.join(c * 2 for c in v[1:])
    if v.startswith('rgb'):
        q = [round(float(a) * (2.55 if p else 1)) for a, p in re.findall(r'([\d.]+)(%?)', v)[:3]]
        return '#%02x%02x%02x' % tuple(min(255, c) for c in q) if len(q) == 3 else '#000000'
    return NAMES.get(v, '#000000')


# ---------- cesty ----------
def _bezier(p, n=16):
    out = []
    for i in range(1, n + 1):
        t, u = i / n, 1 - i / n
        if len(p) == 4:
            k = (u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t)
        else:
            k = (u * u, 2 * u * t, t * t)
        out.append((sum(a * q[0] for a, q in zip(k, p)), sum(a * q[1] for a, q in zip(k, p))))
    return out


def _arc(x1, y1, rx, ry, phi, large, sweep, x2, y2):
    """Eliptický oblouk SVG → (cx, cy, rx, ry, otočení, začátek, rozsah) ve stupních."""
    rx, ry, r = abs(rx), abs(ry), math.radians(phi)
    c, s = math.cos(r), math.sin(r)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = c * dx + s * dy, -s * dx + c * dy
    lam = (xp / rx) ** 2 + (yp / ry) ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    d = (rx * yp) ** 2 + (ry * xp) ** 2
    q = math.sqrt(max(0.0, (rx * ry) ** 2 - d) / d) if d else 0.0
    q = -q if large == sweep else q
    cxp, cyp = q * rx * yp / ry, -q * ry * xp / rx
    a = math.degrees(math.atan2((yp - cyp) / ry, (xp - cxp) / rx))
    b = math.degrees(math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx))
    span = (b - a) % 360
    return (c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2, rx, ry, phi, a,
            span if sweep else span - 360)


def _arc_points(arc, n=None):
    cx, cy, rx, ry, phi, a, span = arc
    n = n or max(4, int(abs(span) / 5))
    c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    out = []
    for i in range(1, n + 1):
        t = math.radians(a + span * i / n)
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append((cx + c * x - s * y, cy + s * x + c * y))
    return out


def path(d):
    """Cesta → [(body, uzavřená, oblouk nebo None)]; oblouk jen u části z jediného kruhového oblouku."""
    tok = [(a, float(b) if b else 0.0) for a, b in CMD.findall(d or '')]
    out, i, cmd = [], 0, ''
    pts, arcs, x, y, last = [], [], 0.0, 0.0, None

    def flush(closed=False):
        if len(pts) > 1:
            only = arcs[0] if len(arcs) == 1 and arcs[0] is not None and not closed else None
            out.append((list(pts), closed, only))

    def take(n):
        nonlocal i
        v = [q[1] for q in tok[i:i + n]]
        if len(v) < n or any(q[0] for q in tok[i:i + n]):
            raise ValueError('Neúplná cesta v SVG.')
        i += n
        return v
    while i < len(tok):
        if tok[i][0]:
            cmd = tok[i][0]
            i += 1
        rel, c = cmd.islower(), cmd.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if c == 'Z':
            flush(True)
            x, y = pts[0] if pts else (x, y)
            pts, arcs, last = [(x, y)], [], None
            if i < len(tok) and not tok[i][0]:
                break
            continue
        if c == 'M':
            flush()
            a, b = take(2)
            x, y = ox + a, oy + b
            pts, arcs, last = [(x, y)], [], None
            cmd = 'l' if rel else 'L'
            continue
        if not pts:
            pts = [(x, y)]
        if c == 'A':
            rx, ry, phi, large, sweep, a, b = take(7)
            nx, ny = ox + a, oy + b
            if rx and ry and (nx, ny) != (x, y):
                arc = _arc(x, y, rx, ry, phi, bool(large), bool(sweep), nx, ny)
                pts += _arc_points(arc)
                pts[-1] = (nx, ny)
                arcs.append(arc if abs(arc[2] - arc[3]) < 1e-3 * arc[2] else None)
            x, y, last = nx, ny, None
            continue
        arcs.append(None)
        if c in 'LHV':
            v = take(2) if c == 'L' else take(1)
            x, y = (ox + v[0], oy + v[1]) if c == 'L' else (ox + v[0], y) if c == 'H' else (x, oy + v[0])
            pts.append((x, y))
            last = None
            continue
        v = take({'C': 6, 'S': 4, 'Q': 4, 'T': 2}[c])
        q = [(ox + v[k], oy + v[k + 1]) for k in range(0, len(v), 2)]
        if c in 'ST':
            same = last and last[0] == ('C' if c == 'S' else 'Q')
            q.insert(0, (2 * x - last[1][0], 2 * y - last[1][1]) if same else (x, y))
        pts += _bezier([(x, y), *q])
        last = ('C' if c in 'CS' else 'Q', q[-2])
        x, y = q[-1]
    flush()
    return out


# ---------- strom ----------
def _css(root):
    """Třídy z <style> (jen jednoduché .jméno {…})."""
    out = {}
    for e in root.iter():
        if isinstance(e.tag, str) and e.tag.endswith('}style') or e.tag == 'style':
            for name, body in re.findall(r'\.([\w-]+)\s*\{([^}]*)\}', e.text or ''):
                out.setdefault(name, {}).update(_style(body))
    return out


def _style(text):
    return {k.strip(): v.strip() for k, _, v in (q.partition(':') for q in (text or '').split(';')) if v}


def _px(v, default=0.0):
    """Délka v bodech dokumentu ('12', '3mm', '10pt')."""
    m = re.match(r'\s*([-+\d.eE]+)\s*(\w*)', v or '')
    if not m:
        return default
    k = {'mm': 96 / vekgeo.MM_INCH, 'cm': 96 / 2.54, 'in': 96, 'pt': 96 / 72, 'pc': 16}.get(m[2], 1)
    try:
        return float(m[1]) * k
    except ValueError:
        return default


class Reader:
    def __init__(self, root):
        self.root, self.items, self.css = root, [], _css(root)
        self.ids = {e.get('id'): e for e in root.iter() if e.get('id')}
        self.layers, self.skipped, self.background = [], 0, ''

    def run(self):
        self._walk(self.root, ONE, {}, 'Čáry', '', '', 0)
        return self

    def _walk(self, e, m, st, layer, key, note, depth):
        tag = e.tag.rsplit('}', 1)[-1] if isinstance(e.tag, str) else ''
        if tag in SKIP or not tag or depth > 60:
            return
        own = {k: e.get(k) for k in KEEP if e.get(k) is not None}
        for c in (e.get('class') or '').split():
            own.update({k: v for k, v in self.css.get(c, {}).items() if k in KEEP})
        own.update({k: v for k, v in _style(e.get('style')).items() if k in KEEP})
        if e.get(INK + 'groupmode') == 'layer':
            layer = e.get(INK + 'label') or e.get('id') or layer
            if layer not in [q.name for q in self.layers]:
                self.layers.append(vektor.Layer(layer, color(own.get('stroke')) or '#000000', own.get('display') != 'none',
                                                e.get(SODI + 'insensitive') == 'true'))
            own.pop('display', None)                              # skrytá vrstva se načte jako skrytá
        elif own.get('display') == 'none':
            return
        st = {**{k: v for k, v in st.items() if k != 'display'}, **own}
        m = mul(m, transform(e.get('transform')))
        eid = e.get('id') or ''
        key = eid if re.fullmatch(r't\d+', eid) else key
        title = next((q.text for q in e if isinstance(q.tag, str) and q.tag.endswith('title')), None)
        note = title if title else note
        if tag in ('svg', 'g', 'a', 'switch'):
            for q in e:
                self._walk(q, m, st, layer, key, note, depth + 1)
        elif tag == 'use':
            q = self.ids.get((e.get(HREF) or e.get('href') or '').lstrip('#'))
            if q is not None:
                m = mul(m, (1, 0, 0, 1, _px(e.get('x')), _px(e.get('y'))))
                for s in (list(q) if q.tag.endswith('symbol') else [q]):
                    self._walk(s, m, st, layer, key, note, depth + 1)
        elif tag == 'image':
            if eid == 'predloha':
                self.background = e.get(HREF) or e.get('href') or ''
            else:
                self.skipped += 1
        else:
            self._shape(tag, e, m, st, layer, key, note)

    def _add(self, layer, key, note, shape, outline=()):
        self.items.append(Item(key, layer, shape, note, outline))

    def _look(self, m, st, layer):
        k = scale_of(m)
        cur = st.get('color', '')
        dash = nums(st.get('stroke-dasharray')) if st.get('stroke-dasharray') not in (None, 'none') else []
        stroke = color(st.get('stroke'), cur)
        base = next((q.color for q in self.layers if q.name == layer), '#000000')
        return {'layer': layer, 'w': _px(st.get('stroke-width'), 1.0) * k if stroke else 0.0,
                'color': '' if stroke == base else stroke, 'dash': tuple((dash * 2)[:2] if dash else ()),
                'fill': color(st.get('fill', '#000000'), cur)}

    def _poly(self, pts, closed, m, look, layer, key, note):
        pts = [apply(m, *p) for p in pts]
        if closed and len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-6:
            pts.pop()
        fill = look['fill']
        if len(pts) == 2 and not closed:
            self._add(layer, key, note, Shape('cara', tuple(pts), **{**look, 'fill': ''}))
        elif len(pts) > 2 and (look['w'] or fill):
            self._add(layer, key, note, Shape('lomena', tuple(pts), closed=closed or bool(fill), **look))

    def _shape(self, tag, e, m, st, layer, key, note):
        look = self._look(m, st, layer)
        g = {k: _px(e.get(k)) for k in ('x', 'y', 'x1', 'y1', 'x2', 'y2', 'cx', 'cy', 'r', 'rx', 'ry', 'width', 'height')}
        if tag == 'line':
            self._poly([(g['x1'], g['y1']), (g['x2'], g['y2'])], False, m, look, layer, key, note)
        elif tag in ('polyline', 'polygon'):
            v = nums(e.get('points'))
            self._poly(list(zip(v[::2], v[1::2])), tag == 'polygon', m, look, layer, key, note)
        elif tag == 'rect' and g['width'] and g['height']:
            x, y, w, h = g['x'], g['y'], g['width'], g['height']
            self._poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True, m, look, layer, key, note)
        elif tag in ('circle', 'ellipse'):
            rx, ry = (g['r'], g['r']) if tag == 'circle' else (g['rx'], g['ry'])
            if rx and abs(rx - ry) < 1e-3 * rx and similar(m):
                self._add(layer, key, note, Shape('kruh', (apply(m, g['cx'], g['cy']),), r=rx * scale_of(m), **look))
            elif rx and ry:
                self._poly(_arc_points((g['cx'], g['cy'], rx, ry, 0, 0, 360), 72), True, m, look, layer, key, note)
        elif tag == 'path':
            self._path(e.get('d'), m, look, layer, key, note)
        elif tag == 'text':
            self._text(e, m, st, layer, key, note)

    def _path(self, d, m, look, layer, key, note):
        try:
            parts = path(d)
        except (ValueError, KeyError, ZeroDivisionError):
            self.skipped += 1
            return
        if look['fill'] and len(parts) > 1:                      # písmo převedené na obrysy, tvar s dírou
            pts = [[apply(m, *p) for p in q[0]] for q in parts]
            x0, y0 = min(p[0] for q in pts for p in q), min(p[1] for q in pts for p in q)
            x1, y1 = max(p[0] for q in pts for p in q), max(p[1] for q in pts for p in q)
            self._add(layer, key, note, Shape('text', ((x0, y0),), layer=layer, size=max(y1 - y0, .1) / vekgeo.LINE_H, box_w=x1 - x0,
                                              color=look['fill'] if look['fill'] != '#000000' else ''),
                      tuple([(x - x0, y - y0) for x, y in q] for q in pts))
            return
        for pts, closed, arc in parts:
            if arc and similar(m):
                cx, cy, r, _, phi, a, span = arc
                p, q = apply(m, *pts[0]), apply(m, *pts[-1])
                c = apply(m, cx, cy)
                flip = m[0] * m[3] - m[1] * m[2] < 0
                a0 = math.degrees(math.atan2(p[1] - c[1], p[0] - c[0]))
                a1 = math.degrees(math.atan2(q[1] - c[1], q[0] - c[0]))
                if (span < 0) != flip:
                    a0, a1 = a1, a0
                self._add(layer, key, note, Shape('oblouk', (c,), r=r * scale_of(m), a0=a0, a1=a0 + ((a1 - a0) % 360 or 360),
                                                  **{**look, 'fill': ''}))
            else:
                self._poly(pts, closed, m, look, layer, key, note)

    def _text(self, e, m, st, layer, key, note):
        def runs(q, x, y, size):
            style = _style(q.get('style'))
            size = _px(q.get('font-size') or style.get('font-size'), size)
            if q.get('x') is not None:
                x = (nums(q.get('x')) or [x])[0]
            if q.get('y') is not None:
                y = (nums(q.get('y')) or [y])[0]
            y += _px((q.get('dy') or '').replace('em', ''), 0) * (size if 'em' in (q.get('dy') or '') else 1)
            if (q.text or '').strip():
                yield x, y, size, q.text.strip()
            for c in q:
                for r in runs(c, x, y, size):
                    y = r[1]
                    yield r
                if (c.tail or '').strip():
                    yield x, y, size, c.tail.strip()
        size = _px(st.get('font-size'), 16.0)
        rows = list(runs(e, 0.0, 0.0, size))
        k = scale_of(m)
        rot = math.degrees(math.atan2(m[1], m[0]))
        groups = []                                              # řádky pod sebou se stejným začátkem = jeden text
        for x, y, s, t in rows:
            g = groups[-1] if groups else None
            if g and abs(g[0] - x) < .1 and abs(y - g[4] - vekgeo.LINE_H * s) < .3 * s and s == g[2]:
                g[3] += '\n' + t
                g[4] = y
            else:
                groups.append([x, y, s, t, y])
        look = color(st.get('fill', '#000000'), st.get('color', ''))
        shift = {'middle': .5, 'end': 1.0}.get(st.get('text-anchor'), 0.0)
        for x, y, s, t, _ in groups:
            x -= shift * .55 * s * max(len(q) for q in t.split('\n'))
            self._add(layer, key, note, Shape('text', (apply(m, x, y - vektor.ASCENT * s),), layer=layer, size=s * k, text=t,
                                              rot=rot, color=look if look != '#000000' else ''))
