"""Samotest verze 1.3 (volá selftest._ui): verze bez řetězení, pracovní deník, Mám problém, před / po, složky."""
import os
import shutil
import time
import zipfile


def run_ui(rep, app, w, shots_dir):
    from .selftest import _check, _pump, need

    def safety():
        from .core import activity, versions
        act = activity.get()
        if isinstance(act, activity._Null):
            act = activity.install(activity.Activity(w.paths.denik, w.paths.archive))
        for d in (w.paths.backup, w.paths.denik, w.paths.logs):
            need(os.path.isdir(d), f'chybí složka {d}')
        folder = os.path.join(str(w.paths.home), 'fotky13')
        os.makedirs(folder, exist_ok=True)
        p = os.path.join(folder, 'Babicka_1962.png')
        src = next(e for e in w.browser.model.entries if e.name == 'alfa.png').real
        shutil.copy(src, p)
        orig = open(p, 'rb').read()
        w.open_path(p)
        _pump(app, 0.3)
        need(w.mode == 'viewer' and w.viewer.current_entry().real == p, f'neotevřel se {p}: {w.mode}, {w.viewer.current_entry()}')
        w.do('sepia')
        need(w.viewer.modified, f'úprava se neprovedla: {w.statusBar().currentMessage()}')
        w.do('save')
        _pump(app, 0.8)
        v2 = os.path.join(folder, 'Babicka_1962_v02.0.png')
        need(os.path.isfile(v2), f'Ctrl+S nevytvořil verzi: {w.statusBar().currentMessage()}; ve složce {sorted(os.listdir(folder))}')
        with open(p, 'rb') as fh:
            need(fh.read() == orig, 'Ctrl+S změnil originál')
        w.do('negative')
        w.do('save')
        _pump(app, 0.8)
        need(os.path.isfile(os.path.join(folder, 'Babicka_1962_v02.1.png')), 'druhá úprava není iterace _v02.1')
        need(versions.next_path(v2).endswith('_v02.2.png'), 'řetězení názvu verze')
        need(w.viewer.before_after() == 'split', 'před/po na verzi nenašlo originál')
        _pump(app, 0.3)
        w.grab().save(os.path.join(shots_dir, 'shot_beforeafter.png'))
        w.viewer.before_after()
        _pump(app, 0.3)
        w.grab().save(os.path.join(shots_dir, 'shot_beforeafter_side.png'))
        w.viewer.before_after()
        kinds = [e['kind'] for e in act.read(1)]
        need(kinds.count('verze') >= 2 and 'uprava' in kinds, f'deník: {kinds[:8]}')
        from .ui.problem import ProblemDialog, make_report
        dlg = ProblemDialog(w)
        dlg.resize(980, 560)
        dlg.show()
        _pump(app, 0.4)
        need(dlg.hist.topLevelItemCount() >= 3, 'Mám problém: prázdná historie')
        dlg.grab().save(os.path.join(shots_dir, 'shot_problem.png'))
        dlg.lost_q.setText('Babicka_1962_v02.1')
        dlg.find_lost()
        dlg.tabs.setCurrentIndex(1)
        _pump(app, 0.2)
        dlg.grab().save(os.path.join(shots_dir, 'shot_problem_lost.png'))
        need(dlg.lost.topLevelItemCount() >= 1, 'Kam zmizel soubor: bez stopy')
        t = time.perf_counter()
        out = make_report(w.paths, 'samotest', w.journal)
        with zipfile.ZipFile(out) as z:
            need('popis.txt' in z.namelist(), 'balíček bez popisu')
        dlg.close()
        w.back_to_list()
        _pump(app, 0.3)
        return f'verze _v02.0/_v02.1, před/po s originálem, deník {len(kinds)} událostí, balíček {round((time.perf_counter() - t) * 1000)} ms'
    _check(rep, 'ui_safety_13', safety)
