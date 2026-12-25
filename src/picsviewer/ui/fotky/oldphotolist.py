"""Seznam fotek vpravo a pás skenů vlevo v okně Staré fotky: miniatury, zaškrtávání, co je uložené a co čeká na kontrolu."""
import os
from dataclasses import replace

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QListWidgetItem

from ...core import oldphoto, popis
from ...core.vektor import fmt, many
from .oldphotojob import screen
from .oldphotosave import FOTKA


class Lists:
    """Část okna `OldPhotoDialog`: obě pole se skládají znovu z rámečků, samy si nic nepamatují."""

    # ---------- pás skenů ----------
    def _strip(self):
        """Pás skenů vlevo; u jediného skenu není potřeba."""
        self.strip.blockSignals(True)
        self.strip.clear()
        for s in self.sheets:
            it = QListWidgetItem()
            it.setSizeHint(QSize(140, 72))
            self.strip.addItem(it)
            self._mark(s)
        self.strip.setCurrentRow(self.i)
        self.strip.blockSignals(False)
        self.strip.setVisible(len(self.sheets) > 1)

    def _mark(self, s):
        """Řádek skenu v pásu: miniatura, jméno a jak je na tom."""
        it = self.strip.item(self.sheets.index(s)) if s in self.sheets else None
        if it is None:
            return
        n, done, bad = len(s.frames), sum(f.id in s.saved and not f.on for f in s.frames), len(s.doubts)
        state = {'ceka': 'hledá se…', 'chyba': 'nejde otevřít'}.get(s.state) or '\n'.join(t for t in (
            many(n, *FOTKA) + (' ✓' if done == n > 0 else ''), f'{bad} ke kontrole' if bad else '', f'uloženo {done} z {n}' if 0 < done < n else '') if t)
        it.setText(f'{s.name}\n{state}')
        it.setToolTip(s.error or s.entry.real)
        it.setForeground(Qt.GlobalColor.red if s.state == 'chyba' else self.palette().text().color())
        it.setIcon(_tile(s.thumb, self.strip.iconSize(), self.devicePixelRatioF()))

    # ---------- fotky na skenu ----------
    def _rows(self):
        s, box = self.sheet, self.list
        box.blockSignals(True)
        box.clear()
        for n, f in enumerate(s.frames, 1):
            w, h = f.size
            dims = f'{w} × {h} bodů' + (f' ({fmt(w / s.dpi * 2.54, 1)} × {fmt(h / s.dpi * 2.54, 1)} cm)' if s.dpi else '')
            about = ', '.join(t for t in (popis.tidy(f.who), popis.tidy(f.when)) if t)
            q = s.saved.get(f.id)
            if q is not None and f.id in self.view.saved:
                more = ('upraveno od uložení: ' if f.result != q.frame.result else 'uloženo: ') + os.path.basename(q.path)
            else:
                more = f.doubt or ('upraveno ručně' if f.hand else f'natočeno {fmt(f.angle, 1)}°' if abs(f.angle) >= .1 else 'rovně')
            it = QListWidgetItem(self._icon(f), f'{n}.  {about or dims}\n{more}')
            it.setToolTip('\n'.join(t for t in (about, dims, more) if t))
            it.setSizeHint(QSize(1, max(box.iconSize().height() + 2, 2 * box.fontMetrics().height() + 4)))     # dlouhý popis se zkrátí
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if f.on else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, f.id)
            box.addItem(it)
            if f.id == self.view.sel:
                box.setCurrentItem(it)
        box.blockSignals(False)
        n, on = len(s.frames), len(s.chosen)
        self.title.setText(f'Uložit {on} z {n}' if n else 'Fotky na skenu')
        self.title.setEnabled(n > 0)
        self.title.setCheckState(Qt.CheckState.Checked if n and on == n else Qt.CheckState.PartiallyChecked if on else Qt.CheckState.Unchecked)
        have = dict.fromkeys((self.view.color(f).name(), self.view.meaning(f)) for f in s.frames)
        self.legend.setText(' &nbsp; '.join(f'<span style="color:{c}">■</span>&nbsp;{t.replace(" ", "&nbsp;")}' for c, t in have))
        self.legend.setVisible(bool(have))

    def _icon(self, f):
        """Miniatura výřezu s barvou rámečku; počítá se ze zmenšeného skenu."""
        if self.small is None:
            return QIcon()
        color = self.view.color(f)
        key = f.place, color.name()
        if key not in self._icons:
            from PIL import ImageOps
            k = self.small.width / self.sheet.size[0]
            im = oldphoto.extract(self.small, replace(f, quad=tuple((x * k, y * k) for x, y in f.quad)), 52).convert('RGB')
            self._icons[key] = _tile(screen(ImageOps.expand(im, 3, color.getRgb()[:3])), self.list.iconSize(), self.devicePixelRatioF())
        return self._icons[key]

    def _row(self, r):
        it = self.list.item(r)
        if it is not None:
            self.view.select(it.data(Qt.ItemDataRole.UserRole))

    def _ticked(self, it):
        fid = it.data(Qt.ItemDataRole.UserRole)
        self.sheet.tick(fid, it.checkState() == Qt.CheckState.Checked)
        self.view.set_frames(self.sheet.frames, fid)
        self._changed()

    def tick_all(self, on):
        """Zaškrtne, nebo odškrtne všechny fotky na skenu."""
        for f in self.sheet.frames:
            self.sheet.tick(f.id, on)
        self.view.set_frames(self.sheet.frames)
        self._changed()


def _tile(img, size, dpr):
    """Miniatura uprostřed stejně velkého políčka: texty v seznamu jsou pod sebou a výběr obrázek nepřebarví."""
    pm = QPixmap(size * dpr)
    pm.fill(Qt.GlobalColor.transparent)
    if img is not None:
        k = min(1.0, pm.width() / img.width(), pm.height() / img.height())
        box = QRect(0, 0, max(1, round(img.width() * k)), max(1, round(img.height() * k)))
        box.moveCenter(pm.rect().center())
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(box, img)
        p.end()
    pm.setDevicePixelRatio(dpr)
    out = QIcon(pm)
    out.addPixmap(pm, QIcon.Mode.Selected)
    return out
