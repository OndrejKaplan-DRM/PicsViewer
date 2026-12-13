"""Verze souborů bez řetězení názvů: Foto.jpg → Foto_v02.jpg → Foto_v03.jpg (originál = v01, zůstává nedotčený).

Pravidla:
- Přípona `_vNN` (2–3 číslice) na konci jména je naše značka verze; při další úpravě se nepřidává další,
  ale zvedne se číslo: z `Foto_v03.jpg` vznikne `Foto_v04.jpg`, ne `Foto_v03_v02.jpg`.
- Další číslo = nejvyšší existující verze stejného základu ve složce + 1 (i když mezi nimi jiná přípona),
  takže smazaná verze se nikdy nepřepíše novou se stejným jménem.
- Jména typu „Foto - kopie“, „Foto (1)“ nebo „Foto_upraveno“ se nemění – nejsou naše a mohou nést význam.
"""
import os
import re

_VER = re.compile(r'^(?P<base>.*?)_v(?P<n>\d{2,3})$', re.IGNORECASE)


def split(path):
    """'C:/a/Foto_v03.jpg' -> ('C:/a', 'Foto', 3, '.jpg'); originál má číslo 1."""
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    m = _VER.match(stem)
    if m and m.group('base'):
        return folder, m.group('base'), int(m.group('n')), ext
    return folder, stem, 1, ext


def siblings(path):
    """Všechny verze stejného základu ve složce: [(číslo, cesta)] seřazené (originál = 1)."""
    folder, base, _n, _ext = split(path)
    out = []
    try:
        names = os.listdir(folder or '.')
    except OSError:
        return out
    for nm in names:
        stem, _e = os.path.splitext(nm)
        if stem.lower() == base.lower():
            out.append((1, os.path.join(folder, nm)))
            continue
        m = _VER.match(stem)
        if m and m.group('base').lower() == base.lower():
            out.append((int(m.group('n')), os.path.join(folder, nm)))
    return sorted(out)


def next_path(path, ext=None):
    """Cesta pro novou verzi souboru `path` (volitelně s jinou příponou, např. převod do TIFF)."""
    folder, base, n, old_ext = split(path)
    top = max([n] + [k for k, _p in siblings(path)])
    width = 3 if top + 1 >= 100 else 2
    return os.path.join(folder, f'{base}_v{top + 1:0{width}d}{ext or old_ext}')


def original_of(path):
    """Cesta k originálu (v01), pokud ve složce je; jinak None."""
    for k, p in siblings(path):
        if k == 1 and os.path.splitext(p)[1].lower() == os.path.splitext(path)[1].lower():
            return p
    hits = [p for k, p in siblings(path) if k == 1]
    return hits[0] if hits else None


def label(path):
    _f, _b, n, _e = split(path)
    return 'originál' if n == 1 else f'verze {n}'
