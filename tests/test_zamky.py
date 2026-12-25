"""Zobrazený soubor nesmí zůstat otevřený: ve Windows by nešel uložit, přejmenovat ani smazat.

V Linuxu se otevřené soubory čtou z /proc, ve Windows to ověří samo přejmenování a smazání na konci testu."""
import contextlib
import os
import threading
import time

import pytest
from conftest import pump
from PIL import Image

from picsviewer.core import fileops, safeio, trash, vfs


def held(path):
    out = []
    if not os.path.isdir('/proc/self/fd'):
        return out
    for fd in os.listdir('/proc/self/fd'):
        try:
            if os.readlink(f'/proc/self/fd/{fd}') == os.path.realpath(path):
                out.append(fd)
        except OSError:
            pass
    return out


def tiff(p, **kw):
    ims = [Image.new('RGB', (60, 40), c) for c in ('red', 'green', 'blue')]
    ims[0].save(p, save_all=True, append_images=ims[1:], **kw)


def gif(p):
    ims = [Image.new('RGB', (60, 40), c) for c in ('red', 'green', 'blue')]
    ims[0].save(p, save_all=True, append_images=ims[1:], duration=60, loop=0)


def pdf(p):
    ims = [Image.new('RGB', (300, 200), c) for c in ('red', 'green')]
    ims[0].save(p, save_all=True, append_images=ims[1:])


MAKE = {
    'vice.tif': tiff,
    'vice_lzw.tif': lambda p: tiff(p, compression='tiff_lzw'),
    'seda.tif': lambda p: Image.new('L', (400, 300), 90).save(p),            # Pillow by ho namapoval do paměti
    'paleta.bmp': lambda p: Image.new('P', (400, 300), 3).save(p),
    'fotka.jpg': lambda p: Image.new('RGB', (400, 300), 'navy').save(p),
    'animace.gif': gif,
    'animace.png': gif,
    'animace.webp': gif,
    'strany.pdf': pdf,
    'ikona.ico': lambda p: Image.new('RGBA', (64, 64), 'navy').save(p, sizes=[(16, 16), (32, 32), (64, 64)]),
}


@pytest.mark.parametrize('name', MAKE)
def test_miniatura_a_vlastnosti_soubor_pusti(tmp_path, name):
    """Po miniatuře ani po načtení strany soubor nikdo nedrží a údaje pro panel Informace jdou dál přečíst."""
    from picsviewer.core import imageio, meta
    p = str(tmp_path / name)
    MAKE[name](p)
    e = vfs.entry_for(p)
    im, _ = imageio.thumbnail(e, 128)
    assert im is not None and im.getbbox() is not None and held(p) == []
    doc = imageio.open_doc(e)
    shown = imageio.render(doc, 0)
    pil = doc._pil if doc.kind == 'image' else None
    before = meta.gather(e, doc, pil, shown)
    doc.detach()
    assert held(p) == [] and meta.gather(e, doc, pil, shown) == before
    os.remove(p)


@pytest.mark.parametrize('name', MAKE)
def test_zobrazeny_soubor_neni_otevreny(win, qapp, tmp_path, name):
    """Po zobrazení (i při běžící animaci a po přechodu na druhou stranu) soubor nikdo nedrží a jde přejmenovat."""
    p = str(tmp_path / name)
    MAKE[name](p)
    Image.new('RGB', (30, 20), 'white').save(tmp_path / 'z.png')
    win.open_path(p)
    pump(qapp, 0.8)
    if win.mode != 'viewer':
        win.enter_viewer()
        pump(qapp, 0.5)
    assert win.viewer.view.img is not None and not win.viewer.view.img.isNull()
    assert held(p) == []
    if name.startswith(('vice', 'strany')):
        win.viewer.open_index(win.viewer.index, 1)
        pump(qapp, 0.5)
        assert win.viewer.page == 1 and held(p) == []
    if name.startswith('animace'):
        assert win.viewer.anim_doc is not None
        first, seen = win.viewer.anim_frame, set()
        for _ in range(40):              # tři snímky po 60 ms se točí dokola: jeden pevný okamžik by mohl trefit zase první
            pump(qapp, 0.03)
            seen.add(win.viewer.anim_frame)
        assert seen - {first}, 'animace stojí'
    new = fileops.rename(vfs.entry_for(p), 'nove' + os.path.splitext(name)[1])
    assert os.path.exists(new) and not os.path.exists(p)


def test_udaje_zustanou_i_po_zavreni_souboru(tmp_path):
    """EXIF vícestránkového TIFF jde číst i potom, co prohlížeč soubor pustil."""
    from picsviewer.core import imageio, meta
    ex = Image.Exif()
    ex[0x010F] = 'Meopta'
    ex.get_ifd(0x8769)[0x9003] = '1975:06:01 10:20:30'
    ex[0x8769] = 0                                              # bez ukazatele Pillow část EXIF nezapíše
    p = str(tmp_path / 'a.tif')
    tiff(p, exif=ex)
    e = vfs.entry_for(p)
    doc = imageio.open_doc(e)
    im = imageio.render(doc, 0)
    before = meta.gather(e, doc, doc._pil, im)
    doc.detach()
    assert held(p) == []
    assert meta.gather(e, doc, doc._pil, im) == before
    assert 'Meopta' in str(before) and '1975' in str(before)


def _zabalit(p, src):
    if p.endswith('.zip'):
        import zipfile
        with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in src:
                z.write(f, 'album/' + os.path.basename(f))
    elif p.endswith('.7z'):
        import py7zr
        with py7zr.SevenZipFile(p, 'w') as z:
            for f in src:
                z.write(f, 'album/' + os.path.basename(f))
    else:
        import tarfile
        with tarfile.open(p, 'w:gz' if p.endswith('gz') else 'w') as t:
            for f in src:
                t.add(f, 'album/' + os.path.basename(f))


@pytest.mark.parametrize('name', ['album.zip', 'album.tar', 'album.tar.gz', 'album.7z'])
def test_archiv_neni_otevreny(win, qapp, tmp_path, name):
    """Archiv v seznamu (s obálkou) i po prohlédnutí fotky uvnitř jde smazat; obsah se čte pokaždé celý a správně."""
    pics = tmp_path / 'zdroj'
    pics.mkdir()
    src = []
    for i, c in enumerate(('red', 'green', 'blue')):
        Image.new('RGB', (80 + i, 60), c).save(pics / f'{i}.png')
        src.append(str(pics / f'{i}.png'))
    folder = tmp_path / 'archivy'
    folder.mkdir()
    p = str(folder / name)
    _zabalit(p, src)
    arc = vfs.get_archive(p)
    for _ in range(2):
        for f in reversed(src):
            with open(f, 'rb') as fh:
                assert arc.read('album/' + os.path.basename(f)) == fh.read()
    assert held(p) == []
    win.open_path(str(folder))
    pump(qapp, 0.8)
    win.activate(win.browser.current_entry() or vfs.entry_for(p))
    pump(qapp, 0.4)
    win.navigate(str(folder))
    pump(qapp, 0.4)
    assert held(p) == []
    os.remove(p)


# ---------- čekání místo chyby: přesun, přejmenování a smazání souboru, který někdo na chvilku drží ----------
def _hold(path, sec, own):
    """Vlákno, které má soubor `sec` sekund otevřený; `own` = čte ho program sám (načítání obrázku na pozadí)."""
    ready = threading.Event()

    def run():
        with safeio.reading(str(path)) if own else contextlib.nullcontext(), open(path, 'rb'):
            ready.set()
            time.sleep(sec)
    t = threading.Thread(target=run)
    t.start()
    ready.wait(5)
    return t


@pytest.mark.parametrize('own, sec', [(True, 2.4), (False, 0.5)], ids=['vlastni', 'cizi'])
@pytest.mark.parametrize('how', ['presun', 'prejmenovani', 'smazani', 'kos'])
def test_na_drzeny_soubor_se_pocka(tmp_path, monkeypatch, how, own, sec):
    safeio._gave_up.clear()
    p = tmp_path / 'sken.tif'
    p.write_bytes(b'x' * 1000)
    if how == 'kos':
        monkeypatch.setattr(trash, 'available', lambda _p: True)
        monkeypatch.setattr(trash, '_send', os.remove if os.name != 'nt' else trash._send)
    t = _hold(p, sec, own)
    e = vfs.entry_for(str(p))
    if how == 'presun':
        safeio.move_file(str(p), str(tmp_path / 'jinam.tif'))
    elif how == 'prejmenovani':
        fileops.rename(e, 'jinak.tif')
    else:
        done, errors = fileops.delete([e], 'natrvalo' if how == 'smazani' else 'kos')
        assert done and not errors
    assert not p.exists()
    t.join()


def test_ctena_slozka_i_soubor_ve_slozce(tmp_path):
    """Náhled složky čte její obrázky: počká přejmenování složky i smazání obrázku v ní."""
    d = tmp_path / 'dovolena'
    d.mkdir()
    for held, moved in ((d, d / 'a.jpg'), (d / 'a.jpg', d)):
        with safeio.reading(str(held)):
            assert not safeio._own_reading([str(moved)], timeout=0.05)          # čte se dál, čekání vypršelo
        assert not safeio._own_reading([str(moved)])                            # nikdo nečte, není na co čekat
    with safeio.reading(str(tmp_path / 'dovolena2')):
        t0 = time.monotonic()
        safeio._own_reading([str(d)], timeout=2)
        assert time.monotonic() - t0 < 1                                        # jiná složka se stejným začátkem jména


def test_slozka_bez_prav_neceka_u_kazdeho_souboru(tmp_path):
    """Když čekání u prvního souboru nepomohlo, dalších 30 v téže akci už nečeká (jinak by okno stálo minutu)."""
    safeio._gave_up.clear()

    def denied(p):
        raise PermissionError(13, 'Přístup odepřen', p)
    t0 = time.monotonic()
    for i in range(30):
        with pytest.raises(PermissionError):
            safeio.patiently(denied, str(tmp_path / f'{i}.jpg'))
    assert 1.5 < time.monotonic() - t0 < 4
    safeio._gave_up.clear()
