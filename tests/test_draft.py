"""Rozdělané úpravy obrázku: po pádu programu je příští start nabídne, uložené a vrácené po sobě nic nenechají."""
import os
import time

import pytest
from conftest import pump
from PIL import Image

from picsviewer.core import draft, versions
from picsviewer.core.draft import Store
from picsviewer.paths import Paths
from picsviewer.settings import Settings
from picsviewer.ui.mainwin import MainWindow


def _obrazek(mode, size=(37, 23)):
    im = Image.linear_gradient('L').resize(size)
    return im.convert('F') if mode == 'F' else im.convert('I').convert('I;16') if mode == 'I;16' else im.convert('RGB').convert(mode)


@pytest.mark.parametrize('mode', ['1', 'L', 'LA', 'P', 'RGB', 'RGBA', 'I;16', 'CMYK', 'LAB', 'F'])
def test_zaloha_drzi_presny_obraz(tmp_path, qapp, mode):
    s, im = Store(tmp_path / 'z'), _obrazek(mode)
    s.write(im, str(tmp_path / 'a.png'), 0, ['Krok'])
    back = s.mine.load()
    assert back.mode == mode and back.size == im.size and back.convert('RGB' if mode == 'P' else mode).tobytes() == \
        im.convert('RGB' if mode == 'P' else mode).tobytes()
    s.close()


def test_cizi_okno_se_nenabizi_a_spadle_ano(tmp_path, qapp):
    a, b = Store(tmp_path / 'z'), Store(tmp_path / 'z')
    a.write(_obrazek('RGB'), str(tmp_path / 'Foto.jpg'), 0, ['Otočit doprava'], ['rot90'], False)
    assert b.left() == []                                        # druhé okno běží
    a._lock.unlock()                                             # jako by program spadl
    d = b.left()[0]
    assert d.about['jmeno'] == 'Foto.jpg' and d.about['kroky'] == ['Otočit doprava'] and d.about['geom'] == ['rot90']
    a.write(_obrazek('CMYK'), str(tmp_path / 'Foto.jpg'), 0, ['x'])      # jiný režim barev: starý obrázek nezůstane
    assert sorted(p.suffix for p in (tmp_path / 'z').iterdir()) == ['.json', '.tif']
    kept = b.aside(b.left()[0])
    assert os.path.basename(kept).startswith('Foto_') and b.left() == [] and os.listdir(tmp_path / 'z') == ['zahozene']


def test_zahozene_maji_strop(tmp_path, qapp, monkeypatch):
    monkeypatch.setattr(draft, 'KEEP_MB', 0)
    s = Store(tmp_path / 'z')
    for k in range(3):
        s.write(_obrazek('RGB'), str(tmp_path / f'{k}.png'), 0, ['x'])
        assert s.aside()
        time.sleep(.02)
    assert [n[0] for n in os.listdir(tmp_path / 'z' / 'zahozene')] == ['2']      # poslední zůstane vždy
    s.close()


# ---------- celé okno ----------
@pytest.fixture()
def okno(qapp, tmp_path):
    d = tmp_path / 'fotky'
    d.mkdir()
    Image.radial_gradient('L').resize((320, 200)).convert('RGB').save(d / 'Foto.png')
    Image.linear_gradient('L').resize((320, 200)).convert('RGB').save(d / 'Jina.png')
    made = []

    def open_(start='Foto.png', wait=4000):
        paths = Paths(str(tmp_path / 'home'))
        s = Settings(paths.ini)
        w = MainWindow(paths, s, start=str(d / start))
        w.drafts.timer.setInterval(wait)
        w.show()
        made.append(w)
        t = time.time()
        while w.viewer.result is None or w.viewer.result.draft:
            pump(qapp, .02)
            assert time.time() - t < 10
        return w
    open_.folder, open_.backup = d, tmp_path / 'home' / 'BackUp' / 'rozdelane'
    yield open_
    for w in made:
        w.viewer.discard_edits()
        w.close()
    pump(qapp, .05)


def _spadni(qapp, w):
    """Záloha je na disku a program zmizí bez rozloučení."""
    w.drafts.save()
    w.drafts.wait()
    w.drafts.store._lock.unlock()
    w.viewer.history_changed.disconnect(w.drafts._changed)


def test_po_padu_se_upravy_obnovi_a_jdou_ulozit(qapp, okno, monkeypatch):
    w = okno()
    w.do('rotate_right')
    w.viewer.apply(lambda im: im.point(lambda v: 255 - v), 'Negativ')
    want = w.viewer.cur.tobytes()
    _spadni(qapp, w)
    w2 = okno('Jina.png')                                        # člověk pustí program na jiné fotce
    monkeypatch.setattr(w2.drafts, 'ask', lambda d: 'obnovit')
    w2.drafts.offer()
    t = time.time()
    while not w2.viewer.modified and time.time() - t < 10:
        pump(qapp, .02)
    v = w2.viewer
    assert v.current_entry().name == 'Foto.png' and v.cur.tobytes() == want and v.cur.size == (200, 320)
    assert 'Negativ' in v.history_labels()[1]
    w2.drafts.wait()
    assert len(list(okno.backup.glob('*.json'))) == 1            # stará záloha pryč, nová na místě
    path = v.save()
    assert versions.is_version(path) and Image.open(path).convert('RGB').tobytes() == want
    w2.drafts.wait()
    assert list(okno.backup.glob('*.json')) == [] and w2.drafts.store.left() == []


def test_zaloha_vznikne_sama_a_po_vraceni_zmizi(qapp, okno):
    w = okno(wait=60)
    w.do('rotate_right')
    t = time.time()
    while not list(okno.backup.glob('*.json')) and time.time() - t < 10:
        pump(qapp, .02)
    assert list(okno.backup.glob('*.png'))
    w.do('undo')
    t = time.time()
    while list(okno.backup.glob('*.json')) and time.time() - t < 10:
        pump(qapp, .02)
    w.drafts.wait()                                              # popis a obrázek maže vlákno po sobě
    assert not list(okno.backup.glob('*.json')) and not list(okno.backup.glob('*.png'))


def test_zahozene_upravy_zustanou_mesic(qapp, okno, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    w = okno()
    w.do('rotate_right')
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.StandardButton.Discard))
    w.close()
    kept = list((okno.backup / 'zahozene').iterdir())
    assert len(kept) == 1 and kept[0].name.startswith('Foto_') and Image.open(kept[0]).size == (200, 320)
    assert not list(okno.backup.glob('*.json')) and not list(okno.backup.glob('*.lock'))


def test_original_mezitim_zmizel(qapp, okno, monkeypatch):
    w = okno()
    w.do('rotate_right')
    _spadni(qapp, w)
    os.remove(okno.folder / 'Foto.png')
    w2 = okno('Jina.png')
    monkeypatch.setattr(w2.drafts, 'ask', lambda d: 'obnovit')
    w2.drafts.offer()
    pump(qapp, .4)
    e = w2.viewer.current_entry()
    assert e.name.startswith('Foto_') and 'zahozene' in e.real and w2.viewer.cur.size == (200, 320)


def test_zahozeni_vrati_puvodni_obraz_i_na_obrazovku(qapp, okno, monkeypatch):
    """Zahodit, vrátit se do seznamu a otevřít znovu: dřív tam zůstal upravený obraz, jako by se uložil."""
    from PySide6.QtWidgets import QMessageBox
    w = okno()
    was = w.viewer.view.img.copy()
    w.viewer.apply(lambda im: im.point(lambda v: 255 - v), 'Negativ')
    assert w.viewer.view.img != was
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.StandardButton.Discard))
    w.do('back_to_list')
    w.open_path(str(okno.folder / 'Foto.png'))
    pump(qapp, .2)
    assert w.mode == 'viewer' and not w.viewer.modified and w.viewer.view.img == was
    w.do('dropped_edits')
    assert w.mode == 'browser' and [e.name[:5] for e in w.browser.model.entries if e.kind == 'file'] == ['Foto_']


def test_zrusene_ulozit_jako_upravu_nezahodi(qapp, okno, monkeypatch):
    """Obrázek v archivu se ukládá přes okno Uložit jako. Uložit na dotaz a pak Zrušit: úprava musí zůstat."""
    import zipfile

    from PySide6.QtWidgets import QMessageBox

    from picsviewer.ui import dlg_save
    w = okno()
    with zipfile.ZipFile(okno.folder / 'arch.zip', 'w') as z:
        z.write(okno.folder / 'Foto.png', 'a.png')
        z.write(okno.folder / 'Jina.png', 'b.png')
    w.open_path(str(okno.folder / 'arch.zip'))
    w.open_path(next(e.vpath for e in w.browser.model.entries if e.name == 'a.png'))
    pump(qapp, .3)
    w.do('rotate_right')
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: QMessageBox.StandardButton.Save))
    monkeypatch.setattr(dlg_save.SaveAsDialog, 'exec', lambda self: 0)
    w.do('next')
    w.do('back_to_list')
    assert w.mode == 'viewer' and w.viewer.modified and w.viewer.current_entry().name == 'a.png'
    out = okno.folder / 'venku.png'
    monkeypatch.setattr(dlg_save.SaveAsDialog, 'exec', lambda self: 1)
    monkeypatch.setattr(dlg_save.SaveAsDialog, 'values', lambda self: (str(out), 'PNG', {}, False))
    monkeypatch.setattr(dlg_save.SaveAsDialog, 'whole', lambda self: False)
    w.do('next')
    pump(qapp, .3)
    assert Image.open(out).size == (200, 320) and w.viewer.current_entry().name == 'b.png'


def test_vypnuti_windows_ulozi_bez_dotazu(qapp, okno, monkeypatch):
    w = okno()
    w.do('rotate_right')
    w.drafts.session_end()
    assert len(list(okno.backup.glob('*.json'))) == 1 and w.viewer.modified


def test_dotaz_rekne_co_a_odkud(qapp, okno, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    w = okno()
    w.do('rotate_right')
    _spadni(qapp, w)
    os.utime(okno.folder / 'Foto.png', (1e9, 1e9))
    seen = []
    monkeypatch.setattr(QMessageBox, 'exec', lambda self: seen.append(self.text() + self.informativeText()))
    monkeypatch.setattr(QMessageBox, 'clickedButton', lambda self: next(b for b in self.buttons() if b.text() == 'Zahodit'))
    w2 = okno('Jina.png')
    w2.drafts.offer()
    assert '„Foto.png“' in seen[0] and 'Otočeno doprava' in seen[0] and 'starší podoby' in seen[0]
    assert w2.drafts.store.left() == [] and len(list((okno.backup / 'zahozene').iterdir())) == 1


def test_plny_disk_praci_nezastavi(qapp, okno, monkeypatch):
    w = okno()
    with monkeypatch.context() as m:
        m.setattr(draft.safeio, 'writing', lambda *a, **k: (_ for _ in ()).throw(OSError(28, 'plno')))
        w.do('rotate_right')
        w.drafts.save()
        w.drafts.wait()
    assert w.viewer.modified and not list(okno.backup.glob('*.json'))
    w.drafts.save()                                              # místo se uvolnilo: další pokus projde
    w.drafts.wait()
    assert len(list(okno.backup.glob('*.json'))) == 1
