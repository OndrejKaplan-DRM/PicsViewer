"""Bezpečný zápis a přesun souborů: cíl se vymění naráz a až hotovým obsahem, nikdy nezůstane napůl zapsaný.

Zapisuje se do dočasného souboru ve stejné složce (`….pvtmp`), data se dotlačí na disk a teprve potom nahradí cíl.
Když cokoli selže (plný disk, vytažená flashka, chyba kodéru), původní soubor zůstane beze změny.
"""
import errno
import os
import shutil
import time
from contextlib import contextmanager


def _tmp(path):
    i = 0
    while True:
        t = f'{path}.pvtmp{i or ""}'
        if not os.path.lexists(t):
            return t
        i += 1


def sync(path):
    """Dotlačí data souboru na disk (jinak po výpadku proudu může zůstat správné jméno a prázdný obsah)."""
    try:
        fd = os.open(path, os.O_RDWR | getattr(os, 'O_BINARY', 0))
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass                      # síťový disk nebo flashka to nemusí umět; samotný zápis tím nepadá
    finally:
        os.close(fd)


def replace(tmp, path, durable=True):
    """Nahradí cíl hotovým souborem. Ve Windows soubor na chvilku drží antivirus nebo indexer – zkusí se to znovu."""
    if durable:
        sync(tmp)
    for wait in (0.05, 0.15, 0.4, 1.0, None):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if wait is None or os.path.isdir(path):
                raise
            time.sleep(wait)


@contextmanager
def writing(path, durable=True):
    """`with writing(cesta) as tmp:` zapsat do tmp; po úspěchu nahradí cíl, po chybě zmizí a cíl se nezmění."""
    tmp = _tmp(path)
    try:
        yield tmp
        replace(tmp, path, durable)
    finally:
        if os.path.lexists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def write_bytes(path, data, durable=True):
    with writing(path, durable) as tmp, open(tmp, 'wb') as fh:
        fh.write(data)
    return len(data)


def copy_file(src, dst, durable=False):
    """Kopie i s časem změny; existující cíl se vymění až hotovou kopií."""
    with writing(dst, durable) as tmp:
        shutil.copy2(src, tmp)


def move_file(src, dst):
    """Přesun souboru. Mezi disky nejdřív celá kopie, pak výměna cíle a zdroj se smaže až úplně nakonec."""
    try:
        os.replace(src, dst)
        return
    except OSError as ex:
        if ex.errno != errno.EXDEV and getattr(ex, 'winerror', 0) != 17:      # 17 = jiný svazek
            raise
    copy_file(src, dst, durable=True)
    try:
        os.remove(src)
    except OSError as ex:
        raise OSError(f'zkopírováno, ale původní soubor nejde smazat ({ex.strerror or ex})') from ex


def same_file(a, b):
    """Tentýž soubor i jinou cestou (namapovaný disk × \\\\server, odkaz, krátké jméno)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return key(a) == key(b)


def key(path):
    """Klíč pro porovnání cest: absolutní a ve Windows bez ohledu na velikost písmen."""
    return os.path.normcase(os.path.abspath(path))
