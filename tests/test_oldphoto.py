"""Digitalizace starých fotek, jádro: rámeček a jeho úpravy, narovnaný výřez, bílý okraj, šetrná úprava, jména a paměť rámečků."""
import math
import os
import shutil

import numpy as np
import pytest
from PIL import Image

import alba
from picsviewer.core import oldphoto as O
from picsviewer.core import safeio
from picsviewer.core.fotonalez import Scene
from picsviewer.core.fotopamet import Memory, Saved, target

ROVNY = O.Frame(((100, 100), (500, 100), (500, 400), (100, 400)))


# ---------- rámeček ----------
def test_roh_drzi_smer_stran():
    f = ROVNY.tilted(7).with_corner(2, 560, 470)
    a, b, c, d = f.quad
    assert c == pytest.approx((560, 470)) and f.hand
    for u, v in ((np.subtract(b, a), np.subtract(d, a)), (np.subtract(c, b), np.subtract(b, a)), (np.subtract(d, c), np.subtract(c, b))):
        assert abs(np.dot(u, v)) < 1e-6 * np.hypot(*u) * np.hypot(*v)         # z obdélníku zůstal obdélník
    assert f.angle == pytest.approx(7)
    free = ROVNY.with_corner(2, 560, 470, free=True)
    assert free.quad == ((100, 100), (500, 100), (560, 470), (100, 400))      # s Ctrl se hne jen ten jeden


def test_strana_posun_a_natoceni():
    f = ROVNY.with_side(1, 550, 200)
    assert f.quad == ((100, 100), (550, 100), (550, 400), (100, 400))
    assert ROVNY.moved(10, -5).quad[0] == (110, 95)
    t = ROVNY.tilted(90)
    assert t.center == pytest.approx(ROVNY.center) and t.quad[0] == pytest.approx((450, 50))


def test_uprava_ramecek_nerozbije():
    """Strana přetažená přes protější, nebo roh přes střed: zůstane poslední dobrá podoba."""
    assert ROVNY.with_side(1, 90, 200).quad == ROVNY.quad
    assert ROVNY.with_corner(0, 600, 500).quad == ROVNY.quad
    assert ROVNY.with_corner(0, 520, 380, free=True).quad == ROVNY.quad
    assert min(ROVNY.with_side(2, 0, 113).size) >= O.SMALL


def test_ktery_ramecek_si_prohlednout():
    sure = O.Frame(ROVNY.quad, (1, 1, .9, 1))
    weak = O.Frame(ROVNY.quad, (1, .4, .9, .2))
    assert sure.doubt == '' and weak.doubt == 'pravý a levý okraj není zřetelný'
    assert weak.moved(1, 0).doubt == ''                           # co uživatel upravil sám, to nezpochybňovat
    assert 'celý' in O.Frame(ROVNY.quad, whole=True).doubt


def test_poradi_cteni():
    at = lambda x, y: O.box(x, y, x + 200, y + 150)               # noqa: E731
    four = [at(700, 420), at(100, 90), at(420, 100), at(80, 400)]
    assert [f.quad[0] for f in O.in_order(four, (1000, 700))] == [(100, 90), (420, 100), (80, 400), (700, 420)]
    album = [at(1500, 90), at(100, 100), at(1100, 420), at(110, 400), at(1090, 100)]        # rozevřené album: levá strana, pak pravá
    assert [f.quad[0][0] for f in O.in_order(album, (2000, 700))] == [100, 110, 1090, 1500, 1100]


# ---------- výřez ----------
def test_vyrez_je_rovny_a_bez_podkladu():
    """Fotka natočená o 5° se narovná na svůj rozměr a na kraji nezůstane proužek víka."""
    scan, truth = alba.sklo()
    found = O.frames(Scene(scan))
    assert len(found) == 2
    out = O.extract(scan, found[1])
    assert out.size == pytest.approx((520 + 48, 400 + 48), abs=8)
    a = np.asarray(out).astype(float)
    rim = np.concatenate([a[:2].reshape(-1, 3), a[-2:].reshape(-1, 3), a[:, :2].reshape(-1, 3), a[:, -2:].reshape(-1, 3)])
    assert np.percentile(rim[:, 2], 90) < 236                     # bílý okraj papíru je teplý (232), víko studené (238)
    want = np.asarray(alba.s_okrajem(alba.krajina(520, 400, 6), 24).resize(out.size)).astype(float)
    assert np.abs(a - want)[30:-30, 30:-30].mean() < 14           # obsah sedí na původní fotku


def test_otoceni_vysledku():
    scan = Image.new('RGB', (600, 500), 'white')
    scan.paste((200, 0, 0), (100, 100, 500, 130))                 # červený pruh nahoře
    up = O.extract(scan, ROVNY)
    assert up.size == (400, 300) and up.getpixel((200, 5))[1] < 60
    right = O.extract(scan, ROVNY.turned(1))
    assert right.size == (300, 400) and right.getpixel((295, 200))[1] < 60 and ROVNY.turned(1).size == (300, 400)
    assert O.extract(scan, ROVNY.turned(2)).getpixel((200, 295))[1] < 60
    assert ROVNY.turned(3).turned(1) == ROVNY


def test_ramecek_pres_kraj_skenu():
    """Část mimo sken je bílá, ne černá ani rozmazaná; zmenšený náhled má stejný poměr stran."""
    scan = Image.new('RGB', (600, 500), (90, 60, 40))
    out = O.extract(scan, ROVNY.moved(200, 0))
    assert out.size == (400, 300) and out.getpixel((390, 150)) == (255, 255, 255) and out.getpixel((10, 150)) == (90, 60, 40)
    assert O.extract(scan, ROVNY, 100).size == (100, 75)


def test_bily_okraj_papiru():
    im = alba.krajina(500, 360, 2, sky=(150, 160, 175))
    a, b, c, d = O.white_rim(alba.s_okrajem(im, 25))
    assert all(24 <= v <= 30 for v in (a, b, c, d)), (a, b, c, d)
    assert O.white_rim(im) == (0, 0, 0, 0)                        # fotka bez okraje se neořezává
    assert O.without_rim(im) is im


@pytest.mark.parametrize('kind', ['prouzek', 'nakrivo', 'polaroid', 'obloha', 'popsany'])
def test_bily_okraj_u_skutecnych_fotek(kind):
    """Proužek podkladu před papírem, fotka vytištěná trochu nakřivo, široký spodek, obloha splývající s papírem, datum na okraji."""
    from PIL import ImageDraw
    im, rim = alba.krajina(500, 360, 2, sky=(150, 160, 175)), (25, 25, 25, 25)
    if kind == 'obloha':
        im = alba.krajina(500, 360, 2, sky=(243, 240, 231))
    paper = Image.new('RGB', (550, 480 if kind == 'polaroid' else 410), (244, 241, 232))
    paper.paste(im, (25, 25))
    if kind == 'polaroid':
        rim = 25, 25, 25, 95
    elif kind == 'nakrivo':
        paper = Image.new('RGB', (550, 410), (244, 241, 232))
        big = im.convert('RGBA').rotate(.6, expand=True, resample=Image.BICUBIC)
        paper.paste(big, ((550 - big.width) // 2, (410 - big.height) // 2), big)
    elif kind == 'prouzek':
        paper.paste((104, 104, 106), (0, 402, 550, 410))
        paper.paste((112, 112, 114), (0, 0, 5, 410))
    elif kind == 'popsany':
        ImageDraw.Draw(paper).text((230, 393), 'srpen 1975', fill=(60, 60, 90))
    got = O.white_rim(paper)
    assert all(b - 2 <= a <= b + 7 for a, b in zip(got, rim)), (got, rim)


def test_svetla_fotka_bez_okraje_se_neorizne():
    """Vybledlá obloha a zem jsou u kraje klidné a stejně světlé, ale rovnou hranou nekončí: okraj papíru to není."""
    im = np.asarray(alba.krajina(560, 700, 3)).astype(float)
    y, x = np.mgrid[0:700, 0:560]
    fade = np.clip(np.minimum(np.minimum(x, 559 - x), np.minimum(y, 699 - y)) / 60, 0, 1)[..., None]           # k okrajům do ztracena
    pale = Image.fromarray((im * fade + np.array((214, 205, 182)) * (1 - fade)).astype(np.uint8))
    assert O.white_rim(pale) == (0, 0, 0, 0)


# ---------- úprava ----------
def test_uprava_je_setrna():
    im = alba.krajina(500, 360, 2)
    faded = Image.fromarray((np.asarray(im) * .4 + 130).astype(np.uint8))
    f, r = (np.asarray(x).astype(float) for x in (faded, O.restore(faded, 'jemne')))
    assert r.std() > f.std() * 1.15 and abs(r.mean() - f.mean()) < 40         # kontrast se vrátil, ale nic přehnaného
    assert np.array_equal(np.asarray(O.restore(faded, 'nic')), np.asarray(faded))
    order = np.argsort(f[..., 0].ravel()[::997])
    assert (np.diff(r[..., 0].ravel()[::997][order]) >= 0).all()             # tmavší místo nikdy nezesvětlí nad světlejší


def test_odsumeni_jde_zastavit():
    im, parts = alba.krajina(900, 1600, 2), []
    out = O.restore(im, 'stredne', lambda part: parts.append(part) or len(parts) < 2)
    assert len(parts) == 2 and out.size == im.size


# ---------- jména a uložení ----------
def test_jmena_a_formaty(tmp_path):
    p = str(tmp_path / 'Sken 1975.tif')
    assert os.path.basename(O.out_name(p, 3, 'jpeg')) == 'Sken 1975_foto03.jpg'
    assert os.path.basename(O.out_name(p, 3, 'png', None, 12)) == 'Sken 1975_s12_foto03.png'
    im, src = Image.new('RGB', (40, 30), (120, 90, 60)), Image.new('RGB', (1, 1))
    src.info['dpi'] = (600, 600)
    O.save(im, O.out_name(p, 1, 'jpeg'), 'jpeg', src)
    with Image.open(O.out_name(p, 1, 'jpeg')) as j:
        assert round(j.info['dpi'][0]) == 600
    path, n = O.free_name(p, 1, 'png')
    assert n == 2 and path.endswith('_foto02.png')                # fotka 1 už je, i když v jiném formátu
    O.save(im, path, 'png')
    with Image.open(path) as q:
        assert q.getpixel((5, 5)) == (120, 90, 60)


# ---------- paměť rámečků ----------
def test_pamet_ramecku(tmp_path):
    scan, out = tmp_path / 'sken.png', tmp_path / 'sken_foto01.png'
    Image.new('L', (60, 40)).save(scan)
    Image.new('L', (20, 10)).save(out)
    m = Memory(tmp_path / 'home' / 'stare_fotky')
    assert m.read(str(scan)) is None
    a, b = ROVNY.tilted(3).turned(1), O.Frame(((1.5, 2), (9, 2), (9, 9), (1, 9)), (.3, 1, 1, 1), on=False)
    saved = {a.id: Saved(str(out), safeio.stamp(str(out)), a.moved(1, 1))}
    m.write(str(scan), 0, (a, b), saved)
    m.write(str(scan), 1, (b,), {})
    (c, d), again = m.read(str(scan))
    for old, new in ((a, c), (b, d)):
        assert np.allclose(old.quad, new.quad, atol=.006) and (old.turn, old.on, old.hand) == (new.turn, new.on, new.hand)
    assert d.doubt == b.doubt and again[c.id].mine() and again[c.id].frame.quad[0] == pytest.approx(a.moved(1, 1).quad[0], abs=.006)
    assert len(m.read(str(scan), 1)[0]) == 1
    Image.new('L', (20, 11)).save(out)
    os.utime(out, (1, 1))
    (e, _), changed = m.read(str(scan))
    assert changed[e.id].path == str(out) and not changed[e.id].mine()        # výsledek mezitím někdo změnil: nepřepisovat
    Image.new('L', (61, 40)).save(scan)
    os.utime(scan, (2, 2))
    assert m.read(str(scan)) is None                              # jiný sken pod stejným jménem


def test_pamet_najde_prejmenovany_i_presunuty_sken(tmp_path):
    """Přejmenování a přesun nesmí zahodit ruční opravy; kopie skenu vedle originálu začíná od začátku."""
    d, there = tmp_path / 'album', tmp_path / 'jinde' / 'album'
    d.mkdir()
    scan, out = d / 'Scan0001.png', d / 'Scan0001_foto01.png'
    Image.new('L', (60, 40)).save(scan)
    Image.new('L', (20, 10)).save(out)
    Memory(tmp_path / 'pamet').write(str(scan), 0, (ROVNY,), {ROVNY.id: Saved(str(out), safeio.stamp(str(out)), ROVNY)})

    def read(path, page=0):
        return Memory(tmp_path / 'pamet').read(str(path), page)
    copy = d / 'kopie.png'
    shutil.copy2(scan, copy)
    assert read(scan) and read(copy) is None
    copy.unlink()
    new = scan.rename(d / 'Album 1965, strana 1.png')
    (f,), saved = read(new)
    assert f.quad == ROVNY.quad and saved[f.id].path == str(out) and saved[f.id].mine() and read(new, 1) is None
    there.parent.mkdir()
    d.rename(there)
    (f,), saved = read(there / new.name)
    assert saved[f.id].path == str(there / out.name) and saved[f.id].mine()                      # přesunuly se i uložené fotky


def test_zmeneny_sken_nenecha_v_pameti_stare_ramecky(tmp_path):
    scan, m = tmp_path / 'sken.png', Memory(tmp_path / 'pamet')
    for w in (60, 61, 62):
        Image.new('L', (w, 40)).save(scan)
        m.write(str(scan), 0, (ROVNY,), {})
        m.write(str(scan), 1, (ROVNY,), {})
    assert len(list((tmp_path / 'pamet').iterdir())) == 2 and m.read(str(scan)) and m.read(str(scan), 1)


def test_kam_se_ulozi_opravena_fotka(tmp_path):
    """Přes dřívější podobu jen tehdy, když ji nikdo nezměnil, a do stejné složky a formátu; jinak vedle ní."""
    scan, folder = str(tmp_path / 'sken.png'), str(tmp_path / '_PicsViewer' / '_output')
    os.makedirs(folder)
    first = target(scan, 1, 'png', folder, 0)
    assert first == (os.path.join(folder, 'sken_foto01.png'), False)
    Image.new('L', (20, 10)).save(first[0])
    old = Saved(first[0], safeio.stamp(first[0]), ROVNY)
    assert target(scan, 1, 'png', folder, 0, old) == (first[0], True)
    assert target(scan, 1, 'jpeg', folder, 0, old) == (os.path.join(folder, 'sken_foto02.jpg'), False)
    assert target(scan, 1, 'png', None, 0, old) == (str(tmp_path / 'sken_foto01.png'), False)
    os.utime(first[0], (1, 1))                                    # jiný program ji mezitím přepsal
    assert target(scan, 1, 'png', folder, 0, old) == (os.path.join(folder, 'sken_foto02.png'), False)


@pytest.mark.parametrize('text', ['', '{', '[]', '{"stav": 1}', 'nic'])
def test_pokazena_pamet_nevadi(tmp_path, text):
    scan = tmp_path / 'sken.png'
    Image.new('L', (60, 40)).save(scan)
    m = Memory(tmp_path / 'pamet')
    m.write(str(scan), 0, (ROVNY,), {})
    f, = (tmp_path / 'pamet').iterdir()
    f.write_text(text)
    assert m.read(str(scan)) is None


def test_stara_pamet_se_uklidi(tmp_path):
    m = Memory(tmp_path / 'pamet')
    m.tidy()                                                      # složka ještě není
    for name in ('a.png', 'b.png'):
        Image.new('L', (60, 40)).save(tmp_path / name)
        m.write(str(tmp_path / name), 0, (ROVNY,), {})
    old = next((tmp_path / 'pamet').iterdir())
    os.utime(old, (1e9, 1e9))
    m.tidy()
    assert len(list((tmp_path / 'pamet').iterdir())) == 1 and not old.exists()


def test_uhel_se_nescita():
    """Natočení po desetinách stupně tam a zpět nic neposune."""
    f = ROVNY
    for _ in range(50):
        f = f.tilted(.1)
    for _ in range(50):
        f = f.tilted(-.1)
    assert max(math.dist(p, q) for p, q in zip(f.quad, ROVNY.quad)) < 1e-6
