"""Sestavení přenosné verze pro Windows: python tools/build.py

Výstup: dist/PicsViewer/ (PicsViewer.exe, _internal/, config/, cache/, nastroj.json, CTI-MNE.txt, LICENSES.txt)
a dist/PicsViewer-<verze>-win64.zip. Bez instalace: složku stačí rozbalit kamkoli (i na flashku).
"""
import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
DIST = os.path.join(ROOT, 'dist')
BUILD = os.path.join(ROOT, 'build')
sys.path.insert(0, SRC)

EXCLUDE_MODULES = [
    'tkinter', 'unittest', 'pydoc_data', 'PySide6.QtQml', 'PySide6.QtQuick',
    'PySide6.QtQuickWidgets', 'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets', 'PySide6.QtSql', 'PySide6.QtTest',
    'PySide6.QtDBus', 'PySide6.QtXml', 'PySide6.QtConcurrent', 'PySide6.QtHelp', 'PySide6.QtDesigner',
    'PySide6.QtUiTools', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets', 'PySide6.QtMultimedia', 'PySide6.QtWebEngineCore',
    'numpy.tests', 'numpy.f2py', 'pymupdf', 'fitz', 'IPython', 'matplotlib', 'scipy', 'pytest', 'cryptography',
    'certifi', 'chardet', 'charset_normalizer', 'requests', 'urllib3', 'setuptools', 'pkg_resources',
]
DROP_BINARIES = re.compile(r'(opengl32sw|Qt6Quick|Qt6Qml|Qt6Pdf|Qt6VirtualKeyboard|Qt6OpenGL|qtvirtualkeyboard|'
                           r'qwebgl|qtuiotouch|Qt6Designer|Qt6Sql|qsqlite|'
                           # QtNetwork jen kvůli QLocalServer (jedna instance): bez TLS a síťových informací
                           r'qopensslbackend|qschannelbackend|qcertonlybackend|qnetworklistmanager|'
                           r'libssl-3-x64|libcrypto-3-x64|'
                           # OpenCV jen na obrázky: video (FFmpeg, 41 MB) se nepoužívá
                           r'opencv_videoio_ffmpeg)', re.I)


def version():
    from picsviewer import __version__
    return __version__


def build_info(v):
    """BUILD.json do balíku: verze, commit, datum, knihovny – čte ho okno O programu."""
    import datetime
    import json
    try:
        sha = subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        sha = 'neznámý'
    libs = {}
    for mod in ('PySide6', 'PIL', 'pillow_heif', 'pypdfium2', 'rawpy', 'numpy', 'pydicom', 'py7zr'):
        try:
            m = __import__(mod)
            libs[mod] = getattr(m, '__version__', '') or getattr(getattr(m, 'version', None), 'PYPDFIUM_INFO', '')
        except ImportError:
            libs[mod] = None
    info = {'version': v, 'commit': sha, 'built': datetime.datetime.now().isoformat(timespec='seconds'),
            'python': sys.version.split()[0], 'libs': {k: str(x) for k, x in libs.items()}}
    path = os.path.join(BUILD, 'BUILD.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1)
    return path


def make_icon(path):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])  # noqa: F841 – QPixmap potřebuje aplikaci
    from picsviewer.ui.icons import app_pixmap
    from picsviewer.core.imageio import qimage_to_pil
    im = qimage_to_pil(app_pixmap(256).toImage())
    im.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def write_spec(icon, info):
    hidden = ['pillow_heif', 'pillow_jxl', 'pypdfium2', 'pypdfium2_raw', 'rawpy', 'pydicom', 'py7zr', 'send2trash', 'cv2',
              'PIL.ImageCms', 'PySide6.QtSvg', 'PySide6.QtPrintSupport', 'PySide6.QtNetwork']
    spec = f'''# Vygenerováno tools/build.py – needitovat ručně
from PyInstaller.utils.hooks import collect_submodules, collect_data_files
import re
hidden = {hidden!r} + collect_submodules('pydicom') + collect_submodules('pillow_heif')
datas = collect_data_files('pydicom') + collect_data_files('pypdfium2_raw', include_py_files=False)
datas += [({os.path.join(SRC, 'picsviewer', 'resources')!r}, 'picsviewer/resources')]
datas += [({info!r}, 'picsviewer')]
a = Analysis([{os.path.join(ROOT, 'tools', 'pv_entry.py')!r}], pathex=[{SRC!r}], hiddenimports=hidden, datas=datas,
             excludes={EXCLUDE_MODULES!r}, noarchive=False, optimize=0)
drop = re.compile({DROP_BINARIES.pattern!r}, re.I)
a.binaries = [b for b in a.binaries if not drop.search(b[0])]
a.datas = [d for d in a.datas if not drop.search(d[0]) and '/translations/' not in d[0].replace(chr(92), '/')
           or 'qtbase_cs' in d[0]]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='PicsViewer', console=False, icon={icon!r},
          version=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='PicsViewer', upx=False)
'''
    path = os.path.join(BUILD, 'PicsViewer.spec')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(spec)
    return path


README = '''PicsViewer {v} – přenosný prohlížeč obrázků a dokumentů
=======================================================

Spuštění: PicsViewer.exe (instalace není potřeba; složku lze přesunout kamkoli, i na flashku).
Nastavení se ukládá do podsložky config\\ (PicsViewer.ini – lze upravit i ručně),
cache miniatur do cache\\. Smazáním obou složek se program vrátí do výchozího stavu.

Rychlý start
  Enter / dvojklik ... otevřít obrázek, složku nebo archiv (ZIP, 7z, TAR, CBZ)
  Šipky, Home, End ... další / předchozí / první / poslední
  PgDn / PgUp ........ skok o 50 souborů (nastavitelné)
  Mezerník ........... v prohlížeči přizpůsobit ↔ 100 %; v seznamu rychlý náhled
  Esc ................ zpět na seznam souborů
  F1 ................. všechny klávesy a funkce
  F2 F3 F4 F5 F6 F7 F8 F9 ... přejmenovat, zobrazit, upravit, kopírovat, přesunout, nová složka, smazat, převést
  Ctrl+D ............. oblíbené složky, Ctrl+1 … Ctrl+9 skok do oblíbené
  I nebo Alt+Enter ... informace o souboru (EXIF, GPS, histogram, formát)

Otevření souboru z Průzkumníka: pravé tlačítko → Otevřít v programu → Zvolit jinou aplikaci →
Další aplikace → Najít jinou aplikaci v počítači → PicsViewer.exe.

Zdrojový kód a novinky: https://github.com/OndrejKaplan-DRM/PicsViewer
'''

def post(app_dir, v):
    for sub in ('config', 'cache'):
        os.makedirs(os.path.join(app_dir, sub), exist_ok=True)
    with open(os.path.join(app_dir, 'config', 'README.txt'), 'w', encoding='utf-8') as fh:
        fh.write('Sem si PicsViewer ukládá nastavení (PicsViewer.ini).\n')
    with open(os.path.join(app_dir, 'cache', 'README.txt'), 'w', encoding='utf-8') as fh:
        fh.write('Cache miniatur (thumbs.db) a záznam chyb (PicsViewer.log). Lze kdykoli smazat.\n')
    from picsviewer.core import suite
    suite.write_manifest(app_dir)                                # podle něj PicsViewer najdou PDF-boy, OCR-boy a Paint-Boy
    with open(os.path.join(app_dir, 'CTI-MNE.txt'), 'w', encoding='utf-8-sig') as fh:
        fh.write(README.format(v=v))
    with open(os.path.join(ROOT, 'CREDITS.md'), encoding='utf-8') as src, \
            open(os.path.join(app_dir, 'LICENSES.txt'), 'w', encoding='utf-8-sig') as fh:
        fh.write(src.read())


def make_zip(app_dir, v):
    zpath = os.path.join(DIST, f'PicsViewer-{v}-win64.zip')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, compresslevel=7) as z:
        for base, _, files in os.walk(app_dir):
            for f in files:
                full = os.path.join(base, f)
                z.write(full, os.path.relpath(full, DIST))
    return zpath


def main():
    v = version()
    os.makedirs(BUILD, exist_ok=True)
    icon = os.path.join(BUILD, 'PicsViewer.ico')
    make_icon(icon)
    spec = write_spec(icon, build_info(v))
    shutil.rmtree(os.path.join(DIST, 'PicsViewer'), ignore_errors=True)
    subprocess.check_call([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', DIST,
                           '--workpath', os.path.join(BUILD, 'work'), spec])
    app_dir = os.path.join(DIST, 'PicsViewer')
    post(app_dir, v)
    z = make_zip(app_dir, v)
    import hashlib
    digest = hashlib.sha256(open(z, 'rb').read()).hexdigest()
    with open(z + '.sha256', 'w', encoding='ascii') as fh:
        fh.write(f'{digest}  {os.path.basename(z)}\n')
    size = sum(os.path.getsize(os.path.join(b, f)) for b, _, fs in os.walk(app_dir) for f in fs)
    print(f'Hotovo: {app_dir} ({size / 1e6:.1f} MB), {z} ({os.path.getsize(z) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
