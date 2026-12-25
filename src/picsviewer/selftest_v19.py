"""Samotest verze 1.9: popisky výkresu na kartě Texty (listy pro čtení, hlasování, schválení, šířka písma) a kolmé přívody."""
import os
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
