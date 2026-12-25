"""Úpravy obrázku: čisté funkce nad PIL.Image (snadno testovatelné, bez Qt).

Každá funkce vrací nový obrázek a zachová info (DPI, profil ICC), kde to dává smysl.
"""
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from . import photoinfo

R = Image.Resampling
FILTERS = {'lanczos': R.LANCZOS, 'bicubic': R.BICUBIC, 'bilinear': R.BILINEAR, 'box': R.BOX,
           'hamming': R.HAMMING, 'nearest': R.NEAREST}
FILTER_NAMES = [('lanczos', 'Lanczos (nejostřejší)'), ('bicubic', 'Bikubický'), ('bilinear', 'Bilineární'),
                ('box', 'Průměrování (box)'), ('nearest', 'Nejbližší soused (pixel art)')]
DEPTHS = [('1', '1 bit – černobílý (2 barvy)'), ('4', '4 bity – 16 barev (paleta)'),
          ('8', '8 bitů – 256 barev (paleta)'), ('8g', '8 bitů – 256 odstínů šedi'),
          ('16g', '16 bitů – odstíny šedi (65 536)'), ('24', '24 bitů – RGB (16,7 mil. barev)'),
          ('32', '32 bitů – RGB + alfa')]


WIDE = ('I;16', 'I;16B', 'I;16L', 'I;16N', 'I', 'F')       # víc než 8 bitů: convert('L') by všechno nad 255 uřízl na bílou


def eight(im):
    """Obrázek s 8 bity na kanál. Širší rozsah se přepočítá stejně jako pro obrazovku, nic se neuřízne."""
    if im.mode not in WIDE:
        return im
    from .imageio import to_display
    return to_display(im, False)


def _keep(src, dst):
    for k in ('dpi', 'icc_profile', 'exif', *photoinfo.KEEP):
        if k in src.info and k not in dst.info:
            dst.info[k] = src.info[k]
    return dst


def _rgb_alpha(im, fn):
    """Aplikuje fn na barevnou část a zachová alfu."""
    if im.mode in ('RGBA', 'LA', 'PA'):
        base = im.convert('RGBA')
        a = base.getchannel('A')
        out = fn(base.convert('RGB')).convert('RGBA')
        out.putalpha(a)
        return out
    if im.mode in ('P', 'CMYK'):
        im = im.convert('RGB')
    return fn(im.convert('L') if im.mode == '1' else eight(im))


# ---------- geometrie ----------
def rotate_left(im):
    return _keep(im, im.transpose(Image.Transpose.ROTATE_90))


def rotate_right(im):
    return _keep(im, im.transpose(Image.Transpose.ROTATE_270))


def rotate_180(im):
    return _keep(im, im.transpose(Image.Transpose.ROTATE_180))


def flip_h(im):
    return _keep(im, im.transpose(Image.Transpose.FLIP_LEFT_RIGHT))


def flip_v(im):
    return _keep(im, im.transpose(Image.Transpose.FLIP_TOP_BOTTOM))


GEOM = {'rotate_left': rotate_left, 'rotate_right': rotate_right, 'rotate_180': rotate_180,
        'flip_h': flip_h, 'flip_v': flip_v}


def geometry(im, names):
    """Otočení a překlopení podle seznamu jmen z GEOM, popořadě."""
    for n in names:
        im = GEOM[n](im)
    return im


def rotate_any(im, angle, fill=(255, 255, 255)):
    if im.mode in ('RGBA', 'LA'):
        fill = None
    elif im.mode not in ('RGB', 'L'):
        im = eight(im) if im.mode in WIDE else im.convert('RGB')
    if im.mode == 'L' and isinstance(fill, tuple):
        fill = fill[0]
    return _keep(im, im.rotate(-angle, resample=R.BICUBIC, expand=True, fillcolor=fill))


def crop(im, box):
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0 = max(0, min(x0, im.width - 1)), max(0, min(y0, im.height - 1))
    x1, y1 = max(x0 + 1, min(x1, im.width)), max(y0 + 1, min(y1, im.height))
    return _keep(im, im.crop((x0, y0, x1, y1)))


def resize(im, w, h, method='lanczos', dpi=None):
    w, h = max(1, int(w)), max(1, int(h))
    f = FILTERS.get(method, R.LANCZOS)
    src = im
    if im.mode in ('P', '1') and f != R.NEAREST:
        im = im.convert('RGBA' if 'transparency' in im.info else 'RGB')
    elif im.mode in ('I;16', 'I;16B', 'I;16L'):
        out = im.convert('I').resize((w, h), f).convert('I;16')
        return _keep(src, _set_dpi(out, dpi))
    out = im.resize((w, h), f, reducing_gap=3.0 if f != R.NEAREST and (w < im.width / 2) else None)
    return _keep(src, _set_dpi(out, dpi))


def _set_dpi(im, dpi):
    if dpi:
        im.info['dpi'] = (dpi, dpi)
    return im


def canvas(im, w, h, anchor='center', color=(255, 255, 255, 0)):
    mode = 'RGBA' if im.mode in ('RGBA', 'LA', 'P') or len(color) == 4 and color[3] < 255 else 'RGB'
    base = Image.new(mode, (int(w), int(h)), color if mode == 'RGBA' else color[:3])
    src = eight(im).convert(mode)
    ax = {'left': 0, 'center': 0.5, 'right': 1}
    hx, vy = (anchor.split('-') + ['center'])[:2] if '-' in anchor else (anchor, anchor)
    x = int((w - im.width) * ax.get(hx, 0.5))
    y = int((h - im.height) * {'top': 0, 'center': 0.5, 'bottom': 1}.get(vy, 0.5))
    base.paste(src, (x, y), src if mode == 'RGBA' else None)
    return _keep(im, base)


def border(im, px, color=(255, 255, 255)):
    return canvas(im, im.width + 2 * px, im.height + 2 * px, 'center', tuple(color) + (255,))


# ---------- barvy ----------
def grayscale(im):
    if im.mode in ('RGBA', 'LA', 'PA') or (im.mode == 'P' and 'transparency' in im.info):
        return _keep(im, im.convert('RGBA').convert('LA'))
    if im.mode in ('I;16', 'I;16B', 'I;16L', 'I', 'F', 'L', '1'):
        return im.copy()
    return _keep(im, im.convert('L'))


def invert(im):
    if im.mode in ('I;16', 'I;16B', 'I;16L'):
        return _keep(im, im.point(lambda v: 65535 - v))
    return _keep(im, _rgb_alpha(im, ImageOps.invert))


def color_depth(im, target, dither=True):
    d = Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE
    has_alpha = im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info
    if target == '1':
        out = flatten(im).convert('L').convert('1', dither=d)
    elif target in ('4', '8'):
        n = 16 if target == '4' else 256
        if has_alpha:
            out = im.convert('RGBA').quantize(n, method=Image.Quantize.FASTOCTREE, dither=d)
        else:
            out = _to_rgb(im).quantize(n, method=Image.Quantize.MEDIANCUT, dither=d)
    elif target == '8g':
        out = flatten(im).convert('L') if im.mode not in ('I;16', 'I;16B', 'I;16L', 'I') else \
            im.convert('I').point(lambda v: v / 257).convert('L')
    elif target == '16g':
        if im.mode in ('I;16', 'I;16B', 'I;16L'):
            return im.copy()
        out = flatten(im).convert('L').convert('I').point(lambda v: v * 257).convert('I;16')
    elif target == '24':
        out = flatten(im) if has_alpha else _to_rgb(im)
    elif target == '32':
        out = im.convert('RGBA') if im.mode != 'RGBA' else im.copy()
    else:
        raise ValueError(f'neznámá barevná hloubka {target}')
    return _keep(im, out)


def _to_rgb(im):
    return eight(im).convert('RGB')


def flatten(im, color=(255, 255, 255)):
    """Odstraní průhlednost složením na barvu pozadí."""
    if im.mode in ('RGBA', 'LA', 'PA', 'RGBa') or 'transparency' in im.info:
        rgba = im.convert('RGBA')
        bg = Image.new('RGBA', rgba.size, tuple(color) + (255,))
        return _keep(im, Image.alpha_composite(bg, rgba).convert('RGB'))
    return _to_rgb(im) if im.mode not in ('RGB', 'L') else im.copy()


def auto_adjust(im):
    return _keep(im, _rgb_alpha(im, lambda x: ImageOps.autocontrast(x, cutoff=0.5)))


def enhance(im, brightness=1.0, contrast=1.0, gamma=1.0, saturation=1.0):
    def fn(x):
        if brightness != 1.0:
            x = ImageEnhance.Brightness(x).enhance(brightness)
        if contrast != 1.0:
            x = ImageEnhance.Contrast(x).enhance(contrast)
        if saturation != 1.0 and x.mode == 'RGB':
            x = ImageEnhance.Color(x).enhance(saturation)
        if gamma != 1.0:
            inv = 1.0 / gamma
            lut = [min(255, int(round(255 * (i / 255) ** inv))) for i in range(256)]
            x = x.point(lut * len(x.getbands()))
        return x
    return _keep(im, _rgb_alpha(im, fn))


def sharpen(im, amount=120):
    return _keep(im, _rgb_alpha(im, lambda x: x.filter(ImageFilter.UnsharpMask(2, amount, 3))))


def blur(im, radius=2.0):
    return _keep(im, _rgb_alpha(im, lambda x: x.filter(ImageFilter.GaussianBlur(radius))))


def sepia(im):
    def fn(x):
        g = x.convert('L')
        return ImageOps.colorize(g, (40, 26, 13), (255, 240, 200), mid=(170, 130, 90))
    return _keep(im, _rgb_alpha(im, fn))


# ---------- pomocné výpočty pro dialogy ----------
def fit_size(w, h, max_w=None, max_h=None, percent=None, long_side=None, megapixels=None):
    if percent:
        return max(1, round(w * percent / 100)), max(1, round(h * percent / 100))
    if long_side:
        k = long_side / max(w, h)
        return max(1, round(w * k)), max(1, round(h * k))
    if megapixels:
        k = (megapixels * 1e6 / (w * h)) ** 0.5
        return max(1, round(w * k)), max(1, round(h * k))
    k = min((max_w or w) / w, (max_h or h) / h)
    return max(1, round(w * k)), max(1, round(h * k))
