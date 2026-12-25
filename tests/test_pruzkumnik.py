"""Popis a datum staré fotky v Průzkumníku Windows: co z nich ukáže, a že PicsViewer vidí, co se změnilo tam.

Údaje čte i zapisuje rozhraní IPropertyStore, stejné jako okno Vlastnosti → Podrobnosti. Jinde než ve Windows se test přeskočí;
co přesně tam vzniklo, hlídá všude `test_popis.test_png_zmeneny_v_pruzkumniku`.
"""
import ctypes
import datetime
import sys

import pytest
from PIL import Image

from picsviewer.core import imageio, oldphoto, popis, xmpmeta

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='Průzkumník Windows')
TEXT, START = 'Děda Žák u řeky, léto 1974', datetime.datetime(1601, 1, 1)
STRING, NUMBER, TIME, STRINGS = 31, 19, 64, 0x101F                # druhy hodnot PROPVARIANT


class Guid(ctypes.Structure):
    _fields_ = [('a', ctypes.c_uint32), ('b', ctypes.c_uint16 * 2), ('c', ctypes.c_ubyte * 8)]


class Key(ctypes.Structure):
    _fields_ = [('format', Guid), ('id', ctypes.c_uint32)]


class Value(ctypes.Structure):
    _fields_ = [('kind', ctypes.c_ushort), ('spare', ctypes.c_ushort * 3), ('a', ctypes.c_uint64), ('b', ctypes.c_uint64)]


STORE = Guid(0x886D8EEB, (0x8CF2, 0x4446), (0x8D, 0x02, 0xCD, 0xBA, 0x1D, 0xBD, 0xCF, 0x99))


class Properties:
    """Vlastnosti souboru: `p['Title']`, `p['Title'] = 'text'` (None = smazat), konec bloku `with` je zapíše."""

    def __init__(self, path, write=False):
        ctypes.OleDLL('ole32').CoInitialize(None)
        self.store, self.write, self.alive = ctypes.c_void_p(), write, []
        ctypes.OleDLL('shell32').SHGetPropertyStoreFromParsingName(ctypes.c_wchar_p(path), None, 2 if write else 0, ctypes.byref(STORE),
                                                                   ctypes.byref(self.store))

    def _call(self, index, *args, result=None):
        """Metoda rozhraní podle pořadí: 2 Release, 5 GetValue, 6 SetValue, 7 Commit."""
        table = ctypes.cast(ctypes.cast(self.store, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        method = ctypes.WINFUNCTYPE(result or ctypes.HRESULT, ctypes.c_void_p, *[ctypes.c_void_p] * len(args))(table[index])
        return method(self.store, *[ctypes.addressof(a) for a in args])

    def _key(self, name):
        key = Key()
        ctypes.OleDLL('propsys').PSGetPropertyKeyFromName(ctypes.c_wchar_p('System.' + name), ctypes.byref(key))
        return key

    def __getitem__(self, name):
        v = Value()
        self._call(5, self._key(name), v)
        if v.kind == TIME:
            return (START + datetime.timedelta(microseconds=v.a // 10)).strftime('%Y-%m-%d %H:%M:%S')
        if v.kind == STRINGS:
            return [ctypes.wstring_at(p) for p in ctypes.cast(v.b, ctypes.POINTER(ctypes.c_void_p))[:v.a & 0xFFFFFFFF]]
        return ctypes.wstring_at(v.a) if v.kind == STRING else v.a & 0xFFFFFFFF if v.kind == NUMBER else None

    def __setitem__(self, name, value):
        v = Value()
        if isinstance(value, str):
            self.alive.append(ctypes.create_unicode_buffer(value))
            v.kind, v.a = STRING, ctypes.addressof(self.alive[-1])
        elif isinstance(value, datetime.datetime):
            v.kind, v.a = TIME, int((value - START).total_seconds()) * 10_000_000
        elif value is not None:
            v.kind, v.a = NUMBER, value
        self._call(6, self._key(name), v)

    def __enter__(self):
        return self

    def __exit__(self, kind, *_rest):
        if self.write and kind is None:
            self._call(7)
        self._call(2, result=ctypes.c_ulong)


@pytest.fixture(params=list(oldphoto.FORMATY))
def photo(request, tmp_path):
    """Fotka uložená z okna Staré fotky."""
    scan = Image.new('RGB', (300, 200), '#c8b090')
    scan.info['dpi'] = (300, 300)
    path = str(tmp_path / ('foto.' + oldphoto.FORMATY[request.param][1]))
    return oldphoto.save(scan.copy(), path, request.param, scan, popis.facts('Děda Žák u řeky', 'léto 1974', '2026:12:25 10:00:00', request.param))


def seen(path):
    with Image.open(path) as im:
        return popis.read(im), imageio.exif_taken(im)


def test_pruzkumnik_ukaze_popis_i_datum(photo):
    with Properties(photo) as p:
        assert (p['Title'], p['Photo.DateTaken'], p['Rating']) == (TEXT, '1974-07-01 12:00:00', None)


def test_hodnoceni_z_programu_je_i_v_pruzkumniku(photo):
    if photo.endswith('.tif'):
        pytest.skip('do TIFF program nezapisuje, hodnocení je vedle v .xmp')
    xmpmeta.write(photo, rating=4, keywords=['rodina', 'Vánoce'])
    with Properties(photo) as p:
        assert (p['Title'], p['Photo.DateTaken'], p['Rating'], p['Keywords']) == (TEXT, '1974-07-01 12:00:00', 75, ['rodina', 'Vánoce'])


def test_zmena_v_pruzkumniku_je_videt_v_programu(photo):
    with Properties(photo, True) as p:
        p['Title'], p['Rating'], p['Comment'] = 'Nový název ěščř', 50, 'Půjčil Karel'
    found, taken = seen(photo)
    assert (found.text, found.sure, found.comment, taken) == ('Nový název ěščř', '1974', 'Půjčil Karel', '1974:07:01 12:00:00|1974')
    assert xmpmeta.read(photo).rating == 3
    with Properties(photo, True) as p:
        p['Photo.DateTaken'] = datetime.datetime(1980, 5, 6, 10, 11, 12)
    found, taken = seen(photo)
    assert (found.text, found.sure, taken) == ('Nový název ěščř', '', '1980:05:06 10:11:12')
    with Properties(photo, True) as p:
        p['Title'] = p['Comment'] = None
    assert seen(photo)[0].text == ''
