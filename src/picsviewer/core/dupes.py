"""Hledání duplicit: stejné soubory (velikost → rychlý otisk → SHA-1) a podobné obrázky (rozdílový hash dHash).

Podobné obrázky: 64bitový dHash z obrázku 9×8 v odstínech šedi; dvojice s Hammingovou vzdáleností ≤ práh
se spojí do skupin (union-find). Kandidáty hledá rozdělení hashe na 8 bajtů (shoda aspoň v jednom bajtu je
zaručená pro vzdálenost ≤ 7), takže i tisíce fotek se porovnají rychle. Otisky se ukládají do cache.
"""
import hashlib
import os
from collections import defaultdict

from PIL import Image

from . import imageio, ops, vfs

QUICK = 64 * 1024


def walk_images(folder, recursive=True, cats=('image', 'raw')):
    """Soubory obrázků ve složce (a podsložkách). Vrací seznam vfs.Entry."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d.lower() not in ('$recycle.bin', 'system volume information'))
        for n in sorted(files):
            e = vfs.entry_for(os.path.join(root, n))
            if e is not None and e.kind == 'file' and e.fmt is not None and e.fmt.cat in cats:
                out.append(e)
        if not recursive:
            break
    return out


def _quick(path):
    h = hashlib.sha1()
    size = os.path.getsize(path)
    with open(path, 'rb') as fh:
        h.update(fh.read(QUICK))
        if size > 2 * QUICK:
            fh.seek(-QUICK, 2)
            h.update(fh.read(QUICK))
    return h.hexdigest()


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def dhash(im):
    """64bitový rozdílový hash (odolný vůči změně velikosti, kompresi a mírné úpravě jasu)."""
    g = ops.eight(im).convert('L').resize((9, 8), Image.Resampling.BILINEAR)
    px = g.tobytes()
    v = 0
    for row in range(8):
        for col in range(8):
            v = (v << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return v


def image_dhash(entry):
    imageio.ensure_plugins()
    if entry.fmt.read in ('pil', 'pilwin', 'pilgs'):
        with Image.open(vfs.open_source(entry)) as im:
            if im.format == 'JPEG':
                im.draft('L', (64, 64))
            im.load()
            im = imageio._exif_transpose(im, im)
            return dhash(im)
    doc = imageio.open_doc(entry)
    try:
        return dhash(imageio.render(doc, 0, max_side=256))
    finally:
        doc.close()


def _groups_from(pairs, n):
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b in pairs:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    groups = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    return [g for g in groups.values() if len(g) > 1]


def exact_groups(entries, progress=None):
    """Skupiny bajtově shodných souborů. progress(i, n, jméno) -> False = zrušit."""
    by_size = defaultdict(list)
    for e in entries:
        by_size[e.size].append(e)
    cands = [g for s, g in by_size.items() if len(g) > 1 and s > 0]
    total = sum(len(g) for g in cands)
    done, out = 0, []
    for g in cands:
        by_quick = defaultdict(list)
        for e in g:
            done += 1
            if progress and progress(done, total, e.name) is False:
                return out
            try:
                by_quick[_quick(e.real)].append(e)
            except OSError:
                pass
        for q in by_quick.values():
            if len(q) < 2:
                continue
            full = defaultdict(list)
            for e in q:
                try:
                    full[sha1(e.real) if e.size > 2 * QUICK else 'q'].append(e)
                except OSError:
                    pass
            out += [x for x in full.values() if len(x) > 1]
    return sorted(out, key=lambda grp: -grp[0].size * (len(grp) - 1))


def similar_groups(entries, threshold=6, progress=None, cache=None):
    """Skupiny podobných obrázků podle dHash. cache: objekt s get_hash(entry) / put_hash(entry, value)."""
    hashes, keep = [], []
    for i, e in enumerate(entries):
        if progress and progress(i, len(entries), e.name) is False:
            break
        h = cache.get_hash(e) if cache is not None else None
        if h is None:
            try:
                h = image_dhash(e)
            except Exception:   # noqa: BLE001 – nečitelný soubor se přeskočí
                continue
            if cache is not None:
                cache.put_hash(e, h)
        hashes.append(h)
        keep.append(e)
    threshold = max(0, min(int(threshold), 7))
    buckets = defaultdict(list)
    for idx, h in enumerate(hashes):
        for band in range(8):
            buckets[(band, (h >> (band * 8)) & 0xFF)].append(idx)
    pairs = set()
    for members in buckets.values():
        if len(members) > 1:
            for a_i, a in enumerate(members):
                for b in members[a_i + 1:]:
                    if (a, b) not in pairs and bin(hashes[a] ^ hashes[b]).count('1') <= threshold:
                        pairs.add((a, b))
    groups = [[keep[i] for i in g] for g in _groups_from(pairs, len(keep))]
    return sorted(groups, key=lambda grp: -len(grp))


def best_of(group, info=None):
    """Nejlepší kus skupiny: nejvíc pixelů, pak největší soubor, pak nejstarší, pak nejkratší jméno. info: vpath -> (w, h).

    Kopie z Průzkumníku má i stejný čas změny; bez jména by zůstala „Potok - kopie.jpg“ a do Koše šel „Potok.jpg“.
    """
    def score(e):
        w, h = (info or {}).get(e.vpath, (0, 0))
        return (w * h, e.size, -e.mtime, -len(e.name))
    return max(group, key=score)
