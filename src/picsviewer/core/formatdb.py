"""Databáze formátů: jediný zdroj pravdy pro čtení, zápis, filtry, převody a okno s technickými informacemi.

Každý formát: id, název, přípony, kategorie, čtečka, zapisovač (formát Pillow nebo None),
vlastnosti (ztrátový, alfa, animace, více stran), max. bitová hloubka, metadata, rok, popis.
"""
from dataclasses import dataclass

# Kategorie: image, raw, vector, pdf, office, text, archive, medical, other
CATEGORY_NAMES = {
    'image': 'Rastrový obrázek', 'raw': 'RAW fotoaparátu', 'vector': 'Vektorová grafika',
    'pdf': 'Dokument PDF', 'office': 'Kancelářský dokument', 'text': 'Textový soubor',
    'archive': 'Archiv', 'medical': 'Medicínský obraz', 'other': 'Jiný soubor (náhled Windows)',
}


@dataclass(frozen=True)
class Fmt:
    id: str
    name: str
    exts: tuple
    cat: str
    read: str            # pil, pilwin, pilgs, svg, raw, pdf, dicom, office, epub, text, archive, shell
    write: str | None    # jméno zapisovače Pillow nebo None
    lossy: str = ''      # 'ano', 'ne', 'obojí', ''
    alpha: bool = False
    anim: bool = False
    multi: bool = False
    bits: str = ''
    meta: str = ''
    year: str = ''
    desc: str = ''
    mime: str = ''

    @property
    def readable(self):
        return self.read not in ('', 'none')

    @property
    def writable(self):
        return bool(self.write)


def F(id, name, exts, cat, read, write=None, lossy='', alpha=False, anim=False, multi=False,
      bits='', meta='', year='', desc='', mime=''):
    return Fmt(id, name, tuple(exts.split()), cat, read, write, lossy, alpha, anim, multi,
               bits, meta, year, desc, mime)


FORMATS = [
    # --- běžné rastrové ---
    F('jpeg', 'JPEG', '.jpg .jpeg .jpe .jfif', 'image', 'pil', 'JPEG', 'ano', False, False, False,
      '8 b/kanál (24 b RGB, 8 b šedá, 32 b CMYK)', 'EXIF, ICC, XMP, IPTC, komentář', '1992',
      'Ztrátová komprese DCT v blocích 8×8 s podvzorkováním barev (4:4:4, 4:2:2, 4:2:0). '
      'Nejrozšířenější formát fotografií. Každé uložení přidá ztrátu; otáčení lze dělat bezztrátově '
      'příznakem EXIF Orientation. Neumí průhlednost ani animaci.', 'image/jpeg'),
    F('png', 'PNG', '.png .apng', 'image', 'pil', 'PNG', 'ne', True, True, False,
      '1, 2, 4, 8, 16 b/kanál; paleta až 256 barev', 'textové bloky tEXt/iTXt, ICC, EXIF, gamma', '1996',
      'Bezztrátová komprese Deflate s prediktivními filtry řádků. Plná alfa, 16bitová hloubka, '
      'animace jako APNG. Ideální pro snímky obrazovky, grafiku a mezikroky úprav. Textové bloky '
      'často nesou parametry generování (např. Stable Diffusion).', 'image/png'),
    F('gif', 'GIF', '.gif', 'image', 'pil', 'GIF', 'ne', True, True, False,
      'paleta max. 256 barev (8 b)', 'komentář, smyčka animace', '1987',
      'Komprese LZW nad paletou max. 256 barev, jednobitová průhlednost, animace snímků se '
      'zpožděním. U fotografií ztrácí barvy kvůli paletě.', 'image/gif'),
    F('bmp', 'Windows Bitmap', '.bmp .dib', 'image', 'pil', 'BMP', 'ne', True, False, False,
      '1, 4, 8, 16, 24, 32 b', 'rozlišení DPI', '1990',
      'Nekomprimovaná (případně RLE) bitmapa Windows. Velké soubory, ale okamžité čtení a '
      'maximální kompatibilita se starými programy.', 'image/bmp'),
    F('tiff', 'TIFF', '.tif .tiff', 'image', 'pil', 'TIFF', 'obojí', True, False, True,
      '1–32 b/kanál, RGB, CMYK, Lab, šedá', 'EXIF, ICC, XMP, IPTC, GeoTIFF', '1986',
      'Kontejner s mnoha kompresemi (žádná, LZW, Deflate, PackBits, JPEG, CCITT G3/G4). '
      'Více stran v jednom souboru, 16bitové a CMYK obrazy. Standard pro tisk, skenování a archivaci.',
      'image/tiff'),
    F('webp', 'WebP', '.webp', 'image', 'pil', 'WEBP', 'obojí', True, True, False,
      '8 b/kanál', 'EXIF, ICC, XMP', '2010',
      'Formát Google založený na VP8 (ztrátový) a VP8L (bezztrátový). Alfa i animace, '
      'o 25–35 % menší než JPEG při podobné kvalitě. Rozměr max. 16383 × 16383 px.', 'image/webp'),
    F('avif', 'AVIF', '.avif .avifs', 'image', 'pil', 'AVIF', 'obojí', True, True, False,
      '8, 10, 12 b/kanál, HDR', 'EXIF, ICC, XMP', '2019',
      'Snímek videokodeku AV1 v kontejneru HEIF. Velmi účinná komprese (obvykle o 50 % menší '
      'než JPEG), alfa, HDR a animace. Kódování je pomalé.', 'image/avif'),
    F('heif', 'HEIF / HEIC', '.heic .heif .hif .heics', 'image', 'pil', 'HEIF', 'ano', True, False, True,
      '8, 10, 12 b/kanál', 'EXIF, ICC, XMP, hloubková mapa', '2015',
      'Kontejner MPEG s kodekem HEVC (H.265). Výchozí formát fotografií iPhonu. Účinná komprese, '
      'více obrázků v souboru (Live Photo, série), 10bitová barva.', 'image/heic'),
    F('jxl', 'JPEG XL', '.jxl', 'image', 'pil', 'JXL', 'obojí', True, True, False,
      'až 32 b/kanál (float), HDR', 'EXIF, XMP, ICC', '2021',
      'Moderní nástupce JPEG: bezztrátové převedení existujících JPEG (o ~20 % menší), progresivní '
      'dekódování, HDR, alfa i animace.', 'image/jxl'),
    F('jp2', 'JPEG 2000', '.jp2 .j2k .jpx .jpc .jpf .j2c', 'image', 'pil', 'JPEG2000', 'obojí', True, False, False,
      'až 16 b/kanál', 'ICC, XML', '2000',
      'Vlnková (wavelet) komprese bez blokových artefaktů, ztrátová i bezztrátová. Používá se '
      'v medicíně (DICOM), digitálním kině a archivech.', 'image/jp2'),
    F('ico', 'Ikona Windows', '.ico', 'image', 'pil', 'ICO', 'ne', True, False, True,
      '1–32 b', '', '1985',
      'Sada ikon více velikostí (16–256 px) v jednom souboru; velké velikosti uvnitř jako PNG.',
      'image/x-icon'),
    F('cur', 'Kurzor Windows', '.cur', 'image', 'pil', None, 'ne', True, False, False,
      '1–32 b', '', '1985', 'Kurzor myši: ikona s horkým bodem.'),
    F('icns', 'Ikona macOS', '.icns', 'image', 'pil', 'ICNS', 'ne', True, False, True,
      '32 b', '', '2001', 'Sada ikon macOS v jednom souboru (16–1024 px).'),
    F('tga', 'Targa', '.tga .tpic .vda .icb .vst', 'image', 'pil', 'TGA', 'ne', True, False, False,
      '8, 16, 24, 32 b', 'ID řetězec', '1984',
      'Jednoduchý formát Truevision (případně RLE). Oblíbený pro textury her a 3D programů.',
      'image/x-tga'),
    F('pcx', 'PCX', '.pcx', 'image', 'pil', 'PCX', 'ne', False, False, False,
      '1, 8, 24 b', '', '1985', 'Formát PC Paintbrush s kompresí RLE (éra DOS).'),
    F('dcx', 'DCX', '.dcx', 'image', 'pil', None, 'ne', False, False, True,
      '1, 8, 24 b', '', '1988', 'Vícestránkový PCX (faxy).'),
    F('pnm', 'Netpbm (PPM/PGM/PBM)', '.ppm .pgm .pbm .pnm .pfm', 'image', 'pil', 'PPM', 'ne', False, False, False,
      '1, 8, 16 b; PFM 32 b float', '', '1988',
      'Nejjednodušší bitmapy pro výměnu dat mezi unixovými nástroji (P1–P6, PFM).'),
    F('qoi', 'QOI', '.qoi', 'image', 'pil', 'QOI', 'ne', True, False, False,
      '8 b/kanál', '', '2021', 'Quite OK Image: bezztrátový formát s extrémně rychlým kódováním.'),
    F('dds', 'DirectDraw Surface', '.dds', 'image', 'pil', 'DDS', 'obojí', True, False, False,
      '8 b/kanál, DXT/BC komprese', '', '1999', 'Textury DirectX (BC1–BC7, mipmapy).'),
    F('psd', 'Photoshop', '.psd', 'image', 'pil', None, 'ne', True, False, True,
      '8, 16 b/kanál, RGB, CMYK', 'ICC, XMP, IPTC', '1990',
      'Dokument Adobe Photoshop. Čte se sloučený obraz (vrstvy jako stránky, pokud jsou uložené).',
      'image/vnd.adobe.photoshop'),
    F('sgi', 'SGI', '.sgi .rgb .rgba .bw', 'image', 'pil', 'SGI', 'ne', True, False, False,
      '8, 16 b/kanál', '', '1988', 'Formát Silicon Graphics (případně RLE).'),
    F('xbm', 'X Bitmap', '.xbm', 'image', 'pil', 'XBM', 'ne', False, False, False,
      '1 b', '', '1985', 'Černobílá bitmapa jako zdrojový kód C (X Window).'),
    F('xpm', 'X Pixmap', '.xpm', 'image', 'pil', None, 'ne', True, False, False,
      'paleta', '', '1989', 'Barevná pixmapa jako zdrojový kód C (ikony X Window).'),
    F('im', 'IFUNC Image', '.im', 'image', 'pil', None, 'ne', False, False, False,
      '1–32 b', '', '', 'Interní formát knihovny PIL / LabEye.'),
    F('msp', 'Microsoft Paint', '.msp', 'image', 'pil', 'MSP', 'ne', False, False, False,
      '1 b', '', '1985', 'Černobílý formát Windows 1.x Paint.'),
    F('fits', 'FITS', '.fits .fit .fts', 'image', 'pil', None, 'ne', False, False, False,
      '8–64 b, float', 'hlavička FITS', '1981', 'Astronomická data (dalekohledy, NASA, ESA).',
      'image/fits'),
    F('fli', 'FLI/FLC animace', '.fli .flc', 'image', 'pil', None, 'ne', False, True, False,
      'paleta 256 barev', '', '1989', 'Animace Autodesk Animator.'),
    F('pcd', 'Kodak Photo CD', '.pcd', 'image', 'pil', None, 'ano', False, False, False,
      '24 b YCC', '', '1992', 'Fotografie z Photo CD (čte se rozlišení 768 × 512).'),
    F('mpo', 'MPO (3D foto)', '.mpo', 'image', 'pil', None, 'ano', False, False, True,
      '24 b', 'EXIF', '2009', 'Multi-Picture Object: několik JPEG v jednom (stereofotografie).'),
    F('sun', 'Sun Raster', '.ras', 'image', 'pil', None, 'ne', False, False, False,
      '1, 8, 24, 32 b', '', '1987', 'Rastr pracovních stanic Sun.'),
    F('blp', 'Blizzard Texture', '.blp', 'image', 'pil', None, 'obojí', True, False, False,
      'paleta, DXT', '', '2002', 'Textury her Blizzard (Warcraft III, WoW).'),
    F('ftex', 'Texture Atlas', '.ftc .ftu', 'image', 'pil', None, 'obojí', True, False, False,
      '', '', '', 'Textury Independence War 2.'),
    F('gbr', 'GIMP štětec', '.gbr', 'image', 'pil', None, 'ne', True, False, False,
      '8, 32 b', '', '', 'Štětec programu GIMP.'),
    F('wal', 'Quake2 textura', '.wal', 'image', 'pil', None, 'ne', False, False, False,
      'paleta', '', '1997', 'Textura her id Software.'),
    F('wmf', 'Windows Metafile', '.wmf .emf', 'vector', 'pilwin', None, 'ne', False, False, False,
      'vektor', '', '1990', 'Vektorový metasoubor Windows (GDI). Vykreslení funguje jen ve Windows.',
      'image/wmf'),
    F('eps', 'Encapsulated PostScript', '.eps .ps', 'vector', 'pilgs', None, 'ne', False, False, False,
      'vektor', 'komentáře DSC', '1987',
      'PostScript pro tisk a DTP. Vykreslení potřebuje nainstalovaný Ghostscript.',
      'application/postscript'),
    F('svg', 'SVG', '.svg .svgz', 'vector', 'svg', None, 'ne', True, False, False,
      'vektor', 'metadata XML', '2001',
      'Škálovatelná vektorová grafika v XML (W3C). Vykresluje se v libovolném rozlišení.',
      'image/svg+xml'),
    # --- RAW ---
    F('raw', 'RAW fotoaparátu', '.dng .cr2 .cr3 .crw .nef .nrw .arw .srf .sr2 .orf .rw2 .raf .pef .srw '
      '.x3f .3fr .kdc .dcr .mrw .erf .mef .mos .rwl .iiq .raw', 'raw', 'raw', None, 'ne', False, False, False,
      '12–16 b/kanál (Bayer)', 'EXIF, vložený náhled JPEG', '',
      'Nezpracovaná data snímače (Canon, Nikon, Sony, Fuji, Olympus, Panasonic, Pentax, Adobe DNG…). '
      'Pro rychlost se zobrazuje vložený náhled JPEG; plné vyvolání přes LibRaw je volba.'),
    # --- medicína ---
    F('dicom', 'DICOM', '.dcm .dicom', 'medical', 'dicom', None, 'obojí', False, False, True,
      '8–16 b, okno/úroveň', 'hlavička DICOM (pacient, studie, přístroj)', '1993',
      'Standard medicínského zobrazování (CT, MR, RTG, US). Obsahuje osobní údaje pacienta – '
      'při sdílení pozor.', 'application/dicom'),
    # --- dokumenty ---
    F('pdf', 'PDF', '.pdf', 'pdf', 'pdf', 'PDF', 'obojí', True, False, True,
      'vektor + rastr', 'informace dokumentu, XMP', '1993',
      'Portable Document Format (ISO 32000). Vykresluje se jádrem PDFium. Obrázek lze uložit '
      'jako jednostránkové PDF.', 'application/pdf'),
    F('docx', 'Word (OOXML)', '.docx .docm .dotx', 'office', 'office', None, '', False, False, True,
      '', 'docProps (autor, název, datum)', '2007',
      'Dokument Microsoft Word: ZIP s XML. Náhled skládá PicsViewer sám (text, nadpisy, tabulky, obrázky).'),
    F('xlsx', 'Excel (OOXML)', '.xlsx .xlsm .xltx', 'office', 'office', None, '', False, False, True,
      '', 'docProps', '2007', 'Sešit Microsoft Excel: ZIP s XML. Náhled = mřížka listu, list = strana.'),
    F('pptx', 'PowerPoint (OOXML)', '.pptx .pptm .ppsx', 'office', 'office', None, '', False, False, True,
      '', 'docProps, vložená miniatura', '2007',
      'Prezentace PowerPoint: ZIP s XML. Náhled skládá texty a obrázky snímků.'),
    F('odf', 'OpenDocument', '.odt .ods .odp .odg', 'office', 'office', None, '', False, False, True,
      '', 'meta.xml, vždy vložená miniatura', '2005', 'Dokumenty LibreOffice / OpenOffice (ZIP s XML).'),
    F('epub', 'EPUB e-kniha', '.epub', 'office', 'epub', None, '', False, False, False,
      '', 'OPF (autor, název)', '2007', 'Elektronická kniha (ZIP s XHTML). Náhled = obálka.'),
    F('rtf', 'Rich Text Format', '.rtf', 'text', 'text', None, '', False, False, True,
      '', '', '1987', 'Textový formát Microsoftu s řídicími slovy; náhled ukazuje prostý text.'),
    F('csv', 'CSV / TSV', '.csv .tsv', 'text', 'text', None, '', False, False, True,
      '', '', '1972', 'Tabulková data oddělená čárkou, středníkem nebo tabulátorem.'),
    F('text', 'Text', '.txt .md .log .ini .cfg .json .xml .html .htm .yaml .yml .toml .py .js .css '
      '.c .h .cpp .cs .java .sql .bat .cmd .ps1 .sh .tex .srt', 'text', 'text', None, '', False, False, True,
      '', '', '', 'Prostý text; náhled jako stránka s neproporcionálním písmem.'),
    # --- archivy ---
    F('zip', 'ZIP / CBZ', '.zip .cbz', 'archive', 'archive', None, 'ne', False, False, False,
      '', 'komentář archivu', '1989', 'Archiv ZIP (Deflate). Obsah se prochází jako složka; CBZ = komiks.'),
    F('7z', '7-Zip / CB7', '.7z .cb7', 'archive', 'archive', None, 'ne', False, False, False,
      '', '', '1999', 'Archiv 7-Zip (LZMA/LZMA2). Obsah se prochází jako složka.'),
    F('rar', 'RAR / CBR', '.rar .cbr', 'archive', 'archive', None, 'ne', False, False, False,
      '', 'komentář archivu', '1993', 'Archiv RAR (i RAR5); CBR = komiks. Čte se přes nainstalovaný 7-Zip '
      '(7-zip.org) nebo 7z.exe + 7z.dll vedle programu; archivy s heslem neotevře.'),
    F('tar', 'TAR', '.tar .tgz .tbz2 .txz .gz .bz2 .xz', 'archive', 'archive', None, 'ne', False, False, False,
      '', '', '1979', 'Unixový archiv, případně komprimovaný gzip/bzip2/xz.'),
    # --- ostatní: náhled přes Windows ---
    F('video', 'Video', '.mp4 .m4v .mov .avi .mkv .wmv .webm .mpg .mpeg .3gp .flv .ts', 'other', 'shell',
      None, 'ano', False, True, False, '', 'kontejner', '',
      'Video: miniaturu a náhled dodá Windows (stejně jako Průzkumník); přehrání otevře výchozí přehrávač.'),
    F('legacyoffice', 'Starý Office', '.doc .xls .ppt .vsd .pub', 'other', 'shell', None, '', False, False, False,
      '', 'OLE vlastnosti', '1997', 'Binární formáty Office 97–2003; náhled jen pokud ho dodá Windows.'),
]

# Volby zápisu podle zapisovače: (klíč, popisek, typ, výchozí, rozsah/volby)
SAVE_OPTS = {
    'JPEG': [('quality', 'Kvalita', 'int', 90, (1, 100)),
             ('subsampling', 'Podvzorkování barev', 'choice', 'auto', ['auto', '4:4:4', '4:2:2', '4:2:0']),
             ('progressive', 'Progresivní', 'bool', False, None),
             ('optimize', 'Optimalizovat Huffmanovy tabulky', 'bool', True, None)],
    'PNG': [('compress_level', 'Úroveň komprese (0–9)', 'int', 4, (0, 9)),
            ('optimize', 'Optimalizovat (pomalejší)', 'bool', False, None)],
    'WEBP': [('lossless', 'Bezztrátově', 'bool', False, None),
             ('quality', 'Kvalita', 'int', 85, (1, 100)),
             ('method', 'Úsilí kodéru (0–6)', 'int', 4, (0, 6))],
    'AVIF': [('quality', 'Kvalita', 'int', 75, (1, 100)),
             ('speed', 'Rychlost kodéru (0–10)', 'int', 6, (0, 10))],
    'HEIF': [('quality', 'Kvalita', 'int', 85, (1, 100))],
    'JXL': [('lossless', 'Bezztrátově', 'bool', False, None),
            ('quality', 'Kvalita', 'int', 90, (1, 100)),
            ('effort', 'Úsilí kodéru (1–9)', 'int', 7, (1, 9))],
    'JPEG2000': [('quality_mode', 'Režim', 'choice', 'rates', ['rates', 'dB']),
                 ('irreversible', 'Ztrátově (vlnka 9/7)', 'bool', False, None)],
    'TIFF': [('compression', 'Komprese', 'choice', 'tiff_lzw',
              ['raw', 'tiff_lzw', 'tiff_adobe_deflate', 'packbits', 'jpeg', 'group4'])],
    'GIF': [('optimize', 'Optimalizovat paletu', 'bool', True, None)],
    'BMP': [], 'TGA': [('compression', 'Komprese', 'choice', 'tga_rle', ['none', 'tga_rle'])],
    'ICO': [('sizes', 'Velikosti ikon', 'choice', '16,32,48,256', ['16,32,48,256', '16,32,48', '256'])],
    'ICNS': [], 'PCX': [], 'PPM': [], 'QOI': [], 'DDS': [], 'SGI': [], 'XBM': [], 'IM': [], 'MSP': [],
    'PDF': [('resolution', 'Rozlišení (DPI)', 'int', 150, (36, 1200))],
}
SAVE_TIPS = {('TIFF', 'compression'): 'Komprese jpeg umí jen 8bitové barvy a šedou, group4 jen čistě černobílý obrázek. '
                                      'Ostatní se místo toho uloží bez ztráty s kompresí LZW.'}

_BY_EXT = {}
for _f in FORMATS:
    for _e in _f.exts:
        _BY_EXT.setdefault(_e, _f)
_BY_ID = {f.id: f for f in FORMATS}
_BY_WRITER = {}
for _f in FORMATS:
    if _f.write and _f.write not in _BY_WRITER:
        _BY_WRITER[_f.write] = _f

COMPOUND_EXTS = ('.tar.gz', '.tar.bz2', '.tar.xz')


def ext_of(name):
    low = name.lower()
    for c in COMPOUND_EXTS:
        if low.endswith(c):
            return c
    dot = low.rfind('.')
    return low[dot:] if dot > max(low.rfind('/'), low.rfind('\\')) else ''


def by_ext(ext):
    if ext in COMPOUND_EXTS:
        return _BY_ID['tar']
    return _BY_EXT.get(ext.lower())


def for_name(name):
    return by_ext(ext_of(name))


def by_writer(writer):
    return _BY_WRITER.get(writer)


def writable_formats():
    return [f for f in FORMATS if f.writable]


def known_exts(cats=None):
    out = set()
    for f in FORMATS:
        if cats is None or f.cat in cats:
            out.update(f.exts)
    return out


def default_ext(fmt):
    return fmt.exts[0]


def file_filter(writable=False):
    """Filtr pro dialog souborů Qt."""
    fmts = writable_formats() if writable else [f for f in FORMATS if f.readable]
    parts = []
    if not writable:
        allx = ' '.join('*' + e for f in fmts for e in f.exts)
        parts.append(f'Všechny podporované ({allx})')
    for f in fmts:
        parts.append(f"{f.name} ({' '.join('*' + e for e in f.exts)})")
    parts.append('Všechny soubory (*)')
    return ';;'.join(parts)
