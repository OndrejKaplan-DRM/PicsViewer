"""Okno Výkres: převod na čáry, úpravy myší a klávesami, uložení, ochrana souborů, obnova po pádu, hledání podle vzoru, export."""
import os
import time

import pytest
from conftest import pump
from kresby import schema
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from picsviewer.core import vekgeo as geo, veksvg
from picsviewer.core.vekkolmo import axis
from picsviewer.core.vektor import PAPER

K, B, M = Qt.Key, QMessageBox.StandardButton, Qt.KeyboardModifier
LEFT, NONE = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton


class Mys:
    """Myš nad plátnem v souřadnicích výkresu (QTest.mouseMove bez displeje pohyb nedoručí)."""

    def __init__(self, c):
        self.c = c

    def send(self, kind, at, b=NONE, bs=NONE, m=M.NoModifier):
        p = self.c.to_view(*at)
        QApplication.sendEvent(self.c, QMouseEvent(kind, p, self.c.mapToGlobal(p), b, bs, m))

    def click(self, *at, m=M.NoModifier):
        self.drag(at, at, m)

    def drag(self, a, b, m=M.NoModifier):
        self.send(QEvent.Type.MouseMove, a, m=m)
        self.send(QEvent.Type.MouseButtonPress, a, LEFT, LEFT, m)
        for i in range(1, 7 if a != b else 0):
            self.send(QEvent.Type.MouseMove, [u + (v - u) * i / 6 for u, v in zip(a, b)], bs=LEFT, m=m)
        self.send(QEvent.Type.MouseButtonRelease, b, LEFT, m=m)


@pytest.fixture()
def slozka(tmp_path):
    d = tmp_path / 'vykresy'
    d.mkdir()
    schema()[0].hotovo().save(d / 'schema.png')
    return d


@pytest.fixture()
def otevri(qapp, win, monkeypatch):
    """Funkce, která soubor otevře a převede. Odpovědi na otázky bere ze seznamu `odpovedi`, otázky zapisuje do `otazky`."""
    monkeypatch.setattr(QMessageBox, 'question', lambda _w, _t, text, *_a: otevri.otazky.append(text) or otevri.odpovedi.pop(0))

    def otevri(path, cekat=True):
        win.navigate(os.path.dirname(str(path)))
        win.refresh(quiet=True)
        win.open_path(str(path))
        pump(qapp, .3)
        d = win.act_vector()
        t = time.monotonic()
        while cekat and d.job is not None and time.monotonic() - t < 60:
            pump(qapp, .02)
        d._grow.stop()                                           # kreslení výsledku zleva doprava je jen podívaná
        d.canvas.hidden = set()
        return d
    otevri.odpovedi, otevri.otazky = [], []
    yield otevri
    otevri.odpovedi = [B.Discard] * 9
    for d in list(win.drawings):
        d.close()
    pump(qapp, .05)


def cara(d, a, b):
    """Číslo čáry nebo obrysu, na kterém leží oba body."""
    return next(s.id for s in d.canvas.d.shapes.values() if s.kind in ('cara', 'lomena') and max(geo.nearest(s, *a)[0], geo.nearest(s, *b)[0]) < 3)


def test_prevod_uprava_a_ulozeni(qapp, win, slozka, otevri):
    puvodni = (slozka / 'schema.png').read_bytes()
    d = otevri(slozka / 'schema.png')
    c, m = d.canvas, Mys(d.canvas)
    kinds = [s.kind for s in c.d.shapes.values()]
    assert kinds.count('lomena') >= 2 and kinds.count('kruh') == 1 and kinds.count('text') >= 2, kinds
    assert not c.d.dirty and d.status.text().startswith('Hotovo za')
    i = cara(d, (300, 700), (900, 700))
    y = c.d.shapes[i].pts[0][1]
    m.click(800, 700)
    assert c.sel == {i}
    m.drag((800, 700), (800, 760), M.AltModifier)                # Alt vypne přichytávání
    pump(qapp, .02)
    assert c.d.shapes[i].pts[0][1] == pytest.approx(y + 60, abs=1.5) and len(c.d.changes) == 1
    QTest.keyClick(c, K.Key_Z, M.ControlModifier)
    assert c.d.shapes[i].pts[0][1] == y and not c.d.changes
    QTest.keyClick(c, K.Key_Y, M.ControlModifier)
    assert c.d.dirty
    p = d.save()
    assert p == str(slozka / 'schema.svg') and not c.d.dirty
    assert (slozka / 'schema.png').read_bytes() == puvodni
    d.close()
    d = otevri(p)                                                # znovu otevřený výkres ví, co se v něm změnilo
    assert d.path == p and len(d.canvas.d.changes) == 1 and d.pil.size == (1200, 900)
    assert d.canvas.d.mark(d.canvas.d.shapes[i]) != ''
    assert not otevri.otazky


def test_soubor_zmeneny_jinde_se_neprepise(slozka, otevri):
    d = otevri(slozka / 'schema.png')
    c = d.canvas
    p = d.save()
    jine = open(p, encoding='utf-8').read().replace('<g ', '<!-- upravil jiný program --><g ', 1)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(jine)
    c.select([cara(d, (300, 700), (900, 700))])
    QTest.keyClick(c, K.Key_Down)
    q = d.save()
    assert q == str(slozka / 'schema_v02.0.svg') and 'mezitím změnil jiný program' in d.status.text()
    assert open(p, encoding='utf-8').read() == jine
    QTest.keyClick(c, K.Key_Down)
    assert d.save() == q                                         # dál už se ukládá do nového souboru


def test_pad_programu_a_obnova(qapp, win, slozka, otevri):
    d = otevri(slozka / 'schema.png')
    c = d.canvas
    c.select([cara(d, (300, 700), (900, 700))])
    QTest.keyClick(c, K.Key_Down)
    d._autosave()
    zalohy = win.paths.backup / 'vykresy'
    assert len(os.listdir(zalohy)) == 1
    d.rescue.drop = lambda: None                                 # pád: okno zmizí, aniž by po sobě uklidilo
    c.d.set_saved()
    d.close()
    otevri.odpovedi = [B.Yes]
    d = otevri(slozka / 'schema.png')
    assert 'zbyl neuložený výkres' in otevri.otazky[0]
    assert len(d.canvas.d.changes) == 1 and d.canvas.d.dirty
    assert d.save() == str(slozka / 'schema.svg') and not os.listdir(zalohy)


def test_zahozena_prace_zustane_mesic_v_zaloze(win, slozka, otevri):
    d = otevri(slozka / 'schema.png')
    c = d.canvas
    c.select([cara(d, (300, 700), (900, 700))])
    QTest.keyClick(c, K.Key_Delete)
    otevri.odpovedi = [B.Cancel, B.Discard]
    d.close()
    assert d.isVisible() and d in win.drawings                   # Zrušit: okno zůstane
    d.close()
    assert d not in win.drawings and not (slozka / 'schema.svg').exists()
    [name] = os.listdir(win.paths.backup / 'vykresy')
    assert name.startswith('schema_zahozeno_')
    with open(win.paths.backup / 'vykresy' / name, 'rb') as f:
        assert len(veksvg.loads(f.read())[0].changes) == 1


def test_linky_papiru_jsou_ve_skryte_vrstve(slozka, otevri):
    from PIL import Image
    from test_vektorizace import ctverecky
    ctverecky(Image.open(slozka / 'schema.png')).save(slozka / 'ctverecky.png')
    d = otevri(slozka / 'ctverecky.png')
    assert 'Linky papíru (52) jsou ve skryté vrstvě' in d.status.text()
    assert not d.canvas.d.layer(PAPER).visible
    tree = d.layers.tree
    names = [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]
    assert any(PAPER in n for n in names), names


def test_najit_podobne_a_nahradit(qapp, slozka, otevri):
    d = otevri(slozka / 'schema.png')
    c, f = d.canvas, d.find
    d.look()                                                     # nic není vybrané: vzor se označí rámečkem
    Mys(c).drag((370, 140), (550, 260))
    t = time.monotonic()
    while f.job is not None and time.monotonic() - t < 30:
        pump(qapp, .02)
    assert [q.turn for q in f.good()] in ([90], [270]), f.info.text()
    x, y = f.good()[0].at
    assert abs(x - 1000) < 15 and abs(y - 440) < 15
    f.toggle_at(x, y)
    assert not f.chosen()
    f.toggle_at(x, y)
    n = len(c.d.changes)
    f.swap()
    assert len(c.d.changes) == n + 1 and 'Nahrazeno vzorem' in c.d.changes[-1].text
    c.undo()
    assert len(c.d.changes) == n


def test_prepis_textu_a_exporty(slozka, otevri):
    d = otevri(slozka / 'schema.png')
    c = d.canvas
    zbyva = len(c.waiting_texts())
    c.next_text()
    c.editor.setPlainText('R1 470 Ω')
    QTest.keyClick(c.editor, K.Key_Tab)                          # Tab uloží a skočí na další text
    assert c.editor is not None and len(c.waiting_texts()) == zbyva - 1
    QTest.keyClick(c.editor, K.Key_Escape)
    assert any(s.kind == 'text' and s.text == 'R1 470 Ω' for s in c.d.shapes.values())
    zacatky = {'dxf': b'0\r\nSECTION\r\n', 'pdf': b'%PDF', 'png': b'\x89PNG', 'svg': b'<?xml'}
    for kind, start in zacatky.items():
        p = d.export(kind, str(slozka / f'export.{kind}'))
        with open(p, 'rb') as fh:
            data = fh.read()
        assert data.startswith(start) and len(data) > 1500, (kind, data[:40])
    assert c.d.dirty                                             # export není uložení práce


def test_export_neprepise_original(slozka, otevri, monkeypatch):
    varovani = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda _w, _t, text, *_a: varovani.append(text))
    d = otevri(slozka / 'schema.png')
    data = (slozka / 'schema.png').read_bytes()
    assert d.export('png', str(slozka / 'schema.png')) == '' and 'původní soubor' in varovani[0]
    assert (slozka / 'schema.png').read_bytes() == data


def test_zavreni_uprostred_rozpoznavani(qapp, win, slozka, otevri):
    d = otevri(slozka / 'schema.png', cekat=False)
    assert d.job is not None
    d.close()
    pump(qapp, .1)
    assert not win.drawings and sorted(os.listdir(slozka)) == ['schema.png']


def sikme(d, ids):
    """Úseky změněných čar, které přestaly být vodorovné nebo svislé."""
    segs = [q for i in ids if d.shapes[i].kind in ('cara', 'lomena') for q in zip(d.shapes[i].pts, d.shapes[i].pts[1:])]
    return [q for q in segs if geo.dist(*q) > 1 and axis(*q) is None]


def test_privody_zustanou_kolme(qapp, slozka, otevri):
    d = otevri(slozka / 'schema.png')
    c, m = d.canvas, Mys(d.canvas)
    odpor = cara(d, (430, 180), (490, 180))
    dratu = [i for i, s in c.d.shapes.items() if i != odpor and s.kind in ('cara', 'lomena') and not sikme(c.d, [i])]
    d.snap_box.setChecked(False)
    m.drag((430, 180), (430, 250))
    assert len(c.d.changes) == 1 and not sikme(c.d, dratu)
    assert geo.nearest(c.d.shapes[odpor], 400, 270)[0] < 3
    leva = [s for s in c.d.shapes.values() if s.id != odpor and s.kind in ('cara', 'lomena') and geo.nearest(s, 398, 270)[0] < 3]
    assert leva, 'levý přívod se odpojil'
    for _ in range(3):
        QTest.keyClick(c, K.Key_Up, M.ShiftModifier)
    assert len(c.d.changes) == 2 and not sikme(c.d, dratu)
    c.undo()
    c.undo()
    d.square_box.setChecked(False)
    m.drag((430, 180), (430, 250))
    assert sikme(c.d, dratu)                                     # vypnuté: čáry se jen natáhnou
