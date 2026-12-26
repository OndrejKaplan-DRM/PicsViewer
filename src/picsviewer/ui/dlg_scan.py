"""Prohledání složky na pozadí: obrázky se stopami AI a duplicity (stejné soubory / podobné obrázky)."""
import os
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QProgressBar, QPushButton, QSlider, QSplitter, QTableWidget,
                               QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from ..core import aidetect, dupes, imageio, meta
from .thumbloader import pil_to_qimage
from .winsize import PathLabel, fit


class Job(QObject):
    """Úloha ve vlákně s průběhem a zrušením; výsledek přijde signálem do hlavního vlákna."""
    progress = Signal(int, int, str)
    finished = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.cancel = False

    def start(self):
        def run():
            try:
                res = self.fn(self._step)
            except Exception as e:   # noqa: BLE001 – chyba se ukáže v dialogu
                res = e
            self.finished.emit(res)
        threading.Thread(target=run, daemon=True).start()

    def _step(self, i, n, name):
        self.progress.emit(i, n, name)
        return not self.cancel


class _ScanBase(QDialog):
    def __init__(self, parent, folder, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        fit(self, 980, 620)
        self.folder = folder
        self.job = None
        self.lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(PathLabel('Složka: ', folder), 1)
        self.recursive = QCheckBox('i podsložky')
        self.recursive.setChecked(True)
        top.addWidget(self.recursive)
        self.top = top
        self.lay.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.status = QLabel()

    def _finish_layout(self, start_text):
        row = QHBoxLayout()
        self.b_start = QPushButton(start_text)
        self.b_start.setDefault(True)
        self.b_start.clicked.connect(self.start)
        self.b_stop = QPushButton('Zastavit')
        self.b_stop.clicked.connect(self.stop)
        self.b_stop.setEnabled(False)
        row.addWidget(self.b_start)
        row.addWidget(self.b_stop)
        self.top.addLayout(row)
        self.status.setWordWrap(True)
        self.bar.hide()                       # místo na něj je dole přes celou šířku, dokud hledání běží
        self.lay.addWidget(self.bar)
        self.lay.addWidget(self.status)

    def _run(self, fn, done):
        self.stop()
        self.job = Job(fn)
        self.job.progress.connect(self._progress)
        self.job.finished.connect(done)
        self.job.finished.connect(self._ended)                   # metoda, ne lambda: po zavření okna se odpojí sama
        self.bar.show()
        self.b_start.setEnabled(False)
        self.b_stop.setEnabled(True)
        self.job.start()

    def _ended(self, _result):
        self.b_start.setEnabled(True)
        self.b_stop.setEnabled(False)
        self.bar.hide()

    def _progress(self, i, n, name):
        self.bar.setMaximum(max(1, n))
        self.bar.setValue(i)
        self.bar.setFormat(f'{i} / {n}  {name}')

    def stop(self):
        if self.job is not None:
            self.job.cancel = True

    def done(self, r):
        self.stop()
        super().done(r)

    def open_file(self, path):
        self.parent().open_path(path)


class AiScanDialog(_ScanBase):
    COLS = ['Soubor', 'Verdikt', 'Spolehlivost', 'Generátor / nástroj', 'Složka']

    def __init__(self, parent, folder):
        super().__init__(parent, folder, 'Obrázky se stopami AI')
        self.only = QCheckBox('jen nálezy')
        self.only.setChecked(True)
        self.top.addWidget(self.only)
        self._finish_layout('Prohledat')
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.cellDoubleClicked.connect(lambda r, _c: self.open_file(self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)))
        self.lay.insertWidget(1, self.table, 1)
        self.lay.addWidget(QLabel(f'<small>{aidetect.DISCLAIMER}</small>', wordWrap=True))
        self.results = []
        self.start()

    def start(self):
        rec, only = self.recursive.isChecked(), self.only.isChecked()

        def work(step):
            ents = dupes.walk_images(self.folder, rec, cats=('image',))
            out = []
            for i, e in enumerate(ents):
                if step(i + 1, len(ents), e.name) is False:
                    break
                try:
                    r = aidetect.analyze(e.real, e.name)
                except Exception:   # noqa: BLE001
                    continue
                if r.level >= 1 or not only:
                    out.append((e, r))
            return out, len(ents)
        self.status.setText('Prohledávám…')
        self._run(work, self._done)

    def _done(self, res):
        if isinstance(res, Exception):
            self.status.setText(f'Chyba: {res}')
            return
        rows, total = res
        rows.sort(key=lambda er: (-er[1].level, -er[1].stars, er[0].name.lower()))
        self.results = rows
        t = self.table
        t.setSortingEnabled(False)
        t.setRowCount(len(rows))
        colors = {4: QColor('#7b1fa2'), 3: QColor('#8e44ad'), 2: QColor('#1a5fb4'), 1: QColor('#9a7000')}
        for i, (e, r) in enumerate(rows):
            vals = [e.name, r.verdict, aidetect.STARS.get(r.stars, ''), r.generator or r.camera,
                    os.path.relpath(os.path.dirname(e.real), self.folder)]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 1 and r.level in colors:
                    it.setForeground(colors[r.level])
                t.setItem(i, c, it)
            t.item(i, 0).setData(Qt.ItemDataRole.UserRole, e.real)
            t.item(i, 0).setToolTip('\n'.join(f.text for f in r.findings) or r.verdict)
        t.resizeColumnsToContents()
        t.setSortingEnabled(True)
        n_ai = sum(1 for _, r in rows if r.level >= 3)
        self.status.setText(f'Prohledáno {total} obrázků: se značkou AI {n_ai}, s nepřímým náznakem '
                            f'{sum(1 for _, r in rows if r.level == 1)}, se záznamem C2PA '
                            f'{sum(1 for _, r in rows if r.level == 2)}. Dvojklik otevře obrázek.')


class DupesDialog(_ScanBase):
    def __init__(self, parent, folder, cache=None):
        super().__init__(parent, folder, 'Hledání duplicit')
        self.cache = cache
        self.mode = QComboBox()
        self.mode.addItem('Podobné obrázky (i jiná velikost / komprese)', 'similar')
        self.mode.addItem('Stejné soubory (bajt po bajtu)', 'exact')
        self.top.addWidget(self.mode)
        self.top.addWidget(QLabel('Přísnost:'))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 7)
        self.slider.setValue(5)
        self.slider.setFixedWidth(90)
        self.slider.setToolTip('0 = jen téměř totožné obrázky, 7 = i výrazněji upravené')
        self.top.addWidget(self.slider)
        self.mode.currentIndexChanged.connect(lambda: self.slider.setEnabled(self.mode.currentData() == 'similar'))
        self._finish_layout('Hledat')
        split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Soubor', 'Rozměry', 'Velikost', 'Změněno', 'Složka'])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.currentItemChanged.connect(self._preview)
        self.tree.itemDoubleClicked.connect(lambda it, _c: it.data(0, Qt.ItemDataRole.UserRole)
                                            and self.open_file(it.data(0, Qt.ItemDataRole.UserRole).real))
        self.prev = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.prev.setMinimumWidth(280)
        split.addWidget(self.tree)
        split.addWidget(self.prev)
        split.setSizes([680, 300])
        self.lay.insertWidget(1, split, 1)
        row = QHBoxLayout()
        for text, fn in (('Označit vše kromě nejlepšího', self.mark_best), ('Zrušit označení', self.unmark),
                         ('Porovnat skupinu…', self.compare), ('Označené do Koše', self.trash_marked),
                         ('Označené přesunout do…', self.move_marked)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.lay.addLayout(row)
        self.groups, self.dims = [], {}

    def start(self):
        rec, mode, thr = self.recursive.isChecked(), self.mode.currentData(), self.slider.value()

        def work(step):
            ents = dupes.walk_images(self.folder, rec)
            if mode == 'exact':
                groups = dupes.exact_groups(ents, step)
            else:
                groups = dupes.similar_groups(ents, thr, step, self.cache)
            dims = {}
            for g in groups:
                for e in g:
                    p = imageio.probe(e)
                    dims[e.vpath] = (p.get('w', 0), p.get('h', 0))
            return groups, dims, len(ents)
        self.status.setText('Hledám…')
        self._run(work, self._done)

    def _done(self, res):
        if isinstance(res, Exception):
            self.status.setText(f'Chyba: {res}')
            return
        self.groups, self.dims, total = res
        self._fill()
        extra = sum(sum(e.size for e in g) - max(e.size for e in g) for g in self.groups)
        self.status.setText(f'Prohledáno {total} souborů: {len(self.groups)} skupin, '
                            f'{sum(len(g) for g in self.groups)} souborů; navíc zabírají asi {meta.short_size(extra)}. '
                            'Zaškrtnuté soubory jdou do Koše (Ctrl+Z v hlavním okně je vrátí).')
        if self.groups:
            self.mark_best()

    def _fill(self):
        self.tree.clear()
        for n, g in enumerate(self.groups, 1):
            best = dupes.best_of(g, self.dims)
            top = QTreeWidgetItem([f'Skupina {n} – {len(g)} soubory', '', '', '', ''])
            top.setFirstColumnSpanned(True)
            for e in sorted(g, key=lambda x: x is not best):
                w, h = self.dims.get(e.vpath, (0, 0))
                it = QTreeWidgetItem([e.name + ('   ★ nejlepší' if e is best else ''), f'{w} × {h}' if w else '',
                                      meta.short_size(e.size), meta.fmt_time(e.mtime),
                                      os.path.relpath(os.path.dirname(e.real), self.folder)])
                it.setData(0, Qt.ItemDataRole.UserRole, e)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(0, Qt.CheckState.Unchecked)
                top.addChild(it)
            self.tree.addTopLevelItem(top)
            top.setExpanded(True)
        for c in range(5):
            self.tree.resizeColumnToContents(c)

    def _items(self):
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            yield top, [top.child(j) for j in range(top.childCount())]

    def mark_best(self):
        for _top, kids in self._items():
            for k, it in enumerate(kids):
                it.setCheckState(0, Qt.CheckState.Checked if k > 0 else Qt.CheckState.Unchecked)

    def unmark(self):
        for _top, kids in self._items():
            for it in kids:
                it.setCheckState(0, Qt.CheckState.Unchecked)

    def marked(self):
        return [it.data(0, Qt.ItemDataRole.UserRole) for _t, kids in self._items() for it in kids
                if it.checkState(0) == Qt.CheckState.Checked]

    def _preview(self, it, _prev=None):
        e = it.data(0, Qt.ItemDataRole.UserRole) if it is not None else None
        if e is None:
            self.prev.clear()
            return
        try:
            im, _ = imageio.thumbnail(e, 300, shell=False)
            from PySide6.QtGui import QPixmap
            self.prev.setPixmap(QPixmap.fromImage(pil_to_qimage(im)) if im is not None else QPixmap())
        except Exception:   # noqa: BLE001
            self.prev.setText('Náhled nejde vytvořit')

    def compare(self):
        it = self.tree.currentItem()
        if it is None:
            return
        top = it if it.parent() is None else it.parent()
        ents = [top.child(j).data(0, Qt.ItemDataRole.UserRole) for j in range(top.childCount())][:4]
        from .compare import CompareDialog
        CompareDialog(self.parent(), ents).exec()

    def _apply(self, fn, label):
        ents = self.marked()
        if not ents:
            self.status.setText('Nic není zaškrtnuté.')
            return
        keep_all = [g for g in self.groups if all(e in ents for e in g)]
        if keep_all and QMessageBox.question(self, label, f'{len(keep_all)} skupin by nepodrželo žádný soubor. '
                                             'Pokračovat?') != QMessageBox.StandardButton.Yes:
            return
        done, errors = fn(ents)
        gone = {os.path.normcase(p) for p in done}
        self.groups = [[e for e in g if os.path.normcase(e.real) not in gone] for g in self.groups]
        self.groups = [g for g in self.groups if len(g) > 1]
        self._fill()
        self.status.setText(f'{label}: {len(done)} souborů' + (f', chyby: {len(errors)}' if errors else '')
                            + ' – v hlavním okně je vrátí Ctrl+Z.')
        if errors:
            QMessageBox.warning(self, label, '\n'.join(errors[:20]))
        self.parent().refresh(quiet=True)

    def trash_marked(self):
        from . import deleting

        def fn(ents):
            return (deleting.run(self.parent(), ents, label='Smazání duplicit', parent=self) or ([], []))[:2]
        self._apply(fn, 'Smazáno')

    def move_marked(self):
        from PySide6.QtWidgets import QFileDialog
        from ..core import fileops
        dst = QFileDialog.getExistingDirectory(self, 'Přesunout označené do', self.folder)
        if not dst:
            return

        def fn(ents):
            with self.parent().rec('Přesun duplicit') as rec:
                done, _skip, errors = fileops.transfer(ents, dst, True, None, None, rec)
            return [e.real for e in ents if not os.path.exists(e.real)], errors
        self._apply(fn, 'Přesunuto')
