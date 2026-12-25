"""Kolmé přívody ve výkresu: při posunu součástky zůstanou dráty vodorovné a svislé a nic se neodpojí."""
import os
import random

import pytest

from picsviewer.core import vekedit, vekgeo as geo
from picsviewer.core.vekkolmo import Wires, axis
from picsviewer.core.vektor import Drawing, Shape


def line(x1, y1, x2, y2):
    return Shape('cara', ((x1, y1), (x2, y2)))


def box(x0, y0, x1, y1):
    return Shape('lomena', ((x0, y0), (x1, y0), (x1, y1), (x0, y1)), closed=True)


def dot(x, y):
    return Shape('kruh', ((x, y),), r=3, fill='#000000')


def drawing(**shapes):
    d = Drawing(400, 300)
    with d.step('Příprava') as k:
        ids = {n: k.put(s).id for n, s in shapes.items()}
    return d, ids


def moved(d, ids, who, dx, dy):
    """Posune tvary `who` a vrátí {jméno: body} po posunu."""
    out = Wires(d, {ids[n] for n in who.split()}).move(dx, dy)
    return {n: tuple((round(x, 2), round(y, 2)) for x, y in out.get(i, d.shapes[i]).pts) for n, i in ids.items()}


def odpor(**more):
    """Odpor mezi dvěma svislými dráty."""
    return drawing(levy=line(0, 0, 0, 100), pravy=line(200, 0, 200, 100), r=box(80, 45, 120, 55),
                   a=line(0, 50, 80, 50), b=line(120, 50, 200, 50), **more)


def test_privod_se_posune_cely_a_klouze_po_dratu():
    d, ids = odpor()
    q = moved(d, ids, 'r', 10, 20)
    assert q['a'] == ((0, 70), (90, 70)) and q['b'] == ((130, 70), (200, 70))
    assert q['levy'] == ((0, 0), (0, 100)) and q['r'][0] == (90, 65)


def test_za_koncem_dratu_se_privod_zalomi():
    d, ids = odpor()
    q = moved(d, ids, 'r', 0, 60)                                # svislý drát končí na 100, přívod by visel ve vzduchu
    assert q['a'][0] == (0, 50) and q['a'][-1] == (80, 110) and len(q['a']) == 4
    assert all(axis(*s) is not None for s in zip(q['a'], q['a'][1:]))


def test_s_privodem_jde_odbocka_i_tecka():
    d, ids = odpor(odb=line(40, 50, 40, 0), t1=dot(0, 50), t2=dot(40, 50))
    q = moved(d, ids, 'r', 0, 20)
    assert q['a'] == ((0, 70), (80, 70))
    assert q['odb'] == ((40, 70), (40, 0)) and q['t1'] == ((0, 70),) and q['t2'] == ((40, 70),)


def test_roh_ze_dvou_car():
    d, ids = drawing(r=box(80, 45, 120, 55), a=line(80, 50, 0, 50), dolu=line(0, 50, 0, 150), t=dot(0, 50))
    q = moved(d, ids, 'r', 5, 20)
    assert q['a'] == ((85, 70), (0, 70)) and q['dolu'] == ((0, 70), (0, 150)) and q['t'] == ((0, 70),)


def test_mezi_dvema_soucastkami_se_zalomi():
    d, ids = drawing(r=box(80, 45, 120, 55), a=line(40, 50, 80, 50), c=box(0, 40, 40, 60))
    q = moved(d, ids, 'r', 0, 20)
    assert q['a'][0] == (40, 50) and q['a'][-1] == (80, 70) and len(q['a']) == 4
    assert q['c'] == ((0, 40), (40, 40), (40, 60), (0, 60))


def test_privod_ke_kruznici():
    d, ids = drawing(z=Shape('kruh', ((100, 50),), r=20), a=line(0, 50, 80, 50), levy=line(0, 0, 0, 100))
    q = moved(d, ids, 'z', 0, 15)
    assert q['z'] == ((100, 65),) and q['a'] == ((0, 65), (80, 65))


def test_navrat_da_zase_rovnou_caru():
    d, ids = drawing(r=box(80, 45, 120, 55), a=line(40, 50, 80, 50), c=box(0, 40, 40, 60))
    with d.step('Tam') as k:
        for i, s in Wires(d, {ids['r']}).move(0, 20).items():
            k.put(s) if s is not None else k.remove(i)
    assert d.shapes[ids['a']].kind == 'lomena'
    q = moved(d, ids, 'r', 0, -20)
    assert q['a'] == ((40, 50), (80, 50))


def test_zed_posunuta_podel_sebe_nepohne_prickou():
    d, ids = drawing(zed=line(0, 0, 200, 0), pricka=line(50, 0, 50, 100))
    q = moved(d, ids, 'zed', 20, 0)
    assert q['pricka'] == ((50, 0), (50, 100))                   # dřív: spodek zůstal a příčka se zešikmila
    q = moved(d, ids, 'zed', 0, -10)
    assert q['pricka'] == ((50, -10), (50, 100))


def test_sikma_cara_se_natahne_jako_dosud():
    d, ids = drawing(r=box(80, 45, 120, 55), a=line(0, 0, 80, 50))
    assert moved(d, ids, 'r', 10, 20)['a'] == ((0, 0), (90, 70))


def test_obe_strany_vybrane_jdou_cele():
    d, ids = drawing(r=box(80, 45, 120, 55), a=line(40, 50, 80, 50), c=box(0, 40, 40, 60))
    q = moved(d, ids, 'r c', 7, 9)
    assert q['a'] == ((47, 59), (87, 59))


# ---------- náhodná schémata: nic se neodpojí a nic se nezešikmí ----------
def scheme(rnd):
    """Mřížka drátů, na nich součástky (krabička nebo kružnice), odbočky a tečky spojů."""
    d = Drawing(800, 600)
    xs, ys = sorted(rnd.sample(range(40, 760, 40), 4)), sorted(rnd.sample(range(40, 560, 40), 3))
    parts = []
    with d.step('Schéma') as k:
        for x in xs:
            k.put(line(x, ys[0], x, ys[-1]))
        for y in ys:
            for x0, x1 in zip(xs, xs[1:]):
                m, w = (x0 + x1) / 2, min(12, (x1 - x0) / 4)
                what = rnd.choice(('drat', 'krabicka', 'krabicka', 'kruznice', 'nic'))
                if what == 'nic':
                    continue
                if what == 'drat':
                    k.put(line(x0, y, x1, y))
                else:
                    k.put(line(x0, y, m - w, y))
                    k.put(line(m + w, y, x1, y) if rnd.random() < .7 else line(x1, y, m + w, y))
                    parts.append(k.put(box(m - w, y - 5, m + w, y + 5) if what == 'krabicka' else Shape('kruh', ((m, y),), r=w)).id)
                    if rnd.random() < .4 and x1 - x0 > 60:
                        b = (x0 + m - w) / 2
                        k.put(line(b, y, b, y + 17))
                        k.put(dot(b, y))
                if rnd.random() < .5:
                    k.put(dot(x0, y))
    return d, parts


def room(d, i):
    """O kolik smí součástka `i` doleva a doprava, než přejede přes odbočku nebo konec svého přívodu."""
    left, right = -1000, 1000
    for z, n, _, _ in vekedit.attached(d, {i}):
        if n == 'stred':
            continue
        at = d.shapes[z].pts[n][0]
        on = [d.shapes[z].pts[1 - n if n in (0, 1) and len(d.shapes[z].pts) == 2 else -1 - n][0]]
        on += [d.shapes[w].pts[0 if k == 'stred' else k][0] for w, k, _, _ in vekedit.attached(d, {z}) if w != i]
        for x in on:
            if x < at:
                left = max(left, x - at + 1)
            elif x > at:
                right = min(right, x - at - 1)
    return left, right


def crowded(d, i, dx, dy, j):
    """Dotkla by se součástka `i` po posunu jiné? Dvě součástky přes sebe nikdo nespojuje."""
    a, b = geo.bbox(geo.move(d.shapes[i], dx, dy)), geo.bbox(d.shapes[j])
    return a[0] - 4 < b[2] and b[0] < a[2] + 4 and a[1] - 4 < b[3] and b[1] < a[3] + 4


def joints(shapes):
    """Dvojice (tvar, jeho konec, tvar, na kterém leží)."""
    out = set()
    for z in shapes.values():
        for i, p, _ in vekedit._joints(z):
            if i not in (0, 'stred', len(z.pts) - 1) or z.closed:
                continue
            for s in shapes.values():
                if s.id != z.id and not (s.kind == 'kruh' and s.fill) and vekedit.touch(s, p, .07) is not None:
                    out.add((z.id, 0 if i in (0, 'stred') else -1, s.id))
    return out


@pytest.mark.parametrize('seed', range(int(os.environ.get('NAHODA_KOLMO', 60))))
def test_nahodne_schema_zustane_spojene_a_kolme(seed):
    rnd = random.Random(seed)
    d, parts = scheme(rnd)
    if not parts:
        return
    for _step in range(6):
        who = set(rnd.sample(parts, min(len(parts), rnd.choice((1, 1, 1, 2)))))
        dx, dy = rnd.choice((0, 3, -7, 15, -30)), rnd.choice((0, 5, -8, 21, -34, 60))
        free = [room(d, i) for i in who]
        dx = max(max(a for a, _ in free), min(min(b for _, b in free), dx))
        if any(crowded(d, i, dx * (i in who), dy * (i in who), j) for i in who for j in parts if j not in who):
            continue
        before = dict(d.shapes)
        out = Wires(d, who).move(dx, dy)
        after = {**before, **out}
        lost = joints(before) - joints(after)
        assert not lost, f'odpojilo se {lost} při posunu {who} o {dx}, {dy}'
        for i, s in out.items():
            if s.kind in ('cara', 'lomena') and i not in who:
                bad = [q for q in zip(s.pts, s.pts[1:]) if geo.dist(*q) > .1 and axis(*q) is None]
                assert not bad, f'zešikmil se {before[i].pts} → {s.pts} při posunu {who} o {dx}, {dy}'
        with d.step('Posun') as k:
            for s in out.values():
                k.put(s)


# ---------- tažení za konec a změna velikosti ----------
def fixed(d, ids, who, plain):
    out = Wires(d, {ids[who]}).fix(plain, slip=True)
    return {n: tuple((round(x, 2), round(y, 2)) for x, y in out.get(i, d.shapes[i]).pts) for n, i in ids.items()}


def test_prodlouzena_zed_necha_pricku_na_miste():
    d, ids = drawing(zed=line(0, 0, 200, 0), pricka=line(50, 0, 50, 100))
    q = fixed(d, ids, 'zed', vekedit.grip(d, ids['zed'], 1, 300, 0))
    assert q['zed'] == ((0, 0), (300, 0)) and q['pricka'] == ((50, 0), (50, 100))     # dřív se posunula na 75


def test_vetsi_krabicka_necha_privody_ve_stejne_vysce():
    d, ids = odpor()
    q = fixed(d, ids, 'r', vekedit.grip(d, ids['r'], 2, 130, 75))                     # pravý dolní roh dál a níž
    assert q['r'] == ((80, 45), (130, 45), (130, 75), (80, 75))
    assert q['a'] == ((0, 50), (80, 50)) and q['b'] == ((130, 50), (200, 50))


def test_roh_dvou_zdi_zustane_pravouhly():
    d, ids = drawing(dolu=line(0, 0, 0, 100), vpravo=line(0, 0, 200, 0), dalsi=line(200, 0, 200, 100))
    q = fixed(d, ids, 'vpravo', vekedit.grip(d, ids['vpravo'], 1, 230, 0))
    assert q['dalsi'] == ((230, 0), (230, 100)) and q['dolu'] == ((0, 0), (0, 100))
