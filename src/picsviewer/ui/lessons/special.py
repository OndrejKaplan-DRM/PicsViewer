"""Díly 17–20: staré fotky z alba, text z fotky, výkres ze skenu a hledání funkcí."""
import os

from ..tutorial import props
from .common import opened
from .practice import PAPERS
from .reading import feed, finish, recorded

BILL = 'Faktura.jpg'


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
