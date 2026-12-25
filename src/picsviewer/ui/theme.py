"""Vzhled: klasický Windows 2000 / Total Commander, Windows XP (béžový) nebo systémový."""
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

PALETTES = {
    'classic': dict(window='#d4d0c8', base='#ffffff', alt='#f3f2ee', text='#000000', button='#d4d0c8',
                    highlight='#0a246a', hl_text='#ffffff', light='#ffffff', midlight='#e3e1dc',
                    mid='#a09d96', dark='#808080', shadow='#404040', tip='#ffffe1', link='#0000ff'),
    'xp': dict(window='#ece9d8', base='#ffffff', alt='#f7f6f0', text='#000000', button='#ece9d8',
               highlight='#316ac5', hl_text='#ffffff', light='#ffffff', midlight='#f1efe2',
               mid='#aca899', dark='#9d9d92', shadow='#716f64', tip='#ffffe1', link='#0000ff'),
}

# význam barev ve všech oknech, která ukazují práci programu (čtení textu, výkres, staré fotky)
ZELENA, ZLUTA, SEDA = QColor(40, 160, 60), QColor(240, 180, 0), QColor(130, 130, 130)          # jisté, ke kontrole, čeká
CERVENA, ORANZ = QColor(215, 25, 25), QColor(240, 120, 0)                                      # právě se dělá, dělá se znovu
FIALA, MODRA = QColor(140, 60, 200), QColor(40, 110, 220)                                      # potvrdil uživatel, pomocné čáry

QSS = '''
QStatusBar::item { border: 1px solid %(dark)s; border-right-color: %(light)s; border-bottom-color: %(light)s; }
QStatusBar QLabel { padding: 0 4px; }
QToolBar { border: none; spacing: 1px; padding: 1px; }
QToolButton { padding: 2px; }
QPushButton#fkey { border: 1px solid %(dark)s; border-top-color: %(light)s; border-left-color: %(light)s;
                   background: %(button)s; padding: 2px 6px; text-align: left; min-height: 16px; }
QPushButton#fkey:pressed { border-color: %(light)s; border-top-color: %(dark)s; border-left-color: %(dark)s; }
QDockWidget { color: white; font-weight: bold; }
QDockWidget::title { background: %(caption)s; padding: 2px 4px; text-align: left; }
QLabel#paneltitle { background: %(caption)s; color: white; padding: 2px 4px; font-weight: bold; }
QToolTip { background: %(tip)s; color: black; border: 1px solid black; }
'''


def apply_theme(app: QApplication, theme='classic', font_family='Tahoma', font_size=8.8):
    if theme == 'system':
        keys = [k.lower() for k in QStyleFactory.keys()]
        for cand in ('windows11', 'windowsvista', 'fusion'):
            if cand in keys:
                app.setStyle(QStyleFactory.create(cand))
                break
        app.setPalette(app.style().standardPalette())
        app.setStyleSheet('')
    else:
        app.setStyle(QStyleFactory.create('Windows'))
        c = PALETTES.get(theme, PALETTES['classic'])
        pal = QPalette()
        role = QPalette.ColorRole
        for r, k in ((role.Window, 'window'), (role.Base, 'base'), (role.AlternateBase, 'alt'),
                     (role.Text, 'text'), (role.WindowText, 'text'), (role.ButtonText, 'text'),
                     (role.Button, 'button'), (role.Highlight, 'highlight'), (role.HighlightedText, 'hl_text'),
                     (role.Light, 'light'), (role.Midlight, 'midlight'), (role.Mid, 'mid'), (role.Dark, 'dark'),
                     (role.Shadow, 'shadow'), (role.ToolTipBase, 'tip'), (role.ToolTipText, 'text'),
                     (role.Link, 'link')):
            pal.setColor(r, QColor(c[k]))
        grp = QPalette.ColorGroup
        for r in (role.Text, role.WindowText, role.ButtonText):
            pal.setColor(grp.Disabled, r, QColor(c['dark']))
        app.setPalette(pal)
        caption = '#0a246a' if theme == 'classic' else '#0054e3'
        app.setStyleSheet(QSS % dict(c, caption=caption))
    f = QFont(font_family) if font_family else QApplication.font()
    if font_family and not QFont(font_family).exactMatch():
        f = QApplication.font()
    f.setPointSizeF(float(font_size))
    app.setFont(f)
