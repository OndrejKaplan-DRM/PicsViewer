"""Převod kancelářských formátů (OOXML, OpenDocument, EPUB) na HTML a obrázky snímků.

Používá jen standardní knihovnu (zipfile, ElementTree); sazbu dělá docrender přes QTextDocument.
"""
import base64
import datetime
import html
import io
import posixpath
import re
import threading
import zipfile
import xml.etree.ElementTree as ET

from PIL import Image

from . import vfs

DOC_LOCK = threading.Lock()

PAGE_W, PAGE_H = 910, 1286          # A4 při ~110 DPI
NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    's': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    'rel': 'http://schemas.openxmlformats.org/package/2006/relationships',
    'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0',
    'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
    'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
    'draw': 'urn:oasis:names:tc:opendocument:xmlns:drawing:1.0',
    'opf': 'http://www.idpf.org/2007/opf',
    'cnt': 'urn:oasis:names:tc:opendocument:xmlns:container',
}
R_ID = '{%s}id' % NS['r']
R_EMBED = '{%s}embed' % NS['r']


def q(tag):
    pre, _, name = tag.partition(':')
    return '{%s}%s' % (NS[pre], name)


# ---------- vstup ----------
def _zip(entry):
    return zipfile.ZipFile(io.BytesIO(vfs.read_bytes(entry)))


def _rels(z, part):
    d, f = posixpath.split(part)
    path = posixpath.join(d, '_rels', f + '.rels')
    out = {}
    if path in z.namelist():
        for r in ET.fromstring(z.read(path)).findall('rel:Relationship', NS):
            tgt = r.get('Target', '')
            out[r.get('Id')] = tgt if r.get('TargetMode') == 'External' else posixpath.normpath(posixpath.join(d, tgt)).lstrip('/')
    return out


def _img_uri(z, path, max_w=None):
    try:
        data = z.read(path)
    except KeyError:
        return None
    ext = posixpath.splitext(path)[1].lower().lstrip('.')
    if ext not in ('png', 'jpg', 'jpeg', 'gif', 'bmp'):
        try:   # EMF/WMF/TIFF apod. převést přes Pillow, když to jde
            im = Image.open(io.BytesIO(data))
            im.thumbnail((max_w or 800, max_w or 800))
            buf = io.BytesIO()
            im.convert('RGBA').save(buf, 'PNG')
            data, ext = buf.getvalue(), 'png'
        except Exception:   # noqa: BLE001
            return None
    mime = 'jpeg' if ext in ('jpg', 'jpeg') else ext
    return f'data:image/{mime};base64,' + base64.b64encode(data).decode('ascii')


# ---------- Word ----------
def _docx_html(z):
    part = 'word/document.xml'
    rels = _rels(z, part)
    body = ET.fromstring(z.read(part)).find('w:body', NS)
    out = []
    for el in body:
        if el.tag == q('w:p'):
            out.append(_docx_par(z, el, rels))
        elif el.tag == q('w:tbl'):
            out.append(_docx_table(z, el, rels))
    return '\n'.join(out)


def _docx_par(z, p, rels):
    ppr = p.find('w:pPr', NS)
    style = ''
    align = ''
    bullet = ''
    if ppr is not None:
        st = ppr.find('w:pStyle', NS)
        style = (st.get(q('w:val')) or '') if st is not None else ''
        jc = ppr.find('w:jc', NS)
        if jc is not None:
            align = {'center': 'center', 'right': 'right', 'both': 'justify', 'end': 'right'}.get(jc.get(q('w:val')), '')
        if ppr.find('w:numPr', NS) is not None:
            bullet = '•&nbsp;&nbsp;'
    parts = []
    for r in p.iter():
        if r.tag == q('w:r'):
            parts.append(_docx_run(z, r, rels))
        elif r.tag == q('w:hyperlink'):
            pass
    inner = bullet + ''.join(parts)
    m = re.match(r'(?:Heading|Nadpis|heading)\s*(\d)', style)
    a = f' align="{align}"' if align else ''
    if m:
        lvl = min(int(m.group(1)), 6)
        return f'<h{lvl}{a}>{inner}</h{lvl}>'
    if style in ('Title', 'Nzev', 'Název'):
        return f'<h1{a} style="font-size:22pt">{inner}</h1>'
    return f'<p{a} style="margin:0 0 6px 0">{inner or "&nbsp;"}</p>'


def _docx_run(z, r, rels):
    rpr = r.find('w:rPr', NS)
    out = []
    for c in r:
        if c.tag == q('w:t'):
            out.append(html.escape(c.text or ''))
        elif c.tag == q('w:tab'):
            out.append('&emsp;')
        elif c.tag in (q('w:br'), q('w:cr')):
            out.append('<br>')
        elif c.tag == q('w:drawing'):
            out.append(_docx_drawing(z, c, rels))
    s = ''.join(out)
    if rpr is None or not s:
        return s
    css = []
    if rpr.find('w:b', NS) is not None and rpr.find('w:b', NS).get(q('w:val')) not in ('0', 'false'):
        s = f'<b>{s}</b>'
    if rpr.find('w:i', NS) is not None:
        s = f'<i>{s}</i>'
    if rpr.find('w:u', NS) is not None:
        s = f'<u>{s}</u>'
    sz = rpr.find('w:sz', NS)
    if sz is not None and (sz.get(q('w:val')) or '').isdigit():
        css.append(f'font-size:{int(sz.get(q("w:val"))) / 2}pt')
    col = rpr.find('w:color', NS)
    if col is not None and re.fullmatch(r'[0-9A-Fa-f]{6}', col.get(q('w:val')) or ''):
        css.append(f'color:#{col.get(q("w:val"))}')
    return f'<span style="{";".join(css)}">{s}</span>' if css else s


def _docx_drawing(z, d, rels):
    blip = d.find('.//a:blip', NS)
    ext = d.find('.//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent')
    if blip is None or blip.get(R_EMBED) not in rels:
        return ''
    uri = _img_uri(z, rels[blip.get(R_EMBED)])
    if not uri:
        return ''
    w = int(int(ext.get('cx', 0)) / 9525) if ext is not None else 300
    return f'<img src="{uri}" width="{min(max(w, 16), PAGE_W - 120)}">'


def _docx_table(z, tbl, rels):
    rows = []
    for tr in tbl.findall('w:tr', NS):
        cells = []
        for tc in tr.findall('w:tc', NS):
            inner = ''.join(_docx_par(z, p, rels) for p in tc.findall('w:p', NS))
            cells.append(f'<td style="padding:3px">{inner}</td>')
        rows.append('<tr>' + ''.join(cells) + '</tr>')
    return '<table border="1" cellspacing="0" cellpadding="3" width="100%">' + ''.join(rows) + '</table><br>'


def _core_props(z):
    try:
        root = ET.fromstring(z.read('docProps/core.xml'))
    except (KeyError, ET.ParseError):
        return {}
    out = {}
    for el in root:
        name = el.tag.rpartition('}')[2]
        if el.text and name in ('title', 'creator', 'lastModifiedBy', 'created', 'modified', 'subject'):
            out[name] = el.text
    return out


# ---------- Excel ----------
def _col_letter(n):
    s = ''
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _col_index(ref):
    m = re.match(r'([A-Z]+)(\d+)', ref)
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - 64
    return col, int(m.group(2))


_FMT = {1: '0', 2: '0.00', 3: '#,##0', 4: '#,##0.00', 9: '0%', 10: '0.00%', 37: '#,##0', 38: '#,##0', 39: '#,##0.00',
        40: '#,##0.00'}


def _num_format(code):
    """(počet desetinných míst, oddělovat tisíce, procenta, měna) z formátu čísla; None = obecný formát."""
    part = code.split(';')[0]
    unit = re.search(r'\[\$([^\]-]+)', part) or re.search(r'[0#?]\s*[^0#?"]*"\s*([^"]+?)\s*"', part)
    m = re.search(r'([#0?,]*[#0?])(?:\.([0#?]+))?', re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', '', part))
    if m is None:
        return None
    return len(m.group(2) or ''), ',' in m.group(1), '%' in part, unit.group(1).strip() if unit else ''


def _xlsx_styles(z):
    """(styly buněk, které jsou datum, {styl: formát čísla})."""
    try:
        root = ET.fromstring(z.read('xl/styles.xml'))
    except KeyError:
        return set(), {}
    custom = {}
    nf = root.find('s:numFmts', NS)
    if nf is not None:
        for f in nf:
            custom[int(f.get('numFmtId'))] = f.get('formatCode', '')
    dates, nums = set(), {}
    xfs = root.find('s:cellXfs', NS)
    for i, xf in enumerate(xfs if xfs is not None else []):
        fid = int(xf.get('numFmtId', 0))
        code = custom.get(fid, '').lower()
        if 14 <= fid <= 22 or 45 <= fid <= 47 or (code and re.search(r'[dmy]', re.sub(r'"[^"]*"|\[[^]]*]', '', code))):
            dates.add(i)
        elif fid and (code or fid in _FMT):
            nums[i] = _num_format(custom.get(fid) or _FMT[fid])
    return dates, nums


def _xlsx_sheets(z, max_rows=300, max_cols=40):
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = _rels(z, 'xl/workbook.xml')
    shared = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si', NS):
            shared.append(''.join(t.text or '' for t in si.iter(q('s:t'))))
    dates, nums = _xlsx_styles(z)
    for sh in wb.find('s:sheets', NS):
        path = rels.get(sh.get(R_ID))
        if not path or path not in z.namelist():
            continue
        grid, maxc, maxr = {}, 0, 0
        for c in ET.fromstring(z.read(path)).iter(q('s:c')):
            col, row = _col_index(c.get('r', 'A1'))
            if col > max_cols or row > max_rows:
                continue
            t = c.get('t', 'n')
            v = c.find('s:v', NS)
            val = v.text if v is not None else ''
            if t == 's' and val:
                val = shared[int(val)] if int(val) < len(shared) else ''
            elif t == 'inlineStr':
                val = ''.join(x.text or '' for x in c.iter(q('s:t')))
            elif t == 'b':
                val = 'PRAVDA' if val == '1' else 'NEPRAVDA'
            elif t == 'n' and val:
                style = int(c.get('s', 0))
                val = _fmt_number(val, style in dates, nums.get(style))
            if val != '':
                grid[(row, col)] = val
                maxc, maxr = max(maxc, col), max(maxr, row)
        yield sh.get('name', 'List'), _grid_html(grid, maxr, maxc)


def _fmt_number(val, is_date, fmt=None):
    """Číslo buňky tak, jak ho ukáže Excel: datum, tisíce, desetinná místa, procenta a měna."""
    try:
        f = float(val)
    except ValueError:
        return val
    if is_date and 0 < f < 2958466:
        d = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=f)
        return d.strftime('%d.%m.%Y %H:%M') if f % 1 else d.strftime('%d.%m.%Y')
    if fmt is not None:
        places, group, percent, unit = fmt
        s = f'{f * 100 if percent else f:{"," if group else ""}.{places}f}'
        s = s.replace(',', '\xa0').replace('.', ',')
        return s + ('\xa0%' if percent else f'\xa0{unit}' if unit else '')
    if f.is_integer() and abs(f) < 1e15:
        return f'{int(f)}'
    return f'{f:.11g}'.replace('.', ',')


def _grid_html(grid, maxr, maxc):
    hdr = '#e8e8e8'
    head = ''.join(f'<td bgcolor="{hdr}" align="center"><b>{_col_letter(c)}</b></td>' for c in range(1, maxc + 1))
    rows = [f'<tr><td bgcolor="{hdr}"></td>{head}</tr>']
    for r in range(1, maxr + 1):
        cells = []
        for c in range(1, maxc + 1):
            v = grid.get((r, c), '')
            num = bool(re.fullmatch(r'-?[\d \xa0]+(,\d+)?(\xa0\D{1,4})?', v))
            cells.append(f'<td{" align=right" if num else ""}>{html.escape(v)}</td>')
        rows.append(f'<tr><td bgcolor="{hdr}" align="right">{r}</td>' + ''.join(cells) + '</tr>')
    return ('<table border="1" cellspacing="0" cellpadding="2" style="font-size:8.5pt;border-color:#bbb">'
            + ''.join(rows) + '</table>')


# ---------- PowerPoint ----------
EMU = 914400  # na palec


def _pptx_slides(z, max_pages):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QTextDocument
    pres = ET.fromstring(z.read('ppt/presentation.xml'))
    rels = _rels(z, 'ppt/presentation.xml')
    sz = pres.find('p:sldSz', NS)
    cx, cy = (int(sz.get('cx')), int(sz.get('cy'))) if sz is not None else (12192000, 6858000)
    W = 1280
    H = round(W * cy / cx)
    k = W / cx
    out = []
    lst = pres.find('p:sldIdLst', NS)
    for sid in (lst if lst is not None else [])[:max_pages]:
        part = rels.get(sid.get(R_ID))
        if not part or part not in z.namelist():
            continue
        srels = _rels(z, part)
        root = ET.fromstring(z.read(part))
        with DOC_LOCK:
            img = QImage(W, H, QImage.Format.Format_RGB32)
            img.fill(QColor('white'))
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            y_auto = 40
            for sp in root.iter():
                if sp.tag not in (q('p:sp'), q('p:pic')):
                    continue
                off = sp.find('.//a:xfrm/a:off', NS)
                ext = sp.find('.//a:xfrm/a:ext', NS)
                if off is not None and ext is not None:
                    rect = QRectF(int(off.get('x')) * k, int(off.get('y')) * k,
                                  int(ext.get('cx')) * k, int(ext.get('cy')) * k)
                else:
                    rect = QRectF(60, y_auto, W - 120, H * 0.25)
                    y_auto += H * 0.27
                if sp.tag == q('p:pic'):
                    blip = sp.find('.//a:blip', NS)
                    if blip is not None and blip.get(R_EMBED) in srels:
                        _draw_pic(p, z, srels[blip.get(R_EMBED)], rect)
                    continue
                paras = []
                for ap in sp.findall('.//a:p', NS):
                    runs = []
                    for r in ap.findall('a:r', NS):
                        t = html.escape(''.join(x.text or '' for x in r.findall('a:t', NS)))
                        rpr = r.find('a:rPr', NS)
                        size = int(rpr.get('sz', 1800)) / 100 if rpr is not None else 18
                        b = rpr is not None and rpr.get('b') == '1'
                        runs.append(f'<span style="font-size:{size * 0.75 * W / 960:.1f}pt">{"<b>" + t + "</b>" if b else t}</span>')
                    if runs:
                        paras.append('<p style="margin:0">' + ''.join(runs) + '</p>')
                if paras:
                    d = QTextDocument()
                    d.setDefaultFont(QFont('Calibri', 14))
                    d.setDocumentMargin(4)
                    d.setHtml(''.join(paras))
                    d.setTextWidth(rect.width())
                    p.save()
                    p.translate(rect.topLeft())
                    d.drawContents(p, QRectF(0, 0, rect.width(), max(rect.height(), d.size().height())))
                    p.restore()
            p.setPen(QPen(QColor('#999999')))
            p.drawRect(0, 0, W - 1, H - 1)
            p.end()
            from .imageio import qimage_to_pil
            out.append(qimage_to_pil(img).convert('RGB'))
    return out


def _draw_pic(p, z, path, rect):
    from PySide6.QtGui import QImage
    try:
        im = QImage.fromData(z.read(path))
    except KeyError:
        return
    if not im.isNull():
        p.drawImage(rect, im)


# ---------- OpenDocument ----------
def _odf_html(z):
    root = ET.fromstring(z.read('content.xml'))
    body = root.find('office:body', NS)
    in_table = {id(p) for t in body.iter(q('table:table')) for p in t.iter()}
    out = []
    for el in body.iter():
        if id(el) in in_table and el.tag != q('table:table'):
            continue
        if el.tag == q('text:h'):
            lvl = min(int(el.get(q('text:outline-level'), '1') or 1), 6)
            out.append(f'<h{lvl}>{html.escape("".join(el.itertext()))}</h{lvl}>')
        elif el.tag == q('text:p'):
            out.append(f'<p style="margin:0 0 6px 0">{html.escape("".join(el.itertext())) or "&nbsp;"}</p>')
        elif el.tag == q('table:table'):
            out.append(_odf_table(el))
        elif el.tag == q('draw:page'):
            out.append(f'<h2>{html.escape(el.get(q("draw:name"), "Snímek"))}</h2>')
    return '\n'.join(out)


def _odf_table(t, max_rows=300, max_cols=40):
    grid, maxr, maxc = {}, 0, 0
    r = 0
    for row in t.iter(q('table:table-row')):
        rep_r = min(int(row.get(q('table:number-rows-repeated'), '1')), 5)
        for _ in range(rep_r):
            r += 1
            if r > max_rows:
                break
            c = 0
            for cell in row:
                rep = min(int(cell.get(q('table:number-columns-repeated'), '1')), max_cols)
                txt = '\n'.join(''.join(p.itertext()) for p in cell.findall('text:p', NS))
                for _ in range(rep):
                    c += 1
                    if txt and c <= max_cols:
                        grid[(r, c)] = txt
                        maxr, maxc = max(maxr, r), max(maxc, c)
    return _grid_html(grid, maxr, maxc)


# ---------- EPUB ----------
def _epub_opf(z):
    cont = ET.fromstring(z.read('META-INF/container.xml'))
    rf = cont.find('.//cnt:rootfile', NS)
    path = rf.get('full-path')
    return path, ET.fromstring(z.read(path))


def _epub_cover(z):
    try:
        path, opf = _epub_opf(z)
    except (KeyError, ET.ParseError, AttributeError):
        return None
    base = posixpath.dirname(path)
    manifest = {it.get('id'): it for it in opf.iter('{%s}item' % NS['opf'])}
    cover = next((it for it in manifest.values() if 'cover-image' in (it.get('properties') or '')), None)
    if cover is None:
        meta = next((m for m in opf.iter('{%s}meta' % NS['opf']) if m.get('name') == 'cover'), None)
        cover = manifest.get(meta.get('content')) if meta is not None else None
    if cover is None:
        cover = next((it for it in manifest.values() if (it.get('media-type') or '').startswith('image/')
                      and 'cover' in (it.get('href') or '').lower()), None)
    if cover is None:
        return None
    try:
        return Image.open(io.BytesIO(z.read(posixpath.normpath(posixpath.join(base, cover.get('href')))))).convert('RGB')
    except Exception:   # noqa: BLE001
        return None


def _epub_html(z, max_items=3):
    try:
        path, opf = _epub_opf(z)
    except (KeyError, ET.ParseError, AttributeError):
        return ''
    base = posixpath.dirname(path)
    manifest = {it.get('id'): it.get('href') for it in opf.iter('{%s}item' % NS['opf'])}
    out = []
    for ref in list(opf.iter('{%s}itemref' % NS['opf']))[:max_items]:
        href = manifest.get(ref.get('idref'))
        if href:
            try:
                txt = z.read(posixpath.normpath(posixpath.join(base, href))).decode('utf-8', 'replace')
                out.append(re.sub(r'<img[^>]*>', '', txt))
            except KeyError:
                pass
    return '<hr>'.join(out)
