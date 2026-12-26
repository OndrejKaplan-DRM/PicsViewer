"""Uložení obrázku do libovolného zapisovatelného formátu s volbami a převodem režimu barev.

Řeší, co jednotlivé formáty neumí (JPEG bez alfy, GIF jen paleta, XBM jen 1 bit…), zachování
nebo odstranění metadat a vynulování EXIF Orientation, když už jsou pixely otočené.
"""
import io
import os
import threading
from contextlib import contextmanager

from PIL import Image, ImageFile

from . import activity, formatdb, ops, photoinfo, safeio
from .imageio import ensure_plugins

MODES = {   # zapisovač -> povolené režimy (první = preferovaný cíl převodu)
    'JPEG': ['RGB', 'L', 'CMYK'], 'PNG': ['RGBA', 'RGB', 'L', 'LA', 'P', '1', 'I;16'],
    'GIF': ['P', 'L'], 'BMP': ['RGB', 'RGBA', 'L', 'P', '1'], 'TIFF': ['RGB', 'RGBA', 'L', 'LA', '1', 'P', 'CMYK', 'I;16', 'F'],
    'WEBP': ['RGB', 'RGBA'], 'AVIF': ['RGB', 'RGBA'], 'HEIF': ['RGB', 'RGBA'], 'JXL': ['RGB', 'RGBA', 'L', 'LA'],
    'JPEG2000': ['RGB', 'RGBA', 'L', 'LA', 'I;16'], 'ICO': ['RGBA'], 'ICNS': ['RGBA'],
    'TGA': ['RGB', 'RGBA', 'L', 'P'], 'PCX': ['RGB', 'L', 'P', '1'], 'PPM': ['RGB', 'L', '1', 'I;16'],
    'QOI': ['RGB', 'RGBA'], 'DDS': ['RGBA', 'RGB'], 'SGI': ['RGB', 'RGBA', 'L'], 'XBM': ['1'],
    'IM': ['RGB', 'L', 'P', '1'], 'MSP': ['1'], 'PDF': ['RGB', 'L', 'CMYK'], 'SPIDER': ['F'],
}
EXIF_OK = {'JPEG', 'PNG', 'WEBP', 'TIFF', 'HEIF', 'AVIF', 'JXL'}
ICC_OK = {'JPEG', 'PNG', 'WEBP', 'TIFF', 'HEIF', 'AVIF', 'JXL', 'JPEG2000', 'PDF'}
MULTIPAGE = {'TIFF', 'PDF'}        # do jednoho souboru jde víc stran


def convert_for(im: Image.Image, writer: str) -> Image.Image:
    allowed = MODES.get(writer)
    if not allowed or im.mode in allowed:
        return im
    has_alpha = im.mode in ('RGBA', 'LA', 'PA', 'RGBa') or 'transparency' in im.info
    target = allowed[0]
    if target == 'RGBA' and not has_alpha and 'RGB' in allowed:
        target = 'RGB'
    if has_alpha and 'RGBA' in allowed:
        target = 'RGBA'
    if target == 'P':
        src = im.convert('RGBA') if has_alpha else ops._to_rgb(im)
        return src.quantize(256, method=Image.Quantize.FASTOCTREE if has_alpha else Image.Quantize.MEDIANCUT)
    if target == '1':
        return ops.flatten(im).convert('L').convert('1')
    if target in ('RGB', 'L', 'CMYK') and has_alpha:
        out = ops.flatten(im)
        return out if target == 'RGB' else out.convert(target)
    if target == 'F':
        return im.convert('L').convert('F')
    if im.mode in ('I;16', 'I;16B', 'I;16L', 'I', 'F'):
        return ops._to_rgb(im).convert(target) if target != 'RGB' else ops._to_rgb(im)
    return im.convert(target)


def build_params(writer: str, opts: dict) -> dict:
    o = dict(opts or {})
    p = {}
    if writer == 'JPEG':
        p['quality'] = int(o.get('quality', 90))
        sub = o.get('subsampling', 'auto')
        if sub != 'auto':
            p['subsampling'] = sub
        p['progressive'] = bool(o.get('progressive', False))
        p['optimize'] = bool(o.get('optimize', True))
    elif writer == 'PNG':
        p['compress_level'] = int(o.get('compress_level', 4))    # 6 trvá u fotky 3× déle a ušetří 3 %
        p['optimize'] = bool(o.get('optimize', False))
    elif writer == 'WEBP':
        p['lossless'] = bool(o.get('lossless', False))
        p['quality'] = int(o.get('quality', 85))
        p['method'] = int(o.get('method', 4))
    elif writer == 'AVIF':
        p['quality'] = int(o.get('quality', 75))
        p['speed'] = int(o.get('speed', 6))
    elif writer == 'HEIF':
        p['quality'] = int(o.get('quality', 85))
    elif writer == 'JXL':
        p['lossless'] = bool(o.get('lossless', False))
        p['quality'] = int(o.get('quality', 90))
        p['effort'] = int(o.get('effort', 7))
    elif writer == 'TIFF':
        p['compression'] = o.get('compression', 'tiff_lzw')
    elif writer == 'GIF':
        p['optimize'] = bool(o.get('optimize', True))
    elif writer == 'TGA':
        p['compression'] = None if o.get('compression') == 'none' else 'tga_rle'
    elif writer == 'ICO':
        sizes = [int(s) for s in str(o.get('sizes', '16,32,48,256')).split(',')]
        p['sizes'] = [(s, s) for s in sizes]
    elif writer == 'PDF':
        p['resolution'] = float(o.get('resolution', 150))
    elif writer == 'JPEG2000':
        p['irreversible'] = bool(o.get('irreversible', False))
    return p


def tiff_compression(wanted, mode):
    """Komprese, kterou obrázek snese: jpeg jen 8bitové barvy a šedá, faxová jen čistě černobílý. Pro ostatní bezztrátová LZW."""
    fits = {'jpeg': mode in ('L', 'LA', 'RGB', 'RGBA', 'CMYK'), 'group3': mode == '1', 'group4': mode == '1'}
    return wanted if fits.get(wanted, True) else 'tiff_lzw'


def compression_of(data):
    """Komprese hotového souboru TIFF."""
    with Image.open(io.BytesIO(data)) as im:
        return im.info.get('compression')


def prepare(im: Image.Image, writer: str, keep_meta=True, pixels_oriented=True):
    """Obrázek a parametry metadat pro zápis."""
    out = convert_for(im, writer)
    extra = {}
    if keep_meta:
        if writer in ICC_OK and im.info.get('icc_profile') and out.mode in ('RGB', 'RGBA', 'L', 'CMYK', 'LA'):
            extra['icc_profile'] = im.info['icc_profile']
        if writer in EXIF_OK:
            try:
                ex = photoinfo.exif_of(im)
                if ex:
                    if pixels_oriented and ex.get(0x0112, 1) != 1:
                        ex[0x0112] = 1
                    extra |= photoinfo.tiff_params(ex) if writer == 'TIFF' else {'exif': photoinfo.exif_bytes(ex)}
                    if writer == 'JXL':                  # norma chce před EXIF ještě jeho posun, zásuvný modul ho nepíše
                        extra['exif'] = bytes(4) + extra['exif'].removeprefix(b'Exif\0\0')
            except Exception as err:   # noqa: BLE001 – vadný EXIF nesmí zabránit uložení, ale nesmí zmizet potichu
                activity.get().log('varovani', f'Metadata EXIF se do nového souboru nepodařilo přenést: {err}')
        xmp = im.info.get('xmp') or im.info.get('XML:com.adobe.xmp')   # hodnocení a štítky (XMP) zůstanou
        if xmp:
            xb = xmp if isinstance(xmp, bytes) else str(xmp).encode('utf-8')
            if writer in ('JPEG', 'WEBP', 'AVIF', 'JXL'):
                extra['xmp'] = xb
            elif writer == 'TIFF':
                extra.setdefault('exif', Image.Exif())[photoinfo.XMP] = xb
        if writer == 'PNG':
            from PIL.PngImagePlugin import PngInfo
            extra['pnginfo'] = photoinfo.add_texts(PngInfo(), im)
            if xmp:
                extra['pnginfo'].add_itxt('XML:com.adobe.xmp', xb.decode('utf-8', 'replace'))
        extra |= photoinfo.params(im, writer)
        if 'dpi' in im.info and writer in ('JPEG', 'PNG', 'TIFF', 'BMP', 'PCX'):
            extra['dpi'] = tuple(float(v) for v in (im.info['dpi'] if isinstance(im.info['dpi'], tuple)
                                                    else (im.info['dpi'], im.info['dpi'])))
    if writer == 'PNG' and out.mode == 'P' and 'transparency' in out.info:
        extra['transparency'] = out.info['transparency']
    return out, extra


_one_buffer = threading.Lock()


def _save_to(buf, im, writer, params):
    """Zapíše obrázek do paměti, i zrnitou fotku v nejvyšší kvalitě JPEG.

    Optimalizovaný a progresivní JPEG vyrobí libjpeg jen vcelku. Pillow mu místo odhaduje podle počtu bodů, zrnitá fotka
    se do něj nevejde a uložení skončí chybou. Druhý pokus dostane místa tolik, že stačí vždycky.
    """
    try:
        im.save(buf, writer, **params)
        return
    except OSError:
        if writer != 'JPEG':
            raise
    buf.seek(0)
    buf.truncate()
    with _one_buffer:
        usual = ImageFile.MAXBLOCK
        ImageFile.MAXBLOCK = max(usual, im.width * im.height * len(im.getbands()) * 2 + 1024 * 1024)
        try:
            im.save(buf, writer, **params)
        finally:
            ImageFile.MAXBLOCK = usual


def encode(im: Image.Image, writer: str, opts=None, keep_meta=True, pixels_oriented=True) -> bytes:
    ensure_plugins()
    out, extra = prepare(im, writer, keep_meta, pixels_oriented)
    ifds = extra.pop('ifds', None)
    buf = io.BytesIO()
    params = build_params(writer, opts)
    if writer == 'TIFF':
        params['compression'] = tiff_compression(params['compression'], out.mode)
    _save_to(buf, out, writer, params | extra)
    photoinfo.add_ifds(buf, [ifds])
    return buf.getvalue()


def save(im: Image.Image, path: str, writer: str | None = None, opts=None, keep_meta=True,
         pixels_oriented=True, same_file=False, durable=True) -> int:
    """Uloží naráz (dočasný soubor + výměna cíle). Vrátí velikost v bajtech.

    same_file: přepisuje se původní soubor – XMP (hodnocení, štítky) se vezme čerstvě z disku, ne z načtení.
    """
    if writer is None:
        f = formatdb.for_name(path)
        if not f or not f.writable:
            raise ValueError(f'Do formátu „{os.path.splitext(path)[1]}“ neumím zapisovat.')
        writer = f.write
    if same_file and keep_meta and os.path.isfile(path):
        try:
            from .aidetect import read_blocks
            fresh = read_blocks(path).xmp
            if fresh and fresh[0] != im.info.get('xmp'):
                im.info['xmp'] = fresh[0]
        except (OSError, ValueError):
            pass
    return safeio.write_bytes(path, encode(im, writer, opts, keep_meta, pixels_oriented), durable or os.path.exists(path))


@contextmanager
def tiff_pages(target):
    """Zapisovač vícestránkového TIFF: po každé straně volat newFrame().

    Pillow ho po zavření neoznačí za zavřený a při úklidu paměti by hlásil chybu, proto to druhé zavření.
    """
    from PIL import TiffImagePlugin
    tf = TiffImagePlugin.AppendingTiffWriter(target, True)
    try:
        with tf:
            yield tf
    finally:
        io.BytesIO.close(tf)


def save_pages(images, path, writer, opts=None, keep_meta=True) -> int:
    """Víc stran do jednoho TIFF nebo PDF. `images` smí být generátor: v paměti je vždy jen jedna strana."""
    ensure_plugins()
    params = build_params(writer, opts)
    with safeio.writing(path) as tmp:
        if writer == 'TIFF':
            ifds = []
            with tiff_pages(tmp) as tf:
                for im in images:
                    page, extra = prepare(im, writer, keep_meta)
                    ifds.append(extra.pop('ifds', None))
                    page.save(tf, writer, compression=tiff_compression(params['compression'], page.mode), **extra)
                    tf.newFrame()
            with open(tmp, 'r+b') as fh:
                photoinfo.add_ifds(fh, ifds)
        elif writer == 'PDF':
            for i, im in enumerate(images):
                page, extra = prepare(im, writer, keep_meta)
                page.save(tmp, writer, append=i > 0, **params, **extra)
        else:
            raise ValueError(f'Do formátu {writer} nejde uložit víc stran.')
        return os.path.getsize(tmp)


def default_opts(writer: str) -> dict:
    return {k: d for k, _, _, d, _ in formatdb.SAVE_OPTS.get(writer, [])}


def same_format_opts(src_im, writer):
    """Volby pro „Uložit“ do stejného formátu: odhadnutá kvalita a podvzorkování originálu JPEG."""
    o = default_opts(writer)
    if writer == 'JPEG' and getattr(src_im, 'format', None) == 'JPEG':
        from .meta import estimate_jpeg_quality
        q = estimate_jpeg_quality(src_im)
        if q:
            o['quality'] = max(q, 75)
        try:
            from PIL import JpegImagePlugin
            o['subsampling'] = {0: '4:4:4', 1: '4:2:2', 2: '4:2:0'}.get(JpegImagePlugin.get_sampling(src_im), 'auto')
        except Exception:   # noqa: BLE001
            pass
    return o
