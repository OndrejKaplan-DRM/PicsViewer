"""Starší údaje IPTC (IIM) v JPEG a TIFF: popisek a datum, které psaly Picasa, starší Zoner nebo ACDSee.

V JPEG leží v bloku APP13 mezi zdroji Photoshopu, vedle nich bývá jejich otisk MD5. Programy Adobe podle něj poznají, že IPTC
změnil někdo jiný, a dají mu pak přednost před XMP; po změně se proto otisk přepočítá.
"""
import hashlib
import struct

HEAD, IPTC, DIGEST = b'Photoshop 3.0\0', 0x0404, 0x0425
CAPTION, DAY, HOUR = 120, 55, 60                                    # čísla polí v části 2: popisek, datum a čas vzniku
ROOM = 65533 - len(HEAD)                                            # kolik se vejde do jednoho úseku JPEG


def items(raw):
    """[(část, pole, hodnota, celý zápis)] a zbytek, který polem není (výplň)."""
    out, i = [], 0
    while i + 5 <= len(raw) and raw[i] == 0x1C:
        n, at = int.from_bytes(raw[i + 3:i + 5], 'big'), i + 5
        if n & 0x8000:                                              # délka delší než 32 kB je zapsaná zvlášť
            wide = n & 0x7FFF
            n, at = int.from_bytes(raw[at:at + wide], 'big'), at + wide
        if at + n > len(raw):
            break
        out.append((raw[i + 1], raw[i + 2], raw[at:at + n], raw[i:at + n]))
        i = at + n
    return out, raw[i:]


def without(raw, fields):
    """Údaje bez vybraných polí části 2."""
    found, rest = items(raw)
    return b''.join(whole for part, field, _, whole in found if part != 2 or field not in fields) + rest


# ---------- zdroje Photoshopu v JPEG ----------
def _split(raw):
    """[(začátek zdroje i se jménem, číslo, data)] a zbytek, kterému nerozumíme."""
    out, i = [], 0
    while i + 12 <= len(raw) and raw[i:i + 4] in (b'8BIM', b'MeSa', b'AgHg', b'PHUT', b'DCSR'):
        at = i + 6 + (raw[i + 6] + 2 & ~1)                          # jméno: délka a text, zarovnané na sudý počet
        n = int.from_bytes(raw[at:at + 4], 'big')
        if at + 4 + n > len(raw):
            break
        out.append((raw[i:at], int.from_bytes(raw[i + 4:i + 6], 'big'), raw[at + 4:at + 4 + n]))
        i = at + 4 + n + n % 2
    return out, raw[i:]


def _blocks(segs):
    return [i for i, (mark, whole) in enumerate(segs) if mark == 0xED and whole[4:4 + len(HEAD)] == HEAD]


def of(segs):
    """(údaje IPTC, jejich otisk nebo None) z úseků souboru JPEG; None, když v něm IPTC není."""
    found = {number: data for _, number, data in _split(b''.join(segs[i][1][4 + len(HEAD):] for i in _blocks(segs)))[0]}
    return (found[IPTC], found.get(DIGEST)) if IPTC in found else None


def digest(raw):
    return hashlib.md5(raw, usedforsecurity=False).digest()


def swapped(segs, raw, mark):
    """Úseky JPEG s jinými údaji IPTC a jejich otiskem. Ostatní zdroje Photoshopu zůstanou, nové místo se nezakládá."""
    at = _blocks(segs)
    found, rest = _split(b''.join(segs[i][1][4 + len(HEAD):] for i in at))
    now = {IPTC: raw, DIGEST: mark}
    whole = b''.join(head + struct.pack('>I', len(d)) + d + bytes(len(d) % 2)
                     for head, d in ((head, data if now.get(number) is None else now[number]) for head, number, data in found)) + rest
    new = [(0xED, b'\xff\xed' + struct.pack('>H', len(part) + len(HEAD) + 2) + HEAD + part)
           for part in (whole[i:i + ROOM] for i in range(0, len(whole), ROOM))]
    return [s for i, old in enumerate(segs) for s in (new if at and i == at[0] else [] if i in at else [old])]
