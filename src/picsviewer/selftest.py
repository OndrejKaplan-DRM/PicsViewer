"""Samotest hotového programu (PicsViewer.exe --selftest vysledek.json): vzorky všech formátů,
miniatury, vykreslení, převody, bezztrátové otočení, tisk do PDF, okno a snímky obrazovky.

Běží stejně ve Windows (CI na GitHubu) i v Linuxu; výsledek je JSON + PNG snímky vedle něj.
"""
import json
import os
import platform
import sys
import tempfile
import time
import traceback


def _pump(app, sec):
    t = time.time()
    while time.time() - t < sec:
        app.processEvents()
        time.sleep(0.01)


def run(out_json, samples_dir=None, home=None):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen' if not sys.platform.startswith('win') else 'windows')
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(['PicsViewer'])
    from . import __version__, samples
    from .core import imageio
    imageio.ensure_plugins()
    work = os.path.realpath(tempfile.mkdtemp(prefix='pvtest_'))   # Windows: TEMP bývá krátké jméno RUNNER~1
    samples_dir = samples_dir or os.path.join(work, 'samples')
    home = home or os.path.join(work, 'home')
    rep = {'version': __version__, 'python': sys.version.split()[0], 'platform': platform.platform(),
           'frozen': bool(getattr(sys, 'frozen', False)), 'checks': {}, 'formats': {}, 'timing_ms': {}}
    t0 = time.perf_counter()
    try:
        _imports(rep)
        made = samples.make_all(samples_dir)
        missing = sorted(set(EXPECTED_SAMPLES) - set(made))
        rep['checks']['samples_complete'] = {'ok': not missing, 'detail': f'{len(made)} vzorků',
                                             'error': f'chybí: {missing}' if missing else ''}
        _formats(rep, samples_dir)
        _conversions(rep, work)
        _lossless(rep, work)
        _printing(rep, work)
        _windows(rep, samples_dir)
        _ui(rep, app, samples_dir, home, os.path.dirname(os.path.abspath(out_json)))
    except Exception:   # noqa: BLE001 – samotest musí vždy zapsat výsledek
        rep['fatal'] = traceback.format_exc()
    rep['timing_ms']['total'] = round((time.perf_counter() - t0) * 1000)
    fails = [k for k, v in rep['checks'].items() if not v.get('ok')]
    fmt_fail = [k for k, v in rep['formats'].items() if not v.get('ok') and not v.get('expected_fail')]
    rep['summary'] = {'checks_failed': fails, 'formats_failed': fmt_fail,
                      'formats_ok': sum(1 for v in rep['formats'].values() if v.get('ok')),
                      'ok': not fails and not fmt_fail and 'fatal' not in rep}
    with open(out_json, 'w', encoding='utf-8') as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1, default=str)
    print(json.dumps(rep['summary'], ensure_ascii=False))
    return 0 if rep['summary']['ok'] else 1


def need(cond, msg):
    """Jako assert, ale přežije optimalizaci -O v sestaveném exe."""
    if not cond:
        raise AssertionError(msg)


def _check(rep, name, fn):
    t = time.perf_counter()
    try:
        detail = fn()
        rep['checks'][name] = {'ok': True, 'detail': detail}
    except Exception as e:   # noqa: BLE001
        rep['checks'][name] = {'ok': False, 'error': f'{type(e).__name__}: {e}', 'tb': traceback.format_exc()[-1500:]}
    rep['checks'][name]['ms'] = round((time.perf_counter() - t) * 1000)


EXPECTED_FAIL = {'postscript.eps'}   # bez Ghostscriptu se nevykreslí (správně hlásí chybu)
EXPECTED_SAMPLES = ['alfa.png', 'anim.gif', 'anim.png', 'anim.webp', 'archiv.7z', 'archiv.tar.gz', 'bitmapa.bmp',
                    'bitmapa.xbm', 'cmyk.jpg', 'ct.dcm', 'data.csv', 'dokument.pdf', 'dopis.docx', 'dve_strany.tif',
                    'format.rtf', 'fotky.zip', 'foto.avif', 'foto.heic', 'foto.jp2', 'foto.jxl', 'foto.webp',
                    'foto_exif.jpg', 'ikona.icns', 'ikona.ico', 'kniha.epub', 'komiks.cbz', 'netpbm.pbm', 'netpbm.pgm',
                    'netpbm.ppm', 'obyc.jpg', 'paint.msp', 'postscript.eps', 'poznamka.txt', 'prezentace.pptx',
                    'readme.md', 'rychly.qoi', 'sede16.png', 'sgi.sgi', 'stary.pcx', 'tabulka.xlsx', 'text.odt',
                    'textura.dds', 'textura.tga', 'vektor.svg']
OPTIONAL_MODULES = ['pillow_heif', 'pillow_jxl', 'pypdfium2', 'rawpy', 'numpy', 'pydicom', 'pydicom.pixels', 'py7zr',
                    'send2trash', 'PySide6.QtSvg', 'PySide6.QtPrintSupport', 'PIL.ImageCms', 'PIL.AvifImagePlugin']


def _imports(rep):
    """Každá volitelná knihovna se musí v balíku naimportovat (vyloučení modulu v buildu umí tiše vypnout formát)."""
    import importlib
    bad = {}
    for m in OPTIONAL_MODULES:
        try:
            importlib.import_module(m)
        except Exception as e:   # noqa: BLE001
            bad[m] = f'{type(e).__name__}: {e}'
    rep['checks']['imports'] = {'ok': not bad, 'detail': f'{len(OPTIONAL_MODULES)} modulů', 'error': json.dumps(bad)}


def _formats(rep, root):
    from .core import imageio, meta, vfs
    for e in sorted(vfs.list_dir(root, parent_entry=False), key=lambda x: x.name):
        r = {'expected_fail': e.name in EXPECTED_FAIL}
        t = time.perf_counter()
        try:
            th, m = imageio.thumbnail(e, 128)
            r['thumb'] = list(th.size) if th is not None else None
            doc = imageio.open_doc(e)
            im = imageio.render(doc, 0)
            r.update(kind=doc.kind, pages=doc.pages, animated=doc.animated, mode=im.mode, size=list(im.size))
            secs = meta.gather(e, doc, doc._pil if doc.kind == 'image' else None, im)
            r['sections'] = [s for s, _ in secs]
            doc.close()
            r['ok'] = r['thumb'] is not None
        except Exception as ex:   # noqa: BLE001
            r['ok'] = False
            r['error'] = f'{type(ex).__name__}: {ex}'
        r['ms'] = round((time.perf_counter() - t) * 1000, 1)
        rep['formats'][e.name] = r


def _conversions(rep, work):
    from PIL import Image
    from . import samples
    from .core import formatdb, saveimg
    out = os.path.join(work, 'conv')
    os.makedirs(out, exist_ok=True)
    src = {'RGBA': samples.base_image(alpha=True), 'RGB': samples.base_image(), 'L': samples.base_image().convert('L'),
           'P': samples.base_image().convert('P'), 'I;16': Image.new('I;16', (64, 48), 30000)}

    def run():
        res = {}
        for f in formatdb.writable_formats():
            for mode, im in src.items():
                p = os.path.join(out, f'{mode.replace(";", "")}_{f.id}{f.exts[0]}')
                try:
                    saveimg.save(im, p, f.write)
                    if f.id == 'pdf':
                        import pypdfium2 as pdfium
                        ok = len(pdfium.PdfDocument(p)) == 1
                        res[f'{f.id}<-{mode}'] = 'ok' if ok else 'PDF bez strany'
                        continue
                    with Image.open(p) as back:
                        ok = back.size == im.size or f.id in ('ico', 'icns')
                    res[f'{f.id}<-{mode}'] = 'ok' if ok else f'rozměr {back.size}'
                except Exception as e:   # noqa: BLE001
                    res[f'{f.id}<-{mode}'] = f'CHYBA {e}'
        bad = {k: v for k, v in res.items() if v != 'ok'}
        if bad:
            raise AssertionError(json.dumps(bad, ensure_ascii=False))
        return f'{len(res)} převodů OK'
    _check(rep, 'conversions', run)


def _lossless(rep, work):
    from PIL import Image, ImageChops
    from . import samples
    from .core import jpegexif

    def run():
        from PIL import ImageOps
        from .core import ops
        p = os.path.join(work, 'rot.jpg')
        samples.jpeg_with_exif(p, orientation=6)
        with open(p, 'rb') as fh:
            before = fh.read()
        with Image.open(p) as a:
            shown = ImageOps.exif_transpose(a).convert('RGB')
        seq = ['rotate_right', 'rotate_right', 'flip_h', 'rotate_left', 'flip_v', 'rotate_180']
        for op in seq:
            jpegexif.apply_op_to_file(p, op)
            shown = getattr(ops, op)(shown)
            with Image.open(p) as b:
                now = ImageOps.exif_transpose(b).convert('RGB')
            need(ImageChops.difference(shown, now).getbbox() is None, f'po {op} nesedí zobrazení')
        with open(p, 'rb') as fh:
            after = fh.read()
        need(len(before) == len(after), 'velikost souboru se změnila (překódování?)')
        n_diff = sum(1 for x, y in zip(before, after) if x != y)
        need(n_diff <= 2, f'změnilo se {n_diff} bajtů (má jen hodnota Orientation)')
        return f'{len(seq)} operací, zobrazení sedí, změněno {n_diff} B, data obrazu beze změny'
    _check(rep, 'lossless_jpeg_rotate', run)


def _printing(rep, work):
    from . import samples
    from .ui.printing import print_to_pdf

    def run():
        p = os.path.join(work, 'tisk.pdf')
        items = [('a', samples.base_image()), ('b', samples.base_image(200, 400))]
        o = {'mode': 'fit', 'scale': 100, 'margin': 10, 'center': True, 'caption': True, 'auto_orient': True}
        from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
        diag = {'printers': [x.printerName() for x in QPrinterInfo.availablePrinters()][:5],
                'default_valid': QPrinter().isValid()}
        try:
            from PySide6.QtCore import QLibraryInfo
            plug = os.path.join(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), 'printsupport')
            diag['printsupport'] = sorted(os.listdir(plug)) if os.path.isdir(plug) else f'chybí {plug}'
        except Exception as e:   # noqa: BLE001
            diag['printsupport'] = str(e)
        need(print_to_pdf(p, items, o), f'QPainter.begin selhal; {diag}')
        need(os.path.exists(p), f'PDF nevznikl; ve složce je: {sorted(os.listdir(work))[:20]}')
        size = os.path.getsize(p)
        need(size > 2000, f'PDF má jen {size} B')
        import pypdfium2 as pdfium
        n = len(pdfium.PdfDocument(p))
        need(n == 2, f'stran {n}')
        return f'PDF {size} B, {n} strany; tiskárny: {diag["printers"]}, výchozí platná: {diag["default_valid"]}'
    _check(rep, 'print_to_pdf', run)


def _windows(rep, root):
    if os.name != 'nt':
        return
    from .core import winshell

    def run():
        im = winshell.thumbnail(os.path.join(root, 'bitmapa.bmp'), 96, thumbnail_only=False)
        need(im is not None, 'Windows nevrátil miniaturu')
        return f'miniatura Windows {im.size}'
    _check(rep, 'windows_shell_thumbnail', run)

    def recycle():
        from .core import fileops, vfs
        p = os.path.join(root, 'do_kose.txt')
        with open(p, 'w', encoding='ascii') as fh:
            fh.write('x')
        done, errors = fileops.delete([vfs.entry_for(p)], recycle=True)
        need(done and not errors and not os.path.exists(p), f'Koš: {errors}')
        return 'smazáno do Koše'
    _check(rep, 'windows_recycle_bin', recycle)


def _ui(rep, app, root, home, shots_dir):
    from .paths import Paths
    from .settings import Settings
    from .ui.mainwin import MainWindow

    state = {}

    def start():
        paths = Paths(home)
        s = Settings(paths.ini)
        w = MainWindow(paths, s, start=root)
        w.resize(1280, 820)
        w.show()
        state['w'] = w
        t = time.perf_counter()
        while time.perf_counter() - t < 25:
            _pump(app, 0.2)
            if len(w.browser.model.thumbs) >= len(w.browser.model.entries) - 4 and w.loader.pending() == 0:
                break
        rep['timing_ms']['thumbs_all'] = round((time.perf_counter() - t) * 1000)
        w.grab().save(os.path.join(shots_dir, 'shot_browser.png'))
        return f'{len(w.browser.model.entries)} položek, {len(w.browser.model.thumbs)} miniatur'
    _check(rep, 'ui_browser', start)
    w = state.get('w')
    if w is None:
        return

    def viewer():
        e = next(x for x in w.browser.model.entries if x.name == 'foto_exif.jpg')
        w.browser.select_vpath(e.vpath)
        w.activate(e)
        _pump(app, 1.0)
        need(w.mode == 'viewer' and w.viewer.view.img is not None, 'prohlížeč nezobrazil obrázek')
        sz = w.viewer.view.img.size()
        need((sz.width(), sz.height()) == (300, 400), f'EXIF orientace: {sz.width()}×{sz.height()}')
        t = time.perf_counter()
        for _ in range(10):
            w.do('next')
            _pump(app, 0.05)
        rep['timing_ms']['next_x10'] = round((time.perf_counter() - t) * 1000)
        w.grab().save(os.path.join(shots_dir, 'shot_viewer.png'))
        w.do('first')
        _pump(app, 0.5)
        w.do('jump_fwd')
        _pump(app, 0.3)
        idx = w.viewer.index
        need(idx == min(len(w.viewer.files) - 1, 50), f'PgDn skočil na {idx}')
        return 'zobrazení, EXIF, listování, PgDn OK'
    _check(rep, 'ui_viewer', viewer)

    def edit():
        w.do('first')
        _pump(app, 0.5)
        name = w.viewer.current_entry().name
        w.do('rotate_right')
        w.do('grayscale')
        need(w.viewer.modified and w.viewer.cur.mode in ('L', 'LA'), 'úprava se neprovedla')
        w.do('undo')
        w.do('undo')
        need(not w.viewer.modified, 'Zpět nevrátilo stav')
        w.back_to_list()
        _pump(app, 0.3)
        need(w.mode == 'browser', 'podmínka nesplněna')
        return f'otočení, šedá, 2× Zpět na {name}'
    _check(rep, 'ui_edit_undo', edit)

    def close():
        w.close()
        _pump(app, 0.3)
        from .settings import Settings
        s2 = Settings(os.path.join(home, 'config', 'PicsViewer.ini'))
        need(s2.get_raw('State', 'last_folder'), 'nastavení se neuložilo')
        return 'nastavení uloženo'
    _check(rep, 'ui_close_save', close)
