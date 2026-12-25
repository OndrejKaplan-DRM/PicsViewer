"""Šedá fotka s 16 bity (sken, rentgen, astronomie) musí všude vypadat stejně jako její 8bitová podoba.

Pillow při `convert('L')` všechno nad 255 uřízne na bílou. Do verze 1.9.1 tak úprava jasu, doostření, rozostření i otočení
o libovolný úhel z 16bitového skenu udělaly bílý list a stejně ho dostal OCR-boy, okno Výkres i sourozenecké programy.
"""
import os
import struct

import numpy as np
import pytest
from PIL import Image

from picsviewer.core import dupes, imageio, kind, notes, oldphoto, ops, vfs


def _wide(mode='I;16'):
    y, x = np.mgrid[0:240, 0:360]
    a = 9000 + 90 * x + 60 * y + 6000 * np.sin(x / 17) * np.cos(y / 23)
    a[60:120, 80:200] = 52000
    a[0, 0] = 65535
    im = Image.fromarray(a.astype(np.uint16))
    return im if mode == 'I;16' else im.convert('I').convert(mode)


@pytest.fixture(scope='module')
def pair():
    im = _wide()
    return im, imageio.to_display(im, False)


EDITS = {
    'jas': lambda im: ops.enhance(im, 1.2, 1.1, 1.1), 'auto': ops.auto_adjust, 'doostrit': ops.sharpen, 'rozostrit': ops.blur,
    'sepie': ops.sepia, 'invert': ops.invert, 'uhel': lambda im: ops.rotate_any(im, 7.5), 'zmensit': lambda im: ops.resize(im, 120, 80),
    'okraj': lambda im: ops.border(im, 12), 'platno': lambda im: ops.canvas(im, 400, 300, 'center', (255, 255, 255, 255)),
    'paleta': lambda im: ops.color_depth(im, '8'), 'seda8': lambda im: ops.color_depth(im, '8g'), 'barvy24': lambda im: ops.color_depth(im, '24'),
    'stara_fotka': lambda im: oldphoto.restore(im, 'jemne'), 'vyrez': lambda im: oldphoto.extract(im, oldphoto.box(20, 20, 300, 200)),
}


def _grey(im):
    """Jas od 0 do 255 bez přepočtu podle nejsvětlejšího bodu, který dělá zobrazení."""
    return np.asarray(im).astype(float) / 257 if im.mode in ops.WIDE else np.asarray(im.convert('L')).astype(float)


@pytest.mark.parametrize('name', EDITS)
def test_uprava_16bitoveho_obrazku_dopadne_jako_u_8bitoveho(pair, name):
    wide, plain = (_grey(EDITS[name](im)) for im in pair)
    assert wide.shape == plain.shape and plain.std() > 15
    assert np.abs(wide - plain).mean() < 3, f'16 bitů má průměr {wide.mean():.0f}, 8 bitů {plain.mean():.0f}'


@pytest.mark.parametrize('mode', ['I;16', 'I;16B', 'I', 'F'])
def test_prevod_na_8_bitu_nic_neurizne(mode):
    im = ops.eight(_wide(mode))
    a = np.asarray(im).astype(int)
    assert im.mode == 'L' and a.max() == 255 and a.std() > 25 and (a == 255).mean() < .02


def test_tiff_s_opacnym_poradim_bajtu(tmp_path):
    """TIFF z Macu, z ImageJ a z některých skenerů. Do verze 1.9.1 ho program neotevřel."""
    a, tags = np.asarray(_wide()).astype('>u2'), []
    for t, kind_, v in ((256, 3, a.shape[1]), (257, 3, a.shape[0]), (258, 3, 16), (259, 3, 1), (262, 3, 1), (273, 4, 8), (277, 3, 1),
                        (278, 3, a.shape[0]), (279, 4, a.nbytes)):
        tags.append(struct.pack('>HHI', t, kind_, 1) + (struct.pack('>HH', v, 0) if kind_ == 3 else struct.pack('>I', v)))
    path = tmp_path / 'mac.tif'
    path.write_bytes(b'MM\x00*' + struct.pack('>I', 8 + a.nbytes) + a.tobytes() + struct.pack('>H', len(tags)) + b''.join(tags) + bytes(4))
    with Image.open(path) as im:
        assert im.mode == 'I;16B'
    doc = imageio.open_doc(vfs.entry_for(str(path)))
    out = imageio.render(doc, 0)
    assert out.mode == 'I;16' and np.array_equal(np.asarray(out), a.astype('=u2'))
    assert np.array_equal(np.asarray(imageio.to_display(out)), np.asarray(ops.eight(_wide())))
    assert imageio.thumbnail(vfs.entry_for(str(path)), 96)[0].mode == 'L'


def test_otisk_16bitove_obrazky_rozlisi(pair):
    """Bílé otisky by z různých skenů udělaly duplicity a poznámka by se připojila k cizí fotce."""
    wide, plain = pair
    other = wide.transpose(Image.Transpose.ROTATE_180)
    assert dupes.dhash(wide) == dupes.dhash(plain) != dupes.dhash(other)
    assert notes.dhash(wide) == notes.dhash(plain) != notes.dhash(other)


def test_druh_obsahu_a_hledani_fotek_vidi_16bitovy_obrazek(pair):
    if not kind.available():
        pytest.skip('OpenCV není')
    from picsviewer.core import fotonalez
    wide, plain = pair
    a, b = kind.measure(wide), kind.measure(plain)
    assert a == b
    assert np.array_equal(fotonalez.Scene(wide).e.lab, fotonalez.Scene(plain).e.lab)


def test_ostatni_programy_dostanou_16bitovy_obrazek_cely(win, tmp_path, pair):
    """OCR-boy, okno Výkres i kopie v PNG pro ostatní programy řady Boy."""
    from picsviewer.ui.cteni import ocrjob
    from picsviewer.ui.vykres import vekjob
    src = tmp_path / 'sken16.png'
    pair[0].save(src)
    plain = np.asarray(pair[1]).astype(int)
    e = vfs.entry_for(str(src))
    assert imageio.render(imageio.open_doc(e), 0).mode in ops.WIDE

    def same(im):
        assert np.abs(np.asarray(im.convert('L')).astype(int) - plain).mean() < 1

    same(vekjob._flat(vekjob.reader(e)()))
    with Image.open(win._png_copy(e, e.real)) as im:
        same(im)
    job = ocrjob.OcrJob(win, e, str(tmp_path / 'prace'), image=vekjob.reader(e)())
    os.makedirs(job.workdir, exist_ok=True)
    with Image.open(job.prepare()) as im:
        same(im)
