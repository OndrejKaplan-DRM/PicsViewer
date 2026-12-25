"""Samotest verze 1.9: popisky výkresu na kartě Texty (listy pro čtení, hlasování, schválení, šířka písma), řada Boy."""
import json
import os
import sys
import time

from .selftest_v18 import _schema

TEXTY = {(350, 275): 'R1 470', (710, 275): 'R2 1k', (840, 470): 'R3 10k', (560, 775): 'E10'}


def run_ui(rep, app, w, shots_dir):
    from .core import vekcteni, vekgeo, vekshoda
    from .selftest import _check, _pump, need

    def labels():
        folder = os.path.join(str(w.paths.home), 'vykresy19')
        os.makedirs(folder, exist_ok=True)
        src = os.path.join(folder, 'schema.png')
        _schema(src)
        w.navigate(folder)
        w.open_path(src)
        _pump(app, .5)
        dlg = w.act_vector()
        end = time.time() + 60
        while dlg.job is not None:
            need(time.time() < end, 'rozpoznání nedoběhlo za 60 s')
            _pump(app, .03)
        dlg._grow.stop()
        dlg.canvas.hidden = set()
        try:
            return check(dlg)
        finally:
            dlg.canvas.d.set_saved()                             # neuložený výkres by se při zavírání ptal a samotest by visel
            dlg.close()
            w.back_to_list()

    def check(dlg):
        d, p = dlg.canvas.d, dlg.texts
        dlg.btn_texts.click()
        need(dlg.tabs.currentWidget() is p and p.todo(), 'karta Texty se neotevřela')
        t = time.perf_counter()
        pages, places = vekcteni.compose(d, vekcteni.waiting(d), dlg.pil)
        took = (time.perf_counter() - t) * 1000
        need(len(pages) == 3 and len(places) == 3 * len(p.labels), f'listy: {len(pages)} stran, {len(places)} řádků')
        at = {cut: vekgeo.bbox(q[0]) for cut, q in p.labels.items()}
        cuts = {t: min(at, key=lambda cut: abs(at[cut][0] - x) + abs(at[cut][1] - y)) for (x, y), t in TEXTY.items()}
        need(len(set(cuts.values())) == 4, f'popisky: {at}')
        other = {'R2 1k': 'R2 7k'}                               # co na popisku vidí druhý motor
        found = {cut: vekshoda.settle(cut, d.cuts[cut][1], [(q, t, t, other.get(t, t)) for q in ('predloha', 'ostre', 'obrys')])
                 for t, cut in cuts.items()}
        p.base = dict(d.cuts)
        p._voted(found)                                          # jako po dočtení: shodná čtení se zapíšou, sporná čekají
        states = {t: p.state(cut) for t, cut in cuts.items()}    # 470 může být i 47 Ω, proto se ptá
        need(states == {'R1 470': 'sporny', 'R2 1k': 'sporny', 'R3 10k': 'zapsany', 'E10': 'zapsany'}, str(states))
        need('R2 7k' in p.reading(cuts['R2 1k']).others, 'chybí nabídka druhého čtení')
        _pump(app, .3)
        dlg.grab().save(os.path.join(shots_dir, 'shot_texty.png'))
        for t in ('R1 470', 'R2 1k'):
            p.select(cuts[t])
            p.approve()
            need(p.state(cuts[t]) == 'schvaleny', f'{t}: {p.state(cuts[t])}')
        wide = [(b[2] - b[0]) / (at[s.cut][2] - at[s.cut][0]) for q in p.labels.values() for s in q if s.text for b in [vekgeo.bbox(s)]]
        need(len(wide) >= 4 and all(.7 < k < 1.3 for k in wide), f'šířka proti předloze: {wide}')
        return f'{len(places)} řádků na listech za {took:.0f} ms, šířka proti předloze ' + ', '.join(f'{k:.2f}' for k in wide)
    _check(rep, 'ui_labels_19', labels)


def run_suite(rep, app, w, shots_dir):
    """Řada Boy: popis programu (nastroj.json vedle exe) a nabídka „Otevřít v…“."""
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

    def czech():
        """Tlačítka Qt jsou česky: překlad qtbase_cs musí být v balíku."""
        from PySide6.QtWidgets import QDialogButtonBox
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close | QDialogButtonBox.StandardButton.Cancel)
        names = {b.text().replace('&', '') for b in box.buttons()}
        need(names == {'Zavřít', 'Zrušit'}, f'tlačítka: {names}')
        return ', '.join(sorted(names))
    _check(rep, 'qt_cesky', czech)
    _check(rep, 'rada_boy_popis', manifest)
    _check(rep, 'rada_boy_nabidka', menu)
