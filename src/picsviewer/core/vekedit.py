"""Úpravy výkresu jako čisté funkce: vracejí {číslo tvaru: nový tvar nebo None (smazat)}, zapíše je až krok `Drawing.step`.

Co na sebe navazuje, zůstane spojené: konec čáry v rohu jde s rohem, odbočka zůstane ležet na čáře, která se pohnula.
`detach` = nechat ostatní být (klávesa Alt).
"""
import math
from dataclasses import replace

from . import vekgeo as geo
from .vektor import Shape

EPS = .05                                                        # do kolika bodů se konce berou jako spojené


def _ends(s):
    """Koncové body, kterými se tvar napojuje na ostatní."""
    if s.kind == 'oblouk':
        return list(geo.arc_ends(s))
    return list(s.pts) if s.kind in ('cara', 'lomena', 'kota') else []


def touch(s, p, eps=EPS):
    """Leží bod p na tvaru? Vrací 'konec', (úsek, poloha na něm 0–1), 'obvod' kružnice, nebo None."""
    if any(geo.dist(p, q) <= eps for q in _ends(s)):
        return 'konec'
    if s.kind in ('cara', 'lomena'):
        for k, (a, b) in enumerate(geo.segments(s)):
            q = geo.on_segment(p, a, b)
            if geo.dist(p, q) <= eps:
                return k, geo.dist(q, a) / (geo.dist(a, b) or 1)
        return None
    if s.kind in ('kruh', 'oblouk'):
        d = geo.dist(p, s.pts[0])
        return 'obvod' if abs(d - s.r) <= max(eps, .02 * s.r) or s.fill and d <= s.r + eps else None
    return None


def _joints(z):
    """Body, kterými tvar drží na jiných: konce čar a střed plné tečky (spoj ve schématu): [(který, bod, tolerance)]."""
    if z.kind == 'kruh' and z.fill:
        return [('stred', z.pts[0], max(EPS, .4 * z.r))]
    return [(i, p, EPS) for i, p in enumerate(z.pts)] if z.kind in ('cara', 'lomena', 'kota') else []


def attached(d, ids, among=None):
    """Co je napojené na tvary `ids`: [(číslo tvaru, který jeho bod, číslo tvaru z `ids`, jak)]. `among` = jen z těchto tvarů."""
    out = []
    boxes = [(s, geo.bbox(s)) for s in (d.shapes[i] for i in ids if i in d.shapes)]
    for z in d.shapes.values() if among is None else among:
        if z.id in ids or not d.editable(z):
            continue
        for i, (x, y), eps in _joints(z):
            for s, b in boxes:
                if i == 'stred' and s.kind not in ('cara', 'lomena', 'oblouk'):
                    continue
                if b[0] - 1 - eps <= x <= b[2] + 1 + eps and b[1] - 1 - eps <= y <= b[3] + 1 + eps:
                    how = touch(s, (x, y), eps)
                    if how is not None:
                        out.append((z.id, i, s.id, how))
                        break
    return out


def _apply(d, ids, fn, detach=False, links=None):
    """Stejná proměna (posun, otočení, zvětšení) pro vybrané tvary i pro konce čar, které na ně navazují.
    `links` = výsledek `attached`, když ho volající už má."""
    ids = {i for i in ids if i in d.shapes and d.editable(d.shapes[i])}
    out = {i: fn(d.shapes[i]) for i in ids}
    for i, n, _, _how in [] if detach else attached(d, ids) if links is None else links:
        s = out.get(i, d.shapes[i])
        p = s.pts[0 if n == 'stred' else n]
        out[i] = geo.set_point(s, n, *fn(Shape('cara', (p, p))).pts[0])
    return out


def move(d, ids, dx, dy, detach=False, links=None):
    return _apply(d, ids, lambda s: geo.move(s, dx, dy), detach, links)


def grip(d, i, what, x, y, detach=False):
    """Tažení úchopu: změní tvar a posune, co na něj navazuje."""
    s = d.shapes[i]
    if what == 'stred':
        q = geo.set_point(s, what, x, y)
        return move(d, {i}, q.pts[0][0] - s.pts[0][0], q.pts[0][1] - s.pts[0][1], detach)
    corner = isinstance(what, int) and geo.is_rect(s) and not detach     # obdélník zůstane obdélníkem, Alt táhne jen roh
    new = (geo.set_corner if corner else geo.set_point)(s, what, x, y)
    return {i: new} if detach else reshape(d, i, new)


def reshape(d, i, new):
    """Nová podoba jednoho tvaru; co na něm drželo, se natáhne za ním."""
    s = d.shapes[i]
    out = {i: new}
    old_ends, new_ends = _ends(s), _ends(new)
    for j, n, _, how in attached(d, {i}):
        z = out.get(j, d.shapes[j])
        p = z.pts[0 if n == 'stred' else n]
        if how == 'konec':
            k = min(range(len(old_ends)), key=lambda q: geo.dist(old_ends[q], p))
            p = new_ends[k]
        elif how == 'obvod' and s.kind in ('kruh', 'oblouk'):    # čára končící na kružnici se natáhne k novému obvodu
            c, r = new.pts[0], geo.dist(p, s.pts[0]) or 1
            p = (c[0] + (p[0] - c[0]) * new.r / r, c[1] + (p[1] - c[1]) * new.r / r)
        elif s.kind in ('cara', 'lomena'):
            a, b = geo.segments(new)[how[0]]
            p = (a[0] + how[1] * (b[0] - a[0]), a[1] + how[1] * (b[1] - a[1]))
        else:
            continue
        out[j] = geo.set_point(z, n, *p)
    return {j: z for j, z in out.items() if z != d.shapes[j]}


def _around(d, ids):
    x0, y0, x1, y1 = geo.bounds([d.shapes[i] for i in ids])
    return (x0 + x1) / 2, (y0 + y1) / 2


def turn(d, ids, deg, at=None, detach=False):
    """Otočení kolem středu výběru (nebo bodu `at`), proti směru hodin."""
    c = at or _around(d, ids)
    return _apply(d, ids, lambda s: geo.rotate(s, *c, deg), detach)


def flip(d, ids, vertical=False):
    c = _around(d, ids)
    return _apply(d, ids, lambda s: geo.mirror(s, vertical, c[1] if vertical else c[0]))


def resize(d, ids, k, at=None, detach=False):
    c = at or _around(d, ids)
    return _apply(d, ids, lambda s: geo.scale(s, *c, k), detach)


def copies(d, shapes, dx, dy):
    """Kopie tvarů s novými čísly; skupiny zůstanou skupinami, ale novými."""
    top = max([s.group for s in d.shapes.values()] + [s.group for s in shapes], default=0)
    groups = {}
    out = {}
    for s in shapes:
        g = groups.setdefault(s.group, top + len(groups) + 1) if s.group else 0
        n = replace(geo.move(s, dx, dy), id=d.new_id(), group=g)
        out[n.id] = n
    return out


def align(d, ids, how):
    """Zarovnání jako v PowerPointu: vlevo, stred, vpravo, nahoru, prostred, dolu; vodorovne a svisle = stejné mezery.
    Skupina se bere jako jeden kus."""
    pieces = {}
    for i in ids:
        s = d.shapes[i]
        pieces.setdefault(('g', s.group) if s.group else ('t', i), []).append(s)
    parts = [(p, geo.bounds(p)) for p in pieces.values()]
    x0, y0, x1, y1 = geo.bounds([d.shapes[i] for i in ids])
    out = {}
    if how in ('vodorovne', 'svisle'):
        k = 0 if how == 'vodorovne' else 1
        parts.sort(key=lambda q: q[1][k] + q[1][k + 2])
        free = (x1 - x0, y1 - y0)[k] - sum(b[k + 2] - b[k] for _, b in parts)
        at, gap = (x0, y0)[k], free / max(1, len(parts) - 1)
        for p, b in parts:
            for s in p:
                out[s.id] = geo.move(s, *((at - b[0], 0) if k == 0 else (0, at - b[1])))
            at += b[k + 2] - b[k] + gap
        return out
    for p, b in parts:
        dx = {'vlevo': x0 - b[0], 'stred': (x0 + x1 - b[0] - b[2]) / 2, 'vpravo': x1 - b[2]}.get(how, 0)
        dy = {'nahoru': y0 - b[1], 'prostred': (y0 + y1 - b[1] - b[3]) / 2, 'dolu': y1 - b[3]}.get(how, 0)
        out.update({s.id: geo.move(s, dx, dy) for s in p})
    return out


# ---------- čáry jako v CADu ----------
def _cuts(d, s):
    """Místa, kde čáru kříží jiné tvary: seřazené polohy 0–1."""
    a, b = s.pts
    ln = geo.dist(a, b) or 1
    box = geo.bbox(s)
    out = []
    for z in d.visible():
        if z.id == s.id or z.kind in ('text', 'kota', 'poznamka'):
            continue
        q = geo.bbox(z)
        if q[0] <= box[2] + 1 and q[2] >= box[0] - 1 and q[1] <= box[3] + 1 and q[3] >= box[1] - 1:
            out += [geo.dist(a, p) / ln for p in geo.crossings(s, z)]
            out += [t for t in (touch(s, p) for p in _ends(z)) if isinstance(t, float)]
    return sorted(out)


def trim(d, i, x, y):
    """Odstřihne kus čáry mezi nejbližšími křížícími tvary kolem bodu (celou, když ji nic nekříží)."""
    s = d.shapes[i]
    if s.kind != 'cara':
        return {}
    a, b = s.pts
    ln = geo.length(s) or 1
    t = geo.dist(a, geo.on_segment((x, y), a, b)) / ln
    e = .5 / ln
    cuts = [q for q in _cuts(d, s) if e < q < 1 - e]
    lo, hi = max((q for q in cuts if q <= t), default=None), min((q for q in cuts if q > t), default=None)

    def at(q):
        return a[0] + q * (b[0] - a[0]), a[1] + q * (b[1] - a[1])
    if lo is None and hi is None:
        return {i: None}
    if lo is None:
        return {i: replace(s, pts=(at(hi), b))}
    if hi is None:
        return {i: replace(s, pts=(a, at(lo)))}
    n = replace(s, id=d.new_id(), pts=(at(hi), b), note='')
    return {i: replace(s, pts=(a, at(lo))), n.id: n}


def extend(d, i, x, y):
    """Protáhne bližší konec čáry k prvnímu tvaru, na který narazí. {} když v tom směru nic není."""
    s = d.shapes[i]
    if s.kind != 'cara':
        return {}
    n = 0 if geo.dist((x, y), s.pts[0]) < geo.dist((x, y), s.pts[1]) else 1
    a, b = s.pts[1 - n], s.pts[n]
    ln = geo.dist(a, b) or 1
    far = 2 * math.hypot(*d.size) / ln
    ray = replace(s, pts=(b, (b[0] + far * (b[0] - a[0]), b[1] + far * (b[1] - a[1]))))
    hits = [p for z in d.visible() if z.id != i for p in geo.crossings(ray, z) if geo.dist(p, b) > .2]
    return {i: geo.set_point(s, n, *min(hits, key=lambda p: geo.dist(p, b)))} if hits else {}


def split(d, i, x, y):
    """Rozdělí čáru v bodě na dvě."""
    s = d.shapes[i]
    if s.kind != 'cara':
        return {}
    p = geo.on_segment((x, y), *s.pts)
    if min(geo.dist(p, q) for q in s.pts) < .5:
        return {}
    n = replace(s, id=d.new_id(), pts=(p, s.pts[1]), note='')
    return {i: replace(s, pts=(s.pts[0], p)), n.id: n}


def join(d, ids, bend=3.0):
    """Spojí vybrané čáry: na jedné přímce do jedné čáry, navazující do lomené čáry. {} když to nejde."""
    lines = [d.shapes[i] for i in ids if d.shapes[i].kind == 'cara' or d.shapes[i].kind == 'lomena' and not d.shapes[i].closed]
    if len(lines) < 2:
        return {}
    lines.sort(key=lambda s: -geo.length(s))
    first = lines[0]
    if all(s.kind == 'cara' for s in lines):
        a, b = first.pts
        ln = geo.dist(a, b) or 1
        ux, uy = (b[0] - a[0]) / ln, (b[1] - a[1]) / ln
        pts = [p for s in lines for p in s.pts]
        off = max(abs(-(x - a[0]) * uy + (y - a[1]) * ux) for x, y in pts)
        if off <= max(1.5, first.w):
            t = [(x - a[0]) * ux + (y - a[1]) * uy for x, y in pts]
            out = {s.id: None for s in lines[1:]}
            out[first.id] = replace(first, pts=((a[0] + min(t) * ux, a[1] + min(t) * uy), (a[0] + max(t) * ux, a[1] + max(t) * uy)))
            return out
    chain, rest = list(first.pts), lines[1:]
    while rest:
        best = min(((geo.dist(chain[e], s.pts[f]), e, f, k) for k, s in enumerate(rest) for e in (0, -1) for f in (0, -1)))
        if best[0] > bend:
            return {}
        _, e, f, k = best
        q = list(rest.pop(k).pts)
        q = q if f == 0 else q[::-1]
        chain = chain + q[1:] if e == -1 else q[:0:-1] + chain
    closed = len(chain) > 3 and geo.dist(chain[0], chain[-1]) <= bend
    out = {s.id: None for s in lines[1:]}
    out[first.id] = replace(first, kind='lomena', pts=tuple(chain[:-1] if closed else chain), closed=closed)
    return out


def explode(d, ids):
    """Lomené čáry na jednotlivé čáry."""
    out = {}
    for i in ids:
        s = d.shapes[i]
        if s.kind == 'lomena':
            out[i] = None
            for a, b in geo.segments(s):
                n = replace(s, id=d.new_id(), kind='cara', pts=(a, b), closed=False, fill='', w=s.w or 1.0)
                out[n.id] = n
    return out


def put(step, new):
    """Zapíše výsledek kterékoli funkce do kroku."""
    for i, s in new.items():
        step.remove(i) if s is None else step.put(s)
