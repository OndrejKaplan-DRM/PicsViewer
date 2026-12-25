"""Paměť rámečků okna Staré fotky ve složce BackUp\\stare_fotky: co uživatel opravil a co uložil, přežije zavření okna i pád.

Na každou stranu skenu je jeden malý soubor JSON. Platí jen pro ten soubor, ze kterého vznikl (velikost a čas): když se sken
mezitím změnil, rámečky se nepoužijí. Přejmenovaný nebo přesunutý sken si je najde právě podle velikosti a času, proto jsou i ve
jméně souboru. Po roce se smaže. Fotky samotné tu nejsou, ty leží tam, kam je uživatel uložil.
"""
import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from . import safeio
from .oldphoto import FORMATY, Frame, free_name

FOLDER, KEEP_DAYS = 'stare_fotky', 365                            # podsložka v BackUp a za kolik dní se záznam smaže


@dataclass(frozen=True)
class Saved:
    """Uložená fotka: soubor, jeho stav hned po uložení a rámeček, ze kterého vznikla."""
    path: str
    stamp: list
    frame: Frame

    def mine(self):
        """Je to pořád přesně ten soubor, který program uložil? Jen takový smí nahradit opraveným výřezem."""
        return self.stamp is not None and safeio.stamp(self.path) == self.stamp


def target(scan, i, fmt, folder, page, earlier=None):
    """Kam uložit i-tou fotku: (soubor, nahrazuje dřívější podobu). Přes dřívější podobu téže fotky jen tehdy, když se jí od
    uložení nikdo nedotkl, jinak na první volné jméno. Ptát se až těsně před zápisem."""
    if earlier is not None and earlier.path.lower().endswith('.' + FORMATY[fmt][1]) and earlier.mine():
        if (os.path.basename(os.path.dirname(earlier.path)) == '_output') == bool(folder):
            return earlier.path, True
    return free_name(scan, i, fmt, folder, page)[0], False


def _key(*parts):
    return hashlib.sha1('|'.join(map(str, parts)).encode('utf-8', 'surrogatepass')).hexdigest()[:16]


class Memory:
    def __init__(self, folder):
        self.folder, self._names = Path(folder), None

    def _listing(self):
        """Jména souborů v paměti, ze složky se čtou jen jednou."""
        if self._names is None:
            self._names = {f.name for f in os.scandir(self.folder)} if self.folder.is_dir() else set()
        return self._names

    def read(self, path, page=0):
        """(rámečky, {id: Saved}) pro tuhle stranu skenu, nebo None."""
        now = safeio.stamp(path)
        state, mine = _key(now, page), f'{_key(now, page)}-{_key(safeio.key(path), page)}.json'
        for name in sorted((n for n in self._listing() if n.startswith(state)), key=lambda n: n != mine):
            try:
                raw = json.loads((self.folder / name).read_text(encoding='utf-8'))
                if raw['stav'] == now and (name == mine or not os.path.exists(raw['soubor'])):     # kopie skenu začíná znovu
                    return _unpack(raw, path)
            except (OSError, ValueError, KeyError, TypeError, IndexError):
                continue
        return None

    def write(self, path, page, frames, saved):
        rows = []
        for f in frames:
            r, s = _row(f), saved.get(f.id)
            if s is not None:
                r['ulozeno'] = [s.path, s.stamp, _row(s.frame)]
            rows.append(r)
        self.folder.mkdir(parents=True, exist_ok=True)
        now, place = safeio.stamp(path), f'-{_key(safeio.key(path), page)}.json'
        about, name = {'soubor': path, 'strana': page, 'stav': now, 'kdy': time.time(), 'ramecky': rows}, _key(now, page) + place
        safeio.write_bytes(str(self.folder / name), json.dumps(about, ensure_ascii=False).encode('utf-8', 'surrogatepass'))
        for old in [n for n in self._listing() if n.endswith(place) and n != name]:              # sken se od minula změnil
            (self.folder / old).unlink(missing_ok=True)
            self._names.discard(old)
        self._names.add(name)

    def tidy(self):
        """Smaže rámečky skenů, na které už rok nikdo nesáhl."""
        for f in list(os.scandir(self.folder)) if self.folder.is_dir() else ():
            if f.name.endswith('.json') and time.time() - f.stat().st_mtime > KEEP_DAYS * 86400:
                os.remove(f.path)


def _unpack(raw, path):
    """Rámečky a uložené fotky ze souboru paměti; `path` = kde sken leží teď."""
    frames, saved, old_dir, new_dir = [], {}, os.path.dirname(raw['soubor']), os.path.dirname(path)
    for r in raw['ramecky']:
        f = _frame(r)
        frames.append(f)
        if r.get('ulozeno'):
            where, stamp, what = r['ulozeno']
            if old_dir != new_dir and where.startswith(old_dir + os.sep):                        # složka se přesunula i s fotkami
                there = new_dir + where[len(old_dir):]
                where = there if safeio.stamp(there) == stamp else where
            saved[f.id] = Saved(where, stamp, _frame(what, f.id))
    return tuple(frames), saved


def _row(f):
    texts = {k: v for k, v in (('popis', f.who), ('kdy', f.when)) if v}
    return {'rohy': [[round(v, 2) for v in p] for p in f.quad], 'jistota': [round(s, 3) for s in f.sides], 'otoceni': f.turn,
            'ulozit': f.on, 'cely': f.whole, 'rucne': f.hand, **texts}


def _frame(r, fid=None):
    more = {'who': str(r.get('popis', '')), 'when': str(r.get('kdy', '')), **({} if fid is None else {'id': fid})}
    quad, sides = tuple((float(x), float(y)) for x, y in r['rohy']), tuple(float(s) for s in r['jistota'])
    if len(quad) != 4 or len(sides) != 4:
        raise ValueError('rámeček nemá čtyři rohy')
    return Frame(quad, sides, int(r['otoceni']) % 4, bool(r['ulozit']), bool(r['cely']), bool(r['rucne']), **more)
