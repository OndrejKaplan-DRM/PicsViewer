"""Popis a datum vybrané fotky v okně Staré fotky. Zapisují se přímo do uloženého souboru, takže je uvidí i jiné programy.

Datum se píše, jak je známé: „1974“, „léto 1974“, „24. 12. 1968“. Řádek pod políčky hned říká, co z něj program pochopil
(`core.popis`). Enter jde dál, z popisu na datum a z data na další fotku.
"""
from dataclasses import replace

from PySide6.QtCore import QStringListModel, Qt, Signal
from PySide6.QtWidgets import QCompleter, QGridLayout, QLabel, QLineEdit, QMenu, QToolButton, QWidget
from shiboken6 import isValid

from ...core import popis
from ...core.vektor import many
from ..icons import icon

STEPS = {'who': 'Popis fotky', 'when': 'Datum fotky'}            # políčko (a pole rámečku) → jméno kroku Zpět
RECENT, OFFERED = {'who': 'foto_kdo', 'when': 'foto_kdy'}, 30    # co se psalo dřív, zůstává v nastavení


class Line(QLineEdit):
    """Políčko, které nabízí, co se do něj psalo dřív."""
    onward, left, done = Signal(), Signal(), Signal()            # Enter, Esc, konec psaní

    def __init__(self, hint, tip):
        super().__init__()
        self.setPlaceholderText(hint)
        self.setToolTip(tip)
        self.setMaxLength(popis.LONGEST)
        self.words = QStringListModel(self)
        c = QCompleter(self.words, self)
        c.setFilterMode(Qt.MatchFlag.MatchContains)
        c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setCompleter(c)
        self.more = self.addAction(icon('down'), QLineEdit.ActionPosition.TrailingPosition)
        self.more.setToolTip('Co už se tu psalo (šipka dolů)')
        self.more.triggered.connect(self.offer)

    def learn(self, words):
        self.words.setStringList(words)
        self.more.setVisible(bool(words))

    def offer(self):
        """Nabídka všeho, co se tu psalo dřív, bez ohledu na to, co v políčku je."""
        self.setFocus()
        self.completer().setCompletionPrefix('')
        self.completer().complete()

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


class Describing:
    """Část okna `OldPhotoDialog`: políčka pod náhledem. Text je součást rámečku, takže platí Zpět i paměť na disku."""

    def _texts(self):
        box = QWidget()
        lay = QGridLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setVerticalSpacing(3)
        self.who = Line('třeba Děda Karel u řeky', 'Kdo a co na fotce je, kde to bylo. Zapíše se jako popis fotky přímo do uloženého souboru.')
        self.when = Line('třeba 1974, léto 1974, 24. 12. 1968', 'Kdy fotka vznikla, stačí zhruba. Podle data ji zařadí i jiné programy.')
        self.fields = {'who': self.who, 'when': self.when}
        for key, line in self.fields.items():
            line.learn(self.s.get_list('Recent', RECENT[key]))
            line.textChanged.connect(lambda text, key=key: self._described(key, text))
            line.done.connect(lambda key=key: self._written(key))
            line.left.connect(self.view.setFocus)
        self.who.onward.connect(lambda: self._into(self.when))
        self.when.onward.connect(self._onward)
        self.btn_share = QToolButton()
        self.btn_share.setText('I ostatním')
        self.btn_share.setToolTip('Stejné datum nebo popis dostanou i ostatní fotky na skenu, které tam ještě nic nemají')
        self.btn_share.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.btn_share)
        menu.addAction('Datum i ostatním fotkám na skenu', lambda: self.share('when'))
        menu.addAction('Popis i ostatním fotkám na skenu', lambda: self.share('who'))
        menu.addAction('Popis i datum ostatním fotkám na skenu', lambda: self.share('who', 'when'))
        self.btn_share.setMenu(menu)
        self.about = QLabel()
        self.about.setTextFormat(Qt.TextFormat.PlainText)
        self.about.setMinimumWidth(1)                            # dlouhá věta nesmí roztáhnout panel
        lay.addWidget(QLabel('Kdo a kde:'), 0, 0)
        lay.addWidget(self.who, 0, 1, 1, 2)
        lay.addWidget(QLabel('Kdy:'), 1, 0)
        lay.addWidget(self.when, 1, 1)
        lay.addWidget(self.btn_share, 1, 2)
        lay.addWidget(self.about, 2, 0, 1, 3)
        lay.setColumnStretch(1, 1)
        return box

    def _show_texts(self, f):
        """Texty vybrané fotky do políček. Píše se jen to, co se liší, jinak by uživateli při psaní skákal kurzor."""
        for key, line in self.fields.items():
            text = getattr(f, key) if f is not None else ''
            line.setEnabled(f is not None)
            if line.text() != text:
                line.blockSignals(True)
                line.setText(text)
                line.blockSignals(False)
        self.btn_share.setEnabled(f is not None and len(self.sheet.frames) > 1 and bool(f.who.strip() or f.when.strip()))
        say, wrong = _meaning(f)
        self.about.setText(say)
        self.about.setToolTip(say)
        self.about.setStyleSheet('color: #b45309' if wrong else 'color: palette(placeholder-text)')

    def _described(self, key, text):
        f = self.view.frame()
        if f is not None and getattr(f, key) != text:
            now = replace(f, **{key: text})
            self._stepped(STEPS[key], tuple(now if g.id == f.id else g for g in self.sheet.frames), (f.id, key))

    def _written(self, key):
        """Konec psaní v jednom políčku: další úprava bude nový krok Zpět a text se příště nabídne."""
        self.sheet.settle()
        text = popis.tidy(self.fields[key].text())
        if text:
            self.s.push_recent(RECENT[key], text, OFFERED)
            self.fields[key].learn(self.s.get_list('Recent', RECENT[key]))

    # ---------- klávesnice ----------
    def _into(self, line):
        line.setFocus()
        line.selectAll()

    def describe(self):
        """Psaní k vybrané fotce; když žádná vybraná není, k první."""
        if self.view.frame() is None and self.view.frames:
            self.view.select(self.view.frames[0].id)
        if self.view.frame() is not None:
            self._into(self.who)

    def _onward(self):
        """Enter za datem: další fotka na skenu."""
        ids = [f.id for f in self.view.frames]
        at = ids.index(self.view.sel) + 1 if self.view.sel in ids else 0
        if at < len(ids):
            self.view.select(ids[at])
            self._into(self.who)
        else:
            self.view.setFocus()
            self.say('To byla poslední fotka na skenu. Uloží je Ctrl+S.')

    # ---------- ostatním ----------
    def share(self, *keys):
        """Popis nebo datum vybrané fotky dostanou i ostatní na skenu, kde to políčko je prázdné."""
        f = self.view.frame()
        give = {k: getattr(f, k) for k in keys if f is not None and getattr(f, k).strip()}
        now = tuple(g if g.id == (f and f.id) else replace(g, **{k: v for k, v in give.items() if not getattr(g, k).strip()}) for g in self.sheet.frames)
        n, kept = sum(a != b for a, b in zip(now, self.sheet.frames)), sum(g.id != f.id and any(getattr(g, k).strip() not in ('', v) for k, v in give.items())
                                                                         for g in self.sheet.frames) if give else 0
        if n:
            self._stepped(' a '.join(STEPS[k].split()[0].lower() for k in give).capitalize() + ' i ostatním fotkám', now, False)
        self.say((f'Doplněno u {many(n, "fotky", "fotek", "fotek")}.' if n else 'Není co doplnit.')
                 + (f' U {many(kept, "fotky", "fotek", "fotek")} zůstalo to, co tam už bylo.' if kept else ''))


def _meaning(f):
    """(co se zapíše do souboru, jestli je v datu něco špatně)"""
    if f is None:
        return '', False
    date, why = popis.when(f.when)
    if why:
        return why + ' Text půjde jen do popisu.', True
    if date is None:
        return 'Zapíše se přímo do uložené fotky.', False
    return f'Datum fotky: {date.czech}' if date.day else f'Den není známý, fotka se zařadí jako {date.czech}.', False
