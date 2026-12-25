"""Klávesy v oknech: převod stisku na zápis pro registr (actions.Keymap) a připojení kláves z tabulek.

Číslice na horní řadě české klávesnice dávají znaky +ěščřžýáíé; zkratky s číslicemi proto
ve Windows čteme podle virtuálního kódu klávesy (VK_0–VK_9), aby Ctrl+1 fungovalo bez Shiftu.
U symbolů (+ - * /) se Shift ignoruje: znak už ho v sobě nese (* je na US klávesnici Shift+8).

Klávesy samostatných oken jsou v `shortcuts.WINDOWS`; okno je připojí všechny naráz přes `attach`.
"""
import os

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractButton, QToolButton

from .. import shortcuts
from ..actions import Keymap, norm

BY_CODE = os.name == 'nt'                    # kódy kláves VK_0–VK_9 mají jen Windows
CZ_DIGITS = {'+': 1, 'ě': 2, 'š': 3, 'č': 4, 'ř': 5, 'ž': 6, 'ý': 7, 'á': 8, 'í': 9, 'é': 0}

_MODS = [(Qt.KeyboardModifier.ControlModifier, 'Ctrl'), (Qt.KeyboardModifier.AltModifier, 'Alt'),
         (Qt.KeyboardModifier.ShiftModifier, 'Shift')]
_IGNORE = {Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr}


def event_to_seq(ev) -> str:
    key = ev.key()
    if key in _IGNORE or key == Qt.Key.Key_unknown:
        return ''
    mods = ev.modifiers()
    if BY_CODE:
        vk = ev.nativeVirtualKey()
        if 0x30 <= vk <= 0x39 and mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            key = Qt.Key.Key_0 + (vk - 0x30)
    name = QKeySequence(int(key)).toString(QKeySequence.SequenceFormat.PortableText)
    if not name:
        return ''
    symbol = len(name) == 1 and not name.isalnum()
    parts = [label for m, label in _MODS if mods & m and not (symbol and label == 'Shift')]
    if key == Qt.Key.Key_Backtab:
        name = 'Tab'
    return norm('+'.join(parts + [name]))


def key_digit(ev):
    """Číslice 0–9 z klávesy bez ohledu na rozložení: horní řada (i česká +ěščřžýáíé) a numerická klávesnice."""
    mods = ev.modifiers() & ~Qt.KeyboardModifier.KeypadModifier & ~Qt.KeyboardModifier.ShiftModifier
    if mods != Qt.KeyboardModifier.NoModifier:
        return None
    k = ev.key()
    if Qt.Key.Key_0 <= k <= Qt.Key.Key_9:
        return k - Qt.Key.Key_0
    vk = ev.nativeVirtualKey()
    if 0x30 <= vk <= 0x39 or 0x60 <= vk <= 0x69:     # Windows VK_0–VK_9, VK_NUMPAD0–9
        return vk & 0x0F
    t = ev.text().lower()
    return CZ_DIGITS.get(t) if t else None


class Digits(QObject):
    """Zkratky s číslicí na české klávesnici. Qt by Ctrl+2 poznalo jen se Shiftem (bez něj je to Ctrl+ě), takže stisk nikdo
    nezpracuje a dojde až k oknu; tady se pozná podle kódu klávesy."""

    def __init__(self, window, calls):
        super().__init__(window)
        self.calls = {norm(k): fn for k, fn in calls.items()}
        window.installEventFilter(self)

    def eventFilter(self, _obj, ev):
        if ev.type() != QEvent.Type.KeyPress:
            return False
        fn = self.calls.get(event_to_seq(ev)) or self.calls.get(str(key_digit(ev)))
        if fn is None:
            return False
        fn()
        return True


def give(action, sequences):
    """Klávesy na položku nabídky (hlavní okno, registr akcí)."""
    action.setShortcuts([QKeySequence(s) for s in sequences])


def labelled(text, window, key):
    """Text položky v nabídce pod pravým tlačítkem i s klávesou z tabulky (sama ji nepřipojuje)."""
    return f'{text}\t{shortcuts.shown(window, key).partition(", ")[0]}'


def _tell(target, window, key):
    target.setToolTip(f'{target.toolTip()}  ({shortcuts.shown(window, key)})')


def attach(dialog, window, calls, canvas=None):
    """Připojí všechny klávesy okna `window` z tabulky. `calls`: id → tlačítko nebo položka nabídky (klávesa ji stiskne),
    funkce, nebo dvojice (tlačítko, funkce), kde tlačítko klávesu jen ukazuje ve vysvětlivce. Klávesy `p:` platí na `canvas`."""
    calls = {**calls, shortcuts.HELP: lambda: show_help(dialog, window)}
    missing = set(shortcuts.WINDOWS[window].keys) ^ set(calls)
    if missing:
        raise KeyError(f'{window}: klávesy bez obsluhy nebo mimo tabulku: {sorted(missing)}')
    digits = {}
    for key, what in calls.items():
        button, fn = what if isinstance(what, tuple) else (what, what)
        if isinstance(button, (QAbstractButton, QAction)):
            _tell(button, window, key)
        press = fn.click if isinstance(fn, QAbstractButton) else fn.trigger if isinstance(fn, QAction) else fn
        for only, seq in shortcuts.sequences(window, key):
            if isinstance(fn, QAction):                          # nabídka klávesu ukáže vedle textu
                fn.setShortcut(QKeySequence(seq))
            else:                                                # ne button.setShortcut: tu smaže každé setText; vypnuté click nepustí
                QShortcut(QKeySequence(seq), canvas if only else dialog, press,
                          context=Qt.ShortcutContext.WidgetShortcut if only else Qt.ShortcutContext.WindowShortcut)
            if seq.rpartition('+')[2].isdigit():
                digits[seq] = press
    if digits:
        Digits(dialog, digits)


def show_help(dialog, window):
    from .dialogs import KeysHelp
    KeysHelp(dialog, getattr(dialog.parentWidget(), 'keymap', None) or Keymap(), window).exec()


def help_button(dialog, window):
    """Malé tlačítko s otazníkem: všechny klávesy a ovládání plátna v okně, stejně jako F1."""
    from .icons import icon
    b = QToolButton()
    b.setIcon(icon('help'))
    b.setAutoRaise(True)
    b.setToolTip('Klávesy a ovládání myší v tomto okně  (F1)')
    b.clicked.connect(lambda _c=False: show_help(dialog, window))
    return b
