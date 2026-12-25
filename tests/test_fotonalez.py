"""Hledání fotek na skenu (`core.fotonalez`): stránka alba, sklo skeneru, stín, prázdná stránka, přitažení rámečku a krok na další hranu."""
import numpy as np
import pytest
from PIL import Image

import alba
from picsviewer.core.fotonalez import Scene


def match(shots, truth):
    """Ke každé fotce její nález; žádný nález navíc."""
    out = [max(shots, key=lambda s, t=t: alba.kryje(s.quad, t)) for t in truth]
    assert len(shots) == len(truth) and len({id(s) for s in out}) == len(truth)
    return out


@pytest.mark.parametrize('color', [(188, 176, 152), (226, 220, 205), (52, 50, 48)], ids=['hneda', 'svetla', 'cerna'])
def test_stranka_alba(color):
    """Nalepené fotky se světlou oblohou se najdou všechny, popisky ani stránka samotná ne."""
    scan, truth = alba.stranka(color)
    for s, t in zip(match(Scene(scan).find(), truth), truth):
        assert alba.kryje(s.quad, t) > .94 and not s.whole


def test_sklo_skeneru_a_stin():
    """Rámeček končí na okraji fotky, ne na okraji stínu, který fotka vrhá na víko (stín je dole a vpravo)."""
    scan, truth = alba.sklo()
    for s, t in zip(match(Scene(scan).find(), truth), truth):
        assert max(abs(v) for v in alba.vedle(s.quad, t)) < 3.5, alba.vedle(s.quad, t)


@pytest.mark.parametrize('shade', [6, 9, 11])
def test_tmavy_podklad_a_siroky_stin(shade):
    """Šedé víko a široký měkký stín: rámeček končí na papíru, i když je konec stínu taky hrana. Tmavá zem na fotce bez okraje
    s nejširším stínem splývá, tam se to nežádá."""
    scan, truth = alba.sklo(shade, (112, 112, 114))
    for s, t in list(zip(match(Scene(scan).find(), truth), truth))[shade > 6:]:
        assert max(abs(v) for v in alba.vedle(s.quad, t)) < 3.5, alba.vedle(s.quad, t)


def test_zmenseny_sken_da_rohy_v_bodech_skenu():
    scan, truth = alba.sklo()
    small = scan.resize((scan.width // 2, scan.height // 2), Image.BOX)
    for s, t in zip(match(Scene(small, scan.size).find(), truth), truth):
        assert alba.kryje(s.quad, t) > .97


def test_jedina_fotka_pres_cely_sken():
    """Když je na skenu jen jedna fotka od kraje ke kraji, je to jeden rámeček, a ne kusy fotky."""
    shots = Scene(alba.krajina(1200, 850, 8)).find()
    assert len(shots) == 1 and shots[0].whole
    assert alba.kryje(shots[0].quad, ((0, 0), (1200, 0), (1200, 850), (0, 850))) > .97


@pytest.mark.parametrize('kind', ['prazdna', 'jednobarevna', 'drobna'])
def test_sken_bez_fotek(kind):
    im = {'prazdna': lambda: alba.papir(1000, 1400, (205, 195, 175)), 'jednobarevna': lambda: Image.new('RGB', (900, 700), (255, 255, 255)),
          'drobna': lambda: Image.new('L', (9, 7), 90)}[kind]()
    shots = Scene(im).find()
    assert len(shots) == 1 and shots[0].whole


def test_zastaveni_hledani():
    scan, _ = alba.sklo()
    seen = []
    assert Scene(scan).find(lambda quads: seen.append(len(quads)) or len(seen) < 2) is None
    assert len(seen) == 2


def test_nakresleny_ramecek_se_pritahne():
    """Obdélník od ruky, každá strana o kousek vedle: sedne na fotku, i když je fotka nakřivo."""
    scan, truth = alba.sklo()
    scene, rng = Scene(scan), np.random.default_rng(4)
    scene.find()
    for t in truth:
        lo, hi = np.min(t, axis=0), np.max(t, axis=0)
        for _ in range(4):
            a, b = lo + rng.uniform(-20, 20, 2), hi + rng.uniform(-20, 20, 2)
            got = scene.snap(((a[0], a[1]), (b[0], a[1]), (b[0], b[1]), (a[0], b[1])))
            assert alba.kryje(got.quad, t) > .97


def test_nakresleny_ramecek_mimo_hrany_zustane():
    scene = Scene(alba.papir(1000, 800, (205, 195, 175)))
    scene.find()
    q = ((200, 200), (600, 200), (600, 500), (200, 500))
    got = scene.snap(q)
    assert alba.kryje(got.quad, q) > .9 and max(got.sides) < .5


def test_krok_na_dalsi_hranu():
    """Fotka s bílým okrajem: krok dovnitř najde fotku bez okraje, krok ven se vrátí na papír."""
    scan = alba.papir(1200, 900, (60, 58, 55))
    inner = alba.krajina(560, 380, 2, sky=(150, 150, 150))
    outer = alba.polozit(scan, alba.s_okrajem(inner, 30), 600, 450, 1.0)
    scene = Scene(scan)
    found = scene.find()[0]
    assert alba.kryje(found.quad, outer) > .97
    less = scene.step(found.quad, out=False)
    area = lambda q: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1]))) / 2      # noqa: E731
    assert less is not None and abs(area(less.quad) / (560 * 380) - 1) < .04
    more = scene.step(less.quad, out=True)
    assert more is not None and alba.kryje(more.quad, outer) > .97
    assert scene.step(outer, out=True) is None                    # dál už jen prázdný papír


def test_fotka_pod_ukazatelem():
    """Smazaná fotka se klepnutím najde znovu; klepnutí na papír nebo na fotku, která už rámeček má, nic nepřidá."""
    scan, truth = alba.stranka()
    scene = Scene(scan)
    quads = [s.quad for s in match(scene.find(), truth)]
    x, y = np.mean(quads[2], axis=0)
    got = scene.at(x, y, [quads[0], quads[1], quads[3]])
    assert got is not None and alba.kryje(got.quad, truth[2]) > .94
    assert scene.at(x, y, quads) is None
    assert scene.at(820, 1010, quads) is None                     # mezi fotkami
