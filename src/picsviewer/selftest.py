"""Samotest hotového programu (PicsViewer.exe --selftest vysledek.json): vzorky všech formátů,
miniatury, vykreslení, převody, bezztrátové otočení, tisk do PDF, okno a snímky obrazovky.

Běží stejně ve Windows (CI na GitHubu) i v Linuxu; výsledek je JSON + PNG snímky vedle něj. PICSVIEWER_SAMOTEST=ui_klavesy
pustí jen vyjmenované kontroly (čárkami), k vydání nestačí.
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
    plat = platform.platform()   # před Qt: dotaz WMI zakládá a ruší COM (viz core/trash.py)
    from .core import winshell
    winshell.keep_com_alive()
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(['PicsViewer'])
    from . import __version__, samples
    from .app import _czech_qt
    _czech_qt(app)
    from .core import imageio
    imageio.ensure_plugins()
    work = os.path.realpath(tempfile.mkdtemp(prefix='pvtest_'))   # Windows: TEMP bývá krátké jméno RUNNER~1
    samples_dir = samples_dir or os.path.join(work, 'samples')
    home = home or os.path.join(work, 'home')
    rep = {'version': __version__, 'python': sys.version.split()[0], 'platform': plat,
           'frozen': bool(getattr(sys, 'frozen', False)), 'checks': {}, 'formats': {}, 'timing_ms': {},
           'jen': [x for x in os.environ.get('PICSVIEWER_SAMOTEST', '').split(',') if x]}
    os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
    t0 = time.perf_counter()
    try:
        _imports(rep)
        made = samples.make_all(samples_dir)
        missing = sorted(set(EXPECTED_SAMPLES) - set(made))
        rep['checks']['samples_complete'] = {'ok': not missing, 'detail': f'{len(made)} vzorků',
                                             'error': f'chybí: {missing}' if missing else ''}
        if not rep['jen']:
            _formats(rep, samples_dir)
        _conversions(rep, work)
        _lossless(rep, work)
        _printing(rep, work)
        _windows(rep, samples_dir)
        _v11(rep, app, samples_dir, work)
        from . import selftest_v12
        selftest_v12.run(rep, samples_dir, work, os.path.dirname(os.path.abspath(out_json)))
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


def vfs_entry(root, name):
    from .core import vfs
    return vfs.entry_for(os.path.join(root, name))


def need(cond, msg):
    """Jako assert, ale přežije optimalizaci -O v sestaveném exe."""
    if not cond:
        raise AssertionError(msg)


def _check(rep, name, fn):
    if rep.get('jen') and name not in (*rep['jen'], 'ui_browser'):
        return
    t = time.perf_counter()
    try:
        detail = fn()
        rep['checks'][name] = {'ok': True, 'detail': detail}
    except Exception as e:   # noqa: BLE001
        rep['checks'][name] = {'ok': False, 'error': f'{type(e).__name__}: {e}', 'tb': traceback.format_exc()[-1500:]}
    rep['checks'][name]['ms'] = round((time.perf_counter() - t) * 1000)


EXPECTED_FAIL = {'postscript.eps'}   # bez Ghostscriptu se nevykreslí (správně hlásí chybu)
EXPECTED_SAMPLES = ['ai_c2pa.jpg', 'ai_parametry.png', 'alfa.png', 'anim.gif', 'anim.png', 'anim.webp', 'archiv.7z',
                    'archiv.tar.gz', 'bitmapa.bmp',
                    'bitmapa.xbm', 'cmyk.jpg', 'ct.dcm', 'data.csv', 'dokument.pdf', 'dopis.docx', 'dve_strany.tif',
                    'format.rtf', 'fotky.zip', 'foto.avif', 'foto.heic', 'foto.jp2', 'foto.jxl', 'foto.webp',
                    'foto_exif.jpg', 'ikona.icns', 'ikona.ico', 'kniha.epub', 'komiks.cbr', 'komiks.cbz', 'netpbm.pbm',
                    'netpbm.pgm',
                    'netpbm.ppm', 'obyc.jpg', 'paint.msp', 'postscript.eps', 'poznamka.txt', 'prezentace.pptx',
                    'readme.md', 'rychly.qoi', 'sede16.png', 'sgi.sgi', 'stary.pcx', 'tabulka.xlsx', 'text.odt',
                    'textura.dds', 'textura.tga', 'vektor.svg']
OPTIONAL_MODULES = ['pillow_heif', 'pillow_jxl', 'pypdfium2', 'rawpy', 'numpy', 'pydicom', 'pydicom.pixels', 'py7zr', 'cv2',
                    'PySide6.QtSvg', 'PySide6.QtPrintSupport', 'PIL.ImageCms', 'PIL.AvifImagePlugin',
                    'PySide6.QtNetwork']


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
    from .core import sevenzip
    no7z = not sevenzip.find(vfs.SEVENZIP_PATH[0])
    for e in sorted(vfs.list_dir(root, parent_entry=False), key=lambda x: x.name):
        r = {'expected_fail': e.name in EXPECTED_FAIL or (no7z and e.ext in ('.rar', '.cbr'))}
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
        done, errors = fileops.delete([vfs.entry_for(p)], 'kos')
        need(done and not errors and not os.path.exists(p), f'Koš: {errors}')
        return 'smazáno do Koše'
    _check(rep, 'windows_recycle_bin', recycle)


def _v11(rep, app, root, work):
    """Funkce verze 1.1: detekce AI, ikony, deník změn s Košem, duplicity, jedna instance, přípony."""
    from .core import aidetect, dupes, filejournal, vfs

    def ai():
        r1 = aidetect.analyze(os.path.join(root, 'ai_parametry.png'), 'ai_parametry.png')
        r2 = aidetect.analyze(os.path.join(root, 'ai_c2pa.jpg'), 'ai_c2pa.jpg')
        r3 = aidetect.analyze(os.path.join(root, 'foto_exif.jpg'), 'foto_exif.jpg')
        need(r1.level == 4 and r2.level == 4 and 'ChatGPT' in r2.generator, f'AI: {r1.level} {r2.level} {r2.generator}')
        need(r3.level == 0 and r3.camera, f'fotoaparát: {r3.level} {r3.camera}')
        return f'{r1.generator}; {r2.generator}; {r3.camera}'
    _check(rep, 'ai_detect', ai)

    def mdi():
        from .ui import icons
        ic = icons._mdi('undo')
        need(ic is not None and not ic.isNull(), 'písmo ikon MDI chybí v balíku')
        return 'ikony z přibaleného písma MDI'
    _check(rep, 'icons_mdi', mdi)

    def journal():
        d = os.path.join(work, 'journal')
        os.makedirs(d, exist_ok=True)
        j = filejournal.FileJournal(os.path.join(d, 'undo'))
        p = os.path.join(d, 'a.txt')
        with open(p, 'w', encoding='ascii') as fh:
            fh.write('1')
        with j.record('Uložení') as r:
            r.will_write(p)
            with open(p, 'w', encoding='ascii') as fh:
                fh.write('2')
        j.undo()
        need(open(p, encoding='ascii').read() == '1', 'Zpět nevrátil obsah')
        j.redo()
        need(open(p, encoding='ascii').read() == '2', 'Znovu neprovedlo')
        msg = 'uložení zpět/znovu'
        if os.name == 'nt':
            from .core import fileops
            t = os.path.join(d, 'kos.txt')
            with open(t, 'w', encoding='ascii') as fh:
                fh.write('obnov me')
            with j.record('Smazání') as r:
                done, err = fileops.delete([vfs.entry_for(t)], 'kos', r)
            need(done and not os.path.exists(t), f'do Koše: {err}')
            j.undo()
            need(os.path.exists(t) and open(t, encoding='ascii').read() == 'obnov me', 'obnova z Koše selhala')
            msg += ', obnova z Koše'
        return msg
    _check(rep, 'file_journal', journal)

    def similar():
        from PIL import ImageEnhance
        from . import samples
        d = os.path.join(work, 'dupes')
        os.makedirs(d, exist_ok=True)
        base = samples.base_image(400, 300)
        base.save(os.path.join(d, 'a.jpg'), quality=92)
        base.resize((200, 150)).save(os.path.join(d, 'b.jpg'), quality=60)
        ImageEnhance.Brightness(base).enhance(1.08).save(os.path.join(d, 'c.png'))
        g = dupes.similar_groups(dupes.walk_images(d), 6)
        need(len(g) == 1 and len(g[0]) == 3, f'skupiny: {[len(x) for x in g]}')
        return '3 podobné obrázky v 1 skupině'
    _check(rep, 'dupes_similar', similar)

    def single():
        """Druhé spuštění programu s cestou předá soubor tomuto procesu a skončí (jako dvojklik v Průzkumníku)."""
        import subprocess
        from PySide6.QtWidgets import QWidget
        from .paths import Paths
        from .ui import instance
        got = []
        w = QWidget()
        w.open_path = got.append
        home2 = os.path.join(work, 'home_si')
        name = instance.channel_name(Paths(home2).home)
        srv = instance.serve(name, w)
        need(srv is not None, 'server nenaslouchá')
        target = os.path.join(root, 'foto_exif.jpg')
        cmd = [sys.executable] + ([] if getattr(sys, 'frozen', False) else ['-m', 'picsviewer']) + ['--home', home2, target]
        env = dict(os.environ)
        if not getattr(sys, 'frozen', False):
            env['PYTHONPATH'] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            proc = subprocess.Popen(cmd, env=env)
            t = time.time()
            while proc.poll() is None and time.time() - t < 30:
                _pump(app, 0.05)
            if proc.poll() is None:
                proc.kill()
        finally:
            srv.close()
        need(proc.returncode == 0 and got == [target], f'návratový kód {proc.returncode}, přijato {got}')
        return f'druhé spuštění předalo soubor a skončilo za {time.time() - t:.1f} s'
    _check(rep, 'single_instance', single)

    if os.name == 'nt':
        def assoc_rt():
            from .core import assoc
            exe = sys.executable
            n = assoc.register(['.pvtest'], exe)
            st = assoc.status()
            need(n == 1 and '.pvtest' in st and assoc.registered_exe() == exe, f'registrace: {st}')
            import winreg
            cmd = assoc._get(winreg.HKEY_CURRENT_USER, 'Software\\Classes\\PicsViewer.Image\\shell\\open\\command')
            need(cmd and exe in cmd, f'příkaz: {cmd}')
            assoc.unregister(exe)
            need(not assoc.registered_exe() and not assoc.status(), 'odregistrace nechala stopy')
            return f'zápis a odebrání HKCU ({cmd})'
        _check(rep, 'windows_assoc', assoc_rt)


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

    def tools():
        from .ui.compare import CompareDialog
        from .ui.quicklook import QuickLook
        e = next(x for x in w.browser.model.entries if x.name == 'ai_c2pa.jpg')
        w.browser.select_vpath(e.vpath)
        w.browser.setFocus()
        w.do('quicklook')
        _pump(app, 1.0)
        need(w.findChildren(QuickLook), 'rychlý náhled se neotevřel')
        w.grab().save(os.path.join(shots_dir, 'shot_quicklook.png'))
        w.findChildren(QuickLook)[0].close()
        _pump(app, 0.2)
        ents = [x for x in w.browser.model.entries if x.name in ('obyc.jpg', 'foto.webp')]
        dlg = CompareDialog(w, ents)
        dlg.resize(1100, 560)
        dlg.show()
        _pump(app, 0.6)
        dlg.panes[0].view.zoom_step(1)
        _pump(app, 0.2)
        need(abs(dlg.panes[0].view.view_rel()[0] - dlg.panes[1].view.view_rel()[0]) < 1e-6, 'synchronizace zvětšení')
        dlg.grab().save(os.path.join(shots_dir, 'shot_compare.png'))
        dlg.close()
        from .ui.infowin import InfoDialog
        info = InfoDialog(w, vfs_entry(root, 'ai_parametry.png'), None, None, tab='ai')
        info.show()
        _pump(app, 0.4)
        info.grab().save(os.path.join(shots_dir, 'shot_ai.png'))
        info.close()
        e = next(x for x in w.browser.model.entries if x.name == 'alfa.png')
        w.activate(e)
        _pump(app, 0.8)
        w.do('grayscale')
        w.do('rotate_left')
        w.d_hist.show()
        w.d_hist.raise_()
        _pump(app, 0.4)
        need(w.histpanel.img.count() == 3 and 'Otočeno doleva' in w.qa['undo'].text(), 'historie úprav')
        w.grab().save(os.path.join(shots_dir, 'shot_history.png'))
        w.viewer.discard_edits()
        w.back_to_list()
        _pump(app, 0.3)
        return 'rychlý náhled, porovnání, karta AI, panel historie'
    _check(rep, 'ui_tools', tools)

    def rating():
        from .core import xmpmeta
        for name, aids in (('obyc.jpg', ('rate_4', 'label_red')), ('foto.webp', ('rate_2', 'label_green')),
                           ('alfa.png', ('rate_5',))):
            e = next(x for x in w.browser.model.entries if x.name == name)
            w.browser.select_vpath(e.vpath)
            for aid in aids:
                w.do(aid)
        need(xmpmeta.read(os.path.join(root, 'obyc.jpg')).rating == 4, 'hodnocení se nezapsalo')
        w.do('undo')
        need(xmpmeta.read(os.path.join(root, 'alfa.png')).rating == 0, 'Ctrl+Z nevrátilo hodnocení')
        w.do('redo')
        _pump(app, 0.5)
        w.grab().save(os.path.join(shots_dir, 'shot_rating.png'))
        w.set_view_mode('details')
        _pump(app, 0.4)
        w.grab().save(os.path.join(shots_dir, 'shot_rating_details.png'))
        w.set_view_mode('thumbs')
        return 'Alt+číslice: hvězdičky a barvy v souboru, Zpět/Znovu, miniatury i Podrobnosti'
    _check(rep, 'ui_rating', rating)

    from . import selftest_v13
    selftest_v13.run_ui(rep, app, w, shots_dir)
    from . import selftest_v14
    selftest_v14.run_ui(rep, app, w, shots_dir)
    from . import selftest_v15
    selftest_v15.run_ui(rep, app, w, shots_dir)
    from . import selftest_v16
    selftest_v16.run_ui(rep, app, w, shots_dir)
    from . import selftest_v18, selftest_v19
    selftest_v18.run_ui(rep, app, w, shots_dir)
    selftest_v19.run_ui(rep, app, w, shots_dir)
    selftest_v19.run_suite(rep, app, w, shots_dir)
    from . import selftest_klavesy, selftest_popis
    selftest_popis.run_ui(rep, app, w, shots_dir)
    selftest_klavesy.run_ui(rep, app, w, shots_dir)
    if os.environ.get('PICSVIEWER_SADA_SKUTECNA'):
        from . import selftest_rada
        selftest_rada.run(rep, app, w, shots_dir)

    def close():
        w.close()
        _pump(app, 0.3)
        from .settings import Settings
        s2 = Settings(os.path.join(home, 'config', 'PicsViewer.ini'))
        need(s2.get_raw('State', 'last_folder'), 'nastavení se neuložilo')
        return 'nastavení uloženo'
    _check(rep, 'ui_close_save', close)
