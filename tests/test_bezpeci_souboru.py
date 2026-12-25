"""Bezpečná práce se soubory: dávka, soubory s více stranami, disk bez Koše, zrušení uprostřed, slučování složek."""
import os
import sys
import time

import pytest
from PIL import Image
from PySide6.QtWidgets import QMessageBox

from conftest import pump
from picsviewer.core import batch, filejournal, fileops, imageio, multiframe, notes, saveimg, trash, vfs, xmpmeta
from picsviewer.ui import deleting, dialogs

COLORS = ['red', 'green', 'blue', 'white', 'black']
RGB = {'red': (255, 0, 0), 'green': (0, 128, 0), 'blue': (0, 0, 255), 'white': (255, 255, 255), 'black': (0, 0, 0)}


def pic(path, color='red', size=(40, 30)):
    Image.new('RGB', size, color).save(path)
    return str(path)


def color(path):
    with Image.open(path) as im:
        rgb = im.convert('RGB').getpixel((2, 2))
    return min(RGB, key=lambda c: sum(abs(a - b) for a, b in zip(RGB[c], rgb)))


def state(folder):
    return {f: color(os.path.join(folder, f)) for f in sorted(os.listdir(folder)) if f.endswith(('.png', '.jpg'))}


def files(folder):
    return sorted((e for e in vfs.list_dir(str(folder)) if e.kind == 'file'), key=lambda e: e.name)


def multi(path, n=3, size=(60, 40), **kw):
    pg = [Image.new('RGB', size, COLORS[i]) for i in range(n)]
    pg[0].save(path, save_all=True, append_images=pg[1:], **kw)
    return str(path)


def pages(path):
    out = []
    with Image.open(path) as im:
        for i in range(getattr(im, 'n_frames', 1)):
            im.seek(i)
            out.append((im.size, min(RGB, key=lambda c: sum(abs(a - b) for a, b in zip(RGB[c], im.convert('RGB').getpixel((3, 3)))))))
    return out


def pdf(path, texts=('Strana jedna', 'Strana dve', 'Strana tri')):
    """PDF se skutečným textem (ručně složené), aby šlo ověřit, že otočení text zachová."""
    objs = ['<< /Type /Catalog /Pages 2 0 R >>',
            f'<< /Type /Pages /Count {len(texts)} /Kids [{" ".join(f"{4 + 2 * i} 0 R" for i in range(len(texts)))}] >>',
            '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    for i, t in enumerate(texts):
        body = f'BT /F1 24 Tf 40 100 Td ({t}) Tj ET'
        objs += [f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents {5 + 2 * i} 0 R '
                 '/Resources << /Font << /F1 3 0 R >> >> >>', f'<< /Length {len(body)} >>\nstream\n{body}\nendstream']
    out, off = b'%PDF-1.4\n', []
    for i, o in enumerate(objs):
        off.append(len(out))
        out += f'{i + 1} 0 obj\n{o}\nendobj\n'.encode()
    xref = len(out)
    out += f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n'.encode() + b''.join(b'%010d 00000 n \n' % o for o in off)
    out += f'trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    with open(path, 'wb') as fh:
        fh.write(out)
    return str(path)


def pdf_pages(path):
    import pypdfium2 as pdfium
    with imageio.PDF_LOCK:
        doc = pdfium.PdfDocument(path)
        out = [(p.get_rotation(), p.get_textpage().get_text_range().strip()) for p in doc]
        doc.close()
    return out


@pytest.fixture()
def ano(monkeypatch):
    """Na všechno odpoví Ano a zapamatuje si otázky (text, výchozí tlačítko)."""
    asked = []

    def question(*a, **k):
        asked.append((a[2], a[4] if len(a) > 4 else None))
        return QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, 'question', question)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *a, **k: asked.append((a[2], 'warning')))
    return asked


# ---------- dávka ----------
def test_prejmenovani_do_rady_ktera_uz_existuje(tmp_path):
    """02, 03, 04 → 03, 04, 05: cíle jsou obsazené jinými soubory téže dávky a všechno musí dopadnout i vrátit se."""
    for i, c in enumerate(COLORS[:3]):
        pic(tmp_path / f'foto_{i + 2:02d}.png', c)
    before = state(tmp_path)
    j = filejournal.FileJournal(tmp_path / '.j')
    with j.record('dávka') as rec:
        out, err = batch.run(batch.BatchJob(files(tmp_path), writer=None, template='foto_{n:2}', start=3), rec=rec)
    assert not err and len(out) == 3
    assert state(tmp_path) == {'foto_03.png': 'red', 'foto_04.png': 'green', 'foto_05.png': 'blue'}
    j.undo()
    assert state(tmp_path) == before
    j.redo()
    assert state(tmp_path) == {'foto_03.png': 'red', 'foto_04.png': 'green', 'foto_05.png': 'blue'}


def test_prejmenovani_do_kruhu(tmp_path):
    """b, a, c v opačném pořadí → 1, 2, 3 nad soubory 1, 2, 3: kruh se rozetne dočasným jménem, žádné nezůstane."""
    for n, c in (('03', 'red'), ('01', 'green'), ('02', 'blue')):
        pic(tmp_path / f'{n}.png', c)
    ents = sorted(files(tmp_path), key=lambda e: {'3': 0, '1': 1, '2': 2}[e.name[1]])
    j = filejournal.FileJournal(tmp_path / '.j')
    before = state(tmp_path)
    with j.record('dávka') as rec:
        _out, err = batch.run(batch.BatchJob(ents, writer=None, template='{n}'), rec=rec)
    assert not err
    assert state(tmp_path) == {'01.png': 'red', '02.png': 'green', '03.png': 'blue'}
    j.undo()
    assert state(tmp_path) == before


def test_prejmenovani_nese_hodnoceni_i_poznamku(tmp_path):
    p = str(tmp_path / 'a.bmp')
    Image.new('RGB', (40, 30), 'red').save(p)
    xmpmeta.write(p, rating=4)
    notes.save([p], 'děda u rybníka')
    out, err = batch.run(batch.BatchJob(files(tmp_path)[:1], writer=None, template='leto_{n:2}'))
    assert not err and os.path.basename(out[0]) == 'leto_01.bmp'
    assert xmpmeta.read(out[0]).rating == 4
    assert [n.text.strip() for n in notes.find(out[0])] == ['děda u rybníka']


def test_prevod_neprepise_zdroj_ktery_teprve_prijde(tmp_path):
    """1.png se převádí na jméno 2.png, které je zároveň další zdroj dávky."""
    pic(tmp_path / '1.png', 'red')
    pic(tmp_path / '2.png', 'blue')
    out, err = batch.run(batch.BatchJob(files(tmp_path), writer='PNG', template='{n}', start=2, overwrite='overwrite'))
    assert not err and len(out) == 2
    assert color(out[0]) == 'red' and color(out[1]) == 'blue'
    assert color(tmp_path / '1.png') == 'red'


def test_davka_prevede_vsechny_strany(tmp_path):
    src = multi(tmp_path / 'sken.tif', compression='tiff_lzw')
    ents = [vfs.entry_for(src)]
    out, err = batch.run(batch.BatchJob(ents, str(tmp_path / 'jpg'), 'JPEG'))
    assert not err and [os.path.basename(p) for p in out] == ['sken_s01.jpg', 'sken_s02.jpg', 'sken_s03.jpg']
    assert [color(p) for p in out] == COLORS[:3]
    out, _ = batch.run(batch.BatchJob(ents, str(tmp_path / 'pdf'), 'PDF'))
    assert len(pdf_pages(out[0])) == 3
    out, _ = batch.run(batch.BatchJob([vfs.entry_for(out[0])], str(tmp_path / 'tif'), 'TIFF'))
    assert [c for _s, c in pages(out[0])] == COLORS[:3]
    job = batch.BatchJob(ents, str(tmp_path / 'prvni'), 'JPEG', all_pages=False)
    out, _ = batch.run(job)
    assert len(out) == 1 and 'jen první' in job.notes[0]


# ---------- soubory s více stranami ----------
@pytest.mark.parametrize('name, kw', [('a.gif', {'duration': [100, 200, 300], 'loop': 0}), ('a.webp', {'duration': [100, 200, 300], 'lossless': True}),
                                      ('a.png', {'duration': [100, 200, 300]}), ('a.avif', {'duration': 100})])
def test_otoceni_animace_zachova_snimky_i_rychlost(tmp_path, name, kw):
    p = multi(tmp_path / name, **kw)
    multiframe.transform(p, multiframe.ops.rotate_right)
    assert pages(p) == [((40, 60), c) for c in COLORS[:3]]
    if isinstance(kw['duration'], list):
        with Image.open(p) as im:
            got = []
            for i in range(3):
                im.seek(i)
                im.load()
                got.append(int(im.info['duration']))
        assert got == [100, 200, 300]


def test_otoceni_ikony_zachova_velikosti(tmp_path):
    p = str(tmp_path / 'a.ico')
    Image.new('RGBA', (256, 256), 'red').save(p, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    assert multiframe.count(p) == (4, 'ICO')
    multiframe.transform(p, multiframe.ops.rotate_left)
    with Image.open(p) as im:
        assert sorted(im.info['sizes']) == [(16, 16), (32, 32), (48, 48), (256, 256)]


def test_vymena_strany_tiff_necha_ostatni(tmp_path):
    p = str(tmp_path / 'fax.tif')
    with saveimg.tiff_pages(p) as tf:
        for im, comp in ((Image.new('1', (200, 100), 1), 'group4'), (Image.new('RGB', (60, 40), 'green'), 'tiff_lzw'),
                         (Image.new('RGB', (60, 40), 'blue'), 'tiff_lzw')):
            im.save(tf, 'TIFF', compression=comp, dpi=(200, 200))
            tf.newFrame()
    multiframe.replace_page(p, 1, Image.new('RGB', (30, 20), 'red'))
    with Image.open(p) as im:
        assert im.n_frames == 3 and im.mode == '1' and im.info['compression'] == 'group4'
        assert round(im.info['dpi'][0]) == 200
    assert [s for s, _c in pages(p)] == [(200, 100), (30, 20), (60, 40)] and pages(p)[2][1] == 'blue'


def _view(win, qapp, path):
    win.open_path(path)
    pump(qapp, 0.8)
    if win.mode != 'viewer':
        win.enter_viewer()
        pump(qapp, 0.6)


def test_pdf_otoceni_v_prohlizeci_necha_text_i_ostatni_strany(win, qapp, tmp_path, ano):
    p = pdf(tmp_path / 'smlouva.pdf')
    _view(win, qapp, p)
    win.viewer.open_index(win.viewer.index, 1)
    pump(qapp, 0.6)
    win.act_geom('rotate_right')
    target = win.viewer.save()
    assert os.path.basename(target) == 'smlouva_v02.0.pdf'
    assert pdf_pages(target) == [(0, 'Strana jedna'), (90, 'Strana dve'), (0, 'Strana tri')]
    assert pdf_pages(p) == [(0, 'Strana jedna'), (0, 'Strana dve'), (0, 'Strana tri')]


def test_pdf_s_upravou_obrazu_se_neprepise(win, qapp, tmp_path, ano, monkeypatch):
    p = pdf(tmp_path / 'smlouva.pdf')
    raw = open(p, 'rb').read()
    _view(win, qapp, p)
    called = []
    win._handlers_cache = {**win._handlers(), 'save_as': lambda: called.append(1)}
    win.do('negative')
    assert win.viewer.save(overwrite=True) is None and called == [1]
    assert open(p, 'rb').read() == raw


def test_pdf_v_seznamu_otoci_vsechny_strany(win, qapp, tmp_path, ano):
    p = pdf(tmp_path / 'a.pdf')
    win.open_path(str(tmp_path))
    pump(qapp, 0.4)
    win.browser.list.selectAll()
    win.act_geom('rotate_left')
    assert [r for r, _t in pdf_pages(p)] == [270, 270, 270]
    win.act_undo()
    assert [r for r, _t in pdf_pages(p)] == [0, 0, 0]


def test_snimek_animace_neprepise_animaci(win, qapp, tmp_path, ano):
    p = multi(tmp_path / 'a.gif', duration=100)
    _view(win, qapp, p)
    win.do('negative')
    target = win.viewer.save(overwrite=True)
    assert os.path.basename(target) == 'a_v02.0.gif'
    assert len(pages(p)) == 3 and len(pages(target)) == 1


def test_uprava_jedne_strany_tiff_pres_original(win, qapp, tmp_path, ano):
    p = multi(tmp_path / 'a.tif')
    _view(win, qapp, p)
    win.viewer.open_index(win.viewer.index, 2)
    pump(qapp, 0.6)
    win.act_geom('rotate_right')
    win.act_save_over()
    assert pages(p) == [((60, 40), 'red'), ((60, 40), 'green'), ((40, 60), 'blue')]
    win.act_undo()
    assert pages(p)[2] == ((60, 40), 'blue'), (ano, win.viewer.history_labels(), win.journal.entries)


def test_zpet_hned_po_ulozeni_pocka_na_vlastni_cteni(win, qapp, tmp_path, ano, monkeypatch):
    """Po uložení se obrázek znovu načítá na pozadí a ve Windows ho drží otevřený: Zpět na to musí počkat, ne hlásit chybu."""
    from picsviewer.ui import decoder
    p = multi(tmp_path / 'a.tif')
    _view(win, qapp, p)
    win.act_geom('rotate_right')
    real = decoder.decode

    def slow(entry, *a, **k):
        with open(entry.real, 'rb'):
            time.sleep(2.5)                      # velký sken; déle, než kolik se čeká na cizí program
            return real(entry, *a, **k)
    monkeypatch.setattr(decoder, 'decode', slow)
    win.viewer._changed_outside = lambda e: False
    win.act_save_over()
    assert pages(p)[0] == ((40, 60), 'red')
    time.sleep(0.2)
    win.act_undo()
    assert pages(p)[0] == ((60, 40), 'red') and not [x for x in ano if x[1] == 'warning']


def test_po_ulozeni_a_zpet_zustane_otevrena_strana(win, qapp, tmp_path, ano):
    """Uložení třetí strany nesmí uživatele odhodit na první."""
    p = multi(tmp_path / 'a.tif')
    _view(win, qapp, p)
    win.viewer.open_index(win.viewer.index, 2)
    pump(qapp, 0.6)
    win.act_geom('rotate_right')
    win.act_save_over()
    pump(qapp, 0.6)
    assert win.viewer.page == 2 and win.viewer.cur.size == (40, 60)
    win.act_undo()
    pump(qapp, 0.6)
    assert win.viewer.page == 2 and win.viewer.cur.size == (60, 40)
    assert win.viewer.cur.convert('RGB').getpixel((3, 3))[2] > 200


def test_opozdene_cteni_nesmaze_upravu(win, qapp, tmp_path, ano):
    """Stejná strana se může načíst dvakrát (rychle tam a zpět); druhý výsledek přijde, až když je otočená."""
    from picsviewer.ui.decoder import decode
    _view(win, qapp, pic(tmp_path / 'a.png'))
    v = win.viewer
    late = decode(v.current_entry(), v.page, None, v.decoder.opts)
    win.act_geom('rotate_right')
    size = v.cur.size
    v.decoder.done.emit(late)
    pump(qapp, 0.2)
    assert v.modified and v.cur.size == size


def test_ulozit_jako_vsechny_strany_i_s_upravenou(win, qapp, tmp_path, ano):
    p = multi(tmp_path / 'a.tif')
    _view(win, qapp, p)
    win.act_geom('rotate_right')
    win._save_all_pages(win.viewer.current_entry(), str(tmp_path / 'cely.pdf'), 'PDF', {}, True)
    doc = imageio.open_doc(vfs.entry_for(str(tmp_path / 'cely.pdf')))
    shape = [imageio.render(doc, i).size for i in range(doc.pages)]
    doc.close()
    assert [w > h for w, h in shape] == [False, True, True]


# ---------- mazání ----------
def test_disk_bez_kose_zalohuje_a_ctrl_z_vrati(win, qapp, tmp_path, ano, monkeypatch):
    monkeypatch.setattr(trash, 'available', lambda p: False)
    monkeypatch.setattr(trash, 'send', lambda p: pytest.fail('na disku bez Koše se do Koše nesmí'))
    d = tmp_path / 'flashka'
    d.mkdir()
    pic(d / 'a.png')
    pic(d / 'b.png', 'blue')
    win.open_path(str(d))
    pump(qapp, 0.4)
    win.browser.list.selectAll()
    win.s.set('files.confirm_delete', False)            # bez Koše se ptá i tak
    win.act_delete(True)
    assert len(ano) == 1 and 'do Koše to tady nejde' in ano[0][0] and 'Ctrl+Z' in ano[0][0]
    assert state(d) == {}
    win.act_undo()
    assert state(d) == {'a.png': 'red', 'b.png': 'blue'}


def test_natrvalo_ma_vychozi_ne_a_nezapise_se_jako_vratne(win, qapp, tmp_path, ano, monkeypatch):
    pic(tmp_path / 'a.png')
    e = files(tmp_path)[0]
    before = len(win.journal.entries)
    done, errors, text = deleting.run(win, [e], recycle=False)
    assert ano[0][1] == QMessageBox.StandardButton.No and 'NATRVALO' in ano[0][0]
    assert done and not errors and 'Ctrl+Z' not in text and len(win.journal.entries) == before
    monkeypatch.setattr(trash, 'available', lambda p: False)
    win.journal, keep = None, win.journal
    pic(tmp_path / 'b.png')
    assert deleting.plan(win, files(tmp_path))['natrvalo'], 'bez Koše a bez zálohy je smazání trvalé a musí se to říct'
    win.journal = keep


@pytest.mark.skipif(sys.platform != 'win32', reason='Koš Windows')
def test_kos_je_jen_na_pevnem_disku(tmp_path):
    assert trash.available(str(tmp_path))
    assert not trash.available('\\\\localhost\\C$\\Windows\\x.png')


@pytest.mark.skipif(sys.platform != 'win32', reason='Koš Windows')
@pytest.mark.parametrize('jak', ['sit', 'pismeno_site', 'subst'])
def test_na_disku_bez_kose_se_nic_nesmaze(tmp_path, jak):
    """Skutečná síťová složka a písmeno ze `subst`: Windows by tam místo do Koše mazaly natrvalo a hlásily úspěch."""
    import subprocess
    real = pic(tmp_path / 'a.png')
    drive, rest = os.path.splitdrive(os.path.realpath(tmp_path))
    share = f'\\\\localhost\\{drive[0]}$'
    if not os.path.isdir(share):
        pytest.skip('správcovská síťová složka není dostupná')
    path, cancel = share + rest + '\\a.png', None
    if jak == 'pismeno_site':
        if subprocess.run(['net', 'use', 'Q:', share], capture_output=True).returncode:
            pytest.skip('net use nejde')
        path, cancel = 'Q:' + rest + '\\a.png', ['net', 'use', 'Q:', '/delete', '/y']
    elif jak == 'subst':
        subprocess.run(['subst', 'Q:', os.path.realpath(tmp_path)], check=True)
        path, cancel = 'Q:\\a.png', ['subst', 'Q:', '/d']
    try:
        assert os.path.exists(path) and not trash.available(path)
        with pytest.raises(OSError, match='Nic se nesmazalo'):
            trash.send(path)
        assert os.path.exists(real)
    finally:
        if cancel:
            subprocess.run(cancel, capture_output=True)


@pytest.mark.skipif(not os.environ.get('PICSVIEWER_TEST_EXFAT'), reason='disk exFAT jen ve Windows CI')
def test_kos_na_exfat_jde_vratit():
    """Vnější disky bývají exFAT: Koš tam nemá složky podle uživatele a Zpět v nich soubor musí najít."""
    import time
    d = os.path.join(os.environ['PICSVIEWER_TEST_EXFAT'] + os.sep, 'pv_test')
    os.makedirs(d, exist_ok=True)
    p = pic(os.path.join(d, 'a.png'), 'blue')
    assert trash.available(p)
    trash.send(p)
    assert not os.path.exists(p)
    trash.restore(p, since=time.time() - 10)
    assert color(p) == 'blue'
    big = os.path.join(d, 'velka')
    os.makedirs(big)
    with open(os.path.join(big, 'x.bin'), 'wb') as fh:
        fh.truncate(120 * 2**20)
    assert not trash.available(big), 'složka větší než Koš by zmizela natrvalo'
    with pytest.raises(OSError, match='Nic se nesmazalo'):
        trash.send(big)
    assert os.path.exists(os.path.join(big, 'x.bin'))


def test_bez_kose_se_poznamka_da_vratit(win, tmp_path, monkeypatch):
    """Flashka a síť nemají Koš: smazaná poznámka jde do zálohy programu a Ctrl+Z ji vrátí."""
    monkeypatch.setattr(trash, 'available', lambda p: False)
    f = str(pic(tmp_path / 'a.png'))
    n = notes.save([f], 'děda na chatě')
    with pytest.raises(OSError):
        trash.send(n.path)
    with pytest.raises(OSError):
        notes.remove(n)
    assert os.path.exists(n.path)
    with win.rec('Smazat poznámku') as rec:
        notes.remove(n, rec)
    assert not os.path.exists(n.path)
    win.journal.undo()
    assert [x.text.strip() for x in notes.find(f)] == ['děda na chatě']


# ---------- kopie a přesun ----------
def test_zruseni_rekne_co_se_stihlo(tmp_path):
    src = tmp_path / 'z'
    src.mkdir()
    for i in range(3):
        pic(src / f'{i}.png', COLORS[i])
    with pytest.raises(fileops.Cancelled) as c:
        fileops.transfer(files(src), str(tmp_path / 'do'), True, None, lambda i, n, name: i < 2)
    assert len(c.value.done) == 2
    assert state(tmp_path / 'do') == {'0.png': 'red', '1.png': 'green'} and state(src) == {'2.png': 'blue'}


def test_presun_slozky_do_stejnojmenne_slouci_a_jde_vratit(tmp_path):
    a, b = tmp_path / 'a' / 'fotky', tmp_path / 'b' / 'fotky'
    (a / 'pod').mkdir(parents=True)
    b.mkdir(parents=True)
    pic(a / '1.png', 'red')
    pic(a / 'pod' / '2.png', 'green')
    pic(b / '1.png', 'blue')
    j = filejournal.FileJournal(tmp_path / 'j')
    ents = [e for e in vfs.list_dir(str(tmp_path / 'a')) if e.name == 'fotky']
    seen = []

    def ask(s, d):
        seen.append(os.path.basename(d))
        return 'overwrite'
    with j.record('přesun') as rec:
        fileops.transfer(ents, str(tmp_path / 'b'), True, ask, None, rec)
    assert seen == ['fotky', '1.png'] and not a.exists()
    assert color(b / '1.png') == 'red' and color(b / 'pod' / '2.png') == 'green'
    j.undo()
    assert color(b / '1.png') == 'blue' and color(a / '1.png') == 'red' and color(a / 'pod' / '2.png') == 'green'
    assert not (b / 'pod').exists()


def test_souhlas_se_sloucenim_neni_souhlas_s_prepsanim(qapp, tmp_path, monkeypatch):
    f = pic(tmp_path / 'x.png')
    clicks = []

    def exec_(box):
        clicks.append(box.windowTitle())
        box.checkBox().setChecked(True)
        want = 'Sloučit' if 'Složka' in box.windowTitle() else 'Přeskočit'
        next(b for b in box.buttons() if b.text() == want).click()
        assert box.escapeButton().text() == 'Zrušit'
        return 0
    monkeypatch.setattr(QMessageBox, 'exec', exec_)
    q = dialogs.ConflictAsker(None)
    monkeypatch.setattr(QMessageBox, 'clickedButton', lambda box: next(
        b for b in box.buttons() if b.text() == ('Sloučit' if 'Složka' in box.windowTitle() else 'Přeskočit')))
    assert q.ask(str(tmp_path), str(tmp_path)) == 'overwrite'
    assert q.ask(f, f) == 'skip' and q.ask(f, f) == 'skip'
    assert q.ask(str(tmp_path), str(tmp_path)) == 'overwrite'
    assert clicks == ['Složka už existuje', 'Soubor už existuje']
