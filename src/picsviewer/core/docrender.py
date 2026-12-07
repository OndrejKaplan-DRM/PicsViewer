"""Náhledy dokumentů bez Office: DOCX, XLSX, PPTX, ODF, EPUB, CSV, Markdown, RTF a text.

Dokument se převede na jednoduché HTML (modul office) a vysází přes QTextDocument (zalomení,
tabulky, obrázky, česká diakritika), strany se vykreslí do obrázků. Snímky PPTX se skládají podle
souřadnic tvarů. Rychlá cesta pro miniatury: vložená miniatura (docProps/thumbnail.jpeg, ODF).
"""
import csv
import html
import io
import re
import zipfile

from PIL import Image

from . import vfs
from .office import (DOC_LOCK, PAGE_H, PAGE_W, _core_props, _docx_html, _epub_cover, _epub_html, _grid_html,
                     _odf_html, _pptx_slides, _xlsx_sheets)

MAX_PAGES = 40
SCALE = 1.5          # strany se kreslí 1,5× ostřeji, aby šlo zvětšit čtení


def _trim(im, pad=36):
    """Tabulka: ořízne bílou stránku na obsah (malá tabulka pak není drobná v rohu)."""
    from PIL import ImageChops
    bbox = ImageChops.difference(im.convert('RGB'), Image.new('RGB', im.size, 'white')).getbbox()
    if not bbox:
        return im
    x0, y0, x1, y1 = bbox
    box = (max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad))
    if (box[2] - box[0]) < 240:
        box = (box[0], box[1], min(im.width, box[0] + 240), box[3])
    return im.crop(box)


def _zip(entry):
    return zipfile.ZipFile(io.BytesIO(vfs.read_bytes(entry)))


def embedded_thumbnail(entry):
    """Vložená miniatura OOXML/ODF/EPUB (nejrychlejší cesta)."""
    try:
        z = _zip(entry)
    except (zipfile.BadZipFile, OSError, KeyError):
        return None
    for name in ('docProps/thumbnail.jpeg', 'docProps/thumbnail.png', 'docProps/thumbnail.jpg',
                 'Thumbnails/thumbnail.png'):
        if name in z.namelist():
            try:
                return Image.open(io.BytesIO(z.read(name))).convert('RGB')
            except Exception:   # noqa: BLE001
                return None
    if entry.ext == '.epub':
        return _epub_cover(z)
    return None


def thumbnail(entry, px):
    im = embedded_thumbnail(entry) if entry.fmt and entry.fmt.read in ('office', 'epub') else None
    if im is not None:
        return im
    pages, _ = render_pages(entry, max_pages=1)
    return pages[0] if pages else None

# ---------- hlavní vstup ----------
def render_pages(entry, max_pages=MAX_PAGES):
    """Vrátí (seznam stran PIL, informace)."""
    ext = entry.ext
    info = {}
    if ext in ('.docx', '.docm', '.dotx'):
        z = _zip(entry)
        info = _core_props(z)
        return _html_pages(_docx_html(z), max_pages), info
    if ext in ('.xlsx', '.xlsm', '.xltx'):
        z = _zip(entry)
        info = _core_props(z)
        pages = []
        for name, htm in _xlsx_sheets(z):
            pages += [_trim(p) for p in _html_pages(htm, max_pages - len(pages), landscape=True, title=name)]
            if len(pages) >= max_pages:
                break
        return pages, info
    if ext in ('.pptx', '.pptm', '.ppsx'):
        z = _zip(entry)
        info = _core_props(z)
        return _pptx_slides(z, max_pages), info
    if ext in ('.odt', '.ods', '.odp', '.odg'):
        z = _zip(entry)
        htm = _odf_html(z)
        pages = _html_pages(htm, max_pages, landscape=ext in ('.ods', '.odp'))
        if ext == '.ods':
            pages = [_trim(p) for p in pages]
        if not pages:
            im = embedded_thumbnail(entry)
            pages = [im] if im else []
        return pages, info
    if ext == '.epub':
        z = _zip(entry)
        cover = _epub_cover(z)
        pages = [cover] if cover is not None else []
        return pages + _html_pages(_epub_html(z), max_pages - len(pages)), info
    data = vfs.read_bytes(entry)[:400_000]
    text = decode_text(data)
    if ext in ('.csv', '.tsv'):
        return [_trim(p) for p in _html_pages(_csv_html(text, ext), max_pages, landscape=True)], info
    if ext == '.md':
        return _html_pages(None, max_pages, markdown=text), info
    if ext in ('.html', '.htm'):
        return _html_pages(text, max_pages), info
    if ext == '.rtf':
        text = rtf_to_text(text)
    if ext == '.json':
        try:
            import json
            text = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
        except ValueError:
            pass
    return _html_pages('<pre style="font-family:Consolas,\'DejaVu Sans Mono\',monospace;font-size:9pt">'
                       + html.escape(text) + '</pre>', max_pages), info


def decode_text(data: bytes) -> str:
    for enc in ('utf-8-sig', 'utf-16') if data[:2] in (b'\xff\xfe', b'\xfe\xff') else ('utf-8-sig',):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    try:
        return data.decode('cp1250')   # české Windows
    except UnicodeDecodeError:
        return data.decode('latin-1', errors='replace')


# ---------- sazba HTML do stran ----------
def _html_pages(htm, max_pages, landscape=False, title=None, markdown=None):
    if max_pages <= 0:
        return []
    from PySide6.QtCore import QRectF, QSizeF
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QTextDocument
    w, h = (PAGE_H, PAGE_W) if landscape else (PAGE_W, PAGE_H)
    pages = []
    with DOC_LOCK:
        doc = QTextDocument()
        f = QFont('Calibri')
        f.setStyleHint(QFont.StyleHint.SansSerif)
        f.setPointSizeF(10.5)
        doc.setDefaultFont(f)
        doc.setDocumentMargin(56)
        if markdown is not None:
            doc.setMarkdown(markdown)
        else:
            if title:
                htm = f'<p style="color:#555;font-size:9pt">List: <b>{html.escape(title)}</b></p>' + htm
            doc.setHtml(htm)
        doc.setPageSize(QSizeF(w, h))
        n = min(max(1, doc.pageCount()), max_pages)
        for i in range(n):
            img = QImage(int(w * SCALE), int(h * SCALE), QImage.Format.Format_RGB32)
            img.fill(QColor('white'))
            p = QPainter(img)
            p.scale(SCALE, SCALE)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            p.translate(0, -i * h)
            doc.drawContents(p, QRectF(0, i * h, w, h))
            p.end()
            from .imageio import qimage_to_pil
            pages.append(qimage_to_pil(img).convert('RGB'))
    return pages


def _csv_html(text, ext):
    sample = text[:5000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters='\t;,|' if ext == '.csv' else '\t')
        delim = dialect.delimiter
    except csv.Error:
        delim = '\t' if ext == '.tsv' else ';' if sample.count(';') > sample.count(',') else ','
    grid, maxr, maxc = {}, 0, 0
    for r, row in enumerate(csv.reader(io.StringIO(text), delimiter=delim), 1):
        if r > 300:
            break
        for c, v in enumerate(row[:40], 1):
            if v:
                grid[(r, c)] = v
                maxc = max(maxc, c)
        maxr = r
    return _grid_html(grid, maxr, maxc)


# ---------- RTF ----------
def rtf_to_text(rtf: str) -> str:
    """Hrubý převod RTF na prostý text (řídicí slova pryč, \\'xx a \\uN dekódovat)."""
    out = []
    i, n, depth, skip = 0, len(rtf), 0, []
    while i < n:
        ch = rtf[i]
        if ch == '{':
            depth += 1
            i += 1
        elif ch == '}':
            depth -= 1
            while skip and skip[-1] > depth:
                skip.pop()
            i += 1
        elif ch == '\\':
            m = re.match(r"\\([a-z]+)(-?\d+)? ?|\\'([0-9a-f]{2})|\\(.)", rtf[i:], re.I)
            if not m:
                i += 1
                continue
            word, arg, hexv, sym = m.groups()
            i += m.end()
            if skip:
                continue
            if word in ('fonttbl', 'colortbl', 'stylesheet', 'info', 'pict', 'header', 'footer', 'object'):
                skip.append(depth)
            elif word in ('par', 'line', 'row'):
                out.append('\n')
            elif word == 'tab' or word == 'cell':
                out.append('\t')
            elif word == 'u' and arg:
                out.append(chr(int(arg) % 65536))
                if i < n and rtf[i] == '?':
                    i += 1
            elif hexv:
                out.append(bytes([int(hexv, 16)]).decode('cp1250', 'replace'))
            elif sym and sym in '\\{}':
                out.append(sym)
        else:
            if not skip and ch not in '\r\n':
                out.append(ch)
            i += 1
    return ''.join(out)
