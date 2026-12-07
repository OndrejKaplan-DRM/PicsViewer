"""Rychlý náhled mezerníkem (jako Quick Look): velký náhled přes seznam, šipky listují, mezerník/Esc zavře."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QVBoxLayout

from .imageview import ImageView


class QuickLook(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.frame = QFrame(win.browser)
        self.frame.setFrameShape(QFrame.Shape.Panel)
        self.frame.setFrameShadow(QFrame.Shadow.Raised)
        self.frame.setLineWidth(2)
        lay = QVBoxLayout(self.frame)
        lay.setContentsMargins(3, 3, 3, 3)
        self.view = ImageView(win.keymap, self.frame)
        self.view.bg = QColor('#202020')
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay.addWidget(self.view)
        self.vpath = None
        win.viewer.decoder.done.connect(self._done)
        win.browser.current_changed.connect(self._show)

    def run(self):
        self._place()
        self.frame.show()
        self.frame.raise_()
        self.win.browser.view().installEventFilter(self)
        self._show(self.win.browser.current_entry())

    def _place(self):
        pct = self.win.s.get('browse.quicklook_pct') / 100
        r = self.win.browser.rect()
        w, h = int(r.width() * pct), int(r.height() * pct)
        self.frame.setGeometry((r.width() - w) // 2, (r.height() - h) // 2, w, h)

    def _show(self, e):
        if e is None or e.kind in ('parent', 'dir'):
            self.view.set_image(None)
            self.view.set_message(e.name if e else '')
            return
        self.vpath = e.vpath
        r = self.win.viewer.decoder.cached(e, 0)
        if r is not None:
            self._done(r)
        else:
            self.view.set_message('Načítám…')
            self.win.viewer.decoder.request(e, 0, self.view.view_size_px(), current=True)

    def _done(self, r):
        if r.entry.vpath != self.vpath or not self.frame.isVisible():
            return
        if r.error:
            self.view.set_image(None)
            self.view.set_message(f'{r.entry.name}\n{r.error}')
        else:
            self.view.set_image(r.qimg, r.fit)
            self.view.overlay = [r.entry.name]

    def close(self):
        self.win.browser.view().removeEventFilter(self)
        try:
            self.win.viewer.decoder.done.disconnect(self._done)
            self.win.browser.current_changed.disconnect(self._show)
        except (RuntimeError, TypeError):
            pass
        self.frame.hide()
        self.frame.deleteLater()
        self.deleteLater()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.KeyPress:
            k = ev.key()
            if k in (Qt.Key.Key_Space, Qt.Key.Key_Escape):
                self.close()
                return True
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.close()
                self.win.enter_viewer()
                return True
        elif ev.type() == QEvent.Type.Resize:
            self._place()
        return False
