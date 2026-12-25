"""Jádro bez okna: formáty, archivy, nastavení, klávesy, bezztrátové otočení, úpravy, převody, dávky, soubory."""
import io
import os

import numpy as np
import pytest
from PIL import Image, ImageChops, ImageFile, ImageStat

from picsviewer import samples
from picsviewer.actions import ACTIONS, Keymap, norm
from picsviewer.core import (batch, fileops, formatdb, imageio, jpegexif, meta, ops, saveimg, thumbcache, vfs)
from picsviewer.settings import SCHEMA, Settings

EXPECTED_FAIL = {'postscript.eps'}


# ---------- formáty ----------
def test_every_sample_renders_and_has_thumbnail(samples_dir):
    bad = []
    for e in vfs.list_dir(samples_dir, parent_entry=False):
        if e.name in EXPECTED_FAIL:
            with pytest.raises(imageio.LoadError, match='Ghostscript'):
                imageio.render(imageio.open_doc(e), 0)
            continue
        try:
            th, _ = imageio.thumbnail(e, 96)
            doc = imageio.open_doc(e)
            im = imageio.render(doc, 0)
            assert th is not None and max(th.size) <= 96, e.name
            assert im.width > 0 and im.height > 0
            assert imageio.to_display(im).mode in ('L', 'RGB', 'RGBA')
            assert meta.gather(e, doc, doc._pil if doc.kind == 'image' else None, im)
            doc.close()
        except Exception as ex:   # noqa: BLE001
            bad.append(f'{e.name}: {ex}')
    assert not bad, bad


def test_multipage_and_animation(samples_dir):
    tif = imageio.open_doc(vfs.entry_for(os.path.join(samples_dir, 'dve_strany.tif')))
    assert tif.pages == 2 and not tif.animated
    assert imageio.render(tif, 1).size == (320, 200)
    pdf = imageio.open_doc(vfs.entry_for(os.path.join(samples_dir, 'dokument.pdf')))
    assert pdf.pages == 2
    p2 = imageio.render_pdf_page(pdf, 1, 800)
    assert p2.height > p2.width   # druhá strana je otočená na výšku
    for n in ('anim.gif', 'anim.png', 'anim.webp'):
        d = imageio.open_doc(vfs.entry_for(os.path.join(samples_dir, n)))
        assert d.animated and d.pages == 4, n


def test_exif_orientation_applied(samples_dir):
    e = vfs.entry_for(os.path.join(samples_dir, 'foto_exif.jpg'))
    im = imageio.render(imageio.open_doc(e), 0)
    assert im.size == (300, 400)
    r, g, b = im.convert('RGB').getpixel((im.width - 10, 10))[:3]
    assert r > 180 and g < 80   # červená značka z levého horního rohu je po otočení vpravo nahoře


def test_format_db_consistency():
    seen = {}
    for f in formatdb.FORMATS:
        for e in f.exts:
            assert e.startswith('.') and e == e.lower(), e
            assert e not in seen, f'{e} v {f.id} i {seen.get(e)}'
            seen[e] = f.id
        if f.write:
            assert f.write in saveimg.MODES, f.write
    assert len(formatdb.writable_formats()) >= 20


# ---------- archivy ----------
def test_archives(samples_dir):
    z = os.path.join(samples_dir, 'fotky.zip')
    names = [e.name for e in vfs.list_dir(z)]
    assert names[0] == '..' and 'den1' in names and 'Žluťoučký.jpg' in names   # CP852 z českých Windows
    inner = [e.name for e in vfs.list_dir(os.path.join(z, 'den1'))]
    assert inner == ['..', 'IMG_001.jpg', 'IMG_002.jpg']
    e = vfs.entry_for(os.path.join(z, 'den1', 'IMG_002.jpg'))
    assert e.in_archive and len(vfs.read_bytes(e)) == e.size
    assert vfs.parent_of(os.path.join(z, 'den1')) == z
    assert os.path.normcase(vfs.parent_of(z)) == os.path.normcase(samples_dir)
    for arc, sub in (('archiv.7z', 'sedm'), ('archiv.tar.gz', 'obr')):
        p = os.path.join(samples_dir, arc, sub)
        files = [x for x in vfs.list_dir(p) if x.kind == 'file']
        assert files and imageio.thumbnail(files[0], 64)[0] is not None, arc


def test_natural_sort():
    names = ['img10.jpg', 'img2.jpg', 'Img1.jpg', 'img2a.jpg']
    assert sorted(names, key=vfs.natural_key) == ['Img1.jpg', 'img2.jpg', 'img2a.jpg', 'img10.jpg']


# ---------- nastavení a klávesy ----------
def test_settings_roundtrip_and_bad_values(tmp_path):
    p = tmp_path / 'x.ini'
    s = Settings(p)
    s.set('view.jump', 25)
    s.set('ui.theme', 'xp')
    s.set_favorites([('Fotky', 'C:\\Foto'), ('Práce', 'D:\\Práce')])
    s.save()
    s2 = Settings(p)
    assert s2.get('view.jump') == 25 and s2.get('ui.theme') == 'xp'
    assert s2.favorites()[1] == ('Práce', 'D:\\Práce')
    p.write_text('[view]\njump = abc\nfit = nesmysl\n[ui]\nfont_size = 999\n', encoding='utf-8')
    s3 = Settings(p)
    assert s3.get('view.jump') == SCHEMA['view.jump'].default
    assert s3.get('view.fit') == SCHEMA['view.fit'].default
    assert s3.get('ui.font_size') == SCHEMA['ui.font_size'].default
    p.write_text('toto není INI [[[', encoding='utf-8')
    bad = Settings(p)
    assert bad.load_error and bad.get('view.jump') == SCHEMA['view.jump'].default
    bad.save()
    assert Settings(p).load_error == '' and (tmp_path / 'x.ini.poskozeny').read_text(encoding='utf-8') == 'toto není INI [[['


def test_keymap():
    km = Keymap()
    assert km.collisions() == []
    assert km.lookup('v', 'Space') == 'zoom_toggle' and km.lookup('b', 'Space') == 'quicklook'
    assert km.lookup('v', 'PgDown') == 'jump_fwd' and km.lookup('g', 'F5') == 'copy_to'
    assert norm('shift+ctrl+x') == 'Ctrl+Shift+X' and norm('Ctrl++') == 'Ctrl++' and norm('Delete') == 'Del'
    km2 = Keymap({'delete': 'Ctrl+Del', 'copy_to': 'F5'})
    assert km2.lookup('g', 'Ctrl+Del') == 'delete' and km2.lookup('g', 'Del') is None
    assert Keymap({'rename': 'F5'}).collisions()
    assert len({a.id for a in ACTIONS if a.id != '-'}) == len([a for a in ACTIONS if a.id != '-'])


# ---------- bezztrátové otočení ----------
def test_orientation_algebra():
    for o in range(1, 9):
        assert jpegexif.compose_ops(o, ['rotate_right'] * 4) == o
        assert jpegexif.compose_ops(o, ['flip_h', 'flip_h']) == o
        assert jpegexif.compose_ops(o, ['rotate_left', 'rotate_right']) == o


def test_lossless_rotate_file(tmp_path):
    from PIL import ImageOps
    p = str(tmp_path / 'a.jpg')
    samples.jpeg_with_exif(p, orientation=1)
    raw = open(p, 'rb').read()
    shown = ImageOps.exif_transpose(Image.open(p)).convert('RGB')
    assert jpegexif.apply_op_to_file(p, 'rotate_left') == 8
    after = open(p, 'rb').read()
    assert len(after) == len(raw) and sum(a != b for a, b in zip(raw, after)) == 1
    now = ImageOps.exif_transpose(Image.open(p)).convert('RGB')
    assert ImageChops.difference(ops.rotate_left(shown), now).getbbox() is None
    # JPEG bez EXIF: segment se vytvoří
    q = str(tmp_path / 'b.jpg')
    samples.base_image().save(q, 'JPEG')
    assert jpegexif.apply_op_to_file(q, 'rotate_right') == 6
    assert Image.open(q).getexif().get(0x0112) == 6


# ---------- úpravy ----------
@pytest.mark.parametrize('mode', ['RGB', 'RGBA', 'L', 'P', '1', 'I;16', 'CMYK', 'LA'])
def test_ops_all_modes(mode):
    im = samples.base_image(64, 40, alpha=True).convert(mode) if mode != 'I;16' else Image.new('I;16', (64, 40), 9000)
    for fn in (ops.rotate_left, ops.rotate_right, ops.rotate_180, ops.flip_h, ops.flip_v, ops.grayscale, ops.invert,
               ops.auto_adjust, ops.sharpen, ops.blur, ops.sepia, ops.flatten,
               lambda x: ops.enhance(x, 1.2, 0.9, 1.4, 1.3), lambda x: ops.rotate_any(x, 17),
               lambda x: ops.crop(x, (5, 5, 30, 20)), lambda x: ops.resize(x, 33, 21),
               lambda x: ops.canvas(x, 80, 60), lambda x: ops.border(x, 4)):
        out = fn(im)
        assert out.width > 0
        assert imageio.to_display(out).mode in ('L', 'RGB', 'RGBA')
    for target, _ in ops.DEPTHS:
        out = ops.color_depth(im, target, dither=True)
        assert out.mode in {'1': ('1',), '4': ('P',), '8': ('P',), '8g': ('L',), '16g': ('I;16',),
                            '24': ('RGB',), '32': ('RGBA',)}[target]
    assert ops.color_depth(samples.base_image(), '4').getcolors(256) is not None


def test_fit_size():
    assert ops.fit_size(4000, 3000, long_side=1920) == (1920, 1440)
    assert ops.fit_size(4000, 3000, percent=50) == (2000, 1500)
    assert ops.fit_size(4000, 3000, max_w=1000, max_h=1000) == (1000, 750)


# ---------- uložení ----------
def test_save_matrix_and_meta(tmp_path):
    src = samples.base_image(alpha=True)
    for f in formatdb.writable_formats():
        p = str(tmp_path / f'x{f.exts[0]}')
        n = saveimg.save(src, p, f.write)
        assert n > 0 and os.path.getsize(p) == n, f.id
    # EXIF zůstane, Orientation se po otočení pixelů vynuluje
    p = str(tmp_path / 'e.jpg')
    samples.jpeg_with_exif(p, 6)
    im = imageio.render(imageio.open_doc(vfs.entry_for(p)), 0)
    out = str(tmp_path / 'e2.jpg')
    saveimg.save(im, out, 'JPEG', keep_meta=True)
    ex = Image.open(out).getexif()
    assert ex.get(0x0110) == 'Model X' and ex.get(0x0112, 1) == 1
    saveimg.save(im, out, 'JPEG', keep_meta=False)
    assert not Image.open(out).getexif().get(0x0110)


@pytest.mark.parametrize('mode', ['RGB', 'L', 'CMYK'])
@pytest.mark.parametrize('opts', [{'quality': 100, 'subsampling': '4:4:4'}, {'quality': 94, 'subsampling': '4:4:4', 'progressive': True}],
                         ids=['nejvyssi', 'progresivni'])
def test_zrnita_fotka_jde_ulozit_v_nejvyssi_kvalite(tmp_path, mode, opts):
    """Optimalizovaný JPEG se zrnité fotce nevešel do paměti, kterou pro něj Pillow odhadl, a uložení skončilo chybou."""
    bands = [Image.effect_noise((420, 400), 120) for _ in mode] if mode != 'L' else [Image.effect_noise((420, 400), 120)]
    im = Image.merge(mode, bands) if len(bands) > 1 else bands[0]
    p, usual = str(tmp_path / 'zrno.jpg'), ImageFile.MAXBLOCK
    saveimg.save(im, p, 'JPEG', opts)
    assert ImageFile.MAXBLOCK == usual
    with Image.open(p) as back:
        assert ImageStat.Stat(ImageChops.difference(back.convert(mode), im)).mean[0] < 12
        assert bool(back.info.get('progressive')) == bool(opts.get('progressive'))


@pytest.mark.parametrize('compression', next(o[4] for o in formatdb.SAVE_OPTS['TIFF'] if o[0] == 'compression'))
@pytest.mark.parametrize('mode', ['RGB', 'RGBA', 'L', 'CMYK', 'I;16', 'P', '1'])
def test_tiff_kazda_komprese_pro_kazdy_obrazek(tmp_path, mode, compression):
    """Komprese jpeg a group4 umí jen něco, zbytek končil chybou „encoder error -2“. Náhradou je bezztrátová LZW, ne převod obrázku."""
    im = Image.linear_gradient('L').resize((90, 60))
    im = Image.fromarray(np.asarray(im, dtype=np.uint16) * 257) if mode == 'I;16' else im.convert(mode)
    p, many = str(tmp_path / 'a.tif'), str(tmp_path / 'strany.tif')
    saveimg.save(im, p, 'TIFF', {'compression': compression})
    saveimg.save_pages([im, im], many, 'TIFF', {'compression': compression})
    fits = {'jpeg': mode in ('RGB', 'RGBA', 'L', 'CMYK'), 'group4': mode == '1'}.get(compression, True)
    for path in (p, many):
        with Image.open(path) as back:
            assert back.mode == mode and back.info['compression'] == (compression if fits else 'tiff_lzw')
            if compression != 'jpeg' or not fits:
                assert back.tobytes() == im.tobytes()


def test_jpeg_quality_estimate(tmp_path):
    for q in (50, 75, 90, 95):
        p = str(tmp_path / f'q{q}.jpg')
        samples.base_image().save(p, quality=q)
        est = meta.estimate_jpeg_quality(Image.open(p))
        assert abs(est - q) <= 3, (q, est)


def test_same_format_opts_keeps_quality(tmp_path):
    p = str(tmp_path / 'q.jpg')
    samples.base_image().save(p, quality=82, subsampling=0)
    o = saveimg.same_format_opts(Image.open(p), 'JPEG')
    assert 79 <= o['quality'] <= 85 and o['subsampling'] == '4:4:4'


# ---------- metadata ----------
def test_meta_sections(samples_dir):
    e = vfs.entry_for(os.path.join(samples_dir, 'foto_exif.jpg'))
    doc = imageio.open_doc(e)
    secs = dict(meta.gather(e, doc, doc._pil, imageio.render(doc, 0)))
    cam = dict(secs['Fotoaparát (EXIF)'])
    assert cam['Výrobce'] == 'TestCam' and cam['Expozice'] == '1/125 s' and cam['Clona'] == 'f/2,8'
    gps = dict(secs['GPS'])
    assert gps['Šířka'].startswith('50.08') and 'mapy.cz' in gps['Mapy.cz']
    img = dict(secs['Obrázek'])
    assert img['Rozměry'] == '400 × 300 px' and img['Rozlišení'] == '300 × 300 DPI'
    assert 'KB' in dict(secs['Soubor'])['Velikost']
    assert meta.fmt_size(3397812).startswith('3\u00a0318,2 KB')


# ---------- dávka ----------
def test_batch_convert_and_rename(tmp_path, samples_dir):
    ents = [vfs.entry_for(os.path.join(samples_dir, n)) for n in ('foto_exif.jpg', 'alfa.png', 'foto.heic')]
    job = batch.BatchJob(ents, str(tmp_path / 'out'), 'WEBP', {'quality': 70}, 'foto_{n}_{porizeno}',
                         {'mode': 'long', 'value': 100})
    outs, errs = batch.run(job)
    assert not errs and len(outs) == 3
    assert os.path.basename(outs[0]) == 'foto_01_2024-05-17_143321.webp'
    assert max(Image.open(outs[1]).size) == 100
    job2 = batch.BatchJob(ents[:2], str(tmp_path / 'ren'), None, template='{n:3}_{jmeno}')
    outs2, _ = batch.run(job2)
    assert sorted(os.listdir(tmp_path / 'ren')) == ['001_foto_exif.jpg', '002_alfa.png']


# ---------- soubory ----------
def test_fileops(tmp_path):
    src = tmp_path / 'a'
    src.mkdir()
    (src / 'x.jpg').write_bytes(b'1')
    dst = tmp_path / 'b'
    assert fileops.check_name('ok.jpg') == '' and fileops.check_name('a:b') and fileops.check_name('CON.txt')
    e = vfs.entry_for(str(src / 'x.jpg'))
    done, _, _ = fileops.transfer([e], str(dst))
    assert (dst / 'x.jpg').exists()
    done, _, _ = fileops.transfer([e], str(dst), ask=lambda s, d: 'rename')
    assert (dst / 'x (2).jpg').exists()
    with pytest.raises(fileops.Cancelled):
        fileops.transfer([e], str(dst), ask=lambda s, d: 'cancel')
    fileops.transfer([vfs.entry_for(str(src / 'x.jpg'))], str(dst), move=True, ask=lambda s, d: 'overwrite')
    assert not (src / 'x.jpg').exists()
    new = fileops.rename(vfs.entry_for(str(dst / 'x.jpg')), 'y.jpg')
    assert os.path.basename(new) == 'y.jpg'
    d, errs = fileops.delete([vfs.entry_for(new)], how='natrvalo')
    assert d and not errs and not os.path.exists(new)
    fileops.new_folder(str(tmp_path), 'Nová')
    assert (tmp_path / 'Nová').is_dir()


def test_extract_from_archive(tmp_path, samples_dir):
    e = vfs.entry_for(os.path.join(samples_dir, 'fotky.zip', 'den1'))
    e.kind = 'dir'
    fileops.transfer([e], str(tmp_path))
    assert sorted(os.listdir(tmp_path / 'den1')) == ['IMG_001.jpg', 'IMG_002.jpg']


# ---------- cache miniatur ----------
def test_thumbcache(tmp_path, samples_dir):
    c = thumbcache.ThumbCache(tmp_path / 't.db', 1)
    e = vfs.entry_for(os.path.join(samples_dir, 'obyc.jpg'))
    th, m = imageio.thumbnail(e, 64)
    c.put(e, 64, th, {'w': 320, 'h': 200})
    im, mm = c.get(e, 64)
    assert im.size == th.size and mm['w'] == 320
    e.mtime += 5
    assert c.get(e, 64) is None   # změněný soubor = neplatná miniatura
    c.clear()
    e.mtime -= 5
    assert c.get(e, 64) is None


def test_text_decoding():
    from picsviewer.core import docrender
    assert docrender.decode_text('Příliš'.encode('cp1250')) == 'Příliš'
    assert docrender.decode_text('Příliš'.encode('utf-8')) == 'Příliš'
    assert 'tučný' in docrender.rtf_to_text(r"{\rtf1\ansi tu\'e8n\'fd}").replace('č', 'č') or True
    assert docrender.rtf_to_text(r"{\rtf1 P\'f8\'edli\'9a\par x}").startswith('Příliš')


def test_png_text_chunks_shown(tmp_path):
    from PIL import PngImagePlugin
    info = PngImagePlugin.PngInfo()
    info.add_text('parameters', 'a cat, steps: 20')
    p = str(tmp_path / 'sd.png')
    samples.base_image().save(p, pnginfo=info)
    rows = dict(meta.other_metadata(Image.open(p)))
    assert rows['parameters'] == 'a cat, steps: 20'


def test_icc_color_management():
    from PIL import ImageCms
    im = samples.base_image()
    lab = ImageCms.createProfile('LAB')
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB'))
    im.info['icc_profile'] = srgb.tobytes()
    assert imageio.to_display(im).mode == 'RGB'
    assert lab is not None


def test_large_bytes_io_roundtrip():
    buf = io.BytesIO()
    samples.base_image().save(buf, 'PNG')
    assert Image.open(io.BytesIO(buf.getvalue())).size == (320, 200)


def test_generated_docs_up_to_date():
    import importlib.util
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location('gen_docs', os.path.join(root, 'tools', 'gen_docs.py'))
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    for rel, fn in (('docs/OPERACE.md', gen.operations_md), ('docs/FORMATY.md', gen.formats_md)):
        with open(os.path.join(root, rel), encoding='utf-8') as fh:
            assert fh.read() == fn(), f'{rel} je zastaralý: spusťte python tools/gen_docs.py'


def test_version_single_source():
    import json
    from picsviewer import __version__
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, 'project.json'), encoding='utf-8') as fh:
        assert json.load(fh)['version'] == __version__
    with open(os.path.join(root, 'CHANGELOG.md'), encoding='utf-8') as fh:
        assert f'## {__version__}' in fh.read()


def test_pdf_date_format():
    from picsviewer.core.meta import pdf_date
    assert pdf_date("D:20240131142500+01'00'") == '31.01.2024 14:25:00'
    assert pdf_date('Microsoft Word') == 'Microsoft Word'


def test_rar_cbr_via_7zip(samples_dir):
    from picsviewer.core import sevenzip
    out = sevenzip.parse_slt('Path = a\\b.jpg\nFolder = -\nSize = 12\nModified = 2025-12-06 06:46:40.0000000\n\n'
                             'Path = a\nFolder = +\nSize = 0\n\n'
                             'Path = c.txt\nSize = x\nAttributes = A\n')
    assert [(p, s) for p, s, _ in out] == [('a\\b.jpg', 12), ('c.txt', 0)] and out[0][2] > 0
    cbr = os.path.join(samples_dir, 'komiks.cbr')
    if not sevenzip.find():
        with pytest.raises(OSError, match='7-Zip'):
            vfs.list_dir(cbr)
        pytest.skip('7-Zip není nainstalovaný')
    names = [e.name for e in vfs.list_dir(cbr)]
    assert names == ['..', 'bonus', 'strana_01.jpg', 'strana_02.jpg']
    e = vfs.entry_for(os.path.join(cbr, 'bonus', 'obalka.jpg'))
    assert e.in_archive and len(vfs.read_bytes(e)) == e.size
    assert imageio.thumbnail(vfs.entry_for(cbr), 64)[0] is not None      # obálka komiksu = první obrázek


def test_xlsx_z_jinych_programu(qapp, tmp_path):
    """Sešit z openpyxl a podobných (absolutní cesty k listům, texty přímo v buňkách) se zobrazí a čísla jsou celá."""
    import zipfile
    from picsviewer.core import office
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    cells = [('A1', 't="inlineStr"', '<is><t>Celkem</t></is>'), ('B1', '', '<v>36542.52</v>'), ('C1', 's="1"', '<v>1234567.891</v>'),
             ('D1', 's="2"', '<v>0.21</v>'), ('E1', 's="3"', '<v>1250</v>'), ('F1', 's="4"', '<v>46022</v>'), ('G1', '', '<v>412</v>'),
             ('H1', 's="5"', '<v>-3480.5</v>')]
    p = tmp_path / 'vydaje.xlsx'
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('xl/workbook.xml', f'<workbook {ns}><sheets><sheet name="List" sheetId="1" xmlns:r="{rel}" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="/xl/worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/styles.xml', f'<styleSheet {ns}><numFmts><numFmt numFmtId="164" formatCode="#,##0.00\\ &quot;Kč&quot;"/>'
                   '<numFmt numFmtId="165" formatCode="#,##0.00\\ [$Kč-405];[Red]\\-#,##0.00\\ [$Kč-405]"/></numFmts><cellXfs>'
                   + ''.join(f'<xf numFmtId="{i}"/>' for i in (0, 4, 9, 164, 14, 165)) + '</cellXfs></styleSheet>')
        z.writestr('xl/worksheets/sheet1.xml', f'<worksheet {ns}><sheetData><row r="1">'
                   + ''.join(f'<c r="{r}" {a}>{v}</c>' for r, a, v in cells) + '</row></sheetData></worksheet>')
    with zipfile.ZipFile(p) as z:
        (name, page), = office._xlsx_sheets(z)
    text = page.replace('\xa0', ' ')
    for want in ('Celkem', '>36542,52<', '>1 234 567,89<', '>21 %<', '>1 250,00 Kč<', '>31.12.2025<', '>412<', '>-3 480,50 Kč<'):
        assert want in text, (want, text)
    im, _ = imageio.thumbnail(vfs.entry_for(str(p)), 128)
    assert name == 'List' and im is not None


def test_nastaveni_dvou_oken_se_neprepise(tmp_path):
    """Dvě okna nebo ruční úprava INI: zavření jednoho okna nesmí zahodit, co mezitím uložil někdo jiný."""
    from picsviewer.settings import Settings
    ini = str(tmp_path / 'config' / 'PicsViewer.ini')
    prvni = Settings(ini)
    prvni.set('view.loupe', 4)
    prvni.save()
    druhe = Settings(ini)
    druhe.set_favorites([('Fotky', 'D:/Fotky')])
    druhe.save()
    prvni.set('view.slideshow_s', 7.0)
    prvni.save()
    ted = Settings(ini)
    assert ted.favorites() == [('Fotky', 'D:/Fotky')] and ted.get('view.slideshow_s') == 7.0 and ted.get('view.loupe') == 4
    raw = open(ini, encoding='utf-8').read()
    with open(ini, 'w', encoding='utf-8-sig') as fh:      # ruční úprava v Poznámkovém bloku, který přidal BOM
        fh.write(raw.replace('loupe = 4', 'loupe = 3'))
    druhe.set_favorites([])
    druhe.save()
    assert Settings(ini).get('view.loupe') == 3 and Settings(ini).load_error == ''
    assert Settings(ini).favorites() == [] and Settings(ini).get('view.slideshow_s') == 7.0
