"""Políčka „Kdo a kde“ a „Kdy“ u fotky. Společná pro okno Popis a datum i pro Staré fotky, takže nabízejí i stejné dřívější texty.

Datum se píše, jak je známé: „1974“, „léto 1974“, „24. 12. 1968“. Řádek pod políčky hned říká, co z něj program pochopil.
"""
from PySide6.QtCore import QEvent, QStringListModel, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QCompleter, QLineEdit
from shiboken6 import isValid

from ..core import popis
from .icons import icon

RECENT, OFFERED = {'who': 'foto_kdo', 'when': 'foto_kdy'}, 30    # co se psalo dřív, zůstává v nastavení
HINTS = {'who': ('třeba Děda Karel u řeky', 'Kdo a co na fotce je, kde to bylo.'),
         'when': ('třeba 1974, léto 1974, 24. 12. 1968', 'Kdy fotka vznikla, stačí zhruba. Podle data ji zařadí i jiné programy.')}


class Line(QLineEdit):
    """Políčko, které nabízí, co se do něj psalo dřív."""
    onward, left, done = Signal(), Signal(), Signal()            # Enter, Esc, konec psaní

    def __init__(self, key, more=''):
        super().__init__()
        self.key, self.shares_undo = key, False                  # shares_undo: Ctrl+Z, které už nemá co vrátit tady, patří oknu
        hint, tip = HINTS[key]
        self.setPlaceholderText(hint)
        self.setToolTip(f'{tip} {more}'.strip())
        self.setMaxLength(popis.LONGEST)
        self.words = QStringListModel(self)
        c = QCompleter(self.words, self)
        c.setFilterMode(Qt.MatchFlag.MatchContains)
        c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setCompleter(c)
        self.more = self.addAction(icon('down'), QLineEdit.ActionPosition.TrailingPosition)
        self.more.setToolTip('Co už se tu psalo (šipka dolů)')
        self.more.triggered.connect(self.offer)

    def learn(self, s, text=''):
        """Nabídka z nastavení `s`; nový text se do ní napřed přidá."""
        if text:
            s.push_recent(RECENT[self.key], text, OFFERED)
        words = s.get_list('Recent', RECENT[self.key])
        self.words.setStringList(words)
        self.more.setVisible(bool(words))

    def offer(self):
        """Nabídka všeho, co se tu psalo dřív, bez ohledu na to, co v políčku je."""
        self.setFocus()
        self.completer().setCompletionPrefix('')
        self.completer().complete()

    def into(self):
        """Psaní do políčka; první písmeno nahradí, co v něm je."""
        self.setFocus()
        self.selectAll()

    def event(self, ev):
        if self.shares_undo and ev.type() == QEvent.Type.ShortcutOverride and (
                (ev.matches(QKeySequence.StandardKey.Undo) and not self.isUndoAvailable())
                or (ev.matches(QKeySequence.StandardKey.Redo) and not self.isRedoAvailable())):
            ev.ignore()
            return False
        return super().event(ev)

    def keyPressEvent(self, ev):
        k, menu = ev.key(), self.completer().popup()
        if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if menu.isVisible() and menu.currentIndex().isValid():
                ev.ignore()                                      # Enter patří řádku nabídky, dál se půjde až dalším
            else:
                menu.hide()
                self.onward.emit()
        elif k == Qt.Key.Key_Escape and not menu.isVisible():
            self.left.emit()
        elif k == Qt.Key.Key_Down and not menu.isVisible():
            self.offer()
        else:
            super().keyPressEvent(ev)

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        if isValid(self.more):                                   # když program končí, políčko už nemusí být celé
            self.done.emit()


def date_note(when):
    """(co program z data pochopil, jestli je v něm něco špatně)"""
    date, why = popis.when(when)
    if why:
        return why + ' Text půjde jen do popisu.', True
    if date is None:
        return '', False
    return f'Datum fotky: {date.czech}' if date.day else f'Den není známý, fotka se zařadí jako {date.czech}.', False
