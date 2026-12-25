"""Druh obsahu: jádro na kreslených obrázcích, nápověda ve stavovém řádku a okno s nabídkou."""
import os
import time

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from picsviewer.core import kind
from picsviewer.ui import kindhint

from conftest import pump

pytest.importorskip('cv2')
VETA = 'Pololetní zpráva o hospodaření nemocnice a přehled nákladů '


def strana():
    im = Image.new('RGB', (1000, 1400), '#f6f4ee')
    return im, ImageDraw.Draw(im), ImageFont.load_default(size=20)


def text():
    im, d, f = strana()
    for i in range(38):
        d.text((90, 90 + i * 31), (VETA * 2)[i:i + 72], font=f, fill='#222')
    return im


def tabulka():
    im, d, f = strana()
    for r in range(31):
        d.line((80, 100 + r * 38, 920, 100 + r * 38), fill='#222', width=2)
    for x in (80, 420, 590, 760, 920):
        d.line((x, 100, x, 100 + 30 * 38), fill='#222', width=2)
    for r in range(30):
        d.text((92, 108 + r * 38), VETA[r % 9:r % 9 + 22], font=f, fill='#222')
        for x in (450, 620, 790):
            d.text((x, 108 + r * 38), f'{(r + 3) * x % 97531:,}'.replace(',', ' '), font=f, fill='#222')
    return im


def vykres():
    im = Image.new('RGB', (1400, 1000), 'white')
    d, f = ImageDraw.Draw(im), ImageFont.load_default(size=18)
    d.rectangle((150, 120, 1250, 860), outline='black', width=5)
    for a in ((600, 120, 600, 520), (150, 520, 900, 520), (900, 380, 900, 860), (600, 380, 1250, 380), (380, 520, 380, 860)):
        d.line(a, fill='black', width=5)
    d.line((900, 860, 1250, 380), fill='black', width=2)
    d.line((150, 520, 600, 120), fill='black', width=2)
    for x, y, t in ((300, 300, 'pokoj'), (850, 240, 'kuchyn'), (240, 690, 'sklad'), (600, 690, 'chodba'), (1040, 760, '12,4 m')):
        d.text((x, y), t, font=f, fill='black')
    return im


def fotka():
    y, x = np.mgrid[0:700, 0:1000].astype(np.float32)
    r = 128 + 90 * np.sin(x / 90) * np.cos(y / 70)
    g = 110 + 80 * np.sin((x + y) / 120) + 20 * np.sin(x / 7) * np.sin(y / 9)
    b = 90 + 70 * np.cos(x / 60 - y / 140)
    return Image.fromarray(np.clip(np.dstack([r, g, b]), 0, 255).astype(np.uint8))


@pytest.mark.parametrize('make, want', [(text, 'text'), (tabulka, 'tabulka'), (vykres, 'vykres'), (fotka, 'foto')])
def test_druh(make, want):
    k = kind.classify(make())
    assert k.id == want and k.sure >= kind.MIN_SHOW, (k, kind.measure(make()))


def test_natoceny_a_zastineny_text():
    im = text().rotate(2.5, expand=True, fillcolor='#f6f4ee')
    stin = np.linspace(.55, 1, im.width)[None, :, None]
    assert kind.classify(Image.fromarray((np.asarray(im) * stin).astype(np.uint8))).id == 'text'


def test_maly_obrazek_a_prazdny_list():
    assert kind.classify(Image.new('RGB', (40, 40), 'red')).id == 'nejasne'
    assert kind.classify(Image.new('RGB', (900, 1200), 'white')).id == 'nejasne'


def test_start_okna_nenacita_opencv_ani_numpy():
    """Rozpoznání druhu se načítá až s prvním obrázkem na pozadí; hlavní okno se kvůli němu nesmí otevírat déle."""
    import subprocess
    import sys
    code = 'import sys, picsviewer.ui.mainwin; print([m for m in ("numpy", "cv2") if m in sys.modules])'
    out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=True, timeout=60,
                         env=dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path)))
    assert out.stdout.strip() == '[]'


def test_nabidka_ma_jen_existujici_akce():
    from picsviewer.actions import BY_ID
    assert set(kindhint.OFFER) == set(kind.NAMES) - {'nejasne'}
    assert all(aid in BY_ID for rows in kindhint.OFFER.values() for aid, _t, _d in rows)


@pytest.fixture()
def qtbot_wait(qapp):
    def run(cond, sec=20):
        end = time.time() + sec
        while not cond():
            assert time.time() < end, 'nedočkali jsme se'
            pump(qapp, .05)
    return run


def _open(win, tmp_path, im, name):
    p = str(tmp_path / name)
    im.save(p)
    win.open_path(p)
    return p


def test_napoveda_ve_stavovem_radku(win, qtbot_wait, tmp_path):
    lab = win.status.labels['kind']
    _open(win, tmp_path, tabulka(), 'tab.png')
    qtbot_wait(lambda: win.kind_hint.last is not None)
    assert 'tabulka' in lab.text() and win.kind_hint.last.id == 'tabulka'
    win.viewer.status.emit({'pos': '1 / 1'})
    assert lab.text(), 'nápověda nesmí zmizet při změně lupy'
    _open(win, tmp_path, fotka(), 'zfoto.png')
    qtbot_wait(lambda: win.kind_hint.last is not None and win.kind_hint.last.id == 'foto')
    assert not lab.text(), 'u fotky se nic nehlásí'


def test_napovedu_jde_vypnout(win, qtbot_wait, tmp_path):
    win.s.set('view.kind_hint', False)
    _open(win, tmp_path, tabulka(), 'tab.png')
    qtbot_wait(lambda: win.viewer.cur is not None)
    assert not win.kind_hint.timer.isActive()


def test_okno_s_nabidkou(win, qtbot_wait, tmp_path):
    _open(win, tmp_path, vykres(), 'plan.png')
    qtbot_wait(lambda: win.viewer.cur is not None)
    dlg = win.act_kind(run=False)
    assert dlg.pick.currentData() == 'vykres' and next(iter(dlg.buttons)) == 'vector'
    dlg.pick.setCurrentIndex(dlg.pick.findData('text'))
    assert 'ocr' in dlg.buttons and 'vector' not in dlg.buttons
    dlg.buttons['ocr'].click()
    assert dlg.chosen == 'ocr'
    dlg.deleteLater()
    assert os.path.exists(str(tmp_path / 'plan.png'))
