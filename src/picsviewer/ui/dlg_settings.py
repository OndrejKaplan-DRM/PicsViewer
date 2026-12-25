"""Dialog Nastavení generovaný ze schématu (settings.SCHEMA) + záložka Klávesy s kontrolou kolizí."""
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ..actions import BY_ID, Keymap
from ..settings import GROUPS, SCHEMA
from .winsize import fit


class ColorButton(QPushButton):
    def __init__(self, color):
        super().__init__(color)
        self.color = color
        self.clicked.connect(self._pick)
        self._paint()

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self)
        if c.isValid():
            self.color = c.name()
            self.setText(self.color)
            self._paint()

    def _paint(self):
        self.setStyleSheet(f'background:{self.color}; color:{"white" if QColor(self.color).lightness() < 128 else "black"}')


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, keymap):
        super().__init__(parent)
        self.setWindowTitle('Nastavení')
        fit(self, 720, 560)
        self.s = settings
        self.keys_changed = False
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        self.tabs = tabs
        self.widgets = {}
        for g in GROUPS:
            page = QWidget()
            form = QFormLayout(page)
            for key, opt in SCHEMA.items():
                if opt.group != g:
                    continue
                w = self._widget(key, opt)
                label = opt.label + (' (pokročilé)' if opt.level == 3 else '')
                if opt.type == 'bool':
                    w.setText(label)
                    form.addRow('', w)
                else:
                    form.addRow(label + ':', w)
                if opt.tip:
                    w.setToolTip(opt.tip)
                self.widgets[key] = w
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(page)
            tabs.addTab(sc, g)
        tabs.addTab(self._keys_tab(keymap), 'Klávesy')
        info = QLabel(f'Nastavení se ukládá do: {settings.path}')
        info.setWordWrap(True)
        lay.addWidget(tabs)
        lay.addWidget(info)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                              | QDialogButtonBox.StandardButton.RestoreDefaults)
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.StandardButton.RestoreDefaults).setText('Výchozí hodnoty')
        bb.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self._defaults)
        lay.addWidget(bb)

    def focus(self, key):
        """Otevře kartu s volbou a dá na ni kurzor (z hledání funkcí)."""
        w = self.widgets.get(key)
        if w is None:
            return
        g = SCHEMA[key].group
        if g in GROUPS:
            self.tabs.setCurrentIndex(GROUPS.index(g))
        sc = self.tabs.currentWidget()
        if hasattr(sc, 'ensureWidgetVisible'):
            sc.ensureWidgetVisible(w)
        w.setFocus()
        w.setStyleSheet('background: #ffffb0; color: black; selection-background-color: #ffffb0; selection-color: black')

    def _widget(self, key, opt, value=None):
        v = self.s.get(key) if value is None else value
        if opt.type == 'bool':
            w = QCheckBox()
            w.setChecked(bool(v))
        elif opt.type == 'int':
            w = QSpinBox(minimum=int(opt.min), maximum=int(opt.max) if opt.max else 10 ** 6, value=int(v))
        elif opt.type == 'float':
            w = QDoubleSpinBox(minimum=opt.min, maximum=opt.max or 1e6, value=float(v), decimals=1)
        elif opt.type == 'choice':
            w = QComboBox()
            for val, text in opt.choices:
                w.addItem(text, val)
            w.setCurrentIndex(max(0, w.findData(v)))
        elif opt.type == 'color':
            w = ColorButton(v)
        else:
            w = QLineEdit(str(v))
        return w

    @staticmethod
    def _value(opt, w):
        if opt.type == 'bool':
            return w.isChecked()
        if opt.type in ('int', 'float'):
            return w.value()
        if opt.type == 'choice':
            return w.currentData()
        if opt.type == 'color':
            return w.color
        return w.text().strip()

    def _set_widget(self, opt, w, v):
        if opt.type == 'bool':
            w.setChecked(bool(v))
        elif opt.type in ('int', 'float'):
            w.setValue(v)
        elif opt.type == 'choice':
            w.setCurrentIndex(max(0, w.findData(v)))
        elif opt.type == 'color':
            w.color = v
            w.setText(v)
            w._paint()
        else:
            w.setText(str(v))

    def _defaults(self):
        for key, w in self.widgets.items():
            self._set_widget(SCHEMA[key], w, SCHEMA[key].default)

    # ---------- klávesy ----------
    def _keys_tab(self, keymap):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel('Klávesy oddělujte středníkem. Předpona v: = jen v prohlížeči obrázku, b: = jen v seznamu '
                             'souborů. Příklad: „Ctrl+R; v:R“. Prázdné = bez klávesy.'))
        acts = [a for a in BY_ID.values()]
        self.keys_table = t = QTableWidget(len(acts), 3)
        t.setHorizontalHeaderLabels(['Funkce', 'Klávesy', 'Výchozí'])
        t.verticalHeader().hide()
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        for i, a in enumerate(acts):
            it = QTableWidgetItem(f'{a.label}  [{a.menu}]')
            it.setData(256, a.id)
            it.setFlags(it.flags() & ~it.flags().ItemIsEditable)
            t.setItem(i, 0, it)
            t.setItem(i, 1, QTableWidgetItem('; '.join(keymap.keys.get(a.id, []))))
            d = QTableWidgetItem('; '.join(a.keys))
            d.setFlags(d.flags() & ~d.flags().ItemIsEditable)
            t.setItem(i, 2, d)
        t.resizeColumnToContents(1)
        lay.addWidget(t)
        return page

    def _key_overrides(self):
        out = {}
        t = self.keys_table
        for i in range(t.rowCount()):
            aid = t.item(i, 0).data(256)
            val = '; '.join(k.strip() for k in t.item(i, 1).text().split(';') if k.strip())
            if val != '; '.join(BY_ID[aid].keys):
                out[aid] = val
        return out

    def _accept(self):
        over = self._key_overrides()
        km = Keymap(over)
        col = km.collisions()
        if col:
            QMessageBox.warning(self, 'Kolize kláves', 'Tyto klávesy jsou použité víckrát:\n\n' + '\n'.join(col[:20]))
            return
        if over != self.s.section('Keys'):
            self.keys_changed = True
            self.s.set_section('Keys', over)
        for key, w in self.widgets.items():
            v = self._value(SCHEMA[key], w)
            if v == SCHEMA[key].default:
                self.s.reset(key)
            else:
                self.s.set(key, v)
        self.accept()
