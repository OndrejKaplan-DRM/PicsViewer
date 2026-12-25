"""Společné přípravy testů: cesta ke zdrojákům, Qt bez displeje, vzorky formátů v dočasné složce."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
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


def pump(app, sec):
    import time
    t = time.time()
    while time.time() - t < sec:
        app.processEvents()
        time.sleep(0.01)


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
