"""Společné přípravy testů: cesta ke zdrojákům, Qt bez displeje, vzorky formátů v dočasné složce."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
if os.name == 'nt':      # bez okna nemá Qt ve Windows žádné písmo a místo textu kreslí obdélníčky
    os.environ.setdefault('QT_QPA_FONTDIR', os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts'))
if sys.platform == 'win32':
    # platform.uname() se ve Windows ptá WMI (COM). Zavolat dřív než Qt: výsledek se uloží a pozdější volání
    # z knihoven už COM hlavního vlákna nerozhodí (offscreen Qt nemá OleInitialize, viz core/trash.py).
    import platform
    platform.uname()
    from picsviewer.core import winshell
    winshell.keep_com_alive()      # COM procesu nesmí skončit s vláknem Koše (viz core/winshell.py)


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(['test'])
    yield app


@pytest.fixture(scope='session')
def samples_dir(tmp_path_factory, qapp):
    from picsviewer import samples
    from picsviewer.core import imageio
    imageio.ensure_plugins()
    d = tmp_path_factory.mktemp('samples')
    samples.make_all(str(d))
    return str(d)


SMALL = (1264, 632)        # 1280 × 720 bez hlavního panelu, rámu a titulku okna


def _loading(app):
    for w in app.topLevelWidgets():
        v = getattr(w, 'viewer', None)
        if v is not None and getattr(w, 'mode', '') == 'viewer' and v.files and (v.result is None or v.result.draft):
            return True
    return False


def pump(app, sec, limit=20):
    """Nechá program běžet `sec` sekund. Když se ještě načítá obrázek (vytížený stroj), počká na něj."""
    import time
    t = time.time()
    while time.time() - t < sec or (_loading(app) and time.time() - t < limit):
        app.processEvents()
        time.sleep(0.01)


@pytest.fixture(autouse=True)
def small_screen(monkeypatch):
    """Okna se zkoušejí v místě, jaké mají na notebooku s Full HD a zvětšením Windows 150 % (1280 × 720 bodů)."""
    from picsviewer.ui import winsize
    monkeypatch.setattr(winsize, 'room', lambda win: SMALL)


@pytest.fixture(autouse=True)
def _cleanup_after_test():
    """Po každém testu smazat odložené objekty Qt a uklidit cykly – pád z úklidu se pak ukáže u viníka, ne o pár testů dál."""
    yield
    import gc
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    if QApplication.instance() is not None:
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()


@pytest.fixture(autouse=True)
def windows_locks(monkeypatch):
    """Zámky jako ve Windows: soubor, který má proces otevřený, nejde nahradit, přejmenovat ani smazat.

    V Linuxu to jde vždy, takže zapomenutý otevřený soubor (vícestránkový TIFF, PDF) odhalil až běh ve Windows."""
    if not os.path.isdir('/proc/self/fd'):
        yield
        return

    def guard(name):
        real = getattr(os, name)

        def run(*a, **kw):
            if not kw:
                held = set()
                for fd in os.listdir('/proc/self/fd'):
                    try:
                        held.add(os.readlink(f'/proc/self/fd/{fd}'))
                    except OSError:
                        pass
                for p in a:
                    if os.path.realpath(p) in held:
                        raise PermissionError(13, 'Soubor je otevřený (zámek jako ve Windows)', str(p))
            return real(*a, **kw)
        monkeypatch.setattr(os, name, run)
    for name in ('replace', 'rename', 'remove', 'unlink'):
        guard(name)
    yield


@pytest.fixture()
def win(qapp, samples_dir, tmp_path):
    """Hlavní okno nad složkou vzorků s vlastní domovskou složkou (testy může přepsat vlastním)."""
    from picsviewer.core import activity
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    paths = Paths(str(tmp_path / 'home'))
    activity.install(activity.Activity(paths.denik, paths.archive))
    w = MainWindow(paths, Settings(paths.ini), start=samples_dir)
    w.resize(1200, 800)
    w.show()
    pump(qapp, 0.4)
    yield w
    w.viewer.discard_edits()
    w.close()
    pump(qapp, 0.1)
    activity.install(None)
