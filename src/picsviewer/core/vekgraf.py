"""Osy čar z masky inkoustu: ztenčení, rozpad na úseky mezi uzly, úseky na úsečky a oblouky (pomocník `vektorizace`).

Úsek = pořadí bodů osy od konce ke konci. Rozdělí se tam, kde se nejvíc odchyluje od tětivy, dokud každá část nesedí na
úsečku nebo na kružnici; sousední části, které sedí společně, se zase spojí. Vychází z toho seznam:
    ('usecka', body) nebo ('oblouk', cx, cy, r, body)
"""
import math


def _luts(np):
    one, two, stair = (np.zeros(256, np.uint8) for _ in range(3))
    for c in range(256):
        n, ne, e, se, s, sw, w, nw = (c >> i & 1 for i in range(8))
        ring = [n, ne, e, se, s, sw, w, nw]
        count = sum(ring)
        turns = sum(ring[i] == 0 and ring[(i + 1) % 8] == 1 for i in range(8))
        if 2 <= count <= 6 and turns == 1:
            one[c] = not (n and e and s) and not (e and s and w)
            two[c] = not (n and e and w) and not (n and s and w)
        stair[c] = bool(n and e and not (sw or s or w) or e and s and not (nw or n or w)
                        or s and w and not (ne or n or e) or w and n and not (se or s or e))
    return one, two, stair


def _codes(cv2, np, m):
    k = np.array([[128, 1, 2], [64, 0, 4], [32, 16, 8]], np.float32)
    return cv2.filter2D(m, cv2.CV_16S, k, borderType=cv2.BORDER_CONSTANT).astype(np.uint8)


def thin(cv2, np, mask):
    """Osa tahů tlustá jeden bod (Zhang–Suen, sousedé přes tabulku)."""
    one, two, stair = _luts(np)
    m = mask.copy()
    m[0], m[-1], m[:, 0], m[:, -1] = 0, 0, 0, 0
    while True:
        gone = 0
        for lut in (one, two):
            rem = lut[_codes(cv2, np, m)] & m
            gone += int(rem.sum())
            m ^= rem
        if not gone:
            break
    yy, xx = np.indices((2, 2))                      # schody: ve čtyřech prokládaných krocích, aby se osa nepřetrhla
    for oy, ox in zip(yy.ravel(), xx.ravel()):
        rem = stair[_codes(cv2, np, m)] & m
        part = np.zeros_like(m)
        part[oy::2, ox::2] = rem[oy::2, ox::2]
        m ^= part
    return m


def chains(cv2, np, sk):
    """Úseky osy: [(body N×2 jako x, y; uzel na začátku; uzel na konci; uzavřený)]. Uzel = střed křížení, nebo None."""
    code = _codes(cv2, np, sk)
    ring = np.array([[c >> i & 1 for i in range(8)] for c in range(256)], np.uint8)
    turns = np.array([sum(r[i] == 0 and r[(i + 1) % 8] == 1 for i in range(8)) for r in ring], np.uint8)
    node = ((turns[code] >= 3) & (sk > 0)).astype(np.uint8)
    n_node, _, _, centers = cv2.connectedComponentsWithStats(cv2.dilate(node, np.ones((3, 3), np.uint8)), connectivity=8)
    body = sk & ~cv2.dilate(node, np.ones((3, 3), np.uint8)) & 1
    n, lab = cv2.connectedComponents(body, connectivity=8)
    ys, xs = np.nonzero(body)
    if len(xs) == 0:
        return []
    order = np.argsort(lab[ys, xs], kind='stable')
    ys, xs = ys[order], xs[order]
    cuts = np.flatnonzero(np.diff(lab[ys, xs])) + 1
    out = []
    walks = (w for px, py in zip(np.split(xs, cuts), np.split(ys, cuts)) for w in _walks(list(zip(px.tolist(), py.tolist()))))
    for pts in walks:
        closed = len(pts) > 8 and max(abs(pts[0][0] - pts[-1][0]), abs(pts[0][1] - pts[-1][1])) <= 1
        ends = []
        for p in (pts[0], pts[-1]):
            near = None
            if n_node > 1 and not closed:
                d = np.hypot(centers[1:, 0] - p[0], centers[1:, 1] - p[1])
                i = int(np.argmin(d))
                near = tuple(centers[1 + i]) if d[i] <= 4.5 else None
            ends.append(near)
        out.append((np.array(pts, np.float64), ends[0], ends[1], closed))
    return out


_STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _walks(pixels):
    """Seřadí body úseku od konce ke konci (uzavřený od libovolného místa). Když se kus větví, i když uzel nemá, vydá
    další cestu z toho, co zbylo; zbytky do dvou bodů zahodí."""
    left = set(pixels)

    def around(p):
        return [q for q in ((p[0] + dx, p[1] + dy) for dx, dy in _STEPS) if q in left]
    first = True
    while left:
        todo = [p for p in pixels if p in left]
        p = next((q for q in todo if len(around(q)) == 1), todo[0])
        out = [p]
        left.discard(p)
        while nxt := around(p):
            p = nxt[0]
            out.append(p)
            left.discard(p)
        if first or len(out) > 2:
            yield out
        first = False


# ---------- proložení ----------
def fit_line(np, p):
    """Přímka nejmenších čtverců: (střed, směr, největší odchylka)."""
    c = p.mean(axis=0)
    _, _, vt = np.linalg.svd(p - c, full_matrices=False)
    d = vt[0]
    off = np.abs((p - c) @ np.array([-d[1], d[0]]))
    return c, d, float(off.max())


def fit_circle(np, p):
    """Kružnice nejmenších čtverců: (cx, cy, r, největší odchylka)."""
    c = p.mean(axis=0)
    q = p - c
    a = np.column_stack([q * 2, np.ones(len(q))])
    sol, *_ = np.linalg.lstsq(a, (q ** 2).sum(axis=1), rcond=None)
    r = math.sqrt(max(sol[2] + sol[0] ** 2 + sol[1] ** 2, 0))
    dev = np.abs(np.hypot(q[:, 0] - sol[0], q[:, 1] - sol[1]) - r)
    return float(sol[0] + c[0]), float(sol[1] + c[1]), float(r), float(dev.max())


def sweep(np, p, cx, cy):
    """Úhel, který oblouk opíše (stupně)."""
    a = np.unwrap(np.arctan2(p[:, 1] - cy, p[:, 0] - cx))
    return math.degrees(abs(a[-1] - a[0]))


def _as_arc(np, p, tol):
    if len(p) < 10:
        return None
    cx, cy, r, dev = fit_circle(np, p)
    if dev > tol or not 3 <= r <= 20000:
        return None
    s = sweep(np, p, cx, cy)
    sag = r * (1 - math.cos(math.radians(min(s, 180) / 2)))
    return ('oblouk', cx, cy, r, p) if sag > 2.2 * tol and s > 12 else None


def _straight(np, p, tol, wave):
    """Je úsek rovný? Zvlněný papír smí dlouhou čáru prohnout až o `wave`, ale jen povlovně: krátký kus uvnitř musí být
    rovný sám o sobě, jinak je to zub, roh nebo vlnka značky, a ne papír."""
    if len(p) < 2:
        return True
    dev = fit_line(np, p)[2]
    if dev <= tol:
        return True
    if dev > min(wave, .03 * math.hypot(*(p[-1] - p[0]))):
        return False
    n = int(24 + 8 * tol)
    return all(fit_line(np, p[i:i + n])[2] <= tol for i in range(0, max(1, len(p) - n // 2), n // 2))


def _one(np, p, tol, wave=0.0):
    return ('usecka', p) if _straight(np, p, tol, wave) else _as_arc(np, p, tol)


def primitives(np, p, tol, closed=False, stroke=1.0, wave=0.0):
    """Úsek bodů → seznam ('usecka', body) a ('oblouk', cx, cy, r, body). `wave` = o kolik smí být prohnutá dlouhá čára."""
    if not closed and 14 < len(p) and math.hypot(*(p[0] - p[-1])) < 2 * stroke + 4:      # kroužek visící na jednom drátu
        q = p[2:-2]
        cx, cy, r, dev = fit_circle(np, q)
        if dev <= 1.7 * tol and r >= 3 and sweep(np, q, cx, cy) > 200:
            return [('oblouk', cx, cy, r, q)]
    if closed:
        whole = _as_arc(np, p, tol * 1.3)
        if whole:
            return [whole]
        far = int(np.argmax(np.hypot(*(p - p.mean(axis=0)).T)))      # začít v rohu, ne uprostřed strany
        p = np.vstack([p[far:], p[:far + 1]])
    parts, todo = [], [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        q = p[a:b + 1]
        if b - a < 3 or _one(np, q, tol, wave):
            parts.append((a, b))
            continue
        chord = q[-1] - q[0]
        ln = math.hypot(*chord)
        dev = np.hypot(*(q - q[0]).T) if ln < 1 else np.abs((q - q[0]) @ np.array([-chord[1], chord[0]]) / ln)
        k = a + min(max(int(np.argmax(dev)), 1), b - a - 1)
        todo += [(a, k), (k, b)]
    parts.sort()
    merged = True
    while merged and len(parts) > 1:                  # co sedí i dohromady, patří k sobě (dělení uprostřed oblouku)
        merged = False
        for i in range(len(parts) - 1):
            a, b = parts[i][0], parts[i + 1][1]
            if _one(np, p[a:b + 1], tol, wave):
                parts[i:i + 2] = [(a, b)]
                merged = True
                break
    out, cuts = [], []
    for a, b in parts:
        kind = _one(np, p[a:b + 1], tol, wave) or ('usecka', p[a:b + 1])
        if kind[0] == 'oblouk' and len(p) > b - a + 1 and kind[3] < 4 * stroke and sweep(np, p[a:b + 1], *kind[1:3]) < 130:
            q = p[a:b + 1]                             # drobný oblouk v lomené čáře je zaoblený roh: dvě rovné strany
            chord = (q[-1] - q[0]) / max(math.hypot(*(q[-1] - q[0])), 1e-6)
            m = a + int(np.argmax(np.abs((q - q[0]) @ np.array([-chord[1], chord[0]]))))
            m = min(max(m, a + 1), b - 1)
            cuts += [(a, m), (m, b)]
            out += [('usecka', p[a:m + 1]), ('usecka', p[m:b + 1])]
        else:
            cuts.append((a, b))
            out.append(kind)
    parts = cuts
    if len(out) < 2:
        return out
    # krátký kousek v ohybu je jen zaoblení rohu ztenčením, ne kresba; sousedi se pak spojí ve svém průsečíku
    short = [math.hypot(*(p[b] - p[a])) < 2.2 * stroke + 2 for a, b in parts]
    n = len(out)
    bend = [short[i] and (0 < i < n - 1 or closed) and not short[i - 1] and not short[(i + 1) % n] for i in range(n)]
    return [q for q, drop in zip(out, bend) if not drop]
