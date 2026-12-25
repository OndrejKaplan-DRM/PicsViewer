"""Geometrie tvarů výkresu: nejbližší bod, úchopy, body k přichycení, průsečíky, posun a otočení. Čisté funkce bez Qt.

Tvar je `vektor.Shape`; souřadnice v bodech obrázku, osa y míří dolů. Úhly oblouku jsou v těchto souřadnicích (stupně,
rostou po směru hodin na obrazovce). Úhel pro uživatele (`angle`) je jako v CADu: 0 vpravo, 90 nahoru.
"""
import math
import unicodedata
from dataclasses import replace

LINE_H = 1.25                                # výška řádku textu v násobku velikosti písma
DIM_SIZE = 12.0                              # písmo kóty, když nemá vlastní velikost
NOTE_SIZE = 14.0                             # značka komentáře, když nemá vlastní velikost
WHOLE = 359.5                                # od kolika stupňů je oblouk celá kružnice
MM_INCH = 25.4                               # milimetrů v palci

# šířky znaků písma Arial v tisícinách velikosti; co tu není, má 556 (číslice a většina malých písmen)
WIDTHS = {c: w for w, chars in {
    222: "ijlı", 191: "'", 260: '|', 278: ' !,./\\:;[]fItľ', 333: '-()`r²³', 334: '{}', 355: '"„“', 389: '*', 400: '°', 469: '^',
    500: 'ckszvxyJ', 584: '+<=>~×±÷', 611: 'FTZ', 667: '&ABEKPSVXY', 722: 'CDHNRUw', 768: 'Ω', 778: 'GOQØ', 833: 'Mm', 889: '%',
    944: 'W', 1000: '—…', 1015: '@'}.items() for c in chars}



def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def angle(a, b):
    """Směr z a do b ve stupních 0–360, proti směru hodin (jako v CADu)."""
    return math.degrees(math.atan2(a[1] - b[1], b[0] - a[0])) % 360


def polar(a, length, deg):
    """Bod ve vzdálenosti a směru (stupně jako v CADu) od bodu a."""
    r = math.radians(deg)
    return a[0] + length * math.cos(r), a[1] - length * math.sin(r)


def on_segment(p, a, b):
    """Nejbližší bod úsečky ab k bodu p."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = dx * dx + dy * dy
    t = 0.0 if d < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d))
    return a[0] + t * dx, a[1] + t * dy


def foot(p, a, b):
    """Pata kolmice z bodu p na přímku ab (None, když padne mimo úsečku)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = dx * dx + dy * dy
    if d < 1e-12:
        return None
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d
    return (a[0] + t * dx, a[1] + t * dy) if -1e-9 <= t <= 1 + 1e-9 else None


def in_arc(s, x, y):
    """Leží směr z středu k bodu v rozsahu oblouku?"""
    if s.a1 - s.a0 >= 360:
        return True
    a = math.degrees(math.atan2(y - s.pts[0][1], x - s.pts[0][0]))
    return (a - s.a0) % 360 <= s.a1 - s.a0 + 1e-6


def arc_point(s, deg):
    r = math.radians(deg)
    return s.pts[0][0] + s.r * math.cos(r), s.pts[0][1] + s.r * math.sin(r)


def arc_ends(s):
    return arc_point(s, s.a0), arc_point(s, s.a1)


def dim_line(s):
    """Kóta: konce kótovací čáry (odsunuté od měřených bodů o s.off)."""
    a, b = s.pts
    ln = dist(a, b) or 1.0
    nx, ny = (b[1] - a[1]) / ln, -(b[0] - a[0]) / ln
    return (a[0] + nx * s.off, a[1] + ny * s.off), (b[0] + nx * s.off, b[1] + ny * s.off)


def dim_parts(s, text):
    """Kóta rozložená na čáry, šipky a text: (úsečky, trojúhelníky, (x, y, natočení)). Text je nad kótovací čárou
    a čte se zdola nebo zprava; x, y = levý horní roh řádku."""
    a, b = dim_line(s)
    ln = dist(a, b) or 1.0
    ux, uy = (b[0] - a[0]) / ln, (b[1] - a[1]) / ln
    h = s.size or DIM_SIZE
    over = math.copysign(.35 * h, s.off or 1.0)                   # vynášecí čáry kousek přesahují
    nx, ny = uy, -ux
    segs = [(a, b)] + [(p, (q[0] + nx * over, q[1] + ny * over)) for p, q in zip(s.pts, (a, b)) if abs(s.off) > .1]
    k, w = min(.9 * h, .3 * ln), .16 * h
    arrows = [[p, (p[0] + g * ux * k + nx * w, p[1] + g * uy * k + ny * w), (p[0] + g * ux * k - nx * w, p[1] + g * uy * k - ny * w)]
              for p, g in ((a, 1), (b, -1))]
    rot = math.degrees(math.atan2(uy, ux))
    rot = rot - 180 if rot > 90 else rot + 180 if rot <= -90 else rot
    c, q = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    half, up = .3 * h * len(text), 1.4 * h
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    return segs, arrows, (mx - half * c + up * q, my - half * q - up * c, rot)


def text_len(text):
    """Šířka nejdelšího řádku písmem Arial velikosti 1 (tabulka v tisícinách, háčky a čárky šířku nemění)."""
    base = unicodedata.normalize('NFD', text)
    return max(.5, *(sum(WIDTHS.get(c, 556) for c in t if not unicodedata.combining(c)) / 1000 for t in base.split('\n')))


def text_box(s):
    """Rohy textu (natočeného kolem levého horního rohu). Šířka je podle písma, u obrysů z předlohy změřená v `box_w`."""
    w = s.box_w or s.size * text_len(s.text)
    h = s.size * LINE_H * max(1, s.text.count('\n') + 1)
    x, y = s.pts[0]
    r = math.radians(s.rot)
    ux, uy = math.cos(r), math.sin(r)
    return [(x, y), (x + w * ux, y + w * uy), (x + w * ux - h * uy, y + w * uy + h * ux), (x - h * uy, y + h * ux)]


def segments(s):
    """Rovné úseky tvaru jako dvojice bodů."""
    if s.kind == 'cara':
        return [(s.pts[0], s.pts[1])]
    if s.kind == 'lomena':
        p = list(s.pts)
        return list(zip(p, p[1:] + p[:1])) if s.closed else list(zip(p, p[1:]))
    if s.kind == 'kota':
        a, b = dim_line(s)
        return [(a, b), (s.pts[0], a), (s.pts[1], b)]
    if s.kind == 'text':
        c = text_box(s)
        return list(zip(c, c[1:] + c[:1]))
    return []


def points(s):
    """Všechny body, které určují obrys tvaru (pro rámeček a výběr)."""
    if s.kind in ('kruh', 'oblouk'):
        x, y = s.pts[0]
        if s.kind == 'kruh':
            return [(x - s.r, y - s.r), (x + s.r, y + s.r)]
        out = list(arc_ends(s))
        return out + [arc_point(s, q) for q in (0, 90, 180, 270) if in_arc(s, *arc_point(s, q))]
    if s.kind == 'text':
        return text_box(s)
    if s.kind == 'kota':
        return [*s.pts, *dim_line(s)]
    return list(s.pts)


def bbox(s):
    p = points(s)
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def bounds(shapes):
    """Společný rámeček tvarů, nebo None."""
    b = [bbox(s) for s in shapes]
    return (min(q[0] for q in b), min(q[1] for q in b), max(q[2] for q in b), max(q[3] for q in b)) if b else None


def inside(poly, x, y):
    """Je bod uvnitř mnohoúhelníku?"""
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def nearest(s, x, y):
    """(vzdálenost, bod na tvaru) nejbližší k (x, y). Uvnitř plného tvaru a textu je vzdálenost 0."""
    p = (x, y)
    if s.kind == 'poznamka':
        return dist(p, s.pts[0]), s.pts[0]
    if s.kind in ('kruh', 'oblouk'):
        c = s.pts[0]
        d = dist(p, c)
        if s.fill and d <= s.r:
            return 0.0, p
        if d < 1e-9:
            return s.r, arc_point(s, s.a0)
        q = (c[0] + (x - c[0]) * s.r / d, c[1] + (y - c[1]) * s.r / d)
        if s.kind == 'kruh' or in_arc(s, x, y):
            return abs(d - s.r), q
        return min((dist(p, e), e) for e in arc_ends(s))
    if s.kind == 'text' and inside(text_box(s), x, y) or s.kind == 'lomena' and s.fill and s.closed and inside(list(s.pts), x, y):
        return 0.0, p
    return min((dist(p, q), q) for q in (on_segment(p, a, b) for a, b in segments(s)))


def grips(s):
    """Úchopy vybraného tvaru: [(x, y, co)], co = index bodu, ('usek', k) = celá strana, 'stred' (posun celého) nebo 'polomer'."""
    if s.kind in ('cara', 'lomena'):
        out = [(*p, i) for i, p in enumerate(s.pts)]
        sides = segments(s) if len(s.pts) <= 24 else []
        return out + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 'stred' if s.kind == 'cara' else ('usek', k))
                      for k, (a, b) in enumerate(sides)]
    if s.kind == 'kruh':
        x, y = s.pts[0]
        return [(x, y, 'stred')] + [(x + dx * s.r, y + dy * s.r, 'polomer') for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))]
    if s.kind == 'oblouk':
        a, b = arc_ends(s)
        return [(*s.pts[0], 'stred'), (*a, 'zacatek'), (*b, 'konec'), (*arc_point(s, (s.a0 + s.a1) / 2), 'polomer')]
    if s.kind == 'kota':
        a, b = dim_line(s)
        return [(*s.pts[0], 0), (*s.pts[1], 1), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 'odsun')]
    return [(*s.pts[0], 'stred')]


def snaps(s):
    """Body, ke kterým se dá přichytit: [(x, y, druh)], druh = konec | pulka | stred | kvadrant."""
    if s.kind in ('kruh', 'oblouk'):
        out = [(*s.pts[0], 'stred')]
        out += [(*arc_point(s, q), 'kvadrant') for q in (0, 90, 180, 270) if in_arc(s, *arc_point(s, q))]
        return out + ([(*e, 'konec') for e in arc_ends(s)] if s.kind == 'oblouk' else [])
    if s.kind in ('text', 'poznamka'):
        return []
    if s.kind == 'kota':
        return [(*p, 'konec') for p in s.pts]
    out = [(*p, 'konec') for p in s.pts]
    return out + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 'pulka') for a, b in segments(s)]


def _seg_seg(a, b, c, d):
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    det = ux * vy - uy * vx
    if abs(det) < 1e-9 * max(1.0, math.hypot(ux, uy) * math.hypot(vx, vy)):
        return []
    t = ((c[0] - a[0]) * vy - (c[1] - a[1]) * vx) / det
    u = ((c[0] - a[0]) * uy - (c[1] - a[1]) * ux) / det
    e = 1e-6
    return [(a[0] + t * ux, a[1] + t * uy)] if -e <= t <= 1 + e and -e <= u <= 1 + e else []


def _seg_circle(a, b, s):
    (cx, cy), dx, dy = s.pts[0], b[0] - a[0], b[1] - a[1]
    q, k = dx * dx + dy * dy, 2 * (dx * (a[0] - cx) + dy * (a[1] - cy))
    c = (a[0] - cx) ** 2 + (a[1] - cy) ** 2 - s.r ** 2
    d = k * k - 4 * q * c
    if q < 1e-12 or d < 0:
        return []
    ts = [(-k + g * math.sqrt(d)) / (2 * q) for g in (1, -1)]
    pts = [(a[0] + t * dx, a[1] + t * dy) for t in ts if -1e-6 <= t <= 1 + 1e-6]
    return [p for p in pts if in_arc(s, *p)]


def _circle_circle(s, z):
    (x1, y1), (x2, y2) = s.pts[0], z.pts[0]
    d = math.hypot(x2 - x1, y2 - y1)
    if d < 1e-9 or d > s.r + z.r or d < abs(s.r - z.r):
        return []
    a = (s.r ** 2 - z.r ** 2 + d * d) / (2 * d)
    h = math.sqrt(max(s.r ** 2 - a * a, 0))
    mx, my, ux, uy = x1 + a * (x2 - x1) / d, y1 + a * (y2 - y1) / d, (x2 - x1) / d, (y2 - y1) / d
    return [p for p in ((mx - h * uy, my + h * ux), (mx + h * uy, my - h * ux)) if in_arc(s, *p) and in_arc(z, *p)]


def crossings(s, z):
    """Průsečíky dvou tvarů (čáry, lomené čáry, kružnice, oblouky)."""
    round_ = ('kruh', 'oblouk')
    skip = ('text', 'poznamka', 'kota')
    if s.kind in skip or z.kind in skip:
        return []
    if s.kind in round_ and z.kind in round_:
        return _circle_circle(s, z)
    if s.kind in round_:
        s, z = z, s
    if z.kind in round_:
        return [p for a, b in segments(s) for p in _seg_circle(a, b, z)]
    return [p for a, b in segments(s) for c, d in segments(z) for p in _seg_seg(a, b, c, d)]


# ---------- změny tvaru (vracejí nový) ----------
def move(s, dx, dy):
    return replace(s, pts=tuple((x + dx, y + dy) for x, y in s.pts))


def set_point(s, what, x, y):
    """Posun úchopu na (x, y): bod čáry, střed, poloměr, konec oblouku, odsun kóty."""
    if isinstance(what, int):
        p = list(s.pts)
        p[what] = (x, y)
        return replace(s, pts=tuple(p))
    if isinstance(what, tuple):                                  # strana lomené čáry, u obdélníku jen kolmo k ní
        k, p = what[1], list(s.pts)
        n = (k + 1) % len(p)
        (ax, ay), (bx, by) = p[k], p[n]
        dx, dy = x - (ax + bx) / 2, y - (ay + by) / 2
        if is_rect(s):
            ln = dist(p[k], p[n]) or 1.0
            nx, ny = (by - ay) / ln, (ax - bx) / ln
            t = dx * nx + dy * ny
            dx, dy = t * nx, t * ny
        p[k], p[n] = (ax + dx, ay + dy), (bx + dx, by + dy)
        return replace(s, pts=tuple(p))
    if what == 'polomer':
        return replace(s, r=max(.1, dist(s.pts[0], (x, y))))
    if what in ('zacatek', 'konec'):
        a = math.degrees(math.atan2(y - s.pts[0][1], x - s.pts[0][0]))
        if what == 'zacatek':
            return replace(s, a0=s.a1 - ((s.a1 - a) % 360 or 360))
        return replace(s, a1=s.a0 + ((a - s.a0) % 360 or 360))
    if what == 'odsun':
        a, b = s.pts
        ln = dist(a, b) or 1.0
        return replace(s, off=((x - a[0]) * (b[1] - a[1]) - (y - a[1]) * (b[0] - a[0])) / ln)
    if s.kind == 'cara':
        mx, my = (s.pts[0][0] + s.pts[1][0]) / 2, (s.pts[0][1] + s.pts[1][1]) / 2
        return move(s, x - mx, y - my)
    return move(s, x - s.pts[0][0], y - s.pts[0][1])


def is_rect(s, tol=.6):
    """Obdélník (i pootočený): čtyři rohy a pravé úhly."""
    if s.kind != 'lomena' or not s.closed or len(s.pts) != 4:
        return False
    a = [angle(s.pts[i], s.pts[(i + 1) % 4]) for i in range(4)]
    return all(abs((a[(i + 1) % 4] - a[i]) % 180 - 90) <= tol for i in range(4))


def set_corner(s, i, x, y):
    """Roh obdélníku na (x, y); protější roh stojí a pravé úhly zůstanou."""
    p = list(s.pts)
    o = p[(i + 2) % 4]
    for k in ((i + 1) % 4, (i - 1) % 4):
        ln = dist(o, p[k]) or 1.0
        ux, uy = (p[k][0] - o[0]) / ln, (p[k][1] - o[1]) / ln
        t = (x - o[0]) * ux + (y - o[1]) * uy
        p[k] = o[0] + t * ux, o[1] + t * uy
    a, b = p[(i + 1) % 4], p[(i - 1) % 4]
    p[i] = a[0] + b[0] - o[0], a[1] + b[1] - o[1]
    return replace(s, pts=tuple(p))


def set_sides(s, w, h):
    """Obdélník s novou šířkou a výškou; první roh stojí."""
    a, b, c = s.pts[:3]
    k, m = w / (dist(a, b) or 1.0), h / (dist(b, c) or 1.0)
    ux, uy, vx, vy = (b[0] - a[0]) * k, (b[1] - a[1]) * k, (c[0] - b[0]) * m, (c[1] - b[1]) * m
    return replace(s, pts=(a, (a[0] + ux, a[1] + uy), (a[0] + ux + vx, a[1] + uy + vy), (a[0] + vx, a[1] + vy)))


def loops(lines, eps=.05, most=40):
    """Uzavřené obrysy z rovných čar, kde se v každém rohu potkají právě dva konce (krabička součástky, obvod domu):
    [[(čára, který konec je první)]]. Kde se v rohu potkává víc čar (parcely), zůstanou čáry samostatné."""
    cells = {}
    for s in lines:
        for n in (0, 1):
            cells.setdefault((round(s.pts[n][0]), round(s.pts[n][1])), []).append((s, n))

    def mates(s, n):
        x, y = s.pts[n]
        return [q for i in (-1, 0, 1) for j in (-1, 0, 1) for q in cells.get((round(x) + i, round(y) + j), ())
                if dist(q[0].pts[q[1]], (x, y)) <= eps and (q[0].id, q[1]) != (s.id, n)]
    out, used = [], set()
    for s in lines:
        path, at = [(s, 0)], (s, 1)
        while s.id not in used and len(path) <= most:
            m = mates(*at)
            if len(m) != 1 or m[0][0].id in used:
                break
            z, n = m[0]
            if z.id == s.id:
                if n == 0 and len(path) > 2:
                    out.append(path)
                    used |= {q.id for q, _ in path}
                break
            if any(z.id == q.id for q, _ in path):
                break
            path.append((z, n))
            at = z, 1 - n
    return out


def rotate(s, cx, cy, deg):
    """Otočení kolem bodu; kladný úhel proti směru hodin (jako v CADu)."""
    r = math.radians(-deg)
    c, q = math.cos(r), math.sin(r)
    pts = tuple((cx + (x - cx) * c - (y - cy) * q, cy + (x - cx) * q + (y - cy) * c) for x, y in s.pts)
    return replace(s, pts=pts, a0=s.a0 - deg, a1=s.a1 - deg, rot=s.rot - deg) if s.kind != 'kruh' else replace(s, pts=pts)


def scale(s, cx, cy, k):
    pts = tuple((cx + (x - cx) * k, cy + (y - cy) * k) for x, y in s.pts)
    return replace(s, pts=pts, r=s.r * k, size=s.size * k, off=s.off * k, box_w=s.box_w * k)


def mirror(s, vertical=False, at=0.0):
    """Zrcadlení podle svislé osy x = at, nebo podle vodorovné y = at."""
    pts = tuple((x, 2 * at - y) if vertical else (2 * at - x, y) for x, y in s.pts)
    a0, a1 = (-s.a1, -s.a0) if vertical else (180 - s.a1, 180 - s.a0)
    return replace(s, pts=pts, off=-s.off, **({'a0': a0, 'a1': a1} if s.kind == 'oblouk' else {}))


# ---------- míry ----------
def length(s):
    if s.kind == 'kruh':
        return 2 * math.pi * s.r
    if s.kind == 'oblouk':
        return math.radians(s.a1 - s.a0) * s.r
    if s.kind == 'kota':
        return dist(*s.pts)
    return sum(dist(a, b) for a, b in segments(s)) if s.kind in ('cara', 'lomena') else 0.0


def area(s):
    if s.kind == 'kruh':
        return math.pi * s.r ** 2
    if s.kind != 'lomena' or not s.closed:
        return 0.0
    p = list(s.pts)
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2
