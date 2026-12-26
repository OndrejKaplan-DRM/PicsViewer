"""Rozložení panelů: co je vidět u seznamu a co u obrázku, a jeho uložení mezi spuštěními.

Přepnutí režimu panely jen schová a ukáže. Dřív se rozložení pokaždé obnovovalo přes QMainWindow.restoreState; to po
každém návratu do obrázku nechalo přes fotku viset lištu záložek „Informace | Historie“ a prvky přibývaly.
restoreState proto běží jen jednou, při startu.
"""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtWidgets import QTabBar

from .winsize import WORK, fit


class PaneLayout:
    def _restore_layout(self):
        g = self.s.get_raw('Layout', 'geometry')
        if g:
            self.restoreGeometry(QByteArray.fromBase64(g.encode('ascii')))
        else:
            fit(self, *WORK)
        self._browser_state = None
        st = self.s.get_raw('Layout', 'state_browser')
        if st:
            self._browser_state = QByteArray.fromBase64(st.encode('ascii'))
            self.restoreState(self._browser_state)
        on = (self.s.get_raw('Layout', 'viewer_panes') or '').split(';')
        self._viewer_panes = {'on': [a for a in on if a in self.docks]}
        self._browser_panes = self._panes()

    def save_layout(self):
        if self.mode == 'browser':
            self._browser_state = self.saveState()
        else:
            self._viewer_panes = self._panes()
        self.s.set_raw('Layout', 'geometry', bytes(self.saveGeometry().toBase64()).decode('ascii'))
        if self._browser_state is not None:
            self.s.set_raw('Layout', 'state_browser', bytes(self._browser_state.toBase64()).decode('ascii'))
        self.s.set_raw('Layout', 'viewer_panes', ';'.join(self._viewer_panes['on']))

    @staticmethod
    def toggle_pane(dock):
        """Ukáže, nebo schová panel. Panel v záložce za jiným vidět není, proto ho příkaz vytáhne dopředu."""
        dock.setVisible(dock.isHidden() or dock.visibleRegion().isEmpty())
        if not dock.isHidden():
            dock.raise_()

    def reset_panes(self):
        """Výchozí rozložení: u seznamu všechny panely, u obrázku žádný."""
        self._browser_state = None
        self._viewer_panes = {'on': []}
        self._browser_panes = {'on': list(self.docks)}
        for d in self.docks.values():
            d.setFloating(False)
            d.setVisible(self.mode == 'browser')

    def _panes(self):
        """Stav panelů: viditelné, v záložkách navrchu, šířky a výšky."""
        on = [a for a, d in self.docks.items() if not d.isHidden()]
        top = [a for a in on if not self.docks[a].visibleRegion().isEmpty()]     # záložka vespod nemá platnou velikost
        return {'on': on, 'top': top, 'size': {a: self._pane_size(self.docks[a]) for a in top}}

    def _pane_size(self, dock):
        """Velikost místa, které panel zabírá: u panelů v záložkách i s lištou záložek pod nimi."""
        bars = [t.height() for t in self.findChildren(QTabBar, options=Qt.FindChildOption.FindDirectChildrenOnly)
                if t.isVisible() and t.geometry().top() >= dock.geometry().bottom()]
        return dock.width(), dock.height() + (min(bars) if bars and self.tabifiedDockWidgets(dock) else 0)

    def _set_panes(self, state):
        for a, d in self.docks.items():
            d.setVisible(a in state['on'])
        for a in state.get('top', ()):
            self.docks[a].raise_()
        size = {a: s for a, s in state.get('size', {}).items() if not self.docks[a].isFloating()}
        if size:
            docks = [self.docks[a] for a in size]
            self.resizeDocks(docks, [w for w, _h in size.values()], Qt.Orientation.Horizontal)
            self.resizeDocks(docks, [h for _w, h in size.values()], Qt.Orientation.Vertical)

    def _panes_to_viewer(self):
        self._browser_state, self._browser_panes = self.saveState(), self._panes()
        self._set_panes(self._viewer_panes)

    def _panes_to_browser(self):
        self._viewer_panes = self._panes()
        self._set_panes(self._browser_panes)
