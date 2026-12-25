"""Písmo ve výkresu: řádky na nakloněném a zvlněném listu, znaménka mezi slovy, zrno fotky a kóty psané svisle."""
import math
import random

import pytest
from kresby import Papir, plan
from PIL import Image

from picsviewer.core import vekgeo as geo, vektor, vektorizace


def preved(im):
    return vektorizace.trace(im.convert('RGB'))


def radky(t):
    """(vodorovné, svislé) oblasti písma shora dolů."""
    boxes = sorted(zip(t.texts, t.turns), key=lambda q: q[0][1])
    return [b for b, r in boxes if not r], [b for b, r in boxes if r]


@pytest.mark.parametrize('uhel', [0, 1.5, -2.5])
def test_nakloneny_nadpis_neslepi_koty_a_svisle_se_najdou(uhel):
    p, vodorovne, svisle = plan()
    a, b = radky(preved(p.hotovo(uhel)))
    assert (len(a), len(b)) == (vodorovne, svisle), (a, b)
    assert max(w for _x, _y, w, _h in a) > 850                                # nadpis zůstal celý
    assert sorted(w for _x, _y, w, _h in a)[:-1] < [130] * 3
    assert all(h > 2.5 * w for _x, _y, w, h in b)


def test_zvlneny_radek_zustane_jeden():
    import cv2
    import numpy as np
    p = Papir(1500, 400)
    p.text(80, 120, 'Dlouha poznamka na papire, ktery se u hrbetu knihy vlni nahoru a dolu', 34)
    p.text(80, 176, '1 200', 34).text(700, 176, '3 400', 34).cara((80, 300), (1400, 300))
    g = np.asarray(p.hotovo())
    y, x = np.mgrid[0:400, 0:1500].astype(np.float32)
    g = cv2.remap(g, x, y + 14 * np.sin(x / 1500 * 4 * math.pi).astype(np.float32), cv2.INTER_LINEAR, borderValue=255)
    a, b = radky(preved(Image.fromarray(g)))
    assert len(a) == 3 and not b, (a, b)
    assert max(w for _x, _y, w, _h in a) > 1000


def test_znamenka_mezi_slovy_radek_spoji():
    """Přes mezeru vyplněnou znaménkem a závorkou text pokračuje, přes prázdnou stejně širokou začíná jiný."""
    p = Papir(1400, 300)
    p.text(100, 100, 'delka', 40).text(284, 100, 'sirka', 40)
    for dy in (0, 14):                                                        # „=“ uprostřed mezery mezi slovy
        p.cara((228, 118 + dy), (262, 118 + dy), w=5)
    p.text(700, 100, 'vyska', 40).text(884, 100, 'obsah', 40).cara((100, 230), (1200, 230))
    a, _ = radky(preved(p.hotovo()))
    assert sorted(round(w, -2) for _x, _y, w, _h in a) == [100, 100, 300], a


@pytest.mark.parametrize('text', ['(1:500), sekce 11/2026', 'proud I = 5 A (max.)', 'dvere 800/1970 [mm]'])
def test_zavorky_a_lomitka_zustanou_v_radku(text):
    """Závorka je ohnutá a lomítko vyšší než písmena; dřív se braly jako čáry výkresu a z řádku vypadly."""
    from PIL import ImageFont
    p = Papir(1100, 300)
    p.text(120, 90, text, 40).cara((100, 230), (1000, 230), w=6)
    t = preved(p.hotovo())
    (x, _y, w, _h), = t.texts
    a, _, b, _ = ImageFont.load_default(40).getbbox(text)
    assert abs(x - 120 - a) < 5 and abs(x + w - 120 - b) < 5, (t.texts, a, b)
    assert len(t.lines) == 1, t.lines


def test_zrno_tmave_fotky_radek_neroztahne():
    rnd = random.Random(5)
    p = Papir(1000, 700)
    p.text(300, 300, 'R12 470', 40).cara((100, 500), (900, 500), w=6)
    cisty, _ = radky(preved(p.hotovo()))
    for _ in range(900):
        x, y, r = rnd.uniform(10, 990), rnd.uniform(10, 480), rnd.uniform(1.6, 2.4)
        p.kruh(x, y, r / 2, w=r)
    a, _ = radky(preved(p.hotovo()))
    (x0, y0, w0, h0), = cisty
    hit = [b for b in a if b[0] < x0 + w0 and b[0] + b[2] > x0 and b[1] < y0 + h0 and b[1] + b[3] > y0]
    x, y, w, h = max(hit, key=lambda b: b[2] * b[3])
    assert w < w0 + 2 * h0 and h < 2.3 * h0, (cisty, hit)        # číslice slitá se zrnem je vyšší, okolí řádku se měří podle ní


def test_velke_pismo_maleho_schematu():
    """Schéma z pár součástek popsané rukou má písmena vyšší než tři setiny listu."""
    p = Papir(1000, 700)
    for x, y, t in ((120, 80, 'R1'), (420, 80, '2,2k'), (720, 80, 'Q1'), (120, 520, 'U 42 V')):
        p.text(x, y, t, 60)
    p.cara((100, 300), (900, 300), w=6).cara((500, 300), (500, 480), w=6)
    a, _ = radky(preved(p.hotovo()))
    assert len(a) == 4 and all(b[3] > 35 for b in a), a


def test_par_velkych_znacek_neni_pismo():
    p = Papir(1000, 700)
    p.cara((100, 300), (900, 300), w=6)
    for x in (200, 400, 600):                                    # samostatné šipky, žádný popisek
        p.cara((x, 200), (x + 40, 200)).cara((x + 40, 200), (x + 28, 190)).cara((x + 40, 200), (x + 28, 210))
    a, _ = radky(preved(p.hotovo()))
    assert not a, a


@pytest.fixture()
def svisly():
    """Výkres z plánu a jeho svislé kóty shora."""
    p, *_ = plan()
    im = p.hotovo()
    d = vektor.from_trace(preved(im), 'plan.png', 300)
    return im, d, sorted((s for s in d.shapes.values() if s.kind == 'text' and s.rot), key=lambda s: s.pts[0][1])


def test_svisla_kota_lezi_presne_na_predloze(qapp, svisly):
    import numpy as np
    from PySide6.QtGui import QImage
    from picsviewer.ui.vykres.vekpaint import to_image
    im, d, texty = svisly
    assert [s.rot for s in texty] == [-90, -90]
    q = to_image(d).convertToFormat(QImage.Format.Format_Grayscale8)
    kresba = Image.frombuffer('L', (q.width(), q.height()), bytes(q.constBits()), 'raw', 'L', q.bytesPerLine(), 1)
    for s in texty:
        box = geo.bounds([s])
        assert box[2] - box[0] < 30 and box[3] - box[1] > 60                  # úzký a vysoký, jako na předloze
        a, b = (np.asarray(v.crop([round(t) for t in box]).convert('L')) < 128 for v in (im, kresba))
        assert (a & b).sum() > .85 * max(a.sum(), b.sum())


def test_prepsana_svisla_kota_a_soubory(qapp, svisly):
    from picsviewer.core import vekdxf, veksvg
    from picsviewer.ui.vykres.vekpaint import fit_text, text_width
    _im, d, texty = svisly
    s = texty[0]
    new = fit_text(s, '3 150')
    x0, y0, x1, y1 = geo.bounds([s])
    with d.step('Přepsaný text') as k:
        k.put(new)
    wide = text_width('3 150', new.size)
    (x, y), h = new.pts[0], 1.25 * new.size
    assert new.rot == -90 and y0 - 6 < y - wide and y < y1 + 6 and x0 - 8 < x and x + h < x1 + 14      # čte se zdola nahoru
    again, *_ = veksvg.loads(veksvg.dumps(d))
    got = again.shapes[s.id]
    assert (got.text, got.rot) == ('3 150', -90) and geo.dist(got.pts[0], new.pts[0]) < .01
    assert again.shapes[texty[1].id].rot == -90 and again.shapes[texty[1].id].cut
    rows = [r.strip() for r in vekdxf.dumps(d).decode('cp1250').split('\r\n')]
    at = rows.index('3 150')
    assert rows[at + 1] == '50' and float(rows[at + 2]) == 90                 # skupina 50 = natočení proti směru hodin
