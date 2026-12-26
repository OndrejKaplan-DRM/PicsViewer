"""Klávesy samostatných oken: jedna tabulka (shortcuts.WINDOWS), stejné klávesy v okně, v přehledu F1 i v hledání funkcí."""
import glob
import os

import pytest
from PIL import Image
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction, QKeyEvent, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication

from conftest import pump
from picsviewer import shortcuts
from picsviewer.core import vfs
from picsviewer.ui import dialogs, keys, palette
from picsviewer.ui.fotky.oldphotoview import FrameView
from picsviewer.ui.imageview import ImageView
from picsviewer.ui.vykres.vekcanvas import VekCanvas

CTRL, NONE = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.NoModifier
E_CARKA, E_HACEK = Qt.Key(0xC9), Qt.Key(0x11A)                   # é a ě: horní řada české klávesnice, čísla 0 a 2


@pytest.fixture()
def okna(qapp, win, tmp_path):
    """Funkce, která otevře okno podle jeho id v tabulce."""
    opened = []

    def okno(wid):
        paths = [str(tmp_path / f'obrazek{i}.png') for i in (1, 2)]
        for i, p in enumerate(paths):
            Image.new('RGB', (300, 200), (90 + 60 * i, 120, 60)).save(p)
        ents = [vfs.entry_for(p) for p in paths]
        if wid == 'vector':
            from picsviewer.ui.vykres.dlg_vektor import VectorDialog
            d = VectorDialog(win, 'obrazek1.png', paths[0], load=lambda: Image.open(paths[0]).copy())
        elif wid == 'old_photos':
            from picsviewer.ui.fotky.dlg_oldphoto import OldPhotoDialog
            d = OldPhotoDialog(win, ents)
        elif wid == 'describe':
            from picsviewer.ui.dlg_popis import DescribeDialog
            d = DescribeDialog(win, ents)
        elif wid == 'ocr':
            from picsviewer.ui.cteni.dlg_ocr import OcrDialog
            d = win._ocr = OcrDialog(win, ents[:1])
        else:
            from picsviewer.ui.compare import CompareDialog
            d = CompareDialog(win, ents)
        d.show()
        d.activateWindow()
        pump(qapp, .2)
        opened.append(d)
        return d
    yield okno
    for d in opened:
        d.close()
    pump(qapp, .2)


def bound(d):
    """Všechny klávesy, které okno opravdu poslouchá: zkratky, tlačítka a položky nabídek."""
    out = [s.key() for s in d.findChildren(QShortcut)] + [b.shortcut() for b in d.findChildren(QAbstractButton)]
    out += [k for a in d.findChildren(QAction) for k in a.shortcuts()]
    return sorted(k.toString(QKeySequence.SequenceFormat.PortableText) for k in out if not k.isEmpty())


def test_tabulka_nema_kolize_a_zapis_je_platny():
    assert shortcuts.collisions() == []
    for wid, w in shortcuts.WINDOWS.items():
        for key in w.keys:
            for _only, seq in shortcuts.sequences(wid, key):
                assert QKeySequence(seq).toString(QKeySequence.SequenceFormat.PortableText) == seq, (wid, key, seq)


@pytest.mark.parametrize('wid', list(shortcuts.WINDOWS))
def test_okno_posloucha_prave_klavesy_z_tabulky(okna, wid):
    table = sorted(seq for key in shortcuts.WINDOWS[wid].keys for _only, seq in shortcuts.sequences(wid, key))
    assert bound(okna(wid)) == table


@pytest.mark.parametrize('wid', list(shortcuts.WINDOWS))
def test_f1_ukaze_klavesy_okna(okna, monkeypatch, wid):
    """F1 i tlačítko s otazníkem: přehled začne klávesami toho okna, po smazání filtru je v něm všechno."""
    seen = []

    def look(self):
        shown = [i for i in range(self.table.rowCount()) if not self.table.isRowHidden(i)]
        self.filter.clear()
        seen.append(({self.table.item(i, 0).text() for i in shown}, len(shown), sum(not self.table.isRowHidden(i) for i in range(self.table.rowCount()))))
    monkeypatch.setattr(dialogs.KeysHelp, 'exec', look)
    d = okna(wid)
    QTest.keyClick(d, Qt.Key.Key_F1)
    next(b for b in d.findChildren(QAbstractButton) if 'F1' in b.toolTip()).click()
    w = shortcuts.WINDOWS[wid]
    assert len(seen) == 2 and seen[0] == seen[1]
    assert seen[0][0] == {f'Okno {w.title}'} and seen[0][1] == len(w.keys) + len(w.own) and seen[0][2] > 150


def test_klavesa_prezije_novy_text_tlacitka(okna, monkeypatch):
    """Tlačítko Uložit zaškrtnuté mění text podle počtu fotek a Qt mu při tom zkratku smaže (Ctrl+S pak nic nedělalo)."""
    d = okna('old_photos')
    done = []
    d.save_btn.clicked.connect(lambda: done.append(1))
    monkeypatch.setattr(d, 'save', lambda *_a: None)
    for on in (True, False):
        d.save_btn.setText('Uložit 3 zaškrtnuté')
        d.save_btn.setEnabled(on)
        QTest.keyClick(d, Qt.Key.Key_S, CTRL)
    assert done == [1]


def test_vysvetlivky_ukazuji_klavesu(okna):
    d = okna('vector')
    assert d.btn_undo.toolTip().endswith('(Ctrl+Z)') and d.buttons['kota'].toolTip().endswith('(K)')
    d = okna('old_photos')
    assert d.btn_del.toolTip().endswith('(Del)') and d.save_btn.toolTip().endswith('(Ctrl+S)')


def test_hledani_funkci_najde_i_co_je_v_okne(win, monkeypatch):
    for text, wid in (('kóta', 'vector'), ('protáhnout', 'vector'), ('nakreslit rámeček', 'old_photos'), ('sporné slovo', 'ocr')):
        assert ('okno', wid) in [e[:2] for e in palette.search(text)][:3], text
    assert not any(e[0] == 'okno' for e in palette.search('výkres')[:3])                # celé okno se nabízí dřív než jeho kousky
    done = []
    monkeypatch.setattr(win, 'do', done.append)
    p = palette.Palette(win)
    p.edit.setText('kóta')
    assert p.current()[0] == 'okno' and 'v okně Výkres' in p.list.currentItem().text()
    win.qa['vector'].setEnabled(True)
    p.run_current()
    assert done == ['vector']


def press(widget, key, mods, vk, text=''):
    """Stisk klávesy tak, jak přijde ve Windows: i s kódem klávesy (VK)."""
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        QApplication.sendEvent(widget, QKeyEvent(kind, key, mods, 0, vk, 0, text))


def test_ctrl_a_cislice_na_ceske_klavesnici(qapp, win, okna, samples_dir, monkeypatch):
    """Horní řada tam místo 2 dává ě a místo 0 é. Qt samo by Ctrl+ě za Ctrl+2 nepovažovalo."""
    monkeypatch.setattr(keys, 'BY_CODE', True)
    went = []
    monkeypatch.setattr(win, 'go_favorite', went.append)
    press(win.browser.view(), E_HACEK, CTRL, 0x32)                                      # seznam souborů
    win.open_path(sorted(glob.glob(os.path.join(samples_dir, '*.png')))[0])
    pump(qapp, .3)
    asked = []
    monkeypatch.setattr(win, 'do', asked.append)
    for favs in ([('první', samples_dir)], []):                                         # klávesa +/1: bez oblíbené složky zvětšuje
        monkeypatch.setattr(win.s, 'favorites', lambda favs=favs: favs)
        press(win.viewer.view, Qt.Key.Key_Plus, CTRL, 0x31, '')
    assert went == [2, 1] and asked == ['zoom_in']
    monkeypatch.undo()
    monkeypatch.setattr(keys, 'BY_CODE', True)
    done = []
    for cls, name in ((VekCanvas, 'fit'), (FrameView, 'fit'), (ImageView, 'apply_fit')):
        monkeypatch.setattr(cls, name, lambda *_a, **_k: done.append(1))
    for wid, target, mods, text in (('vector', 'canvas', CTRL, ''), ('old_photos', 'view', CTRL, ''), ('compare', '', NONE, 'é')):
        d = okna(wid)
        done.clear()
        press(getattr(d, target) if target else d.panes[0].view, E_CARKA, mods, 0x30, text)
        assert done, wid
