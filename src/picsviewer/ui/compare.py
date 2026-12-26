"""Porovnání 2–4 obrázků vedle sebe: společné zvětšení a posun, údaje s vyznačením lepšího, rozdílový snímek."""
import os

from PIL import ImageChops, ImageOps
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QVBoxLayout)

from ..core import imageio, meta, ops
from . import keys
from .imageview import ImageView
from .thumbloader import pil_to_qimage
from .winsize import WORK, fit


class Pane(QFrame):
    def __init__(self, keymap, entry, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.entry = entry
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self.head = QLabel()
        self.head.setTextFormat(Qt.TextFormat.RichText)
        self.head.setWordWrap(True)
        self.view = ImageView(keymap, self)
        self.view.fit_mode = 'fit'
        row = QHBoxLayout()
        self.b_open = QPushButton('Otevřít')
        self.b_del = QPushButton('Do Koše')
        row.addWidget(self.b_open)
        row.addWidget(self.b_del)
        row.addStretch()
        lay.addWidget(self.head)
        lay.addWidget(self.view, 1)
        lay.addLayout(row)
        self.pil = None
        self.qimg = None
        self.error = ''
        try:
            doc = imageio.open_doc(entry)
            try:
                self.pil = imageio.render(doc, 0, exif_rotate=True)
                self.taken = imageio.exif_taken(doc._pil) if doc._pil is not None else ''
            finally:
                doc.close()
            self.qimg = pil_to_qimage(imageio.to_display(self.pil, False))
        except Exception as e:   # noqa: BLE001
            self.error = str(e)
            self.taken = ''

    def set_head(self, best_px, best_size):
        e = self.entry
        if self.pil is None:
            self.head.setText(f'<b>{e.name}</b><br>{self.error}')
            return
        w, h = self.pil.size
        px = f'{w} × {h} px' + (' <span style="color:#2e7d32">▲ nejvíc</span>' if w * h == best_px else '')
        sz = meta.short_size(e.size) + (' <span style="color:#2e7d32">▲</span>' if e.size == best_size else '')
        when = meta.fmt_taken(self.taken) or meta.fmt_time(e.mtime)
        self.head.setText(f'<b>{e.name}</b><br>{px} · {sz} · {e.fmt.name if e.fmt else ""}<br>'
                          f'<span style="color:#666">{when} · {os.path.dirname(e.real)}</span>')


class CompareDialog(QDialog):
    def __init__(self, parent, entries):
        super().__init__(parent)
        self.setWindowTitle('Porovnání obrázků')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        fit(self, *WORK)
        km = getattr(parent, 'keymap', None)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.panes = [Pane(km, e) for e in entries[:4]]
        finally:
            QApplication.restoreOverrideCursor()
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.sync = QCheckBox('Společné zvětšení a posun')
        self.sync.setChecked(True)
        bar.addWidget(self.sync)
        for text, fn in (('Přizpůsobit (0)', self.fit), ('100 % (1)', self.full), ('Rozdíl (D)', self.toggle_diff)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch()
        bar.addWidget(QLabel('Kolečko = zvětšení, tažení = posun; Esc zavře'))
        bar.addWidget(keys.help_button(self, 'compare'))
        lay.addLayout(bar)
        row = QHBoxLayout()
        self.row = row
        lay.addLayout(row, 1)
        best_px, best_size = self._best()
        for p in self.panes:
            p.set_head(best_px, best_size)
            p.view.wheel_mode = 'zoom'
            p.view.view_changed.connect(lambda src=p.view: self._synced(src))
            p.b_open.clicked.connect(lambda _=False, e=p.entry: (self.accept(), parent.open_path(e.real)))
            p.b_del.clicked.connect(lambda _=False, pane=p: self.trash(pane))
            row.addWidget(p, 1)
        self.diff_on = False
        self._busy = False
        keys.attach(self, 'compare', {'fit': self.fit, 'full': self.full, 'diff': self.toggle_diff,
                                      'in': lambda: self.panes[0].view.zoom_step(1), 'out': lambda: self.panes[0].view.zoom_step(-1)})

    def showEvent(self, ev):
        super().showEvent(ev)
        for p in self.panes:
            p.view.set_image(p.qimg)
            if p.qimg is None:
                p.view.set_message(p.error)

    def fit(self):
        self._all(lambda v: v.apply_fit('fit'))

    def full(self):
        for p in self.panes:
            p.view._user_zoomed = True          # 100 % není „přizpůsobit“: při změně okna zůstane
        self._all(lambda v: v.set_zoom(1.0))

    def _all(self, fn):
        self._busy = True
        try:
            for p in self.panes:
                fn(p.view)
        finally:
            self._busy = False

    def _synced(self, src):
        if self._busy or not self.sync.isChecked():
            return
        rel = src.view_rel()
        self._busy = True
        try:
            for p in self.panes:
                if p.view is not src and src._user_zoomed:
                    p.view.set_view_rel(rel)
                elif p.view is not src:             # přizpůsobené oknu: každý se vejde do svého místa, i když se změní
                    p.view.apply_fit('fit')
        finally:
            self._busy = False

    def toggle_diff(self):
        """Druhý obrázek nahradí zesíleným rozdílem proti prvnímu (stejné = černá)."""
        if len(self.panes) < 2 or self.panes[0].pil is None or self.panes[1].pil is None:
            return
        a, p2 = self.panes[0], self.panes[1]
        self.diff_on = not self.diff_on
        if self.diff_on:
            im1 = ops.eight(a.pil).convert('RGB')
            im2 = ops.eight(p2.pil).convert('RGB').resize(im1.size)
            d = ImageOps.autocontrast(ImageChops.difference(im1, im2).convert('L'), cutoff=0.5)
            p2.view.set_image(pil_to_qimage(d), keep_view=True)
            p2.head.setText(p2.head.text().split('<br>')[0] + '<br><b style="color:#c62828">Rozdíl proti prvnímu '
                            '(světlá místa se liší)</b>')
        else:
            p2.view.set_image(p2.qimg, keep_view=True)
            p2.set_head(*self._best())

    def _best(self):
        """Největší rozlišení a velikost souboru – jen když se obrázky liší (shoda se nevyznačuje)."""
        pxs = [p.pil.width * p.pil.height for p in self.panes if p.pil is not None]
        sizes = [p.entry.size for p in self.panes]
        return (max(pxs) if len(set(pxs)) > 1 else -1), (max(sizes) if len(set(sizes)) > 1 else -1)

    def trash(self, pane):
        from . import deleting
        mw = self.parent()
        res = deleting.run(mw, [pane.entry], parent=self)
        if res is None:
            return
        _done, errors, text = res
        if errors:
            QMessageBox.warning(self, 'Smazat', '\n'.join(errors))
            return
        mw.viewer.decoder.invalidate()
        mw.refresh(quiet=True)
        self.panes.remove(pane)
        pane.setParent(None)
        pane.deleteLater()
        mw.status_msg(text)
        if len(self.panes) < 2:
            self.accept()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(ev)


