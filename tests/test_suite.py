"""Řada Boy: popis nastroj.json, hledání sourozenců a jejich spuštění (dohoda v PDF-boy docs/SADA_BOY.md)."""
import json
import os
import sys
import time

import pytest

from picsviewer.core import formatdb, suite


@pytest.fixture
def boy(tmp_path, monkeypatch):
    """Společná složka; boy(složka, popis nebo None, spustitelné soubory) přidá program."""
    root = tmp_path / 'Boy'
    root.mkdir()
    monkeypatch.setenv('PICSVIEWER_SADA', str(root))
    suite._found.clear()

    def add(folder, manifest=None, *files):
        d = root / folder
        d.mkdir(parents=True)
        for f in files:
            (d / f).write_bytes(b'')
        if manifest is not None:
            (d / 'nastroj.json').write_text(manifest if isinstance(manifest, str) else json.dumps(manifest), encoding='utf-8')
        suite._found.clear()
        return d
    add.root = root
    return add


PDF = {'sada': 1, 'id': 'pdf-boy', 'nazev': 'PDF-boy', 'verze': '0.16.2', 'okno': 'PDFboy.exe', 'cli': 'PDFboy-cli.exe', 'budouci': [1],
       'slovesa': [{'id': 'otevrit', 'popis': 'Otevřít a prohlížet', 'pripony': ['.pdf', 'PNG'], 'okno': True, 'argumenty': ['{soubor}']},
                   {'id': 'sloucit', 'popis': 'Sloučit do jednoho PDF', 'pripony': ['.pdf', '.png'], 'okno': True, 'min': 2,
                    'argumenty': ['--sloucit', '{soubory}']},
                   {'id': 'ocr', 'popis': 'Kopie bez okna', 'pripony': ['.pdf'], 'argumenty': ['ocr', '{soubor}']}]}


def labels(name, count=1):
    return [(t.label(v), png) for t, v, png in suite.offers(name, count)]


def test_popis_sourozence(boy):
    d = boy('PDFboy', PDF, 'PDFboy.exe', 'PDFboy-cli.exe')
    t, = suite.tools()
    assert (t.id, t.version, t.folder, t.problem) == ('pdf-boy', '0.16.2', str(d), '')
    assert labels('Sken.PDF') == [('PDF-boy – otevřít a prohlížet', False)]        # sloveso bez okna v nabídce není
    assert labels('a.png', 3) == [('PDF-boy – otevřít a prohlížet', False), ('PDF-boy – sloučit do jednoho PDF', False)]
    _, merge = t.verbs[:2]
    assert suite.command(t, merge, ['a.png', 'b.pdf']) == [str(d / 'PDFboy.exe'), '--sloucit', 'a.png', 'b.pdf']


def test_bez_popisu_podle_programu(boy):
    boy('PaintBoy', None, 'PaintBoy.exe')
    boy('OCRboy-win64/OCRboy', None, 'OCRboy.exe', 'OCRboy-cli.exe')               # rozbaleno Průzkumníkem o složku níž
    boy('Fotky', None, 'neco.exe')
    assert [t.id for t in suite.tools()] == ['ocr-boy', 'paint-boy']
    assert labels('foto.jpg') == [('OCR-boy – přečíst text ze skenu a fotky', False), ('Paint-Boy – upravit obrázek', False)]


def test_format_ktery_program_necte_se_preda_jako_png(boy):
    boy('PaintBoy', None, 'PaintBoy.exe')
    boy('PDFboy', {'id': 'pdf-boy', 'okno': 'PDFboy.exe', 'prijima': ['.pdf']}, 'PDFboy.exe')
    assert labels('foto.heic') == [('Paint-Boy – upravit obrázek', True)]


@pytest.mark.parametrize('text', ['', '{', '[]', '{"id": 5}', '{"nazev": "x"}', '[' * 100000],
                         ids=['prazdny', 'neuplny', 'pole', 'cislo', 'bez_id', 'hluboky'])   # jméno testu jde do prostředí
def test_poskozeny_popis_nabidku_nerozbije(boy, text):
    boy('PDFboy', text, 'PDFboy.exe')
    t, = suite.tools()
    assert t.id == 'pdf-boy' and not t.described and not t.problem                 # pozná se podle programu


def test_popis_nesmi_ukazovat_jinam(boy, tmp_path):
    (tmp_path / 'jiny.exe').write_bytes(b'')
    for i, exe in enumerate(('../../jiny.exe', '..\\..\\jiny.exe', str(tmp_path / 'jiny.exe'), '..')):
        boy(f'Boy{i}', {'id': f'x{i}', 'okno': exe, 'slovesa': []})
    assert len(suite.tools()) == 4 and all(t.problem and not t.exe for t in suite.tools())
    assert suite.offers('a.png') == []


def test_novejsi_tvar_popisu(boy):
    boy('PDFboy', {**PDF, 'sada': 2}, 'PDFboy.exe')
    t, = suite.tools()
    assert 'novější' in t.problem and suite.offers('a.pdf') == [] and suite.find('pdf-boy') is None
    assert t.problem in suite.report()


def test_popsany_ma_prednost_a_sebe_nenabizi(boy, monkeypatch):
    boy('Boy A', None, 'PDFboy.exe')
    d = boy('Boy B', PDF, 'PDFboy.exe')
    boy('Pics', suite.own_manifest(), 'PicsViewer.exe')
    assert [(t.id, t.folder) for t in suite.tools()] == [('pdf-boy', str(d))]


def test_vlastni_popis(boy):
    d = boy('PicsViewer', None, 'PicsViewer.exe')
    suite.write_manifest(str(d))
    t = suite.read_manifest(str(d))
    assert t.id == 'picsviewer' and t.version and t.exe and not t.problem
    assert [v.id for v in t.verbs] == ['otevrit', 'vykres', 'fotky'] and all(v.window for v in t.verbs)
    assert set(t.verbs[0].exts) == {e.lower() for e in formatdb.known_exts()} and '.jpg' in t.verbs[1].exts


def test_spusteni_je_samostatne(boy, tmp_path):
    out = tmp_path / 's čím.txt'
    d = boy('Nase')
    tool = suite.Tool('x', 'X', str(d), exe=sys.executable)
    verb = suite.Verb('v', 'V', args=['-c', f'import sys, os; open({str(out)!r}, "w", encoding="utf-8").write(os.getcwd() + "|" + sys.argv[1])', '{soubor}'])
    suite.launch(tool, verb, [str(tmp_path / 'Žluťoučký kůň.png'), 'druhy.png'])
    end = time.monotonic() + 20
    while time.monotonic() < end and not (out.exists() and '|' in out.read_text(encoding='utf-8')):
        time.sleep(.05)
    cwd, _, name = out.read_text(encoding='utf-8').partition('|')
    assert os.path.realpath(cwd) == os.path.realpath(d) and name == str(tmp_path / 'Žluťoučký kůň.png')
