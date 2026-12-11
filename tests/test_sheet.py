"""Kontaktní arch: rozvržení mřížky, stránky, PDF a obrázky stran, dialog s náhledem."""
import os

from PySide6.QtCore import QRectF

from conftest import pump
from picsviewer.core import vfs
from picsviewer.ui import contactsheet as cs
from test_ui import win  # noqa: F401

O = {'cols': 5, 'rows': 6, 'gap_mm': 3, 'caption': 'full', 'stars': True, 'header': True, 'fill': False,
     'paper': 'A4', 'orient': 'auto', 'img_dpi': 72, 'margin_mm': 10}


def _images(samples_dir):
    ents = [vfs.entry_for(os.path.join(samples_dir, n)) for n in sorted(os.listdir(samples_dir))]
    return [e for e in ents if e.kind == 'file' and e.fmt is not None and e.fmt.cat == 'image']


def test_grid_layout():
    cells = cs.grid(QRectF(0, 0, 500, 700), 5, 6, 10, 40, 30)
    assert len(cells) == 30
    (i0, c0), (i4, _), (i5, _) = cells[0], cells[4], cells[5]
    assert i0.top() == 40 and abs(i4.right() - 500) < 1e-6           # mřížka vyplní šířku
    assert abs(cells[-1][1].bottom() - 700) < 1e-6                   # i výšku
    assert c0.top() == i0.bottom() and i5.top() > c0.bottom()        # popisek pod obrázkem, mezera mezi řádky
    assert cs.page_count(31, O) == 2 and cs.page_count(0, O) == 1
    assert cs.orientation({**O, 'cols': 8, 'rows': 4}).name == 'Landscape'
    s = cs.sheet_size_hint(O)
    assert 30 < s.width() < 40 and 35 < s.height() < 50              # A4, 5 × 6: buňka ≈ 35 × 43 mm


def test_pdf_and_page_images(qapp, samples_dir, tmp_path):
    ents = _images(samples_dir)
    assert len(ents) >= 10
    src = cs.SheetSource(ents * 4, 'Vzorky', tags=lambda e: (4, '', ()))
    o = {**O, 'cols': 4, 'rows': 5}
    pdf = str(tmp_path / 'arch.pdf')
    assert cs.save_pdf(pdf, src, o)
    import pypdfium2
    doc = pypdfium2.PdfDocument(pdf)
    assert len(doc) == cs.page_count(len(src.entries), o) >= 2
    w, h = doc[0].get_size()
    assert abs(w - 595) < 3 and abs(h - 842) < 3                     # A4 na výšku v bodech
    doc.close()
    out = cs.save_images(str(tmp_path / 'strana.png'), src, o)
    assert len(out) == cs.page_count(len(src.entries), o)
    from PIL import Image
    with Image.open(out[0]) as im:
        assert im.size == (int(cs.mm(210, 72)), int(cs.mm(297, 72)))
        px = im.convert('L').resize((30, 40)).tobytes()
        assert min(px) < 200 and max(px) > 240                       # na stránce něco je, okraj zůstal bílý


def test_dialog_preview_and_settings(qapp, win, samples_dir, tmp_path):  # noqa: F811
    from picsviewer.ui.contactsheet import ContactSheetDialog
    ents = _images(samples_dir)
    dlg = ContactSheetDialog(win, win.s, ents, 'samples', folder=str(tmp_path))
    dlg.w['cols'].setValue(3)
    dlg.w['rows'].setValue(2)
    dlg._update_preview()
    assert dlg.preview.pixmap() is not None and not dlg.preview.pixmap().isNull()
    assert 'na stranu' in dlg.info.text() and '6 na stranu' in dlg.info.text()
    dlg._remember(dlg.opts())
    assert win.s.get('sheet.cols') == 3
    dlg.reject()
    pump(qapp, 0.05)
