"""Kolmé přívody: vodorovný nebo svislý přívod, který by posun součástky zešikmil, se posune celý, nebo se zalomí.

`Wires` vznikne na začátku tažení a pro každou polohu myši opraví, co vrátil `vekedit.move`. Pořadí pokusů: konec přívodu
sklouzne po čáře, na které leží; přívod se posune celý i s rohem, odbočkami a tečkami; dostane zalomení.
"""
from collections import defaultdict
from dataclasses import replace

from . import vekgeo as geo
from .vekedit import EPS, attached, move, touch

SLOPE = .035                                                     # sklon, do kterého je čára ještě vodorovná nebo svislá
OPEN = ('cara', 'lomena')


def axis(a, b):
    """0 = vodorovně, 1 = svisle, None = šikmo nebo příliš krátké."""
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    if max(dx, dy) <= EPS:
        return None
    return 0 if dy <= SLOPE * dx else 1 if dx <= SLOPE * dy else None


def _at(ax, along, across):
    return (along, across) if ax == 0 else (across, along)


def _shift(p, ax, v):
    """Posun bodu napříč k ose `ax`."""
    return (p[0], p[1] + v) if ax == 0 else (p[0] + v, p[1])


def _on(p, a, b):
    return geo.dist(p, geo.on_segment(p, a, b)) <= EPS


def _tidy(pts):
    """Bez zdvojených bodů a bodů uprostřed rovného vodorovného nebo svislého úseku."""
    out = [pts[0]]
    for p in pts[1:]:
        if geo.dist(p, out[-1]) <= EPS:
            continue
        while len(out) > 1 and any(abs(out[-2][k] - out[-1][k]) <= 1e-6 >= abs(out[-1][k] - p[k]) for k in (0, 1)):
            out.pop()
        out.append(p)
    return out if len(out) > 1 else pts[:2]


class Near:
    """Mřížka přes výkres: tvary poblízku, aby se ve velkém výkresu pro každý přívod neprocházelo všechno."""

    def __init__(self, d):
        self.step, self.cells = max(*d.size, 1) / 48, defaultdict(list)
        for s in d.shapes.values():
            for c in self._cells(geo.bbox(s)):
                self.cells[c].append(s)

    def _cells(self, b):
        x0, y0, x1, y1 = (int(v // self.step) for v in (b[0] - 3, b[1] - 3, b[2] + 3, b[3] + 3))
        return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]

    def at(self, box):
        return {s.id: s for c in self._cells(box) for s in self.cells.get(c, ())}.values()


def shift(d, ids, dx, dy, detach=False, square=True):
    """Posun výběru: bez přívodů (`detach`), s natažením přívodů, nebo tak, aby přívody zůstaly rovné (`square`)."""
    return Wires(d, ids).move(dx, dy) if square and not detach else move(d, ids, dx, dy, detach)


class Wires:
    def __init__(self, d, ids):
        self.d = d
        self.ids = {i for i in ids if i in d.shapes and d.editable(d.shapes[i])}
        self._hold, self._rest, self.near = {}, {}, Near(d)
        links = attached(d, self.ids)
        self.leads = {z for z, n, _, _ in links if self._lead(d.shapes[z], n)}
        self.links = [(z, n, s, how) for z, n, s, how in links
                      if (self._mine(z, s) if n == 'stred' else z not in self.leads or self._lead(d.shapes[z], n))]
        self.held = defaultdict(list)                            # číslo tvaru → jeho spoje s vybranými
        for q in self.links:
            self.held[q[0]].append(q)

    def _mine(self, i, s):
        """Patří tečka spoje k vybranému tvaru `s`? Když leží přesněji na drátu, který se nehýbe, zůstane na něm."""
        p = self.d.shapes[i].pts[0]
        near = geo.nearest(self.d.shapes[s], *p)[0]
        return near <= EPS or all(geo.nearest(w, *p)[0] >= near for w in self.near.at((*p, *p))
                                  if w.id not in self.ids and w.id != i and w.kind in ('cara', 'lomena', 'oblouk'))

    # ---------- co na čem drží ----------
    def hold(self, i):
        """Co drží na tvaru `i`: [(tvar, který jeho bod, místo)]; vybrané tvary se nepočítají."""
        if i not in self._hold:
            q = attached(self.d, {i}, self.near.at(geo.bbox(self.d.shapes[i])))
            q = [(self.d.shapes[w], n) for w, n, _, _ in q if w not in self.ids]
            self._hold[i] = [(w, n, w.pts[0 if n == 'stred' else n]) for w, n in q]
        return self._hold[i]

    def rest(self, i, n):
        """Na čem leží koncový bod `n` čáry `i`: [(tvar, jak)]; vybrané tvary a tečky spojů se nepočítají."""
        if (i, n) not in self._rest:
            p = self.d.shapes[i].pts[n]
            q = [(w, touch(w, p)) for w in self.near.at((*p, *p))
                 if w.id != i and w.id not in self.ids and w.kind != 'text' and not (w.kind == 'kruh' and w.fill)]
            self._rest[i, n] = [(w, how) for w, how in q if how is not None]
        return self._rest[i, n]

    # ---------- oprava ----------
    def move(self, dx, dy):
        one = self.d.shapes[next(iter(self.ids))] if len(self.ids) == 1 else None
        return self.fix(move(self.d, self.ids, dx, dy, links=self.links), one is not None and one.kind in OPEN and not one.closed)

    def fix(self, plain, slip=False):
        """`plain` = co změnila úprava bez ohledu na sklon. `slip` = konec přívodu smí klouzat po čáře, na které leží
        (posun zdi podél ní, změna velikosti krabičky). Kde by se opravou něco odpojilo, zkusí se další, nakonec platí `plain`."""
        out = dict(plain)
        todo = [(z, n, s, how) for z, n, s, how in self.links if z in out and self._lead(self.d.shapes[z], n)]
        for _pass in range(2):                                   # podruhé to, čemu poprvé překážel jiný přívod
            left = []
            for z, n, s, how in todo:
                old = self.d.shapes[z]
                pts, new = (q.pts if n == 0 else q.pts[::-1] for q in (old, plain[z]))
                if out[z] is not plain[z]:
                    continue
                for fixed in self._ways(out, plain, old, n, pts, new, s, how, slip):
                    if self._lost(fixed, out, fixed) <= self._lost(fixed, out):
                        out.update(fixed)
                        break
                else:
                    left.append((z, n, s, how))
            todo = left
        return {i: q for i, q in out.items() if i in self.ids or q != self.d.shapes[i]}

    @staticmethod
    def _lead(z, n):
        return z.kind in OPEN and not z.closed and n in (0, len(z.pts) - 1)

    def _ways(self, out, plain, old, n, pts, new, s, how, slip):
        """Možné opravy jednoho přívodu od nejhezčí. Nic = přívod je v pořádku nebo byl šikmý už předtím."""
        p, p1 = pts[0], new[0]
        ax = axis(p, pts[1])
        if new[-1] != pts[-1]:                                   # oba konce drží na vybraném: jde celý
            a, b = (p1[k] - p[k] for k in (0, 1))
            if len(pts) > 2 and geo.dist((new[-1][0] - a, new[-1][1] - b), pts[-1]) <= EPS:
                yield {old.id: geo.move(old, a, b)}
            return
        v = p1[1 - ax] - p[1 - ax] if ax is not None else 0
        if abs(v) <= 1e-6:
            if len(_tidy(new)) < len(new):                       # součástka dojela až k rohu, úsek má nulovou délku
                yield {old.id: self._shape(old, n, new)}
            return
        if slip and isinstance(how, tuple):
            a, b = geo.segments(plain[s])[how[0]]
            w = b[1 - ax] - a[1 - ax]
            k = (p[1 - ax] - a[1 - ax]) / w if abs(w) > EPS else -1
            if -1e-6 <= k <= 1 + 1e-6:
                yield {old.id: geo.set_point(old, n, *_at(ax, a[ax] + k * (b[ax] - a[ax]), p[1 - ax]))}
        whole = self._slide(out, old, n, pts, ax, p1, v)
        if whole:
            yield whole
        yield self._bend(old, n, pts, ax, p1, 4)
        yield self._bend(old, n, pts, ax, p1, 0)

    def _slide(self, out, z, n, pts, ax, p1, v):
        """Celý první úsek přívodu se posune o `v` napříč, co na něm drží, jde s ním. None = něco by se zešikmilo."""
        p, q = pts[:2]
        q1 = _shift(q, ax, v)
        if len(pts) > 2:
            r = pts[2]
            if axis(q, r) != 1 - ax or any(_on(at, q, r) and _on(at, q, q1) and not _on(at, p, q) for _, _, at in self.hold(z.id)):
                return None
        else:
            for w, how in self.rest(z.id, len(z.pts) - 1 - n):
                if how == 'konec' and w.kind in OPEN and not w.closed:
                    continue                                     # roh: řeší se níž, protože konec `w` drží na `z`
                if not isinstance(how, tuple) or w.closed:
                    return None                                  # součástka na druhém konci se nehýbe
                a, b = geo.segments(w)[how[0]]
                if axis(a, b) != 1 - ax or not _on(q1, a, b):
                    return None
        new = {}
        for w, i, at in self.hold(z.id):
            if not _on(at, p, q) or geo.dist(at, p) <= EPS:
                continue
            cur, at1 = new.get(w.id) or out.get(w.id, w), _shift(at, ax, v)
            if i == 'stred' or w.kind == 'kota':
                new[w.id] = geo.set_point(cur, i, *at1)
                continue
            if w.closed or cur.kind != w.kind or cur.pts[i] != at or w.id in self.leads:
                return None
            for j in (i - 1, i + 1):
                if 0 <= j < len(w.pts) and (axis(at, w.pts[j]) != 1 - ax or geo.dist(at1, cur.pts[j]) < 1):
                    return None
            free = [t for x, _, t in self.hold(w.id) if x.id != z.id and x.id not in self.held]
            if any(_on(t, at, at1) and geo.dist(t, at) > EPS for t in free):
                return None                                      # čára by se zkrátila pod svou vlastní odbočku
            new[w.id] = geo.set_point(cur, i, *at1)
        new[z.id] = self._shape(z, n, [p1, q1] + list(pts[2:]))
        return new

    def _bend(self, z, n, pts, ax, p1, short):
        """Zalomení mezi součástkou a nejbližší odbočkou (nebo druhým koncem úseku). Do `short` bodů se zalomí až v ní."""
        p, q = pts[:2]
        way = 1 if q[ax] > p[ax] else -1
        stops = [at[ax] for _, _, at in self.hold(z.id) if _on(at, p, q) and geo.dist(at, p) > EPS]
        near = min(stops + [q[ax]], key=lambda u: way * (u - p[ax]))
        start = p1[ax] if way * (near - p1[ax]) > 0 else p[ax]
        m = round((start + near) / 2, 1) if abs(near - start) > short else near
        y = p[1 - ax] + (m - p[ax]) / (q[ax] - p[ax]) * (q[1 - ax] - p[1 - ax])
        return {z.id: self._shape(z, n, [p1, _at(ax, m, p1[1 - ax]), _at(ax, m, y)] + list(pts[1:]))}

    @staticmethod
    def _shape(z, n, pts):
        pts = _tidy(pts)
        return replace(z, kind='cara' if len(pts) == 2 else 'lomena', pts=tuple(pts if n == 0 else pts[::-1]))

    def _lost(self, who, out, fixed=()):
        """Které spoje tvarů `who` by se rozpojily: {(čára nebo tečka, který konec, tvar, na kterém držela)}.
        Poloha tvarů je v `out`, opravy v `fixed` mají přednost."""
        def now(s):
            return fixed[s.id] if s.id in fixed else out.get(s.id, s)

        def off(s, w, n):
            p = now(w).pts[0 if n in (0, 'stred') else -1]
            return touch(now(s), p, max(EPS, .4 * w.r if n == 'stred' else 0) + .02) is None
        gone, at = set(), self.d.shapes
        for i in who:
            old = at[i]
            if i in self.ids:
                continue
            last = len(old.pts) - 1
            gone |= {(w.id, n, i) for w, n, _ in self.hold(i) if n in (0, 'stred', len(w.pts) - 1) and off(old, w, n)}
            if old.kind in OPEN and not old.closed:
                gone |= {(i, n, w.id) for n in (0, last) for w, _ in self.rest(i, n) if off(w, old, n)}
            gone |= {(i, n, s) for _, n, s, _ in self.held.get(i, ()) if n in (0, 'stred', last) and off(at[s], old, n)}
        return gone
