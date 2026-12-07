"""Bezztrátové otočení JPEG: změna značky EXIF Orientation bez překódování obrazu.

Nejdřív se zkusí přepsat hodnotu přímo v bajtech (ostatní metadata včetně MakerNote zůstanou
beze změny); když značka chybí, segment APP1 se vytvoří nebo přepíše přes Pillow.
"""
import io
import os
import struct

from PIL import Image

# matice zobrazení pro hodnoty Orientation 1–8 (y dolů)
_M = {1: (1, 0, 0, 1), 2: (-1, 0, 0, 1), 3: (-1, 0, 0, -1), 4: (1, 0, 0, -1),
      5: (0, 1, 1, 0), 6: (0, -1, 1, 0), 7: (0, -1, -1, 0), 8: (0, 1, -1, 0)}
OPS = {'rotate_right': (0, -1, 1, 0), 'rotate_left': (0, 1, -1, 0), 'rotate_180': (-1, 0, 0, -1),
       'flip_h': (-1, 0, 0, 1), 'flip_v': (1, 0, 0, -1)}


def _mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3])


def compose(orient: int, op: str) -> int:
    """Nová hodnota Orientation po provedení operace op nad zobrazeným obrázkem."""
    m = _mul(OPS[op], _M.get(orient, _M[1]))
    return next(k for k, v in _M.items() if v == m)


def _segments(data: bytes):
    """Iteruje (offset, marker, délka segmentu včetně 2 B délky) až po SOS."""
    if data[:2] != b'\xff\xd8':
        raise ValueError('není JPEG')
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise ValueError('poškozená struktura JPEG')
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack('>H', data[i + 2:i + 4])[0]
        yield i, marker, length
        if marker == 0xDA:
            return
        i += 2 + length


def _patch_in_place(data: bytearray, orient: int) -> bool:
    for off, marker, length in _segments(bytes(data)):
        if marker != 0xE1 or data[off + 4:off + 10] != b'Exif\x00\x00':
            continue
        t = off + 10                      # začátek TIFF
        bo = '<' if data[t:t + 2] == b'II' else '>'
        ifd = t + struct.unpack(bo + 'I', data[t + 4:t + 8])[0]
        n = struct.unpack(bo + 'H', data[ifd:ifd + 2])[0]
        for k in range(n):
            e = ifd + 2 + 12 * k
            tag, typ, cnt = struct.unpack(bo + 'HHI', data[e:e + 8])
            if tag == 0x0112 and typ == 3 and cnt == 1:
                data[e + 8:e + 10] = struct.pack(bo + 'H', orient)
                return True
        return False
    return False


def _rewrite_app1(data: bytes, orient: int) -> bytes:
    im = Image.open(io.BytesIO(data))
    ex = im.getexif()
    ex[0x0112] = orient
    exif = ex.tobytes()
    if not exif.startswith(b'Exif'):
        exif = b'Exif\x00\x00' + exif
    seg = b'\xff\xe1' + struct.pack('>H', len(exif) + 2) + exif
    out, pos, inserted = bytearray(b'\xff\xd8'), 2, False
    for off, marker, length in _segments(data):
        end = off + 2 + length
        if marker == 0xE1 and data[off + 4:off + 10] == b'Exif\x00\x00':
            out += seg
            inserted = True
        elif marker == 0xDA:
            if not inserted:
                out += seg
                inserted = True
            out += data[off:]
            return bytes(out)
        else:
            if not inserted and marker not in (0xE0,):
                out += seg
                inserted = True
            out += data[off:end]
        pos = end
    return bytes(out) + data[pos:]


def set_orientation_bytes(data: bytes, orient: int) -> bytes:
    buf = bytearray(data)
    if _patch_in_place(buf, orient):
        return bytes(buf)
    return _rewrite_app1(data, orient)


def apply_op_to_file(path: str, op: str) -> int:
    """Bezztrátově otočí/překlopí JPEG na disku. Vrátí novou hodnotu Orientation."""
    with open(path, 'rb') as fh:
        data = fh.read()
    cur = 1
    try:
        cur = int(Image.open(io.BytesIO(data)).getexif().get(0x0112, 1)) or 1
    except Exception:   # noqa: BLE001
        pass
    new = compose(cur if cur in _M else 1, op)
    out = set_orientation_bytes(data, new)
    tmp = path + '.pvtmp'
    with open(tmp, 'wb') as fh:
        fh.write(out)
    os.replace(tmp, path)
    return new


def compose_ops(orient: int, ops) -> int:
    for op in ops:
        orient = compose(orient, op)
    return orient
