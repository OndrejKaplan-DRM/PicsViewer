"""Panely editoru výkresu: vlastnosti vybraných tvarů, vrstvy, seznam změn a komentáře."""
import time
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ...core import vekedit, vekgeo as geo
from ...core.vektor import KINDS, MAIN, Layer, fmt, number

DASHES = (('Plná', ()), ('Čárkovaná', (4, 2.5)), ('Tečkovaná', (.1, 2.2)), ('Dlouhá čárka', (9, 3)))      # násobky tloušťky


def swatch(color):
    pm = QPixmap(14, 14)
    pm.fill(QColor(color))
    return QIcon(pm)


def buttons(layout, *items):
    """Řada tlačítek (text, nápověda, funkce); vrací je."""
    row, out = QHBoxLayout(), []
    for text, tip, fn in items:
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setAutoDefault(False)
        b.clicked.connect(lambda _c=False, fn=fn: fn())
        row.addWidget(b)
        out.append(b)
    layout.addLayout(row)
    return out


class PropsPanel(QWidget):
    """Vlastnosti výběru. Čísla jsou v jednotkách výkresu, měnit jdou přímo tady."""

    def __init__(self, canvas):
        super().__init__()
        self.c = canvas
        lay = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setWordWrap(True)
        lay.addWidget(self.title)
        self.box = QWidget()
        lay.addWidget(self.box)
        lay.addStretch(1)
        self.fields = {}
        canvas.selected.connect(self.refresh)
        canvas.changed.connect(self.refresh)
        self.refresh()

    def chosen(self):
        return [self.c.d.shapes[i] for i in sorted(self.c.sel) if i in self.c.d.shapes]

    def refresh(self):
        if self.c.d is None:
            return
        old = self.box
        typing = next((k for k, w in self.fields.items() if w.hasFocus()), None)
        self.box, self.fields = QWidget(), {}
        form = QFormLayout(self.box)
        form.setContentsMargins(0, 0, 0, 0)
        shapes = self.chosen()
        d = self.c.d
        if not shapes:
            n = len(d.shapes)
            self.title.setText(f'Nic není vybrané. Výkres má {n} tvarů.' + ('' if d.per_px else
                               '\n\nMíry jsou v bodech obrázku (b). Skutečné jednotky zapne tlačítko Měřítko: '
                               'stačí ukázat čáru, u které je délka známá.'))
        elif len(shapes) == 1:
            self._one(form, shapes[0])
        else:
            total = sum(geo.length(s) for s in shapes if s.kind in ('cara', 'lomena', 'kruh', 'oblouk'))
            self.title.setText(f'<b>Vybráno tvarů: {len(shapes)}</b><br>Délka čar celkem {d.label(total)}')
        if shapes:
            self._common(form, shapes)
        self.layout().replaceWidget(old, self.box)
        old.hide()                                               # smaže se až po návratu do smyčky, do té doby by prosvítalo
        old.deleteLater()
        if typing in self.fields:                                # po Enteru jde psát dál, Tab vede na další políčko
            self.fields[typing].setFocus()
            if isinstance(self.fields[typing], QLineEdit):
                self.fields[typing].selectAll()

    def _row(self, form, key, title, value, apply):
        e = QLineEdit(value)
        e.setMaximumWidth(150)

        def done():
            if e.text() == value:
                return
            try:
                apply(e.text())
            except ValueError:
                e.setText(value)
                self.c.said.emit(f'{title}: tomu nerozumím. Stačí číslo, například 12,5.')
        e.editingFinished.connect(done)
        form.addRow(title, e)
        self.fields[key] = e
        return e

    def _num(self, form, s, key, title, value, change, px=True):
        """Číselné pole; `change(tvar, číslo v bodech nebo stupních)` vrátí nový tvar."""
        d = self.c.d

        def apply(text):
            v = number(text)
            new = change(d.shapes[s.id], d.pixels(v) if px else v)
            self.c.do(f'{title}: {text}', vekedit.reshape(d, s.id, new))
        self._row(form, key, title, fmt(d.real(value) if px else value, 2), apply)

    def _one(self, form, s):
        d = self.c.d
        state = {'nove': 'nové', 'zmenene': 'změněné proti předloze'}.get(d.mark(s), '')
        area = geo.area(s)
        info = [t for t in (state, f'plocha {fmt(d.real(d.real(area)))} {d.unit_name()}²' if area else '',
                            f'obvod {d.label(geo.length(s))}' if area else '') if t]
        rect = geo.is_rect(s)
        self.title.setText(f'<b>{"Obdélník" if rect else KINDS[s.kind].capitalize()}</b>' + (f'<br>{", ".join(info)}' if info else ''))
        if s.kind == 'cara':
            self._num(form, s, 'delka', 'Délka', geo.length(s),
                      lambda q, v: geo.set_point(q, 1, *geo.polar(q.pts[0], v, geo.angle(*q.pts))))
            self._num(form, s, 'uhel', 'Úhel °', geo.angle(*s.pts),
                      lambda q, v: geo.set_point(q, 1, *geo.polar(q.pts[0], geo.length(q), v)), False)
            for i, word in enumerate(('Začátek', 'Konec')):
                self._num(form, s, f'x{i + 1}', f'{word} X', s.pts[i][0], lambda q, v, i=i: geo.set_point(q, i, v, q.pts[i][1]))
                self._num(form, s, f'y{i + 1}', f'{word} Y', s.pts[i][1], lambda q, v, i=i: geo.set_point(q, i, q.pts[i][0], v))
        elif rect:
            w, h = geo.dist(*s.pts[:2]), geo.dist(*s.pts[1:3])
            self._num(form, s, 'sirka', 'Šířka', w, lambda q, v: geo.set_sides(q, max(v, .01), geo.dist(*q.pts[1:3])))
            self._num(form, s, 'vyska', 'Výška', h, lambda q, v: geo.set_sides(q, geo.dist(*q.pts[:2]), max(v, .01)))
        elif s.kind in ('kruh', 'oblouk'):
            self._num(form, s, 'polomer', 'Poloměr', s.r, lambda q, v: replace(q, r=max(v, .01)))
            self._num(form, s, 'prumer', 'Průměr', 2 * s.r, lambda q, v: replace(q, r=max(v / 2, .01)))
            self._num(form, s, 'x', 'Střed X', s.pts[0][0], lambda q, v: geo.set_point(q, 'stred', v, q.pts[0][1]))
            self._num(form, s, 'y', 'Střed Y', s.pts[0][1], lambda q, v: geo.set_point(q, 'stred', q.pts[0][0], v))
        elif s.kind in ('text', 'kota', 'poznamka'):
            from .vektools import rewrite
            e = self._row(form, 'text', 'Text', s.text.replace('\n', ' / '),
                          lambda t: rewrite(self.c, s.id, t.replace(' / ', '\n')))
            e.setPlaceholderText({'kota': f'měří {d.dim_text(replace(s, text=""))}', 'text': 'obrys z předlohy'}.get(s.kind, ''))
            e.setMaximumWidth(400)
            self._num(form, s, 'vyska', 'Výška písma', s.size, lambda q, v: replace(q, size=max(v, .1)))
            if s.kind == 'text':
                self._num(form, s, 'natoceni', 'Natočení °', -s.rot % 360, lambda q, v: replace(q, rot=-v), False)

    def _common(self, form, shapes):
        d = self.c.d
        first = shapes[0]

        def every(text, change):
            self.c.do(text, {s.id: change(s) for s in self.chosen()})
        lay = QComboBox()
        lay.addItems([q.name for q in d.layers])
        same = {s.layer for s in shapes}
        lay.setCurrentIndex(lay.findText(first.layer) if len(same) == 1 else -1)
        lay.activated.connect(lambda _i: every(f'Do vrstvy {lay.currentText()}', lambda s: replace(s, layer=lay.currentText())))
        form.addRow('Vrstva', lay)
        self.fields['vrstva'] = lay
        lines = [s for s in shapes if s.kind not in ('text', 'poznamka')]
        if lines:
            w = {round(s.w, 2) for s in lines}
            self._row(form, 'tloustka', 'Tloušťka', fmt(w.pop(), 2) if len(w) == 1 else '',
                      lambda t: every(f'Tloušťka: {t}', lambda s: replace(s, w=max(0.0, number(t))) if s in lines else s))
            dash = QComboBox()
            for t, v in DASHES:
                dash.addItem(t, v)
            k = min(range(len(DASHES)), key=lambda i: abs(sum(DASHES[i][1]) - sum(first.dash) / (first.w or 1)))
            dash.setCurrentIndex(k if first.dash else 0)
            dash.activated.connect(lambda i: every(f'Čára: {DASHES[i][0].lower()}', lambda s: replace(
                s, dash=tuple(v * (s.w or 1) for v in DASHES[i][1])) if s in lines else s))
            form.addRow('Druh čáry', dash)
            self.fields['druh'] = dash
        color = QPushButton('podle vrstvy' if not first.color else first.color)
        color.setIcon(swatch(first.color or (d.layer(first.layer) or Layer('')).color))
        color.setAutoDefault(False)
        color.clicked.connect(lambda: self._color(first, every))
        form.addRow('Barva', color)
        if all(s.kind == 'kruh' or s.kind == 'lomena' and s.closed for s in shapes):
            fill = QCheckBox('vyplněný tvar')
            fill.setChecked(bool(first.fill))
            fill.clicked.connect(lambda on: every('Výplň' if on else 'Bez výplně', lambda s: replace(
                s, fill='#000000' if on else '', w=s.w or self.c.style['w'])))
            form.addRow('', fill)
        if len(shapes) == 1 and first.kind != 'poznamka':
            e = self._row(form, 'komentar', 'Komentář', first.note,
                          lambda t: every(f'Komentář k tvaru: {t[:30]}' if t else 'Komentář smazán', lambda s: replace(s, note=t.strip())))
            e.setMaximumWidth(400)
            e.setPlaceholderText('co ověřit nebo doplnit')

    def _color(self, s, every):
        now = QColor(s.color or (self.c.d.layer(s.layer) or Layer('')).color)
        c = QColorDialog.getColor(now, self, 'Barva tvaru')
        if c.isValid():
            every(f'Barva {c.name()}', lambda q: replace(q, color=c.name()))


class LayersPanel(QWidget):
    def __init__(self, canvas):
        super().__init__()
        self.c, self._busy = canvas, False
        lay = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Vrstva', 'Zamčená', 'Tvarů'])
        self.tree.setRootIsDecorated(False)
        head = self.tree.header()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.setToolTip('Zaškrtnutí ukáže nebo skryje vrstvu. Zamčená vrstva je vidět, ale nejde s ní hnout.')
        self.tree.itemChanged.connect(self._edited)
        self.tree.itemClicked.connect(lambda it, _c: self._use(it))
        lay.addWidget(self.tree)
        buttons(lay, ('Nová…', 'Přidá vrstvu; nové tvary se kreslí do ní', self.add),
                ('Barva…', 'Barva celé vrstvy', self.color), ('Smazat', 'Smaže vrstvu, tvary z ní přejdou do vrstvy Čáry', self.remove))
        buttons(lay, ('Vybrané sem', 'Přesune vybrané tvary do označené vrstvy', self.take),
                ('Vybrat vše z vrstvy', 'Vybere všechny tvary označené vrstvy', self.pick))
        canvas.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self._busy = True
        now = self.name()
        self.tree.clear()
        count = {}
        for s in self.c.d.shapes.values():
            count[s.layer] = count.get(s.layer, 0) + 1
        for q in self.c.d.layers:
            it = QTreeWidgetItem([q.name, '', str(count.get(q.name, 0))])
            it.setIcon(0, swatch(q.color))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Checked if q.visible else Qt.CheckState.Unchecked)
            it.setCheckState(1, Qt.CheckState.Checked if q.locked else Qt.CheckState.Unchecked)
            it.setData(0, Qt.ItemDataRole.UserRole, q.name)
            self.tree.addTopLevelItem(it)
            if q.name == (now or self.c.style['layer']):
                self.tree.setCurrentItem(it)
        self._busy = False

    def name(self):
        it = self.tree.currentItem()
        return it.data(0, Qt.ItemDataRole.UserRole) if it is not None else ''

    def _set(self, text, change, shapes=None):
        """Změna vrstev (a případně tvarů) jako jeden vratný krok."""
        layers = [replace(q) for q in self.c.d.layers]
        change(layers)
        with self.c.d.step(text, layers=layers) as k:
            vekedit.put(k, shapes or {})
        self.c.touch()

    def _use(self, it):
        self.c.style['layer'] = it.data(0, Qt.ItemDataRole.UserRole)
        self.c.said.emit(f'Nové tvary se kreslí do vrstvy {self.c.style["layer"]}.')

    def _edited(self, it, _col):
        if self._busy:
            return
        old, new = it.data(0, Qt.ItemDataRole.UserRole), it.text(0).strip()
        q = self.c.d.layer(old)
        seen, lock = it.checkState(0) == Qt.CheckState.Checked, it.checkState(1) == Qt.CheckState.Checked
        if new and new != old and self.c.d.layer(new) is None:
            def rename(layers):
                next(v for v in layers if v.name == old).name = new
            self._set(f'Vrstva {old} → {new}', rename, {s.id: replace(s, layer=new) for s in self.c.d.shapes.values() if s.layer == old})
            if self.c.style['layer'] == old:
                self.c.style['layer'] = new
        elif q is not None and (seen, lock) != (q.visible, q.locked):
            word = ('zobrazená' if seen else 'skrytá') if seen != q.visible else 'zamčená' if lock else 'odemčená'

            def change(layers):
                v = next(v for v in layers if v.name == old)
                v.visible, v.locked = seen, lock
            self._set(f'Vrstva {old} {word}', change)
            self.c.sel = {i for i in self.c.sel if self.c.d.editable(self.c.d.shapes[i])}
            self.c.selected.emit()
        else:
            self.refresh()

    def add(self, name=''):
        if not name:
            name, ok = QInputDialog.getText(self, 'Nová vrstva', 'Jméno vrstvy:')
            if not ok:
                return
        name = name.strip()
        if name and self.c.d.layer(name) is None:
            self._set(f'Nová vrstva {name}', lambda layers: layers.append(Layer(name)))
        self.c.style['layer'] = name or self.c.style['layer']

    def color(self):
        q = self.c.d.layer(self.name())
        if q is None:
            return
        c = QColorDialog.getColor(QColor(q.color), self, f'Barva vrstvy {q.name}')
        if c.isValid():
            def change(layers):
                next(v for v in layers if v.name == q.name).color = c.name()
            self._set(f'Barva vrstvy {q.name}', change)

    def remove(self):
        name = self.name()
        if name and name != MAIN:
            self._set(f'Smazaná vrstva {name}', lambda layers: layers.remove(next(v for v in layers if v.name == name)),
                      {s.id: replace(s, layer=MAIN) for s in self.c.d.shapes.values() if s.layer == name})
            self.c.style['layer'] = MAIN

    def take(self):
        if self.name() and self.c.sel:
            self.c.do(f'Do vrstvy {self.name()}', {i: replace(self.c.d.shapes[i], layer=self.name()) for i in self.c.sel})

    def pick(self):
        self.c.select([s.id for s in self.c.d.visible() if s.layer == self.name() and self.c.d.editable(s)])


class ChangesPanel(QWidget):
    """Seznam změn. Každou jde vrátit zvlášť, i když po ní přišly další."""

    def __init__(self, canvas):
        super().__init__()
        self.c = canvas
        lay = QVBoxLayout(self)
        self.stats = QLabel()
        self.stats.setWordWrap(True)
        self.show_box = QCheckBox('Ukázat změny proti předloze barevně')
        self.show_box.setToolTip('Zeleně nové, oranžově změněné, červeně smazané')
        self.show_box.toggled.connect(self._toggle)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.itemClicked.connect(lambda it: self.c.show_shape(self._change(it).after) if self._change(it) else None)
        for w in (self.stats, self.show_box, self.list):
            lay.addWidget(w)
        self.btn_one, self.btn_to = buttons(
            lay, ('Vrátit jen tuto změnu', 'Vrátí označenou změnu a novější nechá být', self.revert),
            ('Vrátit až sem', 'Vrátí i všechno, co se stalo po ní', self.back_to))
        canvas.changed.connect(self.refresh)
        self.refresh()

    def _toggle(self, on):
        self.c.show_changes = on
        self.c.touch(False)

    def _change(self, it=None):
        it = it or self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it is not None else None

    def refresh(self):
        d = self.c.d
        marks = [d.mark(s) for s in d.shapes.values()]
        self.stats.setText(f'Proti předloze: nové {marks.count("nove")}, změněné {marks.count("zmenene")}, smazané {len(d.removed())}.')
        self.list.clear()
        for undone, items in ((True, d.undone), (False, d.changes[::-1][:500])):
            for c in items:
                it = QListWidgetItem(time.strftime('%H:%M  ', time.localtime(c.t)) + c.text + ('   (vráceno)' if undone else ''))
                if undone:
                    it.setForeground(QColor(150, 150, 150))
                it.setData(Qt.ItemDataRole.UserRole, None if undone else c)
                self.list.addItem(it)

    def revert(self, change=None, ask=True):
        change = change or self._change()
        if change is None:
            self.c.said.emit('Nejdřív označit změnu v seznamu.')
            return
        later = self.c.d.later(change)
        if later and ask and QMessageBox.question(
                self, 'Vrátit změnu', f'Od té doby se znovu měnilo: {len(later)} (tvary, vrstvy nebo měřítko). Vrátí se i tyhle '
                'pozdější úpravy. Pokračovat? (Jde to vzít zpátky tlačítkem Zpět.)') != QMessageBox.StandardButton.Yes:
            return
        self.c.d.revert(change)
        self.c.touch()

    def back_to(self):
        change = self._change()
        if change is not None:
            while self.c.d.undo() is not change:
                pass
            self.c.touch()


class NotesPanel(QWidget):
    def __init__(self, canvas):
        super().__init__()
        self.c = canvas
        lay = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.itemClicked.connect(lambda it: self.c.show_shape([it.data(Qt.ItemDataRole.UserRole)]))
        self.list.itemDoubleClicked.connect(lambda _it: self.edit())
        self.empty = QLabel('Zatím bez komentářů. Vznikají nástrojem Komentář, nebo u vybraného tvaru na kartě Vlastnosti.')
        self.empty.setWordWrap(True)
        lay.addWidget(self.empty)
        lay.addWidget(self.list)
        buttons(lay, ('Přidat', 'Klik do výkresu a napsat', self.add), ('Upravit', 'Přepsat označený komentář', self.edit),
                ('Smazat', 'Smaže označený komentář', self.remove))
        canvas.changed.connect(self.refresh)
        self.refresh()

    def notes(self):
        d = self.c.d
        own = [s for s in d.shapes.values() if s.kind == 'poznamka']
        return [(s.id, f'{n}.  {s.text}') for n, s in enumerate(own, 1)] + \
               [(s.id, f'{KINDS[s.kind].capitalize()}:  {s.note}') for s in d.shapes.values() if s.note]

    def refresh(self):
        self.list.clear()
        for i, text in self.notes():
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, i)
            self.list.addItem(it)
        self.empty.setVisible(not self.list.count())
        self.list.setVisible(bool(self.list.count()))

    def add(self):
        from .vektools import NoteTool
        self.c.set_tool(NoteTool(self.c))

    def _shape(self):
        it = self.list.currentItem()
        return self.c.d.shapes.get(it.data(Qt.ItemDataRole.UserRole)) if it is not None else None

    def edit(self):
        s = self._shape()
        if s is None:
            return
        text, ok = QInputDialog.getMultiLineText(self, 'Komentář', 'Text komentáře:', s.text if s.kind == 'poznamka' else s.note)
        if ok and text.strip():
            new = replace(s, text=text.strip()) if s.kind == 'poznamka' else replace(s, note=text.strip())
            self.c.do(f'Upravený komentář: {text.strip()[:30]}', {s.id: new})

    def remove(self):
        s = self._shape()
        if s is not None:
            self.c.do('Smazaný komentář', {s.id: None if s.kind == 'poznamka' else replace(s, note='')})
