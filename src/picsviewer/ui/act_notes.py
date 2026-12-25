"""Chytrá poznámka k fotce (nebo více fotkám): dialog, uložení s deníkem Zpět, ukazatel ve stavovém řádku."""
import os

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QMessageBox, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from ..core import notes
from .winsize import fit


class NoteDialog(QDialog):
    def __init__(self, parent, names, note):
        super().__init__(parent)
        self.setWindowTitle('Poznámka k fotce' if len(names) == 1 else f'Poznámka k {len(names)} souborům')
        fit(self, 560, 420)
        lay = QVBoxLayout(self)
        bound = sorted(set(names) | set(note.names() if note else []), key=str.lower)
        lay.addWidget(QLabel('Poznámka patří k souborům (pozná je i po přejmenování – podle obsahu a obrazu):'))
        self.list = QListWidget()
        self.list.addItems(bound)
        self.list.setMaximumHeight(90)
        lay.addWidget(self.list)
        self.edit = QPlainTextEdit(note.text if note else '')
        self.edit.setPlaceholderText('Kdo je na fotce, kde a kdy vznikla, co s ní udělat…')
        lay.addWidget(self.edit, 1)
        where = notes.folder('…')
        lay.addWidget(QLabel(f'Ukládá se jako text do podsložky {where[2:]} vedle fotky.'))
        row = QHBoxLayout()
        self.removed = False
        if note:
            b = QPushButton('Smazat poznámku')
            b.clicked.connect(self._remove)
            row.addWidget(b)
        row.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setText('Uložit')
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText('Zrušit')
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        lay.addLayout(row)

    def _remove(self):
        self.removed = True
        self.accept()

    def text(self):
        return self.edit.toPlainText()


class NoteActions:
    def _note_handlers(self):
        return {'note': self.act_note}

    def act_note(self, dialog=None):
        ents = [e for e in self._real_targets('poznámku') if e.kind == 'file' and e.inner is None]
        if not ents:
            self.status_msg('Poznámku jde připojit jen k souboru na disku.')
            return
        d = os.path.dirname(ents[0].real)
        ents = [e for e in ents if os.path.dirname(e.real) == d]
        found = [n for e in ents for n in notes.find(e.real)]
        note = found[0] if found else None
        dlg = (dialog or NoteDialog)(self, [e.name for e in ents], note)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            with self.rec(('Smazat poznámku' if dlg.removed else 'Poznámka') + f': {ents[0].name}') as rec:
                if dlg.removed:
                    notes.remove(note, rec)
                elif dlg.text().strip():
                    notes.save([e.real for e in ents], dlg.text(), note, rec)
        except OSError as ex:
            QMessageBox.warning(self, 'Poznámka', f'Poznámku se nepodařilo {"smazat" if dlg.removed else "uložit"}: {ex}')
            return
        self.status_msg('Poznámka smazána – Ctrl+Z vrátí' if dlg.removed else 'Poznámka uložena – Ctrl+Z vrátí')
        if self.mode == 'viewer':
            self._viewer_tags_status()

    def note_mark(self, e):
        """Krátký text pro stavový řádek: „✎ poznámka“, když k souboru nějaká je."""
        if e is None or e.inner is not None or e.kind != 'file':
            return ''
        try:
            ns = notes.find(e.real)
        except OSError:
            return ''
        return ('✎ ' + ns[0].text.strip().splitlines()[0][:50]) if ns and ns[0].text.strip() else ''
