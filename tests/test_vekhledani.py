"""Hledání podobných míst ve výkresu podle vzoru: otočené, zrcadlené, jinak velké, nahrazení vzorem."""
import math
from dataclasses import replace

import pytest

from picsviewer.core import vekgeo as geo, vekhledani as hledani
from picsviewer.core.vektor import PAPER, Drawing, Layer, Shape

ZNACKA = (((0, 0), (60, 0), (60, 24), (0, 24)), ((60, 12), (80, 12), (80, 40)))       # krabička s hákem: nemá osu souměrnosti


def pridat(d, *shapes):
    out = [replace(s, id=d.new_id()) for s in shapes]
    d.shapes.update({s.id: s for s in out})
    return [s.id for s in out]


def polozit(d, x, y, uhel=0, zrcadlit=False, velikost=1.0, dalsi=()):
    """Přidá značku se středem v bodě (x, y); vrátí čísla jejích tvarů."""
    ids = []
    for n, pts in enumerate((*ZNACKA, *dalsi)):
        s = geo.scale(Shape('lomena', tuple((u - 40, v - 20) for u, v in pts), closed=n == 0), 0, 0, velikost)
        s = geo.mirror(s, at=0) if zrcadlit else s
        ids += pridat(d, geo.move(geo.rotate(s, 0, 0, uhel), x, y))
    return ids


@pytest.fixture()
def d():
    d = Drawing(1200, 900)
    pridat(d, Shape('cara', ((100, 700), (1100, 700))), Shape('kruh', ((900, 500),), r=40),
           Shape('lomena', ((600, 560), (700, 560), (700, 640), (600, 640)), closed=True))
    return d


def mista(hits, nejmin=.75):
    return sorted((round(q.at[0]), round(q.at[1])) for q in hits if q.score >= nejmin)


def blizko(a, b):
    return len(a) == len(b) and all(math.dist(p, q) < 6 for p, q in zip(a, b))


def test_najde_otocene_i_zrcadlove(d):
    vzor = polozit(d, 200, 200)
    polozit(d, 500, 200, uhel=90)
    polozit(d, 800, 200, uhel=180, zrcadlit=True)
    hits = hledani.find(d, hledani.from_shapes([d.shapes[i] for i in vzor]))
    assert blizko(mista(hits), [(500, 200), (800, 200)]), mista(hits)
    a, b = sorted((q for q in hits if q.score >= .75), key=lambda q: q.at)
    assert a.turn == 90 and not a.flip and b.flip


def test_sikmo_a_jinak_velke_jen_na_prani(d):
    vzor = [d.shapes[i] for i in polozit(d, 200, 200)]
    polozit(d, 500, 300, uhel=30)
    polozit(d, 850, 250, velikost=1.4)
    p = hledani.from_shapes(vzor)
    assert not mista(hledani.find(d, p), .8)
    assert blizko(mista(hledani.find(d, p, turns=hledani.EVERY), .8), [(500, 300)])
    assert blizko(mista(hledani.find(d, p, sizes=hledani.SIZES), .8), [(850, 250)])


def test_neco_navic_shodu_snizi(d):
    vzor = [d.shapes[i] for i in polozit(d, 200, 200)]
    polozit(d, 500, 200)
    polozit(d, 800, 200, dalsi=[((0, 0), (60, 24)), ((0, 24), (60, 0))])          # stejná značka, ale škrtnutá křížem
    q = {round(h.at[0], -2): h.score for h in hledani.find(d, hledani.from_shapes(vzor))}
    assert q[500] > .95 and q.get(800, 0) < q[500] - .1


def test_nahradit_vzorem(d):
    vzor = polozit(d, 200, 200)
    stare = polozit(d, 600, 300, uhel=90)
    p = hledani.from_shapes([d.shapes[i] for i in vzor])
    hits = [q for q in hledani.find(d, p) if q.score > .75]
    zmeny = hledani.swap(d, p, hits)
    assert all(zmeny[i] is None for i in stare) and not set(vzor) & set(zmeny)
    nove = [s for s in zmeny.values() if s is not None]
    assert len(nove) == 2 and len({s.group for s in nove}) == 1 and nove[0].group > 0
    b = geo.bounds(nove)
    assert math.dist(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), (600, 300)) < 1
    assert b[3] - b[1] > b[2] - b[0]                             # kopie stojí na výšku jako to, co nahradila


def test_skryte_linky_papiru_neprekazeji(d):
    vzor = polozit(d, 200, 200)
    polozit(d, 500, 200)
    d.layers.append(Layer(PAPER, visible=False))
    pridat(d, *(Shape('cara', ((0, y), (1200, y)), layer=PAPER) for y in range(20, 900, 20)))
    hits = hledani.find(d, hledani.from_box(d, 150, 170, 250, 230))
    assert vzor and blizko(mista(hits, .9), [(500, 200)])
    assert hledani.from_box(d, 300, 400, 400, 480) is None       # prázdné místo není vzor
