"""Dialogy nástrojů: cíle rychlého třídění (klávesy 1–9) a přiřazení přípon ve Windows."""
import os

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton, QScrollArea, QVBoxLayout,
                               QWidget)

from ..core import assoc, formatdb
from .winsize import fit

SORT_KEYS = [str(i) for i in range(1, 10)]


def sort_targets(settings):
    """{číslice: cesta} z oddílu [Sort] nastavení."""
    return {k: v for k in SORT_KEYS if (v := settings.get_raw('Sort', k))}


def sort_label(path):
    return os.path.basename(path.rstrip('\\/')) or path


class SortTargetsDialog(QDialog):
    def __init__(self, parent, settings, focus=''):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle('Rychlé třídění – cílové složky')
        fit(self, 640, 420)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel('V prohlížeči zapněte třídění klávesou <b>T</b>. Pak číslice <b>1–9</b> pošle obrázek do '
                             'složky a ukáže další, <b>0</b> obrázek přeskočí. Každý krok vrátí Ctrl+Z.', wordWrap=True))
        grid = QGridLayout()
        self.edits = {}
        for r, k in enumerate(SORT_KEYS):
            grid.addWidget(QLabel(f'<b>{k}</b>'), r, 0)
            ed = QLineEdit(settings.get_raw('Sort', k))
            ed.setPlaceholderText('(nepoužito)')
            grid.addWidget(ed, r, 1)
            b = QPushButton('…')
            b.setFixedWidth(28)
            b.clicked.connect(lambda _=False, e=ed: self._browse(e))
            grid.addWidget(b, r, 2)
            self.edits[k] = ed
        lay.addLayout(grid)
        row = QHBoxLayout()
        self.r_move = QRadioButton('Přesouvat')
        self.r_copy = QRadioButton('Kopírovat')
        (self.r_copy if settings.get_raw('Sort', 'mode') == 'copy' else self.r_move).setChecked(True)
        row.addWidget(QLabel('Režim:'))
        row.addWidget(self.r_move)
        row.addWidget(self.r_copy)
        row.addStretch()
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if focus in self.edits:
            self.edits[focus].setFocus()

    def _browse(self, ed):
        d = QFileDialog.getExistingDirectory(self, 'Cílová složka', ed.text() or os.path.expanduser('~'))
        if d:
            ed.setText(os.path.normpath(d))

    def accept(self):
        for k, ed in self.edits.items():
            self.s.set_raw('Sort', k, ed.text().strip())
        self.s.set_raw('Sort', 'mode', 'copy' if self.r_copy.isChecked() else 'move')
        super().accept()


GROUPS = [('Fotografie a běžné obrázky', ('jpeg', 'png', 'webp', 'heif', 'avif', 'jxl', 'gif', 'bmp', 'tiff')),
          ('RAW z fotoaparátů', ('raw',)), ('Ostatní obrázky a ikony', None)]


def _ext_groups():
    """Přípony obrázků podle skupin (jen formáty, které umí číst; dokumenty Office se nepřiřazují)."""
    out = {name: [] for name, _ in GROUPS}
    for f in formatdb.FORMATS:
        if f.cat not in ('image', 'raw', 'vector', 'medical'):
            continue
        if f.cat == 'raw':
            out[GROUPS[1][0]] += list(f.exts)
        elif f.id in GROUPS[0][1]:
            out[GROUPS[0][0]] += list(f.exts)
        else:
            out[GROUPS[2][0]] += list(f.exts)
    return {k: sorted(set(v)) for k, v in out.items()}


class AssocDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Přiřazení přípon (dvojklik v Průzkumníku)')
        fit(self, 700, 560)
        lay = QVBoxLayout(self)
        exe = assoc.exe_path()
        st = assoc.status() if assoc.available() else {}
        info = ('Program se zapíše jen pro vás (bez práv správce) do nabídky <i>Otevřít v programu</i> a do '
                '<i>Nastavení → Výchozí aplikace</i>. Windows nedovolí programu, aby se sám nastavil jako výchozí: '
                'po zápisu se otevře stránka Nastavení, kde u PicsVieweru zvolíte typy jedním kliknutím '
                '(nebo v Průzkumníku: pravé tlačítko → Otevřít v programu → PicsViewer → Vždy).')
        if not assoc.available():
            info = 'Přiřazení přípon je jen ve Windows.'
        elif not exe:
            info += '<br><b>Spuštěno ze zdrojového kódu – zápis do registru je možný jen ze sestaveného PicsViewer.exe.</b>'
        lab = QLabel(info)
        lab.setWordWrap(True)
        lay.addWidget(lab)
        if exe:
            lay.addWidget(QLabel(f'Program: <code>{exe}</code>'))
        area = QScrollArea()
        area.setWidgetResizable(True)
        inner = QWidget()
        il = QVBoxLayout(inner)
        self.checks = []
        for name, exts in _ext_groups().items():
            g = QGroupBox(name)
            gl = QGridLayout(g)
            for i, ext in enumerate(exts):
                cb = QCheckBox(ext + (f'  ({st[ext]})' if ext in st else ''))
                cb.setProperty('ext', ext)
                cb.setChecked(ext in st or (not st and name == GROUPS[0][0]))
                gl.addWidget(cb, i // 6, i % 6)
                self.checks.append(cb)
            il.addWidget(g)
        area.setWidget(inner)
        lay.addWidget(area, 1)
        row = QHBoxLayout()
        for text, fn in (('Vše', lambda: self._all(True)), ('Nic', lambda: self._all(False))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        self.b_reg = QPushButton('Zapsat a otevřít Nastavení Windows')
        self.b_reg.clicked.connect(self.do_register)
        self.b_unreg = QPushButton('Odebrat PicsViewer z registru')
        self.b_unreg.clicked.connect(self.do_unregister)
        for b in (self.b_reg, self.b_unreg):
            b.setEnabled(bool(exe) and assoc.available())
            row.addWidget(b)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _all(self, on):
        for cb in self.checks:
            cb.setChecked(on)

    def selected(self):
        return [cb.property('ext') for cb in self.checks if cb.isChecked()]

    def do_register(self):
        exts = self.selected()
        if not exts:
            return
        try:
            n = assoc.register(exts)
        except OSError as e:
            QMessageBox.warning(self, 'Přiřazení přípon', str(e))
            return
        QMessageBox.information(self, 'Přiřazení přípon', f'Zapsáno {n} přípon. Teď se otevře Nastavení Windows – '
                                'u PicsVieweru zvolte typy souborů, které má otevírat.')
        assoc.open_settings()
        self.accept()

    def do_unregister(self):
        try:
            n = assoc.unregister()
        except OSError as e:
            QMessageBox.warning(self, 'Přiřazení přípon', str(e))
            return
        QMessageBox.information(self, 'Přiřazení přípon', f'Odebráno ({n} přípon). Windows případně nabídnou výběr '
                                'jiného programu při příštím otevření.')
        self.accept()


