"""Operace se soubory: kopírování, přesun, přejmenování, nová složka, mazání do Koše, rozbalení z archivu.

Konflikty jmen řeší volající přes funkci `ask(src, dst) -> 'overwrite' | 'skip' | 'rename' | 'cancel'`.
"""
import os
import re
import shutil

from . import notes, vfs, xmpmeta

INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


class Cancelled(Exception):
    pass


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
            raise Cancelled()
        try:
            same = (not e.inner and os.path.normcase(os.path.dirname(os.path.abspath(e.real)))
                    == os.path.normcase(os.path.abspath(dst_dir)))
            if same and move:
                skipped.append(e.vpath)
                continue
            dst = _resolve(dst_dir, e.name, None if same else ask, e.vpath)
            if same:
                dst = os.path.join(dst_dir, unique_name(dst_dir, e.name))
            if dst is None:
                skipped.append(e.vpath)
                continue
            _transfer_one(e, dst, move, rec)
            done.append(dst)
        except Cancelled:
            raise
        except OSError as ex:
            errors.append(f'{e.name}: {ex.strerror or ex}')
    return done, skipped, errors


def _transfer_one(e, dst, move, rec):
    sides = xmpmeta.companions(e.real) if e.kind == 'file' and not e.inner else []
    _transfer_path(e, dst, move, rec)
    carry_sidecars(sides, e.real, dst, move, rec)
    if e.kind == 'file' and not e.inner:
        carry_note(e.real, dst, move, rec)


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
            if os.path.isfile(sdst):
                os.remove(sdst)
            shutil.move(side, sdst)
            if rec is not None:
                rec.moved(side, sdst)
        else:
            shutil.copy2(side, sdst)


def _transfer_path(e, dst, move, rec):
    existed = os.path.exists(dst)
    is_dir = e.kind == 'dir'
    if is_dir and existed and move:
        raise OSError(f'složka „{os.path.basename(dst)}“ v cíli už existuje')
    if rec is not None and not (is_dir and existed):
        if is_dir:
            rec.created(dst)
        else:
            rec.will_write(dst)
    if e.inner:
        if is_dir:
            _extract_dir(e, dst)
        else:
            with open(dst, 'wb') as fh:
                fh.write(vfs.read_bytes(e))
    elif move:
        if existed and not os.path.isdir(dst):
            os.remove(dst)
        shutil.move(e.real, dst)
        if rec is not None:
            rec.moved(e.real, dst)
    elif is_dir:
        if existed and rec is not None:
            rec.skipped += 1
        shutil.copytree(e.real, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(e.real, dst)


def _extract_dir(e, dst):
    arc = vfs.get_archive(e.real)
    pre = e.inner.rstrip('/') + '/'
    for name in arc.members:
        if name.startswith(pre):
            target = os.path.join(dst, *name[len(pre):].split('/'))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, 'wb') as fh:
                fh.write(arc.read(name))


def rename(entry, new_name: str, rec=None) -> str:
    err = check_name(new_name)
    if err:
        raise ValueError(err)
    dst = os.path.join(os.path.dirname(entry.real), new_name)
    if os.path.exists(dst) and os.path.normcase(dst) != os.path.normcase(entry.real):
        raise FileExistsError(f'Soubor „{new_name}“ už existuje.')
    sides = xmpmeta.companions(entry.real) if entry.kind == 'file' else []
    os.rename(entry.real, dst)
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


def delete(entries, recycle=True, rec=None):
    """Smaže do Koše (výchozí, jde vrátit přes rec) nebo trvale. Vrátí (smazané, chyby)."""
    done, errors = [], []
    for e in entries:
        if e.inner is not None and e.kind != 'archive':
            errors.append(f'{e.name}: uvnitř archivu nelze mazat')
            continue
        try:
            sides = xmpmeta.companions(e.real) if e.kind == 'file' and not e.inner else []
            for path in [e.real] + sides:
                if recycle:
                    from . import trash
                    trash.send(path)
                    if rec is not None:
                        rec.trashed(path)
                elif os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            done.append(e.real)
        except Exception as ex:   # noqa: BLE001 – send2trash hází vlastní výjimky
            errors.append(f'{e.name}: {ex}')
    return done, errors
