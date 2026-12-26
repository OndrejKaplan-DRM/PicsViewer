"""Díly 17–20: staré fotky z alba, text z fotky, výkres ze skenu a hledání funkcí."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit

from ...actions import ACTIONS
from ..tutorial import props
from .common import names, opened, shown, size_text, thumb
from .practice import ALBUM, PAPERS
from .reading import feed, finish, recorded

PAGE, BILL, SCHEME, PLAN = 'Strana_alba.jpg', 'Faktura.jpg', 'Schema_zapojeni.png', 'Plan_bytu.png'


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


def traced(s):
    """Příkaz Výkres nad vybraným skenem a počkat, až se čáry dokreslí."""
    yield s.menu('vector')
    d = s.dlg
    yield s.until(lambda: d.job is None and d.canvas.d.shapes and not d._grow.isActive(), 40, 2.5, 'převod na čáry se nedokončil')


def draw(s):
    """19. Ze skenu výkres."""
    w = s.win
    yield s.chapter('Papír, ne soubor')
    yield s.say('Schéma existuje jen na papíře a je potřeba v něm něco změnit. Celé se kvůli tomu překreslovat nemusí.', 'scan', '→', 'draw')
    yield s.click(lambda: s.row(w.tree, PAPERS))
    yield s.click('file:' + SCHEME)
    yield s.rest()
    yield s.say('Nabídka Nástroje, Výkres. Program ze skenu udělá čáry, kružnice a popisky, se kterými jde hýbat.', 'draw')
    yield traced(s)
    d = s.dlg
    c = d.canvas
    yield s.rest()
    yield s.say('Pod výkresem prosvítá předloha. Posuvník ji schová, takže je hned vidět, jestli něco nechybí.', 'curtain', 'eye')
    yield s.slide(d.fade, 0, 1.1)
    yield 1.0
    yield s.slide(d.fade, 35, .7)

    yield s.chapter('Změnit zapojení')
    yield s.say('Součástka se přesune tažením. Přívody zůstanou připojené a rovné.', 'move')
    yield s.drag(on(c, 300, 158), on(c, 300, 88), 1.6)
    s.need(len(c.d.changes) == 1, 'odpor se neposunul')
    yield s.say('Popisek je zatím obrys z předlohy. Po dvojkliku se napíše znovu, teď už jako text.', 'text', 'pen')
    yield s.click(on(c, 540, 735), double=True, wait=.3)
    s.need(c.editor is not None, 'popisek se neotevřel k přepsání')
    yield s.type(c.editor, 'Žárovka 24 V', clear=True, click=False)
    yield s.strike('Return', c.editor)
    s.need(len(c.d.changes) == 2, 'popisek se nepřepsal')
    yield s.say('Najít podobné: jeden odpor se orámuje a program najde všechny ostatní, i otočené.', 'search', 'crop')
    yield s.click(d.buttons['vzor'])
    yield s.drag(on(c, 545, 140), on(c, 695, 220), 1.1)
    yield s.until(lambda: d.find.job is None and d.find.hits, 15, .6, 'hledání podobných se nedokončilo')
    yield 1.0
    s.need(len(d.find.good()) == 2, f'podobné odpory jsou 2, našlo se {len(d.find.good())}')
    yield s.rest()
    yield s.say('Ctrl+S uloží výkres jako SVG vedle skenu. Seznam změn jde s ním a předloha také.', 'disk', 'history')
    yield s.strike('Ctrl+S', c)
    s.need(d.path and not c.d.dirty, 'výkres se neuložil')
    yield s.shut()

    yield s.chapter('Skutečné rozměry')
    yield s.say('Plán bytu má na papíře jen čáry. Stačí jedna známá délka a program dopočítá všechny ostatní.', 'level', 'resize')
    yield s.click('file:' + PLAN)
    yield traced(s)
    d = s.dlg
    c = d.canvas
    yield s.click(d.buttons['meritko'])
    yield s.click(on(c, 120, 90), wait=.25)
    yield s.click(on(c, 1080, 90))
    ask = s.dlg
    yield s.type(ask.findChild(QLineEdit), '9,6 m')
    yield s.click(s.button('OK', ask))
    s.need(c.d.per_px and d.scale_info.text() != 'bez měřítka', 'měřítko se nenastavilo')
    yield s.say('Celá stěna má 9,6 metru. Kóta potom u každé čáry sama ukáže skutečnou délku.', 'resize', 'tag')
    yield s.click(d.buttons['kota'])
    yield s.click(on(c, 800, 350), wait=.3)
    yield s.click(on(c, 800, 410), wait=.3)
    yield s.rest()

    yield s.chapter('Řemeslníkovi do jeho programu')
    yield s.say('Export uloží DXF, který otevře každý program pro technické kreslení, a PDF k tisku.', 'file', 'pdf')
    made = []
    for kind in ('DXF', 'PDF'):
        yield s.drop(d.btn_export, kind)
        yield s.save_as()
        made.append(s.host.path(os.path.splitext(PLAN)[0] + '.' + kind.lower()))
        s.need(os.path.isfile(made[-1]), f'chybí {made[-1]}')
    yield s.strike('Ctrl+S', c)
    yield s.shut()
    yield s.rest()
    box = props.Folder(f'Průzkumník Windows: {PAPERS}', [(os.path.basename(p), i, size_text(p)) for p, i in zip(made, ('draw', 'pdf'))], (130, 124))
    mail = props.Mail('Truhlářství Horní Lhota', 'Plán bytu', 'Dobrý den,\nposílám plán bytu, délky jsou ve výkresu skutečné.\n\nHana Nová')
    yield s.say('Místo fotky papíru dostane truhlář výkres, ve kterém si každou délku změří sám.', 'mail', 'draw', 'ok')
    yield s.prop(box, (.36, .46), 'left', wait=.4)
    yield s.prop(mail, (.44, .84), 'right')
    for name, icon, note in list(box.items):
        yield s.carry(lambda n=name: box.rect_of(n), mail.zone(), icon, lambda n=name, i=icon, t=note: mail.attach(n, i, t))
    yield s.click(mail.button(), do=mail.send)
    yield s.rest()


def ask(s, word, eid):
    """Otevře Najít funkci a napíše slovo; hledaná funkce nebo volba musí být nahoře."""
    yield s.press('palette')
    d = s.dlg
    yield s.type(d.edit, word, click=False)
    s.need(d.current() and d.current()[1] == eid, f'na slovo {word} je první {d.current()}, ne {eid}')
    yield s.point(lambda: s.row(d.list, 0))


def find(s):
    """20. Najít každou funkci."""
    w = s.win
    yield s.chapter('Stačí obyčejné slovo')
    s.need(sum(a.id != '-' for a in ACTIONS) > 140, 'příkazů je méně než 140')
    yield s.say('Program má přes 140 příkazů. Pamatovat si, ve které jsou nabídce, není potřeba.', 'list', '→', 'search')
    yield opened(s, 'Smrky.jpg')
    yield s.rest()
    yield s.say('Ctrl+Shift+F otevře Najít funkci. Hledá se vlastními slovy, klidně bez háčků.', 'search', 'keyboard')
    yield ask(s, 'cernobila', 'grayscale')
    yield s.rest()
    yield s.say('V programu se to jmenuje Stupně šedi. Vedle názvu je nabídka, kde funkce bydlí, a její klávesa.', 'tag', 'keyboard')
    yield s.rest()
    yield s.say('Enter funkci rovnou spustí. Hledat ji podruhé v nabídkách není potřeba.', 'play', 'photo')
    yield s.strike('Return', s.dlg.edit)
    yield shown(s, 'Smrky.jpg')
    s.need(w.viewer.hpos == 1, 'fotka se nezměnila')
    yield s.rest()
    yield s.say('Najdou se i nástroje uvnitř samostatných oken, třeba kóta v okně Výkres.', 'search', 'draw')
    yield s.press('palette')
    d = s.dlg
    yield s.type(d.edit, 'kota', click=False)
    s.need(any(d.list.item(i).data(Qt.ItemDataRole.UserRole)[0] == 'okno' for i in range(d.list.count())), 'nástroj z okna Výkres se nenašel')
    yield s.point(lambda: s.row(d.list, 0))
    yield s.rest()
    yield s.strike('Esc', d.edit)

    yield s.chapter('Mít ji po ruce')
    yield s.say('Co se používá často, dostane zaškrtnutím vlastní ikonu nahoře na panelu.', 'pin', 'star')
    yield ask(s, 'cernobila', 'grayscale')
    d = s.dlg
    yield s.check(d.pin)
    yield s.strike('Esc', d.edit)
    s.need(s.button_of(w.qa['grayscale']) is not None, 'ikona na panelu není')
    yield s.point('grayscale')
    yield s.rest()
    yield s.say('Ctrl+S teď uloží černobílou fotku jako novou verzi, barevná zůstane vedle ní.', 'disk', 'photos')
    yield s.press('save')
    yield s.until(lambda: w.viewer.hpos == 0 or not w.viewer.history_labels(), 15, .5, 'fotka se neuložila')

    yield s.chapter('Volby v Nastavení')
    yield s.say('Stejně se najde i volba v Nastavení. Slovo prodleva vede k rychlosti prezentace.', 'gear', 'clock')
    yield ask(s, 'prodleva', 'view.slideshow_s')
    yield s.strike('Return', s.dlg.edit)
    d = s.dlg
    yield s.say('Nastavení se otevře na správné kartě a volba je podbarvená žlutě.', 'gear', 'eye')
    yield s.spin(d.widgets['view.slideshow_s'], 5)
    yield s.click(s.button('OK', d))
    s.need(w.s.get('view.slideshow_s') == 5, 'prodleva se neuložila')

    yield s.chapter('Klávesy a pomoc')
    yield s.say('F1 vypíše všechny klávesy. Filtr nahoře nechá jen ty, které jsou zrovna potřeba.', 'keyboard', 'filter')
    yield s.press('keys_help')
    d = s.dlg
    yield s.type(d.filter, 'otočit')
    yield s.rest()
    yield s.shut()
    yield s.say('A když se něco pokazí, Shift+F1 ukáže, co se se soubory dělo a jak to vrátit.', 'help', 'history')
    yield s.press('problem')
    d = s.dlg
    yield s.tab(d.tabs, 'Kam zmizel')
    yield 1.2
    yield s.tab(d.tabs, 'Vrátit')
    yield s.rest()
    yield s.say('Změny souborů odtud jdou vrátit i po pár dnech, ne jen hned po chybě.', 'undo', 'file')
    yield s.rest()
    yield s.shut()
    keys = [(s.host.keys(k), text) for k, text in (('palette', 'najít jakoukoli funkci'), ('keys_help', 'všechny klávesy'),
                                                   ('problem', 'něco zmizelo nebo se pokazilo'), ('undo', 'vrátit poslední krok'))]
    yield s.say('Na papírek k monitoru stačí čtyři zkratky, zbytek se vždycky najde.', 'note', 'ok')
    rows = ''.join(f'<tr><td width="150"><b>{k}</b></td><td>{t}</td></tr>' for k, t in keys)
    yield s.prop(props.Doc('Tahák k monitoru', f'<h2>PicsViewer</h2><table cellpadding="6">{rows}</table>'), (.42, .5))
    yield s.rest()
