"""Start programu: přenosné cesty, nastavení, vzhled, hlavní okno; přepínače pro samotest a diagnostiku.

PicsViewer.exe [soubor | složka] [--home SLOŽKA] [--selftest VÝSTUP.json] [--version]
"""
import argparse
import faulthandler
import os
import sys
import traceback

from . import __version__


def _parse(argv):
    p = argparse.ArgumentParser(prog='PicsViewer', add_help=True)
    p.add_argument('path', nargs='?', help='soubor nebo složka k otevření')
    p.add_argument('--home', help='složka pro config/ a cache/ (výchozí: vedle programu)')
    p.add_argument('--selftest', metavar='JSON', help='otestuje formáty a okno, výsledek zapíše do JSON a skončí')
    p.add_argument('--samples', metavar='SLOŽKA', help='složka se vzorky pro --selftest')
    p.add_argument('--version', action='store_true')
    return p.parse_args(argv)


def _excepthook(log_path):
    def hook(t, v, tb):
        text = ''.join(traceback.format_exception(t, v, tb))
        try:
            with open(log_path, 'a', encoding='utf-8') as fh:
                fh.write(text + '\n')
        except OSError:
            pass
        sys.__stderr__ and sys.__stderr__.write(text)
        from PySide6.QtWidgets import QApplication, QMessageBox
        if QApplication.instance():
            QMessageBox.critical(None, 'PicsViewer – chyba', f'Nečekaná chyba (zapsáno do {log_path}):\n\n{v}')
    return hook


def _czech_qt(app):
    """České popisky standardních tlačítek a dialogů Qt (Ano/Ne, Uložit, Zrušit…)."""
    from PySide6.QtCore import QLibraryInfo, QTranslator
    dirs = [QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)]
    base = getattr(sys, '_MEIPASS', None)
    if base:
        dirs.append(os.path.join(base, 'PySide6', 'translations'))
    for d in dirs:
        tr = QTranslator(app)
        if tr.load('qtbase_cs', d):
            app.installTranslator(tr)
            app._pv_translator = tr
            return True
    return False


def main(argv=None):
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(__version__)
        return 0
    if args.selftest:
        from .selftest import run
        return run(args.selftest, args.samples, args.home)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from .paths import Paths
    from .settings import Settings
    paths = Paths(args.home)
    try:
        faulthandler.enable(open(paths.cache / 'crash.log', 'a', encoding='utf-8'))   # noqa: SIM115
    except OSError:
        pass
    sys.excepthook = _excepthook(str(paths.log))
    from .core import winshell
    winshell.keep_com_alive()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    _czech_qt(app)
    app.setApplicationName('PicsViewer')
    app.setOrganizationName('PicsViewer')
    settings = Settings(paths.ini)
    from .ui import instance
    chan = instance.channel_name(paths.home)
    start = os.path.abspath(args.path) if args.path else None
    if start and settings.get('ui.single_instance') and instance.send_to_running(chan, start):
        return 0      # běžící okno soubor otevřelo (dvojklik v Průzkumníku)
    from .ui.mainwin import MainWindow
    win = MainWindow(paths, settings, start=start)
    win.show()
    if settings.get('ui.single_instance'):
        win._instance_server = instance.serve(chan, win)
    from .core import assoc
    if assoc.available():
        try:
            assoc.refresh()       # přenosný program se přesunul: opravit cestu v registru
        except OSError:
            pass
    if settings.load_error:
        win.status_msg('Soubor nastavení byl poškozený – použity výchozí hodnoty.', 8000)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
