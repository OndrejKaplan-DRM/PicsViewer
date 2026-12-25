"""Tipy ukázky „Výkresy a schémata“: skutečné okno Výkres nad cvičným schématem a plánem, myš v něm hraje jeviště."""
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from ..core import vfs

LEFT, NONE = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton


def vykres(text, keys='', name='Schema.png'):
    """Tip nad výkresem `fn(s, d)`: vloží okno, převede obrázek a po tipu okno zavře bez ptaní na uložení."""
    def wrap(fn):
        def tip(s):
            from .dlg_vektor import VectorDialog
            from .vekjob import reader
            entry = vfs.entry_for(s.practice.path(name))
            d = VectorDialog(s.win, name, entry.real, reader(entry))
            s.win.drawings.append(d)
            try:
                yield s.embed(d, .94, .77)
                d.open_or_trace()
                yield s.say(text, keys)
                while d.job is not None:                         # čte se a převádí na pozadí, průběh kreslí okno
                    yield .1
                yield .7
                d._grow.stop()
                d.canvas.hidden = set()
                yield from fn(s, d)
                yield 1.6
            finally:
                d.canvas.d.set_saved()
                d.close()
                s.unembed()
        return tip
    return wrap


def _need(ok, what):
    """Ukázka má předvést skutečný výsledek; když se nepovedl, přehrávač tip přeskočí a zapíše proč."""
    if not ok:
        raise RuntimeError(what)


def _spot(s, c, x, y, half=1):
    """Místo výkresu jako obdélník v okně ukázky."""
    p = c.mapTo(s.win, c.to_view(x, y).toPoint())
    return QRect(p - QPoint(half, half), p + QPoint(half, half))


def _mouse(c, kind, x, y):
    p, b = c.to_view(x, y), NONE if kind == QEvent.Type.MouseMove else LEFT
    down = LEFT if kind != QEvent.Type.MouseButtonRelease else NONE
    QApplication.sendEvent(c, QMouseEvent(kind, p, QPointF(c.mapToGlobal(p)), b, down, Qt.KeyboardModifier.NoModifier))


def _press(s, c, x, y):
    """Klik do výkresu."""
    yield s.point(_spot(s, c, x, y, 6))
    _mouse(c, QEvent.Type.MouseButtonPress, x, y)
    _mouse(c, QEvent.Type.MouseButtonRelease, x, y)
    yield s.click()


def _drag(s, c, a, b):
    """Tažení ve výkresu z bodu do bodu; ukazatel jeviště jede s myší."""
    yield s.point(_spot(s, c, *a, 6))
    _mouse(c, QEvent.Type.MouseButtonPress, *a)
    yield s.click()
    s.mark = None
    at = lambda k: (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)      # noqa: E731
    yield s._go(QPointF(_spot(s, c, *b).center()), 1.4, lambda k: _mouse(c, QEvent.Type.MouseMove, *at(k)))
    s.during = None
    _mouse(c, QEvent.Type.MouseMove, *b)
    _mouse(c, QEvent.Type.MouseButtonRelease, *b)
    yield .5


def prevest(s):
    yield s.open('Schema.png')
    yield s.point('vector')
    yield s.say('Sken schématu, plánu nebo mapy jde převést na čáry. Původní soubor zůstane, jak je.', 'Ctrl+Shift+V')
    yield s.click()
    yield from _prevod(s)


@vykres('Program postupně hledá písmo, čáry a kružnice a všechno, co najde, rovnou kreslí. Oranžově ohraničené jsou popisky.', 'Ctrl+Shift+V')
def _prevod(s, d):
    yield s.point(d.fade)
    yield s.say('Posuvník Předloha zeslabí nebo zesílí původní sken pod čarami. Hned je vidět, jestli něco nechybí.')
    for v in (70, 100, 60, 25, 0, 35):
        d.fade.setValue(v)
        yield .4


@vykres('Součástka se posune tažením myší. Přívody zůstanou připojené a rovné, posunou se s ní nebo se zalomí.', 'V')
def posunout(s, d):
    yield from _drag(s, d.canvas, (300, 158), (300, 88))
    _need(d.canvas.d.changes, 'součástka se neposunula')
    d.tabs.setCurrentWidget(d.changes)
    yield s.point(d.changes.list)
    yield s.say('Každá úprava je v seznamu změn a jde vrátit zvlášť, i když po ní přišly další.', 'Ctrl+Z')


@vykres('Texty jsou po převodu obrysy z předlohy. Přečte je OCR-boy, nebo jdou psát ručně: Enter zapíše a skočí na další.', 'F3')
def prepsat(s, d):
    yield s.point(d.btn_texts) + s.click()
    p = d.texts
    p.open()
    yield s.point(p.btn_read) + .5
    yield s.point(p.picture) + .5
    for text in ('R1', 'R1 4,7', 'R1 4,7 kΩ'):
        p.field.setPlainText(text)
        yield .4
    yield s.point(p.btn_ok) + s.click()
    p.approve()
    _need(any(q.text == 'R1 4,7 kΩ' for q in d.canvas.d.shapes.values()), 'popisek se nepřepsal')


@vykres('Kde jsou ve schématu všechny odpory? Stačí orámovat jeden a program najde ostatní, i otočené.', 'F')
def najit(s, d):
    yield s.point(d.buttons['vzor']) + s.click()
    d.look()
    yield from _drag(s, d.canvas, (215, 122), (385, 238))
    while d.find.job is not None:
        yield .1
    _need(len(d.find.good()) == 2, 'stejné součástky se nenašly')
    yield s.point(d.find.list)
    yield s.say('Nalezená místa jdou vybrat najednou, okomentovat nebo nahradit vzorem. Klik na místo ho ze seznamu vyřadí.')


@vykres('Stačí znát jednu skutečnou délku, třeba šířku bytu. Všechny ostatní míry pak program dopočítá.', '', 'Plan_bytu.png')
def meritko(s, d):
    c = d.canvas
    yield s.point(d.buttons['meritko']) + s.click()
    d.ask_scale(960, '9,6 m')
    yield s.point(d.buttons['kota']) + s.click()
    d.use('kota')
    yield from _press(s, c, 800, 350)
    _mouse(c, QEvent.Type.MouseMove, 800, 410)
    yield from _press(s, c, 800, 410)
    d.use('vyber')
    _need(any(q.kind == 'kota' for q in c.d.shapes.values()), 'kóta nevznikla')
    yield s.say('Kóta se připojí ke zdi a ukazuje skutečnou délku. Když se zeď posune, číslo se samo změní.', 'K')


@vykres('Výkres se uloží vedle skenu jako SVG, i se seznamem změn. Příště se v něm pokračuje tam, kde práce skončila.', 'Ctrl+S')
def predat(s, d):
    yield s.point(d.btn_save) + 1.2
    yield s.point(d.btn_export)
    yield s.say('Export připraví DXF pro CAD, PDF k tisku, obrázek PNG nebo čisté SVG bez historie.')


TIPY = [('Převést sken na čáry', prevest), ('Posunout součástku', posunout), ('Přepsat popisky', prepsat),
        ('Najít stejné součástky', najit), ('Skutečné rozměry', meritko), ('Uložit a předat', predat)]
