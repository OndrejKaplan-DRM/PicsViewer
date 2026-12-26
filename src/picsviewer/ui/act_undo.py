"""Zpět a znovu: kroky úprav obrázku v paměti + deník změn souborů na disku, tlačítka s nabídkou, panel Historie.

Ctrl+Z nejdřív vrací úpravy otevřeného obrázku; když žádné nejsou, vrátí poslední změnu souborů (uložení,
otočení v seznamu, přejmenování, přesun, kopii, mazání do Koše). Ctrl+Y totéž obráceně.
"""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton,
                               QToolButton, QVBoxLayout, QWidget)

from ..core.filejournal import ConflictError, FileJournal
from ..core.meta import short_size
from .busy import busy


class NullRecorder:
    """Náhrada zapisovače, když je deník vypnutý."""
    skipped = 0

    def will_write(self, path):
        pass

    def will_touch(self, path):
        pass

    def created(self, path):
        pass

    def moved(self, src, dst):
        pass

    def trashed(self, path):
        pass

    def remove(self, path):
        raise OSError('bez deníku změn nejde smazat se zálohou')

    def commit(self):
        return None

    def meta(self, path, before, after, keep_mtime=True):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class HistoryPanel(QWidget):
    goto_state = Signal(int)          # krok úprav obrázku
    file_entry = Signal(str, bool)    # id záznamu, True = vrátit až sem, False = znovu až sem
    command = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        self.l_img = QLabel('<b>Úpravy obrázku</b> (klik = návrat k tomuto stavu)')
        self.l_img.setWordWrap(True)
        self.img = QListWidget()
        self.img.itemClicked.connect(lambda it: self.goto_state.emit(it.data(Qt.ItemDataRole.UserRole)))
        self.l_files = QLabel('<b>Změny souborů</b> (dvojklik = vrátit / znovu až sem)')
        self.l_files.setWordWrap(True)
        self.files = QListWidget()
        self.files.itemDoubleClicked.connect(self._file_clicked)
        row = QHBoxLayout()
        from . import icons
        for cmd, text in (('undo', 'Zpět'), ('redo', 'Znovu'), ('journal_clear', 'Vymazat…')):
            b = QPushButton(text)
            if cmd in ('undo', 'redo'):
                b.setIcon(icons.icon(cmd))
            b.clicked.connect(lambda _=False, c=cmd: self.command.emit(c))
            row.addWidget(b)
        lay.addWidget(self.l_img)
        lay.addWidget(self.img, 2)
        lay.addWidget(self.l_files)
        lay.addWidget(self.files, 3)
        lay.addLayout(row)

    def _file_clicked(self, it):
        eid, undone = it.data(Qt.ItemDataRole.UserRole)
        self.file_entry.emit(eid, not undone)

    def set_image_states(self, labels, pos):
        self.img.clear()
        for i, text in enumerate(labels):
            it = QListWidgetItem(('▶ ' if i == pos else '    ') + text)
            it.setData(Qt.ItemDataRole.UserRole, i)
            if i == pos:
                f = QFont(it.font())
                f.setBold(True)
                it.setFont(f)
            elif i > pos:
                it.setForeground(Qt.GlobalColor.gray)
            self.img.addItem(it)
        if not labels:
            self.img.addItem('(žádný upravovaný obrázek)')

    def set_file_entries(self, journal):
        self.files.clear()
        if journal is None:
            self.files.addItem('(deník změn je vypnutý v Nastavení → Soubory)')
            return
        for e in reversed(journal.entries):
            it = QListWidgetItem(('↶ vráceno: ' if e.undone else '') + journal.describe(e)
                                 + (f'  ({e.note})' if e.note else ''))
            it.setData(Qt.ItemDataRole.UserRole, (e.id, e.undone))
            it.setToolTip('\n'.join(dict.fromkeys(e.paths))[:2000])
            if e.undone:
                it.setForeground(Qt.GlobalColor.gray)
            self.files.addItem(it)
        if not journal.entries:
            self.files.addItem('(zatím žádné změny)')


class UndoActions:
    def _init_undo(self):
        s = self.s
        self.journal = None
        if s.get('files.journal'):
            try:
                self.journal = FileJournal(self.paths.backup, s.get('files.journal_mb'))
                self.journal.listeners.append(self._undo_ui)
            except OSError:
                self.journal = None
        self.viewer.journal = self.journal
        self.viewer.history_changed.connect(self._undo_ui)
        self.histpanel.goto_state.connect(self._goto_image_state)
        self.histpanel.file_entry.connect(self._journal_until)
        self.histpanel.command.connect(self.do)
        self._undo_ui()

    def undo_menus(self):
        """Šipka se seznamem kroků u tlačítek Zpět a Znovu. Volá ji `toolbars.fill`, který tlačítka při každém přepnutí staví znovu."""
        for aid in ('undo', 'redo'):
            btn = self.tb_main.widgetForAction(self.qa[aid])
            if isinstance(btn, QToolButton):
                m = QMenu(btn)
                m.aboutToShow.connect(lambda m=m, a=aid: self._fill_undo_menu(m, a == 'undo'))
                btn.setMenu(m)
                btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)

    def rec(self, label):
        """Zapisovač jedné akce do deníku (nebo prázdná náhrada, když je deník vypnutý)."""
        return self.journal.record(label) if self.journal is not None else NullRecorder()

    # ---------- stav tlačítek a panelu ----------
    def _image_steps(self):
        v = self.viewer
        return (v.history_labels(), v.hpos) if self.mode == 'viewer' and v.hist else ([], 0)

    def _undo_ui(self):
        labels, pos = self._image_steps()
        j = self.journal
        last, nxt = (j.last_done(), j.first_undone()) if j else (None, None)
        if pos > 0:
            u = f'Zpět: {labels[pos]}'
        elif last is not None:
            u = f'Zpět: {j.describe(last, with_time=False)}'
        else:
            u = ''
        if pos < len(labels) - 1:
            r = f'Znovu: {labels[pos + 1]}'
        elif nxt is not None:
            r = f'Znovu: {j.describe(nxt, with_time=False)}'
        else:
            r = ''
        for aid, text, base in (('undo', u, 'Zpět'), ('redo', r, 'Znovu')):
            qa = self.qa[aid]
            qa.setEnabled(bool(text))
            qa.setText(text[:70] if text else base)
            qa.setToolTip((text or f'{base} – není co') + f' ({self.keymap.display(aid)})'
                          + ('\nŠipka vedle tlačítka: seznam kroků' if text else ''))
        self.histpanel.set_image_states(labels, pos)
        self.histpanel.set_file_entries(j)

    def _fill_undo_menu(self, menu, undo):
        menu.clear()
        labels, pos = self._image_steps()
        idx = range(pos - 1, -1, -1) if undo else range(pos + 1, len(labels))
        for i in idx:
            menu.addAction(f'Obrázek: {labels[i + 1] if undo else labels[i]}',
                           lambda i=i: self._goto_image_state(i))
        j = self.journal
        if j is not None:
            ents = list(reversed(j.done())) if undo else j.undone()
            if ents and menu.actions():
                menu.addSeparator()
            for e in ents[:25]:
                menu.addAction(j.describe(e), lambda e=e: self._journal_until(e.id, undo))
        if not menu.actions():
            menu.addAction('(nic)').setEnabled(False)

    # ---------- akce ----------
    def act_undo(self):
        if self.mode == 'viewer' and self.viewer.undo_step():
            return
        self._journal_step(True)

    def act_redo(self):
        if self.mode == 'viewer' and self.viewer.redo_step():
            return
        self._journal_step(False)

    def _goto_image_state(self, i):
        if self.mode == 'viewer' and self.viewer.goto_state(i):
            self.status_msg(f'Stav obrázku: {self.viewer.hist[i].label}')

    def journal_do(self, undo, e, parent=None):
        """Vrátí nebo znovu provede jeden záznam deníku. Na cizí změnu se zeptá, chybu ukáže; `parent` je okno, ze kterého se to děje."""
        j, parent = self.journal, parent or self
        fn = j.undo if undo else j.redo
        try:
            with busy():                                         # tisíc fotek trvá pár sekund
                fn(e)
        except ConflictError as ex:
            b = QMessageBox.question(
                parent, 'Vrátit změnu' if undo else 'Provést znovu',
                f'Od té doby se změnilo:\n\n{ex}\n\nPokračovat přesto? Současná podoba souboru se odloží do zálohy, '
                'takže ani ona se neztratí.', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if b != QMessageBox.StandardButton.Yes:
                return False
            try:
                with busy():
                    fn(e, force=True)
            except OSError as ex2:
                QMessageBox.warning(parent, 'Zpět', str(ex2))
                return False
        except OSError as ex:
            QMessageBox.warning(parent, 'Zpět' if undo else 'Znovu', f'{j.describe(e)}\n\n{ex}')
            return False
        with busy():
            self._tags_reload([it.path for it in e.items])
        return True

    def _journal_step(self, undo, entry=None):
        j = self.journal
        e = entry or (j and (j.last_done() if undo else j.first_undone()))
        if e is None:
            self.status_msg('Není co vrátit' if undo else 'Není co provést znovu')
            return False
        if self.mode == 'viewer':
            cur = self.viewer.current_entry()
            if cur and any(os.path.normcase(cur.real) == os.path.normcase(p) for p in e.paths):
                if not self.viewer.confirm_leave():
                    return False
        if not self.journal_do(undo, e):
            return False
        first = e.items[0]
        focus = first.src if (undo and first.op == 'move') else first.path
        self._after_journal(focus)
        what = j.describe(e, with_time=False)
        self.status_msg((f'Vráceno: {what}  (Ctrl+Y znovu)' if undo else f'Znovu: {what}  (Ctrl+Z vrátí)')
                        + (f' – {e.note}' if e.note else ''), 8000)
        return True

    def _journal_until(self, eid, undo):
        """Vrátí (nebo znovu provede) všechny změny až po zvolený záznam včetně."""
        j = self.journal
        if j is None:
            return
        target = next((e for e in j.entries if e.id == eid), None)
        if target is None or target.undone == undo:
            return
        while True:
            e = j.last_done() if undo else j.first_undone()
            if e is None or not self._journal_step(undo, e) or e is target:
                break

    def _after_journal(self, focus):
        self.viewer.decoder.invalidate()
        folder = os.path.dirname(focus)
        if self.mode == 'viewer':
            self.refresh(quiet=True)
            self.viewer.set_files(self.browser.model.entries)
            if self.viewer.modified:             # rozdělaný je jiný obrázek, vrácené změny se ho netýkají
                return
            idx = next((i for i, x in enumerate(self.viewer.files)
                        if os.path.normcase(x.real) == os.path.normcase(focus)), -1)
            if idx < 0:
                idx = min(max(self.viewer.index, 0), len(self.viewer.files) - 1)
            if self.viewer.files:
                self.viewer.reload(idx)
            else:
                self.back_to_list()
        elif self.cwd and os.path.normcase(folder) == os.path.normcase(self.cwd):
            self.navigate(self.cwd, select=focus, history=False, keep_scroll=True)
        else:
            self.refresh(quiet=True)

    def act_journal_clear(self):
        if self.journal is None or not self.journal.entries:
            self.status_msg('Historie změn souborů je prázdná')
            return
        n, held = self.journal.kept()
        last = (f'\n\nPOZOR: v záloze jsou i soubory smazané z disku bez Koše ({n}×, {short_size(held)}). '
                'Jinde už nejsou, zmizí natrvalo.' if n else '')
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if QMessageBox.question(self, 'Vymazat historii', 'Smazat historii změn souborů a její zálohy?\n'
                                f'Dosavadní změny pak už nepůjde vrátit.{last}', yes | no, no if n else yes) == yes:
            self.journal.clear()
            self.status_msg('Historie změn souborů vymazána')
