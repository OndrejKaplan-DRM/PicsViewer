"""Díly 6–10: otočení a ořez, záchrana tmavé fotky, zmenšení do mailu, ukládání verzí a návrat po omylu."""
import os

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QLineEdit

from ..tutorial import props
from .common import chosen, names, opened, shown, size_text, thumb
from .practice import PAPERS

RIGHT = Qt.MouseButton.RightButton


def turn(s):
    """6. Otočit, narovnat a oříznout."""
    w = s.win
    yield s.chapter('Fotky na boku')
    yield s.say('Telefon občas uloží fotku na boku. V seznamu stačí takové fotky vybrat, i několik naráz.', 'phone', '→', 'rotate')
    yield chosen(s, 'Smrk_na_boku.jpg', 'Vodopad.jpg')
    yield s.say('Otočení je v nabídce Obrázek. Provede se rovnou v souborech a na kvalitě se přitom neztratí nic.', 'rotate', 'photos')
    before = [_shape(s, n) for n in ('Smrk_na_boku.jpg', 'Vodopad.jpg')]
    yield s.menu('rotate_right', wait=1.0)
    s.need([_shape(s, n) for n in ('Smrk_na_boku.jpg', 'Vodopad.jpg')] == [b[::-1] for b in before], 'fotky se neotočily')
    yield s.say('U otevřené fotky je to jedna klávesa: R doprava, L doleva. Omyl vrátí Ctrl+Z.', 'keyboard', 'rotate')
    yield opened(s, 'Mraky.jpg')
    yield s.press('rotate_right', wait=.7)
    yield s.press('undo', wait=.5)
    yield s.say('Fotka z předního foťáku má nápisy obráceně? Klávesa H ji překlopí jako v zrcadle.', 'person', 'compare')
    yield s.press('flip_h', wait=.8)
    yield s.press('undo', wait=.5)
    yield s.press('back_to_list')

    yield s.chapter('Moře z kopce')
    yield s.say('Tady byl nakřivo foťák a moře stéká doleva. Otočit jde i o pár stupňů.', 'photo', 'level')
    yield opened(s, 'More_nakrivo.jpg')
    yield s.menu('rotate_any')
    yield s.say('Kladné číslo otáčí po směru hodinových ručiček. Na zkoušku tři stupně.', 'rotate', 'keyboard')
    yield s.spin(s.dlg.findChild(QDoubleSpinBox), 3)
    yield s.ok(wait=.8)
    yield s.say('Je to málo, obzor pořád padá. Ctrl+Z a znovu, tentokrát pět a půl stupně.', 'undo', 'rotate')
    yield s.press('undo', wait=.4)
    yield s.menu('rotate_any')
    yield s.spin(s.dlg.findChild(QDoubleSpinBox), 5.5)
    yield s.ok()
    yield s.say('Obzor je rovný. V rozích zůstaly prázdné klíny a těch se fotka zbaví oříznutím.', 'level', '→', 'crop')
    yield s.rest()

    yield s.chapter('Ořez')
    yield s.say('Tažením pravým tlačítkem se natáhne obdélník. Co je uvnitř, zůstane.', 'right', 'crop')
    yield s.drag('img:.12,.14', 'img:.88,.86', 1.6, button=RIGHT)
    v = w.viewer.view
    s.need(v.sel is not None and v.sel.width() > 600, 'výběr se nenatáhl')
    yield s.say('Rozměry výřezu ukazuje řádek dole. Nesedí? Stačí natáhnout nový.', 'info', 'crop')
    yield s.point(w.status.labels['sel'])
    yield s.rest()
    yield s.say('Ořízne klávesa C nebo tlačítko nahoře.', 'crop', 'keyboard')
    size = v.sel.width()
    yield s.click('crop', wait=.8)
    s.need(w.viewer.cur.width == size, 'fotka se neořízla')

    yield s.chapter('Předtím a teď')
    yield s.say('Klávesa O postaví vedle sebe původní fotku a výsledek. Druhé stisknutí porovnání vypne.', 'compare', 'keyboard')
    yield s.press('before_after')
    yield s.rest()
    yield s.press('before_after')
    yield s.say('Ctrl+Z se vrací po jednotlivých krocích a Ctrl+Y jde zase dopředu. Zkoušet se dá, jak je libo.', 'undo', 'redo')
    yield s.press('undo', wait=.6)
    yield s.press('undo', wait=.6)
    yield s.press('redo', wait=.4)
    yield s.press('redo', wait=.4)
    yield s.say('Ctrl+S uloží opravenou fotku jako novou, vedle té původní. Nic se nepřepíše.', 'disk', 'photos')
    yield s.press('save', wait=.6)
    new = 'More_nakrivo_v02.0.jpg'
    yield shown(s, new)
    yield s.press('back_to_list')
    s.need({new, 'More_nakrivo.jpg'} <= set(names(s)), 'nová verze nevznikla')
    yield s.frame('file:More_nakrivo.jpg', 'původní')
    yield s.frame('file:' + new, 'opravená')
    yield s.rest()
    s.unframe()
    yield s.say('Rovné moře může rovnou k lidem. Do zprávy se fotka přetáhne myší přímo ze seznamu.', 'photo', '→', 'mail')
    chat = props.Chat('Babička', [(False, 'Tak co moře, už máte nějaké fotky?')])
    yield s.prop(chat, (.36, .82), 'right')
    px = thumb(s.host.path(new), 280)
    yield s.carry('file:' + new, chat.field(), thumb(s.host.path(new), 110), lambda: chat.send(px))
    yield s.do(chat.send, 'To je krása! A hezky rovně.', False)
    yield s.rest()


def _shape(s, name):
    """Rozměry fotky tak, jak se ukazuje (včetně údaje o otočení)."""
    from PIL import Image, ImageOps
    with Image.open(s.host.path(name)) as im:
        return ImageOps.exif_transpose(im).size


def rescue(s):
    """7. Zachránit tmavou fotku."""
    w = s.win
    v = w.viewer.view
    yield s.chapter('Potok ve tmě')
    yield s.say('Pod stromy bylo málo světla a na fotce skoro nic není. Ve skutečnosti tam všechno je, jen moc tmavé.', 'photo', 'sun')
    yield opened(s, 'Tmava.jpg')
    yield s.say('Shift+U vyrovná úrovně: nejtmavší místo bude černé, nejsvětlejší bílé a zbytek se roztáhne mezi ně.', 'sliders', 'keyboard')
    yield s.press('auto_adjust', wait=.8)
    yield s.say('Klávesa O dá přes fotku čáru. Vlevo je, co bylo, vpravo, co je teď. Čára se posouvá tažením.', 'compare', 'drag')
    yield s.press('before_after')
    s.need(v.ba_mode == 'split', 'porovnání s čárou se nezapnulo')
    yield s.drag((v, (.5, .3)), (v, (.18, .3)), 1.3, via=[(v, (.82, .3))])
    yield s.rest()
    yield s.press('before_after', wait=.2)
    yield s.press('before_after', wait=.2)
    s.need(v.ba_mode is None, 'porovnání se nevypnulo')

    yield s.chapter('Ručně a jemněji')
    yield s.say('Automatika někdy přidá víc, než je příjemné. Ctrl+Z ji vrátí a Shift+G nabídne totéž s jezdci.', 'undo', 'sliders')
    yield s.press('undo')
    yield s.press('enhance')
    d = s.dlg
    yield s.say('Gama prosvětlí hlavně stíny. Světlých míst se skoro nedotkne, takže se nic nevypálí do běla.', 'sun', 'sliders')
    yield s.slide(d.sliders['g'], 66, 1.8)
    yield s.rest()
    yield s.say('Prosvětlená fotka bývá trochu mdlá. Špetka kontrastu a sytosti jí vrátí barvu.', 'palette', 'sliders')
    yield s.slide(d.sliders['c'], 24, 1.1)
    yield s.slide(d.sliders['s'], 30, 1.1)
    yield s.rest()
    yield s.say('Vynulovat vrátí jezdce na začátek. Dokud se nestiskne OK, s fotkou se nic nestalo.', 'undo', 'sliders')
    yield s.point(s.button('Vynulovat'))
    yield s.rest()
    yield s.ok(wait=.8)
    s.need(w.viewer.history_labels()[-1] == 'Barvy upraveny', 'úprava barev se neprovedla')

    yield s.chapter('Každý krok zvlášť')
    yield s.say('Nakonec doostřit, aby vynikly kameny a listí. Je to v nabídce Obrázek, Pokročilé.', 'photo', 'eye')
    yield s.menu('sharpen', wait=.8)
    yield s.say('Panel Historie, Ctrl+H, drží všechny kroky. Kliknutím jde skočit na kterýkoli z nich, i zpátky dopředu.', 'history', 'undo')
    yield s.press('panel_history', wait=.6)
    steps = w.histpanel.img
    yield s.click(lambda: s.row(steps, 0), wait=1.2)
    s.need(w.viewer.hpos == 0, 'historie se nevrátila na začátek')
    yield s.click(lambda: s.row(steps, 1), wait=.9)
    yield s.click(lambda: s.row(steps, 2), wait=.6)
    s.need(w.viewer.hpos == 2, 'historie nešla dopředu')
    yield s.rest()
    yield s.press('panel_history')
    yield s.say('Kde barvy zachránit nejdou, bývá hezká aspoň černobílá. Ctrl+G ji zkusí a Ctrl+Z vrátí.', 'palette', 'undo')
    yield s.press('grayscale', wait=1.0)
    yield s.press('undo')

    yield s.chapter('Uložit a vytisknout')
    yield s.say('Ctrl+S uloží opravenou fotku vedle té tmavé. Ta zůstane, jak vyšla z foťáku.', 'disk', 'photos')
    yield s.press('save', wait=.6)
    new = 'Tmava_v02.0.jpg'
    yield shown(s, new)
    yield s.press('back_to_list')
    yield s.say('Kdo si není jistý, dá si obě vedle sebe: vybrat a Ctrl+K.', 'compare', 'photos')
    yield chosen(s, 'Tmava.jpg', new)
    yield s.press('compare', wait=1.0)
    yield s.rest()
    yield s.do(s.dlg.accept)
    yield s.say('Papír nesvítí, takže tištěná fotka vypadá tmavší než na obrazovce. Před tiskem se prosvětlení vyplatí dvojnásob.',
                'printer', 'sun')
    yield s.prop(props.Paper('Vytištěné fotky', [thumb(s.host.path(n), 520) for n in ('Tmava.jpg', new)], 'bez úpravy a po úpravě'), (.7, .62))
    yield s.rest()


def shrink(s):
    """8. Zmenšit fotky do mailu."""
    w = s.win
    name, small = 'Smrky.jpg', 'Smrky_soutez.jpg'
    yield s.chapter('Nejvýš 200 kB')
    yield s.say('Fotosoutěž bere snímky jen do 200 kB. Fotka z foťáku je větší a stránka ji odmítne.', 'web', 'cancel', 'photo')
    page = props.Page('fotosoutez-krajina.example', 'Krajina roku: přihláška', [('Autor', 'Hana Nová'), ('Název', 'Ráno v horách')],
                      'nejvýš 200 kB', 'Přihlásit')
    yield s.prop(page, (.46, .84), 'right')
    path = s.host.path(name)
    yield s.carry('file:' + name, page.zone(), thumb(path, 110),
                  lambda: page.upload(name, thumb(path), size_text(path), 'Soubor je větší než 200 kB.'))
    yield s.rest()
    yield s.unprop()
    yield s.say('Nejvíc místa ušetří menší rozměr. Ctrl+R otevře změnu velikosti a na obrazovku bohatě stačí 1024 bodů.', 'resize', 'screen')
    yield opened(s, name)
    yield s.press('resize')
    yield s.pick(s.dlg.preset, 'Delší strana 1024')
    yield s.point(s.dlg.info)
    yield s.rest()
    yield s.ok(wait=.6)
    s.need(w.viewer.cur.width == 1024, 'fotka se nezmenšila')
    yield s.say('F9 uloží fotku jako nový soubor. Kvalitu jde ubírat, dokud odhad velikosti neklesne pod limit.', 'disk', 'sliders')
    yield s.press('save_as', label='F9')
    d = s.dlg
    yield s.type(d.name, os.path.splitext(small)[0])
    yield s.spin(d.opts.widgets['quality'][1], 80)
    yield s.until(lambda: 'bitů' in d.estimate.text(), what='odhad velikosti se nespočítal')
    yield s.point(d.estimate)
    yield s.rest()
    yield s.ok()
    yield s.press('undo')
    yield s.press('back_to_list')
    s.need(small in names(s) and os.path.getsize(s.host.path(small)) < 200 * 1024, 'zmenšená fotka nesedí')
    yield s.say('Menší fotka leží vedle původní a stránka ji bez řečí vezme.', 'photo', '→', 'web', 'ok')
    page = props.Page('fotosoutez-krajina.example', 'Krajina roku: přihláška', [('Autor', 'Hana Nová'), ('Název', 'Ráno v horách')],
                      'nejvýš 200 kB', 'Přihlásit')
    yield s.prop(page, (.46, .84), 'right')
    path = s.host.path(small)
    yield s.carry('file:' + small, page.zone(), thumb(path, 110), lambda: page.upload(small, thumb(path), size_text(path)))
    yield s.click(page.button(), do=lambda: page.finish('Přihláška odeslaná'))
    yield s.unprop()

    yield s.chapter('Celá složka naráz')
    yield s.say('Do mailu se jich hodí zmenšit víc najednou. Bez výběru vezme Ctrl+B celou složku.', 'photos', 'resize')
    yield s.do(w.browser.select_row, 0)
    count = len(names(s))
    yield s.press('batch')
    d = s.dlg
    yield s.say('Výsledek půjde do nové složky Prevedeno. Původních fotek se dávka ani nedotkne.', 'folder+', 'photos')
    yield s.point(d.out)
    yield s.say('Totéž okno převádí i formát. Z fotek HEIC z iPhonu udělá JPEG, který otevře každý.', 'phone', '→', 'photo')
    yield s.point(d.fmt)
    yield s.say('Změna velikosti se zapne zaškrtnutím. Delší strana 1200 bodů stačí na prohlížení na každé obrazovce.', 'resize', 'ok')
    yield s.click((d.g_resize, QPoint(12, 9)), do=lambda: d.g_resize.setChecked(True))
    yield s.spin(d.rv1, 1200)
    yield s.say('Za jméno jde připsat cokoli, třeba _mail. Ukázka hned předvede, co z toho vznikne.', 'rename', 'eye')
    yield s.type(d.tpl, '{jmeno}_mail', pace=.07)
    yield s.point(d.preview)
    yield s.rest()
    yield s.say('Spustit a chvíli počkat. Kdyby to nebylo ono, celou dávku vrátí jedno Ctrl+Z.', 'play', 'undo')
    yield s.click(d.run_btn, wait=.6)
    yield s.rest()
    yield s.click(s.button('Otevřít výstupní složku'))
    s.need(len(names(s)) == count and all(n.endswith('_mail.jpg') for n in names(s)), 'dávka nedopadla')

    yield s.chapter('A odeslat')
    made = [os.path.join(w.cwd, n) for n in names(s)]
    was = [os.path.join(os.path.dirname(w.cwd), n.replace('_mail', '')) for n in names(s)]
    total, first = (sum(os.path.getsize(p) for p in group) / 2**20 for group in (made, was))
    s.need(total < first * .75, f'dávka skoro nic neušetřila: {total} × {first}')
    yield s.say(f'Všech {count} fotek má teď dohromady {_mb(total)} místo {_mb(first)}. S velikostí je hned vidí i Podrobnosti.', 'list', 'disk')
    yield s.click('view_details', wait=.8)
    yield s.rest()
    yield s.click('view_thumbs')
    yield s.say('Teď už se fotky vejdou do jednoho mailu a neucpou nikomu schránku.', 'photos', '→', 'mail')
    mail = props.Mail('Klub turistů', 'Fotky z Krkonoš', 'Ahoj všem,\nposílám slíbené fotky z výletu.\n\nHana')
    yield s.prop(mail, (.44, .84), 'right')
    yield s.press('select_all')

    def attach():
        for p in made[:5]:
            mail.attach(os.path.basename(p), thumb(p, 90), size_text(p))
        mail.attach(f'a dalších {count - 5}', 'photos', f'celkem {_mb(total)}')
    yield s.carry('file:' + os.path.basename(made[0]), mail.zone(), f'{count} fotek', attach)
    yield s.click(mail.button(), do=mail.send)
    yield s.rest()
    yield s.say('Původní fotky zůstaly doma v plné velikosti. Na tisk nebo do alba se hodí vždycky ty.', 'photo', 'album')


def _mb(n):
    return f'{n:.1f} MB'.replace('.', ',')


def keep(s):
    """9. Uložit a nic nepřepsat."""
    w = s.win
    first, second, third = 'Vodopad.jpg', 'Vodopad_v02.0.jpg', 'Vodopad_v02.1.jpg'
    yield s.chapter('Co udělá Ctrl+S')
    yield s.say('Jedno neopatrné Ctrl+S a originál je pryč? Tady ne. Vodopád bude černobílý a originál zůstane.', 'disk', 'lock')
    yield opened(s, first)
    yield s.press('grayscale', wait=.6)
    yield s.say('Hvězdička za jménem dole znamená, že změna je zatím jen na obrazovce.', 'star', 'photo')
    yield s.point(w.status.labels['name'])
    yield s.rest()
    yield s.say('Ctrl+S ji uloží jako druhou verzi vedle originálu.', 'disk', '→', 'photos')
    yield s.press('save', wait=.5)
    yield shown(s, second)
    yield s.say('Pozná se podle konce jména: _v02.0. Program ji hned otevře, takže se pokračuje v ní.', 'rename', 'photo')
    yield s.point(w.status.labels['name'])
    yield s.rest()
    yield s.say('Další úprava téže verze zvedne číslo za tečkou, z 2.0 je 2.1. Jméno se nikdy nenatahuje.', 'pen', 'disk')
    yield s.menu('sharpen')
    yield s.press('save', wait=.5)
    yield shown(s, third)
    yield s.press('back_to_list')
    s.need({first, second, third} <= set(names(s)), 'verze nejsou v seznamu')
    yield s.frame('file:' + first, 'originál')
    yield s.frame('file:' + second, 'verze 2.0')
    yield s.frame('file:' + third, 'verze 2.1')
    yield s.rest()
    s.unframe()

    yield s.chapter('Která je lepší')
    yield s.say('Shift+V ukáže originál i všechny verze vedle sebe. Kolečko je zvětší všechny naráz.', 'compare', 'photos')
    yield s.click('file:' + first)
    yield s.press('versions', wait=1.0)
    d = s.dlg
    yield s.wheel((d.panes[1].view, (.5, .5)), 3, pace=.25)
    yield s.rest()
    yield s.say('Verze, která se nepovedla, jde z tohohle okna rovnou do Koše.', 'trash', 'photo')
    yield s.click(d.panes[1].b_del, wait=.7)
    yield s.do(d.accept)
    s.need(second not in names(s) and first in names(s), 'verze se nesmazala')

    yield s.chapter('Odejít bez uložení')
    yield s.say('Fotka se překlopila, zazvonil telefon a na uložení se zapomnělo. Při odchodu se program zeptá.', 'help', 'photo')
    yield opened(s, 'Zima.jpg')
    yield s.press('flip_h', wait=.5)
    yield s.press('back_to_list')
    yield s.say('Uložit založí novou verzi, Zahodit nechá soubor být a Zrušit se vrátí k rozdělané fotce.', 'disk', 'trash', 'undo')
    yield s.rest()
    yield s.click(s.button('Zahodit'))
    s.need(w.mode == 'browser', 'seznam se neukázal')
    yield s.say('A když to bylo Zahodit moc rychle? Měsíc je úprava schovaná v nabídce Úpravy, Zahozené úpravy.', 'history', 'photo')
    yield s.do(w.drafts.wait, wait=.1)
    yield s.menu('dropped_edits', wait=.9)
    s.need(len(names(s)) == 1 and names(s)[0].startswith('Zima'), 'zahozená úprava se nenašla')
    yield s.rest()
    yield s.click('go_back')

    yield s.chapter('Když se má přepsat')
    yield s.say('Někdy je potřeba změnit opravdu původní soubor. Jde to, ale jen schválně z nabídky a s dotazem.', 'warn', 'disk')
    yield opened(s, 'Zima.jpg')
    yield s.press('grayscale', wait=.4)
    data = _bytes(s, 'Zima.jpg')
    yield s.menu('save_over')
    yield s.rest()
    yield s.click(s.button('Ano'), wait=.8)
    s.need(_bytes(s, 'Zima.jpg') != data, 'soubor se nepřepsal')
    yield s.say('I pak zůstává cesta zpátky. Program si původní podobu schoval a Ctrl+Z ji vrátí i na disk.', 'undo', 'disk')
    yield s.press('undo', wait=1.0)
    yield shown(s, 'Zima.jpg')
    s.need(_bytes(s, 'Zima.jpg') == data, 'původní soubor se nevrátil')
    yield s.press('back_to_list')
    yield s.say('Verze, dotaz, schovaná úprava, záloha. Aby fotka opravdu zmizela, musel by to někdo chtít.', 'lock', 'photos')


def _bytes(s, name):
    with open(s.host.path(name), 'rb') as fh:
        return fh.read()


def undo(s):
    """10. Vrátit omyl a najít zmizelý soubor."""
    w = s.win
    yield s.chapter('Ctrl+Z na soubory')
    yield s.say('Ctrl+Z zná každý z psaní. Tady vrací i to, co se stalo se soubory, třeba špatné jméno.', 'undo', 'files')
    yield s.click('file:Mraky.jpg')
    yield s.press('rename')
    yield s.type(s.dlg.findChild(QLineEdit), 'fghj.jpg')
    yield s.ok()
    s.need('fghj.jpg' in names(s), 'soubor se nepřejmenoval')
    yield s.press('undo', wait=.8)
    s.need('Mraky.jpg' in names(s), 'přejmenování se nevrátilo')
    yield s.say('Tři smazané fotky? Vrátí se z Koše na své místo, všechny naráz.', 'trash', '→', 'photos')
    yield chosen(s, 'Louka_01.jpg', 'Louka_02.jpg', 'Potok.jpg')
    yield s.press('delete', wait=.9)
    s.need('Potok.jpg' not in names(s), 'fotky se nesmazaly')
    yield s.press('undo', wait=.8)
    yield s.until(lambda: {'Louka_01.jpg', 'Louka_02.jpg', 'Potok.jpg'} <= set(names(s)), what='smazané fotky se nevrátily')

    yield s.chapter('Vrátit víc kroků')
    yield s.say('Po chvíli uklízení je změn víc: otočená fotka, smazaná fotka, nové jméno.', 'rotate', 'trash', 'rename')
    yield s.click('file:Smrk_na_boku.jpg')
    yield s.menu('rotate_right')
    yield s.click('file:Tmava.jpg')
    yield s.press('delete')
    yield s.click('file:Zima.jpg')
    yield s.press('rename')
    yield s.type(s.dlg.findChild(QLineEdit), 'Leden.jpg')
    yield s.ok()
    yield s.say('Šipka u tlačítka Zpět ukáže seznam změn. Vybraná se vrátí i se všemi novějšími.', 'undo', 'list')
    yield s.drop(w.tb_main.widgetForAction(w.qa['undo']), '*Smazání')
    yield s.until(lambda: {'Zima.jpg', 'Tmava.jpg'} <= set(names(s)), what='seznam změn nevrátil soubory')
    yield s.say('Totéž je natrvalo v panelu Historie, Ctrl+H. Vrácené změny jsou šedé a dvojklik je zase provede.', 'history', 'redo')
    yield s.press('panel_history', wait=.6)
    files = w.histpanel.files
    yield s.click(lambda: s.row(files, 0), double=True, wait=.9)
    s.need('Leden.jpg' in names(s) and 'Tmava.jpg' not in names(s), 'historie změny neprovedla')
    yield s.click(lambda: s.row(files, 1), double=True, wait=.9)
    s.need('Zima.jpg' in names(s) and 'Tmava.jpg' in names(s), 'historie změny nevrátila')
    yield s.press('panel_history')
    yield s.say('Seznam změn přežije i vypnutí programu. Včerejší omyl se dá vrátit dnes ráno.', 'clock', 'undo')

    yield s.chapter('Kam zmizel soubor')
    yield s.say('Horší je, když se fotka přesunula omylem a nikdo si toho nevšiml. Třeba moře mezi účty.', 'photo', '→', 'folder')
    yield s.click('file:More.jpg')
    yield s.press('move_to')
    yield s.point(s.dlg.findChild(QComboBox))
    yield s.ok()
    s.need('More.jpg' not in names(s), 'fotka se nepřesunula')
    yield s.say('Druhý den: kde je moře? Shift+F1 otevře okno Mám problém. Stačí napsat kus jména.', 'help', 'search')
    yield s.press('problem')
    d = s.dlg
    yield s.tab(d.tabs, 'Kam zmizel')
    yield s.type(d.lost_q, 'more.jpg')
    yield s.click(s.button('Hledat stopu'))
    s.need(d.lost.topLevelItemCount() > 0 and 'teď tady' in d.lost_info.text(), 'stopa souboru se nenašla')
    yield s.say('Program si přesun zapsal, takže ví odkud, kam i kdy. Dvojklik otevře složku, kde fotka leží.', 'clock', 'folder', 'photo')
    yield s.rest()
    yield s.click(lambda: s.row(d.lost, 0, 2), double=True, wait=.9)
    s.need(w.cwd.endswith(PAPERS) and 'More.jpg' in names(s), 'složka se zmizelým souborem se neotevřela')

    yield s.chapter('Co se dnes dělo')
    yield s.say('První záložka je deník po dnech a minutách. Hledat se dá podle jména, složky i slova.', 'list', 'clock')
    yield s.press('problem')
    d = s.dlg
    yield s.type(d.q, 'Leden')
    yield s.rest()
    yield s.say('Vrátit změnu nabízí všechno, co ještě vrátit jde. Přesunuté moře je hned nahoře.', 'undo', 'list')
    yield s.tab(d.tabs, 'Vrátit změnu')
    yield s.click(lambda: s.row(d.undo_list, 0))
    yield s.click(s.button('Vrátit až sem'), wait=.8)
    s.need(os.path.exists(w.practice.path('More.jpg')), 'přesun se nevrátil')
    yield s.say('Kdyby nic nepomohlo, poslední záložka sbalí popis i deník do jednoho souboru pro toho, kdo poradí.', 'mail', 'person')
    yield s.tab(d.tabs, 'Popsat problém')
    yield s.type(d.report, 'Nemůžu najít fotku z pláže.', pace=.04)
    yield s.do(d.reject)
    yield s.click('go_back')
    s.need('More.jpg' in names(s), 'moře není zpátky')
    yield s.say('Deník i zálohy jsou jen v tomhle počítači, nikam se neposílají. A moře je zpátky doma.', 'lock', 'photo', 'ok')
