"""Hledání funkcí: diakritika, synonyma, zanořené akce, volby nastavení, spuštění akce."""
from picsviewer.ui import palette


def test_fold_and_search():
    assert palette.fold('Oříznout') == 'oriznout'
    labels = [e[1] for e in palette.search('oriznout')]
    assert 'crop' in labels[:3]
    assert 'save_over' in [e[1] for e in palette.search('přes originál')]      # úroveň 3 (Pokročilé)
    assert 'resize' in [e[1] for e in palette.search('zmenšit')][:3]            # synonymum
    assert any(e[0] == 'volba' for e in palette.search('písmo'))                 # volba nastavení
    assert palette.search('xyzqwv') == []


def test_palette_runs_action(win, monkeypatch):
    d = win.act_palette(run=False)
    d.edit.setText('klávesové zkratky')
    assert d.current() == ('akce', 'keys_help')
    called = []
    monkeypatch.setitem(win.qa, 'keys_help', type('Q', (), {'isEnabled': lambda s: True,
                                                          'trigger': lambda s: called.append(1)})())
    d.run_current()
    assert called == [1]


def test_palette_opens_setting(win, monkeypatch):
    seen = []
    monkeypatch.setattr(win, 'act_settings', lambda focus_key=None: seen.append(focus_key))
    d = win.act_palette(run=False)
    d.edit.setText('velikost písma')
    assert d.current() == ('volba', 'ui.font_size')
    d.run_current()
    assert seen == ['ui.font_size']
