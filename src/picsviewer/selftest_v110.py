"""Samotest verze 1.10: popis programu pro řadu Boy (nastroj.json vedle exe) a nabídka „Otevřít v…“."""
import json
import os
import sys


def run_ui(rep, app, w, shots_dir):
    from . import paths
    from .core import suite
    from .selftest import _check, _pump, need

    def manifest():
        """Sestavený program má vedle sebe popis, který odpovídá kódu, a sourozenec ho podle něj spustí."""
        folder = str(paths.program_dir())
        if not getattr(sys, 'frozen', False):
            folder = os.path.join(str(w.paths.home), 'popis')
            os.makedirs(folder, exist_ok=True)
            suite.write_manifest(folder)
            open(os.path.join(folder, 'PicsViewer.exe'), 'wb').close()
        with open(os.path.join(folder, 'nastroj.json'), encoding='utf-8') as fh:
            need(json.load(fh) == json.loads(json.dumps(suite.own_manifest())), 'nastroj.json neodpovídá programu')
        t = suite.read_manifest(folder)
        need(t is not None and not t.problem and t.exe, f'popis nejde použít: {t}')
        return f'{t.name} {t.version}, slovesa {", ".join(v.id for v in t.verbs)}'

    def menu():
        """Nabídka najde sourozence ve společné složce; spuštění se jen zapíše."""
        root = os.path.join(str(w.paths.home), 'Boy')
        for sub, exe in (('PDFboy', 'PDFboy.exe'), ('OCRboy', 'OCRboy.exe'), ('PaintBoy', 'PaintBoy.exe')):
            os.makedirs(os.path.join(root, sub), exist_ok=True)
            open(os.path.join(root, sub, exe), 'wb').close()
        pic = os.path.join(str(w.paths.home), 'foto.png')
        from PIL import Image
        Image.new('RGB', (320, 200), 'steelblue').save(pic)
        old, launch, sent = os.environ.get('PICSVIEWER_SADA'), suite.launch, []
        os.environ['PICSVIEWER_SADA'] = root
        suite.launch = lambda t, v, files: sent.append((t.id, os.path.basename(files[0])))
        try:
            w.open_path(pic)
            _pump(app, .4)
            w._fill_open_menu()
            acts = [a for a in w.open_menu.actions() if not a.isSeparator()]
            names = [a.text() for a in acts]                     # otevřením se nabídka plní znovu
            need(len(acts) == 4, f'nabídka: {names}')
            acts[2].trigger()
            need(sent == [('paint-boy', 'foto.png')], f'předáno: {sent}')
            w.open_menu.popup(w.mapToGlobal(w.rect().center()))
            _pump(app, .2)
            w.open_menu.grab().save(os.path.join(shots_dir, 'shot_otevrit_v.png'))
            w.open_menu.close()
        finally:
            suite.launch = launch
            os.environ.pop('PICSVIEWER_SADA') if old is None else os.environ.__setitem__('PICSVIEWER_SADA', old)
        return ', '.join(names[:3])
    _check(rep, 'rada_boy_popis', manifest)
    _check(rep, 'rada_boy_nabidka', menu)
