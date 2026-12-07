"""Okno Informace o souboru (I, Alt+Enter): vlastnosti, EXIF, GPS, histogram, formát, kontrolní součty."""
import threading

from PIL import Image
from PySide6.QtCore import QObject, QPointF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from ..core import imageio, meta
from .panels import InfoPanel


class Histogram(QWidget):
    def __init__(self, im, parent=None):
        super().__init__(parent)
        self.setMinimumSize(520, 260)
        small = imageio.to_display(im, False)
        small = small.copy()
        small.thumbnail((800, 800), Image.Resampling.BILINEAR)
        rgb = small.convert('RGB')
        h = rgb.histogram()
        self.ch = {'R': h[0:256], 'G': h[256:512], 'B': h[512:768], 'L': rgb.convert('L').histogram()}
        self.stats = {}
        for k, hist in self.ch.items():
            n = sum(hist) or 1
            mean = sum(i * v for i, v in enumerate(hist)) / n
            var = sum((i - mean) ** 2 * v for i, v in enumerate(hist)) / n
            self.stats[k] = (mean, var ** 0.5)
        self.clip_hi = sum(self.ch['L'][250:]) / (sum(self.ch['L']) or 1) * 100
        self.clip_lo = sum(self.ch['L'][:6]) / (sum(self.ch['L']) or 1) * 100

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect().adjusted(8, 8, -8, -48)
        p.fillRect(r, QColor('#202020'))
        peak = max(max(v[2:254]) for v in self.ch.values()) or 1
        colors = {'L': QColor(220, 220, 220, 110), 'R': QColor(255, 60, 60, 150), 'G': QColor(60, 220, 60, 150),
                  'B': QColor(80, 120, 255, 150)}
        for k in ('L', 'R', 'G', 'B'):
            path = QPainterPath(QPointF(r.left(), r.bottom()))
            for i, v in enumerate(self.ch[k]):
                path.lineTo(r.left() + i / 255 * r.width(), r.bottom() - min(1.0, v / peak) * r.height())
            path.lineTo(r.right(), r.bottom())
            p.fillPath(path, colors[k])
        p.setPen(QPen(QColor('black')))
        y = r.bottom() + 16
        for k in ('R', 'G', 'B', 'L'):
            m, s = self.stats[k]
            p.drawText(QPointF(r.left() + 'RGBL'.index(k) * 130, y), f'{k}: průměr {m:.0f}, odchylka {s:.0f}')
        p.drawText(QPointF(r.left(), y + 18), f'Přepal (jas ≥ 250): {self.clip_hi:.2f} %   Podexpozice (jas ≤ 5): '
                                              f'{self.clip_lo:.2f} %')
        p.end()


class _Hashes(QObject):
    done = Signal(object)


class InfoDialog(QDialog):
    def __init__(self, parent, entry, result=None, current=None):
        super().__init__(parent)
        self.setWindowTitle(f'Informace – {entry.name}')
        self.resize(720, 640)
        self.entry = entry
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        self.panel = InfoPanel()
        self.panel.collapsed_sections = {'Všechny značky EXIF'}
        pil_src = result.doc._pil if result is not None and result.doc is not None and result.doc.kind == 'image' else None
        shown = current if current is not None else (result.pil if result is not None else None)
        if result is None:
            try:
                doc = imageio.open_doc(entry)
                pil_src = doc._pil if doc.kind == 'image' else None
                shown = imageio.render(doc, 0)
                self.sections = meta.gather(entry, doc, pil_src, shown)
            except imageio.LoadError as e:
                self.sections = meta.gather(entry) + [('Chyba', [('Načtení', str(e))])]
        else:
            self.sections = meta.gather(entry, result.doc, pil_src, shown)
        self.panel.show_sections(self.sections)
        tabs.addTab(self.panel, 'Vlastnosti')
        if shown is not None:
            tabs.addTab(Histogram(shown), 'Histogram')
        lay.addWidget(tabs)
        row = QHBoxLayout()
        b_copy = QPushButton('Kopírovat vše')
        b_copy.clicked.connect(lambda: QApplication.clipboard().setText(meta.as_text(self.panel.sections)))
        row.addWidget(b_copy)
        b_hash = QPushButton('Spočítat MD5 / SHA-256')
        b_hash.clicked.connect(self._hashes)
        row.addWidget(b_hash)
        gps = next((rows for name, rows in self.sections if name == 'GPS'), None)
        if gps:
            url = dict(gps).get('Mapy.cz')
            b_map = QPushButton('Ukázat na mapě')
            b_map.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
            row.addWidget(b_map)
        row.addStretch()
        lay.addLayout(row)
        self.hash_label = QLabel()
        self.hash_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.hash_label)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._h = _Hashes()
        self._h.done.connect(self._hash_done)

    def _hashes(self):
        self.hash_label.setText('Počítám…')
        e = self.entry
        threading.Thread(target=lambda: self._h.done.emit(meta.file_hashes(e)), daemon=True).start()

    def _hash_done(self, rows):
        self.panel.sections = self.sections + [('Kontrolní součty', rows)]
        self.panel.show_sections(self.panel.sections)
        self.hash_label.setText('Součty jsou na konci seznamu vlastností.')
