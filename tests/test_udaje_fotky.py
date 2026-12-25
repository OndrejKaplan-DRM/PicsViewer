"""Údaje fotky (autor, popis, datum, přístroj, poloha, IPTC, texty PNG) přežijí úpravu, otočení i převod."""
import os
import struct

import pytest
from PIL import Image, PngImagePlugin
from PySide6.QtWidgets import QMessageBox

from conftest import pump
from picsviewer.core import aidetect, batch, imageio, oldphoto, popis, vfs, xmpmeta

AUTHOR, TITLE = 'Jiří Žák', 'Výlet na Šumavu, příště líp'
HOW = ['nova_verze', 'pres_original', 'otoceni', 'otoceni_v_seznamu', 'davka']


def exif(whole=True):
    """Texty se do EXIF běžně zapisují v UTF-8. `whole`: i vnořené části (datum snímku, poloha) jako z foťáku."""
    ex = Image.Exif()
    ex[0x010F], ex[0x0132], ex[0x013B], ex[0x010E] = 'Epson', '2020:01:02 03:04:05', AUTHOR.encode(), TITLE.encode()
    if not whole:
        return ex
    ex.get_ifd(0x8769)[0x9003] = '2019:12:24 18:00:00'
    gps = ex.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = 'N', (50.0, 5.0, 0.0), 'E', (14.0, 25.0, 0.0)
    return ex


def iptc():
    text = TITLE.encode()
    record = b'\x1c\x02\x78' + struct.pack('>H', len(text)) + text          # 2:120 Caption
    block = b'8BIM\x04\x04\x00\x00' + struct.pack('>I', len(record)) + record + b'\x00' * (len(record) % 2)
    data = b'Photoshop 3.0\x00' + block
    return b'\xff\xed' + struct.pack('>H', len(data) + 2) + data


def utf8(text):
    return text.encode('latin-1').decode('utf-8') if isinstance(text, str) else text


def info(path):
    """Údaje každé strany: autor, popis, přístroj, datum snímku, zeměpisná šířka."""
    out = []
    with Image.open(path) as im:
        for i in range(getattr(im, 'n_frames', 1)):
            im.seek(i)
            ex = im.getexif()
            out.append((utf8(ex.get(0x013B)), utf8(ex.get(0x010E)), ex.get(0x010F), ex.get_ifd(0x8769).get(0x9003),
                        ex.get_ifd(0x8825).get(2)))
    return out


@pytest.fixture()
def change(win, qapp, tmp_path, monkeypatch):
    """Provede úpravu tak, jak ji dělá uživatel, a vrátí cestu k výsledku."""
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a, **k: pytest.fail(str(a[1:3])))

    def run(path, how):
        if how == 'davka':
            job = batch.BatchJob([vfs.entry_for(path)], out_dir=str(tmp_path / 'vystup'), template='{jmeno}',
                                 writer={'.jpg': 'JPEG', '.png': 'PNG', '.tif': 'TIFF', '.webp': 'WEBP'}[os.path.splitext(path)[1]])
            os.makedirs(job.out_dir)
            batch.run(job)
            return os.path.join(job.out_dir, os.listdir(job.out_dir)[0])
        if how == 'otoceni_v_seznamu':
            win.open_path(os.path.dirname(path))
            pump(qapp, 0.4)
            win.browser.list.selectAll()
            win.act_geom('rotate_right')
            return path
        win.open_path(path)
        pump(qapp, 0.8)
        if win.mode != 'viewer':
            win.enter_viewer()
            pump(qapp, 0.6)
        if how == 'otoceni':
            win.act_geom('rotate_right')
        else:
            win.qa['grayscale'].trigger()
        assert win.viewer.modified
        return win.viewer.save(overwrite=how != 'nova_verze')
    return run


def picture():
    return Image.effect_noise((160, 120), 40).convert('RGB')


@pytest.mark.parametrize('how', HOW)
def test_jpeg_autor_popis_a_iptc(tmp_path, change, how):
    p = str(tmp_path / 'd' / 'a.jpg')
    os.makedirs(os.path.dirname(p))
    picture().save(p, quality=95, exif=exif().tobytes(), extra=iptc())
    before = info(p)
    assert before[0][0] == AUTHOR
    out = change(p, how)
    assert info(out) == before
    with open(out, 'rb') as fh:
        assert TITLE.encode() in fh.read().split(b'Photoshop 3.0')[-1], 'popisek IPTC se ztratil'


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('pages', [1, 3])
def test_tiff_udaje_na_vsech_stranach(tmp_path, change, how, pages):
    p = str(tmp_path / 'd' / 'a.tif')
    os.makedirs(os.path.dirname(p))
    first, *rest = [picture() for _ in range(pages)]
    first.save(p, save_all=pages > 1, append_images=rest, exif=exif(whole=False), dpi=(300, 300), compression='tiff_lzw')
    before = info(p)
    assert before[-1][:2] == (AUTHOR, TITLE)
    assert info(change(p, how)) == before


@pytest.mark.parametrize('compression', ['tiff_lzw', 'jpeg', 'raw'])
def test_fotka_z_fotaku_jde_prevest_do_tiff(tmp_path, change, compression):
    """Na 1.7.1 „Error setting from dictionary“ a žádný soubor: Pillow neumí EXIF z foťáku do TIFF s kompresí."""
    p = str(tmp_path / 'IMG_0001.jpg')
    picture().save(p, quality=95, exif=exif().tobytes())
    _done, errors = batch.run(batch.BatchJob([vfs.entry_for(p)], out_dir=str(tmp_path / 'tif'), writer='TIFF',
                                             template='{jmeno}', opts={'compression': compression}))
    assert not errors
    tif = str(tmp_path / 'tif' / 'IMG_0001.tif')
    assert info(tif) == info(p)
    assert info(change(tif, 'otoceni_v_seznamu')) == info(p)


@pytest.mark.parametrize('how', HOW)
def test_png_texty(tmp_path, change, how):
    p = str(tmp_path / 'd' / 'a.png')
    os.makedirs(os.path.dirname(p))
    texts = PngImagePlugin.PngInfo()
    texts.add_text('Author', AUTHOR)
    texts.add_itxt('Description', TITLE)
    texts.add_text('parameters', 'a photo of a cat\nSteps: 20, Seed: 1')      # podle toho se pozná obrázek z AI
    picture().save(p, pnginfo=texts, exif=exif())
    before = info(p)
    out = change(p, how)
    assert info(out) == before
    with Image.open(out) as im:
        assert {k: str(v) for k, v in im.text.items() if k in ('Author', 'Description', 'parameters')} == {
            'Author': AUTHOR, 'Description': TITLE, 'parameters': 'a photo of a cat\nSteps: 20, Seed: 1'}


XMP = f"""<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="{xmpmeta.RDF}"><rdf:Description rdf:about=""
 xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/"
 xmp:Rating="4" photoshop:DateCreated="1974"><dc:description><rdf:Alt><rdf:li xml:lang="x-default">{TITLE}</rdf:li></rdf:Alt></dc:description>
 <dc:subject><rdf:Bag><rdf:li>rodina</rdf:li></rdf:Bag></dc:subject></rdf:Description></rdf:RDF></x:xmpmeta>""".encode()


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('ext', ['jpg', 'png', 'webp', 'tif'])
def test_xmp_od_jinych_programu(tmp_path, change, how, ext):
    """Popis, hodnocení, štítky a datum z Lightroomu. Z TIFF je do verze 1.10.0 smazala každá úprava."""
    p = str(tmp_path / 'd' / f'a.{ext}')
    os.makedirs(os.path.dirname(p))
    more = {'jpg': {'xmp': XMP, 'quality': 95}, 'webp': {'xmp': XMP, 'quality': 95}}.get(ext, {})
    if ext == 'png':
        more['pnginfo'] = PngImagePlugin.PngInfo()
        more['pnginfo'].add_itxt('XML:com.adobe.xmp', XMP.decode())
    elif ext == 'tif':
        more['exif'] = Image.Exif()
        more['exif'][700] = XMP
    picture().save(p, **more)
    found = aidetect.read_blocks(change(p, how)).xmp
    assert found, 'XMP v souboru chybí'
    assert TITLE in found[0].decode() and 'DateCreated="1974"' in found[0].decode()
    assert xmpmeta.to_meta(xmpmeta.parse(found[0])) == (4, '', ('rodina',))


def old_photo(folder, fmt):
    """Fotka uložená z okna Staré fotky, s popisem a rokem."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, 'stara.' + oldphoto.FORMATY[fmt][1])
    return oldphoto.save(picture(), path, fmt, picture(), popis.facts(TITLE, 'léto 1974', '2026:12:25 10:00:00', fmt))


def said(path):
    with Image.open(path) as im:
        return popis.read(im), imageio.exif_taken(im)


@pytest.mark.parametrize('how', HOW)
@pytest.mark.parametrize('fmt', oldphoto.FORMATY)
def test_popis_stare_fotky_prezije_upravu(tmp_path, change, how, fmt):
    p = old_photo(str(tmp_path / 'd'), fmt)
    before = said(p)
    assert before == (popis.Found(TITLE + ', léto 1974', '1974'), '1974:07:01 12:00:00|1974')
    assert said(change(p, how)) == before


@pytest.mark.parametrize('fmt', oldphoto.FORMATY)
def test_popis_stare_fotky_prezije_prevod(tmp_path, fmt):
    p = old_photo(str(tmp_path / 'd'), fmt)
    for writer in ('JPEG', 'PNG', 'TIFF', 'WEBP', 'AVIF', 'JXL', 'HEIF'):
        done, errors = batch.run(batch.BatchJob([vfs.entry_for(p)], out_dir=str(tmp_path / writer), writer=writer, template='{jmeno}'))
        assert not errors, errors
        imageio.ensure_plugins()
        assert said(os.path.join(tmp_path, writer, os.listdir(tmp_path / writer)[0])) == said(p), writer
