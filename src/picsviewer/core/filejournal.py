"""Deník změn souborů se zálohami: každou změnu na disku jde vrátit (Ctrl+Z) a znovu provést (Ctrl+Y).

Záznam = jedna akce uživatele (může zahrnovat víc souborů), skládá se z položek:
  swap  – dvě verze jedné cesty: jedna leží na disku, druhá v záloze (kterákoli může „nebýt“).
          Pokrývá uložení přes soubor, otočení, přepsání při kopii i nově vytvořený soubor.
  move  – přesun nebo přejmenování src → path
  trash – smazání do Koše; vrácení = obnova z Koše, znovu = opět do Koše
  meta  – hodnocení a štítky v XMP uvnitř souboru: pamatuje si jen pole před a po (bez kopie celého souboru)
Vrácení prochází položky pozpátku, znovu provedení popředu. Před oběma se ověří, že dotčené cesty jsou
ve stavu, v jakém je akce zanechala (velikost a čas změny); jinak ConflictError a volající se zeptá.
Deník přežije restart (journal.json ve složce BackUp). Dvě okna programu sdílejí jednu složku: každé vrací jen své změny
a zápis nechá v souboru i záznamy toho druhého.
"""
import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field

from . import activity, safeio, trash

MAX_ENTRIES = 100


class ConflictError(Exception):
    """Soubor se od zapsané změny změnil – vrácení by přepsalo cizí práci."""


@dataclass
class Item:
    op: str                    # swap | move | trash | meta
    path: str
    src: str = ''              # move: původní cesta
    backup: str = ''           # swap: druhá verze souboru
    data: str = ''             # meta: JSON {before, after, keep_mtime}


@dataclass
class Entry:
    id: str
    label: str
    items: list = field(default_factory=list)
    time: float = 0.0
    undone: bool = False
    after: dict = field(default_factory=dict)    # stav cest po provedení
    before: dict = field(default_factory=dict)   # stav cest po vrácení
    note: str = ''

    @property
    def paths(self):
        out = []
        for i in self.items:
            out += [i.path] + ([i.src] if i.src else [])
        return out


def _state(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return 'dir' if os.path.isdir(path) else [st.st_size, round(st.st_mtime, 3)]


def _move(a, b):
    if os.path.isdir(b) and not os.path.isdir(a):
        raise OSError(f'{b}: cíl je složka')
    os.makedirs(os.path.dirname(b) or '.', exist_ok=True)
    shutil.move(a, b)


class Recorder:
    """Zapisuje jednu akci. Volat will_write() PŘED zápisem souboru, moved()/trashed() PO operaci."""

    def __init__(self, journal, label):
        self.j = journal
        self.e = Entry(uuid.uuid4().hex[:12], label, [], time.time())
        self.dir = os.path.join(journal.folder, self.e.id)
        self.skipped = 0
        self.quiet = False         # volající zapíše do pracovního deníku vlastní, podrobnější řádek

    def _slot(self, path):
        os.makedirs(self.dir, exist_ok=True)
        return os.path.join(self.dir, f'{len(self.e.items)}_{os.path.basename(path.rstrip("/\\")) or "x"}')

    def will_write(self, path):
        """Soubor se bude přepisovat nebo nově vytvářet: záloha dosavadní verze (pokud existuje).

        Druhá záloha téže cesty se vynechá, jen když na ní od první leží vlastní zápis této akce. Když se tam mezitím
        něco přesunulo (dávkové přejmenování), je to cizí obsah a zálohuje se znovu.
        """
        k = os.path.normcase(path)
        last = next((i for i in reversed(self.e.items) if k in (os.path.normcase(i.path), os.path.normcase(i.src))), None)
        if last is not None and last.op == 'swap':
            return
        if os.path.isdir(path):
            self.skipped += 1      # slučování do existující složky se nevrací
            return
        it = Item('swap', path, backup=self._slot(path))
        if os.path.exists(path):
            shutil.copy2(path, it.backup)
        self.e.items.append(it)

    def created(self, path):
        """Nová položka (soubor nebo složka), která předtím neexistovala."""
        self.e.items.append(Item('swap', path, backup=self._slot(path)))

    def moved(self, src, dst):
        self.e.items.append(Item('move', dst, src=src))

    def meta(self, path, before, after, keep_mtime=True):
        """Změna hodnocení a štítků v souboru (volat PO zápisu); before/after = (hodnocení, značka, štítky)."""
        self.e.items.append(Item('meta', path, data=json.dumps(
            {'before': [before[0], before[1], list(before[2])], 'after': [after[0], after[1], list(after[2])],
             'keep_mtime': bool(keep_mtime)}, ensure_ascii=False)))

    def trashed(self, path):
        self.e.items.append(Item('trash', path))

    def remove(self, path):
        """Smaže soubor nebo složku přesunem do zálohy (disky bez Koše). Vrácení ji přesune zpět."""
        it = Item('swap', path, backup=self._slot(path))
        shutil.move(path, it.backup)
        self.e.items.append(it)

    def commit(self):
        self.e.items = [i for i in self.e.items                       # zápis, který vůbec nezačal, není změna
                        if i.op != 'swap' or os.path.lexists(i.path) or os.path.lexists(i.backup)]
        if self.skipped:
            self.e.note = f'{self.skipped} sloučených složek nejde vrátit'
        return self.j._commit(self.e, self.quiet)

    def cancel(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.commit()          # i při chybě uprostřed: co se stihlo, jde vrátit
        return False


class FileJournal:
    def __init__(self, folder, max_mb=2048):
        self.folder = str(folder)
        self.max_bytes = max_mb * 1024 * 1024
        self.entries = []
        self.lock = threading.Lock()
        self.listeners = []
        self._base = {}           # id → záznam, jak byl v souboru při posledním čtení nebo zápisu
        self._foreign = {}        # záznamy druhého okna: v souboru zůstanou, tady se nenabízejí
        os.makedirs(self.folder, exist_ok=True)
        self._load()

    # ---------- uložení deníku ----------
    @property
    def _index(self):
        return os.path.join(self.folder, 'journal.json')

    def _read(self):
        """Záznamy ze souboru podle id. None = soubor není nebo nejde přečíst, takže o cizích změnách nic nevíme.

        Zálohy leží vždy v `složka/id/`: cesta se skládá znovu, aby Zpět fungovalo i po přesunu programu jinam.
        """
        try:
            out = {}
            for e in json.loads(safeio.read_text(self._index)):
                items = [Item(**i) for i in e['items']]
                for i in items:
                    i.backup = i.backup and os.path.join(self.folder, e['id'], os.path.basename(i.backup))
                out[e['id']] = Entry(**{**e, 'items': items})
            return out
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def _load(self):
        disk = self._read()
        if disk is None and os.path.exists(self._index):
            safeio.keep_broken(self._index)
        self.entries = list((disk or {}).values())
        self._base = {e.id: asdict(e) for e in self.entries}

    def _merge(self):
        """Promítne sem, co mezitím udělalo druhé okno programu, a vrátí všechny záznamy pro zápis (i ty cizí).

        Co druhé okno vrátilo nebo vymazalo, platí i tady, pokud to tohle okno samo nezměnilo.
        """
        disk = self._read()
        if disk is not None:
            keep = []
            for e in self.entries:
                known = self._base.get(e.id)
                if known is not None and asdict(e) == known:      # tady beze změny: platí, co je v souboru
                    if e.id not in disk:
                        continue
                    e.__dict__.update(disk[e.id].__dict__)
                    self._base[e.id] = asdict(e)
                keep.append(e)
            self.entries = keep
            mine = {e.id for e in keep}
            self._foreign = {i: e for i, e in disk.items()
                             if i not in mine and (i in self._foreign or i not in self._base)}
        return sorted(self.entries + list(self._foreign.values()), key=lambda e: e.time)

    def _save(self):
        try:
            with safeio.exclusive(self._index):
                out = [asdict(e) for e in self._merge()]
                safeio.write_bytes(self._index, json.dumps(out, ensure_ascii=False).encode())
            self._base = {e['id']: e for e in out}
        except OSError as ex:      # chyba deníku nesmí zastavit práci se soubory, ale uživatel o ní má vědět
            activity.get().log('chyba', f'Deník změn se nepodařilo zapsat, po restartu nepůjde vrátit: {ex}', self._index)

    def _changed(self):
        self._save()
        self._notify()

    def _notify(self):
        for fn in list(self.listeners):
            fn()

    # ---------- záznam ----------
    def record(self, label):
        return Recorder(self, label)

    def _commit(self, e, quiet=False):
        if not e.items:
            shutil.rmtree(os.path.join(self.folder, e.id), ignore_errors=True)
            return None
        e.after = {p: _state(p) for p in e.paths}
        with self.lock:
            for old in [x for x in self.entries if x.undone]:   # nová akce zahodí vrácené (jako v editoru)
                self._drop_files(old)
            self.entries = [x for x in self.entries if not x.undone] + [e]
            while len(self.entries) > MAX_ENTRIES:
                self._drop_files(self.entries.pop(0))
            self._prune()
        self._changed()
        if not quiet:
            self._log('zmena', e)
        return e

    def _log(self, kind, e):
        it = e.items[0]
        data = {'polozek': len(e.items), 'popis': self.describe(e, with_time=False)}
        if it.op == 'move':
            data['z'] = it.src
        activity.get().log(kind, e.label, it.path, **data)

    # ---------- dotazy ----------
    def last_done(self):
        return next((e for e in reversed(self.entries) if not e.undone), None)

    def first_undone(self):
        return next((e for e in self.entries if e.undone), None)

    def done(self):
        return [e for e in self.entries if not e.undone]

    def undone(self):
        return [e for e in self.entries if e.undone]

    # ---------- vrácení a znovu ----------
    def _ready(self, entry, pick, undone):
        """Záznam k vrácení (undone=False) nebo znovu provedení; None = není co. Nejdřív se podívá, co udělalo druhé okno."""
        if entry is not None and entry.undone != undone:
            return None
        self._merge()
        e = entry or pick()
        if e is None:
            return None
        if e.undone != undone or all(x is not e for x in self.entries):
            self._notify()
            raise OSError('Druhé okno programu tuhle změnu mezitím vrátilo nebo vymazalo z historie. Nic se nezměnilo.')
        if any(i.op == 'swap' for i in e.items) and not os.path.isdir(os.path.join(self.folder, e.id)):
            raise OSError('Záloha této změny už na disku není. Nic se nezměnilo.')
        return e

    def undo(self, entry=None, force=False):
        e = self._ready(entry, self.last_done, False)
        if e is None:
            return None
        if not force:
            self._check(e, e.after)
        for it in reversed(e.items):
            self._apply(e, it, undo=True)
        e.undone = True
        e.before = {p: _state(p) for p in e.paths}
        self._changed()
        self._log('vraceno', e)
        return e

    def redo(self, entry=None, force=False):
        e = self._ready(entry, self.first_undone, True)
        if e is None:
            return None
        if not force:
            self._check(e, e.before)
        for it in e.items:
            self._apply(e, it, undo=False)
        e.undone = False
        e.after = {p: _state(p) for p in e.paths}
        self._changed()
        self._log('znovu', e)
        return e

    def _apply(self, e, it, undo):
        if it.op == 'swap':
            tmp = it.backup + '.swap'
            if os.path.lexists(it.path):
                _move(it.path, tmp)
            if os.path.lexists(it.backup):
                _move(it.backup, it.path)
            if os.path.lexists(tmp):
                os.replace(tmp, it.backup) if not os.path.isdir(tmp) else shutil.move(tmp, it.backup)
        elif it.op == 'move':
            a, b = (it.path, it.src) if undo else (it.src, it.path)
            _move(a, b)
        elif it.op == 'trash':
            if undo:
                trash.restore(it.path, since=e.time - 5)
            else:
                trash.send(it.path)
        elif it.op == 'meta':
            from . import xmpmeta
            d = json.loads(it.data)
            r, lab, kw = d['before' if undo else 'after']
            xmpmeta.write_embedded(it.path, r, lab, kw, d.get('keep_mtime', True))

    def _check(self, e, expected):
        problems = []
        for p, want in expected.items():
            have = _state(p)
            same = have == want or (want == 'dir' and have == 'dir')
            if not same:
                if have is None:
                    problems.append(f'{p}: už neexistuje')
                elif want is None:
                    problems.append(f'{p}: na místě je jiný soubor')
                else:
                    problems.append(f'{p}: od té doby změněn')
        if problems:
            raise ConflictError('\n'.join(problems[:10]))

    # ---------- úklid ----------
    def _drop_files(self, e):
        shutil.rmtree(os.path.join(self.folder, e.id), ignore_errors=True)

    def _size(self, e):
        total = 0
        for root, _, files in os.walk(os.path.join(self.folder, e.id)):
            total += sum(os.path.getsize(os.path.join(root, f)) for f in files)
        return total

    def _prune(self):
        sizes = [self._size(e) for e in self.entries]
        total = sum(sizes)
        while total > self.max_bytes and len(self.entries) > 1:
            old = self.entries.pop(0)
            total -= sizes.pop(0)
            self._drop_files(old)

    def clear(self):
        with self.lock:
            for e in self.entries:
                self._drop_files(e)
            self.entries = []
        self._changed()

    def describe(self, e, with_time=True):
        n = len({i.path for i in e.items})
        first = e.items[0]
        if n == 1 and first.op == 'move' and os.path.dirname(first.src) == os.path.dirname(first.path):
            names = f'{os.path.basename(first.src)} → {os.path.basename(first.path)}'
        elif n == 1:
            names = os.path.basename(first.path.rstrip('/\\'))
        else:
            names = f'{n} položek'
        when = time.strftime('%H:%M', time.localtime(e.time)) + '  ' if with_time else ''
        return f'{when}{e.label}: {names}'
