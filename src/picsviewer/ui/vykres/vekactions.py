"""Úpravy vybraných tvarů v okně Výkres: schránka, skupiny, zarovnání, otočení, měřítko a nabídka pravého tlačítka."""
import re
from dataclasses import replace

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QInputDialog, QMenu

from ...core import vekedit, vekgeo as geo
from ...core.vektor import UNITS, Drawing, fmt, many, number
from .. import keys
from . import vektools
from .vekselect import name

ZAROVNAT = (('vlevo', 'Vlevo'), ('stred', 'Na střed vodorovně'), ('vpravo', 'Vpravo'), None, ('nahoru', 'Nahoru'),
            ('prostred', 'Na střed svisle'), ('dolu', 'Dolů'), None, ('vodorovne', 'Stejné mezery vodorovně'),
            ('svisle', 'Stejné mezery svisle'))


class EditActions:
    """Přimíchává se do `VectorDialog`; potřebuje `canvas`, `status`, `clip` a `use`."""

    # ---------- měřítko ----------
    def scale(self):
        """Skutečná délka vybrané čáry, nebo dvou bodů, které uživatel ukáže."""
        c = self.canvas
        lines = [c.d.shapes[i] for i in c.sel if c.d.shapes[i].kind in ('cara', 'kota')]
        if len(lines) == 1:
            self.ask_scale(geo.length(lines[0]))
            return
        c.set_tool(vektools.MeasureTool(c, lambda a, b: self._scaled(a, b)))
        self._tool_changed('meritko')
        c.said.emit('Měřítko: dva body, mezi kterými je skutečná délka známá (třeba konce kóty).')

    def _scaled(self, a, b):
        self.ask_scale(geo.dist(a, b))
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
        return name(self.canvas.d.shapes[next(iter(ids))]) if len(ids) == 1 else many(len(ids), 'tvar', 'tvary', 'tvarů')

    def copy(self):
        """Do schránky programu jako tvary, do systémové jako obrázek (do Wordu, mailu)."""
        c = self.canvas
        self.clip, self._pasted = [c.d.shapes[i] for i in sorted(c.sel)], 0
        if self.clip:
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
                m.addAction(keys.labelled('Přepsat…', 'vector', 'edit'), lambda: self._one(c.edit_shape))
            m.addAction(keys.labelled('Kopírovat', 'vector', 'copy'), self.copy)
            m.addAction(keys.labelled('Kopie vedle', 'vector', 'duplicate'), self.duplicate)
            m.addAction(keys.labelled('Smazat', 'vector', 'delete'), self.delete)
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
                m.addAction(keys.labelled('Seskupit', 'vector', 'group'), self.group)
            if any(d.shapes[i].group for i in ids):
                m.addAction(keys.labelled('Zrušit skupinu', 'vector', 'ungroup'), self.ungroup)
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
            m.addAction(keys.labelled('Vložit', 'vector', 'paste'), self.paste)
        m.addAction(keys.labelled('Vybrat vše', 'vector', 'all'), self.select_all)
        m.addAction(keys.labelled('Celý výkres do okna', 'vector', 'fit'), c.fit)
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
