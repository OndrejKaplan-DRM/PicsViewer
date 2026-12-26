"""Dočasné měření: které textové značky PNG Průzkumník Windows čte, co má přednost a co při úpravě přepíše."""
import datetime
import struct
import sys

import pytest
from PIL import Image

from picsviewer.core import xmpmeta
from test_popis import ALT, xmp
from test_pruzkumnik import Properties

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='Průzkumník Windows')
ASK = ('Title', 'Subject', 'Comment', 'Author', 'Photo.DateTaken', 'ApplicationName', 'Rating', 'Keywords')


def text(key, value, kind='tEXt'):
    import zlib
    body = {'tEXt': b'\0' + value.encode('latin-1', 'replace'), 'zTXt': b'\0\0' + zlib.compress(value.encode('latin-1', 'replace')),
            'iTXt': b'\0\0\0\0\0' + value.encode()}[kind]
    return xmpmeta.png_chunk(kind.encode(), key.encode() + body)


def packet(attrs='', inner=''):
    return xmpmeta.png_chunk(b'iTXt', xmpmeta.PNG_KEY + b'\0\0\0\0\0' + xmp(inner, attrs))


DATE = '2001:02:03 04:05:06'
ORIG, CREATE = ' exif:DateTimeOriginal="1974-07-01T12:00:00"', ' xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:CreateDate="2002-03-04T05:06:07"'
CASES = {f'{kind} {key}': [text(key, value, kind)] for kind in ('tEXt', 'iTXt', 'zTXt') for key, value in (
    ('Title', 'nadpis'), ('Description', 'popis'), ('Comment', 'komentar'), ('Author', 'autor'), ('Software', 'program'), ('Creation Time', DATE),
    ('Subject', 'predmet'), ('Copyright', 'prava'))} | {
    'tEXt creation time (malá)': [text('creation time', DATE)],
    'tEXt Creation Time RFC': [text('Creation Time', 'Sat, 03 Feb 2001 04:05:06 GMT')],
    'tEXt Creation Time ISO': [text('Creation Time', '2001-02-03T04:05:06+01:00')],
    'tEXt date:create': [text('date:create', '2001-02-03T04:05:06+01:00')],
    'xmp CreateDate': [packet(CREATE)], 'xmp DateTimeOriginal': [packet(ORIG)], 'xmp obojí': [packet(ORIG + CREATE)], 'xmp obojí obráceně': [packet(CREATE + ORIG)],
    'xmp Digitized': [packet(' exif:DateTimeDigitized="2003-04-05T06:07:08"')], 'xmp Digitized + Original': [packet(ORIG + ' exif:DateTimeDigitized="2003-04-05T06:07:08"')],
    'xmp photoshop': [packet(' photoshop:DateCreated="1974-07-01"')],
    'čas + xmp obojí': [text('Creation Time', DATE), packet(ORIG + CREATE)],
    'iTXt čas + xmp': [text('Creation Time', DATE, 'iTXt'), packet(ORIG)],
    'Title + popis xmp': [text('Title', 'nadpis'), packet('', ALT.format('popis v xmp'))],
    'Description + popis xmp': [text('Description', 'popis'), packet('', ALT.format('popis v xmp'))],
    'Comment + popis xmp': [text('Comment', 'komentar'), packet('', ALT.format('popis v xmp'))],
    'iTXt Title + popis xmp': [text('Title', 'nadpis', 'iTXt'), packet('', ALT.format('popis v xmp'))],
    'všechno': [text('Title', 'nadpis'), text('Description', 'popis'), text('Comment', 'komentar'), text('Creation Time', DATE)],
}


def chunks(path):
    with open(path, 'rb') as fh:
        data = fh.read()
    i, out = 8, []
    while i + 8 <= len(data):
        n, kind = struct.unpack('>I4s', data[i:i + 8])
        if kind not in (b'IDAT', b'IHDR', b'IEND'):
            out.append((kind.decode(), data[i + 8:i + 8 + n][:900]))
        i += 12 + n
    return out


def show(path):
    out = {}
    with Properties(path) as p:
        for name in ASK:
            try:
                v = p[name]
            except OSError as ex:
                v = f'chyba {ex}'
            if v is not None:
                out[name] = v
    return out


def test_mereni(tmp_path):
    for i, (name, more) in enumerate(CASES.items()):
        path = str(tmp_path / f'{i}.png')
        Image.new('RGB', (90, 60), '#c8b090').save(path)
        with open(path, 'rb') as fh:
            data = fh.read()
        with open(path, 'wb') as fh:
            fh.write(data[:33] + b''.join(more) + data[33:])
        print('MERENI', name, '=>', show(path))
    for name in ('všechno', 'čas + xmp obojí', 'tEXt Creation Time', 'iTXt Creation Time', 'xmp CreateDate', 'xmp obojí', 'Title + popis xmp'):
        path = str(tmp_path / f'{list(CASES).index(name)}.png')
        try:
            with Properties(path, True) as p:
                p['Title'], p['Photo.DateTaken'] = 'z pruzkumniku', datetime.datetime(1980, 5, 6, 10, 11, 12)
        except OSError as ex:
            print('UPRAVA', name, 'chyba', ex)
            continue
        print('UPRAVA', name, '=>', show(path), chunks(path))
