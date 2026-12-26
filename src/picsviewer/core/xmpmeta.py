"""Hodnocení (0–5 ★), barevná značka a štítky (klíčová slova) v XMP – kompatibilní s Lightroomem, Bridge a Průzkumníkem.

Kam se zapisuje:
  JPEG, PNG, WebP – přímo do souboru, bez překódování obrazu (vymění se jen blok XMP); ostatní formáty a RAW
  do vedlejšího souboru `jméno.xmp` (jako Lightroom / Bridge). Když vedlejší .xmp už existuje, čte i píše se tam.
Pole: xmp:Rating (+ MicrosoftPhoto:Rating v procentech, ať hvězdičky ukáže i Průzkumník), xmp:Label (Red, Yellow,
Green, Blue, Purple jako Lightroom), dc:subject (štítky). Ostatní obsah XMP zůstane.
"""
import os
import re
import struct
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass, field

from . import safeio

RDF = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#'
NS = {'x': 'adobe:ns:meta/', 'rdf': RDF, 'xmp': 'http://ns.adobe.com/xap/1.0/', 'dc': 'http://purl.org/dc/elements/1.1/',
      'MicrosoftPhoto': 'http://ns.microsoft.com/photo/1.0/'}
LABELS = {'Red': ('Červená', '#d32f2f'), 'Yellow': ('Žlutá', '#f9a825'), 'Green': ('Zelená', '#388e3c'),
          'Blue': ('Modrá', '#1976d2'), 'Purple': ('Fialová', '#7b1fa2')}
EMBED_EXTS = {'.jpg', '.jpeg', '.jpe', '.jfif', '.png', '.webp'}
MS_PERCENT = {0: 0, 1: 1, 2: 25, 3: 50, 4: 75, 5: 99}
LANG, DC, EXIF = '{http://www.w3.org/XML/1998/namespace}lang', '{http://purl.org/dc/elements/1.1/}', '{http://ns.adobe.com/exif/1.0/}'
# co o fotce říkají slova a data (viz About); ACDSee má na popis svoje vlastní pole
SAID = {'text': DC + 'description', 'own': '{http://ns.acdsee.com/iptc/1.0/}caption', 'title': DC + 'title', 'comment': EXIF + 'UserComment',
        'created': '{http://ns.adobe.com/photoshop/1.0/}DateCreated', 'taken': EXIF + 'DateTimeOriginal'}
XMP_JPEG_HDR = b'http://ns.adobe.com/xap/1.0/\0'
PNG_KEY = b'XML:com.adobe.xmp'


@dataclass(frozen=True)
class About:
    """Popis, název a komentář fotky z XMP. `created` je datum vzniku, může být i jen rok nebo rok a měsíc; `taken` celý okamžik."""
    text: str = ''
    title: str = ''
    comment: str = ''
    created: str = ''
    taken: str = ''


@dataclass
class Tags:
    rating: int = 0
    label: str = ''
    keywords: list = field(default_factory=list)
    source: str = ''          # 'soubor' | 'xmp' | ''

    def stars(self):
        return '★' * self.rating + '☆' * (5 - self.rating) if self.rating else ''


def q(prefix, name):
    return f'{{{NS[prefix]}}}{name}'


def sidecar(path):
    return os.path.splitext(path)[0] + '.xmp'


def find_sidecar(path):
    """Existující vedlejší soubor: jméno.xmp (Adobe) nebo jméno.přípona.xmp (darktable, digiKam)."""
    for p in (sidecar(path), path + '.xmp'):
        if os.path.isfile(p):
            return p
    return ''


# ---------- čtení ----------
def parse(xml):
    """Text nebo bajty XMP → Tags (bez výjimek: nečitelné XMP = prázdné)."""
    t = Tags()
    if not xml:
        return t
    if isinstance(xml, bytes):
        xml = xml.decode('utf-8', 'replace')
    try:
        root = ET.fromstring(_strip(xml))
    except ET.ParseError:
        m = re.search(r'xmp:Rating\s*=\s*"(-?\d+)"|<xmp:Rating>(-?\d+)<', xml)
        if m:
            t.rating = max(0, min(5, int(m.group(1) or m.group(2))))
        return t
    for d in root.iter(q('rdf', 'Description')):
        r = d.get(q('xmp', 'Rating'))
        el = d.find(q('xmp', 'Rating'))
        r = r if r is not None else (el.text if el is not None else None)
        if r is not None:
            try:
                t.rating = max(0, min(5, int(float(r))))
            except ValueError:
                pass
        lab = d.get(q('xmp', 'Label'))
        el = d.find(q('xmp', 'Label'))
        lab = lab if lab is not None else (el.text if el is not None else None)
        if lab:
            t.label = _canon_label(lab.strip())
        subj = d.find(q('dc', 'subject'))
        if subj is not None:
            t.keywords += [li.text.strip() for li in subj.iter(q('rdf', 'li')) if li.text and li.text.strip()]
    t.keywords = list(dict.fromkeys(t.keywords))
    return t


def about(xml):
    """Text nebo bajty XMP → About (nečitelné XMP = prázdné)."""
    try:
        root = ET.fromstring(_strip(xml.decode('utf-8', 'replace') if isinstance(xml, bytes) else xml or ''))
    except ET.ParseError:
        return About()
    parts = list(root.iter(q('rdf', 'Description')))
    said = {key: next(filter(None, (_said(d, tag) for d in parts)), '') for key, tag in SAID.items()}
    own = said.pop('own')
    return About(**{**said, 'text': said['text'] or own})


def _said(d, tag):
    """Pole zapsané jako atribut, prostý text nebo překlady do více jazyků (přednost má výchozí)."""
    node = d.find(tag)
    if node is None:
        return (d.get(tag) or '').strip()
    lines = {li.get(LANG, ''): (li.text or '').strip() for li in node.iterfind('*/' + q('rdf', 'li'))}
    return lines.get('x-default') or next(iter(lines.values()), '') or (node.text or '').strip()


def _canon_label(lab):
    low = lab.lower()
    for k, (cz, _) in LABELS.items():
        if low in (k.lower(), cz.lower()):
            return k
    return lab


def _strip(xml):
    xml = re.sub(r'<\?xpacket[^>]*\?>', '', xml)
    return xml.strip().lstrip('﻿')


def read(path):
    """Hodnocení a štítky souboru: vedlejší .xmp má přednost, jinak XMP uvnitř souboru."""
    side = find_sidecar(path)
    return read_sidecar(side) if side else read_embedded(path)


def read_sidecar(side):
    try:
        with open(side, 'rb') as fh:
            t = parse(fh.read())
        t.source = 'xmp'
        return t
    except OSError:
        return Tags()


def read_embedded(path):
    if os.path.splitext(path)[1].lower() not in EMBED_EXTS | {'.tif', '.tiff', '.heic', '.heif', '.avif', '.jxl'}:
        return Tags()
    try:
        from .aidetect import read_blocks
        b = read_blocks(path)
    except Exception:   # noqa: BLE001 – vadný soubor = bez hodnocení
        return Tags()
    t = parse(b.xmp[0]) if b.xmp else Tags()      # standardní XMP; rozšířené (JPEG > 64 kB) hodnocení nenese
    t.source = 'soubor' if b.xmp else ''
    if not t.rating and b.exif:                    # hvězdičky jen v EXIF (starší Průzkumník Windows)
        r = exif_rating(b.exif[0])
        if r:
            t.rating, t.source = r, 'soubor'
    return t


def to_meta(t):
    """Kompaktní tvar pro model seznamu a cache: (hodnocení, značka, štítky)."""
    return (t.rating, t.label, tuple(t.keywords))


def companions(path):
    """Vedlejší .xmp, které patří jen tomuto souboru (jméno.přípona.xmp vždy; jméno.xmp jen bez dvojčete
    se stejným jménem, např. RAW + JPEG sdílí jeden .xmp a ten zůstane na místě). Jména jsou přesně ta z disku:
    ve Windows může `foto.xmp` patřit fotce `Foto.jpg` a Zpět by ho jinak vrátilo přejmenovaný."""
    out = []
    if os.path.isfile(path + '.xmp'):
        out.append(path + '.xmp')
    side = sidecar(path)
    if os.path.isfile(side):
        folder, stem = os.path.split(os.path.splitext(path)[0])
        try:
            twins = [n for n in os.listdir(folder or '.') if os.path.splitext(n)[0].lower() == stem.lower()
                     and n.lower() != os.path.basename(path).lower() and not n.lower().endswith('.xmp')]
        except OSError:
            twins = ['?']
        if not twins:
            out.append(side)
    return [os.path.join(os.path.dirname(s), safeio.true_name(s)) for s in out]


def companion_name(side, src, dst):
    """Nové jméno vedlejšího souboru, když se src mění na dst."""
    if side.lower().endswith(os.path.basename(src).lower() + '.xmp'):
        return dst + '.xmp'
    return os.path.splitext(dst)[0] + '.xmp'


# ---------- EXIF Rating (0x4746, 0x4749) – Průzkumník Windows ----------
def _ifd0_entries(tiff):
    bo = 'little' if tiff[:2] == b'II' else 'big'
    if tiff[:2] not in (b'II', b'MM') or len(tiff) < 8:
        return bo, []
    off = int.from_bytes(tiff[4:8], bo)
    if off + 2 > len(tiff):
        return bo, []
    n = int.from_bytes(tiff[off:off + 2], bo)
    return bo, [off + 2 + 12 * i for i in range(n) if off + 14 + 12 * i <= len(tiff)]


def exif_rating(tiff):
    if not isinstance(tiff, (bytes, bytearray)):          # TIFF/HEIC: aidetect vrací rovnou PIL Exif
        try:
            return max(0, min(5, int(tiff.get(0x4746, 0) or 0)))
        except (AttributeError, TypeError, ValueError):
            return 0
    bo, ents = _ifd0_entries(tiff)
    for at in ents:
        if int.from_bytes(tiff[at:at + 2], bo) == 0x4746 and int.from_bytes(tiff[at + 2:at + 4], bo) == 3:
            return max(0, min(5, int.from_bytes(tiff[at + 8:at + 10], bo)))
    return 0


def jpeg_patch_exif_rating(data, rating):
    """Přepíše hodnoty EXIF Rating/RatingPercent na místě (jen když už v souboru jsou; nic jiného nemění)."""
    i = 2
    while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] not in (0xDA, 0xD9):
        ln = int.from_bytes(data[i + 2:i + 4], 'big')
        if data[i + 1] == 0xE1 and data[i + 4:i + 10] == b'Exif\0\0':
            base = i + 10
            tiff = data[base:i + 2 + ln]
            bo, ents = _ifd0_entries(tiff)
            out = bytearray(data)
            for at in ents:
                tag = int.from_bytes(tiff[at:at + 2], bo)
                if tag in (0x4746, 0x4749) and int.from_bytes(tiff[at + 2:at + 4], bo) == 3 \
                        and int.from_bytes(tiff[at + 4:at + 8], bo) == 1:
                    v = rating if tag == 0x4746 else MS_PERCENT[rating]
                    out[base + at + 8:base + at + 10] = v.to_bytes(2, bo)
            return bytes(out)
        i += 2 + ln
    return data


def read_embedded_packet(data, ext):
    """Celý dosavadní paket XMP z bajtů souboru (kvůli zachování cizích polí při zápisu)."""
    from .aidetect import read_blocks
    b = read_blocks(data)
    return b.xmp[0] if b.xmp else b''


# ---------- sestavení paketu ----------
def build_packet(old, rating=None, label=None, keywords=None):
    """Upraví paket XMP: None = pole nechat, 0 / '' / [] = odebrat. Vrací bajty UTF-8 s obalem xpacket a rezervou.
    keywords smí být funkce(dosavadní štítky) → nové štítky: počítá z právě čteného souboru, ne z údajů v seznamu."""
    old_txt = old.decode('utf-8', 'replace') if isinstance(old, bytes) else (old or '')
    for pre, uri in re.findall(r'xmlns:([\w.-]+)="([^"]+)"', old_txt):
        try:
            ET.register_namespace(pre, uri)
        except ValueError:
            pass
    for pre, uri in NS.items():
        ET.register_namespace(pre, uri)
    root = None
    if old_txt.strip():
        try:
            root = ET.fromstring(_strip(old_txt))
        except ET.ParseError:
            root = None
    if root is None:
        root = ET.Element(q('x', 'xmpmeta'))
        ET.SubElement(root, q('rdf', 'RDF'))
    rdf = root if root.tag == q('rdf', 'RDF') else root.find(q('rdf', 'RDF'))
    if rdf is None:
        rdf = ET.SubElement(root, q('rdf', 'RDF'))
    descs = list(rdf.iter(q('rdf', 'Description')))
    if not descs:
        descs = [ET.SubElement(rdf, q('rdf', 'Description'), {q('rdf', 'about'): ''})]
    cur = parse(ET.tostring(root, encoding='unicode'))
    rating = cur.rating if rating is None else int(rating)
    label = cur.label if label is None else label
    keywords = keywords(list(cur.keywords)) if callable(keywords) else cur.keywords if keywords is None else keywords
    keywords = list(dict.fromkeys(k.strip() for k in keywords if k.strip()))
    drop_attr = [q('xmp', 'Rating'), q('xmp', 'Label'), q('MicrosoftPhoto', 'Rating')]
    for d in descs:
        for a in drop_attr:
            d.attrib.pop(a, None)
        for ch in list(d):
            if ch.tag in drop_attr or ch.tag == q('dc', 'subject'):
                d.remove(ch)
    d = descs[0]
    if rating:
        d.set(q('xmp', 'Rating'), str(rating))
        d.set(q('MicrosoftPhoto', 'Rating'), str(MS_PERCENT[rating]))
    if label:
        d.set(q('xmp', 'Label'), label)
    if keywords:
        bag = ET.SubElement(ET.SubElement(d, q('dc', 'subject')), q('rdf', 'Bag'))
        for k in keywords:
            ET.SubElement(bag, q('rdf', 'li')).text = k
    body = ET.tostring(root, encoding='unicode')
    pad = ('\n' + ' ' * 99) * 20
    return ('<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>\n' + body + pad
            + '\n<?xpacket end="w"?>').encode('utf-8')


# ---------- vložení do souboru ----------
class TooBig(ValueError):
    pass


def jpeg_set_xmp(data, packet):
    if data[:2] != b'\xff\xd8':
        raise ValueError('není JPEG')
    payload = XMP_JPEG_HDR + packet
    if len(payload) + 2 > 65535:
        raise TooBig('XMP je pro JPEG příliš velké')
    segs, i = [], 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise ValueError('poškozený JPEG')
        m = data[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        if m == 0xDA:
            break
        ln = int.from_bytes(data[i + 2:i + 4], 'big')
        segs.append((m, data[i:i + 2 + ln]))
        i += 2 + ln
    rest = data[i:]
    keep = [s for s in segs if not (s[0] == 0xE1 and s[1][4:4 + len(XMP_JPEG_HDR)] == XMP_JPEG_HDR)]
    at = 0
    while at < len(keep) and keep[at][0] in (0xE0, 0xE1):     # za JFIF a EXIF, jako Photoshop
        at += 1
    new = (0xE1, b'\xff\xe1' + (len(payload) + 2).to_bytes(2, 'big') + payload)
    keep.insert(at, new)
    return data[:2] + b''.join(s[1] for s in keep) + rest


def _png_chunk(typ, body):
    return struct.pack('>I', len(body)) + typ + body + struct.pack('>I', zlib.crc32(typ + body) & 0xFFFFFFFF)


def png_set_xmp(data, packet):
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('není PNG')
    out, i, inserted = [data[:8]], 8, False
    new = _png_chunk(b'iTXt', PNG_KEY + b'\0\0\0\0\0' + packet)
    while i + 8 <= len(data):
        ln = struct.unpack('>I', data[i:i + 4])[0]
        typ = data[i + 4:i + 8]
        chunk = data[i:i + 12 + ln]
        i += 12 + ln
        if typ == b'iTXt' and chunk[8:8 + len(PNG_KEY) + 1] == PNG_KEY + b'\0':
            continue
        out.append(chunk)
        if typ == b'IHDR' and not inserted:
            out.append(new)
            inserted = True
    return b''.join(out)


def webp_set_xmp(data, packet, size=None, alpha=False):
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        raise ValueError('není WebP')
    chunks, i = [], 12
    while i + 8 <= len(data):
        typ, ln = data[i:i + 4], struct.unpack('<I', data[i + 4:i + 8])[0]
        chunks.append([typ, data[i + 8:i + 8 + ln]])
        i += 8 + ln + (ln & 1)
    chunks = [c for c in chunks if c[0] != b'XMP ']
    if chunks and chunks[0][0] == b'VP8X':
        body = bytearray(chunks[0][1])
        body[0] |= 0x04
        chunks[0][1] = bytes(body)
    else:
        if size is None:
            raise ValueError('WebP bez VP8X potřebuje rozměry')
        w, h = size
        flags = 0x04 | (0x10 if alpha else 0)
        chunks.insert(0, [b'VP8X', bytes([flags, 0, 0, 0]) + (w - 1).to_bytes(3, 'little') + (h - 1).to_bytes(3, 'little')])
    chunks.append([b'XMP ', packet])
    body = b''.join(t + struct.pack('<I', len(c)) + c + (b'\0' if len(c) & 1 else b'') for t, c in chunks)
    return b'RIFF' + struct.pack('<I', 4 + len(body)) + b'WEBP' + body


def target(path, mode='embed'):
    """Kam se pro tento soubor zapisuje: (cesta, 'soubor' | 'xmp')."""
    side = find_sidecar(path)
    if side:
        return side, 'xmp'
    if mode == 'embed' and os.path.splitext(path)[1].lower() in EMBED_EXTS:
        return path, 'soubor'
    return sidecar(path), 'xmp'


def write(path, rating=None, label=None, keywords=None, mode='embed', keep_mtime=True, rec=None):
    """Zapíše hodnocení / značku / štítky. Vrací cestu, kam se zapsalo. rec = zapisovač deníku (Zpět):
    u zápisu do souboru si pamatuje jen pole před a po, vedlejší .xmp zálohuje celý (je malý).
    keywords = seznam, nebo funkce(dosavadní štítky) → nové."""
    dest, kind = target(path, mode)
    if kind == 'soubor':
        try:
            before = to_meta(read_embedded(path))
            if rec is not None:
                rec.will_touch(path)
            write_embedded(path, rating, label, keywords, keep_mtime)
            if rec is not None:
                rec.meta(path, before, to_meta(read_embedded(path)), keep_mtime)
            return path
        except TooBig:
            dest = sidecar(path)
    old = b''
    if os.path.isfile(dest):
        with open(dest, 'rb') as fh:
            old = fh.read()
    else:                                          # nový .xmp má přednost před údaji uvnitř souboru, proto je převezme
        with open(path, 'rb'):                     # nečitelný (zamčený) soubor = chyba, ne prázdné štítky
            t = read_embedded(path)
        rating, label = (t.rating if rating is None else rating), (t.label if label is None else label)
        keywords = keywords(list(t.keywords)) if callable(keywords) else t.keywords if keywords is None else keywords
    packet = build_packet(old, rating, label, keywords)
    if rec is not None:
        rec.will_write(dest)
    safeio.write_bytes(dest, packet)
    return dest


def write_embedded(path, rating, label, keywords, keep_mtime=True):
    """Vymění blok XMP uvnitř JPEG / PNG / WebP (obraz se nepřekóduje). None = pole nechat."""
    with open(path, 'rb') as fh:
        data = fh.read()
    ext = os.path.splitext(path)[1].lower()
    packet = build_packet(read_embedded_packet(data, ext), rating, label, keywords)
    if ext == '.png':
        new = png_set_xmp(data, packet)
    elif ext == '.webp':
        size, alpha = None, False
        if data[12:16] != b'VP8X':
            from PIL import Image
            import io
            with Image.open(io.BytesIO(data)) as im:
                size, alpha = im.size, im.mode in ('RGBA', 'LA')
        new = webp_set_xmp(data, packet, size, alpha)
    else:
        new = jpeg_set_xmp(data, packet)
        if rating is not None:
            new = jpeg_patch_exif_rating(new, int(rating))
    st = os.stat(path)
    safeio.write_bytes(path, new)
    if keep_mtime:
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    return path
