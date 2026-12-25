"""Okno Digitalizace starých fotek: na skenech najde fotky, rámečky nechá opravit a uloží narovnané výřezy.

Sken se nikdy nemění. Výsledky jdou vedle něj (Sken_foto01.png…) nebo do _PicsViewer\\_output a jde je vrátit Zpět. Plátno
s rámečky je `oldphotoview`, jejich úpravy `oldphotoedit`, ukládání `oldphotosave`, práce na pozadí `oldphotojob`, rámečky
z minula drží `core.fotopamet`.
"""
import os
from dataclasses import replace

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QProgressBar, QPushButton, QSplitter, QToolButton, QVBoxLayout, QWidget)

from ...core import oldphoto
from ...core.fotopamet import Memory
from ...core.vektor import fmt, many
from ...settings import SCHEMA
from .. import keys
from ..busy import busy
from ..icons import icon
from ..winsize import WORK, fit
from ..zoomview import STEP
from .curtain import Curtain
from .oldphotoedit import FrameEdits
from .oldphotojob import AheadJob, OpenJob, Options, Preview, Sheet, dpi_of, screen
from .oldphotosave import FOTKA, Saving
from .oldphotoview import FrameView

KE_KONTROLE = ('fotku ke kontrole', 'fotky ke kontrole', 'fotek ke kontrole')
LEVELS = 7                                                       # kolikrát hledání ukáže návrhy (ukazatel průběhu)


class OldPhotoDialog(FrameEdits, Saving, QDialog):
    def __init__(self, win, entries, note=''):
        super().__init__(win)
        self.win, self.s, self.i, self.note = win, win.s, 0, note
        self.setWindowTitle('Digitalizace starých fotek')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        fit(self, *WORK)
        self.memory = Memory(win.paths.backup / 'stare_fotky')
        self.sheets = [Sheet(e) for e in entries]
        self.pil = self.small = self.opening = self.saving = self.wish = None
        self.jobs, self._icons, self._sums = set(), {}, None
        self._build()
        self._later = QTimer(self, singleShot=True, interval=1200, timeout=self.remember)
        self._grow = QTimer(self, interval=70, timeout=self._reveal)
        self.preview = Preview(self)
        self.preview.ready.connect(self._previewed)
        self.preview.start()
        for s in self.sheets:
            s.recall(self.memory)
        self._strip()
        self.ahead = AheadJob(self, self.sheets if len(self.sheets) > 1 else [])
        self.ahead.wait_for = lambda: self.opening is not None
        self.ahead.found.connect(self._ahead_found)
        self.ahead.failed.connect(self._ahead_failed)
        self.ahead.finished.connect(self._ahead_go)
        self.go(0)
        self._ahead_go()
        self.view.setFocus()

    # ---------- stavba ----------
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.view = v = FrameView()
        lay.addLayout(self._top())
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.strip = QListWidget()
        self.strip.setIconSize(QSize(64, 64))
        self.strip.setWordWrap(True)
        self.strip.setMinimumWidth(150)
        self.strip.currentRowChanged.connect(lambda r: r >= 0 and self.go(r))
        self.split.addWidget(self.strip)
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(v)
        self.split.addWidget(frame)
        self.split.addWidget(self._side())
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([180, 760, 340])
        lay.addWidget(self.split, 1)
        lay.addLayout(self._bottom())
        v.step.connect(self._stepped)
        v.picked.connect(self._picked)
        v.dragged.connect(self._dragged)
        v.asked.connect(self._asked)
        v.said.connect(lambda text: self.say(text) if text else self.hint())
        v.menu.connect(self._menu)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        keys.attach(self, 'old_photos', {
            'undo': self.btn_undo, 'redo': self.btn_redo, 'new': self.btn_new, 'snap': self.btn_snap, 'out': self.edges['out'],
            'in': self.edges['in'], 'delete': self.btn_del, 'left': self.btn_left, 'right': self.btn_right, 'fit': self.btn_fit,
            'doubt': self.btn_next, 'prev': self.prev, 'next': self.next, 'save': self.save_btn})

    def _top(self):
        row = QHBoxLayout()

        def button(text, tip, fn, ic=''):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            if ic:
                b.setIcon(icon(ic))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.clicked.connect(lambda _c=False: fn())
            row.addWidget(b)
            return b
        v = self.view
        self.btn_undo = button('Zpět', 'Vrátit poslední úpravu rámečků', lambda: self.travel(-1), 'undo')
        self.btn_redo = button('Znovu', 'Zopakovat vrácenou úpravu', lambda: self.travel(1), 'redo')
        row.addSpacing(8)
        self.btn_new = button('Nový rámeček', 'Natáhnout rámeček kolem fotky, i přes jiný. Mimo rámečky stačí rovnou táhnout myší.',
                              self.new_frame, 'v_obdelnik')
        self.btn_snap = button('Přitáhnout k hranám', 'Vybraný rámeček se přiloží na nejbližší okraje fotky', self.snap, 'crop')
        more = QMenu(self.btn_snap)
        self.edges = {}
        for key, text in (('out', 'O hranu dál ven'), ('in', 'O hranu dál dovnitř')):
            a = self.edges[key] = more.addAction(text, lambda key=key: self.step_edge(key == 'out'))
            a.setToolTip('Třeba s bílým okrajem papíru, nebo bez něj')
            self.addAction(a)
        self.btn_snap.setMenu(more)
        self.btn_snap.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.btn_del = button('Smazat', 'Smazat vybraný rámeček (fotce ani skenu se nic nestane)', self.delete, 'delete')
        row.addSpacing(8)
        self.btn_left = button('Doleva', 'Výsledek otočit o 90° doleva; bez vybraného rámečku všechny na skenu', lambda: self.turn(3), 'rotl')
        self.btn_right = button('Doprava', 'Výsledek otočit o 90° doprava; bez vybraného rámečku všechny na skenu', lambda: self.turn(1), 'rotr')
        row.addSpacing(8)
        self.btn_again = button('Najít znovu', 'Vrátit rámečky tak, jak je našel program (jde vzít zpět)', self.again, 'refresh')
        row.addStretch(1)
        button('−', 'Oddálit (kolečko myši)', lambda: v.zoom_by(1 / STEP))
        button('+', 'Přiblížit (kolečko myši); dvojklik na fotku ji přiblíží celou', lambda: v.zoom_by(STEP))
        self.btn_fit = button('Celý sken', 'Celý sken do okna (dvojklik vedle fotek)', v.fit)
        row.addWidget(keys.help_button(self, 'old_photos'))
        return row

    def _side(self):
        side = QWidget()
        lay = QVBoxLayout(side)
        lay.setContentsMargins(4, 0, 0, 0)
        self.title = QCheckBox()
        self.title.setToolTip('Zaškrtnout, nebo odškrtnout všechny fotky na skenu')
        self.title.setStyleSheet('font-weight: bold')
        self.title.clicked.connect(lambda _on: self.tick_all(len(self.sheet.chosen) < len(self.sheet.frames)))
        lay.addWidget(self.title)
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        lay.addWidget(self.legend)
        self.list = QListWidget()
        self.list.setIconSize(QSize(56, 48))
        self.list.setMinimumHeight(96)
        self.list.currentRowChanged.connect(self._row)
        self.list.itemChanged.connect(self._ticked)
        lay.addWidget(self.list, 3)
        self.check = QWidget()
        row = QHBoxLayout(self.check)
        row.setContentsMargins(0, 0, 0, 0)
        self.check_text = QLabel()
        self.check_text.setWordWrap(True)
        self.btn_ok = QPushButton('V pořádku')
        self.btn_ok.setToolTip('Rámeček sedí: přestane být žlutý a vybere se další ke kontrole')
        self.btn_ok.clicked.connect(self.accept_frame)
        self.btn_next = QPushButton('Další')
        self.btn_next.setToolTip('Další rámeček ke kontrole, i na jiném skenu')
        self.btn_next.clicked.connect(self.next_doubt)
        row.addWidget(self.check_text, 1)
        row.addWidget(self.btn_ok)
        row.addWidget(self.btn_next)
        lay.addWidget(self.check)
        self.pair = Curtain()
        lay.addWidget(self.pair, 4)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        self.sila, self.fmt = self._combo('oldphoto.sila'), self._combo('oldphoto.format')
        form.addRow('Úprava:', self.sila)
        form.addRow('Formát:', self.fmt)
        lay.addLayout(form)
        self.rim, self.sub = self._box('oldphoto.rim', 'Oříznout bílý okraj papíru'), self._box('oldphoto.sub', 'Ukládat do _PicsViewer\\_output')
        lay.addWidget(self.rim)
        lay.addWidget(self.sub)
        return side

    def _combo(self, key):
        box = QComboBox()
        for value, text in SCHEMA[key].choices:
            box.addItem(text, value)
        box.setCurrentIndex(max(0, box.findData(self.s.get(key))))
        box.setToolTip(SCHEMA[key].tip)
        box.setMinimumContentsLength(18)
        box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.currentIndexChanged.connect(lambda _i: (self.s.set(key, box.currentData()), self._look()))
        return box

    def _box(self, key, text):
        box = QCheckBox(text)
        box.setToolTip(SCHEMA[key].tip)
        box.setChecked(bool(self.s.get(key)))
        box.toggled.connect(lambda on: (self.s.set(key, on), self._look()))
        return box

    def _bottom(self):
        col = QVBoxLayout()
        row = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setFixedWidth(200)
        self.bar.setTextVisible(False)
        self.bar.setVisible(False)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setMinimumHeight(self.bar.sizeHint().height() + 2)
        self.btn_stop, self.btn_show = QPushButton('Zastavit'), QPushButton('Ukázat ve složce')
        self.btn_stop.clicked.connect(self.stop)
        self.btn_show.clicked.connect(self.show_saved)
        for w in (self.bar, self.status, self.btn_stop, self.btn_show):
            row.addWidget(w, 1 if w is self.status else 0)
        self.btn_stop.setVisible(False)
        self.btn_show.setVisible(False)
        col.addLayout(row)
        row = QHBoxLayout()
        self.prev, self.next = QPushButton('◀ Předchozí sken'), QPushButton('Další sken ▶')
        for b, by, tip in ((self.prev, -1, 'Předchozí sken'), (self.next, 1, 'Další sken')):
            b.clicked.connect(lambda _c=False, by=by: self.go(self.i + by))
            b.setToolTip(tip)
        self.save_btn, self.save_all = QPushButton('Uložit zaškrtnuté'), QPushButton('Uložit ze všech skenů')
        self.save_btn.clicked.connect(lambda: self.save())
        self.save_btn.setToolTip('Zaškrtnuté fotky z tohoto skenu, každou do vlastního souboru; sken zůstane beze změny')
        self.save_all.clicked.connect(lambda: self.save(True))
        self.btn_close = QPushButton('Zavřít')
        self.btn_close.clicked.connect(self.close)
        row.addWidget(self.prev)
        row.addWidget(self.next)
        row.addStretch(1)
        for w in (self.save_btn, self.save_all, self.btn_close):
            row.addWidget(w)
        col.addLayout(row)
        return col

    # ---------- skeny ----------
    @property
    def sheet(self):
        return self.sheets[self.i]

    def options(self):
        return Options(self.fmt.currentData(), self.sila.currentData(), self.sub.isChecked(), self.rim.isChecked())

    def go(self, i):
        """Otevře sken číslo i. Předchozí se dočte na pozadí a jeho výsledek zůstane u něj."""
        if not 0 <= i < len(self.sheets) or (i == self.i and self.opening is not None) or (i == self.i and self.pil is not None):
            return
        if self.opening is not None:
            self.opening.stop()
            if self.sheet.state == 'ceka':                       # nedohledaný sken se dohledá na pozadí
                self._ahead_go([self.sheet])
        self.i, self.pil, self.small, self.wish, s = i, None, None, None, self.sheets[i]
        self._grow.stop()
        self.view.shown, self.view.pil = None, None
        self.view.set_frames((), 0)
        job = self.opening = OpenJob(self, s)
        job.opened.connect(self._opened)
        job.look.connect(self._looking)
        job.found.connect(self._found)
        job.failed.connect(self._failed)
        self._run(job, lambda: self._idle(job))
        self.bar.setRange(0, 0)
        self.bar.setVisible(True)
        self.say(f'Načítá se {s.name}…')
        self._refresh()
        self.view.setFocus()

    def _run(self, job, after=None):
        """Vlákno drží okno, dokud neskončí; jinak by ho Python uvolnil za běhu."""
        self.jobs.add(job)

        def ended():
            self.jobs.discard(job)
            job.deleteLater()
            if after is not None:
                after()
        job.finished.connect(ended)
        job.start()

    def _idle(self, job):
        if self.opening is job:
            self.opening = None
            if self.saving is None:
                self.bar.setVisible(False)
            self._refresh()

    def _spread(self, s, pages):
        """Soubor s více stranami: za první stranu přibudou ostatní."""
        if pages <= 1 or s.pages > 1:
            return
        more = [Sheet(s.entry, k) for k in range(1, pages)]
        for q in [s, *more]:
            q.pages = pages
        for q in more:
            q.recall(self.memory)
        now, at = self.sheet, self.sheets.index(s)
        self.sheets[at + 1:at + 1] = more
        self.i = self.sheets.index(now)
        self._ahead_go(more)
        self._strip()

    def _ahead_go(self, more=()):
        """Další skeny k prohlédnutí na pozadí. Volá se i po skončení vlákna: práce mohla přibýt, zrovna když končilo."""
        self.ahead.queue += [s for s in more if s not in self.ahead.queue]
        if self.ahead.queue and not self.ahead.stopped and not self.ahead.isRunning():
            self.ahead.start()

    def _opened(self, s, pil, small, img, pages):
        if s is not self.sheet:
            return
        s.size, s.dpi = pil.size, dpi_of(pil)
        self._spread(s, pages)
        self.pil, self.small, self._icons = pil, small, {}
        self.view.set_scan(pil, img, pil.size)
        self.view.set_frames(s.frames)
        self.view.fit()
        self.bar.setRange(0, LEVELS + 1)
        self.bar.setValue(1)
        self._sums = None
        if s.state == 'hotovo':                                  # rámečky už jsou, hledání jen připraví přitahování k hranám
            self._first()
            self.hint()
        else:
            self.say('Hledají se okraje fotek…')
        self._refresh()

    def _looking(self, s, quads):
        if s is self.sheet and s.state != 'hotovo':
            self.view.look = quads
            self.bar.setValue(min(LEVELS + 1, self.bar.value() + 1))
            self.say(f'Hledají se okraje fotek… {many(len(quads), "návrh", "návrhy", "návrhů")}')
            self.view.update()

    def _found(self, s, frames, scene, seconds):
        fresh = s.found(frames)
        self._mark(s)
        if s is not self.sheet:
            return
        v = self.view
        v.look, v.scene = (), scene
        v.set_frames(s.frames)
        if fresh and s.frames:
            v.shown = 0
            self._grow.start()
            self._sums = f'Za {fmt(seconds, 1)} s: ' + self.summary(s)
        else:
            text = self.summary(s)
            self._sums = ('Rámečky jsou, jak zůstaly posledně. Tlačítko Najít znovu vrátí ty, které našel program.' if s.touched
                          else text[:1].upper() + text[1:])
            self._first()
        self.hint()
        self._refresh()
        self._granted()

    def _granted(self):
        """Klepnutí mimo rámečky, které přišlo, když se ještě hledalo. Co je teď pod ním, už hledání našlo samo."""
        at, self.wish = self.wish, None
        if at is not None and not any(f.inside(*at) for f in self.sheet.frames if not f.whole):
            self._asked(*at)

    def _reveal(self):
        v = self.view
        v.shown = (v.shown or 0) + 1
        if v.shown >= len(v.frames):
            v.shown = None
            self._grow.stop()
            self._first()
        v.update()

    def _first(self):
        """Po hledání se vybere první rámeček ke kontrole, jinak první fotka."""
        if self.view.sel or not self.view.frames:
            return
        self.view.select((self.sheet.doubts or self.view.frames)[0].id)

    def _failed(self, s, text):
        s.state, s.error = 'chyba', text
        self._mark(s)
        if s is self.sheet:
            self.view.look = ()
            self._sums = f'{s.name}: {text}'
            self.hint()
            self._refresh()

    def _ahead_failed(self, s, text):
        if s.state == 'ceka' and s is not self.sheet:
            s.state, s.error = 'chyba', text
        self._mark(s)
        self._refresh()

    def _ahead_found(self, s, frames, size, dpi, thumb, pages):
        s.size, s.dpi, s.thumb = size, dpi, thumb
        if frames is not None:
            s.found(frames)
            if s is self.sheet and self.pil is not None:
                self.view.set_frames(s.frames)
        self._spread(s, pages)
        self._mark(s)
        self._refresh()

    # ---------- texty ----------
    def say(self, text):
        self.status.setText(text)

    def hint(self):
        """Stav, když se nic neděje: poslední výsledek, nebo co jde s rámečky dělat."""
        self.say((self._sums or 'Rohy a strany rámečku jde táhnout myší, mimo rámečky jde natáhnout nový.') + self.note)

    def summary(self, s):
        n, bad = len(s.frames), s.doubts
        if len(s.frames) == 1 and s.frames[0].whole:
            return 'okraj fotky na skenu není vidět, bere se celý sken. Když na něm fotky jsou, natáhněte kolem nich rámečky.'
        text = f'{many(n, *FOTKA)} na skenu.'
        if not bad:
            return text + ' Všechny okraje jsou zřetelné.'
        return text + f' Žlutě {many(len(bad), *KE_KONTROLE)}: {bad[0].doubt}{" (a další)" if len(bad) > 1 else ""}.'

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

    def _refresh(self):
        """Seznam fotek, tlačítka a texty podle otevřeného skenu."""
        s, v = self.sheet, self.view
        v.saved = {i for i, q in s.saved.items() if os.path.exists(q.path)}
        self._rows()
        free, loaded = self.saving is None, self.pil is not None
        f = v.frame()
        self.btn_undo.setEnabled(s.pos > 0)
        self.btn_redo.setEnabled(s.pos < len(s.steps) - 1)
        for b, on in ((self.btn_new, loaded), (self.btn_snap, f is not None and v.scene is not None), (self.btn_del, f is not None),
                      (self.btn_left, bool(s.frames)), (self.btn_right, bool(s.frames)),
                      (self.btn_again, bool(s.auto) and s.auto != s.frames)):
            b.setEnabled(on)
        n, every = len(s.chosen), sum(len(q.chosen) for q in self.sheets)
        waits = [q for q in self.sheets if q.state == 'ceka']
        self.save_btn.setText(f'Uložit zaškrtnuté ({n})')
        self.save_btn.setEnabled(free and loaded and n > 0)
        self.save_all.setVisible(len(self.sheets) > 1)
        self.save_all.setText(f'Uložit ze všech skenů ({every})')
        self.save_all.setEnabled(free and every > 0 and not waits)
        self.save_all.setToolTip(f'Ještě se hledá na {len(waits)} skenech' if waits else 'Uloží zaškrtnuté fotky ze všech skenů vlevo')
        self.prev.setVisible(len(self.sheets) > 1)
        self.next.setVisible(len(self.sheets) > 1)
        self.prev.setEnabled(self.i > 0)
        self.next.setEnabled(self.i < len(self.sheets) - 1)
        bad, all_bad = s.doubts, sum(len(q.doubts) for q in self.sheets)
        self.check.setVisible(all_bad > 0)
        text = f'Ke kontrole: {len(bad)}' + (f', na všech skenech {all_bad}' if all_bad > len(bad) else '')
        if f is not None and f.on and f.doubt:
            text = f'{f.doubt[0].upper()}{f.doubt[1:]}.'
        self.check_text.setText(text)
        self.btn_ok.setEnabled(f is not None and f.on and bool(f.doubt))
        many_ = f' ({self.i + 1}/{len(self.sheets)})' if len(self.sheets) > 1 else ''
        self.setWindowTitle(f'Digitalizace starých fotek – {s.name}{many_}')
        self.strip.blockSignals(True)
        self.strip.setCurrentRow(self.i)
        self.strip.blockSignals(False)
        self._look()

    def _rows(self):
        s, box = self.sheet, self.list
        box.blockSignals(True)
        box.clear()
        for n, f in enumerate(s.frames, 1):
            w, h = f.size
            text = f'{n}.  {w} × {h} bodů' + (f' ({fmt(w / s.dpi * 2.54, 1)} × {fmt(h / s.dpi * 2.54, 1)} cm)' if s.dpi else '')
            q = s.saved.get(f.id)
            if q is not None and f.id in self.view.saved:
                more = ('upraveno od uložení: ' if (f.quad, f.turn) != (q.frame.quad, q.frame.turn) else 'uloženo: ') + os.path.basename(q.path)
            else:
                more = f.doubt or ('upraveno ručně' if f.hand else f'natočeno {fmt(f.angle, 1)}°' if abs(f.angle) >= .1 else 'rovně')
            it = QListWidgetItem(self._icon(f), f'{text}\n{more}')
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
        key = f.quad, f.turn, color.name()
        if key not in self._icons:
            from PIL import ImageOps
            k = self.small.width / self.sheet.size[0]
            im = oldphoto.extract(self.small, replace(f, quad=tuple((x * k, y * k) for x, y in f.quad)), 52).convert('RGB')
            self._icons[key] = _tile(screen(ImageOps.expand(im, 3, color.getRgb()[:3])), self.list.iconSize(), self.devicePixelRatioF())
        return self._icons[key]

    # ---------- konec ----------
    def remember(self):
        """Rámečky na disk: okno je příště najde, jak zůstaly."""
        self._later.stop()
        for s in self.sheets:
            try:
                s.keep(self.memory)
            except OSError as e:
                self.say(f'Rámečky se nepodařilo zapamatovat: {e}')
                return

    def done(self, r):
        if self.saving is not None:
            box = QMessageBox(QMessageBox.Icon.Question, 'Digitalizace', 'Ještě se ukládá. Hotové fotky zůstanou uložené.', parent=self)
            wait = box.addButton('Počkat', QMessageBox.ButtonRole.RejectRole)
            box.addButton('Zastavit a zavřít', QMessageBox.ButtonRole.AcceptRole)
            box.setDefaultButton(wait)
            box.exec()
            if box.clickedButton() is wait or box.clickedButton() is None:
                return
        with busy():
            for job in (self.ahead, self.preview, *self.jobs):
                job.stop()
            for job in (self.ahead, self.preview, *list(self.jobs)):
                job.wait()
            if self.saving is not None:                          # vlákno skončilo, ale jeho poslední zprávy ještě čekají
                self._flush()
            self.remember()
            self.memory.tidy()
        super().done(r)

    def _flush(self):
        from PySide6.QtCore import QCoreApplication
        for _ in range(50):
            if self.saving is None:
                return
            QCoreApplication.processEvents()

    def closeEvent(self, ev):
        """Křížek dělá totéž co Zavřít."""
        ev.ignore()
        self.done(0)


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
