"""Údaje přímo do hotové fotky: vymění se jen popisné bloky, obraz zůstane bajt po bajtu stejný.

`get` přečte vybraná pole, `put` je zapíše. Pole je slovník: `ifd0:270` nebo `exif:36867` (číslo značky) → [typ, hex],
`{jmenný prostor}jméno` z XMP → text nebo ['xml', …], v JPEG ještě `iptc` → [údaje, otisk] a `comments` → [[pořadí úseku, text]].
None = v souboru není. Deníku Zpět tak stačí pole před zápisem a po něm.

EXIF má stejnou stavbu jako TIFF. Nové seznamy značek se připíšou za dosavadní obsah a přepojí se odkaz na ně. Dosavadní bajty se
nehýbou, takže platí i poznámky výrobce fotoaparátu, které v sobě mají odkazy na místa v bloku; jen místo, kde byl nahrazený nebo
smazaný text, se vynuluje, aby v souboru nezůstal k přečtení. Dřívější vlastní přípisek se pozná podle patičky a nahradí se, proto
soubor opakovanými úpravami neroste. Po vrácení na původní údaje zmizí celý a vynulovaná místa se vyplní zpátky.
"""
import io
import os
import shutil
import struct

from . import iim, photoinfo, safeio, xmpmeta

EXTS = xmpmeta.EMBED_EXTS | {'.tif', '.tiff'}
SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}      # typ značky → bajtů na jednu hodnotu
ASCII, BYTE, LONG, UNDEFINED = 2, 1, 4, 7
RAWS = {42, 0x4F52, 0x5352, 0x55}                                 # značka za II nebo MM: TIFF a z něj odvozené RAW (Olympus dvě, Panasonic)
COMMENT = 0xFE                                                    # úsek JPEG s komentářem
MADE = b'Creation Time\0'                                          # text PNG s datem vzniku: Průzkumník mu dává přednost před XMP
PAGES = 500                                                       # u souboru s víc stranami se nulují místa jen po téhle kontrole ostatních
FOOT = b'PicsV\0\1\0'                                             # patička přípisku: za ní kde začíná a kam vedl původní odkaz
EXIF_HEAD, EMPTY = b'Exif\0\0', b'II*\0\x08\0\0\0' + bytes(6)      # prázdný blok: hlavička a seznam bez značek


# ---------- stavba TIFF a EXIF ----------
class Tree:
    """Seznamy značek první strany souboru TIFF, nebo bloku EXIF. `fp` je otevřený binární soubor."""

    def __init__(self, fp, kinds=(42,)):
        self.fp, head = fp, self._at(fp, 0, 8)
        self.bo = {b'II': '<', b'MM': '>'}.get(head[:2], '')
        if not self.bo or struct.unpack(self.bo + 'H', head[2:4])[0] not in kinds:
            raise ValueError('neznámá stavba TIFF')
        self.link = self._long(head[4:])
        self.size = fp.seek(0, 2)
        self.top, self.after = self._list(self.link)
        self.inner = self._inner(self.top)

    @staticmethod
    def _at(fp, at, n):
        fp.seek(at)
        data = fp.read(n)
        if len(data) != n:
            raise ValueError('poškozená stavba TIFF')
        return data

    def _long(self, raw):
        return struct.unpack(self.bo + 'I', raw[:4])[0]

    def _list(self, at):
        """({značka: (typ, počet, čtyři bajty hodnoty nebo odkazu)}, odkaz na další stranu)"""
        n = struct.unpack(self.bo + 'H', self._at(self.fp, at, 2))[0]
        raw = self._at(self.fp, at + 2, 12 * n + 4)
        rows = [struct.unpack(self.bo + 'HHI4s', raw[12 * i:12 * i + 12]) for i in range(n)]
        return {tag: rest for tag, *rest in rows}, raw[-4:]

    def _inner(self, top):
        return self._list(self._long(top[photoinfo.EXIF_IFD][2]))[0] if photoinfo.EXIF_IFD in top else {}

    def value(self, row):
        typ, count, raw = row
        n = SIZES.get(typ, 1) * count
        return raw[:n] if n <= 4 else self._at(self.fp, self._long(raw), n)

    def _span(self, row):
        """(začátek, konec) hodnoty uložené mimo seznam. Krátká hodnota je přímo v seznamu: (0, 0)."""
        n = SIZES.get(row[0], 1) * row[1]
        return (self._long(row[2]), self._long(row[2]) + n) if n > 4 else (0, 0)

    def _others(self):
        """Řádky seznamů dalších stran; None, když je jich moc."""
        rows, link = [], self._long(self.after)
        for _ in range(PAGES):
            if not link:
                return rows
            page, after = self._list(link)
            rows += page.values()
            link = self._long(after)
        return None

    def _alone(self, row, rows):
        """Patří místo v souboru jen této hodnotě? Některé programy ukládají stejný text jednou pro víc značek."""
        a, b = self._span(row)
        return a < b and not any(x < b and a < y for x, y in map(self._span, rows))

    def _own(self):
        """(kde začíná vlastní dřívější přípisek, kam vedl odkaz před ním). Bez přípisku konec souboru a nynější odkaz."""
        foot = self._at(self.fp, self.size - 16, 16) if self.size > 32 else b''
        if foot[:8] == FOOT:
            start, link = self._long(foot[8:]), self._long(foot[12:])
            if link < start <= self.link < self.size:
                return start, link
        return self.size, self.link

    def put(self, fields):
        """(nový odkaz, konec dosavadního obsahu, co bude za ním, [(místo, bajty)] změny v něm).

        `fields` = {(seznam, značka): (typ, bajty) nebo None}."""
        start, link = self._own()
        lists, raw, gone = {'ifd0': dict(self.top), 'exif': dict(self.inner)}, {}, []
        for part, rows in lists.items():
            raw |= {(part, tag): (row[0], self.value(row)) for tag, row in rows.items() if self._span(row)[0] >= start and tag != photoinfo.EXIF_IFD}
        for (part, tag), value in fields.items():
            raw.pop((part, tag), None)
            row = lists[part].pop(tag, None)
            if row is not None and self._span(row)[1] <= start:
                gone.append(row)
            if value is not None:
                raw[part, tag] = value
        others = self._others()
        if start < self.size:
            back = self._back(lists, raw, link, others)
            if back is not None:
                return link, start, b'', back
        kept = None if others is None else [*lists['ifd0'].values(), *lists['exif'].values(), *others]
        blank = [(self._span(row)[0], bytes(len(self.value(row)))) for row in gone if kept is not None and self._alone(row, kept)]
        tail = bytearray(start % 2)
        for (part, tag), (typ, data) in raw.items():
            data += bytes(-len(data) % SIZES[typ])
            lists[part][tag] = (typ, len(data) // SIZES[typ], data.ljust(4, b'\0') if len(data) <= 4 else struct.pack(self.bo + 'I', start + len(tail)))
            if len(data) > 4:
                tail += data + bytes(len(data) % 2)
        lists['ifd0'].pop(photoinfo.EXIF_IFD, None)
        if lists['exif']:
            lists['ifd0'][photoinfo.EXIF_IFD] = (LONG, 1, struct.pack(self.bo + 'I', start + len(tail)))
            tail += self._bytes(lists['exif'], bytes(4))
        new = start + len(tail)
        tail += self._bytes(lists['ifd0'], self.after) + FOOT + struct.pack(self.bo + 'II', start, link)
        return new, start, bytes(tail), blank

    def _back(self, lists, raw, link, others):
        """Vejdou se údaje přesně do původních seznamů? Vrací [(místo, bajty)] hodnot, které se tam mají doplnit, jinak None."""
        top, after = self._list(link)
        if after != self.after:
            return None
        old, out = {'ifd0': top, 'exif': self._inner(top)}, []
        for part, rows in old.items():
            now = {tag: (row[0], self.value(row)) for tag, row in lists[part].items()} | {tag: v for (p, tag), v in raw.items() if p == part}
            if set(now) ^ set(rows) not in (set(), {photoinfo.EXIF_IFD}):
                return None
            for tag, row in rows.items():
                if tag == photoinfo.EXIF_IFD or now[tag] == (row[0], self.value(row)):
                    continue
                rest = [r for each in old.values() for r in each.values() if r is not row]
                if (now[tag][0], len(now[tag][1])) != (row[0], len(self.value(row))) or others is None or not self._alone(row, rest + others):
                    return None
                out.append((self._span(row)[0], now[tag][1]))
        return out

    def _bytes(self, rows, after):
        return (struct.pack(self.bo + 'H', len(rows)) + b''.join(struct.pack(self.bo + 'HHI4s', tag, *rows[tag]) for tag in sorted(rows)) + after)


def _tags(fields):
    """Značky EXIF z polí: {(seznam, číslo): (typ, bajty) nebo None}."""
    out = {}
    for key, v in fields.items():
        part, _, tag = key.partition(':')
        if part in ('ifd0', 'exif'):
            out[part, int(tag)] = None if v is None else (v[0], bytes.fromhex(v[1]))
    return out


def _words(fields):
    """Pole XMP: {jméno: text, ['xml', …] nebo None}."""
    return {k: v for k, v in fields.items() if k.startswith('{')}


def _block(block, fields):
    """Nový blok EXIF; prázdný, když v něm nic nezbylo."""
    link, start, tail, inside = Tree(io.BytesIO(block)).put(_tags(fields))
    out = bytearray(block[:start].ljust(start, b'\0') + tail)
    for at, data in inside:
        out[at:at + len(data)] = data
    out[4:8] = struct.pack('<I' if block[:2] == b'II' else '>I', link)
    return b'' if out == EMPTY or not Tree(io.BytesIO(out)).top else bytes(out)


# ---------- soubory ----------
def get(path, keys):
    """Vybraná pole ze souboru, jak v něm jsou. `block` říká, jestli soubor vůbec má údaje EXIF."""
    out = dict.fromkeys(keys)
    with open(path, 'rb') as fh:
        if _is_tiff(path):
            block, packet = _tiff_parts(fh)
        else:
            data = fh.read()
            block, packet = _parts(data)
            if data[:2] == b'\xff\xd8':
                out |= {k: v for k, v in _jpeg_extras(xmpmeta.jpeg_segments(data)[0]).items() if k in out}
            elif 'made' in out and data[:8] == xmpmeta.PNG_SIGN:
                out['made'] = [[i, whole.hex()] for i, whole, is_made in _png_parts(data) if is_made] or None
        if 'block' in out:
            out['block'] = block is not None
        tree = Tree(block) if block is not None else None
        for part, tag in _tags(dict.fromkeys(keys)):
            row = ({'ifd0': tree.top, 'exif': tree.inner}[part] if tree else {}).get(tag)
            if row is not None:
                out[f'{part}:{tag}'] = [row[0], tree.value(row).hex()]
    return out | xmpmeta.properties(packet, [k for k in keys if k.startswith('{')])


def raw_taken(path):
    """Kdy je snímek RAW pořízený („2019:12:24 18:00:00“). Prázdné, když soubor není stavěný jako TIFF (Canon CR3, Fuji RAF)."""
    try:
        with open(path, 'rb') as fh:
            tree = Tree(fh, RAWS)
            row = tree.inner.get(36867)
            return photoinfo.text(tree.value(row)) if row else ''
    except (OSError, ValueError, struct.error):
        return ''


def _is_tiff(path):
    return os.path.splitext(path)[1].lower() in ('.tif', '.tiff')


def _tiff_parts(fh):
    tree = Tree(fh)
    row = tree.top.get(photoinfo.XMP)
    return fh, tree.value(row) if row else b''


def _parts(data):
    """(blok EXIF jako otevřený soubor nebo None, paket XMP) z bajtů JPEG, PNG nebo WebP."""
    from .aidetect import read_blocks
    b = read_blocks(data)
    raw = b.exif[0].removeprefix(EXIF_HEAD) if b.exif else b''
    return io.BytesIO(raw) if raw else None, b.xmp[0] if b.xmp else b''


def put(path, fields, keep_mtime=True):
    """Zapíše pole do souboru. Obraz se nečte ani nemění, nový soubor nahradí starý až hotový."""
    st = os.stat(path)
    if _is_tiff(path):
        _put_tiff(path, fields)
    else:
        with open(path, 'rb') as fh:
            data = fh.read()
        safeio.write_bytes(path, _put_bytes(data, fields))
    if keep_mtime:
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))


def _put_tiff(path, fields):
    with open(path, 'rb') as fh:
        tree, tags, words = Tree(fh), _tags(fields), _words(fields)
        if words:
            packet = xmpmeta.with_properties(_tiff_parts(fh)[1], words)
            tags['ifd0', photoinfo.XMP] = (BYTE, packet) if packet else None
        link, start, tail, inside = tree.put(tags)
    if start + len(tail) >= 1 << 32:
        raise xmpmeta.TooBig('soubor TIFF je příliš velký')
    with safeio.writing(path) as tmp:
        shutil.copyfile(path, tmp)
        with open(tmp, 'r+b') as fh:
            fh.seek(start)
            fh.write(tail)
            fh.truncate()
            for at, data in [*inside, (4, struct.pack(tree.bo + 'I', link))]:
                fh.seek(at)
                fh.write(data)


def _put_bytes(data, fields):
    block, packet = _parts(data)
    if _words(fields):
        packet = xmpmeta.with_properties(packet, _words(fields))
    block = block.getvalue() if block else b''
    if _tags(fields):
        block = _block(block or EMPTY, fields)
    if data[:2] == b'\xff\xd8':
        return _jpeg_with_extras(xmpmeta.jpeg_set_xmp(_jpeg_exif(data, block), packet), fields)
    if data[:8] == xmpmeta.PNG_SIGN:
        return xmpmeta.png_set_xmp(_png_with(data, block, fields), packet)
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return xmpmeta.webp_set_blocks(data, packet, block)
    raise ValueError('do tohoto souboru údaje zapsat nejdou')


def _jpeg_exif(data, block):
    """JPEG s jiným blokem EXIF (prázdný = bez něj)."""
    segs, rest = xmpmeta.jpeg_segments(data)
    is_exif = [s[0] == 0xE1 and s[1][4:10] == EXIF_HEAD for s in segs]
    if block:
        if len(block) + 8 > 65535:
            raise xmpmeta.TooBig('údaje EXIF se do JPEG nevejdou')
        new = (0xE1, b'\xff\xe1' + struct.pack('>H', len(block) + 8) + EXIF_HEAD + block)
        at = is_exif.index(True) if any(is_exif) else next((i for i, s in enumerate(segs) if s[0] != 0xE0), len(segs))
        segs[at:at + any(is_exif)] = [new]
    elif any(is_exif):
        del segs[is_exif.index(True)]
    return data[:2] + b''.join(s[1] for s in segs) + rest


def _jpeg_extras(segs):
    """Údaje starších programů: IPTC a komentáře JPEG i s tím, kolikátý úsek souboru to je."""
    found = iim.of(segs)
    return {'iptc': found and [part if part is None else part.hex() for part in found],
            'comments': [[i, whole[4:].hex()] for i, (mark, whole) in enumerate(segs) if mark == COMMENT] or None}


def _jpeg_with_extras(data, fields):
    if not {'iptc', 'comments'} & set(fields):
        return data
    segs, rest = xmpmeta.jpeg_segments(data)
    if fields.get('iptc'):
        segs = iim.swapped(segs, *(part if part is None else bytes.fromhex(part) for part in fields['iptc']))
    if 'comments' in fields:
        segs = [s for s in segs if s[0] != COMMENT]
        for i, text in fields['comments'] or ():
            segs.insert(i, (COMMENT, b'\xff\xfe' + struct.pack('>H', len(text) // 2 + 2) + bytes.fromhex(text)))
    return data[:2] + b''.join(s[1] for s in segs) + rest


def made(at, moment):
    """Datum vzniku PNG na místo dosavadního, ve tvaru, který jediný čte Průzkumník („1974:07:01 12:00:00“)."""
    return [at, xmpmeta.png_chunk(b'tEXt', MADE + moment.encode()).hex()]


def _png_parts(data):
    """[(pořadí, celý úsek, je to datum vzniku?)]. Paket XMP se do pořadí nepočítá, při zápisu se stěhuje."""
    parts = xmpmeta.png_chunks(xmpmeta.png_set_xmp(data, b''))
    return [(i, whole, kind in (b'tEXt', b'zTXt', b'iTXt') and whole[8:].startswith(MADE)) for i, (kind, whole) in enumerate(parts)]


def _png_with(data, block, fields):
    """PNG bez XMP, s jiným blokem eXIf a s jiným datem vzniku."""
    out = [whole for _i, whole, is_made in _png_parts(data) if not (is_made and 'made' in fields)]
    for at, whole in fields.get('made') or ():
        out.insert(min(at, next((i for i, c in enumerate(out) if c[4:8] == b'IEND'), len(out))), bytes.fromhex(whole))
    old, new = next((i for i, c in enumerate(out) if c[4:8] == b'eXIf'), None), xmpmeta.png_chunk(b'eXIf', block) if block else b''
    if old is not None:
        out[old], new = new, b''
    return xmpmeta.png_join([(c[4:8], c) for c in out], new)
