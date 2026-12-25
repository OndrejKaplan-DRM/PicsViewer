"""Karta Texty v okně Výkres: čtení popisků přes OCR-boy (napodobenina), schvalování, ruční přepis, Zpět, zastavení a úklid."""
import json
import os
import sys
import time

import pytest
from conftest import pump
from kresby import plan
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from test_vektor_okno import Mys
from test_vektor_okno import otevri as _otevri

from picsviewer.core import ocrboy, vekcteni
from picsviewer.core.vekgeo import bbox, text_box, text_len
from picsviewer.ui.vykres.vekpaint import text_width

CMD = [sys.executable, os.path.join(os.path.dirname(__file__), 'fake_ocrboy.py')]
K = Qt.Key
NADPIS = 'Pudorys prizemi domu c. 1203 merene na miste 14. brezna'


otevri = _otevri                                                 # fixture okna Výkres


@pytest.fixture()
def okno(tmp_path, otevri):
    """Okno s půdorysem; popisky podle polohy: {text: číslo obrysu}."""
    folder = tmp_path / 'vykresy'
    folder.mkdir()
    plan()[0].hotovo().save(folder / 'plan.png')
    d = otevri(folder / 'plan.png')
    at = {cut: bbox(q[0]) for cut, q in d.texts.labels.items()}
    kde = {NADPIS: (260, 62), '4 400': (430, 150), '5 600': (930, 150), 'KUCHYN': (900, 560), '3 150': (140, 380), '2 050': (140, 690)}
    d.cisla = {t: min(at, key=lambda cut: abs(at[cut][0] - x) + abs(at[cut][1] - y)) for t, (x, y) in kde.items()}
    assert len(set(d.cisla.values())) == len(at) == 6
    return d


def listy(d, path, druhy=None):
    """Připraví, co na listech „přečte“ napodobenina; `druhy` = {text: co na něm vidí druhý motor}."""
    texty = {cut: t for t, cut in d.cisla.items()}
    pages, places = vekcteni.compose(d.canvas.d, vekcteni.waiting(d.canvas.d), d.pil)
    rows = [[[vekcteni.LEFT, p.y0, p.x1, p.y1, texty[p.cut], (druhy or {}).get(texty[p.cut], texty[p.cut])] for p in places if p.page == n]
            for n in range(len(pages))]
    path.write_text(json.dumps(rows), encoding='utf-8')
    return str(path)


def docti(app, p, limit=40):
    t = time.monotonic()
    while p.busy and time.monotonic() - t < limit:
        pump(app, .02)
    assert not p.busy


def napsane(d):
    return {s.text for s in d.canvas.d.shapes.values() if s.kind == 'text' and s.text}


def stavy(d):
    return {t: d.texts.state(cut) for t, cut in d.cisla.items()}


def test_shodna_cteni_se_zapisou_a_sporna_schvali_uzivatel(qapp, win, okno, tmp_path, monkeypatch):
    d, p = okno, okno.texts
    monkeypatch.setenv('FAKE_OCR_LISTY', listy(d, tmp_path / 'listy.json', {'KUCHYN': 'KUCHYŇ'}))
    d.btn_texts.click()
    assert d.tabs.currentWidget() is p and 'Nepřepsaných popisků: 6 z 6' == p.title.text()
    kroku = len(d.canvas.d.changes)
    videl = set()
    assert p.read(CMD)
    t = time.monotonic()
    while p.busy and time.monotonic() - t < 40:
        pump(qapp, .01)
        videl |= set(p.heard_of.values())
    assert not p.busy and {NADPIS, 'KUCHYŇ'} <= videl            # seznam se plnil už při čtení
    assert napsane(d) == set(d.cisla) - {'KUCHYN'}
    assert len(d.canvas.d.changes) == kroku + 1, 'samo zapsané texty vrací jedno Zpět'
    assert os.listdir(win.paths.temp) == []
    # sporný je vybraný, nabízí se druhé čtení
    assert p.cut == d.cisla['KUCHYN'] and p.field.toPlainText() == 'KUCHYN' and p.list.currentRow() == 0
    volby = [b for b in p.choices if not b.isHidden()]
    assert [b.text() for b in volby] == ['KUCHYŇ']
    volby[0].click()
    assert p.field.toPlainText() == 'KUCHYŇ' and 'KUCHYŇ' not in napsane(d)      # volba jen přepíše políčko
    QTest.keyClick(p.field, K.Key_Return)
    assert 'KUCHYŇ' in napsane(d) and stavy(d)['KUCHYN'] == 'schvaleny' and p.title.text() == 'Všechny popisky jsou vyřešené.'
    # Ctrl+Z v políčku, kde není co vracet, vrátí schválení
    QTest.keyClick(p.field, K.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert stavy(d)['KUCHYN'] == 'sporny' and p.cut == d.cisla['KUCHYN'] and p.field.toPlainText() == 'KUCHYN'
    d.canvas.undo()
    assert not napsane(d) and set(stavy(d).values()) == {'sporny'}
    p.approve_all({cut: p.text(cut) for cut in p.todo()})
    assert napsane(d) == set(d.cisla) and len(d.canvas.d.changes) == kroku + 1


def test_text_sedi_na_predloze_a_oprava_ho_znovu_srovna(okno):
    d, p = okno, okno.texts
    for t, cut in d.cisla.items():
        kde = bbox(p.labels[cut][0])
        p.select(cut)
        p.field.setPlainText('X')                                # nejdřív překlep, potom oprava
        p.approve()
        p.select(cut)
        p.field.setPlainText(t)
        p.approve()
        s = p.labels[cut][0]
        nyni = bbox(s)
        assert s.text == t and p.state(cut) == 'schvaleny'
        assert all(abs(a - b) < .5 * s.size for a, b in zip(kde, nyni)), (t, kde, nyni)
    s = p.labels[d.cisla['3 150']][0]
    x0, y0, x1, y1 = bbox(s)
    assert y1 - y0 > x1 - x0                                     # svislá kóta zůstala svislá


def test_rucni_prepis_bez_ocr(qapp, okno, monkeypatch):
    d, p = okno, okno.texts
    monkeypatch.setattr(ocrboy, 'find', lambda *_a: (None, 'OCR-boy se nenašel.'))
    d.btn_texts.click()
    p.btn_read.click()
    assert not p.busy and 'se nenašel' in p.info.text() and not p.btn_pick.isHidden()
    prvni = p.cut
    assert prvni == d.cisla[NADPIS]
    p.field.setPlainText('  Pudorys   prizemi ')
    QTest.keyClick(p.field, K.Key_Return)
    assert napsane(d) == {'Pudorys prizemi'} and p.cut != prvni and p.field.toPlainText() == ''
    QTest.keyClick(p.field, K.Key_Return)                        # prázdné políčko nic nezapíše, jen jde dál
    assert len(napsane(d)) == 1 and p.title.text() == 'Nepřepsaných popisků: 5 z 6'
    QTest.keyClick(p.field, K.Key_F3)
    QTest.keyClick(p.field, K.Key_F3, Qt.KeyboardModifier.ShiftModifier)
    assert p.cut in p.todo() and p.order.index(p.cut) == 2
    QTest.keyClick(p.field, K.Key_Up)
    ktery = p.cut
    p.btn_leave.click()
    assert p.state(ktery) == 'nechany' and len(p.todo()) == 4
    p.select(prvni)
    p.btn_leave.click()                                          # už přepsaný se vrátí na obrys z předlohy
    assert not napsane(d) and p.state(prvni) == 'nechany'
    p.leave_all()
    assert not p.todo() and set(stavy(d).values()) == {'nechany'}
    d.canvas.undo()
    assert napsane(d) == {'Pudorys prizemi'}


def test_klik_do_vykresu_vybere_popisek(okno):
    d, p, mys = okno, okno.texts, Mys(okno.canvas)
    d.btn_texts.click()
    d.canvas.fit()
    x0, y0, x1, y1 = bbox(p.labels[d.cisla['KUCHYN']][0])
    mys.click((x0 + x1) / 2, (y0 + y1) / 2)
    assert p.cut == d.cisla['KUCHYN'] and d.tabs.currentWidget() is p
    mys.click(260, 400)                                          # zeď: obyčejný tvar ukáže Vlastnosti
    assert d.canvas.sel and d.tabs.currentWidget() is d.props


def test_zastaveni_chyba_a_zavreni_po_sobe_uklidi(qapp, win, okno, tmp_path, monkeypatch):
    d, p = okno, okno.texts
    kroku = len(d.canvas.d.changes)
    monkeypatch.setenv('FAKE_OCR', 'chyba')
    assert p.read(CMD) and not p.read(CMD)                       # podruhé se nespustí
    docti(qapp, p)
    assert 'poškozený' in p.info.text() and os.listdir(win.paths.temp) == []
    monkeypatch.setattr(QMessageBox, 'question', lambda *_a: QMessageBox.StandardButton.Discard)
    monkeypatch.setenv('FAKE_OCR', 'pomalu')
    monkeypatch.setenv('FAKE_OCR_LISTY', listy(d, tmp_path / 'listy.json'))
    for konec in (p.cancel, d.retrace, d.close):
        assert p.read(CMD)
        t = time.monotonic()
        while len(p.heard_of) < 2 and time.monotonic() - t < 20:
            pump(qapp, .02)
        assert p.busy and p.now and p.bar.value() > 0
        konec()
        assert not p.busy and p.job is None and p.work is None
        t = time.monotonic()
        while d.job is not None and time.monotonic() - t < 60:
            pump(qapp, .02)
        assert os.listdir(win.paths.temp) == [] and not napsane(d)
    assert len(d.canvas.d.changes) <= kroku + 1                  # nejvýš nové rozpoznání


def test_sirka_textu_podle_tabulky(qapp):
    for t in (NADPIS, '19,32 m²', 'R1 470 Ω', 'Příliš žluťoučký kůň úpěl ďábelské ódy', 'WWW @ 100 %', '1\n2 050'):
        assert text_len(t) == pytest.approx(text_width(t, 1), rel=.04), t
    assert text_box.__doc__ and text_len('') > 0
