"""Oddělení písma od kresby (pomocník `vektorizace`): kusy velikosti písmen složené do řádků, slova slitá rozmazáním.

`shapes` měří souvislé kusy masky, `texts` vrátí oblasti písma a masku toho, co je písmo a na čáry se převádět nemá,
`slope` určí sklon listu podle dlouhých řádků.
"""


def shapes(cv2, np, mask):
    """Souvislé kusy: štítky, rámečky, plocha a délka s tloušťkou podle momentů (platí i pro šikmé čárky)."""
    n, lab, st, mid = cv2.connectedComponentsWithStats(mask, connectivity=8)
    ys, xs = np.nonzero(mask)
    li = lab[ys, xs]
    a = np.maximum(st[:, 4], 1).astype(np.float64)
    dx, dy = xs - mid[li, 0], ys - mid[li, 1]
    xx, yy = (np.bincount(li, v, n) / a + 1 / 12 for v in (dx * dx, dy * dy))
    xy = np.bincount(li, dx * dy, n) / a
    root = np.sqrt(((xx - yy) / 2) ** 2 + xy ** 2)
    long_, thick = np.sqrt(12 * ((xx + yy) / 2 + root)), np.sqrt(12 * np.maximum((xx + yy) / 2 - root, 1 / 12))
    return n, lab, st.astype(int), mid, long_, thick


class _Rows:
    """Skládání kusů do řádků ve směru čtení: vodorovně, nebo zdola nahoru (`up`). u = po řádku, v = napříč.

    Řádek je [u0, v0, u1, v1, písmena, drobnosti]. Na nakloněném nebo zvlněném listu má dlouhý řádek rámeček mnohem vyšší
    než písmo a zasahoval by do sousedních; sousedství se proto posuzuje jen podle písmen, která jsou blízko (`near`).
    Drobnosti (tečky, háčky, spojovníky) k řádku patří, ale dál ho neprodlužují: po zrnu tmavé fotky by se rozlezl přes list."""

    def __init__(self, np, st, dash, straight, up=False):
        x, y, w, h = (st[:, k].astype(np.float64) for k in range(4))
        self.np, self.dash, self.straight = np, dash, straight
        self.w, self.h = (h, w) if up else (w, h)
        self.u0, self.v0 = (-y - h, x) if up else (x, y)
        self.u1, self.v1 = self.u0 + self.w, self.v0 + self.h
        self.v = (self.v0 + self.v1) / 2

    def row(self, ids, marks=()):
        ids = list(ids)
        box = self.u0[ids].min(), self.v0[ids].min(), self.u1[ids].max(), self.v1[ids].max()
        return [*map(float, box), ids, list(marks)]

    def near(self, r, u0, u1):
        """Část řádku u úseku u0–u1 a kousek (čtyři výšky písma) kolem."""
        ids = self.np.array(r[4])
        m = 4 * self.h[ids].max()
        hit = ids[(self.u1[ids] > u0 - m) & (self.u0[ids] < u1 + m)]
        return self.row(hit.tolist()) if len(hit) else None

    def chains(self, ids, reach):
        """Řetízky sousedních podobně vysokých kusů: [[číslo kusu, …], …]."""
        order = ids[self.np.argsort(self.u0[ids])].tolist()
        up = {i: i for i in order}

        def root(i):
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i
        u0, u1, v, h = self.u0.tolist(), self.u1.tolist(), self.v.tolist(), self.h.tolist()
        for p, i in enumerate(order):
            for j in order[p + 1:]:
                size = max(h[i], h[j])
                if u0[j] - u1[i] > 1.1 * size:
                    if u0[j] - u0[i] > reach:
                        break
                    continue
                if abs(v[i] - v[j]) < .55 * size and min(h[i], h[j]) > .3 * size:
                    up[root(j)] = root(i)
        rows = {}
        for i in order:
            rows.setdefault(root(i), []).append(i)
        return list(rows.values())

    def upright(self, ids):
        """Řetízek bez čárek, které nejsou stojatá číslice 1 stejně vysoká jako ostatní. Samé čárky (šrafy) písmo nejsou."""
        body = [i for i in ids if not self.dash[i]]
        size = self.h[body].max() if len(body) > 1 else 0
        return [i for i in ids if size and (not self.dash[i] or (.75 * size < self.h[i] < 1.2 * size and self.h[i] > 2 * self.w[i]))]

    def _gap(self, p, q):
        """(mezera mezi řádky, výška písma), když leží na jedné přímce, jinak None."""
        if min(p[3], q[3]) <= max(p[1], q[1]):
            return None
        a, b = self.near(p, q[0], q[2]), self.near(q, p[0], p[2])
        if a is None or b is None:                               # daleko od sebe: porovnají se konce, které jsou k sobě blíž
            left, right = (p, q) if p[0] < q[0] else (q, p)
            a, b = self.near(left, left[2], left[2]), self.near(right, right[0], right[0])
        ha, hb = a[3] - a[1], b[3] - b[1]
        both = max(a[3], b[3]) - min(a[1], b[1])                 # různě velké písmo na jednom řádku nebývá
        if min(a[3], b[3]) - max(a[1], b[1]) <= .5 * min(ha, hb) or max(ha, hb) > 2.4 * min(ha, hb) or both > 1.5 * max(ha, hb):
            return None
        return max(p[0], q[0]) - min(p[2], q[2]), max(ha, hb)

    def merge(self, rows, loose=(), gap=1.6):
        """Slova na jednom řádku spojí do jednoho textu (mezera do `gap` násobku výšky). Přes širší mezeru jen tehdy, když ji
        vyplní volné kusy `loose`: znaménka a závorky."""
        rows, done = sorted(rows), False
        while not done:
            done, out = True, []
            for q in rows:
                for i, p in enumerate(out):
                    if q[0] - p[2] > 6 * max(p[3] - p[1], q[3] - q[1]):
                        continue
                    g = self._gap(p, q)
                    more = None if g is None else [] if g[0] < gap * g[1] else self._bridge(p, q, *g, loose)
                    if more is not None:
                        big = [k for k in more if self.h[k] > .5 * g[1]]
                        out[i], done = self.row(p[4] + big + q[4], p[5] + q[5] + [k for k in more if k not in big]), False
                        break
                else:
                    out.append(q)
            rows = sorted(out)
        return rows

    def _bridge(self, p, q, gap, size, loose):
        if gap > 6 * size or not len(loose):
            return None
        a, b = (p, q) if p[0] < q[0] else (q, p)
        end, start = self.near(a, a[2], a[2]), self.near(b, b[0], b[0])
        lo, hi = min(end[1], start[1]) - .2 * size, max(end[3], start[3]) + .2 * size
        hit = [i for i in loose if self.u0[i] >= a[2] and self.u1[i] <= b[0] and lo <= self.v0[i] and self.v1[i] <= hi and self.w[i] < 1.3 * size]
        at, used = a[2], []
        for i in sorted(hit, key=lambda i: self.u0[i]):
            if self.u0[i] - at > 1.1 * size:
                return None
            at, used = max(at, self.u1[i]), used + [i]
        return used if b[0] - at <= 1.1 * size else None

    def grow(self, rows, loose):
        """Tečky, háčky, spojovníky, závorky a tenká písmena (1, l) přidá k řádku, u kterého leží. Vrátí, co zbylo."""
        np, loose = self.np, _sorted(self.np, loose)
        for r in rows:
            more = True
            while more and len(loose):
                hh = r[3] - r[1]
                hit = loose[(self.u1[loose] > r[0] - 1.3 * hh) & (self.u0[loose] < r[2] + 1.3 * hh) & (self.v[loose] > r[1] - .4 * hh)
                            & (self.v[loose] < r[3] + .4 * hh)].tolist()
                kinds = [self._belongs(r, i) for i in hit]
                more = [i for i, k in zip(hit, kinds) if k == 'písmeno']
                marks = [i for i, k in zip(hit, kinds) if k == 'drobnost']
                r[:] = self.row(r[4] + more, r[5] + marks)
                loose = np.setdiff1d(loose, more + marks)
        return loose.tolist()

    def _belongs(self, r, i):
        """Patří kus `i` k řádku? 'písmeno' (tenké číslice a závorky, řádek prodlouží), 'drobnost', nebo None."""
        b = self.near(r, self.u0[i], self.u1[i])
        if b is None:
            return None
        hh, h, mid = b[3] - b[1], self.h[i], (self.u0[i] + self.u1[i]) / 2
        over = min(b[3], self.v1[i]) - max(b[1], self.v0[i])
        bar = self.dash[i] and self.straight[i] and not (b[0] < self.u0[i] and self.u1[i] < b[2])
        most = 1.15 if bar else 1.45                             # závorka i lomítko mezi písmeny jsou vyšší než číslice, čárka vedle ne
        tall = .5 * hh < h < most * hh and self.w[i] < .8 * hh and over > .8 * min(h, hh)
        dot = h < .4 * hh and self.w[i] < .4 * hh and abs(self.v1[i] - b[3]) < .3 * hh       # tečka a čárka na účaří
        mx, my = (1.25 if tall else .8 if dot and mid > b[2] else .35) * hh, .35 * hh
        if not (b[0] - mx <= mid <= b[2] + mx and b[1] - my <= self.v[i] <= b[3] + my and (tall or h <= 1.15 * hh)):
            return None
        return 'písmeno' if tall else 'drobnost'

    def stems(self, rows, loose):
        """Stojatá čárka oddělená od řádku jen znaménkem je písmeno: „I“ v popisku „I = 5 A“. Vrátí, co zbylo."""
        for i in list(loose):
            if self.h[i] < 2 * self.w[i] or not self.dash[i]:
                continue
            for r in rows:
                b = self.near(r, self.u0[i], self.u1[i])
                if b is None or not .8 < self.h[i] / (b[3] - b[1]) < 1.2:
                    continue
                g = self._gap(r, self.row([i]))
                marks = self._bridge(r, self.row([i]), *g, [k for k in loose if k != i]) if g else None
                if marks:
                    r[:] = self.row(r[4] + [i], r[5] + marks)
                    loose = [k for k in loose if k != i and k not in marks]
                    break
        return loose


def _sorted(np, ids):
    return np.array(sorted(ids), int)


def _word(np, lab, st, i):
    """Slovo slité rozmazáním v jeden kus: střední řádky protnou mnohem víc tahů než obrys nebo čára."""
    x, y, w, h = st[i, :4]
    rows = lab[y + h // 4:y + max(h * 3 // 4, h // 4 + 1), x:x + w] == i
    runs = (np.diff(rows.astype(np.int8), axis=1, prepend=0) == 1).sum(axis=1).mean()
    return runs >= max(3.0, 1.1 * w / h)


def _most(np, high, d):
    """Největší písmeno v bodech: tři setiny listu, u malého schématu popsaného rukou podle běžné výšky kusů až pět setin."""
    high = high[high <= .05 * d]
    usual = float(np.median(high)) if len(high) > 5 else 0.0
    return min(max(.03 * d, 1.8 * usual), .05 * d)


def texts(cv2, np, mask, stroke):
    """Oblasti písma: řádky z podobně vysokých kusů, vodorovné a psané zdola nahoru (kóty svislých zdí).
    Vrátí [(x, y, š, v)], ke každé natočení (0 nebo -90) a masku s číslem řádku od 1 (0 = kresba)."""
    n, lab, st, _, long_, thick = shapes(cv2, np, mask)
    x, y, w, h, area = st.T
    d = max(mask.shape)
    big, solid = np.maximum(w, h), area / np.maximum(w * h, 1)
    dash = (long_ > 3.2 * thick) & (thick <= 2.4 * stroke + 1)
    most = _most(np, h[(big > 3 * stroke) & (big > d * .006) & ~dash], d)
    small = big <= most
    small[0] = False
    straight = area > .84 * long_ * thick                        # rovná čárka vyplní svůj obdélník, závorka je prohnutá
    cand, reach = np.flatnonzero(small & (big >= max(5, 1.6 * stroke)) & ~dash), d * .08
    wide = np.flatnonzero((h >= 7) & (h <= d * .035) & (w > d * .03) & (w <= d * .3) & (w >= 1.5 * h))
    words = [int(i) for i in wide if i and _word(np, lab, st, i)]
    flat, up = _Rows(np, st, dash, straight), _Rows(np, st, dash, straight, True)
    rows = flat.chains(cand, reach)
    good, short = [r for r in rows if len(r) >= 3], [r for r in rows if len(r) < 3]
    usual = float(np.median([flat.h[r].max() for r in good])) if good else 0.0

    def fits(size):
        return not usual or .5 * usual < size < 1.8 * usual
    free = [i for r in short for i in r] + np.flatnonzero(small & dash & (big >= max(5, 1.6 * stroke))).tolist()
    tall = [r for r in map(up.upright, up.chains(_sorted(np, free), reach)) if len(r) >= 3 and fits(up.h[r].max())
            and np.median(up.h[r] / up.w[r]) > 1.1 and solid[[i for i in r if not dash[i]]].max() < .92]
    used = {i for r in tall for i in r}
    for r in short:
        full = solid[r].max()
        if used.isdisjoint(r) and fits(flat.h[r].max()) and (full < .92 if len(r) == 2 else usual and full < .7):
            good.append(r)
    used |= {i for r in good for i in r} | set(words)
    loose = [i for i in np.flatnonzero(small | dash & (big <= 1.33 * most)).tolist() if i and i not in used]    # závorka je vyšší než písmena
    out, areas, turns = np.zeros(n, np.int32), [], []
    for frame, turn, groups in ((flat, 0, good + [[i] for i in words]), (up, -90, tall)):
        found = frame.merge([frame.row(r) for r in groups])
        loose = frame.grow(found, loose)
        found = frame.merge(found, loose)
        loose = frame.grow(found, sorted(set(loose) - {i for r in found for i in r[4] + r[5]}))
        loose = frame.stems(found, loose)
        for *_, letters, marks in found:
            ids = letters + marks
            x0, y0 = int(x[ids].min()), int(y[ids].min())
            areas.append((x0, y0, int((x[ids] + w[ids]).max()) - x0, int((y[ids] + h[ids]).max()) - y0))
            turns.append(turn)
            out[ids] = len(areas)
    return areas, turns, out[lab]


def slope(np, boxes, turns, glyphs, lines):
    """Sklon listu ve stupních. Hranice parcel ani zmačkané zdi vodorovné být nemusí, dlouhé řádky písma ano: když se
    mezi sebou shodnou a čáry (`lines`) míří jinam, platí písmo. Jinak platí čáry, jejich směr je změřený přesněji."""
    rows = []
    for box, turn, polys in zip(boxes, turns, glyphs):
        if turn:
            continue
        c = np.array([(np.mean([u for u, _ in p]), np.mean([v for _, v in p]), np.ptp([v for _, v in p])) for p in polys])
        if len(c) < 12:
            continue
        usual = np.median(c[:, 2])
        c = c[c[:, 2] > .5 * usual]                              # bez teček a háčků
        i, j = np.triu_indices(len(c), 1)
        far = np.abs(c[j, 0] - c[i, 0]) > .3 * box[2]
        if box[2] > 10 * usual and far.any():
            rows.append((float(np.median(((c[j, 1] - c[i, 1]) / (c[j, 0] - c[i, 0] + 1e-9))[far])), box[2]))
    if len(rows) < 2:                                            # jediný nápis může být psaný šikmo schválně
        return lines
    a, w = np.array(sorted(rows)).T
    a = np.degrees(np.arctan(a))
    mid = float(a[np.searchsorted(np.cumsum(w), w.sum() / 2)])
    same = np.abs(a - mid) < 1
    if abs(mid - lines) < .4 or same.sum() < 2 or w[same].sum() < .7 * w.sum():
        return lines
    return float((a[same] * w[same]).sum() / w[same].sum())


def outlines(cv2, np, dark, letters, no, box, up=3):
    """Obrysy písmen řádku číslo `no`: [[(x, y), …], …] od levého horního rohu. Vyplňují se lichým pravidlem (díry v „o“ zůstanou).
    Písmo je tak ostré při každém zvětšení, i dokud ho nikdo nepřepsal."""
    x, y, w, h = box
    m = 2
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), x + w + m, y + h + m
    near = cv2.dilate((letters[y0:y1, x0:x1] == no).astype(np.uint8), np.ones((3, 3), np.uint8))
    if not near.any():
        return []
    g = cv2.copyMakeBorder(dark[y0:y1, x0:x1] * near, 1, 1, 1, 1, cv2.BORDER_CONSTANT)
    g = cv2.resize(g, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
    found, _ = cv2.findContours((g > .45).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in found:
        if len(c) < 3 * up:
            continue
        c = cv2.approxPolyDP(c, .3 * up, True)[:, 0]
        if len(c) > 2:
            out.append([((px + .5) / up - 1 + x0 - x, (py + .5) / up - 1 + y0 - y) for px, py in c.tolist()])
    return out
