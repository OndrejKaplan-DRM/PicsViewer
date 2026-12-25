"""Okno Digitalizace starých fotek: sken s nalezenými fotkami (červené rámečky s čísly), před / po, uložení.

Originál skenu se nikdy nemění. Výsledky jdou vedle skenu (Sken_foto01.png …) nebo do _PicsViewer\\_output.
"""
import os

from PIL import ImageDraw, ImageFont
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout)

from ..core import activity, imageio, oldphoto
from .winsize import fit

FORMATY = [('png', 'PNG (bezztrátově)'), ('jpeg', 'JPEG 95 % bez podvzorkování'), ('tiff', 'TIFF (LZW)')]


class Picture(QLabel):
    """Obrázek, který vyplní místo, jaké na něj v okně zrovna je (ostře i při zvětšení Windows 125 a 150 %)."""

    def __init__(self, w, h):
        super().__init__()
        self.im = None
        self.setMinimumSize(w, h)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def show_image(self, pil):
        self.im = pil.convert('RGB')
        self._draw()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._draw()

    def _draw(self):
        if self.im is None:
            return
        dpr, im = self.devicePixelRatioF(), self.im.copy()
        im.thumbnail((max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr))))
        q = QImage(im.tobytes(), im.width, im.height, im.width * 3, QImage.Format.Format_RGB888).copy()
        q.setDevicePixelRatio(dpr)
        self.setPixmap(QPixmap.fromImage(q))


class OldPhotoDialog(QDialog):
    def __init__(self, win, entries):
        super().__init__(win)
        self.win, self.entries, self.i = win, entries, 0
        self.setWindowTitle('Digitalizace starých fotek')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        fit(self, 1180, 760)
        g = QGridLayout(self)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        g.setRowStretch(1, 1)
        g.setRowStretch(2, 1)
        self.scan = Picture(360, 300)
        g.addWidget(self.scan, 0, 0, 4, 1)
        g.addWidget(QLabel('Nalezené fotky (zaškrtnuté se uloží):'), 0, 1)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._show_one)
        g.addWidget(self.list, 1, 1)
        ba = QHBoxLayout()
        self.before, self.after = Picture(180, 130), Picture(180, 130)
        for lab, t in ((self.before, 'PŘED'), (self.after, 'PO')):
            box = QVBoxLayout()
            box.addWidget(QLabel(t))
            box.addWidget(lab, 1)
            ba.addLayout(box, 1)
        g.addLayout(ba, 2, 1)
        how = QGridLayout()
        self.sila = QComboBox()
        for k, cz in oldphoto.SILY_CZ.items():
            self.sila.addItem('Úprava: ' + cz, k)
        self.sila.setCurrentIndex(1)
        self.sila.currentIndexChanged.connect(lambda _: self._show_one(self.list.currentRow()))
        self.fmt = QComboBox()
        for k, cz in FORMATY:
            self.fmt.addItem(cz, k)
        self.out = QCheckBox('Ukládat do podsložky _PicsViewer\\_output')
        how.addWidget(self.sila, 0, 0)
        how.addWidget(self.fmt, 0, 1)
        how.addWidget(self.out, 1, 0, 1, 2)
        g.addLayout(how, 3, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.prev, self.next = QPushButton('◀ Předchozí sken'), QPushButton('Další sken ▶')
        self.prev.clicked.connect(lambda: self._go(-1))
        self.next.clicked.connect(lambda: self._go(1))
        self.save_btn = QPushButton('Uložit zaškrtnuté')
        self.save_btn.clicked.connect(self.save)
        close = QPushButton('Zavřít')
        close.clicked.connect(self.accept)
        for w in (self.prev, self.next, self.save_btn, close):
            row.addWidget(w)
        g.addLayout(row, 4, 0, 1, 2)
        self.saved = []
        self._load()

    def _go(self, d):
        self.i = max(0, min(len(self.entries) - 1, self.i + d))
        self._load()

    def _load(self):
        e = self.entries[self.i]
        self.prev.setEnabled(self.i > 0)
        self.next.setEnabled(self.i < len(self.entries) - 1)
        try:
            doc = imageio.open_doc(e)
            self.pil = imageio.render(doc, 0)
            self.src = doc._pil if doc.kind == 'image' else None
        except imageio.LoadError as ex:
            QMessageBox.warning(self, 'Digitalizace', f'{e.name}: {ex}')
            from PIL import Image
            self.pil, self.src = Image.new('RGB', (100, 100), 'white'), None
        self.boxes = oldphoto.find(self.pil)
        self.crops = [oldphoto.extract(self.pil, b) for b in self.boxes]
        self.list.clear()
        for k, (b, c) in enumerate(zip(self.boxes, self.crops), 1):
            it = QListWidgetItem(f'{k}.  {c.width} × {c.height} px, natočeno {b.angle:+.1f}°')
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.list.addItem(it)
        self._draw_scan()
        self.list.setCurrentRow(0)
        self.setWindowTitle(f'Digitalizace starých fotek – {e.name} ({self.i + 1}/{len(self.entries)}), nalezeno {len(self.boxes)}')

    def _draw_scan(self, sel=-1):
        im = self.pil.convert('RGB').copy()
        im.thumbnail((1400, 1400))
        k = im.width / self.pil.width
        d = ImageDraw.Draw(im)
        f = ImageFont.load_default(size=28) if hasattr(ImageFont, 'load_default') else None
        for n, b in enumerate(self.boxes):
            pts = [(x * k, y * k) for x, y in b.corners()]
            d.line(pts + [pts[0]], fill=(220, 30, 30) if n != sel else (255, 200, 0), width=4 if n == sel else 3)
            d.text((b.cx * k - 8, b.cy * k - 14), str(n + 1), fill=(220, 30, 30), font=f, stroke_width=3, stroke_fill=(255, 255, 255))
        self.scan.show_image(im)

    def _show_one(self, r):
        if r < 0 or r >= len(self.crops):
            return
        c = self.crops[r]
        prev = c.copy()
        prev.thumbnail((900, 900))
        self.before.show_image(prev)
        self.after.show_image(oldphoto.restore(prev, self.sila.currentData()))
        self._draw_scan(r)

    def save(self):
        e = self.entries[self.i]
        fmt, sila = self.fmt.currentData(), self.sila.currentData()
        folder = os.path.join(os.path.dirname(e.real), '_PicsViewer', '_output') if self.out.isChecked() else None
        if folder:
            os.makedirs(folder, exist_ok=True)
        done = []
        with self.win.rec(f'Digitalizace: {e.name}') as rec:
            rec.quiet = True
            n = 0
            for k, c in enumerate(self.crops):
                if self.list.item(k).checkState() != Qt.CheckState.Checked:
                    continue
                n += 1
                p = oldphoto.out_name(e.real, n, fmt, folder)
                while os.path.exists(p):
                    n += 1
                    p = oldphoto.out_name(e.real, n, fmt, folder)
                rec.will_write(p)
                oldphoto.save(oldphoto.restore(c, sila), p, fmt, self.src)
                done.append(p)
        self.saved += done
        activity.get().log('ulozeno', f'Digitalizace: {len(done)} fotek ze skenu {e.name} (úprava {oldphoto.SILY_CZ[sila]})',
                           e.real, soubory=[os.path.basename(p) for p in done])
        self.win.status_msg(f'Uloženo {len(done)} fotek – Ctrl+Z vrátí')
        if done:
            QMessageBox.information(self, 'Digitalizace', 'Uloženo:\n' + '\n'.join(os.path.basename(p) for p in done))
