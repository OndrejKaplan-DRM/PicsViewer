"""Hodnocení ★, barvy a štítky v XMP: zápis do JPEG/PNG/WebP beze ztráty, vedlejší .xmp, deník Zpět, UI, filtr."""
import os
import shutil
import time

from PIL import Image

from conftest import pump
from picsviewer.core import fileops, filejournal, vfs, xmpmeta
from picsviewer.ui.act_undo import NullRecorder
from test_ui import key

FOREIGN = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
           '<rdf:Description xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" photoshop:Credit="Jan Novák" '
           'xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:Rating="2"/></rdf:RDF></x:xmpmeta>')


def _pixels(path):
    with Image.open(path) as im:
        return im.convert('RGBA').tobytes()


def test_embed_roundtrip_lossless(tmp_path):
    for ext, kw in (('.jpg', {'quality': 90}), ('.png', {}), ('.webp', {'lossless': True})):
        p = str(tmp_path / ('a' + ext))
        Image.new('RGBA' if ext == '.webp' else 'RGB', (40, 30), (200, 30, 10, 120)).save(p, **kw)
        px, mt = _pixels(p), os.stat(p).st_mtime_ns
        assert xmpmeta.write(p, rating=4, label='Red', keywords=['dovolená', 'Praha']) == p
        t = xmpmeta.read(p)
        assert (t.rating, t.label, t.keywords, t.source) == (4, 'Red', ['dovolená', 'Praha'], 'soubor')
        assert _pixels(p) == px, ext                      # obraz se nepřekódoval
        assert os.stat(p).st_mtime_ns == mt               # výchozí: datum změny zůstává
        xmpmeta.write(p, rating=0, keywords=['Praha'])    # 0 = zrušit, barva zůstane
        t = xmpmeta.read(p)
        assert (t.rating, t.label, t.keywords) == (0, 'Red', ['Praha'])
        assert not os.path.exists(xmpmeta.sidecar(p))


def test_foreign_xmp_and_exif_rating_kept(tmp_path):
    p = str(tmp_path / 'b.jpg')
    im = Image.new('RGB', (16, 16))
    ex = im.getexif()
    ex[0x4746], ex[0x4749], ex[0x010F] = 1, 1, 'Canon'
    im.save(p, exif=ex.tobytes(), xmp=FOREIGN.encode())
    assert xmpmeta.read(p).rating == 2
    xmpmeta.write(p, rating=5)
    from picsviewer.core.aidetect import read_blocks
    packet = read_blocks(p).xmp[0].decode()
    assert 'Jan Novák' in packet and 'MicrosoftPhoto:Rating="99"' in packet
    e2 = Image.open(p).getexif()
    assert (e2.get(0x4746), e2.get(0x4749), e2.get(0x010F)) == (5, 99, 'Canon')   # Průzkumník ukáže 5 ★


def test_sidecar_formats_and_mode(tmp_path):
    t = str(tmp_path / 'c.tif')
    Image.new('RGB', (8, 8)).save(t)
    raw = open(t, 'rb').read()
    assert xmpmeta.write(t, rating=3) == str(tmp_path / 'c.xmp')
    assert open(t, 'rb').read() == raw and xmpmeta.read(t).source == 'xmp'
    j = str(tmp_path / 'd.jpg')
    Image.new('RGB', (8, 8)).save(j)
    assert xmpmeta.write(j, rating=1, mode='sidecar') == str(tmp_path / 'd.xmp')
    assert xmpmeta.write(j, rating=2) == str(tmp_path / 'd.xmp')       # existující .xmp má přednost
    assert xmpmeta.read(j).rating == 2 and xmpmeta.read_embedded(j).rating == 0


def test_journal_meta_undo_redo_without_copy(tmp_path):
    p = str(tmp_path / 'e.jpg')
    Image.new('RGB', (30, 20)).save(p)
    j = filejournal.FileJournal(str(tmp_path / 'undo'))
    with j.record('Hodnocení') as rec:
        xmpmeta.write(p, rating=4, label='Blue', rec=rec)
    e = j.entries[-1]
    assert [i.op for i in e.items] == ['meta'] and not os.path.isdir(os.path.join(j.folder, e.id))
    j.undo()
    assert xmpmeta.read(p).rating == 0 and xmpmeta.read(p).label == ''
    j.redo()
    assert (xmpmeta.read(p).rating, xmpmeta.read(p).label) == (4, 'Blue')


def test_sidecar_follows_rename_move_delete(tmp_path):
    d = tmp_path / 'f'
    d.mkdir()
    t = str(d / 'g.tif')
    Image.new('RGB', (8, 8)).save(t)
    xmpmeta.write(t, rating=5)
    j = filejournal.FileJournal(str(tmp_path / 'undo'))
    with j.record('Přejmenování') as rec:
        t2 = fileops.rename(vfs.entry_for(t), 'h.tif', rec)
    assert os.path.isfile(str(d / 'h.xmp')) and not os.path.exists(str(d / 'g.xmp'))
    j.undo()
    assert os.path.isfile(str(d / 'g.xmp')) and xmpmeta.read(t).rating == 5
    j.redo()
    out = tmp_path / 'out'
    fileops.transfer([vfs.entry_for(t2)], str(out), move=False)
    assert xmpmeta.read(str(out / 'h.tif')).rating == 5
    shutil.copy(t2, str(d / 'h.cr2'))                       # dvojče RAW + TIFF: sdílený .xmp zůstane
    assert xmpmeta.companions(t2) == []
    os.remove(str(d / 'h.cr2'))
    fileops.delete([vfs.entry_for(t2)], how='natrvalo')
    assert not os.path.exists(str(d / 'h.xmp'))


def test_filter_logic():
    from picsviewer.ui.act_tags import tag_match
    t = (3, 'Green', ('Dovolená 2026', 'Praha'))
    assert tag_match(t, 'r3', []) and not tag_match(t, 'r4', []) and not tag_match(t, 'r0', [])
    assert tag_match(t, 'lGreen', ['praha']) and not tag_match(t, 'lRed', [])
    assert tag_match(t, 'l*', ['dovol']) and not tag_match(t, 'l-', []) and not tag_match(t, '', ['brno'])
    assert tag_match((0, '', ()), 'r0', []) and tag_match((0, '', ()), 'l-', [])


def test_ui_rate_label_tags_filter_undo(qapp, win, samples_dir, tmp_path):
    from PySide6.QtCore import Qt
    d = tmp_path / 'hodnoceni'
    d.mkdir()
    for n in ('a', 'b', 'c'):
        shutil.copy(os.path.join(samples_dir, 'foto_exif.jpg'), str(d / f'{n}.jpg'))
    a = str(d / 'a.jpg')
    win.navigate(str(d))
    pump(qapp, 0.3)
    assert win.browser.select_vpath(a)
    key(win.browser.view(), Qt.Key.Key_3, Qt.KeyboardModifier.AltModifier)        # b:Alt+3
    assert xmpmeta.read(a).rating == 3
    assert win.browser.model.meta[a]['tags'][0] == 3
    assert '★★★' in win.browser.model.data(win.browser.model.index(win.browser.model.row_of(a), 1))
    win.do('label_green')
    win.do('rate_3')                                                               # znovu = zrušit
    assert (xmpmeta.read(a).rating, xmpmeta.read(a).label) == (0, 'Green')
    win.do('undo')
    assert xmpmeta.read(a).rating == 3
    win._apply_tags([vfs.entry_for(a)], 'Štítky', keywords_fn=lambda old: old + ['Praha'])
    win.tag_filter.setCurrentIndex([k for k, _ in __import__('picsviewer.ui.act_tags', fromlist=['F']).FILTERS]
                                   .index('r3'))
    pump(qapp, 0.2)
    assert [e.name for e in win.browser.model.entries if e.kind == 'file'] == ['a.jpg']
    win.tag_filter.setCurrentIndex(0)
    win.filter_edit.setText('#praha')
    win.refresh(quiet=True)
    assert [e.name for e in win.browser.model.entries if e.kind == 'file'] == ['a.jpg']
    win.filter_edit.setText('')
    win.refresh(quiet=True)
    win.enter_viewer(vfs.entry_for(a))
    pump(qapp, 0.3)
    key(win.viewer.view, Qt.Key.Key_5, Qt.KeyboardModifier.AltModifier)           # v:Alt+5
    assert xmpmeta.read(a).rating == 5
    assert '★★★★★' in win.status.labels['sel'].text()


def test_pozdni_miniatura_neprepise_nove_stitky(qapp, win, samples_dir, tmp_path, monkeypatch):
    """Miniatura se začne číst před zápisem štítku a dokončí se po něm: v seznamu i v cache musí zůstat nový štítek.
    (Windows 2026-12-25: filtr #praha nenašel právě označenou fotku.)"""
    import threading
    from picsviewer.ui import thumbloader
    d = tmp_path / 'zavod'
    d.mkdir()
    a = str(d / 'a.jpg')
    shutil.copy(os.path.join(samples_dir, 'foto_exif.jpg'), a)
    reading, go, orig = threading.Event(), threading.Event(), thumbloader.embedded_tags

    def slow(e):
        t = orig(e)                                      # přečteno ze souboru bez štítku
        if not go.is_set():
            reading.set()
            go.wait(10)
        return t
    monkeypatch.setattr(thumbloader, 'embedded_tags', slow)
    win.navigate(str(d))
    end = time.time() + 10
    while not reading.is_set() and time.time() < end:
        pump(qapp, 0.05)
    assert reading.is_set()
    e = vfs.entry_for(a)
    win._apply_tags([e], 'Štítky', keywords_fn=lambda old: old + ['Praha'])
    go.set()
    end = time.time() + 10
    while a not in win.browser.model.thumbs and time.time() < end:
        pump(qapp, 0.05)
    assert a in win.browser.model.thumbs                 # pozdní miniatura dorazila
    assert win.browser.model.meta[a]['tags'][2] == ('Praha',)
    win.loader.reset()
    hit = win.cache.get(vfs.entry_for(a), win.browser.model.thumb_px)
    assert hit is None or tuple((hit[1].get('xmp') or (0, '', ('Praha',)))[2]) == ('Praha',)
    win._thumb_ready(a, None, {'tags': (0, '', ()), 'mark': 0}, win.loader.gen)            # signál z doby před zápisem
    assert win.browser.model.meta[a]['tags'][2] == ('Praha',)


def test_stitek_se_pridava_k_souboru_ne_k_seznamu(qapp, win, samples_dir, tmp_path):
    """Seznam může být pozadu (soubor mezitím označil jiný program): přidání štítku nesmí smazat ty v souboru."""
    a = str(tmp_path / 'a.jpg')
    shutil.copy(os.path.join(samples_dir, 'foto_exif.jpg'), a)
    win.navigate(str(tmp_path))
    pump(qapp, 0.3)
    xmpmeta.write(a, rating=4, keywords=['Praha'])       # jiný program
    win.browser.model.set_thumb(a, None, {'tags': (0, '', ())})      # seznam o tom neví
    win._apply_tags([vfs.entry_for(a)], 'Štítky', keywords_fn=lambda old: old + ['Brno'])
    t = xmpmeta.read(a)
    assert (t.rating, t.keywords) == (4, ['Praha', 'Brno'])


def test_novy_vedlejsi_soubor_prevezme_udaje_z_obrazku(tmp_path, samples_dir):
    """Vedlejší .xmp má přednost před údaji v obrázku. Nový proto musí převzít, co se právě nemění."""
    a = str(tmp_path / 'a.jpg')
    shutil.copy(os.path.join(samples_dir, 'foto_exif.jpg'), a)
    xmpmeta.write(a, rating=4, keywords=['Praha'])
    side = xmpmeta.write(a, label='Red', mode='sidecar')
    assert side.endswith('.xmp')
    t = xmpmeta.read(a)
    assert (t.rating, t.label, t.keywords, t.source) == (4, 'Red', ['Praha'], 'xmp')
    os.remove(side)
    xmpmeta.write(a, keywords=lambda old: old + ['Brno'], mode='sidecar')
    assert xmpmeta.read(a).keywords == ['Praha', 'Brno']


def test_hodnoceni_s_vypnutou_historii_zmen(qapp, win, tmp_path, monkeypatch):
    """S vypnutým „Pamatovat si změny souborů“ dostane zápis náhradu zapisovače. Od 1.8.2 jí chyběla metoda a hodnocení padalo."""
    p = str(tmp_path / 'fotky' / 'a.png')
    os.makedirs(os.path.dirname(p))
    Image.new('RGB', (40, 30), 'red').save(p)
    monkeypatch.setattr(win, 'journal', None)
    win.navigate(os.path.dirname(p))
    pump(qapp, 0.2)
    win.browser.select_vpath(p)
    for aid in ('rate_3', 'label_red'):
        win.do(aid)
    t = xmpmeta.read(p)
    assert (t.rating, t.label) == (3, 'Red')
    names = {n for n in vars(filejournal.Recorder) if not n.startswith('_')} - {'cancel'}
    assert names <= set(dir(NullRecorder))
