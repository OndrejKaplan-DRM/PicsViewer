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


def _merge(boxes, gap):
    """Slova na jednom řádku spojí do jednoho textu (mezera do `gap` násobku výšky)."""
    boxes = sorted(boxes)
    done = False
    while not done:
        done = True
        for i, p in enumerate(boxes):
            for j in range(i + 1, len(boxes)):
                q = boxes[j]
                hh = max(p[3] - p[1], q[3] - q[1])
                over = min(p[3], q[3]) - max(p[1], q[1])
                if over > .5 * min(p[3] - p[1], q[3] - q[1]) and q[0] - p[2] < gap * hh and p[0] - q[2] < gap * hh:
                    boxes[i] = [min(p[0], q[0]), min(p[1], q[1]), max(p[2], q[2]), max(p[3], q[3])]
                    del boxes[j]
                    done = False
                    break
            if not done:
                break
    return boxes


def _word(np, lab, st, i):
    """Slovo slité rozmazáním v jeden kus: střední řádky protnou mnohem víc tahů než obrys nebo čára."""
    x, y, w, h = st[i, :4]
    rows = lab[y + h // 4:y + max(h * 3 // 4, h // 4 + 1), x:x + w] == i
    runs = (np.diff(rows.astype(np.int8), axis=1, prepend=0) == 1).sum(axis=1).mean()
    return runs >= max(3.0, 1.1 * w / h)


def texts(cv2, np, mask, stroke):
    """Oblasti písma: řádky z podobně vysokých kusů. Vrátí [(x, y, š, v)] a masku toho, co je písmo."""
    n, lab, st, mid, long_, thick = shapes(cv2, np, mask)
    x, y, w, h, area = st.T
    d = max(mask.shape)
    big = np.maximum(w, h)
    small = big <= d * .03
    small[0] = False
    dash = (long_ > 3.2 * thick) & (thick <= 2.4 * stroke + 1)
    cand = np.flatnonzero(small & (big >= max(5, 1.6 * stroke)) & ~dash)
    out = np.zeros(n, np.uint8)
    wide = np.flatnonzero((h >= 7) & (h <= d * .035) & (w > d * .03) & (w <= d * .3) & (w >= 1.5 * h))
    words = [int(i) for i in wide if i and _word(np, lab, st, i)]
    out[words] = 1
    boxes = [[x[i], y[i], x[i] + w[i], y[i] + h[i]] for i in words]
    order = cand[np.argsort(x[cand])].tolist()
    up = {i: i for i in order}

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    reach = d * .04
    for p, i in enumerate(order):
        for j in order[p + 1:]:
            size = max(h[i], h[j])
            if x[j] - x[i] - w[i] > 1.1 * size:
                if x[j] - x[i] > reach * 2:
                    break
                continue
            if abs(mid[i, 1] - mid[j, 1]) < .55 * size and min(h[i], h[j]) > .3 * size:
                up[root(j)] = root(i)
    rows = {}
    for i in order:
        rows.setdefault(root(i), []).append(i)
    heights = [max(h[i] for i in r) for r in rows.values() if len(r) >= 3]
    usual = float(np.median(heights)) if heights else 0.0
    for r in rows.values():
        hh = max(h[i] for i in r)
        solid = max(area[i] / (w[i] * h[i]) for i in r)
        fits = not usual or .5 * usual < hh < 1.8 * usual
        if len(r) >= 3 or len(r) == 2 and fits and solid < .92 or len(r) == 1 and usual and fits and solid < .7:
            boxes.append([min(x[i] for i in r), min(y[i] for i in r), max(x[i] + w[i] for i in r), max(y[i] + h[i] for i in r)])
            out[r] = 1
    boxes = _merge(boxes, 1.6)
    for i in np.flatnonzero(small & (out == 0)):              # tečky, háčky, spojovníky a tenká písmena (1, l) u řádku
        for b in boxes:
            hh = b[3] - b[1]
            over = min(b[3], y[i] + h[i]) - max(b[1], y[i])
            tall = .5 * hh < h[i] < 1.15 * hh and w[i] < .8 * hh and over > .8 * h[i]
            mx, my = (1.25 * hh if tall else .35 * hh), .35 * hh
            if b[0] - mx <= mid[i, 0] <= b[2] + mx and b[1] - my <= mid[i, 1] <= b[3] + my and h[i] <= 1.15 * hh:
                out[i] = 1
                b[:] = [min(b[0], x[i]), min(b[1], y[i]), max(b[2], x[i] + w[i]), max(b[3], y[i] + h[i])]
                break
    return [(int(b[0]), int(b[1]), int(b[2] - b[0]), int(b[3] - b[1])) for b in _merge(boxes, 1.6)], out[lab]


def slope(np, boxes, glyphs, lines):
    """Sklon listu ve stupních. Hranice parcel ani zmačkané zdi vodorovné být nemusí, dlouhé řádky písma ano: když se
    mezi sebou shodnou a čáry (`lines`) míří jinam, platí písmo. Jinak platí čáry, jejich směr je změřený přesněji."""
    rows = []
    for box, polys in zip(boxes, glyphs):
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


def outlines(cv2, np, dark, letters, box, up=3):
    """Obrysy písmen v oblasti: [[(x, y), …], …] od levého horního rohu. Vyplňují se lichým pravidlem (díry v „o“ zůstanou).
    Písmo je tak ostré při každém zvětšení, i dokud ho nikdo nepřepsal."""
    x, y, w, h = box
    m = 2
    x0, y0, x1, y1 = max(0, x - m), max(0, y - m), x + w + m, y + h + m
    near = cv2.dilate(letters[y0:y1, x0:x1], np.ones((3, 3), np.uint8))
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
