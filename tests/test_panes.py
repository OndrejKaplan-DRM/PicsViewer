"""Panely při přepínání seznam ↔ obrázek: nic nezůstane viset přes fotku, velikosti drží, prvky nepřibývají."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTabBar

from conftest import pump


def sizes(win):
    return {a: (d.width(), d.height()) for a, d in win.docks.items() if d.isVisible() and not d.visibleRegion().isEmpty()}


def test_panes_survive_mode_switching(win, qapp):
    win.resizeDocks([win.d_tree, win.d_preview], [270, 330], Qt.Orientation.Horizontal)
    pump(qapp, 0.1)
    before = sizes(win)
    entry = next(e for e in win.browser.model.entries if e.name.lower().endswith('.jpg'))
    bars = len(win.findChildren(QTabBar))
    for _ in range(3):
        win.enter_viewer(entry)
        pump(qapp, 0.1)
        assert not any(d.isVisible() for d in win.docks.values())
        seen = [t.geometry() for t in win.findChildren(QTabBar, options=Qt.FindChildOption.FindDirectChildrenOnly)
                if t.isVisible() and win.rect().intersects(t.geometry())]
        assert not seen, 'lišta záložek panelů nesmí viset přes obrázek'
        win.back_to_list()
        pump(qapp, 0.1)
        assert sizes(win) == before
    assert len(win.findChildren(QTabBar)) == bars, 'prvky nesmí přibývat'


def test_viewer_panes_are_remembered(win, qapp):
    entry = next(e for e in win.browser.model.entries if e.name.lower().endswith('.jpg'))
    win.enter_viewer(entry)
    win.do('panel_info')
    assert win.d_info.isVisible()
    win.back_to_list()
    assert win.d_tree.isVisible()
    win.enter_viewer(entry)
    assert win.d_info.isVisible() and not win.d_tree.isVisible()
    win.save_layout()
    assert win.s.get_raw('Layout', 'viewer_panes') == 'panel_info'
    win.back_to_list()
    win.do('reset_layout')
    assert all(d.isVisible() for d in win.docks.values())


def test_opened_panel_shows_the_current_file(win, qapp):
    """Panel zavřený u jednoho souboru a otevřený u jiného ukazoval údaje toho prvního (do 1.11.0)."""
    def shown():
        return next(v for _name, rows in win.info.sections for k, v in rows if k == 'Název')
    one, two = [e for e in win.browser.model.entries if e.name.lower().endswith(('.jpg', '.png'))][:2]
    win.browser.select_vpath(one.vpath)
    pump(qapp, 0.5)
    assert shown() == one.name
    win.do('panel_info')
    win.browser.select_vpath(two.vpath)
    pump(qapp, 0.3)
    win.do('panel_info')
    pump(qapp, 0.5)
    assert shown() == two.name, 'v seznamu'
    win.enter_viewer(two)
    pump(qapp, 0.4)
    win.do('next')
    pump(qapp, 0.4)
    win.do('panel_info')
    pump(qapp, 0.2)
    assert shown() == win.viewer.current_entry().name != two.name, 'u otevřené fotky'


def test_panel_command_brings_the_panel_to_front(win, qapp):
    """Informace a Historie jsou v záložkách: zapnutý panel se vracel za tu druhou a nebyl vidět (do 1.11.0)."""
    win.do('panel_info')
    pump(qapp, 0.1)
    assert win.d_info.isHidden()
    win.do('panel_info')
    pump(qapp, 0.1)
    assert not win.d_info.visibleRegion().isEmpty(), 'zapnutý panel musí být vpředu'
    win.do('panel_history')
    pump(qapp, 0.1)
    assert not win.d_hist.visibleRegion().isEmpty() and not win.d_info.isHidden(), 'druhý panel se vytáhne dopředu, neschová se'
    win.do('panel_history')
    assert win.d_hist.isHidden()
