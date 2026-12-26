"""Náhodná práce se soubory: po každém Zpět musí být složka přesně jako před krokem, po Znovu jako po něm, a nic nesmí
zmizet beze stopy, ani když do složky mezitím zapisuje jiný program.

Krátký běh trvá asi 10 s, dlouhý se pouští s proměnnou NAHODA=0:1000.
Každý průchod je určený semínkem, neúspěch jde zopakovat (NAHODA=191:192) a zpráva ukáže poslední kroky.
"""
import os
import random

import pytest

from picsviewer.core import (batch, filejournal, fileops, fotopamet, inplace, jpegexif, notes, oldphoto, popis, popisfotky, safeio, saveimg,
                             versions, vfs, xmpmeta)

FROM, TO = (int(x) for x in os.environ.get('NAHODA', '0:12').split(':'))
STEPS = 40
IMAGES = ('.jpg', '.png', '.webp', '.tif', '.gif')


class Work:
    """Pracovní složka s podsložkami, deník změn a záznam kroků."""

    def __init__(self, root, seed):
        self.rnd = random.Random(seed)
        self.dir, self.backup = os.path.join(root, 'data'), os.path.join(root, 'BackUp')
        for sub in ('', 'A', os.path.join('A', 'vnorena'), 'B'):
            os.makedirs(os.path.join(self.dir, sub))
        self.journal = filejournal.FileJournal(self.backup)
        self.log, self.photos = [], {}                # photos: (sken, číslo) → fotka uložená z okna Staré fotky

    def folders(self):
        inside = [os.path.join(r, x) for r, ds, _f in os.walk(self.dir) for x in ds]
        return [self.dir] + [p for p in inside if '_PicsViewer' not in p]

    def pick(self, most, kinds=('file',)):
        folder = self.rnd.choice(self.folders())
        have = [e for e in vfs.list_dir(folder) if e.kind in kinds and e.name != '..' and '_PicsViewer' not in e.name]
        return folder, self.rnd.sample(have, min(len(have), self.rnd.randint(1, most)))

    def rel(self, path):
        return os.path.relpath(path, self.dir)

    def ask(self, _src, _dst):
        return self.rnd.choice(('overwrite', 'skip', 'rename'))

    def act(self, label, fn):
        """Jedna akce programu se záznamem pro Zpět; očekávatelné odmítnutí (jméno už existuje) není chyba."""
        try:
            with self.journal.record(label) as rec:
                fn(rec)
        except (fileops.Cancelled, OSError, ValueError) as ex:
            label += f' ({type(ex).__name__}: {ex})'
        self.log.append(label)

    def restart(self):
        self.journal = filejournal.FileJournal(self.backup)
        notes._cache.clear()
        self.log.append('restart')

    def last(self, n=8):
        return '\n  '.join(self.log[-n:])


# ---------- akce společné oběma zkouškám ----------
def copy_or_move(w):
    _f, es = w.pick(4)
    to, move = w.rnd.choice(w.folders()), w.rnd.random() < .5
    if es:
        w.act(f'{"přesun" if move else "kopie"} {[w.rel(e.real) for e in es]} do {w.rel(to)}',
              lambda rec: fileops.transfer(es, to, move, w.ask, None, rec))


def folder_copy_or_move(w):
    _f, es = w.pick(1, ('dir',))
    to, move = w.rnd.choice(w.folders()), w.rnd.random() < .5
    if es:
        w.act(f'{"přesun" if move else "kopie"} složky {w.rel(es[0].real)} do {w.rel(to)}',
              lambda rec: fileops.transfer(es, to, move, w.ask, None, rec))


def rename(w):
    _f, es = w.pick(1)
    if es:
        new = f'{w.rnd.choice("fgh")}{w.rnd.randint(1, 5)}{os.path.splitext(es[0].name)[1]}'
        w.act(f'přejmenovat {w.rel(es[0].real)} na {new}', lambda rec: fileops.rename(es[0], new, rec))


def new_folder(w):
    folder, name = w.rnd.choice(w.folders()), f'n{len(w.log)}'
    w.act(f'nová složka {w.rel(folder)}/{name}', lambda rec: fileops.new_folder(folder, name, rec))


def delete(w):
    _f, es = w.pick(3)
    if es:
        w.act(f'smazat {[w.rel(e.real) for e in es]}', lambda rec: fileops.delete(es, 'zaloha', rec))


def batch_rename(w):
    folder, es = w.pick(4)
    if es:
        job = batch.BatchJob(es, out_dir=w.rnd.choice(('', w.rnd.choice(w.folders()))), writer=None,
                             start=w.rnd.randint(1, 3), template=w.rnd.choice(('{n}', 'f{n:1}', 'sken', '{jmeno}_{n}')),
                             overwrite=w.rnd.choice(('rename', 'overwrite', 'skip')))
        w.act(f'dávka {job.template} {job.overwrite} do {w.rel(job.out_dir or folder)} {[w.rel(e.real) for e in es]}',
              lambda rec: batch.run(job, None, rec))


# ---------- akce s obrázky ----------
def images(w):
    return [e for e in w.pick(3)[1] if e.name.lower().endswith(('.jpg', '.png', '.webp', '.tif'))]


def convert(w):
    es = images(w)
    if es:
        job = batch.BatchJob(es, writer=w.rnd.choice(('JPEG', 'PNG')), template=w.rnd.choice(('{jmeno}', 'f{n:1}')),
                             overwrite=w.rnd.choice(('rename', 'overwrite', 'skip')))
        w.act(f'převod {job.writer} {job.template} {job.overwrite} {[w.rel(e.real) for e in es]}',
              lambda rec: batch.run(job, None, rec))


def tags(w):
    _f, es = w.pick(3)
    kw = {'rating': w.rnd.choice((None, 0, 3, 5)), 'label': w.rnd.choice((None, '', 'Red')),
          'keywords': w.rnd.choice((None, [], ['moře'])), 'mode': w.rnd.choice(('embed', 'sidecar'))}
    if es:
        w.act(f'štítky {[w.rel(e.real) for e in es]} {kw}',
              lambda rec: [xmpmeta.write(e.real, rec=rec, **kw) for e in es])


def describe(w):
    """Zápis z okna Popis a datum."""
    _f, es = w.pick(3)
    who, when = w.rnd.choice(('', 'děda Žák', 'chata u lesa')), w.rnd.choice(('', 'léto 1974', '24. 12. 1968', 'kdysi'))
    mode = w.rnd.choice(('embed', 'embed', 'sidecar'))
    if es:
        w.act(f'popis {[w.rel(e.real) for e in es]} „{who}“ „{when}“ {mode}',
              lambda rec: [popisfotky.write(e.real, popisfotky.read(e), who, when, mode, rec=rec) for e in es])


def note(w):
    folder, es = w.pick(2)
    old = notes.load_all(folder)
    if old and w.rnd.random() < .4:
        w.act('smazat poznámku', lambda rec: notes.remove(old[0], rec))
    elif es:
        w.act(f'poznámka {[w.rel(e.real) for e in es]}',
              lambda rec: notes.save([e.real for e in es], f'poznámka {len(w.log)}', None, rec))


def save(w):
    from PIL import Image
    es = images(w)
    if not es:
        return
    dst = es[0].real if w.rnd.random() < .5 else versions.next_path(es[0].real)

    def run(rec):
        with Image.open(es[0].real) as im:
            out = im.convert('RGB').resize((im.width + 1, im.height))
        rec.will_write(dst)
        saveimg.save(out, dst)
    w.act(f'uložit {w.rel(dst)}', run)


def turn(w):
    es = [e for e in images(w) if e.name.lower().endswith('.jpg')]
    if es:
        def run(rec):
            rec.will_write(es[0].real)
            jpegexif.apply_op_to_file(es[0].real, 'rotate_right')
        w.act(f'otočit {w.rel(es[0].real)}', run)


def old_photos(w):
    """Uložení fotek ze skenu v okně Staré fotky, i opakovaně: opravený výřez nahrazuje svou dřívější podobu."""
    from PIL import Image
    es = images(w)
    if not es:
        return
    scan, folder = es[0].real, None
    if w.rnd.random() < .5:
        folder = os.path.join(os.path.dirname(scan), '_PicsViewer', '_output')
        os.makedirs(folder, exist_ok=True)

    def run(rec):
        with Image.open(scan) as im:
            pil = im.convert('RGB')
        for i in range(1, w.rnd.randint(2, 4)):
            fmt = w.rnd.choice(('png', 'jpeg'))
            path, _ = fotopamet.target(scan, i, fmt, folder, 0, w.photos.get((scan, i)))
            rec.will_write(path)
            about = popis.facts(w.rnd.choice(('', 'děda', 'chata')), w.rnd.choice(('', 'léto 1974', 'kdysi')), '', fmt)
            oldphoto.save(pil.crop((0, 0, 9 + w.rnd.randint(1, 9), 12)), path, fmt, pil, about)
            w.photos[scan, i] = fotopamet.Saved(path, safeio.stamp(path), None)
    w.act(f'staré fotky z {w.rel(scan)} do {folder and "_output"}', run)


# ---------- otisk složky ----------
def fingerprint(path):
    from PIL import Image
    if path.lower().endswith(IMAGES):
        with Image.open(path) as im:
            marks = str(xmpmeta.to_meta(xmpmeta.read_embedded(path)))
            if popisfotky.fits(path):
                marks += str(inplace.get(path, popisfotky.KEYS))
            return im.size, im.mode, im.getexif().get(274, 1), hash(im.tobytes()), marks
    with open(path, 'rb') as fh:                      # čas změny v poznámce se smí lišit
        return b''.join(ln for ln in fh if not ln.startswith('změněno:'.encode()))


def snapshot(w):
    out = {}
    for r, ds, fs in os.walk(w.dir):                  # prázdná složka poznámek po Zpět zůstává, nevadí
        out |= {w.rel(os.path.join(r, x)): 'složka' for x in ds if '_PicsViewer' not in os.path.join(r, x)}
        out |= {w.rel(os.path.join(r, x)): fingerprint(os.path.join(r, x)) for x in fs}
    return out


def changed(a, b):
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def step_back(w, fn):
    """Zpět nebo Znovu; nikdo cizí ve složce není, takže dotaz „soubor se mezitím změnil“ je chyba deníku."""
    try:
        return fn().label
    except filejournal.ConflictError as ex:
        raise AssertionError(f'zbytečný dotaz: {ex}\n  {w.last(25)}') from ex


@pytest.mark.parametrize('seed', range(FROM, TO))
def test_zpet_a_znovu_vrati_presne_stav(tmp_path, seed):
    from PIL import Image
    w = Work(str(tmp_path), seed)
    for k in range(14):
        ext = w.rnd.choice(IMAGES + ('.txt', '.raw'))
        name = f'{w.rnd.choice(("foto", "Foto", "f", "g"))}{w.rnd.randint(1, 5)}{ext}'
        p = os.path.join(w.rnd.choice(w.folders()), name)
        if ext in IMAGES:
            Image.effect_noise((40 + k, 30), 60).convert('RGB').save(p)
        else:
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(f'text {k}')
    actions = (copy_or_move, copy_or_move, folder_copy_or_move, rename, new_folder, delete, batch_rename, convert,
               tags, tags, note, save, turn, old_photos, describe, describe)
    now, past, future = snapshot(w), [], []
    for step in range(STEPS * 2):
        what = w.rnd.choice(('akce', 'akce', 'zpět', 'znovu')) if step < STEPS else 'zpět'   # nakonec až na začátek
        if what == 'akce':
            before, ids = now, [e.id for e in w.journal.done()]
            w.rnd.choice(actions)(w)
            now = snapshot(w)
            if [e.id for e in w.journal.done()] != ids:
                past.append(before)
                future = []
            else:
                assert now == before, f'změna bez záznamu pro Zpět: {changed(before, now)}\n  {w.last()}'
        elif what == 'zpět' and past:
            w.log.append(f'zpět ({step_back(w, w.journal.undo)})')
            future.append(now)
            want, now = past.pop(), snapshot(w)
            assert now == want, f'Zpět nevrátilo {changed(want, now)}\n  {w.last()}'
        elif what == 'znovu' and future:
            w.log.append(f'znovu ({step_back(w, w.journal.redo)})')
            past.append(now)
            want, now = future.pop(), snapshot(w)
            assert now == want, f'Znovu nezopakovalo {changed(want, now)}\n  {w.last()}'
        if w.rnd.random() < .05:
            w.restart()


# ---------- do složky zasahuje i jiný program ----------
def contents(*roots):
    out = set()
    for root in roots:
        for r, _d, fs in os.walk(root):
            for f in fs:
                if f != 'journal.json':
                    with open(os.path.join(r, f), encoding='utf-8') as fh:
                        out.add(fh.read())
    return out


def foreign_write(w, foreign):
    """Jiný program soubor přepíše, založí nebo smaže. Co přepsal nebo smazal sám, už se nehlídá."""
    folder, es = w.pick(1)
    what = w.rnd.choice(('přepsal', 'přepsal', 'založil', 'smazal'))
    text = f'CIZÍ {len(w.log)}' + 'x' * w.rnd.randint(0, 9)
    new = os.path.join(folder, f'{w.rnd.choice("fgh")}{w.rnd.randint(1, 5)}.txt')
    path = new if what == 'založil' else es[0].real if es else ''
    if not path or (what == 'založil' and os.path.exists(path)):
        return
    if what != 'založil':
        with open(path, encoding='utf-8') as fh:
            foreign.discard(fh.read())
    if what == 'smazal':
        os.remove(path)
    else:
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(text)
        foreign.add(text)
    w.log.append(f'jiný program {what} {w.rel(path)}: {text}')


def photo_again(w, foreign):
    """Fotka uložená znovu z okna Staré fotky (místo obrázku stačí text): cizí soubor přitom nesmí přepsat ani se zálohou."""
    again, es = [p for p in w.photos if os.path.exists(p)], w.pick(1)[1]
    if not es:
        return
    scan = w.rnd.choice(again) if again and w.rnd.random() < .8 else es[0].real

    def run(rec):
        path, _ = fotopamet.target(scan, 1, 'png', None, 0, w.photos.get(scan))
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                assert fh.read() not in foreign, f'přepsal by cizí {w.rel(path)}\n  {w.last()}'
        rec.will_write(path)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(f'fotka {len(w.log)}'.ljust(40))
        w.photos[scan] = fotopamet.Saved(path, safeio.stamp(path), None)
        w.log.append(f'fotka z {w.rel(scan)} do {w.rel(path)}')
    w.act('staré fotky', run)


def step_journal(w, undo):
    """Zpět nebo Znovu tak, jak ho dělá okno: při upozornění uživatel zvolí „Pokračovat přesto“."""
    fn, word = (w.journal.undo, 'zpět') if undo else (w.journal.redo, 'znovu')
    try:
        try:
            e = fn()
        except filejournal.ConflictError:
            e, word = fn(force=True), word + ' přesto'
        w.log.append(f'{word} ({e.label if e else "nic"})')
    except OSError as ex:
        w.log.append(f'{word}: {ex}')


@pytest.mark.parametrize('seed', range(FROM * 5, TO * 5))
def test_prace_jineho_programu_nikdy_nezmizi(tmp_path, seed):
    w, foreign = Work(str(tmp_path), seed), set()
    for k in range(12):
        p = os.path.join(w.rnd.choice(w.folders()), f'{w.rnd.choice("fgh")}{w.rnd.randint(1, 5)}.txt')
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(f'původní {k}')

    def back(w):
        step_journal(w, True)

    def again(w):
        step_journal(w, False)

    def foreigner(w):
        foreign_write(w, foreign)

    def photo(w):
        photo_again(w, foreign)
    actions = (copy_or_move, copy_or_move, folder_copy_or_move, rename, new_folder, delete, batch_rename, Work.restart, photo, photo,
               back, back, back, again, again, foreigner, foreigner, foreigner, foreigner, foreigner)
    for _ in range(STEPS):
        w.rnd.choice(actions)(w)
        lost = foreign - contents(w.dir, w.backup)
        assert not lost, f'zmizelo beze stopy: {sorted(lost)}\n  {w.last()}'
