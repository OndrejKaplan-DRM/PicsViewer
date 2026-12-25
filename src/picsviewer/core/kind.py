"""Druh obsahu obrázku: fotka, text, tabulka nebo formulář, výkres (schéma, plán, mapa). Podle něj program nabídne, co s ním.

Postup (OpenCV a numpy se načtou až při prvním měření, start programu nezdrží; 20–160 ms na obrázek):
1. `measure(pil)` – zmenšení na 1 400 px, srovnání podkladu (stín, zažloutlý papír) a měření: podíl čistého papíru, počet
   kusů velikosti písmen a z nich složených řádků, dlouhé úsečky podle směru a jejich křížení, velké souvislé kresby,
   tloušťka tahů, počet barev.
2. `decide(m)` – pravidla nad měřením, výsledek `Kind(id, jistota, proc)`. Jistota 0–1; pod `MIN_SHOW` se nic nenabízí.

Meze pravidel jsou nastavené na paklu Boy-UseCases a ověřené na jiných obrázcích (viz docs/FUNKCE.md, oddíl Druh obsahu).
"""
import importlib.util
from collections import namedtuple

from PIL import Image

from . import ops

SIDE = 1400
MIN_SHOW = 0.6
NAMES = {'foto': 'fotka', 'text': 'text', 'tabulka': 'tabulka nebo formulář', 'vykres': 'výkres, schéma nebo mapa',
         'nejasne': 'nejasné'}
Kind = namedtuple('Kind', 'id sure why')


def available():
    """Je k dispozici OpenCV? Jen se podívá, nenačítá ho (volá se z okna při každém obrázku)."""
    return importlib.util.find_spec('cv2') is not None


def _shrink(np, pil):
    im = ops.eight(pil).convert('RGB')
    k = SIDE / max(im.size)
    if k < 1:
        size = (max(1, round(im.width * k)), max(1, round(im.height * k)))
        im = im.resize(size, Image.Resampling.BILINEAR if k > .5 else Image.Resampling.BOX)
    return np.asarray(im)


def _flat(cv2, np, g):
    """Jas vydělený podkladem (0–1): papír vyjde kolem 1 i pod stínem nebo na zažloutlém listu."""
    h, w = g.shape
    n = max(3, max(w, h) // 160 * 2 + 1)
    small = cv2.resize(g, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    bg = cv2.GaussianBlur(cv2.morphologyEx(small, cv2.MORPH_CLOSE, np.ones((n, n), np.uint8)), (0, 0), 4)
    bg = cv2.resize(bg, (w, h), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    return np.clip(g / np.maximum(bg, 1), 0, 1)


def _letters(cv2, np, ink, m):
    """Kusy velikosti písmen, řádky z nich složené a velké souvislé kresby."""
    h, w = ink.shape
    d = max(w, h)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    ww, hh, area = st[1:, 2], st[1:, 3], st[1:, 4]
    ok = (hh >= 4) & (hh <= d * .035) & (ww <= hh * 10) & (area >= 6)
    m['letters'] = int(ok.sum())
    med = float(np.median(hh[ok])) if ok.any() else 8.0
    lut = np.zeros(n, np.uint8)
    lut[np.flatnonzero(ok) + 1] = 1
    rows = cv2.morphologyEx(lut[lab], cv2.MORPH_CLOSE, np.ones((1, max(3, int(med * 1.6)) | 1), np.uint8))
    st2 = cv2.connectedComponentsWithStats(rows, connectivity=8)[2]
    long = (st2[1:, 2] >= 4 * st2[1:, 3]) & (st2[1:, 2] >= 4 * med)
    m['rows'] = int(long.sum())
    x, y = st[1:, 0], st[1:, 1]
    rim = (x <= 1).astype(int) + (y <= 1) + (x + ww >= w - 1) + (y + hh >= h - 1) >= 2   # stůl kolem listu na fotce
    big = (ww > .12 * w) & (hh > .06 * h) & (area < .35 * ww * hh) & ~rim
    m['drawn'] = float(area[big].sum() / max(1, area[~rim].sum()))
    m['thick'] = float(np.percentile(cv2.distanceTransform(ink, cv2.DIST_L2, 3)[ink > 0], 90)) if ink.any() else 0.0


def _lines(cv2, np, g, m):
    """Dlouhé úsečky v délkách delší strany: vodorovné, svislé, šikmé; počet křížení vodorovných se svislými."""
    d = max(g.shape)
    seg = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD).detect(g)[0]
    s = np.zeros((0, 4), np.float32) if seg is None else np.asarray(seg).reshape(-1, 4)
    dx, dy = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
    ln = np.hypot(dx, dy)
    ang = np.degrees(np.arctan2(dy, dx)) % 180
    keep = ln > d * .035
    s, ln, ang = s[keep], ln[keep], ang[keep]
    hor, ver = np.minimum(ang, 180 - ang) < 6, np.abs(ang - 90) < 6
    m['hor'], m['ver'] = float(ln[hor].sum() / d), float(ln[ver].sum() / d)
    m['skew'] = float(ln[~hor & ~ver].sum() / d)
    hs, vs, t = s[hor][:400], s[ver][:400], d * .012
    m['cross'] = 0
    if len(hs) and len(vs):
        hx0, hx1, hy = np.minimum(hs[:, 0], hs[:, 2]) - t, np.maximum(hs[:, 0], hs[:, 2]) + t, (hs[:, 1] + hs[:, 3]) / 2
        vy0, vy1, vx = np.minimum(vs[:, 1], vs[:, 3]) - t, np.maximum(vs[:, 1], vs[:, 3]) + t, (vs[:, 0] + vs[:, 2]) / 2
        m['cross'] = int(((vx[None] > hx0[:, None]) & (vx[None] < hx1[:, None])
                          & (hy[:, None] > vy0[None]) & (hy[:, None] < vy1[None])).sum())


def measure(pil):
    import cv2
    import numpy as np
    a = _shrink(np, pil)
    g = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    flat = _flat(cv2, np, g)
    ink = (flat < .72).astype(np.uint8)
    q = (a[::4, ::4] >> 4).reshape(-1, 3).astype(np.int32)
    m = {'paper': float((flat > .88).mean()), 'ink': float(ink.mean()),
         'colors': len(np.unique(q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2])) / 4096}
    _letters(cv2, np, ink, m)
    _lines(cv2, np, g, m)
    return m


def decide(m):
    lines = m['hor'] + m['ver'] + m['skew']
    main, other = max(m['hor'], m['ver']), min(m['hor'], m['ver'])
    texty = m['rows'] >= 8 or m['letters'] >= 150
    if m['paper'] < .6 or m['colors'] > .1 and m['rows'] < 30 or m['paper'] < .77 and m['rows'] < 25 and m['hor'] < 12:
        return Kind('foto', .95 if m['paper'] < .7 and m['rows'] < 12 else .7, 'málo čistého podkladu, plynulé přechody')
    if not texty and m['letters'] < 60 and (m['colors'] > .028 or m['thick'] > 9) and lines < 5:
        return Kind('foto', .75, 'plné barevné plochy bez písma')
    if main >= 8 and (m['cross'] >= 12 or main >= 20) and (main >= 3 * other or m['letters'] >= 400) and texty:
        sure = .95 if main >= 14 and m['cross'] >= 12 else .8 if main >= 9.5 else .65
        return Kind('tabulka', sure, f'dlouhé linky ({m["cross"]} křížení) a mezi nimi písmo')
    if m['cross'] >= 12 and main >= 4 and main >= 3 * other and m['skew'] < .5 and 40 <= m['letters'] < 400 and m['rows'] < 20:
        return Kind('tabulka', .65, f'malá mřížka linek ({m["cross"]} křížení)')
    if m['drawn'] >= .35 and lines >= 3.5 and (m['cross'] >= 12 or m['skew'] >= 1.5) and m['letters'] < 450 and m['rows'] < 30:
        return Kind('vykres', .9 if m['drawn'] >= .44 and lines >= 5 and m['rows'] <= 14 else .65,
                    'souvislá kresba z dlouhých čar, písma málo')
    if texty and lines < 20:
        return Kind('text', .95 if m['rows'] >= 20 and lines < 5 else .7, f'řádků písma: {m["rows"]}, linek málo')
    return Kind('nejasne', .3, 'měření neukazuje na jeden druh')


def classify(pil):
    """Kind pro obrázek nebo stranu; bez OpenCV nebo u drobného obrázku `nejasne`."""
    if min(pil.size) < 64 or not available():
        return Kind('nejasne', 0.0, 'malý obrázek' if min(pil.size) < 64 else 'chybí OpenCV')
    return decide(measure(pil))
