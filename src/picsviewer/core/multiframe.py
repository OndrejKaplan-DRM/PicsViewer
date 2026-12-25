"""Soubory s více stranami nebo snímky (TIFF, PDF, animace, ICO): úprava, která neztratí ostatní strany.

- Otočení souboru v seznamu platí pro všechny strany a snímky (`transform`).
- Úprava v prohlížeči platí pro stranu, která je vidět: TIFF vymění jen ji, PDF ji jen pootočí (text zůstane textem).
  Animace a ikona se otočí celé. Úprava obrazu jednoho snímku do animace zapsat nejde (`NotPossible`), volající pak
  uloží snímek jako nový soubor a animaci nechá být.
"""
import io

from PIL import Image, ImageOps

from . import ops, photoinfo, safeio, saveimg

ANIM = {'GIF', 'WEBP', 'PNG', 'AVIF'}
TIFF_KEEP = {'tiff_lzw', 'tiff_adobe_deflate', 'tiff_deflate', 'packbits', 'group3', 'group4', 'zstd', 'lzma'}
TURN = {'rotate_left': 270, 'rotate_right': 90, 'rotate_180': 180}      # po směru hodinových ručiček


class NotPossible(ValueError):
    """Tuhle úpravu do souboru s více stranami zapsat nejde, aniž by se něco ztratilo."""


def count(path):
    """(počet stran nebo velikostí, formát) souboru na disku; (1, '') pro soubor, který Pillow nečte."""
    saveimg.ensure_plugins()
    try:
        with Image.open(path) as im:
            if im.format == 'ICO':
                return len(im.info.get('sizes') or [1]), 'ICO'
            return int(getattr(im, 'n_frames', 1) or 1), im.format or ''
    except (OSError, ValueError, SyntaxError):
        return 1, ''


def unit(n, fmt):
    one, few, many = {'ICO': ('velikost', 'velikosti', 'velikostí')}.get(
        fmt, ('snímek', 'snímky', 'snímků') if fmt in ANIM else ('strana', 'strany', 'stran'))
    return f'{n} {one if n == 1 else few if n < 5 else many}'


def all_of(n, fmt):
    return f'{"všechny" if n < 5 else "všech"} {unit(n, fmt)}'


def is_pdf(entry):
    return bool(entry.fmt) and entry.fmt.read == 'pdf'


def only_rotated(geom, pixel):
    """Jsou úpravy jen otočení po 90°? (Ty jdou do PDF zapsat bez překreslení strany.)"""
    return not pixel and bool(geom) and all(g in TURN for g in geom)


def save_edit(entry, target, image, page, geom, pixel, keep_meta=True, oriented=True):
    """Zapíše úpravu ze souboru s více stranami. Vrátí popis, co se uložilo, nebo None, když má soubor jediný obraz."""
    if is_pdf(entry):
        if not only_rotated(geom, pixel):
            raise NotPossible('Do PDF jde zapsat jen otočení strany po 90°.')
        rotate_pdf(entry.real, sum(TURN[g] for g in geom), [page], target)
        return f'otočená jen strana {page + 1}'
    n, fmt = count(entry.real)
    if n < 2:
        return None
    if fmt == 'TIFF':
        replace_page(entry.real, page, image, target, keep_meta, oriented)
        return f'strana {page + 1} z {n}, ostatní beze změny'
    if not pixel:
        transform(entry.real, lambda im: ops.geometry(im, geom), target, keep_meta)
        return all_of(n, fmt)
    if fmt == 'ICO':
        with open(entry.real, 'rb') as fh:
            ico = Image.open(io.BytesIO(fh.read()))         # z paměti: výstup smí být tentýž soubor
        _ico(ico, lambda i, im: image.convert('RGBA').resize(im.size, Image.Resampling.LANCZOS), target)
        return f'{all_of(n, fmt)} z upraveného obrázku'
    raise NotPossible(f'Soubor má {unit(n, fmt)} a úprava platí jen pro jeden.')


def transform(path, fn, out=None, keep_meta=True):
    """Použije `fn(obrázek) → obrázek` na všechny strany nebo snímky a zapíše je (do `out`, jinak na místo)."""
    return _rewrite(path, lambda i, im: fn(im), out or path, keep_meta)


def replace_page(path, page, image, out=None, keep_meta=True, oriented=True):
    """Vymění jednu stranu TIFF, ostatní zůstanou. `oriented`: obrázek už je otočený podle EXIF."""
    if not oriented:
        with Image.open(path) as im:
            im.seek(page)
            turn = im.getexif().get(0x0112, 1)
        if turn != 1:
            image = _exif_turn(image, turn)
    return _rewrite(path, lambda i, im: image if i == page else im, out or path, keep_meta)


def rotate_pdf(path, degrees, pages=None, out=None):
    """Pootočí strany PDF (všechny, nebo jen vybrané) změnou údaje o natočení; obsah stran se nepřekresluje."""
    from .imageio import PDF_LOCK
    with PDF_LOCK:
        import pypdfium2 as pdfium
        with open(path, 'rb') as fh:
            pdf = pdfium.PdfDocument(fh.read())
        try:
            for i in pages if pages is not None else range(len(pdf)):
                p = pdf[i]
                p.set_rotation((p.get_rotation() + degrees) % 360)
                p.close()
            buf = io.BytesIO()
            pdf.save(buf)
        finally:
            pdf.close()
    return safeio.write_bytes(out or path, buf.getvalue())


def _exif_turn(image, orientation):
    im = image.copy()
    ex = Image.Exif()
    ex[0x0112] = orientation
    im.info['exif'] = ex.tobytes()
    im._exif = None
    return ImageOps.exif_transpose(im)


def _rewrite(path, fn, out, keep_meta):
    saveimg.ensure_plugins()
    with open(path, 'rb') as fh:
        raw = fh.read()                        # čte se z paměti: výstup smí být tentýž soubor
    im = Image.open(io.BytesIO(raw))
    if im.format == 'TIFF':
        return _tiff(im, fn, out, keep_meta)
    if im.format == 'ICO':
        return _ico(im, fn, out)
    if im.format in ANIM:
        return _animation(im, fn, out, raw)
    raise NotPossible(f'Formát {im.format} s více stranami program neumí zapsat celý.')


def _tiff(im, fn, out, keep_meta):
    buf, ifds = io.BytesIO(), []
    with saveimg.tiff_pages(buf) as tf:
        for i in range(im.n_frames):
            im.seek(i)
            comp, dpi = im.info.get('compression', 'raw'), im.info.get('dpi')
            frame = im.copy()
            frame.info = dict(im.info)
            src = fn(i, ImageOps.exif_transpose(photoinfo.attach(frame, im)))
            if dpi:
                src.info.setdefault('dpi', dpi)
            page, extra = saveimg.prepare(src, 'TIFF', keep_meta)
            ifds.append(extra.pop('ifds', None))
            if comp not in TIFF_KEEP or (comp in ('group3', 'group4') and page.mode != '1'):
                comp = 'tiff_lzw'
            page.save(tf, 'TIFF', compression=comp, **extra)
            tf.newFrame()
    photoinfo.add_ifds(buf, ifds)
    return safeio.write_bytes(out, buf.getvalue())


def _ico(im, fn, out):
    sizes = sorted(im.info.get('sizes') or [im.size])
    frames = [fn(i, im.ico.getimage(s).convert('RGBA')) for i, s in enumerate(sizes)]
    buf = io.BytesIO()
    frames[-1].save(buf, 'ICO', sizes=[f.size for f in frames], append_images=frames[:-1])
    return safeio.write_bytes(out, buf.getvalue())


def _animation(im, fn, out, raw):
    fmt, info = im.format, dict(im.info)
    frames, dur = [], []
    for i in range(im.n_frames):
        im.seek(i)
        im.load()                              # délku snímku zná Pillow až po načtení (WebP)
        dur.append(im.info.get('duration', 0) or 0)
        f = im.copy()
        if fmt == 'GIF' and f.mode not in ('RGB', 'RGBA'):
            f = f.convert('RGBA' if 'transparency' in im.info else 'RGB')
        frames.append(fn(i, f))
    kw = {'save_all': True, 'append_images': frames[1:], 'duration': dur}
    if 'loop' in info:
        kw['loop'] = info['loop']
    if fmt == 'GIF':
        kw.update(disposal=2 if any(f.mode == 'RGBA' for f in frames) else 1, optimize=False)
    elif fmt == 'WEBP':
        kw.update({'lossless': True} if b'VP8L' in raw else {'quality': 90})
    elif fmt == 'AVIF':
        kw['quality'] = 90
    elif fmt == 'PNG':
        kw.update(disposal=0, blend=0, default_image=bool(info.get('default_image', False)))
    for k in ('icc_profile', 'exif') + (('xmp',) if fmt != 'PNG' else ()):
        if info.get(k) and fmt != 'GIF':
            kw[k] = info[k]
    buf = io.BytesIO()
    frames[0].save(buf, fmt, **kw)
    return safeio.write_bytes(out, buf.getvalue())
