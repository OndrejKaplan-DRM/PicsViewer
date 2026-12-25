"""Výkres v SVG: tam a zpět beze ztrát, úprava v jiném programu, cizí SVG; výkres v DXF."""
import xml.etree.ElementTree as ET
from dataclasses import replace

import pytest

from picsviewer.core import imageio, vekdxf, vekgeo, vekimport, veksvg
from picsviewer.core.vektor import Drawing, Shape

SVG = '{http://www.w3.org/2000/svg}'


@pytest.fixture()
def d():
    d = Drawing(1000, 800)
    d.dpi, d.source = 300.0, 'Plán bytu <1>.png'
    d.cuts[1] = (20.0, [[(0, 0), (8, 0), (8, 20), (0, 20)], [(2, 2), (6, 2), (6, 18), (2, 18)]])
    with d.step('Rozpoznání') as k:
        k.put(Shape('cara', ((100, 100), (400.125, 100)), w=5))
        k.put(Shape('lomena', ((400, 100), (400, 300), (100, 300)), w=2, dash=(12, 6), layer='Tenké čáry'))
        k.put(Shape('lomena', ((500, 100), (600, 100), (550, 180)), closed=True, fill='#aabbcc', color='#ff0000'))
        k.put(Shape('kruh', ((700, 200),), r=50, note='ověřit „průměr“ & míru'))
        k.put(Shape('oblouk', ((700, 400),), r=60, a0=-30, a1=200))
        k.put(Shape('text', ((100, 500),), size=16, box_w=8, cut=1, layer='Texty'))
        k.put(Shape('text', ((200, 500),), size=24, text='Kuchyň <3 m²>\nřádek 2', rot=-15, layer='Texty'))
        k.put(Shape('kota', ((100, 100), (400.125, 100)), size=18, off=40, layer='Kóty'))
        k.put(Shape('poznamka', ((800, 600),), text='Chybí okno', size=20, layer='Komentáře'))
    d.origin = dict(d.shapes)
    a = d.shapes[1]
    with d.step('Posun') as k:
        k.put(vekgeo.move(a, 0, 7))
    with d.step('Smazáno') as k:
        k.remove(3)
    d.calibrate(d.shapes[1], 3000, 'mm')
    d.layer('Kóty').color = '#0000aa'
    d.layer('Tenké čáry').visible = False
    d.layer('Texty').locked = True
    d.set_saved()
    return d


def test_tam_a_zpet_beze_ztrat(d):
    data = veksvg.dumps(d)
    e, back, msg = veksvg.loads(data)
    assert (back, msg) == (b'', '')
    assert list(e.shapes.values()) == list(d.shapes.values())
    assert e.origin == d.origin and e.layers == d.layers and e.cuts == d.cuts
    assert (e.unit, e.per_px, e.dpi, e.source, e.size) == (d.unit, d.per_px, d.dpi, d.source, d.size)
    assert [c.text for c in e.changes] == [c.text for c in d.changes] and not e.dirty
    e.undo(), e.undo()                                           # měřítko a smazání jdou vrátit i po otevření
    assert e.per_px == 0 and 3 in e.shapes and e.dirty
    assert veksvg.dumps(veksvg.loads(data)[0]) == data


def test_prohlizec_ukaze_vykres_na_bilem_papire(qapp, d):
    """Černé čáry na šachovnici průhlednosti by nebyly čitelné; cizí SVG zůstává průhledné."""
    assert imageio.render_svg(veksvg.dumps(d), 500).getpixel((3, 3)) == (255, 255, 255, 255)
    cizi = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect x="2" y="2" width="4" height="4"/></svg>'
    im = imageio.render_svg(cizi, 100)
    assert im.getpixel((3, 3))[3] == 0 and im.getpixel((40, 40))[3] == 255


def test_dlouhy_neprepsany_text_neni_cizi_uprava(d):
    """Zaokrouhlení obrysů písma se u dlouhého řádku nesčítá: vlastní soubor se nesmí tvářit jako upravený jinde."""
    d.cuts[2] = (27.4849137, [[(x + .0137, 2.0261), (x + 8.4171, 2.0261), (x + 8.4171, 22.3333)] for x in range(0, 2400, 12)])
    with d.step('Text') as k:
        k.put(Shape('text', ((20, 700),), size=22.0817, box_w=2410, cut=2, layer='Texty'))
    e, _, msg = veksvg.loads(veksvg.dumps(d))
    assert msg == '' and [c.text for c in e.changes] == [c.text for c in d.changes]


def test_svg_je_citelne_pro_ostatni(d):
    root = ET.fromstring(veksvg.dumps(d))
    assert root.get('width') == f'{1000 / 300 * 25.4:.2f}mm' and root.get('viewBox') == '0 0 1000 800'
    line = root.find(f".//{SVG}line[@id='t1']")
    assert [float(line.get(k)) for k in ('x1', 'y1', 'x2', 'y2')] == [100, 107, 400.125, 107]
    assert root.find(f".//{SVG}circle[@id='t4']/{SVG}title").text == 'ověřit „průměr“ & míru'
    texts = [''.join(t.itertext()) for t in root.iter(f'{SVG}text')]
    assert 'Kuchyň <3 m²>řádek 2' in texts and '3001,3' not in texts
    assert any(t.startswith('3') for t in texts)                 # kóta ve skutečných milimetrech


def test_predloha_je_skryta_vrstva(d):
    png = b'\x89PNG\r\n\x1a\n' + bytes(50)
    data = veksvg.dumps(d, png)
    e, back, msg = veksvg.loads(data)
    assert back == png and msg == '' and 'Předloha' not in [q.name for q in e.layers]
    layer = next(g for g in ET.fromstring(data).iter(f'{SVG}g') if g.get(vekimport.INK + 'label') == 'Předloha')
    assert layer.get('style') == 'display:none'


def test_uprava_v_jinem_programu(d):
    root = ET.fromstring(veksvg.dumps(d))
    parents = {c: p for p in root.iter() for c in p}
    root.find(f".//{SVG}line[@id='t1']").set('x2', '450')        # posunutý konec
    arc = root.find(f".//{SVG}path[@id='t5']")
    parents[arc].remove(arc)                                     # smazaný oblouk
    circle = root.find(f".//{SVG}circle[@id='t4']")
    circle.set('transform', 'translate(10 20)')
    new = ET.SubElement(parents[circle], f'{SVG}rect', x='10', y='20', width='30', height='40')
    new.set('style', 'fill:none;stroke:#00ff00;stroke-width:3')
    e, _, msg = veksvg.loads(ET.tostring(root))
    assert 'jiný program' in msg and not e.changes and not e.dirty
    assert e.shapes[1].pts == ((100, 107), (450, 107)) and 5 not in e.shapes
    assert e.shapes[4].pts == ((710, 220),) and e.shapes[4].note.startswith('ověřit')
    assert e.shapes[8] == d.shapes[8] and e.shapes[9] == d.shapes[9] and e.shapes[6] == d.shapes[6]
    rect = [s for s in e.shapes.values() if s.color == '#00ff00']
    assert len(rect) == 1 and rect[0].pts == ((10, 20), (40, 20), (40, 60), (10, 60)) and rect[0].closed
    assert e.per_px == d.per_px and e.mark(e.shapes[1]) == 'zmenene' and [s.id for s in e.removed()] == [3, 5]


def test_cizi_svg():
    svg = b'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="10 10 200 100">
      <style>.a{stroke:red;stroke-width:2;fill:none}</style>
      <defs><g id="z"><line x1="0" y1="0" x2="5" y2="0" stroke="black"/></g></defs>
      <g transform="translate(10,10) scale(2)" class="a">
        <path d="M0 0h10v10H0z M20 0L30 0"/>
        <path d="M 40 0 A 5 5 0 0 1 50 0"/>
        <path d="M0 20 C 0 30 10 30 10 20 S 20 10 20 20"/>
        <rect x="1" y="2" width="3" height="4" style="display:none"/>
        <ellipse cx="60" cy="20" rx="10" ry="5"/>
      </g>
      <use xlink:href="#z" x="100" y="50"/>
      <text x="50" y="60" font-size="10" text-anchor="middle">Ahoj <tspan x="50" dy="1.25em">druh\xc3\xbd</tspan></text>
      <path fill="black" d="M0 0L10 0L10 10L0 10Z M2 2L8 2L8 8L2 8Z"/>
      <image href="x.png" width="5" height="5"/>
    </svg>'''
    d, _, msg = veksvg.loads(svg)
    assert d.size == (200, 100) and msg.endswith(' 1.')          # vynechaný obrázek
    s = list(d.shapes.values())
    assert [q.kind for q in s] == ['lomena', 'cara', 'oblouk', 'lomena', 'lomena', 'cara', 'text', 'text']
    assert s[0].pts == ((0, 0), (20, 0), (20, 20), (0, 20)) and s[0].closed and s[0].color == '#ff0000' and s[0].w == 4
    assert s[1].pts == ((40, 0), (60, 0))
    arc = s[2]
    assert arc.r == pytest.approx(10) and vekgeo.arc_point(arc, (arc.a0 + arc.a1) / 2) == pytest.approx((90, -10))
    assert sorted(vekgeo.arc_ends(arc)) == [pytest.approx((80, 0)), pytest.approx((100, 0))]
    assert s[3].pts[-1] == pytest.approx((40, 40)) and len(s[3].pts) == 33
    assert s[5].pts == ((90, 40), (95, 40))
    assert s[6].text == 'Ahoj\ndruhý' and s[6].size == 10
    assert s[7].cut and len(d.cuts[s[7].cut][1]) == 2            # tvar s dírou se nese jako obrysy


def test_nesmysl_misto_svg():
    for bad in (b'', b'<a/>', b'neco'):
        with pytest.raises(ValueError):
            veksvg.loads(bad)


def pairs(data):
    rows = data.decode('cp1250').split('\r\n')
    return [(int(a), b) for a, b in zip(rows[::2], rows[1::2])]


def test_dxf_stavba(d):
    d.shapes[1] = replace(d.shapes[1], layer='Čáry')
    data = vekdxf.dumps(d)
    p = pairs(data)
    assert p[-1] == (0, 'EOF')
    kinds = [b for a, b in p if a == 0]
    assert kinds.count('LINE') >= 1 and kinds.count('CIRCLE') >= 1 and kinds.count('ARC') == 1 and kinds.count('POLYLINE') >= 3
    assert kinds.count('SECTION') == kinds.count('ENDSEC') == 4
    assert (3, 'ANSI_1250') in p
    assert any('Kuchyň' in b for a, b in p if a == 1)
    i = p.index((0, 'LINE'))
    x1, y1 = (next(float(b) for a, b in p[i:] if a == code) for code in (10, 20))
    k = d.per_px
    assert x1 == pytest.approx(100 * k, abs=1e-3) and y1 == pytest.approx((800 - 107) * k, abs=1e-3)      # osa y nahoru, v milimetrech


def test_dxf_precte_ezdxf(d, tmp_path):
    ezdxf = pytest.importorskip('ezdxf')
    f = tmp_path / 'v.dxf'
    f.write_bytes(vekdxf.dumps(d))
    doc = ezdxf.readfile(f)
    assert not doc.audit().errors
    ms = doc.modelspace()
    arc = ms.query('ARC').first
    a = d.shapes[5]
    ends = sorted((round(p.x / d.per_px, 1), round(800 - p.y / d.per_px, 1)) for p in (arc.start_point, arc.end_point))
    assert ends == sorted((round(x, 1), round(y, 1)) for x, y in vekgeo.arc_ends(a))
    assert arc.dxf.radius == pytest.approx(a.r * d.per_px)
    assert doc.layers.get('Tenké čáry').is_off() and doc.layers.get('Texty').is_locked()
    line = next(q for q in ms.query('LINE') if q.dxf.layer == 'Čáry')
    assert line.dxf.start.distance(line.dxf.end) == pytest.approx(3000, abs=.01)
    assert any(t.dxf.text == r'Kuchyň <3 m\U+00B2>' for t in ms.query('TEXT'))  # znak mimo cp1250
    assert [q for q in ms if q.dxf.linetype != 'BYLAYER' and q.dxf.linetype != 'CONTINUOUS']
