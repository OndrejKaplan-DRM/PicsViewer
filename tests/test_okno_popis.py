"""Popis a datum v okně Staré fotky: psaní, Enter a Esc, Zpět, ostatním fotkám, paměť a co je potom v uloženém souboru."""
from dataclasses import replace

from PIL import Image
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

import test_okno_fotek as zaklad
from picsviewer.core import meta, popis, vfs
from picsviewer.ui.fotky import oldphotojob
from test_okno_fotek import files, stored, wait

okno, skeny = zaklad.okno, zaklad.skeny                          # přípravky pytestu
K = Qt.Key


def press(w, k, text=''):
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        QApplication.sendEvent(w, QKeyEvent(kind, k, zaklad.NONE, text))


def write(line, text):
    """Píše po písmenech, jako člověk."""
    for c in text:
        press(line, 0, c)


def steps(d):
    return [what for what, _ in d.sheet.steps][1:]


def read(path):
    with Image.open(path) as im:
        im.load()
        found = popis.read(im)
        return found.text, found.sure


def test_popis_a_datum_jsou_v_ulozene_fotce(okno):
    d = okno('sklo.png')
    d.view.select(d.view.frames[0].id)
    d.describe()
    assert d.who.hasFocus()
    write(d.who, 'Děda Karel u řeky')
    press(d.who, K.Key_Return)
    assert d.when.hasFocus()
    write(d.when, 'léto 1974')
    assert '1. 7. 1974' in d.about.text() and 'Děda Karel u řeky, léto 1974' in d.list.item(0).text()
    press(d.when, K.Key_Return)                                  # za datem další fotka
    assert d.view.sel == d.view.frames[1].id and d.who.hasFocus() and d.who.text() == d.when.text() == ''
    write(d.who, 'Babička')
    press(d.who, K.Key_Return)
    write(d.when, '24. 12. 1968')
    assert d.about.text() == 'Datum fotky: 24. 12. 1968'
    press(d.when, K.Key_Return)                                  # poslední fotka: klávesnice zpátky rámečkům
    assert d.view.hasFocus() and 'poslední' in d.status.text()
    for fmt, end in (('png', 'png'), ('jpeg', 'jpg'), ('tiff', 'tif')):
        d.fmt.setCurrentIndex(d.fmt.findData(fmt))
        d.tick_all(True)
        d.save()
        stored(d)
        mine = sorted(n for n in files(d) if n.endswith(end))
        assert read(d.folder / mine[0]) == ('Děda Karel u řeky, léto 1974', '1974')
        assert read(d.folder / mine[1]) == ('Babička', '24. 12. 1968')
        sections = dict(meta.gather(e := vfs.entry_for(str(d.folder / mine[0])), None, im := Image.open(e.real)))
        im.close()
        assert sections['Popis'] == [('Text', 'Děda Karel u řeky, léto 1974'), ('Datum', '1974 (den není známý, fotka se řadí jako 1. 7. 1974)')]


def test_psani_je_jeden_krok_a_nahled_se_kvuli_nemu_nepocita(okno, monkeypatch):
    d = okno('sklo.png')
    d.view.select(d.view.frames[0].id)
    wait(lambda: d.pair.b is not None)
    asked = []
    monkeypatch.setattr(d.preview, 'ask', lambda *a, **k: asked.append(a))
    d.describe()
    write(d.who, 'Slapy')
    d.view.setFocus()
    d.describe()
    write(d.who, ' u vody')                                      # celý text je označený, první písmeno ho nahradí
    d.when.setFocus()
    write(d.when, '1974')
    assert steps(d) == ['Popis fotky', 'Popis fotky', 'Datum fotky'] and not asked
    d.travel(-1)
    assert (d.who.text(), d.when.text()) == (' u vody', '')
    d.travel(-1)
    assert d.who.text() == 'Slapy'
    d.travel(-1)
    assert d.who.text() == '' and not d.btn_undo.isEnabled()
    d.travel(1)
    assert d.who.text() == 'Slapy' and not asked
    d.who.setFocus()
    write(d.who, 'x')
    press(d.who, K.Key_Backspace)                                # napsané a smazané: žádný krok navíc
    assert d.who.text() == 'Slapy' and d.sheet.pos == 1


def test_esc_vrati_klavesnici_rameckum(okno):
    d = okno('sklo.png')
    d.describe()
    write(d.who, 'n')                                            # písmeno N v políčku nezačne nový rámeček
    assert d.who.text() == 'n' and not d.view.draw_new
    press(d.who, K.Key_Escape)
    assert d.isVisible() and d.view.hasFocus() and d.view.frame().who == 'n'


def test_zmeneny_popis_se_ulozi_znovu_do_stejneho_souboru(okno):
    d = okno('sklo.png')
    d.save()
    stored(d)
    assert not d.sheet.chosen
    d.view.select(d.view.frames[1].id)
    d.describe()
    write(d.who, 'Babička')
    assert [f.on for f in d.sheet.frames] == [False, True] and 'upraveno od uložení' in d.list.item(1).text()
    d.save()
    stored(d)
    assert files(d) == ['sklo_foto01.png', 'sklo_foto02.png'] and read(d.folder / 'sklo_foto02.png')[0] == 'Babička'
    okno.win.do('undo')
    assert read(d.folder / 'sklo_foto02.png')[0] == ''


def test_i_ostatnim_nic_neprepise(okno):
    d = okno('album.jpg')
    fs = d.view.frames
    assert len(fs) == 4
    d.view.select(fs[1].id)
    d.describe()
    write(d.when, '1950')
    d.view.select(fs[0].id)
    write(d.who, 'Slapy')
    write(d.when, 'léto 1974')
    d.share('when')
    assert [f.when for f in d.sheet.frames] == ['léto 1974', '1950', 'léto 1974', 'léto 1974'] and [f.who for f in d.sheet.frames] == ['Slapy', '', '', '']
    assert d.status.text() == 'Doplněno u 2 fotek. U 1 fotky zůstalo to, co tam už bylo.'
    d.travel(-1)
    assert [f.when for f in d.sheet.frames] == ['léto 1974', '1950', '', '']
    d.share('who', 'when')
    assert [f.who for f in d.sheet.frames] == ['Slapy'] * 4
    d.share('who')
    assert d.status.text() == 'Není co doplnit.'


def test_popis_prezije_najit_znovu_i_zavreni(okno):
    d = okno('sklo.png')
    a, b = d.view.frames
    d.view.select(a.id)
    d.describe()
    write(d.who, 'Děda')
    assert not d.btn_again.isEnabled()                           # rámečky leží, kde je program našel
    d.view.put(replace(d.view.frame(), hand=True).moved(30, 0), 'Posun')
    assert d.btn_again.isEnabled()
    d.again()
    assert [f.who for f in d.sheet.frames] == ['Děda', ''] and d.sheet.frames[0].place == a.place
    d.close()
    d = okno('sklo.png')
    assert [f.who for f in d.sheet.frames] == ['Děda', '']
    d.view.select(d.view.frames[0].id)
    assert d.who.text() == 'Děda'


def test_nabidka_uz_napsaneho(okno, qapp):
    d = okno('sklo.png')
    a, b = d.view.frames
    d.view.select(a.id)
    d.describe()
    write(d.who, 'Děda Karel')
    d.view.setFocus()
    d.view.select(b.id)
    d.describe()
    menu = d.who.completer().popup()
    press(d.who, K.Key_Down)
    wait(menu.isVisible)
    press(menu, K.Key_Down)
    press(menu, K.Key_Return)                                    # Enter patří nabídce, ne přechodu na další políčko
    assert d.who.text() == 'Děda Karel' and d.sheet.frames[1].who == 'Děda Karel' and not menu.isVisible()
    assert d.view.sel == b.id and d.who.hasFocus()
    press(d.who, K.Key_Down)
    wait(menu.isVisible)
    press(menu, K.Key_Escape)
    assert not menu.isVisible() and d.isVisible() and d.who.hasFocus()


def test_popis_behem_ukladani_se_neztrati(okno, monkeypatch):
    """Text dopsaný ve chvíli, kdy se fotka zrovna ukládá, zůstane a fotka zůstane zaškrtnutá k uložení."""
    d = okno('sklo.png')
    a = d.view.frames[0]
    d.tick_all(False)
    d.sheet.tick(a.id, True)
    d.view.set_frames(d.sheet.frames, a.id)
    real = oldphotojob.oldphoto.save

    def slow(*args, **kw):
        oldphotojob.time.sleep(.3)
        return real(*args, **kw)
    monkeypatch.setattr(oldphotojob.oldphoto, 'save', slow)
    d.save()
    d.describe()
    write(d.who, 'Děda')
    stored(d)
    assert d.sheet.frames[0].who == 'Děda' and d.sheet.frames[0].on and read(d.folder / 'sklo_foto01.png')[0] == ''


def test_nic_vybraneho(okno):
    d = okno('sklo.png')
    d.view.select(0)
    assert not d.who.isEnabled() and not d.btn_share.isEnabled() and d.about.text() == ''
    d.describe()
    assert d.view.sel == d.view.frames[0].id and d.who.hasFocus()
    d.delete()
    d.delete()
    d.describe()
    assert not d.who.isEnabled() and not d.view.frames
