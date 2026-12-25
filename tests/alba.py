"""Vyrobené skeny pro testy starých fotek: fotka s oblohou a krajinou, stránka alba s popisky, sklo skeneru se stíny. Ke každému skenu
je pravda (rohy fotek po směru hodin od levého horního)."""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def krajina(w, h, seed=1, sky=(214, 206, 186)):
    """Vybledlá fotka: světlá obloha, kopce s kresbou, dům."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.zeros((h, w, 3), np.float32) + np.array(sky, np.float32) + (y / h * 14)[..., None]
    line = h * (.42 + .10 * np.sin(x / w * 7 + seed) + .05 * np.sin(x / w * 19 + 2 * seed))
    grain = np.asarray(Image.fromarray((rng.random((h // 6 + 1, w // 6 + 1)) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32)
    land = np.array((118, 98, 70), np.float32) + (grain[..., None] - 128) * .45
    a = np.where((y > line)[..., None], land - ((y - line) / h * 60)[..., None], a) + rng.normal(0, 3, (h, w, 1))
    im = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle((w * .56, h * .55, w * .76, h * .80), fill=(196, 178, 148))
    d.polygon([(w * .53, h * .55), (w * .66, h * .42), (w * .79, h * .55)], fill=(84, 52, 38))
    return im


def s_okrajem(im, rim, color=(244, 241, 232)):
    out = Image.new('RGB', (im.width + 2 * rim, im.height + 2 * rim), color)
    out.paste(im, (rim, rim))
    return out


def polozit(scan, im, cx, cy, deg, shade=0):
    """Vloží fotku natočenou o `deg` (kladně po směru hodin) středem na (cx, cy), případně se stínem. Vrátí její rohy."""
    big = im.convert('RGBA').rotate(-deg, expand=True, resample=Image.BICUBIC)
    at = round(cx - big.width / 2), round(cy - big.height / 2)
    if shade:
        dark = Image.new('RGBA', big.size, (40, 40, 45, 0))
        dark.putalpha(big.getchannel('A').point(lambda v: v * .55))
        pad = Image.new('RGBA', (big.width + 40, big.height + 40))
        pad.paste(dark, (20, 20))
        pad = pad.filter(ImageFilter.GaussianBlur(shade / 2))
        scan.paste(pad, (at[0] - 20 + shade, at[1] - 20 + shade), pad)
    scan.paste(big, at, big)
    mx, my, c, s = at[0] + big.width / 2, at[1] + big.height / 2, math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return tuple((mx + x * c - y * s, my + x * s + y * c) for x, y in
                 ((-im.width / 2, -im.height / 2), (im.width / 2, -im.height / 2), (im.width / 2, im.height / 2), (-im.width / 2, im.height / 2)))


def papir(w, h, color, seed=7, noise=2.0):
    """Papír s jemnou strukturou a nerovnoměrným osvětlením."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    light = 1 - .10 * (x / w) - .06 * np.abs(y / h - .4)
    a = np.array(color, np.float32) * light[..., None] + rng.normal(0, noise, (h, w, 1))
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def popisek(scan, x, y, w=230):
    d = ImageDraw.Draw(scan)
    d.rectangle((x, y, x + w, y + 34), fill=(232, 224, 204))
    for k in range(12, w - 14, 9):
        d.line((x + k, y + 12 + k % 5, x + k + 5, y + 23 - k % 7), fill=(70, 60, 60), width=2)


def stranka(color=(188, 176, 152)):
    """Stránka alba: čtyři nalepené fotky, světlá obloha, popisky, okraj stránky a stůl za ní. (obraz, rohy fotek)"""
    scan = papir(1900, 1350, (92, 80, 70), noise=5)
    scan.paste(papir(1760, 1220, color, 3), (70, 65))
    truth = [polozit(scan, krajina(620, 430, 1), 480, 340, .6), polozit(scan, s_okrajem(krajina(560, 380, 2), 26), 1330, 345, -1.2),
             polozit(scan, krajina(430, 520, 3), 400, 900, -.8), polozit(scan, krajina(640, 440, 4), 1290, 890, .3)]
    for x, y in ((350, 575), (1210, 580), (300, 1185), (1180, 1130)):
        popisek(scan, x, y)
    return scan, truth


def sklo(shade=5, color=(240, 240, 238)):
    """Dvě fotky volně na skle skeneru: jedna bez okraje, jedna s bílým; obě vrhají stín na víko."""
    scan = papir(1500, 1050, color, 5, 1.0)
    return scan, [polozit(scan, krajina(560, 390, 5), 400, 330, 3.2, shade), polozit(scan, s_okrajem(krajina(520, 400, 6), 24), 1050, 690, -5.0, shade)]


def kryje(a, b):
    """Shoda dvou čtyřúhelníků: průnik děleno sjednocením."""
    import cv2
    a, b = np.float32(a), np.float32(b)
    both = cv2.intersectConvexConvex(a, b)[0]
    return both / (cv2.contourArea(a) + cv2.contourArea(b) - both)


def vedle(a, b):
    """O kolik bodů je která strana čtyřúhelníku a vedle strany b (kladně = přesahuje ven)."""
    out = []
    for i in range(4):
        p, q = np.array(b[i]), np.array(b[(i + 1) % 4])
        n = np.array([(q - p)[1], -(q - p)[0]]) / np.hypot(*(q - p))
        out.append(float((((np.array(a[i]) + np.array(a[(i + 1) % 4])) / 2 - (p + q) / 2) * n).sum()))
    return out
