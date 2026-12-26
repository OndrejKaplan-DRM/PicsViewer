"""Okno bez displeje (offscreen): procházení, režimy, klávesy, prohlížeč, úpravy, dialogy, tisk, výkon."""
import os
import time

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from conftest import pump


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
    orig = open(p, 'rb').read()
    v2 = str(tmp_path / 'edit_v02.0.png')
    assert v.save() == v2                 # výchozí: nová verze vedle originálu, originál beze změny
    pump(qapp, 0.5)
    back = Image.open(v2)
    assert back.size == (50, 25) and back.mode == 'P'
    assert open(p, 'rb').read() == orig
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
    after = open(str(tmp_path / 'r_v02.0.jpg'), 'rb').read()
    assert len(after) == len(raw) and sum(a != b for a, b in zip(raw, after)) == 1
    assert open(p, 'rb').read() == raw


def test_ulozit_jako_rekne_kdy_komprese_neplati(qapp, win, samples_dir):
    from picsviewer import samples
    from picsviewer.ui.dlg_save import SaveAsDialog
    d = SaveAsDialog(win, samples.base_image(), None, samples_dir, win.s)
    d.fmt.setCurrentIndex(d.fmt.findData('TIFF'))
    for compression, said in (('tiff_lzw', False), ('group4', True), ('jpeg', False)):
        d.opts.widgets['compression'][1].setCurrentText(compression)
        d._start_estimate()
        end = time.monotonic() + 10
        while 'počítám' in d.estimate.text() and time.monotonic() < end:
            pump(qapp, 0.05)
        assert 'Odhad velikosti: <b>' in d.estimate.text() and ('LZW' in d.estimate.text()) == said, d.estimate.text()
    d.close()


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
    end = time.monotonic() + 5          # na vytíženém stroji ještě dobíhá poslední miniatura; únik by tu zůstal
    while threading.active_count() > threads0 + 1 and time.monotonic() < end:
        pump(qapp, 0.05)
    print(f'\ncyklus: vlákna {threads0} -> {threading.active_count()}, halda Pythonu +{slope_kb:.1f} KB na cyklus')
    assert threading.active_count() <= threads0 + 1
    assert slope_kb < 64


def test_undo_redo_history_in_viewer(qapp, win, samples_dir, tmp_path):
    import shutil
    p = str(tmp_path / 'h.png')
    shutil.copy(os.path.join(samples_dir, 'alfa.png'), p)
    win.open_path(p)
    pump(qapp, 0.8)
    v = win.viewer
    orig = v.cur
    win.do('grayscale')
    win.do('rotate_right')
    assert v.history_labels() == ['Původní obrázek', 'Stupně šedi', 'Otočeno doprava']
    assert win.qa['undo'].isEnabled() and 'Otočeno doprava' in win.qa['undo'].text()
    win.do('undo')
    assert v.hpos == 1 and v.cur.size == orig.size
    assert 'Otočeno doprava' in win.qa['redo'].text()
    win.do('redo')
    assert v.hpos == 2 and v.cur.size == (orig.height, orig.width)
    v.goto_state(0)
    assert v.cur is orig and not v.modified
    win.do('redo')
    win.do('revert')
    assert v.hpos == 0
    assert win.histpanel.img.count() == 3
    m = __import__('PySide6.QtWidgets', fromlist=['QMenu']).QMenu()
    win._fill_undo_menu(m, False)
    assert any('Stupně šedi' in a.text() for a in m.actions())


def test_undo_after_save_restores_file(qapp, win, samples_dir, tmp_path):
    import shutil
    p = str(tmp_path / 'u.png')
    shutil.copy(os.path.join(samples_dir, 'alfa.png'), p)
    before = open(p, 'rb').read()
    win.s.set('files.save_mode', 'overwrite')
    win.open_path(p)
    pump(qapp, 0.8)
    win.do('negative')
    win.do('save')
    pump(qapp, 0.6)
    assert open(p, 'rb').read() != before and not win.viewer.modified
    assert 'Uložení' in win.qa['undo'].text()
    win.do('undo')            # v paměti nic není → vrátí uložení souboru
    pump(qapp, 0.6)
    assert open(p, 'rb').read() == before
    win.do('redo')
    pump(qapp, 0.6)
    assert open(p, 'rb').read() != before


def test_browser_rotate_rename_delete_undo(qapp, win, samples_dir, tmp_path):
    import shutil
    d = tmp_path / 'slozka'
    d.mkdir()
    jpg = str(d / 'f.jpg')
    shutil.copy(os.path.join(samples_dir, 'foto_exif.jpg'), jpg)
    raw = open(jpg, 'rb').read()
    win.s.set('files.confirm_delete', False)
    win.navigate(str(d))
    pump(qapp, 0.3)
    assert win.browser.select_vpath(jpg)
    win.do('rotate_right')
    assert open(jpg, 'rb').read() != raw
    win.do('undo')
    assert open(jpg, 'rb').read() == raw
    from picsviewer.core import fileops, vfs
    with win.rec('Přejmenování') as rec:
        dst = fileops.rename(vfs.entry_for(jpg), 'g.jpg', rec)
    win.refresh(quiet=True)
    win.do('undo')
    assert os.path.exists(jpg) and not os.path.exists(dst)
    assert win.browser.current_entry().name == 'f.jpg'
    home_dir = os.path.join(os.path.expanduser('~'), f'.pv_ui_trash_{os.getpid()}')
    os.makedirs(home_dir, exist_ok=True)
    try:
        t = os.path.join(home_dir, 'k.jpg')
        shutil.copy(jpg, t)
        win.navigate(home_dir)
        pump(qapp, 0.3)
        assert win.browser.select_vpath(t)
        win.do('delete')
        if os.path.exists(t):
            pytest.skip('Koš není k dispozici')
        assert 'Smazání' in win.qa['undo'].text()
        win.do('undo')
        assert os.path.exists(t)
    finally:
        shutil.rmtree(home_dir, ignore_errors=True)


@pytest.mark.parametrize('way', ['go_up', 'go_back', 'strom', 'cela_obrazovka', 'prazdna_vedlejsi'])
def test_jina_slozka_z_prohlizece_vede_do_seznamu(win, qapp, tmp_path, way):
    """Obrázek ze složky, která už otevřená není, nesmí zůstat viset na obrazovce."""
    for name in ('A', 'B'):
        (tmp_path / 's' / name).mkdir(parents=True)
    from PIL import Image
    Image.new('RGB', (40, 30), 'red').save(tmp_path / 's' / 'A' / 'a.png')
    win.navigate(str(tmp_path / 's' / 'B'))
    win.open_path(str(tmp_path / 's' / 'A' / 'a.png'))
    pump(qapp, 0.2)
    assert win.mode == 'viewer' and win.viewer.current_entry().name == 'a.png'
    if way == 'cela_obrazovka':
        win.toggle_fullscreen()
        win.do('go_up')
    elif way == 'strom':
        win.tree.path_activated.emit(str(tmp_path / 's' / 'B'))
    else:
        win.do({'prazdna_vedlejsi': 'next_folder'}.get(way, way))
    pump(qapp, 0.1)
    assert win.mode == 'browser' and not win.isFullScreen()
    assert os.path.basename(win.cwd) == {'go_up': 's', 'cela_obrazovka': 's'}.get(way, 'B')


def test_vyber_souboru_prezije_nove_nacteni_slozky(win, qapp, tmp_path):
    """Do složky přibyl cizí soubor (stahování, OneDrive): hlídání ji načte znovu a výběr tří fotek nesmí spadnout na jednu,
    jinak F6 přesune jen poslední z nich."""
    from PIL import Image
    from picsviewer.core import safeio
    for n in 'abcde':
        Image.new('RGB', (40, 30), 'green').save(tmp_path / f'{n}.jpg')
    win.navigate(str(tmp_path))
    pick = [str(tmp_path / f'{n}.jpg') for n in 'acd']
    win.browser.select_vpath(pick[2])
    win.browser.reselect(pick)
    assert [e.name for e in win.targets()] == ['a.jpg', 'c.jpg', 'd.jpg']
    Image.new('RGB', (40, 30), 'red').save(tmp_path / 'aa.jpg')
    safeio.patiently(os.remove, str(tmp_path / 'c.jpg'))      # ve Windows ho ještě může číst miniatura
    win.refresh(quiet=True)
    assert [e.name for e in win.targets()] == ['a.jpg', 'd.jpg'] and win.browser.current_entry().name == 'd.jpg'
    win.browser.select_vpath(pick[0])
    win.refresh(quiet=True)
    assert [e.name for e in win.targets()] == ['a.jpg']


@pytest.mark.parametrize('start', ('browser', 'viewer'))
def test_esc_ukonci_prezentaci_a_vrati_se_kde_zacala(win, qapp, samples_dir, start):
    """Prezentace ze seznamu končí v seznamu, z obrázku u obrázku; po Esc nesmí v okně běžet dál."""
    win.navigate(str(samples_dir))
    entry = next(e for e in win.browser.model.entries if e.kind == 'file' and e.fmt and e.fmt.cat == 'image')
    win.browser.select_vpath(entry.vpath)
    if start == 'viewer':
        win.enter_viewer()
    win.do('slideshow')
    assert win.isFullScreen() and win.viewer.slide_timer.isActive()
    win.do('back_to_list')
    assert not win.isFullScreen() and not win.viewer.slide_timer.isActive()
    assert win.mode == start
