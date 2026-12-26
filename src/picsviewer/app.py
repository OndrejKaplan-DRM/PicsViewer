"""Start programu: přenosné cesty, nastavení, vzhled, hlavní okno; přepínače pro samotest a diagnostiku.

PicsViewer.exe [--vykres | --stare-fotky] [soubor | složka] [--home SLOŽKA] [--selftest VÝSTUP.json] [--version]
"""
import argparse
import faulthandler
import os
import sys
import time
import traceback

T0 = time.perf_counter()

from . import __version__


def _parse(argv):
    p = argparse.ArgumentParser(prog='PicsViewer', add_help=True)
    p.add_argument('path', nargs='?', help='soubor nebo složka k otevření')
    p.add_argument('--vykres', dest='then', action='store_const', const='vector', help='soubor rovnou převést na čáry')
    p.add_argument('--stare-fotky', dest='then', action='store_const', const='old_photos', help='na skenu najít staré fotky')
    p.add_argument('--tutorial', nargs='?', type=int, const=0, metavar='ČÍSLO', help='výběr tutoriálů, nebo rovnou díl 1 až 20')
    p.add_argument('--home', help='složka pro config/ a cache/ (výchozí: vedle programu)')
    p.add_argument('--selftest', metavar='JSON', help='otestuje formáty a okno, výsledek zapíše do JSON a skončí')
    p.add_argument('--samples', metavar='SLOŽKA', help='složka se vzorky pro --selftest')
    p.add_argument('--version', action='store_true')
    p.add_argument('--bench-start', action='store_true', help=argparse.SUPPRESS)  # změří start a skončí (CI)
    return p.parse_args(argv)


def _excepthook(log_path):
    def hook(t, v, tb):
        text = ''.join(traceback.format_exception(t, v, tb))
        try:
            with open(log_path, 'a', encoding='utf-8') as fh:
                fh.write(text + '\n')
        except OSError:
            pass
        from .core import activity
        activity.get().log('chyba', f'{t.__name__}: {v}', '', zaznam=os.path.basename(log_path))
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


def _log_start(paths, act, win, quit_after=False):
    """Čas od spuštění procesu po první vykreslení okna – do Logy/start.log a do pracovního deníku."""
    from PySide6.QtCore import QTimer

    def done():
        ms = round((time.perf_counter() - T0) * 1000)
        win.start_ms = ms
        act.log('start', f'PicsViewer {__version__} spuštěn za {ms} ms', win.cwd or '', ms=ms)
        try:
            with open(paths.start_log, 'a', encoding='utf-8') as fh:
                fh.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")}\t{__version__}\t{ms} ms\n')
        except OSError:
            pass
        if quit_after:
            QTimer.singleShot(300, win.close)
            return
        QTimer.singleShot(3000, lambda: act.housekeeping() and act.log('uklid', 'Staré dny deníku sbaleny do Archivu'))
    QTimer.singleShot(0, done)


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
        faulthandler.enable(open(paths.crash_log, 'a', encoding='utf-8'))   # noqa: SIM115
    except OSError:
        pass
    sys.excepthook = _excepthook(str(paths.log))
    from .core import activity
    act = activity.install(activity.Activity(paths.denik, paths.archive))
    from .core import winshell
    winshell.keep_com_alive()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    _czech_qt(app)
    app.setApplicationName('PicsViewer')
    app.setOrganizationName('PicsViewer')
    settings = Settings(paths.ini)
    act.keep_days = settings.get('diary.keep_days')
    if args.tutorial is not None:           # vlastní proces nad cvičnou složkou: souborů, nastavení ani běžícího okna se netýká
        from .ui.lessons import window
        return window.run(app, paths, settings, args.tutorial)
    from .ui import instance
    chan = instance.channel_name(paths.home)
    start = os.path.abspath(args.path) if args.path else None
    if start and not args.bench_start and settings.get('ui.single_instance') and instance.send_to_running(chan, start, args.then):
        return 0      # běžící okno soubor otevřelo (dvojklik v Průzkumníku)
    paths.clean_temp()
    from .ui.mainwin import MainWindow
    win = MainWindow(paths, settings, start=start)
    win.show()
    if start and args.then:
        instance.then_do(win, args.then)
    _log_start(paths, act, win, quit_after=args.bench_start)
    if not args.bench_start:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1200, win.drafts.offer)
    if settings.get('ui.single_instance') and not args.bench_start:
        win.server = instance.serve(chan, win)
    from .core import assoc
    if assoc.available():
        try:
            assoc.refresh()       # přenosný program se přesunul: opravit cestu v registru
        except OSError:
            pass
    if settings.load_error:
        win.status_msg('Soubor nastavení byl poškozený: platí výchozí hodnoty, původní soubor je v config\\PicsViewer.ini.poskozeny.',
                       15000)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
