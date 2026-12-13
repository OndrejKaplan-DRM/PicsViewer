"""1.4 digitalizace starých fotek: nalezení na skenu, narovnání, šetrná úprava, uložení bez změny originálu."""
import os

import numpy as np
from PIL import Image, ImageDraw

from conftest import pump
from picsviewer.core import oldphoto as O

SPEC = [(600, 800, 900, 650, 4.0), (1800, 850, 700, 950, -6.5), (1250, 2300, 1500, 1000, 1.5)]


def make_scan(bg=(246, 246, 243)):
    scan = Image.new('RGB', (2550, 3500), bg)
    rng = np.random.default_rng(1)
    for cx, cy, w, h, a in SPEC:
        ph = Image.fromarray((rng.random((h, w, 3)) * 60 + np.array([150, 120, 80])).astype(np.uint8))
        ImageDraw.Draw(ph).ellipse((w * .3, h * .2, w * .7, h * .8), fill=(70, 50, 30))
        ph = ph.convert('RGBA').rotate(-a, expand=True, resample=Image.BICUBIC)
        scan.paste(ph, (int(cx - ph.width / 2), int(cy - ph.height / 2)), ph)
    return scan


def test_find_three_photos_with_angles():
    for bg in ((246, 246, 243), (12, 12, 14)):          # bílé i černé víko skeneru
        boxes = O.find(make_scan(bg))
        assert len(boxes) == 3
        for b, (cx, cy, w, h, a) in zip(boxes, SPEC):    # pořadí po řádcích, zleva doprava
            assert abs(b.angle - a) < 0.6 and abs(b.cx - cx) < 15 and abs(b.w - w) < 25 and abs(b.h - h) < 25


def test_extract_upright_and_restore_conservative():
    scan = make_scan()
    b = O.find(scan)[1]
    c = O.extract(scan, b)
    assert abs(c.width - 700) < 40 and abs(c.height - 950) < 40
    a = np.asarray(c).astype(float)
    edge = np.concatenate([a[:3].reshape(-1, 3), a[-3:].reshape(-1, 3)])
    assert edge.mean() < 230                              # ořez nenechal bílé pozadí skenu
    faded = Image.fromarray((np.asarray(c) * 0.4 + 140).astype(np.uint8))   # vybledlá fotka
    r = np.asarray(O.restore(faded, 'jemne')).astype(float)
    f = np.asarray(faded).astype(float)
    assert r.std() > f.std() * 1.15                       # kontrast se vrátil
    assert np.abs(r.mean() - f.mean()) < 40               # ale nic přehnaného
    assert np.array_equal(np.asarray(O.restore(faded, 'nic')), np.asarray(faded))


def test_save_names_and_formats(tmp_path):
    p = str(tmp_path / 'Sken 1975.tif')
    assert os.path.basename(O.out_name(p, 3, 'jpeg')) == 'Sken 1975_foto03.jpg'
    im = Image.new('RGB', (40, 30), (120, 90, 60))
    src = Image.new('RGB', (1, 1))
    src.info['dpi'] = (600, 600)
    O.save(im, str(tmp_path / 'a.jpg'), 'jpeg', src)
    with Image.open(tmp_path / 'a.jpg') as j:
        assert round(j.info['dpi'][0]) == 600
    O.save(im, str(tmp_path / 'a.png'), 'png')
    assert Image.open(tmp_path / 'a.png').getpixel((5, 5)) == (120, 90, 60)


def test_ui_dialog_saves_photos_and_undo(qapp, tmp_path):
    from picsviewer.core import activity
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    d = tmp_path / 'skeny'
    d.mkdir()
    sp = d / 'album_01.jpg'
    make_scan().save(sp, quality=92)
    orig = sp.read_bytes()
    paths = Paths(str(tmp_path / 'home'))
    activity.install(activity.Activity(paths.denik, paths.archive))
    w = MainWindow(paths, Settings(paths.ini), start=str(d))
    w.resize(1200, 800)
    w.show()
    pump(qapp, 0.4)
    try:
        w.open_path(str(sp))
        pump(qapp, 0.8)
        dlg = w.act_old_photos(run=False)
        assert dlg.list.count() == 3
        dlg.grab().save(str(tmp_path / 'shot_oldphoto.png'))
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information = staticmethod(lambda *a, **k: None)
        dlg.save()
        outs = sorted(f for f in os.listdir(d) if '_foto' in f)
        assert outs == ['album_01_foto01.png', 'album_01_foto02.png', 'album_01_foto03.png']
        assert sp.read_bytes() == orig                    # originál skenu beze změny
        dlg.close()
        w.do('undo')
        assert not any('_foto' in f for f in os.listdir(d))
    finally:
        w.close()
        pump(qapp, 0.1)
        activity.install(None)
