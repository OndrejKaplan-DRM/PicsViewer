"""Příkaz stisknutý dřív, než se obrázek načte: počká na něj, nic se nezahodí a nic se nestane jinému obrázku."""
import os
import threading
import time

import pytest
from PIL import Image
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from picsviewer.ui import decoder


def pump(app, sec):
    """Běh programu bez čekání na načtení (conftest.pump na něj čeká, a tady se zdržuje schválně)."""
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def wait(app, ok, seconds=8):
    end = time.monotonic() + seconds
    while not ok() and time.monotonic() < end:
        pump(app, 0.03)
    return ok()


def pic(path, color='red', size=(60, 40)):
    im = Image.new('RGB', size, color)
    im.paste('white', (0, 0, 10, 10))                            # bílý roh ukáže otočení
    im.save(path)
    return str(path)


def corner(im):
    """Kde je bílý roh: 'lh', 'ph', 'pd', 'ld'."""
    im = im.convert('RGB')
    w, h = im.size
    at = {'lh': (3, 3), 'ph': (w - 4, 3), 'pd': (w - 4, h - 4), 'ld': (3, h - 4)}
    return next(k for k, xy in at.items() if min(im.getpixel(xy)) > 200)


@pytest.fixture
def slow(monkeypatch):
    """Dekódování čeká, dokud ho test nepustí: velký soubor na pomalém disku."""
    go, real = threading.Event(), decoder.decode

    def decode(entry, *a, **kw):
        go.wait(20)
        return real(entry, *a, **kw)
    monkeypatch.setattr(decoder, 'decode', decode)
    yield go
    go.set()


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / 'fotky'
    d.mkdir()
    return d


def open_slow(win, app, path):
    win.open_path(str(path))
    pump(app, 0.2)
    assert win.mode == 'viewer' and win.viewer.loading() and not win.viewer.can_edit()


def later(ms, fn):
    QTimer.singleShot(ms, fn)


def test_uprava_a_ulozeni_pockaji(win, qapp, folder, slow):
    p = pic(folder / 'velky.png')
    open_slow(win, qapp, p)
    seen = []
    later(150, lambda: seen.append((win.viewer.waiting, win.statusBar().currentMessage())))
    later(300, slow.set)
    win.do('rotate_right')
    assert seen == [(True, 'Obrázek se načítá, příkaz se provede hned potom…')]
    assert win.viewer.modified and not win.viewer.waiting and QApplication.overrideCursor() is None
    win.do('rotate_right')
    win.do('save')
    pump(qapp, 0.3)
    with Image.open(folder / 'velky_v02.0.png') as im:
        assert im.size == (60, 40) and corner(im) == 'pd'
    with Image.open(p) as im:
        assert corner(im) == 'lh', 'originál zůstává'


def test_uprava_ze_seznamu_staci_jednou(win, qapp, folder, slow):
    pic(folder / 'a.png')
    win.navigate(str(folder))
    pump(qapp, 0.4)
    win.browser.select_vpath(str(folder / 'a.png'))
    later(200, slow.set)
    win.do('grayscale')
    assert win.mode == 'viewer' and win.viewer.modified and win.viewer.cur.mode in ('L', 'LA')


def test_jiny_obrazek_uprava_nedostane(win, qapp, folder, slow):
    """Během čekání se otevře jiný soubor (dvojklik v Průzkumníku): úprava patřila tomu prvnímu."""
    pic(folder / 'a.png')
    pic(folder / 'b.png', 'blue')
    open_slow(win, qapp, folder / 'a.png')
    later(100, lambda: win.viewer.step(1))
    later(250, slow.set)
    win.do('rotate_right')
    assert wait(qapp, win.viewer.can_edit)
    assert win.viewer.current_entry().name == 'b.png' and not win.viewer.modified
    assert 'nestihl' in win.statusBar().currentMessage() or 'nejde' in win.statusBar().currentMessage()


def test_smazat_pocka_az_je_obrazek_videt(win, qapp, folder, slow, monkeypatch):
    """Na obrazovce je ještě předchozí obrázek; otázka na smazání se smí objevit až nad tím, kterého se týká."""
    pic(folder / 'a.png')
    pic(folder / 'b.png', 'blue')
    asked = []

    def question(*a, **k):
        r = win.viewer.result
        asked.append((a[2], r is not None and r.entry.name))
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, 'question', question)
    monkeypatch.setattr(QMessageBox, 'warning', question)
    open_slow(win, qapp, folder / 'b.png')
    later(200, slow.set)
    win.act_delete(True)
    assert len(asked) == 1 and 'b.png' in asked[0][0] and asked[0][1] == 'b.png'
    assert sorted(os.listdir(folder)) == ['a.png', 'b.png']


def test_zavreni_okna_pocka_na_upravu_a_zepta_se(win, qapp, folder, slow, monkeypatch):
    pic(folder / 'a.png')
    asked = []

    def question(*a, **k):
        asked.append(a[2])
        return QMessageBox.StandardButton.Cancel
    monkeypatch.setattr(QMessageBox, 'question', question)
    open_slow(win, qapp, folder / 'a.png')
    later(100, win.close)
    later(300, slow.set)
    win.do('sepia')
    assert win.viewer.modified
    assert wait(qapp, lambda: asked), 'zavření po dokončení úpravy se má zeptat'
    assert win.isVisible() and 'byl upraven' in asked[0]


def test_vadny_a_prilis_pomaly_obrazek(win, qapp, folder, slow):
    pic(folder / 'a.png')
    (folder / 'vadny.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'x' * 200)
    open_slow(win, qapp, folder / 'a.png')
    t = time.monotonic()
    assert not win.viewer.ready(0.3) and time.monotonic() - t < 3
    assert win.viewer.loading() and not win.viewer.waiting and QApplication.overrideCursor() is None
    slow.set()
    assert wait(qapp, win.viewer.can_edit)
    win.viewer.step(1)
    win.do('rotate_left')
    assert not win.viewer.modified and win.statusBar().currentMessage() == 'Tento soubor nejde upravit.'


def test_ulozit_jako_a_kopie_do_schranky_berou_novy_obrazek(win, qapp, folder, slow):
    pic(folder / 'a.png')
    pic(folder / 'b.png', 'blue', (80, 20))
    open_slow(win, qapp, folder / 'b.png')
    later(200, slow.set)
    e, im = win._source_image()
    assert e.name == 'b.png' and im is win.viewer.cur
    win.act_copy()
    assert QApplication.clipboard().image().size().toTuple() == (80, 20)
