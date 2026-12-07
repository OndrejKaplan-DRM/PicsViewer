"""Okno bez displeje (offscreen): procházení, režimy, klávesy, prohlížeč, úpravy, dialogy, tisk, výkon."""
import os
import time

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from conftest import pump


@pytest.fixture()
def win(qapp, samples_dir, tmp_path):
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    paths = Paths(str(tmp_path / 'home'))
    w = MainWindow(paths, Settings(paths.ini), start=samples_dir)
    w.resize(1200, 800)
    w.show()
    pump(qapp, 0.4)
    yield w
    w.viewer.undo.clear()
    w.close()
    pump(qapp, 0.1)


def key(widget, k, mods=Qt.KeyboardModifier.NoModifier, text=''):
    QApplication.sendEvent(widget, QKeyEvent(QKeyEvent.Type.KeyPress, k, mods, text))
    QApplication.sendEvent(widget, QKeyEvent(QKeyEvent.Type.KeyRelease, k, mods, text))


def wait_thumbs(qapp, w, sec=15):
    t = time.time()
    while time.time() - t < sec:
        pump(qapp, 0.1)
        if w.loader.pending() == 0 and len(w.browser.model.thumbs) >= len(w.browser.model.entries) - 4:
            return True
    return False


def test_browse_thumbs_modes_sort(qapp, win):
    assert wait_thumbs(qapp, win)
    m = win.browser.model
    assert m.entries[0].kind == 'parent'
    for mode in ('details', 'list', 'thumbs'):
        win.set_view_mode(mode)
        pump(qapp, 0.05)
        assert win.browser.mode == mode
    win.sort_by('size', True)
    files = [e for e in m.entries if e.kind == 'file']
    assert files[0].size >= files[-1].size
    win.sort_by('name', False)
    win.filter_edit.setText('*.png')
    pump(qapp, 0.5)
    assert all(e.name.endswith('.png') for e in m.entries if e.kind == 'file')
    win.filter_edit.setText('')
    pump(qapp, 0.5)
    n = len(m.entries)
    win.do('thumb_bigger')
    assert win.browser.model.thumb_px > 140
    assert len(m.entries) == n


def test_enter_archive_and_back(qapp, win, samples_dir):
    z = os.path.join(samples_dir, 'fotky.zip')
    win.navigate(z)
    assert win.cwd == z and any(e.name == 'den1' for e in win.browser.model.entries)
    win.go_up()
    assert os.path.normcase(win.cwd) == os.path.normcase(samples_dir)
    assert win.browser.current_entry().vpath == z   # po návratu je vybraný archiv, odkud jsme přišli (TC)
    win.go_back()
    assert win.cwd == z
    win.go_forward()


def test_viewer_navigation_keys(qapp, win):
    files = [e for e in win.browser.model.entries if e.kind in ('file', 'archive')]
    win.activate(files[0])
    pump(qapp, 0.6)
    v = win.viewer.view
    assert win.mode == 'viewer' and v.img is not None
    key(v, Qt.Key.Key_Right)
    pump(qapp, 0.2)
    assert win.viewer.index == 1
    key(v, Qt.Key.Key_End)
    assert win.viewer.index == len(files) - 1
    key(v, Qt.Key.Key_Home)
    key(v, Qt.Key.Key_PageDown)
    assert win.viewer.index == min(50, len(files) - 1)
    key(v, Qt.Key.Key_PageUp)
    assert win.viewer.index == 0
    pump(qapp, 0.5)
    z0 = v.zoom
    key(v, Qt.Key.Key_Space, text=' ')
    assert v.zoom != z0 or v.fit_zoom('fit') == 1.0
    key(v, Qt.Key.Key_Plus, text='+')
    assert v.zoom > 0
    key(v, Qt.Key.Key_Escape)
    pump(qapp, 0.1)
    assert win.mode == 'browser'


def test_multipage_pdf_and_animation(qapp, win, samples_dir):
    e = next(x for x in win.browser.model.entries if x.name == 'dokument.pdf')
    win.activate(e)
    pump(qapp, 0.8)
    assert win.viewer.result.doc.pages == 2
    win.do('page_next')
    pump(qapp, 0.6)
    assert win.viewer.page == 1
    g = next(x for x in win.browser.model.entries if x.name == 'anim.gif')
    win.viewer.show_entry(g)
    pump(qapp, 1.0)
    assert win.viewer.anim_doc is not None and win.viewer.anim_frame > 0
    win.do('anim_pause')
    win.back_to_list()


def test_edit_crop_resize_depth_save(qapp, win, samples_dir, tmp_path):
    import shutil
    from PIL import Image
    p = str(tmp_path / 'edit.png')
    shutil.copy(os.path.join(samples_dir, 'alfa.png'), p)
    win.open_path(p)
    pump(qapp, 0.8)
    v = win.viewer
    assert v.can_edit()
    v.view.sel = QRect(10, 10, 100, 50)
    win.do('crop')
    assert v.cur.size == (100, 50)
    v.apply(lambda im: __import__('picsviewer.core.ops', fromlist=['x']).resize(im, 50, 25), 'x')
    v.apply(lambda im: __import__('picsviewer.core.ops', fromlist=['x']).color_depth(im, '8'), 'y')
    assert v.cur.mode == 'P'
    assert v.save() == p
    pump(qapp, 0.5)
    back = Image.open(p)
    assert back.size == (50, 25) and back.mode == 'P'
    assert not v.modified


def test_lossless_rotate_in_viewer(qapp, win, samples_dir, tmp_path):
    import shutil
    p = str(tmp_path / 'r.jpg')
    shutil.copy(os.path.join(samples_dir, 'foto_exif.jpg'), p)
    raw = open(p, 'rb').read()
    win.open_path(p)
    pump(qapp, 0.8)
    win.do('rotate_right')
    assert win.viewer.lossless_jpeg_possible()
    win.do('save')
    pump(qapp, 0.5)
    after = open(p, 'rb').read()
    assert len(after) == len(raw) and sum(a != b for a, b in zip(raw, after)) == 1


def test_dialogs_construct(qapp, win, samples_dir):
    from picsviewer.ui import dialogs
    from picsviewer.ui.dlg_image import DepthDialog, EnhanceDialog, ResizeDialog
    from picsviewer.ui.dlg_save import BatchDialog, SaveAsDialog
    from picsviewer.ui.dlg_settings import SettingsDialog
    from picsviewer.ui.infowin import InfoDialog
    from picsviewer import samples
    from picsviewer.core import vfs
    im = samples.base_image()
    e = vfs.entry_for(os.path.join(samples_dir, 'foto_exif.jpg'))
    d = SaveAsDialog(win, im, e, samples_dir, win.s)
    for i in range(d.fmt.count()):
        d.fmt.setCurrentIndex(i)
    d.fmt.setCurrentIndex(d.fmt.findData('JPEG'))
    d._start_estimate()
    pump(qapp, 1.0)
    assert 'KB' in d.estimate.text() or 'B' in d.estimate.text()
    d.close()
    r = ResizeDialog(win, im)
    r.preset.setCurrentIndex(r.preset.findData('L1920'))
    assert r.values()[:2] == (1920, 1200)
    r.close()
    DepthDialog(win, im).close()
    ed = EnhanceDialog(win, im)
    ed.sliders['b'].setValue(30)
    pump(qapp, 0.2)
    assert ed.values()[0] == pytest.approx(1.3)
    ed.close()
    sd = SettingsDialog(win, win.s, win.keymap)
    sd.widgets['view.jump'].setValue(33)
    sd._accept()
    assert win.s.get('view.jump') == 33
    bd = BatchDialog(win, [e], win.s)
    assert 'foto_exif' in bd.preview.text()
    bd.close()
    InfoDialog(win, e).close()
    dialogs.KeysHelp(win, win.keymap).close()
    dialogs.FormatsDialog(win).close()


def test_quicklook_and_fullscreen(qapp, win):
    files = [e for e in win.browser.model.entries if e.kind == 'file']
    win.browser.select_vpath(files[3].vpath)
    win.browser.setFocus()
    key(win.browser.view(), Qt.Key.Key_Space, text=' ')
    pump(qapp, 0.5)
    from picsviewer.ui.quicklook import QuickLook
    ql = win.findChildren(QuickLook)
    assert ql
    key(win.browser.view(), Qt.Key.Key_Space, text=' ')
    pump(qapp, 0.2)
    win.toggle_fullscreen()
    pump(qapp, 0.3)
    assert win.mode == 'viewer'
    win.toggle_fullscreen()
    pump(qapp, 0.3)
    assert win.mode == 'browser'


def test_favorites_and_settings_persist(qapp, win, samples_dir, tmp_path):
    win.s.set_favorites([('Vzorky', samples_dir)])
    win.navigate(str(tmp_path))
    win.go_favorite(1)
    assert os.path.normcase(win.cwd) == os.path.normcase(samples_dir)
    win.save_layout()
    win.s.save()
    from picsviewer.settings import Settings
    s2 = Settings(win.s.path)
    assert s2.favorites() == [('Vzorky', samples_dir)] and s2.get_raw('Layout', 'geometry')


def test_print_to_pdf(tmp_path):
    from picsviewer import samples
    from picsviewer.ui.printing import print_to_pdf
    p = str(tmp_path / 'p.pdf')
    o = {'mode': 'actual', 'scale': 100, 'margin': 5, 'center': False, 'caption': True, 'auto_orient': True}
    assert print_to_pdf(p, [('x', samples.base_image())], o)
    assert os.path.getsize(p) > 1000


def test_performance_folder(qapp, tmp_path):
    """200 fotek 2000×1500: miniatury všech a listování v prohlížeči s předčítáním."""
    from picsviewer import samples
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    d = tmp_path / 'foto'
    d.mkdir()
    base = samples.base_image(2000, 1500)
    for i in range(200):
        base.save(d / f'IMG_{i:04d}.jpg', quality=88)
    paths = Paths(str(tmp_path / 'h'))
    w = MainWindow(paths, Settings(paths.ini), start=str(d))
    w.resize(1200, 800)
    w.show()
    t = time.perf_counter()
    assert wait_thumbs(qapp, w, 60)
    t_thumbs = time.perf_counter() - t
    files = [e for e in w.browser.model.entries if e.kind == 'file']
    w.activate(files[0])
    pump(qapp, 1.0)
    lat = []
    for _ in range(15):
        t = time.perf_counter()
        w.do('next')
        while w.viewer.result is None or w.viewer.result.draft:
            qapp.processEvents()
        lat.append(time.perf_counter() - t)
        pump(qapp, 0.12)
    w.close()
    lat.sort()
    med = lat[len(lat) // 2]
    print(f'\nminiatury 200 ks: {t_thumbs:.2f} s, další obrázek medián {med * 1000:.0f} ms, max {lat[-1] * 1000:.0f} ms')
    assert t_thumbs < 45 and med < 0.25


def test_cycle_open_close_no_leak(qapp, samples_dir, tmp_path):
    """Standard D2: okno 6× otevřít, projít složku a zavřít – vlákna ani paměť nesmí růst."""
    import gc
    import threading
    import tracemalloc
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow

    def cycle():
        paths = Paths(str(tmp_path / 'c'))
        w = MainWindow(paths, Settings(paths.ini), start=samples_dir)
        w.show()
        wait_thumbs(qapp, w, 10)
        e = next(x for x in w.browser.model.entries if x.name == 'obyc.jpg')
        w.activate(e)
        pump(qapp, 0.3)
        w.close()
        w.deleteLater()
        from PySide6.QtCore import QEvent
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)   # processEvents mazání neprovede
        pump(qapp, 0.2)
        gc.collect()
    cycle()
    cycle()
    threads0 = threading.active_count()
    tracemalloc.start()
    mem = []
    for _ in range(5):
        cycle()
        mem.append(tracemalloc.get_traced_memory()[0])
    tracemalloc.stop()
    slope_kb = (mem[-1] - mem[0]) / (len(mem) - 1) / 1024
    print(f'\ncyklus: vlákna {threads0} -> {threading.active_count()}, halda Pythonu +{slope_kb:.1f} KB na cyklus')
    assert threading.active_count() <= threads0 + 1
    assert slope_kb < 64
