"""Menší dialogy: jméno, cíl kopírování, konflikt jmen, průběh, oblíbené, klávesy, formáty, O programu."""
import datetime
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QProgressDialog, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser,
                               QVBoxLayout)

from .. import __version__, shortcuts
from ..actions import ACTIONS, MENU_ORDER
from ..core import formatdb, meta
from ..core.meta import short_size
from .winsize import fit


def ask_name(parent, title, label, text, select_stem=False):
    d = QInputDialog(parent)
    d.setWindowTitle(title)
    d.setLabelText(label)
    d.setTextValue(text)
    d.resize(420, d.sizeHint().height())
    if select_stem:
        def sel():
            le = d.findChild(QLineEdit)
            if le:
                stem = os.path.splitext(text)[0]
                le.setSelection(0, len(stem))
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, sel)
    ok = d.exec()
    return d.textValue().strip(), bool(ok)


def ask_target(parent, move, entries, settings):
    """Dialog jako F5/F6 v Total Commanderu: cílová složka s nabídkou oblíbených a posledních cílů."""
    d = QDialog(parent)
    d.setWindowTitle('Přesunout' if move else 'Kopírovat')
    lay = QVBoxLayout(d)
    what = f'„{entries[0].name}“' if len(entries) == 1 else f'{len(entries)} položek'
    lay.addWidget(QLabel(f'{"Přesunout" if move else "Kopírovat"} {what} do:'))
    row = QHBoxLayout()
    combo = QComboBox()
    combo.setEditable(True)
    combo.setMinimumWidth(460)
    seen = set()
    for p in settings.get_list('Recent', 'targets') + [p for _, p in settings.favorites()]:
        if p.lower() not in seen:
            seen.add(p.lower())
            combo.addItem(p)
    row.addWidget(combo, 1)
    b = QPushButton('…')
    b.setFixedWidth(28)
    b.clicked.connect(lambda: _browse(d, combo))
    row.addWidget(b)
    lay.addLayout(row)
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    lay.addWidget(bb)
    combo.lineEdit().selectAll()
    if not d.exec():
        return None
    path = os.path.expandvars(combo.currentText().strip().strip('"'))
    if not path:
        return None
    if not os.path.isabs(path) and parent.cwd:
        path = os.path.join(parent.cwd, path)
    return os.path.normpath(path)


def _browse(d, combo):
    p = QFileDialog.getExistingDirectory(d, 'Cílová složka', combo.currentText())
    if p:
        combo.setEditText(os.path.normpath(p))


def _facts(path):
    """Velikost a čas změny jako „1,2 MB, 24. 12. 2026 21:05“; pro složku a obsah archivu jen co je známo."""
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return '', 0, 0
    when = datetime.datetime.fromtimestamp(st.st_mtime)
    text = f'{when.day}. {when.month}. {when.year} {when:%H:%M}'
    if not os.path.isdir(path):
        text = f'{short_size(st.st_size)}, {text}'
    return text, st.st_size, st.st_mtime


def ask_changed_outside(parent, path, new_name, undoable):
    """Upravený soubor mezitím uložil jiný program: 'new' = úpravy vedle do nového, 'over' = přepsat, '' = zrušit."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle('Soubor se mezitím změnil')
    box.setText(f'„{os.path.basename(path)}“ od otevření uložil jiný program, na disku je teď {_facts(path)[0]}.\n\n'
                + ('Přepsanou verzi vrátí Ctrl+Z.' if undoable else 'POZOR: záloha změn je vypnutá, přepsaná verze se ztratí.'))
    b_new = box.addButton(f'Uložit jako {new_name}', QMessageBox.ButtonRole.AcceptRole)
    b_over = box.addButton('Přepsat', QMessageBox.ButtonRole.DestructiveRole)
    b_cancel = box.addButton('Zrušit', QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(b_new)
    box.setEscapeButton(b_cancel)
    box.exec()
    return {b_new: 'new', b_over: 'over'}.get(box.clickedButton(), '')


class ConflictAsker:
    """Soubor nebo složka v cíli už je: Přepsat (Sloučit) / Přeskočit / Přidat číslo / Zrušit.

    „Použít pro všechny další“ si pamatuje zvlášť pro soubory a zvlášť pro složky: souhlas se sloučením složek
    nesmí znamenat souhlas s přepsáním souborů v nich.
    """

    def __init__(self, parent):
        self.parent = parent
        self.remember = {}

    def ask(self, src, dst):
        folder = os.path.isdir(dst)
        if folder in self.remember:
            return self.remember[folder]
        box = QMessageBox(self.parent)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle('Složka už existuje' if folder else 'Soubor už existuje')
        box.setText(self._text(src, dst, folder))
        b_over = box.addButton('Sloučit' if folder else 'Přepsat', QMessageBox.ButtonRole.AcceptRole)
        b_skip = box.addButton('Přeskočit', QMessageBox.ButtonRole.RejectRole)
        b_ren = box.addButton('Přidat číslo (2)', QMessageBox.ButtonRole.ActionRole)
        b_cancel = box.addButton('Zrušit', QMessageBox.ButtonRole.DestructiveRole)
        cb = QCheckBox('Použít pro všechny další ' + ('složky' if folder else 'soubory'))
        box.setCheckBox(cb)
        box.setDefaultButton(b_ren)
        box.setEscapeButton(b_cancel)
        box.exec()
        choice = {b_over: 'overwrite', b_skip: 'skip', b_ren: 'rename'}.get(box.clickedButton(), 'cancel')
        if cb.isChecked() and choice != 'cancel':
            self.remember[folder] = choice
        return choice

    @staticmethod
    def _text(src, dst, folder):
        have, size, when = _facts(dst)
        new, nsize, nwhen = _facts(src)
        note = ''
        if new and not folder:
            note = ('stejná velikost i čas' if (size, int(when)) == (nsize, int(nwhen)) else
                    'novější je ten v cíli' if when > nwhen else 'novější je zdroj' if nwhen > when else 'stejný čas, jiná velikost')
        text = f'V cíli už je:\n{dst}\n{have}\n\nZdroj:\n{src}' + (f'\n{new}' if new else '') + (f'\n\n({note})' if note else '')
        return text + ('\n\nSloučit = soubory se přidají do existující složky, na stejná jména se program zeptá.' if folder else '')


class Progress:
    def __init__(self, parent, title, total):
        self.dlg = QProgressDialog(title, 'Zrušit', 0, max(1, total), parent)
        self.dlg.setWindowTitle(title)
        self.dlg.setMinimumDuration(400)
        self.dlg.setWindowModality(Qt.WindowModality.WindowModal)

    def step(self, i, total, name):
        self.dlg.setValue(i)
        self.dlg.setLabelText(name)
        QApplication.processEvents()
        return not self.dlg.wasCanceled()

    def close(self):
        self.dlg.setValue(self.dlg.maximum())
        self.dlg.close()


def edit_favorites(parent, favs):
    d = QDialog(parent)
    d.setWindowTitle('Oblíbené složky')
    fit(d, 640, 360)
    lay = QVBoxLayout(d)
    t = QTableWidget(len(favs), 2)
    t.setHorizontalHeaderLabels(['Název', 'Cesta'])
    t.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    for i, (n, p) in enumerate(favs):
        t.setItem(i, 0, QTableWidgetItem(n))
        t.setItem(i, 1, QTableWidgetItem(p))
    lay.addWidget(QLabel('Pořadí určuje klávesy Ctrl+1 … Ctrl+9. Názvy a cesty lze přepsat přímo v tabulce.'))
    lay.addWidget(t)
    row = QHBoxLayout()
    for text, fn in (('Přidat…', lambda: _fav_add(d, t)), ('Odebrat', lambda: t.removeRow(t.currentRow())),
                     ('Nahoru', lambda: _fav_move(t, -1)), ('Dolů', lambda: _fav_move(t, 1))):
        b = QPushButton(text)
        b.clicked.connect(fn)
        row.addWidget(b)
    row.addStretch()
    lay.addLayout(row)
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    lay.addWidget(bb)
    if not d.exec():
        return None
    out = []
    for i in range(t.rowCount()):
        n, p = t.item(i, 0), t.item(i, 1)
        if n and p and p.text().strip():
            out.append((n.text().strip() or os.path.basename(p.text()), p.text().strip()))
    return out


def _fav_add(d, t):
    p = QFileDialog.getExistingDirectory(d, 'Přidat složku')
    if p:
        r = t.rowCount()
        t.insertRow(r)
        t.setItem(r, 0, QTableWidgetItem(os.path.basename(p) or p))
        t.setItem(r, 1, QTableWidgetItem(os.path.normpath(p)))


def _fav_move(t, d):
    r = t.currentRow()
    if 0 <= r < t.rowCount() and 0 <= r + d < t.rowCount():
        for c in range(2):
            a, b = t.takeItem(r, c), t.takeItem(r + d, c)
            t.setItem(r, c, b)
            t.setItem(r + d, c, a)
        t.setCurrentCell(r + d, 0)


class KeysHelp(QDialog):
    """F1: všechny akce a klávesy (generuje se z registru, takže vždy odpovídá skutečnosti). `window` = jen klávesy samostatného
    okna (`shortcuts.WINDOWS`); po smazání filtru se ukáže všechno."""

    def __init__(self, parent, keymap, window=''):
        super().__init__(parent)
        self.setWindowTitle('Klávesové zkratky a funkce')
        fit(self, 760, 640)
        lay = QVBoxLayout(self)
        self.filter = flt = QLineEdit()
        flt.setPlaceholderText('Hledat funkci nebo klávesu…')
        flt.setClearButtonEnabled(True)
        lay.addWidget(flt)
        rows = [(a.menu, a.label.replace('\t', ' '), keymap.display(a.id), 'běžná' if a.level == 1 else
                 'menu' if a.level == 2 else 'pokročilá') for a in ACTIONS if a.id != '-']
        rows.sort(key=lambda r: (MENU_ORDER.index(r[0].split('/')[0]), r[0]))
        rows += [(f'Okno {title}', text, seq, 'v okně') for _w, title, text, seq in shortcuts.rows()]
        self.table = t = QTableWidget(len(rows), 4)
        t.setHorizontalHeaderLabels(['Nabídka', 'Funkce', 'Klávesy', 'Úroveň'])
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.verticalHeader().hide()
        for i, r in enumerate(rows):
            for c, v in enumerate(r):
                t.setItem(i, c, QTableWidgetItem(v))
        t.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        t.resizeColumnToContents(0)
        t.resizeColumnToContents(2)
        lay.addWidget(t)
        lay.addWidget(QLabel('Kontext: klávesy bez předpony platí všude; ostatní jen v prohlížeči obrázku '
                             '(písmena) nebo v seznamu souborů. V seznamu psaní písmen hledá jméno souboru. '
                             'Klávesy „v okně“ platí jen v něm; F1 v tom okně ukáže rovnou jen je.\n'
                             'Myš v prohlížeči: kolečko = další/předchozí (Ctrl = lupa), tažení = posun, pravé tlačítko '
                             '= výběr, Alt+klik = kopírovat barvu, dvojklik = celá obrazovka, prostřední = zpět.', wordWrap=True))
        flt.textChanged.connect(lambda s: [t.setRowHidden(i, bool(s) and s.lower() not in ' '.join(rows[i]).lower())
                                           for i in range(len(rows))])
        if window:
            flt.setText(f'Okno {shortcuts.WINDOWS[window].title}')
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


class FormatsDialog(QDialog):
    """Podporované formáty a technické informace o nich (čtení, zápis, komprese, alfa, hloubka…)."""

    def __init__(self, parent, current=None):
        super().__init__(parent)
        self.setWindowTitle('Podporované formáty – technické informace')
        fit(self, 980, 620)
        lay = QVBoxLayout(self)
        split = QSplitter(Qt.Orientation.Vertical)
        fmts = formatdb.FORMATS
        t = QTableWidget(len(fmts), 8)
        t.setHorizontalHeaderLabels(['Formát', 'Přípony', 'Kategorie', 'Zápis', 'Komprese', 'Alfa', 'Animace / strany',
                                     'Hloubka'])
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.verticalHeader().hide()
        lossy = {'ano': 'ztrátová', 'ne': 'bezztrátová', 'obojí': 'obojí'}
        for i, f in enumerate(fmts):
            vals = [f.name, ' '.join(f.exts), formatdb.CATEGORY_NAMES.get(f.cat, f.cat), 'ano' if f.writable else '–',
                    lossy.get(f.lossy, '–'), 'ano' if f.alpha else '–',
                    ' / '.join(x for x, on in (('animace', f.anim), ('strany', f.multi)) if on) or '–', f.bits or '–']
            for c, v in enumerate(vals):
                t.setItem(i, c, QTableWidgetItem(v))
        t.resizeColumnsToContents()
        t.setColumnWidth(1, 200)
        t.horizontalHeader().setStretchLastSection(True)
        detail = QTextBrowser()
        split.addWidget(t)
        split.addWidget(detail)
        split.setSizes([400, 200])
        lay.addWidget(split)
        n_read = len(fmts)
        n_ext = sum(len(f.exts) for f in fmts)
        lay.addWidget(QLabel(f'{n_read} formátů / {n_ext} přípon; zápis do {len(formatdb.writable_formats())} formátů.'))

        def show(row):
            if 0 <= row < len(fmts):
                rows = meta.format_rows(fmts[row])
                detail.setHtml('<table cellpadding="3">' + ''.join(
                    f'<tr><td valign="top"><b>{k}</b></td><td>{v}</td></tr>' for k, v in rows) + '</table>')
        t.currentCellChanged.connect(lambda r, *_: show(r))
        start = fmts.index(current) if current in fmts else 0
        t.selectRow(start)
        show(start)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


def about(parent, paths):
    import PIL
    from PySide6 import __version__ as pyside_version
    libs = [f'Python {sys.version.split()[0]}', f'Qt / PySide6 {pyside_version}', f'Pillow {PIL.__version__}']
    for mod, name in (('pillow_heif', 'pillow-heif'), ('pypdfium2', 'pypdfium2'), ('rawpy', 'rawpy'),
                      ('pydicom', 'pydicom')):
        try:
            m = __import__(mod)
            libs.append(f'{name} {getattr(m, "__version__", "")}')
        except Exception:   # noqa: BLE001
            libs.append(f'{name} – nedostupné')
    build = ''
    try:
        import json
        import picsviewer
        with open(os.path.join(os.path.dirname(picsviewer.__file__), 'BUILD.json'), encoding='utf-8') as fh:
            b = json.load(fh)
        build = f'Sestaveno {b.get("built", "")[:16].replace("T", " ")}, commit {b.get("commit", "")}<br>'
    except (OSError, ValueError):
        build = 'Spuštěno ze zdrojového kódu<br>'
    QMessageBox.about(parent, 'O programu PicsViewer',
                      f'<b>PicsViewer {__version__}</b><br>Přenosný prohlížeč obrázků a dokumentů.<br>{build}<br>'
                      f'Nastavení: {paths.config}<br>Cache: {paths.cache}<br>'
                      f'{"Přenosný režim (vše ve složce programu)" if paths.portable else "Nastavení v profilu uživatele"}'
                      f'<br><br>{"<br>".join(libs)}<br><br>Zdrojový kód: MIT; sestavený program obsahuje knihovny '
                      'pod licencemi LGPL/GPL (viz LICENSES.txt).')
