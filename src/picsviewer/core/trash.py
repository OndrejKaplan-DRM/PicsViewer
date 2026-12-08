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


def send(path):
    """Do Koše. Ve Windows ve vlastním vlákně: SHFileOperation si v hlavním vlákně zakládá a ruší COM, a tím
    rozbil Qt (pád v QLocale::uiLanguages → WinRT při příští práci QFileSystemModel; nalezeno přes cdb v CI)."""
    from send2trash import send2trash
    if sys.platform != 'win32':
        send2trash(path)
        return
    err = []

    def run():
        try:
            send2trash(path)
        except Exception as e:   # noqa: BLE001 – předá se volajícímu
            err.append(e)
    t = threading.Thread(target=run, name='kos', daemon=True)
    t.start()
    t.join()
    if err:
        raise err[0]


def restore(path, since=0.0):
    path = os.path.abspath(path)
    if os.path.lexists(path):
        raise OSError(f'{path}: na původním místě už něco je')
    found = _find_windows(path, since) if sys.platform == 'win32' else _find_xdg(path, since)
    if found is None:
        raise OSError(f'{os.path.basename(path)}: v Koši jsem soubor nenašla – obnovte ho z Koše ručně.')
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
