"""Dialogy úprav: změna velikosti, plátno, barevná hloubka, jas/kontrast/gama/sytost s živým náhledem."""
from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton,
                               QRadioButton, QSlider, QSpinBox, QVBoxLayout)

from ..core import imageio, meta, ops
from .thumbloader import pil_to_qimage


def _buttons(d):
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    return bb


class ResizeDialog(QDialog):
    PRESETS = [('', 'Vlastní'), ('L3840', 'Delší strana 3840 (4K)'), ('L2560', 'Delší strana 2560'),
               ('L1920', 'Delší strana 1920 (Full HD)'), ('L1280', 'Delší strana 1280'), ('L1024', 'Delší strana 1024'),
               ('L800', 'Delší strana 800'), ('L640', 'Delší strana 640'), ('P200', '200 %'), ('P50', '50 %'),
               ('P25', '25 %'), ('M2', '2 megapixely'), ('M8', '8 megapixelů')]

    def __init__(self, parent, im):
        super().__init__(parent)
        self.setWindowTitle('Změnit velikost / rozlišení')
        self.w0, self.h0 = im.size
        dpi = im.info.get('dpi', (96, 96))
        dpi = int(round(dpi[0] if isinstance(dpi, tuple) else dpi)) or 96
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f'Původní: {self.w0} × {self.h0} px ({meta.num(self.w0 * self.h0 / 1e6, 2)} MP)'))
        form = QFormLayout()
        self.preset = QComboBox()
        for k, t in self.PRESETS:
            self.preset.addItem(t, k)
        form.addRow('Předvolba:', self.preset)
        self.w = QSpinBox(maximum=65000, minimum=1, value=self.w0, suffix=' px')
        self.h = QSpinBox(maximum=65000, minimum=1, value=self.h0, suffix=' px')
        self.pct = QDoubleSpinBox(maximum=2000, minimum=0.1, value=100, suffix=' %', decimals=1)
        form.addRow('Šířka:', self.w)
        form.addRow('Výška:', self.h)
        form.addRow('Procenta:', self.pct)
        self.keep = QCheckBox('Zachovat poměr stran')
        self.keep.setChecked(True)
        form.addRow('', self.keep)
        self.filter = QComboBox()
        for k, t in ops.FILTER_NAMES:
            self.filter.addItem(t, k)
        form.addRow('Převzorkování:', self.filter)
        self.dpi = QSpinBox(maximum=4800, minimum=1, value=dpi, suffix=' DPI')
        form.addRow('Rozlišení:', self.dpi)
        lay.addLayout(form)
        self.info = QLabel()
        lay.addWidget(self.info)
        lay.addWidget(_buttons(self))
        self._busy = False
        self.w.valueChanged.connect(lambda v: self._changed('w'))
        self.h.valueChanged.connect(lambda v: self._changed('h'))
        self.pct.valueChanged.connect(lambda v: self._changed('p'))
        self.dpi.valueChanged.connect(lambda v: self._update_info())
        self.preset.currentIndexChanged.connect(self._preset)
        self._update_info()

    def _preset(self):
        k = self.preset.currentData()
        if not k:
            return
        kind, val = k[0], float(k[1:])
        w, h = (ops.fit_size(self.w0, self.h0, long_side=int(val)) if kind == 'L' else
                ops.fit_size(self.w0, self.h0, percent=val) if kind == 'P' else
                ops.fit_size(self.w0, self.h0, megapixels=val))
        self._set(w, h)

    def _set(self, w, h):
        self._busy = True
        self.w.setValue(w)
        self.h.setValue(h)
        self.pct.setValue(w / self.w0 * 100)
        self._busy = False
        self._update_info()

    def _changed(self, src):
        if self._busy:
            return
        self._busy = True
        if src == 'p':
            w, h = ops.fit_size(self.w0, self.h0, percent=self.pct.value())
            self.w.setValue(w)
            self.h.setValue(h)
        elif self.keep.isChecked():
            if src == 'w':
                self.h.setValue(max(1, round(self.w.value() * self.h0 / self.w0)))
            else:
                self.w.setValue(max(1, round(self.h.value() * self.w0 / self.h0)))
            self.pct.setValue(self.w.value() / self.w0 * 100)
        self._busy = False
        self._update_info()

    def _update_info(self):
        w, h, d = self.w.value(), self.h.value(), self.dpi.value()
        self.info.setText(f'Nová velikost: {w} × {h} px ({meta.num(w * h / 1e6, 2)} MP), '
                          f'tisk při {d} DPI: {meta.num(w / d * 2.54, 1)} × {meta.num(h / d * 2.54, 1)} cm')

    def values(self):
        return self.w.value(), self.h.value(), self.filter.currentData(), self.dpi.value()


class CanvasDialog(QDialog):
    def __init__(self, parent, im):
        super().__init__(parent)
        self.setWindowTitle('Velikost plátna a okraje')
        self.w0, self.h0 = im.size
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.w = QSpinBox(maximum=65000, minimum=1, value=self.w0, suffix=' px')
        self.h = QSpinBox(maximum=65000, minimum=1, value=self.h0, suffix=' px')
        self.margin = QSpinBox(maximum=5000, minimum=-5000, value=0, suffix=' px')
        self.margin.valueChanged.connect(lambda m: (self.w.setValue(self.w0 + 2 * m), self.h.setValue(self.h0 + 2 * m)))
        form.addRow('Okraj na každé straně:', self.margin)
        form.addRow('Šířka plátna:', self.w)
        form.addRow('Výška plátna:', self.h)
        lay.addLayout(form)
        grid = QGridLayout()
        self.anchor = QButtonGroup(self)
        names = [['left-top', 'center-top', 'right-top'], ['left-center', 'center', 'right-center'],
                 ['left-bottom', 'center-bottom', 'right-bottom']]
        for r, row in enumerate(names):
            for c, n in enumerate(row):
                b = QRadioButton()
                b.setProperty('anchor', n)
                self.anchor.addButton(b)
                grid.addWidget(b, r, c)
                if n == 'center':
                    b.setChecked(True)
        box = QGroupBox('Umístění obrázku')
        box.setLayout(grid)
        lay.addWidget(box)
        row = QHBoxLayout()
        row.addWidget(QLabel('Barva okraje:'))
        self.color = QColor('#ffffff')
        self.cbtn = QPushButton()
        self.cbtn.clicked.connect(self._pick)
        self.transparent = QCheckBox('průhledný')
        row.addWidget(self.cbtn)
        row.addWidget(self.transparent)
        row.addStretch()
        lay.addLayout(row)
        self._paint_btn()
        lay.addWidget(_buttons(self))

    def _pick(self):
        c = QColorDialog.getColor(self.color, self)
        if c.isValid():
            self.color = c
            self._paint_btn()

    def _paint_btn(self):
        pm = QPixmap(32, 14)
        pm.fill(self.color)
        from PySide6.QtGui import QIcon
        self.cbtn.setIcon(QIcon(pm))

    def values(self):
        a = self.anchor.checkedButton().property('anchor')
        c = self.color
        col = (c.red(), c.green(), c.blue(), 0 if self.transparent.isChecked() else 255)
        return self.w.value(), self.h.value(), a, col


class DepthDialog(QDialog):
    def __init__(self, parent, im):
        super().__init__(parent)
        self.setWindowTitle('Barevná hloubka')
        lay = QVBoxLayout(self)
        desc, bpp, _ = meta.MODE_DESC.get(im.mode, (im.mode, 0, 0))
        lay.addWidget(QLabel(f'Aktuálně: {desc} ({im.mode}), {bpp} b/pixel'))
        self.group = QButtonGroup(self)
        for key, text in ops.DEPTHS:
            b = QRadioButton(text)
            b.setProperty('k', key)
            self.group.addButton(b)
            lay.addWidget(b)
        self.group.buttons()[5].setChecked(True)
        self.dither = QCheckBox('Rozptylování (Floyd–Steinberg) – plynulejší přechody u 1, 4 a 8 bitů')
        self.dither.setChecked(True)
        lay.addWidget(self.dither)
        lay.addWidget(_buttons(self))

    def values(self):
        return self.group.checkedButton().property('k'), self.dither.isChecked()

    def label(self):
        return self.group.checkedButton().text().split('–')[0].strip()


class EnhanceDialog(QDialog):
    """Jas, kontrast, gama a sytost s živým náhledem na zmenšenině."""

    def __init__(self, parent, im):
        super().__init__(parent)
        self.setWindowTitle('Jas, kontrast, gama, sytost')
        small = im.copy()
        small.thumbnail((520, 400), Image.Resampling.BILINEAR)
        self.small = imageio.to_display(small, False)
        lay = QVBoxLayout(self)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(520, 400)
        lay.addWidget(self.preview)
        form = QFormLayout()
        self.sliders = {}
        for key, label in (('b', 'Jas'), ('c', 'Kontrast'), ('g', 'Gama'), ('s', 'Sytost')):
            row = QHBoxLayout()
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(-100, 100)
            sl.setValue(0)
            val = QLabel('0')
            val.setMinimumWidth(36)
            sl.valueChanged.connect(lambda v, lab=val: (lab.setText(str(v)), self._timer.start()))
            row.addWidget(sl)
            row.addWidget(val)
            form.addRow(label + ':', row)
            self.sliders[key] = sl
        lay.addLayout(form)
        reset = QPushButton('Vynulovat')
        reset.clicked.connect(lambda: [s.setValue(0) for s in self.sliders.values()])
        bb = _buttons(self)
        bb.addButton(reset, QDialogButtonBox.ButtonRole.ResetRole)
        lay.addWidget(bb)
        self._timer = QTimer(self, singleShot=True, interval=60, timeout=self._update)
        self._update()

    @staticmethod
    def _factor(v):
        return 1.0 + v / 100.0

    def values(self):
        s = self.sliders
        g = 2 ** (s['g'].value() / 100.0 * 1.5)
        return self._factor(s['b'].value()), self._factor(s['c'].value()), g, self._factor(s['s'].value())

    def _update(self):
        b, c, g, s = self.values()
        out = ops.enhance(self.small, b, c, g, s)
        self.preview.setPixmap(QPixmap.fromImage(pil_to_qimage(imageio.to_display(out, False))))
