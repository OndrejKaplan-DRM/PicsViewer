"""Pracovní deník: co uživatel s programem dělal (otevřel, upravil, uložil, přesunul, smazal, vrátil).

Slouží k rekonstrukci („kam se mi ztratila fotka“, „co jsem včera přepsal“) a k záložce „Mám problém“.
Jeden textový soubor na den `PracovniDenik/RRRR-MM-DD.txt`, řádek = událost, pole oddělená tabulátorem:
    čas  druh  text  cesta  {json s podrobnostmi}
Čitelné v Poznámkovém bloku i strojově. Zápis nikdy nevyhodí výjimku – deník nesmí zastavit práci.
Úklid: dny starší než `keep_days` se sbalí do `Archiv/PracovniDenik_RRRR-MM.zip`.
"""
import datetime as _dt
import json
import os
import threading
import time
import zipfile

KINDS = {
    'start': 'Start', 'konec': 'Konec', 'slozka': 'Složka', 'otevreno': 'Otevřeno', 'uprava': 'Úprava',
    'ulozeno': 'Uloženo', 'verze': 'Nová verze', 'zmena': 'Změna souborů', 'vraceno': 'Vráceno', 'znovu': 'Znovu',
    'chyba': 'Chyba', 'varovani': 'Varování', 'uklid': 'Úklid', 'poznamka': 'Poznámka',
}

_current = None


def get():
    """Deník běžícího programu (nebo tichá náhrada, když ještě nevznikl – testy, samotest)."""
    return _current or _NULL


def install(act):
    global _current
    _current = act
    return act


def _sanitize(s):
    return str(s).replace('\t', ' ').replace('\r', ' ').replace('\n', ' ⏎ ')


class Activity:
    def __init__(self, folder, archive, keep_days=30):
        self.folder, self.archive, self.keep_days = str(folder), str(archive), keep_days
        self.lock = threading.Lock()
        self.listeners = []
        os.makedirs(self.folder, exist_ok=True)

    def day_file(self, day=None):
        day = day or _dt.date.today()
        return os.path.join(self.folder, f'{day.isoformat()}.txt')

    def log(self, kind, text, path='', **data):
        ts = time.time()
        line = '\t'.join([_dt.datetime.fromtimestamp(ts).strftime('%H:%M:%S'), kind, _sanitize(text), _sanitize(path),
                          json.dumps(data, ensure_ascii=False, default=str) if data else ''])
        try:
            with self.lock, open(self.day_file(), 'a', encoding='utf-8') as fh:
                fh.write(line + '\n')
        except OSError:
            return
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:   # noqa: BLE001 – posluchač (okno) nesmí shodit zápis
                pass

    # ---------- čtení ----------
    def days(self):
        try:
            names = sorted((n for n in os.listdir(self.folder) if len(n) == 14 and n.endswith('.txt')), reverse=True)
        except OSError:
            return []
        return [n[:10] for n in names]

    def read(self, days=30, query='', kinds=None):
        """Události od nejnovější; query hledá v textu i cestě (bez ohledu na velikost písmen)."""
        q = query.strip().lower()
        out = []
        for d in self.days()[:days]:
            try:
                with open(os.path.join(self.folder, d + '.txt'), encoding='utf-8', errors='replace') as fh:
                    lines = fh.read().splitlines()
            except OSError:
                continue
            for ln in reversed(lines):
                ev = parse_line(d, ln)
                if ev is None or (kinds and ev['kind'] not in kinds):
                    continue
                if q and q not in (ev['text'] + ' ' + ev['path'] + ' ' + json.dumps(ev['data'], ensure_ascii=False)).lower():
                    continue
                out.append(ev)
        return out

    def trail(self, name, days=365):
        """Stopa souboru podle jména: všechny události, kde se jméno objeví (i jako původní nebo nové jméno)."""
        n = os.path.basename(name).lower()
        return [e for e in self.read(days, n)]

    # ---------- úklid ----------
    def housekeeping(self, today=None):
        """Sbalí dny starší než keep_days do měsíčních zipů v Archivu. Vrátí počet sbalených dnů."""
        today = today or _dt.date.today()
        packed = 0
        for d in self.days():
            try:
                day = _dt.date.fromisoformat(d)
            except ValueError:
                continue
            if (today - day).days <= self.keep_days:
                continue
            src = os.path.join(self.folder, d + '.txt')
            os.makedirs(self.archive, exist_ok=True)
            zpath = os.path.join(self.archive, f'PracovniDenik_{d[:7]}.zip')
            try:
                with zipfile.ZipFile(zpath, 'a', zipfile.ZIP_DEFLATED) as z:
                    if d + '.txt' not in z.namelist():
                        z.write(src, d + '.txt')
                os.remove(src)
                packed += 1
            except (OSError, zipfile.BadZipFile):
                continue
        return packed


def parse_line(day, ln):
    parts = ln.split('\t')
    if len(parts) < 4:
        return None
    try:
        data = json.loads(parts[4]) if len(parts) > 4 and parts[4] else {}
    except ValueError:
        data = {}
    return {'day': day, 'time': parts[0], 'kind': parts[1], 'label': KINDS.get(parts[1], parts[1]),
            'text': parts[2], 'path': parts[3], 'data': data}


class _Null:
    listeners = []

    def log(self, *a, **k):
        pass

    def read(self, *a, **k):
        return []

    def trail(self, *a, **k):
        return []

    def days(self):
        return []

    def housekeeping(self, *a, **k):
        return 0


_NULL = _Null()


def folder_size(path):
    total, n = 0, 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
                n += 1
            except OSError:
                pass
    return total, n
