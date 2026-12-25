"""Tipy ukázky „Staré fotky ze skeneru“: skutečné okno Digitalizace nad cvičnou stránkou alba, myš v něm hraje jeviště."""
from ...core import vfs
from .tourmouse import drag, need, press, spot, write


def okno(text, keys=''):
    """Tip nad oknem `fn(s, d)`: vloží ho a počká, až program najde fotky (hledání je vidět živě)."""
    def wrap(fn):
        def tip(s):
            from ..fotky.dlg_oldphoto import OldPhotoDialog
            d = OldPhotoDialog(s.win, [vfs.entry_for(s.practice.path('Sken_alba.jpg'))])
            yield s.embed(d, .94, .77)
            yield s.say(text, keys)
            while d.view.scene is None or d.view.shown is not None:
                need(d.sheet.state != 'chyba', d.sheet.error)
                yield .1
            need(len(d.view.frames) == 3, f'na cvičném skenu jsou 3 fotky, našlo se {len(d.view.frames)}')
            yield .6
            yield from fn(s, d)
            yield 1.6
        return tip
    return wrap


def sken(s):
    yield s.open('Sken_alba.jpg')
    yield s.say('Staré fotky stačí položit na sklo skeneru po několika, i nakřivo. Jde skenovat i celá stránka alba s nalepenými fotkami.')
    yield 1.4


def najit(s):
    yield s.select('Sken_alba.jpg') + s.point('old_photos')
    yield s.say('Digitalizace najde na skenu každou fotku zvlášť. Najednou jde otevřít i celá složka skenů.', 'Ctrl+Shift+G')
    yield s.click()
    yield from _najit(s)


@okno('Červeně se kreslí, co program zrovna zkouší. Zelený rámeček má jistý okraj, žlutý je dobré si prohlédnout.', 'Ctrl+Shift+G')
def _najit(s, d):
    yield s.point(d.legend)


@okno('Když okraj nesedí, stačí chytit roh nebo stranu a potáhnout. Lupa ukazuje, kam přesně čára padne.')
def opravit(s, d):
    f = d.view.frames[0]
    d.view.select(f.id)
    (x, y), (cx, cy) = f.quad[2], f.center
    yield from drag(s, d.view, (x, y), (x + (cx - x) * .35, y + (cy - y) * .35))
    need(d.view.frames[0].hand, 'rámeček se neopravil')
    yield s.point(d.btn_undo)
    yield s.say('Každou úpravu rámečku vrátí Zpět. Klávesa H přitáhne rámeček na nejbližší okraje fotky.', 'Ctrl+Z')
    yield s.click()
    d.travel(-1)


@okno('Vynechaná fotka se přidá klepnutím. Nebo jde kolem ní natáhnout rámeček, okraje si program najde sám.')
def pridat(s, d):
    f = d.view.frames[1]
    d.view.select(f.id)
    d.delete()
    yield .5
    yield from press(s, d.view, *f.center)
    need(len(d.view.frames) == 3, 'fotka se klepnutím nepřidala')


@okno('Vpravo je vybraná fotka před úpravou a po ní. Čárou mezi nimi jde hýbat.')
def ozivit(s, d):
    for n, f in enumerate(d.view.frames[:2]):
        d.view.select(f.id)
        yield s.point(d.pair) + .5
        for at in (.25, .8, .5) if n == 0 else ():
            d.pair.slide_to(at)
            yield .35
    yield s.point(d.sila)
    yield s.say('Síla úpravy jde změnit nebo vypnout, aby barvy zůstaly věrné. Sken se nemění nikdy.')


@okno('Kdo je na fotce, je dobré zapsat hned, dokud to někdo ví. Popis i datum se uloží přímo do fotky a ukáže je i Průzkumník.', 'F2')
def popsat(s, d):
    d.view.select(d.view.frames[0].id)
    for line, text in ((d.who, 'Babička u chalupy'), (d.when, 'léto 1968')):
        yield s.point(line) + s.click()
        line.setFocus()
        yield from write(line, text)
    f = d.view.frame()
    need((f.who, f.when) == ('Babička u chalupy', 'léto 1968'), 'popis se nezapsal')
    yield s.point(d.about)
    yield s.say('Datum stačí zhruba. Řádek pod ním hned řekne, kam se fotka podle něj zařadí. Stejné datum jde dát i ostatním.')


@okno('Uloží se jen zaškrtnuté fotky, každá do svého souboru vedle skenu. Vrátí je Zpět v hlavním okně.', 'Ctrl+S')
def ulozit(s, d):
    yield s.point(d.save_btn) + s.click()
    d.save()
    while d.saving is not None:
        yield .1
    need(len(d.out) == 3, 'fotky se neuložily')
    f = d.view.frames[0]
    yield s.point(spot(s, d.view, *f.center, 30))
    yield s.say('Uložené mají fajfku. Když se rámeček potom opraví, nové uložení nahradí jen tu svou fotku.')


TIPY = [('Jak skenovat', sken), ('Najít fotky na skenu', najit), ('Opravit rámeček', opravit), ('Přidat vynechanou fotku', pridat),
        ('Oživit barvy', ozivit), ('Popsat, kdo na nich je', popsat), ('Uložit zvlášť', ulozit)]
