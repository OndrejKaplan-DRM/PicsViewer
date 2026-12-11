"""RAR a CBR přes nainstalovaný 7-Zip (7z.exe): seznam členů a čtení jednoho souboru do paměti.

PicsViewer RAR neumí sám (licence UnRAR); použije 7-Zip, který ho čte. Hledá se v tomto pořadí: cesta z Nastavení,
7z.exe vedle programu (přenosně, i ve složce 7-Zip vedle), sourozenec v sadě Boy\\, registr 7-Zip, Program Files, PATH.
7za.exe RAR neumí – bere se jen, když nic jiného není (aspoň chybová hláška bude srozumitelná).
"""
import datetime
import os
import shutil
import subprocess
import sys

TIMEOUT = 60
_found = {}


class SevenZipError(OSError):
    pass


def _program_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def candidates(configured=''):
    out = []
    if configured:
        out.append(configured)
    pd = _program_dir()
    for base in (pd, os.path.dirname(pd)):
        for sub in ('', '7-Zip', '7zip'):
            out += [os.path.join(base, sub, n) for n in ('7z.exe', '7zz.exe')]
    if sys.platform == 'win32':
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for val in ('Path64', 'Path'):
                    try:
                        with winreg.OpenKey(hive, r'SOFTWARE\7-Zip') as k:
                            out.append(os.path.join(winreg.QueryValueEx(k, val)[0], '7z.exe'))
                    except OSError:
                        pass
        except ImportError:
            pass
        for env in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)'):
            if os.environ.get(env):
                out.append(os.path.join(os.environ[env], '7-Zip', '7z.exe'))
    for n in ('7z', '7zz', '7za'):
        w = shutil.which(n)
        if w:
            out.append(w)
    return out


def find(configured=''):
    """Cesta k 7z, nebo ''. Výsledek se pamatuje (podle nastavené cesty)."""
    if configured in _found:
        return _found[configured]
    exe = next((c for c in candidates(configured) if c and os.path.isfile(c)), '')
    _found[configured] = exe
    return exe


def reset():
    _found.clear()


def _run(args, configured=''):
    exe = find(configured)
    if not exe:
        raise SevenZipError('RAR a CBR otevřu s programem 7-Zip (zdarma na 7-zip.org). Nainstalujte ho, nebo dejte '
                            '7z.exe a 7z.dll vedle PicsViewer.exe, případně cestu v Nastavení → Soubory.')
    flags = 0x08000000 if sys.platform == 'win32' else 0     # CREATE_NO_WINDOW: bez blikajícího okna konzole
    try:
        r = subprocess.run([exe] + args, capture_output=True, timeout=TIMEOUT, creationflags=flags,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SevenZipError(f'7-Zip se nepodařilo spustit: {e}') from e
    if r.returncode not in (0, 1):     # 1 = varování (například neznámý konec archivu)
        err = r.stderr.decode('utf-8', 'replace').strip() or r.stdout.decode('utf-8', 'replace')[-400:]
        if 'Wrong password' in err or 'Can not open encrypted' in err or 'Enter password' in err:
            raise SevenZipError('Archiv je chráněný heslem – PicsViewer hesla nezadává.')
        raise SevenZipError(f'7-Zip archiv nepřečetl: {err.splitlines()[-1] if err else r.returncode}')
    return r.stdout


def parse_slt(text):
    """Výpis `7z l -slt -ba` → [(cesta, velikost, mtime)] jen souborů. Cesty s / místo \\."""
    out = []
    for block in text.replace('\r\n', '\n').split('\n\n'):
        rec = {}
        for line in block.split('\n'):
            k, sep, v = line.partition(' = ')
            if sep:
                rec[k.strip()] = v.strip()
        path = rec.get('Path')
        if not path or rec.get('Folder') == '+' or rec.get('Attributes', '').startswith('D'):
            continue
        try:
            size = int(rec.get('Size') or 0)
        except ValueError:
            size = 0
        mt = 0.0
        m = rec.get('Modified', '')
        if m:
            try:
                mt = datetime.datetime.strptime(m[:19], '%Y-%m-%d %H:%M:%S').timestamp()
            except ValueError:
                pass
        out.append((path, size, mt))
    return out


def list_members(path, configured=''):
    raw = _run(['l', '-slt', '-ba', '-sccUTF-8', '-p-', '--', path], configured)
    return parse_slt(raw.decode('utf-8', 'replace'))


def read(path, member, configured=''):
    """Obsah jednoho členu (member je jméno přesně jak ho vypsal 7-Zip)."""
    return _run(['e', '-so', '-sccUTF-8', '-p-', '--', path, member], configured)
