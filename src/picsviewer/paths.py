"""Přenosné cesty: konfigurace a cache žijí vedle programu (jako Total Commander).

Pořadí: proměnná PICSVIEWER_HOME > složka programu (exe) > při spuštění ze zdrojáků <repo>/portable.
Když do složky programu nejde zapisovat (např. Program Files), použije se %APPDATA%/PicsViewer.

Pracovní složky programu (jasná jména, 1.3):
    config/          nastavení (PicsViewer.ini)
    cache/           miniatury (thumbs.db) – lze kdykoli smazat
    BackUp/          zálohy pro Zpět / Znovu (dříve cache/undo; přesune se samo)
    PracovniDenik/   co se s programem dělo, den po dni (core/activity.py)
    Logy/            technické záznamy: chyby, pády, časy startu
    Archiv/          sbalené staré deníky a logy (zip po měsících)
    Docasne/         dočasné soubory; při startu se smaže, co nepatří běžícímu oknu
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

APP_NAME = 'PicsViewer'


def process_lock(d):
    """Zámek vedle složky (`jmeno.lock`); po pádu programu ho Qt pozná jako opuštěný podle čísla procesu."""
    from PySide6.QtCore import QLockFile
    lock = QLockFile(f'{d}.lock')
    lock.setStaleLockTime(0)
    return lock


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
        self.backup = self.home / 'BackUp'
        self.denik = self.home / 'PracovniDenik'
        self.logs = self.home / 'Logy'
        self.archive = self.home / 'Archiv'
        self.temp = self.home / 'Docasne'
        self._temp_locks = {}        # jméno složky → zámek (jen složky téhle instance)
        for d in (self.config, self.cache, self.logs, self.denik):
            d.mkdir(parents=True, exist_ok=True)
        self._migrate_undo()

    def _migrate_undo(self):
        """1.2 → 1.3: cache/undo → BackUp, cesty záloh v journal.json se přepíšou."""
        old = self.cache / 'undo'
        if not old.is_dir() or self.backup.exists():
            return
        try:
            shutil.move(str(old), str(self.backup))
            idx = self.backup / 'journal.json'
            if idx.exists():
                raw = json.loads(idx.read_text(encoding='utf-8'))
                a, b = str(old), str(self.backup)
                for e in raw:
                    for it in e.get('items', []):
                        if it.get('backup', '').startswith(a):
                            it['backup'] = b + it['backup'][len(a):]
                idx.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
        except (OSError, ValueError):
            pass

    def temp_dir(self, prefix):
        """Nová složka v Docasne se zámkem: dokud tenhle program běží, nesmaže ji ani jiné spuštěné okno."""
        d = self.temp / f'{prefix}_{time.time_ns()}'
        d.mkdir(parents=True)
        lock = process_lock(d)
        lock.tryLock(0)
        self._temp_locks[d.name] = lock
        return str(d)

    def free_temp(self, d):
        """Konec práce se složkou z `temp_dir`: smazat a odemknout (co drží Windows, uklidí příští start)."""
        shutil.rmtree(d, ignore_errors=True)
        lock = self._temp_locks.pop(os.path.basename(d), None)
        if lock is not None:
            lock.unlock()

    def clean_temp(self):
        """Smaže z Docasne zbytky po skončených programech; složky, se kterými se právě pracuje, nechá být."""
        self.temp.mkdir(parents=True, exist_ok=True)
        items = {p.name for p in self.temp.iterdir()}
        for name in {n.removesuffix('.lock') for n in items} - set(self._temp_locks):
            p, lock = self.temp / name, process_lock(self.temp / name)
            if not lock.tryLock(0):
                continue
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
            lock.unlock()
        return self.temp

    @property
    def ini(self) -> Path:
        return self.config / 'PicsViewer.ini'

    @property
    def thumbs_db(self) -> Path:
        return self.cache / 'thumbs.db'

    @property
    def log(self) -> Path:
        return self.logs / 'chyby.log'

    @property
    def crash_log(self) -> Path:
        return self.logs / 'pady.log'

    @property
    def start_log(self) -> Path:
        return self.logs / 'start.log'
