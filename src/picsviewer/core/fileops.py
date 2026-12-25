"""Operace se soubory: kopírování, přesun, přejmenování, nová složka, mazání do Koše, rozbalení z archivu.

Konflikty jmen řeší volající přes funkci `ask(src, dst) -> 'overwrite' | 'skip' | 'rename' | 'cancel'`.
"""
import os
import re
import shutil

from . import notes, safeio, vfs, xmpmeta

INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


class Cancelled(Exception):
    """Zrušeno uživatelem; co se do té chvíle stihlo, je v `done`, `skipped` a `errors` (a jde vrátit)."""

    def __init__(self, done=(), skipped=(), errors=()):
        super().__init__('zrušeno')
        self.done, self.skipped, self.errors = list(done), list(skipped), list(errors)


def check_name(name: str) -> str:
    """Vrátí chybovou hlášku, nebo '' když je jméno platné ve Windows."""
    if not name or name in ('.', '..'):
        return 'Jméno nesmí být prázdné.'
    if INVALID.search(name):
        return 'Jméno nesmí obsahovat znaky < > : " / \\ | ? *'
    if name.rstrip(' .') != name:
        return 'Jméno nesmí končit mezerou ani tečkou.'
    if name.split('.')[0].upper() in RESERVED:
        return f'„{name}“ je ve Windows vyhrazené jméno.'
    return ''


def unique_name(folder: str, name: str) -> str:
    stem, ext = os.path.splitext(name)
    cand, i = name, 2
    while os.path.exists(os.path.join(folder, cand)):
        cand = f'{stem} ({i}){ext}'
        i += 1
    return cand


def _resolve(dst_dir, name, ask, src_desc):
    dst = os.path.join(dst_dir, name)
    if not os.path.exists(dst):
        return dst
    choice = ask(src_desc, dst) if ask else 'rename'
    if choice == 'cancel':
        raise Cancelled()
    if choice == 'skip':
        return None
    if choice == 'rename':
        return os.path.join(dst_dir, unique_name(dst_dir, name))
    return dst


def transfer(entries, dst_dir: str, move=False, ask=None, progress=None, rec=None):
    """Zkopíruje / přesune položky (i z archivu = rozbalení). Vrátí (hotovo, přeskočeno, chyby).

    rec: zapisovač deníku (filejournal.Recorder) – každá změna pak jde vrátit.
    """
    done, skipped, errors = [], [], []
    os.makedirs(dst_dir, exist_ok=True)
    for i, e in enumerate(entries):
        if progress and progress(i, len(entries), e.name) is False:
            raise Cancelled(done, skipped, errors)
        try:
            here = os.path.join(dst_dir, e.name)
            same = not e.inner and (safeio.key(os.path.dirname(os.path.abspath(e.real))) == safeio.key(dst_dir)
                                    or (os.path.exists(here) and safeio.same_file(e.real, here)))
            if same and move:                        # tentýž soubor, i když vede jinou cestou (disk × síťové jméno)
                skipped.append(e.vpath)
                continue
            if not e.inner and e.kind == 'dir' and _inside(dst_dir, e.real):
                raise OSError('složku nejde vložit do ní samotné')
            dst = _resolve(dst_dir, e.name, None if same else ask, e.vpath)
            if same:
                dst = os.path.join(dst_dir, unique_name(dst_dir, e.name))
            if dst is None:
                skipped.append(e.vpath)
                continue
            _transfer_one(e, dst, move, rec, ask, skipped)
            done.append(dst)
        except Cancelled:
            raise Cancelled(done, skipped, errors) from None
        except OSError as ex:
            errors.append(f'{e.name}: {ex.strerror or ex}')
    return done, skipped, errors


def _inside(path, folder):
    a, b = safeio.key(os.path.realpath(path)), safeio.key(os.path.realpath(folder))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


def _transfer_one(e, dst, move, rec, ask=None, skipped=None):
    sides = xmpmeta.companions(e.real) if e.kind == 'file' and not e.inner else []
    if e.kind == 'dir':
        _transfer_dir(e, dst, move, rec, ask, [] if skipped is None else skipped)
        return
    if rec is not None:
        rec.will_write(dst)
    if e.inner:
        safeio.write_bytes(dst, vfs.read_bytes(e), durable=False)
    elif move:
        safeio.move_file(e.real, dst)
        if rec is not None:
            rec.moved(e.real, dst)
    else:
        safeio.copy_file(e.real, dst)
    carry_sidecars(sides, e.real, dst, move, rec)
    if not e.inner:
        carry_note(e.real, dst, move, rec)


def move_one(src, dst, rec=None):
    """Přejmenuje nebo přesune jeden soubor i s vedlejším .xmp a poznámkou. Existující cíl se předtím zálohuje."""
    sides = xmpmeta.companions(src)
    if rec is not None and os.path.exists(dst) and not safeio.same_file(src, dst):
        rec.will_write(dst)
    safeio.move_file(src, dst)
    if rec is not None:
        rec.moved(src, dst)
    carry_sidecars(sides, src, dst, True, rec)
    carry_note(src, dst, True, rec)


def copy_one(e, dst, rec=None):
    """Zkopíruje jeden soubor (i z archivu) s vedlejším .xmp a poznámkou."""
    _transfer_one(e, dst, False, rec)


def carry_note(src, dst, move, rec=None):
    """Chytrá poznámka jde se souborem; chyba poznámky nesmí shodit operaci se souborem."""
    try:
        notes.carry(src, dst, move, rec)
    except OSError as ex:
        from . import activity
        activity.get().log('varovani', f'Poznámku se nepodařilo přenést: {ex}', src)


def carry_sidecars(sides, src, dst, move, rec=None):
    """Vedlejší .xmp (hodnocení, štítky) jde se souborem: přesun, kopie i přejmenování."""
    for side in sides:
        sdst = xmpmeta.companion_name(side, src, dst)
        if os.path.normcase(os.path.abspath(sdst)) == os.path.normcase(os.path.abspath(side)):
            continue
        if rec is not None:
            rec.will_write(sdst)
        if move:
            safeio.move_file(side, sdst)
            if rec is not None:
                rec.moved(side, sdst)
        else:
            safeio.copy_file(side, sdst)


def _transfer_dir(e, dst, move, rec, ask, skipped):
    """Složka: do nového jména celá naráz, do existující soubor po souboru (na každý stejný se ptá a zálohuje ho)."""
    if not os.path.exists(dst):
        if e.inner:
            _merge_archive(e, dst, rec, ask, skipped)
        elif move:
            safeio.move_dir(e.real, dst)
            if rec is not None:
                rec.moved(e.real, dst)
        else:
            if rec is not None:
                rec.created(dst)
            shutil.copytree(e.real, dst)
        return
    if not os.path.isdir(dst):
        raise OSError(f'„{os.path.basename(dst)}“ v cíli je soubor, ne složka')
    if e.inner:
        _merge_archive(e, dst, rec, ask, skipped)
        return
    for root, _dirs, files in os.walk(e.real):
        rel = os.path.relpath(root, e.real)
        tdir = _mkdir(dst if rel == '.' else os.path.join(dst, rel), rec)
        for f in sorted(files):
            src = os.path.join(root, f)
            target = _resolve(tdir, f, ask, src)
            if target is None:
                skipped.append(src)
                continue
            if rec is not None:
                rec.will_write(target)
            if move:
                safeio.move_file(src, target)
                if rec is not None:
                    rec.moved(src, target)
            else:
                safeio.copy_file(src, target)
    if move:
        for root, _dirs, _files in os.walk(e.real, topdown=False):
            try:
                os.rmdir(root)             # zůstanou jen složky s přeskočenými soubory
            except OSError:
                pass


def _mkdir(path, rec):
    if os.path.isdir(path):
        return path
    _mkdir(os.path.dirname(path), rec)
    os.mkdir(path)
    if rec is not None:
        rec.created(path)
    return path


def _merge_archive(e, dst, rec, ask, skipped):
    """Rozbalí složku z archivu. Jména, která by mířila mimo cílovou složku („..“, „C:“), vfs vůbec nepustí dál."""
    arc = vfs.get_archive(e.real)
    pre = e.inner.rstrip('/') + '/'
    root = safeio.key(dst)
    _mkdir(dst, rec)
    for name in arc.members:
        if not name.startswith(pre):
            continue
        parts = name[len(pre):].split('/')
        tdir = os.path.join(dst, *parts[:-1])
        if not vfs.safe_member(name) or not (safeio.key(tdir) + os.sep).startswith(root.rstrip(os.sep) + os.sep):
            skipped.append(name)
            continue
        target = _resolve(_mkdir(tdir, rec), parts[-1], ask, f'{e.real}: {name}')
        if target is None:
            skipped.append(name)
            continue
        if rec is not None:
            rec.will_write(target)
        safeio.write_bytes(target, arc.read(name), durable=False)


def rename(entry, new_name: str, rec=None) -> str:
    err = check_name(new_name)
    if err:
        raise ValueError(err)
    dst = os.path.join(os.path.dirname(entry.real), new_name)
    if os.path.exists(dst) and os.path.normcase(dst) != os.path.normcase(entry.real):
        raise FileExistsError(f'Soubor „{new_name}“ už existuje.')
    sides = xmpmeta.companions(entry.real) if entry.kind == 'file' else []
    safeio.patiently(os.rename, entry.real, dst)
    if rec is not None:
        rec.moved(entry.real, dst)
    carry_sidecars([s for s in sides if not os.path.exists(xmpmeta.companion_name(s, entry.real, dst))],
                   entry.real, dst, True, rec)
    if entry.kind == 'file':
        carry_note(entry.real, dst, True, rec)
    return dst


def new_folder(parent: str, name: str, rec=None) -> str:
    err = check_name(name)
    if err:
        raise ValueError(err)
    path = os.path.join(parent, name)
    os.makedirs(path)
    if rec is not None:
        rec.created(path)
    return path


def delete(entries, how='kos', rec=None):
    """Smaže položky. how: 'kos' = do Koše, 'zaloha' = přesun do zálohy deníku (disk bez Koše), 'natrvalo'.
    Vrátí (smazané, chyby)."""
    done, errors = [], []
    for e in entries:
        if e.inner is not None and e.kind != 'archive':
            errors.append(f'{e.name}: uvnitř archivu nelze mazat')
            continue
        try:
            sides = xmpmeta.companions(e.real) if e.kind == 'file' and not e.inner else []
            for path in [e.real] + sides:
                if how == 'kos':
                    from . import trash
                    trash.send(path)
                    if rec is not None:
                        rec.trashed(path)
                elif how == 'zaloha':
                    rec.remove(path)
                elif os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    safeio.patiently(os.remove, path)
            done.append(e.real)
        except Exception as ex:   # noqa: BLE001 – send2trash hází vlastní výjimky
            errors.append(f'{e.name}: {ex}')
    return done, errors
