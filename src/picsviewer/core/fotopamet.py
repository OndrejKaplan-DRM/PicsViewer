"""Paměť rámečků okna Staré fotky ve složce BackUp\\stare_fotky: co uživatel opravil a co uložil, přežije zavření okna i pád.

Na každou stranu skenu je jeden malý soubor JSON. Platí jen pro ten soubor, ze kterého vznikl (velikost a čas): když se sken
mezitím změnil, rámečky se nepoužijí. Po roce se smaže. Fotky samotné tu nejsou, ty leží tam, kam je uživatel uložil.
"""
import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from . import safeio
from .oldphoto import Frame

KEEP_DAYS = 365


@dataclass(frozen=True)
class Saved:
    """Uložená fotka: soubor, jeho stav hned po uložení a rámeček, ze kterého vznikla."""
    path: str
    stamp: list
    frame: Frame

    def mine(self):
        """Je to pořád přesně ten soubor, který program uložil? Jen takový smí nahradit opraveným výřezem."""
        return self.stamp is not None and safeio.stamp(self.path) == self.stamp


class Memory:
    def __init__(self, folder):
        self.folder = Path(folder)

    def _file(self, path, page):
        return self.folder / (hashlib.sha1(f'{safeio.key(path)}|{page}'.encode('utf-8', 'surrogatepass')).hexdigest()[:24] + '.json')

    def read(self, path, page=0):
        """(rámečky, {id: Saved}) pro tuhle stranu skenu, nebo None."""
        try:
            raw = json.loads(self._file(path, page).read_text(encoding='utf-8'))
            if raw['stav'] != safeio.stamp(path):
                return None
            frames, saved = [], {}
            for r in raw['ramecky']:
                f = _frame(r)
                frames.append(f)
                if r.get('ulozeno'):
                    where, stamp, what = r['ulozeno']
                    saved[f.id] = Saved(where, stamp, _frame(what, f.id))
            return tuple(frames), saved
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return None

    def write(self, path, page, frames, saved):
        rows = []
        for f in frames:
            r, s = _row(f), saved.get(f.id)
            if s is not None:
                r['ulozeno'] = [s.path, s.stamp, _row(s.frame)]
            rows.append(r)
        self.folder.mkdir(parents=True, exist_ok=True)
        about = {'soubor': path, 'strana': page, 'stav': safeio.stamp(path), 'kdy': time.time(), 'ramecky': rows}
        safeio.write_bytes(str(self._file(path, page)), json.dumps(about, ensure_ascii=False).encode('utf-8', 'surrogatepass'))

    def forget(self, path, page=0):
        self._file(path, page).unlink(missing_ok=True)

    def tidy(self):
        """Smaže rámečky skenů, na které už rok nikdo nesáhl."""
        for f in list(os.scandir(self.folder)) if self.folder.is_dir() else ():
            if f.name.endswith('.json') and time.time() - f.stat().st_mtime > KEEP_DAYS * 86400:
                os.remove(f.path)


def _row(f):
    return {'rohy': [[round(v, 2) for v in p] for p in f.quad], 'jistota': [round(s, 3) for s in f.sides], 'otoceni': f.turn,
            'ulozit': f.on, 'cely': f.whole, 'rucne': f.hand}


def _frame(r, fid=None):
    more = {} if fid is None else {'id': fid}
    quad, sides = tuple((float(x), float(y)) for x, y in r['rohy']), tuple(float(s) for s in r['jistota'])
    if len(quad) != 4 or len(sides) != 4:
        raise ValueError('rámeček nemá čtyři rohy')
    return Frame(quad, sides, int(r['otoceni']) % 4, bool(r['ulozit']), bool(r['cely']), bool(r['rucne']), **more)
