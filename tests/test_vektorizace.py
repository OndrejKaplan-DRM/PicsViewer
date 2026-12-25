"""Převod obrázku na čáry: přesnost polohy, čárkované čáry, písmo, zubaté značky, nakřivo položený sken, papír s linkami, stůl."""
import math

import numpy as np
import pytest
from kresby import Papir, schema
from PIL import Image

from picsviewer.core import vektor, vektorizace


def cary(t, nejmin=20):
    return [q for q in t.lines if q.length >= nejmin]


def nejblizsi(t, a, b):
    """Největší odchylka konců nejpodobnější nalezené čáry od úsečky a–b."""
    return min(min(max(math.dist(a, p), math.dist(b, q)), max(math.dist(a, q), math.dist(b, p)))
               for p, q in (((c.x1, c.y1), (c.x2, c.y2)) for c in t.lines))


def test_poloha_car_kruznice_a_oblouku():
    p = Papir().cara((100, 100), (1100, 100), (1100, 800), (100, 800), (100, 100)).cara((300, 700), (700, 250), w=3)
    im = p.kruh(850, 500, 90).kruh(300, 300, 80, od=20, do=200).hotovo()
    t = vektorizace.trace(im)
    for a, b in (((100, 100), (1100, 100)), ((1100, 100), (1100, 800)), ((100, 800), (1100, 800)), ((300, 700), (700, 250))):
        assert nejblizsi(t, a, b) < 1.5, (a, b)
    assert len(cary(t)) == 5
    cely = [q for q in t.arcs if q[4] - q[3] >= 359]
    cast = [q for q in t.arcs if q[4] - q[3] < 359]
    assert len(cely) == 1 and len(cast) == 1
    assert math.dist(cely[0][:2], (850, 500)) < 1 and abs(cely[0][2] - 90) < 1
    assert math.dist(cast[0][:2], (300, 300)) < 2 and abs(cast[0][2] - 80) < 2
    assert abs(cast[0][4] - cast[0][3] - 180) < 6
    assert t.skew == pytest.approx(0, abs=.05) and not t.paper and not t.beyond


def test_carkovana_cara_je_jedna():
    t = vektorizace.trace(Papir().carkovana((100, 300), (900, 300)).cara((100, 500), (900, 500)).hotovo())
    assert len(t.lines) == 2
    d = next(q for q in t.lines if q.dash)
    assert abs(d.y1 - 300) < 1 and d.length > 780
    assert d.dash[0] == pytest.approx(22, abs=6) and d.dash[1] == pytest.approx(12, abs=6)


def test_pismo_neni_kresba():
    t = vektorizace.trace(Papir().text(200, 200, 'Obývací pokoj 24,5 m²').text(200, 400, 'R12 470').cara((150, 600), (1000, 600)).hotovo())
    assert len(cary(t, 5)) == 1 and not t.arcs and not t.fills
    assert len(t.texts) >= 2 and all(t.glyphs)
    x, y, w, h = min(t.texts, key=lambda b: b[1])
    assert abs(x - 200) < 12 and 190 < y < 230 and w > 250


def test_sken_nakrivo_se_vyrovna():
    im = Papir().cara((200, 200), (1000, 200), (1000, 700), (200, 700), (200, 200)).hotovo(otocit=-3)
    t = vektorizace.trace(im)
    assert t.skew == pytest.approx(3, abs=.1)
    t, rovny = vektorizace.level(t, im)
    assert t.skew == 0 and rovny.width > im.width
    for q in t.lines:
        assert min(abs(q.angle - a) for a in (0, 90, 180)) < .15, q
    assert max(q.length for q in t.lines) == pytest.approx(800, abs=3)


def test_zuby_znacky_zustanou_i_na_zvlnenem_papiru():
    """Dlouhý drát se smí na pomačkaném papíru prohnout, zubatá značka odporu uprostřed něj se ale narovnat nesmí."""
    p = Papir(1600, 900)
    vlna = [(x, 300 + 6 * math.sin(x / 260)) for x in range(100, 700, 10)]
    p.cara(*vlna)
    konec = p.odpor(*vlna[-1], zubu=8)
    p.cara(konec, *[(x, konec[1] + 6 * math.sin((x - konec[0]) / 260)) for x in range(int(konec[0]), 1500, 10)])
    p.cara(*[(x, 700 + 7 * math.sin(x / 240)) for x in range(100, 1500, 10)])
    t = vektorizace.trace(p.hotovo())
    assert t.wave > 2
    zuby = [q for q in t.lines if 15 < q.length < 60 and 690 < (q.x1 + q.x2) / 2 < 810 and 40 < q.angle < 140]
    assert len(zuby) >= 6, [(round(q.x1), round(q.y1), round(q.x2), round(q.y2)) for q in t.lines]
    assert sum(q.length for q in t.lines if q.y1 > 600) > 1300


def ctverecky(im, krok=40, odstin=205, od=0):
    """Čtverečkovaný papír pod kresbou, od kraje ke kraji."""
    a = np.asarray(im).copy()
    for i in range(od + krok // 2, max(a.shape), krok):
        if i < a.shape[0]:
            a[i:i + 2] = np.minimum(a[i:i + 2], odstin)
        if i < a.shape[1]:
            a[od:, i:i + 2] = np.minimum(a[od:, i:i + 2], odstin)
    return Image.fromarray(a)


def test_ctvereckovany_papir_jde_do_skryte_vrstvy():
    cisty, _ = schema()
    cisty = cisty.hotovo()
    bez, t = vektorizace.trace(cisty), vektorizace.trace(ctverecky(cisty))
    assert len(t.paper) == 30 + 22, len(t.paper)
    assert abs(len(cary(t)) - len(cary(bez))) <= 2                # kresba je stejná jako na čistém papíru
    assert nejblizsi(t, (200, 700), (1000, 700)) < 2
    d = vektor.from_trace(t)
    assert not d.layer(vektor.PAPER).visible and sum(s.layer == vektor.PAPER for s in d.shapes.values()) == 52
    assert all(s.layer != vektor.PAPER for s in d.visible())


def test_tabulka_nejsou_linky_papiru():
    p = Papir()
    for i in range(12):
        p.cara((150, 120 + 55 * i), (1050, 120 + 55 * i), w=2, ink=150)
    p.cara((150, 120), (150, 725), w=2, ink=150).cara((1050, 120), (1050, 725), w=2, ink=150)
    t = vektorizace.trace(p.hotovo())
    assert not t.paper and len(cary(t)) == 14


def test_stul_kolem_listu_se_neprevadi():
    rng = np.random.default_rng(3)
    list_ = np.asarray(schema()[0].hotovo())
    foto = np.full((1200, 1200), 120, np.float32) + 8 * np.sin(np.arange(1200) / 7)[None] + rng.normal(0, 2, (1200, 1200))
    foto[150:1050] = list_ - 15                                   # list přes celou šířku, stůl nahoře a dole
    im = Image.fromarray(np.clip(foto, 0, 255).astype(np.uint8))
    t = vektorizace.trace(im)
    assert .2 < t.beyond < .35
    assert all(150 < q.y1 < 1050 and 150 < q.y2 < 1050 for q in t.lines)
    assert nejblizsi(t, (200, 850), (1000, 850)) < 2
    assert vektorizace.trace(im, whole=True).beyond == 0


def test_barevna_plocha_mapy_neni_stul():
    """Les v horní části mapy má nerovný okraj, takže se z něj čáry převádějí."""
    p = Papir(color=(255, 255, 255))
    p.q.polygon([(0, 0), (4800, 0), (4800, 700), (3600, 1500), (2500, 500), (1300, 1700), (0, 900)], fill=(170, 215, 160))
    p.cara((100, 60), (1100, 90), ink=(20, 20, 20)).cara((100, 800), (1100, 800), ink=(20, 20, 20))
    t = vektorizace.trace(p.hotovo())
    assert not t.beyond and len(cary(t, 500)) == 2


def test_prazdny_list_a_zruseni():
    t = vektorizace.trace(Image.new('L', (800, 600), 245))
    assert not (t.lines or t.arcs or t.fills or t.texts)
    assert not vektor.from_trace(t).shapes
    kroky = []
    assert vektorizace.trace(schema()[0].hotovo(), lambda cast, co: kroky.append(co) or len(kroky) < 3) is None
    assert len(kroky) == 3
