"""Výstupy přečteného textu: TXT, Word (DOCX), Excel (XLSX) a zpráva – s vyznačením toho, co zůstalo sporné.

Ve výstupu je vždy nejpravděpodobnější čtení s opravami uživatele. Neschválená sporná slova: v TXT `[?slovo]`, ve Wordu
žlutě s komentářem (co motory viděly a jaké jsou jiné možnosti), v Excelu žlutá buňka. DOCX i XLSX se píšou přímo
(zip + XML), bez dalších knihoven v balíku.
"""
import os
import re
import time
import zipfile
from xml.sax.saxutils import escape

from . import ocrmodel

_CISLO = re.compile(r'-?\d{1,3}(?:[ \u00a0.]\d{3})*(?:,\d+)?|-?\d+(?:,\d+)?')
_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_ILLEGAL = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]')


def esc(s):
    return escape(_ILLEGAL.sub('', s or ''), {'"': '&quot;'})


# ---------- text ----------
def line_text(words, fixes, mark=True):
    out = []
    for w in words:
        t, disp = ocrmodel.final(w, fixes)
        if t:
            out.append(f'[?{t}]' if disp and mark else t)
    return ' '.join(out)


def txt(pages, fixes=None, mark=True):
    """Text po řádcích, tabulky po buňkách oddělených tabulátorem; mezi stranami předěl."""
    out = []
    for p in pages:
        if len(pages) > 1:
            out += (['', ''] if out else []) + [f'--- strana {p.no} ---', '']
        for it in p.layout():
            if it.kind == 'table':
                grid = {(c[0], c[1]): ' '.join(filter(None, (line_text(r, fixes, mark) for r in c[4]))) for c in it.cells}
                for r in range(it.rows):
                    row = '\t'.join(grid.get((r, c), '') for c in range(it.cols)).rstrip('\t')
                    if row:
                        out.append(row)
            else:
                out += [t for t in (line_text(r, fixes, mark) for r in it.lines) if t]
            out.append('')
    text = re.sub(r'\n{4,}', '\n\n\n', '\n'.join(out)).strip('\n')
    return text + '\n'


def report(src, pages, fixes, profile, seconds=None):
    """Zpráva o čtení: co bylo jisté, co uživatel schválil nebo opravil, co zůstalo sporné, kontroly součtů a IČO."""
    ws = [w for p in pages for w in p.words()]
    by = {}
    for w in ws:
        by[w.state] = by.get(w.state, 0) + 1
    disp = [w for w in ws if w.disputed]
    done = [w for w in disp if w.key in fixes]
    edited = [w for w in ws if w.key in fixes and fixes[w.key]['text'] != w.text]
    left = [w for w in disp if w.key not in fixes]
    alone = [w for w in ws if w.was]
    out = [f'Zpráva o čtení textu – {os.path.basename(src)}', '',
           f'Vytvořeno:  {time.strftime("%d. %m. %Y %H:%M")}',
           f'Čtení:      OCR-boy, {"pečlivé" if profile == "plny" else "rychlé"}' + (f', {seconds:.0f} s' if seconds else ''),
           f'Rozsah:     stran {len(pages)}, slov {len(ws)}', '',
           'Jistota slov: ' + ', '.join(f'{ocrmodel.STAVY.get(k, k)} {n}' for k, n in sorted(by.items())),
           f'Sporná slova: {len(disp)} – schváleno {len(done)}, zbývá {len(left)} (v textu [?slovo], ve Wordu žlutě)',
           f'Opraveno ručně: {len(edited)}']
    checks = [(p.no, c) for p in pages for c in p.checks]
    if checks:
        out += ['', 'Kontroly (součty, IČO, účty, data):']
        out += [f'  {"OK  " if c.get("ok") else "NESEDÍ"} str. {no}: {c.get("druh", "")} {c.get("text", "")}' for no, c in checks]
    if edited:
        out += ['', 'Opravy:'] + [f'  str. {w.page}, ř. {w.line + 1}: „{w.text}“ → '
                                  + (f'„{fixes[w.key]["text"]}“' if fixes[w.key]['text'] else 'vynecháno') for w in edited]
    if alone:
        out += ['', 'OCR-boy sám opravil podle češtiny a předlohy:']
        out += [f'  str. {w.page}, ř. {w.line + 1}: „{w.was}“ → „{w.text}“' + ('' if w.key in fixes else ' (neschváleno)') for w in alone]
    if left:
        out += ['', 'Zůstalo sporné:']
        for w in left:
            why = '; '.join(w.reasons(3))
            out.append(f'  str. {w.page}, ř. {w.line + 1}: „{w.text}“ ({ocrmodel.STAVY.get(w.state, w.state)})'
                       + (f', nejspíš „{w.hints[0]}“' if w.hints else '') + (f' – {why}' if why else ''))
    return '\n'.join(out) + '\n'


# ---------- Word ----------
class _Docx:
    def __init__(self, pages, fixes, mark):
        self.pages, self.fixes, self.mark = pages, fixes, mark
        self.by_no = {p.no: p for p in pages}
        self.comments = []

    def run(self, text, bold=False, size=0.0, hl=''):
        pr = ('<w:b/>' if bold else '') + (f'<w:sz w:val="{round(size * 2)}"/>' if size else '')
        pr += f'<w:highlight w:val="{hl}"/>' if hl else ''
        return f'<w:r>{f"<w:rPr>{pr}</w:rPr>" if pr else ""}<w:t xml:space="preserve">{esc(text)}</w:t></w:r>'

    def _comment(self, w):
        alts = [v or '(vynechat)' for v in self.by_no[w.page].variants(w)]
        parts = ['Rukopis nebo nečitelné místo.' if w.state == 'rukou' else 'Nejisté čtení.']
        parts += w.reasons()
        if alts:
            parts.append('Jiné možnosti: ' + ', '.join(alts))
        self.comments.append(parts)
        return len(self.comments) - 1

    def words(self, words, bold=False, size=0.0):
        out = []
        for i, w in enumerate(words):
            t, disp = ocrmodel.final(w, self.fixes)
            if not t:
                continue
            sp = ' ' if i + 1 < len(words) else ''
            b = bold or w.bold
            if disp and self.mark:
                n = self._comment(w)
                out.append(f'<w:commentRangeStart w:id="{n}"/>'
                           + self.run(t, b, size, 'lightGray' if w.state == 'rukou' else 'yellow')
                           + f'<w:commentRangeEnd w:id="{n}"/><w:r><w:rPr><w:rStyle w:val="Odkaznakoment"/></w:rPr>'
                             f'<w:commentReference w:id="{n}"/></w:r>' + (self.run(sp, b, size) if sp else ''))
            else:
                out.append(self.run(t + sp, b, size))
        return ''.join(out)

    def para(self, lines, align='left', breaks=False, heading=False):
        size = max((w.size for ln in lines for w in ln), default=0.0)
        size = min(26.0, max(7.0, round(size * 2) / 2)) if size else 0.0
        jc = {'center': 'center', 'right': 'right', 'justify': 'both'}.get(align, '')
        pr = ('<w:keepNext/><w:spacing w:before="120" w:after="60"/>' if heading else '') + (f'<w:jc w:val="{jc}"/>' if jc else '')
        body = []
        for i, ln in enumerate(lines):
            if i:
                body.append('<w:r><w:br/></w:r>' if breaks or heading else self.run(' '))
            body.append(self.words(ln, heading, size))
        return f'<w:p>{f"<w:pPr>{pr}</w:pPr>" if pr else ""}{"".join(body)}</w:p>'

    def table(self, it):
        line = '<w:{0} w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
        borders = ''.join(line.format(k) for k in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV')) if it.ruled else ''
        out = ['<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/>' + (f'<w:tblBorders>{borders}</w:tblBorders>' if borders else '')
               + '<w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr>'
               '<w:tblGrid>' + '<w:gridCol/>' * max(1, it.cols) + '</w:tblGrid>']
        at = {(c[0], c[1]): c for c in it.cells}
        covered = {}
        for r0, c0, rs, cs, _l in it.cells:
            for r in range(r0, r0 + rs):
                for c in range(c0, c0 + cs):
                    if (r, c) != (r0, c0):
                        covered[(r, c)] = (r0, c0, cs)
        for r in range(it.rows):
            out.append('<w:tr>')
            c = 0
            while c < it.cols:
                cell, cov = at.get((r, c)), covered.get((r, c))
                if cell is not None:
                    pr = (f'<w:gridSpan w:val="{cell[3]}"/>' if cell[3] > 1 else '')
                    pr += '<w:vMerge w:val="restart"/>' if cell[2] > 1 else ''
                    lines = [ln for ln in cell[4] if ln]
                    txt_ = ' '.join(line_text(ln, self.fixes, False) for ln in lines)
                    out.append(f'<w:tc><w:tcPr>{pr}</w:tcPr>'
                               + (self.para(lines, 'right' if number(txt_) is not None else 'left', True) if lines else '<w:p/>')
                               + '</w:tc>')
                    c += cell[3]
                elif cov and cov[1] == c and cov[0] < r:       # pokračování svisle sloučené buňky
                    out.append('<w:tc><w:tcPr>' + (f'<w:gridSpan w:val="{cov[2]}"/>' if cov[2] > 1 else '')
                               + '<w:vMerge/></w:tcPr><w:p/></w:tc>')
                    c += cov[2]
                else:
                    out.append('<w:tc><w:tcPr/><w:p/></w:tc>')
                    c += 1
            out.append('</w:tr>')
        return ''.join(out) + '</w:tbl><w:p/>'

    def document(self):
        body = []
        for i, p in enumerate(self.pages):
            if i:
                body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
            for it in p.layout():
                body.append(self.table(it) if it.kind == 'table' and it.rows and it.cols
                            else self.para(it.lines, it.align, it.breaks, it.kind == 'heading'))
        w, h = self._paper()
        sect = (f'<w:sectPr><w:pgSz w:w="{w}" w:h="{h}"{" w:orient=" + chr(34) + "landscape" + chr(34) if w > h else ""}/>'
                '<w:pgMar w:top="1000" w:right="1000" w:bottom="1000" w:left="1000" w:header="500" w:footer="500" w:gutter="0"/>'
                '</w:sectPr>')
        return f'{_HEAD}<w:document {_W}><w:body>{"".join(body)}{sect}</w:body></w:document>'

    def _paper(self):
        """A4 na výšku nebo na šířku podle první strany."""
        s = self.pages[0].size if self.pages else [0, 0]
        return (16838, 11906) if s[0] > s[1] * 1.05 else (11906, 16838)

    def comments_xml(self):
        when = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        items = ''.join(f'<w:comment w:id="{i}" w:author="OCR-boy" w:date="{when}" w:initials="OCR">'
                        + ''.join(f'<w:p><w:r><w:t xml:space="preserve">{esc(t)}</w:t></w:r></w:p>' for t in parts) + '</w:comment>'
                        for i, parts in enumerate(self.comments))
        return f'{_HEAD}<w:comments {_W}>{items}</w:comments>'


_STYLES = (f'{_HEAD}<w:styles {_W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" '
           'w:cs="Calibri"/><w:sz w:val="21"/><w:lang w:val="cs-CZ"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>'
           '<w:spacing w:after="80" w:line="252" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
           '<w:style w:type="paragraph" w:default="1" w:styleId="Normln"><w:name w:val="Normal"/></w:style>'
           '<w:style w:type="character" w:styleId="Odkaznakoment"><w:name w:val="annotation reference"/><w:rPr>'
           '<w:sz w:val="16"/></w:rPr></w:style></w:styles>')
_PKG = 'http://schemas.openxmlformats.org/package/2006'
_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def _rels(*items):
    return f'{_HEAD}<Relationships xmlns="{_PKG}/relationships">' + ''.join(
        f'<Relationship Id="rId{i + 1}" Type="{_REL}/{t}" Target="{target}"/>' for i, (t, target) in enumerate(items)
    ) + '</Relationships>'


def _types(*parts):
    base = 'application/vnd.openxmlformats-officedocument.'
    return (f'{_HEAD}<Types xmlns="{_PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.'
            'openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            + ''.join(f'<Override PartName="{n}" ContentType="{base}{t}+xml"/>' for n, t in parts) + '</Types>')


def _zip(path, files):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            z.writestr(name, data)


def docx(path, pages, fixes=None, mark=True):
    """Dokument Word: odstavce a tabulky v pořadí čtení; vrátí počet vyznačených sporných slov."""
    d = _Docx(pages, fixes or {}, mark)
    body = d.document()
    files = [('[Content_Types].xml', _types(('/word/document.xml', 'wordprocessingml.document.main'),
                                            ('/word/styles.xml', 'wordprocessingml.styles'),
                                            ('/word/comments.xml', 'wordprocessingml.comments'))),
             ('_rels/.rels', _rels(('officeDocument', 'word/document.xml'))),
             ('word/_rels/document.xml.rels', _rels(('styles', 'styles.xml'), ('comments', 'comments.xml'))),
             ('word/document.xml', body), ('word/styles.xml', _STYLES), ('word/comments.xml', d.comments_xml())]
    _zip(path, files)
    return len(d.comments)


# ---------- Excel ----------
def number(text):
    """České číslo („35 229,15“, „-1 200“) → (hodnota, počet desetinných míst), jinak None. IČO a dlouhé řady číslic,
    datum a telefon zůstanou textem (Excel by jim sebral nuly na začátku)."""
    t = (text or '').strip().replace('\u2212', '-').replace('–', '-')
    if not t or not _CISLO.fullmatch(t):
        return None
    whole = re.sub(r'[ \u00a0.]', '', t.split(',')[0])
    if len(whole.lstrip('-')) > 1 and whole.lstrip('-').startswith('0'):
        return None
    if ' ' not in t and ',' not in t and '.' not in t and len(whole.lstrip('-')) > 6:
        return None
    dec = len(t.split(',')[1]) if ',' in t else 0
    return float(whole + ('.' + t.split(',')[1] if dec else '')), dec


def _col(n):
    s = ''
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# styly buněk: 0 text, 1 text sporný, 2–4 číslo s 0/1/2 a víc desetinnými místy, 5–7 totéž sporné
_XSTYLES = (f'{_HEAD}<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1">'
            '<numFmt numFmtId="164" formatCode="#,##0.0"/></numFmts><fonts count="1"><font><sz val="11"/><name val="Calibri"/>'
            '</font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType='
            '"gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFF59D"/></patternFill></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1">'
            '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="8">'
            + ''.join(f'<xf numFmtId="{f}" fontId="0" fillId="{fill}" borderId="0" xfId="0" applyNumberFormat="1" applyFill="1" applyAlignment="1">'
                      f'<alignment vertical="top" wrapText="{1 if f == 49 else 0}"/></xf>'
                      for f, fill in ((49, 0), (49, 2), (3, 0), (164, 0), (4, 0), (3, 2), (164, 2), (4, 2)))
            + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def tables(pages):
    """Všechny tabulky: [(strana, Item)]."""
    return [(p.no, it) for p in pages for it in p.layout() if it.kind == 'table' and it.rows and it.cols]


def xlsx(path, pages, fixes=None, mark=True):
    """Každá tabulka na svůj list; čísla jako čísla, sporné buňky žlutě. Vrátí počet listů (0 = nic se nezapsalo)."""
    fixes = fixes or {}
    tabs = tables(pages)
    if not tabs:
        return 0
    names, sheets, used = [], [], {}
    for no, it in tabs:
        used[no] = used.get(no, 0) + 1
        names.append(f'Strana {no} – tabulka {used[no]}')
        cells, widths, merges = {}, {}, []
        for r, c, rs, cs, lines in it.cells:
            t = '\n'.join(filter(None, (line_text(ln, fixes, False) for ln in lines)))
            disp = mark and any(ocrmodel.final(w, fixes)[1] for ln in lines for w in ln)
            num = number(t)
            ref = f'{_col(c)}{r + 1}'
            if num is not None:
                st = 2 + min(2, num[1]) + (3 if disp else 0)
                cells[(r, c)] = f'<c r="{ref}" s="{st}"><v>{num[0]!r}</v></c>'
            elif t:
                cells[(r, c)] = f'<c r="{ref}" s="{1 if disp else 0}" t="inlineStr"><is><t xml:space="preserve">{esc(t)}</t></is></c>'
            widths[c] = max(widths.get(c, 6), min(60, max((len(x) for x in t.split('\n')), default=0) / cs + 2))
            if rs > 1 or cs > 1:
                merges.append(f'<mergeCell ref="{ref}:{_col(c + cs - 1)}{r + rs}"/>')
        rows = ''.join(f'<row r="{r + 1}">' + ''.join(cells[k] for k in sorted(cells) if k[0] == r) + '</row>' for r in range(it.rows))
        cols = ''.join(f'<col min="{c + 1}" max="{c + 1}" width="{w:.1f}" customWidth="1"/>' for c, w in sorted(widths.items()))
        sheets.append(f'{_HEAD}<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                      + (f'<cols>{cols}</cols>' if cols else '') + f'<sheetData>{rows}</sheetData>'
                      + (f'<mergeCells count="{len(merges)}">{"".join(merges)}</mergeCells>' if merges else '') + '</worksheet>')
    n = len(sheets)
    book = (f'{_HEAD}<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{_REL}"><sheets>'
            + ''.join(f'<sheet name="{esc(t)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, t in enumerate(names))
            + '</sheets></workbook>')
    files = [('[Content_Types].xml', _types(('/xl/workbook.xml', 'spreadsheetml.sheet.main'), ('/xl/styles.xml', 'spreadsheetml.styles'),
                                            *((f'/xl/worksheets/sheet{i + 1}.xml', 'spreadsheetml.worksheet') for i in range(n)))),
             ('_rels/.rels', _rels(('officeDocument', 'xl/workbook.xml'))),
             ('xl/_rels/workbook.xml.rels', _rels(*(('worksheet', f'worksheets/sheet{i + 1}.xml') for i in range(n)),
                                                  ('styles', 'styles.xml'))),
             ('xl/workbook.xml', book), ('xl/styles.xml', _XSTYLES)]
    files += [(f'xl/worksheets/sheet{i + 1}.xml', x) for i, x in enumerate(sheets)]
    _zip(path, files)
    return n
