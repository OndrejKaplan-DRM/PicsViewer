"""Každý příkaz programu jde spustit ze seznamu i z prohlížeče, nespadne a jeho okno se vejde na malý notebook.

Hvězdička s oblíbenými složkami padala nejmíň od verze 1.2 a nikdo si toho nevšiml, protože ji žádný test neotevřel. Tenhle
projde registr příkazů celý, takže nový příkaz se zkouší sám. Totéž nad rozdělanou úpravou a během načítání: v těchhle dvou
stavech se ztrácela práce a zkoušky psané k jednotlivým funkcím to neviděly (rozbor deníku 2026-12-25)."""
import hashlib
import os
import shutil
import sys
import threading

import pytest
from conftest import SMALL, pump
from PIL import Image
from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox

from picsviewer import actions
from picsviewer.core import outside, winshell
from picsviewer.ui import decoder

SKIP = {'exit'}                                                   # zavře hlavní okno
MANY = {'compare', 'batch', 'contact_sheet', 'rename', 'dupes'}    # chtějí víc vybraných souborů
FILES = ('alfa.png', 'foto_exif.jpg', 'obyc.jpg', 'dve_strany.tif', 'dokument.pdf', 'fotky.zip')


@pytest.fixture
def world(win, qapp, samples_dir, tmp_path, monkeypatch):
    """Okno nad malou složkou; dialogy se jen ukážou a zavřou, cizí programy se nespouštějí. Vrací (okno, nálezy)."""
    d = tmp_path / 'fotky'
    (d / 'podslozka').mkdir(parents=True)
    for n in FILES:
        shutil.copy(os.path.join(samples_dir, n), d / n)
    shutil.copy(d / 'alfa.png', d / 'alfa2.png')
    found = {'aid': '', 'errors': [], 'big': [], 'windows': set()}

    def look(w):
        least = w.minimumSizeHint().expandedTo(w.minimumSize())
        found['windows'].add(type(w).__name__)
        for size, what in ((least, 'nejmenší'), (w.size(), 'výchozí')):
            if size.width() > SMALL[0] or size.height() > SMALL[1]:
                found['big'].append(f'{found["aid"]}: {type(w).__name__} {what} {size.width()} × {size.height()}')

    def run(self, *a):
        self.show()
        pump(qapp, 0.02)
        look(self)
        self.close()
        return 0
    monkeypatch.setattr(QDialog, 'exec', run)
    monkeypatch.setattr(QMessageBox, 'exec', lambda self, *a: 0)
    for n in ('question', 'warning', 'information', 'critical', 'about'):
        monkeypatch.setattr(QMessageBox, n, lambda *a, **k: QMessageBox.StandardButton.No)
    for n in ('getOpenFileName', 'getSaveFileName', 'getOpenFileNames'):
        monkeypatch.setattr(QFileDialog, n, lambda *a, **k: ('', ''))
    monkeypatch.setattr(QFileDialog, 'getExistingDirectory', lambda *a, **k: '')
    for n in ('getText', 'getItem', 'getDouble', 'getInt'):
        monkeypatch.setattr(QInputDialog, n, lambda *a, **k: ('', False))
    monkeypatch.setattr(outside, 'start', lambda *a, **k: None)
    monkeypatch.setattr(outside, 'open_file', lambda *a, **k: None)
    monkeypatch.setattr(outside, 'run', lambda *a, **k: (1, b'', b''))
    monkeypatch.setattr(winshell, 'set_wallpaper', lambda p: True)
    monkeypatch.setattr(sys, 'excepthook', lambda t, e, tb: found['errors'].append(f'{found["aid"]}: {t.__name__}: {e}'))

    def close_menu():
        m = QApplication.activePopupWidget()
        if m is not None:
            m.close()
    menus = QTimer(interval=15, timeout=close_menu)
    menus.start()                                                  # nabídka se opravdu otevře a hned zavře
    win.navigate(str(d))
    pump(qapp, 0.3)

    def others():
        for w in QApplication.topLevelWidgets():
            if w is not win and w.isVisible() and isinstance(w, QDialog):
                look(w)
                w.close()
    found['others'] = others
    found['folder'] = str(d)
    yield win, found
    menus.stop()


@pytest.mark.parametrize('mode', ['browser', 'viewer'])
def test_kazdy_prikaz_jde_spustit_a_vejde_se(world, qapp, mode):
    win, found = world
    b = win.browser
    for a in actions.ACTIONS:
        if a.id in SKIP:
            continue
        found['aid'] = f'{mode}/{a.id}'
        if win.mode != 'browser' and (mode == 'browser' or win.viewer.current_entry() is None):
            win.back_to_list()
        if win.cwd != found['folder']:
            win.back_to_list() if win.mode != 'browser' else None
            win.navigate(found['folder'])
            pump(qapp, 0.2)
        if win.mode == 'browser':
            b.view().clearSelection()
            b.select_vpath(os.path.join(found['folder'], 'alfa.png'))
            if a.id in MANY:
                b.view().selectAll()
            if mode == 'viewer':
                win.enter_viewer()
        try:
            win.do(a.id)
            pump(qapp, 0.02)
            found['others']()
        except Exception as e:   # noqa: BLE001 – projdou se všechny příkazy, nález se vypíše na konci
            found['errors'].append(f'{found["aid"]}: {type(e).__name__}: {e}')
        if win.viewer.slide_timer.isActive():
            win.viewer.toggle_slideshow()
        if win.isFullScreen():
            win.toggle_fullscreen()
        if win.qa['quick_sort'].isChecked():
            win.do('quick_sort')
        win.viewer.discard_edits()
    assert found['errors'] == []
    assert found['big'] == []
    least = win.minimumSizeHint()
    assert least.width() <= SMALL[0] and least.height() <= SMALL[1]
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)     # v testu neběží hlavní smyčka, která to dělá sama
    left = [type(w).__name__ for w in win.findChildren(QDialog) if not w.isVisible() and w is not win._ocr and w not in win.drawings]
    assert left == [], f'zavřená okna zůstala v paměti: {left}'
    assert {'OldPhotoDialog', 'VectorDialog', 'BatchDialog', 'SettingsDialog', 'ProblemDialog', 'KeysHelp'} <= found['windows']


def prints(folder):
    """Otisky všech souborů ve složce: u obrázku rozhodují pixely (hodnocení a štítky se do souboru psát smějí)."""
    out = {}
    for r, _d, fs in os.walk(folder):
        for f in fs:
            path = os.path.join(r, f)
            if f.endswith(('.png', '.jpg')):
                with Image.open(path) as im:
                    data = im.convert('RGBA').tobytes()
            else:
                with open(path, 'rb') as fh:
                    data = fh.read()
            out[os.path.relpath(path, folder)] = hashlib.sha256(data).hexdigest()
    return out


def calm(win):
    """Po příkazu zpátky do obyčejného stavu okna."""
    if win.viewer.slide_timer.isActive():
        win.viewer.toggle_slideshow()
    if win.isFullScreen():
        win.toggle_fullscreen()
    if win.qa['quick_sort'].isChecked():
        win.do('quick_sort')


@pytest.fixture
def careful(world, monkeypatch):
    """Na každou otázku přijde nejopatrnější odpověď: Zrušit, a kde není, tak Ne."""
    b = QMessageBox.StandardButton

    def question(_parent, _title, _text, buttons=b.Yes | b.No, *_a, **_k):
        return b.Cancel if buttons & b.Cancel else b.No
    monkeypatch.setattr(QMessageBox, 'question', question)
    return world


BACK = {'undo', 'revert'}                                          # smějí úpravu vzít zpátky, od toho jsou


def test_kazdy_prikaz_nad_rozdelanou_upravou_nic_neztrati(careful, qapp):
    win, found = careful
    v, d = win.viewer, found['folder']
    before, bad = prints(d), []
    for a in actions.ACTIONS:
        if a.id in SKIP | {'-'}:
            continue
        found['aid'] = a.id
        win.open_path(os.path.join(d, 'alfa.png'))
        pump(qapp, 0.03)
        win.do('negative')
        assert v.current_entry().name == 'alfa.png' and v.modified, a.id
        look = v.cur.convert('RGB').tobytes()
        try:
            win.do(a.id)
            pump(qapp, 0.02)
            found['others']()
        except Exception as e:   # noqa: BLE001 – projdou se všechny příkazy, nález se vypíše na konci
            found['errors'].append(f'{a.id}: {type(e).__name__}: {e}')
        calm(win)
        now = prints(d)
        bad += [f'{a.id}: soubor {f} se změnil nebo zmizel' for f, h in before.items() if now.get(f) != h]
        new = [f for f in now if f not in before]
        if a.id not in BACK and not new and not (v.modified and any(h.img.convert('RGB').tobytes() == look for h in v.hist)):
            bad.append(f'{a.id}: rozdělaná úprava zmizela')
        for f in new:
            os.remove(os.path.join(d, f))
        v.discard_edits()
    assert (found['errors'], bad) == ([], [])


def test_kazdy_prikaz_behem_nacitani_udela_totez_co_po_nacteni(careful, qapp, monkeypatch):
    """Obrázek se teprve čte: příkaz se nesmí tiše zahodit, provést na předchozím obrázku ani spadnout."""
    win, found = careful
    v, d = win.viewer, found['folder']
    before, real, bad = prints(d), decoder.decode, []
    go = threading.Event()

    def decode(entry, *a, **kw):
        if entry.name == 'obyc.jpg':
            go.wait(10)
        return real(entry, *a, **kw)
    monkeypatch.setattr(decoder, 'decode', decode)

    def outcome(aid, late):
        """Co je po příkazu vidět: režim, který obrázek a jak vypadá, nové a změněné soubory, otevřená okna."""
        found['aid'] = aid
        go.set()
        win.open_path(os.path.join(d, 'alfa.png'))
        pump(qapp, 0.02)
        v.decoder.invalidate()                                     # ať se obrázek opravdu čte znovu, ne z mezipaměti
        found['windows'].clear()
        go.clear()
        win.open_path(os.path.join(d, 'obyc.jpg'))
        assert v.current_entry().name == 'obyc.jpg' and v.result is None
        if late:
            go.set()
            pump(qapp, 0.02)
            assert v.result is not None and not v.result.draft
        else:
            QTimer.singleShot(30, go.set)
        try:
            win.do(aid)
            go.set()
            pump(qapp, 0.03)
            found['others']()
        except Exception as e:   # noqa: BLE001 – projdou se všechny příkazy, nález se vypíše na konci
            found['errors'].append(f'{aid}: {type(e).__name__}: {e}')
        go.set()
        calm(win)
        pump(qapp, 0.01)
        e, now = v.current_entry(), prints(d)
        for f in now:
            if f not in before:
                os.remove(os.path.join(d, f))
        changed = sorted(f for f in {*now, *before} if now.get(f) != before.get(f))
        shown = win.mode == 'viewer' and v.cur is not None
        look = hashlib.sha256(v.cur.convert('RGB').tobytes()).hexdigest()[:8] if shown else ''
        if win.mode == 'viewer' and e is None:
            bad.append(f'{aid}: na obrazovce zůstal obrázek, který program už nezná')
        got = (win.mode, e.name if e else '', look, v.modified, changed, sorted(found['windows']))
        v.discard_edits()
        return got
    for a in actions.ACTIONS:
        if a.id in SKIP | {'-'}:
            continue
        after, during = outcome(a.id, True), outcome(a.id, False)
        if after != during:
            bad.append(f'{a.id}: po načtení {after}, během načítání {during}')
    assert (found['errors'], bad) == ([], [])
