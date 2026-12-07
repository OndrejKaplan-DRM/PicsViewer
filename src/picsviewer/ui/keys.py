"""Převod stisku klávesy na zápis pro registr kláves (actions.Keymap).

Číslice na horní řadě české klávesnice dávají znaky +ěščřžýáíé; zkratky s číslicemi proto
ve Windows čteme podle virtuálního kódu klávesy (VK_0–VK_9), aby Ctrl+1 fungovalo bez Shiftu.
U symbolů (+ - * /) se Shift ignoruje: znak už ho v sobě nese (* je na US klávesnici Shift+8).
"""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

from ..actions import norm

_MODS = [(Qt.KeyboardModifier.ControlModifier, 'Ctrl'), (Qt.KeyboardModifier.AltModifier, 'Alt'),
         (Qt.KeyboardModifier.ShiftModifier, 'Shift')]
_IGNORE = {Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr}


def event_to_seq(ev) -> str:
    key = ev.key()
    if key in _IGNORE or key == Qt.Key.Key_unknown:
        return ''
    mods = ev.modifiers()
    if os.name == 'nt':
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
