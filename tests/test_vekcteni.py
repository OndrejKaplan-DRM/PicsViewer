"""Přepis popisků výkresu, jádro: listy pro OCR-boy (`vekcteni`) a výběr jednoho textu z šesti čtení (`vekshoda`)."""
from types import SimpleNamespace

import numpy as np
import pytest
from kresby import plan

from picsviewer.core import ocrmodel, vekcteni, vekshoda, vektor, vektorizace
from picsviewer.core.vekgeo import bbox


@pytest.fixture(scope='module')
def vykres():
    im = plan()[0].hotovo().convert('RGB')
    return vektor.from_trace(vektorizace.trace(im), 'plan.png', 300), im


# ---------- listy ----------
def test_kazdy_popisek_je_na_listech_trikrat_a_nikde_se_neprekryva(vykres):
    d, im = vykres
    cuts = vekcteni.waiting(d)
    pages, places = vekcteni.compose(d, cuts, im)
    assert len(cuts) == 6 and len(places) == 18 and len(pages) == 3               # každé kolo má vlastní stranu
    for cut in cuts:
        assert [p.source for p in places if p.cut == cut] == ['predloha', 'ostre', 'obrys']
    for n, page in enumerate(pages):
        rows = sorted((p for p in places if p.page == n), key=lambda p: p.y0)
        assert all(a.y1 + vekcteni.GAP <= b.y0 for a, b in zip(rows, rows[1:]))
        dark = np.asarray(page) < 128
        for p in rows:
            assert dark[int(p.y0):int(p.y1), vekcteni.LEFT:int(p.x1)].any()
            dark[int(p.y0):int(p.y1), vekcteni.LEFT:int(p.x1) + 1] = False
        assert not dark.any(), 'mimo popisky je list prázdný'
        assert page.info['dpi'] == (300, 300)


def test_svisla_kota_lezi_na_listu_vodorovne_a_cary_zmizi(vykres):
    d, im = vykres
    make = vekcteni.Strips(d, im)
    for cut, s in make.home.items():
        strip, line = make.crop(cut), make.outline(cut)
        assert strip.shape[1] > 1.5 * strip.shape[0]                             # i svislé kóty se čtou zleva doprava
        a, b = strip < 128, line < 128
        n = min(a.shape[1], b.shape[1], 300)                                     # výřez z předlohy sedí na obrys (dál se mezery liší o bod)
        assert (a[:, :n] & b[:, :n]).sum() > .7 * b[:, :n].sum()
        assert not a[0].any() and not a[-1].any(), 'do výřezu zasahuje čára nebo soused'
        x0, y0, x1, y1 = bbox(s)
        assert (y1 - y0 > x1 - x0) == bool(s.rot)


def test_bez_predlohy_ctou_se_obrysy_a_praci_jde_zastavit(vykres):
    d, im = vykres
    cuts = vekcteni.waiting(d)
    _pages, places = vekcteni.compose(d, cuts)
    assert {p.source for p in places} == {'obrys'} and len(places) == 2 * len(cuts)
    asked = []
    assert vekcteni.compose(d, cuts, im, lambda v: asked.append(v) or len(asked) < 3) == ([], [])
    assert len(asked) == 3


def test_obrazek_pro_cloveka_se_zalomi_mezi_slovy(vykres):
    d, im = vykres
    make = vekcteni.Strips(d, im)
    title = max(make.home, key=lambda c: make.home[c].box_w)
    one, wrapped = make.view(title, 5000), make.view(title, 340)
    assert wrapped.width <= 340 < one.width and wrapped.height > 2 * one.height
    g = np.asarray(wrapped.convert('L')) < 128
    for y in range(0, wrapped.height, one.height + 4):                           # žádné písmeno není rozříznuté
        assert not g[y:y + one.height, -2:].any()


def test_zamcena_a_skryta_vrstva_se_nectou(vykres):
    from dataclasses import replace
    d, _im = vykres
    q = vektor.Drawing(*d.size)
    q.shapes, q.origin, q.cuts = dict(d.shapes), dict(d.origin), d.cuts
    name = next(s.layer for s in d.shapes.values() if s.kind == 'text')
    for change in ({'locked': True}, {'visible': False}):
        q.layers = [replace(v, **(change if v.name == name else {})) for v in d.layers]
        assert vekcteni.waiting(q) == []


# ---------- výběr textu ----------
def kousky(n, sirka=10, diry=0):
    """Obrys o `n` písmenech (obdélníčky vedle sebe); první má `diry` děr."""
    def box(x, y, w, h):
        return ((x, y), (x + w, y), (x + w, y + h), (x, y + h))
    return [box(14 * i, 0, sirka, 20) for i in range(n)] + [box(2 + 3 * i, 5, 2, 8) for i in range(diry)]


def cteni(*trojice):
    """[(výsledek, první motor, druhý motor)…] pro výřez, doostřený výřez a obrys."""
    return [(src, *t) for src, t in zip(('predloha', 'ostre', 'obrys'), trojice)]


def test_shoda_obou_motoru_je_jista():
    r = vekshoda.settle(1, kousky(4), cteni(*[('4200',) * 3] * 3))
    assert (r.text, r.sure, r.why) == ('4200', True, '')


def test_znak_ktery_prvni_motor_nezna_plati_z_druheho():
    r = vekshoda.settle(1, kousky(6), cteni(*[('R1 470 Ω', 'R1 470 O', 'R1 470 Ω')] * 3))
    assert r.text == 'R1 470 Ω' and r.sure


@pytest.mark.parametrize('ctou, cekam', [
    ([('R1 4700',) * 3] * 3, 'R1 470 Ω'),                                       # odpor bez jednotky: nabídnout Ω
    ([('102 NE555',) * 3] * 3, 'IO2 NE555')])
def test_co_na_vykresu_nedava_smysl_se_nabidne_ke_kontrole(ctou, cekam):
    r = vekshoda.settle(1, kousky(len(ctou[0][0].replace(' ', ''))), cteni(*ctou))
    assert not r.sure and cekam in (r.text, *r.others) and 'smysl' in r.why


def test_neshoda_motoru_a_nic_neprecteno():
    r = vekshoda.settle(1, kousky(3), cteni(('146', '146', '148'), ('148', '146', '148'), ('146', '146', '148')))
    assert not r.sure and {r.text, *r.others} >= {'146', '148'} and r.why
    r = vekshoda.settle(1, kousky(3), [])
    assert (r.text, r.sure) == ('', False) and 'nepřečetl' in r.why


@pytest.mark.parametrize('opraveno, jiste', [(0, True), (1, True), (2, False), (3, False)])
def test_popisek_ktery_ocrboy_sam_prepsal_se_nezapise_bez_schvaleni(opraveno, jiste):
    """OCR-boy od 0.16 zkomolené slovo přepíše. Na výkresu může být zkratka: motory čtou shodně „kuchyn“, čeština chce „kuchyň“."""
    radky = [{'slova': [{'text': 'kuchyň' if i < opraveno else 'kuchyn', 'box': [0, 40 * i, 60, 40 * i + 20], 'stav': 'nejiste',
                         **({'precteno': 'kuchyn'} if i < opraveno else {})}]} for i in range(3)]
    page = ocrmodel.Page({'strana': 1, 'rozmer': [600, 800], 'radky': radky})
    places = [SimpleNamespace(cut=7, page=0, source=src, x1=60, y0=40 * i, y1=40 * i + 20) for i, src in enumerate(('predloha', 'ostre', 'obrys'))]
    r = vekshoda.gather(SimpleNamespace(cuts={7: (None, kousky(6))}), places, [page], [(600, 800)])[7]
    assert r.text == 'kuchyn' and r.sure == jiste
    assert jiste or r.others[0] == 'kuchyň' and 'češtiny' in r.why


def test_sporna_slova_a_nabidka():
    t = 'Celková plocha 98,28 m², vypracoval Ing, arch. Nováková'
    other = 'Celková plocha 98,28 m² vypracoval Ing. arch. Nováková'
    assert [(t[a:b], new) for a, b, new in vekshoda.spots(t, [other])] == [('m²,', ('m²',)), ('Ing,', ('Ing.',))]
    texts = dict(vekshoda.offers(t, [other]))
    assert texts['Ing, → Ing.'] == t.replace('Ing,', 'Ing.')
    assert vekshoda.offers('R1 4700', ['R1 470 Ω', 'R1 4700']) == [('R1 470 Ω', 'R1 470 Ω')]     # krátký popisek celý
    assert vekshoda.spots('a b', ['x a b']) == [(0, 1, ('x a',))] and vekshoda.spots('a b', ['a']) == [(0, 3, ('a',))]
