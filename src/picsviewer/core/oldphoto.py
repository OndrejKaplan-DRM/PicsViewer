"""Digitalizace starých fotek: rámečky na skenu, narovnaný výřez, šetrná úprava, uložení. Sken se nikdy nemění.

1. `frames(scene)` udělá rámečky z toho, co na skenu našel `fotonalez`. Co rámeček ukazuje, to se uloží: nic se už neořezává
   potají, jen vypnutelný bílý okraj papíru.
2. `Frame` je neměnný. Posun rohu nebo strany, natočení i otočení dá nový rámeček, takže Zpět je návrat k předchozímu seznamu.
3. `extract(pil, frame)` narovná výřez na obdélník a otočí ho tak, jak má fotka stát.
4. `restore(pil, sila)` je konzervativní: úrovně po kanálech s ořezem 0,3–1 % (vybledlé barvy, barevný nádech), mírná gama,
   volitelně jemné odšumění. Nic se nevymýšlí (žádné doostřování ani kolorování).
5. `save` píše PNG a TIFF bezztrátově, JPEG 95 % bez podvzorkování barev; hustotu bodů a barevný profil vezme ze skenu. Popis
   a datum, které uživatel k fotce napsal, jdou přímo do souboru (`popis`).
"""
import itertools
import math
import os
from dataclasses import dataclass, field, replace

from PIL import Image

from . import ops, photoinfo, saveimg

SILY = {'nic': None, 'jemne': (0.3, 0.35, 0), 'stredne': (0.6, 0.6, 3), 'vyrazne': (1.0, 0.85, 5)}
SILY_CZ = {'nic': 'jen narovnat a oříznout', 'jemne': 'jemně', 'stredne': 'středně', 'vyrazne': 'výrazně'}
FORMATY = {'png': ('PNG', 'png'), 'jpeg': ('JPEG', 'jpg'), 'tiff': ('TIFF', 'tif')}
SMALL = 12                     # kratší strana rámečku nesmí být menší (body skenu)
SURE = .7                      # od jaké části délky je hrana fotky jistá
INSET = 1.5                    # o kolik bodů zmenšeniny se nalezený rámeček stáhne dovnitř, aby nezbyl proužek podkladu
STRANY = ('horní', 'pravý', 'dolní', 'levý')
_ids = itertools.count(1)


# ---------- rámeček ----------
def _meet(p, d, q, e):
    """Průsečík přímek p + t·d a q + s·e; rovnoběžné vrátí q."""
    det = d[0] * e[1] - d[1] * e[0]
    if abs(det) < 1e-9:
        return q
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / det
    return p[0] + t * d[0], p[1] + t * d[1]


def _sound(q):
    """Čtyřúhelník je vypuklý, má správný smysl a rozumnou velikost."""
    for i in range(4):
        (x0, y0), (x1, y1), (x2, y2) = q[i], q[(i + 1) % 4], q[(i + 2) % 4]
        if (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1) <= 0 or math.dist(q[i], q[(i + 1) % 4]) < SMALL:
            return False
    return True


@dataclass(frozen=True)
class Frame:
    """Jedna fotka na skenu. Rohy jdou po směru hodin od levého horního, v bodech skenu."""
    quad: tuple
    sides: tuple = (1.0, 1.0, 1.0, 1.0)       # jistota hran nahoře, vpravo, dole a vlevo
    turn: int = 0                             # výsledek otočit o tolikrát 90° po směru hodin
    on: bool = True                           # uložit
    whole: bool = False                       # celý sken: žádnou fotku menší než sken program nenašel
    hand: bool = False                        # rámeček upravil nebo nakreslil uživatel
    who: str = ''                             # kdo a co na fotce je
    when: str = ''                            # kdy vznikla, tak jak to uživatel napsal („léto 1974“)
    id: int = field(default_factory=lambda: next(_ids))

    # ----- co o něm říct
    @property
    def size(self):
        """Šířka a výška výsledku v bodech skenu, už po otočení."""
        q = self.quad
        w, h = (math.dist(q[0], q[1]) + math.dist(q[3], q[2])) / 2, (math.dist(q[1], q[2]) + math.dist(q[0], q[3])) / 2
        return (round(h), round(w)) if self.turn % 2 else (round(w), round(h))

    @property
    def place(self):
        """Co je z rámečku vidět na obrázku; popis a datum na to nemají vliv."""
        return self.quad, self.turn

    @property
    def result(self):
        """Všechno, na čem závisí uložený soubor. Když se to od uložení změní, je co uložit znovu."""
        return *self.place, self.who, self.when

    @property
    def center(self):
        return sum(p[0] for p in self.quad) / 4, sum(p[1] for p in self.quad) / 4

    @property
    def angle(self):
        """O kolik stupňů leží fotka na skenu nakřivo (kladně = po směru hodin)."""
        a, b, c, d = self.quad
        return math.degrees(math.atan2(b[1] - a[1] + c[1] - d[1], b[0] - a[0] + c[0] - d[0]))

    @property
    def doubt(self):
        """Proč si rámeček prohlédnout; prázdné = není proč."""
        if self.hand:
            return ''
        if self.whole:
            return 'na skenu není vidět okraj fotky, bere se celý'
        weak = [STRANY[i] for i, s in enumerate(self.sides) if s < SURE]
        return '' if not weak else f'{" a ".join(weak)} okraj není zřetelný'

    def inside(self, x, y):
        q = self.quad
        return all((q[(i + 1) % 4][0] - q[i][0]) * (y - q[i][1]) - (q[(i + 1) % 4][1] - q[i][1]) * (x - q[i][0]) >= 0 for i in range(4))

    # ----- úpravy: vrací nový rámeček, nebo sebe, když by úprava rámeček rozbila
    def _to(self, q, **more):
        q = tuple((float(x), float(y)) for x, y in q)
        return replace(self, quad=q, hand=True, whole=False, **more) if _sound(q) else self

    def moved(self, dx, dy):
        return self._to([(x + dx, y + dy) for x, y in self.quad])

    def tilted(self, deg, center=None):
        """Rámeček natočený kolem středu."""
        (cx, cy), a = center or self.center, math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        return self._to([(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in self.quad])

    def with_side(self, i, x, y):
        """Strana i vede bodem (x, y), sousední strany se jen prodlouží nebo zkrátí."""
        q = list(self.quad)
        a, b, c, d = (q[(i + k) % 4] for k in range(4))
        way = b[0] - a[0], b[1] - a[1]
        q[i] = _meet((x, y), way, a, (a[0] - d[0], a[1] - d[1]))
        q[(i + 1) % 4] = _meet((x, y), way, b, (c[0] - b[0], c[1] - b[1]))
        return self._to(q)

    def with_corner(self, i, x, y, free=False):
        """Roh i v bodě (x, y). Strany drží směr (z obdélníku zůstane obdélník), nebo se s `free` hne jen ten roh."""
        if not free:
            return self.with_side(i, x, y).with_side((i + 3) % 4, x, y)
        q = list(self.quad)
        q[i] = (x, y)
        return self._to(q)

    def turned(self, by):
        return replace(self, turn=(self.turn + by) % 4)


def frames(scene, shots=None):
    """Rámečky fotek na skenu v pořadí čtení. `shots` = už hotový výsledek `scene.find()`."""
    return in_order([of_shot(scene, s) for s in (scene.find() if shots is None else shots)], scene.size)


def of_shot(scene, shot):
    """Rámeček z nálezu, stažený o kousek dovnitř, aby na kraji nezůstal proužek podkladu. Kraj skenu zůstane krajem."""
    f = Frame(shot.quad, tuple(shot.sides), whole=shot.whole)
    step = INSET / float(min(scene.k))
    for i, sure in enumerate(shot.sides):
        a, b = f.quad[i], f.quad[(i + 1) % 4]
        far = math.dist(a, b)
        if sure and far > 8 * step:
            n = (a[1] - b[1]) / far, (b[0] - a[0]) / far          # dovnitř
            f = f.with_side(i, a[0] + n[0] * step, a[1] + n[1] * step)
    return replace(f, hand=False, whole=shot.whole)


def box(x0, y0, x1, y1):
    """Nový rovný rámeček z tažení myší."""
    x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
    return Frame(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), hand=True)


def described(found, now):
    """Nově nalezené rámečky převezmou popis a datum od těch, které ležely na stejném místě."""
    out = []
    for f in found:
        old = next((g for g in now if (g.who or g.when) and (g.id == f.id or (f.inside(*g.center) and g.inside(*f.center)))), None)
        out.append(f if old is None else replace(f, who=old.who, when=old.when))
    return tuple(out)


def in_order(found, size):
    """Pořadí po řádcích, zleva doprava. U rozevřeného alba nejdřív levá strana, potom pravá."""
    if size[0] > 1.25 * size[1] and len(found) > 3:
        mid = [min((p[0] for p in f.quad)) for f in found], [max((p[0] for p in f.quad)) for f in found]
        left = [f for f, hi in zip(found, mid[1]) if hi < .58 * size[0]]
        right = [f for f, lo in zip(found, mid[0]) if lo > .42 * size[0] and f not in left]
        if len(left) > 1 and len(right) > 1 and len(left) + len(right) == len(found):
            return _rows(left) + _rows(right)
    return _rows(found)


def _rows(found):
    rest, out = sorted(found, key=lambda f: f.center[1]), []
    while rest:
        top = rest[0]
        deep = max(p[1] for p in top.quad) - min(p[1] for p in top.quad)
        row = [f for f in rest if f.center[1] < top.center[1] + .5 * deep]
        out += sorted(row, key=lambda f: f.center[0])
        rest = [f for f in rest if f not in row]
    return out


# ---------- výřez ----------
def extract(pil, frame, longest=0):
    """Fotka narovnaná a otočená. `longest` = nejdelší strana náhledu, 0 = plné rozlišení."""
    import cv2
    import numpy as np
    pil = _plain(pil)
    q = np.array(frame.quad)
    w, h = (frame.size[::-1] if frame.turn % 2 else frame.size)
    k = min(1.0, longest / max(w, h)) if longest else 1.0
    lo = np.floor(q.min(axis=0)).astype(int) - 3
    hi = np.ceil(q.max(axis=0)).astype(int) + 3
    lo, hi = np.maximum(lo, 0), np.minimum(hi, pil.size)
    if (hi - lo < 1).any():
        return Image.new(pil.mode, (max(1, round(w * k)), max(1, round(h * k))), 'white')
    part, n = pil.crop((*lo.tolist(), *hi.tolist())), max(1, int(1 / k))
    if n > 1:
        part = part.reduce(n)                                     # zmenšený náhled bez zrnění
    w, h = max(1, round(w * k)), max(1, round(h * k))
    m = cv2.getPerspectiveTransform(((q - lo) / n - .5).astype(np.float32), np.float32([(0, 0), (w, 0), (w, h), (0, h)]) - np.float32(.5))
    beyond = max(0.0, float(-q.min()), float((q - np.array(pil.size)).max()))
    out = cv2.warpPerspective(np.asarray(part), m, (w, h), flags=cv2.INTER_CUBIC if n > 1 else cv2.INTER_LANCZOS4, borderValue=(255, 255, 255),
                              borderMode=cv2.BORDER_REPLICATE if beyond < 3 else cv2.BORDER_CONSTANT)
    turn = {1: Image.Transpose.ROTATE_270, 2: Image.Transpose.ROTATE_180, 3: Image.Transpose.ROTATE_90}.get(frame.turn)
    out = Image.fromarray(out)
    return out if turn is None else out.transpose(turn)


def _plain(pil):
    """Obrázek v šedé nebo v RGB; průhledná místa na bílém papíru."""
    pil = ops.eight(pil)
    if pil.mode in ('RGB', 'L'):
        return pil
    if pil.mode in ('RGBA', 'LA', 'PA') or 'transparency' in pil.info:
        return ops.flatten(pil).convert('RGB')
    return pil.convert('L' if pil.mode == '1' else 'RGB')


def white_rim(pil):
    """Kolik bodů (vlevo, nahoře, vpravo, dole) zabírá bílý okraj papíru kolem fotky. Bez okraje samé nuly.

    Okraj je světlý papír, který na třech stranách končí rovnou hranou. Obloha splývající s papírem hranu nemá, a proto nerozhoduje:
    na takové straně se bere šířka ostatních. Tenký proužek podkladu nebo stínu před papírem nevadí, ořízne se s ním."""
    import cv2
    import numpy as np
    k = min(1.0, 900 / max(pil.size))
    im = pil.convert('RGB')
    if k < 1:
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.Resampling.BOX)
    a = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2LAB).astype(np.float32)
    h, w = a.shape[:2]
    if min(h, w) < 40:
        return 0, 0, 0, 0
    views = [a.transpose(1, 0, 2), a, a[:, ::-1].transpose(1, 0, 2), a[::-1]]
    near = max(4, round(.025 * min(h, w)))                        # kde papír začíná nejpozději
    tint = []
    for v in views:                                               # barva papíru: nejsvětlejší z klidných řádků u kraje
        rows = v[1:near, near:-near]
        mid = np.median(rows, axis=1)
        calm = (np.abs(rows - mid[:, None]).max(axis=2) < 8).mean(axis=1) > .7
        tint.append(mid[calm][int(np.argmax(mid[calm][:, 0]))] if calm.any() else None)
    known = [t for t in tint if t is not None]
    paper = np.median(known, axis=0) if len(known) > 2 else np.zeros(3)
    light = [t is not None and float(np.abs(t - paper).max()) < 12 for t in tint]
    if paper[0] < 150 or sum(light) < 3:
        return 0, 0, 0, 0                                         # okraje se liší, takže to papír kolem fotky není
    deep = [_rim_end(np, v[:v.shape[0] // 4, near:-near], paper, near) if on else 0 for v, on in zip(views, light)]
    seen = sorted(d for d in deep if d)
    if len(seen) < 3:
        return 0, 0, 0, 0
    deep = [seen[len(seen) // 2] if on and not d else d for d, on in zip(deep, light)]
    return tuple(int(math.ceil((d + 1) / k)) if d else 0 for d in deep)


def _rim_end(np, v, paper, near):
    """Hloubka, ve které papír podél strany končí rovnou hranou; smí být o kousek nakřivo. Bez takové hrany 0."""
    like = np.abs(v - paper).max(axis=2) < 14
    start = np.where(like[:near + 1].any(axis=0), like[:near + 1].argmax(axis=0), -1)
    row = np.arange(len(v))[:, None]
    gone = ~like & (row > start) & (start >= 0)
    gone[:-1] &= ~like[1:]                                        # zrnko prachu není konec papíru
    end = np.where(gone.any(axis=0), gone.argmax(axis=0), -1)
    x, best = np.linspace(-.5, .5, v.shape[1]), (0, 0.0, 0.0)
    ok = end > 0
    if ok.mean() < .4:
        return 0
    for skew in np.arange(-.02, .0201, .0025) * v.shape[1]:       # do 1,2° k papíru
        level = end[ok] - skew * x[ok]
        for at in np.unique(np.round(level)):
            n = int((np.abs(level - at) <= 1.5).sum())
            if n > best[0]:
                best = n, float(at), float(skew)
    n, at, skew = best
    early = float((end[ok] < at + skew * x[ok] - 3).sum()) / v.shape[1]
    return at + abs(skew) / 2 if n >= .4 * v.shape[1] and early < .25 and at > 2 else 0


def without_rim(pil):
    """Fotka bez bílého okraje papíru."""
    a, b, c, d = white_rim(pil)
    return pil.crop((a, b, pil.width - c, pil.height - d)) if any((a, b, c, d)) else pil


# ---------- úprava ----------
def restore(pil, sila='jemne', tell=None):
    """Šetrná úprava. sila: nic | jemne | stredne | vyrazne (SILY). `tell(podíl)` hlásí průběh odšumění; False ho zastaví."""
    import cv2
    import numpy as np
    p = SILY.get(sila)
    pil = _plain(pil)
    if p is None:
        return pil.copy()
    clip, mix, den = p
    a = np.asarray(pil)
    a = a[..., None] if a.ndim == 2 else a
    x, n = np.arange(256, dtype=np.float64), a.shape[0] * a.shape[1]
    hist = [cv2.calcHist([a], [c], None, [256], [0, 256]).ravel().astype(np.float64) for c in range(a.shape[2])]
    out = []
    for v in hist:
        cum = v.cumsum()
        lo, hi = (float(np.searchsorted(cum, n * part / 100)) for part in (clip, 100 - clip))
        out.append((x - lo) * (255.0 / (max(hi, lo + 20) - lo)))
    # barevný nádech: srovnat průměr kanálů k šedé jen zčásti (staré fotky mají být teplé, ne neutrální)
    mean = [float((o * v).sum()) / n for o, v in zip(out, hist)]
    out = [np.clip(x * (1 - mix) + (o + (sum(mean) / len(mean) - m) * .35) * mix, 0, 255) for o, m in zip(out, mean)]
    # mírná gama podle průměrného jasu (tmavé fotky zesvětlit, přepálené nechat)
    light = sum(float((o * v).sum()) / n for o, v in zip(out, hist)) / len(out) / 255
    if light < 0.42:
        out = [255 * (o / 255) ** (0.85 + 0.35 * light) for o in out]
    curve = np.clip(np.stack(out, axis=1), 0, 255).astype(np.uint8)
    res = cv2.LUT(a, curve[None]) if a.shape[2] == 3 else curve[:, 0][a[..., 0]]
    return Image.fromarray(_calm(cv2, np, res, den, tell) if den else res)


def _calm(cv2, np, a, den, tell):
    """Odšumění po pruzích s přesahem, aby šlo hlásit průběh a přerušit ho."""
    out, step, pad = np.empty_like(a), max(64, int(6e5 / a.shape[1])), 14
    for y in range(0, a.shape[0], step):
        if tell is not None and tell(y / a.shape[0]) is False:
            return a
        top, end = max(0, y - pad), min(a.shape[0], y + step + pad)
        part = np.ascontiguousarray(a[top:end])
        done = cv2.fastNlMeansDenoisingColored(part, None, den, den, 7, 21) if a.ndim == 3 else cv2.fastNlMeansDenoising(part, None, den, 7, 21)
        out[y:min(a.shape[0], y + step)] = done[y - top:y - top + step]
    return out


# ---------- uložení ----------
def out_name(scan_path, i, fmt='png', folder=None, page=0):
    """Jméno výsledku: Sken_foto01.png, u skenu s více stranami Sken_s02_foto01.png."""
    d, n = os.path.split(scan_path)
    stem = os.path.splitext(n)[0] + (f'_s{page:02d}' if page else '')
    return os.path.join(folder or d, f'{stem}_foto{i:02d}.{FORMATY[fmt][1]}')


def free_name(scan_path, i, fmt='png', folder=None, page=0):
    """První volné jméno od čísla i: (cesta, číslo). Obsazené je i tehdy, když se soubor liší jen příponou."""
    while any(os.path.exists(out_name(scan_path, i, f, folder, page)) for f in FORMATY):
        i += 1
    return out_name(scan_path, i, fmt, folder, page), i


def save(pil, path, fmt='png', src=None, about=None):
    """PNG a TIFF bezztrátově, JPEG 95 % 4:4:4. Hustotu bodů a barevný profil bere z `src` (sken), popis a datum z `about`
    (viz `popis.facts`)."""
    info = {k: src.info[k] for k in ('dpi', 'icc_profile') if src is not None and src.info.get(k)}
    pil.info = {**{k: v for k, v in pil.info.items() if k in photoinfo.FACTS}, **info, **(about or {})}
    opts = {'jpeg': {'quality': 95, 'subsampling': '4:4:4'}, 'tiff': {'compression': 'tiff_lzw'}}.get(fmt, {})
    saveimg.save(pil, path, FORMATY[fmt][0], opts)
    return path
