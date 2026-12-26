"""Hledání funkcí: diakritika, synonyma, zanořené akce, volby nastavení, spuštění akce."""
import pytest

from picsviewer.actions import ACTIONS
from picsviewer.settings import SCHEMA
from picsviewer.ui import palette

# Běžná slova, na která hledání do 1.11.1 nenašlo nic, a funkce, kterou jimi člověk myslí.
EVERYDAY = {
    'černobílá': 'grayscale', 'zesvětlit': 'enhance', 'tmavá fotka': 'auto_adjust', 'zaostřit': 'sharpen', 'rozmazaná': 'sharpen',
    'zrcadlit': 'flip_h', 'narovnat': 'rotate_any', 'horizont': 'rotate_any', 'pasová fotka': 'crop', 'čtverec': 'crop', 'mail': 'resize',
    'komprese': 'save_as', 'kvalita': 'save_as', 'číslovat': 'batch', 'schránka': 'copy', 'flashka': 'copy_to', 'hledat': 'filter',
    'třídit': 'quick_sort', 'roztřídit': 'quick_sort', 'seřadit': 'sort_name', 'dvojče': 'dupes', 'koláž': 'contact_sheet',
    'hvězdy': 'rate_5', 'osoba': 'tags_edit', 'poloha': 'info', 'soukromí': 'strip_meta', 'promítat': 'slideshow', 'smyčka': 'slideshow',
    'prodleva': 'view.slideshow_s', 'přiblížit': 'zoom_in', 'oddálit': 'zoom_out', 'přidružit': 'assoc', 'skener': 'old_photos',
}


@pytest.mark.parametrize('word, eid', EVERYDAY.items())
def test_everyday_words_find_the_function(word, eid):
    assert eid in [e[1] for e in palette.search(word)][:4]


def test_synonyms_belong_to_something_real():
    assert set(palette.SYNONYMA) <= {a.id for a in ACTIONS} | set(SCHEMA)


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
