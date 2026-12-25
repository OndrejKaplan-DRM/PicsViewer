"""Okno Digitalizace starých fotek: na skenech najde fotky, rámečky nechá opravit a uloží narovnané výřezy.

Sken se nikdy nemění. Výsledky jdou vedle něj (Sken_foto01.png…) nebo do _PicsViewer\\_output a jde je vrátit Zpět. Plátno
s rámečky je `oldphotoview`, práce na pozadí `oldphotojob`, rámečky z minula drží `core.fotopamet`.
"""
import os
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QProgressBar, QPushButton, QSplitter, QToolButton, QVBoxLayout, QWidget)

from ..core import activity, oldphoto
from ..core.fotopamet import Memory
from ..core.vektor import fmt, many
from ..settings import SCHEMA
from .busy import busy
from .curtain import Curtain
from .icons import icon
from .oldphotojob import AheadJob, OpenJob, Options, Preview, SaveJob, Sheet, dpi_of, screen
from .oldphotoview import FrameView
from .winsize import fit

FOTKA, KE_KONTROLE = ('fotka', 'fotky', 'fotek'), ('fotku ke kontrole', 'fotky ke kontrole', 'fotek ke kontrole')
LEVELS = 7                                                       # kolikrát hledání ukáže návrhy (ukazatel průběhu)


class OldPhotoDialog(QDialog):
    def __init__(self, win, entries):
        super().__init__(win)
        self.win, self.s, self.i = win, win.s, 0
        self.setWindowTitle('Digitalizace starých fotek')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        fit(self, 1300, 840)
        self.memory = Memory(win.paths.backup / 'stare_fotky')
        self.sheets = [Sheet(e) for e in entries]
        self.pil = self.small = self.opening = self.saving = None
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
        self.go(0)
        self.ahead.start()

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

    def _top(self):
        row = QHBoxLayout()

        def button(text, tip, fn, ic='', key=''):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip + (f'  ({key.replace("Del", "Delete")})' if key else ''))
            if ic:
                b.setIcon(icon(ic))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            if key:
                b.setShortcut(key)
            b.clicked.connect(lambda _c=False: fn())
            row.addWidget(b)
            return b
        v = self.view
        self.btn_undo = button('Zpět', 'Vrátit poslední úpravu rámečků', lambda: self.travel(-1), 'undo', 'Ctrl+Z')
        self.btn_redo = button('Znovu', 'Zopakovat vrácenou úpravu', lambda: self.travel(1), 'redo', 'Ctrl+Y')
        row.addSpacing(8)
        self.btn_new = button('Nový rámeček', 'Natáhnout rámeček kolem fotky, i přes jiný. Mimo rámečky stačí rovnou táhnout myší.',
                              self.new_frame, 'v_obdelnik', 'N')
        self.btn_snap = button('Přitáhnout k hranám', 'Vybraný rámeček se přiloží na nejbližší okraje fotky', self.snap, 'crop', 'H')
        self.btn_del = button('Smazat', 'Smazat vybraný rámeček (fotce ani skenu se nic nestane)', self.delete, 'delete', 'Del')
        row.addSpacing(8)
        self.btn_left = button('Doleva', 'Výsledek otočit o 90° doleva; bez vybraného rámečku všechny na skenu', lambda: self.turn(3), 'rotl', 'L')
        self.btn_right = button('Doprava', 'Výsledek otočit o 90° doprava; bez vybraného rámečku všechny na skenu', lambda: self.turn(1), 'rotr', 'R')
        row.addSpacing(8)
        self.btn_again = button('Najít znovu', 'Vrátit rámečky tak, jak je našel program (jde vzít zpět)', self.again, 'refresh')
        row.addStretch(1)
        button('−', 'Oddálit (kolečko myši)', lambda: v.zoom_by(1 / 1.3))
        button('+', 'Přiblížit (kolečko myši); dvojklik na fotku ji přiblíží celou', lambda: v.zoom_by(1.3))
        button('Celý sken', 'Celý sken do okna (dvojklik vedle fotek)', v.fit, key='Ctrl+0')
        return row

    def _side(self):
        side = QWidget()
        lay = QVBoxLayout(side)
        lay.setContentsMargins(4, 0, 0, 0)
        self.title = QLabel()
        lay.addWidget(self.title)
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
        self.btn_next.setToolTip('Další rámeček ke kontrole, i na jiném skenu  (F3)')
        self.btn_next.setShortcut('F3')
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
        self.prev.clicked.connect(lambda: self.go(self.i - 1))
        self.next.clicked.connect(lambda: self.go(self.i + 1))
        self.save_btn, self.save_all = QPushButton('Uložit zaškrtnuté'), QPushButton('Uložit ze všech skenů')
        self.save_btn.clicked.connect(lambda: self.save())
        self.save_btn.setShortcut('Ctrl+S')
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
        self.i, self.pil, self.small, s = i, None, None, self.sheets[i]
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
        self.ahead.queue += more
        if not self.ahead.isRunning() and not self.ahead.stopped:
            self.ahead.start()
        self._strip()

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
            self._sums = 'Rámečky jsou, jak zůstaly posledně. Tlačítko Najít znovu vrátí ty, které našel program.' if s.touched else ''
            self._first()
        self.hint()
        self._refresh()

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
        self.say(self._sums or 'Rohy a strany rámečku jde táhnout myší, mimo rámečky jde natáhnout nový.')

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
        n, done, bad = len(s.frames), sum(f.id in s.saved for f in s.frames), len(s.doubts)
        state = {'ceka': 'hledá se…', 'chyba': 'nejde otevřít'}.get(s.state) or ', '.join(
            t for t in (many(n, *FOTKA), f'{bad} ke kontrole' if bad else '', f'{done} uloženo' if done else '') if t)
        it.setText(f'{s.name}\n{state}')
        it.setToolTip(s.error or s.entry.real)
        it.setForeground(Qt.GlobalColor.red if s.state == 'chyba' else self.palette().text().color())
        if s.thumb is not None:
            it.setIcon(QIcon(QPixmap.fromImage(s.thumb)))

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
        self.title.setText(f'<b>Fotky na skenu: {len(s.frames)}</b> &nbsp;zaškrtnuté se uloží' if s.frames else '<b>Fotky na skenu</b>')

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
            self._icons[key] = QIcon(QPixmap.fromImage(screen(ImageOps.expand(im, 3, color.getRgb()[:3]))))
        return self._icons[key]

    # ---------- úpravy rámečků ----------
    def _stepped(self, what, frames, merge):
        s = self.sheet
        s.set(what, frames, merge)
        self.view.set_frames(s.frames)
        self._sums = None
        self.hint()
        self._changed()

    def _changed(self):
        self._mark(self.sheet)
        self._refresh()
        self._later.start()

    def travel(self, by):
        what = self.sheet.go(by)
        if what:
            self.view.cancel()
            self.view.set_frames(self.sheet.frames)
            self._sums = ('Vráceno: ' if by < 0 else 'Znovu: ') + what[0].lower() + what[1:]
            self.hint()
            self._changed()

    def _picked(self, fid):
        self._refresh()

    def _row(self, r):
        it = self.list.item(r)
        if it is not None:
            self.view.select(it.data(Qt.ItemDataRole.UserRole))

    def _ticked(self, it):
        fid = it.data(Qt.ItemDataRole.UserRole)
        self.sheet.tick(fid, it.checkState() == Qt.CheckState.Checked)
        self.view.set_frames(self.sheet.frames, fid)
        self._changed()

    def new_frame(self):
        self.view.cancel()
        self.view.draw_new = True
        self.view.setFocus()
        self.say('Natáhněte rámeček kolem fotky. Esc ho zruší.')

    def snap(self):
        v = self.view
        f = v.frame()
        if f is None or v.scene is None:
            return
        shot = v.scene.snap(f.quad)
        if not any(s > .3 for s in shot.sides):
            self.say('Poblíž rámečku není žádná zřetelná hrana. Rohy a strany jde posunout ručně.')
            return
        if not v.put(replace(f, quad=shot.quad, sides=shot.sides, hand=True, whole=False), 'Přitažení k hranám'):
            self.say('Rámeček už na hranách leží.')

    def delete(self):
        v, f = self.view, self.view.frame()
        if f is None:
            return
        at = v.frames.index(f)
        rest = v.frames[:at] + v.frames[at + 1:]
        v.sel = rest[min(at, len(rest) - 1)].id if rest else 0
        self._stepped('Smazání rámečku', rest, False)

    def turn(self, by):
        """Otočí výsledek vybrané fotky; když není vybraná žádná, všech na skenu."""
        v, f = self.view, self.view.frame()
        if f is not None:
            v.put(f.turned(by), 'Otočení výsledku')
        elif v.frames:
            self._stepped('Otočení všech fotek na skenu', tuple(g.turned(by) for g in v.frames), False)

    def again(self):
        s = self.sheet
        self.view.sel = 0
        self._stepped('Nové hledání', s.auto, False)
        self._first()

    def _asked(self, x, y):
        """Klepnutí mimo rámečky: program zkusí najít fotku, kterou předtím vynechal."""
        v = self.view
        if v.scene is None:
            return
        shot = v.scene.at(x, y, [f.quad for f in v.frames if not f.whole])
        if shot is None:
            self.say('Tady program okraj fotky nevidí. Rámeček jde natáhnout tažením myši.')
            return
        f = oldphoto.of_shot(v.scene, shot)
        rest = [g for g in v.frames if not g.whole]
        v.sel = f.id
        self._stepped('Přidaná fotka', oldphoto.in_order([*rest, f], self.sheet.size), False)

    # ---------- kontrola nejistých ----------
    def accept_frame(self):
        """Uživatel žlutý rámeček schválil."""
        f = self.view.frame()
        if f is not None and f.doubt and self.view.put(replace(f, sides=(1.0,) * 4, whole=False), 'Rámeček schválený'):
            self.next_doubt()

    def next_doubt(self):
        """Další žlutý rámeček: nejdřív na tomhle skenu, potom na dalších."""
        s, v = self.sheet, self.view
        ids = [f.id for f in s.frames]
        after = ids.index(v.sel) + 1 if v.sel in ids else 0
        order = [f for f in s.frames[after:] if f in s.doubts] or [f for f in s.frames[:after] if f in s.doubts and f.id != v.sel]
        if order:
            v.select(order[0].id)
            return
        n = len(self.sheets)
        for k in range(1, n):
            q = self.sheets[(self.i + k) % n]
            if q.doubts:
                self.go(self.sheets.index(q))
                return
        if not s.doubts:
            self.say('Ke kontrole už nic nezbývá.')

    # ---------- nabídka pravého tlačítka ----------
    def _menu(self, where):
        v, m = self.view, QMenu(self)
        f, (x, y) = v.frame(), v.at
        over = f is not None and f.inside(x, y)
        if over:
            if f.on and f.doubt:
                m.addAction('Rámeček je v pořádku', self.accept_frame)
            m.addAction(icon('crop'), 'Přitáhnout k hranám\tH', self.snap)
            m.addSeparator()
            m.addAction(icon('rotl'), 'Výsledek otočit doleva\tL', lambda: self.turn(3))
            m.addAction(icon('rotr'), 'Výsledek otočit doprava\tR', lambda: self.turn(1))
            m.addAction('Výsledek otočit vzhůru nohama', lambda: self.turn(2))
            m.addSeparator()
            m.addAction('Přiblížit fotku', lambda: v.show_frame(f))
            m.addAction(icon('delete'), 'Smazat rámeček\tDelete', self.delete)
        else:
            m.addAction('Najít fotku v tomto místě', lambda: self._asked(x, y))
        m.addSeparator()
        m.addAction(icon('v_obdelnik'), 'Nový rámeček\tN', self.new_frame)
        every = m.addMenu('Všechny fotky na skenu')
        for text, by in (('Otočit doleva', 3), ('Otočit doprava', 1), ('Otočit vzhůru nohama', 2)):
            every.addAction(text, lambda by=by: self._stepped('Otočení všech fotek na skenu', tuple(g.turned(by) for g in v.frames), False))
        every.addSeparator()
        for text, on in (('Zaškrtnout k uložení', True), ('Odškrtnout', False)):
            every.addAction(text, lambda on=on: self._tick_all(on))
        m.addAction('Celý sken\tCtrl+0', v.fit)
        m.exec(where)

    def _tick_all(self, on):
        for f in self.sheet.frames:
            self.sheet.tick(f.id, on)
        self.view.set_frames(self.sheet.frames)
        self._changed()

    # ---------- náhled ----------
    def _look(self):
        f = self.view.frame()
        if f is None or self.pil is None:
            self.pair.show_pair(None, note='Vyberte rámeček: tady bude fotka PŘED a PO.' if self.pil is not None else '')
            return
        self.preview.ask((self.sheet, f, self.options()), self.pil, f, self.options())

    def _dragged(self, ghost):
        if ghost is None:
            self._look()
        elif min(ghost.size) > oldphoto.SMALL:
            self.preview.ask((self.sheet, ghost, None), self.pil, ghost, self.options(), quick=True)

    def _previewed(self, key, a, b, rim):
        s, f, opt = key
        if a is None:
            self.pair.show_pair(None, note=rim)
        elif s is self.sheet and (opt is None and self.view.ghost is not None or f == self.view.frame() and opt == self.options()):
            self.pair.show_pair(a, b, rim)

    # ---------- uložení ----------
    def save(self, every=False):
        if self.saving is not None:
            return
        sheets = [s for s in self.sheets if s.chosen] if every else [self.sheet] if self.sheet.chosen else []
        if not sheets or (every and not self._agree(sheets)):
            return
        opt, plan = self.options(), []
        for s in sheets:
            plan.append((s, [(i, f, self._earlier(s, f, opt)) for i, f in enumerate(s.frames, 1) if f.on]))
        n = sum(len(todo) for _, todo in plan)
        self.rec = self.win.rec(f'Digitalizace: {many(n, *FOTKA)} z ' + (sheets[0].name if len(sheets) == 1 else f'{len(sheets)} skenů'))
        self.rec.quiet = True
        self.out, self.wrong = [], []
        job = self.saving = SaveJob(self, plan, opt, self.rec, (self.sheet, self.pil) if self.pil is not None else None)
        job.step.connect(self._saving)
        job.saved.connect(self._one_saved)
        job.failed.connect(lambda s, text: self.wrong.append(f'{s.name}: {text}'))
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.btn_stop.setVisible(True)
        self.btn_show.setVisible(False)
        self._run(job, self._saved)
        self._refresh()

    def _agree(self, sheets):
        """Před uložením všeho se zeptá na rámečky, které si ještě nikdo neprohlédl."""
        n = sum(len(s.doubts) for s in sheets)
        if not n:
            return True
        box = QMessageBox(QMessageBox.Icon.Question, 'Uložit ze všech skenů',
                          f'Mezi rámečky je {many(n, "žlutý", "žluté", "žlutých")}: program si u nich není jistý okrajem fotky.', parent=self)
        box.setInformativeText('Sken se nemění, takže výřez jde i po uložení opravit a uložit znovu.')
        look = box.addButton('Prohlédnout žluté', QMessageBox.ButtonRole.RejectRole)
        go = box.addButton('Uložit všechny', QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(look)
        box.exec()
        if box.clickedButton() is look:
            self.next_doubt()
        return box.clickedButton() is go

    @staticmethod
    def _earlier(s, f, opt):
        """Soubor, ve kterém je dřívější podoba téže fotky a nikdo ho od té doby nezměnil: opravený výřez ho nahradí."""
        q = s.saved.get(f.id)
        if q is None or not q.path.lower().endswith('.' + oldphoto.FORMATY[opt.fmt][1]) or not q.mine():
            return ''
        return q.path if (os.path.basename(os.path.dirname(q.path)) == '_output') == opt.sub else ''

    def _saving(self, n, part, what):
        self.bar.setValue(round(1000 * (n + part) / max(1, self.saving.total)))
        self.say(f'Ukládá se {n + 1} z {self.saving.total} – {what}…')

    def _one_saved(self, s, f, path, again):
        self.out.append((s, path, again))
        s.done(f, path)
        self._mark(s)
        if s is self.sheet:
            self.view.set_frames(s.frames)
            self._refresh()

    def _saved(self):
        """Konec ukládání, i zastaveného: jeden krok Zpět pro všechno, co se uložilo."""
        job, self.saving = self.saving, None
        self.rec.commit()
        for s in dict.fromkeys(s for s, _, _ in self.out):
            names = [os.path.basename(p) for q, p, _ in self.out if q is s]
            activity.get().log('ulozeno', f'Digitalizace: {many(len(names), *FOTKA)} ze skenu {s.name}', s.entry.real, soubory=names,
                               uprava=job.opt.sila, format=job.opt.fmt)
        self.bar.setVisible(self.opening is not None)
        self.btn_stop.setVisible(False)
        self.btn_show.setVisible(bool(self.out))
        n, again = len(self.out), sum(a for _, _, a in self.out)
        text = f'Uloženo: {many(n, *FOTKA)}' + (f' ({again} místo dřívější podoby)' if again else '')
        if n:
            text += f' do {os.path.dirname(self.out[-1][1])}. Vrátí je Ctrl+Z v hlavním okně.'
        self._sums = ('Zastaveno. ' if job.stopped else '') + text
        self.hint()
        self.remember()
        self._refresh()
        self.win.status_msg(f'Uloženo {many(n, *FOTKA)} – Ctrl+Z vrátí')
        if self.wrong:
            QMessageBox.warning(self, 'Digitalizace', 'Některé fotky se nepodařilo uložit:\n\n' + '\n'.join(self.wrong[:12]))

    def stop(self):
        if self.saving is not None:
            self.saving.stop()
            self.say('Zastavuje se po rozdělané fotce…')

    def show_saved(self):
        """Zavře okno a v seznamu ukáže uložené fotky."""
        path = self.out[-1][1]
        self.close()
        self.win.navigate(os.path.dirname(path), select=path)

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
