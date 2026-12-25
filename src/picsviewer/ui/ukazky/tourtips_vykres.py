"""Tipy ukázky „Výkresy a schémata“: skutečné okno Výkres nad cvičným schématem a plánem, myš v něm hraje jeviště."""
from PySide6.QtCore import QEvent

from ...core import vfs
from .tourmouse import drag, mouse, need, press


def vykres(text, keys='', name='Schema.png'):
    """Tip nad výkresem `fn(s, d)`: vloží okno, převede obrázek a po tipu okno zavře bez ptaní na uložení."""
    def wrap(fn):
        def tip(s):
            from ..vykres.dlg_vektor import VectorDialog
            from ..vykres.vekjob import reader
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
    yield from drag(s, d.canvas, (300, 158), (300, 88))
    need(d.canvas.d.changes, 'součástka se neposunula')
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
    need(any(q.text == 'R1 4,7 kΩ' for q in d.canvas.d.shapes.values()), 'popisek se nepřepsal')


@vykres('Kde jsou ve schématu všechny odpory? Stačí orámovat jeden a program najde ostatní, i otočené.', 'F')
def najit(s, d):
    yield s.point(d.buttons['vzor']) + s.click()
    d.look()
    yield from drag(s, d.canvas, (215, 122), (385, 238))
    while d.find.job is not None:
        yield .1
    need(len(d.find.good()) == 2, 'stejné součástky se nenašly')
    yield s.point(d.find.list)
    yield s.say('Nalezená místa jdou vybrat najednou, okomentovat nebo nahradit vzorem. Klik na místo ho ze seznamu vyřadí.')


@vykres('Stačí znát jednu skutečnou délku, třeba šířku bytu. Všechny ostatní míry pak program dopočítá.', '', 'Plan_bytu.png')
def meritko(s, d):
    c = d.canvas
    yield s.point(d.buttons['meritko']) + s.click()
    d.ask_scale(960, '9,6 m')
    yield s.point(d.buttons['kota']) + s.click()
    d.use('kota')
    yield from press(s, c, 800, 350)
    mouse(c, QEvent.Type.MouseMove, 800, 410)
    yield from press(s, c, 800, 410)
    d.use('vyber')
    need(any(q.kind == 'kota' for q in c.d.shapes.values()), 'kóta nevznikla')
    yield s.say('Kóta se připojí ke zdi a ukazuje skutečnou délku. Když se zeď posune, číslo se samo změní.', 'K')


@vykres('Výkres se uloží vedle skenu jako SVG, i se seznamem změn. Příště se v něm pokračuje tam, kde práce skončila.', 'Ctrl+S')
def predat(s, d):
    yield s.point(d.btn_save) + 1.2
    yield s.point(d.btn_export)
    yield s.say('Export připraví DXF pro CAD, PDF k tisku, obrázek PNG nebo čisté SVG bez historie.')


TIPY = [('Převést sken na čáry', prevest), ('Posunout součástku', posunout), ('Přepsat popisky', prepsat),
        ('Najít stejné součástky', najit), ('Skutečné rozměry', meritko), ('Uložit a předat', predat)]
