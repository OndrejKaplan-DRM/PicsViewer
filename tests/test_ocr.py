"""Čtení textu přes OCR-boy (napodobenina CLI): průběh, kontrola sporných slov, výstupy, víc souborů, návrat k uloženému."""
import json
import os
import sys
import time
import zipfile

import pytest
from PIL import Image
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMessageBox

from conftest import pump
from picsviewer.core import ocrboy, ocrexport, ocrmodel, vfs
from picsviewer.ui import thumbloader
from picsviewer.ui.cteni import ocrjob

FAKE = os.path.join(os.path.dirname(__file__), 'fake_ocrboy.py')
CMD = [sys.executable, FAKE]


def _scan(tmp_path, name='sken.png', pages=1):
    p = tmp_path / name
    ims = [Image.new('RGB', (400, 130), c) for c in ('white', '#eeeeff', '#ffeeee')[:pages]]
    ims[0].save(p, **({'save_all': True, 'append_images': ims[1:]} if pages > 1 else {}))
    return str(p)


def _wait(qapp, cond, sec=20):
    t = time.time()
    while time.time() - t < sec and not cond():
        pump(qapp, 0.03)
    return cond()


def _dialog(win, *paths, **kw):
    from picsviewer.ui.cteni.dlg_ocr import OcrDialog
    d = win._ocr = OcrDialog(win, [vfs.entry_for(p) for p in paths], **kw)
    d.show()
    return d


@pytest.fixture()
def read(qapp, win, tmp_path):
    """Okno s přečteným skenem; na konci se zavře bez uložení."""
    d = _dialog(win, _scan(tmp_path))
    assert d.start(CMD)
    assert _wait(qapp, lambda: d.job.state == 'hotovo')
    yield d
    if win._ocr is d:
        for j in d.jobs:
            j.dirty = False
        d.close()


# ---------- hledání programu a smlouva ----------
def test_find_manifest(tmp_path, monkeypatch):
    d = tmp_path / 'OCRboy'
    d.mkdir()
    (d / 'cli.py').write_text('print(1)')
    (d / 'nastroj.json').write_text(json.dumps({'id': 'ocr-boy', 'smlouva': 1, 'cli': 'cli.py', 'verze': '0.7.0'}))
    ocrboy.reset()
    cmd, src = ocrboy.find(str(d))
    assert cmd[0] == sys.executable and cmd[1].endswith('cli.py') and src == 'Nastavení'
    prog, args = ocrboy.command(cmd, 'a.png', 'm.json', 'plny')
    assert prog == sys.executable and args[-4:] == ['--proces', 'm.json', '--profil', 'plny']
    (d / 'nastroj.json').write_text(json.dumps({'id': 'ocr-boy', 'smlouva': 2, 'cli': 'cli.py'}))
    ocrboy.reset()
    monkeypatch.setenv('PICSVIEWER_OCRBOY', '')
    monkeypatch.setenv('PICSVIEWER_SADA', '')
    monkeypatch.setattr(ocrboy.shutil, 'which', lambda n: None)
    cmd, _why = ocrboy._find(str(d))
    assert cmd is None or cmd[1:3] == ['-m', 'ocrboy.cli']      # neznámá verze smlouvy se nepoužije


def test_find_sibling(tmp_path, monkeypatch):
    d = tmp_path / 'Boy' / 'OCRboy'
    d.mkdir(parents=True)
    (d / 'OCRboy-cli.exe').write_bytes(b'')
    (d / 'nastroj.json').write_text(json.dumps({'id': 'ocr-boy', 'smlouva': 1, 'cli': 'OCRboy-cli.exe', 'verze': '0.9.4'}))
    monkeypatch.setenv('PICSVIEWER_SADA', str(tmp_path / 'Boy'))
    monkeypatch.setenv('PICSVIEWER_OCRBOY', '')
    ocrboy.suite._found.clear()
    assert ocrboy._find('') == ([str(d / 'OCRboy-cli.exe'), '__verze__=0.9.4'], str(d))


def test_parse_line():
    assert ocrboy.parse_line('… ladicí výpis') is None
    assert ocrboy.parse_line('{"krok": "hotovo"}')['krok'] == 'hotovo'


def test_model_without_full_part(tmp_path):
    """Starší OCR-boy bez rozvržení: slova, sporná místa i měřítko fungují, jen bez tabulek a návrhů."""
    m = tmp_path / 'm.json'
    m.write_text(json.dumps({'smlouva': 1, 'pdf': {'strany': [{'strana': 1, 'rozmer': [100, 50], 'radky': [{'slova': [
        {'text': 'Dobrý', 'box': [0, 0, 10, 5], 'stav': 'ok'}, {'text': 'den', 'box': [12, 0, 20, 5], 'stav': 'nejiste'}]}]}]}}))
    pages = ocrmodel.load(str(m))
    assert ocrexport.txt(pages) == 'Dobrý [?den]\n'
    assert ocrexport.txt(pages, {'1:0:1': {'text': 'deň'}}) == 'Dobrý deň\n'
    assert pages[0].scale(200) == 2.0 and len(ocrmodel.disputed(pages)) == 1
    m.write_text(json.dumps({'smlouva': 9, 'pdf': {'strany': []}}))
    with pytest.raises(ocrboy.OcrError, match='verzi 9'):
        ocrmodel.load(str(m))


# ---------- kontrola a výstupy ----------
def test_review_like_find_replace(qapp, read):
    d, r = read, read.review
    assert d.stack.currentWidget() is r and [w.text for w in r.disp] == ['l2', '|', 'Kč']
    assert d.canvas.k == pytest.approx(96 / 72)                 # měřítko z rozlišení obrázku, ne z odhadu `rozmer`
    assert r.word.text == 'l2' and r.edit.text() == 'l2'
    assert [b.text() for b in r.sugs if not b.isHidden()] == ['12']      # druhý motor viděl 1
    r.sugs[0].click()
    r.approve()                                                 # oprava a skok na další
    assert d.job.fixes['1:0:2']['text'] == '12' and r.word.text == '|'
    assert r.sugs[0].text() == 'vynechat'
    r.sugs[0].click()
    r.approve()
    assert r.word.text == 'Kč'
    r.approve()                                                 # rukopis schválený beze změny
    assert d.job.left() == 0 and 'zkontrolováno' in r.lbl_left.text()
    r.pick('1:1:0')                                             # jisté slovo jde opravit také
    r.edit.setText('Zboží')
    r.approve()
    text = r.text.toPlainText()
    assert 'Faktura číslo 12' in text and 'Zboží' in text and '|' not in text.replace(' | ', ' ')
    r.copy_text()
    assert '[?' not in QApplication.clipboard().text() and 'Zboží' in QApplication.clipboard().text()
    r.pick('1:1:0')
    r.unapprove()
    assert '1:1:0' not in d.job.fixes and r.edit.text() == 'Položka'


def _page(*words):
    """Strana z modelu OCR-boye: (text, stav, jistota, důvody, návrhy – nebo text přečtený před opravou)."""
    ws = [{'text': t, 'box': [40 * i, 10, 40 * i + 30, 20], 'stav': st, 'jistota': c, **({'proc': why} if why else {}), 
           **({'precteno' if isinstance(h, str) else 'navrhy': h} if h else {})}
          for i, (t, st, c, why, h) in enumerate(words)]
    return ocrmodel.Page({'strana': 1, 'rozmer': [600, 800], 'radky': [{'box': [0, 0, 600, 30], 'velikost': 10, 'slova': ws}]})


def test_navrhy_a_duvody_z_ocrboye(tmp_path):
    """OCR-boy od 0.12 posílá, co na papíře nejspíš stálo, a od 0.13 i slova jen s nízkou jistotou, bez dalšího důvodu."""
    czech = '„plnení“ v češtině nebývá, nejbližší slovo je „plnění“'
    p = _page(('plnení', 'nejiste', .7, [czech], ['plnění', 'plném', 'plení', 'pojení']), ('Pivo', 'nejiste', .884, [], []),
              ('Kozel', 'ok', .97, [], []), ('Novák', 'rukou', .5, [], []), ('|', 'nejiste', .4, [], ['I']), ('nic', 'nejiste', 1.0, [], []))
    w = p.words()
    assert p.variants(w[0]) == ['plnění', 'plném', 'plení', 'pojení'] and w[0].reasons() == [czech]
    assert p.variants(w[1]) == [] and w[1].reasons() == ['OCR-boy si tímhle čtením není jistý (jistota 88 %)']
    assert w[2].reasons() == [] and w[3].reasons() == [] and p.variants(w[4]) == ['', 'I']
    assert w[5].reasons() == ['OCR-boy si tímhle čtením není jistý']            # číslo, které nic neříká, se neukáže
    text = ocrexport.report('sken.png', [p], {}, 'plny')
    assert f'„plnení“ (nejisté), nejspíš „plnění“ – {czech}' in text and '„Pivo“ (nejisté) – OCR-boy si' in text


def test_slovo_ktere_ocrboy_sam_opravil(tmp_path):
    """OCR-boy od 0.16 zkomolené slovo rovnou přepíše a pošle, co přečetl. Původní čtení se musí nabídnout a nesmí se ztratit ani ve zprávě."""
    why = 'motory četly „majelek“, v češtině i na papíře sedí líp „majetek“'
    p = _page(('majetek', 'nejiste', .93, ['„t“: četl jen jeden motor', why], 'majelek'), ('pracoviště', 'nejiste', .95, [], 'praco viště'))
    a, b = p.words()
    assert a.disputed and p.variants(a) == ['majelek'] and p.variants(b) == ['praco viště']
    assert a.reasons() == ['OCR-boy tu přečetl „majelek“ a podle češtiny a předlohy to sám opravil', '„t“: četl jen jeden motor']
    p._chars[a.key] = [{'c': c} for c in 'majetek']                # v podrobnostech už je oprava; motory ale četly něco jiného
    assert p.motors(a) == ('majelek', 'majelek')
    text = ocrexport.report('sken.png', [p], {a.key: {'text': 'majetek', 'puvodni': 'majetek'}}, 'plny')
    assert '„majelek“ → „majetek“\n' in text and '„praco viště“ → „pracoviště“ (neschváleno)' in text


def test_navrh_jde_schvalit_kliknutim(qapp, read):
    d, r = read, read.review
    w = r.word
    w.hints, w.why = ['1.2', '12', '42'], []
    r.select(w)
    assert [b.text() for b in r.sugs if not b.isHidden()] == ['1.2', '12', '42']   # návrhy první, totéž čtení motoru se neopakuje
    assert r.why.text() == 'Proč: OCR-boy si tímhle čtením není jistý (jistota 40 %)'
    r.sugs[0].click()
    r.approve()
    assert d.job.fixes[w.key]['text'] == '1.2'


def test_preview_keeps_table_rows_together(qapp, read):
    """Řádek tabulky se v náhledu nezalomí a druhý sloupec začíná ve všech řádcích na stejném místě."""
    from picsviewer.ui.cteni.ocrreview import align_tables
    edit = read.review.text
    edit.setPlainText('Nadpis\n' + 'slovo ' * 60 + '\nPoložka velmi dlouhého jména\tCena [Kč]\tDPH\nPapír\t1 250,00\t21 %\n\nkonec')
    align_tables(edit)
    pump(qapp, .05)
    doc = edit.document()
    b = [doc.findBlockByNumber(i) for i in range(doc.blockCount())]
    edit.document().documentLayout().documentSize()
    assert b[1].layout().lineCount() > 1 and b[2].layout().lineCount() == b[3].layout().lineCount() == 1
    kde = [q.layout().lineAt(0).cursorToX(q.text().index('\t') + 1)[0] for q in b[2:4]]
    assert abs(kde[0] - kde[1]) < 1 and kde[0] > edit.fontMetrics().horizontalAdvance('Položka velmi dlouhého jména')


def test_keys_and_click(qapp, read):
    d, r = read, read.review
    r.step(1)
    assert r.word.text == '|'
    r.step(-1)
    assert r.word.text == 'l2'
    box = d.job.pages[0].by_key['1:3:1'].box
    hit = d.canvas._hit(QPointF(d.canvas.rect_of(box).center()))
    assert hit == '1:3:1'
    d.canvas.picked.emit(hit)
    assert r.word.text == 'Kč'


def test_approve_same_on_all_pages(qapp, win, tmp_path):
    d = _dialog(win, _scan(tmp_path, 'dve.tif', 2))
    d.start(CMD)
    assert _wait(qapp, lambda: d.job.state == 'hotovo')
    r = d.review
    assert len(d.job.pages) == 2 and len(r.disp) == 6 and r.btn_pn.isEnabled()
    r.edit.setText('12')
    r.approve_same()
    assert {k for k in d.job.fixes} == {'1:0:2', '2:0:2'}
    r.pick('2:3:1')                                             # slovo na druhé straně přepne stranu i obraz
    assert r.page_no == 2 and d.canvas.img.pixelColor(200, 5).blue() == 255
    d.job.dirty = False
    d.close()


def test_save_undo_and_resume(qapp, win, read, tmp_path):
    d, r = read, read.review
    src = d.job.src
    before = open(src, 'rb').read()
    r.edit.setText('12')
    r.approve()
    out = d.save()
    assert os.path.relpath(out, os.path.dirname(src)).replace(os.sep, '/') == '_PicsViewer/_output/sken_text'
    assert sorted(os.listdir(out)) == ['data', 'sken.docx', 'sken.txt', 'sken.xlsx', 'sken_zprava.txt']
    assert not d.job.dirty and '2' in d.status.text()
    txt = open(os.path.join(out, 'sken.txt'), encoding='utf-8-sig').read()
    assert 'číslo 12' in txt and '[?Kč' in txt
    assert '„l2“ → „12“' in open(os.path.join(out, 'sken_zprava.txt'), encoding='utf-8-sig').read()
    r.approve()
    assert d.save() == out                                      # totéž čtení se ukládá do své složky…
    win.do('undo')                                              # …a předchozí podobu vrátí Zpět
    pump(qapp, 0.2)
    assert '[?' in open(os.path.join(out, 'sken.txt'), encoding='utf-8-sig').read()
    d.close()
    assert win._ocr is None and open(src, 'rb').read() == before
    win.open_path(src)
    pump(qapp, 0.3)
    d2 = win.act_ocr()
    assert d2.job.state == 'ceka' and not d2.btn_resume.isHidden() and 'už je přečtený' in d2.livep.title.text()
    d2.resume()
    assert d2.job.state == 'hotovo' and d2.job.fixes['1:0:2']['text'] == '12' and d2.job.saved_to == out
    d2.close()


def test_docx_xlsx_content(qapp, read, tmp_path):
    pages, fixes = read.job.pages, {'1:0:2': {'text': '12'}}
    n = ocrexport.docx(str(tmp_path / 'a.docx'), pages, fixes)
    z = zipfile.ZipFile(tmp_path / 'a.docx')
    doc, com = z.read('word/document.xml').decode(), z.read('word/comments.xml').decode()
    assert n == 2 and doc.count('w:commentReference') == 2 and com.count('<w:comment ') == 2
    assert '<w:tbl>' in doc and 'Papír' in doc and '>12<' in doc
    ocrexport.xlsx(str(tmp_path / 'a.xlsx'), pages, fixes)
    z = zipfile.ZipFile(tmp_path / 'a.xlsx')
    sheet = z.read('xl/worksheets/sheet1.xml').decode()
    assert '<v>1250' in sheet                                   # číslo je v Excelu číslo, ne text
    pytest.importorskip('docx', reason='kontrola cizí knihovnou jen tam, kde je')
    import docx
    assert len(docx.Document(str(tmp_path / 'a.docx')).tables) == 1


# ---------- průběh, chyby, víc souborů ----------
def test_live_states(qapp, win, tmp_path, monkeypatch):
    monkeypatch.setenv('FAKE_OCR', 'pomalu')
    d = _dialog(win, _scan(tmp_path))
    d.start(CMD)
    j = d.job
    assert _wait(qapp, lambda: j.now == 1)                      # první řádek přečtený, kurzor stojí na druhém
    assert j.lstate[0] == ocrjob.CTENO and j.lstate[1] == ocrjob.CTE and j.lstate[3] == ocrjob.CEKA
    assert d.stack.currentWidget() is d.livep and _wait(qapp, lambda: d.canvas.img is not None)
    im = d.canvas.grab().toImage()
    red = sum(1 for x in range(0, im.width(), 2) for y in range(0, im.height(), 2)
              if im.pixelColor(x, y).red() > 200 and im.pixelColor(x, y).green() < 60)
    assert red > 20                                             # červený rámeček je vidět
    d.stop()
    assert j.state == 'zruseno' and not j.run.running()
    d.close()
    assert not os.path.exists(d.root)


def test_error_and_second_reading(qapp, win, tmp_path, monkeypatch):
    monkeypatch.setenv('FAKE_OCR', 'chyba')
    d = _dialog(win, _scan(tmp_path))
    d.start(CMD)
    assert _wait(qapp, lambda: d.job.state == 'chyba') and 'poškozený' in d.livep.title.text()
    monkeypatch.setenv('FAKE_OCR', 'znovu')
    d.start(CMD)
    assert _wait(qapp, lambda: d.job.state == 'hotovo')
    assert any(kind == 'znovu' for _t, _s, kind in d.job.log)
    d.job.dirty = False
    d.close()


def test_missing_program_offers_choice(qapp, win, tmp_path, monkeypatch):
    monkeypatch.setattr(ocrboy, 'find', lambda _c='': (None, 'OCR-boy nebyl nalezen.'))
    d = _dialog(win, _scan(tmp_path))
    assert not d.start() and not d.livep.pick.isHidden() and 'nebyl nalezen' in d.livep.title.text()
    d.close()


def test_more_files_one_after_another(qapp, win, tmp_path):
    d = _dialog(win, _scan(tmp_path, 'a.png'), _scan(tmp_path, 'b.png'))
    d.start(CMD)
    assert _wait(qapp, lambda: all(j.state == 'hotovo' for j in d.jobs))
    assert not d.files.isHidden() and 'ke kontrole 3' in d.files.itemText(1)
    d.files.setCurrentIndex(1)
    assert d.job is d.jobs[1] and d.review.job is d.jobs[1]
    for j in d.jobs:
        j.dirty = False
    d.close()


def test_close_asks_about_unsaved(qapp, win, read, monkeypatch):
    B = QMessageBox.StandardButton
    answers = [B.Cancel, B.Save]
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: answers.pop(0))
    assert not win.close() and win._ocr is read                 # Zrušit: okno i program zůstanou otevřené
    out = read.job.out_base()
    read.close()
    assert win._ocr is None and os.path.isfile(os.path.join(out, 'sken.docx'))


def test_reads_edited_image_and_selection(qapp, win, tmp_path):
    from PySide6.QtCore import QRect
    src = _scan(tmp_path)
    win.open_path(src)
    assert _wait(qapp, lambda: win.mode == 'viewer' and win.viewer.can_edit())
    win.viewer.view.sel = QRect(10, 10, 200, 60)
    d = win.act_ocr(run=False)
    assert d.job.image.size == (200, 60) and 'výřez' in d.job.label
    d.start(CMD)
    assert _wait(qapp, lambda: d.job.state == 'hotovo')
    assert d.canvas.img.width() == 200
    d.job.dirty = False
    d.close()


@pytest.mark.parametrize('deg, zpet', [(90, 270), (180, 180), (270, 90)])
def test_sideways_page_is_reviewed_upright(qapp, tmp_path, deg, zpet):
    """Dokument naskenovaný na bok: čtení ho otočí o `deg`, rámečky jsou v předloze, při kontrole má být rovně i s nimi."""
    rovne = Image.new('L', (400, 300), 0)
    rovne.paste(255, (40, 60, 140, 90))
    lezi = rovne.transpose(ocrjob.TURNS[zpet])
    lezi.save(tmp_path / 'lezi.png')
    word = {'text': 'Faktura', 'box': [v * 72 / 96 for v in lezi.getbbox()]}
    job = ocrjob.OcrJob(None, vfs.entry_for(str(tmp_path / 'lezi.png')), str(tmp_path / 'prace'))
    # `otoceni` je první odhad OCR-boye a umí být o 180° vedle, skutečné otočení je v krocích úprav
    for odhad, kroky in ((deg, []), ((deg + 180) % 360, [{'k': 'scale', 's': 2}, {'k': 'rot90', 'deg': deg}])):
        full = {'prep': {'body': {'dpi': 96}, 'geom': kroky}}
        job._full, job.pages = {}, [ocrmodel.Page({'strana': 1, 'otoceni': odhad, 'radky': [{'slova': [word]}]}, full)]
        im, k = job.page_image(1)
        assert im.size == rovne.size and im.convert('L').getbbox() == (40, 60, 140, 90)
        assert [round(v * k) for v in job.seen(job.pages[0].words()[0])] == [40, 60, 140, 90]


def test_qimage_and_pacing(qapp):
    q = thumbloader.pil_to_qimage(Image.new('L', (7, 3), 200))
    assert (q.width(), q.height(), q.pixelColor(6, 2).red()) == (7, 3, 200)


@pytest.mark.skipif(not os.environ.get('PICSVIEWER_TEST_OCRBOY'), reason='skutečný OCR-boy jen na vyžádání')
def test_real_ocrboy(qapp, win):
    """PICSVIEWER_TEST_OCRBOY=cesta k OCRboy-cli (nebo složce s nastroj.json); PICSVIEWER_TEST_OCR_FILE=sken."""
    cmd, why = ocrboy._find(os.environ['PICSVIEWER_TEST_OCRBOY'])
    assert cmd, why
    d = _dialog(win, os.environ['PICSVIEWER_TEST_OCR_FILE'])
    d.profile.setCurrentIndex(d.profile.findData('rychly'))
    d.start(cmd)
    assert _wait(qapp, lambda: d.job.state in ('hotovo', 'chyba'), 900)
    assert d.job.state == 'hotovo', d.job.error
    assert sum(len(p.words()) for p in d.job.pages) > 20
    d.job.dirty = False
    d.close()


@pytest.mark.parametrize(('raw', 'human'), [
    ('„l“: motory t / l – rozhodl důkaz', 'první motor četl „t“, druhý „l“ (rozhodl kontext)'),
    ('„|“: motory ∅ / |∅', 'první motor četl nic, druhý „|“'), ('IČO ✗', 'kontrolní číslice IČO nesedí'),
    ('součet ✓', 'součet sedí'), ('rukopis?', 'vypadá jako rukopis, razítko nebo kresba'),
    ('před „r“ vynecháno „T“ (viděl jen motor B)', 'druhý motor viděl před „r“ ještě „T“')])
def test_explain(raw, human):
    assert ocrmodel.explain(raw) == human
