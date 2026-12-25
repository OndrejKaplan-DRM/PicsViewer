"""Výkres z vektorů: geometrie tvarů, kroky změn, vrácení jedné změny, měřítko, výkres z rozpoznaného obrázku."""
import math
from dataclasses import replace

import pytest

from picsviewer.core import vekedit, vekgeo as geo, vektor
from picsviewer.core.vektor import Drawing, Shape


def line(x1, y1, x2, y2, **k):
    return Shape('cara', ((x1, y1), (x2, y2)), **k)


def test_uhel_a_delka_jako_v_cadu():
    assert geo.angle((0, 0), (10, 0)) == 0
    assert geo.angle((0, 0), (0, -10)) == 90                     # nahoru na obrazovce
    x, y = geo.polar((5, 5), 10, 90)
    assert (x, y) == pytest.approx((5, -5))
    assert geo.length(line(0, 0, 3, 4)) == 5
    assert geo.length(Shape('kruh', ((0, 0),), r=2)) == pytest.approx(4 * math.pi)
    sq = Shape('lomena', ((0, 0), (4, 0), (4, 3), (0, 3)), closed=True)
    assert (geo.length(sq), geo.area(sq)) == (14, 12)


def test_nejblizsi_bod_a_vypln():
    d, p = geo.nearest(line(0, 0, 10, 0), 4, 3)
    assert (d, p) == (3, (4, 0))
    ring = Shape('kruh', ((0, 0),), r=5)
    assert geo.nearest(ring, 0, 2)[0] == 3
    assert geo.nearest(Shape('kruh', ((0, 0),), r=5, fill='#000'), 0, 2)[0] == 0
    arc = Shape('oblouk', ((0, 0),), r=5, a0=0, a1=90)           # čtvrtina vpravo dole (osa y míří dolů)
    assert geo.nearest(arc, 5, 5)[0] == pytest.approx(math.hypot(5, 5) - 5)
    assert geo.nearest(arc, -5, 0)[0] == pytest.approx(math.hypot(5, 5))


def test_pruseciky():
    a = line(0, 0, 10, 10)
    assert geo.crossings(a, line(0, 10, 10, 0)) == [pytest.approx((5, 5))]
    assert geo.crossings(a, line(20, 0, 30, 10)) == []
    assert len(geo.crossings(line(-10, 0, 10, 0), Shape('kruh', ((0, 0),), r=5))) == 2
    assert geo.crossings(line(-10, 0, 10, 0), Shape('oblouk', ((0, 0),), r=5, a0=-45, a1=45)) == [pytest.approx((5, 0))]
    c = geo.crossings(Shape('kruh', ((0, 0),), r=5), Shape('kruh', ((8, 0),), r=5))
    assert sorted(c) == [pytest.approx((4, -3)), pytest.approx((4, 3))]


def test_uchopy_a_zmeny_tvaru():
    s = geo.set_point(line(0, 0, 10, 0), 1, 10, 5)
    assert s.pts[1] == (10, 5)
    s = geo.set_point(line(0, 0, 10, 0), 'stred', 5, 5)
    assert s.pts == ((0, 5), (10, 5))
    arc = Shape('oblouk', ((0, 0),), r=5, a0=0, a1=90)
    assert geo.set_point(arc, 'konec', -7, 0).a1 == pytest.approx(180)
    assert geo.set_point(arc, 'zacatek', 0, -7).a0 == pytest.approx(-90)
    k = Shape('kota', ((0, 0), (10, 0)))
    k = geo.set_point(k, 'odsun', 5, -8)
    assert k.off == pytest.approx(8) and geo.dim_line(k)[0] == pytest.approx((0, -8))
    r = geo.rotate(line(0, 0, 10, 0), 0, 0, 90)
    assert r.pts[1] == pytest.approx((0, -10))                   # proti směru hodin = nahoru
    end = geo.arc_ends(geo.rotate(arc, 0, 0, 90))[0]
    assert end == pytest.approx((0, -5))
    m = geo.mirror(arc, at=0)
    assert sorted(geo.arc_ends(m)) == [pytest.approx((-5, 0)), pytest.approx((0, 5))]
    assert geo.scale(arc, 0, 0, 2).r == 10


def test_kroky_zpet_a_znovu():
    d = Drawing(100, 100)
    with d.step('Nakreslena čára') as k:
        a = k.put(line(0, 0, 10, 0))
    assert a.id and d.dirty and d.mark(a) == 'nove'
    with d.step('Posun') as k:
        k.put(geo.move(d.shapes[a.id], 5, 5))
    with d.step('Smazáno') as k:
        k.remove(a.id)
    assert not d.shapes
    d.undo(), d.undo()
    assert d.shapes[a.id] == a
    d.redo()
    assert d.shapes[a.id].pts[0] == (5, 5)
    with d.step('Nic se nezměnilo') as k:
        k.put(d.shapes[a.id])
    assert [c.text for c in d.changes] == ['Nakreslena čára', 'Posun'] and len(d.undone) == 1


def test_chyba_uprostred_kroku_vykres_neponici():
    d = Drawing(100, 100)
    with d.step('A') as k:
        a = k.put(line(0, 0, 10, 0))
    with pytest.raises(RuntimeError), d.step('B') as k:
        k.remove(a.id)
        k.put(line(1, 1, 2, 2))
        raise RuntimeError
    assert list(d.shapes.values()) == [a] and len(d.changes) == 1


def test_posun_sipkami_je_jeden_krok_ale_ne_pres_ulozeni():
    d = Drawing(100, 100)
    with d.step('A') as k:
        a = k.put(line(0, 0, 10, 0))
    for _ in range(3):
        with d.step('Posun šipkami', merge=True) as k:
            k.put(geo.move(d.shapes[a.id], 1, 0))
    assert len(d.changes) == 2 and d.shapes[a.id].pts[0] == (3, 0)
    d.set_saved()
    assert not d.dirty
    with d.step('Posun šipkami', merge=True) as k:
        k.put(geo.move(d.shapes[a.id], 1, 0))
    assert d.dirty and len(d.changes) == 3
    d.undo()
    assert not d.dirty and d.shapes[a.id].pts[0] == (3, 0)


def test_vraceni_jedne_starsi_zmeny_necha_novejsi():
    d = Drawing(100, 100)
    with d.step('Dvě čáry') as k:
        a, b = k.put(line(0, 0, 10, 0)), k.put(line(0, 20, 10, 20))
    with d.step('Posun první') as k:
        k.put(geo.move(a, 0, 5))
    old = d.changes[-1]
    with d.step('Posun druhé') as k:
        k.put(geo.move(b, 0, 7))
    assert d.later(old) == []
    d.revert(old)
    assert d.shapes[a.id] == a and d.shapes[b.id].pts[0] == (0, 27)
    assert d.changes[-1].text == 'Vráceno: Posun první'
    d.undo()
    assert d.shapes[a.id].pts[0] == (0, 5)
    with d.step('Posun první podruhé') as k:
        k.put(geo.move(d.shapes[a.id], 1, 0))
    assert d.later(old) == [a.id]                                # vrácením by se ztratila pozdější úprava


def test_meritko_podle_zname_delky():
    d = Drawing(100, 100)
    with d.step('A') as k:
        a = k.put(line(0, 0, 0, 50))
    assert d.label(50) == '50 b'
    d.calibrate(a, 1250, 'mm')
    assert d.per_px == 25 and d.label(50) == '1250 mm' and d.pixels(25) == 1
    d.undo()
    assert d.per_px == 0
    with pytest.raises(ValueError):
        d.calibrate(a, 0, 'mm')
    assert vektor.number('1 250,5') == 1250.5
    assert [vektor.fmt(v) for v in (1250.4, 12.0, .125, -.001, 100.25)] == ['1250', '12', '0,12', '0', '100,2']


def test_spojene_konce_a_odbocky():
    d = Drawing(100, 100)
    with d.step('T') as k:
        a = k.put(line(0, 0, 100, 0))
        b = k.put(line(100, 0, 100, 50))
        c = k.put(line(25, 0, 25, 40))
    assert sorted(d.joined((100, 0))) == [(a.id, 1), (b.id, 0)]
    assert d.resting(a) == [(c.id, 0, .25)]
    d.layer(a.layer).locked = True
    assert d.joined((100, 0)) == []


def test_skupina_vrstvy_a_balicek():
    d = Drawing(100, 100)
    with d.step('A') as k:
        a = k.put(line(0, 0, 1, 1, group=3))
        b = k.put(line(0, 0, 2, 2, group=3, layer='Rozvody', note='ověřit'))
    assert d.group_of({a.id}) == {a.id, b.id}
    d.layer('Rozvody').visible = False
    assert d.visible() == [a] and not d.editable(b)
    assert vektor.unpack(vektor.pack(b)) == b
    assert vektor.pack(a) == {'kind': 'cara', 'pts': [[0, 0], [1, 1]], 'id': a.id, 'group': 3}


@pytest.fixture(scope='module')
def nakres():
    """Pravoúhlý nákres: rámeček, svislá příčka, kroužek a tečka."""
    from PIL import Image, ImageDraw
    im = Image.new('L', (900, 700), 255)
    q = ImageDraw.Draw(im)
    q.rectangle((100, 100, 800, 600), outline=0, width=5)
    q.line((400, 100, 400, 600), fill=0, width=5)
    q.ellipse((550, 250, 700, 400), outline=0, width=4)
    q.ellipse((230, 330, 250, 350), fill=0)
    return im


def test_vykres_z_obrazku(nakres):
    from picsviewer.core import vektorizace
    d = vektor.from_trace(vektorizace.trace(nakres), 'nakres.png', 300)
    kinds = [s.kind for s in d.shapes.values()]
    assert kinds.count('cara') == 1 and kinds.count('lomena') == 1 and kinds.count('kruh') == 2, kinds
    frame = next(s for s in d.shapes.values() if s.kind == 'lomena')          # obvod je jeden tvar, příčka zůstala čárou
    assert geo.is_rect(frame) and abs(geo.area(frame) / (695 * 495) - 1) < .02
    ring = next(s for s in d.shapes.values() if s.kind == 'kruh' and not s.fill)
    dot = next(s for s in d.shapes.values() if s.fill)
    assert abs(ring.r - 73.5) < 1 and geo.dist(ring.pts[0], (625, 325)) < 1.5
    assert abs(dot.r - 10) < 1.5
    wall = next(s for s in d.shapes.values() if s.kind == 'cara')
    assert all(geo.nearest(frame, *p)[0] < .01 for p in wall.pts)             # příčka na obvod přesně navazuje
    assert not d.dirty and all(d.mark(s) == '' for s in d.shapes.values())


def test_uzavreny_obrys_jen_kdyz_v_rozich_nic_jineho_nekonci():
    q = [(0, 0), (100, 0), (100, 60), (0, 60)]
    box = [replace(line(*(q[i] + q[(i + 1) % 4])), id=i + 1) for i in range(4)]
    box[2] = replace(box[2], pts=box[2].pts[::-1])                            # na směru čar nezáleží
    path = geo.loops(box)
    assert len(path) == 1 and [s.pts[n] for s, n in path[0]] == q
    assert geo.loops(box + [replace(line(100, 60, 200, 60), id=9)]) == []     # do rohu vede další čára: jako u parcel nechat
    assert len(geo.loops(box + [replace(line(100, 30, 200, 30), id=9)])) == 1  # přívod doprostřed strany nevadí
    assert geo.loops(box[:3]) == []


# ---------- úpravy (vekedit) ----------
@pytest.fixture()
def rohy():
    """Čtverec ze čtyř čar, odbočka z horní hrany a čára končící na kružnici."""
    d = Drawing(300, 300)
    with d.step('A') as k:
        for a, b in (((0, 0), (100, 0)), ((100, 0), (100, 100)), ((100, 100), (0, 100)), ((0, 100), (0, 0)), ((25, 0), (25, -40))):
            k.put(line(*a, *b))
        k.put(Shape('kruh', ((200, 50),), r=20))
        k.put(line(100, 50, 180, 50))
    return d


def test_roh_a_odbocka_drzi_pohromade(rohy):
    n = vekedit.grip(rohy, 1, 1, 200, 20)                        # pravý horní roh jinam
    assert n[1].pts == ((0, 0), (200, 20)) and n[2].pts == ((200, 20), (100, 100))
    assert n[5].pts[0] == pytest.approx((50, 5)) and set(n) == {1, 2, 5}        # odbočka zůstala ve čtvrtině hrany
    assert set(vekedit.grip(rohy, 1, 1, 200, 20, detach=True)) == {1}
    n = vekedit.move(rohy, {1}, 0, -10)
    assert set(n) == {1, 2, 4, 5} and n[2].pts == ((100, -10), (100, 100)) and n[4].pts == ((0, 100), (0, -10))
    n = vekedit.grip(rohy, 6, 'polomer', 230, 50)
    assert n[6].r == 30 and n[7].pts[1] == pytest.approx((170, 50))
    n = vekedit.move(rohy, {6}, 5, 5)
    assert n[7].pts == ((100, 50), (185, 55))


def test_orez_protazeni_rozdeleni_a_spojeni(rohy):
    d = Drawing(300, 300)
    with d.step('A') as k:
        a = k.put(line(0, 50, 200, 50))
        k.put(line(50, 0, 50, 100))
        k.put(line(150, 0, 150, 100))
        s = k.put(line(60, 80, 100, 80))
    n = vekedit.trim(d, a.id, 100, 50)
    assert n[a.id].pts == ((0, 50), (50, 50)) and [q.pts for i, q in n.items() if i != a.id] == [((150, 50), (200, 50))]
    assert vekedit.trim(d, a.id, 20, 50)[a.id].pts == ((50, 50), (200, 50))
    assert vekedit.trim(d, s.id, 80, 80) == {s.id: None}
    assert vekedit.extend(d, s.id, 95, 80)[s.id].pts[1] == pytest.approx((150, 80))
    assert vekedit.extend(d, a.id, 190, 50) == {}
    n = vekedit.split(d, a.id, 30, 52)
    assert n[a.id].pts == ((0, 50), (30, 50)) and len(n) == 2
    with d.step('Rozděleno') as k:
        vekedit.put(k, n)
    n = vekedit.join(d, set(n))
    assert [q.pts for q in n.values() if q] == [((0, 50), (200, 50))] and list(n.values()).count(None) == 1
    n = vekedit.join(rohy, {1, 2, 3, 4})
    sq = next(q for q in n.values() if q)
    assert sq.kind == 'lomena' and sq.closed and geo.area(sq) == 10000
    assert vekedit.join(rohy, {1, 7}) == {}
    with rohy.step('Spojeno') as k:
        vekedit.put(k, n)
    parts = [q for q in vekedit.explode(rohy, {sq.id}).values() if q]
    assert len(parts) == 4 and sum(geo.length(q) for q in parts) == 400


def test_zarovnani_a_kopie():
    d = Drawing(300, 300)
    with d.step('A') as k:
        ids = [k.put(Shape('lomena', ((x, y), (x + 10, y), (x + 10, y + 10), (x, y + 10)), closed=True, group=g)).id
               for x, y, g in ((0, 0, 0), (17, 30, 0), (90, 60, 2), (100, 60, 2))]
    n = vekedit.align(d, ids, 'vlevo')
    assert [geo.bbox(n[i])[0] for i in ids] == [0, 0, 0, 10]     # skupina zůstala pohromadě
    n = vekedit.align(d, ids, 'vodorovne')
    assert [geo.bbox(n[i])[0] for i in ids] == [0, 45, 90, 100]
    c = vekedit.copies(d, [d.shapes[i] for i in ids], 5, 5)
    assert len(c) == 4 and not set(c) & set(ids) and sorted(s.group for s in c.values()) == [0, 0, 3, 3]
    n = vekedit.turn(d, ids[:1], 90)
    assert geo.bbox(n[ids[0]]) == pytest.approx((0, 0, 10, 10))
    assert geo.bbox(vekedit.resize(d, ids[:1], 2)[ids[0]]) == pytest.approx((-5, -5, 15, 15))
    assert vekedit.flip(d, ids[:1])[ids[0]].pts[0] == (10, 0)


def test_vrstva_a_tvary_se_vraceji_spolu():
    d = Drawing(100, 100)
    with d.step('A') as k:
        a = k.put(line(0, 0, 9, 0))
    layers = [vektor.Layer(vektor.MAIN), vektor.Layer('Rozvody', '#0000ff')]
    with d.step('Přesun do nové vrstvy', layers=layers) as k:
        k.put(replace(a, layer='Rozvody'))
    layers[1].color = '#ff0000'                                  # cizí změna seznamu se výkresu nesmí dotknout
    assert d.layer('Rozvody').color == '#0000ff' and len(d.changes) == 2
    c = d.undo()
    assert d.layer('Rozvody') is None and d.shapes[a.id].layer == vektor.MAIN
    d.redo()
    assert d.shapes[a.id].layer == 'Rozvody' and d.layer('Rozvody')
    with d.step('Nová čára') as k:
        k.put(line(5, 5, 9, 9, layer='Rozvody'))
    assert d.later(c) == []
    d.revert(c)                                                  # vrstvu potřebuje novější čára, proto zůstane
    assert d.shapes[a.id].layer == vektor.MAIN and d.layer('Rozvody') is not None


def test_nove_rozpoznani_jde_vratit():
    from picsviewer.core import veksvg
    d = Drawing(100, 100)
    with d.step('A') as k:
        a = k.put(line(0, 0, 9, 0))
    d.origin = dict(d.shapes)
    with d.step('Nové rozpoznání', origin={7: line(1, 1, 2, 2, id=7)}, size=(50.0, 60.0)) as k:
        k.remove(a.id)
        k.put(line(1, 1, 2, 2, id=7))
    with d.step('Posun') as k:
        k.put(line(3, 3, 4, 4, id=7))
    e = veksvg.loads(veksvg.dumps(d))[0]
    assert [c.text for c in e.changes] == ['Posun'] and e.mark(e.shapes[7]) == 'zmenene'
    d.undo(), d.undo()
    assert d.size == (100, 100) and d.origin == {a.id: a} and list(d.shapes) == [a.id]


@pytest.fixture()
def soucastka():
    """Krabička s přívodem do levé a pravé strany; na levém přívodu je tečka spoje a svislá odbočka."""
    d = Drawing(500, 300)
    with d.step('A') as k:
        k.put(Shape('lomena', ((200, 80), (300, 80), (300, 120), (200, 120)), closed=True, w=2))
        k.put(line(50, 100, 200, 100))
        k.put(line(300, 100, 450, 100))
        k.put(Shape('kruh', ((120.5, 100.2),), r=5, fill='#000000'))
        k.put(line(120, 100, 120, 250))
    return d


def test_krabicka_se_hybe_i_s_privody(soucastka):
    d = soucastka
    n = vekedit.move(d, {1}, 0, 30)
    assert set(n) == {1, 2, 3} and n[2].pts == ((50, 100), (200, 130)) and n[3].pts == ((300, 130), (450, 100))
    n = vekedit.grip(d, 1, 2, 340, 160)                          # roh: obdélník zůstane obdélníkem, přívody drží na stranách
    assert n[1].pts == ((200, 80), (340, 80), (340, 160), (200, 160)) and geo.is_rect(n[1])
    assert n[2].pts[1] == (200, 120) and n[3].pts[0] == (340, 120)
    n = vekedit.grip(d, 1, ('usek', 1), 350, 55)                 # pravá strana jen vodorovně
    assert n[1].pts == ((200, 80), (350, 80), (350, 120), (200, 120)) and n[3].pts[0] == (350, 100) and 2 not in n
    assert not geo.is_rect(vekedit.grip(d, 1, 2, 340, 160, detach=True)[1])                 # Alt táhne jen jeden roh
    n = vekedit.resize(d, {1}, 2, (200, 80))
    assert n[1].pts[2] == (400, 160) and n[3].pts[0] == (400, 120) and n[2].pts[1] == (200, 120)
    n = vekedit.turn(d, {1}, 90)
    assert {(round(x), round(y)) for x, y in n[1].pts} == {(230, 50), (270, 50), (270, 150), (230, 150)}
    assert tuple(map(round, n[2].pts[1])) == (250, 150)          # levý přívod se otočil se stranou, na které drží
    assert geo.set_sides(d.shapes[1], 60, 20).pts == ((200, 80), (260, 80), (260, 100), (200, 100))


def test_tecka_spoje_jde_s_carou(soucastka):
    d = soucastka
    n = vekedit.move(d, {2}, 0, 40)
    assert n[4].pts[0] == (120.5, 140.2) and n[5].pts == ((120, 140), (120, 250))
    n = vekedit.grip(d, 2, 0, 50, 200)                           # otáčí se kolem krabičky, tečka i odbočka zůstanou na čáře
    assert geo.nearest(n[2], *n[4].pts[0])[0] < 1e-6 and geo.nearest(n[2], *n[5].pts[0])[0] < 1e-6
    assert set(vekedit.move(d, {2}, 0, 40, detach=True)) == {2}
