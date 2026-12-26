"""Okno Informace o souboru (I, Alt+Enter): vlastnosti, EXIF, GPS, histogram, formát, kontrolní součty."""
import threading

from PIL import Image
from PySide6.QtCore import QObject, QPointF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QTabWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from ..core import aidetect, imageio, meta
from .panels import InfoPanel
from .sidepanels import sections
from .winsize import fit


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


def ai_html(rep):
    """Report detekce AI jako HTML pro kartu Původ / AI."""
    import html
    color = {4: '#7b1fa2', 3: '#8e44ad', 2: '#1a5fb4', 1: '#b8860b'}.get(rep.level, '#2e7d32' if rep.camera else '#555')
    stars = aidetect.STARS.get(rep.stars, '')
    out = [f'<h2 style="color:{color};margin:4px 0">{html.escape(rep.verdict)}</h2>']
    if stars:
        out.append(f'<p>Spolehlivost: <b>{stars}</b></p>')
    if rep.generator:
        out.append(f'<p>Generátor / nástroj: <b>{html.escape(rep.generator)}</b></p>')
    if rep.camera:
        out.append(f'<p>Fotoaparát podle EXIF: {html.escape(rep.camera)}</p>')
    if rep.findings:
        out.append('<h3>Co jsem v souboru našla</h3><table cellspacing="0" cellpadding="3">')
        for f in rep.findings:
            out.append(f'<tr><td style="color:#d49b00">{aidetect.STARS.get(f.stars, "")}</td>'
                       f'<td><i>{html.escape(f.where)}</i></td><td>{html.escape(f.text)}</td></tr>')
        out.append('</table>')
    if rep.prompt:
        out.append(f'<h3>Zadání (prompt)</h3><p style="background:#f4f0f8;padding:6px">{html.escape(rep.prompt[:2000])}</p>')
    out.append(f'<h3>Meze</h3><p style="color:#555">{html.escape(aidetect.DISCLAIMER)}</p>')
    return ''.join(out)


class InfoDialog(QDialog):
    def __init__(self, parent, entry, result=None, current=None, tab=''):
        super().__init__(parent)
        self.setWindowTitle(f'Informace – {entry.name}')
        fit(self, 720, 640)
        self.entry = entry
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        self.panel = InfoPanel()
        self.panel.collapsed_sections = {'Všechny značky EXIF'}
        shown = current if current is not None else (result.pil if result is not None else None)
        if result is None:
            try:
                doc = imageio.open_doc(entry)
                shown = imageio.render(doc, 0)
                self.sections = meta.gather(entry, doc, doc._pil if doc.kind == 'image' else None, shown)
                doc.detach()
            except imageio.LoadError as e:
                self.sections = meta.gather(entry) + [('Chyba', [('Načtení', str(e))])]
        else:
            self.sections = sections(entry, result, shown)
        self.panel.show_sections(self.sections)
        tabs.addTab(self.panel, 'Vlastnosti')
        if shown is not None:
            tabs.addTab(Histogram(shown), 'Histogram')
        if entry.fmt is not None and entry.fmt.cat == 'image':
            tabs.addTab(self._ai_tab(entry), 'Původ / AI')
            if tab == 'ai':
                tabs.setCurrentIndex(tabs.count() - 1)
        lay.addWidget(tabs)
        row = QHBoxLayout()
        b_copy = QPushButton('Kopírovat vše')
        b_copy.clicked.connect(lambda: QApplication.clipboard().setText(meta.as_text(self.panel.sections)))
        row.addWidget(b_copy)
        b_hash = QPushButton('Spočítat MD5 / SHA-256')
        b_hash.clicked.connect(self._hashes)
        row.addWidget(b_hash)
        if entry.kind == 'file' and not entry.inner and entry.fmt is not None and entry.fmt.cat in ('image', 'raw'):
            b_say = QPushButton('Popis a datum…')
            b_say.setToolTip('Napsat do fotky, kdo na ní je, kde a kdy vznikla  (Shift+F2)')
            b_say.clicked.connect(self._describe)
            row.addWidget(b_say)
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

    def _describe(self):
        """Okno Popis a datum místo téhle karty: ta by po zápisu ukazovala staré údaje."""
        self.accept()
        QTimer.singleShot(0, lambda: self.parent().do('describe'))

    def _ai_tab(self, entry):
        w = QWidget()
        v = QVBoxLayout(w)
        tb = QTextBrowser()
        tb.setOpenExternalLinks(True)
        try:
            tb.setHtml(ai_html(aidetect.analyze_entry(entry)))
        except Exception as e:   # noqa: BLE001
            tb.setPlainText(f'Rozbor se nezdařil: {e}')
        v.addWidget(tb)
        b = QPushButton('Ověřit podpis C2PA na contentcredentials.org (soubor tam nahrajete sami)')
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(aidetect.VERIFY_URL)))
        v.addWidget(b)
        return w

    def _hashes(self):
        self.hash_label.setText('Počítám…')
        e = self.entry
        threading.Thread(target=lambda: self._h.done.emit(meta.file_hashes(e)), daemon=True).start()

    def _hash_done(self, rows):
        self.panel.sections = self.sections + [('Kontrolní součty', rows)]
        self.panel.show_sections(self.panel.sections)
        self.hash_label.setText('Součty jsou na konci seznamu vlastností.')
