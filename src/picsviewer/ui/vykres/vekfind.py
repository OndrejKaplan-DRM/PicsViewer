"""Karta Hledat: podobná místa ve výkresu podle vzoru, který uživatel označí rámečkem nebo nakreslí.

Hledá `core/vekhledani` na pozadí. Nalezená místa ukazuje plátno (`canvas.found`, první je vzor), tady je jejich seznam a co s nimi.
"""
from dataclasses import replace

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QProgressBar, QSlider, QVBoxLayout, QWidget

from ...core import vekhledani as hledani
from ...core.vektor import NOTES, Drawing, Shape, many
from .vekpanels import buttons
from .vekselect import SelectTool
from .vektools import SampleTool

NAVOD = ('Najde ve výkresu místa podobná vzoru: součástky, značky, okna. Vzor stačí označit rámečkem, nebo ho nakreslit '
         'nástroji vlevo, vybrat a hledat podle něj. Na tloušťce a barvě čar ani na textech nezáleží.')


class FindJob(QThread):
    part = Signal(float)
    done = Signal(object)

    def __init__(self, parent, d, pattern, **options):
        super().__init__(parent)
        self.d, self.pattern, self.options, self.stopped = Drawing(*d.size), pattern, options, False
        self.d.layers, self.d.shapes = [replace(q) for q in d.layers], dict(d.shapes)     # výkres se smí mezitím měnit

    def stop(self):
        self.stopped = True

    def _say(self, part):
        self.part.emit(part)
        return not self.stopped

    def run(self):
        hits = hledani.find(self.d, self.pattern, say=self._say, **self.options)
        if not self.stopped:
            self.done.emit(hits)


class FindPanel(QWidget):
    def __init__(self, canvas):
        super().__init__()
        self.c, self.pattern, self.hits, self.job, self._busy = canvas, None, [], None, False
        lay = QVBoxLayout(self)
        self.info = QLabel(NAVOD)
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self.btn_frame, self.btn_sel = buttons(
            lay, ('Označit vzor', 'Rámečkem přímo ve výkresu označit jeden výskyt', self.frame),
            ('Hledat vybrané', 'Vzorem jsou právě vybrané tvary (i ručně nakreslené)', self.from_selection))
        self.turned = QCheckBox('I jinak natočené (po 10°)')
        self.turned.setToolTip('Bez zaškrtnutí se hledá ve čtyřech natočeních po 90° a zrcadlově')
        self.sized = QCheckBox('I jinak velké (polovina až dvojnásobek)')
        self.visible = QCheckBox('Jen v části, která je vidět')
        self.visible.setToolTip('Oblast se vybere přiblížením a posunem výkresu')
        for b in (self.turned, self.sized, self.visible):
            b.toggled.connect(lambda _on: self.pattern and self.search())
            lay.addWidget(b)
        row = QHBoxLayout()
        self.least = QSlider(Qt.Orientation.Horizontal)
        self.least.setRange(int(100 * hledani.LOW), 98)
        self.least.setValue(75)
        self.least.setToolTip('Doleva víc míst i s menší podobou, doprava jen skoro stejná')
        self.least_text = QLabel()
        self.least.valueChanged.connect(lambda _v: self._fill())
        row.addWidget(self.least_text)
        row.addWidget(self.least, 1)
        lay.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        lay.addWidget(self.bar)
        self.list = QListWidget()
        self.list.itemClicked.connect(lambda it: self._show(it.data(Qt.ItemDataRole.UserRole)))
        self.list.itemChanged.connect(self._checked)
        lay.addWidget(self.list, 1)
        self.rest = QWidget()                                    # bez seznamu drží ovládání nahoře
        lay.addWidget(self.rest, 1)
        self.actions = buttons(lay, ('Vybrat tvary', 'Vybere všechno, co na označených místech leží (pak jde měnit vrstvu, barvu, mazat)', self.pick),
                               ('Komentář…', 'Ke každému označenému místu přidá stejný komentář', self.comment))
        self.actions += buttons(lay, ('Nahradit vzorem', 'Na označených místech vymění kresbu za kopii vzoru; přívody zůstanou', self.swap))
        canvas.selected.connect(self._sync)
        canvas.changed.connect(self._sync)
        self._fill()

    def _sync(self):
        """Esc na plátně nálezy schová a nový výkres je zahodí; seznam se srovná."""
        if self.pattern is not None and self.job is None and not self.c.found:
            self.clear()

    # ---------- vzor ----------
    def start(self):
        """Z nabídky nástrojů: s výběrem se hledá hned, jinak se čeká na rámeček."""
        if self.c.sel and self.from_selection():
            return
        self.frame()

    def frame(self):
        self.c.set_tool(SampleTool(self.c, self.from_box, self.toggle_at))
        self.c.setFocus()

    def from_box(self, *box):
        self._use(hledani.from_box(self.c.d, *box), 'V rámečku nejsou žádné čáry. Vzor musí obsahovat kus kresby, písmo se nehledá.')

    def from_selection(self):
        c = self.c
        shapes = [c.d.shapes[i] for i in sorted(c.sel) if c.d.shapes[i].kind in ('cara', 'lomena', 'kruh', 'oblouk')]
        return self._use(hledani.from_shapes(shapes) if shapes else None,
                         'Nejdřív je potřeba vybrat čáry, obdélníky nebo kružnice, které mají být vzorem.')

    def _use(self, pattern, sorry):
        if pattern is None:
            self.c.said.emit(sorry)
            return False
        self.pattern = pattern
        self.search()
        return True

    # ---------- hledání ----------
    def search(self):
        self.stop()
        c, area = self.c, None
        if self.visible.isChecked():
            area = (*c.to_doc(c.rect().topLeft()), *c.to_doc(c.rect().bottomRight()))
        self.hits = []
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.info.setText('Hledá se…')
        self.job = FindJob(self, c.d, self.pattern, area=area, turns=hledani.EVERY if self.turned.isChecked() else hledani.SQUARE,
                           sizes=hledani.SIZES if self.sized.isChecked() else (1.0,))
        self.job.part.connect(lambda v: self.bar.setValue(int(100 * v)))
        self.job.done.connect(self._done)
        self.job.finished.connect(self.job.deleteLater)
        self.job.start()

    def stop(self):
        if self.job is not None:
            self.job.stop()
            self.job.wait(5000)
            self.job = None
        self.bar.setVisible(False)

    def _done(self, hits):
        self.job, self.hits = None, hits
        self.bar.setVisible(False)
        self._fill()
        self.c.said.emit(self.info.text())

    def clear(self):
        self.stop()
        self.pattern, self.hits = None, []
        self._fill()

    def good(self):
        """Místa nad posuvníkem, i ta, která uživatel vyřadil."""
        return [q for q in self.hits if round(100 * q.score) >= self.least.value()]

    def _fill(self):
        self.least_text.setText(f'Shoda aspoň {self.least.value()} %')
        good = self.good()
        self._busy = True
        self.list.clear()
        for n, q in enumerate(good, 1):
            how = [f'{q.turn}°'] * bool(q.turn) + ['zrcadlově'] * q.flip + [f'{round(100 * q.size)} %'] * (q.size != 1)
            it = QListWidgetItem(f'{n}.  shoda {round(100 * q.score)} %' + (f'  ({", ".join(how)})' if how else ''))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if q.ok else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, q)
            self.list.addItem(it)
        self._busy = False
        if self.pattern is None:
            self.info.setText(NAVOD)
        elif self.job is None:
            self.info.setText(f'Kromě vzoru {many(len(good), "podobné místo", "podobná místa", "podobných míst")}.' if good else
                              'Nic podobného tu není. Pomůže posunout shodu doleva nebo povolit jiné natočení a velikost.')
        self.rest.setVisible(self.pattern is None)
        for w in (self.list, self.least, self.least_text, *self.actions):
            w.setVisible(self.pattern is not None)
        for b in self.actions:
            b.setEnabled(bool(good))
        self.actions[2].setEnabled(bool(good and self.pattern.ids))
        self._to_canvas(good)

    def _to_canvas(self, good):
        p = self.pattern
        sample = [hledani.Hit(1.0, p.at, box=hledani.box(p, hledani.Hit(1.0, p.at)))] if p is not None else []
        self.c.found = sample + good
        self.c.update()

    # ---------- co s nálezy ----------
    def _checked(self, it):
        if not self._busy:
            it.data(Qt.ItemDataRole.UserRole).ok = it.checkState() == Qt.CheckState.Checked
            self.c.update()

    def toggle_at(self, x, y):
        """Klik do výkresu na nalezené místo ho vyřadí, nebo vrátí."""
        for n in range(self.list.count()):
            it = self.list.item(n)
            u, v = zip(*it.data(Qt.ItemDataRole.UserRole).box)
            if min(u) <= x <= max(u) and min(v) <= y <= max(v):
                it.setCheckState(Qt.CheckState.Unchecked if it.checkState() == Qt.CheckState.Checked else Qt.CheckState.Checked)
                return

    def _show(self, q):
        c, (x, y) = self.c, zip(*q.box)
        side = max(max(x) - min(x), max(y) - min(y))
        if side * c.zoom < 40 or not all(c.rect().contains(c.to_view(*p).toPoint()) for p in q.box):
            c.fit((min(x) - 2 * side, min(y) - 2 * side, max(x) + 2 * side, max(y) + 2 * side), 0)

    def chosen(self):
        return [q for q in self.good() if q.ok]

    def pick(self):
        c = self.c
        ids = {i for i in self.pattern.ids if i in c.d.shapes}.union(*(hledani.inside(c.d, q) for q in self.chosen()))
        self.clear()
        c.set_tool(SelectTool(c))
        c.select(ids)
        c.said.emit(f'Vybráno: {many(len(ids), "tvar", "tvary", "tvarů")} i se vzorem.')

    def swap(self):
        c, hits = self.c, self.chosen()
        if hits:
            c.do(f'Nahrazeno vzorem: {len(hits)}×', hledani.swap(c.d, self.pattern, hits))
            self.clear()

    def comment(self):
        hits = self.chosen()
        text, ok = QInputDialog.getText(self, 'Komentář', f'Text ke každému z {len(hits)} míst:') if hits else ('', False)
        if ok and text.strip():
            self.c.do(f'Komentář {len(hits)}×: {text.strip()[:30]}', [
                Shape('poznamka', ((max(p[0] for p in q.box), min(p[1] for p in q.box)),), layer=NOTES, size=self.c.text_size, text=text.strip())
                for q in hits])
