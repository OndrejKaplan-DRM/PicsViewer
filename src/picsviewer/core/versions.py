"""Verze souborů bez řetězení názvů, s řadami a iteracemi (Ondřej 2026-12-13, volba 3a):

    Foto.jpg            originál (řada 1), zůstává nedotčený
    Foto_v02.0.jpg      první úprava originálu = nová řada 02
    Foto_v02.1.jpg      další úprava verze 02.x = další iterace téže řady
    Foto_v03.0.jpg      nová úprava z originálu = nová řada 03

Pravidla:
- Značka verze je `_vRR.I` na konci jména (RR 2–3 číslice, I iterace od 0). Při další úpravě se nepřidává druhá,
  ale zvedne se číslo: z `Foto_v02.3.jpg` vznikne `Foto_v02.4.jpg`, nikdy `Foto_v02.3_v02.0.jpg`.
- Číslo = nejvyšší existující ve složce + 1 (napříč příponami), takže smazaná verze se nepřepíše novou se stejným jménem.
- Starší značka `_vNN` (PicsViewer 1.3.0) platí jako `_vNN.0`.
- Jména typu „Foto - kopie“, „Foto (1)“ nebo „Foto_upraveno“ se nemění – nejsou naše a mohou nést význam.
"""
import os
import re

_VER = re.compile(r'^(?P<base>.+?)_v(?P<r>\d{2,3})(?:\.(?P<i>\d{1,3}))?$', re.IGNORECASE)


def split(path):
    """'C:/a/Foto_v03.2.jpg' -> ('C:/a', 'Foto', (3, 2), '.jpg'); originál má (1, 0)."""
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    m = _VER.match(stem)
    if m:
        return folder, m.group('base'), (int(m.group('r')), int(m.group('i') or 0)), ext
    return folder, stem, (1, 0), ext


def siblings(path):
    """Všechny verze stejného základu ve složce: [((řada, iterace), cesta)] seřazené (originál = (1, 0))."""
    folder, base, _n, _ext = split(path)
    out = []
    try:
        names = os.listdir(folder or '.')
    except OSError:
        return out
    for nm in names:
        if not os.path.isfile(os.path.join(folder, nm)):
            continue
        stem, _e = os.path.splitext(nm)
        if stem.lower() == base.lower():
            out.append(((1, 0), os.path.join(folder, nm)))
            continue
        m = _VER.match(stem)
        if m and m.group('base').lower() == base.lower():
            out.append(((int(m.group('r')), int(m.group('i') or 0)), os.path.join(folder, nm)))
    return sorted(out)


def _name(base, r, i, ext):
    return f'{base}_v{r:0{3 if r >= 100 else 2}d}.{i}{ext}'


def next_path(path, ext=None):
    """Cesta pro novou verzi souboru `path` (volitelně s jinou příponou, např. převod do TIFF).
    Z originálu nová řada, z verze další iterace její řady."""
    folder, base, (r, _i), old_ext = split(path)
    sib = [n for n, _p in siblings(path)] + [split(path)[2]]
    if r == 1:
        new = (max(k[0] for k in sib) + 1, 0)
    else:
        new = (r, max(k[1] for k in sib if k[0] == r) + 1)
    return os.path.join(folder, _name(base, new[0], new[1], ext or old_ext))


def original_of(path):
    """Cesta k originálu, pokud ve složce je (přednostně se stejnou příponou); jinak None."""
    hits = [p for k, p in siblings(path) if k == (1, 0)]
    same = [p for p in hits if os.path.splitext(p)[1].lower() == os.path.splitext(path)[1].lower()]
    return (same or hits or [None])[0]


def is_version(path):
    return split(path)[2] != (1, 0)


def label(path):
    r, i = split(path)[2]
    return 'originál' if (r, i) == (1, 0) else f'verze {r}.{i}'
