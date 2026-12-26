"""Díly 17–20: staré fotky z alba, text z fotky, výkres ze skenu a hledání funkcí."""
import os

from ..tutorial import props
from .common import names, opened, thumb
from .practice import ALBUM, PAPERS
from .reading import feed, finish, recorded

PAGE, BILL = 'Strana_alba.jpg', 'Faktura.jpg'


def on(view, x, y):
    """Bod skenu nebo výkresu jako cíl: `view` je plátno okna, `x`, `y` body obrázku."""
    return lambda: (view, view.to_view(x, y))


def prints(s):
    """17. Staré fotky z alba."""
    w = s.win
    yield s.chapter('Strana z alba')
    yield s.say('Staré album se naskenuje po celých stranách. Fotky v něm přitom můžou být nalepené i nakřivo.', 'album', '→', 'scan')
    yield s.click(lambda: s.row(w.tree, ALBUM))
    yield s.click('file:' + PAGE)
    yield s.rest()
    yield s.say('Nabídka Nástroje, Digitalizace starých fotek. Program na skenu najde každou fotku zvlášť.', 'search', 'photos')
    yield s.menu('old_photos')
    d = s.dlg
    v = d.view
    yield s.until(lambda: v.scene is not None and v.shown is None or d.sheet.error, 40, 2.5, 'fotky na skenu se nehledají')
    s.need(len(v.frames) == 3, d.sheet.error or f'na stránce jsou 3 fotky, našlo se {len(v.frames)}')
    yield s.say('Zelený rámeček má jistý okraj. Kde by si program jistý nebyl, byl by žlutý a čekal na prohlédnutí.', 'ok', 'warn')
    yield s.point(d.legend)
    yield s.rest()

    yield s.chapter('Když rámeček nesedí')
    f = v.frames[0]
    v.select(f.id)
    (x, y), (cx, cy) = f.quad[2], f.center
    yield s.say('Rámeček se opraví tažením za roh nebo za stranu. Lupa přitom ukazuje, kam přesně čára padne.', 'crop', 'zoom')
    yield s.drag(on(v, x, y), on(v, x + (cx - x) * .3, y + (cy - y) * .3), 1.6)
    s.need(v.frames[0].hand, 'roh rámečku se neposunul')
    yield s.say('Ctrl+Z vrátí každou úpravu. A klávesa H přitáhne rámeček na nejbližší okraj fotky sama.', 'undo', 'keyboard')
    yield s.strike('Ctrl+Z', v, wait=.6)
    s.need(not v.frames[0].hand, 'úprava rámečku se nevrátila')
    yield s.say('Kdyby program některou fotku vynechal, stačí do ní kliknout a rámeček se udělá.', 'click', 'crop')
    f = v.frames[2]
    v.select(f.id)
    yield s.strike('Delete', v, wait=.5)
    s.need(len(v.frames) == 2, 'rámeček nejde smazat')
    yield s.click(on(v, *f.center), wait=.6)
    s.need(len(v.frames) == 3, 'kliknutím se fotka nenašla')

    yield s.chapter('Vybledlé barvy a kdo na nich je')
    yield s.say('Papír časem vybledne a zežloutne. Úprava Středně vrátí barvám kontrast a nic nedokresluje.', 'palette', 'sun')
    v.select(v.frames[0].id)
    yield s.pick(d.sila, 'Středně')
    yield 1.2
    yield s.say('Vlevo od čáry je fotka před úpravou, vpravo po ní. Čárou jde hýbat.', 'compare', 'drag')
    yield s.drag((d.pair, (.5, .5)), (d.pair, (.22, .5)), 1.0, wait=.3)
    yield s.drag((d.pair, (.22, .5)), (d.pair, (.75, .5)), 1.2, wait=.3)
    yield s.drag((d.pair, (.75, .5)), (d.pair, (.5, .5)), .7)
    yield s.say('Kdo a kde to je, se vyplatí napsat hned, dokud to v rodině někdo ví.', 'person', 'pen')
    yield s.type(d.who, 'Louka za babiččinou chalupou')
    yield s.say('Datum stačí zhruba. Řádek pod ním hned řekne, kam se fotka podle něj zařadí.', 'clock', 'photos')
    yield s.type(d.when, 'léto 1974')
    yield s.point(d.about)
    yield s.rest()
    yield s.say('Celá strana je nejspíš ze stejné doby, takže stejné datum dostanou i ostatní fotky.', 'copy', 'clock')
    yield s.drop(d.btn_share, 'Datum i ostatním')
    s.need(all(f.when for f in v.frames), 'datum nedostaly všechny fotky')

    yield s.chapter('Každá zvlášť')
    yield s.say('Uloží se tři samostatné fotky, narovnané a s oživenými barvami. Sken alba zůstane, jak byl.', 'disk', 'photos')
    yield s.click(d.save_btn)
    yield s.until(lambda: d.saving is None, 30, 1, 'ukládání se nedokončilo')
    s.need(len(d.out) == 3, 'fotky se neuložily')
    saved = d.out[0][1]
    first = os.path.basename(saved)
    yield s.rest()
    yield s.click(d.btn_close)
    yield s.until(lambda: first in names(s), 10, .3, 'uložené fotky nejsou v seznamu')
    yield s.say('Popis i datum jsou zapsané přímo ve fotce, takže je ukáže i Průzkumník Windows.', 'tag', 'folder')
    yield s.click('file:' + first)
    yield s.frame('@info')
    yield s.rest()
    s.unframe()
    yield s.say('A z krabice na půdě je najednou něco, co se dá poslat celé rodině.', 'chat', 'person')
    talk = props.Chat('Rodina', [(False, 'Nemáš náhodou fotky od babičky?')])
    yield s.prop(talk, (.36, .62), 'right')
    talk.send(thumb(saved, 420))
    yield 1.0
    talk.send('Louka za chalupou, léto 1974')
    yield 1.2
    talk.send('To je krása! Odkud to máš?', me=False)
    yield s.rest()


def read(s):
    """18. Přečíst text z fotky."""
    w = s.win
    with recorded():
        yield s.chapter('Faktura z mobilu')
        yield s.say('Faktura přišla jen jako fotka z mobilu a částky z ní mají být v tabulce. Opisovat se nic nemusí.', 'phone', '→', 'excel')
        yield s.click(lambda: s.row(w.tree, PAPERS))
        yield opened(s, BILL)
        yield s.say('Fotka je trochu nakřivo a ne úplně ostrá. Tak to z telefonu chodí a čtení si s tím poradí.', 'camera', 'text')
        yield s.rest()
        yield s.say('Nabídka Nástroje, Přečíst text. Čte OCR-boy, sourozenec ze stejné složky jako PicsViewer.', 'text', 'app')
        yield s.menu('ocr')
        d = s.dlg
        yield feed(s, d, 'puvodni', .8)

        yield s.chapter('Co se při čtení děje')
        yield s.say('Program našel rohy listu. Teď ho narovná, jako by ležel ve skeneru, a najde řádky.', 'crop', '→', 'scan')
        yield feed(s, d, 'radky', 2.4)
        yield s.say('Každý řádek čtou dva různé motory a jeden o druhém neví. Vpravo je vidět, co který z nich přečetl.', 'eye', 'eye', 'lines')
        yield feed(s, d, 'cte_a', 5.5)
        yield s.say('Kde se shodnou, je slovo zelené. Kde ne, zůstane žluté a počká na člověka.', 'ok', 'warn')
        yield feed(s, d, 'hlas', 3.6)
        yield s.say('Čísla si program ještě přepočítal: 3 480 a 1 250 je opravdu 4 730, součet sedí.', 'sum', 'ok')
        yield feed(s, d, 'strana_hotova', .8)
        yield s.point(lambda: s.row(d.livep.log, d.livep.log.count() - 3), spot=(.93, .6))
        yield s.rest()
        yield s.say('Tohle byl záznam skutečného čtení, jen zpomalený. Doopravdy trvalo čtyři vteřiny.', 'clock', 'info')
        yield s.rest()
        yield finish(s, d)

        yield s.chapter('Zkontrolovat nejisté')
        r, job = d.review, d.job
        s.need((len(job.pages[0].words()), job.left()) == (44, 2), 'záznam čtení má jiný počet slov')
        yield s.say('Ze 44 slov zbývají ke kontrole dvě. U každého je výřez z fotky a důvod, proč si program není jistý.', 'zoom', 'help')
        yield s.frame(r.crop)
        yield s.frame(r.why)
        yield s.rest()
        s.unframe()
        yield s.say('Žďár je přečtený správně. Enter slovo schválí a skočí na další.', 'keyboard', 'ok')
        yield s.strike('Return', r.edit, label='Enter', wait=.6)
        yield s.say('Tady jeden motor viděl písmeno x a druhý křížek. Jiné čtení by se vybralo kliknutím, platí ale křížek.', 'help', 'click')
        yield s.point(r.sugs[0])
        yield s.rest()
        yield s.strike('Return', r.edit, label='Enter', wait=.6)
        s.need(job.left() == 0, 'zůstala neschválená slova')

        yield s.chapter('Do Wordu a Excelu')
        yield s.say('Jedno tlačítko uloží Word, Excel i čistý text do nové složky vedle fotky. Fotka zůstane, jak byla.', 'word', 'excel', 'txt')
        yield s.click(d.btn_save, wait=.8)
        s.need(os.path.isfile(os.path.join(job.saved_to, 'Faktura.xlsx')), 'tabulka se neuložila')
        yield s.rest()
        rows = table(job)
        yield s.click(d.btn_close)
        yield s.say('V Excelu jsou položky v řádcích a částky ve sloupci, takže se dají rovnou sečíst.', 'table', 'sum')
        yield s.prop(props.Sheet('Faktura.xlsx', rows, (2,)), (.52, .46))
        yield s.rest()


def table(job):
    """Tabulka z přečtené faktury tak, jak odešla do Excelu."""
    from ...core import ocrexport
    out = []
    for _page, item in ocrexport.tables(job.pages):
        grid = {(c[0], c[1]): ' '.join(filter(None, (ocrexport.line_text(r, job.fixes) for r in c[4]))) for c in item.cells}
        out += [[grid.get((r, c), '') for c in range(item.cols)] for r in range(item.rows)]
    return out
