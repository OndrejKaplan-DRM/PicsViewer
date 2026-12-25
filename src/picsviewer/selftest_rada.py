"""Zkouška se skutečnými programy řady Boy, jen na přání (PICSVIEWER_SADA_SKUTECNA=1): hotové exe leží ve společné složce vedle
PDF-boye a Paint-Boye z jejich vydání. Obrázek se předá nabídkou „Otevřít v…“ a čeká se na skutečné okno se jménem obrázku
v titulku. Opačným směrem se program pouští s přepínači z vlastního popisu, tak jak ho volá sourozenec.
"""
import json
import os
import sys
import time

PIC, PHOTO = 'Můj výkres č. 1.png', 'stará fotka.tga'
DLL = ('$k = Add-Type -Name K -Namespace W -PassThru -MemberDefinition \'[DllImport("kernel32.dll", CharSet = CharSet.Unicode)] '
       'public static extern int GetDllDirectory(int n, System.Text.StringBuilder b);\'; $b = New-Object System.Text.StringBuilder 2000; '
       '[void]$k::GetDllDirectory(2000, $b); $b.ToString()')


def windows():
    """Viditelná okna s titulkem: [(okno, číslo procesu, cesta k programu, titulek)]."""
    import ctypes
    from ctypes import wintypes
    user, kernel, out = ctypes.windll.user32, ctypes.windll.kernel32, []
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        n = user.GetWindowTextLengthW(hwnd)
        if n and user.IsWindowVisible(hwnd):
            title, pid = ctypes.create_unicode_buffer(n + 1), wintypes.DWORD()
            user.GetWindowTextW(hwnd, title, n + 1)
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            path, size = ctypes.create_unicode_buffer(2000), wintypes.DWORD(2000)
            h = kernel.OpenProcess(0x1000, False, pid.value)     # PROCESS_QUERY_LIMITED_INFORMATION
            if h:
                kernel.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(size))
                kernel.CloseHandle(h)
            out.append((hwnd, pid.value, path.value, title.value))
        return True
    user.EnumWindows(each, 0)
    return out


def run(rep, app, w, shots_dir):
    import ctypes
    import subprocess

    from PIL import ImageGrab

    from . import paths, samples
    from .core import outside, suite, winshell
    from .selftest import _check, _pump, need
    from .selftest_v18 import _schema
    folder = os.path.join(str(w.paths.home), 'předání')
    os.makedirs(folder, exist_ok=True)
    pic, photo = os.path.join(folder, PIC), os.path.join(folder, PHOTO)
    _schema(pic)
    samples.base_image(600, 400).convert('RGB').save(photo)
    w.navigate(folder)

    def wait_for(what, ok, seconds=60):
        """Čeká na okno; vrátí ho i s časem od zavolání."""
        t = time.time()
        while time.time() - t < seconds:
            hit = next((x for x in windows() if ok(x)), None)
            if hit:
                return hit, time.time() - t
            _pump(app, .1)
        raise AssertionError(f'{what}: okno se neobjevilo za {seconds} s, viditelná okna: {[(os.path.basename(x[2]), x[3]) for x in windows()]}')

    def finish(hit, shot):
        """Snímek obrazovky, zavření okna a konec procesu, který zkouška sama spustila."""
        _pump(app, 1.5)
        ImageGrab.grab().save(os.path.join(shots_dir, f'shot_rada_{shot}.png'))
        title = next((x[3] for x in windows() if x[0] == hit[0]), hit[3])
        ctypes.windll.user32.PostMessageW(hit[0], 0x10, 0, 0)    # WM_CLOSE
        t = time.time()
        while any(x[1] == hit[1] for x in windows()) and time.time() - t < 10:
            _pump(app, .1)
        subprocess.run(['taskkill', '/PID', str(hit[1]), '/T', '/F'], capture_output=True, timeout=20)
        return title

    def hand_over(tid, src):
        def check():
            t = next((x for x in suite.tools(refresh=True) if x.id == tid), None)
            need(t is not None and t.exe and not t.problem, f'nenašel se: {suite.report()}')
            w.open_path(src)
            _pump(app, .6)
            w._fill_open_menu()
            act = next(a for a in w.open_menu.actions() if a.text().startswith(t.name))
            text, stem = act.text(), os.path.splitext(os.path.basename(src))[0]
            act.trigger()
            hit, took = wait_for(text, lambda x: x[2].lower().startswith(t.folder.lower()) and stem in x[3])
            return f'{t.name} {t.version} ({"popis" if t.described else "podle jména"}), {text}: okno „{finish(hit, tid)}“ za {took:.1f} s'
        return check

    def seen_from_pdfboy():
        """PDF-boy najde PicsViewer podle nastroj.json a zná jeho verzi i slovesa."""
        t = suite.find('pdf-boy')
        need(t is not None and t.cli, 'PDF-boy nemá příkazovou řádku')
        r = outside.run([t.cli, 'sada', '--json'], timeout=60, creationflags=0x08000000)
        text = r.stdout.decode('utf-8', 'replace')
        need(r.returncode == 0 and 'PicsViewer' in text, f'{r.returncode}: {text[-600:]} {r.stderr[-400:]}')
        from . import __version__
        need(__version__ in text and 'vykres' in text and 'fotky' in text, text[-1500:])
        return f'PDF-boy {t.version} vidí PicsViewer {__version__} se slovesy'

    def called(verb, title, src):
        """Sourozenec spustí PicsViewer příkazem z popisu: otevře se rovnou okno té práce."""
        def check():
            me = suite.read_manifest(str(paths.program_dir()))
            argv = suite.command(me, next(v for v in me.verbs if v.id == verb), [src])
            p = outside.start(argv, cwd=me.folder)
            hit, took = wait_for(' '.join(argv[1:]), lambda x: x[1] == p.pid and x[3].startswith(title) and os.path.basename(src) in x[3])
            return f'{os.path.basename(argv[0])} {argv[1]}: okno „{finish(hit, verb)}“ za {took:.1f} s'
        return check

    def clean_start():
        """Cizí program nezdědí Qt ani složku knihoven; pro srovnání i spuštění bez čištění."""
        raw = subprocess.run(['cmd', '/c', 'set'], capture_output=True, timeout=30, creationflags=0x08000000).stdout.decode('mbcs', 'replace')
        got = outside.run(['cmd', '/c', 'set'], timeout=30, creationflags=0x08000000).stdout.decode('mbcs', 'replace')
        dll = [r.stdout.decode('mbcs', 'replace').strip() for r in (
            subprocess.run(['powershell', '-NoProfile', '-Command', DLL], capture_output=True, timeout=90, creationflags=0x08000000),
            outside.run(['powershell', '-NoProfile', '-Command', DLL], timeout=90, creationflags=0x08000000))]
        leaks = [line for line in raw.splitlines() if '_internal' in line.lower() or line.startswith('_PYI')]
        need('_internal' not in got.lower() and '_PYI' not in got and not dll[1], f'zdědilo se: {got} {dll}')
        return f'bez čištění by se zdědilo: {[x[:160] for x in leaks]}, složka knihoven {dll[0]!r}'

    def editor():
        """Externí editor z Nastavení dostane soubor (Poznámkový blok je v každých Windows)."""
        txt = os.path.join(folder, 'poznámka k výkresu.txt')
        with open(txt, 'w', encoding='utf-8') as fh:
            fh.write('Zkouška externího editoru.\n')
        winshell.launch('%WINDIR%\\System32\\notepad.exe', txt)
        hit, took = wait_for('Poznámkový blok', lambda x: 'poznámka k výkresu' in x[3])
        return f'{os.path.basename(hit[2])}: „{finish(hit, "editor")}“ za {took:.1f} s'

    rep['rada'] = json.loads(json.dumps([vars(t) for t in suite.tools(refresh=True)], default=vars))
    if getattr(sys, 'frozen', False):
        _check(rep, 'rada_ciste_spusteni', clean_start)
    _check(rep, 'rada_pdfboy', hand_over('pdf-boy', pic))
    _check(rep, 'rada_paintboy', hand_over('paint-boy', pic))
    _check(rep, 'rada_paintboy_png', hand_over('paint-boy', photo))
    _check(rep, 'rada_pdfboy_vidi', seen_from_pdfboy)
    _check(rep, 'rada_volani_vykres', called('vykres', 'Výkres', pic))
    _check(rep, 'rada_volani_fotky', called('fotky', 'Digitalizace', pic))
    _check(rep, 'rada_editor', editor)
