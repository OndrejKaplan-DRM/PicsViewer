"""Bezpečný zápis a přesun souborů: cíl se vymění naráz a až hotovým obsahem, nikdy nezůstane napůl zapsaný.

Zapisuje se do dočasného souboru ve stejné složce (`….pvtmp`), data se dotlačí na disk a teprve potom nahradí cíl.
Když cokoli selže (plný disk, vytažená flashka, chyba kodéru), původní soubor zůstane beze změny.
"""
import errno
import os
import shutil
import threading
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


_reading = {}         # cesta → kolik vlastních čtení na pozadí ji má otevřenou
_read_end = threading.Condition()
_gave_up = {}         # kdy naposledy čekání na cizí program nepomohlo


@contextmanager
def reading(path):
    """Čtení na pozadí (obrázek, miniatura). Kdo chce soubor přesunout nebo smazat, počká na něj v `patiently`."""
    k = os.path.normcase(path)
    with _read_end:
        _reading[k] = _reading.get(k, 0) + 1
    try:
        yield
    finally:
        with _read_end:
            _reading[k] -= 1
            if not _reading[k]:
                del _reading[k]
            _read_end.notify_all()


def _own_reading(paths, timeout=20):
    """True = soubor, složku s ním nebo něco v ní četl program sám na pozadí a už dočetl."""
    want = [os.path.normcase(p) for p in paths]

    def busy():
        return any(r == w or r.startswith(w + os.sep) or w.startswith(r + os.sep) for r in _reading for w in want)
    with _read_end:
        return busy() and _read_end.wait_for(lambda: not busy(), timeout)


def patiently(fn, *paths, always=False):
    """Přesun, přejmenování nebo smazání. Ve Windows nejde s otevřeným souborem hnout, proto se chyba neohlásí hned.

    Čte ho program sám na pozadí (Zpět hned po uložení, smazání při listování): počká, až dočte. Drží ho antivirus,
    indexer nebo jiný program: zkouší to 1,6 s. Když to nepomohlo, další soubory téže akce už nečekají (tisíc souborů
    ve složce bez práv by jinak trvalo půl hodiny); `always` = čekat pokaždé (zápis).
    """
    waits = [0.05, 0.15, 0.4, 1.0]
    while True:
        try:
            return fn(*paths)
        except PermissionError:
            if len(paths) > 1 and os.path.isdir(paths[-1]):
                raise
            if _own_reading(paths):
                continue
            if not waits or not always and time.monotonic() - _gave_up.get('kdy', -60) < 5:
                _gave_up['kdy'] = time.monotonic()
                raise
            time.sleep(waits.pop(0))


def replace(tmp, path, durable=True):
    """Nahradí cíl hotovým souborem."""
    if durable:
        sync(tmp)
    patiently(os.replace, tmp, path, always=True)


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


def read_text(path, encoding='utf-8'):
    """Přečte text. Když soubor na chvilku drží antivirus nebo druhé okno programu, zkusí to znovu."""
    for wait in (0.05, 0.15, 0.4, None):
        try:
            with open(path, encoding=encoding) as fh:
                return fh.read()
        except PermissionError:
            if wait is None or os.path.isdir(path):
                raise
            time.sleep(wait)


@contextmanager
def exclusive(path):
    """Přečíst, doplnit a zapsat smí naráz jen jedno okno programu (zámek `cesta.lock`, po pádu propadne za 10 s)."""
    from PySide6.QtCore import QLockFile
    lock = QLockFile(f'{path}.lock')
    lock.setStaleLockTime(10_000)
    lock.tryLock(3000)            # když to nevyjde (disk jen pro čtení), zápis se zkusí i tak
    try:
        yield
    finally:
        lock.unlock()


def keep_broken(path):
    """Nečitelný soubor odloží vedle (`….poskozeny`), než ho přepíše nový: dá se z něj ještě něco zachránit."""
    try:
        shutil.copy2(path, f'{path}.poskozeny')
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
        patiently(os.replace, src, dst)
        return
    except OSError as ex:
        if ex.errno != errno.EXDEV and getattr(ex, 'winerror', 0) != 17:      # 17 = jiný svazek
            raise
    copy_file(src, dst, durable=True)
    try:
        patiently(os.remove, src)
    except OSError as ex:
        raise OSError(f'zkopírováno, ale původní soubor nejde smazat ({ex.strerror or ex})') from ex


def _copy_missing(src, dst):
    if not os.path.lexists(dst):
        shutil.copy2(src, dst)
    return dst


def move_dir(src, dst):
    """Přesun složky (cíl nesmí existovat): celá, nebo vůbec. Mezi disky nejdřív celá kopie, zdroj se maže až potom.

    Když některý soubor drží jiný program, smazané se z kopie vrátí a složka zůstane, jak byla. Samotné shutil.move by
    po zamčeném souboru nechalo část souborů jen v kopii, o které volající po výjimce neví.
    """
    try:
        patiently(os.rename, src, dst)
        return
    except OSError as ex:
        if ex.errno != errno.EXDEV and getattr(ex, 'winerror', 0) != 17:      # 17 = jiný svazek
            raise
    try:
        shutil.copytree(src, dst, symlinks=True)
    except (OSError, shutil.Error):
        shutil.rmtree(dst, ignore_errors=True)
        raise
    try:
        shutil.rmtree(src)
    except OSError as ex:
        shutil.copytree(dst, src, symlinks=True, dirs_exist_ok=True, copy_function=_copy_missing)
        shutil.rmtree(dst, ignore_errors=True)
        name = os.path.basename(str(ex.filename or src))
        raise OSError(ex.errno, f'„{name}“ drží jiný program, složka zůstala, jak byla', src) from ex


def stamp(path):
    """[velikost, čas] souboru: podle nich se pozná, že ho mezitím někdo změnil. None = soubor není."""
    try:
        st = os.stat(path)
        return [st.st_size, round(st.st_mtime, 3)]
    except OSError:
        return None


def same_file(a, b):
    """Tentýž soubor i jinou cestou (namapovaný disk × \\\\server, odkaz, krátké jméno)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return key(a) == key(b)


def true_name(path):
    """Jméno souboru, jak je opravdu na disku: ve Windows je `foto.gif` i `Foto.GIF` tentýž soubor."""
    name = os.path.basename(path)
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL('kernel32')
        k.FindFirstFileW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.WIN32_FIND_DATAW)]
        k.FindFirstFileW.restype = wintypes.HANDLE
        k.FindClose.argtypes = [wintypes.HANDLE]
        found = wintypes.WIN32_FIND_DATAW()
        h = k.FindFirstFileW(path, ctypes.byref(found))
        if h is not None and h != wintypes.HANDLE(-1).value:
            k.FindClose(h)
            name = found.cFileName or name
    return name


def key(path):
    """Klíč pro porovnání cest: absolutní a ve Windows bez ohledu na velikost písmen."""
    return os.path.normcase(os.path.abspath(path))
