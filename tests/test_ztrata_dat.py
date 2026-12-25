"""Nic omylem nepřepsat ani nesmazat: případy, které ve verzi 1.4.0 (00c6b3b) ztratí data. Hotové = všechny projdou."""
import os
import sys
import zipfile

import pytest
from PIL import Image
from PySide6.QtWidgets import QMessageBox

from conftest import pump
from picsviewer.core import batch, filejournal, fileops, vfs

PAGES = {'vice.tif': {'compression': 'tiff_lzw'}, 'anim.gif': {'duration': 100},
         'anim.webp': {'duration': 100, 'lossless': True}, 'anim.png': {'duration': 100}}


def frames(path):
    with Image.open(path) as im:
        return getattr(im, 'n_frames', 1)


def color(path):
    with Image.open(path) as im:
        return im.convert('RGB').getpixel((0, 0))


@pytest.fixture()
def multi(tmp_path):
    d = tmp_path / 'data'
    d.mkdir()
    pg = [Image.new('RGB', (200, 100), c) for c in ('red', 'green', 'blue')]
    for name, kw in PAGES.items():
        pg[0].save(d / name, save_all=True, append_images=pg[1:], **kw)
    return d


@pytest.fixture()
def yes(monkeypatch):
    asked = []
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: (asked.append(a[2]), QMessageBox.StandardButton.Yes)[1])
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a, **k: asked.append(a[2]))
    return asked


def test_rotate_in_list_keeps_all_pages(win, qapp, multi, yes):
    win.open_path(str(multi))
    pump(qapp, 0.4)
    win.browser.list.selectAll()
    win.act_geom('rotate_right')
    pump(qapp, 0.2)
    assert {n: frames(multi / n) for n in PAGES} == dict.fromkeys(PAGES, 3)


@pytest.mark.parametrize('name', ['vice.tif', 'anim.gif'])
def test_save_over_keeps_all_pages(win, qapp, multi, yes, name):
    win.open_path(str(multi / name))
    pump(qapp, 1.0)
    if win.mode != 'viewer':
        win.enter_viewer()
        pump(qapp, 0.8)
    win.act_geom('rotate_right')
    win.act_save_over()
    pump(qapp, 0.2)
    assert frames(multi / name) == 3


def _four(folder):
    os.makedirs(folder)
    want = {}
    for i, c in enumerate(('red', 'green', 'blue', 'white')):
        p = os.path.join(folder, f'f{i}.png')
        Image.new('RGB', (40, 30), c).save(p)
        want[f'f{i}.png'] = color(p)
    return want


def _files(folder):
    return [e for e in vfs.list_dir(folder) if e.kind == 'file']


def test_batch_rename_same_name_never_eats_sources(tmp_path):
    d = str(tmp_path / 'd')
    want = _four(d)
    j = filejournal.FileJournal(tmp_path / 'j')
    rec = j.record('dávka')
    batch.run(batch.BatchJob(_files(d), writer=None, template='{datum}', overwrite='overwrite'), rec=rec)
    rec.commit()
    assert sorted(color(os.path.join(d, f)) for f in os.listdir(d)) == sorted(want.values()), 'dávka si snědla vlastní soubory'
    j.undo()
    assert {f: color(os.path.join(d, f)) for f in os.listdir(d)} == want


def test_batch_convert_outputs_do_not_overwrite_each_other(tmp_path):
    d = tmp_path / 'd'
    d.mkdir()
    Image.new('RGB', (40, 30), 'red').save(d / 'a.png')
    Image.new('RGB', (40, 30), 'blue').save(d / 'a.tif')
    out, _err = batch.run(batch.BatchJob(_files(str(d)), writer='JPEG', overwrite='overwrite'))
    assert len(set(out)) == 2


@pytest.mark.skipif(sys.platform == 'win32', reason='symlink; ve Windows totéž dělá namapovaný disk × UNC')
def test_move_onto_itself_by_other_path(tmp_path):
    d = tmp_path / 'd'
    d.mkdir()
    Image.new('RGB', (40, 30), 'red').save(d / 'x.png')
    os.symlink(d, tmp_path / 'jinudy')
    fileops.transfer(_files(str(d)), str(tmp_path / 'jinudy'), move=True, ask=lambda *_: 'overwrite')
    assert (d / 'x.png').exists()


def test_archive_cannot_write_outside_target(tmp_path):
    z = str(tmp_path / 'z.zip')
    with zipfile.ZipFile(z, 'w') as zf:
        zf.writestr('slozka/ok.txt', 'ok')
        zf.writestr('slozka/../../utek.txt', 'UTEK')
    out = tmp_path / 'f'
    cil = out / 'cil'
    cil.mkdir(parents=True)
    (out / 'utek.txt').write_text('původní', encoding='utf-8')
    fileops.transfer([e for e in vfs.list_dir(z) if e.kind == 'dir'], str(cil))
    assert (out / 'utek.txt').read_text(encoding='utf-8') == 'původní'


def test_merge_into_existing_folder_is_undoable(tmp_path):
    s, c = tmp_path / 'src' / 'fotky', tmp_path / 'dst' / 'fotky'
    s.mkdir(parents=True)
    c.mkdir(parents=True)
    (s / 'a.txt').write_text('nové', encoding='utf-8')
    (c / 'a.txt').write_text('původní', encoding='utf-8')
    j = filejournal.FileJournal(tmp_path / 'j')
    rec = j.record('kopie')
    ents = [e for e in vfs.list_dir(str(tmp_path / 'src')) if e.name == 'fotky']
    fileops.transfer(ents, str(tmp_path / 'dst'), ask=lambda *_: 'overwrite', rec=rec)
    rec.commit()
    j.undo()
    assert (c / 'a.txt').read_text(encoding='utf-8') == 'původní'
