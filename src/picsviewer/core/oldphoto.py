"""Digitalizace starých fotek ze skeneru: najít fotky na skenu, narovnat, oříznout, šetrně upravit, uložit.

Postup (OpenCV, importuje se líně):
1. `find(pil)` – pozadí skeneru (víko bílé nebo černé) se odhadne z okraje, fotky jsou plochy, které se od něj liší;
   každá dostane natočený obdélník (střed, rozměry, úhel). Bez OpenCV vrátí celý obraz jako jednu fotku.
2. `extract(pil, box)` – perspektivní výřez na vzpřímený obdélník a ořez okraje o pár pixelů.
3. `restore(pil, sila)` – konzervativní úprava: úrovně po kanálech s ořezem 0,3–1 % (vybledlé barvy, barevný nádech),
   mírná gama, volitelně jemné odšumění. Nic se nevymýšlí (žádné doostřování ani kolorování).
4. `save(pil, cesta, fmt)` – PNG (bezztrátově) nebo JPEG q95 bez podvzorkování barev; originál skenu se nemění.
"""
import os

import numpy as np
from PIL import Image

from . import safeio

SILY = {'nic': None, 'jemne': (0.3, 0.35, 0), 'stredne': (0.6, 0.6, 3), 'vyrazne': (1.0, 0.85, 5)}
SILY_CZ = {'nic': 'jen narovnat a oříznout', 'jemne': 'jemně', 'stredne': 'středně', 'vyrazne': 'výrazně'}


def _cv():
    try:
        import cv2
        return cv2
    except ImportError:
        return None


class Box:
    """Natočený obdélník fotky ve skenu (souřadnice pixelů skenu)."""

    def __init__(self, cx, cy, w, h, angle):
        self.cx, self.cy, self.w, self.h, self.angle = cx, cy, w, h, angle

    def corners(self):
        a = np.deg2rad(self.angle)
        c, s = np.cos(a), np.sin(a)
        pts = [(-self.w / 2, -self.h / 2), (self.w / 2, -self.h / 2), (self.w / 2, self.h / 2), (-self.w / 2, self.h / 2)]
        return [(self.cx + x * c - y * s, self.cy + x * s + y * c) for x, y in pts]

    def __repr__(self):
        return f'Box({self.cx:.0f}, {self.cy:.0f}, {self.w:.0f}×{self.h:.0f}, {self.angle:+.1f}°)'


def find(pil, min_area=0.02, max_n=12):
    """Seznam Box seřazený po řádcích (shora dolů, zleva doprava)."""
    cv2 = _cv()
    W, H = pil.size
    if cv2 is None:
        return [Box(W / 2, H / 2, W, H, 0.0)]
    k = 1000 / max(W, H)
    small = np.asarray(pil.convert('RGB').resize((max(1, int(W * k)), max(1, int(H * k))), Image.BILINEAR))
    lab = cv2.cvtColor(small, cv2.COLOR_RGB2LAB).astype(np.float32)
    edge = np.concatenate([lab[:6].reshape(-1, 3), lab[-6:].reshape(-1, 3), lab[:, :6].reshape(-1, 3), lab[:, -6:].reshape(-1, 3)])
    bg = np.median(edge, axis=0)
    diff = np.sqrt(((lab - bg) ** 2).sum(axis=2))
    mask = (diff > max(10.0, np.percentile(diff, 30) * 0.8)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area = mask.shape[0] * mask.shape[1]
    boxes = []
    for c in sorted(cnts, key=cv2.contourArea, reverse=True)[:max_n]:
        if cv2.contourArea(c) < min_area * area:
            continue
        (cx, cy), (w, h), a = cv2.minAreaRect(c)
        while a > 45:                   # OpenCV 4.5+ dává 0…90, 5.x −90…0: převést na ±45 s prohozením stran
            a, w, h = a - 90, h, w
        while a <= -45:
            a, w, h = a + 90, h, w
        boxes.append(Box(cx / k, cy / k, w / k, h / k, float(a)))
    if not boxes:
        return [Box(W / 2, H / 2, W, H, 0.0)]
    row = max(b.h for b in boxes) / 2
    return sorted(boxes, key=lambda b: (round(b.cy / row), b.cx))


def extract(pil, box, trim=0.012):
    """Vzpřímený výřez fotky; `trim` = podíl kratší strany ořezaný z každé hrany (zbytek pozadí, roztřepený okraj)."""
    cv2 = _cv()
    w, h = int(round(box.w)), int(round(box.h))
    if cv2 is None:
        return pil.copy()
    src = np.float32(box.corners())
    dst = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    M = cv2.getPerspectiveTransform(src, dst)
    a = np.asarray(pil.convert('RGB'))
    out = cv2.warpPerspective(a, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    t = int(min(w, h) * trim)
    if t and w > 4 * t and h > 4 * t:
        out = out[t:h - t, t:w - t]
    return Image.fromarray(out)


def restore(pil, sila='jemne'):
    """Šetrná úprava. sila: nic | jemne | stredne | vyrazne (SILY)."""
    p = SILY.get(sila)
    if p is None:
        return pil.copy()
    clip, mix, den = p
    a = np.asarray(pil.convert('RGB')).astype(np.float32)
    out = np.empty_like(a)
    for ch in range(3):
        lo, hi = np.percentile(a[..., ch], (clip, 100 - clip))
        hi = max(hi, lo + 20)
        out[..., ch] = (a[..., ch] - lo) * (255.0 / (hi - lo))
    # barevný nádech: srovnat průměr kanálů k šedé jen zčásti (staré fotky mají být teplé, ne neutrální)
    m = out.reshape(-1, 3).mean(axis=0)
    out = out + (m.mean() - m) * 0.35
    out = np.clip(a * (1 - mix) + out * mix, 0, 255)
    # mírná gama podle průměrného jasu (tmavé fotky zesvětlit, přepálené nechat)
    mean = out.mean() / 255
    if mean < 0.42:
        out = 255 * (out / 255) ** (0.85 + 0.35 * mean)
    res = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    cv2 = _cv()
    if den and cv2 is not None:
        res = Image.fromarray(cv2.fastNlMeansDenoisingColored(np.asarray(res), None, den, den, 7, 21))
    return res


def out_name(scan_path, i, fmt='png', folder=None):
    d, n = os.path.split(scan_path)
    stem = os.path.splitext(n)[0]
    return os.path.join(folder or d, f'{stem}_foto{i:02d}.{"jpg" if fmt == "jpeg" else fmt}')


def save(pil, path, fmt='png', src=None):
    """PNG bezztrátově, JPEG q95 4:4:4; DPI a ICC profil skenu se zachovají."""
    kw = {}
    if src is not None:
        if src.info.get('dpi'):
            kw['dpi'] = src.info['dpi']
        if src.info.get('icc_profile'):
            kw['icc_profile'] = src.info['icc_profile']
    if fmt == 'jpeg':
        pil, kw = pil.convert('RGB'), {'format': 'JPEG', 'quality': 95, 'subsampling': 0, **kw}
    elif fmt == 'tiff':
        kw = {'format': 'TIFF', 'compression': 'tiff_lzw', **kw}
    else:
        kw = {'format': 'PNG', **kw}
    with safeio.writing(path) as tmp:
        pil.save(tmp, **kw)
    return path
