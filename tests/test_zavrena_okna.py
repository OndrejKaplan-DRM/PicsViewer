"""Zavřené okno se uvolní i s obrázkem. Do verze 1.11.1 žilo až do konce programu: sken A4 v 600 dpi stál 250 MB za každé otevření."""
import os
import shutil
import sys
import threading

import pytest
import shiboken6
from conftest import pump
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QDialog

from picsviewer.ui import dlg_scan


@pytest.fixture
def folder(win, qapp, samples_dir, tmp_path, monkeypatch):
    for n in ('alfa.png', 'foto_exif.jpg', 'obyc.jpg'):
        shutil.copy(os.path.join(samples_dir, n), tmp_path / n)
    win.navigate(str(tmp_path))
    pump(qapp, 0.2)
    win.browser.select_vpath(str(tmp_path / 'obyc.jpg'))
    seen, errors = [], []

    def run(self):
        seen.append(self)
        self.show()
        if isinstance(self, dlg_scan._ScanBase) and self.job is None:
            self.b_start.click()
        pump(qapp, 0.05)
        self.reject()
        return 0
    monkeypatch.setattr(QDialog, 'exec', run)
    monkeypatch.setattr(sys, 'excepthook', lambda t, e, tb: errors.append(f'{t.__name__}: {e}'))
    return seen, errors


def freed(qapp):
    pump(qapp, 0.05)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize('cmd', ['old_photos', 'save_as', 'info', 'problem', 'settings', 'dupes', 'kind'])
def test_zavrene_okno_se_uvolni(win, qapp, folder, cmd):
    seen, errors = folder
    win.do(cmd)
    freed(qapp)
    assert seen, 'okno se vůbec neotevřelo'
    assert [type(w).__name__ for w in seen if shiboken6.isValid(w)] == []
    assert errors == []


def test_zavreni_behem_hledani_nic_nerozbije(win, qapp, folder, monkeypatch):
    """Hledání doběhne až po uvolnění okna: jeho výsledek už nesmí sáhnout na tlačítka, která nejsou."""
    seen, errors = folder
    go, done = threading.Event(), threading.Event()

    def slow(self, fn, ready):
        def work(step):
            go.wait(5)
            step(1, 2, 'soubor')
            return []
        real(self, work, ready)
        self.job.finished.connect(lambda _r: done.set())
    real = dlg_scan._ScanBase._run
    monkeypatch.setattr(dlg_scan._ScanBase, '_run', slow)
    win.do('dupes')
    freed(qapp)
    assert not shiboken6.isValid(seen[0])
    go.set()
    for _ in range(100):
        pump(qapp, 0.02)
        if done.is_set():
            break
    assert done.is_set(), 'hledání nedoběhlo, zkouška nic neověřila'
    assert errors == []
