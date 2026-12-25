"""Výkres: plný disk, zavření celého programu, zahození a pád uprostřed kreslení nesmějí nic ztratit.

Přípravky si bere z tests/test_vektor_okno.py.
"""
import errno
import os

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from picsviewer.core import safeio, veksvg
from test_vektor_okno import B, K, M, Mys, cara, otevri, slozka  # noqa: F401


def uprav(d):
    d.canvas.select([cara(d, (300, 700), (900, 700))])
    QTest.keyClick(d.canvas, K.Key_Down)
    assert d.canvas.d.dirty


@pytest.fixture()
def plny_disk(monkeypatch):
    """Zápis do složky s výkresy selže jako na plném disku. Vrací seznam varování, která program ukázal."""
    videno = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda _w, _t, text, *_a: videno.append(text))
    puvodni = safeio.write_bytes

    def zapis(path, data, **k):
        if 'vykresy' in os.path.basename(os.path.dirname(str(path))) and 'BackUp' not in str(path):
            raise OSError(errno.ENOSPC, 'No space left on device')
        return puvodni(path, data, **k)

    def zapni():
        monkeypatch.setattr(safeio, 'write_bytes', zapis)
        return videno
    zapni.zpet = lambda: monkeypatch.setattr(safeio, 'write_bytes', puvodni)
    return zapni


def test_plny_disk_pri_zavreni_necha_okno_i_praci(win, slozka, otevri, plny_disk):
    d = otevri(slozka / 'schema.png')
    uprav(d)
    videno = plny_disk()
    otevri.odpovedi = [B.Save]
    d.close()
    assert d.isVisible() and d in win.drawings and d.canvas.d.dirty
    assert len(videno) == 1 and not (slozka / 'schema.svg').exists()
    plny_disk.zpet()
    assert d.save() == str(slozka / 'schema.svg')


def test_plny_disk_necha_puvodni_vykres(win, slozka, otevri, plny_disk):
    d = otevri(slozka / 'schema.png')
    p = d.save()
    puvodni = open(p, 'rb').read()
    uprav(d)
    videno = plny_disk()
    assert d.save() == '' and len(videno) == 1
    assert open(p, 'rb').read() == puvodni and d.canvas.d.dirty


@pytest.mark.parametrize('odpoved', [B.Save, B.Cancel])
def test_zavreni_programu_se_zepta_na_vykres(win, slozka, otevri, plny_disk, odpoved):
    d = otevri(slozka / 'schema.png')
    uprav(d)
    plny_disk()
    otevri.odpovedi = [odpoved]
    win.close()
    assert win.isVisible() and d.isVisible() and d.canvas.d.dirty
    assert len(otevri.otazky) == 1
    plny_disk.zpet()


def test_zahozeni_uprostred_kresleni_ulozi_zalohu(win, slozka, otevri):
    d = otevri(slozka / 'schema.png')
    uprav(d)
    d.use('cara')
    Mys(d.canvas).click(200, 200)                                # první bod nové čáry, druhý už ne
    assert d.canvas.tool.base is not None
    otevri.odpovedi = [B.Discard]
    d.close()
    zalohy = win.paths.backup / 'vykresy'
    names = os.listdir(zalohy) if zalohy.exists() else []
    assert len(names) == 1 and names[0].startswith('schema_zahozeno_'), names
    with open(zalohy / names[0], 'rb') as f:
        assert len(veksvg.loads(f.read())[0].changes) == 1


def test_prubezna_zaloha_bezi_i_pri_kresleni_navazujicich_car(win, slozka, otevri):
    """Nástroj Čára po každém úseku čeká na další bod. Odklad zálohy proto nesmí trvat, dokud ho uživatel nevypne."""
    d = otevri(slozka / 'schema.png')
    d.use('cara')
    m = Mys(d.canvas)
    for x in range(200, 700, 100):
        m.click(x, 200 + x % 200)
    assert len(d.canvas.d.changes) == 4 and d.canvas.tool.base is not None
    for _ in range(5):                                           # 5 × 8 s časovače
        d._autosave()
    zalohy = win.paths.backup / 'vykresy'
    names = os.listdir(zalohy) if zalohy.exists() else []
    assert len(names) == 1, names
    with open(zalohy / names[0], 'rb') as f:
        assert len(veksvg.loads(f.read())[0].changes) == 4
