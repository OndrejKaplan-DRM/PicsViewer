"""Výkres ↔ SVG. SVG je vlastní formát výkresu: otevře ho prohlížeč i Inkscape a program z něj zase načte všechno.

Tvary jsou obyčejné prvky SVG ve vrstvách. Co SVG neumí (měřítko, stav po rozpoznání, seznam změn), je jako JSON
v <metadata>. Když výkres mezitím upravil jiný program, platí tvary ze souboru a seznam změn se nenačte.
"""
import base64
import gzip
import json
import xml.etree.ElementTree as ET
from dataclasses import asdict, replace
from xml.sax.saxutils import escape, quoteattr

from . import vekgeo, vekimport
from .vektor import ASCENT, KEEP, NOTE_COLOR, Change, Drawing, Layer, pack, unpack

URN = 'urn:picsviewer:vykres'
HEAD = ('<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
        'xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd" xmlns:pv="%s" ' % URN)


def _n(v):
    t = f'{v:.3f}'.rstrip('0').rstrip('.')
    return '0' if t in ('-0', '') else t


def _pts(p):
    return ' '.join(f'{_n(x)},{_n(y)}' for x, y in p)


def _look(s):
    """Vlastnosti čáry a výplně; barva jen vlastní, jinak platí barva vrstvy."""
    out = f' stroke-width="{_n(s.w)}"' if s.w else ' stroke="none"'
    if s.color and s.w:
        out += f' stroke="{s.color}"'
    if s.dash:
        out += f' stroke-dasharray="{" ".join(_n(v) for v in s.dash)}"'
    return out + (f' fill="{s.fill}"' if s.fill else '')


def _text(x, y, rot, size, color, text, extra=''):
    turn = f' transform="rotate({_n(rot)} {_n(x)} {_n(y)})"' if abs(rot) > 1e-3 else ''
    rows = text.split('\n')
    body = escape(rows[0]) if len(rows) == 1 else ''.join(
        f'<tspan x="{_n(x)}" y="{_n(y + (ASCENT + vekgeo.LINE_H * i) * size)}">{escape(r)}</tspan>' for i, r in enumerate(rows))
    return (f'<text x="{_n(x)}" y="{_n(y + ASCENT * size)}" font-size="{_n(size)}" font-family="Arial, sans-serif" fill="{color}" '
            f'stroke="none"{turn}{extra}>{body}')


def _outline(d, s, ident, color):
    h, polys = d.cuts[s.cut]
    k = round(s.size, 3) * vekgeo.LINE_H / (h or 1)                        # stejné zaokrouhlení jako v `pack`
    turn = f' rotate({_n(s.rot)})' if abs(s.rot) > 1e-3 else ''
    path = ''.join('M' + ' '.join(f'{_n(round(x * 20) / 20)} {_n(round(y * 20) / 20)}' for x, y in p) + 'Z' for p in polys)
    return (f'<path{ident} fill="{color}" stroke="none" fill-rule="evenodd" '
            f'transform="translate({_n(s.pts[0][0])} {_n(s.pts[0][1])}){turn} scale({k:.6f})" d="{path}"')


def element(d, s):
    """Jeden tvar jako prvek SVG."""
    lay = d.layer(s.layer) or Layer(s.layer)
    color, ident = s.color or lay.color, f' id="t{s.id}"' if s.id else ''
    note = f'<title>{escape(s.note)}</title>' if s.note else ''

    def close(open_, tag, inner=''):
        return f'{open_}>{note}{inner}</{tag}>' if note or inner else f'{open_}/>'
    if s.kind == 'cara':
        (x1, y1), (x2, y2) = s.pts
        return close(f'<line{ident} x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}"{_look(s)}', 'line')
    if s.kind == 'lomena':
        tag = 'polygon' if s.closed else 'polyline'
        return close(f'<{tag}{ident} points="{_pts(s.pts)}"{_look(s)}', tag)
    if s.kind == 'kruh':
        return close(f'<circle{ident} cx="{_n(s.pts[0][0])}" cy="{_n(s.pts[0][1])}" r="{_n(s.r)}"{_look(s)}', 'circle')
    if s.kind == 'oblouk':
        a, b = vekgeo.arc_ends(s)
        large = int(s.a1 - s.a0 > 180)
        return close(f'<path{ident} d="M{_n(a[0])} {_n(a[1])}A{_n(s.r)} {_n(s.r)} 0 {large} 1 {_n(b[0])} {_n(b[1])}"{_look(s)}', 'path')
    if s.kind == 'text':
        if not s.text and s.cut in d.cuts:
            return close(_outline(d, s, ident, color), 'path')
        t = _text(*s.pts[0], s.rot, s.size, color, s.text or ' ', ident)
        return t.replace('>', '>' + note, 1) + '</text>'
    if s.kind == 'kota':
        segs, arrows, (x, y, rot) = vekgeo.dim_parts(s, d.dim_text(s))
        inner = ''.join(f'<line x1="{_n(a[0])}" y1="{_n(a[1])}" x2="{_n(b[0])}" y2="{_n(b[1])}"/>' for a, b in segs)
        inner += ''.join(f'<polygon points="{_pts(p)}" fill="{color}" stroke="none"/>' for p in arrows)
        inner += _text(x, y, rot, s.size or vekgeo.DIM_SIZE, color, d.dim_text(s)) + '</text>'
        return f'<g{ident} class="kota"{_look(s)}>{note}{inner}</g>'
    x, y = s.pts[0]                                              # komentář: značka s textem v bublině
    r = .6 * (s.size or vekgeo.NOTE_SIZE)
    return (f'<circle{ident} cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="#ffe08a" stroke="{s.color or NOTE_COLOR}" '
            f'stroke-width="{_n(r / 5)}"><title>{escape(s.text)}</title></circle>')


def _state(d):
    """Vše, co se do prvků SVG nevejde. Změny před novým rozpoznáním se neukládají (patří k jiným tvarům a předloze)."""
    def group(q):
        return {str(i): pack(s) if s else None for i, s in q.items()}
    start = max((i + 1 for i, c in enumerate(d.changes) if c.meta and 'origin' in c.meta[0]), default=0)
    return {'verze': 1, 'size': d.size, 'unit': d.unit, 'per_px': d.per_px, 'dpi': d.dpi, 'skew': round(d.skew, 4),
            'source': d.source, 'layers': [asdict(q) for q in d.layers], 'shapes': [pack(s) for s in d.shapes.values()],
            'origin': {str(i): pack(s) if d.shapes.get(i) != s else 1 for i, s in d.origin.items()},
            'cuts': {str(n): [round(h, 6), [[round(v * 20) for p in c for v in p] for c in polys]] for n, (h, polys) in d.cuts.items()},
            'changes': [{'text': c.text, 't': round(c.t), 'before': group(c.before), 'after': group(c.after),
                         'meta': [_meta(q) for q in c.meta]} for c in d.changes[start:][-KEEP:]]}


def _meta(q):
    return {k: [asdict(v) for v in x] if k == 'layers' else x for k, x in q.items()}


def dumps(d, background=b'', clean=False):
    """SVG jako bajty. `background` = JPEG nebo PNG předlohy; uloží se jako skrytá vrstva, aby šlo pokračovat i jinde.
    `clean` = jen kresba: bez seznamu změn, předlohy a skrytých vrstev (na předání dál)."""
    w, h = d.size
    unit = (lambda v: f'{v / d.dpi * vekgeo.MM_INCH:.2f}mm') if d.dpi else _n
    out = [HEAD + f'width="{unit(w)}" height="{unit(h)}" viewBox="0 0 {_n(w)} {_n(h)}" style="background:#fff">\n']
    if not clean:
        state = escape(json.dumps(_state(d), ensure_ascii=False, separators=(',', ':')))
        out.append(f'<metadata><pv:vykres>{state}</pv:vykres></metadata>\n')
    if background and not clean:
        mime = 'png' if background[:4] == b'\x89PNG' else 'jpeg'
        out.append('<g inkscape:groupmode="layer" inkscape:label="Předloha" sodipodi:insensitive="true" style="display:none">'
                   f'<image id="predloha" width="{_n(w)}" height="{_n(h)}" preserveAspectRatio="none" '
                   f'xlink:href="data:image/{mime};base64,{base64.b64encode(background).decode()}"/></g>\n')
    for lay in d.layers:
        if clean and not lay.visible:
            continue
        attr = '' if lay.visible else ' style="display:none"'
        attr += ' sodipodi:insensitive="true"' if lay.locked else ''
        out.append(f'<g inkscape:groupmode="layer" inkscape:label={quoteattr(lay.name)} stroke="{lay.color}" fill="none" '
                   f'stroke-linecap="round" stroke-linejoin="round"{attr}>\n')
        out += [element(d, s) + '\n' for s in d.shapes.values() if s.layer == lay.name]
        out.append('</g>\n')
    return ''.join([*out, '</svg>\n']).encode('utf-8')


# ---------- načtení ----------
def _restore(q):
    def group(g):
        return {int(i): unpack(s) if s else None for i, s in g.items()}

    def meta(g):
        return {k: [Layer(**v) for v in x] if k == 'layers' else x for k, x in g.items()}
    d = Drawing(*q['size'])
    d.unit, d.per_px, d.dpi, d.skew, d.source = q['unit'], q['per_px'], q['dpi'], q['skew'], q['source']
    d.layers = [Layer(**v) for v in q['layers']]
    d.shapes = {s.id: s for s in map(unpack, q['shapes'])}
    d.origin = {int(i): d.shapes[int(i)] if s == 1 else unpack(s) for i, s in q['origin'].items()}
    d.cuts = {int(n): (h, [[(c[k] / 20, c[k + 1] / 20) for k in range(0, len(c), 2)] for c in polys])
              for n, (h, polys) in q['cuts'].items()}
    d.changes = [Change(c['text'], group(c['before']), group(c['after']), tuple(meta(g) for g in c['meta']), c['t'])
                 for c in q['changes']]
    d.set_saved()
    return d


def _geometry(items):
    """Podle čísla tvaru seznam jeho čísel – na porovnání, jestli s ním jiný program nehnul."""
    out = {}
    for q in items:
        s = q.shape
        extra = [v for p in q.outline for xy in p for v in xy]
        out.setdefault(q.key, []).append((s.kind, s.text, [v for p in s.pts for v in p] + [s.r, s.a1 - s.a0, s.w, *extra]))
    return out


def _same(a, b):
    return len(a) == len(b) and all(x[:2] == y[:2] and len(x[2]) == len(y[2]) and all(abs(u - v) < .02 for u, v in zip(x[2], y[2]))
                                    for x, y in zip(a, b))


def loads(data):
    """SVG → (výkres, bajty předlohy, zpráva pro uživatele nebo '')."""
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError(f'Soubor není platné SVG ({e}).') from e
    if root.tag.rsplit('}', 1)[-1] != 'svg':
        raise ValueError('Soubor není SVG.')
    r = vekimport.Reader(root).run()
    back = base64.b64decode(r.background.split(',', 1)[1]) if r.background.startswith('data:image') else b''
    old = None
    meta = root.find(f'.//{{{URN}}}vykres')
    if meta is not None and meta.text:
        try:
            old = _restore(json.loads(meta.text))
        except (ValueError, KeyError, TypeError, IndexError):
            old = None
    if old is None:
        d = _foreign(root, r)
        return d, back, f'Vynechané prvky, které výkres neumí: {r.skipped}.' if r.skipped else ''
    now, before = _geometry(r.items), _geometry(vekimport.Reader(ET.fromstring(dumps(old))).run().items)
    if now.keys() == before.keys() and all(_same(now[k], before[k]) for k in now):
        return old, back, ''
    return _merge(old, r, now, before), back, 'Výkres mezitím upravil jiný program. Tvary platí podle souboru, seznam změn začíná znovu.'


def _merge(old, r, now, before):
    """Vlastní výkres upravený jinde: nedotčené tvary zůstanou se vším všudy, ostatní podle souboru."""
    d = Drawing(*old.size)
    for k in ('unit', 'per_px', 'dpi', 'skew', 'source', 'cuts'):
        setattr(d, k, getattr(old, k))
    d.layers = r.layers or old.layers
    d.layers = [q for q in d.layers if q.name != 'Předloha']
    d.origin = dict(old.origin)
    d._id = max([*old.shapes, *old.origin, 0])
    for q in r.items:
        i = int(q.key[1:]) if q.key else 0
        same = i in old.shapes and q.key in before and _same(now[q.key], before[q.key])
        if same:
            d.shapes.setdefault(i, replace(old.shapes[i], layer=q.layer))
            continue
        s = _take(d, q)
        was = old.shapes.get(i)
        if was is not None and i not in d.shapes and len(now[q.key]) == 1:
            s = replace(s, id=i, note=was.note or s.note, group=was.group, cut=was.cut if was.kind == 'text' and not s.text else s.cut)
        else:
            s = replace(s, id=d.new_id())
        d.shapes[s.id] = s
        d.need_layer(s.layer)
    d.set_saved()
    return d


def _take(d, q):
    s = replace(q.shape, note=q.note, layer=q.layer)
    if q.outline:
        n = max(d.cuts, default=0) + 1
        d.cuts[n] = (s.size * vekgeo.LINE_H, [list(p) for p in q.outline])
        s = replace(s, cut=n)
    return s


def _foreign(root, r):
    box = vekimport.nums(root.get('viewBox'))
    w, h = vekimport._px(root.get('width')), vekimport._px(root.get('height'))
    x0, y0 = 0.0, 0.0
    if len(box) == 4 and box[2] > 0 and box[3] > 0:
        x0, y0, w, h = box
    if not w or not h:
        b = vekgeo.bounds([q.shape for q in r.items]) or (0, 0, 1000, 1000)
        w, h = b[2] + 10, b[3] + 10
    d = Drawing(w, h)
    d.layers = [q for q in r.layers if q.name != 'Předloha'] or d.layers
    for q in r.items:
        s = _take(d, q)
        s = replace(vekgeo.move(s, -x0, -y0) if x0 or y0 else s, id=d.new_id())
        d.shapes[s.id] = s
        d.need_layer(s.layer)
    d.origin = dict(d.shapes)
    d.set_saved()
    return d
