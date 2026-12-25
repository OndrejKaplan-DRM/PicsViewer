"""Tipy ukázek podle témat. Každý tip je krátký scénář nad cvičnými obrázky; po něm jeviště vše vrátí (tourstage.reset).

Nový tip = funkce `def jmeno(s)` s `yield` a řádek v TOPICS. Funkce programu se volají doopravdy, jen nad cvičnou složkou.
"""
from ..core import fileops, notes, ops, vfs
from .tourtips_vykres import TIPY as VYKRESY


def _entry(s, name):
    return vfs.entry_for(s.practice.path(name))


# ---------- první kroky ----------
def otevrit(s):
    yield s.point('file:Hory_01.jpg')
    yield s.say('Dvojklik nebo Enter otevře fotku přes celé okno, Esc vrátí seznam na stejné místo.', 'Enter')
    yield s.click()
    yield s.open('Hory_01.jpg') + 1.2


def listovat(s):
    yield s.open('Hory_01.jpg')
    yield s.say('Šipky doprava a doleva ukazují další fotky. Sousední se načítají dopředu, takže se na ně nečeká.', '→')
    for _ in range(2):
        yield s.point('next')
        yield s.click()
        yield s.do('next') + .5


def mezernik(s):
    from .quicklook import QuickLook
    yield s.select('More_01.jpg') + s.point('file:More_01.jpg')
    ql = QuickLook(s.win)
    try:
        yield s.say('Mezerník ukáže velký náhled a seznam přitom zůstane na místě. Druhý mezerník náhled zavře.', 'Mezerník')
        ql.run()
        s.raise_()
        yield 2.6
    finally:
        ql.close()


def zobrazeni(s):
    yield s.point('view_details')
    yield s.say('Podrobnosti ukážou rozměry, velikost a datum v tabulce. Klepnutí na záhlaví sloupce podle něj seřadí.')
    yield s.click()
    yield s.do('view_details') + 1.8
    yield s.point('view_thumbs') + s.click()
    yield s.do('view_thumbs')


def filtr(s):
    yield s.point(s.win.filter_edit)
    yield s.say('Do pole Filtr stačí napsat kus jména a v seznamu zůstanou jen odpovídající soubory.', 'Ctrl+F')
    for part in ('h', 'ho', 'hor', 'hory'):
        s.win.filter_edit.setText(part)
        yield .22
    yield 1.6


def oblibene(s):
    yield s.point('fav_menu')
    yield s.say('Hvězda drží oblíbené složky. První devět z nich otevře Ctrl a číslice, aktuální složku přidá Ctrl+Shift+D.',
                'Ctrl+D')
    yield 1.0


def razeni(s):
    yield s.point('sort_date')
    yield s.say('Řadit jde podle jména, data, velikosti, data pořízení i hvězdiček. Jména s čísly se řadí přirozeně: 2 je před 10.')
    yield s.do('sort_date') + 1.4
    yield s.do('sort_name') + .4


# ---------- prohlížení zblízka ----------
def sto_procent(s):
    yield s.open('Hory_02.jpg')
    yield s.point('zoom_100')
    yield s.say('Skutečná velikost ukáže fotku bod na bod, tady se pozná ostrost. Mezerník přepíná tam a zpět.', 'Mezerník')
    yield s.click()
    yield s.do('zoom_100') + 1.2
    yield s.point('zoom_fit') + s.click()
    yield s.do('zoom_fit')


def lupa(s):
    yield s.open('Hory_01.jpg')
    v = s.win.viewer.view
    yield s.say('Podržením klávesy Z se u kurzoru objeví lupa. Fotka se přitom nezvětší ani neposune.', 'Z')

    def move(x, y):
        r = v.image_rect()
        v._loupe, v._mouse = True, r.topLeft() + type(r.topLeft())(r.width() * x, r.height() * y)
        v.update()
    yield s.drag((.74, .6), (.29, .67), move) + 1.2


def zamek(s):
    yield s.open('Hory_01.jpg')
    v = s.win.viewer.view
    yield s.say('Shift+K zamkne zvětšení: další fotka se ukáže stejně velká a ve stejném místě. Hodí se na výběr z podobných snímků.',
                'Shift+K')
    s.win.qa['keep_zoom'].setChecked(True)
    s.win.do('keep_zoom')
    v.set_zoom(2.2)
    v.pan(500, -300)
    yield 1.4
    yield s.do('next') + 1.6


def porovnat(s):
    from .compare import CompareDialog
    yield s.select('Hory_01.jpg', 'Hory_02.jpg') + s.point('compare')
    yield s.say('Dvě až čtyři označené fotky jde porovnat vedle sebe. Lupa i posun jdou v obou naráz, klávesa D ukáže rozdíl.')
    yield s.embed(CompareDialog(s.win, [_entry(s, 'Hory_01.jpg'), _entry(s, 'Hory_02.jpg')]), .86, .7)
    for z in (1.0, 1.6):
        s.box.dialog.panes[0].view.set_zoom(z)
        yield .8
    yield 1.0


def informace(s):
    yield s.select('More_01.jpg') + s.point(s.win.d_info)
    yield s.say('Panel Informace ukazuje rozměry, datum, fotoaparát i místo pořízení. V prohlížeči ho otevře Ctrl+I.', 'Ctrl+I')
    yield 1.2


def cela_obrazovka(s):
    yield s.point('fullscreen')
    yield s.say('F11 dá fotku na celou obrazovku, F12 spustí prezentaci. Oboje ukončí Esc.', 'F11')
    yield s.point('slideshow') + 1.0


# ---------- otočení, ořez, světlo ----------
def otocit(s):
    yield s.open('Na_boku.jpg')
    yield s.point('rotate_left')
    yield s.say('Fotka na boku se jedním klepnutím narovná. U JPEG se uloží bez ztráty kvality, obraz se znovu nekomprimuje.', 'L')
    yield s.click()
    yield s.do('rotate_left') + 1.4


def oriznout(s):
    from PySide6.QtCore import QRect
    yield s.open('More_01.jpg')
    v = s.win.viewer.view
    yield s.say('Tažením pravým tlačítkem se vybere část obrázku, C ji ořízne. Rozměry výběru jsou vidět hned.', 'C')

    def pull(x, y):
        w, h = v.img.width(), v.img.height()
        v.sel = QRect(int(.42 * w), int(.3 * h), max(2, int((x - .42) * w)), max(2, int((y - .3) * h)))
        v.selection_changed.emit(v.sel)
        v.update()
    yield s.drag((.42, .3), (.9, .8), pull) + .8
    yield s.point('crop') + s.click()
    yield s.do('crop') + 1.4


def urovne(s):
    yield s.open('Tmava.jpg')
    yield s.point('auto_adjust')
    yield s.say('Tmavou nebo vybledlou fotku vyrovná Shift+U. Jemněji to jde v okně Jas, kontrast, gama a sytost.', 'Shift+U')
    yield s.do('auto_adjust') + 1.8


def pred_po(s):
    yield s.open('Tmava.jpg')
    s.win.do('auto_adjust')
    yield s.point('before_after')
    yield s.say('Před / po ukáže úpravu vedle originálu. Dělicí čáru jde táhnout myší, další stisk dá snímky vedle sebe.', 'O')
    yield s.click()
    yield s.do('before_after') + 1.8
    yield s.do('before_after') + 1.4


def narovnat(s):
    yield s.open('Nakrivo.jpg')
    yield s.point('rotate_any')
    yield s.say('Šikmý obzor srovná Otočit o libovolný úhel. Stačí zadat stupně, třeba −6.')
    s.win.viewer.apply(lambda im: ops.rotate_any(im, -6, (58, 58, 58)), 'Otočeno o −6°')
    yield 2.0


def velikost(s):
    from .dlg_image import ResizeDialog
    yield s.open('Hory_01.jpg')
    yield s.point('resize')
    yield s.say('Pro mail nebo web se fotka zmenší v bodech, procentech nebo na cílový rozměr. Poměr stran se drží sám.', 'Ctrl+R')
    yield s.embed(ResizeDialog(s.win, s.win.viewer.cur), .46, .56) + 1.8


def kroky(s):
    yield s.open('Hory_02.jpg')
    yield s.say('Úpravy jde vracet po krocích, a to i po uložení. Nic se nepřepíše, dokud se neuloží.', 'Ctrl+Z')
    for aid in ('flip_h', 'sepia'):
        yield s.do(aid) + .3
    for _ in range(2):
        yield s.point('undo') + s.click()
        yield s.do('undo')


# ---------- nic se neztratí ----------
def verze(s):
    yield s.open('Tmava.jpg')
    s.win.do('auto_adjust')
    yield s.point('save')
    yield s.say('Uložit nikdy tiše nepřepíše originál. Vedle něj vznikne nová verze s číslem _v02.0 a další úprava dostane .1.', 'Ctrl+S')
    yield s.click()
    yield s.do('save') + .6
    s.win.back_to_list()
    s.win.refresh(quiet=True)
    s.raise_()
    yield s.point('file:Tmava_v02.0.jpg') + 1.6


def vratit_soubor(s):
    with s.win.rec('Přejmenování') as rec:
        fileops.rename(_entry(s, 'More_01.jpg'), 'Omyl.jpg', rec)
    s.win.refresh(quiet=True)
    yield s.point('file:Omyl.jpg')
    yield s.say('Omylem přejmenovaný, přesunutý nebo smazaný soubor vrátí Ctrl+Z stejně jako úpravu obrázku.', 'Ctrl+Z')
    yield s.point('undo') + s.click()
    yield s.do('undo') + .4
    yield s.point('file:More_01.jpg') + 1.2


def historie(s):
    with s.win.rec('Nová složka: Vyber') as rec:
        fileops.new_folder(s.practice.folder, 'Vyber', rec)
    s.win.refresh(quiet=True)
    s.win.d_hist.show()
    s.win.d_hist.raise_()
    yield s.say('Panel Historie ukazuje, co se se soubory dělo, a vrátí se na libovolný krok. Pamatuje si to i po restartu.', 'Ctrl+H')
    yield s.point(s.win.d_hist) + 2.0


def smazani(s):
    yield s.select('Hory_02 - kopie.jpg') + s.point('delete')
    yield s.say('Smazané soubory jdou do Koše. Kde Koš není, třeba na USB disku, odloží se do složky BackUp, takže jde vrátit i to.',
                'Del')
    with s.win.rec('Smazání') as rec:
        fileops.delete([_entry(s, 'Hory_02 - kopie.jpg')], 'zaloha', rec)
    s.win.refresh(quiet=True)
    yield 1.4
    yield s.point('undo') + s.click()
    yield s.do('undo') + 1.0


def denik(s):
    from .problem import ProblemDialog
    yield s.point('problem')
    yield s.say('Kam zmizela fotka? Mám problém ukáže, co se dělo, kde soubor je a jak změnu vrátit.', 'Shift+F1')
    yield s.click()
    yield s.embed(ProblemDialog(s.win), .8, .66) + 2.2


# ---------- úklid ve složce ----------
def prejmenovat(s):
    yield s.select('Zapad_slunce.jpg') + s.point('rename')
    yield s.say('F2 přejmenuje soubor, přípona zůstane. S fotkou jdou i její hvězdičky, štítky a poznámka.', 'F2')
    with s.win.rec('Přejmenování') as rec:
        fileops.rename(_entry(s, 'Zapad_slunce.jpg'), 'Západ slunce u moře.jpg', rec)
    s.win.refresh(quiet=True)
    yield s.point('file:Západ slunce u moře.jpg') + 1.2


def presun(s):
    yield s.select('Hory_01.jpg', 'Hory_02.jpg', 'More_01.jpg') + s.point('copy_to')
    yield s.say('Označené soubory (Ctrl a klepnutí) zkopíruje F5 a přesune F6. Když v cíli stejné jméno už je, program se zeptá.', 'F5')
    yield s.point('move_to') + 1.0


def trideni(s):
    from .dlg_tools import SortTargetsDialog
    yield s.point('quick_sort')
    yield s.say('Rychlé třídění: v prohlížeči pošle číslice 1 až 9 fotku do připravené složky a hned ukáže další. Nula ji přeskočí.', 'T')
    yield s.embed(SortTargetsDialog(s.win, s.win.s), .6, .6) + 2.0


def duplicity(s):
    from .dlg_scan import DupesDialog
    yield s.point('dupes')
    yield s.say('Najít duplicity projde složku a ukáže stejné i jen podobné fotky vedle sebe. Smaže jen to, co se označí.')
    yield s.embed(DupesDialog(s.win, s.practice.folder), .84, .68) + 2.4


def hromadne(s):
    from .dlg_save import BatchDialog
    yield s.select('Hory_01.jpg', 'Hory_02.jpg', 'More_01.jpg') + s.point('batch')
    yield s.say('Dávka přejmenuje nebo převede desítky souborů najednou. Dva soubory se nikdy neuloží přes sebe.', 'Ctrl+B')
    yield s.embed(BatchDialog(s.win, s.win.browser.selected_entries(), s.win.s), .66, .92)
    s.box.dialog.r_ren.setChecked(True)
    yield 2.4


def archiv(s):
    import zipfile
    with zipfile.ZipFile(s.practice.path('Dovolena.zip'), 'w') as z:
        for n in ('Hory_01.jpg', 'More_01.jpg'):
            z.write(s.practice.path(n), n)
    s.win.refresh(quiet=True)
    yield s.point('file:Dovolena.zip')
    yield s.say('Archiv ZIP, 7z nebo RAR se otevře jako obyčejná složka. Fotky v něm jde prohlížet i bez rozbalení.')
    yield s.click()
    s.win.browser.select_vpath(s.practice.path('Dovolena.zip'))
    s.win.activate(s.win.browser.current_entry())
    yield 2.2
    s.win.go_up()
    yield .4


# ---------- hvězdičky, štítky, poznámky ----------
def hvezdicky(s):
    yield s.select('Zapad_slunce.jpg') + s.point('file:Zapad_slunce.jpg')
    yield s.say('Alt a číslice 1 až 5 dá fotce hvězdičky, Alt+0 je zruší. Uloží se do fotky a uvidí je i Průzkumník Windows.', 'Alt+4')
    yield s.do('rate_4') + 1.6


def vyber_hvezd(s):
    for n, k in (('Hory_01.jpg', 5), ('More_01.jpg', 4), ('Hory_02.jpg', 2)):
        s.select(n)
        s.win.do(f'rate_{k}')
    yield s.point(s.win.tag_filter)
    yield s.say('Ohodnocené fotky vyfiltruje tahle nabídka: třeba jen čtyři hvězdičky a víc.')
    s.win.tag_filter.setCurrentIndex(max(0, s.win.tag_filter.findData('r4')))
    yield 2.0


def barvy(s):
    yield s.select('More_01.jpg') + s.point('file:More_01.jpg')
    yield s.say('Barevné značky Alt+6 až Alt+9 se hodí na postup práce, třeba zelená pro hotové.', 'Alt+8')
    yield s.do('label_green') + 1.6


def stitky(s):
    from .act_tags import TagsDialog
    yield s.select('Hory_01.jpg') + s.point('tags_edit')
    yield s.say('Štítky popíšou, co na fotce je. Potom je najde pole Filtr zápisem #hory.', 'Ctrl+T')
    yield s.embed(TagsDialog(s.win, ['hory', 'chalupa'], [], ['děti', 'moře', 'Vánoce']), .46, .48) + 2.0


def poznamka(s):
    from .act_notes import NoteDialog
    yield s.select('Hory_01.jpg') + s.point('note')
    yield s.say('Poznámka k fotce pojme delší text: kdo na ní je, kde a kdy vznikla.', 'Ctrl+N')
    yield s.embed(NoteDialog(s.win, ['Hory_01.jpg'], None), .5, .5)
    text = 'Chalupa pod Smrkem, léto 1987. Děda opravoval střechu.'
    for i in range(4, len(text) + 4, 4):
        s.box.dialog.edit.setPlainText(text[:i])
        yield .09
    yield 1.0


def poznamka_drzi(s):
    notes.save([s.practice.path('Hory_01.jpg')], 'Chalupa pod Smrkem, léto 1987.', None, None)
    with s.win.rec('Přejmenování') as rec:
        fileops.rename(_entry(s, 'Hory_01.jpg'), 'Chalupa.jpg', rec)
    s.win.refresh(quiet=True)
    yield s.select('Chalupa.jpg') + s.point('file:Chalupa.jpg')
    yield s.say('Poznámka fotku pozná i po přejmenování nebo přeuložení, protože si pamatuje její obsah.')
    yield 1.0


# ---------- staré fotky ----------
def sken(s):
    yield s.open('Sken_alba.jpg')
    yield s.say('Staré fotky stačí položit na sklo skeneru po několika. Mezi nimi stačí centimetr místa a nemusí ležet rovně.')
    yield 1.4


def najit_fotky(s):
    from .dlg_oldphoto import OldPhotoDialog
    yield s.select('Sken_alba.jpg') + s.point('old_photos')
    yield s.say('Program najde na skenu každou fotku, narovná ji a ořízne. Červené rámečky ukazují, co našel.', 'Ctrl+Shift+G')
    yield s.embed(OldPhotoDialog(s.win, [_entry(s, 'Sken_alba.jpg')]), .92, .78) + 2.6


def ozivit(s):
    from .dlg_oldphoto import OldPhotoDialog
    yield s.embed(OldPhotoDialog(s.win, [_entry(s, 'Sken_alba.jpg')]), .92, .78)
    d = s.box.dialog
    yield s.say('U každé fotky je vidět stav před úpravou a po ní. Síla úpravy jde ubrat, aby barvy zůstaly věrné.')
    for r in (1, 2):
        d.list.setCurrentRow(r)
        yield s.point(d.after) + 1.0


def ulozit_fotky(s):
    from .dlg_oldphoto import OldPhotoDialog
    yield s.embed(OldPhotoDialog(s.win, [_entry(s, 'Sken_alba.jpg')]), .92, .78)
    yield s.point(s.box.dialog.save_btn)
    yield s.say('Uloží se jen zaškrtnuté fotky, každá do svého souboru. Původní sken zůstane, jak je.')
    yield 1.4


def popsat(s):
    yield s.select('Sken_alba.jpg') + s.point('note')
    yield s.say('Kdo je na fotce, je dobré zapsat hned, dokud to někdo ví. K fotce patří poznámka Ctrl+N a štítky Ctrl+T.', 'Ctrl+N')
    yield 1.0


# ---------- převod, tisk, arch ----------
def ulozit_jako(s):
    from PIL import Image
    from .dlg_save import SaveAsDialog
    yield s.select('Hory_01.jpg') + s.point('save_as')
    yield s.say('Uložit jako převede fotku do jiného formátu. Ještě před uložením ukáže, kolik bude mít megabajtů.', 'F9')
    with Image.open(s.practice.path('Hory_01.jpg')) as im:
        im.load()
        yield s.embed(SaveAsDialog(s.win, im.copy(), _entry(s, 'Hory_01.jpg'), s.practice.folder, s.win.s), .66, .76) + 2.2


def davka(s):
    from .dlg_save import BatchDialog
    yield s.select('Hory_01.jpg', 'Hory_02.jpg', 'More_01.jpg', 'Zapad_slunce.jpg') + s.point('batch')
    yield s.say('Celou složku zmenší nebo převede Dávka. Výsledky jdou do vlastní složky a originály zůstanou.', 'Ctrl+B')
    yield s.embed(BatchDialog(s.win, s.win.browser.selected_entries(), s.win.s), .66, .92) + 2.0


def arch(s):
    from .contactsheet import ContactSheetDialog
    ents = [e for e in s.win.browser.model.entries if e.kind == 'file' and e.name.endswith('.jpg')]
    yield s.point('contact_sheet')
    yield s.say('Kontaktní arch složí náhledy fotek na stránku k vytištění nebo do PDF, i s názvy a hvězdičkami.', 'Ctrl+Shift+K')
    yield s.embed(ContactSheetDialog(s.win, s.win.s, ents, 'Dovolená', None, None, s.practice.folder), .86, .76) + 2.2


def tisk(s):
    yield s.open('Hory_01.jpg')
    yield s.point('print')
    yield s.say('Tisk má náhled a umí fotku přizpůsobit stránce, nebo ji vytisknout ve skutečné velikosti podle DPI.', 'Ctrl+P')
    yield 1.0


def schranka(s):
    yield s.point('paste')
    yield s.say('Obrázek ze schránky, třeba snímek obrazovky, uloží Ctrl+V rovnou do otevřené složky jako nový soubor.', 'Ctrl+V')
    yield 1.0


def editor(s):
    yield s.point('edit_ext')
    yield s.say('F4 pošle fotku do jiného programu, výchozí je Malování. V Nastavení jde zvolit vlastní editor.', 'F4')
    yield 1.0


def rada_boy(s):
    yield s.open('Faktura.png')
    yield s.point('open_in')
    yield s.say('PDF-boy, OCR-boy a Paint-Boy se nabídnou samy, když leží ve společné složce vedle PicsVieweru.', 'Ctrl+J')
    yield 1.0


# ---------- text z obrázku ----------
def _radky():
    from .demo import RADKY, radek
    return [radek(i) for i in range(len(RADKY))]


def precist(s):
    yield s.open('Faktura.png')
    yield s.point('ocr')
    yield s.say('Text z fotky nebo skenu přečte OCR-boy. Je potřeba mít ho ve společné složce Boy vedle PicsVieweru.', 'Ctrl+Shift+T')
    for r in _radky():
        yield s.lines([r], '#1f6fd0')


def barvy_textu(s):
    yield s.open('Faktura.png')
    rows = _radky()
    s.lines(rows[:3] + rows[5:6], '#1e961e')
    yield s.say('Zelené řádky jsou jisté, žluté stojí za kontrolu a červená slova se motorům nečetla stejně.')
    s.lines(rows[3:4] + rows[6:], '#d0a000')
    yield .8
    yield s.lines(rows[4:5], '#c81e1e') + 1.2


def schvalit(s):
    from .demo import radek
    yield s.open('Faktura.png')
    x, y, w, h = radek(4, jen_cena=True)
    s.lines([(x, y, w, h)], '#c81e1e')
    yield s.say('Sporná slova se schvalují po jednom, podobně jako Najít a nahradit ve Wordu: přijmout, opravit, nebo nechat označené.')
    yield s._go(s.rect(f'img:{x + w / 2},{y + h}').center()) + 1.2


def pecliveji(s):
    from .dlg_settings import SettingsDialog
    d = SettingsDialog(s.win, s.win.s, s.win.keymap)
    yield s.embed(d, .92, .74)
    d.focus('ocr.profile')
    yield s.say('Pečlivé čtení trvá déle, ale méně chybuje v číslech a diakritice. Na obyčejný text stačí rychlé.')
    yield s.point(d.widgets['ocr.profile']) + 1.2


def kam_text(s):
    yield s.point('ocr')
    yield s.say('Přečtený text se uloží vedle obrázku do složky _PicsViewer\\_output. Sporná místa v něm zůstanou označená.')
    yield 1.0


# ---------- když si nevím rady ----------
def najit_funkci(s):
    from .palette import Palette
    yield s.point('palette')
    yield s.say('Každou funkci i volbu nastavení najde jedno okno. Hledat jde vlastními slovy a bez háčků.', 'Ctrl+Shift+F')
    yield s.click()
    yield s.embed(Palette(s.win), .6, .6)
    for part in ('o', 'or', 'ori', 'orizn'):
        s.box.dialog.edit.setText(part)
        yield .3
    yield 1.6


def pripnout(s):
    from . import toolbars
    yield s.point('palette')
    yield s.say('Co se používá často, jde z okna Najít funkci připnout na panel nástrojů. Pravým tlačítkem se zase odepne.')
    toolbars.set_pin(s.win, 'contact_sheet', True)
    yield .4
    yield s.point('contact_sheet') + 1.4


def klavesy(s):
    from .dialogs import KeysHelp
    yield s.point('keys_help')
    yield s.say('F1 vypíše všechny klávesy a jde v nich hledat. Zkratky jdou v Nastavení změnit.', 'F1')
    yield s.embed(KeysHelp(s.win, s.win.keymap), .7, .72) + 1.8


def nastaveni(s):
    from .dlg_settings import SettingsDialog
    yield s.point('settings')
    yield s.say('Nastavení je rozdělené do skupin a má vlastní hledání. Vzhled jde přepnout na klasický, XP nebo podle Windows.')
    yield s.embed(SettingsDialog(s.win, s.win.s, s.win.keymap), .7, .74) + 2.0


def nabidka(s):
    yield s.point('file:Hory_01.jpg')
    yield s.say('Pravé tlačítko na souboru i na obrázku nabídne to, co se s ním dělá nejčastěji.')
    yield s.click() + .8


def puvod(s):
    yield s.select('More_01.jpg') + s.point('ai_check')
    yield s.say('Původ obrázku hledá v souboru značky, které zapisují generátory a editory s umělou inteligencí.', 'Ctrl+Shift+I')
    yield 1.0


TOPICS = [
    ('zaklady', 'První kroky', 'Otevírání, listování, náhled, filtr a řazení', 'view', [
        ('Otevřít fotku', otevrit), ('Listovat', listovat), ('Rychlý náhled', mezernik), ('Miniatury a podrobnosti', zobrazeni),
        ('Najít soubor podle jména', filtr), ('Oblíbené složky', oblibene), ('Řazení', razeni)]),
    ('zblizka', 'Prohlížení zblízka', 'Lupa, skutečná velikost, porovnání dvou fotek', 'zoomin', [
        ('Skutečná velikost', sto_procent), ('Lupa u kurzoru', lupa), ('Zamčené zvětšení', zamek),
        ('Porovnat vedle sebe', porovnat), ('Informace o fotce', informace), ('Celá obrazovka', cela_obrazovka)]),
    ('upravy', 'Otočení, ořez a světlo', 'Nejčastější úpravy a návrat po krocích', 'crop', [
        ('Otočit', otocit), ('Oříznout', oriznout), ('Vyrovnat světlo', urovne), ('Před a po', pred_po),
        ('Narovnat obzor', narovnat), ('Změnit velikost', velikost), ('Zpět po krocích', kroky)]),
    ('bezpeci', 'Nic se neztratí', 'Verze, Zpět i pro soubory, historie, deník', 'history', [
        ('Uložit jako verzi', verze), ('Vrátit změnu souboru', vratit_soubor), ('Panel Historie', historie),
        ('Bezpečné mazání', smazani), ('Kam zmizel soubor', denik), ('Před a po', pred_po)]),
    ('uklid', 'Úklid ve složce', 'Přejmenování, přesuny, třídění, duplicity', 'sort', [
        ('Přejmenovat', prejmenovat), ('Kopírovat a přesunout', presun), ('Rychlé třídění', trideni),
        ('Najít duplicity', duplicity), ('Hromadné přejmenování', hromadne), ('Archiv jako složka', archiv)]),
    ('hodnoceni', 'Hvězdičky, štítky a poznámky', 'Jak si fotky označit a zase najít', 'star', [
        ('Hvězdičky', hvezdicky), ('Jen ty nejlepší', vyber_hvezd), ('Barevné značky', barvy), ('Štítky', stitky),
        ('Poznámka k fotce', poznamka), ('Poznámka se neztratí', poznamka_drzi)]),
    ('stare', 'Staré fotky ze skeneru', 'Několik fotek na jednom skenu, narovnání, oživení barev', 'oldphoto', [
        ('Jak skenovat', sken), ('Najít fotky na skenu', najit_fotky), ('Oživit barvy', ozivit),
        ('Uložit zvlášť', ulozit_fotky), ('Popsat, kdo na nich je', popsat)]),
    ('prevod', 'Převod, tisk a arch', 'Jiný formát, menší fotky, tisk, PDF', 'convert', [
        ('Uložit jako', ulozit_jako), ('Celá složka najednou', davka), ('Kontaktní arch', arch), ('Tisk', tisk),
        ('Obrázek ze schránky', schranka), ('Jiný editor', editor), ('Předat programu řady Boy', rada_boy)]),
    ('text', 'Text z obrázku', 'Přečtení skenu, kontrola a schválení textu', 'ocr', [
        ('Přečíst text', precist), ('Co znamenají barvy', barvy_textu), ('Schválit sporná slova', schvalit),
        ('Pečlivě, nebo rychle', pecliveji), ('Kde je výsledek', kam_text)]),
    ('vykres', 'Výkresy a schémata', 'Ze skenu čáry, které jde posouvat, kótovat a předat do CADu', 'vektor', VYKRESY),
    ('pomoc', 'Když není jasné, kde co je', 'Hledání funkcí, klávesy, nastavení, pomoc', 'help', [
        ('Najít funkci', najit_funkci), ('Připnout na panel', pripnout), ('Klávesové zkratky', klavesy),
        ('Nastavení', nastaveni), ('Pravé tlačítko', nabidka), ('Mám problém', denik), ('Původ obrázku', puvod)]),
]


def pick(topic, rng):
    """Náhodná sestava tipů: téma = všechny jeho tipy v náhodném pořadí, 'mix' = 5 až 14 tipů z celého programu."""
    if topic != 'mix':
        tips = list(next(t[4] for t in TOPICS if t[0] == topic))
        rng.shuffle(tips)
        return tips
    seen, pool = set(), []
    for t in TOPICS:
        for title, fn in t[4]:
            if fn not in seen:
                seen.add(fn)
                pool.append((title, fn))
    return rng.sample(pool, rng.randint(5, 14))
