"""Okno Popis a datum nad složkou fotek: psaní a klávesy, rychlé přecházení, zápis, který nejde, Zpět, stejné údaje i ostatním."""
import os
import time

import pytest
from conftest import pump
from PIL import Image
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from picsviewer.core import filejournal, imageio, meta, popisfotky, vfs, xmpmeta
from picsviewer.ui.act_undo import NullRecorder
from test_popis_fotky import CAMERA, camera, raw_photo

K, CTRL, NONE = Qt.Key, Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.NoModifier
WHO, WHEN = 'Děda Žák u řeky', 'léto 1974'


def press(w, k, text='', mods=NONE):
    """Stisk jako od klávesnice: nejdřív se okna ptá na zkratku, potom jde klávesa do políčka."""
    ask = QKeyEvent(QEvent.Type.ShortcutOverride, k, mods, text)
    ask.setAccepted(False)
    QApplication.sendEvent(w, ask)
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        QApplication.sendEvent(w, QKeyEvent(kind, k, mods, text))


def write(line, text):
    for c in text:
        press(line, 0, c)


def until(f, seconds=8):
    end = time.monotonic() + seconds
    while not f() and time.monotonic() < end:
        pump(QApplication.instance(), 0.01)
    assert f()


def calm(d):
    until(lambda: d.job is None and not d.queue)


def said(path):
    s = popisfotky.read(vfs.entry_for(str(path)))
    return s.who, s.when


@pytest.fixture
def slozka(tmp_path):
    """Pět fotek: třetí je z foťáku a má datum, pátá je RAW (jen jménem, program z něj nepřečte nic). K tomu složka a dokument."""
    d = tmp_path / 'fotky'
    (d / 'podslozka').mkdir(parents=True)
    for i, n in enumerate(('a.jpg', 'b.png', 'c.jpg', 'd.webp')):
        Image.new('RGB', (90, 60), (60 * i, 120, 90)).save(d / n, **({'exif': camera()} if n == 'c.jpg' else {}))
    (d / 'e.nef').write_bytes(b'nic')
    (d / 'text.txt').write_text('text', encoding='utf-8')
    return d


@pytest.fixture
def okno(win, qapp, slozka, monkeypatch):
    """Funkce, která otevře okno nad vybranými fotkami. Otázky odpovídá `okno.odpoved`, co se ptalo, je v `okno.otazky`."""
    opened = []

    def open_at(*names, viewer=False):
        if win.cwd != str(slozka):
            win.navigate(str(slozka))
            pump(qapp, 0.2)
        win.browser.view().clearSelection()
        for i, n in enumerate(names):
            assert win.browser.select_vpath(str(slozka / n), clear=not i)
        if viewer:
            win.enter_viewer()
            until(lambda: win.viewer.result is not None and not win.viewer.result.draft)
        d = win.act_describe(run=False)
        if d is not None:
            d.show()
            opened.append(d)
            pump(qapp, 0.05)
        return d
    open_at.odpoved, open_at.otazky = QMessageBox.StandardButton.Yes, []
    monkeypatch.setattr(QMessageBox, 'question', lambda _p, _t, text, *a: open_at.otazky.append(text) or open_at.odpoved)
    yield open_at
    for d in opened:
        d.unsaved.clear()
        calm(d)
        if d.isVisible():
            d.restore()
            d.reject()
        calm(d)


def test_fotka_za_fotkou(okno, win, slozka):
    d = okno('a.jpg')
    assert [e.name for e in d.entries] == ['a.jpg', 'b.png', 'c.jpg', 'd.webp', 'e.nef'] and d.title.toolTip() == str(slozka / 'a.jpg')
    assert d.who.hasFocus() and 'Enter' in d.about.text()
    write(d.who, WHO)
    press(d.who, K.Key_Return)
    assert d.when.hasFocus() and d.at == 0
    write(d.when, WHEN)
    assert '1. 7. 1974' in d.about.text()
    press(d.when, K.Key_Return)
    assert d.at == 1 and d.who.hasFocus() and d.who.text() == d.when.text() == ''           # další fotka hned, zapisuje se vedle
    calm(d)
    assert said(slozka / 'a.jpg') == (WHO, WHEN) and 'a.jpg' in d.status.text() and d.count.text() == 'Popsáno: 1'
    assert win.browser.model.meta[str(slozka / 'a.jpg')]['taken'].startswith('1974')
    press(d.who, K.Key_PageUp)
    assert d.at == 0 and d.who.hasFocus() and (d.who.text(), d.when.text()) == (WHO, WHEN)
    press(d.who, K.Key_Return)
    press(d.when, K.Key_PageDown)
    assert d.at == 1 and d.when.hasFocus()                       # listování zůstává ve stejném políčku
    calm(d)
    assert len(win.journal.done()) == 1                          # beze změny se nic nepíše


def test_posledni_fotka_a_preskakovani(okno, slozka):
    d = okno('d.webp')
    write(d.who, WHO)
    d.step(1)
    assert d.entry.name == 'e.nef' and 'vedle fotky do e.xmp' in d.about.text()
    write(d.who, 'Slapy')
    press(d.who, K.Key_Return)
    press(d.when, K.Key_Return)
    calm(d)
    assert d.entry.name == 'e.nef' and 'poslední fotka' in d.status.text()
    assert (slozka / 'e.nef').read_bytes() == b'nic' and said(slozka / 'e.nef') == ('Slapy', '')
    d.skip.setChecked(True)
    d.step(-1)
    assert d.entry.name == 'c.jpg'                               # d.webp už popis má
    d.step(1)
    assert d.entry.name == 'c.jpg' and 'poslední nepopsaná' in d.status.text()


def test_datum_z_fotoaparatu(okno, slozka):
    d = okno('c.jpg')
    shown = meta.fmt_taken(CAMERA)
    assert d.when.text() == '' and shown in d.about.text()
    write(d.when, '1974')
    assert f'Nahradí datum z fotoaparátu ({shown})' in d.about.text()
    d.step(1)
    calm(d)
    assert said(slozka / 'c.jpg') == ('', '1974')
    d.step(-1)
    d.when.selectAll()
    press(d.when, K.Key_Backspace)
    d.step(1)
    calm(d)
    assert popisfotky.read(vfs.entry_for(str(slozka / 'c.jpg'))).camera == CAMERA            # smazané datum: platí zase to z foťáku


def test_jako_minule(okno):
    d = okno('a.jpg')
    d.again()
    assert 'nemá co zopakovat' in d.status.text() and d.who.text() == ''
    write(d.who, WHO)
    write(d.when, WHEN)
    d.step(1)
    write(d.who, 'Babička')
    press(d.who, K.Key_F4)
    assert (d.who.text(), d.when.text()) == ('Babička', WHEN)    # doplňuje se jen prázdné
    press(d.when, K.Key_Z, mods=CTRL)
    assert d.when.text() == ''
    d.step(1)
    d.again()
    assert (d.who.text(), d.when.text()) == ('Babička', '')      # c.jpg má datum z foťáku


def test_esc_nejdriv_vrati_text(okno, win, slozka):
    before = (slozka / 'a.jpg').read_bytes()
    d = okno('a.jpg')
    write(d.who, 'Omyl')
    press(d.who, K.Key_Escape)
    assert d.isVisible() and d.who.text() == ''
    press(d.who, K.Key_Z, mods=CTRL)
    assert d.who.text() == 'Omyl'                                # ani zahozený text není pryč
    press(d.who, K.Key_Escape)
    press(d.who, K.Key_Escape)
    assert not d.isVisible() and (slozka / 'a.jpg').read_bytes() == before and win.journal.done() == []


def slow(monkeypatch, wait):
    """Zápis, který čeká, dokud test neřekne. Vrací seznam souborů, u kterých už čekal."""
    real, begun = popisfotky.write, []

    def held(*a, **k):
        begun.append(a[0])
        end = time.monotonic() + 8
        while wait and time.monotonic() < end:
            time.sleep(0.005)
        return real(*a, **k)
    monkeypatch.setattr(popisfotky, 'write', held)
    return begun


def test_rychle_psani_plati_posledni_text(okno, win, slozka, monkeypatch):
    """Zpátky na fotku a oprava dřív, než se zapsal první text."""
    wait = [1]
    slow(monkeypatch, wait)
    d = okno('a.jpg')
    write(d.who, 'První')
    d.step(1)
    d.step(-1)
    assert d.who.text() == 'První' and d.typed() == {}
    d.who.selectAll()
    write(d.who, 'Druhý')
    d.step(1)
    write(d.who, 'Druhá fotka')
    d.step(1)
    assert len(d.queue) == 2
    d.step(-1)
    d.step(-1)
    assert d.who.text() == 'Druhý'
    wait.clear()
    calm(d)
    assert d.who.text() == 'Druhý' and d.typed() == {} and said(slozka / 'a.jpg')[0] == 'Druhý' and said(slozka / 'b.png')[0] == 'Druhá fotka'
    assert len(win.journal.done()) == 3


def test_zavreni_pocka_na_zapis(okno, slozka, monkeypatch):
    wait = [1]
    slow(monkeypatch, wait)
    d = okno('a.jpg')
    write(d.who, WHO)
    d.reject()
    assert d.isVisible() and 'Dopisuje se' in d.status.text()
    wait.clear()
    until(lambda: not d.isVisible())
    assert said(slozka / 'a.jpg')[0] == WHO and d.view.img is None


@pytest.fixture
def zamceno(monkeypatch):
    """Soubor, do kterého teď nejde psát (drží ho jiný program)."""
    real, locked = popisfotky.write, {'a.jpg'}

    def refuse(path, *a, **k):
        if os.path.basename(path) in locked:
            raise PermissionError(13, 'Soubor používá jiný program', path)
        return real(path, *a, **k)
    monkeypatch.setattr(popisfotky, 'write', refuse)
    return locked


def answer(monkeypatch, text):
    """Odpověď na otázku při zavírání okna; vrací, co v ní stálo."""
    seen = []

    def run(self):
        seen.append(self.text() + '\n' + self.informativeText())
        self.picked = next(b for b in self.buttons() if b.text() == text)
    monkeypatch.setattr(QMessageBox, 'exec', run)
    monkeypatch.setattr(QMessageBox, 'clickedButton', lambda self: self.picked)
    return seen


def test_nezapsany_text_zustane_u_fotky(okno, win, slozka, zamceno, monkeypatch):
    d = okno('a.jpg')
    write(d.who, WHO)
    d.step(1)
    calm(d)
    assert 'nezapsáno: 1' in d.count.text() and win.journal.done() == []
    d.step(-1)
    assert d.who.text() == WHO and 'jiný program' in d.about.text()
    zamceno.clear()
    d.step(1)                                                    # odchod z fotky to zkusí znovu
    calm(d)
    assert said(slozka / 'a.jpg')[0] == WHO and d.count.text() == 'Popsáno: 1' and not d.unsaved


@pytest.mark.parametrize('how', ['Zkusit znovu', 'Zpátky k fotce', 'Zavřít bez zápisu'])
def test_zavreni_s_nezapsanym_textem_se_zepta(okno, slozka, zamceno, monkeypatch, how):
    d = okno('a.jpg')
    write(d.who, WHO)
    d.step(1)
    calm(d)
    seen = answer(monkeypatch, how)
    zamceno.clear()
    d.reject()
    calm(d)
    pump(QApplication.instance(), 0.05)
    assert len(seen) == 1 and 'a.jpg: Soubor používá jiný program' in seen[0]
    if how == 'Zkusit znovu':
        assert not d.isVisible() and said(slozka / 'a.jpg')[0] == WHO
    elif how == 'Zpátky k fotce':
        assert d.isVisible() and d.entry.name == 'a.jpg' and d.who.text() == WHO and d.who.hasFocus()
    else:
        assert not d.isVisible() and said(slozka / 'a.jpg')[0] == ''


def test_zavreni_kdyz_text_mezitim_v_souboru_je(okno, slozka, zamceno, monkeypatch):
    d = okno('a.jpg')
    write(d.who, WHO)
    d.step(1)
    calm(d)
    zamceno.clear()
    e = d.entries[0]
    popisfotky.write(e.real, popisfotky.read(e), WHO, '')
    d.known[e.vpath] = popisfotky.read(e)
    answer(monkeypatch, 'Zkusit znovu')
    d.reject()
    assert not d.isVisible()


def test_zpet_a_znovu(okno, win, slozka):
    before = {n: (slozka / n).read_bytes() for n in ('a.jpg', 'b.png')}
    with win.rec('Cizí krok') as rec:
        rec.will_write(str(slozka / 'cizi.jpg'))
        (slozka / 'cizi.jpg').write_bytes(b'x')
    d = okno('a.jpg')
    for text in (WHO, 'Babička'):
        write(d.who, text)
        d.step(1)
    write(d.who, 'abc')
    press(d.who, K.Key_Z, mods=CTRL)                             # v políčku nejdřív vrací psaní
    assert d.at == 2 and d.who.text() == ''
    calm(d)
    press(d.who, K.Key_Z, mods=CTRL)                             # potom poslední zápis, a ukáže jeho fotku
    assert d.entry.name == 'b.png' and d.who.text() == '' and (slozka / 'b.png').read_bytes() == before['b.png']
    d.undo()
    assert d.entry.name == 'a.jpg' and (slozka / 'a.jpg').read_bytes() == before['a.jpg'] and 'Vráceno: a.jpg' in d.status.text()
    d.undo()
    assert 'Není co vrátit' in d.status.text() and (slozka / 'cizi.jpg').exists()            # co nevzniklo tady, se nevrací
    press(d.who, K.Key_Y, mods=CTRL)
    assert d.who.text() == WHO and said(slozka / 'a.jpg')[0] == WHO and said(slozka / 'b.png')[0] == ''
    d.redo()
    d.redo()
    assert said(slozka / 'b.png')[0] == 'Babička' and 'Není co zopakovat' in d.status.text()


def test_datum_v_seznamu_a_v_cache_miniatur(okno, win, slozka):
    path = str(slozka / 'c.jpg')

    def listed():
        return win.browser.model.meta.get(path, {}).get('taken'), win.cache.get(vfs.entry_for(path), win.loader.px)[1].get('taken')
    d, new = okno('c.jpg'), '1974:07:01 12:00:00|1974'
    until(lambda: win.browser.model.meta.get(path, {}).get('taken'))
    assert listed() == (CAMERA, CAMERA)
    write(d.when, WHEN)
    d.step(1)
    calm(d)
    assert listed() == (new, new)
    d.undo()
    assert listed() == (CAMERA, CAMERA)
    d.redo()
    d.reject()
    assert listed() == (new, new)
    win.do('undo')                                               # totéž Zpět z hlavního okna
    assert listed() == (CAMERA, CAMERA) and said(path) == ('', '')


def test_raw_v_miniaturach_z_drivejsi_verze(win, tmp_path):
    """Verze 1.11 datum snímků RAW nečetla, v její cache tedy chybí. Doplní se při načtení, bez nové miniatury."""
    path = str(tmp_path / 'snimek.nef')
    raw_photo(path)
    e = vfs.entry_for(path)
    win.cache.put(e, 128, Image.new('RGB', (90, 60)), {'w': 120, 'h': 90})
    img, now = win.loader._make(e, 128)
    assert img is not None and now['taken'] == CAMERA


def test_zpet_hned_po_enteru_pocka_na_zapis(okno, slozka, monkeypatch):
    wait = [1]
    slow(monkeypatch, wait)
    d = okno('a.jpg')
    write(d.who, WHO)
    d.step(1)
    press(d.who, K.Key_Z, mods=CTRL)
    assert d.at == 1
    wait.clear()
    until(lambda: d.at == 0 and d.job is None)
    assert d.who.text() == '' and said(slozka / 'a.jpg')[0] == ''


def test_i_ostatnim_jen_kdyz_chybi(okno, win, slozka):
    d = okno('b.png')
    write(d.who, 'Babička')
    d.step(-1)
    calm(d)
    before = {n: (slozka / n).read_bytes() for n in ('b.png', 'c.jpg', 'd.webp', 'e.nef')}
    d.share('when')
    assert 'Nejdřív' in d.status.text() and okno.otazky == []
    write(d.who, WHO)
    write(d.when, WHEN)
    n = len(win.journal.done())
    d.share('who', 'when')
    assert not d.who.isEnabled() and not d.btn_close.isEnabled() and d.btn_stop.isVisible() and d.bar.isVisible()
    d.reject()
    assert d.isVisible()                                         # zavřít jde až potom
    calm(d)
    assert len(okno.otazky) == 1 and WHO in okno.otazky[0] and '4 dalším fotkám' in okno.otazky[0]
    assert d.who.isEnabled() and not d.bar.isVisible() and 'Doplněno u 4 fotek' in d.status.text() and d.count.text() == 'Popsáno: 5'
    assert said(slozka / 'b.png') == ('Babička', WHEN) and said(slozka / 'd.webp') == (WHO, WHEN)
    assert popisfotky.read(vfs.entry_for(str(slozka / 'c.jpg'))).camera == CAMERA and said(slozka / 'c.jpg') == (WHO, '')
    assert said(slozka / 'e.nef') == (WHO, '')                   # RAW má datum vždycky, i když ho program neumí přečíst
    assert len(win.journal.done()) == n + 2                      # vlastní fotka a všechny ostatní naráz
    d.undo()
    assert {n: (slozka / n).read_bytes() for n in before} == before and not (slozka / 'e.xmp').exists() and d.at == 0
    assert 'Vráceno: 4 fotky' in d.status.text() and said(slozka / 'a.jpg') == (WHO, WHEN)
    d.redo()
    assert said(slozka / 'd.webp') == (WHO, WHEN)
    okno.odpoved = QMessageBox.StandardButton.No
    d.share('who')
    assert d.job is None and not d.queue


def test_doplnovani_jde_zastavit(okno, win, slozka, monkeypatch):
    d = okno('a.jpg')
    write(d.who, WHO)
    d.keep()
    calm(d)
    wait = [1]
    begun = slow(monkeypatch, wait)
    d.share('who')
    until(lambda: begun)
    d.stop()
    wait.clear()
    calm(d)
    assert 'Zastaveno' in d.status.text() and 'Doplněno u 1 fotky' in d.status.text()
    assert sum(said(slozka / n)[0] == WHO for n in ('b.png', 'c.jpg', 'd.webp', 'e.nef')) == 1
    d.undo()                                                     # i zastavený zápis jde vrátit
    assert not any(said(slozka / n)[0] for n in ('b.png', 'c.jpg', 'd.webp', 'e.nef'))


def test_chyby_pri_doplnovani_se_vypisou(okno, slozka, zamceno, monkeypatch):
    seen = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda _p, _t, text, *a: seen.append(text))
    d = okno('b.png')
    write(d.who, WHO)
    d.share('who')
    calm(d)
    assert len(seen) == 1 and 'a.jpg: Soubor používá jiný program' in seen[0] and 'Doplněno u 3 fotek' in d.status.text()
    assert not d.unsaved and said(slozka / 'd.webp')[0] == WHO   # hromadný text nikdo do políčka fotky nepsal


def test_rozsah_podle_vyberu(okno, win, qapp, slozka, samples_dir):
    d = okno('b.png', 'd.webp')
    assert [e.name for e in d.entries] == ['b.png', 'd.webp'] and '2 fotky' in d.windowTitle()
    d.reject()
    d = okno('podslozka')
    assert d.entry.name == 'a.jpg' and len(d.entries) == 5       # vybraná složka: od první fotky
    d.reject()
    d = okno('c.jpg', viewer=True)
    assert d.entry.name == 'c.jpg' and len(d.entries) == 5
    d.reject()
    win.back_to_list()
    win.navigate(str(slozka / 'podslozka'))
    pump(qapp, 0.2)
    assert win.act_describe(run=False) is None and 'žádná fotka není' in win.statusBar().currentMessage()
    win.navigate(os.path.join(samples_dir, 'fotky.zip'))
    pump(qapp, 0.2)
    assert win.act_describe(run=False) is None and 'rozbalte' in win.statusBar().currentMessage()


def test_po_zavreni_zustane_posledni_fotka(okno, win, slozka, monkeypatch):
    from picsviewer.ui.dlg_popis import DescribeDialog
    okno('a.jpg').reject()

    def walk(self):
        self.show()
        self.step(1)
        self.reject()
    monkeypatch.setattr(DescribeDialog, 'exec', walk)
    win.do('describe')
    assert win.browser.current_entry().name == 'b.png'
    win.enter_viewer()
    win.do('describe')
    assert win.viewer.current_entry().name == 'c.jpg'
    until(lambda: win.viewer.result is not None)
    win.do('rotate_right')
    assert win.viewer.modified
    win.do('describe')
    assert win.viewer.current_entry().name == 'c.jpg' and win.viewer.modified                # rozdělaná úprava zůstane otevřená


def test_popis_a_rozdelana_uprava_se_nepoperou(okno, win, slozka):
    """Popis zapsaný do souboru, jehož otočení ještě není uložené: v uložené verzi je obojí."""
    d = okno('a.jpg', viewer=True)
    win.do('rotate_right')
    write(d.who, WHO)
    d.step(1)
    calm(d)
    d.reject()
    assert win.viewer.modified
    assert win.viewer.save(overwrite=True)
    assert said(slozka / 'a.jpg')[0] == WHO
    with Image.open(slozka / 'a.jpg') as im:
        assert imageio.exif_orientation(im) != 1 or im.size == (60, 90)


def test_bez_historie_zmen(okno, win, slozka, monkeypatch):
    monkeypatch.setattr(win, 'journal', None)
    d = okno('a.jpg')
    write(d.who, WHO)
    d.step(1)
    calm(d)
    assert said(slozka / 'a.jpg')[0] == WHO
    d.undo()
    assert 'Historie změn je vypnutá' in d.status.text() and said(slozka / 'a.jpg')[0] == WHO
    d.reject()
    win.browser.select_vpath(str(slozka / 'b.png'))
    win.do('rate_3')                                             # od 1.8.2 to bez historie padalo
    assert xmpmeta.read(str(slozka / 'b.png')).rating == 3


def test_prazdny_zapisovac_umi_totez_co_skutecny():
    """Bez historie změn dostanou všechny operace náhradu. Od 1.8.2 jí chyběla metoda, takže nešlo hodnotit ani štítkovat."""
    names = {n for n in vars(filejournal.Recorder) if not n.startswith('_')} - {'cancel'}
    assert names <= {n for n in dir(NullRecorder)}


def test_vadna_fotka_jde_popsat(okno, slozka):
    (slozka / 'a.jpg').write_bytes(b'tohle neni obrazek')
    d = okno('a.jpg')
    until(lambda: 'Načítám' not in d.view.message)
    assert 'a.jpg' in d.view.message
    write(d.who, WHO)
    d.step(1)
    calm(d)
    assert (slozka / 'a.jpg').read_bytes() == b'tohle neni obrazek' and said(slozka / 'a.jpg')[0] == WHO
