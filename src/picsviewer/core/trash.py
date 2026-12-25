"""Koš: smazání (send2trash) a obnova konkrétního souboru zpět na původní místo.

Windows: X:\\$Recycle.Bin\\<SID>\\$Ixxxxxx nese původní cestu a čas smazání, $Rxxxxxx je obsah.
Linux (freedesktop): Trash/info/*.trashinfo + Trash/files/* (domovský koš i .Trash-<uid> na svazku).
Obnovuje se nejnovější smazání dané cesty od času `since`.
"""
import datetime
import os
import shutil
import sys
import threading
from urllib.parse import unquote


def available(path):
    """Má disk s touto cestou Koš? Síť, flashka a paměťová karta ho nemají a Windows by tam mazaly natrvalo."""
    if sys.platform != 'win32':
        return True
    import ctypes
    k32 = ctypes.windll.kernel32
    full = os.path.abspath(path)
    vol = ctypes.create_unicode_buffer(300)
    if full.startswith('\\\\') or not k32.GetVolumePathNameW(full, vol, 300):
        return False
    if k32.GetDriveTypeW(vol.value) != 3:                  # 3 = pevný disk
        return False
    return not _bin_disabled(k32, vol.value, full)


def _bin_disabled(k32, volume, full):
    """Nastavení Koše svazku: „Soubory nepřesouvat do Koše“ nebo soubor větší než jeho kapacita."""
    import ctypes
    import winreg
    guid = ctypes.create_unicode_buffer(100)
    if not k32.GetVolumeNameForVolumeMountPointW(volume, guid, 100):
        return False
    name = guid.value.strip('\\').rsplit('\\', 1)[-1].replace('Volume', '')
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\'
                            'BitBucket\\Volume\\' + name) as key:
            if winreg.QueryValueEx(key, 'NukeOnDelete')[0]:
                return True
            cap = winreg.QueryValueEx(key, 'MaxCapacity')[0] * 2**20
    except OSError:
        return False                                       # výchozí nastavení Windows: Koš zapnutý
    return bool(cap) and os.path.isfile(full) and os.path.getsize(full) > cap


def send(path):
    """Do Koše. Ve Windows vlastní SHFileOperationW ve vedlejším vlákně, ne send2trash.

    Proč (zjištěno přes cdb v CI): import send2trash volá platform.version() → dotaz WMI, který v hlavním vlákně
    založí a zruší COM; Windows pak uvolní Windows.Globalization.dll, na kterou má Qt uložený ukazatel
    (QLocale::uiLanguages přes WinRT), a příští práce QFileSystemModel spadne. Vedlejší vlákno COM hlavního vlákna
    nechá být.
    """
    if sys.platform != 'win32':
        from send2trash import send2trash
        send2trash(path)
        return
    err = []

    def run():
        try:
            _win_recycle(path)
        except Exception as e:   # noqa: BLE001 – předá se volajícímu
            err.append(e)
    t = threading.Thread(target=run, name='kos', daemon=True)
    t.start()
    t.join()
    if err:
        raise err[0]


def _win_recycle(path):
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [('hwnd', wintypes.HWND), ('wFunc', wintypes.UINT), ('pFrom', wintypes.LPCWSTR),
                    ('pTo', wintypes.LPCWSTR), ('fFlags', ctypes.c_ushort), ('fAnyOperationsAborted', wintypes.BOOL),
                    ('hNameMappings', ctypes.c_void_p), ('lpszProgressTitle', wintypes.LPCWSTR)]
    # SILENT | NOCONFIRMATION | ALLOWUNDO | NOERRORUI | WANTNUKEWARNING: kdyby Windows chtěly mazat natrvalo, zeptají se
    fo_delete, flags = 3, 0x0004 | 0x0010 | 0x0040 | 0x0400 | 0x4000
    full = os.path.abspath(path)
    if not os.path.lexists(full):
        raise FileNotFoundError(full)
    op = SHFILEOPSTRUCTW(None, fo_delete, full + '\0', None, flags, False, None, None)   # dvě nuly na konci
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc or op.fAnyOperationsAborted:
        raise OSError(rc or 1, f'Koš odmítl smazat soubor (kód {rc:#x})', full)
    if os.path.lexists(full):
        raise OSError(f'Soubor zůstal na místě (Koš na této jednotce možná není): {full}')


def restore(path, since=0.0):
    path = os.path.abspath(path)
    if os.path.lexists(path):
        raise OSError(f'{path}: na původním místě už něco je')
    found = _find_windows(path, since) if sys.platform == 'win32' else _find_xdg(path, since)
    if found is None:
        raise OSError(f'{os.path.basename(path)}: v Koši se soubor nenašel, obnovte ho z Koše ručně.')
    info, data, _ = found
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.move(data, path)
    try:
        os.remove(info)
    except OSError:
        pass
    return path


# ---------- Windows ----------
def parse_info_windows(raw):
    """Obsah souboru $I… → (původní cesta, čas smazání v sekundách Unixu)."""
    ver = int.from_bytes(raw[0:8], 'little')
    ft = int.from_bytes(raw[16:24], 'little')
    when = ft / 1e7 - 11644473600 if ft else 0.0
    if ver >= 2:
        n = int.from_bytes(raw[24:28], 'little')
        name = raw[28:28 + 2 * n].decode('utf-16-le', 'replace')
    else:
        name = raw[24:24 + 520].decode('utf-16-le', 'replace')
    return name.split('\0')[0], when


def _find_windows(path, since):
    root = os.path.splitdrive(path)[0] + '\\$Recycle.Bin'
    best = None
    try:
        sids = list(os.scandir(root))
    except OSError:
        return None
    for sid in sids:
        try:
            names = os.listdir(sid.path)
        except OSError:
            continue           # koše jiných uživatelů nejsou přístupné
        for n in names:
            if not n.startswith('$I'):
                continue
            info = os.path.join(sid.path, n)
            try:
                with open(info, 'rb') as fh:
                    orig, when = parse_info_windows(fh.read())
            except OSError:
                continue
            data = os.path.join(sid.path, '$R' + n[2:])
            if (os.path.normcase(orig) == os.path.normcase(path) and when >= since and os.path.lexists(data)
                    and (best is None or when > best[2])):
                best = (info, data, when)
    return best


# ---------- Linux (freedesktop.org) ----------
def _xdg_dirs(path):
    home = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    dirs = [(os.path.join(home, 'Trash'), '')]
    uid = str(os.getuid()) if hasattr(os, 'getuid') else '0'
    d = os.path.dirname(path)
    while True:
        dirs += [(os.path.join(d, '.Trash-' + uid), d), (os.path.join(d, '.Trash', uid), d)]
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return dirs


def _find_xdg(path, since):
    best = None
    for tdir, top in _xdg_dirs(path):
        info_dir = os.path.join(tdir, 'info')
        if not os.path.isdir(info_dir):
            continue
        for n in os.listdir(info_dir):
            if not n.endswith('.trashinfo'):
                continue
            info = os.path.join(info_dir, n)
            orig, when = '', 0.0
            try:
                with open(info, encoding='utf-8') as fh:
                    for line in fh:
                        if line.startswith('Path='):
                            orig = unquote(line[5:].strip())
                        elif line.startswith('DeletionDate='):
                            when = datetime.datetime.fromisoformat(line[13:].strip()).timestamp()
            except (OSError, ValueError):
                continue
            if top and not os.path.isabs(orig):
                orig = os.path.join(top, orig)
            data = os.path.join(tdir, 'files', n[:-len('.trashinfo')])
            if (os.path.abspath(orig) == path and when >= since - 1 and os.path.lexists(data)
                    and (best is None or when > best[2])):
                best = (info, data, when)
    return best
