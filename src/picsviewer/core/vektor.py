"""Výkres z vektorů: tvary, vrstvy, měřítko, komentáře a seznam změn. Bez Qt; kreslí ho `ui/vykres/vekcanvas`, ukládá `veksvg`.

Tvar (`Shape`) je neměnná hodnota: úprava vždy vytvoří nový a starý zůstane v seznamu změn. Měnit výkres smí jen krok:
    with drawing.step('Posun čáry') as k:
        k.put(novy_tvar)            # přidat nebo nahradit
        k.remove(id)
Krok se zapíše do `changes`, jde vrátit (`undo`, `redo`) a jednotlivou starší změnu jde vrátit samostatně (`revert`).
"""
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, fields, replace

from . import vekgeo

KINDS = {'cara': 'čára', 'lomena': 'lomená čára', 'kruh': 'kružnice', 'oblouk': 'oblouk', 'text': 'text', 'kota': 'kóta',
         'poznamka': 'komentář'}
UNITS = {'mm': 1.0, 'cm': 10.0, 'm': 1000.0, 'km': 1e6}          # kolik milimetrů má jednotka
MAIN, THIN, THICK, ROUND, FULL, TEXT, DIMS, NOTES = ('Čáry', 'Tenké čáry', 'Silné čáry', 'Kružnice a oblouky', 'Plné tvary',
                                                     'Texty', 'Kóty', 'Komentáře')
PAPER = 'Linky papíru'                       # předtištěné linky a čtverečky, po rozpoznání skryté
KEEP = 1000                                                      # tolik posledních změn se ukládá do souboru
ASCENT = .95                                                     # účaří textu pod horním okrajem řádku (násobek výšky písma)


@dataclass(frozen=True)
class Shape:
    kind: str
    pts: tuple                      # čára a lomená: body; kružnice a oblouk: střed; text: levý horní roh; kóta: měřené body
    id: int = 0
    layer: str = MAIN
    w: float = 2.0                  # tloušťka v bodech
    color: str = ''                 # '' = barva vrstvy
    dash: tuple = ()                # (čárka, mezera)
    closed: bool = False
    fill: str = ''                  # '' = bez výplně
    r: float = 0.0
    a0: float = 0.0
    a1: float = 360.0
    text: str = ''
    size: float = 0.0               # výška písma
    rot: float = 0.0
    box_w: float = 0.0              # šířka textu na předloze
    cut: int = 0                    # obrysy písmen z předlohy (`Drawing.cuts`), kreslí se, dokud text nikdo nepřepsal
    off: float = 0.0                # odsun kótovací čáry
    note: str = ''                  # komentář k tvaru
    group: int = 0

    def __post_init__(self):
        object.__setattr__(self, 'pts', tuple((float(x), float(y)) for x, y in self.pts))
        object.__setattr__(self, 'dash', tuple(float(v) for v in self.dash))


_DEFAULT = {f.name: f.default for f in fields(Shape) if f.name not in ('kind', 'pts')}


def pack(s):
    """Tvar jako malý slovník: jen to, co se liší od výchozího."""
    d = {k: v for k, v in asdict(s).items() if k in ('kind', 'pts') or v != _DEFAULT[k]}
    d['pts'] = [[round(x, 3), round(y, 3)] for x, y in s.pts]
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()}


def unpack(d):
    return Shape(**{k: v for k, v in d.items() if k in _DEFAULT or k in ('kind', 'pts')})


@dataclass
class Layer:
    name: str
    color: str = '#000000'
    visible: bool = True
    locked: bool = False


@dataclass
class Change:
    text: str
    before: dict = field(default_factory=dict)                   # id → tvar před změnou (None = nebyl)
    after: dict = field(default_factory=dict)                    # id → tvar po změně (None = smazaný)
    meta: tuple = ()                                             # (před, po) pro měřítko a vrstvy
    t: float = field(default_factory=time.time)


class Step:
    """Rozdělaná změna; do výkresu píše hned, při chybě se vrátí."""

    def __init__(self, drawing):
        self.d, self.before, self.after = drawing, {}, {}

    def put(self, s):
        if not s.id:
            s = replace(s, id=self.d.new_id())
        self.before.setdefault(s.id, self.d.shapes.get(s.id))
        self.after[s.id] = self.d.shapes[s.id] = s
        self.d.need_layer(s.layer)
        return s

    def remove(self, i):
        if i in self.d.shapes:
            self.before.setdefault(i, self.d.shapes[i])
            self.after[i] = None
            del self.d.shapes[i]


class Drawing:
    def __init__(self, w, h):
        self.size = (float(w), float(h))
        self.shapes, self.layers = {}, [Layer(MAIN)]
        self.changes, self.undone = [], []
        self.origin = {}                                         # tvary po rozpoznání, proti nim se ukazují změny
        self.cuts = {}                                           # číslo → (výška, [[(x, y), …], …]) obrysy písma z předlohy
        self.unit, self.per_px = 'mm', 0.0                       # skutečná délka jednoho bodu; 0 = měřítko není nastavené
        self.dpi, self.source, self.skew = 0.0, '', 0.0
        self.saved = None                                        # poslední změna, která už je v souboru
        self._id = 0

    # ---------- tvary a vrstvy ----------
    def new_id(self):
        self._id = max(self._id, max(self.shapes, default=0)) + 1
        return self._id

    def layer(self, name):
        return next((q for q in self.layers if q.name == name), None)

    def need_layer(self, name):
        if self.layer(name) is None:
            self.layers.append(Layer(name, NOTE_COLOR if name == NOTES else '#000000'))

    def visible(self):
        hidden = {q.name for q in self.layers if not q.visible}
        return [s for s in self.shapes.values() if s.layer not in hidden]

    def editable(self, s):
        q = self.layer(s.layer)
        return q is None or q.visible and not q.locked

    def origin_cuts(self):
        """Nepřepsané texty z předlohy podle čísla obrysů (když uživatel svůj přepis smaže)."""
        return {s.cut: s for s in self.origin.values() if s.cut and not s.text}

    def habits(self):
        """Běžná tloušťka čáry a velikost písma výkresu: s nimi se kreslí nové tvary."""
        def middle(v, other):
            v = sorted(v)
            return v[len(v) // 2] if v else other
        w = middle([s.w for s in self.shapes.values() if s.kind == 'cara' and s.layer == MAIN], max(1.0, max(self.size) / 1000))
        h = middle([s.size * vekgeo.LINE_H / .716 if not s.text else s.size for s in self.shapes.values() if s.kind == 'text'],
                   max(self.size) / 70)
        return round(w, 1), round(h, 1)

    def group_of(self, ids):
        """Vybrané tvary a s nimi celé jejich skupiny."""
        ids = {i for i in ids if i in self.shapes}
        groups = {self.shapes[i].group for i in ids} - {0}
        return ids | {s.id for s in self.shapes.values() if s.group in groups}

    def joined(self, p, eps=.05):
        """Konce čar ležící v bodě p: [(id, index bodu)]."""
        return [(s.id, i) for s in self.shapes.values() if s.kind in ('cara', 'lomena') and self.editable(s)
                for i, q in enumerate(s.pts) if abs(q[0] - p[0]) <= eps and abs(q[1] - p[1]) <= eps]

    def resting(self, s, eps=.05):
        """Konce jiných čar, které končí uprostřed čáry s (odbočky): [(id, index, poloha 0–1)]."""
        if s.kind != 'cara':
            return []
        (x1, y1), (x2, y2) = s.pts
        ln2 = (x2 - x1) ** 2 + (y2 - y1) ** 2
        out = []
        for z in self.shapes.values():
            if z.id == s.id or z.kind not in ('cara', 'lomena') or not self.editable(z):
                continue
            for i in {0, len(z.pts) - 1}:
                x, y = z.pts[i]
                t = ((x - x1) * (x2 - x1) + (y - y1) * (y2 - y1)) / max(ln2, 1e-9)
                if 0 < t < 1 and vekgeo.dist((x, y), (x1 + t * (x2 - x1), y1 + t * (y2 - y1))) <= eps:
                    out.append((z.id, i, t))
        return out

    # ---------- změny ----------
    @contextmanager
    def step(self, text, merge=False, **meta):
        """Jedna vratná změna. `merge` = připojit k předchozí stejné, když je čerstvá (posun šipkami). `meta` = nové
        hodnoty měřítka, vrstev a podobně (`per_px`, `unit`, `layers`, `origin`…), které se vrátí spolu s tvary."""
        k, old, new = Step(self), {n: _copy(getattr(self, n)) for n in meta}, {n: _copy(v) for n, v in meta.items()}
        self._put({}, new)
        try:
            yield k
        except BaseException:
            self._put(k.before, old)
            raise
        for i in [i for i in k.after if k.before[i] == k.after[i]]:
            del k.before[i], k.after[i]
        if not k.after and old == new:
            return
        last = self.changes[-1] if self.changes else None
        if merge and last and last.text == text and set(last.after) == set(k.after) and time.time() - last.t < 1.5 \
                and last is not self.saved:
            last.after, last.t = k.after, time.time()
        else:
            self.changes.append(Change(text, k.before, k.after, (old, new) if old != new else ()))
        self.undone.clear()

    def set_meta(self, text, **values):
        """Změna měřítka nebo vrstev jako vratný krok."""
        with self.step(text, **values):
            pass

    def _put(self, state, meta=None):
        for i, s in state.items():
            if s is None:
                self.shapes.pop(i, None)
            else:
                self.shapes[i] = s
        for n, v in (meta or {}).items():
            setattr(self, n, _copy(v))

    def undo(self):
        if not self.changes:
            return None
        c = self.changes.pop()
        self._put(c.before, c.meta[0] if c.meta else None)
        self.undone.append(c)
        return c

    def redo(self):
        if not self.undone:
            return None
        c = self.undone.pop()
        self._put(c.after, c.meta[1] if c.meta else None)
        self.changes.append(c)
        return c

    def later(self, change):
        """Co z této změny se od té doby změnilo znovu (pozdější úprava by se vrácením ztratila): čísla tvarů a jména hodnot."""
        meta = change.meta[1] if change.meta else {}
        return [i for i, s in change.after.items() if self.shapes.get(i) != s] + [n for n, v in meta.items() if getattr(self, n) != v]

    def revert(self, change):
        """Vrátí jednu starší změnu, novější ponechá. Sama je novým krokem, takže jde vrátit zpátky."""
        with self.step(f'Vráceno: {change.text}', **(change.meta[0] if change.meta else {})) as k:
            for i, s in change.before.items():
                k.remove(i) if s is None else k.put(s)
            for s in list(self.shapes.values()):                  # vrácením vrstev nesmí tvar přijít o tu svou
                self.need_layer(s.layer)

    @property
    def dirty(self):
        return (self.changes[-1] if self.changes else None) is not self.saved

    def set_saved(self):
        self.saved = self.changes[-1] if self.changes else None

    def mark(self, s):
        """Stav tvaru proti rozpoznání: '' beze změny, 'nove', 'zmenene'."""
        o = self.origin.get(s.id)
        return 'nove' if o is None else '' if o == s else 'zmenene'

    def removed(self):
        return [s for i, s in self.origin.items() if i not in self.shapes]

    # ---------- měřítko ----------
    def calibrate(self, s, real, unit):
        """Nastaví měřítko tak, že tvar s měří `real` jednotek."""
        ln = vekgeo.length(s)
        if ln <= 0 or real <= 0:
            raise ValueError('Měřítko potřebuje čáru a délku větší než nula.')
        self.set_meta(f'Měřítko podle čáry: {fmt(real)} {unit}', per_px=real / ln, unit=unit)

    def real(self, px):
        """Délka v jednotkách výkresu (bez měřítka v bodech)."""
        return px * (self.per_px or 1.0)

    def pixels(self, value):
        return value / (self.per_px or 1.0)

    def unit_name(self):
        return self.unit if self.per_px else 'b'

    def label(self, px, digits=None):
        """Délka s jednotkou pro zobrazení."""
        return f'{fmt(self.real(px), digits)} {self.unit_name()}'

    def dim_text(self, s):
        return s.text or fmt(self.real(vekgeo.length(s)))


NOTE_COLOR = '#c07000'


def _copy(v):
    return [replace(q) for q in v] if isinstance(v, list) else dict(v) if isinstance(v, dict) else v


def fmt(v, digits=None):
    """Číslo česky: desetinná čárka, bez zbytečných nul."""
    if digits is None:
        digits = 0 if abs(v) >= 1000 else 1 if abs(v) >= 100 else 2
    t = f'{v:.{digits}f}'
    if '.' in t:
        t = t.rstrip('0').rstrip('.')
    return '0' if t == '-0' else t.replace('.', ',')


def many(n, one, few, lots):
    """Počet česky: 1 čára, 2 čáry, 5 čar."""
    return f'{n} {one if n == 1 else few if 2 <= n <= 4 else lots}'


def number(text):
    """Číslo napsané česky nebo anglicky ('1 250,5'); ValueError, když to číslo není."""
    return float(text.replace('\u00a0', '').replace(' ', '').replace(',', '.'))


def from_trace(t, source='', dpi=0.0):
    """Výkres z výsledku `vektorizace.trace`: vrstvy podle tloušťky a druhu, výchozí stav pro sledování změn."""
    d = Drawing(*t.size)
    d.source, d.dpi, d.skew = source, float(dpi or 0), t.skew
    main = _main_width(t)
    shapes = []
    for q in t.lines:
        name = THIN if q.w < .62 * main else THICK if q.w > 1.7 * main else MAIN
        shapes.append(Shape('cara', ((q.x1, q.y1), (q.x2, q.y2)), layer=name, w=round(max(q.w, .5), 2),
                            dash=tuple(round(v, 1) for v in q.dash)))
    for cx, cy, r, a, b, w in t.arcs:
        full = b - a >= vekgeo.WHOLE
        shapes.append(Shape('kruh' if full else 'oblouk', ((cx, cy),), layer=ROUND, r=r, a0=0.0 if full else a,
                            a1=360.0 if full else b, w=round(max(w, .5), 2)))
    for f in t.fills:
        if f[0] == 'kruh':
            shapes.append(Shape('kruh', ((f[1], f[2]),), layer=FULL, r=f[3], fill='#000000', w=0.0))
        else:
            shapes.append(Shape('lomena', tuple(f[1]), layer=FULL, closed=True, fill='#000000', w=0.0))
    for n, (x, y, w, h) in enumerate(t.texts, 1):
        glyphs, turn = t.glyphs[n - 1], t.turns[n - 1] if t.turns else 0
        if turn:                                                 # psané zdola nahoru: obrysy se uloží ve směru čtení
            glyphs, y, w, h = [[(h - v, u) for u, v in q] for q in glyphs], y + h, h, w
        d.cuts[n] = (float(h), glyphs)
        shapes.append(Shape('text', ((x, y),), layer=TEXT, size=round(h / vekgeo.LINE_H, 2), box_w=float(w), cut=n, rot=float(turn)))
    d.layers = [Layer(n) for n in (MAIN, THIN, THICK, ROUND, FULL, TEXT) if n == MAIN or any(s.layer == n for s in shapes)]
    if t.paper:
        d.layers.append(Layer(PAPER, '#7aa7d9', visible=False))
        shapes += [Shape('lomena' if len(p) > 2 else 'cara', tuple(map(tuple, p)), layer=PAPER, w=round(max(w, .5), 2)) for p, w in t.paper]
    for s in shapes:
        s = replace(s, id=d.new_id())
        d.shapes[s.id] = s
    _outlines(d)
    d.origin = dict(d.shapes)
    return d


def _outlines(d):
    """Uzavřené obrysy stejnou čarou udělá jedním tvarem: krabička součástky se pak vybere jedním kliknutím."""
    for path in vekgeo.loops([s for s in d.shapes.values() if s.kind == 'cara' and not s.dash and s.layer != PAPER]):
        w = sorted(s.w for s, _ in path)
        if w[-1] > 1.5 * w[0] or len({s.layer for s, _ in path}) > 1:
            continue
        first = path[0][0]
        for s, _ in path[1:]:
            del d.shapes[s.id]
        d.shapes[first.id] = replace(first, kind='lomena', pts=tuple(s.pts[n] for s, n in path), closed=True, w=w[len(w) // 2])


def _main_width(t):
    """Nejběžnější tloušťka podle délky čar."""
    ws = sorted((q.w, q.length) for q in t.lines)
    half, acc = sum(ln for _, ln in ws) / 2, 0.0
    for w, ln in ws:
        acc += ln
        if acc >= half:
            return w
    return t.stroke or 1.0
