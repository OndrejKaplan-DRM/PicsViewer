"""Okno „Mám problém“ (Shift+F1): co se dělo, kam zmizel soubor, vrátit změnu, stav a úklid, balíček s popisem.

Čte pracovní deník (core/activity.py) a deník změn souborů (core/filejournal.py). Nic neposílá ven:
balíček s popisem problému je zip ve složce Logy, který si uživatel může poslat sám.
"""
import datetime as _dt
import os
import platform
import sys
import time
import zipfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from .. import __version__
from ..core import activity, meta
from .winsize import fit

COLORS = {'chyba': '#c62828', 'varovani': '#ef6c00', 'vraceno': '#8d6e00', 'znovu': '#8d6e00', 'verze': '#2e7d32',
          'ulozeno': '#1565c0', 'zmena': '#1565c0', 'start': '#757575', 'konec': '#757575', 'uklid': '#757575'}
PERIODS = [('Dnes', 1), ('Posledních 7 dní', 7), ('Posledních 30 dní', 30), ('Vše ve složce deníku', 3650)]


def _tree(cols, widths):
    t = QTreeWidget()
    t.setHeaderLabels(cols)
    t.setRootIsDecorated(False)
    t.setAlternatingRowColors(True)
    t.setUniformRowHeights(True)
    for i, w in enumerate(widths):
        t.setColumnWidth(i, w)
    return t


class ProblemDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle('Mám problém – co se dělo a jak to vrátit')
        fit(self, 900, 560)
        lay = QVBoxLayout(self)
        intro = QLabel('<b>Nic se neztratilo nadarmo.</b> Program si zapisuje, co se se soubory dělo. Tady najdete, '
                       'kam soubor zmizel, co se přepsalo a jak to vrátit. Zálohy pro vrácení jsou ve složce '
                       '<i>BackUp</i>, deník ve složce <i>PracovniDenik</i> vedle programu.')
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self.tabs.addTab(self._tab_history(), 'Co se dělo')
        self.tabs.addTab(self._tab_lost(), 'Kam zmizel soubor')
        self.tabs.addTab(self._tab_undo(), 'Vrátit změnu')
        self.tabs.addTab(self._tab_state(), 'Stav a úklid')
        self.tabs.addTab(self._tab_report(), 'Popsat problém')
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        how = QPushButton('Nevím, jak na to – klávesy a funkce (F1)')
        how.clicked.connect(lambda: (self.accept(), win.do('keys_help')))
        bb.addButton(how, QDialogButtonBox.ButtonRole.HelpRole)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.refresh_history()
        self.refresh_undo()

    # ---------- Co se dělo ----------
    def _tab_history(self):
        w = QWidget()
        v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.q = QLineEdit(placeholderText='Hledat jméno souboru, složku nebo slovo (např. „smazáno“, „Foto_12“)…')
        self.q.textChanged.connect(self.refresh_history)
        self.period = QComboBox()
        for label, days in PERIODS:
            self.period.addItem(label, days)
        self.period.setCurrentIndex(1)
        self.period.currentIndexChanged.connect(self.refresh_history)
        row.addWidget(self.q, 1)
        row.addWidget(self.period)
        v.addLayout(row)
        self.hist = _tree(['Den', 'Čas', 'Co', 'Popis', 'Soubor / složka'], [80, 60, 100, 330, 300])
        self.hist.itemDoubleClicked.connect(lambda it, _c: self._reveal(it.data(4, Qt.ItemDataRole.UserRole)))
        v.addWidget(self.hist, 1)
        self.hist_info = QLabel()
        v.addWidget(self.hist_info)
        return w

    def refresh_history(self):
        evs = activity.get().read(self.period.currentData() or 7, self.q.text())
        self.hist.clear()
        for ev in evs[:3000]:
            it = QTreeWidgetItem([ev['day'], ev['time'], ev['label'], ev['text'], ev['path']])
            it.setData(4, Qt.ItemDataRole.UserRole, ev['path'] or ev['data'].get('z', ''))
            col = COLORS.get(ev['kind'])
            if col:
                it.setForeground(2, QBrush(QColor(col)))
            if ev['path'] and not os.path.exists(ev['path']) and ev['kind'] not in ('slozka', 'start'):
                it.setToolTip(4, 'Na tomto místě už soubor není – zkuste záložku „Kam zmizel soubor“.')
                it.setForeground(4, QBrush(QColor('#9e9e9e')))
            self.hist.addTopLevelItem(it)
        self.hist_info.setText(f'{len(evs)} událostí. Dvojklik = ukázat soubor v seznamu. '
                               'Šedá cesta = soubor už tam není.')

    # ---------- Kam zmizel soubor ----------
    def _tab_lost(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel('Napište jméno souboru (stačí část). Ukáže se každé přejmenování, přesun, smazání a verze, '
                           'a kde je soubor teď.', wordWrap=True))
        row = QHBoxLayout()
        self.lost_q = QLineEdit(placeholderText='např. dovolena_015.jpg')
        go = QPushButton('Hledat stopu')
        go.clicked.connect(self.find_lost)
        self.lost_q.returnPressed.connect(self.find_lost)
        row.addWidget(self.lost_q, 1)
        row.addWidget(go)
        v.addLayout(row)
        self.lost = _tree(['Den', 'Čas', 'Co se stalo', 'Odkud', 'Kam / kde', 'Je tam teď?'], [80, 60, 140, 230, 230, 90])
        self.lost.itemDoubleClicked.connect(lambda it, _c: self._reveal(it.data(4, Qt.ItemDataRole.UserRole)))
        v.addWidget(self.lost, 1)
        self.lost_info = QLabel()
        self.lost_info.setWordWrap(True)
        v.addWidget(self.lost_info)
        return w

    def find_lost(self):
        name = self.lost_q.text().strip()
        self.lost.clear()
        if not name:
            return
        evs = trail(name)
        where = None
        for ev in evs:
            src, dst = ev.get('z', ''), ev['path']
            here = 'ano' if dst and os.path.exists(dst) else ('–' if not dst else 'ne')
            it = QTreeWidgetItem([ev['day'], ev['time'], ev['co'], src, dst, here])
            it.setData(4, Qt.ItemDataRole.UserRole, dst if here == 'ano' else src)
            if here == 'ano':
                it.setForeground(5, QBrush(QColor('#2e7d32')))
                where = where or dst
            elif here == 'ne':
                it.setForeground(5, QBrush(QColor('#c62828')))
            self.lost.addTopLevelItem(it)
        if not evs:
            self.lost_info.setText('Žádná stopa. Deník zná jen to, co se dělo v PicsVieweru; soubory změněné jinými '
                                   'programy v něm nejsou.')
        elif where:
            self.lost_info.setText(f'<b>Soubor je teď tady:</b> {where} (dvojklik ho ukáže).')
        else:
            self.lost_info.setText('Na žádném zapsaném místě už soubor není. Pokud byl smazán do Koše nebo přepsán, '
                                   'vrátíte ho na záložce „Vrátit změnu“ (Koš a zálohy v BackUp).')

    # ---------- Vrátit změnu ----------
    def _tab_undo(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel('Změny souborů, které jdou vrátit (nejnovější nahoře). „Vrátit až sem“ vrátí i všechny '
                           'novější změny; Ctrl+Y je zase provede.', wordWrap=True))
        self.undo_list = _tree(['Kdy', 'Změna', 'Stav'], [120, 560, 120])
        v.addWidget(self.undo_list, 1)
        row = QHBoxLayout()
        b = QPushButton('Vrátit až sem')
        b.clicked.connect(self._undo_until)
        row.addWidget(b)
        b2 = QPushButton('Panel Historie (Ctrl+H)')
        b2.clicked.connect(lambda: (self.accept(), self.win.d_hist.show(), self.win.d_hist.raise_()))
        row.addWidget(b2)
        row.addStretch(1)
        v.addLayout(row)
        return w

    def refresh_undo(self):
        self.undo_list.clear()
        j = getattr(self.win, 'journal', None)
        if j is None:
            self.undo_list.addTopLevelItem(QTreeWidgetItem(['', 'Deník změn souborů je vypnutý (Nastavení → Soubory).', '']))
            return
        for e in reversed(j.entries):
            when = time.strftime('%d.%m. %H:%M', time.localtime(e.time))
            it = QTreeWidgetItem([when, j.describe(e, with_time=False) + (f' ({e.note})' if e.note else ''),
                                  'vráceno' if e.undone else 'provedeno'])
            it.setData(0, Qt.ItemDataRole.UserRole, e.id)
            self.undo_list.addTopLevelItem(it)

    def _undo_until(self):
        it = self.undo_list.currentItem()
        eid = it.data(0, Qt.ItemDataRole.UserRole) if it else None
        if not eid:
            return
        self.win._journal_until(eid, True)
        self.refresh_undo()
        self.refresh_history()

    # ---------- Stav a úklid ----------
    def _tab_state(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.state = QLabel()
        self.state.setTextFormat(Qt.TextFormat.RichText)
        self.state.setWordWrap(True)
        self.state.setAlignment(Qt.AlignmentFlag.AlignTop)
        v.addWidget(self.state, 1)
        row = QHBoxLayout()
        for text, fn in (('Sbalit starý deník do Archivu', self._pack), ('Vyprázdnit Dočasné', self._clean_temp),
                         ('Otevřít složku programu', lambda: self._open_dir(self.win.paths.home))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.refresh_state()
        return w

    def refresh_state(self):
        p = self.win.paths
        rows = []
        for title, d, what in (('BackUp', p.backup, 'zálohy pro Zpět / Znovu'), ('PracovniDenik', p.denik, 'co se dělo'),
                               ('Logy', p.logs, 'chyby, pády, časy startu'), ('Archiv', p.archive, 'sbalené staré dny'),
                               ('Docasne', p.temp, 'maže se samo'), ('cache', p.cache, 'miniatury')):
            size, n = activity.folder_size(d) if os.path.isdir(d) else (0, 0)
            rows.append(f'<tr><td><b>{title}</b></td><td align=right>{meta.short_size(size)}</td>'
                        f'<td align=right>{_files(n)}</td><td>{what}</td></tr>')
        starts = last_starts(p.start_log)
        ms = getattr(self.win, 'start_ms', None)
        self.state.setText(
            f'<p>PicsViewer {__version__}, složka programu: {p.home}</p>'
            f'<p>Start tohoto spuštění: <b>{ms if ms is not None else "?"} ms</b>'
            + (f'; posledních {len(starts)} startů: ' + ', '.join(f'{x} ms' for x in starts) if starts else '')
            + '</p><table cellspacing=6>' + ''.join(rows) + '</table>'
            '<p>Místo pro zálohy se hlídá samo (Nastavení → Soubory). Dny deníku starší než 30 dní se při startu '
            'sbalí do Archivu.</p>')

    def _pack(self):
        n = activity.get().housekeeping()
        self.refresh_state()
        self.win.status_msg(f'Sbaleno dnů deníku: {n}')

    def _clean_temp(self):
        self.win.paths.clean_temp()
        self.refresh_state()

    def _open_dir(self, d):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    # ---------- Popsat problém ----------
    def _tab_report(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel('Popište, co se stalo a co jste čekali. Balíček (zip ve složce Logy) obsahuje popis, deník '
                           'posledních 7 dní, záznamy chyb a nastavení – <b>i jména a cesty souborů</b>. Nikam se '
                           'neposílá; pošlete ho sami, komu chcete.', wordWrap=True))
        self.report = QPlainTextEdit(placeholderText='Např.: Včera večer jsem upravoval fotky z dovolené a dnes '
                                     'nemůžu najít dovolena_015.jpg…')
        v.addWidget(self.report, 1)
        row = QHBoxLayout()
        b = QPushButton('Vytvořit balíček')
        b.clicked.connect(self._make_report)
        row.addWidget(b)
        self.report_info = QLabel()
        row.addWidget(self.report_info, 1)
        v.addLayout(row)
        return w

    def _make_report(self):
        try:
            path = make_report(self.win.paths, self.report.toPlainText(), getattr(self.win, 'journal', None))
        except OSError as ex:
            QMessageBox.warning(self, 'Balíček', f'Balíček se nepodařilo vytvořit:\n{ex}')
            return
        activity.get().log('poznamka', 'Vytvořen balíček s popisem problému', path)
        self.report_info.setText(f'Hotovo: {path}')
        self._open_dir(os.path.dirname(path))

    # ---------- společné ----------
    def _reveal(self, path):
        if not path:
            return
        if os.path.isdir(path):
            self.accept()
            self.win.navigate(path)
        elif os.path.exists(path):
            self.accept()
            self.win.navigate(os.path.dirname(path), select=path)
        else:
            self.win.status_msg(f'Na tomto místě už není: {path}')


def _files(n):
    return f'{n} soubor' if n == 1 else (f'{n} soubory' if 2 <= n <= 4 else f'{n} souborů')


def trail(name, days=3650):
    """Stopa souboru: události deníku, kde se jméno objeví jako cesta nebo původní cesta (nejnovější nahoře)."""
    n = name.lower()
    out = []
    for ev in activity.get().read(days, n):
        z = ev['data'].get('z', '')
        if n not in os.path.basename(ev['path']).lower() and n not in os.path.basename(z).lower() \
                and n not in ev['text'].lower():
            continue
        out.append({**ev, 'z': z, 'co': f'{ev["label"]}: {ev["text"]}'[:120]})
    return out


def last_starts(path, n=5):
    try:
        with open(path, encoding='utf-8') as fh:
            lines = fh.read().splitlines()[-n:]
    except OSError:
        return []
    out = []
    for ln in lines:
        parts = ln.split('\t')
        if len(parts) >= 3 and parts[2].endswith(' ms'):
            out.append(parts[2][:-3])
    return out


def make_report(paths, text, journal=None):
    """Zip s popisem problému do Logy/Problem_RRRR-MM-DD_HHMM.zip. Vrátí cestu."""
    os.makedirs(paths.logs, exist_ok=True)
    stamp = time.strftime('%Y-%m-%d_%H%M%S')
    out = os.path.join(str(paths.logs), f'Problem_{stamp}.zip')
    info = (f'PicsViewer {__version__}\nPython {sys.version.split()[0]}\nSystém {platform.platform()}\n'
            f'Složka programu {paths.home}\nVytvořeno {_dt.datetime.now():%Y-%m-%d %H:%M:%S}\n')
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('popis.txt', (text.strip() or '(bez popisu)') + '\n\n---\n' + info)
        for d in activity.get().days()[:7]:
            f = os.path.join(str(paths.denik), d + '.txt')
            if os.path.isfile(f):
                z.write(f, f'PracovniDenik/{d}.txt')
        for f in (paths.log, paths.crash_log, paths.start_log, paths.ini):
            if os.path.isfile(f):
                z.write(f, os.path.basename(f))
        if journal is not None:
            idx = os.path.join(journal.folder, 'journal.json')
            if os.path.isfile(idx):
                z.write(idx, 'BackUp/journal.json')
    return out
