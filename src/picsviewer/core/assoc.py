"""Přiřazení přípon ve Windows (jen pro aktuálního uživatele, HKCU – bez práv správce).

Zapíše ProgID PicsViewer.Image, nabídku „Otevřít v programu“ (OpenWithProgids, Applications\\PicsViewer.exe)
a schopnosti programu (Capabilities + RegisteredApplications), aby se PicsViewer objevil v Nastavení →
Výchozí aplikace. Výchozí program Windows 10/11 programům nastavit nedovolí (UserChoice chrání hash): poslední
krok udělá uživatel jedním kliknutím v Nastavení nebo přes „Otevřít v programu → Vždy“.
Přenosný program: když se složka s programem přesune, refresh() opraví cestu v registru.
"""
import os
import sys

from . import outside

APP = 'PicsViewer'
PROGID = 'PicsViewer.Image'
CLASSES = 'Software\\Classes'
CAPS = f'Software\\{APP}\\Capabilities'
SETTINGS_URI = f'ms-settings:defaultapps?registeredAppUser={APP}'


def available():
    return sys.platform == 'win32'


def exe_path():
    return os.path.abspath(sys.executable) if getattr(sys, 'frozen', False) else ''


def _command(exe):
    return f'"{exe}" "%1"'


def _set(root, path, name, value):
    import winreg
    with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def _get(root, path, name=''):
    import winreg
    try:
        with winreg.OpenKey(root, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _delete_tree(root, path):
    import winreg
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
            while True:
                try:
                    sub = winreg.EnumKey(k, 0)
                except OSError:
                    break
                _delete_tree(root, f'{path}\\{sub}')
        winreg.DeleteKey(root, path)
    except OSError:
        pass


def _notify():
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)   # SHCNE_ASSOCCHANGED
    except (AttributeError, OSError):
        pass


def register(exts, exe=None):
    """Zaregistruje přípony (např. ['.jpg', '.png']). Vrátí počet zapsaných přípon."""
    import winreg
    exe = exe or exe_path()
    if not exe:
        raise OSError('Přiřazení přípon funguje jen ze sestaveného PicsViewer.exe.')
    hk = winreg.HKEY_CURRENT_USER
    cmd = _command(exe)
    _set(hk, f'{CLASSES}\\{PROGID}', '', 'Obrázek (PicsViewer)')
    _set(hk, f'{CLASSES}\\{PROGID}\\DefaultIcon', '', f'"{exe}",0')
    _set(hk, f'{CLASSES}\\{PROGID}\\shell\\open', 'FriendlyAppName', APP)
    _set(hk, f'{CLASSES}\\{PROGID}\\shell\\open\\command', '', cmd)
    app_key = f'{CLASSES}\\Applications\\{os.path.basename(exe)}'
    _set(hk, app_key, 'FriendlyAppName', APP)
    _set(hk, f'{app_key}\\shell\\open\\command', '', cmd)
    _set(hk, CAPS, 'ApplicationName', APP)
    _set(hk, CAPS, 'ApplicationDescription', 'Rychlý přenosný prohlížeč obrázků a dokumentů')
    _set(hk, 'Software\\RegisteredApplications', APP, CAPS)
    done = []
    for ext in exts:
        ext = ext if ext.startswith('.') else '.' + ext
        _set(hk, f'{CLASSES}\\{ext}\\OpenWithProgids', PROGID, '')
        _set(hk, f'{app_key}\\SupportedTypes', ext, '')
        _set(hk, f'{CAPS}\\FileAssociations', ext, PROGID)
        done.append(ext.lower())
    old = set(filter(None, (_get(hk, f'Software\\{APP}', 'Extensions') or '').split(';')))
    _set(hk, f'Software\\{APP}', 'Extensions', ';'.join(sorted(old | set(done))))
    _set(hk, f'Software\\{APP}', 'Exe', exe)
    _notify()
    return len(done)


def unregister(exe=None):
    """Odstraní vše, co register() zapsal (výchozí program zvolený uživatelem Windows samy vrátí)."""
    import winreg
    hk = winreg.HKEY_CURRENT_USER
    exts = [e for e in (_get(hk, f'Software\\{APP}', 'Extensions') or '').split(';') if e]
    for ext in exts:
        try:
            with winreg.OpenKey(hk, f'{CLASSES}\\{ext}\\OpenWithProgids', 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, PROGID)
        except OSError:
            pass
    _delete_tree(hk, f'{CLASSES}\\{PROGID}')
    _delete_tree(hk, f'{CLASSES}\\Applications\\{os.path.basename(exe or exe_path() or APP + ".exe")}')
    _delete_tree(hk, f'Software\\{APP}')
    try:
        with winreg.OpenKey(hk, 'Software\\RegisteredApplications', 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, APP)
    except OSError:
        pass
    _notify()
    return len(exts)


def status():
    """{přípona: 'výchozí' | 'nabízí se' } pro zaregistrované přípony; prázdné, když nic."""
    if not available():
        return {}
    import winreg
    hk = winreg.HKEY_CURRENT_USER
    out = {}
    for ext in filter(None, (_get(hk, f'Software\\{APP}', 'Extensions') or '').split(';')):
        choice = _get(hk, f'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\{ext}\\UserChoice',
                      'ProgId') or ''
        out[ext] = 'výchozí' if choice == PROGID or APP.lower() in choice.lower() else 'nabízí se'
    return out


def registered_exe():
    if not available():
        return ''
    import winreg
    return _get(winreg.HKEY_CURRENT_USER, f'Software\\{APP}', 'Exe') or ''


def refresh():
    """Přenosný program se přesunul: přepiše cestu v registru (jen když už byl zaregistrovaný)."""
    reg, exe = registered_exe(), exe_path()
    if reg and exe and os.path.normcase(reg) != os.path.normcase(exe):
        import winreg
        exts = [e for e in (_get(winreg.HKEY_CURRENT_USER, f'Software\\{APP}', 'Extensions') or '').split(';') if e]
        register(exts, exe)
        return True
    return False


def open_settings():
    try:
        outside.open_file(SETTINGS_URI)                          # Nastavení Windows, stránka výchozích aplikací
    except OSError:
        outside.open_file('ms-settings:defaultapps')
