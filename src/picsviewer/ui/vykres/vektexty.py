"""Karta Texty: přepis popisků, které jsou po převodu zatím jen obrysem písma z předlohy.

OCR-boy je přečte na pozadí (listy skládá `core/vekcteni`, ze šesti čtení vybírá `core/vekshoda`) a na plátně je vidět, který se právě
čte. Na čem se čtení shodnou, to se zapíše jako jeden vratný krok. Zbytek se schvaluje po jednom jako Najít a nahradit ve Wordu:
obrázek předlohy, návrh, Enter. Stejně jde popisky psát i ručně, bez OCR-boye.
"""
import os
from dataclasses import replace
from itertools import zip_longest

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPen, QPixmap, QPolygonF, QTextCursor
from PySide6.QtWidgets import (QGridLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QProgressBar, QPushButton,
                               QTextEdit, QVBoxLayout, QWidget)

from ...core import activity, ocrboy, vekcteni, vekgeo as geo, vekshoda, vfs
from ...core.vektor import many
from ..cteni.ocrjob import CTENO, HOTOVO, OcrJob
from ..cteni.ocrrun import pick_program
from ..theme import CERVENA, FIALA, MODRA, ORANZ, SEDA, ZELENA, ZLUTA
from ..thumbloader import pil_to_qimage
from .vekcanvas import label
from .vekjob import Work, copy_of, text_sheets
from .vekpaint import fit_text
from .vekpanels import buttons

NAVOD = ('Popisky jsou zatím obrysy z předlohy. Přečte je OCR-boy, nebo je jde psát ručně: nahoře je předloha, Enter text zapíše a skočí '
         'na další.')
KOLA = {'predloha': 'předloha', 'ostre': 'doostřená předloha', 'obrys': 'obrysy písmen'}
# stav → (značka v seznamu, barva textu, barva a tloušťka rámečku na plátně, vysvětlení)
STAVY = {'ceka': ('·', '#808080', ZLUTA, 1.4, 'Zatím nepřečteno.'), 'sporny': ('?', '#000000', ORANZ, 2.4, ''),
         'zapsany': ('✔', '#2a7a3a', ZELENA, 1.2, 'Čtení se shodla, text je zapsaný.'),
         'schvaleny': ('✔', '#7a3cb4', FIALA, 1.2, 'Schváleno.'), 'nechany': ('–', '#808080', SEDA, 1.2, 'Zůstane obrysem z předlohy.')}


class Field(QPlainTextEdit):
    """Políčko s textem popisku: Enter schválí, šipky jdou na sousední popisek, výška roste s textem."""
    entered, back = Signal(), Signal()
    stepped = Signal(int)

    def __init__(self):
        super().__init__()
        f = self.font()
        f.setPointSizeF(f.pointSizeF() + 3)
        self.setFont(f)
        self.setTabChangesFocus(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setToolTip('Enter schválí text tak, jak je tady napsaný, a skočí na další')
        self.textChanged.connect(self._fit)
        self._fit()

    def text(self):
        return '\n'.join(filter(None, (' '.join(r.split()) for r in self.toPlainText().split('\n'))))

    def _fit(self):
        rows = min(5, max(1, round(self.document().size().height())))
        self.setFixedHeight(int(rows * self.fontMetrics().lineSpacing() + 2 * (self.frameWidth() + self.document().documentMargin()) + 2))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def mark(self, spots):
        """Zvýrazní místa [(začátek, konec)], na kterých se čtení liší."""
        out = []
        for a, b in spots:
            e = QTextEdit.ExtraSelection()
            e.cursor = QTextCursor(self.document())
            e.cursor.setPosition(a)
            e.cursor.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
            e.format.setBackground(QColor('#fff27a'))
            out.append(e)
        self.setExtraSelections(out)

    def pick(self, a, b):
        q = self.textCursor()
        q.setPosition(a)
        q.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(q)

    def keyPressEvent(self, ev):
        k, plain = ev.key(), not ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and plain:
            self.entered.emit()
        elif k in (Qt.Key.Key_Up, Qt.Key.Key_Down) and plain and self.document().size().height() < 2:
            self.stepped.emit(1 if k == Qt.Key.Key_Down else -1)
        elif ev.matches(QKeySequence.StandardKey.Undo) and not self.document().isUndoAvailable():
            self.back.emit()                                     # tady není co vracet: vrátit poslední schválení
        else:
            super().keyPressEvent(ev)


class TextsPanel(QWidget):
    def __init__(self, dlg):
        super().__init__()
        self.dlg, self.c, self.win = dlg, dlg.canvas, dlg.win
        self.labels, self.order, self.first = {}, [], set()       # popisky ve výkresu, pořadí v seznamu, sporné nahoře
        self.reads, self.left, self.mine = {}, set(), set()       # {obrys: (kresba obrysu, čtení)}, nechané, schválené uživatelem
        self.cut, self.busy, self._own = 0, False, False
        self.work = self.job = None
        self.folder, self.pages, self.places, self.base = '', [], [], {}
        self.seen, self.heard_of, self.now = {}, {}, 0            # při čtení: kolikrát přečtený, poslední text, právě čtený
        self._rows, self._strips = [], (None, None)
        self._build()
        self.c.changed.connect(self.sync)

    # ---------- stavba ----------
    def _build(self):
        lay = QVBoxLayout(self)
        self.title = QLabel()
        f = self.title.font()
        f.setPointSizeF(f.pointSizeF() + 1)
        f.setBold(True)
        self.title.setFont(f)
        self.info = QLabel(NAVOD)
        for w in (self.title, self.info):
            w.setWordWrap(True)
            lay.addWidget(w)
        self.btn_read, self.btn_pick, self.btn_stop = buttons(
            lay, ('Přečíst přes OCR-boy', 'Přečte všechny popisky, které ještě nejsou přepsané. Výsledek jde vrátit jedním Zpět.', self.read),
            ('Kde je OCR-boy…', 'Ukázat soubor OCRboy-cli.exe nebo nastroj.json', self._pick),
            ('Zastavit čtení', 'Nic se nezapíše', self.cancel))
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setMinimumHeight(58)
        self.picture.setStyleSheet('background: white; border: 1px solid #808080')
        lay.addWidget(self.picture)
        self.heard = QLabel()                                    # co právě čtou motory
        self.heard.setWordWrap(True)
        lay.addWidget(self.heard)
        self.box = QWidget()
        box = QVBoxLayout(self.box)
        box.setContentsMargins(0, 0, 0, 0)
        self.field = Field()
        self.field.entered.connect(self.approve)
        self.field.stepped.connect(lambda d: self.step(d, every=True))
        self.field.back.connect(self.undo)
        self.field.textChanged.connect(self._offer)
        box.addWidget(self.field)
        grid, self.choices = QGridLayout(), []
        for i in range(4):
            b = QPushButton()
            b.setAutoDefault(False)
            keep = b.sizePolicy()
            keep.setRetainSizeWhenHidden(True)                   # řádky pod nabídkou neposkakují
            keep.setHorizontalPolicy(keep.Policy.Ignored)
            b.setSizePolicy(keep)
            b.clicked.connect(lambda _c=False, b=b: self._use(b.property('text_')))
            self.choices.append(b)
            grid.addWidget(b, i // 2, i % 2)
        box.addLayout(grid)
        self.btn_ok, self.btn_leave = buttons(
            box, ('Schválit (Enter)', 'Zapíše text do výkresu na místo obrysu a jde na další', self.approve),
            ('Nechat obrys', 'Popisek zůstane tak, jak je v předloze; přepsaný se na předlohu vrátí', self.leave))
        self.btn_prev, self.btn_next, self.btn_more = buttons(
            box, ('◀', 'Předchozí ke kontrole (Shift+F3)', lambda: self.step(-1)), ('▶', 'Další ke kontrole (F3)', self.step),
            ('Hromadně ▾', 'Schválit nebo nechat všechny zbývající najednou', self._more))
        self.why = QLabel()
        self.why.setWordWrap(True)
        self.why.setStyleSheet('color: #505050')
        box.addWidget(self.why)
        lay.addWidget(self.box)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.itemClicked.connect(lambda it: self.select(it.data(Qt.ItemDataRole.UserRole)))
        lay.addWidget(self.list, 1)
        self.btn_pick.setVisible(False)
        self.show_busy(False)

    def show_busy(self, on):
        """Při čtení je místo schvalování vidět průběh."""
        self.busy = on
        for w in (self.bar, self.btn_stop, self.heard):
            w.setVisible(on)
        for w in (self.box, self.btn_read):
            w.setVisible(not on)
        self._frames()

    # ---------- stav ----------
    def sync(self):
        """Srovná seznam s výkresem (po každé změně, i po Zpět)."""
        self.labels = vekcteni.labels(self.c.d)
        self.order = sorted(self.labels, key=lambda cut: cut not in self.first)      # řazení je stabilní: sporné nahoru, jinak pořadí čtení
        rows = [(cut, self.state(cut), self.text(cut)) for cut in self.order]
        if [r[0] for r in rows] != [r[0] for r in self._rows]:
            self.list.clear()
            for _ in rows:
                self.list.addItem(QListWidgetItem())
            self._rows = [None] * len(rows)
        for i, row in enumerate(rows):
            if row != self._rows[i]:
                cut, state, text = row
                mark, color, *_, why = STAVY[state]
                it = self.list.item(i)
                it.setText(f'{mark}  {text or "(zatím nepřečteno)"}')
                it.setForeground(QColor(color))
                it.setToolTip(why or self._why(cut))
                it.setData(Qt.ItemDataRole.UserRole, cut)
        self._rows = rows
        left, n = len(self.todo()), len(rows)
        if not self.busy:
            waits = sum(s == 'ceka' for _c, s, _t in rows)
            self.title.setText('Všechny popisky jsou vyřešené.' if not left else f'Nepřepsaných popisků: {left} z {n}' if waits == left
                               else f'Ke kontrole zbývá {left} z {n}')
        self.btn_read.setEnabled(any(not s.text for q in self.labels.values() for s in q))
        self.box.setEnabled(bool(n))
        if self.cut and self.cut not in self.labels:
            self.cut = 0
        self._frames()

    def reading(self, cut):
        """Čtení popisku, nebo None. Po novém rozpoznání patří stejné číslo jinému obrysu, proto se porovnává i kresba."""
        polys, r = self.reads.get(cut, (None, None))
        return r if polys is not None and self.c.d.cuts.get(cut) is polys else None

    def state(self, cut):
        shapes, r = self.labels[cut], self.reading(cut)
        if all(s.text for s in shapes):
            same = r is not None and cut not in self.mine and all(s.text == r.text for s in shapes)
            return 'zapsany' if same else 'schvaleny'
        return 'nechany' if cut in self.left else 'sporny' if r is not None else 'ceka'

    def text(self, cut):
        if self.busy and cut in self.heard_of:
            return self.heard_of[cut]
        r = self.reading(cut)
        return next((s.text for s in self.labels[cut] if s.text), r.text if r is not None else '')

    def todo(self):
        return [cut for cut in self.order if self.state(cut) in ('sporny', 'ceka')]

    def _why(self, cut):
        r, state = self.reading(cut), self.state(cut)
        return STAVY[state][-1] or (r.why[:1].upper() + r.why[1:] + '.' if r is not None and r.why else 'Čeká na schválení.')

    # ---------- čtení ----------
    def _pick(self):
        if pick_program(self, self.win):
            self.btn_pick.setVisible(False)
            self.info.setText(NAVOD)
            self.read()

    def read(self, cmd=None):
        """Přečte přes OCR-boy všechno, co ještě není přepsané."""
        d = self.c.d
        cuts = vekcteni.waiting(d)
        if self.busy or not cuts:
            return False
        if cmd is None:
            cmd, why = ocrboy.find(self.win.s.get('files.ocrboy'))
            if cmd is None:
                self.info.setText(f'{why} Popisky jde i bez něj psát ručně do políčka.')
                self.btn_pick.setVisible(True)
                return False
        self.cmd, self.base, self.seen, self.heard_of, self.now = cmd, dict(d.cuts), dict.fromkeys(cuts, 0), {}, 0
        self.c.select([])                                         # úchopy by překrývaly rámečky
        self.c.fit()                                              # celý výkres, ať je vidět, kde se čte
        self.folder = self.win.paths.temp_dir('popisky')
        path, q, image = os.path.join(self.folder, 'popisky.tif'), copy_of(d), self.dlg.pil
        self.title.setText(f'Čte se {many(len(cuts), "popisek", "popisky", "popisků")}…')
        self.info.setText('Popisky se skládají pod sebe na čistý list…')
        self.heard.clear()
        self.bar.setRange(0, 0)
        self.show_busy(True)
        self.work = Work(self, lambda say: text_sheets(q, cuts, image, path, say))
        self.work.done.connect(self._composed)
        self.work.start()
        return True

    def _composed(self, out):
        self._drop_work()
        if isinstance(out, Exception) or not out[0]:
            self._end(f'Popisky se nepodařilo připravit: {out}' if isinstance(out, Exception) else 'Není co číst.')
            return
        self.pages, self.places = out
        self.job = OcrJob(self, vfs.entry_for(os.path.join(self.folder, 'popisky.tif')), os.path.join(self.folder, 'cteni'), quiet=True)
        self.job.changed.connect(self._live)
        self.job.ended.connect(self._read)
        self.info.setText('Spouští se OCR-boy. Každý popisek přečtou dva motory třikrát: z předlohy, z doostřené předlohy a z obrysů písmen.')
        self.job.start(self.cmd, 'plny', self.win.s.get('ocr.nazorne'))

    def _place(self, page, box):
        """Popisek, který leží na řádku `box` strany `page`."""
        k = self.pages[page].width / (self.job.img_w or self.pages[page].width)
        y = (box[1] + box[3]) / 2 * k
        return min((p for p in self.places if p.page == page), key=lambda p: abs((p.y0 + p.y1) / 2 - y), default=None)

    def _live(self):
        """Kde čtení je: na plátně rámečky, tady řádek, který se čte, a co v něm motory vidí."""
        j, n = self.job, len(self.pages)
        page = min(j.page_no, n) - 1
        rows = [self._place(page, b) for b in j.lines]
        if not rows:
            return
        for p, st, texts in zip(rows, j.lstate, j.ltext):
            if p is not None and st >= (HOTOVO if j.animate else CTENO):
                self.seen[p.cut] = max(self.seen.get(p.cut, 0), page + 1)
            if p is not None and any(texts):
                self.heard_of[p.cut] = texts[1] or texts[0]
        self.sync()
        self.bar.setRange(0, 100)
        done = sum((s >= CTENO) + (s >= HOTOVO) for s in j.lstate) / (2 * len(rows))      # přečtený prvním motorem = půl práce
        self.bar.setValue(int(100 * (page + done) / n))
        p = rows[j.now] if 0 <= j.now < len(rows) else None
        if p is not None:
            self.now = p.cut
            self.info.setText(f'{page + 1}. kolo z {n}: {KOLA[p.source]}. Žlutě čeká, červeně se čte, modře přečteno, zeleně hotovo.')
            self._show(vekcteni.row(self.pages[p.page], p, self._wide()))
            self.heard.setText(f'1. motor:  {j.reads[0]}\n2. motor:  {j.reads[1]}')
        self.c.update()

    def _read(self):
        j = self.job
        if j.state != 'hotovo':
            self._end(f'Čtení se nepovedlo: {j.error}' if j.state == 'chyba' else 'Čtení je zastavené, nic se nezapsalo.')
            return
        d, places, pages, sizes = copy_of(self.c.d), self.places, j.pages, [p.size for p in self.pages]
        d.cuts = self.base
        self.work = Work(self, lambda _say: vekshoda.gather(d, places, pages, sizes))
        self.work.done.connect(self._voted)
        self.work.start()

    def _voted(self, found):
        """Jistá čtení se zapíšou jedním krokem, ostatní čekají na schválení."""
        self._drop_work()
        if isinstance(found, Exception):
            self._end(f'Čtení se nepodařilo vyhodnotit: {found}')
            return
        self.reads.update({cut: (self.base[cut], r) for cut, r in found.items()})
        self.labels = vekcteni.labels(self.c.d)
        sure = {cut: r.text for cut, r in found.items() if r.sure and self.reading(cut) is r and cut not in self.left
                and not any(s.text for s in self.labels.get(cut, ()))}
        self.first = {cut for cut in found if cut not in sure}
        self._end('')
        n = self._write(sure, f'Přepsané popisky přes OCR-boy ({len(sure)})')
        self.sync()
        left = self.todo()
        activity.get().log('ocr', f'Výkres: OCR-boy přepsal popisků {len(sure)}, ke kontrole {len(left)}', self.dlg.source or self.dlg.name)
        self.info.setText(f'Samo zapsáno: {len(sure)}, tam se čtení shodla (vrátí je jedno Zpět). Ke schválení: {len(left)}.' if n
                          else 'Na žádném popisku se čtení dost neshodla, všechny jsou ke schválení.')
        self.c.said.emit(f'OCR-boy přepsal {len(sure)} z {len(found)} popisků, ke kontrole zbývá {len(left)}.')
        if left:
            self.select(left[0])
        else:
            self._refresh()

    def _end(self, text):
        """Konec čtení, ať dopadlo jakkoli: dočasné soubory pryč, zase schvalování."""
        self._drop_work()
        if self.job is not None:
            job, self.job = self.job, None
            job.blockSignals(True)
            job.cancel()
            job.cleanup()
            job.deleteLater()
        if self.folder:
            self.win.paths.free_temp(self.folder)
        self.folder, self.pages, self.places, self.now = '', [], [], 0
        self.show_busy(False)
        if text:
            self.info.setText(text)
        self.sync()
        self._refresh()

    def _drop_work(self):
        if self.work is not None:
            self.work.stopped = True
            self.work.wait(15000)
            self.work.deleteLater()
            self.work = None

    def cancel(self):
        if self.busy:
            self._end('Čtení je zastavené, nic se nezapsalo.')

    # ---------- schvalování ----------
    def open(self, d=0):
        """Tlačítko Přepsat texty: první popisek, který čeká. F3 a Shift+F3 (`d` = 1, −1): další a předchozí."""
        if not self.order:
            return
        here, left = self.dlg.tabs.currentWidget() is self, self.todo()
        self.dlg.tabs.setCurrentWidget(self)
        if d and here:
            self.step(d)
        elif not self.busy:
            self.select(self.cut if self.cut in left else left[0] if left else self.order[0])

    def select(self, cut, look=True):
        """Popisek ke kontrole: vpravo obrázek a návrh, na plátně se ukáže zblízka."""
        if self.busy or cut not in self.labels:
            return
        self.cut = cut
        if look:
            self._own = True
            self.c.look_at(self.labels[cut][0])
            self.c.select([s.id for s in self.labels[cut]])
            self._own = False
        self._refresh()
        text = self.field.toPlainText()
        r = self.reading(cut)
        spots = vekshoda.spots(text, r.others) if r is not None and len(text) > 24 else ()
        if spots:                                                # dlouhý popisek: rovnou na první sporné slovo
            self.field.pick(*spots[0][:2])
        else:
            self.field.selectAll()
        if look:
            self.field.setFocus()

    def take(self):
        """Klik na popisek ve výkresu ho otevře tady. Vrací, jestli výběr na tuhle kartu patří."""
        cuts = {self.c.d.shapes[i].cut if self.c.d.shapes[i].kind == 'text' else 0 for i in self.c.sel}
        if not self._own and len(cuts) == 1 and self.labels.keys() >= cuts:
            self.select(*cuts, look=False)
        return self._own or bool(cuts) and self.labels.keys() >= cuts

    def _refresh(self):
        """Obrázek, políčko a důvod podle vybraného popisku."""
        on = self.cut in self.labels and not self.busy
        for w in (self.field, self.btn_ok, self.btn_leave):
            w.setEnabled(on)
        if not on:
            self.picture.clear()
            self.field.clear()
            self.why.clear()
            return
        self.field.setPlainText(self.text(self.cut))
        d, image = self.c.d, self.dlg.pil
        if self._strips[0] is not d.cuts:                        # výkres nebo předloha se vyměnily
            self._strips = d.cuts, vekcteni.Strips(copy_of(d), image)
        pic = self._strips[1].view(self.cut, self._wide())
        self._show(pic if pic.height < 150 else self._strips[1].view(self.cut, self._wide(), 14))
        self.why.setText(self._why(self.cut))
        self.list.setCurrentRow(self.order.index(self.cut))

    def _wide(self):
        return max(200, self.picture.width() - 12)

    def _show(self, pil):
        self.picture.setPixmap(QPixmap.fromImage(pil_to_qimage(pil)))

    def _offer(self):
        """Nabídka jiných čtení a zvýraznění míst, kde se liší od toho, co je právě v políčku."""
        text, r = self.field.toPlainText(), self.reading(self.cut)
        others = [t for t in (r.text, *r.others) if t and t != text] if r is not None else []
        self.field.mark([s[:2] for s in vekshoda.spots(text, others)] if len(text) > 24 else [])
        for b, q in zip_longest(self.choices, vekshoda.offers(text, others)[:len(self.choices)]):
            b.setVisible(q is not None)
            if q is not None:
                b.setText(b.fontMetrics().elidedText(q[0], Qt.TextElideMode.ElideMiddle, max(60, b.width() - 14)).replace('&', '&&'))
                b.setToolTip(q[0])
                b.setProperty('text_', q[1])

    def _use(self, text):
        self.field.selectAll()
        self.field.insertPlainText(text)                         # na rozdíl od setPlainText jde vrátit v políčku
        self.field.setFocus()

    def _write(self, texts, title):
        """Texty {obrys: text} do výkresu jako jeden vratný krok, i do kopií téhož popisku. Vrací počet změněných tvarů."""
        new, home = {}, self.c.d.origin_cuts()
        for cut, text in texts.items():
            for s in self.labels.get(cut, ()):
                first = replace(home[cut], id=s.id) if cut in home else s
                if not s.text or s.text != text and s == fit_text(first, s.text):
                    new[s.id] = fit_text(s if not s.text else first, text)               # místo obrysu, na šířku předlohy
                elif s.text != text:
                    new[s.id] = replace(s, text=text)                                    # mezitím posunutý nebo jinak velký
        if new:
            self.c.do(title, new)
        return len(new)

    def approve(self):
        text = self.field.text()
        if self.cut in self.labels and text:
            self.mine.add(self.cut)
            self.left.discard(self.cut)
            if not self._write({self.cut: text}, f'Přepsaný text: {text[:30]}'):
                self.sync()
        self.step()

    def leave(self):
        if self.cut not in self.labels:
            return
        self.left.add(self.cut)
        self.mine.discard(self.cut)
        home = self.c.d.origin_cuts()
        back = {s.id: replace(home[self.cut], id=s.id) for s in self.labels[self.cut] if s.text and self.cut in home}
        if back:
            self.c.do('Text zpět na písmo z předlohy', back)
        else:
            self.sync()
        self.step()

    def step(self, d=1, every=False):
        """Další (předchozí) popisek ke kontrole; s `every` prostě sousední v seznamu."""
        rows, todo = self.order, self.order if every else self.todo()
        if not rows or self.busy:
            return
        if not todo:
            self._refresh()
            self.c.said.emit('Všechny popisky jsou vyřešené. Výkres uloží Ctrl+S.')
            return
        at = rows.index(self.cut) if self.cut in rows else -1 if d > 0 else len(rows)
        self.select(min(todo, key=lambda cut: (d * (rows.index(cut) - at) - 1) % len(rows)))

    def undo(self):
        """Ctrl+Z v prázdném políčku: vrátí poslední krok výkresu a ukáže popisek, kterého se týkal."""
        before = {cut: self.state(cut) for cut in self.labels}
        self.c.undo()
        back = [cut for cut in self.order if before.get(cut) != self.state(cut)]
        self.mine -= {cut for cut in back if self.state(cut) == 'sporny'}
        if back:
            self.select(back[0])

    def _more(self):
        ready = {cut: self.text(cut) for cut in self.todo() if self.text(cut)}
        m = QMenu(self)
        m.addAction(f'Schválit všechny zbývající návrhy: {len(ready)}', lambda: self.approve_all(ready)).setEnabled(bool(ready))
        m.addAction(f'Nechat zbývající jako obrysy: {len(self.todo())}', self.leave_all).setEnabled(bool(self.todo()))
        m.exec(self.btn_more.mapToGlobal(self.btn_more.rect().bottomLeft()))

    def approve_all(self, texts):
        self.mine |= set(texts)
        self._write(texts, f'Schválené návrhy najednou ({len(texts)})')
        self.step()

    def leave_all(self):
        self.left |= set(self.todo())
        self.sync()
        self.step()

    # ---------- plátno ----------
    def showEvent(self, ev):
        super().showEvent(ev)
        self._frames()
        self._refresh()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self._frames()

    def _frames(self):
        """Rámečky na plátně jen při čtení a dokud je karta vidět; převod na čáry si tam kreslí svoje."""
        if self.dlg.job is None:
            self.c.live = self._paint if self.busy or self.isVisible() else None
            self.c.update()

    def _paint(self, p, px):
        p.setBrush(Qt.BrushStyle.NoBrush)
        for cut, shapes in self.labels.items():
            _mark, _color, color, wide, _why = STAVY[self.state(cut)]
            if self.busy:
                n = self.seen.get(cut)
                if n is None:
                    continue
                color, wide = (CERVENA, 3) if cut == self.now else (ZLUTA, 1.4) if not n else (ZELENA, 1.8) if n >= len(self.pages) else (MODRA, 1.8)
            p.setPen(QPen(color, wide * px))
            for s in shapes:
                box = self._frame(s, 4 * px)
                p.drawPolygon(box)
                if self.busy and cut == self.now and self.job is not None and any(self.job.reads):
                    at = self.c.to_view(*min((q.x(), q.y()) for q in box)) + QPointF(0, -8)
                    p.save()
                    p.resetTransform()
                    label(p, at, self.job.reads[1] or self.job.reads[0], CERVENA)
                    p.restore()

    @staticmethod
    def _frame(s, m):
        """Rámeček textu o kousek větší než písmo."""
        q = [QPointF(*c) for c in geo.text_box(s)]
        u, v = q[1] - q[0], q[3] - q[0]
        u, v = (e * (m / max(1e-6, (e.x() ** 2 + e.y() ** 2) ** .5)) for e in (u, v))
        return QPolygonF([q[0] - u - v, q[1] + u - v, q[2] + u + v, q[3] - u + v])

    def stop(self):
        """Zavření okna nebo nové rozpoznání: čtení skončí a dočasné soubory zmizí."""
        if self.busy or self.folder:
            self._end('')
