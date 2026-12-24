"""Okno Přečíst text (OCR): názorný průběh čtení, kontrola sporných slov jako Najít/Nahradit, uložení do Wordu a Excelu.

Čte sourozenec OCR-boy; úlohu a její stav drží `ui/ocrjob.py`, kreslení `ui/ocrcanvas.py`, kontrolu slov
`ui/ocrreview.py`. Víc vybraných souborů se čte za sebou a hotové jdou kontrolovat hned, i když se další ještě čtou.
"""
import os
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressBar, QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget)

from ..core import ocrboy
from .ocrcanvas import OcrCanvas, OcrScroll
from .ocrjob import CTENO, OcrJob
from .ocrreview import ReviewPanel

STAV = {'ceka': 'čeká', 'cte': 'čte se…', 'hotovo': 'přečteno', 'chyba': 'nepovedlo se', 'zruseno': 'zrušeno'}
LOGCOL = {'ok': '#1d7a32', 'sporne': '#a86a00', 'znovu': '#c25a00', 'chyba': '#b00000', 'nadpis': '#000080'}
SPIN = '◐◓◑◒'


class LivePanel(QWidget):
    """Co se právě děje: stav, ukazatel, čtený řádek (výřez + co viděl který motor) a záznam kroků."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 0, 0)
        self.title = QLabel('')
        f = self.title.font()
        f.setPointSizeF(f.pointSizeF() + 2.5)
        f.setBold(True)
        self.title.setFont(f)
        self.title.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.crop = QLabel()
        self.crop.setFixedHeight(64)
        self.crop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.crop.setStyleSheet('background: white; border: 1px solid #808080')
        self.read_a, self.read_b = QLabel('1. motor:'), QLabel('2. motor:')
        for w in (self.read_a, self.read_b):
            w.setTextFormat(Qt.TextFormat.PlainText)
        self.pick = QPushButton('Najít OCRboy-cli.exe…')
        self.pick.setVisible(False)
        self.log = QListWidget()
        self.log.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.log.setWordWrap(True)
        for w in (self.title, self.bar, self.pick, QLabel('Právě se čte:'), self.crop, self.read_a, self.read_b,
                  QLabel('Co se děje:')):
            lay.addWidget(w)
        lay.addWidget(self.log, 1)
        self._n = 0
        self._job = None

    def show_job(self, job, line_pm):
        run = job.state == 'cte'
        what = {'ceka': 'Čeká, až na něj přijde řada', 'chyba': job.error or 'Čtení se nepovedlo',
                'zruseno': 'Čtení zrušeno', 'hotovo': 'Přečteno'}.get(job.state)
        spin = SPIN[int(time.monotonic() * 6) % 4] + ' ' if run else ''
        page = f'strana {job.page_no} z {job.page_n}, ' if job.page_n > 1 else ''
        self.title.setText(job.note or what or f'{spin}Čte se text ({page}{job.elapsed():.0f} s)')
        total = len(job.lines)
        self.bar.setMaximum(max(1, total) if total or not run else 0)
        self.bar.setValue(sum(1 for s in job.lstate if s >= CTENO))
        self.bar.setFormat(f'%v z {total} řádků' if total else '')
        if line_pm is not None:
            self.crop.setPixmap(line_pm)
        self.read_a.setText('1. motor:  ' + job.reads[0])
        self.read_b.setText('2. motor:  ' + job.reads[1])
        if self._job is not job or self._n > len(job.log):
            self.log.clear()
            self._n, self._job = 0, job
        for t, text, kind in job.log[self._n:]:
            it = QListWidgetItem(f'{t:5.1f} s   {text}')
            if kind in LOGCOL:
                it.setForeground(QColor(LOGCOL[kind]))
            self.log.addItem(it)
        if self._n != len(job.log):
            self._n = len(job.log)
            self.log.scrollToBottom()


class OcrDialog(QDialog):
    def __init__(self, win, entries, image=None, label=''):
        super().__init__(win)
        self.win = win
        entries = entries if isinstance(entries, (list, tuple)) else [entries]
        self.setWindowTitle('Přečíst text' + (f' – {label or entries[0].name}' if len(entries) == 1 else f' – {len(entries)} souborů'))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1240, 820)
        root = os.path.join(str(win.paths.temp), f'ocr_{time.time_ns()}')
        self.jobs = [OcrJob(self, e, os.path.join(root, str(i)), image, label) for i, e in enumerate(entries)]
        for j in self.jobs:
            j.changed.connect(self._job_changed)
            j.ended.connect(self._job_ended)
        self.root = root
        self.job = self.jobs[0]
        self.cmd = None
        self._img = ''
        self._build()
        self._tick = QTimer(self, interval=120, timeout=self._refresh_live)
        self.show_job(self.job)

    # ---------- stavba ----------
    def _build(self):
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.files = QComboBox()
        self.files.setMinimumWidth(300)
        for j in self.jobs:
            self.files.addItem(j.label)
        self.files.currentIndexChanged.connect(lambda i: self.show_job(self.jobs[i]))
        self.files.setVisible(len(self.jobs) > 1)
        self.profile = QComboBox()
        for v, t in ocrboy.PROFILY:
            self.profile.addItem(t, v)
        self.profile.setCurrentIndex(max(0, self.profile.findData(self.win.s.get('ocr.profile'))))
        self.btn_go = QPushButton('Číst')
        self.btn_go.clicked.connect(lambda: self.start())
        self.btn_stop = QPushButton('Zrušit čtení')
        self.btn_stop.clicked.connect(self.stop)
        self.btn_resume = QPushButton('Otevřít uložené čtení')
        self.btn_resume.clicked.connect(self.resume)
        for w in (self.files, self.profile, self.btn_go, self.btn_stop, self.btn_resume):
            top.addWidget(w)
        top.addStretch(1)
        self.canvas = OcrCanvas()
        self.scroll = OcrScroll(self.canvas)
        for t, tip, fn in (('−', 'Zmenšit (Ctrl + kolečko)', lambda: self.scroll.zoom_by(1 / 1.25)),
                           ('+', 'Zvětšit (Ctrl + kolečko)', lambda: self.scroll.zoom_by(1.25)),
                           ('Na šířku', 'Přizpůsobit šířce okna', self.scroll.fit)):
            b = QPushButton(t)
            b.setToolTip(tip)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c=False, fn=fn: fn())
            if len(t) == 1:
                b.setFixedWidth(30)
            top.addWidget(b)
        lay.addLayout(top)
        self.split = QSplitter()
        self.split.addWidget(self.scroll)
        self.stack = QStackedWidget()
        self.livep = LivePanel()
        self.livep.pick.clicked.connect(self._pick_program)
        self.review = ReviewPanel(self)
        self.canvas.picked.connect(self.review.pick)
        self.stack.addWidget(self.livep)
        self.stack.addWidget(self.review)
        self.split.addWidget(self.stack)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([800, 430])
        lay.addWidget(self.split, 1)
        bottom = QHBoxLayout()
        self.legend = QLabel()
        bottom.addWidget(self.legend)
        self.status = QLabel('')
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        self.btn_copy = QPushButton('Kopírovat text')
        self.btn_copy.setToolTip('Zkopíruje nejpravděpodobnější text včetně oprav, bez označení sporných míst')
        self.btn_copy.clicked.connect(self.review.copy_text)
        self.btn_save = QPushButton('Uložit do Wordu, Excelu a TXT')
        self.btn_save.setToolTip('Ctrl+S: nová složka _PicsViewer\\_output vedle souboru; originál zůstane beze změny')
        self.btn_save.clicked.connect(lambda: self.save())
        self.btn_folder = QPushButton('Ukázat ve složce')
        self.btn_folder.clicked.connect(self._show_folder)
        self.btn_close = QPushButton('Zavřít')
        self.btn_close.clicked.connect(self.close)
        for b in (self.btn_copy, self.btn_save, self.btn_folder, self.btn_close):
            bottom.addWidget(b)
        lay.addLayout(bottom)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)          # Enter patří schválení slova, ne tlačítku
        QShortcut(QKeySequence('Ctrl+S'), self, lambda: self.save())

    # ---------- čtení ----------
    def open_or_start(self):
        """Nové soubory se začnou číst hned. Když už uložené čtení existuje, vybere si uživatel: pokračovat, nebo číst znovu."""
        old = self.job.saved_reading() if len(self.jobs) == 1 and self.job.image is None else ''
        if not old:
            return self.start()
        when = time.strftime('%d.%m.%Y %H:%M', time.localtime(os.path.getmtime(old)))
        self.job.note = 'Tento soubor už je přečtený'
        self._refresh_live()
        self.status.setText(f'Uložené čtení z {when} je ve složce {os.path.basename(old)}. Dá se v něm pokračovat, nebo soubor '
                            'přečíst znovu (uložené čtení zůstane).')
        return False

    def start(self, cmd=None):
        """Čte všechny soubory, které ještě přečtené nejsou; u jednoho souboru čte znovu."""
        if cmd is None:
            cmd, why = ocrboy.find(self.win.s.get('files.ocrboy'))
            if cmd is None:
                self.job.state, self.job.error = 'chyba', why
                self.livep.pick.setVisible(True)
                self.show_job(self.job)
                return False
        self.livep.pick.setVisible(False)
        if self.job.state == 'hotovo' and self.job.fixes and self.job.dirty and QMessageBox.question(
                self, 'Přečíst znovu', 'Opravy v tomto čtení ještě nejsou uložené a novým čtením zmizí. Přečíst znovu?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return False
        self.cmd = cmd
        if self.job.state != 'cte':
            self.job.state = 'ceka'
        for j in self.jobs:
            if j.state in ('chyba', 'zruseno'):
                j.state = 'ceka'
        self._next()
        return True

    def _next(self):
        if any(j.state == 'cte' for j in self.jobs) or self.cmd is None:
            return
        todo = [j for j in self.jobs if j.state == 'ceka']
        if not todo:
            return
        job = self.job if self.job in todo else todo[0]
        self._img = ''
        job.start(self.cmd, self.profile.currentData(), self.win.s.get('ocr.nazorne'))
        self._tick.start()
        self.show_job(self.job)

    def stop(self):
        self.cmd = None                      # nezačínat další soubor
        for j in self.jobs:
            j.cancel()

    def resume(self):
        folder = self.job.saved_reading()
        if folder:
            try:
                self.job.resume(folder)
            except OSError as e:
                self.status.setText(str(e))
                return
            self.show_job(self.job)

    def _pick_program(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Kde je OCR-boy?', '', 'OCR-boy (OCRboy-cli.exe nastroj.json);;Vše (*)')
        if path:
            self.win.s.set('files.ocrboy', path)
            ocrboy.reset()
            self.start()

    # ---------- pohled ----------
    def show_job(self, job):
        self.job = job
        if self.files.currentIndex() != self.jobs.index(job):
            self.files.blockSignals(True)
            self.files.setCurrentIndex(self.jobs.index(job))
            self.files.blockSignals(False)
        done = job.state == 'hotovo'
        self.canvas.job, self.canvas.live = job, not done
        self._img = ''
        self.stack.setCurrentWidget(self.review if done else self.livep)
        self.review.set_job(job if done else None)
        if not done:
            self._refresh_live()
        self._buttons()

    def _buttons(self):
        job, done = self.job, self.job.state == 'hotovo'
        busy = any(j.state == 'cte' for j in self.jobs)
        self.btn_go.setText('Číst znovu' if done else 'Číst')
        self.btn_go.setEnabled(not busy)
        self.profile.setEnabled(not busy)
        self.btn_stop.setVisible(busy)
        self.btn_resume.setVisible(not busy and not done and bool(job.saved_reading()))
        for b in (self.btn_copy, self.btn_save):
            b.setEnabled(done)
        self.btn_folder.setEnabled(bool(job.saved_to))
        live = ('#828282;čeká', '#d71919;čte se', '#f07800;čte znovu', '#28a03c;jisté', '#f0b400;sporné')
        check = ('#28a03c;jisté', '#f0b400;sporné', '#828282;rukopis', '#8c3cc8;schválené')
        self.legend.setText(' &nbsp;'.join(f'<span style="color:{c.split(";")[0]}">■</span> {c.split(";")[1]}'
                                           for c in (check if done else live)))
        for i, j in enumerate(self.jobs):
            left = f', ke kontrole {j.left()}' if j.state == 'hotovo' else ''
            self.files.setItemText(i, f'{i + 1}/{len(self.jobs)}  {j.label}  –  {STAV[j.state]}{left}')

    def _job_changed(self):
        if self.sender() is self.job and self.canvas.live:
            self.canvas.update()

    def _job_ended(self):
        job = self.sender()
        if not any(j.state == 'cte' for j in self.jobs):
            self._tick.stop()
        if job is self.job:
            self.show_job(job)
            if job.state == 'hotovo':
                n = len(self.review.rules())
                tip = f' Linky přečtené jako „|“ ({n}×) vynechá Hromadně ▾.' if n > 2 else ''
                self.status.setText(f'Přečteno za {job.seconds:.0f} s. Projděte žlutá slova (Enter schválí, F3 další) a uložte.' + tip)
        if job.state != 'zruseno':
            self._next()
        self._buttons()

    def _refresh_live(self):
        job = self.job
        if not self.canvas.live:
            self._buttons()
            return
        if job.img_path and job.img_path + str(job.img_k) != self._img:
            q = QImage(job.img_path)
            if not q.isNull():
                self._img = job.img_path + str(job.img_k)
                self.canvas.set_image(q, job.img_k)
                self.scroll.fit()
        pm = None
        if 0 <= job.now < len(job.lines) and self.canvas.img is not None:
            x0, y0, x1, y1 = (int(v * job.img_k) for v in job.lines[job.now])
            c = self.canvas.img.copy(max(0, x0 - 8), max(0, y0 - 4), x1 - x0 + 16, y1 - y0 + 8)
            pm = QPixmap.fromImage(c).scaled(self.livep.crop.width() - 8, 56, Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation)
            self.scroll.follow(job.lines[job.now])
        self.livep.show_job(job, pm)
        self.canvas.update()

    # ---------- uložení a konec ----------
    def save(self, job=None):
        job = job or self.job
        if job.state != 'hotovo':
            return ''
        try:
            d = job.save(self.win)
        except OSError as e:
            QMessageBox.warning(self, 'Uložit přečtený text', f'Uložení se nepovedlo: {e}')
            return ''
        left = job.left()
        self.status.setText(f'Uloženo do {d}' + (f'. Nezkontrolovaných sporných slov zbývá {left}, ve výstupu jsou vyznačená.'
                                                  if left else '. Všechna sporná slova jsou zkontrolovaná.'))
        self._buttons()
        self.win.refresh(quiet=True)
        return d

    def _show_folder(self):
        from ..core import winshell
        if self.job.saved_to:
            stem = os.path.splitext(self.job.entry.name)[0]
            winshell.show_in_explorer(os.path.join(self.job.saved_to, stem + '.docx'))

    def closeEvent(self, ev):
        dirty = [j for j in self.jobs if j.dirty and j.state == 'hotovo']
        busy = any(j.state == 'cte' for j in self.jobs)
        if dirty or busy:
            what = ('Přečtený text ještě není uložený' if len(dirty) == 1 else f'Přečtený text {len(dirty)} souborů není uložený') \
                if dirty else 'Text se právě čte'
            B = QMessageBox.StandardButton
            r = QMessageBox.question(self, 'Přečíst text', what + '. ' + ('Uložit ho?' if dirty else 'Opravdu čtení ukončit?'),
                                     (B.Save | B.Discard | B.Cancel) if dirty else (B.Discard | B.Cancel),
                                     B.Save if dirty else B.Cancel)
            if r == B.Cancel or (r == B.Save and not all(self.save(j) for j in dirty)):
                ev.ignore()
                return
        self._tick.stop()
        if self.win._ocr is self:
            self.win._ocr = None
        for j in self.jobs:
            j.cleanup()
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)
        super().closeEvent(ev)
        self.deleteLater()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close()                     # Esc projde stejnou otázkou jako křížek
            return
        super().keyPressEvent(ev)
