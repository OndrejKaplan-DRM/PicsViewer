"""Načítání obrázků a dokumentů pro prohlížeč i miniatury, převod pro zobrazení.

Těžké knihovny (HEIF, JPEG XL, PDFium, LibRaw, pydicom) se importují až při prvním použití,
aby program startoval rychle.
"""
import io
import threading
from dataclasses import dataclass, field

from PIL import Image, ImageCms

from . import formatdb, photoinfo, vfs

Image.MAX_IMAGE_PIXELS = 600_000_000   # panoramata ano, dekompresní bomby ne
_plugins_lock = threading.Lock()
_plugins_done = False
PDF_LOCK = threading.Lock()            # PDFium není vláknově bezpečné
FINE_SIDE = 4200                       # strana PDF se pro výkres a staré fotky vykreslí podrobněji než pro prohlížení
_SRGB = None
_icc_cache = {}


def ensure_plugins():
    global _plugins_done
    if _plugins_done:
        return
    with _plugins_lock:
        if _plugins_done:
            return
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except Exception:   # noqa: BLE001 – chybějící zásuvný modul = formát se jen nečte
            pass
        try:
            _register_jxl()
        except Exception:   # noqa: BLE001
            pass
        Image.init()
        _plugins_done = True


def _register_jxl():
    from pillow_jxl import JpegXLImagePlugin as plugin

    class JxlFile(plugin.JXLImageFile):
        """Zásuvný modul popis a štítky (XMP) při otevření zahodí a úprava by je pak ze souboru smazala."""

        def _open(self):
            super()._open()
            for key, value in photoinfo.jxl(self.fc).items():
                self.info.setdefault(key, value)

    Image.register_open('JXL', JxlFile, plugin._accept)


class LoadError(Exception):
    pass


@dataclass
class Doc:
    """Otevřený soubor: počet stran/snímků, animace a technické informace."""
    entry: vfs.Entry
    fmt: object
    kind: str                      # image, svg, pdf, raw, dicom, office, text, epub, archive, shell
    pages: int = 1
    animated: bool = False
    durations: list = field(default_factory=list)
    info: dict = field(default_factory=dict)
    _pil: object = None            # otevřený Image (líné čtení snímků)
    _pdf: object = None
    _pages_cache: list = None      # předpřipravené strany (dokumenty)
    _data: bytes = None

    def close(self):
        # Jednosnímkový obrázek po load() už soubor nedrží a jeho data může dál používat prohlížeč;
        # zavírají se jen vícesnímkové (drží otevřený soubor kvůli seek).
        try:
            if self._pil is not None and (self.pages > 1 or self.animated):
                self._pil.close()
                self._pil = None
        except Exception:   # noqa: BLE001
            pass
        if self._pdf is not None:
            with PDF_LOCK:
                self._pdf.close()
            self._pdf = None

    def detach(self):
        """Pustí soubor z ruky, údaje (EXIF, počet stran) a vykreslenou stranu si nechá. Otevřený soubor ve Windows nejde
        uložit, přejmenovat ani smazat. Další stranu už pak vykreslit nejde, na tu je nové `open_doc`."""
        if self._pil is None:
            self.close()
            return
        try:
            ex = self._pil.getexif()                # části EXIF se čtou ze souboru až na požádání: vyzvednout teď
            for ifd in (0x8769, 0x8825, 0xA005):
                ex.get_ifd(ifd)
        except Exception:   # noqa: BLE001 – vadný EXIF
            pass
        self._pil.__exit__(None, None, None)        # zavře jen soubor; close() by zahodil i obraz


# ---------- otevření ----------
def open_doc(entry: vfs.Entry, exif_rotate=True, raw_full=False, in_memory=False) -> Doc:
    """`in_memory`: obrázek se čte z paměti, ne ze souboru (animace hraje dlouho a soubor by celou dobu držela)."""
    ensure_plugins()
    fmt = entry.fmt
    reader = fmt.read if fmt else 'pil'
    try:
        if reader in ('pil', 'pilwin', 'pilgs'):
            return _open_pil(entry, fmt, in_memory)
        if reader == 'svg':
            return Doc(entry, fmt, 'svg', 1, _data=vfs.read_bytes(entry))
        if reader == 'pdf':
            return _open_pdf(entry, fmt)
        if reader == 'raw':
            return Doc(entry, fmt, 'raw', 1, info={'raw_full': raw_full}, _data=vfs.read_bytes(entry))
        if reader == 'dicom':
            return _open_dicom(entry, fmt)
        if reader in ('office', 'epub', 'text'):
            from . import docrender
            pages, props = docrender.render_pages(entry)
            return Doc(entry, fmt, reader, max(1, len(pages)), info={'props': props}, _pages_cache=pages)
        if reader == 'archive':
            return Doc(entry, fmt, 'archive', 1)
        return Doc(entry, fmt, 'shell', 1)
    except LoadError:
        raise
    except Exception as e:   # noqa: BLE001 – každá chyba dekodéru = čitelná zpráva, ne pád
        raise LoadError(friendly_error(e)) from e


def friendly_error(e) -> str:
    s = str(e)
    if 'Ghostscript' in s:
        return 'Vykreslení PostScriptu (EPS/PS) potřebuje nainstalovaný Ghostscript (gswin64c.exe v PATH).'
    if isinstance(e, MemoryError):
        return 'Obrázek je příliš velký pro dostupnou paměť.'
    if isinstance(e, Image.DecompressionBombError):
        return 'Obrázek má extrémní rozměry (ochrana proti dekompresní bombě).'
    if isinstance(e, FileNotFoundError):
        return 'Soubor už neexistuje.'
    if isinstance(e, PermissionError):
        return 'K souboru není přístup (oprávnění nebo ho má otevřený jiný program).'
    return f'{type(e).__name__}: {s}'


def _open_image(entry, in_memory=False):
    im = Image.open(io.BytesIO(vfs.read_bytes(entry)) if in_memory else vfs.open_source(entry))
    if getattr(im, 'filename', ''):
        im.filename = ''        # bez jména Pillow soubor nenamapuje do paměti (mapa by ho ve Windows zamkla)
    return im


def _open_pil(entry, fmt, in_memory=False):
    try:
        im = _open_image(entry, in_memory)
    except Image.UnidentifiedImageError as e:
        raise LoadError('Soubor není rozpoznaný obrázek nebo je poškozený.') from e
    n = getattr(im, 'n_frames', 1) or 1
    animated = bool(getattr(im, 'is_animated', False)) and im.format in ('GIF', 'PNG', 'WEBP', 'FLI', 'AVIF', 'JXL')
    doc = Doc(entry, fmt or formatdb.by_writer(im.format), 'image', n, animated, _pil=im)
    doc.info = {'format': im.format, 'mode': im.mode, 'size': im.size}
    return doc


def _open_pdf(entry, fmt):
    import pypdfium2 as pdfium
    src = entry.real if not entry.inner else vfs.read_bytes(entry)
    with PDF_LOCK:
        pdf = pdfium.PdfDocument(src)
        n = len(pdf)
        meta = {}
        try:
            meta = {k: v for k, v in pdf.get_metadata_dict().items() if v}
        except Exception:   # noqa: BLE001
            pass
    return Doc(entry, fmt, 'pdf', max(1, n), info={'pdf_meta': meta}, _pdf=pdf)


def _open_dicom(entry, fmt):
    import pydicom
    ds = pydicom.dcmread(vfs.open_source(entry), force=True)
    n = int(getattr(ds, 'NumberOfFrames', 1) or 1)
    return Doc(entry, fmt, 'dicom', n, info={'dicom': ds}, _data=None)


# ---------- vykreslení strany / snímku ----------
def render(doc: Doc, page=0, max_side=None, exif_rotate=True) -> Image.Image:
    """Plné rozlišení (nebo omezené max_side) strany/snímku v původním režimu barev."""
    try:
        return _render(doc, page, max_side, exif_rotate)
    except LoadError:
        raise
    except Exception as e:   # noqa: BLE001 – dekodér selže až při čtení dat (EPS, poškozený soubor)
        raise LoadError(friendly_error(e)) from e


def _render(doc, page, max_side, exif_rotate):
    k = doc.kind
    if k == 'image':
        im = doc._pil
        if doc.pages > 1:
            im.seek(min(page, doc.pages - 1))
        if max_side and im.format == 'JPEG':
            im.draft(im.mode if im.mode in ('RGB', 'L', 'CMYK') else 'RGB', (max_side, max_side))
        if im.format == 'WMF':
            im.load()
        out = im.copy() if doc.pages > 1 or doc.animated else _loaded(im)
        if out.mode in ('I;16B', 'I;16L', 'I;16N'):               # jiné pořadí bajtů neumí Pillow skoro nic
            out = out.convert('I').convert('I;16')
        out = photoinfo.attach(out, im)
        if exif_rotate and not doc.animated:
            out = _exif_transpose(out, im)
        return out
    if k == 'svg':
        return render_svg(doc._data, max_side or 2400)
    if k == 'pdf':
        return render_pdf_page(doc, page, max_side or 2400)
    if k == 'raw':
        return render_raw(doc._data, full=doc.info.get('raw_full'), max_side=max_side)
    if k == 'dicom':
        return render_dicom(doc.info['dicom'], page)
    if k in ('office', 'epub', 'text'):
        if not doc._pages_cache:
            raise LoadError('Dokument nemá žádný obsah k zobrazení.')
        return doc._pages_cache[min(page, len(doc._pages_cache) - 1)].copy()
    if k == 'archive':
        im = archive_cover(doc.entry, max_side or 2400)
        if im is None:
            raise LoadError('Archiv neobsahuje žádný obrázek.')
        return im
    from . import winshell
    im = winshell.thumbnail(doc.entry.real, max_side or 1024) if not doc.entry.inner else None
    if im is None:
        raise LoadError('Pro tento typ souboru není k dispozici náhled.')
    return im


def _loaded(im):
    im.load()
    return im


def _exif_transpose(out, src):
    try:
        ori = src.getexif().get(0x0112, 1)
    except Exception:   # noqa: BLE001
        ori = 1
    if ori in (2, 3, 4, 5, 6, 7, 8):
        method = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180,
                  4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE,
                  6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
                  8: Image.Transpose.ROTATE_90}[ori]
        info = dict(out.info)
        out = out.transpose(method)
        out.info.update(info)
    return out


def exif_orientation(im) -> int:
    try:
        return int(im.getexif().get(0x0112, 1))
    except Exception:   # noqa: BLE001
        return 1


def render_svg(data: bytes, max_side: int) -> Image.Image:
    from PySide6.QtCore import QByteArray, QRectF
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    if data[:2] == b'\x1f\x8b':
        import gzip
        data = gzip.decompress(data)
    r = QSvgRenderer(QByteArray(data))
    if not r.isValid():
        raise LoadError('Neplatné SVG.')
    sz = r.defaultSize()
    w, h = max(1, sz.width()), max(1, sz.height())
    s = max_side / max(w, h)
    w, h = max(1, round(w * s)), max(1, round(h * s))
    img = QImage(w, h, QImage.Format.Format_RGBA8888)
    img.fill(0xffffffff if b'urn:picsviewer:vykres' in data[:800] else 0)          # výkres z okna Výkres leží na bílém papíře
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, w, h))
    p.end()
    return qimage_to_pil(img)


def qimage_to_pil(img) -> Image.Image:
    from PySide6.QtGui import QImage
    if img.format() != QImage.Format.Format_RGBA8888:
        img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    ptr = img.constBits()
    data = bytes(ptr)[: img.bytesPerLine() * h]
    return Image.frombuffer('RGBA', (w, h), data, 'raw', 'RGBA', img.bytesPerLine(), 1).copy()


def render_pdf_page(doc: Doc, page: int, max_side: int) -> Image.Image:
    with PDF_LOCK:
        pg = doc._pdf[min(page, doc.pages - 1)]
        w, h = pg.get_size()
        scale = max_side / max(w, h, 1)
        bmp = pg.render(scale=scale, fill_color=(255, 255, 255, 255), draw_annots=True)
        im = bmp.to_pil()
        pg.close()
    return im.convert('RGB')


def render_raw(data: bytes, full=False, max_side=None) -> Image.Image:
    import rawpy
    with rawpy.imread(io.BytesIO(data)) as raw:
        if not full:
            try:
                th = raw.extract_thumb()
                if th.format == rawpy.ThumbFormat.JPEG:
                    im = Image.open(io.BytesIO(th.data))
                    if max_side:
                        im.draft('RGB', (max_side, max_side))
                    im = _exif_transpose(_loaded(im), im)
                    return im
                if th.format == rawpy.ThumbFormat.BITMAP:
                    return Image.fromarray(th.data)
            except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError):
                pass
        rgb = raw.postprocess(use_camera_wb=True, half_size=bool(max_side and max_side < 2000), output_bps=8)
        return Image.fromarray(rgb)


def render_dicom(ds, frame=0) -> Image.Image:
    import numpy as np
    from pydicom.pixels import apply_modality_lut, apply_voi_lut
    arr = ds.pixel_array
    nf = int(getattr(ds, 'NumberOfFrames', 1) or 1)
    if nf > 1:
        arr = arr[min(frame, nf - 1)]
    photometric = str(getattr(ds, 'PhotometricInterpretation', 'MONOCHROME2'))
    if arr.ndim == 3 and arr.shape[-1] in (3, 4):
        return Image.fromarray(arr.astype('uint8'))
    arr = apply_modality_lut(arr, ds)
    try:
        arr = apply_voi_lut(arr, ds)
    except Exception:   # noqa: BLE001
        pass
    arr = arr.astype('float64')
    lo, hi = float(arr.min()), float(arr.max())
    arr = (arr - lo) / (hi - lo or 1) * 255.0
    if photometric == 'MONOCHROME1':
        arr = 255.0 - arr
    return Image.fromarray(np.clip(arr, 0, 255).astype('uint8'), 'L')


def archive_cover(entry: vfs.Entry, max_side: int):
    """První obrázek v archivu (CBZ, ZIP s fotkami) – pro miniaturu archivu."""
    arc = vfs.get_archive(entry.real)
    names = sorted((n for n in arc.members if formatdb.ext_of(n) in IMAGE_EXTS), key=vfs.natural_key)
    if not names:
        return None
    im = Image.open(io.BytesIO(arc.read(names[0])))
    im.draft('RGB', (max_side, max_side))
    return _exif_transpose(_loaded(im), im)


IMAGE_EXTS = {e for f in formatdb.FORMATS if f.read == 'pil' for e in f.exts}


# ---------- převod pro zobrazení ----------
def to_display(im: Image.Image, color_manage=True) -> Image.Image:
    """Převede libovolný režim Pillow na L / RGB / RGBA pro obrazovku (16 b, float, CMYK, Lab, paleta…)."""
    mode = im.mode
    icc = im.info.get('icc_profile') if color_manage else None
    if mode in ('I;16', 'I;16B', 'I;16L', 'I;16N', 'I', 'F'):
        im = im.convert('I') if mode in ('I;16B', 'I;16L', 'I;16N') else im
        lo, hi = im.getextrema()
        if mode == 'F' or lo < 0:
            span = (hi - lo) or 1
            im = im.convert('F').point(lambda v: (v - lo) * 255.0 / span)
        else:
            k = 255.0 / (hi if hi > 255 else 255)
            im = im.convert('I').point(lambda v: v * k)
        return im.convert('L')
    if mode == '1':
        return im.convert('L')
    if mode in ('P', 'PA', 'LA', 'La', 'RGBa'):
        im = im.convert('RGBA')
    elif mode in ('RGBX', 'YCbCr', 'LAB', 'HSV'):
        im = im.convert('RGB')
    elif mode == 'CMYK':
        if icc:
            out = _icc_convert(im, icc, 'RGB')
            if out is not None:
                return out
        return im.convert('RGB')
    if icc and im.mode in ('RGB', 'RGBA'):
        out = _icc_convert(im, icc, im.mode)
        if out is not None:
            return out
    return im


def _icc_convert(im, icc: bytes, out_mode):
    global _SRGB
    try:
        key = (hash(icc), im.mode, out_mode)
        tr = _icc_cache.get(key)
        if tr is None:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            desc = (ImageCms.getProfileDescription(src) or '').lower()
            if 'srgb' in desc and im.mode == out_mode:
                _icc_cache[key] = False
                return None
            if _SRGB is None:
                _SRGB = ImageCms.createProfile('sRGB')
            tr = ImageCms.buildTransform(src, _SRGB, im.mode, out_mode)
            _icc_cache[key] = tr
        if tr is False:
            return None
        return ImageCms.applyTransform(im, tr)
    except Exception:   # noqa: BLE001 – vadný profil = zobrazit bez převodu
        return None


# ---------- miniatury ----------
def thumbnail(entry: vfs.Entry, px: int, shell=True):
    """Vrátí (miniatura PIL v RGB/RGBA/L, meta {w, h, taken}) nebo (None, meta)."""
    ensure_plugins()
    fmt = entry.fmt
    meta = {}
    reader = fmt.read if fmt else ''
    if entry.kind == 'archive':
        return _thumb_from(archive_cover(entry, px * 2), px), meta
    if reader in ('pil', 'pilwin', 'pilgs'):
        with _open_image(entry) as im:              # bez `with` zůstane soubor s více stranami otevřený
            meta['w'], meta['h'] = im.size
            meta['taken'] = exif_taken(im)
            if im.format == 'JPEG':
                im.draft('RGB' if im.mode != 'L' else 'L', (px, px))
            elif getattr(im, 'n_frames', 1) > 1:
                im.seek(0)
            im.load()
            turn = im.format in ('JPEG', 'TIFF', 'WEBP', 'PNG', 'HEIF', 'AVIF', 'JXL', 'MPO')
            return _thumb_from(_exif_transpose(im, im) if turn else im, px), meta
    if reader in ('svg', 'pdf', 'raw', 'dicom', 'office', 'epub', 'text'):
        if reader in ('office', 'epub', 'text'):
            from . import docrender
            im = docrender.thumbnail(entry, px)
            if im is not None:
                return _thumb_from(_doc_crop(im, entry), px), meta
            doc = open_doc(entry)
        else:
            doc = open_doc(entry)
        try:
            im = render(doc, 0, max_side=max(px * 2, 256))
            if reader == 'raw':
                meta |= {'w': im.width, 'h': im.height, **probe(entry)}
            if reader == 'pdf':
                meta['pages'] = doc.pages
            return _thumb_from(im, px), meta
        finally:
            doc.close()
    if shell and not entry.inner:
        from . import winshell
        im = winshell.thumbnail(entry.real, px)
        return (_thumb_from(im, px) if im is not None else None), meta
    return None, meta


def _doc_crop(im, entry):
    """Miniatura textu: horní část stránky, aby bylo písmo čitelné (vložené miniatury se neořezávají)."""
    from .office import PAGE_H, PAGE_W
    if entry.ext in ('.pptx', '.pptm', '.ppsx', '.epub', '.xlsx', '.xlsm', '.xltx', '.csv', '.tsv', '.ods', '.odp',
                     '.odg') or abs(im.width / im.height - PAGE_W / PAGE_H) > 0.02:
        return im      # snímky, obálky, oříznuté tabulky a vložené miniatury beze změny
    w, h = im.size
    if w <= h:
        return im.crop((0, 0, w, int(w * 0.85)))
    return im.crop((0, 0, int(w * 0.55), int(h * 0.55)))


def _thumb_from(im, px):
    if im is None:
        return None
    im = to_display(im, color_manage=False)
    if im.width > px or im.height > px:
        im.thumbnail((px, px), Image.Resampling.BILINEAR, reducing_gap=2.0)
    return im


def exif_taken(im) -> str:
    """Datum pořízení „1974:07:01 12:00:00“; když není celé známé, je za svislou čarou, co z něj platí (viz `popis.taken`)."""
    from . import popis
    try:
        return popis.taken(im)
    except Exception:   # noqa: BLE001
        return ''


def header(entry: vfs.Entry):
    """Obrázek otevřený jen kvůli údajům. U PNG by na ně Pillow dekódoval celý obraz (sken A4 asi 0,3 s), proto z bloků souboru."""
    ensure_plugins()
    im = Image.open(vfs.open_source(entry))
    if im.format == 'PNG' and not entry.inner:
        from .aidetect import read_blocks
        b = read_blocks(entry.real)
        im.info.setdefault('exif', b.exif[0] if b.exif else b'')
        if b.xmp:
            im.info.setdefault(photoinfo.XMP_TEXT, b.xmp[0].decode('utf-8', 'replace'))
    return im


def probe(entry: vfs.Entry):
    """Rychlé zjištění rozměrů a data bez dekódování (jen hlavička)."""
    if entry.fmt and entry.fmt.read in ('pil', 'pilwin', 'pilgs'):
        try:
            with header(entry) as im:
                return {'w': im.width, 'h': im.height, 'mode': im.mode, 'taken': exif_taken(im)}
        except Exception:   # noqa: BLE001
            return {}
    if entry.fmt and entry.fmt.read == 'raw' and not entry.inner:
        from .inplace import raw_taken
        return {'taken': raw_taken(entry.real)}
    return {}
