"""Deník změn souborů se zálohami: každou změnu na disku jde vrátit (Ctrl+Z) a znovu provést (Ctrl+Y).

Záznam = jedna akce uživatele (může zahrnovat víc souborů), skládá se z položek:
  swap  – dvě verze jedné cesty: jedna leží na disku, druhá v záloze (kterákoli může „nebýt“).
          Pokrývá uložení přes soubor, otočení, přepsání při kopii i nově vytvořený soubor.
  move  – přesun nebo přejmenování src → path
  trash – smazání do Koše; vrácení = obnova z Koše, znovu = opět do Koše
  meta  – hodnocení a štítky v XMP uvnitř souboru: pamatuje si jen pole před a po (bez kopie celého souboru)
Vrácení prochází položky pozpátku, znovu provedení popředu. Před oběma se ověří, že dotčené cesty jsou
ve stavu, v jakém je akce zanechala (velikost a čas změny); jinak ConflictError a volající se zeptá.
U složky, kterou akce vytvořila, se porovnává i obsah: co do ní mezitím přidal někdo jiný, nesmí Zpět odnést bez dotazu.
Vrácení proběhne celé, nebo vůbec. Co by přišlo o místo kvůli „pokračovat přesto“, se nemaže, končí v BackUp/odlozeno.
Deník přežije restart (journal.json ve složce BackUp). Dvě okna programu sdílejí jednu složku: každé vrací jen své změny
a zápis nechá v souboru i záznamy toho druhého.
"""
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field, fields

from . import activity, safeio, trash

MAX_ENTRIES = 100
ASIDE = 'odlozeno'                                   # cizí obsah, který ustoupil vrácení; program ho sám nemaže
SYSTEM_FILES = {'thumbs.db', 'desktop.ini'}          # zakládá Průzkumník sám


class ConflictError(Exception):
    """Soubor se od zapsané změny změnil – vrácení by přepsalo cizí práci."""


@dataclass
class Item:
    op: str                    # swap | move | trash | meta
    path: str
    src: str = ''              # move: původní cesta
    backup: str = ''           # swap: druhá verze souboru
    data: str = ''             # meta: JSON {before, after, keep_mtime}
    was: str = ''              # swap: jméno na disku, když se od cesty liší velikostí písmen (Foto.gif × foto.gif)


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
    forced: bool = False       # vráceno nebo znovu provedeno přes upozornění: v záloze leží i cizí práce

    @property
    def paths(self):
        out = []
        for i in self.items:
            out += [i.path] + ([i.src] if i.src else [])
        return out


ITEM_FIELDS = {f.name for f in fields(Item)}
ENTRY_FIELDS = {f.name for f in fields(Entry)}


def _states(e):
    """Stav všech cest záznamu; u složek, které akce vytvořila, i s obsahem."""
    made = {i.path for i in e.items if i.op == 'swap'}
    return {p: _state(p, p in made) for p in e.paths}


def _state(path, inside=False):
    """Stav cesty: None = není, [velikost, čas] = soubor, 'dir' = složka (s `inside` i otisk toho, co v ní je)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    if not os.path.isdir(path):
        return [st.st_size, round(st.st_mtime, 3)]
    return _content(path) if inside else 'dir'


def _content(folder):
    """['dir', počet souborů, otisk jmen a časů]: pozná se podle něj, že ve složce přibyla nebo se změnila cizí věc."""
    h, n = hashlib.sha1(), 0
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            if f.lower() in SYSTEM_FILES:
                continue
            p = os.path.join(root, f)
            try:
                when = round(os.stat(p).st_mtime, 3)
            except OSError:
                when = None
            h.update(f'{os.path.relpath(p, folder)}|{when}\n'.encode('utf-8', 'surrogatepass'))
            n += 1
    return ['dir', n, h.hexdigest()[:16]]


def _renamed(e, path, back):
    """Jak se soubor jmenoval před přesuny záznamu (back) nebo po nich; None = přesun se ho netýká."""
    out = None
    for it in reversed(e.items) if back else e.items:
        if it.op == 'move':
            a, b = (it.path, it.src) if back else (it.src, it.path)
            p, a_key = os.path.normcase(out or path), os.path.normcase(a)
            if p == a_key or p.startswith(a_key.rstrip(os.sep) + os.sep):
                out = b + (out or path)[len(a):]
    return out


def _move(a, b):
    if os.path.isdir(b) and not os.path.isdir(a):
        raise OSError(f'{b}: cíl je složka')
    os.makedirs(os.path.dirname(b) or '.', exist_ok=True)
    if os.path.isdir(a) and not os.path.islink(a):
        safeio.move_dir(a, b)
    else:
        safeio.move_file(a, b)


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
            name = safeio.true_name(path)
            it.was = name if name != os.path.basename(path) else ''
        self.e.items.append(it)

    def created(self, path):
        """Nová položka (soubor nebo složka), která předtím neexistovala."""
        self.e.items.append(Item('swap', path, backup=self._slot(path)))

    def moved(self, src, dst):
        self.e.items.append(Item('move', dst, src=src))

    def will_touch(self, path):
        """Před zápisem štítků do souboru. Ten se nezálohuje, stačí jeho stav: Zpět podle něj pozná cizí změnu."""
        self.e.before.setdefault(path, _state(path))

    def meta(self, path, before, after, keep_mtime=True):
        """Změna údajů uvnitř souboru (volat PO zápisu): (hodnocení, značka, štítky), nebo pole pro `inplace.put`."""
        self.e.items.append(Item('meta', path, data=json.dumps(
            {'before': before, 'after': after, 'keep_mtime': bool(keep_mtime)}, ensure_ascii=False)))

    def trashed(self, path):
        self.e.items.append(Item('trash', path))

    def remove(self, path):
        """Smaže soubor nebo složku přesunem do zálohy (disky bez Koše). Vrácení ji přesune zpět."""
        it = Item('swap', path, backup=self._slot(path))
        _move(path, it.backup)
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
                items = [Item(**{k: v for k, v in i.items() if k in ITEM_FIELDS}) for i in e['items']]
                for i in items:
                    i.backup = i.backup and os.path.join(self.folder, e['id'], os.path.basename(i.backup))
                out[e['id']] = Entry(**{**{k: v for k, v in e.items() if k in ENTRY_FIELDS}, 'items': items})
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
        e.after = _states(e)
        with self.lock:
            for old in [x for x in self.entries if x.undone]:   # nová akce zahodí vrácené (jako v editoru)
                self._drop_files(old)
            self.entries = [x for x in self.entries if not x.undone] + [e]
            extra = len(self.entries) - MAX_ENTRIES
            for old in [x for x in self.entries[:-1] if not self._last_copy(x)][:max(0, extra)]:
                self._drop_files(old)
                self.entries.remove(old)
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
        self._run(e, True, force)
        was, e.undone = e.before, True
        e.before = _states(e)
        self._retouched(e, was)
        self._changed()
        self._log('vraceno', e)
        return e

    def redo(self, entry=None, force=False):
        e = self._ready(entry, self.first_undone, True)
        if e is None:
            return None
        if not force:
            self._check(e, e.before)
        self._run(e, False, force)
        was, e.undone = e.after, False
        e.after = _states(e)
        self._retouched(e, was)
        self._changed()
        self._log('znovu', e)
        return e

    def _run(self, e, undo, force):
        """Všechno, nebo nic: když uprostřed selže jeden soubor (drží ho jiný program), hotové položky se vrátí."""
        e.forced = e.forced or force
        done, self._moved_aside = [], []
        try:
            for it in reversed(e.items) if undo else list(e.items):
                self._apply(e, it, undo, force)
                done.append(it)
        except Exception as ex:
            for it in reversed(done):
                try:
                    self._apply(e, it, not undo, force)
                except Exception as ex2:   # noqa: BLE001 – vrátit co nejvíc; co nešlo, je v pracovním deníku
                    activity.get().log('chyba', f'Návrat po nepovedeném vrácení selhal: {ex2}', it.path)
            for path, dst in self._moved_aside:
                if not os.path.lexists(path):
                    _move(dst, path)
            if isinstance(ex, OSError):
                name = os.path.basename(str(ex.filename or it.path))
                raise OSError(f'{ex.strerror or ex}: {name}. Nic se nezměnilo.') from ex
            raise

    def _retouched(self, e, was):
        """Zápis štítků mění velikost souboru i při vrácení. Sousední záznamy ji převezmou, jinak se další Zpět ptá.

        Soubor se v nich mohl jmenovat jinak, stopa proto vede i přes přejmenování a přesuny, také celých složek.
        `was` = stav před touto změnou: kde navazuje jiný, soubor mezitím změnil jiný program a dotaz tam patří.
        """
        at = next((k for k, x in enumerate(self.entries) if x is e), None)
        if at is None:
            return
        near = self.entries[:at][::-1] if e.undone else self.entries[at + 1:]
        for p in {i.path for i in e.items if i.op == 'meta'}:
            new, old = _state(p), was.get(p)
            for x in near:
                seen = x.after if e.undone else x.before
                k = next((q for q in seen if os.path.normcase(q) == os.path.normcase(p)), None)
                if k is not None:
                    if old is not None and seen[k] != old:
                        break
                    old, seen[k] = seen[k], new
                there = _renamed(x, p, e.undone)
                if there is None and k is not None:
                    break
                p = there or p

    def _aside(self, path):
        """Cizí soubor stojí vrácení v cestě a uživatel chce pokračovat: odloží se, nepřepíše."""
        folder = os.path.join(self.folder, ASIDE, f'{time.strftime("%Y-%m-%d_%H%M%S")}_{uuid.uuid4().hex[:4]}')
        dst = os.path.join(folder, os.path.basename(path.rstrip('/\\')) or 'x')
        _move(path, dst)
        self._moved_aside.append((path, dst))
        activity.get().log('odlozeno', 'Soubor ustoupil vrácení změny, je v záloze', path, kam=dst)

    def _apply(self, e, it, undo, force=False):
        if it.op == 'swap':
            tmp = it.backup + '.swap'
            if os.path.lexists(it.path):
                _move(it.path, tmp)
            try:
                if os.path.lexists(it.backup):
                    _move(it.backup, it.path)
            except OSError:
                if os.path.lexists(tmp):           # záloha nejde přečíst: soubor se vrátí na své místo
                    _move(tmp, it.path)
                raise
            if os.path.lexists(tmp):
                _move(tmp, it.backup)
            if undo and it.was and os.path.lexists(it.path):
                safeio.patiently(os.rename, it.path, os.path.join(os.path.dirname(it.path), it.was))
        elif it.op == 'move':
            a, b = (it.path, it.src) if undo else (it.src, it.path)
            if force and os.path.lexists(a) and os.path.lexists(b) and not safeio.same_file(a, b):
                self._aside(b)
            _move(a, b)
        elif it.op == 'trash':
            if undo:
                trash.restore(it.path, since=e.time - 5)
            else:
                trash.send(it.path)
        elif it.op == 'meta':
            from . import inplace, xmpmeta
            d = json.loads(it.data)
            said, keep = d['before' if undo else 'after'], d.get('keep_mtime', True)
            if isinstance(said, dict):
                inplace.put(it.path, said, keep)
            else:
                xmpmeta.write_embedded(it.path, *said, keep)

    def _check(self, e, expected):
        problems = []
        for p, want in expected.items():
            have = _state(p, isinstance(want, (list, tuple)) and want[:1] == ['dir'])
            if have != want:
                if have is None:
                    problems.append(f'{p}: už neexistuje')
                elif want is None:
                    problems.append(f'{p}: na místě je jiný soubor')
                elif have[:1] == ['dir'] and want[:1] == ['dir']:
                    problems.append(f'{p}: ve složce od té doby něco přibylo, zmizelo nebo se změnilo '
                                    f'(souborů {have[1]}, předtím {want[1]})')
                else:
                    problems.append(f'{p}: od té doby změněn')
        if problems:
            raise ConflictError('\n'.join(problems[:10]))

    # ---------- úklid ----------
    def _drop_files(self, e):
        folder = os.path.join(self.folder, e.id)
        if e.forced and os.path.isdir(folder):       # v záloze je i cizí práce, kterou slib dialogu nedovolí smazat
            try:
                _move(folder, os.path.join(self.folder, ASIDE, f'{time.strftime("%Y-%m-%d_%H%M%S")}_{e.id}'))
                return
            except OSError as ex:
                activity.get().log('chyba', f'Odložení zálohy selhalo, nechávám ji na místě: {ex}', folder)
                return
        shutil.rmtree(folder, ignore_errors=True)

    def _last_copy(self, e):
        """Drží záznam jedinou kopii smazaného souboru (disk bez Koše)? Nesmí vypadnout kvůli stovce dalších akcí."""
        return not e.undone and any(i.op == 'swap' and i.backup and e.after.get(i.path) is None
                                    and os.path.lexists(i.backup) for i in e.items)

    def _size(self, e):
        total = 0
        for root, _, files in os.walk(os.path.join(self.folder, e.id)):
            total += sum(os.path.getsize(os.path.join(root, f)) for f in files)
        return total

    def kept(self):
        """(počet, bajty) smazaných souborů, které jsou už jen tady: disk, ze kterého zmizely, nemá Koš."""
        sizes = [self._size(e) for e in self.entries if self._last_copy(e)]
        return len(sizes), sum(sizes)

    def _prune(self):
        """Místo se uvolňuje od nejstarší akce. Jediná kopie smazaného souboru zůstává, počítá s ní dotaz na mazání."""
        sizes = {e.id: self._size(e) for e in self.entries}
        total = sum(sizes.values())
        for old in [x for x in self.entries[:-1] if not self._last_copy(x)]:
            if total <= self.max_bytes:
                break
            total -= sizes[old.id]
            self._drop_files(old)
            self.entries.remove(old)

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
