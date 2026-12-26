"""Popis a datum do hotové fotky: mění se jen popisná pole, obraz a cizí údaje ne, a Zpět vrátí soubor bajt po bajtu."""
import hashlib
import io
import os
import re
import struct

import pytest
from PIL import Image

from picsviewer.core import aidetect, filejournal, iim, imageio, inplace, meta, photoinfo, popis, popisfotky, vfs, xmpmeta
from test_popis import ALT, xmp

WHO, OLD = 'Děda Žák u řeky', 'Příliš starý popis'
CAMERA = '2019:12:24 18:00:00'
MAKER = b'Nikon\0\x02\x10\0\0' + bytes(range(256)) * 3            # poznámky výrobce: blok, který v sobě mívá odkazy na místa v EXIF


def picture(mode='RGB'):
    return Image.effect_noise((120, 90), 60).convert(mode)


def camera(text='', shot=True):
    ex = Image.Exif()
    ex[0x010F], ex[0x0110], ex[0x0132] = 'NIKON', 'D70', '2020:01:02 03:04:05'
    if text:
        ex[0x010E] = photoinfo.utf8(text)
    part = ex.get_ifd(0x8769)
    part[0x9003], part[0x927C], part[0xA420] = CAMERA, MAKER, 'cislo-snimku'
    if shot:
        part[0x829A], part[0x9004] = 0.01, CAMERA
    ex.get_ifd(0x8825)[1] = 'N'
    return ex.tobytes()


def tif(path, mode='RGB', pages=1, **more):
    first, *rest = [picture(mode) for _ in range(pages)]
    first.save(path, save_all=pages > 1, append_images=rest, dpi=(300, 300), **more)


def png(path, exif=None, late=False):
    """`late`: údaje až za obrazem, jako je píše ExifTool."""
    out = io.BytesIO()
    picture().save(out, 'PNG', **({'exif': exif} if exif else {}))
    data = out.getvalue()
    if late:
        chunk = xmpmeta.png_chunk(b'iTXt', xmpmeta.PNG_KEY + b'\0\0\0\0\0' + xmp(ALT.format(OLD), ' photoshop:DateCreated="1960"'))
        data = data[:-12] + chunk + data[-12:]
    with open(path, 'wb') as fh:
        fh.write(data)


SAMPLES = {
    'fotak.jpg': lambda p: picture().save(p, quality=95, exif=camera()), 'holy.jpg': lambda p: picture().save(p, quality=95),
    'holy.png': png, 'exif.png': lambda p: png(p, camera()), 'pruhledny.png': lambda p: picture('RGBA').save(p),
    'holy.webp': lambda p: picture().save(p, quality=90), 'exif.webp': lambda p: picture().save(p, exif=camera()),
    'pruhledny.webp': lambda p: picture('RGBA').save(p, lossless=True),
    'holy.tif': tif, 'lzw.tif': lambda p: tif(p, compression='tiff_lzw'), 'strany.tif': lambda p: tif(p, pages=3, compression='tiff_lzw'),
    'velky_konec.tif': lambda p: tif(p, 'I;16B'), 'cernobily.tiff': lambda p: tif(p, '1', compression='group4'),
}


def raw_photo(path, magic=b'*\0'):
    """Snímek RAW stavěný jako TIFF; `magic` jsou dva bajty, kterými se některé značky liší."""
    picture().save(path, 'TIFF', exif=camera())
    with open(path, 'r+b') as fh:
        fh.seek(2)
        fh.write(magic)


@pytest.fixture(params=SAMPLES)
def photo(request, tmp_path):
    path = str(tmp_path / request.param)
    SAMPLES[request.param](path)
    os.utime(path, (1_500_000_000, 1_500_000_000))
    return path


@pytest.fixture()
def journal(tmp_path):
    return filejournal.FileJournal(str(tmp_path / 'zpet'))


def raw(path):
    with open(path, 'rb') as fh:
        return fh.read()


def pixels(path):
    out = hashlib.sha256()
    with Image.open(path) as im:
        for i in range(getattr(im, 'n_frames', 1)):
            im.seek(i)
            out.update(f'{im.mode}{im.size}'.encode() + im.tobytes())
    return out.hexdigest()


def read(path):
    return popisfotky.read(vfs.entry_for(path))


def opened(path):
    """Co z hotového souboru vyčte Pillow po načtení obrazu: (popis, datum, datum do seznamu)."""
    with Image.open(path) as im:
        im.load()
        found = popis.read(im)
        return found.text, found.sure, imageio.exif_taken(im)


def write(path, who='', when='', journal=None, **more):
    if journal is None:
        return popisfotky.write(path, read(path), who, when, **more)
    with journal.record('Popis a datum') as rec:
        return popisfotky.write(path, read(path), who, when, rec=rec, **more)


def tags(path):
    """Všechny značky EXIF první strany i vnořených částí."""
    with imageio.header(vfs.entry_for(path)) as im:
        ex = photoinfo.exif_of(im)
        return {f'{part:x}:{k:x}': v for part in (0, 0x8769, 0x8825) for k, v in (ex.get_ifd(part) if part else ex).items() if k not in (0x8769, 0x8825)}


def test_zapise_se_a_zpet_vrati_soubor_bajt_po_bajtu(photo, journal):
    before, look, old = raw(photo), pixels(photo), read(photo)
    assert old.empty and old.camera == (CAMERA if 'fotak' in photo or 'exif' in photo else '')
    assert write(photo, WHO, 'léto 1974', journal) == [photo]
    after, now = raw(photo), read(photo)
    assert (now.who, now.when, now.text, now.camera) == (WHO, 'léto 1974', WHO + ', léto 1974', '')
    assert pixels(photo) == look, 'obraz se změnil'
    assert os.stat(photo).st_mtime == 1_500_000_000 and os.listdir(os.path.dirname(photo)).count(os.path.basename(photo)) == 1
    assert opened(photo) == (WHO + ', léto 1974', '1974', '1974:07:01 12:00:00|1974')
    journal.undo()
    assert raw(photo) == before and read(photo) == old
    journal.redo()
    assert raw(photo) == after


def test_ostatni_udaje_zustanou(photo):
    before = tags(photo)
    write(photo, WHO, '24. 12. 1968')
    ours = {'0:10e', '0:9c9b', '8769:9000', '8769:9003', '8769:9004', '0:2bc'}
    after = tags(photo)
    assert {k: v for k, v in after.items() if k not in ours} == {k: v for k, v in before.items() if k not in ours}
    if '8769:927c' in before:
        assert after['8769:927c'] == MAKER and after['8769:9004'] == CAMERA


@pytest.mark.parametrize('name', ['fotak.jpg', 'exif.webp', 'holy.tif', 'lzw.tif', 'velky_konec.tif'])
def test_stare_bajty_se_nehybou(tmp_path, name):
    """Poznámky výrobce mají v sobě odkazy na místa v bloku EXIF: dosavadní obsah proto musí zůstat na svém místě."""
    path = str(tmp_path / name)
    SAMPLES[name](path)

    def block():
        return raw(path) if '.tif' in name else aidetect.read_blocks(path).exif[0].removeprefix(b'Exif\0\0')
    before = block()
    write(path, WHO, '1974')
    after = block()
    moved = [i for i in range(8, len(before)) if after[i] != before[i]]
    assert len(after) > len(before) and after[:4] == before[:4] and not any(after[i] for i in moved)
    if moved:                                                     # vynulované je jen místo po nahrazeném datu z fotoaparátu
        assert before[moved[0]:moved[-1] + 1].decode() == CAMERA


def rows(data, page=0):
    """Kde v souboru TIFF (II) leží řádky seznamu značek: {značka: místo}."""
    at = struct.unpack('<I', data[4:8])[0]
    while True:
        n = struct.unpack('<H', data[at:at + 2])[0]
        if not page:
            return {struct.unpack('<H', data[i:i + 2])[0]: i for i in range(at + 2, at + 2 + 12 * n, 12)}
        at, page = struct.unpack('<I', data[at + 2 + 12 * n:at + 6 + 12 * n])[0], page - 1


@pytest.mark.parametrize('page, tag', [(0, 269), (1, 270)], ids=['jina_znacka', 'jina_strana'])
def test_text_spolecny_pro_vic_znacek_zustane_te_druhe(tmp_path, journal, page, tag):
    """Některé programy ukládají stejný text jednou. Místo po starém popisu se pak nesmí vynulovat."""
    path, more = str(tmp_path / 'a.tif'), {'tiffinfo': {269: 'Jméno'}, 'description': 'Stary popis'}
    tif(path, pages=2, **more)
    data = bytearray(raw(path))
    first, other = rows(data)[270], rows(data, page)[tag]
    data[other + 4:other + 12] = data[first + 4:first + 12]       # druhá značka ukazuje na stejné místo
    with open(path, 'wb') as fh:
        fh.write(data)

    def second():
        with Image.open(path) as im:
            im.seek(page)
            return im.tag_v2[tag]
    assert second() == 'Stary popis'
    for who in (WHO, 'Novy  popis', ''):
        write(path, who, journal=journal)
        assert second() == 'Stary popis' and read(path).who == ' '.join(who.split())
    for _ in range(3):
        journal.undo()
    assert raw(path) == bytes(data)


def test_stejne_dlouhy_popis_se_vejde_na_stare_misto(tmp_path, journal):
    path = str(tmp_path / 'a.tif')
    tif(path, description='Stary popis')
    before = raw(path)
    write(path, 'Jiny popis!', journal=journal)
    write(path, 'Novy  popis', journal=journal)
    write(path, 'Treti popis', '1974', journal=journal)
    assert b'Stary popis' not in raw(path) and b'Jiny popis' not in raw(path) and read(path).who == 'Treti popis'
    for _ in range(3):
        journal.undo()
    assert raw(path) == before


def test_opakovane_upravy_soubor_nenafukuji(photo):
    write(photo, WHO, '1974')
    sizes = set()
    for i in range(12):
        write(photo, f'{WHO} {i % 2}', ('1974', 'léto 1975')[i % 2])
        sizes.add(os.path.getsize(photo))
    assert len(sizes) <= 2 and read(photo).who == WHO + ' 1'


def test_bez_zmeny_se_nic_nezapise(photo, journal):
    write(photo, WHO, 'léto 1974')
    before = raw(photo)
    assert write(photo, '  ' + WHO + ' ', 'léto  1974', journal) == [] and raw(photo) == before and not journal.entries


def test_zmena_popisu_necha_datum_z_fotaku(tmp_path):
    path = str(tmp_path / 'a.jpg')
    SAMPLES['fotak.jpg'](path)
    write(path, WHO)
    now = read(path)
    assert (now.who, now.when, now.camera) == (WHO, '', CAMERA)
    assert tags(path)['8769:9003'] == CAMERA and 'DateCreated' not in str(aidetect.read_blocks(path).xmp)


def test_smazane_datum_vrati_datum_z_fotaku(tmp_path):
    path = str(tmp_path / 'a.jpg')
    SAMPLES['fotak.jpg'](path)
    write(path, WHO, '1974')
    assert (read(path).when, read(path).camera) == ('1974', '')
    write(path, WHO, '')
    assert (read(path).when, read(path).camera) == ('', CAMERA)


def test_datum_ze_skeneru_se_nevrati_jako_datum_fotky(tmp_path):
    """Sken nemá expozici ani clonu: smazané datum fotky nesmí nahradit den skenování."""
    path = str(tmp_path / 'a.jpg')
    picture().save(path, exif=camera(shot=False))
    write(path, WHO, '1974')
    assert tags(path)['8769:9004'] == CAMERA, 'okamžik skenu se ztratil'
    write(path, WHO, '')
    assert (read(path).when, read(path).camera) == ('', '') and '8769:9003' not in tags(path)


def test_smazani_popisu_i_data(photo):
    write(photo, WHO, 'léto 1974')
    write(photo)
    assert read(photo).empty and read(photo).text == ''
    for coded in (WHO.encode(), WHO.encode('utf-16-le')):
        assert coded not in raw(photo)


# ---------- údaje od jiných programů ----------
def iptc(*fields, mark=True):
    """Blok Photoshopu v JPEG: rozlišení, IPTC a jeho otisk."""
    text = b''.join(b'\x1c\x02' + bytes([n]) + struct.pack('>H', len(t)) + t for n, t in fields)
    parts = [(0x03ED, b'\1,\0\0\0\1\0\1' * 2), (0x0404, text)] + ([(0x0425, hashlib.md5(text).digest())] if mark else [])
    body = iim.HEAD + b''.join(b'8BIM' + struct.pack('>HHI', number, 0, len(d)) + d + bytes(len(d) % 2) for number, d in parts)
    return b'\xff\xed' + struct.pack('>H', len(body) + 2) + body


def everywhere(path, **more):
    """Starý popis na všech místech, kam ho programy píšou."""
    ex = Image.Exif()
    ex[0x010E], ex[0x9C9B], ex[0x9C9C] = photoinfo.utf8(OLD), OLD.encode('utf-16-le') + b'\0\0', OLD.encode('utf-16-le') + b'\0\0'
    ex.get_ifd(0x8769)[0x9286] = b'UNICODE\0' + OLD.encode('utf-16-le')
    inside = ALT.format(OLD) + ALT.replace('description', 'title').format(OLD) + f'<acdsee:caption>{OLD}</acdsee:caption>'
    picture().save(path, exif=photoinfo.exif_bytes(ex), xmp=xmp(inside), comment=OLD.encode(),
                   extra=iptc((105, b'Titulek'), (120, OLD.encode()), (25, b'rodina')), **more)


def test_stary_popis_nezustane_nikde(tmp_path, journal):
    path = str(tmp_path / 'a.jpg')
    everywhere(path)
    keys = [*popisfotky.KEYS, '{http://purl.org/dc/elements/1.1/}title']
    before = inplace.get(path, keys)
    assert read(path).who == OLD and raw(path).count(OLD.encode()) >= 6
    write(path, WHO, journal=journal)
    for coded in (OLD.encode(), OLD.encode('utf-16-le'), OLD.encode('cp1250')):
        assert coded not in raw(path)
    x = xmpmeta.about(aidetect.read_blocks(path).xmp[0])
    assert read(path).who == x.text == x.title == WHO
    with Image.open(path) as im:
        assert photoinfo.iptc(im).get(105) == ['Titulek'] and photoinfo.iptc(im).get(25) == ['rodina'] and 120 not in photoinfo.iptc(im)
        assert b'Grandpa' in im.info['xmp'], 'anglický překlad popisu se ztratil'
    journal.undo()
    assert inplace.get(path, keys) == before and read(path).who == OLD


def test_nazev_a_komentar_ktere_rikaji_neco_jineho_zustanou(tmp_path):
    path = str(tmp_path / 'a.jpg')
    ex = Image.Exif()
    ex[0x010E], ex[0x9C9B], ex[0x9C9C] = photoinfo.utf8(OLD), 'Album 3'.encode('utf-16-le'), 'Půjčil Karel'.encode('utf-16-le')
    picture().save(path, exif=photoinfo.exif_bytes(ex), comment='Naskenoval Petr'.encode(), extra=iptc((120, 'Popisek novin'.encode())))
    write(path, WHO)
    with Image.open(path) as im:
        found = popis.read(im)
        assert (found.text, found.title, found.comment) == (WHO, 'Album 3', 'Půjčil Karel')
        assert im.info['comment'] == 'Naskenoval Petr'.encode() and photoinfo.iptc(im)[120] == ['Popisek novin']


@pytest.mark.parametrize('mark', [True, False], ids=['s_otiskem', 'bez_otisku'])
def test_iptc_datum_a_otisk(tmp_path, journal, mark):
    """Programy Adobe dávají přednost IPTC, když nesedí jeho otisk: po změně se musí přepočítat, cizí zdroje zůstat."""
    path = str(tmp_path / 'a.jpg')
    picture().save(path, extra=iptc((55, b'20190101'), (60, b'101010+0100'), (120, b'Popisek'), mark=mark))
    before = raw(path)
    write(path, 'Popisek', '1974', journal)
    text, stamp = iim.of(xmpmeta.jpeg_segments(raw(path))[0])
    assert [f for _, f, _, _ in iim.items(text)[0]] == [120] and stamp == (hashlib.md5(text).digest() if mark else None)
    assert b'8BIM\x03\xed' in raw(path)
    journal.undo()
    assert raw(path) == before


def test_iptc_v_tiff_jako_cela_cisla(tmp_path, journal):
    """Photoshop zapisuje IPTC v TIFF jako čtyřbajtová čísla: po ubrání popisku se délka musí zarovnat, jinak zmizí konec."""
    path = str(tmp_path / 'a.tif')
    tif(path)
    text = b''.join(b'\x1c\x02' + bytes([n]) + struct.pack('>H', len(t)) + t for n, t in ((120, OLD.encode()), (105, b'Titulek')))
    inplace.put(path, {popisfotky.IPTC_TIFF: [4, (text + bytes(-len(text) % 4)).hex()]})
    with open(path, 'ab') as fh:
        fh.write(bytes(4))                                        # aby to nebyl vlastní přípisek programu
    before = raw(path)
    assert read(path).who == OLD
    write(path, WHO, journal=journal)
    with Image.open(path) as im:
        assert photoinfo.iptc(im).get(105) == ['Titulek'] and 120 not in photoinfo.iptc(im)
    journal.undo()
    assert raw(path) == before


@pytest.mark.parametrize('text', ['ImageJ=1.53k\nimages=3\nslices=3\n', '<?xml version="1.0"?><OME xmlns="x"/>', '{"shape": [3, 90, 120]}'],
                         ids=['imagej', 'ome', 'tifffile'])
def test_udaje_mikroskopu_v_popisu_tiff_zustanou(tmp_path, text):
    path = str(tmp_path / 'a.tif')
    tif(path, description=text)
    assert read(path).empty
    write(path, WHO, '1974')
    with Image.open(path) as im:
        assert im.tag_v2[270].strip('\0') == text.strip('\0') and popis.read(im).text == WHO + ', 1974'


def test_udaje_za_obrazem_png(tmp_path):
    path = str(tmp_path / 'a.png')
    png(path, late=True)
    assert (read(path).who, read(path).when) == (OLD, '1960')
    write(path, WHO, '1974')
    assert raw(path).count(xmpmeta.PNG_KEY) == 1 and read(path).when == '1974'
    assert opened(path)[0] == WHO + ', 1974'


CREATED = ' xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:CreateDate="2026-12-25T10:00:00+01:00"'


def more_dates(path, attrs=CREATED, time=b'2026:12:25 10:00:00', kind=b'tEXt'):
    """PNG, do kterého datum zapsaly i jiné programy: do textu Creation Time a do XMP. Za koncem obrázku má cizí bajty."""
    png(path)
    data = raw(path)
    with open(path, 'wb') as fh:
        fh.write(data[:33] + xmpmeta.png_chunk(b'tEXt', b'Software\0skener') + xmpmeta.png_chunk(kind, b'Creation Time\0' + time)
                 + xmpmeta.png_chunk(b'iTXt', xmpmeta.PNG_KEY + b'\0\0\0\0\0' + xmp('', attrs)) + data[33:] + b'pridano')


def explorer(path):
    """Datum, které u PNG ukáže Průzkumník Windows (pořadí míst změřené v `test_pruzkumnik`)."""
    now = inplace.get(path, popisfotky.KEYS)
    text = bytes.fromhex(now['made'][0][1])[8:-4] if now['made'] else b''
    if re.fullmatch(rb'Creation Time\0\d{4}(:\d\d){2} \d\d(:\d\d){2}', text):
        return text[14:].decode()
    return popis.whole(next(filter(None, (xmpmeta.phrase(now[k]) for k in (popisfotky.CREATED, xmpmeta.SAID['taken']))), ''))


@pytest.mark.parametrize('more', [{}, {'attrs': ''}, {'time': b'Fri, 25 Dec 2026 10:00:00 GMT'}, {'kind': b'iTXt', 'time': b'\0\0\0\0002026'},
                                  {'attrs': CREATED + ' exif:DateTimeOriginal="2026-12-25T10:00:00"'}], ids=['vse', 'text', 'rfc', 'itxt', 'xmp'])
def test_png_s_datem_od_jineho_programu(tmp_path, journal, more):
    """Průzkumník dává v PNG přednost textu Creation Time a xmp:CreateDate: nové datum musí být i tam, jinak by dál ukazoval staré."""
    path = str(tmp_path / 'a.png')
    more_dates(path, **more)
    before = raw(path)
    write(path, '', 'léto 1974', journal)
    assert explorer(path) == '1974:07:01 12:00:00' and opened(path)[2] == '1974:07:01 12:00:00|1974'
    assert raw(path).endswith(b'pridano') and raw(path).count(b'Creation Time') == 1 and b'Software\0skener' in raw(path)
    if 'xmp:CreateDate' in more.get('attrs', CREATED):
        assert b'exif:DateTimeDigitized="2026-12-25T10:00:00' in raw(path)                     # kdy se skenovalo, se neztratí
    write(path, '', '24. 12. 1968', journal)
    assert explorer(path) == '1968:12:24 12:00:00' and raw(path).count(b'Creation Time') == 1
    write(path, '', '', journal)
    assert explorer(path) == '' and b'Creation Time' not in raw(path) and read(path).empty
    for _ in range(3):
        journal.undo()
    assert inplace.get(path, popisfotky.KEYS) == inplace.get(more_again(tmp_path, before), popisfotky.KEYS)
    order = [(kind, whole) for kind, whole in xmpmeta.png_chunks(raw(path)) if xmpmeta.PNG_KEY not in whole]
    assert order == [(kind, whole) for kind, whole in xmpmeta.png_chunks(before) if xmpmeta.PNG_KEY not in whole]


def more_again(folder, data):
    path = str(folder / 'puvodni.png')
    with open(path, 'wb') as fh:
        fh.write(data)
    return path


@pytest.mark.parametrize('who', [WHO, ''])
@pytest.mark.parametrize('ext', ['jpg', 'png', 'webp', 'tif'])
def test_popis_ktery_byl_jen_v_exif_zpet_vrati(tmp_path, journal, ext, who):
    """Starý popis se z EXIF maže a s ním někdy zmizí celý blok. Zpět ho musí založit znovu."""
    path, ex = str(tmp_path / f'a.{ext}'), Image.Exif()
    ex[0x010E] = photoinfo.utf8(OLD)
    picture().save(path, exif=ex)
    was = inplace.get(path, popisfotky.KEYS)
    assert read(path).who == OLD
    write(path, who, '', journal)
    after = inplace.get(path, popisfotky.KEYS)
    assert read(path).who == who and OLD.encode() not in raw(path)
    journal.undo()
    assert inplace.get(path, popisfotky.KEYS) == was and read(path).who == OLD
    journal.redo()
    assert inplace.get(path, popisfotky.KEYS) == after


@pytest.mark.parametrize('ext', ['png', 'webp'])
def test_exif_se_v_png_a_webp_nezaklada(tmp_path, ext):
    path = str(tmp_path / f'a.{ext}')
    picture().save(path)
    write(path, WHO, 'léto 1974')
    assert not inplace.get(path, ['block'])['block'] and opened(path)[0] == WHO + ', léto 1974'


def test_popis_a_datum_nezkazi_hodnoceni_a_stitky(photo):
    if '.tif' in photo:
        pytest.skip('TIFF má hodnocení v souboru .xmp')
    xmpmeta.write(photo, rating=4, label='Red', keywords=['rodina'])
    write(photo, WHO, '1974')
    assert xmpmeta.to_meta(xmpmeta.read(photo)) == (4, 'Red', ('rodina',))
    xmpmeta.write(photo, rating=2)
    assert (read(photo).who, read(photo).when) == (WHO, '1974')
    write(photo)
    assert xmpmeta.to_meta(xmpmeta.read(photo)) == (2, 'Red', ('rodina',))


# ---------- vedlejší soubor .xmp ----------
def test_format_bez_udaju_ma_popis_vedle(tmp_path, journal):
    path = str(tmp_path / 'a.bmp')
    picture().save(path)
    before, side = raw(path), str(tmp_path / 'a.xmp')
    assert not popisfotky.fits(path) and write(path, WHO, 'léto 1974', journal) == [side]
    assert raw(path) == before and (read(path).who, read(path).when) == (WHO, 'léto 1974')
    assert popis.taken_beside(path) == '1974:07:01 12:00:00|1974'
    journal.undo()
    assert not os.path.exists(side) and read(path).empty


@pytest.mark.parametrize('name, magic', [('a.nef', b'*\0'), ('a.orf', b'RO'), ('b.orf', b'RS'), ('a.rw2', b'U\0')])
def test_datum_snimku_raw(tmp_path, journal, name, magic):
    path = str(tmp_path / name)
    raw_photo(path, magic)
    before, e = raw(path), vfs.entry_for(path)
    assert imageio.probe(e) == {'taken': CAMERA} and read(path).camera == CAMERA
    assert dict(meta.gather(e))['Fotoaparát (EXIF)'] == [('Pořízeno', meta.fmt_taken(CAMERA))]
    assert popisfotky.lacks(e, read(path), 'who') and not popisfotky.lacks(e, read(path), 'when')
    side = xmpmeta.sidecar(path)
    assert write(path, WHO, '', journal) == [side] and (read(path).text, read(path).camera) == (WHO, CAMERA)
    assert write(path, WHO, 'léto 1974', journal) == [side] and (read(path).when, read(path).camera) == ('léto 1974', '')
    assert dict(meta.gather(e))['Popis'][1][1].startswith('1974') and 'Fotoaparát (EXIF)' not in dict(meta.gather(e))
    assert raw(path) == before, 'snímek RAW se změnil'
    journal.undo()
    journal.undo()
    assert not os.path.exists(side) and read(path).camera == CAMERA


@pytest.mark.parametrize('data', [b'', b'II*', b'II*\0\xff\xff\xff\xff', b'MM\0*\0\0\0\x08\0\x01', b'\0\0\0\x18ftypcrx \0\0\0\x01crx isom'])
def test_raw_bez_citelneho_data(tmp_path, data):
    path = tmp_path / 'a.nef'
    path.write_bytes(data)
    e = vfs.entry_for(str(path))
    assert imageio.probe(e) == {'taken': ''} and read(str(path)).empty and not popisfotky.lacks(e, read(str(path)), 'when')


def test_novy_soubor_vedle_nezakryje_hodnoceni_uvnitr(tmp_path):
    path = str(tmp_path / 'a.jpg')
    SAMPLES['fotak.jpg'](path)
    xmpmeta.write(path, rating=5, keywords=['Praha'])
    before = raw(path)
    assert write(path, WHO, '1974', mode='sidecar') == [str(tmp_path / 'a.xmp')] and raw(path) == before
    assert xmpmeta.to_meta(xmpmeta.read(path)) == (5, '', ('Praha',)) and read(path).who == WHO


def test_dosavadni_soubor_vedle_dostane_novy_popis_taky(tmp_path, journal):
    """Vedlejší soubor má při čtení přednost: kdyby v něm zůstal starý popis, program by ukazoval ten."""
    path, side = str(tmp_path / 'a.jpg'), str(tmp_path / 'a.xmp')
    SAMPLES['fotak.jpg'](path)
    with open(side, 'wb') as fh:
        fh.write(xmp(ALT.format(OLD), ' photoshop:DateCreated="1960"'))
    before = raw(side)
    assert (read(path).who, read(path).when) == (OLD, '1960')
    assert write(path, WHO, '1974', journal) == [path, side]
    assert (read(path).who, read(path).when) == (WHO, '1974')
    os.rename(side, side + '.pryc')
    assert (read(path).who, read(path).when) == (WHO, '1974')
    os.rename(side + '.pryc', side)
    journal.undo()
    assert raw(side) == before and read(path).who == OLD


def test_soubor_vedle_jen_s_hodnocenim_se_nemeni(tmp_path):
    path, side = str(tmp_path / 'a.jpg'), str(tmp_path / 'a.xmp')
    SAMPLES['fotak.jpg'](path)
    xmpmeta.write(path, rating=3, mode='sidecar')
    before = raw(side)
    assert write(path, WHO, '1974') == [path] and raw(side) == before and read(path).who == WHO


def test_poskozena_stavba_souboru(tmp_path):
    """Do souboru, kterému program nerozumí, se nesahá a popis jde vedle."""
    path = str(tmp_path / 'a.tif')
    tif(path)
    data = raw(path)
    with open(path, 'wb') as fh:
        fh.write(data[:4] + struct.pack('<I', len(data) + 1000) + data[8:])
    before = raw(path)
    assert write(path, WHO, '1974') == [str(tmp_path / 'a.xmp')] and raw(path) == before and read(path).who == WHO


def test_prilis_velke_udaje_jdou_vedle(tmp_path):
    path = str(tmp_path / 'a.jpg')
    ex = Image.Exif()
    ex.get_ifd(0x8769)[0x927C] = bytes(65300)
    picture().save(path, exif=ex.tobytes())
    before = raw(path)
    assert write(path, 'x' * 400, '1974') == [str(tmp_path / 'a.xmp')] and raw(path) == before and read(path).when == '1974'


# ---------- cizí změna mezi zápisem a Zpět ----------
def test_zpet_pozna_cizi_zmenu(tmp_path, journal):
    path = str(tmp_path / 'a.jpg')
    SAMPLES['fotak.jpg'](path)
    write(path, WHO, '1974', journal)
    picture().save(path)
    with pytest.raises(filejournal.ConflictError):
        journal.undo()


# ---------- rozdělení textu do políček ----------
@pytest.mark.parametrize('who, when', [
    (WHO, 'léto 1974'), (WHO, '1974'), (WHO, ''), ('', 'léto 1974'), ('', '1974'), (WHO, '24. 12. 1968'), (WHO, 'červenec 1974'),
    ('Praha, Karlův most', 'asi 1974'), ('Babička, děda, Karel', 'konec 60. let'), ('Vánoce 1968 u babičky', '1968'), (WHO, 'za války'),
    ('Třída 3. B, 1974', '1974'), ('Svatba 5. 6. 1948', '5. 6. 1948'), ('Karel, 1974', ''), ('', '24. 12. 1968'),
])
def test_policka_po_ulozeni_a_precteni(tmp_path, who, when):
    """Znovu otevřená fotka má v políčkách totéž, nebo aspoň totéž znamená: stejný popis i datum v souboru."""
    path = str(tmp_path / 'a.jpg')
    picture().save(path)
    write(path, who, when)
    now, before = read(path), raw(path)
    assert popis.caption(now.who, now.when) == popis.caption(who, when)
    if popis.when(when)[0] is not None:
        assert popis.when(now.when)[0].iso == popis.when(when)[0].iso
    assert popisfotky.write(path, now, now.who, now.when) == [] and raw(path) == before
