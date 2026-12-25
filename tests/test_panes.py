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
