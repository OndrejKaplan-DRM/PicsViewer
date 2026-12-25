"""Každá cesta od upraveného obrázku: program se zeptá na ten správný, Uložit opravdu uloží a Zrušit nechá práci být.

Uložit jako tests/test_cesty_ven.py. Na 1.7.1 selže 18 z 24 zkoušek, s opravou `2026-12-25_oprava.patch` projdou.
"""
import os

import pytest
from conftest import pump
from PIL import Image
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QMessageBox

from picsviewer.core import fileops
from picsviewer.ui import dialogs

B = QMessageBox.StandardButton


def drop(win, path):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(path)])
    win.dropEvent(QDropEvent(QPointF(50, 50), Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier))


def vanished(win, d):
    """Soubor mezitím smazal jiný program a seznam se obnovil."""
    os.remove(d / 'A' / 'a1.png')
    win.refresh(quiet=True)
    win.do('next')


# co uživatel udělá, a který obrázek má být potom otevřený (None = okno už obrázek nemá ukazovat, nebo na tom nezáleží)
WAYS = {
    'dalsi': (lambda w, d: w.do('next'), 'a2.png'),
    'zpet_do_seznamu': (lambda w, d: w.do('back_to_list'), None),
    'zavrit_okno': (lambda w, d: w.close(), None),
    'dvojklik_v_pruzkumniku': (lambda w, d: w.open_path(str(d / 'B' / 'b1.png')), 'b1.png'),
    'dvojklik_ve_stejne_slozce': (lambda w, d: w.open_path(str(d / 'A' / 'a2.png')), 'a2.png'),
    'pretazeni_souboru': (lambda w, d: drop(w, str(d / 'B' / 'b1.png')), 'b1.png'),
    'pretazeni_slozky_a_navrat': (lambda w, d: (drop(w, str(d / 'B')), w.do('back_to_list')), None),
    'dalsi_slozka': (lambda w, d: w.do('next_folder'), 'b1.png'),
    'soubor_nekdo_smazal': (vanished, 'a2.png'),
    'prejmenovani_a_dalsi': (lambda w, d: (w.do('rename'), w.do('next')), 'a2.png'),
    'presun_jinam': (lambda w, d: w.do('move_to'), None),
    'vraceni_starsi_zmeny': (lambda w, d: (w._journal_step(True), w.do('next')), 'a2.png'),
}


@pytest.mark.parametrize('answer', ['ulozit', 'zrusit'])
@pytest.mark.parametrize('way', WAYS)
def test_uprava_se_neztrati(win, qapp, tmp_path, monkeypatch, way, answer):
    for name in ('A/a1.png', 'A/a2.png', 'B/b1.png'):
        os.makedirs(tmp_path / name[0], exist_ok=True)
        Image.new('RGB', (80, 60), 'white').save(tmp_path / name)
    with win.rec('Nová složka') as rec:
        fileops.new_folder(str(tmp_path), 'C', rec)
    asked = []
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: asked.append(a[2]) or (B.Save if answer == 'ulozit' else B.Cancel))
    monkeypatch.setattr(dialogs, 'ask_name', lambda *a, **k: ('a1x.png', True))
    monkeypatch.setattr(dialogs, 'ask_target', lambda *a, **k: str(tmp_path / 'C'))
    win.open_path(str(tmp_path / 'A' / 'a1.png'))
    pump(qapp, 0.4)
    win.do('negative')                                     # z bílé je černá
    step, target = WAYS[way]
    step(win, tmp_path)
    pump(qapp, 0.4)
    assert len(asked) == 1 and ('„a1.png“' in asked[0] or '„a1x.png“' in asked[0]), asked
    saved = [os.path.join(r, f) for r, _d, fs in os.walk(tmp_path / 'A') for f in fs if '_v02.0' in f]
    if answer == 'zrusit':
        assert win.viewer.modified and win.viewer.cur.convert('RGB').getpixel((5, 5)) == (0, 0, 0) and not saved
        return
    assert len(saved) == 1
    with Image.open(saved[0]) as im:
        assert im.convert('RGB').getpixel((5, 5)) == (0, 0, 0)
    assert target is None or win.viewer.current_entry().name == target
