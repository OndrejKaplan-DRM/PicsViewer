"""Tisk s náhledem: přizpůsobit stránce, skutečná velikost podle DPI nebo měřítko; jméno souboru pod obrázkem.

Orientace stránky se volí podle obrázku. Více vybraných souborů = jeden obrázek na stránku.
"""
import os

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QPageLayout, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QSpinBox,
                               QVBoxLayout)

from ..core import imageio
from .thumbloader import pil_to_qimage
from .winsize import fit


class PrintOptions(QDialog):
    def __init__(self, parent, settings, count):
        super().__init__(parent)
        self.setWindowTitle('Tisk')
        self.s = settings
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f'Obrázků k tisku: {count}'))
        form = QFormLayout()
        self.mode = QComboBox()
        for k, t in (('fit', 'Přizpůsobit stránce'), ('actual', 'Skutečná velikost (podle DPI)'), ('scale', 'Měřítko %')):
            self.mode.addItem(t, k)
        self.mode.setCurrentIndex(max(0, self.mode.findData(settings.get('print.mode'))))
        self.scale = QSpinBox(minimum=5, maximum=1000, value=settings.get('print.scale'), suffix=' %')
        self.margin = QSpinBox(minimum=0, maximum=50, value=settings.get('print.margin_mm'), suffix=' mm')
        self.center = QCheckBox('Vycentrovat')
        self.center.setChecked(settings.get('print.center'))
        self.caption = QCheckBox('Jméno souboru pod obrázek')
        self.caption.setChecked(settings.get('print.caption'))
        self.auto_orient = QCheckBox('Orientace stránky podle obrázku')
        self.auto_orient.setChecked(True)
        form.addRow('Velikost:', self.mode)
        form.addRow('Měřítko:', self.scale)
        form.addRow('Okraje:', self.margin)
        for w in (self.center, self.caption, self.auto_orient):
            form.addRow('', w)
        lay.addLayout(form)
        bb = QDialogButtonBox()
        self.b_preview = bb.addButton('Náhled…', QDialogButtonBox.ButtonRole.ActionRole)
        bb.addButton('Tisk…', QDialogButtonBox.ButtonRole.AcceptRole)
        bb.addButton(QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.b_preview.clicked.connect(lambda: self.done(2))
        lay.addWidget(bb)

    def opts(self):
        o = {'mode': self.mode.currentData(), 'scale': self.scale.value(), 'margin': self.margin.value(),
             'center': self.center.isChecked(), 'caption': self.caption.isChecked(),
             'auto_orient': self.auto_orient.isChecked()}
        self.s.set('print.mode', o['mode'])
        self.s.set('print.scale', o['scale'])
        self.s.set('print.margin_mm', o['margin'])
        self.s.set('print.center', o['center'])
        self.s.set('print.caption', o['caption'])
        return o


def render_pages(printer, items, o):
    """items: [(titulek, PIL)] – vykreslí každou položku na vlastní stránku."""
    p = QPainter()
    if not p.begin(printer):
        return False
    for i, (title, im) in enumerate(items):
        if i:
            printer.newPage()
        draw_page(p, printer, title, im, o)
    p.end()
    return True


def draw_page(p, printer, title, im, o):
    page = printer.pageLayout().paintRectPixels(printer.resolution())
    area = QRectF(0, 0, page.width(), page.height())
    dpi_p = printer.resolution()
    cap_h = 0
    if o['caption']:
        cap_h = p.fontMetrics().height() * 1.6
        area.setHeight(area.height() - cap_h)
    img = pil_to_qimage(imageio.to_display(im, True))
    iw, ih = img.width(), img.height()
    if o['mode'] == 'fit':
        k = min(area.width() / iw, area.height() / ih)
    else:
        dpi = im.info.get('dpi', (96, 96))
        dpi = float(dpi[0] if isinstance(dpi, tuple) else dpi) or 96
        k = dpi_p / dpi * (o['scale'] / 100 if o['mode'] == 'scale' else 1)
    w, h = iw * k, ih * k
    x = (area.width() - w) / 2 if o['center'] else 0
    y = (area.height() - h) / 2 if o['center'] else 0
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF(x, y, w, h), img)
    if o['caption']:
        p.drawText(QRectF(0, area.height(), area.width(), cap_h), Qt.AlignmentFlag.AlignCenter, title)


def _setup(printer, items, o):
    m = o['margin']
    lay = printer.pageLayout()
    lay.setUnits(QPageLayout.Unit.Millimeter)
    lay.setMargins(QMarginsF(m, m, m, m))
    if o['auto_orient'] and items:
        im = items[0][1]
        lay.setOrientation(QPageLayout.Orientation.Landscape if im.width > im.height else QPageLayout.Orientation.Portrait)
    printer.setPageLayout(lay)


def print_items(parent, items, settings):
    dlg = PrintOptions(parent, settings, len(items))
    res = dlg.exec()
    if not res:
        return False
    o = dlg.opts()
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    _setup(printer, items, o)
    if res == 2:
        pv = QPrintPreviewDialog(printer, parent)
        pv.setWindowTitle('Náhled tisku')
        fit(pv, 900, 760)
        pv.paintRequested.connect(lambda pr: render_pages(pr, items, o))
        pv.exec()
        return True
    pd = QPrintDialog(printer, parent)
    if pd.exec() == QDialog.DialogCode.Accepted:
        return render_pages(printer, items, o)
    return False


def print_image(parent, im, title, settings):
    return print_items(parent, [(title, im)], settings)


def print_entries(parent, entries, settings, limit=200):
    items = []
    for e in entries[:limit]:
        try:
            doc = imageio.open_doc(e)
            items.append((e.name, imageio.render(doc, 0)))
            doc.close()
        except imageio.LoadError:
            continue
    if items:
        return print_items(parent, items, settings)
    return False


def print_to_pdf(path, items, o):
    """Pro testy a „Tisk do PDF“: vykreslí položky do PDF souboru přes QPrinter."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(os.path.realpath(path))
    _setup(printer, items, o)
    return render_pages(printer, items, o)
