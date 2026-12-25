"""Soubory výkresu: pracovní SVG, export do DXF, PDF, PNG a čistého SVG, průběžná záloha rozdělané práce."""
import hashlib
import io
import os
import re
import time

from ...core import activity, safeio, vekdxf, veksvg, versions

EXPORTS = {'dxf': 'DXF – AutoCAD, LibreCAD, CorelDraw (*.dxf)', 'pdf': 'PDF – vektorové, k tisku (*.pdf)',
           'png': 'PNG – obrázek (*.png)', 'svg': 'SVG bez předlohy a seznamu změn (*.svg)'}
KEEP_DAYS = 30


def background_bytes(pil):
    """Předloha pro uložení do SVG: JPEG, šedý, když v obrázku barvy nejsou."""
    im = pil.convert('RGB')
    small = im.resize((200, 200)).convert('HSV').getchannel('S')
    if sum(small.histogram()[60:]) < 400:                        # do setiny plochy výraznější barvy = zažloutlý papír
        im = im.convert('L')
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=82)
    return out.getvalue()


def default_path(source, page=None):
    """Kam se výkres uloží poprvé: vedle originálu, a když tam takový soubor je, jako další verze."""
    path = os.path.splitext(source)[0] + ('' if page is None else f'_strana{page + 1}') + '.svg'
    return versions.next_path(path) if os.path.exists(path) else path


def digest(data):
    return hashlib.sha256(data).digest()


def digest_of(path):
    """Otisk souboru, nebo None, když tam žádný není."""
    try:
        with open(path, 'rb') as f:
            return digest(f.read())
    except OSError:
        return None


def save_svg(win, d, path, back):
    """Uloží pracovní SVG a vrátí jeho otisk. Předchozí podobu souboru zálohuje deník Zpět."""
    data = veksvg.dumps(d, back)
    with win.rec(f'Uložit výkres: {os.path.basename(path)}') as rec:
        rec.quiet = True
        rec.will_write(path)
        safeio.write_bytes(path, data)
    d.set_saved()
    activity.get().log('ulozeno', f'Výkres uložen: {len(d.shapes)} tvarů, {len(d.changes)} změn', path)
    return digest(data)


def export(win, d, path, kind, title=''):
    """Zapíše výkres v jiném formátu. Zapisuje se vedle a cíl se vymění až hotový."""
    from . import vekpaint
    with win.rec(f'Export výkresu: {os.path.basename(path)}') as rec:
        rec.quiet = True
        rec.will_write(path)
        if kind == 'dxf':
            safeio.write_bytes(path, vekdxf.dumps(d))
        elif kind == 'svg':
            safeio.write_bytes(path, veksvg.dumps(d, clean=True))
        else:
            with safeio.writing(path) as tmp:
                if kind == 'pdf':
                    vekpaint.to_pdf(d, tmp, title)
                elif not vekpaint.to_image(d, max(2400, round(max(d.size)))).save(tmp, 'PNG'):
                    raise OSError('Obrázek nejde zapsat.')
    activity.get().log('ulozeno', f'Výkres exportován do {kind.upper()}', path)


class Rescue:
    """Rozdělaný výkres se průběžně ukládá do složky BackUp\\vykresy, aby ho nevzal pád programu ani vypnutí počítače.
    Po uložení se záloha smaže; když zbyla, editor ji při dalším otevření téhož souboru nabídne. Zahozená práce se jen
    odloží pod jménem originálu a časem, smaže se až po měsíci."""

    def __init__(self, folder, key, name=''):
        self.folder, self.name = str(folder), re.sub(r'[^\w.-]+', '_', os.path.splitext(name)[0])[:60] or 'vykres'
        name = hashlib.sha256(safeio.key(key).encode()).hexdigest()[:24]
        self.path = os.path.join(self.folder, name + '.svg')

    def write(self, d, back):
        os.makedirs(self.folder, exist_ok=True)
        safeio.write_bytes(self.path, veksvg.dumps(d, back), durable=False)

    def found(self):
        """Čas zálohy, nebo 0. Přitom uklidí zálohy starší než měsíc."""
        try:
            for f in os.scandir(self.folder):
                if time.time() - f.stat().st_mtime > KEEP_DAYS * 86400:
                    os.remove(f.path)
            return os.path.getmtime(self.path)
        except OSError:
            return 0

    def read(self):
        with open(self.path, 'rb') as f:
            return veksvg.loads(f.read())

    def drop(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def put_aside(self):
        """Uživatel rozdělanou práci nechce: přejmenuje se, ať nepřekáží, a smaže se až po měsíci. Vrací nové jméno."""
        name = f'{self.name}_zahozeno_{time.strftime("%Y-%m-%d_%H-%M-%S")}.svg'
        try:
            os.replace(self.path, os.path.join(self.folder, name))
        except OSError:
            return ''
        return name
