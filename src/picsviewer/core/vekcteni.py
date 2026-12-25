"""Přepis popisků výkresu 1/2: listy s popisky pod sebou, které přečte OCR-boy.

OCR-boy čte celé strany; slova vytržená z výkresu mezi čarami by mu nestačila. `compose` proto popisky, které jsou zatím jen obrysem
z předlohy, poskládá pod sebe na čistý bílý list ve velikosti běžného tisku: narovnané, bez čar výkresu a bez širokých mezer.
Každý je tam třikrát: výřez z předlohy, týž výřez doostřený a obrysy písmen. Co z těch čtení plyne, rozhodne `vekshoda`.
"""
import math
from dataclasses import dataclass

from . import vekgeo

DPI = 300
WIDE, TALL = 2480, 3400                      # strana listu
LEFT, GAP = 150, 44                          # okraj a mezera mezi popisky
CAP, BOX = 40.0, 96.0                        # výška velkých písmen a nejvyšší rámeček řádku na listu
EDGE = 6                                     # bílý okraj kolem popisku


@dataclass
class Place:
    """Kde na listech popisek leží: strana od nuly, svislé rozmezí a pravý kraj v bodech listu."""
    cut: int
    page: int
    y0: float
    y1: float
    x1: float
    source: str                              # 'predloha', 'ostre' nebo 'obrys'


def labels(d):
    """Popisky z předlohy v pořadí čtení: {číslo obrysu: [jeho tvary]}. Kopie patří k sobě, zamčené a skryté vrstvy chybí."""
    out, home = {}, d.origin_cuts()
    for s in d.visible():
        if s.kind == 'text' and s.cut in d.cuts and d.cuts[s.cut][1] and d.editable(s):
            out.setdefault(s.cut, []).append(s)
    where = {cut: vekgeo.bbox(home.get(cut) or shapes[0]) for cut, shapes in out.items()}
    high = sorted(b[3] - b[1] for b in where.values())
    row = 2.4 * high[len(high) // 2] if high else 1
    return {cut: out[cut] for cut in sorted(out, key=lambda cut: (round(where[cut][1] / row), where[cut][0]))}


def waiting(d):
    """Čísla obrysů, které ještě nikdo nepřepsal, v pořadí čtení."""
    return [cut for cut, shapes in labels(d).items() if any(not s.text for s in shapes)]


def _base(np, boxes):
    """Účaří řádku jako lomená čára (x, y): dlouhý řádek na nakloněném nebo zvlněném listu se podle ní srovná."""
    h = boxes[:, 3] - boxes[:, 1]
    b = boxes[h > .6 * np.percentile(h, 75)]
    b = b[np.argsort(b[:, 0] + b[:, 2])]
    x, y, size = (b[:, 0] + b[:, 2]) / 2, b[:, 3], float(np.median(h))
    if len(b) < 6 or np.ptp(x) < 8 * size:
        return np.zeros(1), np.zeros(1)                          # krátký popisek se nerovná
    i, j = np.triu_indices(len(b), 1)
    far = x[j] - x[i] > .3 * np.ptp(x)
    lean = float(np.median((y[j] - y[i])[far] / (x[j] - x[i])[far])) if far.any() else 0.0
    rest = y - lean * x
    if len(b) >= 15:                                             # spodky písmen jako p a y vyřadí klouzavý medián
        rest = np.array([np.median(rest[max(0, k - 4):k + 5]) for k in range(len(b))])
    else:
        rest = np.full(len(b), np.median(rest))
    x = np.r_[x[0] - 99 * size, x, x[-1] + 99 * size]
    return x, lean * x + np.r_[rest[0], rest, rest[-1]]


def _squeeze(np, strip, ink, limit):
    """Mezery širší než `limit` zkrátí: dvojitou mezeru by čtení bralo jako konec řádku nebo znak navíc."""
    cols = np.flatnonzero(ink.any(axis=0))
    if not len(cols):
        return strip
    keep = np.ones(strip.shape[1], bool)
    for a, b in zip(cols, cols[1:]):
        if b - a > limit:
            keep[a + round(limit / 2):b - round(limit / 2)] = False
    return strip[:, keep]


class Strips:
    """Popisky jako vodorovné řádky: z obrysů písmen (`outline`) a z předlohy (`crop`)."""

    def __init__(self, d, image=None):
        import cv2
        import numpy as np
        self.cv2, self.np, self.d, self.image = cv2, np, d, image
        self.grey = None if image is None else np.asarray(image.convert('L'))
        self.k = 1.0 if image is None else image.width / d.size[0]
        self.home = d.origin_cuts()                              # kde popisek ležel, než s ním kdo hnul
        self.lines = [s for s in d.origin.values() if s.kind in ('cara', 'lomena', 'kruh', 'oblouk')]

    def _frame(self, cut, cap):
        """(obrysy v bodech řádku, účaří, levý horní roh v bodech obrysu, zvětšení, šířka, výška)."""
        np = self.np
        polys = [np.array(p, float) for p in self.d.cuts[cut][1]]
        base = _base(np, np.array([(*p.min(axis=0), *p.max(axis=0)) for p in polys]))
        flat = [np.c_[p[:, 0], p[:, 1] - np.interp(p[:, 0], *base)] for p in polys]
        lo, hi = np.min([p.min(axis=0) for p in flat], axis=0), np.max([p.max(axis=0) for p in flat], axis=0)
        size = np.percentile([np.ptp(p[:, 1]) for p in flat], 75)
        k = min(cap / max(size, 1), BOX / max(hi[1] - lo[1], 1), (WIDE - 2 * LEFT) / max(hi[0] - lo[0], 1))
        w, h = (int(math.ceil(v)) + 2 * EDGE for v in (hi - lo) * k)
        return [(p - lo) * k + EDGE for p in flat], base, lo, k, w, h

    def _ink(self, polys, w, h):
        cv2, np = self.cv2, self.np
        m = np.zeros((h * 4, w * 4), np.uint8)
        cv2.fillPoly(m, [np.round((p * 4 + 1.5) * 16).astype(np.int32) for p in polys], 255, cv2.LINE_AA, 4)
        return cv2.resize(m, (w, h), interpolation=cv2.INTER_AREA)

    def outline(self, cut, cap=CAP):
        polys, *_, w, h = self._frame(cut, cap)
        ink = self._ink(polys, w, h)
        return _squeeze(self.np, 255 - ink, ink > 60, .9 * cap)

    def _where(self, cut, base, lo, k, w, h, edge=EDGE):
        """Pro každý bod řádku jeho místo v předloze (dvě matice pro remap) a kolik bodů předlohy na něj připadá."""
        np, s = self.np, self.home[cut]
        u, v = np.meshgrid((np.arange(w) - edge) / k + lo[0], (np.arange(h) - edge) / k + lo[1])     # body řádku → obrys
        v = v + np.interp(u[0], *base)
        turn, z = math.radians(s.rot), s.size * vekgeo.LINE_H / (self.d.cuts[cut][0] or 1)
        c, q = math.cos(turn) * z, math.sin(turn) * z
        x = ((c * u - q * v + s.pts[0][0] + .5) * self.k - .5).astype(np.float32)                    # obrys → předloha
        y = ((q * u + c * v + s.pts[0][1] + .5) * self.k - .5).astype(np.float32)
        return x, y, z * self.k / k

    def view(self, cut, wide, cap=22):
        """Obrázek popisku pro člověka: předloha, jak je (barvy, okolí), jen narovnaná. Dlouhý se zalomí do řádků po `wide` bodech."""
        from PIL import Image
        cv2, np = self.cv2, self.np
        polys, base, lo, k, w, h = self._frame(cut, cap)
        edge = round(.6 * cap)
        ink = self._ink([p + edge - EDGE for p in polys], w := w + 2 * (edge - EDGE), h := h + 2 * (edge - EDGE))
        strip = np.repeat(255 - ink[:, :, None], 3, axis=2)
        if self.image is not None and cut in self.home:
            x, y, zoom = self._where(cut, base, lo, k, w, h, edge)
            box = (max(0, int(x.min()) - 4), max(0, int(y.min()) - 4), min(self.image.width, int(x.max()) + 5), min(self.image.height, int(y.max()) + 5))
            if box[2] - box[0] > 3 and box[3] - box[1] > 3:
                part = np.asarray(self.image.crop(box).convert('RGB'))
                if zoom > 1.4:
                    part = cv2.GaussianBlur(part, (0, 0), .45 * zoom)
                strip = cv2.remap(part, x - box[0], y - box[1], cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
        return Image.fromarray(_wrap(np, strip, (ink > 60).any(axis=0), wide, cap))

    def crop(self, cut):
        """Výřez z předlohy srovnaný stejně jako obrysy, na bílém papíru a bez čar výkresu, které do něj zasahují."""
        cv2, np = self.cv2, self.np
        if cut not in self.home or self.grey is None:
            return None
        polys, base, lo, k, w, h = self._frame(cut, CAP)
        x, y, zoom = self._where(cut, base, lo, k, w, h)
        gh, gw = self.grey.shape
        x0, y0 = max(0, int(x.min()) - 4), max(0, int(y.min()) - 4)
        x1, y1 = min(gw, int(x.max()) + 5), min(gh, int(y.max()) + 5)
        if x1 - x0 < 4 or y1 - y0 < 4:
            return None
        part, strange = self.grey[y0:y1, x0:x1], self._strange(cut, x0, y0, x1, y1)
        if zoom > 1.4:
            part = cv2.GaussianBlur(part, (0, 0), .45 * zoom)
        strip = cv2.remap(part, x - x0, y - y0, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        ink = self._ink(polys, w, h)
        near = cv2.dilate(ink, _disc(cv2, .09 * CAP))
        other = (cv2.remap(strange, x - x0, y - y0, cv2.INTER_LINEAR) > 60) & (near < 60)
        strip = self._level(strip, ink, other)
        return _squeeze(np, strip, near > 60, .9 * CAP + 2 * round(.09 * CAP))

    def _level(self, strip, ink, other):
        """Papír vybělí podle okolí (stín na fotce se podél řádku mění) a písmo ztmaví."""
        cv2, np = self.cv2, self.np
        paper = ((cv2.dilate(ink, _disc(cv2, .18 * CAP)) < 10) & ~other).astype(np.float32)
        usual = float(np.median(strip[paper > 0])) if paper.any() else 255.0
        part, near = (cv2.GaussianBlur(m, (0, 0), .8 * CAP) for m in (strip * paper, paper))
        strip = strip / np.maximum(np.where(near > .02, part / np.maximum(near, 1e-3), usual), 1)
        strip[other] = 1
        black = float(np.percentile(strip[ink > 200], 25)) if (ink > 200).any() else 0.0
        return (np.clip((strip - black) / max(.93 - black, .1), 0, 1) * 255).astype(np.uint8)

    def _strange(self, cut, x0, y0, x1, y1):
        """Co ve výřezu předlohy k popisku nepatří: čáry výkresu a sousední popisky (255)."""
        cv2, np, k = self.cv2, self.np, self.k
        m = np.zeros((y1 - y0, x1 - x0), np.uint8)
        for no, s in self.home.items():
            b = vekgeo.bbox(s)
            if no == cut or b[0] * k > x1 or b[2] * k < x0 or b[1] * k > y1 or b[3] * k < y0:
                continue
            turn, z = math.radians(s.rot), s.size * vekgeo.LINE_H / (self.d.cuts[no][0] or 1)
            c, q = math.cos(turn) * z, math.sin(turn) * z
            glyphs = [np.array(p, float) @ np.array([[c, q], [-q, c]]) + s.pts[0] for p in self.d.cuts[no][1]]
            glyphs = [np.round((p * k - (x0, y0)) * 16).astype(np.int32) for p in glyphs]
            cv2.fillPoly(m, glyphs, 255, cv2.LINE_8, 4)
            cv2.polylines(m, glyphs, True, 255, max(1, round(3 * k)), cv2.LINE_8, 4)
        for s in self.lines:
            b = vekgeo.bbox(s)
            if b[0] * k > x1 or b[2] * k < x0 or b[1] * k > y1 or b[3] * k < y0:
                continue
            p = np.round((np.array(_path(s), float) * k - (x0, y0)) * 16).astype(np.int32)
            if s.fill:
                cv2.fillPoly(m, [p], 255, cv2.LINE_8, 4)
            cv2.polylines(m, [p], bool(s.closed), 255, max(1, round((s.w + 3) * k)), cv2.LINE_8, 4)
        return m


def _wrap(np, strip, dark, wide, cap):
    """Dlouhý řádek zalomí do řádků po `wide` bodech; `dark` = sloupce, ve kterých je písmo vysoké `cap`."""
    cols, cuts, at, (h, w) = np.flatnonzero(dark), [], 0, strip.shape[:2]
    gaps = [(b - a, (a + b) // 2) for a, b in zip(cols, cols[1:]) if b - a > .3 * cap]
    while w - at > wide:                                         # zlom v mezeře mezi slovy (ne před tečkou), bez mezery natvrdo
        near = [g for g in gaps if at + .3 * wide < g[1] <= at + wide]
        at = max((g[1] for g in near if g[0] > .7 * max(near)[0]), default=at + wide)
        cuts.append(at)
    rows = [strip[:, a:b] for a, b in zip([0, *cuts], [*cuts, w])]
    out = np.full((len(rows) * (h + 4) - 4, max(r.shape[1] for r in rows), *strip.shape[2:]), 255, np.uint8)
    for i, r in enumerate(rows):
        out[i * (h + 4):i * (h + 4) + h, :r.shape[1]] = r
    return out


def row(page, place, wide, cap=22):
    """Řádek listu, který se právě čte, zmenšený a zalomený do šířky `wide`."""
    import numpy as np
    from PIL import Image
    k = cap / CAP
    strip = page.crop((LEFT - 10, int(place.y0) - 6, min(page.width, int(place.x1) + 10), int(place.y1) + 6))
    strip = np.asarray(strip.resize((max(1, round(strip.width * k)), max(1, round(strip.height * k))), Image.Resampling.BOX))
    return Image.fromarray(_wrap(np, strip, (strip < 210).any(axis=0), wide, cap))


def _path(s):
    """Body tvaru za sebou; kruh a oblouk jako lomená čára po šesti stupních."""
    if s.kind not in ('kruh', 'oblouk'):
        return s.pts
    n = max(2, math.ceil(abs(s.a1 - s.a0) / 6))
    return [vekgeo.arc_point(s, s.a0 + (s.a1 - s.a0) * i / n) for i in range(n + 1)]


def _disc(cv2, r):
    r = max(2, round(r))
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def _sharp(cv2, np, strip):
    f = strip.astype(np.float32)
    return np.clip(2 * f - cv2.GaussianBlur(f, (0, 0), .075 * CAP), 0, 255).astype(np.uint8)


def compose(d, cuts, image=None, say=None):
    """Listy (obrázky PIL ve stupních šedi, 300 dpi) a místa popisků na nich. `say(podíl)` hlásí průběh a vrátí False = dost."""
    import cv2
    import numpy as np
    from PIL import Image
    make, rounds = Strips(d, image), {}
    for i, cut in enumerate(cuts):
        if say is not None and say(i / len(cuts)) is False:
            return [], []
        line, crop = make.outline(cut), make.crop(cut)
        if image is None:                                        # bez předlohy aspoň dvě velikosti obrysů
            found = [('obrys', line), ('obrys', make.outline(cut, 1.3 * CAP))]
        else:
            crop = line if crop is None else crop
            found = [('predloha', crop), ('ostre', _sharp(cv2, np, crop)), ('obrys', line)]
        for n, (source, strip) in enumerate(found):
            rounds.setdefault(n, []).append((cut, source, strip))
    pages, places = [], []
    for strips in rounds.values():                               # každé kolo začíná na nové straně, čtení jsou nezávislá
        rows, y = None, 0
        for cut, source, strip in strips:
            if rows is None or y + strip.shape[0] + 100 > TALL:
                rows, y = [], 120
                pages.append(rows)
            rows.append((y, strip))
            places.append(Place(cut, len(pages) - 1, y, y + strip.shape[0], LEFT + strip.shape[1], source))
            y += strip.shape[0] + GAP
    out = []
    for rows in pages:
        sheet = np.full((max(900, rows[-1][0] + rows[-1][1].shape[0] + 120), WIDE), 255, np.uint8)
        for y, strip in rows:
            sheet[y:y + strip.shape[0], LEFT:LEFT + strip.shape[1]] = strip[:, :WIDE - LEFT]
        im = Image.fromarray(sheet)
        im.info['dpi'] = (DPI, DPI)
        out.append(im)
    return out, places
