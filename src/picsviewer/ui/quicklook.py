"""Rychlý náhled mezerníkem (jako Quick Look): ztmavené pozadí, karta se stínem, záhlaví s údaji a nápovědou.

Šipky dál listují seznamem (fokus zůstává v seznamu), Enter otevře prohlížeč, mezerník / Esc / klik mimo zavře.
"""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QToolButton, QVBoxLayout,
                               QWidget)

from ..core import meta
from .imageview import ImageView

CARD_BG = '#1e2126'
RADIUS = 10


class Backdrop(QWidget):
    """Poloprůhledné ztmavení seznamu; klik mimo kartu náhled zavře."""

    def __init__(self, parent, on_click):
        super().__init__(parent)
        self.alpha = 0
        self.on_click = on_click
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(12, 16, 22, self.alpha))

    def mousePressEvent(self, ev):
        self.on_click()

    def wheelEvent(self, ev):
        ev.accept()


class Card(QFrame):
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        p.fillPath(path, QColor(CARD_BG))
        p.setPen(QColor(255, 255, 255, 40))
        p.drawPath(path)


class QuickLook(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.back = Backdrop(win.browser, self.close)
        self.card = Card(self.back)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(42)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 170))
        self.card.setGraphicsEffect(shadow)
        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(6)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setStyleSheet('color:#f2f4f7;font-weight:bold;font-size:11pt;background:transparent')
        self.pos = QLabel()
        self.pos.setStyleSheet('color:#9aa4b2;background:transparent')
        close = QToolButton()
        close.setText('✕')
        close.setAutoRaise(True)
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.setStyleSheet('QToolButton{color:#c9d1db;border:none;font-size:12pt;padding:0 4px;background:transparent}'
                            'QToolButton:hover{color:white;background:#3a3f47;border-radius:4px}')
        close.clicked.connect(self.close)
        head.addWidget(self.title, 1)
        head.addWidget(self.pos)
        head.addWidget(close)
        self.info = QLabel()
        self.info.setStyleSheet('color:#aab3bf;background:transparent')
        self.view = ImageView(win.keymap, self.card)
        self.view.bg = QColor(CARD_BG)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.view.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)
        hint = QLabel('šipky listují   ·   Enter otevře   ·   mezerník / Esc zavře')
        hint.setStyleSheet('color:#7d8794;background:transparent;font-size:8pt')
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addLayout(head)
        lay.addWidget(self.info)
        lay.addWidget(self.view, 1)
        lay.addWidget(hint)
        self.vpath = None
        self.anim = QVariantAnimation(self, startValue=0, endValue=150, duration=140,
                                      easingCurve=QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._fade)
        win.viewer.decoder.done.connect(self._done)
        win.browser.current_changed.connect(self._show)

    def _fade(self, v):
        self.back.alpha = int(v)
        self.back.update()

    def run(self):
        self._place()
        self.back.show()
        self.back.raise_()
        self.win.browser.view().installEventFilter(self)
        self.win.browser.installEventFilter(self)
        self.anim.start()
        self._show(self.win.browser.current_entry())

    def _place(self):
        r = self.win.browser.rect()
        self.back.setGeometry(r)
        pct = self.win.s.get('browse.quicklook_pct') / 100
        w, h = int(r.width() * pct), int(r.height() * pct)
        self.card.setGeometry((r.width() - w) // 2, (r.height() - h) // 2, w, h)

    def _show(self, e):
        model = self.win.browser.model
        if e is None or e.kind in ('parent', 'dir'):
            self.view.set_image(None)
            self.title.setText(e.name if e else '')
            self.info.setText('Složka' if e is not None and e.kind == 'dir' else '')
            self.view.set_message('')
            return
        self.vpath = e.vpath
        row = model.row_of(e.vpath)
        files = [x for x in model.entries if x.kind not in ('parent', 'dir')]
        idx = next((i for i, x in enumerate(files) if x.vpath == e.vpath), -1)
        self.title.setText(e.name)
        self.pos.setText(f'{idx + 1} / {len(files)}' if idx >= 0 and row >= 0 else '')
        self._set_info(e)
        r = self.win.viewer.decoder.cached(e, 0)
        if r is not None:
            self._done(r)
        else:
            self.view.set_image(None)
            self.view.set_message('Načítám…')
            self.win.viewer.decoder.request(e, 0, self.view.view_size_px(), current=True)

    def _set_info(self, e, dims=None):
        m = self.win.browser.model.meta.get(e.vpath, {})
        w, h = dims or (m.get('w'), m.get('h'))
        parts = [f'{w} × {h} px' if w else '', meta.short_size(e.size), e.fmt.name if e.fmt else '',
                 meta.fmt_taken(m.get('taken') or '') or meta.fmt_time(e.mtime)]
        ai = m.get('ai', 0)
        text = '   ·   '.join(x for x in parts if x)
        if ai >= 3:
            text += '   ·   <span style="color:#d7a6ff"><b>AI</b> ' + ('vytvořeno' if ai >= 4 else 'upraveno') + '</span>'
        r = (m.get('tags') or (0,))[0]
        if r:
            text += f'   ·   <span style="color:#ffc83d">{"★" * r}</span>'
        self.info.setText(text)

    def _done(self, r):
        if r.entry.vpath != self.vpath or not self.back.isVisible():
            return
        if r.error:
            self.view.set_image(None)
            self.view.set_message(f'{r.entry.name}\n{r.error}')
        else:
            self.view.set_image(r.qimg, r.fit)
            if r.pil is not None:
                self._set_info(r.entry, r.pil.size)

    def close(self):
        self.win.browser.view().removeEventFilter(self)
        self.win.browser.removeEventFilter(self)
        try:
            self.win.viewer.decoder.done.disconnect(self._done)
            self.win.browser.current_changed.disconnect(self._show)
        except (RuntimeError, TypeError):
            pass
        self.anim.stop()
        self.back.hide()
        self.back.deleteLater()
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
