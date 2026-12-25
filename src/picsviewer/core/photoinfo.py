"""Údaje fotky, které by se při uložení ztratily: texty EXIF s háčky, údaje v TIFF, texty PNG a popisek IPTC.

Pillow píše texty EXIF jen v ASCII (z „Jiří Žák“ zbudou otazníky), značky TIFF zahodí už při kopii obrázku, do TIFF
s kompresí neumí zapsat vnořené části EXIF a GPS (skončí chybou) a texty PNG ani IPTC do nového souboru nedá.
`attach` proto údaje přibalí k vykreslenému obrázku, `saveimg` je zapíše a `add_ifds` doplní EXIF a GPS do hotového TIFF.
"""
import struct

from PIL import Image
from PIL.TiffImagePlugin import ImageFileDirectory_v2

EXIF_IFD, GPS_IFD, INTEROP, XMP, IPTC, USER_COMMENT = 0x8769, 0x8825, 0xA005, 0x02BC, 0x83BB, 0x9286
# popisné značky TIFF: název, popis, výrobce, přístroj, natočení, strana, program, datum, autor, počítač, práva,
# hvězdičky a texty z Průzkumníku (0x4746, 0x4749, 0x9C9B až 0x9C9F), IPTC
TIFF_TAGS = (0x010D, 0x010E, 0x010F, 0x0110, 0x0112, 0x011D, 0x0131, 0x0132, 0x013B, 0x013C, 0x8298,
             0x4746, 0x4749, 0x9C9B, 0x9C9C, 0x9C9D, 0x9C9E, 0x9C9F, IPTC)
XMP_TEXT = 'XML:com.adobe.xmp'
KEEP = ('tiff_exif', 'png_texts', 'iptc')      # klíče v Image.info, které jdou s obrázkem i přes úpravy
FACTS = KEEP + ('exif', 'xmp', XMP_TEXT)       # všechno, co o fotce říká soubor a s obrazem to nesouvisí


class _Raw(str):
    """Text EXIF, který se zapíše bajt po bajtu tak, jak byl přečtený (Pillow ho čte jako latin-1)."""

    def encode(self, *_args):
        try:
            return str.encode(self, 'latin-1')
        except UnicodeEncodeError:
            return str.encode(self, 'utf-8')


def _raw(tags):
    return {k: _Raw(v) if isinstance(v, str) else v for k, v in tags.items()}


def utf8(text):
    """Text pro značku EXIF, zapíše se v UTF-8."""
    return _Raw(text.encode('utf-8', 'ignore').decode('latin-1'))


def text(value, tag=0):
    """Text ze značky EXIF nebo IPTC, jak ho kdo napsal: UTF-8, značky Průzkumníka UTF-16, starší programy česká stránka Windows."""
    if isinstance(value, str):
        try:
            value = value.encode('latin-1')
        except UnicodeEncodeError:                        # už je to hotový text
            return value.strip('\0 ')
    if not isinstance(value, bytes):
        return '' if value is None else str(value)
    if 0x9C9B <= tag <= 0x9C9F:
        return value.decode('utf-16-le', 'replace').split('\0')[0].strip()
    if tag == USER_COMMENT and value[:8] in (b'UNICODE\0', b'ASCII\0\0\0', bytes(8)):
        kind, value = value[:7], value[8:]
        if kind == b'UNICODE':                             # pořadí bajtů si každý program volí sám
            high_first = value[::2].count(0) > value[1::2].count(0)
            return value.decode('utf-16-be' if high_first else 'utf-16-le', 'replace').strip('\0 ')
    try:
        return value.decode('utf-8').strip('\0 ')
    except UnicodeDecodeError:
        return value.decode('cp1250', 'replace').strip('\0 ')


def iptc(im):
    """Údaje IPTC otevřeného souboru JPEG nebo TIFF: {číslo pole: [texty]}."""
    from PIL import IptcImagePlugin
    try:
        found = IptcImagePlugin.getiptcinfo(im) or {}
    except Exception:   # noqa: BLE001 – poškozený blok IPTC nesmí shodit kartu Informace
        return {}
    return {field: [text(v) for v in (value if isinstance(value, list) else [value])] for (part, field), value in found.items() if part == 2}


# ---------- čtení ----------
def jxl(data):
    """EXIF a XMP ze souboru JPEG XL jako {'exif': …, 'xmp': …}, i sbalené přes brotli (tak je píše cjxl).

    Zásuvný modul pro Pillow z nich přečte jen nesbalený EXIF.
    """
    out, at = {}, 12
    while data[4:8] == b'JXL ' and at + 8 <= len(data):    # soubor bez hlavičky JXL je jen obraz, žádné údaje nemá
        size, kind, start = int.from_bytes(data[at:at + 4], 'big'), data[at + 4:at + 8], at + 8
        if size == 1:                                      # délka velkého bloku je až v dalších osmi bajtech
            size, start = int.from_bytes(data[at + 8:at + 16], 'big'), at + 16
        end = at + size if size else len(data)             # nula = až do konce souboru
        if end < start:
            break
        body = data[start:end] if kind in (b'Exif', b'xml ', b'brob') else b''
        if kind == b'brob':
            kind, body = body[:4], _unpacked(body[4:]) if body[:4] in (b'Exif', b'xml ') else b''
        if kind == b'xml ' and body:
            out.setdefault('xmp', body)
        elif kind == b'Exif' and body:                     # před EXIF má být jeho posun, některé programy ho vynechají
            skip = 0 if body[:2] in (b'II', b'MM') else 4 + int.from_bytes(body[:4], 'big')
            out.setdefault('exif', body[skip:])
        at = end
    return out


def _unpacked(data):
    try:
        import brotli
        return brotli.decompress(data)
    except Exception:   # noqa: BLE001 – poškozený blok, nebo sestavení bez brotli: obrázek se otevře bez těch údajů
        return b''


def _of_tiff(im):
    """Popisné značky právě vybrané strany TIFF i s vnořeným EXIF a GPS (stavbu souboru si Pillow píše sám)."""
    src, ex = im.getexif(), Image.Exif()
    for tag in TIFF_TAGS:
        if tag in src and tag != IPTC:
            ex[tag] = src[tag]
    iptc = im.tag_v2._tagdata.get(IPTC)                   # bývá zapsané jako čtyřbajtová čísla a z nich Pillow vrátí jen první
    if iptc:
        ex[IPTC] = iptc
    for ifd in (EXIF_IFD, GPS_IFD):
        ex.get_ifd(ifd).update(src.get_ifd(ifd))
    return exif_bytes(ex) if len(ex) or any(ex.get_ifd(i) for i in (EXIF_IFD, GPS_IFD)) else b''


def attach(out, src):
    """K vykreslenému obrázku přibalí údaje otevřeného souboru, které by úprava ztratila."""
    if src.format == 'TIFF':
        out.info['tiff_exif'] = _of_tiff(src)
    elif src.format == 'PNG':
        out.info['png_texts'] = {k: v for k, v in src.text.items()
                                 if k != XMP_TEXT and (not k.startswith('Raw profile') or k.endswith(('iptc', '8bim')))}
    elif src.format in ('JPEG', 'MPO'):
        out.info['iptc'] = [data for name, data in getattr(src, 'applist', []) if name == 'APP13']
    return out


def take_over(im, now):
    """Údaje z podoby, která je teď na disku (hodnocení nebo autora mezitím zapsal někdo jiný)."""
    for key in FACTS:
        im.info.pop(key, None)
        if key in now.info:
            im.info[key] = now.info[key]


def exif_of(im):
    data = im.info.get('tiff_exif') or im.info.get('exif')
    if data is None:
        return im.getexif()
    ex = Image.Exif()
    ex.load(data)
    return ex


# ---------- zápis ----------
def exif_bytes(ex):
    """EXIF jako bajty, texty s diakritikou zůstanou celé."""
    for part in (ex, ex.get_ifd(EXIF_IFD), ex.get_ifd(GPS_IFD)):
        for tag, value in _raw(part).items():
            if isinstance(value, _Raw):
                part[tag] = value
    for tag in (EXIF_IFD, GPS_IFD):
        if not ex.get_ifd(tag):                          # část bez údajů norma nedovoluje a get_ifd ji právě založilo
            ex._ifds.pop(tag, None)
    return ex.tobytes()


def tiff_params(ex):
    """Pro zápis TIFF: popisné značky dostane Pillow (`exif`), vnořené části doplní až `add_ifds` (`ifds`)."""
    flat, ifds = Image.Exif(), {}
    for tag, value in _raw(ex).items():
        if tag in TIFF_TAGS:
            flat[tag] = value
    for tag in (EXIF_IFD, GPS_IFD):
        inner = _raw(ex.get_ifd(tag))
        if isinstance(inner.get(INTEROP), int):          # odkaz do původního souboru, jinde neplatí
            del inner[INTEROP]
        if inner:
            ifds[tag] = inner
    return {'exif': flat, 'ifds': ifds}


def add_ifds(fp, pages):
    """Do hotového TIFF doplní ke stranám části EXIF a GPS. `pages`: pro každou stranu {značka: údaje}, nebo nic.

    Na konec souboru se připíše nový seznam značek strany s odkazy navíc; obraz ani ostatní údaje se nehýbou.
    """
    if not any(pages):
        return
    fp.seek(0)
    head = fp.read(8)
    bo = '<' if head[:2] == b'II' else '>'
    link = 4                                             # místo, kde leží odkaz na seznam značek právě probírané strany
    for ifds in pages:
        fp.seek(link)
        at = struct.unpack(bo + 'I', fp.read(4))[0]
        fp.seek(at)
        n = struct.unpack(bo + 'H', fp.read(2))[0]
        entries, following = [fp.read(12) for _ in range(n)], fp.read(4)
        if not ifds:
            link = at + 2 + 12 * n
            continue
        for tag, values in ifds.items():
            part = ImageFileDirectory_v2(head, group=tag)
            for k, v in values.items():
                part[k] = v
            start = _end(fp)
            fp.write(part.tobytes(start))
            entries.append(struct.pack(bo + 'HHII', tag, 4, 1, start))
        entries.sort(key=lambda e: struct.unpack(bo + 'H', e[:2]))
        start = _end(fp)
        fp.write(struct.pack(bo + 'H', len(entries)) + b''.join(entries) + following)
        fp.seek(link)
        fp.write(struct.pack(bo + 'I', start))
        link = start + 2 + 12 * len(entries)


def _end(fp):
    """Konec souboru zarovnaný na sudý bajt."""
    fp.seek(0, 2)
    if fp.tell() % 2:
        fp.write(b'\0')
    return fp.tell()


def params(im, writer):
    """Parametry zápisu pro údaje mimo EXIF, ICC a XMP."""
    if writer == 'JPEG' and im.info.get('iptc'):
        return {'extra': b''.join(b'\xff\xed' + struct.pack('>H', len(d) + 2) + d for d in im.info['iptc'])}
    return {}


def add_texts(png, im):
    """Texty PNG (autor, popis, zadání pro AI) do nového souboru."""
    for key, value in im.info.get('png_texts', {}).items():
        png.add_text(key, value)
    return png
