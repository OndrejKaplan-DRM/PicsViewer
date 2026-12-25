"""Záloha rozdělaných úprav obrázku ve složce BackUp\\rozdelane: po pádu programu nebo výpadku proudu je příští start nabídne.

Jedna záloha = `<čas>_<číslo>.json` (soubor, strana, kroky) a obrázek PNG nebo TIFF vedle. Dokud program běží, drží zámek
`<čas>_<číslo>.lock`; záloha bez živého zámku zbyla po pádu. Úpravy, které uživatel zahodil, se odloží do podsložky
`zahozene` a smažou se po měsíci nebo když jich je moc.
"""
import json
import os
import re
import time
import uuid
from pathlib import Path

from PIL import Image

from ..paths import process_lock
from . import safeio

KEEP_DAYS, KEEP_MB = 30, 500
PNG = ('1', 'L', 'LA', 'I;16', 'P', 'RGB', 'RGBA')               # ostatní režimy barev (CMYK, Lab, F) umí jen TIFF


def _stamp(path):
    try:
        st = os.stat(path)
        return [st.st_size, round(st.st_mtime, 3)]
    except OSError:
        return None


class Draft:
    """Záloha na disku. `about`: soubor, jmeno, strana, kroky, geom, pixel, stav (velikost a čas originálu), kdy, obrazek."""

    def __init__(self, base, about):
        self.base, self.about = Path(base), about

    @property
    def image(self):
        return self.base.parent / self.about['obrazek']

    def load(self):
        with Image.open(self.image) as im:
            im.load()
            return im.copy()

    def changed_since(self):
        """Uložil mezitím originál někdo jiný?"""
        return self.about.get('stav') is not None and _stamp(self.about['soubor']) != self.about['stav']

    def drop(self):
        for p in self.base.parent.glob(self.base.name + '.*'):
            if p.suffix != '.lock':
                p.unlink(missing_ok=True)


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.mine = self._lock = None                            # záloha téhle instance programu

    def write(self, img, path, page, steps, geom=(), pixel=True):
        """Uloží rozdělaný obrázek; předchozí zálohu téhle instance nahradí až hotová nová."""
        if self.mine is None:
            self.folder.mkdir(parents=True, exist_ok=True)
            base = self.folder / f'{time.strftime("%Y-%m-%d_%H-%M-%S")}_{uuid.uuid4().hex[:6]}'
            self._lock = process_lock(base)
            self._lock.tryLock(0)
            self.mine = Draft(base, {})
        png, base = img.mode in PNG, self.mine.base
        out = Path(f'{base}.{"png" if png else "tif"}')
        bare = img.copy()
        bare.info = {}
        with safeio.writing(str(out), durable=False) as tmp:
            bare.save(tmp, 'PNG', compress_level=1) if png else bare.save(tmp, 'TIFF')
        self.mine.about = {'soubor': path, 'jmeno': os.path.basename(path), 'strana': page, 'kroky': list(steps), 'geom': list(geom),
                           'pixel': bool(pixel), 'stav': _stamp(path), 'kdy': time.time(), 'obrazek': out.name}
        safeio.write_bytes(f'{base}.json', json.dumps(self.mine.about, ensure_ascii=False).encode('utf-8'))
        Path(f'{base}.{"tif" if png else "png"}').unlink(missing_ok=True)

    def drop(self):
        """Uloženo, nebo vráceno do původního stavu: zálohu už nikdo nepotřebuje."""
        if self.mine is not None:
            self.mine.drop()
            self.mine.about = {}

    def aside(self, draft=None):
        """Zahozené úpravy: obrázek dostane jméno originálu a zůstane měsíc v podsložce. Vrací cestu, nebo ''."""
        d = draft or self.mine
        if d is None or not d.about or not d.image.exists():
            return ''
        folder = self.folder / 'zahozene'
        folder.mkdir(exist_ok=True)
        name = re.sub(r'[<>:"/\\|?*]+', '_', os.path.splitext(d.about['jmeno'])[0])[:60] or 'obrazek'
        dst = folder / f'{name}_{time.strftime("%Y-%m-%d_%H-%M-%S")}{d.image.suffix}'
        safeio.move_file(str(d.image), str(dst))
        d.drop()
        self._tidy(folder)
        return str(dst)

    def close(self):
        if self._lock is not None:
            self._lock.unlock()
        self.mine = self._lock = None

    def left(self):
        """Zálohy, které zbyly po spadlém programu, od nejnovější."""
        out = []
        for p in self.folder.glob('*.json'):
            base = p.with_suffix('')
            if self.mine is not None and base == self.mine.base:
                continue
            lock = process_lock(base)
            if not lock.tryLock(0):
                continue                                         # patří jinému běžícímu oknu
            lock.unlock()
            try:
                d = Draft(base, json.loads(p.read_text(encoding='utf-8')))
                if d.image.exists():
                    out.append(d)
            except (OSError, ValueError, KeyError):
                continue
        return sorted(out, key=lambda d: -d.about.get('kdy', 0))

    @staticmethod
    def _tidy(folder):
        files = sorted(((f.stat().st_mtime, f.stat().st_size, f.path) for f in os.scandir(folder)), reverse=True)
        room = KEEP_MB * 2**20
        for k, (when, size, path) in enumerate(files):
            room -= size
            if k and (room < 0 or time.time() - when > KEEP_DAYS * 86400):
                os.remove(path)
