"""Každý příkaz programu jde spustit ze seznamu i z prohlížeče, nespadne a jeho okno se vejde na malý notebook.

Hvězdička s oblíbenými složkami padala nejmíň od verze 1.2 a nikdo si toho nevšiml, protože ji žádný test neotevřel. Tenhle
projde registr příkazů celý, takže nový příkaz se zkouší sám."""
import os
import shutil
import sys

import pytest
from conftest import SMALL, pump
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox

from picsviewer import actions
from picsviewer.core import outside, winshell

SKIP = {'exit'}                                                   # zavře hlavní okno
MANY = {'compare', 'batch', 'contact_sheet', 'rename', 'dupes'}    # chtějí víc vybraných souborů
FILES = ('alfa.png', 'foto.jpg', 'obyc.jpg', 'vicestranne.tif', 'dokument.pdf', 'archiv.zip')


@pytest.fixture
def world(win, qapp, samples_dir, tmp_path, monkeypatch):
    """Okno nad malou složkou; dialogy se jen ukážou a zavřou, cizí programy se nespouštějí. Vrací (okno, nálezy)."""
    d = tmp_path / 'fotky'
    (d / 'podslozka').mkdir(parents=True)
    names = [n for n in FILES if os.path.exists(os.path.join(samples_dir, n))]
    assert 'alfa.png' in names
    for n in names:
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
    assert {'OldPhotoDialog', 'VectorDialog', 'BatchDialog', 'SettingsDialog', 'ProblemDialog', 'KeysHelp'} <= found['windows']
