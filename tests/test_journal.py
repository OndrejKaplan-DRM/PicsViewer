"""Deník změn souborů a Koš: každá změna jde vrátit i znovu provést, konflikt se pozná, deník přežije restart."""
import os
import shutil
import struct
import time

import pytest

from picsviewer.core import trash
from picsviewer.core.filejournal import ConflictError, FileJournal


@pytest.fixture()
def jr(tmp_path):
    return FileJournal(str(tmp_path / 'undo'))


def write(p, text):
    with open(p, 'w', encoding='utf-8') as fh:
        fh.write(text)


def read(p):
    with open(p, encoding='utf-8') as fh:
        return fh.read()


def test_overwrite_undo_redo(jr, tmp_path):
    p = str(tmp_path / 'a.txt')
    write(p, 'původní')
    with jr.record('Uložení') as r:
        r.will_write(p)
        write(p, 'nové')
    jr.undo()
    assert read(p) == 'původní'
    jr.redo()
    assert read(p) == 'nové'
    jr.undo()
    assert read(p) == 'původní'


def test_create_move_and_move_over_existing(jr, tmp_path):
    c = str(tmp_path / 'kopie.txt')
    with jr.record('Kopie') as r:
        r.will_write(c)
        write(c, 'x')
    jr.undo()
    assert not os.path.exists(c)
    jr.redo()
    assert read(c) == 'x'
    src, sub = str(tmp_path / 's.txt'), tmp_path / 'sub'
    sub.mkdir()
    dst = str(sub / 's.txt')
    write(src, 'SRC')
    write(dst, 'OLD')
    with jr.record('Přesun') as r:
        r.will_write(dst)
        os.remove(dst)
        shutil.move(src, dst)
        r.moved(src, dst)
    jr.undo()
    assert read(src) == 'SRC' and read(dst) == 'OLD'
    jr.redo()
    assert not os.path.exists(src) and read(dst) == 'SRC'


def test_new_action_drops_undone_and_describe(jr, tmp_path):
    a, b = str(tmp_path / 'a.txt'), str(tmp_path / 'b.txt')
    write(a, '1')
    os.rename(a, b)
    with jr.record('Přejmenování') as r:
        r.moved(a, b)
    assert 'a.txt → b.txt' in jr.describe(jr.entries[-1])
    jr.undo()
    assert os.path.exists(a)
    with jr.record('Nová složka') as r:
        os.mkdir(tmp_path / 'n')
        r.created(str(tmp_path / 'n'))
    assert len(jr.entries) == 1 and jr.first_undone() is None
    jr.undo()
    assert not os.path.exists(tmp_path / 'n')


def test_conflict_detected_and_force_keeps_both(jr, tmp_path):
    p = str(tmp_path / 'r.txt')
    write(p, 'v1')
    with jr.record('Otočení') as r:
        r.will_write(p)
        write(p, 'v2')
    time.sleep(0.02)
    write(p, 'cizí změna, delší')
    with pytest.raises(ConflictError):
        jr.undo()
    jr.undo(force=True)
    assert read(p) == 'v1'
    jr.redo(force=True)
    assert read(p) == 'cizí změna, delší'     # odložená verze se vrátila, nic se neztratilo


def test_persistence_and_clear(tmp_path):
    folder = str(tmp_path / 'undo')
    j = FileJournal(folder)
    p = str(tmp_path / 'a.txt')
    write(p, '1')
    with j.record('Uložení') as r:
        r.will_write(p)
        write(p, '2')
    j2 = FileJournal(folder)
    assert len(j2.entries) == 1
    j2.undo()
    assert read(p) == '1'
    j2.clear()
    assert j2.entries == [] and os.listdir(folder) == ['journal.json']


def test_prune_by_size(tmp_path):
    j = FileJournal(str(tmp_path / 'undo'), max_mb=1)
    for i in range(4):
        p = str(tmp_path / f'big{i}.bin')
        with open(p, 'wb') as fh:
            fh.write(b'x' * 400_000)
        with j.record('Uložení') as r:
            r.will_write(p)
    assert 1 <= len(j.entries) <= 3


def test_trash_restore_roundtrip(jr, tmp_path):
    home = os.path.expanduser('~')
    d = os.path.join(home, f'.pv_trash_test_{os.getpid()}')
    os.makedirs(d, exist_ok=True)
    try:
        z = os.path.join(d, 'smazat.txt')
        write(z, 'do koše')
        try:
            trash.send(z)
        except Exception as ex:   # noqa: BLE001 – prostředí bez Koše
            pytest.skip(f'Koš není k dispozici: {ex}')
        with jr.record('Smazání do Koše') as r:
            r.trashed(z)
        jr.undo()
        assert read(z) == 'do koše'
        jr.redo()
        assert not os.path.exists(z)
        jr.undo()
        assert os.path.exists(z)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_windows_recycle_info_parsing():
    path = 'C:\\Fotky\\léto.jpg'
    ft = int((1_765_000_000 + 11644473600) * 1e7)
    enc = (path + '\0').encode('utf-16-le')
    v2 = struct.pack('<QQQI', 2, 1234, ft, len(path) + 1) + enc
    assert trash.parse_info_windows(v2) == (path, pytest.approx(1_765_000_000, abs=1))
    v1 = struct.pack('<QQQ', 1, 1234, ft) + enc.ljust(520, b'\0')
    assert trash.parse_info_windows(v1)[0] == path
