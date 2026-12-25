"""Okno Výkres: převod skenu schématu, plánu nebo mapy na vektory a jejich úpravy.

Rozpoznání běží na pozadí (`vekjob`) a průběh kreslí na plátno. Kreslí a edituje `vekcanvas` s nástroji `vektools`, vpravo jsou
panely `vekpanels`, ukládá `vekfiles`. Originál se nikdy nepřepisuje: výkres je nový soubor SVG vedle něj.
"""
import io
import os
import time
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QSlider, QSplitter, QTabWidget, QToolButton, QVBoxLayout)

from ...core import activity, vekedit, veksvg, versions
from ...core.vektor import PAPER, Drawing, fmt, many
from ..icons import icon
from ..thumbloader import pil_to_qimage
from ..winsize import fit
from . import vekfiles, vektools
from .vekactions import EditActions
from .vekcanvas import VekCanvas
from .vekfind import FindPanel
from .vekjob import VOLBY, LivePaint, TraceJob
from .vekpanels import ChangesPanel, LayersPanel, NotesPanel, PropsPanel
from .vektexty import TextsPanel

# klíč, text, klávesa; None = oddělovač
NASTROJE = (('vyber', 'Výběr', 'V'), None, ('cara', 'Čára', 'L'), ('lomena', 'Lomená čára', 'P'), ('obdelnik', 'Obdélník', 'R'),
            ('kruznice', 'Kružnice', 'C'), ('oblouk', 'Oblouk', 'A'), ('text', 'Text', 'T'), None, ('kota', 'Kóta', 'K'),
            ('poznamka', 'Komentář', 'N'), ('mereni', 'Měření', 'M'), None, ('orez', 'Oříznout', 'X'),
            ('protahnout', 'Protáhnout', 'E'), ('rozdelit', 'Rozdělit', 'B'))
VLNA = ((None, 'Podle papíru (samo)'), (0, 'Rovný papír'), (3, 'Mírně zvlněný (3 body)'), (8, 'Zvlněný (8 bodů)'),
        (16, 'Pomačkaný (16 bodů)'))


class VectorDialog(EditActions, QDialog):
    def __init__(self, win, name, source='', load=None, svg=None, page=None):
        """`source` = cesta originálu na disku ('' = z archivu), `load` = funkce, která vrátí obrázek (volá se ve vlákně),
        `svg` = bajty SVG k úpravě místo obrázku, `page` = strana dokumentu od nuly."""
        super().__init__(win)
        self.win, self.name, self.source, self.load, self.svg, self.page = win, name, source, load, svg, page
        self.setWindowTitle(f'Výkres – {name}')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        fit(self, 1240, 820)
        self.path, self.back, self.pil, self.job, self.live = '', b'', None, None, LivePaint()
        self.options, self.clip, self._pasted, self._waits = dict(VOLBY), [], 0, 0
        self.known = vekfiles.digest(svg) if svg else None       # soubor `path`, jak ho program naposled viděl
        self.rescue = vekfiles.Rescue(win.paths.backup / 'vykresy', f'{source}|{name}', name)
        self._auto = QTimer(self, singleShot=True, interval=8000, timeout=self._autosave)
        self._grow = QTimer(self, interval=40, timeout=self._reveal)
        self._build()

    # ---------- stavba ----------
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.canvas = c = VekCanvas()
        lay.addLayout(self._top())
        row = QHBoxLayout()
        row.addLayout(self._tools())
        self.split = QSplitter(Qt.Orientation.Horizontal)
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(c)
        self.split.addWidget(frame)
        self.tabs = QTabWidget()
        self.props, self.layers, self.changes, self.notes = PropsPanel(c), LayersPanel(c), ChangesPanel(c), NotesPanel(c)
        self.find, self.texts = FindPanel(c), TextsPanel(self)
        for w, t in ((self.props, 'Vlastnosti'), (self.layers, 'Vrstvy'), (self.changes, 'Změny'), (self.notes, 'Komentáře'),
                     (self.find, 'Hledat'), (self.texts, 'Texty')):
            self.tabs.addTab(w, t)
        self.split.addWidget(self.tabs)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([860, 300])
        row.addWidget(self.split, 1)
        lay.addLayout(row, 1)
        bottom = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setFixedWidth(220)
        self.bar.setVisible(False)
        self.status, self.where, self.scale_info = QLabel(), QLabel(), QLabel()
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(self.bar.sizeHint().height() + 2)     # ať plátno neposkočí, když ukazatel zmizí
        bottom.addWidget(self.bar)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.where)
        bottom.addWidget(self.scale_info)
        lay.addLayout(bottom)
        c.said.connect(self.status.setText)
        c.moved.connect(self._moved)
        c.changed.connect(self._changed)
        c.selected.connect(self._picked)
        c.tool_changed.connect(self._tool_changed)
        c.menu.connect(self._menu)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self._keys()
        self._tool_changed('vyber')
        self._changed()

    def _top(self):
        c, row = self.canvas, QHBoxLayout()

        def button(text, tip, fn, ic=''):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            if ic:
                b.setIcon(icon(ic))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            if fn:
                b.clicked.connect(lambda _c=False: fn())
            row.addWidget(b)
            return b
        self.btn_save = button('Uložit', 'Ctrl+S: výkres jako SVG vedle originálu. Originál zůstane beze změny.', self.save, 'save')
        self.btn_export = button('Export', 'DXF pro CAD, PDF k tisku, PNG nebo čisté SVG', None, 'convert')
        m = QMenu(self)
        for kind, text in vekfiles.EXPORTS.items():
            m.addAction(text.split(' (')[0] + '…', lambda kind=kind: self.export(kind))
        self.btn_export.setMenu(m)
        self.btn_export.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_undo = button('Zpět', 'Ctrl+Z; celý seznam je na kartě Změny', c.undo, 'undo')
        self.btn_redo = button('Znovu', 'Ctrl+Y', c.redo, 'redo')
        self.btn_trace = button('Rozpoznat znovu', 'Jiné nastavení rozpoznávání, nebo nový pokus', None, 'refresh')
        self.btn_trace.setMenu(self._trace_menu())
        self.btn_trace.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_texts = button('Přepsat texty', 'Popisky, které jsou zatím jen obrysem z předlohy, přečte OCR-boy, nebo je jde psát ručně',
                                lambda: self.texts.open(), 'v_text')
        row.addStretch(1)
        self.snap_box = QCheckBox('Přichytávat')
        self.snap_box.setToolTip('Na konce, středy, průsečíky a kolmice. Ctrl při tažení přichytávání na chvíli vypne.')
        self.snap_box.setChecked(True)
        self.snap_box.toggled.connect(lambda on: setattr(c, 'snap_on', on))
        row.addWidget(self.snap_box)
        self.square_box = QCheckBox('Kolmé přívody')
        self.square_box.setToolTip('Vodorovné a svislé čáry připojené k tomu, co se táhne, zůstanou rovné: posunou se celé, nebo se zalomí. '
                                   'S klávesou Alt se čáry odpojí.')
        self.square_box.setChecked(True)
        self.square_box.toggled.connect(lambda on: setattr(c, 'square', on))
        row.addWidget(self.square_box)
        row.addWidget(QLabel('Předloha:'))
        self.fade = QSlider(Qt.Orientation.Horizontal)
        self.fade.setRange(0, 100)
        self.fade.setValue(35)
        self.fade.setFixedWidth(90)
        self.fade.setToolTip('Jak silně prosvítá sken pod výkresem; úplně vlevo je jen výkres')
        self.fade.valueChanged.connect(self._fade)
        row.addWidget(self.fade)
        button('−', 'Zmenšit (kolečko)', lambda: c.zoom_by(1 / 1.3))
        button('+', 'Zvětšit (kolečko)', lambda: c.zoom_by(1.3))
        button('Celý', 'Celý výkres do okna (Ctrl+0)', c.fit)
        return row

    def _tools(self):
        col = QVBoxLayout()
        col.setSpacing(1)
        self.buttons = {}

        def add(key, text, tip, fn):
            b = QToolButton()
            b.setText(text)
            b.setIcon(icon('v_' + key))
            b.setIconSize(QSize(20, 20))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.setAutoRaise(True)
            b.setMinimumWidth(118)
            b.setToolTip(tip)
            b.clicked.connect(lambda _c=False: fn())
            col.addWidget(b)
            self.buttons[key] = b
            return b
        for q in NASTROJE:
            if q is None:
                line = QFrame()
                line.setFrameShape(QFrame.Shape.HLine)
                line.setFrameShadow(QFrame.Shadow.Sunken)
                col.addWidget(line)
                continue
            key, text, k = q
            add(key, text, f'{vektools.hint(key)}  ({k})', lambda key=key: self.use(key)).setCheckable(True)
        add('meritko', 'Měřítko', 'Skutečná délka jedné čáry; od ní se pak počítají všechny míry a DXF', self.scale)
        add('vzor', 'Najít podobné', 'Ukázat nebo nakreslit, co hledat: program najde ostatní výskyty, i otočené a zrcadlové  (F)', self.look).setCheckable(True)
        col.addStretch(1)
        return col

    def _trace_menu(self):
        m = QMenu(self)
        self.opt = {}
        for key, text in (('sheet', 'Srovnat vyfocený list a vynechat jeho okolí'), ('level', 'Vyrovnat výkres naskenovaný nakřivo'),
                          ('texts', 'Zachytit i písmo')):
            a = QAction(text, m, checkable=True, checked=bool(self.options[key]))
            a.toggled.connect(lambda on, key=key: self.options.__setitem__(key, on))
            m.addAction(a)
            self.opt[key] = a
        sub = m.addMenu('Zvlnění papíru')
        for v, text in VLNA:
            a = QAction(text, sub, checkable=True, checked=v is None)
            a.triggered.connect(lambda _c=False, v=v, a=a: self._wave(v, a, sub))
            sub.addAction(a)
        m.addSeparator()
        m.addAction('Rozpoznat', self.retrace)
        return m

    def _wave(self, v, action, menu):
        self.options['wave'] = v
        for a in menu.actions():
            a.setChecked(a is action)

    def _keys(self):
        c = self.canvas

        def key(seq, fn, parent=self, context=Qt.ShortcutContext.WindowShortcut):
            QShortcut(QKeySequence(seq), parent, fn, context=context)
        only = Qt.ShortcutContext.WidgetShortcut                 # písmena jen na plátně, v políčkách se jimi píše
        key('Ctrl+S', self.save)
        key('Ctrl+F', self.look)
        key('F', self.look, c, only)
        key('Ctrl+0', c.fit)
        key('F3', lambda: self.texts.open(1))
        key('Shift+F3', lambda: self.texts.open(-1))
        for seq, fn in (('Ctrl+Z', c.undo), ('Ctrl+Y', c.redo), ('Ctrl+Shift+Z', c.redo), ('Ctrl+A', self.select_all),
                        ('Ctrl+C', self.copy), ('Ctrl+X', self.cut), ('Ctrl+V', self.paste), ('Ctrl+D', self.duplicate),
                        ('Ctrl+G', self.group), ('Ctrl+Shift+G', self.ungroup), ('Del', self.delete), ('Backspace', self.delete),
                        ('F2', lambda: self._one(c.edit_shape))):
            key(seq, fn, c, only)
        for q in NASTROJE:
            if q:
                key(q[2], lambda k=q[0]: self.use(k), c, only)

    # ---------- rozpoznání ----------
    def open_or_trace(self):
        """Začne: vlastní nebo cizí SVG rovnou otevře, obrázek rozpozná. Zbylou zálohu po pádu nabídne."""
        self.show()
        self.tabs.setTabVisible(self.tabs.indexOf(self.texts), True)
        side = max(300, self.tabs.tabBar().sizeHint().width() + 12)      # ať jsou všechny karty vidět bez šipek
        self.split.setSizes([self.split.width() - side, side])
        self._changed()
        self.canvas.setFocus()
        saved = self.rescue.found()
        if saved:
            when = time.strftime('%d.%m.%Y %H:%M', time.localtime(saved))
            if QMessageBox.question(self, 'Neuložený výkres', f'K souboru {self.name} zbyl neuložený výkres z {when}. '
                                    'Pokračovat v něm?') == QMessageBox.StandardButton.Yes and self._restore():
                return
            self.rescue.put_aside()                              # nic se nemaže: záloha zůstane ve složce ještě měsíc
        if self.svg is None:
            self.trace()
            return
        try:
            d, self.back, note = veksvg.loads(self.svg)
        except ValueError as e:
            QMessageBox.warning(self, 'Výkres', f'{self.name}: {e}')
            self.close()
            return
        own = b'urn:picsviewer:vykres' in self.svg and not note  # cizí SVG ani upravené jinde se nepřepisuje, může v něm být víc
        self.path = self.source if own and self.source.lower().endswith('.svg') else ''
        self._show(d)
        self.status.setText(' '.join(t for t in (f'Otevřeno: {many(len(d.shapes), "tvar", "tvary", "tvarů")}.', note,
                                                 '' if own else 'Uloží se jako nový soubor, tenhle zůstane beze změny.') if t))

    def _restore(self):
        try:
            d, self.back, _ = self.rescue.read()
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, 'Neuložený výkres', f'Zálohu nejde přečíst: {e}')
            return False
        d.saved = object()                                       # v souboru vedle originálu ještě není
        self._show(d)
        self.status.setText('Obnovená práce ze zálohy. Uloží ji Ctrl+S.')
        return True

    def trace(self):
        if self.job is not None:
            return
        c = self.canvas
        self.texts.stop()
        self.live = LivePaint()
        c.live, c.bg_alpha = self.live, 1.0
        self.job = TraceJob(self, self.load, self.name, self.options)
        self.job.step.connect(self._step)
        self.job.found.connect(self._found)
        self.job.done.connect(self._done)
        self.job.failed.connect(self._failed)
        self.job.finished.connect(self._ended)
        self.bar.setVisible(True)
        self.btn_trace.setEnabled(False)
        self._t0 = time.monotonic()
        self.job.start()

    def retrace(self):
        d = self.canvas.d
        if self.load is None:
            self.status.setText('Tento výkres vznikl ze souboru SVG, nemá obrázek k rozpoznání.')
            return
        if d.changes and QMessageBox.question(
                self, 'Rozpoznat znovu', 'Nové rozpoznání nahradí celý výkres včetně úprav. Vrátit to jde tlačítkem Zpět. Pokračovat?'
        ) != QMessageBox.StandardButton.Yes:
            return
        self.trace()

    def _step(self, part, what):
        self.bar.setValue(int(100 * part))
        self.status.setText(what + '…')
        self.canvas.update()

    def _found(self, kind, data):
        if kind == 'obraz':
            self._source(data)
        self.live.add(kind, data)
        self.canvas.update()

    def _source(self, pil):
        """Nová předloha (načtený obrázek, srovnaný list)."""
        c = self.canvas
        if not c.d.shapes and not c.d.changes:
            c.set_drawing(Drawing(*pil.size))
        c.set_background(pil_to_qimage(pil))

    def _done(self, d, pil):
        c, old = self.canvas, self.canvas.d
        self.pil, self.back = pil, b''
        c.live = None
        self._fade(self.fade.value())
        c.set_background(pil_to_qimage(pil))
        if old.changes or old.shapes:                            # nové rozpoznání jako vratný krok
            top = old.new_id()
            fresh = {i + top: replace(s, id=i + top) for i, s in d.shapes.items()}
            with old.step('Nové rozpoznání', origin=fresh, cuts=d.cuts, size=d.size, skew=d.skew, layers=d.layers) as k:
                vekedit.put(k, {**dict.fromkeys(old.shapes), **fresh})
            c.touch()
            c.fit()
        else:
            c.set_drawing(d)
        n = [s.kind for s in d.shapes.values() if s.layer != PAPER]
        paper = len(d.shapes) - len(n)
        texts = n.count('text')
        parts = [many(k, *w) for k, w in ((n.count('cara'), ('čára', 'čáry', 'čar')), (n.count('lomena'), ('obrys', 'obrysy', 'obrysů')),
                                          (n.count('kruh') + n.count('oblouk'), ('kružnice', 'kružnice', 'kružnic a oblouků')),
                                          (texts, ('text', 'texty', 'textů'))) if k]
        self.status.setText(' '.join([
            f'Hotovo za {fmt(time.monotonic() - self._t0, 1)} s: {", ".join(parts)}.',
            *([f'Linky papíru ({paper}) jsou ve skryté vrstvě.'] if paper else ()),
            *(['Okolí listu se nepřevádělo.'] if self.live.beyond else ()),
            'Texty jsou zatím obrysy z předlohy, přepíše je tlačítko Přepsat texty (i samo přes OCR-boy) nebo dvojklik.' if texts
            else 'Tvary jde rovnou vybírat a táhnout.']))
        if n:
            self._hide_all()
        else:
            self.status.setText('Žádné čáry se nenašly. Na fotce nebo hodně slabé kresbě pomůže nejdřív zvýšit kontrast.')

    def _hide_all(self):
        """Hotový výkres se na předlohu nakreslí zleva doprava, ať je vidět, co přibylo."""
        c = self.canvas
        if len(c.d.shapes) > 1200:
            return
        self._order = [s.id for s in sorted(c.d.shapes.values(), key=lambda s: s.pts[0][0], reverse=True)]
        c.hidden, self._part = set(self._order), len(self._order) // 14
        self._grow.start()

    def _reveal(self):
        c, rest = self.canvas, self._order
        n = max(1, self._part)
        c.hidden -= set(rest[-n:])
        del rest[-n:]
        if not rest:
            self._grow.stop()
            c.hidden = set()
        c.update()

    def _failed(self, text):
        self.canvas.live = None
        self.status.setText(text)

    def _ended(self):
        self.job.deleteLater()
        self.job = None
        self.bar.setVisible(False)
        self.btn_trace.setEnabled(True)
        self.canvas.live = None
        self._fade(self.fade.value())
        self._changed()

    def _show(self, d):
        """Ukáže hotový výkres (ze souboru nebo zálohy) i s předlohou, která v něm je."""
        if self.back:
            from PIL import Image
            self.pil = Image.open(io.BytesIO(self.back))
            self.pil.load()
        self.canvas.set_drawing(d, pil_to_qimage(self.pil) if self.back else None)
        self._fade(self.fade.value())

    # ---------- stav ----------
    def _fade(self, v):
        self.canvas.bg_alpha = v / 100
        self.canvas.update()

    def _moved(self, x, y):
        d = self.canvas.d
        self.where.setText(f'X {fmt(d.real(x))}   Y {fmt(d.real(y))} {d.unit_name()}   ')

    def _changed(self):
        d = self.canvas.d
        self.btn_undo.setEnabled(bool(d.changes))
        self.btn_redo.setEnabled(bool(d.undone))
        have = bool(d.shapes)
        self.btn_export.setEnabled(have)
        self.btn_save.setEnabled(have or bool(d.changes))
        self.btn_trace.setVisible(self.load is not None)
        self.btn_texts.setEnabled(any(s.kind == 'text' and not s.text for s in d.shapes.values()))
        self.tabs.setTabVisible(self.tabs.indexOf(self.texts), bool(self.texts.labels))
        self.scale_info.setText(f'100 b = {d.label(100)}' if d.per_px else 'bez měřítka')
        self.setWindowTitle(f'Výkres – {os.path.basename(self.path) or self.name}' + (' *' if d.dirty else ''))
        if d.dirty and not self._auto.isActive():
            self._auto.start()

    def _picked(self):
        """Vybraný tvar ukáže své vlastnosti; popisek při přepisování zůstane na kartě Texty."""
        if self.canvas.sel and not (self.tabs.currentWidget() is self.texts and self.texts.take()):
            self.tabs.setCurrentWidget(self.props)

    def _tool_changed(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)

    def look(self):
        self.tabs.setCurrentWidget(self.find)
        self.find.start()
        self._tool_changed(self.canvas.tool.key)

    def use(self, key):
        self.canvas.set_tool(vektools.make(self.canvas, key))
        self.canvas.setFocus()

    # ---------- soubory ----------
    def _backdrop(self):
        """Předloha pro uložení (spočítá se jednou)."""
        if not self.back and self.pil is not None:
            self.back = vekfiles.background_bytes(self.pil)
        return self.back

    def _autosave(self, now=False):
        d = self.canvas.d
        if d.dirty and self.canvas.tool.base is not None and self._waits < 2 and not now:
            self._waits += 1                                     # uprostřed kreslení ne, ale odklad nesmí být bez konce:
            self._auto.start()                                   # nástroj Čára čeká na další bod, dokud ho uživatel nevypne
        elif d.dirty:
            self._waits = 0
            try:
                self.rescue.write(d, self._backdrop())
            except OSError:
                pass                                             # záloha navíc; o chybě při uložení se uživatel dozví

    def save(self):
        """SVG vedle originálu. Poprvé pod volným jménem, pak do téhož souboru (předchozí podoba je v Zpět hlavního okna).
        Když soubor mezitím změnil někdo jiný, uloží se vedle něj další verze."""
        c = self.canvas
        c._place_editor()
        if not (c.d.shapes or c.d.changes):
            return ''
        path, other = self.path, ''
        if path and vekfiles.digest_of(path) not in (None, self.known):
            path, other = versions.next_path(path), os.path.basename(path)
        elif not path:
            if self.source:
                path = vekfiles.default_path(self.source, self.page)
            else:
                path, _ = QFileDialog.getSaveFileName(self, 'Uložit výkres', os.path.splitext(self.name)[0] + '.svg', 'SVG (*.svg)')
                if not path:
                    return ''
        try:
            self.known = vekfiles.save_svg(self.win, c.d, path, self._backdrop() if self.win.s.get('vektor.embed') else b'')
        except OSError as e:
            QMessageBox.warning(self, 'Uložit výkres', f'Uložení se nepovedlo: {e}')
            return ''
        self.path = path
        self._auto.stop()
        self.rescue.drop()
        c.touch()
        self.status.setText(f'Uloženo: {path}' + (f'. Soubor {other} mezitím změnil jiný program, zůstal beze změny.' if other else ''))
        self.win.refresh(quiet=True)
        return path

    def export(self, kind, path=''):
        c = self.canvas
        if not path:
            base = os.path.splitext(self.path or self.source or self.name)[0]
            path, _ = QFileDialog.getSaveFileName(self, 'Export výkresu', base + ('_kresba.svg' if kind == 'svg' else '.' + kind),
                                                  vekfiles.EXPORTS[kind])
            if not path:
                return ''
        if self.source and os.path.normcase(os.path.abspath(path)) in (os.path.normcase(os.path.abspath(p)) for p in (self.source, self.path) if p):
            QMessageBox.warning(self, 'Export výkresu', 'Tohle je původní soubor. Pro export je potřeba jiné jméno.')
            return ''
        try:
            vekfiles.export(self.win, c.d, path, kind, os.path.splitext(self.name)[0])
        except OSError as e:
            QMessageBox.warning(self, 'Export výkresu', f'Uložení se nepovedlo: {e}')
            return ''
        n = len(c.waiting_texts())
        self.status.setText(f'Exportováno: {path}' + (f'. Nepřepsaných textů: {n}, v souboru jsou jako obrysy písmen.' if n and kind != 'png' else ''))
        self.win.refresh(quiet=True)
        return path

    def closeEvent(self, ev):
        c = self.canvas
        c._place_editor()
        if c.d.dirty:
            B = QMessageBox.StandardButton
            r = QMessageBox.question(self, 'Výkres', 'Úpravy výkresu nejsou uložené. Uložit je?', B.Save | B.Discard | B.Cancel, B.Save)
            if r == B.Cancel or r == B.Save and not self.save():
                ev.ignore()
                return
            if r == B.Discard:                                   # omylem zahozená práce zůstane ještě měsíc v záloze
                self._autosave(now=True)
                kept = self.rescue.put_aside()
                if kept:
                    activity.get().log('zmena', f'Úpravy výkresu zahozeny, měsíc zůstanou v záloze {kept}', self.rescue.folder)
        self._auto.stop()
        self._grow.stop()
        self.find.stop()
        self.texts.stop()
        self.rescue.drop()
        if self.job is not None:
            self.job.stop()
            self.job.wait(15000)
        if self in self.win.drawings:
            self.win.drawings.remove(self)
        super().closeEvent(ev)
        self.deleteLater()

    def keyPressEvent(self, ev):
        if ev.key() != Qt.Key.Key_Escape:                        # Esc jen ruší nástroj a výběr, okno zavírá křížek
            super().keyPressEvent(ev)
