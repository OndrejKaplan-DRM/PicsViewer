"""Kde jsou na skenu fotky: volně položené na skle i nalepené na stránce alba.

1. Klidné plochy (víko skeneru, papír stránky) se najdou rozléváním přes místa bez hran, na několika úrovních citlivosti.
   Co v nich leží, je návrh. Stránka smí být nerovnoměrně osvětlená, skvrnitá a jakkoli barevná.
2. Každá strana návrhu se přitáhne na nejbližší hranu, i slabou (obloha proti bílému papíru): hrana se průměruje podél strany.
   Když rovnoběžně dál vede další dlouhá hrana, vznikne i větší návrh.
3. Vybere se, co má hrany dokola a kolem sebe jeden podklad. Stránka, na které něco leží, fotka není; kus fotky taky ne.

Hledá se ve zmenšenině, rohy ven jdou v bodech skenu (levý horní roh obrázku je 0, 0; pravý dolní šířka, výška).
Měřeno na 60 složených skenech (192 fotek) a 33 skutečných dvoustranách alba (112 fotek): všechny nalezené, žádný rámeček navíc.
"""
import functools
import math
from dataclasses import dataclass

from . import ops

SIDE = 1000                                  # delší strana zmenšeniny, ve které se hledá
LEVELS = (1.0, 1.5, 2.2, 3.2, 4.6, 6.5, 9.0)  # jak velký skok jasu ještě patří do klidné plochy
LEAST = .008                                 # nejmenší fotka jako díl plochy skenu
RIM = 6                                      # okolí návrhu v narovnaném obrázku
LONG = 3.6                                   # nejvyšší poměr stran (delší jsou popisky)
PAPER = 185                                  # jas (0 až 255), pod kterým proužek vedle fotky není bílý okraj papíru


@dataclass(frozen=True)
class Shot:
    """Nalezená fotka: rohy po směru hodin od levého horního a jistota hran (nahoře, vpravo, dole, vlevo; 0 až 1)."""
    quad: tuple
    sides: tuple
    whole: bool = False                      # jediná fotka přes celý sken


def _dist(a, b):
    return float(((a - b) ** 2).sum() ** .5)


class Edges:
    """Skoky barev ve zmenšenině a jejich podpora podél zadaných úseček."""

    def __init__(self, cv2, np, rgb):
        self.cv2, self.np = cv2, np
        self.lab = cv2.GaussianBlur(cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32), (0, 0), 1.0)
        self.gx, self.gy = (np.dstack([cv2.Sobel(self.lab[..., c], cv2.CV_32F, *d, ksize=3) / 4 for c in range(3)]) for d in ((1, 0), (0, 1)))
        self.g = np.sqrt(self.gx ** 2 + self.gy ** 2).max(axis=2)
        self.h, self.w = self.g.shape
        self.area = self.h * self.w
        self.low = float(np.clip(2.2 * np.percentile(self.g, 25), .9, 1.6))      # co je ještě hrana, a ne šum

    def _along(self, a, b, n, off):
        """Kde (vzorek podél úsečky a–b, posun ve směru n) leží hrana rovnoběžná s úsečkou."""
        cv2, np = self.cv2, self.np
        ln = float(np.hypot(*(b - a)))
        t = np.linspace(.03, .97, int(np.clip(ln / 4, 12, 90)))
        q = (a + np.outer(t, b - a))[:, None] + off[None, :, None] * n
        x, y = q[..., 0].astype(np.float32), q[..., 1].astype(np.float32)
        val = cv2.remap(self.gx, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT) * float(n[0]) \
            + cv2.remap(self.gy, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT) * float(n[1])
        val = np.abs(cv2.blur(val, (1, 5))).max(axis=2)
        near = np.maximum(np.pad(val, ((0, 0), (1, 0)))[:, :-1], np.pad(val, ((0, 0), (0, 1)))[:, 1:])
        return t, (val > self.low) & (val >= .85 * near)

    def side(self, a, b, reach):
        """Nejlepší přímka blízko úsečky a–b: (kde podél ní hrana opravdu je, posun ven, náklon)."""
        np = self.np
        d = b - a
        n = np.array([d[1], -d[0]]) / max(float(np.hypot(*d)), 1e-6)
        off = np.arange(-reach, reach + 1.0)
        t, loc = self._along(a, b, n, off)
        wide = _wide(np, loc)
        tilt = np.arange(-reach, reach + 1.0)
        m, rows = len(off), np.arange(len(t))[:, None, None]
        ix = np.round((t - .5)[:, None, None] * tilt[None, :, None] + off[None, None, :] + reach).astype(int)
        hit = np.where((ix >= 0) & (ix < m), wide[rows, ix.clip(0, m - 1)], False)
        rank = hit.mean(axis=0) - .004 * np.abs(tilt)[:, None] - .006 * np.abs(off)[None, :]
        i, j = np.unravel_index(int(rank.argmax()), rank.shape)
        return hit[:, i, j], n * off[j], n * tilt[i]

    def fit(self, quad, reach=0, need=0.0):
        """Strany čtyřúhelníku přitažené na hrany: (nové rohy, kde na které straně hrana je). Strana bez hrany zůstane."""
        np = self.np
        reach = reach or int(np.clip(.014 * np.hypot(*(quad[2] - quad[0])), 4, 9))
        lines, hits = [], []
        for i in range(4):
            a, b = quad[i], quad[(i + 1) % 4]
            hit, off, tilt = self.side(a, b, reach)
            lines.append((a + off - tilt / 2, b + off + tilt / 2) if hit.mean() >= need else (a, b))
            hits.append(hit)
        return np.array([_cross(np, lines[i - 1], lines[i]) for i in range(4)]), hits

    def slid(self, p):
        """Další návrhy z návrhu p: jedna strana posunutá na jinou dlouhou hranu, za kterou je zase podklad."""
        np = self.np
        if p.base is None:
            return
        for i in range(4) if p.weak is None else [p.weak]:
            a, b, c, z = (p.q[(i + k) % 4] for k in range(4))
            d = c - z
            a, b = (a + b - d) / 2, (a + b + d) / 2              # rovnoběžně s protější stranou: vlastní sklon může být křivý
            d = b - a
            n = np.array([d[1], -d[0]]) / max(float(np.hypot(*d)), 1e-6)
            deep = float(np.hypot(*(c - b)))
            back = int(.5 * deep)
            off = np.arange(-back, int(max(12.0, .9 * deep)) + 10.0)
            t, loc = self._along(a, b, n, off)
            loc = _wide(np, loc)
            ln, rows = float(np.hypot(*d)), np.arange(len(t))[:, None]
            tilts = [float(v) for v in (0, -.012 * ln, .012 * ln, -.024 * ln, .024 * ln)]
            fan = np.stack([loc[rows, (np.arange(len(off)) + np.round((t - .5) * v).astype(int)[:, None]).clip(0, len(off) - 1)].mean(axis=0)
                            for v in tilts])
            best, line = fan.argmax(axis=0), fan.max(axis=0)
            at = (a + np.outer(np.linspace(.08, .92, 21), d))[:, None] + off[None, :, None] * n
            x, y = np.round(at[..., 0]).astype(int), np.round(at[..., 1]).astype(int)
            inside = ((x >= 0) & (y >= 0) & (x < self.w) & (y < self.h)).all(axis=0)
            col = self.lab[y.clip(0, self.h - 1), x.clip(0, self.w - 1)]
            mid = np.median(col, axis=0)
            calm = (np.sqrt(((col - mid) ** 2).sum(axis=2)) < 9).mean(axis=0)
            hope = [j for j in range(6, len(off) - 9) if line[j] > .55 and abs(off[j]) > 5 and line[j] >= line[j - 6:j + 7].max()
                    and line[j] > line[j + 1] and inside[j + 8] and calm[j + 3:j + 9].mean() > .7]
            for j in sorted(hope, key=lambda j: -line[j])[:3]:
                if _dist(np.median(mid[j + 3:j + 9], axis=0), p.base) < 15:
                    z = p.q.copy()
                    v = tilts[best[j]] / 2
                    z[i], z[(i + 1) % 4] = a + n * (off[j] - v), b + n * (off[j] + v)
                    yield z

    def settle(self, q, base):
        """Strany hotového rámečku přesně na okraj papíru: na střed hrany a za stín, který fotka vrhá na podklad."""
        np = self.np
        lines = []
        for i in range(4):
            a, b = q[i], q[(i + 1) % 4]
            d = b - a
            n = np.array([d[1], -d[0]]) / max(float(np.hypot(*d)), 1e-6)
            off = np.arange(-13, 9.5, .5)
            t = np.linspace(.03, .97, int(np.clip(np.hypot(*d) / 4, 16, 90)))
            at = ((a + np.outer(t, d))[:, None] + off[None, :, None] * n).astype(np.float32)
            col = self.cv2.remap(self.lab, at[..., 0], at[..., 1], self.cv2.INTER_LINEAR, borderMode=self.cv2.BORDER_REPLICATE)
            jump = np.zeros(col.shape[:2], np.float32)
            jump[:, 2:-2] = np.abs(col[:, 4:] - col[:, :-4]).max(axis=2) / 2
            jump = self.cv2.blur(jump, (1, 5))
            top = np.stack([np.pad(jump, ((0, 0), (4, 4)))[:, k:k + len(off)] for k in range(9)]).max(axis=0)
            hit = (jump > self.low) & (jump >= .85 * top)
            line = self.cv2.blur(hit.astype(np.float32), (5, 1)) * 5                   # podíl vzorků s hranou do jednoho bodu
            part = np.minimum(line, 1).mean(axis=0)
            good = [j for j in range(4, len(off) - 4) if part[j] > .75 and part[j] >= part[j - 4:j + 5].max() - .02]
            near, force = [j for j in good if abs(off[j]) <= 3], jump.mean(axis=0)
            here = max(near, key=lambda j: part[j] - .02 * abs(off[j])) if near else int(np.argmin(np.abs(off)))
            shade = [j for j in good if near and 1.5 <= off[here] - off[j] <= 5.5 and self._shade(col[:, j:here + 1], base)
                     or 2.5 <= off[here] - off[j] <= 9 and force[j] > 5 * force[here] and self._bare(col[:, j:here + 1], base)]
            if shade:
                here = max(shade, key=lambda j: force[j])
            elif not near:
                lines.append((a, b))
                continue
            ends = []
            for half in (slice(0, len(t) // 2), slice(len(t) // 2, None)):
                w = (jump * hit)[half, here - 3:here + 4].sum(axis=0) + 1e-6
                ends.append((float(t[half].mean()), float((w * off[here - 3:here + 4]).sum() / w.sum())))
            (t0, v0), (t1, v1) = ends
            slope = (v1 - v0) / (t1 - t0)
            lines.append((a + n * (v0 - slope * t0), b + n * (v0 + slope * (1 - t0))))
        return np.array([_cross(np, lines[i - 1], lines[i]) for i in range(4)])

    def _shade(self, col, base):
        """Je pruh podél strany stín na podkladu? Stejně barevný jako podklad, podél strany stejnoměrný a k fotce tmavne."""
        np, n = self.np, col.shape[1]
        if base is None:
            return False
        inner = col[:, 2:-2] if n > 6 else col[:, n // 2:n // 2 + 1]
        mid = np.median(inner, axis=(0, 1))
        even = float((np.abs(inner - np.median(inner, axis=0)).max(axis=2) < 10).mean())
        ramp = np.median(inner[..., 0], axis=0)
        if n > 6 and ramp[int(.8 * len(ramp))] - ramp[int(.3 * len(ramp))] < 2.5:
            return False                                         # stejnoměrný pruh je bílý okraj papíru
        return 3 < base[0] - mid[0] < 120 and float(np.abs(mid - base)[1:].max()) < 14 and even > .85

    def _bare(self, col, base):
        """Je mezi výraznou hranou a místem, kde rámeček leží, jen podklad nebo stín? Světlý pruh může být okraj papíru, ten patří k fotce."""
        np, n = self.np, col.shape[1]
        if base is None:
            return False
        inner = col[:, 5:-2] if n > 9 else col[:, -3:-1]         # výrazná hrana je rozmazaná, kus vedle ní se nepočítá
        mid = np.median(inner, axis=(0, 1))
        even = float((np.abs(inner - np.median(inner, axis=0)).max(axis=2) < 10).mean())
        return mid[0] < PAPER and -14 < base[0] - mid[0] < 120 and float(np.abs(mid - base)[1:].max()) < 14 and even > .85

    def level(self, q):
        """Návrh narovnaný na obdélník i s okolím RIM bodů: (barvy, převod do něj)."""
        cv2, np, m = self.cv2, self.np, RIM
        w = int(round(max(np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[3])))))
        h = int(round(max(np.hypot(*(q[3] - q[0])), np.hypot(*(q[2] - q[1])))))
        t = cv2.getPerspectiveTransform(q.astype(np.float32), np.float32([(m, m), (m + w, m), (m + w, m + h), (m, m + h)]))
        return cv2.warpPerspective(self.lab, t, (w + 2 * m, h + 2 * m), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), t

    def sides(self, z, a, b):
        """Vede v řádcích a–b narovnaného návrhu na obou krajích hrana? Skok barvy zprůměrovaný podél, i velmi slabý."""
        np, m = self.np, RIM
        part = z[a:b].mean(axis=0)
        step = (np.abs(part[2:] - part[:-2]) / 2 * np.float32([1, 2.5, 2.5])).max(axis=1)     # JPEG dělá falešné skoky jen v jasu
        k = z.shape[1] - 2 * m
        return min(step[m - 3:m + 2].max(), step[m + k - 3:m + k + 2].max()) > min(.75 * self.low, 1.0)

    def gap(self, r):
        """Nejdelší holý pruh podkladu přes celý návrh jako díl strany. Fotka ho nemá; dvojice fotek nebo fotka s popiskem ano."""
        np, m = self.np, RIM
        worst = 0.0
        for z in (r, r.transpose(1, 0, 2)):
            rows, cols = z.shape[0] - 2 * m, z.shape[1] - 2 * m
            across = z[:, m + 3:m + cols - 3:max(1, cols // 48)]
            left, right = z[:, :m - 2].mean(axis=1)[:, None], z[:, m + cols + 2:].mean(axis=1)[:, None]
            t = np.linspace(0, 1, across.shape[1])[None, :, None]
            off = across - left * (1 - t) - right * t            # čím se řádek liší od plynulého přechodu mezi oběma kraji
            bare = np.zeros(rows, bool)
            for paper in (0, off[:m - 2].mean(axis=0), off[m + rows + 2:].mean(axis=0)):    # podklad smí tmavnout i nerovnoměrně
                bare |= (np.abs(off[m:m + rows] - paper).max(axis=2) < 6).mean(axis=1) > .94
            for a, b in _runs(np, bare):
                if b - a >= max(4, .02 * rows) and not self.sides(z, m + a, m + b):
                    worst = max(worst, (b - a) / rows)
        return worst

    def band(self, q, d0, d1):
        """Pásek podél stran ve vzdálenosti d0–d1 ven (záporné = dovnitř): pro každou stranu (barva, podíl klidných bodů)."""
        np, out = self.np, []
        for i in range(4):
            a, b = q[i], q[(i + 1) % 4]
            d = b - a
            n = np.array([d[1], -d[0]]) / max(float(np.hypot(*d)), 1e-6)
            p = (a + np.outer(np.linspace(.06, .94, 24), d))[:, None] + np.linspace(d0, d1, 5)[None, :, None] * n
            x, y = np.round(p[..., 0]).astype(int), np.round(p[..., 1]).astype(int)
            ok = (x >= 0) & (y >= 0) & (x < self.w) & (y < self.h)
            if ok.mean() < .5:
                out.append((None, 0.0))                          # strana leží na kraji skenu
                continue
            col, g = self.lab[y[ok], x[ok]], self.g[y[ok], x[ok]]
            mid = np.median(col, axis=0)
            out.append((mid, float(((np.sqrt(((col - mid) ** 2).sum(axis=1)) < 9) & (g < 3.2)).mean())))
        return out


def _wide(np, loc):
    """Hrana smí být o bod vedle."""
    return loc | np.pad(loc, ((0, 0), (1, 0)))[:, :-1] | np.pad(loc, ((0, 0), (0, 1)))[:, 1:]


def _runs(np, flags):
    """Souvislé úseky: dvojice (začátek, konec)."""
    edge = np.flatnonzero(np.diff(np.concatenate(([0], flags.astype(np.int8), [0]))))
    return zip(edge[::2].tolist(), edge[1::2].tolist())


def _cross(np, l1, l2):
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = *l1, *l2
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-9:
        return np.array([x2, y2])
    a, b = x1 * y2 - y1 * x2, x3 * y4 - y3 * x4
    return np.array([(a * (x3 - x4) - (x1 - x2) * b) / d, (a * (y3 - y4) - (y1 - y2) * b) / d])


class Piece:
    """Návrh fotky a co se o něm dá změřit."""

    def __init__(self, e, q, hits):
        np = e.np
        self.e, self.q, self.slid = e, q, False
        self.sup = [float(h.mean()) for h in hits]
        self.edge = .5 * float(np.mean(self.sup)) + .5 * min(self.sup)
        self.weak = int(np.argmin(self.sup)) if min(self.sup) < .7 else None
        self.area = float(e.cv2.contourArea(q.astype(np.float32)))
        self.side = min(np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[1])))
        self.lo, self.hi = q.min(axis=0), q.max(axis=0)
        d = q[1] - q[0] + q[2] - q[3]
        self.tilt = abs((math.degrees(math.atan2(d[1], d[0])) + 45) % 90 - 45)
        m = max(6.0, .05 * self.side)
        out = e.band(q, 3, m)
        cols = [c for c, calm in out if c is not None and calm > .5]
        self.base = np.median(cols, axis=0) if cols else None                    # barva podkladu kolem
        far = [0.0 if c is None else _dist(c, self.base) if calm > .5 else 99.0 for c, calm in out] if cols else [0.0 if c is None else 99.0 for c, _ in out]
        self.lies = sum(math.exp(-(v / 18) ** 2) for v in far) / 4                # jak jistě leží celá na jednom podkladu
        self.around = sum(v < 6 for v in far)
        rim = [(c, calm) for c, calm in e.band(q, -3 - .01 * self.side, -3 - m) if c is not None and calm > .6]
        self.rim = np.median([c for c, _ in rim], axis=0) if rim else None
        self.calm = sum(_dist(c, self.rim) < 13 for c, _ in rim) if rim else 0   # na kolika stranách má uvnitř klidný okraj
        self.worth = self.edge * (.5 + .5 * self.lies) * (self.area / e.area) ** .15

    @functools.cached_property
    def _level(self):
        return self.e.level(self.q)

    @property
    def flat(self):
        """Barvy návrhu narovnané na obdélník i s okolím RIM bodů."""
        return self._level[0]

    @property
    def into(self):
        """Převod bodů skenu do `flat`."""
        return self._level[1]

    @functools.cached_property
    def gap(self):
        return self.e.gap(self.flat)

    @functools.cached_property
    def full(self):
        """Podíl míst s kresbou uvnitř: prázdný papír má skoro nulu."""
        np = self.e.np
        inner = self.flat[RIM + 3:-RIM - 3, RIM + 3:-RIM - 3]
        return float((np.abs(np.diff(inner, axis=1)).max(axis=2) > 1.5).mean())


def _rest(e, a, kids):
    """Podíl kresby v návrhu mimo to, co na něm leží: stránka je jinak prázdná, fotka domu s okny ne."""
    cv2, np = e.cv2, e.np
    mask = np.zeros((e.h, e.w), np.uint8)
    grow = lambda q, d, side: np.round(q.mean(axis=0) + (q - q.mean(axis=0)) * (1 + d / side)).astype(np.int32)     # noqa: E731
    cv2.fillPoly(mask, [grow(a.q, -12, a.side)], 1)
    for b in kids:
        cv2.fillPoly(mask, [grow(b.q, 12, b.side)], 0)
    return float((e.g[mask > 0] > 3).mean()) if mask.any() else 0.0


def _pair(e, a, b):
    """Dva návrhy se třemi společnými stranami, b přesahuje přes čtvrtou stranu a.

    1 = a je jen kus fotky b (na zbytku b pokračují obě boční hrany), -1 = b je a s kusem podkladu nebo popiskem navíc, 0 = nic z toho.
    """
    np = e.np
    if b.area < 1.03 * a.area or b.area > 4 * a.area or _share(e, a, b) < .95:
        return 0
    c = e.cv2.perspectiveTransform(a.q[None].astype(np.float32), b.into)[0] - RIM
    h, w = b.flat.shape[0] - 2 * RIM, b.flat.shape[1] - 2 * RIM
    x, y = np.sort(c[:, 0]), np.sort(c[:, 1])
    free = [y[1], w - x[2], h - y[2], x[1]]                      # kolik z b zbývá nahoře, vpravo, dole a vlevo
    i = int(np.argmax(free))
    if sorted(free)[2] > .03 * b.side + 2 or free[i] < 4:
        return 0
    z = b.flat if i % 2 == 0 else b.flat.transpose(1, 0, 2)
    n, rows = int(free[i]), z.shape[0]
    if e.sides(z, RIM + 1, RIM + n - 1) if i in (0, 3) else e.sides(z, rows - RIM - n + 1, rows - RIM - 1):
        return int(b.edge > .6 and b.lies > a.lies - .15 and not b.gap)
    return -int(a.edge > .9 and a.edge >= b.edge)


def _share(e, a, b):
    """Průnik jako díl menšího z obou."""
    np = e.np
    lo, hi = np.maximum(a.lo, b.lo), np.minimum(a.hi, b.hi)
    if (hi <= lo).any():
        return 0.0
    inter, _ = e.cv2.intersectConvexConvex(a.q.astype(np.float32), b.q.astype(np.float32))
    return inter / max(min(a.area, b.area), 1.0)


def _things(e, level):
    """Obrysy věcí ležících na klidných plochách."""
    cv2, np = e.cv2, e.np
    n, lbl, st, _ = cv2.connectedComponentsWithStats((e.g < level).astype(np.uint8), connectivity=4)
    for i in range(1, n):
        if st[i, 4] < .03 * e.area:
            continue
        x, y, w, h, _ = st[i]
        calm = np.zeros((h + 2, w + 2), np.uint8)
        calm[1:-1, 1:-1] = lbl[y:y + h, x:x + w] == i
        calm = cv2.morphologyEx(calm, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        cs, _ = cv2.findContours(calm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        hull = np.zeros_like(calm)
        cv2.fillPoly(hull, [cv2.convexHull(np.vstack(cs))], 1)
        for size in (5, 11):                                     # tenké spojky (linky, popisky) pryč
            thing = cv2.morphologyEx(hull & (1 - calm), cv2.MORPH_OPEN, np.ones((size, size), np.uint8))
            m, tl, ts, _ = cv2.connectedComponentsWithStats(thing, connectivity=4)
            for j in range(1, m):
                if ts[j, 4] >= .7 * LEAST * e.area:
                    c, _ = cv2.findContours((tl == j).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    yield max(c, key=cv2.contourArea).astype(np.float32).reshape(-1, 2) + np.float32([x - 1, y - 1])


def _sane(e, q):
    np = e.np
    w, h = np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[1]))
    return min(w, h) >= 25 and max(w, h) <= LONG * min(w, h) and w * h >= LEAST * e.area


def proposals(e, tell=None):
    """Všechny návrhy. `tell` po každém kroku dostane, co se zatím našlo; když vrátí False, hledání skončí."""
    cv2, np = e.cv2, e.np
    seen, out = [], []

    def known(q, those, tol):
        return bool(those) and float(np.abs(np.array(those) - q).max(axis=(1, 2)).min()) < tol

    def new(q, tol, need):
        if not _sane(e, q) or known(q, seen, tol):
            return None
        seen.append(q)
        z, hits = e.fit(q)
        sup = sorted(float(h.mean()) for h in hits)
        if sup[0] < need or sup[1] < .55 or not _sane(e, z) or known(z, [o.q for o in out], 2.5):
            return None
        p = Piece(e, z, hits)
        out.append(p)
        return p

    for level in LEVELS:
        found = sorted(_things(e, level), key=lambda c: -np.prod(c.max(axis=0) - c.min(axis=0)))
        for c in found[:40]:
            q = cv2.boxPoints(cv2.minAreaRect(c)).astype(float)
            if cv2.contourArea(c) > .5 * abs(cv2.contourArea(q.astype(np.float32))):
                new(_order(np, q), 2.5, 0)
        if tell is not None and tell(out) is False:
            return []
    for _ in range(2):                                           # druhé kolo: nebe až ke dvěma krajům
        for p in sorted((p for p in out if not p.slid and sorted(p.sup)[1] > .7), key=lambda p: -sorted(p.sup)[1] * p.area ** .25)[:20]:
            p.slid = True
            if p.area < .45 * e.area:
                for q in e.slid(p):
                    new(q, 3, .5)
    return [p for p in out if min(p.sup) > .5]


def _order(np, q):
    """Rohy po směru hodin od levého horního, strany nejvýš 45° od vodorovné a svislé."""
    c = q.mean(axis=0)
    q = q[np.argsort(np.arctan2(*(q - c).T[::-1]))]
    return np.roll(q, -int(np.argmin((q - c).sum(axis=1))), axis=0)


def choose(e, pieces):
    """Z návrhů vyřadí stránky alba, dvojice a kusy fotek; z překrývajících se nechá ten nejlepší."""
    for a in pieces:
        kids = [b for b in pieces if b.area < .9 * a.area and b.edge > .7 and b.lies > .7 and _share(e, a, b) > .93]
        big = max((b.area for b in kids), default=0) / a.area
        lone = []
        for b in sorted(kids, key=lambda b: -b.worth):           # kolik samostatných věcí na ní leží
            if b.around == 4 and b.edge > .8 and all(_share(e, b, z) < .1 for z in lone):
                lone.append(b)
        a.page = bool(kids) and (
            len(lone) > 1
            or a.area > .6 * e.area and big < .3
            or a.calm >= 3 and big < .6 and a.area > .12 * e.area and any(_dist(b.base, a.rim) < 16 for b in kids) and _rest(e, a, kids) < .25)
    # v albu jsou fotky rovně; hodně natočená smí být jen ta, která jistě leží volně na podkladu
    left = [p for p in pieces if not p.page and p.edge > .62 and p.lies > (.45 if p.tilt < 8 else .8)]
    drop = set()
    for a in left:
        for b in left:
            said = _pair(e, a, b) if a is not b else 0
            if said:
                drop.add(id(a if said > 0 else b))
    left = [p for p in left if id(p) not in drop]
    out = []
    for a in sorted(left, key=lambda p: -p.worth):
        if all(_share(e, a, b) < .3 for b in out) and not a.gap:
            out.append(a)
    return out


def tidy(e, good):
    """Vysvětlují rámečky sken? Mimo ně má být jen klidný podklad, popisky a okraje; jinak jsou to kousky jediné fotky."""
    cv2, np = e.cv2, e.np
    mask, ring = np.zeros((e.h, e.w), np.uint8), np.zeros((e.h, e.w), np.uint8)
    for a in good:
        c = a.q.mean(axis=0)
        cv2.fillPoly(mask, [np.round(c + (a.q - c) * (1 + 8 / a.side)).astype(np.int32)], 1)
        if a.lies > .9:
            cv2.fillPoly(ring, [np.round(c + (a.q - c) * (1 + 40 / a.side)).astype(np.int32)], 1)
    ring &= 1 - mask
    paper = float(np.percentile(e.g[ring > 0], 80)) if ring.any() else 0.0      # hrubý papír není kresba
    busy = cv2.dilate((e.g > min(max(3.0, 1.5 * paper), 5.0)).astype(np.uint8), np.ones((5, 5), np.uint8))
    rest, area = float(busy[mask == 0].mean()) if (mask == 0).any() else 0.0, float(mask.mean())
    return rest < .68 and rest - area < .42


def whole(e):
    """Jediná fotka přes celý sken: od každého kraje se ořízne jen rovný klidný proužek, který na ni nenavazuje. (rohy, jistota)"""
    np, (w, h) = e.np, (e.w, e.h)
    q = np.array([(0, 0), (w - 1, 0), (w - 1, h - 1), (0, h - 1)], float)
    lines, sure = [], []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        d = b - a
        n = np.array([d[1], -d[0]]) / float(np.hypot(*d))
        best, seen = (a + n * .5, b + n * .5), 0.0               # kraj obrázku je půl bodu za středem krajního bodu
        for deep in (6, 14, 24, 36):
            hit, off, tilt = e.side(a - n * deep, b - n * deep, min(deep - 1, 9))
            if hit.mean() > .7:
                p, r = a - n * deep + off - tilt / 2, b - n * deep + off + tilt / 2
                at = np.round(p + np.outer(np.linspace(.03, .97, 60), r - p) + n * 3).astype(int)
                col = e.lab[at[:, 1].clip(0, h - 1), at[:, 0].clip(0, w - 1)]
                if float((np.abs(col - np.median(col, axis=0)).max(axis=1) < 9).mean()) > .8:
                    best, seen = (p, r), float(hit.mean())
                    break
        lines.append(best)
        sure.append(seen)
    return np.array([_cross(np, lines[i - 1], lines[i]) for i in range(4)]), sure


class Scene:
    """Jeden sken: najít fotky, najít fotku pod ukazatelem, přitáhnout rámeček na hrany."""

    def __init__(self, pil, size=None):
        """`size` = rozměry skenu, když je `pil` jen jeho zmenšenina."""
        import cv2
        import numpy as np
        from PIL import Image
        self.size = tuple(size or pil.size)
        k = min(1.0, SIDE / max(pil.size))
        im = ops.eight(pil).convert('RGB')
        if k < 1:
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))),
                           Image.Resampling.BOX if k < .5 else Image.Resampling.BILINEAR)
        self.e = Edges(cv2, np, np.asarray(im))
        self.k = np.array([im.width / self.size[0], im.height / self.size[1]])
        self.pieces = []

    def _out(self, q):
        return tuple((float(x), float(y)) for x, y in (q + .5) / self.k)

    def _into(self, q):
        return self.e.np.array(q, float) * self.k - .5

    def _shot(self, p):
        return Shot(self._out(self.e.settle(p.q, p.base)), tuple(p.sup))

    def find(self, tell=None):
        """Fotky na skenu, aspoň jedna. `tell(rohy návrhů)` jde volat průběžně; když vrátí False, hledání skončí a vrátí None."""
        e, go = self.e, [True]

        def said(out):
            go[0] = tell([self._out(p.q) for p in out]) is not False
            return go[0]

        self.pieces = proposals(e, said if tell is not None else None)
        if not go[0]:
            return None
        good = choose(e, self.pieces)
        if len(good) > 1:                                        # prázdná protější stránka
            good = [a for a in good if a.area < .25 * e.area or a.full > .12]
        for a in self.pieces:
            a.__dict__.pop('_level', None)                       # narovnané výřezy už nejsou potřeba
        if good and tidy(e, good):
            return [self._shot(a) for a in good]
        q, sure = whole(e)
        return [Shot(self._out(q), tuple(sure), True)]

    def at(self, x, y, taken=()):
        """Fotka pod bodem skenu, kterou výběr vynechal, nebo None. `taken` = rohy rámečků, které už na skenu jsou."""
        cv2, np = self.e.cv2, self.e.np
        p = tuple(float(v) for v in self._into([(x, y)])[0])
        busy = [self._into(q).astype(np.float32) for q in taken]

        def free(a):
            q = a.q.astype(np.float32)
            return cv2.pointPolygonTest(q, p, False) >= 0 and all(
                cv2.intersectConvexConvex(q, b)[0] < .3 * min(a.area, cv2.contourArea(b)) for b in busy)

        hope = [a for a in self.pieces if not a.page and a.area < .9 * self.e.area and not a.gap and free(a)]
        return self._shot(max(hope, key=lambda a: a.worth)) if hope else None

    def snap(self, quad):
        """Rámeček nakreslený od ruky přitažený na fotku: nejlepší návrh z hledání, který se s ním kryje, nebo nejbližší hrany.

        Strana, u které žádná hrana není, zůstane. Obdélník, který má každou stranu až o 9 % vedle, sedne přesně v 87 % případů.
        """
        np, e = self.e.np, self.e
        q = self._into(quad)
        reach = int(np.clip(.05 * min(abs(q[2] - q[0]).min(), abs(q[3] - q[1]).min()), 6, 26))
        hope = [p for p in self.pieces if not p.page]
        for far in (reach, 2 * reach):
            near, _ = e.fit(q, far, .5)
            hope.append(Piece(e, *e.fit(near, 4, .5)))
        rate = [(self._same(q, p), p) for p in hope]
        top = max(r for r, _ in rate)
        return self._shot(max((t for t in rate if t[0] >= top - .15), key=lambda t: t[0] + 2 * t[1].worth)[1])

    def _same(self, q, p):
        """Nakolik se čtyřúhelník kryje s návrhem: průnik děleno sjednocením."""
        cv2, a, b = self.e.cv2, q.astype(self.e.np.float32), p.q.astype(self.e.np.float32)
        both, mine = cv2.intersectConvexConvex(a, b)[0], abs(cv2.contourArea(a))
        return both / max(mine + p.area - both, 1.0)

    def step(self, quad, out):
        """Rámeček o hranu dál ven (`out`) nebo dovnitř, třeba s bílým okrajem papíru a bez něj. None, když tam žádný další není."""
        cv2, np, q = self.e.cv2, self.e.np, self._into(quad)
        mine = abs(float(cv2.contourArea(q.astype(np.float32))))
        hope = []
        for p in self.pieces:
            more = p.area / mine if out else mine / max(p.area, 1.0)
            both = self._same(q, p) if 1.05 < more < 1.7 and p.edge > .8 else 0.0
            if both > .97 / more:                                # leží celý v sobě, takže se liší jen o posunuté strany
                hope.append((more, p))
        if not hope:
            return None
        near = min(m for m, _ in hope)                           # z návrhů skoro stejně velkých ten nejlepší
        return self._shot(max((t for t in hope if t[0] < 1.03 * near), key=lambda t: t[1].worth)[1])
