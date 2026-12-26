"""Cvičné soubory tutoriálů: šest přibalených fotek krajiny (CC0, viz CREDITS.md) a listiny z `tools/lesson_papers.py`.

Při spuštění se z nich vyrobí složky, jaké má každý doma: dovolená (série skoro stejných snímků, tmavá, nakřivo, na boku),
domácnost (faktura, schéma, plán) a sken starého alba. Všechno leží v dočasné složce tutoriálu, uživatelových souborů
se nic nedotkne.
"""
import io
import os
import shutil
import zipfile

from PIL import Image, ImageEnhance, ImageFilter, ImageOps, PngImagePlugin, TiffImagePlugin

from ...core import trash

TRIP, PAPERS, ALBUM, YEAR, WALK = 'Dovolená 2026', 'Domácnost', 'Staré album', 'Rok 2025', 'Výlet'
SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'resources', 'cvicne')
FIRST_DAY = 1782457200                              # 26. 6. 2026 9:00, další fotky po hodinách a dnech
SNEZKA = (50.7361, 15.7397)


def photo(name):
    """Přibalený obrázek. WebP čte Pillow: Qt pro něj v hotovém programu nemusí mít doplněk."""
    with Image.open(os.path.join(SOURCE, name + '.webp')) as im:
        return im.convert('RGB')


def view(im, x, y, w, ratio=1.5, size=1500):
    """Výřez jako jiný záběr téhož místa: levý horní roh a šířka v poměru k fotce."""
    px = round(min(im.width * w, im.height * ratio))
    py = round(px / ratio)
    left, top = min(round(im.width * x), im.width - px), min(round(im.height * y), im.height - py)
    return im.crop((left, top, left + px, top + py)).resize((size, round(size / ratio)), Image.Resampling.LANCZOS)


def dark(im, k=.3):
    return ImageEnhance.Contrast(ImageEnhance.Brightness(im).enhance(k)).enhance(.8)


def tilted(im, angle=5.5):
    """Šikmý obzor: otočit a vzít vnitřek bez rohů."""
    big = im.rotate(angle, Image.Resampling.BICUBIC)
    dx, dy = round(im.width * .075), round(im.height * .12)
    return big.crop((dx, dy, im.width - dx, im.height - dy))


def old(im, w=560):
    """Zahnědlá černobílá fotka s bílým okrajem papíru."""
    small = ImageOps.autocontrast(im.resize((w, round(im.height * w / im.width)), Image.Resampling.LANCZOS).convert('L'))
    brown = ImageOps.colorize(small.point(lambda v: 62 + v * .62), '#4a3420', '#f3e4c4', '#a98f68')
    return ImageOps.expand(brown, 16, '#efe7d6')


def faded(im, w=560):
    """Barevná fotka ze sedmdesátých let: vybledlá, bez černé a zažloutlá."""
    small = im.resize((w, round(im.height * w / im.width)), Image.Resampling.LANCZOS)
    small = ImageEnhance.Color(ImageOps.autocontrast(small, .5)).enhance(.75)
    bands = (band.point(lambda v, low=low, k=k: low + v * k) for band, low, k in zip(small.split(), (98, 78, 62), (.56, .53, .42)))
    return ImageOps.expand(Image.merge('RGB', tuple(bands)), 16, '#efe7d6')


def album(shots):
    """Sken stránky alba se třemi fotkami, každá jinak nakřivo."""
    page = Image.new('RGB', (1600, 1250), '#fbfaf6')
    for im, x, y, angle in zip(shots, (70, 850, 420), (60, 130, 690), (3.4, -4.6, 1.8)):
        turned = im.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor='#fbfaf6')
        mask = Image.new('L', im.size, 255).rotate(angle, Image.Resampling.BICUBIC, expand=True)
        page.paste(turned, (x, y), mask)
    return page.filter(ImageFilter.GaussianBlur(.6))


def facts(hours, place=None):
    """Údaje fotoaparátu, jaké mívá skutečná fotka: přístroj, čas, clona a případně místo."""
    import time
    ex = Image.Exif()
    when = time.strftime('%Y:%m:%d %H:%M:%S', time.gmtime(FIRST_DAY + hours * 3600 + 7200))
    ex[0x010F], ex[0x0110], ex[0x0132] = 'Boy', 'Kompakt 26', when
    shot = ex.get_ifd(0x8769)
    ratio = TiffImagePlugin.IFDRational
    shot[0x9003], shot[0x829A], shot[0x829D], shot[0x8827], shot[0x920A] = when, ratio(1, 250), ratio(56, 10), 200, ratio(35, 1)
    if place:
        gps = ex.get_ifd(0x8825)
        for ref, tag, value, names in ((1, 2, place[0], 'NS'), (3, 4, place[1], 'EW')):
            d = abs(value)
            gps[ref] = names[value < 0]
            gps[tag] = (int(d), int(d * 60 % 60), round(d * 3600 % 60, 2))
    return ex


def shots():
    """Fotky z dovolené: (jméno, výroba, hodina focení od prvního dne)."""
    meadow, trees, stream, sea, clouds, winter = (photo(n) for n in ('louka', 'smrky', 'potok', 'more', 'mraky', 'zima'))
    return [
        ('Louka_01.jpg', lambda: view(meadow, 0, .02, .96), 0), ('Louka_02.jpg', lambda: view(meadow, .03, .04, .95), .02),
        ('Louka_03.jpg', lambda: view(meadow, .02, .0, .97).filter(ImageFilter.GaussianBlur(3.2)), .04),
        ('More.jpg', lambda: view(sea, .03, .03, .93), 70), ('More_nakrivo.jpg', lambda: tilted(view(sea, .1, .05, .88)), 70.2),
        ('Mraky.jpg', lambda: view(clouds, 0, .05, 1), 71), ('Potok.jpg', lambda: view(stream, .02, 0, .92), 26),
        ('Smrk_na_boku.jpg', lambda: view(trees, .5, .1, .42, .75, 1000).rotate(90, expand=True), 3.4),
        ('Smrky.jpg', lambda: view(trees, 0, 0, 1), 3), ('Tmava.jpg', lambda: dark(view(stream, .1, .06, .84)), 27),
        ('Vodopad.jpg', lambda: view(stream, .3, .1, .5), 26.5), ('Zima.jpg', lambda: view(winter, 0, .1, 1), -3200)]


def make(root):
    """Vyrobí cvičné složky (předlohu)."""
    trip, home, past = (os.path.join(root, d) for d in (TRIP, PAPERS, ALBUM))
    for d in (trip, home, past):
        os.makedirs(d)
    for i, (name, build, hours) in enumerate(shots()):
        path = os.path.join(trip, name)
        build().save(path, quality=88, exif=facts(hours, SNEZKA if name.startswith(('Smrk', 'Louka')) else None))
        stamp(path, hours + i / 60)
    for i, (name, stock) in enumerate((('Plan_bytu.png', 'plan'), ('Schema_zapojeni.png', 'schema'), ('Faktura.jpg', 'faktura'))):
        photo(stock).save(os.path.join(home, name), quality=90)
        stamp(os.path.join(home, name), 2900 + i)
    prints = [faded(photo('louka')), old(photo('smrky'), 600), faded(photo('zima'), 520)]
    album(prints).save(os.path.join(past, 'Strana_alba.jpg'), quality=90)
    stamp(os.path.join(past, 'Strana_alba.jpg'), 3000)


def stamp(path, hours):
    when = FIRST_DAY + hours * 3600
    os.utime(path, (when, when))


class Bin:
    """Cvičný Koš: po dobu tutoriálu nahradí v programu skutečný, aby v něm cvičné soubory nezůstávaly."""
    NAMES = ('available', 'send', 'restore')

    def __init__(self, folder):
        self.folder, self.held, self.real = folder, [], [getattr(trash, n) for n in self.NAMES]
        os.makedirs(folder, exist_ok=True)
        for name, fn in zip(self.NAMES, (lambda _path: True, self.send, self.restore)):
            setattr(trash, name, fn)

    def close(self):
        for name, fn in zip(self.NAMES, self.real):
            setattr(trash, name, fn)

    def send(self, path):
        kept = os.path.join(self.folder, f'{len(self.held)}_{os.path.basename(path)}')
        shutil.move(path, kept)
        self.held.append((os.path.abspath(path), kept))

    def restore(self, path, since=0.0):
        full = os.path.abspath(path)
        for i in range(len(self.held) - 1, -1, -1):
            if self.held[i][0] == full and self.held[i][1]:
                shutil.move(self.held[i][1], full)
                self.held[i] = (full, '')
                return full
        raise OSError(f'{os.path.basename(path)}: ve cvičném Koši není')


class Practice:
    """Cvičné složky s předlohou: `restore()` vrátí všechno do původního stavu, ať v nich díl nebo divák dělal cokoli."""

    def __init__(self, root):
        self.root, self.master = os.path.join(root, 'Obrázky'), os.path.join(root, 'predloha')
        os.makedirs(self.master)
        make(self.master)
        shutil.copytree(self.master, self.root)
        self.folder = os.path.join(self.root, TRIP)

    def path(self, *name):
        return os.path.join(self.folder, *name)

    def dir(self, name):
        return os.path.join(self.root, name)

    def restore(self):
        """Smaže, co přibylo, a vrátí, co se změnilo. True = něco se měnilo."""
        changed = False
        for base, dirs, files in os.walk(self.root, topdown=False):
            twin = os.path.join(self.master, os.path.relpath(base, self.root))
            for name in files:
                if not os.path.isfile(os.path.join(twin, name)):
                    os.remove(os.path.join(base, name))
                    changed = True
            for name in dirs:
                if not os.path.isdir(os.path.join(twin, name)):
                    shutil.rmtree(os.path.join(base, name), ignore_errors=True)
                    changed = True
        for base, _dirs, files in os.walk(self.master):
            here = os.path.normpath(os.path.join(self.root, os.path.relpath(base, self.master)))
            os.makedirs(here, exist_ok=True)
            for name in files:
                a, b = os.path.join(base, name), os.path.join(here, name)
                if not os.path.exists(b) or self._mark(a) != self._mark(b):
                    shutil.copy2(a, b)
                    changed = True
        return changed

    @staticmethod
    def _mark(path):
        st = os.stat(path)
        return st.st_size, int(st.st_mtime)

    # ---------- co potřebují jen některé díly ----------
    def add_copies(self):
        """Dvě zapomenuté kopie, jedna v původní velikosti a jedna zmenšená (hledání duplicit)."""
        shutil.copy2(self.path('Potok.jpg'), self.path('Potok - kopie.jpg'))
        with Image.open(self.path('Smrky.jpg')) as im:
            im.resize((900, 600), Image.Resampling.LANCZOS).save(self.path('smrky_zmenseno.jpg'), quality=70)

    def year(self, count=60):
        """Velká složka: výřezy z přibalených fotek se jmény z foťáku. Vyrobí se jednou, pak se kopíruje."""
        d = os.path.join(self.root, YEAR)
        if os.path.isdir(d):
            return d
        stock = os.path.join(os.path.dirname(self.master), 'rok')
        if not os.path.isdir(stock):
            os.makedirs(stock)
            pics = [photo(n).resize((900, 580)) for n in ('louka', 'potok', 'smrky', 'more', 'zima', 'mraky')]
            for i in range(count):
                w = .5 + (i * 37 % 40) / 100
                im = view(pics[i * 7 % len(pics)], (i * 53 % 100) / 100 * (1 - w), (i * 29 % 100) / 100 * (1 - w), w, 1.5, 480)
                name = f'IMG_{4012 + i * 3 + i // 7}.jpg' if i != 41 else 'Pasovka_Hana.jpg'
                im.save(os.path.join(stock, name), quality=82, exif=facts(-6000 + i * 97))
                stamp(os.path.join(stock, name), -6000 + i * 97)
        shutil.copytree(stock, d)
        return d

    def folders(self, *names):
        """Prázdné složky vedle dovolené (přihrádky na třídění)."""
        for name in names:
            os.makedirs(self.dir(name), exist_ok=True)

    def walk(self):
        """Výlet focený dvěma telefony: na každém místě jeden snímek z každého, jména podle čísel telefonu."""
        folder = self.dir(WALK)
        os.makedirs(folder, exist_ok=True)
        for i, name in enumerate(('louka', 'smrky', 'potok', 'mraky', 'more')):
            im = photo(name).resize((900, 580))
            for who, (stem, first, x, y, w) in enumerate((('DSC_', 107, .02, .02, .8), ('IMG_', 2031, .28, .16, .62))):
                path = os.path.join(folder, f'{stem}{first + i:04d}.jpg')
                hours = 24 + i * 1.6 + who * .05
                view(im, x, y, w, 1.5, 900).save(path, quality=85, exif=facts(hours))
                stamp(path, hours)

    def pack(self, name):
        """ZIP s fotkami od kamaráda."""
        with zipfile.ZipFile(self.path(name), 'w', zipfile.ZIP_STORED) as z:
            for i, (src, x, y, w) in enumerate((('smrky', .3, .2, .6), ('potok', .4, .3, .55), ('louka', .35, .2, .6),
                                                ('zima', .2, .2, .7), ('mraky', .25, .1, .7))):
                data = io.BytesIO()
                view(photo(src), x, y, w, 1.5, 1200).save(data, 'JPEG', quality=86, exif=facts(30 + i))
                z.writestr(zipfile.ZipInfo(f'Petr_{i + 1:02d}.jpg', (2026, 6, 27, 18, i, 0)), data.getvalue())
        stamp(self.path(name), 60)

    def fake(self, name):
        """Cvičný obrázek se značkou, jakou v souboru nechává generátor (sám je složený z přibalených fotek)."""
        sky, land = view(photo('mraky'), 0, .05, 1, 1.5, 1200), view(photo('smrky'), .3, .1, .45, 1.5, 1200)
        info = PngImagePlugin.PngInfo()
        info.add_text('parameters', 'Zámek nad mořem mraků, ranní světlo\nSteps: 28, Sampler: DPM++ 2M Karras, CFG scale: 6, '
                                    'Seed: 1234567, Size: 1200x800, Model: cvicny_model')
        Image.blend(sky, land, .42).save(self.path(name), pnginfo=info)
        stamp(self.path(name), 2400)
