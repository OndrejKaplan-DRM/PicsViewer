"""Hledání podobných míst ve výkresu: „nakresli nebo označ, co mám hledat“.

Vzor i výkres se nakreslí stejně tenkou čárou do malého rastru a porovnají se ve všech natočeních a zrcadleních: kolik ze vzoru
na místě opravdu je (s tolerancí) minus kolik je tam čar navíc. Tloušťka čar, barva, písmo a kóty nerozhodují.
"""
import math
from dataclasses import dataclass, field, replace

from . import vekgeo as geo

SIDE = 56                                    # delší strana vzoru v rastru
MOST = 3000                                  # delší strana výkresu v rastru
TOL = 2.0                                    # o kolik bodů rastru se čára smí lišit, aby to byla skoro plná shoda
LOW = .5                                     # slabší shody se nevracejí
SQUARE = (0, 90, 180, 270)
EVERY = tuple(range(0, 360, 10))
SIZES = tuple(round(1.18 ** n, 3) for n in (0, 1, -1, 2, -2, 3, -3, 4, -4))      # zhruba polovina až dvojnásobek


@dataclass
class Pattern:
    """Vzor: čáry (body, vyplněné) kolem středu a oblast, ve které se počítají i čáry navíc."""
    paths: list
    region: list
    at: tuple
    ids: tuple = ()                          # tvary, ze kterých vznikl

    @property
    def side(self):
        x, y = zip(*self.region)
        return max(max(x) - min(x), max(y) - min(y), 1e-6)


@dataclass
class Hit:
    """Nalezené místo: shoda 0–1, střed, natočení proti směru hodin, zrcadlení (před natočením), velikost, rohy oblasti."""
    score: float
    at: tuple
    turn: float = 0.0
    flip: bool = False
    size: float = 1.0
    box: list = field(default_factory=list)
    ok: bool = True


def _paths(shapes):
    for s in shapes:
        if s.kind in ('cara', 'lomena'):
            yield [*s.pts, s.pts[0]] if s.closed else list(s.pts), bool(s.fill)
        elif s.kind in ('kruh', 'oblouk'):
            a, b = (0, 360) if s.kind == 'kruh' else (s.a0, s.a1)
            n = max(3, math.ceil((b - a) / 10))
            yield [geo.arc_point(s, a + (b - a) * i / n) for i in range(n + 1)], bool(s.fill)


def _hull(pts):
    """Konvexní obal (Andrew)."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def half(q):
        out = []
        for p in q:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) <= (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]):
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(pts[::-1])


def from_shapes(shapes):
    """Vzor z vybraných tvarů. Čáry kolem (třeba přívody) nevadí, rozhoduje jen to, co je uvnitř jejich obrysu."""
    paths = list(_paths(shapes))
    pts = _hull([p for q, _ in paths for p in q])
    if not pts:
        return None
    x, y = zip(*pts)
    c = (min(x) + max(x)) / 2, (min(y) + max(y)) / 2
    grow = .06 * max(max(x) - min(x), max(y) - min(y), 1)
    region = [(px + grow * math.copysign(1, px - c[0]), py + grow * math.copysign(1, py - c[1])) for px, py in pts]
    if len(region) < 3:                                          # jen čára: úzký pruh kolem ní
        region = [(min(x) - grow, min(y) - grow), (max(x) + grow, min(y) - grow), (max(x) + grow, max(y) + grow), (min(x) - grow, max(y) + grow)]
    return Pattern(_around(paths, c), [(px - c[0], py - c[1]) for px, py in region], c, tuple(s.id for s in shapes))


def from_box(d, x0, y0, x1, y1):
    """Vzor z oblasti výkresu: všechny čáry v rámečku, i oříznuté. Nic v něm = None."""
    inside = [s for s in d.visible() if s.kind in ('cara', 'lomena', 'kruh', 'oblouk') and _touches(s, (x0, y0, x1, y1))]
    if not inside:
        return None
    c, w, h = ((x0 + x1) / 2, (y0 + y1) / 2), (x1 - x0) / 2, (y1 - y0) / 2
    whole = tuple(s.id for s in inside if _within(s, (x0, y0, x1, y1)))
    return Pattern(_around(_paths(inside), c), [(-w, -h), (w, -h), (w, h), (-w, h)], c, whole)


def _touches(s, box):
    b = geo.bbox(s)
    return b[0] <= box[2] and b[2] >= box[0] and b[1] <= box[3] and b[3] >= box[1]


def _within(s, box, m=0.0):
    b = geo.bbox(s)
    return b[0] >= box[0] - m and b[1] >= box[1] - m and b[2] <= box[2] + m and b[3] <= box[3] + m


def _around(paths, c):
    return [([(x - c[0], y - c[1]) for x, y in q], fill) for q, fill in paths]


def _matrix(turn, flip, k):
    """Zrcadlení vodorovně, natočení proti směru hodin (osa y míří dolů), velikost."""
    a, m = math.radians(turn), -1.0 if flip else 1.0
    return ((k * m * math.cos(a), k * math.sin(a)), (-k * m * math.sin(a), k * math.cos(a)))


def _to(m, x, y):
    return m[0][0] * x + m[0][1] * y, m[1][0] * x + m[1][1] * y


def _draw(cv2, np, paths, m, off, size):
    g = np.zeros((size[1], size[0]), np.uint8)
    for q, fill in paths:
        q = np.round((np.array(q) @ np.array(m).T + off) * 8).astype(np.int32)
        if fill and len(q) > 2:
            cv2.fillPoly(g, [q], 255, cv2.LINE_8, 3)
        cv2.polylines(g, [q], False, 255, 1, cv2.LINE_8, 3)
    return g


def find(d, pattern, turns=SQUARE, sizes=(1.0,), area=None, say=None):
    """Místa podobná vzoru, nejlepší první; samotný vzor mezi nimi není. `area` = hledat jen tady (x0, y0, x1, y1).
    `say(podíl)` hlásí postup, a když vrátí False, hledání skončí."""
    import cv2
    import numpy as np
    k = min(SIDE / pattern.side, MOST / max(d.size))
    pad = 8
    size = [math.ceil(v * k) + 2 * pad for v in d.size]
    skip = set(pattern.ids)
    drawn = _draw(cv2, np, list(_paths(s for s in d.visible() if s.id not in skip)), ((k, 0), (0, k)), (pad, pad), size)
    near = np.exp(-(cv2.distanceTransform(255 - drawn, cv2.DIST_L2, 5) / TOL) ** 2).astype(np.float32)
    ink = (drawn > 0).astype(np.float32)
    jobs = [(z, *q) for z in sizes for q in _different(cv2, np, pattern, turns)]
    hits = []
    for n, (z, flip, turn) in enumerate(jobs):
        if say is not None and say(n / len(jobs)) is False:
            return []
        m = _matrix(turn, flip, z * k)
        edge = np.array([_to(m, x, y) for x, y in pattern.region])
        lo = np.floor(edge.min(axis=0)) - 1
        w, h = (int(v) for v in np.ceil(edge.max(axis=0)) - lo + 2)
        if w >= size[0] or h >= size[1]:
            continue
        inside = np.zeros((h, w), np.uint8)
        cv2.fillPoly(inside, [np.round((edge - lo) * 8).astype(np.int32)], 255, cv2.LINE_8, 3)
        mark = _draw(cv2, np, pattern.paths, m, -lo, (w, h)) & inside
        total = int((mark > 0).sum())
        if total < 8:
            continue
        extra = 1 - np.exp(-(cv2.distanceTransform(255 - mark, cv2.DIST_L2, 5) / TOL) ** 2)
        extra = np.where(inside > 0, extra, 0).astype(np.float32)
        score = (cv2.matchTemplate(near, (mark > 0).astype(np.float32), cv2.TM_CCORR)
                 - .6 * cv2.matchTemplate(ink, extra, cv2.TM_CCORR)) / total
        best = (score >= LOW) & (score >= cv2.dilate(score, np.ones((7, 7), np.uint8)) - 1e-6)
        for y, x in np.argwhere(best)[:2000]:
            at = float((x - lo[0] - pad) / k), float((y - lo[1] - pad) / k)
            hits.append(Hit(float(min(1.0, score[y, x])), at, turn, flip, z))
    return _separate(hits, pattern, area)


def _different(cv2, np, pattern, turns):
    """Zrcadlení a natočení, ve kterých vzor opravdu vypadá jinak (obdélník otočený o 180° je pořád týž obdélník)."""
    k, out = SIDE / pattern.side, []
    n = math.ceil(SIDE * 1.5) + 4
    for flip in (False, True):
        for turn in turns:
            g = _draw(cv2, np, pattern.paths, _matrix(turn, flip, k), (n / 2, n / 2), (n, n)) > 0
            near = np.exp(-(cv2.distanceTransform(np.where(g, 0, 255).astype(np.uint8), cv2.DIST_L2, 5) / TOL) ** 2)
            if not any(near[z].mean() > .97 and other[g].mean() > .97 for _, _, z, other in out if z.any() and g.any()):
                out.append((flip, turn, g, near))
    return [q[:2] for q in out]


def _separate(hits, pattern, area):
    """Z překrývajících se shod nechá nejlepší; při stejné shodě vyhrává méně natočená, nezrcadlená a stejně velká."""
    hits.sort(key=lambda q: (-round(q.score, 2), abs(math.log(q.size)), q.flip, min(q.turn, 360 - q.turn)))
    out, r = [], .45 * min(_span(pattern.region, 0), _span(pattern.region, 1)) + .1 * pattern.side
    for q in hits[:4000]:
        if area is not None and not (area[0] <= q.at[0] <= area[2] and area[1] <= q.at[1] <= area[3]):
            continue
        if geo.dist(q.at, pattern.at) < r or any(geo.dist(q.at, z.at) < r * max(q.size, z.size) for z in out):
            continue
        q.box = box(pattern, q)
        out.append(q)
    return out


def _span(region, axis):
    v = [p[axis] for p in region]
    return max(v) - min(v)


def box(pattern, hit):
    """Rohy oblasti vzoru přenesené na nalezené místo."""
    x, y = zip(*pattern.region)
    m = _matrix(hit.turn, hit.flip, hit.size)
    corners = ((min(x), min(y)), (max(x), min(y)), (max(x), max(y)), (min(x), max(y)))
    return [(hit.at[0] + u, hit.at[1] + v) for u, v in (_to(m, *p) for p in corners)]


def inside(d, hit, kinds=('cara', 'lomena', 'kruh', 'oblouk')):
    """Tvary, které leží celé v nalezeném místě (přívody, které z něj vedou ven, ne)."""
    x, y = zip(*hit.box)
    m = .04 * max(max(x) - min(x), max(y) - min(y))
    area = (min(x), min(y), max(x), max(y))
    return {s.id for s in d.visible() if s.kind in kinds and d.editable(s) and _within(s, area, m)}


def swap(d, pattern, hits):
    """Nahradí nalezená místa kopií vzoru (tvary vzoru celé uvnitř). Kopie se vystředí na to, co na místě bylo. Vrátí změny."""
    from . import vekedit
    model = [d.shapes[i] for i in pattern.ids if i in d.shapes]
    out = {}
    if not model:
        return out
    b = geo.bounds(model)
    mid = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    top = max(s.group for s in d.shapes.values())
    for n, q in enumerate(hits, 1):
        old = inside(d, q) - set(pattern.ids)
        new = [geo.scale(s, *mid, q.size) for s in model]
        if q.flip:
            new = [geo.mirror(s, at=mid[0]) for s in new]
        if q.turn:
            new = [geo.rotate(s, *mid, q.turn) for s in new]
        if old:
            c = geo.bounds([d.shapes[i] for i in old])
            to = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
        else:
            off = _to(_matrix(q.turn, q.flip, q.size), mid[0] - pattern.at[0], mid[1] - pattern.at[1])
            to = q.at[0] + off[0], q.at[1] + off[1]
        out.update(dict.fromkeys(old))
        for i, s in vekedit.copies(d, new, to[0] - mid[0], to[1] - mid[1]).items():
            out[i] = replace(s, group=top + n if len(model) > 1 else 0)      # každá kopie je jeden kus
    return out
