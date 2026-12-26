"""Technické informace o souboru: soubor, obrázek, EXIF, GPS, další metadata, dokumenty, DICOM.

Výstup: seznam sekcí [(název, [(klíč, hodnota), …])] – panel informací, okno Informace
i kopírování do schránky berou totéž.
"""
import datetime
import hashlib
import os

from PIL import ExifTags, Image

from . import formatdb, vfs

MODE_DESC = {
    '1': ('černobílý', 1, 1), 'L': ('stupně šedi', 8, 1), 'P': ('paleta', 8, 1), 'RGB': ('RGB', 24, 3),
    'RGBA': ('RGB + alfa', 32, 4), 'CMYK': ('CMYK', 32, 4), 'YCbCr': ('YCbCr', 24, 3), 'LAB': ('Lab', 24, 3),
    'HSV': ('HSV', 24, 3), 'I': ('šedá 32 b celočíselná', 32, 1), 'F': ('šedá 32 b plovoucí', 32, 1),
    'LA': ('šedá + alfa', 16, 2), 'PA': ('paleta + alfa', 16, 2), 'RGBX': ('RGB (vycpané)', 32, 4),
    'I;16': ('šedá 16 b', 16, 1), 'I;16B': ('šedá 16 b (BE)', 16, 1), 'I;16L': ('šedá 16 b', 16, 1),
    'I;16N': ('šedá 16 b', 16, 1), 'RGBa': ('RGB + předn. alfa', 32, 4), 'La': ('šedá + předn. alfa', 16, 2),
}
ATTR_BITS = [(0x1, 'R jen pro čtení'), (0x2, 'H skrytý'), (0x4, 'S systémový'), (0x20, 'A archivovat'),
             (0x800, 'C komprimovaný'), (0x4000, 'E šifrovaný'), (0x1000, 'O offline (cloud)'),
             (0x400, 'L odkaz')]
STD_LUMA = [16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
            14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
            49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99]


def num(v, dec=0):
    s = f'{v:,.{dec}f}'
    return s.replace(',', ' ').replace('.', ',')


def fmt_size(n: int) -> str:
    kb = n / 1024
    if n >= 1024 * 1024:
        return f'{num(kb, 1)} KB ({num(n / 1048576, 2)} MB; {num(n)} B)'
    return f'{num(kb, 1)} KB ({num(n)} B)'


def short_size(n: int) -> str:
    if n < 1024:
        return f'{n} B'
    if n < 1048576:
        return f'{num(n / 1024, 1)} KB'
    if n < 1 << 30:
        return f'{num(n / 1048576, 2)} MB'
    return f'{num(n / (1 << 30), 2)} GB'


def fmt_time(ts) -> str:
    if not ts:
        return ''
    return datetime.datetime.fromtimestamp(ts).strftime('%d.%m.%Y %H:%M:%S')


def fmt_taken(taken) -> str:
    """Datum z `imageio.exif_taken` pro člověka: „24.12.2024 18:05“, u staré fotky jen to, co je známé („červenec 1974“)."""
    day, _, sure = taken.partition('|')
    return sure or (f'{day[8:10]}.{day[5:7]}.{day[0:4]} {day[11:16]}' if len(day) >= 16 else day)


def _ratio(w, h):
    import math
    g = math.gcd(w, h) or 1
    a, b = w // g, h // g
    common = {(4, 3), (3, 2), (16, 9), (1, 1), (5, 4), (16, 10), (21, 9), (3, 4), (2, 3), (9, 16)}
    if (a, b) in common or max(a, b) <= 32:
        return f'{a}:{b}'
    return f'{w / h:.3f}:1'.replace('.', ',')


# ---------- sekce Soubor ----------
def file_section(entry: vfs.Entry):
    rows = [('Název', entry.name), ('Cesta', entry.vpath),
            ('Složka', os.path.dirname(entry.vpath))]
    fmt = entry.fmt
    rows.append(('Typ', f'{fmt.name} – {formatdb.CATEGORY_NAMES.get(fmt.cat, "")}' if fmt else 'neznámý'))
    rows.append(('Velikost', fmt_size(entry.size)))
    if entry.inner:
        rows.append(('V archivu', entry.real))
        rows.append(('Změněn', fmt_time(entry.mtime)))
        return rows
    try:
        st = os.stat(entry.real)
        created = getattr(st, 'st_birthtime', None) or (st.st_ctime if os.name == 'nt' else None)
        if created:
            rows.append(('Vytvořen', fmt_time(created)))
        rows.append(('Změněn', fmt_time(st.st_mtime)))
        rows.append(('Otevřen', fmt_time(st.st_atime)))
        attrs = getattr(st, 'st_file_attributes', None)
        if attrs is not None:
            rows.append(('Atributy', ', '.join(t for b, t in ATTR_BITS if attrs & b) or '–'))
        else:
            rows.append(('Oprávnění', oct(st.st_mode & 0o777)))
    except OSError as e:
        rows.append(('Chyba', str(e)))
    return rows


# ---------- sekce Obrázek ----------
def image_section(im: Image.Image, doc=None, shown=None):
    rows = []
    w, h = im.size
    if im.format:
        rows.append(('Formát', f'{im.format} ({getattr(im, "format_description", "") or ""})'))
    rows.append(('Rozměry', f'{num(w)} × {num(h)} px'))
    rows.append(('Megapixely', f'{num(w * h / 1e6, 2)} MP'))
    rows.append(('Poměr stran', _ratio(w, h)))
    desc, bpp, ch = MODE_DESC.get(im.mode, (im.mode, 0, len(im.getbands())))
    if im.mode == 'P':
        pal = im.getpalette() or []
        rows.append(('Barvy', f'paleta, {len(pal) // 3} barev'))
    rows.append(('Režim barev', f'{desc} ({im.mode})'))
    if bpp:
        per = f'{bpp // ch} b/kanál' if ch and bpp % ch == 0 and im.mode not in ('P', '1') else ''
        rows.append(('Barevná hloubka', f'{bpp} b/pixel' + (f' ({per}, {ch} kanály)' if per else '')))
    bits = im.info.get('bits')
    if bits:
        rows.append(('Bitů na vzorek (soubor)', str(bits)))
    dpi = im.info.get('dpi')
    if dpi:
        dx, dy = (float(dpi[0]), float(dpi[1])) if isinstance(dpi, tuple) else (float(dpi), float(dpi))
        rows.append(('Rozlišení', f'{num(dx)} × {num(dy)} DPI'))
        if dx > 1:
            rows.append(('Tisková velikost', f'{num(w / dx * 2.54, 1)} × {num(h / dy * 2.54, 1)} cm'))
    icc = im.info.get('icc_profile')
    if icc:
        rows.append(('Profil ICC', _icc_name(icc)))
    if 'transparency' in im.info or im.mode in ('RGBA', 'LA', 'PA', 'RGBa'):
        rows.append(('Průhlednost', 'ano'))
    n = getattr(im, 'n_frames', 1) or 1
    if n > 1:
        if getattr(im, 'is_animated', False) and doc is not None and doc.animated:
            loop = im.info.get('loop')
            rows.append(('Animace', f'{n} snímků' + (', smyčka nekonečně' if loop == 0 else '')))
        else:
            rows.append(('Strany / snímky', str(n)))
    comp = im.info.get('compression')
    if comp:
        rows.append(('Komprese', str(comp)))
    if im.format == 'JPEG':
        rows += _jpeg_rows(im)
    if im.format in ('PNG', 'GIF') and im.info.get('interlace'):
        rows.append(('Prokládání', 'ano'))
    if 'gamma' in im.info:
        rows.append(('Gama', str(im.info['gamma'])))
    if shown is not None and shown.size != im.size:
        rows.append(('Zobrazeno', f'{shown.width} × {shown.height} px (po otočení / vykreslení)'))
    return rows


def _jpeg_rows(im):
    rows = []
    try:
        from PIL import JpegImagePlugin
        s = JpegImagePlugin.get_sampling(im)
        rows.append(('Podvzorkování', {0: '4:4:4', 1: '4:2:2', 2: '4:2:0'}.get(s, '?')))
    except Exception:   # noqa: BLE001
        pass
    q = estimate_jpeg_quality(im)
    if q:
        rows.append(('Kvalita (odhad)', f'{q} %'))
    rows.append(('Progresivní', 'ano' if im.info.get('progressive') or im.info.get('progression') else 'ne'))
    return rows


def estimate_jpeg_quality(im):
    qt = getattr(im, 'quantization', None)
    if not qt or 0 not in qt:
        return None
    tbl = list(qt[0])
    if len(tbl) != 64:
        return None
    ratios = [t / s for t, s in zip(tbl, STD_LUMA)]
    scale = sum(ratios) / 64 * 100
    q = (200 - scale) / 2 if scale <= 100 else 5000 / scale
    return int(round(max(1, min(100, q))))


def _icc_name(icc):
    try:
        import io
        from PIL import ImageCms
        return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc))).strip()
    except Exception:   # noqa: BLE001
        return f'vložený ({len(icc)} B)'


# ---------- EXIF a GPS ----------
EXIF_MAIN = [  # (ifd, tag, popisek)
    (0, 0x010F, 'Výrobce'), (0, 0x0110, 'Model'), (0x8769, 0xA434, 'Objektiv'),
    (0x8769, 0x9003, 'Pořízeno'), (0x8769, 0x829A, 'Expozice'), (0x8769, 0x829D, 'Clona'),
    (0x8769, 0x8827, 'ISO'), (0x8769, 0x920A, 'Ohnisková vzdálenost'), (0x8769, 0xA405, 'Ekvivalent 35 mm'),
    (0x8769, 0x9204, 'Korekce expozice'), (0x8769, 0x9209, 'Blesk'), (0x8769, 0xA403, 'Vyvážení bílé'),
    (0x8769, 0x9207, 'Měření'), (0x8769, 0x8822, 'Program expozice'), (0, 0x0112, 'Orientace'),
    (0, 0x0131, 'Software'), (0, 0x013B, 'Autor'), (0, 0x8298, 'Copyright'),
]
IPTC_MAIN = {5: 'Název', 105: 'Nadpis', 120: 'Popis', 25: 'Klíčová slova', 80: 'Autor', 55: 'Datum vzniku', 92: 'Místo', 90: 'Město',
             101: 'Země', 116: 'Copyright'}
ORIENT = {1: 'normální', 2: 'zrcadleno', 3: 'otočeno 180°', 4: 'překlopeno svisle', 5: 'transpozice',
          6: 'otočit o 90° doprava', 7: 'transverze', 8: 'otočit o 90° doleva'}


def _exif_val(tag, v):
    try:
        if tag == 0x829A:
            f = float(v)
            return f'1/{round(1 / f)} s' if 0 < f < 1 else f'{num(f, 1)} s'
        if tag == 0x829D:
            return f'f/{float(v):.1f}'.replace('.', ',')
        if tag == 0x920A:
            return f'{num(float(v), 1)} mm'
        if tag == 0xA405:
            return f'{v} mm'
        if tag == 0x9204:
            return f'{float(v):+.1f} EV'.replace('.', ',')
        if tag == 0x9209:
            return 'ano' if int(v) & 1 else 'ne'
        if tag == 0xA403:
            return 'ručně' if int(v) else 'automaticky'
        if tag == 0x0112:
            return ORIENT.get(int(v), str(v))
        if tag in (0x9003, 0x9004, 0x0132):
            d = datetime.datetime.strptime(str(v).strip('\x00 ')[:19], '%Y:%m:%d %H:%M:%S')
            return d.strftime('%d.%m.%Y %H:%M:%S')
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    return readable(v, tag)


def readable(v, tag=0):
    """Text s háčky, i když ho zapsal jiný program; krátká čísla jako čísla a o dlouhých datech jen to, jak jsou velká."""
    if not isinstance(v, (str, bytes, bytearray)):
        return str(v)
    from . import photoinfo
    text = photoinfo.text(bytes(v) if isinstance(v, bytearray) else v, tag)
    if all(c.isprintable() or c in '\r\n\t' for c in text):
        return text
    return ' '.join(map(str, v)) if isinstance(v, (bytes, bytearray)) and len(v) <= 16 else f'({len(v)} B dat)'


def exif_sections(im: Image.Image):
    try:
        ex = im.getexif()
    except Exception:   # noqa: BLE001
        return [], [], []
    if not ex:
        return [], [], []
    ifds = {0: ex}
    for k in (0x8769, 0x8825):
        try:
            ifds[k] = ex.get_ifd(k)
        except Exception:   # noqa: BLE001
            ifds[k] = {}
    main = []
    for ifd, tag, label in EXIF_MAIN:
        v = ifds.get(ifd, {}).get(tag)
        if v not in (None, '', b''):
            main.append((label, _exif_val(tag, v)))
    gps = gps_rows(ifds.get(0x8825) or {})
    every = []
    for ifd in (0, 0x8769):
        for tag, v in ifds.get(ifd, {}).items():
            if tag in (0x8769, 0x8825, 0x927C, 0x02BC):   # ukazatele, MakerNote, XMP
                continue
            shown = _exif_val(tag, v)[:200] if tag != 0x83BB else ''                                    # IPTC má vlastní řádky
            if shown:
                every.append((ExifTags.TAGS.get(tag, f'0x{tag:04X}'), shown))
    return main, gps, every


def _dms(v):
    d, m, s = (float(x) for x in v)
    return d + m / 60 + s / 3600


def gps_rows(g):
    if not g or 2 not in g or 4 not in g:
        return []
    try:
        lat = _dms(g[2]) * (-1 if g.get(1) == 'S' else 1)
        lon = _dms(g[4]) * (-1 if g.get(3) == 'W' else 1)
    except (TypeError, ValueError, ZeroDivisionError):
        return []
    rows = [('Šířka', f'{lat:.6f}°'), ('Délka', f'{lon:.6f}°')]
    if 6 in g:
        try:
            rows.append(('Nadm. výška', f'{num(float(g[6]), 0)} m'))
        except (TypeError, ValueError):
            pass
    rows.append(('Mapy.cz', f'https://mapy.cz/zakladni?source=coor&id={lon:.6f},{lat:.6f}&x={lon:.6f}&y={lat:.6f}&z=16'))
    rows.append(('Google Maps', f'https://maps.google.com/?q={lat:.6f},{lon:.6f}'))
    return rows


def about_rows(entry, im):
    """Popis fotky a její datum, když je známý jen den, měsíc nebo rok: (řádky, jestli datum v EXIF nahrazují)."""
    from . import popis
    f = popis.of(entry.real, im) if entry.kind == 'file' and not entry.inner else popis.read(im) if im is not None else popis.Found()
    day, date = whole_day(f.day) if f.sure else '', f.sure or fmt_taken(f.moved)
    if day and date != day:
        date += f' (den není známý, fotka se řadí jako {day})'
    return [(k, v) for k, v in (('Text', f.text), ('Název', f.title), ('Komentář', f.comment), ('Datum', date)) if v], bool(date)


def whole_day(taken):
    """Den z okamžiku pořízení bez nul navíc: „1. 7. 1974“."""
    t = taken[:10]
    return f'{int(t[8:10])}. {int(t[5:7])}. {t[:4]}' if t.replace(':', '').isdigit() and len(t) == 10 else ''


def other_metadata(im: Image.Image):
    from . import photoinfo
    rows = [('IPTC – ' + IPTC_MAIN[k], ', '.join(v)) for k, v in photoinfo.iptc(im).items() if k in IPTC_MAIN and any(v)]
    for k, v in (im.info or {}).items():
        if k in ('icc_profile', 'exif', 'dpi', 'transparency', 'duration', 'loop', 'progressive', 'progression',
                 'jfif', 'jfif_version', 'jfif_unit', 'jfif_density', 'adobe', 'adobe_transform', 'compression',
                 'gamma', 'interlace', 'background', 'version', 'extension', 'bits', 'srgb', 'chromaticity',
                 'photoshop', 'resolution', 'Raw profile type iptc', 'Raw profile type 8bim', *photoinfo.KEEP):
            continue
        if k == photoinfo.XMP_TEXT and 'xmp' in im.info:
            continue
        if k in ('xmp', photoinfo.XMP_TEXT):
            s = v.decode('utf-8', 'replace') if isinstance(v, bytes) else str(v)
            rows.append(('XMP', f'{len(s)} znaků'))
            continue
        s = readable(v)
        if s:
            rows.append(({'comment': 'Komentář'}.get(k, str(k)), s[:2000]))
    return rows


def dicom_rows(ds):
    keys = [('PatientName', 'Pacient'), ('PatientID', 'ID pacienta'), ('PatientBirthDate', 'Datum narození'),
            ('Modality', 'Modalita'), ('StudyDescription', 'Studie'), ('SeriesDescription', 'Série'),
            ('StudyDate', 'Datum studie'), ('InstitutionName', 'Pracoviště'), ('Manufacturer', 'Výrobce'),
            ('ManufacturerModelName', 'Přístroj'), ('BodyPartExamined', 'Část těla'), ('Rows', 'Řádky'),
            ('Columns', 'Sloupce'), ('BitsStored', 'Bitů uloženo'), ('PhotometricInterpretation', 'Fotometrie'),
            ('PixelSpacing', 'Velikost pixelu (mm)'), ('SliceThickness', 'Tloušťka řezu (mm)'),
            ('WindowCenter', 'Střed okna'), ('WindowWidth', 'Šířka okna')]
    rows = []
    for k, label in keys:
        v = getattr(ds, k, None)
        if v not in (None, ''):
            rows.append((label, str(v)))
    try:
        rows.append(('Přenosová syntaxe', str(ds.file_meta.TransferSyntaxUID.name)))
    except AttributeError:
        pass
    return rows


# ---------- celek ----------
def tags_rows(entry):
    """Hodnocení, barva a štítky z XMP (soubor nebo vedlejší .xmp); prázdné = nic není nastaveno."""
    if entry.inner or entry.fmt is None or entry.fmt.cat not in ('image', 'raw'):
        return []
    from . import xmpmeta
    t = xmpmeta.read(entry.real)
    if not (t.rating or t.label or t.keywords):
        return []
    rows = [('Hodnocení', t.stars() or 'bez hodnocení')]
    if t.label:
        rows.append(('Barva', xmpmeta.LABELS.get(t.label, (t.label,))[0]))
    if t.keywords:
        rows.append(('Štítky', ', '.join(t.keywords)))
    rows.append(('Uloženo', 'v souboru (XMP)' if t.source == 'soubor' else 'vedle v ' + os.path.basename(
        xmpmeta.find_sidecar(entry.real))))
    return rows


def gather(entry: vfs.Entry, doc=None, pil=None, shown=None):
    sections = [('Soubor', file_section(entry))]
    tr = tags_rows(entry)
    if tr:
        sections.append(('Hodnocení a štítky', tr))
    nr = note_rows(entry)
    if nr:
        sections.append(('Poznámka', nr))
    about, dated = about_rows(entry, pil)
    if about:
        sections.insert(1, ('Popis', about))
    if pil is not None:
        sections.append(('Obrázek', image_section(pil, doc, shown)))
        if entry.fmt is not None and entry.fmt.cat == 'image':
            sections.append(('Původ (AI)', ai_rows(entry)))
        main, gps, every = exif_sections(pil)
        main = [row for row in main if not (dated and row[0] == 'Pořízeno')]
        if main:
            sections.append(('Fotoaparát (EXIF)', main))
        if gps:
            sections.append(('GPS', gps))
        other = other_metadata(pil)
        if other:
            sections.append(('Další metadata', other))
        if every:
            sections.append(('Všechny značky EXIF', every))
    elif shown is not None:
        sections.append(('Náhled', [('Rozměry vykreslení', f'{shown.width} × {shown.height} px')]))
    if pil is None and not dated and entry.fmt is not None and entry.fmt.cat == 'raw':
        from . import imageio
        taken = imageio.probe(entry).get('taken')
        sections += [('Fotoaparát (EXIF)', [('Pořízeno', fmt_taken(taken))])] if taken else []
    if doc is not None:
        if doc.pages > 1 and pil is None:
            sections.append(('Dokument', [('Strany', str(doc.pages))]))
        meta = doc.info.get('pdf_meta') or doc.info.get('props') or {}
        if meta:
            sections.append(('Vlastnosti dokumentu', [(k, pdf_date(str(v))) for k, v in meta.items()]))
        if doc.kind == 'dicom':
            sections.append(('DICOM', dicom_rows(doc.info['dicom'])))
    fmt = entry.fmt
    if fmt:
        sections.append(('Formát', format_rows(fmt)))
    return sections


def note_rows(entry):
    """Chytré poznámky k souboru (složka _PicsViewer/PracovniPoznamky vedle fotky)."""
    if entry.inner is not None or entry.kind != 'file':
        return []
    from . import notes
    try:
        ns = notes.find(entry.real)
    except OSError:
        return []
    rows = []
    for n in ns:
        rows.append(('Text', n.text.strip()[:400]))
        rows.append(('Změněno', n.changed + (f' · souborů {len(n.files)}' if len(n.files) > 1 else '')))
    return rows


def pdf_date(v):
    """PDF datum „D:20240131142500+01'00'“ → „31.01.2024 14:25:00“; jiné hodnoty beze změny."""
    import re
    m = re.match(r"^D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?", v)
    if not m:
        return v
    y, mo, d, h, mi, se = (m.group(i) or '00' for i in range(1, 7))
    return f'{d if d != "00" else "01"}.{mo if mo != "00" else "01"}.{y} {h}:{mi}:{se}'


def ai_rows(entry):
    from . import aidetect
    try:
        return aidetect.analyze_entry(entry).rows()
    except Exception as e:   # noqa: BLE001 – rozbor původu nesmí shodit panel informací
        return [('Verdikt', f'nelze zjistit ({e})')]


def format_rows(fmt):
    return [('Název', fmt.name), ('Přípony', ' '.join(fmt.exts)),
            ('Kategorie', formatdb.CATEGORY_NAMES.get(fmt.cat, fmt.cat)),
            ('Čtení / zápis', 'čte' + (' i zapisuje' if fmt.writable else ' (jen čtení)')),
            ('Komprese', {'ano': 'ztrátová', 'ne': 'bezztrátová', 'obojí': 'ztrátová i bezztrátová'}.get(fmt.lossy, '–')),
            ('Průhlednost', 'ano' if fmt.alpha else 'ne'), ('Animace', 'ano' if fmt.anim else 'ne'),
            ('Více stran', 'ano' if fmt.multi else 'ne'), ('Barevná hloubka', fmt.bits or '–'),
            ('Metadata', fmt.meta or '–'), ('Rok vzniku', fmt.year or '–'), ('MIME', fmt.mime or '–'),
            ('Popis', fmt.desc)]


def as_text(sections) -> str:
    out = []
    for name, rows in sections:
        out.append(f'[{name}]')
        out += [f'{k}: {v}' for k, v in rows]
        out.append('')
    return '\n'.join(out)


def file_hashes(entry: vfs.Entry):
    h = {'MD5': hashlib.md5(), 'SHA-1': hashlib.sha1(), 'SHA-256': hashlib.sha256()}
    if entry.inner:
        data = vfs.read_bytes(entry)
        for x in h.values():
            x.update(data)
    else:
        with open(entry.real, 'rb') as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b''):
                for x in h.values():
                    x.update(chunk)
    return [(k, v.hexdigest()) for k, v in h.items()]
