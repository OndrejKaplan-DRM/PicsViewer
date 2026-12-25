"""Nabídka „Otevřít v…“: co se nabízí, co se předá a že se nic nepředá potichu ve staré podobě."""
import json

import pytest
from PIL import Image
from PySide6.QtWidgets import QMessageBox

from conftest import pump
from picsviewer.core import suite
from picsviewer.ui import instance


@pytest.fixture
def boy(tmp_path, monkeypatch):
    root = tmp_path / 'Boy'
    for folder, exe in (('PaintBoy', 'PaintBoy.exe'), ('PDFboy', 'PDFboy.exe')):
        (root / folder).mkdir(parents=True)
        (root / folder / exe).write_bytes(b'')
    (root / 'PDFboy' / 'nastroj.json').write_text(json.dumps({'id': 'pdf-boy', 'nazev': 'PDF-boy', 'okno': 'PDFboy.exe', 'slovesa': [
        {'id': 'sloucit', 'popis': 'Sloučit do jednoho PDF', 'pripony': ['.pdf', '.png'], 'okno': True, 'min': 2, 'argumenty': ['{soubory}']}]}))
    monkeypatch.setenv('PICSVIEWER_SADA', str(root))
    monkeypatch.setattr(suite, '_cache', None)
    sent = []
    monkeypatch.setattr(suite, 'launch', lambda t, v, files: sent.append((t.id, v.id, files)))
    return sent


def texts(win):
    win._fill_open_menu()
    return [a.text() for a in win.open_menu.actions() if not a.isSeparator()]


def click(win, text):
    win._fill_open_menu()
    next(a for a in win.open_menu.actions() if a.text() == text).trigger()


def _folder(tmp_path):
    d = tmp_path / 'fotky'
    d.mkdir()
    for n in ('a.png', 'b.png'):
        Image.new('RGB', (40, 30), 'red').save(d / n)
    Image.new('RGB', (40, 30), 'blue').save(d / 'c.tga')
    return d


def test_nabidka_podle_vyberu(win, qapp, tmp_path, boy):
    d = _folder(tmp_path)
    win.navigate(str(d), select=str(d / 'a.png'))
    pump(qapp, .3)
    assert texts(win) == ['Paint-Boy – upravit obrázek', 'Kde se programy hledají…']
    win.do('select_all')
    assert 'PDF-boy – sloučit do jednoho PDF' in texts(win)
    click(win, 'PDF-boy – sloučit do jednoho PDF')
    assert boy == [('pdf-boy', 'sloucit', [str(d / n) for n in ('a.png', 'b.png', 'c.tga')])]


def test_neznamy_format_dostane_kopii_v_png(win, qapp, tmp_path, boy):
    d = _folder(tmp_path)
    win.navigate(str(d), select=str(d / 'c.tga'))
    pump(qapp, .3)
    before = (d / 'c.tga').read_bytes()
    click(win, 'Paint-Boy – upravit obrázek (kopie v PNG)')
    click(win, 'Paint-Boy – upravit obrázek (kopie v PNG)')
    out = d / '_PicsViewer' / '_output'
    assert [f for _, _, (f,) in boy] == [str(out / 'c.png'), str(out / 'c (2).png')]
    assert Image.open(out / 'c.png').getpixel((5, 5)) == (0, 0, 255) and (d / 'c.tga').read_bytes() == before


@pytest.mark.parametrize('how', ['Předat upravený', 'Předat původní', None])
def test_neulozene_upravy(win, qapp, tmp_path, boy, monkeypatch, how):
    d = _folder(tmp_path)
    win.open_path(str(d / 'a.png'))
    pump(qapp, .4)
    win.do('rotate_right')
    pump(qapp, .1)
    assert win.viewer.modified
    monkeypatch.setattr(QMessageBox, 'exec', lambda box: None)
    monkeypatch.setattr(QMessageBox, 'clickedButton', lambda box: next((b for b in box.buttons() if b.text() == how), None))
    click(win, 'Paint-Boy – upravit obrázek')
    if how is None:
        assert boy == [] and win.viewer.modified
    elif how == 'Předat původní':
        assert boy == [('paint-boy', 'otevrit', [str(d / 'a.png')])] and win.viewer.modified
    else:
        (_, _, (f,)), = boy
        assert f == str(d / 'a_v02.0.png') and Image.open(f).size == (30, 40) and not win.viewer.modified
    assert Image.open(d / 'a.png').size == (40, 30)


def test_soubor_od_sourozence_rovnou_na_cary(win, qapp, tmp_path, monkeypatch):
    """PicsViewer.exe --vykres soubor: běžící okno soubor otevře a spustí akci; cizí akci odmítne."""
    d = _folder(tmp_path)
    done = []
    monkeypatch.setattr(win, 'do', lambda aid: done.append((aid, [e.name for e in win.targets()])))
    for then in ('vector', 'delete', ''):
        win.open_path(str(d / 'b.png'))
        instance.then_do(win, then)
        pump(qapp, .2)
    assert done == [('vector', ['b.png'])]


def test_prepinace_odpovidaji_popisu():
    from picsviewer.app import _parse
    for verb in suite.own_manifest()['slovesa']:
        a = _parse([x.replace('{soubor}', 'sken.png') for x in verb['argumenty']])
        assert a.path == 'sken.png' and a.then == {'vykres': 'vector', 'fotky': 'old_photos'}.get(verb['id'])
