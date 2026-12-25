"""Spuštění cizího programu z hotového exe.

PyInstaller si při startu PicsVieweru nastaví dvě věci, které se dědí: složku, kde Windows hledají knihovny (SetDllDirectoryW),
a proměnné prostředí (QT_PLUGIN_PATH, PATH) na vlastní Qt. Editor postavený na jiné verzi Qt by si pak vzal naše doplňky a okno by
neotevřel, jiný program by si načetl a držel naše knihovny a složka PicsVieweru by nešla vyměnit za novější. Proto se každý cizí
program spouští odsud a dostane prostředí takové, jaké bylo před startem PicsVieweru.
"""
import contextlib
import os
import subprocess
import sys
import threading

_lock = threading.RLock()


def _root():
    """Složka s knihovnami PicsVieweru v hotovém exe; při běhu ze zdrojáků ''."""
    base = getattr(sys, '_MEIPASS', '') if getattr(sys, 'frozen', False) else ''
    return os.path.normcase(os.path.abspath(base)) if base else ''


def environment():
    """Proměnné prostředí bez všeho, co ukazuje do složky s knihovnami PicsVieweru."""
    env, root = dict(os.environ), _root()
    if not root:
        return env
    for key, value in os.environ.items():
        if key.upper().startswith('_PYI_'):
            del env[key]
        elif root in os.path.normcase(value):
            keep = [p for p in value.split(os.pathsep) if not (os.path.normcase(p) + os.sep).startswith(root + os.sep)]
            if keep:
                env[key] = os.pathsep.join(keep)
            else:
                del env[key]
    return env


@contextlib.contextmanager
def clean():
    """Na okamžik spuštění vypne vlastní složku knihoven. Držet jen krátce: vlastní knihovny se podle ní taky hledají."""
    if os.name != 'nt' or not _root():
        yield
        return
    import ctypes
    api = ctypes.windll.kernel32
    with _lock:
        own = ctypes.create_unicode_buffer(32768)
        api.GetDllDirectoryW(len(own), own)
        api.SetDllDirectoryW(None)
        try:
            yield
        finally:
            if own.value:
                api.SetDllDirectoryW(own)


def start(argv, **kw):
    """subprocess.Popen pro cizí program."""
    with clean():
        return subprocess.Popen(argv, env=environment(), **kw)   # noqa: S603 – program vybral uživatel nebo patří k Windows


def run(argv, timeout=None, **kw):
    """subprocess.run se zachyceným výstupem; na výsledek se čeká už s vlastními knihovnami."""
    p = start(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise
    return subprocess.CompletedProcess(argv, p.returncode, out, err)


def open_file(target):
    """Otevře soubor, složku nebo stránku Nastavení tak, jak to mají Windows nastavené. Volání nebere proměnné, proto se
    na chvíli vymění vlastní."""
    with _lock, clean():
        own, env = dict(os.environ), environment()
        try:
            for key in own:
                if key not in env:
                    del os.environ[key]
                elif env[key] != own[key]:
                    os.environ[key] = env[key]
            os.startfile(target)                                 # noqa: S606 – otevření výchozím programem je záměr
        finally:
            for key, value in own.items():
                if os.environ.get(key) != value:
                    os.environ[key] = value
