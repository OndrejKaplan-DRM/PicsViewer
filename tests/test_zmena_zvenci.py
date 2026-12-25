"""Uložení přes originál: cizí práci v souboru nepřepíše bez otázky a při plném disku nic nezmizí.

Uložit jako tests/test_zmena_zvenci.py. Na 1.7.1 selžou 4 ze 7 zkoušek, s opravou `2026-12-25_oprava.patch` projdou.
"""
import os

import pytest
from conftest import pump
from PIL import Image
from PySide6.QtWidgets import QMessageBox

from picsviewer.core import safeio, xmpmeta

AUTHOR = 'Jiří Žák'


def read(p):
    with open(p, 'rb') as fh:
        return fh.read()


def photo(p, color, author=''):
    im = Image.effect_noise((160, 120), 60).convert('RGB') if color is None else Image.new('RGB', (160, 120), color)
    ex = Image.Exif()
    if author:
        ex[0x013B] = author.encode()
    im.save(p, exif=ex.tobytes())
    return read(p)


def center(p):
    with Image.open(p) as im:
        return im.convert('RGB').getpixel((80, 60))


@pytest.fixture()
def edited(win, qapp, tmp_path):
    """Okno, které ukládá přes originál, a v něm fotka s jednou neuloženou úpravou (z bílé je černá)."""
    p = str(tmp_path / 'a.png')
    photo(p, 'white')
    win.s.set('files.save_mode', 'overwrite')
    win.open_path(p)
    pump(qapp, 0.8)
    win.do('negative')
    assert win.viewer.modified
    return p


@pytest.fixture()
def answer(monkeypatch):
    """Odpovědi na otázky: `answer.pick` je začátek popisku tlačítka; `answer.asked` jsou titulky oken."""
    class Answer:
        pick, asked = None, []

    def exec_(box):
        Answer.asked.append(box.windowTitle())
        if Answer.pick is None:
            pytest.fail(f'zbytečná otázka: {box.windowTitle()}: {box.text()}')
        return 0
    Answer.asked = []
    monkeypatch.setattr(QMessageBox, 'exec', exec_)
    monkeypatch.setattr(QMessageBox, 'clickedButton', lambda box: next(b for b in box.buttons() if b.text().startswith(Answer.pick)))
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: pytest.fail(f'zbytečná otázka: {a[2]}'))
    return Answer


@pytest.mark.parametrize('pick', ['Uložit jako', 'Přepsat', 'Zrušit'])
def test_cizi_verze_se_neprepise_bez_otazky(win, qapp, tmp_path, edited, answer, pick):
    answer.pick = pick
    foreign = photo(edited, (0, 0, 200))
    win.do('save')
    pump(qapp, 0.6)
    assert answer.asked == ['Soubor se mezitím změnil']
    new = str(tmp_path / 'a_v02.0.png')
    if pick == 'Přepsat':
        assert center(edited) == (0, 0, 0) and not win.viewer.modified
        win.do('undo')
        pump(qapp, 0.4)
    else:
        assert win.viewer.modified == (pick == 'Zrušit')
    assert read(edited) == foreign
    assert os.path.exists(new) == (pick == 'Uložit jako') and (pick != 'Uložit jako' or center(new) == (0, 0, 0))


def test_bez_cizi_zmeny_se_nepta(win, qapp, edited, answer):
    for color in ((0, 0, 0), (255, 255, 255)):
        win.do('save')
        pump(qapp, 0.6)
        assert center(edited) == color and not win.viewer.modified
        win.do('negative')


def test_hodnoceni_z_vlastniho_okna_neni_cizi_zmena(win, qapp, edited, answer):
    """Hvězdičky zapsané během úprav soubor na disku změní, ale jen údaje: neptat se a po uložení je mít pořád."""
    win._apply_tags([win.viewer.current_entry()], 'Hodnocení', rating=4)
    win.do('save')
    pump(qapp, 0.6)
    assert center(edited) == (0, 0, 0) and xmpmeta.read(edited).rating == 4


def test_udaje_zapsane_jinym_programem_zustanou(win, qapp, edited, answer):
    """Jiný program doplnil autora a obraz nechal být: uložení ho nesmí zahodit."""
    photo(edited, 'white', author=AUTHOR)
    win.do('save')
    pump(qapp, 0.6)
    with Image.open(edited) as im:
        assert center(edited) == (0, 0, 0) and str(im.getexif().get(0x013B, '')).encode('latin-1').decode() == AUTHOR


def test_plny_disk_necha_original_i_upravu(win, edited, tmp_path, monkeypatch):
    before, told = read(edited), []

    def full(*_a, **_k):
        raise OSError(28, 'Na disku není místo')
    monkeypatch.setattr(safeio, 'replace', full)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a, **k: told.append(a[2]))
    win.do('save')
    monkeypatch.undo()
    assert 'není místo' in told[0] and read(edited) == before and win.viewer.modified
    assert not [f for f in os.listdir(tmp_path) if 'pvtmp' in f]
