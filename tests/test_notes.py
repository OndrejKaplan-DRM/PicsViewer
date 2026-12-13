"""1.4 chytrá poznámka: vazba podle jména, obsahu a obrazu, přenos se souborem, deník Zpět, okno."""
import os
import shutil

import pytest
from PIL import Image

from conftest import pump
from picsviewer.core import activity, fileops, notes, vfs


def _img(p, seed=1, size=(64, 48)):
    im = Image.new('RGB', size)
    for x in range(size[0]):
        for y in range(size[1]):
            im.putpixel((x, y), ((x * 4 * seed) % 256, (y * 5) % 256, ((x + y) * 3) % 256))
    im.save(p, quality=95)
    return str(p)


def test_note_roundtrip_and_format(tmp_path):
    a = _img(tmp_path / 'IMG_001.jpg')
    n = notes.save([a], 'Babička Anna\nPraha, léto 1962')
    assert os.path.dirname(n.path) == os.path.join(str(tmp_path), '_PicsViewer', 'PracovniPoznamky')
    raw = open(n.path, encoding='utf-8').read()
    assert raw.startswith('PicsViewer poznámka 1') and 'soubor: IMG_001.jpg | sha256=' in raw   # čitelné v Poznámkovém bloku
    assert open(n.path, 'rb').read().count(b'\r\n') >= 5                                      # řádky Windows
    [m] = notes.find(a)
    assert m.text.strip() == 'Babička Anna\nPraha, léto 1962' and m.id == n.id
    assert m.files[0]['dhash'] and m.files[0]['velikost'] == os.path.getsize(a)


def test_rename_outside_program_found_by_content(tmp_path):
    a = _img(tmp_path / 'IMG_001.jpg')
    notes.save([a], 'Svatba 1975')
    b = str(tmp_path / 'svatba_1975.jpg')
    os.rename(a, b)                                    # přejmenováno v Průzkumníku
    [m] = notes.find(b)
    assert m.names() == ['svatba_1975.jpg']            # vazba přepsána na nové jméno
    assert notes.find(b)[0].names() == ['svatba_1975.jpg']


def test_resaved_image_found_by_dhash(tmp_path):
    a = _img(tmp_path / 'sken.jpg')
    notes.save([a], 'Děda u traktoru')
    Image.open(a).save(tmp_path / 'sken_upraveny.jpg', quality=70)   # jiný obsah bajtů, stejný obraz
    os.remove(a)
    [m] = notes.find(str(tmp_path / 'sken_upraveny.jpg'))
    assert m.text.strip() == 'Děda u traktoru'
    other = _img(tmp_path / 'jina.jpg', seed=7)
    assert notes.find(other) == []                     # jiný obraz se nespáruje


def test_carry_on_rename_copy_move_and_multi(tmp_path):
    d1, d2 = tmp_path / 'a', tmp_path / 'b'
    d1.mkdir()
    d2.mkdir()
    p1, p2 = _img(d1 / 'x.jpg'), _img(d1 / 'y.jpg', seed=3)
    notes.save([p1, p2], 'Dvě fotky z výletu')
    e = vfs.entry_for(p1)
    q1 = fileops.rename(e, 'xx.jpg')
    assert sorted(notes.find(q1)[0].names()) == ['xx.jpg', 'y.jpg']
    dst = str(d2 / 'y.jpg')
    shutil.move(p2, dst)
    notes.carry(p2, dst, True)
    assert notes.find(dst)[0].names() == ['y.jpg'] and notes.find(dst)[0].text.startswith('Dvě fotky')
    assert notes.find(q1)[0].names() == ['xx.jpg']     # ve zdroji zůstala jen vazba na zbylý soubor


def test_note_undo_via_journal(tmp_path):
    from picsviewer.core.filejournal import FileJournal
    a = _img(tmp_path / 'f.jpg')
    j = FileJournal(str(tmp_path / 'BackUp'))
    with j.record('Poznámka') as rec:
        n = notes.save([a], 'první')
    with j.record('Poznámka') as rec:
        notes.save([a], 'druhá', n, rec)
    j.undo()
    assert notes.find(a)[0].text.strip() == 'první'


class _Dlg:
    def __init__(self, parent, names, note, text='Teta Zdena', removed=False):
        self.names, self.note, self._t, self.removed = names, note, text, removed

    def exec(self):
        from PySide6.QtWidgets import QDialog
        return QDialog.DialogCode.Accepted

    def text(self):
        return self._t


@pytest.fixture()
def win(qapp, samples_dir, tmp_path):
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    paths = Paths(str(tmp_path / 'home'))
    activity.install(activity.Activity(paths.denik, paths.archive))
    w = MainWindow(paths, Settings(paths.ini), start=samples_dir)
    w.resize(1200, 800)
    w.show()
    pump(qapp, 0.4)
    yield w
    w.close()
    pump(qapp, 0.1)
    activity.install(None)


def test_ui_note_dialog_status_and_undo(qapp, win, tmp_path):
    d = tmp_path / 'fotky'
    d.mkdir()
    p = _img(d / 'Foto.jpg', size=(320, 240))
    win.open_path(p)
    pump(qapp, 0.8)
    win.act_note(dialog=_Dlg)
    [n] = notes.find(p)
    assert n.text.strip() == 'Teta Zdena'
    win._viewer_tags_status()
    assert '✎ Teta Zdena' in win.status.labels['sel'].text()
    win.do('undo')
    assert notes.find(p) == []
    evs = [e['kind'] for e in activity.get().read(1)]
    assert 'poznamka' in evs
