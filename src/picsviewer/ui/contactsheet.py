"""Kontaktní arch: mřížka miniatur na stránky pro tisk, PDF nebo obrázky (jako v Bridge a IrfanView).

Rozvržení je čistá funkce (grid), kreslení jedné strany (paint_page) slouží tisku, PDF, obrázkům i živému
náhledu v dialogu. Miniatury se načítají až pro kreslenou stranu a pamatují se (náhled je nenačítá znovu).
"""
import datetime
import os

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QPageLayout, QPageSize, QPainter, QPen
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from ..core import imageio, meta, safeio, xmpmeta
from ..core.vekgeo import MM_INCH
from .thumbloader import pil_to_qimage
from .winsize import fit

PAPERS = {'A4': QPageSize.PageSizeId.A4, 'A3': QPageSize.PageSizeId.A3, 'A5': QPageSize.PageSizeId.A5,
          'Letter': QPageSize.PageSizeId.Letter}
CAPTION_LINES = {'none': 0, 'name': 1, 'name_date': 2, 'full': 3}
MAX_PX = 640          # miniatura pro tisk: 640 px na buňku 38 mm ≈ 430 DPI, víc oko na archu nepozná
KEYS = ('cols', 'rows', 'gap_mm', 'caption', 'stars', 'header', 'fill', 'paper', 'orient', 'img_dpi')


def mm(v, dpi):
    return v / MM_INCH * dpi


def grid(rect, cols, rows, gap, header_h, cap_h):
    """Buňky jedné strany po řádcích: [(plocha obrázku, plocha popisku)] jako QRectF."""
    top = rect.top() + header_h
    cw = (rect.width() - gap * (cols - 1)) / cols
    ch = (rect.height() - header_h - gap * (rows - 1)) / rows
    img_h = max(1.0, ch - cap_h)
    return [(QRectF(rect.left() + c * (cw + gap), top + r * (ch + gap), cw, img_h),
             QRectF(rect.left() + c * (cw + gap), top + r * (ch + gap) + img_h, cw, cap_h))
            for r in range(rows) for c in range(cols)]


def page_count(n, o):
    return max(1, -(-n // (o['cols'] * o['rows'])))


def orientation(o):
    want = o['orient']
    if want == 'auto':
        want = 'landscape' if o['cols'] > o['rows'] else 'portrait'
    return QPageLayout.Orientation.Landscape if want == 'landscape' else QPageLayout.Orientation.Portrait


def page_size_mm(o):
    s = QPageSize(PAPERS.get(o['paper'], QPageSize.PageSizeId.A4)).size(QPageSize.Unit.Millimeter)
    w, h = s.width(), s.height()
    return (h, w) if orientation(o) == QPageLayout.Orientation.Landscape else (w, h)


class SheetSource:
    """Soubory archu, jejich miniatury (podle velikosti) a údaje do popisků."""

    def __init__(self, entries, title, tags=None):
        self.entries, self.title = list(entries), title
        self.tags = tags or (lambda e: xmpmeta.to_meta(xmpmeta.read(e.real)) if not e.inner else (0, '', ()))
        self._cache = {}
        self.date = datetime.date.today().strftime('%d.%m.%Y')

    def thumb(self, e, px):
        key = (e.vpath, px)
        hit = self._cache.get(key)
        if hit is None:
            try:
                im, m = imageio.thumbnail(e, px, shell=False)
            except Exception:   # noqa: BLE001 – vadný soubor = prázdná buňka se jménem
                im, m = None, {}
            hit = (pil_to_qimage(im) if im is not None else None, m or {})
            if len(self._cache) > 500:
                self._cache.clear()
            self._cache[key] = hit
        return hit

    def lines(self, e, m, mode):
        t = m.get('taken') or ''
        date = f'{t[8:10]}.{t[5:7]}.{t[0:4]} {t[11:16]}' if len(t) >= 16 else meta.fmt_time(e.mtime)[:16]
        if mode == 'name':
            return [e.name]
        if mode == 'name_date':
            return [e.name, date]
        if mode == 'full':
            dims = f"{m['w']} × {m['h']}   " if m.get('w') else ''
            return [e.name, dims + meta.short_size(e.size), date]
        return []


def paint_page(p, rect, dpi, src, page, o, pages):
    """Nakreslí stranu `page` (od 0) do obdélníku rect zařízení s rozlišením dpi."""
    n = o['cols'] * o['rows']
    items = src.entries[page * n:(page + 1) * n]
    f = QFont(p.font())
    f.setPointSizeF(6.5 if o['cols'] > 6 else 7.5)
    fm = QFontMetricsF(f, p.device())
    nlines = CAPTION_LINES.get(o['caption'], 1)
    cap_h = fm.height() * nlines + (fm.height() * 0.35 if nlines else 0)
    header_h = 0.0
    if o['header']:
        hf = QFont(f)
        hf.setPointSizeF(10)
        hf.setBold(True)
        header_h = QFontMetricsF(hf, p.device()).height() * 1.9
        band = QRectF(rect.left(), rect.top(), rect.width(), header_h * 0.7)
        p.setPen(QColor('#000000'))
        p.setFont(hf)
        p.drawText(band, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, src.title)
        p.setFont(f)
        p.drawText(band, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   f'{len(src.entries)} souborů   {src.date}   strana {page + 1}/{pages}')
        p.setPen(QPen(QColor('#9a9a9a'), max(1.0, dpi / 200)))
        p.drawLine(int(rect.left()), int(rect.top() + header_h * 0.78), int(rect.right()), int(rect.top() + header_h * 0.78))
    p.setFont(f)
    cells = grid(rect, o['cols'], o['rows'], mm(o['gap_mm'], dpi), header_h, cap_h)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for e, (ir, cr) in zip(items, cells):
        px = int(max(16, min(MAX_PX, max(ir.width(), ir.height()))))
        q, m = src.thumb(e, px)
        _draw_cell(p, e, q, ir, o, dpi)
        if nlines:
            _draw_caption(p, src, e, m, cr, fm, o)


def _draw_cell(p, e, q, ir, o, dpi):
    if q is None or q.isNull():
        p.fillRect(ir, QColor('#eeeeee'))
        p.setPen(QColor('#777777'))
        p.drawText(ir, Qt.AlignmentFlag.AlignCenter, e.ext.lstrip('.').upper() or '?')
        return
    k = (max if o['fill'] else min)(ir.width() / q.width(), ir.height() / q.height())
    w, h = q.width() * k, q.height() * k
    y = ir.center().y() - h / 2 if o['fill'] else ir.bottom() - h        # popisek hned pod obrázkem
    target = QRectF(ir.center().x() - w / 2, y, w, h)
    p.save()
    p.setClipRect(ir)
    p.drawImage(target, q)
    p.restore()
    p.setPen(QPen(QColor('#b0b0b0'), max(0.5, dpi / 300)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(target.intersected(ir))


def _draw_caption(p, src, e, m, cr, fm, o):
    lines = src.lines(e, m, o['caption'])
    stars = ''
    if o['stars'] and lines:
        r = src.tags(e)[0]
        stars = '★' * r if r else ''
    y = cr.top() + fm.height() * 0.2
    for i, text in enumerate(lines):
        row = QRectF(cr.left(), y, cr.width(), fm.height())
        sw = fm.horizontalAdvance(stars + ' ') if i == 0 and stars else 0
        p.setPen(QColor('#000000') if i == 0 else QColor('#555555'))
        p.drawText(row.adjusted(0, 0, -sw, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(text, Qt.TextElideMode.ElideMiddle, row.width() - sw))
        if sw:
            p.setPen(QColor('#c48a00'))
            p.drawText(row, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, stars)
        y += fm.height()


# ---------- výstupy ----------
def make_printer(o, pdf_path=None):
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    if pdf_path:
        pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        pr.setOutputFileName(os.path.realpath(pdf_path))
    m = o.get('margin_mm', 10)
    pr.setPageLayout(QPageLayout(QPageSize(PAPERS.get(o['paper'], QPageSize.PageSizeId.A4)), orientation(o),
                                 QMarginsF(m, m, m, m), QPageLayout.Unit.Millimeter))
    return pr


def render_printer(printer, src, o):
    p = QPainter()
    if not p.begin(printer):
        return False
    pages = page_count(len(src.entries), o)
    r = printer.pageLayout().paintRectPixels(printer.resolution())
    rect = QRectF(0, 0, r.width(), r.height())
    for i in range(pages):
        if i:
            printer.newPage()
        paint_page(p, rect, printer.resolution(), src, i, o, pages)
    p.end()
    return True


def page_image(src, o, page, dpi):
    """Jedna strana jako bílý QImage s nastaveným DPI (pro uložení a náhled v dialogu)."""
    wmm, hmm = page_size_mm(o)
    img = QImage(int(mm(wmm, dpi)), int(mm(hmm, dpi)), QImage.Format.Format_RGB32)
    img.setDotsPerMeterX(int(dpi / 0.0254))
    img.setDotsPerMeterY(int(dpi / 0.0254))
    img.fill(QColor('white'))
    p = QPainter(img)
    m = mm(o.get('margin_mm', 10), dpi)
    paint_page(p, QRectF(m, m, img.width() - 2 * m, img.height() - 2 * m), dpi, src, page, o,
               page_count(len(src.entries), o))
    p.end()
    return img


def save_images(base, src, o, rec=None):
    """Strany do base_01.jpg, base_02.jpg… (nebo .png podle přípony). Vrátí cesty."""
    stem, ext = os.path.splitext(base)
    ext = ext.lower() if ext.lower() in ('.jpg', '.jpeg', '.png') else '.jpg'
    pages = page_count(len(src.entries), o)
    out = []
    for i in range(pages):
        path = f'{stem}_{i + 1:02d}{ext}' if pages > 1 else stem + ext
        if rec is not None:
            rec.will_write(path)
        with safeio.writing(path) as tmp:
            if not page_image(src, o, i, o['img_dpi']).save(tmp, 'PNG' if ext == '.png' else 'JPG', 92):
                raise OSError(f'{os.path.basename(path)}: stranu nejde zapsat (plný disk nebo složka jen pro čtení?)')
        out.append(path)
    return out


def save_pdf(path, src, o, rec=None):
    if rec is not None:
        rec.will_write(path)
    return render_printer(make_printer(o, path), src, o)


# ---------- dialog ----------
class ContactSheetDialog(QDialog):
    def __init__(self, parent, settings, entries, title, rec=None, tags=None, folder=''):
        super().__init__(parent)
        self.setWindowTitle('Kontaktní arch')
        self.s, self.rec, self.folder = settings, rec, folder
        self.src = SheetSource(entries, title, tags)
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        form = QFormLayout()
        self.w = {}
        self.title = QLineEdit(title)
        form.addRow('Nadpis', self.title)
        for k, label, lo, hi in (('cols', 'Sloupců', 1, 20), ('rows', 'Řádků', 1, 30), ('gap_mm', 'Mezera (mm)', 0, 30)):
            sb = QSpinBox(minimum=lo, maximum=hi, value=settings.get('sheet.' + k))
            form.addRow(label, sb)
            self.w[k] = sb
        from ..settings import SCHEMA
        for k, label in (('caption', 'Popisek'), ('paper', 'Papír'), ('orient', 'Orientace')):
            cb = QComboBox()
            for val, text in SCHEMA['sheet.' + k].choices:
                cb.addItem(text, val)
            cb.setCurrentIndex(max(0, cb.findData(settings.get('sheet.' + k))))
            form.addRow(label, cb)
            self.w[k] = cb
        for k, label in (('stars', 'Hvězdičky hodnocení u jména'), ('header', 'Záhlaví: nadpis, datum, strana'),
                         ('fill', 'Vyplnit buňku (oříznout okraje)')):
            ch = QCheckBox(label)
            ch.setChecked(settings.get('sheet.' + k))
            form.addRow(ch)
            self.w[k] = ch
        self.dpi = QSpinBox(minimum=50, maximum=600, value=settings.get('sheet.img_dpi'), suffix=' DPI')
        form.addRow('Obrázky stran', self.dpi)
        left.addLayout(form)
        self.info = QLabel()
        left.addWidget(self.info)
        for text, fn in (('Tisk…', self._print), ('Náhled tisku…', self._preview), ('Uložit jako PDF…', self._pdf),
                         ('Uložit jako obrázky…', self._images), ('Zavřít', self.reject)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            left.addWidget(b)
        left.addStretch(1)
        lay.addLayout(left)
        self.preview = QLabel()
        self.preview.setMinimumSize(360, 480)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet('background:#808080;')
        lay.addWidget(self.preview, 1)
        self._timer = QTimer(self, singleShot=True, interval=150, timeout=self._update_preview)
        for wdg in self.w.values():
            sig = getattr(wdg, 'valueChanged', None) or getattr(wdg, 'currentIndexChanged', None) or wdg.toggled
            sig.connect(lambda *_: self._timer.start())
        self.title.textChanged.connect(lambda *_: self._timer.start())
        self._update_preview()

    def opts(self):
        o = {k: (w.value() if isinstance(w, QSpinBox) else w.currentData() if isinstance(w, QComboBox)
                 else w.isChecked()) for k, w in self.w.items()}
        o['img_dpi'] = self.dpi.value()
        o['margin_mm'] = self.s.get('print.margin_mm')
        self.src.title = self.title.text()
        return o

    def _remember(self, o):
        for k in KEYS:
            self.s.set('sheet.' + k, o[k])

    def _update_preview(self):
        o = self.opts()
        pages = page_count(len(self.src.entries), o)
        self.info.setText(f'{len(self.src.entries)} souborů → {pages} '
                          + ('strana' if pages == 1 else 'strany' if pages < 5 else 'stran')
                          + f', {o["cols"] * o["rows"]} na stranu')
        from PySide6.QtGui import QPixmap
        dpi = max(30, min(80, 470 / (page_size_mm(o)[1] / MM_INCH)))
        img = page_image(self.src, o, 0, dpi)
        self.preview.setPixmap(QPixmap.fromImage(img))

    def _busy(self, fn):
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            return fn()
        finally:
            QGuiApplication.restoreOverrideCursor()

    def _print(self):
        o = self.opts()
        self._remember(o)
        pr = make_printer(o)
        if QPrintDialog(pr, self).exec() == QDialog.DialogCode.Accepted:
            self._busy(lambda: render_printer(pr, self.src, o))

    def _preview(self):
        o = self.opts()
        self._remember(o)
        pr = make_printer(o)
        pv = QPrintPreviewDialog(pr, self)
        pv.setWindowTitle('Náhled kontaktního archu')
        fit(pv, 900, 760)
        pv.paintRequested.connect(lambda printer: self._busy(lambda: render_printer(printer, self.src, o)))
        pv.exec()

    def _ask(self, ext, filt):
        name = ''.join(ch if ch.isalnum() or ch in ' ._-' else '_' for ch in (self.src.title or 'arch')).strip() or 'arch'
        path, _ = QFileDialog.getSaveFileName(self, 'Uložit kontaktní arch',
                                              os.path.join(self.folder, f'{name}_arch{ext}'), filt)
        return path

    def _pdf(self):
        path = self._ask('.pdf', 'PDF (*.pdf)')
        if not path:
            return
        o = self.opts()
        self._remember(o)
        try:
            with self._record('Kontaktní arch (PDF)') as rec:
                ok = self._busy(lambda: save_pdf(path, self.src, o, rec))
        except OSError as ex:
            ok = False
            QMessageBox.warning(self, 'Kontaktní arch', str(ex))
        if ok:
            self.parent().status_msg(f'Kontaktní arch uložen: {path}') if hasattr(self.parent(), 'status_msg') else None
            self.accept()

    def _images(self):
        path = self._ask('.jpg', 'JPEG (*.jpg);;PNG (*.png)')
        if not path:
            return
        o = self.opts()
        self._remember(o)
        try:
            with self._record('Kontaktní arch (obrázky)') as rec:
                out = self._busy(lambda: save_images(path, self.src, o, rec))
        except OSError as ex:
            QMessageBox.warning(self, 'Kontaktní arch', str(ex))
            return
        if hasattr(self.parent(), 'status_msg'):
            self.parent().status_msg(f'Kontaktní arch: {len(out)} obrázků stran uloženo')
        self.accept()

    def _record(self, label):
        if self.rec is not None:
            return self.rec(label)
        from .act_undo import NullRecorder
        return NullRecorder()


def sheet_size_hint(o):
    """Velikost buňky v mm (pro nápovědu a testy)."""
    wmm, hmm = page_size_mm(o)
    m = o.get('margin_mm', 10)
    return QSizeF((wmm - 2 * m - o['gap_mm'] * (o['cols'] - 1)) / o['cols'],
                  (hmm - 2 * m - o['gap_mm'] * (o['rows'] - 1)) / o['rows'])
