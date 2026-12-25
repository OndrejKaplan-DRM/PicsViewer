"""Okno Výkres: převod skenu schématu, plánu nebo mapy na vektory a jejich úpravy.

Rozpoznání běží na pozadí (`vekjob`) a průběh kreslí na plátno. Kreslí a edituje `vekcanvas` s nástroji `vektools`, vpravo jsou
panely `vekpanels`, ukládá `vekfiles`. Originál se nikdy nepřepisuje: výkres je nový soubor SVG vedle něj.
"""
import io
import os
import re
import time
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QSlider, QSplitter, QTabWidget, QToolButton, QVBoxLayout)

from ..core import vekedit, veksvg
from ..core.vektor import UNITS, Drawing, fmt, number
from . import vekfiles, vektools
from .icons import icon
from .ocrcanvas import qimage
from .vekcanvas import VekCanvas
from .vekjob import VOLBY, LivePaint, TraceJob
from .vekpanels import ChangesPanel, LayersPanel, NotesPanel, PropsPanel

# klíč, text, klávesa; None = oddělovač
NASTROJE = (('vyber', 'Výběr', 'V'), None, ('cara', 'Čára', 'L'), ('lomena', 'Lomená čára', 'P'), ('obdelnik', 'Obdélník', 'R'),
            ('kruznice', 'Kružnice', 'C'), ('oblouk', 'Oblouk', 'A'), ('text', 'Text', 'T'), None, ('kota', 'Kóta', 'K'),
            ('poznamka', 'Komentář', 'N'), ('mereni', 'Měření', 'M'), None, ('orez', 'Oříznout', 'X'),
            ('protahnout', 'Protáhnout', 'E'), ('rozdelit', 'Rozdělit', 'B'))
ZAROVNAT = (('vlevo', 'Vlevo'), ('stred', 'Na střed vodorovně'), ('vpravo', 'Vpravo'), None, ('nahoru', 'Nahoru'),
            ('prostred', 'Na střed svisle'), ('dolu', 'Dolů'), None, ('vodorovne', 'Stejné mezery vodorovně'),
            ('svisle', 'Stejné mezery svisle'))
VLNA = ((None, 'Podle papíru (samo)'), (0, 'Rovný papír'), (3, 'Mírně zvlněný (3 body)'), (8, 'Zvlněný (8 bodů)'),
        (16, 'Pomačkaný (16 bodů)'))


class VectorDialog(QDialog):
    def __init__(self, win, name, source='', load=None, svg=None):
        """`source` = cesta originálu na disku ('' = z archivu), `load` = funkce, která vrátí obrázek (volá se ve vlákně),
        `svg` = bajty SVG k úpravě místo obrázku."""
        super().__init__(win)
        self.win, self.name, self.source, self.load, self.svg = win, name, source, load, svg
        self.setWindowTitle(f'Výkres – {name}')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1240, 820)
        self.path, self.back, self.pil, self.job, self.live = '', b'', None, None, LivePaint()
        self.options, self.clip, self._pasted = dict(VOLBY), [], 0
        self.rescue = vekfiles.Rescue(win.paths.backup / 'vykresy', source or name)
        self._build()
        self._auto = QTimer(self, singleShot=True, interval=8000, timeout=self._autosave)
        self._grow = QTimer(self, interval=40, timeout=self._reveal)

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
        for w, t in ((self.props, 'Vlastnosti'), (self.layers, 'Vrstvy'), (self.changes, 'Změny'), (self.notes, 'Komentáře')):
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
        bottom.addWidget(self.bar)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.where)
        bottom.addWidget(self.scale_info)
        lay.addLayout(bottom)
        c.said.connect(self.status.setText)
        c.moved.connect(self._moved)
        c.changed.connect(self._changed)
        c.selected.connect(lambda: self.tabs.setCurrentWidget(self.props) if len(c.sel) else None)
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
        self.btn_texts = button('Přepsat texty', 'Projde jeden po druhém texty, které jsou zatím jen obrysem z předlohy', c.next_text, 'v_text')
        row.addStretch(1)
        self.snap_box = QCheckBox('Přichytávat')
        self.snap_box.setToolTip('Na konce, středy, průsečíky a kolmice. Ctrl při tažení přichytávání na chvíli vypne.')
        self.snap_box.setChecked(True)
        self.snap_box.toggled.connect(lambda on: setattr(c, 'snap_on', on))
        row.addWidget(self.snap_box)
        row.addWidget(QLabel('Předloha:'))
        self.fade = QSlider(Qt.Orientation.Horizontal)
        self.fade.setRange(0, 100)
        self.fade.setValue(35)
        self.fade.setFixedWidth(110)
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
            hint = vektools.CutTool.MODES[key][0] if key in vektools.CutTool.MODES else vektools.TOOLS[key].hint
            add(key, text, f'{hint}  ({k})', lambda key=key: self.use(key)).setCheckable(True)
        add('meritko', 'Měřítko', 'Skutečná délka jedné čáry; od ní se pak počítají všechny míry a DXF', self.scale)
        col.addStretch(1)
        return col

    def _trace_menu(self):
        m = QMenu(self)
        self.opt = {}
        for key, text in (('sheet', 'Srovnat vyfocený list'), ('level', 'Vyrovnat výkres naskenovaný nakřivo'),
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
        key('Ctrl+0', c.fit)
        for seq, fn in (('Ctrl+Z', c.undo), ('Ctrl+Y', c.redo), ('Ctrl+Shift+Z', c.redo), ('Ctrl+A', self.select_all),
                        ('Ctrl+C', self.copy), ('Ctrl+X', self.cut), ('Ctrl+V', self.paste), ('Ctrl+D', self.duplicate),
                        ('Ctrl+G', self.group), ('Ctrl+Shift+G', self.ungroup), ('Del', self.delete), ('Backspace', self.delete),
                        ('F2', lambda: self._one(c.edit_shape))):
            key(seq, fn, c, only)
        for q in NASTROJE:
            if q:
                key(q[2], lambda k=q[0]: self.use(k), c, only)

    # ---------- rozpoznání ----------
    def open(self):
        """Začne: vlastní nebo cizí SVG rovnou otevře, obrázek rozpozná. Zbylou zálohu po pádu nabídne."""
        self.show()
        saved = self.rescue.found()
        if saved and QMessageBox.question(
                self, 'Neuložený výkres', f'K souboru {self.name} zbyl neuložený výkres z {time.strftime("%d.%m.%Y %H:%M", time.localtime(saved))}. '
                'Pokračovat v něm?') == QMessageBox.StandardButton.Yes:
            try:
                d, self.back, _ = self.rescue.read()
                d.saved = object()                               # v souboru ještě není
                self._show(d)
                self.status.setText('Obnovená práce ze zálohy. Uloží ji Ctrl+S.')
                return
            except (OSError, ValueError) as e:
                self.status.setText(f'Zálohu nejde přečíst: {e}')
        self.rescue.drop()
        if self.svg is None:
            self.trace()
            return
        try:
            d, self.back, note = veksvg.loads(self.svg)
        except ValueError as e:
            QMessageBox.warning(self, 'Výkres', f'{self.name}: {e}')
            self.close()
            return
        own = b'urn:picsviewer:vykres' in self.svg
        self.path = self.source if own else ''                   # cizí SVG se nepřepisuje, uloží se jako další verze
        self._show(d)
        self.status.setText(note or f'Otevřeno: {len(d.shapes)} tvarů' + ('.' if own else ', uloží se jako nový soubor.'))

    def trace(self):
        if self.job is not None:
            return
        c = self.canvas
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
        c.set_background(qimage(pil))

    def _done(self, d, pil):
        c, old = self.canvas, self.canvas.d
        self.pil, self.back = pil, b''
        c.live = None
        self._fade(self.fade.value())
        c.set_background(qimage(pil))
        if old.changes or old.shapes:                            # nové rozpoznání jako vratný krok
            top = old.new_id()
            fresh = {i + top: replace(s, id=i + top) for i, s in d.shapes.items()}
            with old.step('Nové rozpoznání', origin=fresh, cuts=d.cuts, size=d.size, skew=d.skew, layers=d.layers) as k:
                vekedit.put(k, {**dict.fromkeys(old.shapes), **fresh})
            c.touch()
            c.fit()
        else:
            c.set_drawing(d)
        n = [s.kind for s in d.shapes.values()]
        texts = n.count('text')
        self.status.setText(
            f'Hotovo za {time.monotonic() - self._t0:.1f} s: {n.count("cara")} čar, {n.count("kruh") + n.count("oblouk")} kružnic a oblouků, '
            f'{texts} textů. ' + ('Texty jsou zatím obrysy z předlohy, přepíše je dvojklik nebo tlačítko Přepsat texty.' if texts else
                                  'Tvary jde rovnou vybírat a táhnout.'))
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
        self.canvas.set_drawing(d, qimage(self.pil) if self.back else None)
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
        self.scale_info.setText(f'100 b = {d.label(100)}' if d.per_px else 'bez měřítka')
        self.setWindowTitle(f'Výkres – {os.path.basename(self.path) or self.name}' + (' *' if d.dirty else ''))
        if d.dirty and hasattr(self, '_auto'):
            self._auto.start()

    def _tool_changed(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)

    def use(self, key):
        self.canvas.set_tool(vektools.make(self.canvas, key))
        self.canvas.setFocus()

    # ---------- měřítko ----------
    def scale(self):
        """Skutečná délka vybrané čáry, nebo dvou bodů, které uživatel ukáže."""
        c = self.canvas
        lines = [c.d.shapes[i] for i in c.sel if c.d.shapes[i].kind in ('cara', 'kota')]
        if len(lines) == 1:
            from ..core import vekgeo
            self.ask_scale(vekgeo.length(lines[0]))
            return
        c.set_tool(vektools.MeasureTool(c, lambda a, b: self._scaled(a, b)))
        self._tool_changed('meritko')
        c.said.emit('Měřítko: dva body, mezi kterými je skutečná délka známá (třeba konce kóty).')

    def _scaled(self, a, b):
        from ..core import vekgeo
        self.ask_scale(vekgeo.dist(a, b))
        self.use('vyber')

    def ask_scale(self, px, text=None):
        d = self.canvas.d
        if text is None:
            text, ok = QInputDialog.getText(self, 'Měřítko výkresu', f'Skutečná délka ukázané čáry ({fmt(px)} bodů), třeba 3500 mm nebo 3,5 m:',
                                            text=f'{fmt(d.real(px))} {d.unit}' if d.per_px else '')
            if not ok:
                return False
        m = re.fullmatch(r'\s*([\d.,\s]+?)\s*(mm|cm|m|km)?\s*', text)
        try:
            v = number(m[1])
            if v <= 0:
                raise ValueError
        except (ValueError, TypeError):
            self.status.setText(f'Délce „{text}“ nerozumím. Stačí číslo a jednotka: mm, cm, m nebo km.')
            return False
        unit = m[2] or d.unit
        assert unit in UNITS
        d.set_meta(f'Měřítko: {fmt(px)} b = {fmt(v)} {unit}', per_px=v / px, unit=unit)
        self.canvas.touch()
        self.status.setText(f'Měřítko nastavené, míry jsou v {unit}. Celý výkres má {d.label(d.size[0])} × {d.label(d.size[1])}.')
        return True

    # ---------- výběr a úpravy ----------
    def _ids(self):
        c = self.canvas
        return {i for i in c.sel if i in c.d.shapes and c.d.editable(c.d.shapes[i])}

    def _one(self, fn):
        if len(self.canvas.sel) == 1:
            fn(next(iter(self.canvas.sel)))

    def apply(self, text, new):
        if new:
            self.canvas.do(text, new)
        else:
            self.status.setText(f'{text}: s tímhle výběrem to nejde.')

    def select_all(self):
        c = self.canvas
        c.select([s.id for s in c.d.visible() if c.d.editable(s)])

    def delete(self):
        ids = self._ids()
        if ids:
            self.canvas.do(f'Smazáno: {self._what(ids)}', dict.fromkeys(ids))
            self.canvas.selected.emit()

    def _what(self, ids):
        return vektools.name(self.canvas.d.shapes[next(iter(ids))]) if len(ids) == 1 else f'{len(ids)} tvarů'

    def copy(self):
        """Do schránky programu jako tvary, do systémové jako obrázek (do Wordu, mailu)."""
        c = self.canvas
        self.clip, self._pasted = [c.d.shapes[i] for i in sorted(c.sel)], 0
        if self.clip:
            from ..core import vekgeo as geo
            from .vekpaint import to_image
            b, pad = geo.bounds(self.clip), 4 + max(s.w for s in self.clip)
            part = Drawing(b[2] - b[0] + 2 * pad, b[3] - b[1] + 2 * pad)
            part.layers, part.cuts, part.per_px, part.unit = c.d.layers, c.d.cuts, c.d.per_px, c.d.unit
            part.shapes = {s.id: geo.move(s, pad - b[0], pad - b[1]) for s in self.clip}
            QGuiApplication.clipboard().setImage(to_image(part, min(3000, max(1200, round(max(part.size))))))
            self.status.setText(f'Zkopírováno: {self._what(c.sel)}. Ctrl+V vloží kopii sem, v jiném programu se vloží obrázek.')

    def cut(self):
        self.copy()
        self.delete()

    def paste(self):
        if self.clip:
            self._pasted += 1
            step = 18 / self.canvas.zoom * self._pasted
            new = vekedit.copies(self.canvas.d, self.clip, step, step)
            self.canvas.do('Vložená kopie', new, select=True)

    def duplicate(self):
        c = self.canvas
        if c.sel:
            step = 18 / c.zoom
            c.do('Kopie', vekedit.copies(c.d, [c.d.shapes[i] for i in sorted(c.sel)], step, step), select=True)

    def group(self):
        c, ids = self.canvas, self._ids()
        if len(ids) > 1:
            g = max((s.group for s in c.d.shapes.values()), default=0) + 1
            c.do(f'Skupina z {len(ids)} tvarů', {i: replace(c.d.shapes[i], group=g) for i in ids})

    def ungroup(self):
        c = self.canvas
        self.apply('Rozdělená skupina', {i: replace(c.d.shapes[i], group=0) for i in self._ids() if c.d.shapes[i].group})

    def _menu(self, pos):
        c, d, m = self.canvas, self.canvas.d, QMenu(self)
        ids, (x, y) = self._ids(), c.to_doc(pos)
        if ids:
            kinds = {d.shapes[i].kind for i in ids}
            if len(ids) == 1 and kinds & {'text', 'kota', 'poznamka'}:
                m.addAction('Přepsat…\tF2', lambda: self._one(c.edit_shape))
            m.addAction('Kopírovat\tCtrl+C', self.copy)
            m.addAction('Kopie vedle\tCtrl+D', self.duplicate)
            m.addAction('Smazat\tDel', self.delete)
            m.addSeparator()
            t = m.addMenu('Otočit a převrátit')
            for text, fn in (('O 90° vlevo', lambda: vekedit.turn(d, ids, 90)), ('O 90° vpravo', lambda: vekedit.turn(d, ids, -90)),
                             ('Převrátit vodorovně', lambda: vekedit.flip(d, ids)), ('Převrátit svisle', lambda: vekedit.flip(d, ids, True))):
                t.addAction(text, lambda text=text, fn=fn: self.apply(text, fn()))
            t.addAction('O úhel…', self._turn_by)
            t.addAction('Zvětšit nebo zmenšit…', self._resize_by)
            if len(ids) > 1:
                a = m.addMenu('Zarovnat')
                for q in ZAROVNAT:
                    if q:
                        a.addAction(q[1], lambda q=q: self.apply(f'Zarovnáno: {q[1].lower()}', vekedit.align(d, ids, q[0])))
                    else:
                        a.addSeparator()
                m.addAction('Seskupit\tCtrl+G', self.group)
            if any(d.shapes[i].group for i in ids):
                m.addAction('Zrušit skupinu\tCtrl+Shift+G', self.ungroup)
            if kinds <= {'cara', 'lomena'}:
                if len(ids) > 1:
                    m.addAction('Spojit čáry', lambda: self.apply('Spojené čáry', vekedit.join(d, ids)))
                if 'lomena' in kinds:
                    m.addAction('Rozložit na jednotlivé čáry', lambda: self.apply('Rozložená čára', vekedit.explode(d, ids)))
                if kinds == {'cara'} and len(ids) == 1:
                    i = next(iter(ids))
                    m.addAction('Rozdělit tady', lambda: self.apply('Rozdělená čára', vekedit.split(d, i, x, y)))
                    m.addAction('Měřítko podle této čáry…', self.scale)
            lay = m.addMenu('Do vrstvy')
            for q in d.layers:
                lay.addAction(q.name, lambda q=q: c.do(f'Do vrstvy {q.name}', {i: replace(d.shapes[i], layer=q.name) for i in ids}))
            m.addSeparator()
        elif self.clip:
            m.addAction('Vložit\tCtrl+V', self.paste)
        m.addAction('Vybrat vše\tCtrl+A', self.select_all)
        m.addAction('Celý výkres do okna\tCtrl+0', c.fit)
        m.popup(c.mapToGlobal(pos.toPoint()))
        self._popup = m

    def _turn_by(self):
        v, ok = QInputDialog.getDouble(self, 'Otočit', 'Úhel ve stupních (kladný = proti směru hodin):', 45, -360, 360, 2)
        if ok:
            self.apply(f'Otočení o {fmt(v)}°', vekedit.turn(self.canvas.d, self._ids(), v))

    def _resize_by(self):
        v, ok = QInputDialog.getDouble(self, 'Velikost', 'Nová velikost v procentech:', 100, 1, 10000, 1)
        if ok:
            self.apply(f'Velikost {fmt(v)} %', vekedit.resize(self.canvas.d, self._ids(), v / 100))

    # ---------- soubory ----------
    def _backdrop(self):
        """Předloha pro uložení (spočítá se jednou)."""
        if not self.back and self.pil is not None:
            self.back = vekfiles.background_bytes(self.pil)
        return self.back

    def _autosave(self):
        d = self.canvas.d
        if d.dirty and self.canvas.tool.base is None:
            try:
                self.rescue.write(d, self._backdrop())
            except OSError:
                pass                                             # záloha navíc; o chybě při uložení se uživatel dozví

    def save(self):
        """SVG vedle originálu. Poprvé pod volným jménem, pak do téhož souboru (předchozí podoba je v Zpět hlavního okna)."""
        c = self.canvas
        c._place_editor()
        if not (c.d.shapes or c.d.changes):
            return ''
        path = self.path
        if not path:
            if self.source:
                path = vekfiles.default_path(self.source)
            else:
                path, _ = QFileDialog.getSaveFileName(self, 'Uložit výkres', os.path.splitext(self.name)[0] + '.svg', 'SVG (*.svg)')
                if not path:
                    return ''
        try:
            vekfiles.save_svg(self.win, c.d, path, self._backdrop() if self.win.s.get('vektor.embed') else b'')
        except OSError as e:
            QMessageBox.warning(self, 'Uložit výkres', f'Uložení se nepovedlo: {e}')
            return ''
        self.path = path
        self._auto.stop()
        self.rescue.drop()
        c.touch()
        self.status.setText(f'Uloženo: {path}')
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
        self._auto.stop()
        self._grow.stop()
        self.rescue.drop()
        if self.job is not None:
            self.job.stop()
            self.job.wait(15000)
        if self.win._vektor is self:
            self.win._vektor = None
        super().closeEvent(ev)
        self.deleteLater()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key.Key_Escape:
            self.close()                                         # stejná otázka jako u křížku
            return
        super().keyPressEvent(ev)
