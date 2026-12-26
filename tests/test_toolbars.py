"""Panel nástrojů: málo ikon na úvod, zbytek dohledatelný a připnutelný, přepínání režimů nic neztratí."""
from PySide6.QtWidgets import QToolButton, QWidget

from picsviewer.actions import BY_ID, TOOLBAR
from picsviewer.ui import toolbars

from conftest import pump


def shown(win):
    """Identifikátory akcí, které jsou právě na panelu, v pořadí."""
    ids = {id(a): i for i, a in win.qa.items()}
    return [ids[id(a)] for a in win.tb_main.actions() if id(a) in ids]


def test_base_sets_are_small_and_valid():
    for mode, ids in toolbars.BASE.items():
        ids = [i for i in ids if i != '|']
        assert all(i in BY_ID for i in ids), mode
        assert all(BY_ID[i].icon for i in ids), f'{mode}: funkce na panelu musí mít ikonu'
        assert len(ids) + len(toolbars.TAIL) <= 14, f'{mode}: panel má být přehledný'


def test_toolbar_follows_mode_and_keeps_actions(win, qapp):
    assert shown(win) == [i for i in toolbars.BASE['browser'] if i != '|'] + toolbars.TAIL
    entry = next(e for e in win.browser.model.entries if e.name.lower().endswith('.jpg'))
    children = None
    for _ in range(4):
        win.enter_viewer(entry)
        assert shown(win) == [i for i in toolbars.BASE['viewer'] if i != '|'] + toolbars.TAIL
        win.back_to_list()
        pump(qapp, 0.05)
        n = len(win.tb_main.findChildren(QWidget))
        assert children is None or n <= children, 'přepínání režimů nesmí hromadit prvky panelu'
        children = n
    win.qa['go_back'].toolTip()          # akce okna přepínání přežily


def test_all_icons_and_pins(win):
    win.s.set('ui.toolbar', 'full')
    win.apply_settings()
    assert set(shown(win)) == {i for i in TOOLBAR if i != '|'} | set(toolbars.TAIL)
    win.s.set('ui.toolbar', 'simple')
    win.apply_settings()
    assert toolbars.pinnable(win, 'ocr') and not toolbars.pinnable(win, 'undo')
    toolbars.set_pin(win, 'ocr', True)
    assert 'ocr' in shown(win) and win.s.get('ui.toolbar_pins') == 'ocr'
    toolbars.set_pin(win, 'ocr', False)
    assert 'ocr' not in shown(win)
    win.s.set('ui.toolbar_pins', 'ocr;neznama_funkce')
    win.apply_settings()
    assert shown(win).count('ocr') == 1        # neznámá funkce se přeskočí, známá zůstane


def test_palette_can_pin(win):
    d = win.act_palette(run=False)
    d.edit.setText('ocr')
    assert d.current() == ('akce', 'ocr') and d.pin.isEnabled() and not d.pin.isChecked()
    d.pin.click()
    assert 'ocr' in shown(win)
    d.edit.setText('')
    d.edit.setText('ocr')
    assert d.pin.isChecked()
    d.close()


def test_find_button_has_text_and_menu_offers_everything(win):
    find = win.tb_main.widgetForAction(win.qa['palette'])
    assert isinstance(find, QToolButton) and 'Najít funkci' in find.text()
    texts = [a.text() for a in toolbars.menu(win, find.pos()).actions()]
    assert any('Všechny ikony' in t for t in texts) and any('Připnout' in t for t in texts)


def test_undo_button_keeps_its_list_of_steps(win, qapp):
    """Panel se při přepnutí na obrázek a zpátky staví znovu; šipka u Zpět přitom mizela a nešlo vrátit víc kroků naráz."""
    def steps(aid):
        m = win.tb_main.widgetForAction(win.qa[aid]).menu()
        assert m is not None, f'tlačítko {aid} nemá seznam kroků'
        m.aboutToShow.emit()
        return [a.text() for a in m.actions()]
    assert steps('undo') == ['(nic)']
    win.enter_viewer(next(e for e in win.browser.model.entries if e.name.lower().endswith('.jpg')))
    pump(qapp, .1)
    win.do('grayscale')
    win.do('sharpen')
    assert steps('undo') == ['Obrázek: Doostřeno', 'Obrázek: Stupně šedi']
    win.do('undo')
    assert steps('redo') == ['Obrázek: Doostřeno']
    win.viewer.discard_edits()
    win.back_to_list()
    assert steps('undo') == ['(nic)']
