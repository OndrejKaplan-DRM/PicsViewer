"""Kontrola sporných slov: jedno po druhém jako Najít/Nahradit ve Wordu, návrhy jiných čtení, schválení stejných.

Enter schválí slovo tak, jak je v políčku, a skočí na další; F3 / Shift+F3 další a předchozí; Ctrl+Enter schválí všechna
stejně přečtená. Kliknutím do obrázku jde opravit i slovo, které program za sporné nepovažuje.
"""
import html
import re

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import (QColor, QKeySequence, QPixmap, QShortcut, QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat,
                           QTextCursor, QTextOption)
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPushButton, QSplitter, QTextEdit, QVBoxLayout, QWidget)

from ...core import imageio, ocrexport, ocrmodel
from .. import theme
from ..thumbloader import pil_to_qimage


def align_tables(edit):
    """Řádky tabulek (buňky oddělené tabulátorem) se nezalamují a sloupce stojí pod sebou; ostatní text se zalamuje dál."""
    m, block, rows = edit.fontMetrics(), edit.document().begin(), []
    while True:
        cells = block.text().split('\t') if block.isValid() else []
        if len(cells) > 1:
            rows.append((block, [m.horizontalAdvance(c) for c in cells]))
        elif rows:                                               # konec tabulky
            fmt, at, tabs = QTextBlockFormat(), 0, []
            for i in range(max(len(w) for _b, w in rows) - 1):
                at += max(w[i] for _b, w in rows if i < len(w)) + 14
                tabs.append(QTextOption.Tab(at, QTextOption.TabType.LeftTab))
            fmt.setTabPositions(tabs)
            fmt.setNonBreakableLines(True)
            c = QTextCursor(rows[0][0])
            c.setPosition(rows[-1][0].position(), QTextCursor.MoveMode.KeepAnchor)
            c.mergeBlockFormat(fmt)
            rows = []
        if not block.isValid():
            return
        block = block.next()


class _Marks(QSyntaxHighlighter):
    def highlightBlock(self, text):
        f = QTextCharFormat()
        f.setBackground(QColor('#fff27a'))
        for m in re.finditer(r'\[\?[^\]]*\]', text):
            self.setFormat(m.start(), m.end() - m.start(), f)


class ReviewPanel(QWidget):
    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.job = None
        self.disp, self.word, self.page_no = [], None, 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 0, 0)
        nav = QHBoxLayout()
        self.lbl_left = QLabel('')
        f = self.lbl_left.font()
        f.setPointSizeF(f.pointSizeF() + 2)
        f.setBold(True)
        self.lbl_left.setFont(f)
        nav.addWidget(self.lbl_left, 1)
        self.btn_pp, self.btn_pn, self.lbl_page = QPushButton('◀'), QPushButton('▶'), QLabel('')
        self.btn_pp.clicked.connect(lambda: self.show_page(self.page_no - 1))
        self.btn_pn.clicked.connect(lambda: self.show_page(self.page_no + 1))
        for w in (self.btn_pp, self.lbl_page, self.btn_pn):
            nav.addWidget(w)
        for b in (self.btn_pp, self.btn_pn):
            b.setFixedWidth(28)
        lay.addLayout(nav)
        self.crop = QLabel()
        self.crop.setFixedHeight(84)
        self.crop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.crop.setStyleSheet('background: white; border: 1px solid #808080')
        lay.addWidget(self.crop)
        self.context = QLabel('')
        self.context.setWordWrap(True)
        self.context.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.context)
        self.edit = QLineEdit()
        f = self.edit.font()
        f.setPointSizeF(f.pointSizeF() + 4)
        self.edit.setFont(f)
        self.edit.setToolTip('Enter schválí slovo tak, jak je tady napsané, a skočí na další')
        self.edit.returnPressed.connect(self.approve)
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit)
        sug = QHBoxLayout()
        sug.addWidget(QLabel('Jiná čtení:'))
        self.sugs = []
        for _i in range(4):
            b = QPushButton('')
            b.setVisible(False)
            b.clicked.connect(lambda _c=False, b=b: self._use(b.property('text_')))
            self.sugs.append(b)
            sug.addWidget(b)
        self.no_sug = QLabel('–')
        sug.addWidget(self.no_sug)
        sug.addStretch(1)
        lay.addLayout(sug)
        grid = QGridLayout()
        self.btn_ok = QPushButton('Schválit (Enter)')
        self.btn_all = QPushButton('Schválit stejná (Ctrl+Enter)')
        self.btn_prev, self.btn_next = QPushButton('◀ Předchozí (Shift+F3)'), QPushButton('Další ▶ (F3)')
        self.btn_undo, self.btn_more = QPushButton('Vrátit slovo'), QPushButton('Hromadně ▾')
        self.btn_ok.clicked.connect(self.approve)
        self.btn_all.clicked.connect(self.approve_same)
        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.btn_next.clicked.connect(lambda: self.step(1))
        self.btn_undo.clicked.connect(self.unapprove)
        self.btn_more.clicked.connect(self._more)
        for i, b in enumerate((self.btn_ok, self.btn_all, self.btn_prev, self.btn_next, self.btn_undo, self.btn_more)):
            grid.addWidget(b, i // 2, i % 2)
        lay.addLayout(grid)
        self.why = QLabel('')
        self.why.setWordWrap(True)
        self.why.setStyleSheet('color: #505050')
        lay.addWidget(self.why)
        sp = QSplitter(Qt.Orientation.Vertical)
        self.list = QListWidget()
        self.list.itemClicked.connect(lambda it: self.pick(it.data(Qt.ItemDataRole.UserRole)))
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self._hl = _Marks(self.text.document())
        sp.addWidget(self.list)
        sp.addWidget(self.text)
        sp.setSizes([200, 260])
        lay.addWidget(sp, 1)
        for keys, fn in (('F3', lambda: self.step(1)), ('Shift+F3', lambda: self.step(-1)), ('Ctrl+Return', self.approve_same)):
            QShortcut(QKeySequence(keys), dlg, fn)

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() == QEvent.Type.KeyPress and ev.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self.step(1 if ev.key() == Qt.Key.Key_Down else -1, every=True)
            return True
        return super().eventFilter(obj, ev)

    # ---------- úloha a strana ----------
    def set_job(self, job):
        self.job = job
        self.word, self.page_no = None, 0
        self.disp = ocrmodel.disputed(job.pages) if job else []
        if job is None:
            return
        self._fill()
        self.show_page(job.pages[0].no if job.pages else 1)
        first = next((w for w in self.disp if w.key not in job.fixes), self.disp[0] if self.disp else None)
        self.select(first)
        self._refresh()

    def _page(self, no):
        return next((p for p in self.job.pages if p.no == no), None) if self.job else None

    def show_page(self, no):
        page = self._page(no)
        if page is None:
            return
        self.page_no = no
        try:
            im, k = self.job.page_image(no)
        except (OSError, imageio.LoadError) as e:
            self.dlg.status.setText(f'Stranu se nepodařilo zobrazit: {e}')
            return
        c = self.dlg.canvas
        q = pil_to_qimage(im)
        small = 3000 / max(q.width(), q.height())           # velká fotka: na plátno stačí 3000 bodů, výřezy jsou z plné
        if small < 1:
            q = q.scaledToWidth(round(q.width() * small), Qt.TransformationMode.SmoothTransformation)
        c.live = False
        c.current = None
        c.set_image(q, k * min(1.0, small))
        self.dlg.scroll.fit()
        nos = [p.no for p in self.job.pages]
        self.lbl_page.setText(f'strana {no} z {len(nos)}')
        for w in (self.btn_pp, self.btn_pn, self.lbl_page):
            w.setVisible(len(nos) > 1)
        self.btn_pp.setEnabled(no > nos[0])
        self.btn_pn.setEnabled(no < nos[-1])
        self._paint()

    def _paint(self):
        page = self._page(self.page_no)
        out = []
        for w in page.words() if page else ():
            if w.key in self.job.fixes:
                out.append((w.key, self.job.seen(w), theme.FIALA, True))
            elif w.state == 'rukou':
                out.append((w.key, self.job.seen(w), theme.SEDA, True))
            else:
                out.append((w.key, self.job.seen(w), theme.ZLUTA if w.disputed else theme.ZELENA, w.disputed))
        self.dlg.canvas.words = out
        self.dlg.canvas.current = self.job.seen(self.word) if self.word is not None and self.word.page == self.page_no else None
        self.dlg.canvas.update()

    # ---------- výběr slova ----------
    def pick(self, key):
        for p in self.job.pages if self.job else ():
            if key in p.by_key:
                self.select(p.by_key[key])
                return

    def select(self, word):
        self.word = word
        on = word is not None
        for w in (self.edit, self.btn_ok, self.btn_all, self.btn_undo, self.btn_prev, self.btn_next):
            w.setEnabled(on)
        if not on:
            self.context.setText('Žádné sporné slovo. Kliknutím do obrázku jde opravit kterékoli slovo.')
            self.crop.clear()
            self.edit.clear()
            self._suggest([])
            self.why.clear()
            return
        if word.page != self.page_no:
            self.show_page(word.page)
        fx = self.job.fixes.get(word.key)
        self.edit.setText(fx['text'] if fx else word.text)
        self.edit.selectAll()
        self.edit.setFocus()
        page = self._page(word.page)
        line = page.lines[word.line]
        parts = []
        for w in line:
            t = html.escape(ocrmodel.final(w, self.job.fixes)[0])
            parts.append(f'<b style="background:#ffd84a">&nbsp;{t or "(vynecháno)"}&nbsp;</b>' if w is word else t)
        self.context.setText(f'Řádek {word.line + 1}: ' + ' '.join(parts))
        self._suggest(page.variants(word))
        self.why.setText('Proč: ' + '; '.join(ocrmodel.explain(x) for x in word.why[:4]) if word.why else '')
        n = len(self._same(word))
        self.btn_all.setText(f'Schválit stejná: {n} (Ctrl+Enter)' if n > 1 else 'Schválit stejná (Ctrl+Enter)')
        self.btn_all.setEnabled(n > 1)
        self.btn_undo.setEnabled(fx is not None)
        self._crop(word)
        self._paint()
        self.dlg.scroll.follow(self.job.seen(word), force=True)
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole) == word.key:
                self.list.setCurrentRow(i)
                break
        else:
            self.list.setCurrentRow(-1)

    def _suggest(self, variants):
        for b, v in zip(self.sugs, list(variants) + [None] * 4):
            b.setVisible(v is not None)
            b.setProperty('text_', v)
            b.setText('' if v is None else (v.replace('&', '&&') or 'vynechat'))
        self.no_sug.setVisible(not variants)

    def _use(self, text):
        self.edit.setText(text or '')
        self.edit.setFocus()

    def _crop(self, word):
        im, k = self.job.page_image(word.page)
        x0, y0, x1, y1 = (v * k for v in self.job.seen(word))
        h = max(4.0, y1 - y0)
        box = (max(0, int(x0 - 3 * h)), max(0, int(y0 - 0.7 * h)), min(im.width, int(x1 + 3 * h)), min(im.height, int(y1 + 0.7 * h)))
        if box[2] <= box[0] or box[3] <= box[1]:
            self.crop.clear()
            return
        pm = QPixmap.fromImage(pil_to_qimage(im.crop(box)))
        self.crop.setPixmap(pm.scaled(max(50, self.crop.width() - 6), 78, Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))

    # ---------- schvalování ----------
    def _same(self, word):
        return [w for w in self.disp if w.text == word.text and (w.key not in self.job.fixes or w is word)]

    def approve(self):
        if self.word is None:
            return
        self.job.fix(self.word, self.edit.text())
        self._refresh()
        self.step(1)

    def approve_same(self):
        if self.word is None:
            return
        for w in self._same(self.word) or [self.word]:
            self.job.fix(w, self.edit.text())
        self._refresh()
        self.step(1)

    def unapprove(self):
        if self.word is not None:
            self.job.unfix(self.word)
            self._refresh()
            self.select(self.word)

    def step(self, d, every=False):
        """Další (předchozí) ještě neschválené sporné slovo; s `every` prostě sousední v seznamu."""
        if not self.disp:
            return
        keys = [w.key for w in self.disp]
        order = {k: i for i, k in enumerate(keys)}
        if self.word is None:
            i = -1 if d > 0 else 0
        elif self.word.key in order:
            i = order[self.word.key]
        else:                                                # vybrané slovo není sporné: nejbližší sporné v pořadí čtení
            pos = {w.key: n for n, w in enumerate(w for p in self.job.pages for w in p.words())}
            me = pos.get(self.word.key, 0)
            i = sum(1 for k in keys if pos.get(k, 0) < me) - (1 if d > 0 else 0)
        n = len(keys)
        for j in range(1, n + 1):
            w = self.disp[(i + d * j) % n]
            if every or w.key not in self.job.fixes:
                self.select(w)
                return
        self.select(self.word if self.word is not None else self.disp[0])

    def rules(self):
        """Neschválená slova, která jsou nejspíš jen linka tabulky nebo smítko přečtené jako „|“."""
        return [w for w in self.disp if w.key not in self.job.fixes and not w.text.strip(ocrmodel.KRAJE)]

    def _more(self):
        m = QMenu(self)
        rules = self.rules()
        left = [w for w in self.disp if w.key not in self.job.fixes and w.page == self.page_no]
        a = m.addAction(f'Vynechat linky přečtené jako písmeno: {len(rules)}', lambda: self.fix_many(rules, ''))
        a.setEnabled(bool(rules))
        b = m.addAction(f'Schválit všechna zbývající slova na straně: {len(left)}…', lambda: self._approve_page(left))
        b.setEnabled(bool(left))
        c = m.addAction(f'Vrátit všechny opravy: {len(self.job.fixes)}…', self._revert_all)
        c.setEnabled(bool(self.job.fixes))
        m.exec(self.btn_more.mapToGlobal(self.btn_more.rect().bottomLeft()))

    def fix_many(self, words, text=None):
        for w in words:
            self.job.fix(w, w.text if text is None else text)
        self._refresh()
        self.step(1)

    def _ask(self, text):
        B = QMessageBox.StandardButton
        return QMessageBox.question(self, 'Kontrola textu', text, B.Yes | B.No, B.No) == B.Yes

    def _approve_page(self, words):
        if self._ask(f'Schválit beze změny {len(words)} sporných slov na této straně? Ve výstupu už nebudou vyznačená.'):
            self.fix_many(words)

    def _revert_all(self):
        if self._ask(f'Vrátit všech {len(self.job.fixes)} oprav a schválení?'):
            self.job.fixes.clear()
            self.job.dirty = True
            self._refresh()
            self.select(self.disp[0] if self.disp else None)

    # ---------- seznam a text ----------
    def _fill(self):
        self.list.clear()
        for w in self.disp:
            fx = self.job.fixes.get(w.key)
            text = (fx['text'] or '(vynecháno)') if fx else w.text
            it = QListWidgetItem(f'{"✔" if fx else "?"}  {f"str. {w.page}, " if len(self.job.pages) > 1 else ""}ř. {w.line + 1}:  {text}'
                                 + (f'   (četlo se „{w.text}“)' if fx and fx['text'] != w.text else ''))
            it.setData(Qt.ItemDataRole.UserRole, w.key)
            it.setToolTip('\n'.join(map(ocrmodel.explain, w.why)) or ocrmodel.STAVY.get(w.state, ''))
            it.setForeground(QColor('#7a3cb4') if fx else QColor('#606060' if w.state == 'rukou' else '#000000'))
            self.list.addItem(it)

    def _refresh(self):
        pos = self.text.verticalScrollBar().value()
        self._fill()
        self.text.setPlainText(ocrexport.txt(self.job.pages, self.job.fixes))
        align_tables(self.text)
        self.text.verticalScrollBar().setValue(pos)
        left = self.job.left()
        self.lbl_left.setText('Všechno zkontrolováno' if not left else f'Ke kontrole zbývá {left} z {len(self.disp)} slov')
        self._paint()
        self.dlg._buttons()

    def copy_text(self):
        if self.job:
            QApplication.clipboard().setText(ocrexport.txt(self.job.pages, self.job.fixes, mark=False))
            left = self.job.left()
            self.dlg.status.setText('Text je ve schránce.' + (f' Nezkontrolovaných sporných slov: {left}.' if left else ''))
