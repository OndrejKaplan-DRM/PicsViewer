"""List papíru vyfocený mobilem: najít jeho čtyři rohy a srovnat ho do obdélníku, jako by prošel skenerem.

`corners(pil)` vrátí rohy v bodech obrázku (vlevo nahoře, vpravo nahoře, vpravo dole, vlevo dole), nebo None, když obrázek
list s okolím není (sken od kraje ke kraji, fotka krajiny). Hrany se zpřesní podle skoku jasu kolmo na ně.
`flatten(pil, rohy)` list srovná; poměr stran blízký A4, A3 nebo Letter dostane přesný.
OpenCV a numpy se načtou až při volání.
"""
import math

from PIL import Image

SIDE = 900
RATIOS = (math.sqrt(2), 11 / 8.5)             # A4 a A3, Letter


def corners(pil):
    import cv2
    import numpy as np
    k = min(1.0, SIDE / max(pil.size))
    size = (max(1, round(pil.width * k)), max(1, round(pil.height * k)))
    if min(size) < 100:
        return None
    small = np.asarray(pil.convert('RGB').resize(size, Image.Resampling.BOX if k < .5 else Image.Resampling.BILINEAR))
    light = cv2.cvtColor(small, cv2.COLOR_RGB2LAB)[..., 0]
    for mask in (_table(cv2, np, light), _bright(cv2, np, light)):
        quad = None if mask is None else _quad(cv2, np, mask)
        if quad is not None:
            out = _sharpen(cv2, np, pil, _order(np, quad) / k, 6 / k)
            if out:
                return out
    return None


def _table(cv2, np, light):
    """Stůl = plocha, na kterou se dá od okraje obrázku dojít bez skoku jasu (stín nevadí). List je zbytek."""
    g = cv2.GaussianBlur(light, (0, 0), 1).astype(np.float32)
    step = cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0) / 8, cv2.Sobel(g, cv2.CV_32F, 0, 1) / 8)
    calm = (step < 5).astype(np.uint8)
    lab = cv2.connectedComponents(calm, connectivity=4)[1]
    rim = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    mask = (~np.isin(lab, rim[rim > 0])).astype(np.uint8)
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((11, 11), np.uint8))


def _bright(cv2, np, light):
    """List = světlá plocha oddělená od tmavého stolu prahem (Otsu)."""
    g = cv2.GaussianBlur(cv2.morphologyEx(light, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)), (0, 0), 2)
    mask = cv2.threshold(g, 0, 1, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    if not mask.any() or mask.all() or float(g[mask > 0].mean() - g[mask == 0].mean()) < 18:
        return None
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))


def _quad(cv2, np, mask):
    """Čtyřúhelník největší plochy masky, nebo None, když plocha čtyřúhelník není nebo sahá ke kraji obrázku."""
    found = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    if not found:
        return None
    best = max(found, key=cv2.contourArea)
    hull, (h, w) = cv2.convexHull(best), mask.shape
    area = cv2.contourArea(hull)
    if area < .2 * w * h or cv2.contourArea(best) < .9 * area:
        return None
    for eps in (.01, .015, .02, .03, .04):
        q = cv2.approxPolyDP(hull, eps * cv2.arcLength(hull, True), True).reshape(-1, 2)
        if len(q) == 4:
            m = .015 * max(w, h)
            if sum(min(x, y, w - 1 - x, h - 1 - y) < m for x, y in q) >= 3:              # od kraje ke kraji: je to sken
                return None
            return q.astype(np.float64) if abs(cv2.contourArea(q) - area) <= .06 * area else None
    return None


def _order(np, q):
    c = q.mean(axis=0)
    a = np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0])
    q = q[np.argsort(a)]                                          # po směru hodin od levého horního
    return np.roll(q, -int(np.argmin(q.sum(axis=1))), axis=0)


def _sharpen(cv2, np, pil, quad, reach):
    """Každou stranu proloží místy největšího skoku jasu a rohy spočítá jako průsečíky stran. List musí být na všech
    stranách světlejší než okolí, jinak to není list, ale rámeček nebo obrys kresby (None)."""
    g = cv2.GaussianBlur(np.asarray(pil.convert('L')), (0, 0), 1.2).astype(np.float32)
    sides = []
    for i in range(4):
        a, b = quad[i], quad[(i + 1) % 4]
        ln = float(np.hypot(*(b - a)))
        u = (b - a) / ln
        nrm = np.array([-u[1], u[0]])                             # míří dovnitř listu
        t = np.linspace(.06, .94, 90) * ln
        o = np.arange(-reach, reach + .1, .5)
        x = a[0] + t[:, None] * u[0] + o[None] * nrm[0]
        y = a[1] + t[:, None] * u[1] + o[None] * nrm[1]
        cut = cv2.remap(g, x.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        n = len(o) // 3
        if float(np.median(cut[:, -n:].mean(axis=1) - cut[:, :n].mean(axis=1))) < 6:
            return None
        step = cut[:, 4:] - cut[:, :-4]
        at = step.argmax(axis=1)
        good = step.max(axis=1) > 6
        if good.sum() < 30:
            return None
        off = o[at + 2]
        for _ in range(4):
            p = np.polyfit(t[good], off[good], 1)
            r = np.abs(off - np.polyval(p, t))
            good = good & (r <= max(1.0, 2.5 * float(np.median(r[good]))))
            if good.sum() < 10:
                break
        e = [a + s * u + np.polyval(p, s) * nrm for s in (0.0, ln)]
        d = e[1] - e[0]
        sides.append((e[0], d / np.hypot(*d)))
    out = []
    for i in range(4):
        (p, u), (q, v) = sides[i - 1], sides[i]
        det = u[0] * v[1] - u[1] * v[0]
        if abs(det) < .2:
            return [tuple(map(float, c)) for c in quad]
        s = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / det
        out.append((float(p[0] + s * u[0]), float(p[1] + s * u[1])))
    far = max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(out, quad))
    return out if far < 3 * reach else [tuple(map(float, c)) for c in quad]


def flatten(pil, quad, trim=.004):
    """Srovnaný list jako nový obrázek (RGB nebo šedý podle zdroje); `trim` = podíl oříznutý na každé straně (stín hrany)."""
    import cv2
    import numpy as np

    def side(i, j):
        return math.hypot(quad[i][0] - quad[j][0], quad[i][1] - quad[j][1])
    w, h = max(side(0, 1), side(3, 2)), max(side(0, 3), side(1, 2))
    ratio = max(w, h) / max(1.0, min(w, h))
    for r in RATIOS:
        if abs(ratio / r - 1) < .06:
            w, h = (h * r, h) if w > h and w < h * r else (w, w / r) if w > h else (w, w * r) if h < w * r else (h / r, h)
            break
    size = (max(1, round(w)), max(1, round(h)))
    im = pil if pil.mode == 'L' else pil.convert('RGB')
    t = trim * max(size)
    m = cv2.getPerspectiveTransform(np.float32(quad), np.float32([(-t, -t), (size[0] + t, -t), (size[0] + t, size[1] + t),
                                                                  (-t, size[1] + t)]))
    out = Image.fromarray(cv2.warpPerspective(np.asarray(im), m, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))
    out.info = {k: v for k, v in pil.info.items() if k in ('dpi', 'icc_profile')}
    return out
