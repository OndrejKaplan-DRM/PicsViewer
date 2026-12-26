"""Nástroje 1.1: duplicity (jádro i dialog), porovnání, rychlé třídění, hledání AI, jedna instance, přípony."""
import os
import shutil

import pytest
from PIL import Image, ImageEnhance
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from conftest import pump
from picsviewer import samples
from picsviewer.core import dupes, vfs


def make_photos(d):
    base = samples.base_image(400, 300)
    base.save(d / 'a.jpg', quality=92)
    shutil.copy(d / 'a.jpg', d / 'a_kopie.jpg')                      # bajtově stejná
    base.resize((200, 150)).save(d / 'a_mala.jpg', quality=70)        # podobná: menší a horší kvalita
    ImageEnhance.Brightness(base).enhance(1.08).save(d / 'a_svetlejsi.png')
    Image.effect_noise((400, 300), 60).convert('RGB').save(d / 'jina.jpg')
    (d / 'sub').mkdir()
    shutil.copy(d / 'a.jpg', d / 'sub' / 'a.jpg')


def test_dupes_core(tmp_path):
    make_photos(tmp_path)
    ents = dupes.walk_images(str(tmp_path))
    assert len(ents) == 6
    assert len(dupes.walk_images(str(tmp_path), recursive=False)) == 5
    ex = dupes.exact_groups(ents)
    assert len(ex) == 1 and sorted(e.name for e in ex[0]) == ['a.jpg', 'a.jpg', 'a_kopie.jpg']
    sim = dupes.similar_groups(ents, threshold=6)
    assert len(sim) == 1 and {e.name for e in sim[0]} == {'a.jpg', 'a_kopie.jpg', 'a_mala.jpg', 'a_svetlejsi.png'}
    info = {e.vpath: Image.open(e.real).size for e in sim[0]}
    assert dupes.best_of(sim[0], info).name in ('a.jpg', 'a_kopie.jpg', 'a_svetlejsi.png')
    assert dupes.dhash(Image.new('RGB', (10, 10))) == 0


def test_z_dvou_stejnych_zustane_puvodni_jmeno(tmp_path):
    """Kopie z Průzkumníku je do posledního bajtu i času stejná: do Koše patří „Potok - kopie.jpg“, ne „Potok.jpg“."""
    for name in ('Potok - kopie.jpg', 'Potok.jpg', 'Potok (1).jpg'):
        Image.new('RGB', (40, 30), 'blue').save(tmp_path / name)
        os.utime(tmp_path / name, (1.7e9, 1.7e9))
    group = dupes.exact_groups(dupes.walk_images(str(tmp_path)))[0]
    assert len(group) == 3 and dupes.best_of(group).name == 'Potok.jpg'


def test_dhash_cache_roundtrip(tmp_path):
    from picsviewer.core.thumbcache import ThumbCache
    make_photos(tmp_path)
    c = ThumbCache(tmp_path / 't.db')
    e = vfs.entry_for(str(tmp_path / 'a.jpg'))
    big = (1 << 64) - 5
    c.put_hash(e, big)
    assert c.get_hash(e) == big
    ents = dupes.walk_images(str(tmp_path))
    g1 = dupes.similar_groups(ents, 6, cache=c)
    g2 = dupes.similar_groups(ents, 6, cache=c)
    assert [len(g) for g in g1] == [len(g) for g in g2]


@pytest.fixture()
def win(qapp, samples_dir, tmp_path):
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    paths = Paths(str(tmp_path / 'home'))
    w = MainWindow(paths, Settings(paths.ini), start=samples_dir)
    w.resize(1100, 700)
    w.show()
    pump(qapp, 0.4)
    yield w
    w.viewer.discard_edits()
    w.close()
    pump(qapp, 0.1)


def wait(qapp, cond, sec=20):
    import time
    t = time.time()
    while time.time() - t < sec:
        pump(qapp, 0.1)
        if cond():
            return True
    return False


def test_dupes_dialog_trash_and_undo(qapp, win, tmp_path):
    d = tmp_path / 'fotky'
    d.mkdir()
    make_photos(d)
    win.navigate(str(d))
    pump(qapp, 0.3)
    from picsviewer.ui.dlg_scan import DupesDialog
    dlg = DupesDialog(win, str(d), win.cache)
    dlg.mode.setCurrentIndex(dlg.mode.findData('exact'))
    dlg.start()
    assert wait(qapp, lambda: dlg.b_start.isEnabled() and dlg.groups)
    assert len(dlg.groups) == 1 and len(dlg.marked()) == 2
    from unittest import mock
    from PySide6.QtWidgets import QMessageBox
    with mock.patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
        dlg.trash_marked()
    left = [p for p in (d / 'a.jpg', d / 'a_kopie.jpg', d / 'sub' / 'a.jpg') if p.exists()]
    if len(left) == 3:
        pytest.skip('Koš není k dispozici')
    assert len(left) == 1 and dlg.groups == []
    dlg.close()
    win.do('undo')
    assert all(p.exists() for p in (d / 'a.jpg', d / 'a_kopie.jpg', d / 'sub' / 'a.jpg'))


def test_ai_scan_dialog(qapp, win, samples_dir):
    from picsviewer.ui.dlg_scan import AiScanDialog
    dlg = AiScanDialog(win, samples_dir)
    assert wait(qapp, lambda: dlg.b_start.isEnabled() and dlg.results)
    names = {e.name: r.level for e, r in dlg.results}
    assert names.get('ai_parametry.png') == 4 and names.get('ai_c2pa.jpg') == 4
    assert 'foto_exif.jpg' not in names and dlg.table.rowCount() == len(dlg.results)
    dlg.close()


def test_compare_dialog_sync_diff(qapp, win, samples_dir):
    from picsviewer.ui.compare import CompareDialog
    ents = [vfs.entry_for(os.path.join(samples_dir, n)) for n in ('obyc.jpg', 'foto.webp', 'alfa.png')]
    dlg = CompareDialog(win, ents)
    dlg.resize(1000, 500)
    dlg.show()
    pump(qapp, 0.4)
    a, b = dlg.panes[0].view, dlg.panes[1].view
    a.zoom_step(1)
    a.zoom_step(1)
    pump(qapp, 0.1)
    assert abs(a.view_rel()[0] - b.view_rel()[0]) < 1e-6
    a.pan(30, 0)
    assert abs(a.view_rel()[1] - b.view_rel()[1]) < 1e-3
    dlg.toggle_diff()
    assert dlg.diff_on and 'Rozdíl' in dlg.panes[1].head.text()
    dlg.toggle_diff()
    dlg.close()


def test_compare_stays_fitted_after_deleting_one(qapp, win, tmp_path):
    """Po smazání jedné ze tří fotek se zbylé vejdou do větších rámečků obě; levá zůstávala malá (do 1.11.0)."""
    from picsviewer.ui.compare import CompareDialog
    for n in ('a.jpg', 'b.jpg', 'c.jpg'):
        samples.base_image(900, 600).save(tmp_path / n)
    win.s.set('files.confirm_delete', False)
    dlg = CompareDialog(win, [vfs.entry_for(str(tmp_path / n)) for n in ('a.jpg', 'b.jpg', 'c.jpg')])
    dlg.resize(1000, 500)
    dlg.show()
    pump(qapp, 0.3)
    dlg.panes[0].view.zoom_step(1)
    dlg.fit()
    dlg.trash(dlg.panes[2])
    pump(qapp, 0.3)
    for p in dlg.panes:
        assert abs(p.view.zoom - p.view.fit_zoom('fit')) < 1e-6
    dlg.full()
    dlg.panes[0].view.pan(-40, -20)
    assert [p.view.zoom for p in dlg.panes] == [1.0, 1.0], 'posun nesmí zrušit 100 %'
    dlg.close()


def test_quick_sort_digits_and_undo(qapp, win, tmp_path):
    src = tmp_path / 'trideni'
    src.mkdir()
    for n in ('1.jpg', '2.jpg', '3.jpg'):
        samples.base_image(60, 40).save(src / n)
    target = tmp_path / 'rodina'
    win.s.set_raw('Sort', '1', str(target))
    win.s.set_raw('Sort', 'mode', 'move')
    win.navigate(str(src))
    pump(qapp, 0.3)
    win.browser.select_vpath(str(src / '1.jpg'))
    win.do('quick_sort')
    pump(qapp, 0.6)
    assert win.mode == 'viewer' and win.viewer.sortbar.isVisible() and 'rodina' in win.viewer.sortbar.text()
    pump(qapp, .05)
    assert win.viewer.sortbar.height() < 60 < win.viewer.view.height(), 'proužek třídění zabral místo obrázku'
    view = win.viewer.view
    for k, text in ((Qt.Key.Key_Plus, '+'), (Qt.Key.Key_0, '0')):     # „1“ na české klávesnici je „+“
        QApplication.sendEvent(view, QKeyEvent(QKeyEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier, text))
        pump(qapp, 0.5)
    assert (target / '1.jpg').exists() and not (src / '1.jpg').exists()
    assert win.viewer.current_entry().name == '3.jpg'                 # 2.jpg přeskočeno nulou
    win.do('undo')
    pump(qapp, 0.5)
    assert (src / '1.jpg').exists() and not (target / '1.jpg').exists()
    win.back_to_list()
    assert view.digit_handler is None and not win.viewer.sortbar.isVisible()


def test_single_instance_channel(qapp, tmp_path):
    """Druhý proces pošle cestu běžícímu oknu a dostane potvrzení (ve stejném procesu to nejde: waitFor… drží GIL)."""
    import subprocess
    import sys
    from PySide6.QtWidgets import QWidget
    from picsviewer.ui import instance
    got = []

    class Fake(QWidget):
        def open_path(self, p):
            got.append(p)

        def do(self, action):
            got.append(action)
    w = Fake()
    name = instance.channel_name(tmp_path) + '-test'
    srv = instance.serve(name, w)
    src = os.path.join(os.path.dirname(__file__), '..', 'src')
    code = ('import sys; from PySide6.QtCore import QCoreApplication; a = QCoreApplication([]); '
            'from picsviewer.ui import instance; '
            f'sys.exit(0 if instance.send_to_running({name!r}, *sys.argv[1:]) else 3)')
    try:
        assert srv is not None
        env = dict(os.environ, PYTHONPATH=os.path.abspath(src), PYTHONUTF8='1')
        proc = subprocess.Popen([sys.executable, '-c', code, 'C:\\Fotky\\léto.jpg'], env=env)
        assert wait(qapp, lambda: proc.poll() is not None, 20)
        assert proc.returncode == 0 and got == ['C:\\Fotky\\léto.jpg']
        # sourozenec z řady Boy chce sken rovnou na čáry (--vykres); cizí akci zvenčí spustit nejde
        for then, done in (('vector', ['sken.png', 'vector']), ('delete', ['sken.png'])):
            got.clear()
            proc = subprocess.Popen([sys.executable, '-c', code, 'sken.png', then], env=env)
            assert wait(qapp, lambda: proc.poll() is not None, 20) and proc.returncode == 0
            pump(qapp, 0.2)
            assert got == done
        assert not instance.send_to_running(name + 'x', 'nic', timeout_ms=100)
    finally:
        if srv is not None:
            srv.close()
        w.deleteLater()
        pump(qapp, 0.1)


def test_assoc_dialog_and_ext_groups(qapp, win):
    from picsviewer.core import assoc
    from picsviewer.ui.dlg_tools import AssocDialog, _ext_groups
    g = _ext_groups()
    assert '.jpg' in g['Fotografie a běžné obrázky'] and '.cr3' in g['RAW z fotoaparátů']
    assert all('.docx' not in v for v in g.values())
    dlg = AssocDialog(win)
    assert dlg.selected() and not dlg.b_reg.isEnabled()      # mimo sestavené exe se do registru nezapisuje
    dlg.close()
    assert assoc.exe_path() == ''
