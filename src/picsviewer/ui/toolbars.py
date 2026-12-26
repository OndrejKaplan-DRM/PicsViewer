"""Panel nástrojů bez záplavy ikon: základní sada podle režimu (seznam / obrázek) a funkce, které si uživatel připne.

Co na panelu není, najde „Najít funkci“ na jeho konci; odtud i z nabídky pravým tlačítkem se funkce připne.
Celá původní sada se vrátí volbou Nastavení → Vzhled → Panel nástrojů.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu, QSizePolicy, QToolButton, QWidget

from ..actions import BY_ID, TOOLBAR

BASE = {
    'browser': ['go_back', 'go_forward', 'go_up', '|', 'fav_menu', '|', 'view_thumbs', 'view_details', '|',
                'view_image', 'slideshow', '|', 'undo'],
    'viewer': ['back_to_list', '|', 'prev', 'next', '|', 'zoom_fit', 'zoom_100', '|', 'rotate_left', 'rotate_right',
               'crop', '|', 'undo', 'redo', 'before_after', '|', 'save'],
}
TAIL = ['palette', 'problem']


def pins(settings):
    """Připnuté funkce v pořadí; neznámé (z jiné verze programu) se přeskočí."""
    return [p for p in settings.get('ui.toolbar_pins').replace(',', ';').split(';') if p in BY_ID]


def items(settings, mode):
    """Co na panelu bude: identifikátory akcí a '|' jako oddělovač, bez závěrečných tlačítek."""
    base = TOOLBAR if settings.get('ui.toolbar') == 'full' else BASE[mode]
    base = [a for a in base if a not in TAIL]
    extra = [p for p in pins(settings) if p not in base and p not in TAIL]
    return base + (['|'] + extra if extra else [])


def fill(win):
    """Naplní panel podle režimu okna. Volá se při startu, přepnutí režimu a po změně nastavení."""
    tb, want = win.tb_main, items(win.s, win.mode)
    if getattr(tb, 'filled', None) == want:
        return
    tb.setUpdatesEnabled(False)
    for a in tb.actions():
        tb.removeAction(a)
        if a not in win.qa.values():        # oddělovače a pružina patří panelu, akce oknu
            a.deleteLater()
    for aid in want:
        tb.addSeparator() if aid == '|' else tb.addAction(win.qa[aid])
    gap = QWidget()
    gap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    tb.addWidget(gap)
    for aid in TAIL:
        tb.addAction(win.qa[aid])
    find = tb.widgetForAction(win.qa['palette'])
    if isinstance(find, QToolButton):       # jediné tlačítko s textem: odtud vede cesta ke všemu ostatnímu
        find.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    win.undo_menus()
    tb.filled = want
    tb.setUpdatesEnabled(True)


def set_pin(win, aid, on):
    """Připne funkci na konec panelu, nebo ji odepne."""
    cur = [p for p in pins(win.s) if p != aid]
    if on:
        cur.append(aid)
    win.s.set('ui.toolbar_pins', ';'.join(cur))
    fill(win)
    win.status_msg(f'{BY_ID[aid].label.rstrip("…")}: ' + ('připnuto na panel nástrojů' if on else 'odepnuto z panelu'))


def pinnable(win, aid):
    """Jde funkci připnout? Ne, když na panelu je sama od sebe."""
    return aid in BY_ID and aid not in TAIL and aid not in [a for a in items(win.s, win.mode) if a not in pins(win.s)]


def menu(win, pos):
    """Nabídka pravým tlačítkem na panelu."""
    m = QMenu(win)
    at = win.tb_main.actionAt(pos)
    aid = next((i for i, a in win.qa.items() if a is at), None)
    if aid in pins(win.s):
        m.addAction(f'Odepnout: {BY_ID[aid].label.rstrip("…")}', lambda: set_pin(win, aid, False))
        m.addSeparator()
    m.addAction('Připnout další funkci…', lambda: win.act_palette())
    full = m.addAction('Všechny ikony')
    full.setCheckable(True)
    full.setChecked(win.s.get('ui.toolbar') == 'full')
    full.toggled.connect(lambda on: (win.s.set('ui.toolbar', 'full' if on else 'simple'), fill(win)))
    text = m.addAction('Popisky pod ikonami')
    text.setCheckable(True)
    text.setChecked(win.s.get('ui.toolbar_text'))
    text.toggled.connect(lambda on: (win.s.set('ui.toolbar_text', on), style(win)))
    m.addSeparator()
    m.addAction('Skrýt panel (zpět v Zobrazení → Panely)', lambda: win.qa['panel_toolbar'].setChecked(False))
    return m


def style(win):
    """Popisky pod ikonami podle nastavení; tlačítko Najít funkci má text vždy vedle ikony."""
    win.tb_main.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon if win.s.get('ui.toolbar_text')
                                   else Qt.ToolButtonStyle.ToolButtonIconOnly)
    find = win.tb_main.widgetForAction(win.qa['palette'])
    if isinstance(find, QToolButton):
        find.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
