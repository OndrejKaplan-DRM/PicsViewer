"""Chytré poznámky k fotkám: textový soubor ve složce fotky `_PicsViewer/PracovniPoznamky/`.

Poznámka je vázaná na jeden nebo víc souborů a pozná je i po přejmenování mimo program:
1) podle jména, 2) podle obsahu (SHA-256 a velikost), 3) podle obrazu (dHash 64 bitů, vzdálenost ≤ 6)
a stejného data pořízení z EXIF. Když vazba sedí jen podle obsahu nebo obrazu, poznámka se přepíše
na nové jméno (a zapíše se do pracovního deníku).

Formát je čitelný v Poznámkovém bloku:

    PicsViewer poznámka 1
    id: 3f9a2c1b
    vytvořeno: 2026-12-13 23:40
    změněno: 2026-12-13 23:41
    soubor: IMG_001.jpg | sha256=… | velikost=123 | dhash=… | pořízeno=2019:07:01 12:00:00
    ---
    volný text…
"""
import datetime
import hashlib
import os
import uuid

from . import activity, ops, safeio

FOLDER = '_PicsViewer'
SUB = 'PracovniPoznamky'
HLAVA = 'PicsViewer poznámka 1'
DHASH_MAX = 6
_cache = {}   # složka poznámek -> (mtime, [Note])


class Note:
    def __init__(self, path=None, id_=None, text='', files=None, created='', changed=''):
        self.path, self.id, self.text = path, id_ or uuid.uuid4().hex[:8], text
        self.files = files or []      # [{'jmeno', 'sha256', 'velikost', 'dhash', 'porizeno'}]
        self.created, self.changed = created, changed

    def names(self):
        return [f['jmeno'] for f in self.files]

    def dump(self):
        r = [HLAVA, f'id: {self.id}', f'vytvořeno: {self.created}', f'změněno: {self.changed}']
        for f in self.files:
            extra = ' | '.join(f'{k}={f[k]}' for k in ('sha256', 'velikost', 'dhash', 'porizeno') if f.get(k) not in (None, ''))
            r.append(f'soubor: {f["jmeno"]}' + (f' | {extra}' if extra else ''))
        return '\n'.join(r) + '\n---\n' + self.text.rstrip('\n') + '\n'


def parse(text, path=None):
    head, _, body = text.partition('\n---\n')
    lines = head.splitlines()
    if not lines or lines[0].strip() != HLAVA:
        raise ValueError('není poznámka PicsViewer')
    n = Note(path, text=body)
    for ln in lines[1:]:
        k, _, v = ln.partition(':')
        v = v.strip()
        if k == 'id':
            n.id = v
        elif k == 'vytvořeno':
            n.created = v
        elif k == 'změněno':
            n.changed = v
        elif k == 'soubor':
            parts = [p.strip() for p in v.split(' | ')]
            f = {'jmeno': parts[0]}
            for p in parts[1:]:
                a, _, b = p.partition('=')
                f[a] = int(b) if a == 'velikost' and b.isdigit() else b
            n.files.append(f)
    return n


def folder(dirpath):
    return os.path.join(dirpath, FOLDER, SUB)


def _now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M')


def load_all(dirpath):
    d = folder(dirpath)
    try:
        mt = os.stat(d).st_mtime_ns
    except OSError:
        return []
    c = _cache.get(d)
    if c and c[0] == mt:
        return c[1]
    out = []
    for f in sorted(os.listdir(d)):
        if f.lower().endswith('.txt'):
            p = os.path.join(d, f)
            try:
                with open(p, encoding='utf-8') as fh:
                    out.append(parse(fh.read(), p))
            except (OSError, ValueError, UnicodeDecodeError):
                continue
    _cache[d] = (mt, out)
    return out


def fingerprint(path, image=True):
    """Otisk souboru pro vazbu: sha256, velikost, dHash obrazu, datum pořízení."""
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    fp = {'jmeno': os.path.basename(path), 'sha256': h.hexdigest(), 'velikost': os.path.getsize(path),
          'dhash': '', 'porizeno': ''}
    if image:
        try:
            from PIL import Image
            with Image.open(path) as im:
                try:
                    fp['porizeno'] = str(im.getexif().get_ifd(0x8769).get(36867) or im.getexif().get(306) or '')
                except Exception:   # noqa: BLE001 – vadné EXIF nesmí zastavit poznámku
                    pass
                im.draft('L', (64, 64))
                fp['dhash'] = dhash(im)
        except Exception:   # noqa: BLE001 – neobrázek: jen hash obsahu
            pass
    return fp


def dhash(im):
    g = ops.eight(im).convert('L').resize((9, 8))
    px = g.tobytes()
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = bits << 1 | (px[y * 9 + x] > px[y * 9 + x + 1])
    return f'{bits:016x}'


def _ham(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count('1') if a and b else 99


def find(path):
    """Poznámky k souboru. Vazbu po přejmenování mimo program opraví (a zapíše poznámku znovu)."""
    d, name = os.path.split(path)
    notes = load_all(d)
    if not notes:
        return []
    hit = [n for n in notes if any(f['jmeno'].lower() == name.lower() for f in n.files)]
    if hit:
        return hit
    orphans = [(n, f) for n in notes for f in n.files if not os.path.exists(os.path.join(d, f['jmeno']))]
    if not orphans or not os.path.isfile(path):
        return []
    fp = fingerprint(path)
    found = []
    for n, f in orphans:
        same = f.get('sha256') == fp['sha256'] or (
            _ham(f.get('dhash', ''), fp['dhash']) <= DHASH_MAX and (f.get('porizeno', '') == fp['porizeno']))
        if same and n not in found:
            old = f['jmeno']
            f.update(fp)
            _write(n)
            activity.get().log('poznamka', f'Poznámka přešla na nové jméno: {old} → {name}', path)
            found.append(n)
    return found


def _write(n, rec=None):
    os.makedirs(os.path.dirname(n.path), exist_ok=True)
    if rec is not None:
        rec.will_write(n.path)
    safeio.write_bytes(n.path, n.dump().replace('\n', '\r\n').encode('utf-8'))
    _cache.pop(os.path.dirname(n.path), None)


def save(paths, text, note=None, rec=None):
    """Uloží (novou nebo upravenou) poznámku ke všem `paths` (soubory v jedné složce)."""
    d = os.path.dirname(paths[0])
    if note is None:
        stem = os.path.splitext(os.path.basename(paths[0]))[0][:40]
        note = Note(created=_now())
        note.path = os.path.join(folder(d), f'{stem}__{note.id}.txt')
    have = {f['jmeno'].lower() for f in note.files}
    for p in paths:
        if os.path.basename(p).lower() not in have:
            note.files.append(fingerprint(p))
    note.text, note.changed = text, _now()
    _write(note, rec)
    activity.get().log('poznamka', f'Poznámka ({len(note.files)} soub.): {text.strip()[:60]}', paths[0])
    return note


def unbind(note, name, rec=None):
    note.files = [f for f in note.files if f['jmeno'].lower() != name.lower()]
    if note.files:
        _write(note, rec)
    else:
        remove(note, rec)


def remove(note, rec=None):
    """Smaže poznámku tak, aby šla vrátit: do Koše, na disku bez Koše (flashka, síť) do zálohy programu."""
    from . import trash
    if trash.available(note.path):
        trash.send(note.path)
        if rec is not None:
            rec.trashed(note.path)
    elif rec is not None:
        rec.remove(note.path)
    else:
        raise OSError('Do Koše to tady nejde a záloha změn je vypnutá. Poznámka zůstala.')
    _cache.pop(os.path.dirname(note.path), None)


def carry(src, dst, move, rec=None):
    """Soubor jde jinam (přejmenování, kopie, přesun): poznámka jde s ním."""
    sd, dd = os.path.dirname(src), os.path.dirname(dst)
    sn, dn = os.path.basename(src), os.path.basename(dst)
    for n in list(load_all(sd)):
        f = next((f for f in n.files if f['jmeno'].lower() == sn.lower()), None)
        if f is None:
            continue
        if os.path.normcase(sd) == os.path.normcase(dd):
            if move:
                f['jmeno'] = dn
                _write(n, rec)
            continue
        # jiná složka: kopie poznámky s vazbou na nový soubor
        c = Note(created=n.created, text=n.text, changed=_now(), id_=n.id)
        c.files = [dict(f, jmeno=dn)]
        c.path = os.path.join(folder(dd), os.path.basename(n.path))
        others = [o for o in load_all(dd) if o.id == n.id]
        if others:
            c = others[0]
            if dn.lower() not in {x['jmeno'].lower() for x in c.files}:
                c.files.append(dict(f, jmeno=dn))
            c.text = n.text
        _write(c, rec)
        if move:
            unbind(n, sn, rec)
