"""Popis a datum (Shift+F2): fotka po fotce, velký náhled a pod ním políčka „Kdo a kde“ a „Kdy“. Enter zapíše a ukáže další.

Píše se přímo do souborů fotek (`core.popisfotky`), obraz se nemění. Zapisuje vlákno (`popisjob`), takže další fotka je hned, a každá
fotka je jeden krok Zpět. Dokud text není v souboru, drží ho okno: když zápis selže, zůstane u fotky a bez zeptání se nezahodí.
"""
import os
from collections import deque
from dataclasses import replace

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QMenu, QMessageBox, QProgressBar, QPushButton,
                               QToolButton, QVBoxLayout)

from ..core import meta, popis, popisfotky, xmpmeta
from ..core.vektor import many
from . import keys, popisjob, winsize
from .icons import icon
from .imageview import ImageView
from .popisline import Line, date_note

FOTEK = ('fotky', 'fotek', 'fotek')
CALM, WARN = 'color: palette(placeholder-text)', 'color: #b45309'


class Look(ImageView):
    """Fotka v okně: kolečko zvětšuje, tažení posouvá, dvojklik přepíná celou fotku a 100 %. Psaní v políčkách tím neskončí."""

    def __init__(self, keymap, parent):
        super().__init__(keymap, parent)
        self.wheel_mode = 'zoom'
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(140)

    def setFocus(self, *_):
        pass

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and ev.modifiers() == Qt.KeyboardModifier.NoModifier:
            super().mousePressEvent(ev)

    def mouseDoubleClickEvent(self, _ev):
        self.toggle_zoom()


class DescribeDialog(QDialog):
    def __init__(self, win, entries, at=0):
        super().__init__(win)
        self.win, self.s, self.entries, self.at = win, win.s, list(entries), at
        self.known, self.unsaved, self.last = {}, {}, {}         # cesta → co ve fotce je; cesta → (texty, proč se nezapsaly); minulá popsaná
        self.queue, self.job, self.rec, self.out = deque(), None, None, []
        self.mine, self.then = {}, None                          # záznam Zpět → jeho fotky; co se má stát, až se všechno zapíše
        self.reader, self.leaving, self._end = None, False, ''
        self.decoder = win.viewer.decoder
        self.setWindowTitle(f'Popis a datum – {many(len(self.entries), "fotka", "fotky", "fotek")}')
        self._build()
        winsize.fit(self, 1080, 800)
        self.layout().activate()                                 # náhled už zná svou velikost a fotka se pro ni hned zmenší
        self.decoder.done.connect(self._ready)
        self.finished.connect(self._over)
        self.show_at(at)
        self.who.into()
        self._start = QTimer(self, singleShot=True, interval=300, timeout=self._scan)      # nejdřív první fotka, potom popisy ostatních
        self._start.start()

    @property
    def entry(self):
        return self.entries[self.at]

    @property
    def sharing(self):
        """Doplňují se teď, nebo hned po rozdělaném zápisu, údaje ostatním fotkám?"""
        return any(spare for _todo, spare in self.queue) or (self.job is not None and self.job.spare)

    # ---------- stavba okna ----------
    def _build(self):
        lay, head, foot = QVBoxLayout(self), QHBoxLayout(), QHBoxLayout()
        self.title, self.count = winsize.PathLabel('', ''), QLabel()
        self.title.setStyleSheet('font-weight: bold')
        self.skip = QCheckBox('Přeskakovat popsané')
        self.skip.setToolTip('Enter a šipky vedou jen na fotky, které ještě nemají popis ani zapsané datum')
        head.addWidget(self.title, 1)
        for w in (self.count, self.skip, keys.help_button(self, 'describe')):
            head.addWidget(w)
        self.view = Look(self.win.keymap, self)
        self.status, self.bar = QLabel(), QProgressBar()
        self.status.setMinimumWidth(1)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.btn_prev, self.btn_next = QPushButton(icon('prev'), 'Předchozí'), QPushButton(icon('next'), 'Další')
        self.btn_again = QPushButton('Jako minule')
        self.btn_again.setToolTip('Do prázdných políček totéž, co má minulá popsaná fotka')
        self.btn_undo = QPushButton(icon('undo'), 'Vrátit zápis')
        self.btn_undo.setToolTip('Vrátí poslední zápis z tohoto okna a ukáže fotku, které se týkal')
        self.btn_stop, self.btn_close = QPushButton('Zastavit'), QPushButton('Zavřít')
        self.btn_stop.clicked.connect(self.stop)
        self.btn_close.clicked.connect(self.reject)
        for b in (self.btn_prev, self.btn_next, self.btn_again, self.btn_undo, self.btn_stop, self.btn_close):
            b.setAutoDefault(False)                              # Enter patří políčkům
        for w in (self.btn_prev, self.btn_next, self.btn_again):
            foot.addWidget(w)
        foot.addWidget(self.status, 1)
        for w in (self.bar, self.btn_stop, self.btn_undo, self.btn_close):
            foot.addWidget(w)
        lay.addLayout(head)
        lay.addWidget(self.view, 1)
        lay.addLayout(self._fields())
        lay.addLayout(foot)
        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.btn_next.clicked.connect(lambda: self.step(1))
        self.btn_again.clicked.connect(self.again)
        self.btn_undo.clicked.connect(self.undo)
        keys.attach(self, 'describe', {'prev': self.btn_prev, 'next': self.btn_next, 'again': self.btn_again, 'undo': self.btn_undo, 'redo': self.redo})

    def _fields(self):
        grid = QGridLayout()
        grid.setVerticalSpacing(3)
        self.who, self.when = Line('who', 'Zapíše se jako popis fotky.'), Line('when')
        self.fields = {'who': self.who, 'when': self.when}
        for line in self.fields.values():
            line.shares_undo = True
            line.learn(self.s)
            line.textChanged.connect(self._hint)
            line.left.connect(self.escape)
        self.who.onward.connect(self.when.into)
        self.when.onward.connect(lambda: self.step(1, self.who))
        self.btn_share = QToolButton()
        self.btn_share.setText('I ostatním')
        self.btn_share.setToolTip('Stejný popis nebo datum dostanou i ostatní fotky v tomto okně, kterým chybí')
        self.btn_share.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.btn_share)
        for text, what in (('Datum i ostatním fotkám', ('when',)), ('Popis i ostatním fotkám', ('who',)),
                           ('Popis i datum ostatním fotkám', ('who', 'when'))):
            menu.addAction(text, lambda what=what: self.share(*what))
        self.btn_share.setMenu(menu)
        self.about = QLabel()
        self.about.setTextFormat(Qt.TextFormat.PlainText)
        self.about.setMinimumWidth(1)                            # dlouhá věta nesmí roztáhnout okno
        grid.addWidget(QLabel('Kdo a kde:'), 0, 0)
        grid.addWidget(self.who, 0, 1, 1, 2)
        grid.addWidget(QLabel('Kdy:'), 1, 0)
        grid.addWidget(self.when, 1, 1)
        grid.addWidget(self.btn_share, 1, 2)
        grid.addWidget(self.about, 2, 1, 1, 2)
        grid.setColumnStretch(1, 1)
        return grid

    # ---------- fotka ----------
    def said(self, e):
        """Co je u fotky napsané (podle okna, i když se to ještě zapisuje)."""
        if e.vpath not in self.known:
            self.known[e.vpath] = popisfotky.read(e)
        return self.known[e.vpath]

    def show_at(self, i):
        self.at, self._end = i, ''
        e = self.entry
        said = self.said(e)
        texts = self.unsaved[e.vpath][0] if e.vpath in self.unsaved else {k: getattr(said, k) for k in self.fields}
        for key, line in self.fields.items():
            line.setText(texts[key])                             # setText: Ctrl+Z tu nevrátí text minulé fotky
            line.setCursorPosition(0)
        self.title.say(f'{i + 1} z {len(self.entries)}:  ', e.name)
        self.title.setToolTip(e.real)
        self._hint()
        self._count()
        self._buttons()
        size, r = self.view.view_size_px(), self.decoder.cached(e, 0)
        if r is None:
            self.view.set_image(None)                            # minulá fotka by vedle nových políček mátla
            self.view.set_message('Načítám…')
            self.decoder.request(e, 0, size, current=True)
        else:
            self._ready(r)
        for near in self.entries[i + 1:i + 2] + self.entries[max(0, i - 1):i]:
            self.decoder.request(near, 0, size, current=False)

    def _ready(self, r):
        if r.entry.vpath != self.entry.vpath or r.page:
            return
        self.view.set_image(None if r.error else r.qimg, r.fit)
        if r.error:
            self.view.set_message(f'{r.entry.name}\n{r.error}')

    def step(self, d, line=None):
        """Další nebo předchozí fotka. Co je napsané u téhle, se zapíše."""
        line = line or (self.when if self.when.hasFocus() else self.who)
        self.keep()
        i, skip = self.at + d, self.skip.isChecked()
        while skip and 0 <= i < len(self.entries) and not self.said(self.entries[i]).empty:
            i += d
        if 0 <= i < len(self.entries):
            self.show_at(i)
            line.into()
        else:
            self._end = ('To byla poslední' if d > 0 else 'Tohle je první') + (' nepopsaná' if skip else '') + ' fotka.'
            self.say()

    def say(self, text=''):
        self.status.setText(f'{text} {self._end}'.strip())
        self.status.setToolTip(self.status.text())

    # ---------- texty ----------
    def texts(self):
        return {k: popis.tidy(line.text()) for k, line in self.fields.items()}

    def typed(self):
        """Co je v políčkách jinak než ve fotce."""
        said = self.said(self.entry)
        return {k: v for k, v in self.texts().items() if v != getattr(said, k)}

    def _hint(self, *_):
        e, fail = self.entry, self.unsaved.get(self.entry.vpath)
        said = self.said(e)
        say, wrong = date_note(self.when.text())
        taken = meta.fmt_taken(said.camera)
        if taken and not wrong:
            say = f'{say.rstrip(".")}. Nahradí datum z fotoaparátu ({taken}).' if say else f'Datum z fotoaparátu: {taken}.'
        if not popisfotky.fits(e.real, self.s.get('tags.mode')):
            say += f' Zapíše se vedle fotky do {os.path.basename(xmpmeta.find_sidecar(e.real) or xmpmeta.sidecar(e.real))}.'
        elif not say:
            say = 'Enter zapíše popis přímo do fotky a ukáže další. Obraz se nezmění.'
        if fail:
            say, wrong = f'Nezapsalo se: {fail[1]}. {say}', True
        self.about.setText(say.strip())
        self.about.setToolTip(say.strip())
        self.about.setStyleSheet(WARN if wrong else CALM)
        self.btn_share.setEnabled(not self.sharing and len(self.entries) > 1 and any(self.texts().values()))

    def _count(self):
        n, bad = sum(not x.empty for x in self.known.values()), len(self.unsaved)
        self.count.setText(f'Popsáno: {n}' + (f'  ·  nezapsáno: {bad}' if bad else ''))
        self.count.setStyleSheet(WARN if bad else '')

    def _buttons(self):
        free = not self.sharing
        for w in (self.who, self.when, self.btn_again, self.btn_undo, self.btn_close, self.skip):
            w.setEnabled(free)
        self.btn_prev.setEnabled(free and self.at > 0)
        self.btn_next.setEnabled(free and self.at < len(self.entries) - 1)
        self.bar.setVisible(not free)
        self.btn_stop.setVisible(not free)

    def again(self):
        """F4: do prázdných políček totéž, co má minulá popsaná fotka. Datum z fotoaparátu má přednost."""
        said, now = self.said(self.entry), self.texts()
        put = {k: v for k, v in self.last.items() if v and not now[k] and not (k == 'when' and said.camera)}
        for k, v in put.items():
            self.fields[k].selectAll()
            self.fields[k].insert(v)
        if not put:
            self.say('Políčka už jsou vyplněná.' if all(now.values()) else 'Minulá fotka nemá co zopakovat.')

    def restore(self):
        """Do políček zpátky to, co je ve fotce. Ctrl+Z v políčku napsané ještě vrátí."""
        said = self.said(self.entry)
        for key, line in self.fields.items():
            if line.text() != getattr(said, key):
                line.selectAll()
                line.insert(getattr(said, key))
        self.unsaved.pop(self.entry.vpath, None)
        self._count()
        self._hint()

    def escape(self):
        """Esc: nejdřív vrátí, co ve fotce bylo, podruhé zavře okno."""
        if self.typed():
            self.restore()
            self.say('V políčkách je zase to, co má fotka.')
        else:
            self.reject()

    # ---------- zápis ----------
    def keep(self, again=True):
        """Co je v políčkách, jde do souboru. Text, který už jednou zapsat nešel, se s `again=False` znovu nezkouší."""
        now = self.texts()
        if any(now.values()):
            self.last = now
        for key, text in self.typed().items():
            if text:
                self.fields[key].learn(self.s, text)
        if again or self.unsaved.get(self.entry.vpath, ({}, ''))[0] != now:
            self._send(self.entry, now)

    def _send(self, e, texts):
        """Texty jedné fotky do fronty. Okno je od té chvíle bere jako zapsané; když zápis selže, `_one` je vrátí mezi nezapsané."""
        said = self.said(e)
        give = {k: v for k, v in texts.items() if v != getattr(said, k)}
        self.unsaved.pop(e.vpath, None)
        if give:
            self.known[e.vpath] = replace(said, **give, camera='' if give.get('when') else said.camera)
            self._write([(e, give)])

    def _write(self, todo, spare=False):
        self.queue.append((todo, spare))
        self._next()

    def _next(self):
        if self.job is not None:
            return
        if self.queue:
            todo, spare = self.queue.popleft()
            self.rec, self.out = self.win.rec('Popis a datum'), []
            job = self.job = popisjob.Writer(self, todo, spare, self.s.get('tags.mode'), self.s.get('tags.keep_mtime'), self.rec)
            job.one.connect(self._one)
            job.step.connect(self.bar.setValue)
            job.finished.connect(self._written)
            job.start()
        elif self.leaving:
            self.leaving = False
            self.reject()
        elif self.then is not None:
            then, self.then = self.then, None
            then()

    def _one(self, d):
        """Fotka je zapsaná, nebo to nešlo."""
        e, v = d.entry, d.entry.vpath
        self.out.append(d)
        if d.error:
            if not self.job.spare:
                self.unsaved[v] = ({k: getattr(self.known[v], k) for k in self.fields}, d.error)
            self.known[v] = popisfotky.read(e)
        elif not any(x is e for todo, _spare in self.queue for x, _give in todo):       # jinak už čeká novější text
            self.known[v] = d.said
        if d.inside is not None:
            self.win.tags_show(e, d.inside)

    def _written(self):
        """Konec zápisu, i zastaveného: jeden krok Zpět pro všechno, co se zapsalo."""
        job, step, done = self.job, self.rec.commit(), [d for d in self.out if d.files]
        self.job = None
        if step is not None:
            self.mine[step.id] = [d.entry for d in self.out if d.files or d.error]     # i napůl zapsaná (soubor ano, .xmp vedle ne)
        if job.spare:
            self._shared(job, len(done))
        elif done:
            side = os.path.basename(done[0].files[-1])
            self.say(f'Zapsáno: {done[0].entry.name}' + (f' (vedle do {side})' if side != done[0].entry.name else ''))
        job.deleteLater()
        self._count()
        self._hint()
        self._next()

    # ---------- ostatním ----------
    def share(self, *what):
        """Popis nebo datum téhle fotky dostanou i ostatní fotky v okně, kterým chybí."""
        self.keep()
        now = self.texts()
        give, others = {k: now[k] for k in what if now[k]}, [e for e in self.entries if e is not self.entry]
        if not give:
            self.say('Nejdřív je potřeba napsat ' + ('datum' if what == ('when',) else 'popis') + ' u téhle fotky.')
            return
        texts, whom = ' a '.join(f'„{v}“' for v in give.values()), many(len(others), 'další fotce', 'dalším fotkám', 'dalším fotkám')
        if QMessageBox.question(self, 'I ostatním fotkám', f'Zapsat {texts} i {whom}?\n\nFotky, které už popis nebo datum mají, se nezmění, '
                                'ani datum z fotoaparátu. Všechno naráz vrátí tlačítko Vrátit zápis nebo Ctrl+Z.'
                                ) == QMessageBox.StandardButton.Yes:
            self.bar.setRange(0, len(others))
            self.bar.setValue(0)
            self._write([(e, give) for e in others], True)
            self.say('Doplňují se ostatní fotky…')
            self._buttons()

    def _shared(self, job, n):
        wrong = [f'{d.entry.name}: {d.error}' for d in self.out if d.error]
        left = len(self.out) - n - len(wrong)
        self._buttons()
        self.who.setFocus()
        self.say(('Zastaveno. ' if job.stopped else '') + (f'Doplněno u {many(n, *FOTEK)}.' if n else 'Nic se nezměnilo.')
                 + (f' U {many(left, *FOTEK)} zůstalo, co tam už bylo.' if left else ''))
        if wrong:
            QMessageBox.warning(self, 'Popis a datum', f'Do {many(len(wrong), *FOTEK)} se zapsat nepodařilo:\n\n' + '\n'.join(wrong[:12]))

    def stop(self):
        if self.job is not None:
            self.job.stopped = True
            self.say('Zastavuje se…')

    # ---------- Zpět ----------
    def undo(self):
        self._travel(True)

    def redo(self):
        self._travel(False)

    def _travel(self, back):
        """Vrátí nebo zopakuje poslední zápis z tohoto okna. Rozepsaný text má přednost, ten se jen vrátí do políček."""
        if self.job is not None or self.queue:
            self.then = lambda: self._travel(back)
            return
        if self.typed():
            if back:
                self.restore()
            return
        j = self.win.journal
        step = (j.last_done() if back else j.first_undone()) if j is not None else None
        if step is None or step.id not in self.mine:
            self.say('Historie změn je vypnutá v Nastavení.' if j is None else 'Není co vrátit.' if back else 'Není co zopakovat.')
            return
        if not self.win.journal_do(back, step, self):
            return
        mine = self.mine[step.id]
        for e in mine:
            self.known.pop(e.vpath, None)
        self.show_at(self.entries.index(mine[0]) if len(mine) == 1 else self.at)
        self._scan()
        self.say(('Vráceno: ' if back else 'Znovu zapsáno: ') + (mine[0].name if len(mine) == 1 else many(len(mine), 'fotka', 'fotky', 'fotek')))

    # ---------- co je popsané ----------
    def _scan(self):
        """Vlákno přečte popisy fotek, u kterých je okno ještě nezná."""
        self._halt()
        todo = [e for e in self.entries[self.at:] + self.entries[:self.at] if e.vpath not in self.known]
        if todo:
            self.reader = popisjob.Reader(self, todo)
            self.reader.found.connect(self._learn)
            self.reader.start(popisjob.Reader.Priority.LowPriority)

    def _learn(self, reader, found):
        if reader is self.reader:                                # starší čtení už neplatí
            for vpath, said in found.items():
                self.known.setdefault(vpath, said)               # co okno mezitím samo zapsalo, je novější
            self._count()

    def _halt(self):
        reader, self.reader = self.reader, None
        if reader is not None:
            reader.stopped = True
            reader.wait()

    # ---------- konec ----------
    def reject(self):
        """Zavření okna jakkoli. Co je napsané, se nejdřív zapíše; co zapsat nešlo, se bez zeptání nezahodí."""
        if self.sharing:
            self.say('Ostatní fotky se ještě doplňují. Zavřít jde potom, nebo hned po Zastavit.')
            return
        self.keep(again=False)
        if self.job is not None or self.queue:
            self.leaving = True
            self.say('Dopisuje se…')
        elif not self.unsaved or self._drop():
            super().reject()

    def _drop(self):
        """Zavřít, i když se něco nezapsalo? Napsaný text by se tím ztratil."""
        lines = [f'{os.path.basename(v)}: {why}' for v, (_texts, why) in self.unsaved.items()]
        box = QMessageBox(QMessageBox.Icon.Warning, 'Popis a datum',
                          f'Do {many(len(lines), *FOTEK)} se popis nepodařilo zapsat. Zavřením okna by se napsaný text ztratil.', parent=self)
        box.setInformativeText('\n'.join(lines[:8]))
        again, back = box.addButton('Zkusit znovu', QMessageBox.ButtonRole.AcceptRole), box.addButton('Zpátky k fotce', QMessageBox.ButtonRole.RejectRole)
        drop = box.addButton('Zavřít bez zápisu', QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(again)
        box.setEscapeButton(back)
        box.exec()
        bad = [e for e in self.entries if e.vpath in self.unsaved]
        if box.clickedButton() is again:
            self.leaving = True
            for e in bad:
                self._send(e, self.unsaved[e.vpath][0])
            self._next()                                         # text mezitím ve fotce už je: není co psát a okno se zavře
        elif box.clickedButton() is not drop:
            self.show_at(self.entries.index(bad[0]))
            self.who.into()
        return box.clickedButton() is drop

    def _over(self, _code):
        self._start.stop()
        self.decoder.done.disconnect(self._ready)
        self._halt()
        self.view.set_image(None)                                # velká fotka by v paměti zůstala, dokud žije hlavní okno
