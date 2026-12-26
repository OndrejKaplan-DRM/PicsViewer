"""Společné kroky dílů PicsVieweru: otevřít fotku, vybrat víc souborů, obrázek do kulisy."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from ..tutorial.acts import LessonError

CTRL, SHIFT = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier


def shown(s, name=None):
    """Počká, až je v prohlížeči načtená fotka (a případně ta správná)."""
    w = s.win

    def ready():
        e = w.viewer.current_entry()
        return w.mode == 'viewer' and w.viewer.ready(0) and (name is None or e is not None and e.name == name)
    yield s.until(ready, 15, .3, f'fotka {name or ""} se neotevřela')


def opened(s, name):
    """Dvojklik na fotku v seznamu."""
    yield s.click('file:' + name, double=True)
    yield shown(s, name)


def chosen(s, *names, wait=.25):
    """Vybere soubory: první kliknutím, další s klávesou Ctrl."""
    for i, name in enumerate(names):
        yield s.click('file:' + name, mods=CTRL if i else Qt.KeyboardModifier.NoModifier, mark=False, wait=wait)
    s.need(len(s.win.browser.selected_entries()) == len(names), 'soubory se nevybraly')


def names(s):
    """Jména souborů, která jsou teď v seznamu."""
    return [e.name for e in s.win.browser.model.entries if e.kind == 'file']


def thumb(path, width=320):
    """Zmenšená fotka do kulisy (mail, složka, chat)."""
    px = QPixmap(path)
    if px.isNull():
        raise LessonError(f'obrázek do kulisy nejde načíst: {os.path.basename(path)}')
    return px.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)


def size_text(path):
    n = os.path.getsize(path)
    return f'{n / 2**20:.1f} MB'.replace('.', ',') if n >= 2**20 else f'{round(n / 1024)} kB'
