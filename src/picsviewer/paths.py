"""Přenosné cesty: konfigurace a cache žijí vedle programu (jako Total Commander).

Pořadí: proměnná PICSVIEWER_HOME > složka programu (exe) > při spuštění ze zdrojáků <repo>/portable.
Když do složky programu nejde zapisovat (např. Program Files), použije se %APPDATA%/PicsViewer.
"""
import os
import sys
from pathlib import Path

APP_NAME = 'PicsViewer'


def _is_writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / '.write_test'
        probe.write_text('ok', encoding='ascii')
        probe.unlink()
        return True
    except OSError:
        return False


def program_dir() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _user_fallback() -> Path:
    base = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), '.config')
    return Path(base) / APP_NAME


def resolve_home(override: str | None = None) -> Path:
    env = override or os.environ.get('PICSVIEWER_HOME')
    if env:
        return Path(env)
    root = program_dir()
    home = root if getattr(sys, 'frozen', False) else root / 'portable'
    if _is_writable(home / 'config'):
        return home
    return _user_fallback()


class Paths:
    def __init__(self, override: str | None = None):
        self.home = resolve_home(override)
        self.config = self.home / 'config'
        self.cache = self.home / 'cache'
        self.portable = self.home != _user_fallback()
        for d in (self.config, self.cache):
            d.mkdir(parents=True, exist_ok=True)

    @property
    def ini(self) -> Path:
        return self.config / 'PicsViewer.ini'

    @property
    def thumbs_db(self) -> Path:
        return self.cache / 'thumbs.db'

    @property
    def log(self) -> Path:
        return self.cache / 'PicsViewer.log'
