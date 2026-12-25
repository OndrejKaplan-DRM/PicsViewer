"""Popis a datum fotky: rozpoznání českých zápisů data, co se zapíše do souboru a co se z něj zase přečte."""
import datetime
import io
import struct

import pytest
from PIL import Image, PngImagePlugin

from picsviewer.core import imageio, meta, oldphoto, photoinfo, popis, vfs, xmpmeta

DNES = datetime.date(2026, 12, 25)
TEXT = 'Děda Žák u řeky'


@pytest.mark.parametrize('text, iso, place', [
    ('1974', '1974', '1. 1. 1974'), ('asi 1950', '1950', '1. 1. 1950'), ('1974?', '1974', '1. 1. 1974'), ('kolem r. 1932', '1932', '1. 1. 1932'),
    ('24. 12. 1968', '1968-12-24', '24. 12. 1968'), ('24.12.1968', '1968-12-24', '24. 12. 1968'), ('24/12/1968', '1968-12-24', '24. 12. 1968'),
    ('24.12.68', '1968-12-24', '24. 12. 1968'), ('1968-12-24', '1968-12-24', '24. 12. 1968'), ('24. prosince 1968', '1968-12-24', '24. 12. 1968'),
    ('Štědrý den 24. 12. 1968', '1968-12-24', '24. 12. 1968'), ('5. července 74', '1974-07-05', '5. 7. 1974'),
    ('15 července 74', '1974-07-15', '15. 7. 1974'), ('neděle 7. 7. 1974', '1974-07-07', '7. 7. 1974'),
    ('červenec 1974', '1974-07', '1. 7. 1974'), ('v červenci 1974', '1974-07', '1. 7. 1974'), ('červen 1974', '1974-06', '1. 6. 1974'),
    ('ČERVNA 1974', '1974-06', '1. 6. 1974'), ('září 1939', '1939-09', '1. 9. 1939'), ('1974 květen', '1974-05', '1. 5. 1974'),
    ('7/1974', '1974-07', '1. 7. 1974'), ('7. 1974', '1974-07', '1. 7. 1974'), ('07.1974', '1974-07', '1. 7. 1974'), ('7/74', '1974-07', '1. 7. 1974'),
    ('1974-07', '1974-07', '1. 7. 1974'), ('léto 1974', '1974', '1. 7. 1974'), ('v létě 1974', '1974', '1. 7. 1974'), ('léto 74', '1974', '1. 7. 1974'),
    ("léto '74", '1974', '1. 7. 1974'), ('jaro 1950', '1950', '1. 4. 1950'), ('na podzim 1950', '1950', '1. 10. 1950'), ('zima 1950', '1950', '1. 1. 1950'),
    ('prázdniny 1981', '1981', '1. 7. 1981'), ('Vánoce 1968', '1968-12', '24. 12. 1968'), ('o Vánocích 1968', '1968-12', '24. 12. 1968'),
    ('Silvestr 1970', '1970-12', '31. 12. 1970'), ('50. léta', '1950', '1. 1. 1950'), ('padesátá léta', '1950', '1. 1. 1950'),
    ('léta padesátá', '1950', '1. 1. 1950'), ('v 30. letech', '1930', '1. 1. 1930'), ('začátek 60. let', '1960', '1. 1. 1960'),
    ('konec šedesátých let', '1968', '1. 1. 1968'), ('polovina 80. let', '1985', '1. 1. 1985'), ('50. léta, asi 1955', '1955', '1. 1. 1955'),
    ('1950-55', '1950', '1. 1. 1950'), ('1950–1955', '1950', '1. 1. 1950'), ('mezi 1950 a 1955', '1950', '1. 1. 1950'), ('před 1914', '1914', '1. 1. 1914'),
    ('1.–15. 7. 1974', '1974-07', '1. 7. 1974'), ('30. 6. - 14. 7. 1974', '1974', '30. 6. 1974'), ('30. 12. 1973 - 2. 1. 1974', '1973', '30. 12. 1973'),
    ('oslava 40 let 1988', '1988', '1. 1. 1988'), ('letadlo 1974', '1974', '1. 1. 1974'), ('29. 2. 1968', '1968-02-29', '29. 2. 1968'),
])
def test_datum(text, iso, place):
    w, why = popis.when(text, DNES)
    assert w is not None, why
    assert (w.iso, w.czech) == (iso, place)
    assert w.exif == datetime.datetime.strptime(place, '%d. %m. %Y').strftime('%Y:%m:%d 12:00:00')


@pytest.mark.parametrize('text, why', [
    ('', ''), ('   ', ''), ('babička', 'Rok z toho není poznat.'), ('léto', 'Rok z toho není poznat.'), ('24. 12.', 'Rok z toho není poznat.'),
    ('31. 2. 1970', 'Takové datum v kalendáři není.'), ('29. 2. 1970', 'Takové datum v kalendáři není.'), ('24. 13. 1970', 'Takové datum v kalendáři není.'),
    ('24. 12. 2030', 'To datum teprve bude.'), ('2031', 'To datum teprve bude.'), ('1803', 'Tehdy ještě fotky nebyly.'),
    ('léto 05', 'Rok napište čtyřmi číslicemi.'), ('24.12.05', 'Rok napište čtyřmi číslicemi.'),
])
def test_nerozpoznane_datum(text, why):
    assert popis.when(text, DNES) == (None, why)


@pytest.mark.parametrize('who, text, out', [
    ('Děda Karel u řeky', '', 'Děda Karel u řeky'), ('', 'léto 1974', 'léto 1974'), ('Děda', 'léto 1974', 'Děda, léto 1974'),
    ('Děda', '24. 12. 1968', 'Děda'), ('Děda', 'Štědrý den 24. 12. 1968', 'Děda, Štědrý den 24. 12. 1968'), ('Děda', 'nevím', 'Děda, nevím'),
    ('Děda', '1974', 'Děda, 1974'), ('Vánoce 1968 u babičky', '1968', 'Vánoce 1968 u babičky'), ('  Děda\tKarel\n', ' asi  1950 ', 'Děda Karel, asi 1950'),
    ('', '24. 12. 1968', ''), ('', '', ''),
])
def test_popis_do_souboru(who, text, out):
    assert popis.caption(who, text) == out


# ---------- co je v uloženém souboru ----------
@pytest.mark.parametrize('fmt', oldphoto.FORMATY)
@pytest.mark.parametrize('who, text, about, sure, taken', [
    (TEXT, 'léto 1974', TEXT + ', léto 1974', '1974', '1974:07:01 12:00:00|1974'),
    (TEXT, '24. 12. 1968', TEXT, '24. 12. 1968', '1968:12:24 12:00:00|24. 12. 1968'),
    ('<A> & „B“ 日本', 'červenec 1974', '<A> & „B“ 日本, červenec 1974', 'červenec 1974', '1974:07:01 12:00:00|červenec 1974'),
    (TEXT, '', TEXT, '', ''), ('', '', '', '', ''), (TEXT, 'za války', TEXT + ', za války', '', ''),
])
def test_ulozeny_soubor(tmp_path, fmt, who, text, about, sure, taken):
    path = str(tmp_path / ('foto.' + oldphoto.FORMATY[fmt][1]))
    scan = Image.new('RGB', (300, 200), '#c8b090')
    scan.info['dpi'] = (300, 300)
    oldphoto.save(scan.copy(), path, fmt, scan, popis.facts(who, text, '2026:12:25 10:00:00', fmt))
    with Image.open(path) as im:
        assert popis.read(im) == popis.Found(about, sure) and imageio.exif_taken(im) == taken
        ex = photoinfo.exif_of(im)
        part = ex.get_ifd(photoinfo.EXIF_IFD)
        said = '' if fmt == 'png' else about                       # v PNG je popis jen v XMP, viz test_png_zmeneny_v_pruzkumniku
        assert photoinfo.text(ex.get(0x010E)) == said and photoinfo.text(ex.get(0x9C9B), 0x9C9B) == said
        assert part.get(0x9004) == ('2026:12:25 10:00:00' if taken else None)      # samotné datum skenu by vypadalo jako datum fotky
        assert round(im.info['dpi'][0]) == 300
    if about:                                                      # hodnocení se zapíše vedle popisu, ne místo něj
        xmpmeta.write(path, rating=4)
        with Image.open(path) as im:
            assert popis.read(im) == popis.Found(about, sure)
        assert xmpmeta.read(path).rating == 4


# ---------- popisy od jiných programů ----------
def picture(fmt='JPEG', **save):
    b = io.BytesIO()
    Image.new('RGB', (40, 30), 'white').save(b, fmt, **save)
    b.seek(0)
    return Image.open(b)


def exif(tag, value, part=0):
    ex = Image.Exif()
    (ex.get_ifd(part) if part else ex)[tag] = photoinfo._Raw(value.decode('latin-1')) if isinstance(value, bytes) and tag == 0x010E else value
    return {'exif': ex.tobytes()}


def xmp(inside, attrs=''):
    return (f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="{xmpmeta.RDF}"><rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/" '
            f'xmlns:acdsee="http://ns.acdsee.com/iptc/1.0/" xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" '
            f'xmlns:exif="http://ns.adobe.com/exif/1.0/"{attrs}>{inside}</rdf:Description>'
            '</rdf:RDF></x:xmpmeta>').encode()


def iptc(text):
    field = b'\x1c\x02\x78' + struct.pack('>H', len(text)) + text
    block = b'8BIM\x04\x04\0\0' + struct.pack('>I', len(field)) + field + b'\0' * (len(field) % 2)
    return b'Photoshop 3.0\0' + block


ALT = '<dc:description><rdf:Alt><rdf:li xml:lang="en">Grandpa</rdf:li><rdf:li xml:lang="x-default">{}</rdf:li></rdf:Alt></dc:description>'
WAYS = {
    'xmp': {'xmp': xmp(ALT.format(TEXT))}, 'acdsee': {'xmp': xmp(f'<acdsee:caption>{TEXT}</acdsee:caption>')},
    'acdsee_atribut': {'xmp': xmp('', f' acdsee:caption="{TEXT}"')},
    'utf8': exif(0x010E, TEXT.encode()), 'cp1250': exif(0x010E, TEXT.encode('cp1250')), 'nazev': exif(0x9C9B, TEXT.encode('utf-16-le') + b'\0\0'),
    'komentar': exif(0x9C9C, TEXT.encode('utf-16-le')), 'uzivatelsky_le': exif(0x9286, b'UNICODE\0' + TEXT.encode('utf-16-le'), 0x8769),
    'uzivatelsky_be': exif(0x9286, b'UNICODE\0' + TEXT.encode('utf-16-be'), 0x8769), 'uzivatelsky': exif(0x9286, bytes(8) + TEXT.encode(), 0x8769),
    'iptc': {'extra': b'\xff\xed' + struct.pack('>H', len(iptc(TEXT.encode())) + 2) + iptc(TEXT.encode())},
    'jpeg_komentar': {'comment': TEXT.encode('cp1250')},
}


@pytest.mark.parametrize('way', WAYS)
def test_popis_jineho_programu(way):
    assert popis.read(picture(**WAYS[way])) == popis.Found(TEXT)


@pytest.mark.parametrize('junk', [exif(0x010E, b'OLYMPUS DIGITAL CAMERA         '), exif(0x010E, b'SONY DSC'), {'comment': b'CREATOR: gd-jpeg v1.0, quality = 90'},
                                  exif(0x9286, b'ASCII\0\0\0' + bytes(60), 0x8769), exif(0x9286, bytes(range(1, 60)), 0x8769), {}])
def test_co_napsal_fotak_neni_popis(junk):
    assert popis.read(picture(**junk)) == popis.Found()


# Co ve Windows udělá s XMP úprava ve vlastnostech souboru (Podrobnosti): opsáno ze skutečného výsledku, viz test_pruzkumnik.py
NEW, SUMMER, OTHER = '<{0}><rdf:Alt><rdf:li xml:lang="x-default">{1}</rdf:li></rdf:Alt> </{0}>', '1974-07-01T12:00:00', '1980-05-06T10:11:12'
EXPLORER = {
    'nazev': (SUMMER, NEW.format('dc:title', 'Nový'), popis.Found('Nový', '1974')), 'bez_nazvu': (SUMMER, '', popis.Found('', '1974')),
    'datum': (OTHER, ALT.format(TEXT), popis.Found(TEXT, moved='1980:05:06 10:11:12')),
    'komentar': (SUMMER, ALT.format(TEXT) + NEW.format('exif:UserComment', 'Půjčil Karel'), popis.Found(TEXT, '1974', comment='Půjčil Karel')),
}


@pytest.mark.parametrize('what', EXPLORER)
def test_png_zmeneny_v_pruzkumniku(tmp_path, what):
    """EXIF v PNG Průzkumník nevidí ani nemění, proto v něm zůstává původní datum."""
    day, inside, found = EXPLORER[what]
    path, info = str(tmp_path / 'foto.png'), PngImagePlugin.PngInfo()
    info.add_itxt('XML:com.adobe.xmp', xmp(inside, f' photoshop:DateCreated="1974" exif:DateTimeOriginal="{day}"').decode())
    Image.new('RGB', (40, 30)).save(path, exif=popis.facts(TEXT, 'léto 1974', fmt='png')['exif'], pnginfo=info)
    with Image.open(path) as im:
        assert popis.read(im) == found and imageio.exif_taken(im) == (found.moved or '1974:07:01 12:00:00|1974')
        parts = dict(meta.gather(vfs.entry_for(path), None, im))
    shown = dict(parts.get('Popis', ()))
    assert shown.get('Text', '') == found.text and shown.get('Komentář', '') == found.comment
    assert shown['Datum'].startswith('06.05.1980 10:11' if found.moved else '1974 (den')
    assert 'Pořízeno' not in dict(parts.get('Fotoaparát (EXIF)', ()))


def test_nazev_z_pruzkumniku_plati_vic_nez_stary_popis():
    """PNG převedený z JPEG má popis i v EXIF. Průzkumník nový název zapíše jen do XMP a starý popis z něj odebere."""
    im = picture(exif=popis.facts(TEXT, '1974')['exif'], xmp=xmp(ALT.replace('description', 'title').format('Nový název')))
    assert popis.read(im).text == 'Nový název'


@pytest.mark.parametrize('attrs, day, taken', [
    (' photoshop:DateCreated="1974"', None, '1974|1974'), (' photoshop:DateCreated="1974-07"', None, '1974:07|červenec 1974'),
    (' exif:DateTimeOriginal="2024-05-01T10:20:30.55+02:00"', None, '2024:05:01 10:20:30'),
    (' exif:DateTimeOriginal="2024-05-01T10:20Z"', None, '2024:05:01 10:20:00'), (' exif:DateTimeOriginal="2024"', None, ''), ('', None, ''),
    (' exif:DateTimeOriginal="2024-05-01T10:20:30"', '2020:01:01 08:00:00', '2020:01:01 08:00:00'),
])
def test_datum_jen_v_xmp(attrs, day, taken):
    """Fotka z Lightroomu nebo skener bez EXIF; u JPEG platí EXIF, protože ten mění i Průzkumník."""
    more = {'exif': exif(0x9003, day, 0x8769)['exif']} if day else {}
    im = picture(xmp=xmp('', attrs), **more)
    assert imageio.exif_taken(im) == taken and (meta.fmt_taken(taken) == '') == (not taken)


def test_nazev_i_komentar_z_pruzkumniku():
    ex = Image.Exif()
    ex[0x9C9B], ex[0x9C9C] = 'Jiný název'.encode('utf-16-le'), 'Půjčil Karel'.encode('utf-16-le')
    im = picture(exif=photoinfo.exif_bytes(ex), xmp=xmp(ALT.format(TEXT)))
    assert popis.read(im) == popis.Found(TEXT, title='Jiný název', comment='Půjčil Karel')


@pytest.mark.parametrize('created, taken, sure', [
    ('1974', '1974:07:01 12:00:00', '1974'), ('1974-07', '1974:07:01 12:00:00', 'červenec 1974'), ('1974-07-15', '1974:07:15 12:00:00', '15. 7. 1974'),
    ('1974', '', '1974'), ('1974', '1975:07:01 12:00:00', ''), ('1974-07', '1974:08:01 12:00:00', ''), ('1974', '1974:07:01 14:31:05', ''),
    ('2024-05-01T10:20:30', '2024:05:01 10:20:30', ''), ('', '2024:05:01 12:00:00', ''), ('1974-13', '', ''), ('pátek', '', ''),
])
def test_co_je_z_data_znamo(created, taken, sure):
    """Když datum v EXIF mezitím někdo opravil, platí to z EXIF."""
    assert popis.known(created, taken) == sure


def test_karta_a_seznam(tmp_path):
    path = str(tmp_path / 'foto.jpg')
    ex = Image.Exif()
    ex[0x013B], ex[0x9C9D] = photoinfo.utf8('Jiří Dvořák'), 'Jiří'.encode('utf-16-le')
    ex.get_ifd(0x8769)[0x9101], ex.get_ifd(0x8769)[0x927C] = b'\1\2\3\0', b'x' * 50
    ex.get_ifd(0x8769)[0x9003] = '1974:07:01 12:00:00'
    picture(exif=photoinfo.exif_bytes(ex), xmp=xmp(ALT.format(TEXT), ' photoshop:DateCreated="1974"')).save(path, exif=photoinfo.exif_bytes(ex), comment='ů'.encode(),
                                                                                                              xmp=xmp(ALT.format(TEXT), ' photoshop:DateCreated="1974"'))
    with Image.open(path) as im:
        parts = dict(meta.gather(vfs.entry_for(path), None, im))
        assert meta.fmt_taken(imageio.exif_taken(im)) == '1974'
    assert parts['Popis'] == [('Text', TEXT), ('Datum', '1974 (den není známý, fotka se řadí jako 1. 7. 1974)')]
    assert parts['Fotoaparát (EXIF)'] == [('Autor', 'Jiří Dvořák')]
    every = dict(parts['Všechny značky EXIF'])
    assert every['ComponentsConfiguration'] == '1 2 3 0' and every['XPAuthor'] == 'Jiří' and every['DateTimeOriginal'] == '01.07.1974 12:00:00'
    assert dict(parts['Další metadata'])['Komentář'] == 'ů'


def test_popis_z_vedlejsiho_xmp(tmp_path):
    path = tmp_path / 'foto.bmp'
    Image.new('RGB', (40, 30)).save(path)
    with Image.open(path) as im:
        assert 'Popis' not in dict(meta.gather(vfs.entry_for(str(path)), None, im))
        (tmp_path / 'foto.xmp').write_bytes(xmp(ALT.format(TEXT)))
        assert dict(meta.gather(vfs.entry_for(str(path)), None, im))['Popis'] == [('Text', TEXT)]


@pytest.mark.parametrize('taken, shown', [('2024:12:24 18:05:09', '24.12.2024 18:05'), ('1974:07:01 12:00:00|červenec 1974', 'červenec 1974'), ('', ''), ('1974', '1974')])
def test_datum_v_seznamu(taken, shown):
    assert meta.fmt_taken(taken) == shown


def test_nove_ramecky_prevezmou_popisy():
    a, b = oldphoto.box(0, 0, 100, 100), oldphoto.box(200, 0, 300, 100)
    old = [oldphoto.replace(a, who='A'), oldphoto.replace(oldphoto.box(195, 5, 305, 95), when='1974')]
    new = oldphoto.described((a, b, oldphoto.box(400, 0, 500, 100)), old)
    assert [(f.who, f.when) for f in new] == [('A', ''), ('', '1974'), ('', '')] and [f.place for f in new[:2]] == [a.place, b.place]
