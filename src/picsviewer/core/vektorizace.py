"""Převod skenu schématu, výkresu nebo mapy na čáry, kružnice, oblouky a plné tvary (OpenCV + numpy, načtené až při běhu).

Postup (`trace`):
1. srovnání podkladu a práh → maska inkoustu, sklon výkresu podle převažujícího směru čar
2. oddělení písma (`vekpismo`): řádky malých kusů se nevektorizují, zůstanou jako oblasti textu
3. plné tvary (tečky spojů, šipky): místa výrazně tlustší než běžná čára
4. osy tahů (`vekgraf`): ztenčení, rozpad na úseky mezi uzly, úseky na úsečky a oblouky
5. zpřesnění úseček podle šedé stopy kolmo k čáře (pod desetinu bodu), spojení úseků přes křížení, čárkované čáry
6. přichycení konců na průsečíky a kružnice, vyrovnání do pravého úhlu, složení oblouků do kružnic

Souřadnice jsou v bodech zdrojového obrázku, počátek vlevo nahoře (střed prvního bodu má 0,5).
"""
import math
from dataclasses import dataclass, field

from .vekpismo import outlines, shapes, slope, texts

SIDE = 5000                       # delší strana při rozpoznávání; větší sken se zmenší


@dataclass
class Traced:
    """Výsledek rozpoznání. Čára (x1, y1, x2, y2, šířka, čárkování), kružnice a oblouk (cx, cy, r, od, do, šířka) ve stupních."""
    size: tuple
    skew: float = 0.0                              # sklon výkresu ve stupních (kladný = po směru hodin)
    stroke: float = 0.0                            # běžná tloušťka čáry v bodech
    wave: float = 0.0                              # zvlnění papíru v bodech, 0 = rovný
    lines: list = field(default_factory=list)
    arcs: list = field(default_factory=list)       # celá kružnice má od = 0, do = 360
    fills: list = field(default_factory=list)      # plné tvary: ('kruh', cx, cy, r) nebo ('tvar', [(x, y), …])
    texts: list = field(default_factory=list)      # oblasti písma (x, y, š, v)
    glyphs: list = field(default_factory=list)     # ke každé oblasti obrysy písmen [[(x, y), …], …] od jejího rohu


# ---------- 1. podklad ----------
def _ink(cv2, np, g):
    """Stopa inkoustu 0–1 (bílý papír 0) a maska; podklad = nejsvětlejší okolí, takže stín a zažloutlý papír nevadí."""
    h, w = g.shape
    k = max(1, max(h, w) // 700)
    small = cv2.resize(g, (max(1, w // k), max(1, h // k)), interpolation=cv2.INTER_AREA)
    n = 25
    bg = cv2.GaussianBlur(cv2.morphologyEx(small, cv2.MORPH_CLOSE, np.ones((n, n), np.uint8)), (0, 0), 6)
    bg = cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    dark = np.clip(1 - g / np.maximum(bg, 1), 0, 1).astype(np.float32)
    dark = cv2.GaussianBlur(dark, (0, 0), .7)
    vals = dark[dark > .06]
    top = float(np.percentile(vals, 90)) if vals.size else 1.0
    level = max(.09, top * .45)
    mask = (dark > level).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(n, np.uint8)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 6
    mask = keep[lab]
    return np.clip(dark / max(top, .05), 0, 1), mask, _faint(cv2, np, dark, mask, max(.07, top * .17))


def _faint(cv2, np, dark, mask, low, dev=1.5):
    """Slabé tenké čáry (šrafy, pomocné linky) pod hlavním prahem jako úsečky [(x1, y1, x2, y2, šířka)]. Jen protáhlé
    kusy mimo okolí silné kresby, zrno papíru ne. Vedou se zvlášť, aby nespojily písmo s kresbou."""
    weak = (dark > low).astype(np.uint8)
    if weak.mean() > .25:                                         # šum nebo fotka, ne papír
        return []
    n, lab, st, mid, long_, thick = shapes(cv2, np, weak & (1 - cv2.dilate(mask, np.ones((5, 5), np.uint8))))
    keep = np.flatnonzero((long_ >= max(14, max(mask.shape) * .006)) & (long_ >= 5 * thick))
    out = []
    for i in keep[keep > 0][:3000]:
        x, y, w, h = st[i, :4]
        ys, xs = np.nonzero(lab[y:y + h, x:x + w] == i)
        q = np.column_stack([xs + x + .5, ys + y + .5])
        c = q.mean(axis=0)
        d = np.linalg.svd(q - c, full_matrices=False)[2][0]
        t = (q - c) @ d
        if thick[i] > 6 or np.abs((q - c) @ np.array([-d[1], d[0]])).max() > dev + thick[i] / 2:       # okraj skvrny
            continue
        a, b = c + d * t.min(), c + d * t.max()
        out.append((float(a[0]), float(a[1]), float(b[0]), float(b[1]), float(thick[i])))
    return out


def _in_text(q, boxes, m=4):
    x, y = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
    return any(bx - m <= x <= bx + w + m and by - m <= y <= by + h + m for bx, by, w, h in boxes)


def _skew(cv2, np, g):
    """Převažující sklon čar vůči vodorovné a svislé, −15…15°."""
    seg = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD).detect(g)[0]
    if seg is None:
        return 0.0
    s = np.asarray(seg).reshape(-1, 4)
    dx, dy = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
    ln = np.hypot(dx, dy)
    keep = ln > max(g.shape) * .03
    if keep.sum() < 2:
        return 0.0
    ang = (np.degrees(np.arctan2(dy, dx))[keep] + 45) % 90 - 45
    ln = ln[keep]
    hist, edges = np.histogram(ang, bins=300, range=(-15, 15), weights=ln)
    if hist.sum() < .25 * ln.sum():
        return 0.0
    peak = edges[int(np.argmax(np.convolve(hist, np.ones(5), 'same')))] + .05
    near = np.abs(ang - peak) < .6
    return float((ang[near] * ln[near]).sum() / ln[near].sum()) if near.any() else 0.0


# ---------- 3. plné tvary ----------
def _fills(cv2, np, mask, stroke):
    """Místa výrazně tlustší než čára: tečky spojů, šipky, vyplněné značky. Tlustá čára mezi ně nepatří."""
    k = int(round(1.75 * stroke + 2)) | 1
    core = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, st, mid, long_, thick = shapes(cv2, np, core)
    out, solid = [], np.zeros(n, np.uint8)
    for i in range(1, n):
        if long_[i] > 3 * thick[i] or st[i, 4] < 1.15 * math.pi / 4 * k * k:
            continue
        one = (lab[max(st[i, 1] - 2, 0):st[i, 1] + st[i, 3] + 2, max(st[i, 0] - 2, 0):st[i, 0] + st[i, 2] + 2] == i).astype(np.uint8)
        ox, oy = max(st[i, 0] - 2, 0), max(st[i, 1] - 2, 0)
        c = max(cv2.findContours(one, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
        peri = cv2.arcLength(c, True)
        if long_[i] < 1.25 * thick[i] and 4 * math.pi * st[i, 4] / max(peri, 1) ** 2 > .8:
            out.append(('kruh', float(mid[i, 0] + .5), float(mid[i, 1] + .5), math.sqrt(st[i, 4] / math.pi)))
        else:
            poly = cv2.approxPolyDP(c, max(1.5, .02 * peri), True).reshape(-1, 2)
            if len(poly) < 3:
                continue
            out.append(('tvar', [(float(px + ox + .5), float(py + oy + .5)) for px, py in poly]))
        solid[i] = 1
    return out, solid[lab]


# ---------- 5. úsečky ----------
@dataclass
class Line:
    x1: float
    y1: float
    x2: float
    y2: float
    w: float = 0.0
    dash: tuple = ()                               # (čárka, mezera) v bodech; prázdné = plná

    @property
    def length(self):
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)

    @property
    def angle(self):
        return math.degrees(math.atan2(self.y2 - self.y1, self.x2 - self.x1)) % 180

    def at(self, x, y):
        """(poloha podél čáry od začátku, vzdálenost od její přímky se znaménkem)"""
        ln = self.length or 1.0
        ux, uy = (self.x2 - self.x1) / ln, (self.y2 - self.y1) / ln
        return (x - self.x1) * ux + (y - self.y1) * uy, (y - self.y1) * ux - (x - self.x1) * uy


def turn(a, b):
    """Rozdíl dvou směrů čar 0–90°."""
    return abs((a - b + 90) % 180 - 90)


def _refine(cv2, np, dark, ln, stroke):
    """Osa úsečky podle těžiště stopy v řezech kolmo na ni; tloušťka = plocha stopy v řezu."""
    length = ln.length
    n = int(min(400, max(3, length / 2.5)))
    if length < 4:
        return ln
    ux, uy = (ln.x2 - ln.x1) / length, (ln.y2 - ln.y1) / length
    half = max(ln.w, stroke) * .5 + 4
    t = np.linspace(min(2.0, length * .1), length - min(2.0, length * .1), n)
    o = np.arange(-half, half + .01, .5)
    gx = (ln.x1 + t[:, None] * ux - o[None] * uy - .5).astype(np.float32)
    gy = (ln.y1 + t[:, None] * uy + o[None] * ux - .5).astype(np.float32)
    cut = cv2.remap(dark, gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    cut = np.where(cut > .18, cut, 0)
    total = cut.sum(axis=1) * .5
    good = total > .3 * max(ln.w, 1.0)
    if good.sum() < 3:
        return ln
    ln.w = float(np.median(total[good]))
    c = (cut * o).sum(axis=1) / np.maximum(cut.sum(axis=1), 1e-6)
    good &= total < 1.35 * ln.w + .5                              # křížení a okraje jiných čar se nepočítají
    if good.sum() < 3:
        return ln
    for _ in range(3):
        k, q = np.polyfit(t[good], c[good], 1) if good.sum() > 5 and length > 12 else (0.0, float(np.median(c[good])))
        r = np.abs(c - k * t - q)
        lim = max(.35, 2.5 * float(np.median(r[good])))
        keep = good & (r <= lim)
        if keep.sum() < 3 or keep.sum() == good.sum():
            break
        good = keep
    a, b = q, k * length + q
    if max(abs(a), abs(b)) < half:
        ln.x1, ln.y1, ln.x2, ln.y2 = ln.x1 - a * uy, ln.y1 + a * ux, ln.x2 - b * uy, ln.y2 + b * ux
    return ln


def _covered(np, mask, x1, y1, x2, y2):
    """Podíl spojnice, který leží na inkoustu."""
    n = max(2, int(math.hypot(x2 - x1, y2 - y1)))
    xs = np.clip(np.linspace(x1, x2, n).astype(int), 0, mask.shape[1] - 1)
    ys = np.clip(np.linspace(y1, y2, n).astype(int), 0, mask.shape[0] - 1)
    return float(mask[ys, xs].mean())


def _union(a, b):
    """Dvě úsečky na jedné přímce → jedna od kraje ke kraji (směr podle delší)."""
    if b.length > a.length:
        a, b = b, a
    pts = [(a.x1, a.y1), (a.x2, a.y2), (b.x1, b.y1), (b.x2, b.y2)]
    t = sorted((a.at(*p)[0], p) for p in pts)
    (x1, y1), (x2, y2) = t[0][1], t[-1][1]
    w = (a.w * a.length + b.w * b.length) / max(a.length + b.length, 1e-6)
    return Line(x1, y1, x2, y2, w, a.dash or b.dash)


def _merge_lines(cv2, np, lines, mask, dark, stroke, wave=0.0):
    """Úseky téže přímky přerušené křížením nebo tečkou spojí v jednu čáru."""
    todo = sorted(lines, key=lambda q: -q.length)
    out = []
    while todo:
        a = todo.pop(0)
        again = True
        while again and todo:
            again = False
            p = np.array([[q.x1, q.y1, q.x2, q.y2, q.w] for q in todo])
            ln = a.length or 1.0
            ux, uy = (a.x2 - a.x1) / ln, (a.y2 - a.y1) / ln
            t1, t2 = ((p[:, i] - a.x1) * ux + (p[:, i + 1] - a.y1) * uy for i in (0, 2))
            o1, o2 = ((p[:, i + 1] - a.y1) * ux - (p[:, i] - a.x1) * uy for i in (0, 2))
            lo, hi = np.minimum(t1, t2), np.maximum(t1, t2)
            gap = np.maximum(lo - ln, -hi)
            size = hi - lo
            tol = .5 * max(stroke, a.w) + .8 + wave
            reach = 3 * stroke + 5
            straight = np.abs(o1 - o2) <= np.maximum(.045 * size, .9 + wave)
            near = (gap <= reach) & (np.maximum(np.abs(o1), np.abs(o2)) <= tol + .012 * np.maximum(gap, 0)) & straight
            near &= np.abs(p[:, 4] - a.w) <= .45 * np.maximum(p[:, 4], a.w) + 1
            for i in np.flatnonzero(near)[np.argsort(gap[near])]:
                q = todo[i]
                if gap[i] > 1.5:
                    e1 = (a.x2, a.y2) if lo[i] >= ln else (a.x1, a.y1)
                    e2 = min(((q.x1, q.y1), (q.x2, q.y2)), key=lambda e: math.hypot(e[0] - e1[0], e[1] - e1[1]))
                    if _covered(np, mask, *e1, *e2) < .7:
                        continue
                a = _union(a, q) if wave else _refine(cv2, np, dark, _union(a, q), stroke)
                del todo[i]
                again = True
                break
        out.append(a)
    return out


def _drop_bridges(lines, stroke):
    """Krátká spojka mezi konci dvou dlouhých čar je jen useknutý roh; čáry se pak setkají ve svém průsečíku."""
    lim, near = 2.2 * stroke + 2, 1.5 * stroke + 2
    keep = []
    for q in lines:
        if q.length < lim:
            by = []
            for x, y in ((q.x1, q.y1), (q.x2, q.y2)):
                by.append({id(r): r for r in lines if r is not q and r.length > 1.5 * lim
                           and min(math.hypot(r.x1 - x, r.y1 - y), math.hypot(r.x2 - x, r.y2 - y)) < near})
            cx, cy = (q.x1 + q.x2) / 2, (q.y1 + q.y2) / 2
            pairs = [crossing(a, b) for i, a in by[0].items() for j, b in by[1].items() if i != j]
            if any(p and math.hypot(p[0] - cx, p[1] - cy) < 2.5 * stroke + 3 for p in pairs):
                continue
        keep.append(q)
    return keep


def _dashes(np, lines, stroke):
    """Pravidelné krátké čárky na jedné přímce → jedna čárkovaná čára."""
    short = [q for q in lines if 1.5 * stroke < q.length < 30 * stroke]
    used, out = set(), []
    for q in sorted(short, key=lambda q: -q.length):
        if id(q) in used:
            continue
        row = []
        for r in short:
            if id(r) in used or turn(q.angle, r.angle) > 8:
                continue
            (t1, o1), (t2, o2) = q.at(r.x1, r.y1), q.at(r.x2, r.y2)
            far = max(abs(t1), abs(t2))
            if max(abs(o1), abs(o2)) < .8 * stroke + .02 * far and .4 < r.length / q.length < 2.5:
                row.append((min(t1, t2), max(t1, t2), r))
        row.sort(key=lambda z: z[0])
        run = []
        for z in [*row, None]:
            if z is not None and (not run or 0 < z[0] - run[-1][1] < 2.5 * q.length + 2 * stroke):
                run.append(z)
                continue
            gaps = [b[0] - a[1] for a, b in zip(run, run[1:])]
            if len(run) >= 4 and max(gaps) < 2.2 * min(gaps) + stroke:
                whole = run[0][2]
                for _, _, r in run[1:]:
                    whole = _union(whole, r)
                whole.dash = (float(np.median([r.length for *_, r in run])), float(np.median(gaps)))
                out.append(whole)
                used |= {id(r) for *_, r in run}
            run = [z] if z is not None else []
    return [q for q in lines if id(q) not in used] + out


# ---------- 6. přesnost ----------
def _square(lines, skew, wave=0.0):
    """Čáry skoro rovnoběžné se stranami výkresu srovná přesně do jeho směru (otočením kolem středu)."""
    for q in lines:
        off = (q.angle - skew + 45) % 90 - 45
        if abs(off) > min(2.0, .35 + math.degrees((1.2 + wave) / max(q.length, 1))):
            continue
        cx, cy, half = (q.x1 + q.x2) / 2, (q.y1 + q.y2) / 2, q.length / 2
        a = math.radians(math.degrees(math.atan2(q.y2 - q.y1, q.x2 - q.x1)) - off)
        dx, dy = math.cos(a) * half, math.sin(a) * half
        q.x1, q.y1, q.x2, q.y2 = cx - dx, cy - dy, cx + dx, cy + dy


def crossing(a, b):
    """Průsečík přímek dvou úseček, nebo None (skoro rovnoběžné)."""
    ax, ay, bx, by = a.x2 - a.x1, a.y2 - a.y1, b.x2 - b.x1, b.y2 - b.y1
    det = ax * by - ay * bx
    if abs(det) < .1 * math.hypot(ax, ay) * math.hypot(bx, by):
        return None
    t = ((b.x1 - a.x1) * by - (b.y1 - a.y1) * bx) / det
    return a.x1 + t * ax, a.y1 + t * ay


def _ends(cv2, np, dark, lines, stroke):
    """Konce čar protáhne tam, kde stopa skutečně končí (ztenčení je zkrátí zhruba o polovinu tloušťky)."""
    for q in lines:
        ln = q.length
        if ln < 4:
            continue
        ux, uy = (q.x2 - q.x1) / ln, (q.y2 - q.y1) / ln
        far = max(q.w, stroke) + 3
        t = np.arange(-min(4.0, ln / 3), far, .25)
        side = np.array([-.2, 0, .2]) * max(q.w, 1)
        for end in (1, 2):
            x, y, s = (q.x1, q.y1, -1) if end == 1 else (q.x2, q.y2, 1)
            gx = (x + s * t[:, None] * ux - side[None] * uy - .5).astype(np.float32)
            gy = (y + s * t[:, None] * uy + side[None] * ux - .5).astype(np.float32)
            cut = cv2.remap(dark, gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0).mean(axis=1)
            full = float(np.median(cut[:12]))
            low = np.flatnonzero(cut < .5 * full)
            if full < .25 or len(low) == 0:                       # čára pokračuje dál (křížení), konec zůstane
                continue
            d = float(t[low[0]])
            if end == 1:
                q.x1, q.y1 = x - d * ux, y - d * uy
            else:
                q.x2, q.y2 = x + d * ux, y + d * uy


def _snap(lines, stroke, circles=()):
    """Konce čar přichytí přesně na průsečík s čárou, u které končí, nebo na kružnici; společný roh mají obě čáry stejný."""
    moves = []
    for q in lines:
        for end in (1, 2):
            px, py = (q.x1, q.y1) if end == 1 else (q.x2, q.y2)
            best = None
            for cx, cy, rad, a, b, w in circles:
                off = math.hypot(px - cx, py - cy)
                if b - a > 359 and abs(off - rad) <= 1.1 * max(stroke, q.w) + 3 and off > .3 * rad:
                    fx, fy = (q.x2, q.y2) if end == 1 else (q.x1, q.y1)
                    p = _on_circle(fx, fy, px, py, cx, cy, rad)
                    if p and (best is None or math.hypot(p[0] - px, p[1] - py) < best[0]):
                        best = (math.hypot(p[0] - px, p[1] - py), p)
            for r in lines:
                if r is q:
                    continue
                corner = min(math.hypot(r.x1 - px, r.y1 - py), math.hypot(r.x2 - px, r.y2 - py))
                lim = 1.1 * max(stroke, r.w, q.w) + 3
                lim = 2 * max(stroke, r.w, q.w) + 5 if corner < 2 * lim else lim           # roh se smí dotáhnout z větší dálky
                t, o = r.at(px, py)
                if abs(o) > lim * 2 or not -lim <= t <= r.length + lim:
                    continue
                x = crossing(q, r)
                if x is None:
                    continue
                dist = math.hypot(x[0] - px, x[1] - py)
                t, _ = r.at(*x)
                if dist <= lim and -lim <= t <= r.length + lim and (best is None or dist < best[0]):
                    best = (dist, x)
            if best:
                moves.append((q, end, best[1]))
    for q, end, (x, y) in moves:
        if end == 1:
            q.x1, q.y1 = x, y
        else:
            q.x2, q.y2 = x, y
    lim, seen = .8 * stroke + 1, []
    for q, end, p in moves:                                       # tři a víc čar v jednom bodě
        for s in seen:
            if math.hypot(s[0] - p[0], s[1] - p[1]) <= lim:
                s[2].append((q, end, p))
                break
        else:
            seen.append((p[0], p[1], [(q, end, p)]))
    for *_, group in seen:
        if len(group) >= 3:
            x, y = (sum(p[i] for *_, p in group) / len(group) for i in (0, 1))
            for q, end, _ in group:
                if end == 1:
                    q.x1, q.y1 = x, y
                else:
                    q.x2, q.y2 = x, y


def _on_circle(x1, y1, x2, y2, cx, cy, r):
    """Průsečík přímky s kružnicí nejblíž bodu (x2, y2)."""
    dx, dy = x2 - x1, y2 - y1
    a = dx * dx + dy * dy
    b = 2 * (dx * (x1 - cx) + dy * (y1 - cy))
    c = (x1 - cx) ** 2 + (y1 - cy) ** 2 - r * r
    d = b * b - 4 * a * c
    if a < 1e-9 or d < 0:
        return None
    t = min(((-b + s * math.sqrt(d)) / (2 * a) for s in (1, -1)), key=lambda t: abs(t - 1))
    return x1 + t * dx, y1 + t * dy


def _circles(np, arcs, stroke):
    """Oblouky téže kružnice složí (rozhodne společné proložení); skoro celý kruh doplní na kružnici."""
    from .vekgraf import fit_circle
    out = []
    for cx, cy, r, p, w in sorted(arcs, key=lambda q: -len(q[3])):
        for o in out:
            if math.hypot(o[0] - cx, o[1] - cy) < .3 * r + 2 and abs(o[2] - r) < .25 * r + 1.5:
                x, y, rr, dev = fit_circle(np, np.vstack([*o[3], p]))
                if dev < max(1.3, .3 * stroke, .02 * rr):
                    o[:3] = x, y, rr
                    o[3].append(p)
                    break
        else:
            out.append([cx, cy, r, [p], w])
    res = []
    for cx, cy, r, ps, w in out:
        a = np.degrees(np.arctan2(np.concatenate([p[:, 1] for p in ps]) - cy, np.concatenate([p[:, 0] for p in ps]) - cx)) % 360
        a = np.sort(a)
        gaps = np.append(np.diff(a), a[0] + 360 - a[-1])
        i = int(np.argmax(gaps))
        hole = math.radians(gaps[i]) * r
        if gaps[i] < (130 if r < 5 * stroke else 60) and hole < 6 * stroke + 6 or gaps[i] < 25:
            res.append((cx, cy, r, 0.0, 360.0, w))
        else:
            start = float(a[(i + 1) % len(a)])
            res.append((cx, cy, r, start, start + 360 - float(gaps[i]), w))
    return res


def _wave(np, parts, tol, side):
    """Zvlnění papíru v bodech: o kolik se dlouhé, jinak skoro rovné úseky prohýbají. 0 = rovný sken."""
    from .vekgraf import fit_line
    dev, ln = [], []
    for p, *_, closed in parts:
        size = math.hypot(*(p[-1] - p[0]))
        if closed or size < .04 * side:
            continue
        d = fit_line(np, p)[2]
        if d < .025 * size:                                       # skutečný oblouk nebo lomená čára se prohne víc
            dev.append(d)
            ln.append(size)
    if not dev:
        return 0.0
    dev, ln = np.array(dev), np.array(ln)
    bent = dev > 1.6 * tol
    return float(min(np.percentile(dev[bent], 95) * 1.15, .01 * side)) if ln[bent].sum() > .35 * ln.sum() else 0.0


# ---------- celek ----------
def trace(pil, say=None, wave=None, show=None):
    """Rozpozná výkres. `say(podil, co)` hlásí postup, a když vrátí False, rozpoznávání skončí výsledkem None.
    `wave` = o kolik bodů se smí čára prohnout a pořád být rovná (zvlněný papír); None = odhadne se samo.
    `show(druh, data)` dostává průběžné nálezy v bodech obrázku: písmo, plné tvary, osy čar."""
    import cv2
    import numpy as np

    from . import vekgraf
    say, show = say or (lambda part, what: None), show or (lambda kind, data: None)
    g = np.asarray(pil.convert('L'))
    k = min(1.0, SIDE / max(g.shape))
    if k < 1:
        g = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    if say(.05, 'Srovnává se podklad') is False:
        return None
    dark, mask, faint = _ink(cv2, np, g)
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    ridge = dist[(dist > 0) & (dist >= cv2.dilate(dist, np.ones((3, 3), np.uint8)))]
    stroke = float(np.clip(2 * np.median(ridge) - .5, 1, 40)) if ridge.size else 1.0
    if say(.2, 'Odděluje se písmo') is False:
        return None
    boxes, letters = texts(cv2, np, mask, stroke)
    show('pismo', [tuple(v / k for v in b) for b in boxes])
    draw = mask & (1 - letters)
    if say(.3, 'Hledají se plné tvary') is False:
        return None
    fills, solid = _fills(cv2, np, draw, stroke)
    skew = _skew(cv2, np, g)
    if say(.4, 'Hledají se osy čar') is False:
        return None
    lines, arcs, tol = [], [], max(1.1, .3 * stroke)
    parts = vekgraf.chains(cv2, np, vekgraf.thin(cv2, np, draw))
    wave = _wave(np, parts, tol, max(g.shape)) if wave is None else wave * k
    tol = max(tol, wave)
    for p, n1, n2, closed in parts:
        free = (n1 is None) + (n2 is None)
        if not closed and len(p) < 1.6 * stroke + 2 and free:     # výběžek osy na konci tlusté čáry, ne kresba
            continue
        for kind in vekgraf.primitives(np, p + .5, tol, closed, stroke):
            if kind[0] == 'usecka':
                q = kind[1]
                c, d, _ = vekgraf.fit_line(np, q)
                t = (q - c) @ d
                a, b = (q[0], q[-1]) if wave else (c + d * t.min(), c + d * t.max())
                if math.hypot(*(b - a)) >= max(2.0, .8 * stroke):
                    w = 2 * float(np.median(dist[q[:, 1].astype(int), q[:, 0].astype(int)])) - .5
                    lines.append(Line(*map(float, (*a, *b)), max(1.0, w)))
            else:
                _, cx, cy, r, q = kind
                w = 2 * float(np.median(dist[(q[:, 1]).astype(int), (q[:, 0]).astype(int)]))
                arcs.append((cx, cy, r, q, w))
    show('osy', [(q.x1 / k, q.y1 / k, q.x2 / k, q.y2 / k) for q in lines])
    if say(.6, 'Zpřesňují se čáry') is False:
        return None
    lines += [Line(*q) for q in faint if not _in_text(q, boxes)]
    if not wave:
        lines = [_refine(cv2, np, dark, q, stroke) for q in lines]
    if say(.75, 'Spojují se úseky') is False:
        return None
    lines = _merge_lines(cv2, np, lines, mask, dark, stroke, wave)
    lines = _dashes(np, lines, stroke)
    lines = [q for q in lines if not (fills and _covered(np, solid, q.x1, q.y1, q.x2, q.y2) > .8)]   # osa plného tvaru
    say(.85, 'Skládají se kružnice')
    rings = _circles(np, arcs, stroke)
    lines = _drop_bridges(lines, stroke)
    _square(lines, skew, wave)
    _ends(cv2, np, dark, lines, stroke)
    _snap(lines, stroke, rings)
    lines = [q for q in lines if q.length >= max(3.0, 1.5 * stroke)]
    glyphs = [outlines(cv2, np, dark, letters, b) for b in boxes]
    out = Traced((pil.width, pil.height), slope(np, boxes, glyphs, skew), stroke / k, wave / k, lines, rings, fills, boxes, glyphs)
    return _scale(out, 1 / k) if k < 1 else out


def _scale(t, k):
    for q in t.lines:
        q.x1, q.y1, q.x2, q.y2, q.w, q.dash = q.x1 * k, q.y1 * k, q.x2 * k, q.y2 * k, q.w * k, tuple(v * k for v in q.dash)
    t.arcs = [(cx * k, cy * k, r * k, a, b, w * k) for cx, cy, r, a, b, w in t.arcs]
    t.fills = [(f[0], *(v * k for v in f[1:])) if f[0] == 'kruh' else (f[0], [(x * k, y * k) for x, y in f[1]]) for f in t.fills]
    t.texts = [tuple(round(v * k) for v in b) for b in t.texts]
    t.glyphs = [[[(x * k, y * k) for x, y in c] for c in g] for g in t.glyphs]
    return t


def level(t, pil):
    """Srovná výkres i předlohu do vodorovna (`t.skew`). Vrací (výsledek, obrázek)."""
    if abs(t.skew) < .02:
        return t, pil
    from PIL import Image
    w, h = pil.size
    rim = pil.convert('RGB').resize((64, 64)).crop((0, 0, 64, 4)).resize((1, 1)).getpixel((0, 0))
    img = pil.convert('RGB').rotate(t.skew, Image.Resampling.BICUBIC, expand=True, fillcolor=rim)
    img.info.update({q: v for q, v in pil.info.items() if q in ('dpi', 'icc_profile')})
    a = math.radians(t.skew)
    c, s = math.cos(a), math.sin(a)

    def at(x, y):
        x, y = x - w / 2, y - h / 2
        return round(img.width / 2 + x * c + y * s, 3), round(img.height / 2 - x * s + y * c, 3)
    for q in t.lines:
        (q.x1, q.y1), (q.x2, q.y2) = at(q.x1, q.y1), at(q.x2, q.y2)
    t.arcs = [(*at(x, y), r, b - t.skew if e - b < 359.5 else b, e - t.skew if e - b < 359.5 else e, v) for x, y, r, b, e, v in t.arcs]
    t.fills = [(f[0], *at(f[1], f[2]), f[3]) if f[0] == 'kruh' else (f[0], [at(*p) for p in f[1]]) for f in t.fills]
    for i, (x, y, bw, bh) in enumerate(t.texts):
        polys = [[at(x + u, y + v) for u, v in p] for p in t.glyphs[i]]
        pts = [p for q in polys for p in q] or [at(x, y), at(x + bw, y + bh)]
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
        t.texts[i] = x0, y0, max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0
        t.glyphs[i] = [[(u - x0, v - y0) for u, v in p] for p in polys]
    t.size, t.skew = img.size, 0.0
    return t, img
