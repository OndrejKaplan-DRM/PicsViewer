"""Okno Digitalizace starých fotek nad skutečným hlavním oknem: hledání na pozadí, oprava rámečků myší, ukládání, Zpět a paměť."""
import os
import shutil
import threading
import time
from dataclasses import replace

import pytest
from PIL import Image
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

import alba
from conftest import pump
from picsviewer.core import fotonalez, oldphoto, vfs
from picsviewer.ui.fotky import dlg_oldphoto, oldphotosave
from picsviewer.ui.fotky.dlg_oldphoto import OldPhotoDialog

M, L, NONE = QEvent.Type, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


@pytest.fixture(scope='session')
def skeny(tmp_path_factory):
    """Hotové skeny na disku: sklo = 2 fotky, album = 4 fotky, svazek = obojí v jednom TIFF."""
    d = tmp_path_factory.mktemp('skeny')
    sklo, album = alba.sklo()[0], alba.stranka()[0]
    sklo.save(d / 'sklo.png', dpi=(300, 300))
    album.save(d / 'album.jpg', quality=92)
    sklo.copy().save(d / 'svazek.tif', save_all=True, append_images=[album.copy()], compression='tiff_lzw')
    (d / 'vadny.jpg').write_bytes(b'\xff\xd8\xff\xe0 tohle neni obrazek')
    return d


@pytest.fixture()
def okno(qapp, tmp_path, skeny, monkeypatch):
    """okno('sklo.png', …) otevře okno nad kopií skenů. Na konci se všechno zavře a žádná nečekaná hláška neprojde."""
    from picsviewer.core import activity
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    said = []
    monkeypatch.setattr(QMessageBox, 'warning', staticmethod(lambda *a, **k: said.append(a[2])))
    folder = tmp_path / 'fotky'
    folder.mkdir()
    paths = Paths(str(tmp_path / 'home'))
    activity.install(activity.Activity(paths.denik, paths.archive))
    w = MainWindow(paths, Settings(paths.ini), start=str(folder))
    w.show()
    dialogs = []

    def open_(*names, ready=True):
        for n in names:
            if not (folder / n).exists():
                shutil.copy2(skeny / n, folder / n)
        d = OldPhotoDialog(w, [vfs.entry_for(str(folder / n)) for n in names])
        d.said, d.folder = said, folder
        d.show()
        dialogs.append(d)
        if ready:
            found(d)
        return d
    open_.win = w
    yield open_
    for d in dialogs:
        d.close()
    w.close()
    pump(qapp, .05)
    activity.install(None)
    assert not said, said


def wait(ok, seconds=25):
    end = time.monotonic() + seconds
    while not ok():
        assert time.monotonic() < end, 'nedočkala jsem se'
        QApplication.processEvents()
        time.sleep(.005)


def found(d, i=None):
    """Sken je otevřený, prohledaný a rámečky jsou všechny vidět."""
    if i is not None:
        d.go(i)
    wait(lambda: d.pil is not None and d.view.scene is not None and d.view.shown is None and d.opening is None)


def stored(d):
    wait(lambda: d.saving is None)


def files(d, sub=''):
    return sorted(n for n in os.listdir(d.folder / sub) if '_foto' in n)


def mouse(d, kind, x, y, mods=NONE, by=(0, 0)):
    """Událost myši nad bodem skenu (x, y), posunutá o `by` bodů obrazovky."""
    v = d.view
    p = v.to_view(x, y) + QPointF(*by)
    held = Qt.MouseButton.NoButton if kind == M.MouseButtonRelease else L
    ev = QMouseEvent(kind, p, QPointF(v.mapToGlobal(p.toPoint())), Qt.MouseButton.NoButton if kind == M.MouseMove else L, held, mods)
    QApplication.sendEvent(v, ev)


def drag(d, a, b, mods=NONE, drop=True, by=(0, 0)):
    mouse(d, M.MouseButtonPress, *a, mods, by)
    for k in (.2, .6, 1):
        mouse(d, M.MouseMove, a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, mods, by)
    if drop:
        mouse(d, M.MouseButtonRelease, *b, mods, by)


def key(d, k, mods=NONE):
    for kind in (M.KeyPress, M.KeyRelease):
        QApplication.sendEvent(d.view, QKeyEvent(kind, k, mods))


def answer(monkeypatch, module, *texts):
    """Na dotazy odpoví tlačítky s těmito texty; dotaz navíc zkoušku shodí."""
    left = list(texts)

    class Box(QMessageBox):
        def exec(self):
            want = left.pop(0)
            next(b for b in self.buttons() if b.text() == want).click()
            return 0
    monkeypatch.setattr(module, 'QMessageBox', Box)
    return left


# ---------- hledání, uložení, Zpět ----------
def test_najde_ulozi_a_vrati(okno):
    d = okno('sklo.png')
    scan = (d.folder / 'sklo.png').read_bytes()
    assert [f.on for f in d.sheet.frames] == [True, True] and d.save_btn.text() == 'Uložit zaškrtnuté (2)'
    assert '2 fotky na skenu' in d.status.text() and 'cm' in d.list.item(0).text()
    d.save()
    stored(d)
    assert files(d) == ['sklo_foto01.png', 'sklo_foto02.png'] and not d.save_btn.isEnabled()
    assert not d.sheet.chosen and d.title.text() == 'Uložit 0 z 2' and 'uloženo: sklo_foto01.png' in d.list.item(0).text()
    with Image.open(d.folder / 'sklo_foto01.png') as im:
        assert im.size == pytest.approx((560, 390), abs=8) and round(im.info['dpi'][0]) == 300
    d.close()
    okno.win.do('undo')
    assert files(d) == [] and (d.folder / 'sklo.png').read_bytes() == scan
    okno.win.do('redo')
    assert files(d) == ['sklo_foto01.png', 'sklo_foto02.png']


def test_podslozka_format_a_okraj(okno):
    d = okno('sklo.png')
    d.sub.setChecked(True)
    d.fmt.setCurrentIndex(d.fmt.findData('jpeg'))
    d.rim.setChecked(True)
    d.save()
    stored(d)
    out = os.path.join('_PicsViewer', '_output')
    assert files(d) == [] and files(d, out) == ['sklo_foto01.jpg', 'sklo_foto02.jpg']
    with Image.open(d.folder / out / 'sklo_foto02.jpg') as im:
        assert im.size == pytest.approx((520, 400), abs=14)       # bez bílého okraje papíru


def test_vsechny_skeny_naraz_a_jeden_krok_zpet(okno):
    d = okno('sklo.png', 'album.jpg')
    wait(lambda: d.save_all.isEnabled())
    assert d.save_all.text() == 'Uložit ze všech skenů (6)'
    d.save(True)
    stored(d)
    assert len(files(d)) == 6 and d.strip.item(1).text() == 'album.jpg\n4 fotky ✓'
    d.close()
    okno.win.do('undo')
    assert files(d) == []


def test_vice_stran_a_soubor_neni_drzeny(okno):
    """Strany svazku jsou samostatné listy. Otevřený sken nesmí být zamčený: ve Windows by nešel ani přejmenovat."""
    d = okno('svazek.tif')
    assert len(d.sheets) == 2
    wait(lambda: d.save_all.isEnabled())
    assert [len(s.frames) for s in d.sheets] == [2, 4]
    os.rename(d.folder / 'svazek.tif', d.folder / 'jinak.tif')
    os.rename(d.folder / 'jinak.tif', d.folder / 'svazek.tif')
    d.save(True)
    stored(d)
    assert files(d) == [f'svazek_s0{s}_foto0{n}.png' for s, k in ((1, 2), (2, 4)) for n in range(1, k + 1)]


def test_vadny_soubor_ostatni_nezastavi(okno):
    d = okno('vadny.jpg', 'sklo.png', ready=False)
    wait(lambda: d.save_all.isEnabled())
    assert d.sheets[0].state == 'chyba' and 'vadny.jpg' in d.status.text() and 'nejde otevřít' in d.strip.item(0).text()
    d.save(True)
    stored(d)
    assert len(files(d)) == 2


# ---------- oprava rámečků myší a klávesami ----------
def test_tazeni_rohu_je_jeden_krok(okno):
    d = okno('sklo.png')
    f = d.sheet.frames[0]
    d.view.select(f.id)
    x, y = f.quad[2]
    drag(d, (x, y), (x + 60, y + 40), by=(4, -3))                 # chycený kousek vedle: roh nesmí poskočit pod ukazatel
    now = d.sheet.frames[0]
    assert now.quad[2] == pytest.approx((x + 60, y + 40), abs=.5) and now.hand and now.id == f.id
    assert d.sheet.pos == 1 and now.angle == pytest.approx(f.angle)
    d.btn_undo.click()
    assert d.sheet.frames[0] == f and not d.btn_undo.isEnabled()
    d.btn_redo.click()
    assert d.sheet.frames[0] == now


def test_strana_posun_natoceni_a_esc(okno):
    d = okno('sklo.png')
    f = d.sheet.frames[0]
    d.view.select(f.id)
    a, b, c, _ = f.quad
    mid = (b[0] + c[0]) / 2, (b[1] + c[1]) / 2
    drag(d, mid, (mid[0] + 50, mid[1]))
    wide = d.sheet.frames[0]
    assert wide.size[0] > f.size[0] + 40 and wide.quad[0] == pytest.approx(a) and wide.size[1] == f.size[1]
    drag(d, wide.center, (wide.center[0] + 30, wide.center[1] + 20))
    moved = d.sheet.frames[0]
    assert moved.center == pytest.approx((wide.center[0] + 30, wide.center[1] + 20), abs=.5) and moved.size == wide.size
    top = d.view._stem(moved)[1]
    x, y = d.view.to_doc(top)
    drag(d, (x, y), (x + 80, y))
    assert d.sheet.frames[0].angle > moved.angle + 5 and d.sheet.pos == 3
    was = d.sheet.frames
    drag(d, d.sheet.frames[0].center, (900, 500), drop=False)
    assert d.view.ghost is not None
    key(d, Qt.Key.Key_Escape)
    mouse(d, M.MouseButtonRelease, 900, 500)
    assert d.sheet.frames == was and d.view.ghost is None and d.isVisible()


def test_sipky_a_mazani(okno):
    d = okno('sklo.png')
    f = d.sheet.frames[0]
    d.view.select(f.id)
    for _ in range(4):
        key(d, Qt.Key.Key_Right)
    key(d, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    now = d.sheet.frames[0]
    assert now.center == pytest.approx((f.center[0] + 4, f.center[1] + 10)) and d.sheet.pos == 1          # po sobě jdoucí stisky = jeden krok
    d.btn_del.click()
    assert len(d.sheet.frames) == 1 and d.sheet.pos == 2
    d.travel(-1)
    assert d.sheet.frames[0] == now


def test_klepnuti_najde_vynechanou_fotku(okno):
    d = okno('album.jpg')
    f = d.sheet.frames[2]
    d.view.select(f.id)
    d.delete()
    mouse(d, M.MouseButtonPress, *f.center)
    mouse(d, M.MouseButtonRelease, *f.center)
    assert len(d.sheet.frames) == 4 and d.view.sel == d.sheet.frames[2].id
    assert alba.kryje(d.sheet.frames[2].quad, f.quad) > .97
    mouse(d, M.MouseButtonPress, 20, 20)
    mouse(d, M.MouseButtonRelease, 20, 20)
    assert len(d.sheet.frames) == 4 and 'nevidí' in d.status.text()


def test_nakresleny_ramecek(okno):
    """Rámeček natažený kolem fotky na ni sedne; s klávesou Alt zůstane, jak je nakreslený."""
    d = okno('sklo.png')
    f = d.sheet.frames[1]
    d.view.select(f.id)
    d.delete()
    xs, ys = [p[0] for p in f.quad], [p[1] for p in f.quad]
    a, b = (min(xs) - 14, min(ys) - 9), (max(xs) + 10, max(ys) + 16)
    drag(d, a, b)
    assert len(d.sheet.frames) == 2 and alba.kryje(d.sheet.frames[1].quad, f.quad) > .98
    d.travel(-1)
    drag(d, a, b, Qt.KeyboardModifier.AltModifier)
    (x0, y0), _, (x1, y1), _ = d.sheet.frames[1].quad
    assert (x0, y0, x1, y1) == pytest.approx((*a, *b), abs=.6)
    d.travel(-1)
    drag(d, (30, 30), (40, 42))                                   # omylem cuknutá myš fotku nepřidá
    assert len(d.sheet.frames) == 1


def test_zaskrtnout_vse(okno):
    d = okno('album.jpg')
    d.title.click()
    assert not d.sheet.chosen and not d.save_btn.isEnabled() and d.sheet.pos == 0
    d.title.click()
    assert len(d.sheet.chosen) == 4
    d.list.item(1).setCheckState(Qt.CheckState.Unchecked)
    assert [f.on for f in d.sheet.frames] == [True, False, True, True] and d.title.checkState() == Qt.CheckState.PartiallyChecked
    d.save()
    stored(d)
    assert files(d) == ['album_foto01.png', 'album_foto03.png', 'album_foto04.png']


# ---------- víc skenů a vlákna ----------
def test_vysledek_jineho_skenu_se_neprimicha(okno, monkeypatch):
    """Uživatel přejde na další sken, než se první dohledá: každý dostane svoje fotky a první se dohledá na pozadí."""
    real, go, began = fotonalez.Scene.find, threading.Event(), threading.Event()

    def slow(self, tell=None):
        if self.size == (1500, 1050):
            began.set()
            go.wait(20)
        return real(self, tell)
    monkeypatch.setattr(fotonalez.Scene, 'find', slow)
    d = okno('sklo.png', 'album.jpg', ready=False)
    wait(lambda: began.is_set() and d.pil is not None)        # hledání smí začít dřív, než okno převezme obraz
    assert d.pil.size == (1500, 1050) and not d.sheet.frames and d.save_btn.isEnabled() is False
    d.go(1)
    wait(lambda: d.pil is not None)
    go.set()
    found(d)
    assert d.pil.size == (1900, 1350) and len(d.sheet.frames) == 4 and len(d.view.frames) == 4
    wait(lambda: d.sheets[0].state == 'hotovo')
    assert len(d.sheets[0].frames) == 2 and len(d.view.frames) == 4
    found(d, 0)
    assert len(d.view.frames) == 2 and not d.btn_again.isEnabled() and '2 fotky na skenu' in d.status.text()


def test_uprava_behem_hledani_zustane(okno, monkeypatch):
    """Rámeček nakreslený dřív, než hledání skončí, výsledek hledání nepřepíše; nabídne se tlačítkem Najít znovu."""
    real, go = fotonalez.Scene.find, threading.Event()
    monkeypatch.setattr(fotonalez.Scene, 'find', lambda self, tell=None: go.wait(20) and real(self, tell))
    d = okno('sklo.png', ready=False)
    wait(lambda: d.pil is not None)
    drag(d, (100, 100), (420, 380))
    mine = d.sheet.frames
    assert len(mine) == 1
    go.set()
    found(d)
    assert d.sheet.frames == mine and d.btn_again.isEnabled()
    d.btn_again.click()
    assert len(d.sheet.frames) == 2
    d.travel(-1)
    assert d.sheet.frames == mine


def test_klepnuti_behem_hledani_se_neztrati(okno, monkeypatch):
    """Rámečky z minula jsou vidět hned, okraje se hledají dál: klepnutí na vynechanou fotku se vyřídí, jakmile to půjde."""
    d = okno('sklo.png')
    f = d.sheet.frames[1]
    d.view.select(f.id)
    d.delete()
    d.close()
    real, go = fotonalez.Scene.find, threading.Event()
    monkeypatch.setattr(fotonalez.Scene, 'find', lambda self, tell=None: go.wait(20) and real(self, tell))
    e = okno('sklo.png', ready=False)
    wait(lambda: e.pil is not None)
    assert len(e.sheet.frames) == 1
    mouse(e, M.MouseButtonPress, *f.center)
    mouse(e, M.MouseButtonRelease, *f.center)
    assert len(e.sheet.frames) == 1 and 'ještě hledají' in e.status.text()
    go.set()
    found(e)
    assert len(e.sheet.frames) == 2 and alba.kryje(e.sheet.frames[1].quad, f.quad) > .97


# ---------- žluté rámečky ----------
def yellow(d, i, k):
    s = d.sheets[i]
    frames = list(s.frames)
    frames[k] = replace(frames[k], sides=(1.0, .3, 1.0, 1.0))
    s.steps, s.pos = [('', tuple(frames))], 0
    if s is d.sheet:
        d.view.set_frames(s.frames, 0)
    d._refresh()


def test_kontrola_zlutych(okno, monkeypatch):
    """F3 obejde žluté rámečky i na dalších skenech, V pořádku je schválí a uložení všeho se na zbylé zeptá."""
    d = okno('sklo.png', 'album.jpg')
    wait(lambda: d.save_all.isEnabled())
    yellow(d, 0, 1)
    yellow(d, 1, 3)
    assert 'na všech skenech 2' in d.check_text.text() and not d.btn_ok.isEnabled()
    d.btn_next.click()
    assert d.view.sel == d.sheet.frames[1].id and 'Pravý okraj není zřetelný' in d.check_text.text()
    left = answer(monkeypatch, oldphotosave, 'Prohlédnout žluté', 'Uložit všechny')
    d.save(True)
    assert d.saving is None and files(d) == []
    found(d)                                                      # další žlutý je na druhém skenu
    assert d.i == 1 and d.view.sel == d.sheet.frames[3].id
    d.btn_ok.click()
    assert not d.sheets[1].doubts and not d.sheets[1].frames[3].hand
    found(d)                                                      # po schválení rovnou zpátky na ten, který ještě zbývá
    assert d.i == 0 and d.view.sel == d.sheet.frames[1].id
    d.save(True)
    stored(d)
    assert len(files(d)) == 6 and not left


# ---------- paměť a opakované uložení ----------
def test_ramecky_prezijou_zavreni(okno):
    d = okno('sklo.png')
    d.view.select(d.sheet.frames[0].id)
    d.view.put(d.view.frame().tilted(4), 'Natočení rámečku')
    d.list.item(1).setCheckState(Qt.CheckState.Unchecked)
    want = d.sheet.frames
    d.close()
    e = okno('sklo.png')
    for a, b in zip(want, e.sheet.frames):
        assert a.center == pytest.approx(b.center, abs=.02) and a.angle == pytest.approx(b.angle, abs=.01) and (a.on, a.hand) == (b.on, b.hand)
    assert 'jak zůstaly posledně' in e.status.text() and e.btn_again.isEnabled()
    e.close()
    alba.stranka()[0].save(d.folder / 'sklo.png')                 # jiný sken pod stejným jménem
    g = okno('sklo.png')
    assert len(g.sheet.frames) == 4 and not any(f.hand for f in g.sheet.frames)


def test_opravena_fotka_nahradi_jen_svuj_soubor(okno, monkeypatch):
    """Druhé uložení po opravě rámečku přepíše vlastní dřívější výřez. Soubor, který mezitím někdo upravil, zůstane."""
    d = okno('sklo.png')
    d.save()
    stored(d)
    one, two = d.folder / 'sklo_foto01.png', d.folder / 'sklo_foto02.png'
    was, other = one.read_bytes(), two.read_bytes()
    d.view.select(d.sheet.frames[0].id)
    d.view.put(d.view.frame().tilted(2), 'Natočení rámečku')
    assert [f.on for f in d.sheet.frames] == [True, False]        # změněná se sama znovu zaškrtne
    d.save()
    stored(d)
    assert files(d) == ['sklo_foto01.png', 'sklo_foto02.png'] and one.read_bytes() != was and two.read_bytes() == other
    Image.new('RGB', (30, 20), (1, 2, 3)).save(one)               # uživatel si fotku upravil jinde
    os.utime(one, (1e9, 1e9))
    mine = one.read_bytes()
    d.view.put(d.view.frame().tilted(-3), 'Natočení rámečku')
    d.save()
    stored(d)
    assert one.read_bytes() == mine and files(d) == ['sklo_foto01.png', 'sklo_foto02.png', 'sklo_foto03.png']
    d.close()
    w, left = okno.win, [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, 'question', staticmethod(lambda *a, **k: left.pop(0)))
    w.do('undo')
    assert files(d) == ['sklo_foto01.png', 'sklo_foto02.png'] and len(left) == 2
    w.do('undo')                                                  # druhé uložení: soubor mezitím změnil uživatel, program se zeptá
    assert one.read_bytes() == mine and len(left) == 1
    w.do('undo')
    assert one.read_bytes() == was and not left
    w.do('undo')
    assert files(d) == []


def test_cizi_soubor_se_nikdy_neprepise(okno):
    d = okno('sklo.png', ready=False)
    (d.folder / 'sklo_foto01.jpg').write_bytes(b'moje')
    found(d)
    d.save()
    stored(d)
    assert (d.folder / 'sklo_foto01.jpg').read_bytes() == b'moje' and files(d) == ['sklo_foto01.jpg', 'sklo_foto02.png', 'sklo_foto03.png']


# ---------- zastavení a zavření během ukládání ----------
@pytest.fixture()
def brzda(monkeypatch):
    """Ukládání se zastaví na první fotce, dokud se událost nenastaví."""
    real, go, at = oldphoto.save, threading.Event(), threading.Event()

    def slow(*a, **k):
        at.set()
        go.wait(20)
        return real(*a, **k)
    monkeypatch.setattr(oldphoto, 'save', slow)
    go.at = at
    yield go
    go.set()


def test_zastavene_ukladani(okno, brzda):
    d = okno('album.jpg')
    d.save()
    wait(brzda.at.is_set)
    assert d.btn_stop.isVisible() and not d.save_btn.isEnabled()
    d.save()                                                      # druhé stisknutí nic nezdvojí
    d.btn_stop.click()
    brzda.set()
    stored(d)
    assert files(d) == ['album_foto01.png'] and d.status.text().startswith('Zastaveno. Uloženo: 1 fotka')
    assert [f.on for f in d.sheet.frames] == [False, True, True, True]
    d.close()
    okno.win.do('undo')
    assert files(d) == []


def test_zavreni_behem_ukladani(okno, brzda, monkeypatch):
    d = okno('album.jpg')
    left = answer(monkeypatch, dlg_oldphoto, 'Počkat', 'Zastavit a zavřít')
    d.save()
    wait(brzda.at.is_set)
    d.close()
    assert d.isVisible() and d.saving is not None
    threading.Timer(.3, brzda.set).start()
    d.close()
    assert not d.isVisible() and d.saving is None and not left and files(d) == ['album_foto01.png']
    e = okno('album.jpg')                                         # co se uložilo, to si okno pamatuje
    assert [f.on for f in e.sheet.frames] == [False, True, True, True]
    e.close()
    okno.win.do('undo')
    assert files(d) == []


# ---------- zvláštní skeny ----------
def test_sestnactibitovy_sken_nezbeli(okno):
    """16bitový šedý TIFF ze skeneru: náhled, miniatura i uložená fotka mají správný jas."""
    import numpy as np
    d = okno('sklo.png', ready=False)
    grey = np.asarray(alba.sklo()[0].convert('L')).astype(np.uint16) * 257
    Image.fromarray(grey).save(d.folder / 'hluboky.tif')
    e = okno('hluboky.tif')
    assert len(e.sheet.frames) == 2
    wait(lambda: e.pair.after is not None if hasattr(e.pair, 'after') else True)
    e.sila.setCurrentIndex(e.sila.findData('nic'))
    e.save()
    stored(e)
    with Image.open(e.folder / 'hluboky_foto01.png') as im:
        mean = np.asarray(im.convert('L') if im.mode in ('L', 'RGB') else Image.fromarray((np.asarray(im) // 257).astype(np.uint8))).mean()
    want = np.asarray(alba.krajina(560, 390, 5).convert('L')).mean()
    assert abs(mean - want) < 8


def test_foceny_sken_s_otocenim_v_exif(okno):
    """Album vyfocené mobilem: EXIF otočení platí pro plátno, rámečky i uložené fotky."""
    d = okno('sklo.png', ready=False)
    exif = Image.Exif()
    exif[274] = 6
    alba.sklo()[0].rotate(90, expand=True).save(d.folder / 'mobil.jpg', exif=exif, quality=95)
    e = okno('mobil.jpg')
    assert e.pil.size == (1500, 1050) and e.sheet.size == (1500, 1050) and len(e.sheet.frames) == 2
    f = okno('sklo.png', 'mobil.jpg')                             # totéž při hledání na pozadí ze zmenšeného JPEG
    wait(lambda: f.sheets[1].state == 'hotovo' and f.sheets[1].thumb is not None)
    for a, b in zip(e.sheet.frames, f.sheets[1].frames):
        assert alba.kryje(a.quad, b.quad) > .97
