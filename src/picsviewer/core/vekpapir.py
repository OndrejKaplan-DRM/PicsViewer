"""Co na obrázku ke kresbě nepatří (pomocník `vektorizace`): okolí listu a předtištěné linky nebo čtverečky papíru.

Okolí (`outside`): list je největší klidná plocha obrázku. Co na něj navazuje ostrou rovnou hranou a zabírá celou stranu
obrázku, je stůl, jiný papír nebo okraj skeneru.
Linky (`ruling`): řada nejméně šesti stejně vzdálených čar přes celý list. Sledují se po pruzích, takže nevadí perspektiva
ani prohnutý papír. Ze stopy inkoustu se odečte jejich vlastní světlost: kresba, která přes ně vede, zůstane celá.
"""
import math

SIDE = 480                        # okolí listu se hledá v malém obrázku
RULED = 1400                      # linky potřebují víc
STRIPS = 22
SLOPES = 25                       # zkoušené sklony v pruhu, −6 až 6 %


# ---------- okolí listu ----------
def outside(cv2, np, pil, shape):
    """Maska míst mimo list (uint8, rozměr `shape`), nebo None, když je list přes celý obrázek."""
    k = min(1.0, SIDE / max(pil.size))
    size = (max(1, round(pil.width * k)), max(1, round(pil.height * k)))
    if min(size) < 60:
        return None
    small = cv2.resize(np.asarray(pil.convert('RGB')), size, interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small, cv2.COLOR_RGB2LAB)
    light = cv2.morphologyEx(lab[..., 0], cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))          # bez čar a písma
    step = np.zeros(light.shape, np.float32)
    for c in (light, cv2.medianBlur(lab[..., 1], 9), cv2.medianBlur(lab[..., 2], 9)):
        c = cv2.GaussianBlur(c, (0, 0), 1).astype(np.float32)
        step = np.maximum(step, cv2.magnitude(cv2.Sobel(c, cv2.CV_32F, 1, 0) / 8, cv2.Sobel(c, cv2.CV_32F, 0, 1) / 8))
    n, parts, st, _ = cv2.connectedComponentsWithStats((step < 4).astype(np.uint8), connectivity=4)
    if n < 3:
        return None
    main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    if st[main, cv2.CC_STAT_AREA] < .3 * light.size:
        return None
    rest = cv2.connectedComponents((parts != main).astype(np.uint8), connectivity=8)[1]
    out = np.zeros(light.shape, bool)
    for turn in (0, 1, 2, 3, 0, 1, 2, 3):                         # každá strana obrázku jako horní; podruhé už bez nalezeného
        r, done = np.rot90(rest, turn), np.rot90(out, turn)
        for i in np.unique(r[0][~done[0]]):
            here = (r[0] == i) | done[0]
            if i and here.mean() > .9 and _straight_edge(np, r == i, done[0]):
                out |= rest == i
    if not out.any():
        return None
    edge = max(3, round(.012 * max(size)))                        # i stín podél hrany
    out = cv2.dilate(out.astype(np.uint8), np.ones((edge, edge), np.uint8))
    return cv2.resize(out, shape[::-1], interpolation=cv2.INTER_NEAREST)


def _straight_edge(np, m, done):
    """Končí plocha připojená k horní straně rovnou hranou? (Barevná plocha mapy rovnou hranu přes celou šířku nemá.)"""
    m = m[:, ~done]                                               # sloupce, které už mimo list jsou, nerozhodují
    h, w = m.shape
    if w < 20:
        return False
    depth = np.where(m.all(axis=0), h, np.argmin(m, axis=0)).astype(np.float64)
    x = np.arange(w)
    good = depth < .8 * h
    for _ in range(6):
        if good.sum() < .4 * w:
            return False
        p = np.polyfit(x[good], depth[good], 1)
        off = np.abs(depth - np.polyval(p, x))
        good = off <= max(1.5, 2 * float(np.median(off[good])))
    return bool((off <= max(2.0, .012 * w)).mean() > .55)


# ---------- linky papíru ----------
def ruling(cv2, np, dark, top, skip=None):
    """Předtištěné linky vodorovné i svislé. `dark` = stopa inkoustu 0–1, `top` = jak tmavá je kresba, `skip` = mimo list.
    Vrací ([(body N×2, tloušťka)], stopa bez linek)."""
    found = []
    for flip in (False, True):
        d, no = (dark.T, None if skip is None else skip.T) if flip else (dark, skip)
        rows = _family(cv2, np, d)
        got, d = _lift(cv2, np, d, rows, top, no) if rows else ([], d)
        lines = [(_visible(cv2, np, yc, d.shape[0], no), w) for yc, w in got]
        if got:
            found += [(p[:, ::-1] if flip else p, w) for p, w in lines if p is not None]
            dark = np.ascontiguousarray(d.T) if flip else d
    return found, dark


def _cut(cv2, np, part, slopes):
    """Řez pruhem napříč linkám: (průběh, sklon v každém místě). Medián podél linek, takže svislé čáry a písmo nevadí;
    sklon se vybírá v každé výšce zvlášť, protože na fotce se linky sbíhají."""
    h, w = part.shape
    cols = np.arange(1, w, 3)
    y = np.arange(h)[:, None]
    got = np.stack([np.median(part[np.clip(y + np.round(m * (cols - w / 2)).astype(int)[None], 0, h - 1), cols[None]], axis=1)
                    for m in slopes]).astype(np.float32)
    edge = np.diff(got, axis=1, append=got[:, -1:]) ** 2
    best = np.argmax(cv2.blur(edge, (h // 5 | 1, 1), borderType=cv2.BORDER_REFLECT), axis=0)
    p = got[best, np.arange(h)]
    return p - cv2.blur(p[None], (41, 1), borderType=cv2.BORDER_REFLECT)[0], slopes[best]


def _family(cv2, np, dark):
    """Řada linek jako [(x, y v pruzích, zásahy)] v bodech `dark`, nebo None."""
    k = min(1.0, RULED / max(dark.shape))
    small = cv2.resize(dark, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else dark
    h, w = small.shape
    wide = w // STRIPS
    if wide < 12 or h < 80:
        return None
    slopes, clip, rows = np.linspace(-.09, .09, SLOPES), .35, None
    for _ in range(2):                                            # podruhé kresba nesmí být silnější než linky
        s = np.minimum(small, clip)
        cuts, tilt = zip(*(_cut(cv2, np, s[:, i * wide:(i + 1) * wide], slopes) for i in range(STRIPS)))
        beat = [_period(np, p) for p in cuts]
        strong = [b[0] for b in beat if b[1] > .25]
        if len(strong) < .4 * STRIPS:
            return None
        period = float(np.median(strong))
        ok = [b[1] > .25 and abs(b[0] / period - 1) < .25 for b in beat]
        if sum(ok) < .4 * STRIPS:
            return None
        first = max(range(STRIPS), key=lambda i: beat[i][1] if ok[i] else -1)
        floor = [max(.012, 2.5 * float(np.median(np.abs(p - np.median(p))))) for p in cuts]
        rows = _smooth(np, _follow(np, cuts, tilt, floor, first, period, wide), cuts, floor, period)
        keep = [(ys, hit) for ys, hit in rows if hit.mean() >= .4]
        if len(keep) < 6:
            return None
        clip = min(clip, 1.3 * float(np.median([cuts[i][int(ys[i])] for ys, hit in keep for i in np.flatnonzero(hit)])) + .02)
    mid = np.array([np.median(ys) for ys, _ in keep])
    if np.ptp(mid) < .4 * h or np.mean([hit.mean() for _, hit in keep]) < .5:
        return None
    x = (np.arange(STRIPS) + .5) * wide / k
    return [(x, (ys + .5) / k, hit) for ys, hit in keep]


def _period(np, p):
    """(rozteč, síla 0–1) opakování v řezu; nejkratší výrazná, ne její násobek."""
    q = p - p.mean()
    n = len(q)
    f = np.fft.rfft(q, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n // 4]
    if ac[0] <= 1e-9:
        return 0.0, 0.0
    ac = ac / ac[0] * n / (n - np.arange(len(ac)))
    peaks = [i for i in range(6, len(ac) - 1) if ac[i] >= ac[i - 1] and ac[i] > ac[i + 1]]
    if not peaks:
        return 0.0, 0.0
    top = max(ac[i] for i in peaks)
    i = next(i for i in peaks if ac[i] >= .75 * top)
    a, b, c = ac[i - 1], ac[i], ac[i + 1]
    return i + (.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0.0), float(top)


def _peak(np, p, at, reach, floor):
    """Vrchol řezu poblíž místa `at` (čím blíž, tím líp): (poloha, zásah)."""
    lo, hi = max(1, int(at - reach)), min(len(p) - 2, int(at + reach) + 1)
    if hi <= lo:
        return at, False
    q = p[lo:hi + 1]
    i = lo + int(np.argmax(q * (1 - .5 * np.minimum(((np.arange(lo, hi + 1) - at) / max(reach, 1)) ** 2, 1))))
    while p[i + 1] > p[i] and i < hi:                             # na vrchol, ne na jeho úbočí
        i += 1
    while p[i - 1] > p[i] and i > lo:
        i -= 1
    if p[i] < floor or p[i - 1] > p[i] or p[i + 1] > p[i]:
        return at, False
    a, b, c = p[i - 1], p[i], p[i + 1]
    d = a - 2 * b + c
    return i + (float(.5 * (a - c) / d) if d else 0.0), True


def _follow(np, cuts, tilt, floor, first, period, wide):
    """Od nejčistšího pruhu do stran: každá linka se hledá tam, kam ukazuje její sklon. Vrací {(pořadí, pruh): y} zásahů."""
    p, n = cuts[first], len(cuts[first])
    phase = max(np.arange(0, period, .5), key=lambda a: float(p[np.arange(a, n - 1, period).astype(int)].sum()))
    start = phase + period * int((n - phase) / period / 2)        # od středu nahoru a dolů, rozteč se smí zvolna měnit
    col, hits = {}, {}

    def look(i, j, y, step):
        col[j], hit = _peak(np, cuts[i], y, .3 * step, floor[i])
        if hit:
            hits[j, i] = col[j]
        return hit
    for way in (1, -1):
        j, y, step, last = (0, start, period, None) if way == 1 else (-1, start - period, period, start)
        while 0 <= y < n:
            if look(first, j, y, step) and last is not None:
                step = min(max(.7 * step + .3 * abs(col[j] - last), .92 * step, .6 * period), 1.08 * step, 1.6 * period)
            last, y, j = col[j], col[j] + way * step, j + way
    home = dict(col)
    for way in (1, -1):
        col, i = dict(home), first + way
        while 0 <= i < len(cuts) and len(col) > 1:
            before, order = dict(col), sorted(col)
            col = {}
            for a, j in enumerate(order):
                y = before[j]
                at = min(max(int(y), 0), n - 1)
                to = y + way * wide * (tilt[i][at] + tilt[i - way][at]) / 2
                b = order[a + 1] if a + 1 < len(order) else order[a - 1]
                if -period < to < n + period:
                    look(i, j, to, abs(before[b] - y) / max(abs(b - j), 1))
            i += way
    return hits


def _smooth(np, hits, cuts, floor, period):
    """Všechny linky naráz proloží hladkou plochou y(pořadí, pruh): linka, kterou zlákal drát kresby, se vrátí na místo.
    Pak se každá dotáhne na svůj vrchol a zkusí se i linky, které sledování u kraje ztratilo. Vrací [(y, zásahy)]."""
    if len(hits) < 30:
        return []
    ji = np.array(list(hits), np.float64)
    y = np.array(list(hits.values()))
    mid, span = ji.mean(axis=0), np.maximum(np.ptp(ji, axis=0), 1)

    def basis(j, i):
        a, b = (j - mid[0]) / span[0], (i - mid[1]) / span[1]
        return np.stack([np.ones_like(a), a, b, a * b, a * a, b * b, a * a * b, a * b * b, b ** 3], axis=-1)
    m, good = basis(*ji.T), np.ones(len(y), bool)
    for _ in range(12):
        c = np.linalg.lstsq(m[good], y[good], rcond=None)[0]
        off = np.abs(y - m @ c)
        now = off <= max(1.5, 2.5 * float(np.median(off[good])))
        if now.sum() < 20 or (now == good).all():
            break
        good = now
    n, i, out = len(cuts[0]), np.arange(len(cuts), dtype=np.float64), []
    for j in range(int(ji[:, 0].min()) - 2, int(ji[:, 0].max()) + 3):
        line = basis(np.full(len(i), float(j)), i) @ c
        if line.max() < 0 or line.min() > n - 1:
            continue
        got = [_peak(np, p, at, max(2.5, .12 * period), f) for p, at, f in zip(cuts, line, floor)]
        out.append((np.array([q[0] for q in got]), np.array([q[1] for q in got])))
    return out


def _lift(cv2, np, dark, rows, top, skip=None):
    """Odečte od stopy světlost linek. Řádky písma nejsou tenké a souvislé, linky tabulky nesahají ke kraji listu: ty zůstanou.
    Vrací ([(y v každém sloupci, tloušťka)], stopa bez linek)."""
    h, w = dark.shape
    x = np.arange(w)
    gap = float(np.median(np.diff(np.sort([np.median(y) for _, y, _ in rows]))))
    reach = int(min(max(3, .12 * gap), 14))
    o = np.arange(-reach, reach + 1)[:, None]
    lines, bands = [], []
    for xs, ys, _ in rows:
        yc = np.interp(x, xs, ys) + (np.minimum(x - xs[0], 0) + np.maximum(x - xs[-1], 0)) * (ys[-1] - ys[0]) / (xs[-1] - xs[0])
        if yc.max() >= 0 and yc.min() < h:
            gy = (yc[None] + o - .5).astype(np.float32)
            gx = np.repeat(x[None].astype(np.float32), len(o), axis=0)
            lines.append(yc)
            bands.append(cv2.remap(dark, gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT))
    usual = np.median(np.stack([np.median(b, axis=1) for b in bands]), axis=0)[:, None]        # příčný profil běžné linky
    level = float(usual.max())
    dense = np.mean([np.mean(b[reach - 1:reach + 2].max(axis=0) > .4 * level) for b in bands])
    if level < .015 or max(usual[0], usual[-1]) > .22 * level or dense < .7:
        return [], dark
    hits = np.mean([hit for *_, hit in rows], axis=0)             # po pruzích, jen kde je list
    if skip is not None:
        hits = hits[[c.mean() < .5 for c in np.array_split(skip.mean(axis=0), len(hits))]]
    ends = [hits[:2].max(), hits[-2:].max()] if len(hits) > 6 else [0, 0]
    if max(ends) < .5 or level > .6 * top and min(ends) < .5:
        return [], dark
    out = dark.copy()
    cells = np.array_split(x, 40 if w > 200 else 1)               # světlost linky se podél ní mění (stín, slabý tisk)
    for yc, band in zip(lines, bands):
        own = np.stack([np.median(band[:, c], axis=1) for c in cells], axis=1).astype(np.float32)
        own = np.minimum(cv2.blur(own, (5, 1)), 1.6 * usual + .02)
        prof = cv2.resize(own.astype(np.float32), (w, len(o)), interpolation=cv2.INTER_LINEAR)
        y = np.floor(yc).astype(int)[None] + o
        at = y + .5 - yc + reach                                  # kde v profilu leží střed bodu
        i = np.clip(np.floor(at).astype(int), 0, len(o) - 2)
        f = np.clip(at - i, 0, 1)
        a = 1.15 * (np.take_along_axis(prof, i, 0) * (1 - f) + np.take_along_axis(prof, i + 1, 0) * f) + .01
        ok = (y >= 0) & (y < h)
        spot = y[ok], np.broadcast_to(x, y.shape)[ok]
        out[spot] = np.maximum(1 - (1 - out[spot]) / np.maximum(1 - a[ok], .05), 0)
    wide = float(max(1.0, usual.sum() / max(level, 1e-6)))
    return [(yc, wide) for yc in lines], out


def _visible(cv2, np, yc, h, skip):
    """Linka jako lomená čára, jen kde vede po listu; rovná má dva body."""
    x = np.unique(np.linspace(0, len(yc) - 1, 120).astype(int))
    y = np.clip(yc[x], 0, h - 1).astype(int)
    on = (yc[x] >= 0) & (yc[x] < h) & (True if skip is None else skip[y, x] == 0)
    runs = [r for r in np.split(np.arange(len(x)), np.flatnonzero(np.diff(on.astype(int))) + 1) if on[r[0]] and len(r) > 5]
    if not runs:
        return None
    r = max(runs, key=len)
    p = np.column_stack([x[r] + .5, yc[x[r]]]).astype(np.float32)
    return cv2.approxPolyDP(p[:, None], .7, False)[:, 0].astype(np.float64)


# ---------- sklon a zvlnění ----------
def skew(cv2, np, g, skip=None, paper=()):
    """Převažující sklon vůči vodorovné a svislé, −15…15°: podle linek papíru, jinak podle dlouhých hran kresby."""
    tilt = [math.degrees(math.atan2(*(p[-1] - p[0])[::-1])) for p, _ in paper]
    if tilt:
        return float(np.median([(a + 45) % 90 - 45 for a in tilt]))
    seg = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD).detect(g)[0]
    if seg is None:
        return 0.0
    s = np.asarray(seg).reshape(-1, 4)
    if skip is not None:
        mid = ((s[:, :2] + s[:, 2:]) / 2).astype(int)
        s = s[skip[np.clip(mid[:, 1], 0, g.shape[0] - 1), np.clip(mid[:, 0], 0, g.shape[1] - 1)] == 0]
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


def wave(np, parts, tol, side):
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
