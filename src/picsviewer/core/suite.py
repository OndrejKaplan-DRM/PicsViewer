"""Řada Boy: sourozenecké programy ve společné složce a jejich popis `nastroj.json`.

    Boy\\PDFboy\\   Boy\\OCRboy\\   Boy\\PaintBoy\\   Boy\\PicsViewer\\

Nic se neinstaluje a nic se nezapisuje do registru: program je v řadě, když leží ve vedlejší složce. Hledá se ve složce nad
PicsViewerem a o patro výš (Průzkumník rozbalí každý zip do složky navíc), a to až při použití, nikdy při startu. Tvar popisu je
společný (PDF-boy docs/SADA_BOY.md): neznámé klíče se přeskakují, poškozený popis nabídku nerozbije.
"""
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field

FORMAT = 1                       # verze tvaru nastroj.json (nepovinný klíč „sada“); vyšší se nečte
OWN_ID = 'picsviewer'
HINTS = ('boy', 'ocr', 'pics', 'paint', 'pdf')       # o patro níž se dívá jen do složek s takovým jménem
MAX_DIRS, MAX_DEEP, MAX_BYTES, CACHE_S = 300, 20, 256 * 1024, 5.0
IMAGES = ['.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp', '.gif', '.webp']
# Programy bez popisu se poznají podle spustitelného souboru: id → (jméno, okno, příkazová řádka, sloveso, přípony)
KNOWN = {
    'pdf-boy': ('PDF-boy', 'PDFboy', 'PDFboy-cli', 'Otevřít jako dokument', ['.pdf', *IMAGES]),
    'ocr-boy': ('OCR-boy', 'OCRboy', 'OCRboy-cli', 'Přečíst text ze skenu a fotky', ['.pdf', *IMAGES]),
    'paint-boy': ('Paint-Boy', 'PaintBoy', '', 'Upravit obrázek', IMAGES),
}
_cache = None


@dataclass
class Verb:
    """Co program umí udělat se souborem a jak ho zavolat."""
    id: str
    title: str
    exts: list = field(default_factory=list)         # prázdné = všechno, co program bere
    args: list = field(default_factory=lambda: ['{soubor}'])
    window: bool = True                              # běží v okně; bez okna je to volání z jiného programu
    least: int = 1                                   # kolik souborů nejméně potřebuje


@dataclass
class Tool:
    id: str
    name: str
    folder: str
    exe: str = ''
    cli: str = ''
    version: str = ''
    takes: list = field(default_factory=list)
    verbs: list = field(default_factory=list)
    contract: int = 0                                # verze smlouvy modelu textu (OCR-boy: 1)
    described: bool = False                          # má nastroj.json
    problem: str = ''                                # proč nejde použít

    def label(self, verb):
        return f'{self.name} – {verb.title[0].lower()}{verb.title[1:]}' if verb.title else self.name


def program_dir():
    """Složka programu: vedle exe, ve vývoji kořen repa."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


# ---------- vlastní popis ----------
def own_manifest():
    """Popis PicsVieweru pro sourozence. Zapisuje ho sestavení vedle exe; jediný zdroj je tato funkce."""
    from .. import __version__
    from . import formatdb
    drawing = ['.pdf', *IMAGES]
    return {
        'sada': FORMAT, 'id': OWN_ID, 'nazev': 'PicsViewer', 'verze': __version__, 'osa': 'rychly',
        'popis': 'Prohlížení obrázků a dokumentů, převody formátů, staré fotky a výkresy',
        'okno': 'PicsViewer.exe', 'cte_smlouvu': 1,
        'slovesa': [
            {'id': 'otevrit', 'popis': 'Otevřít a prohlížet', 'pripony': sorted(formatdb.known_exts()), 'okno': True,
             'argumenty': ['{soubor}']},
            {'id': 'vykres', 'popis': 'Převést schéma, plán nebo mapu na čáry', 'pripony': drawing, 'okno': True,
             'argumenty': ['--vykres', '{soubor}']},
            {'id': 'fotky', 'popis': 'Narovnat a oříznout staré fotky ze skenu', 'pripony': IMAGES, 'okno': True,
             'argumenty': ['--stare-fotky', '{soubor}']},
        ],
    }


def write_manifest(folder):
    path = os.path.join(folder, 'nastroj.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(own_manifest(), fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    return path


# ---------- čtení popisu ----------
def _file_in(folder, name):
    """Spustitelný soubor ve složce programu, nebo ''. Popis nesmí ukazovat jinam, proto jen holé jméno."""
    if not name or name != os.path.basename(name.replace('\\', '/')) or name in ('.', '..'):
        return ''
    bare = name[:-4] if name.lower().endswith('.exe') else name
    for n in dict.fromkeys((name, bare + '.exe', bare)):         # popis je psaný pro Windows, vývoj a testy běží i jinde
        path = os.path.join(folder, n)
        if os.path.isfile(path):
            return path
    return ''


def _exts(items):
    out = [e.strip().lower() for e in items if isinstance(e, str) and e.strip()] if isinstance(items, list) else []
    return list(dict.fromkeys(e if e.startswith('.') else '.' + e for e in out))


def _number(d, key, other):
    try:
        return int(d.get(key, other) or 0)
    except (TypeError, ValueError):
        return 0


def read_manifest(folder):
    """nastroj.json ve složce → Tool; chybějící, poškozený nebo cizí soubor → None."""
    path = os.path.join(folder, 'nastroj.json')
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, encoding='utf-8-sig') as fh:
            d = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get('id'), str) or not d['id'].strip():
        return None
    t = Tool(d['id'].strip().lower(), str(d.get('nazev') or d['id']), folder, version=str(d.get('verze') or ''),
             contract=_number(d, 'smlouva', 0), described=True)
    form = _number(d, 'sada', FORMAT)
    if form != FORMAT:
        t.problem = 'má novější popis, než tento PicsViewer umí (pomůže novější PicsViewer)' if form > FORMAT else 'má poškozený popis'
        return t
    t.exe, t.cli = _file_in(folder, str(d.get('okno') or '')), _file_in(folder, str(d.get('cli') or ''))
    for v in d['slovesa'] if isinstance(d.get('slovesa'), list) else []:
        if isinstance(v, dict) and isinstance(v.get('id'), str):
            args = [a for a in v['argumenty'] if isinstance(a, str)] if isinstance(v.get('argumenty'), list) else []
            t.verbs.append(Verb(v['id'], str(v.get('popis') or v['id']), _exts(v.get('pripony')), args or ['{soubor}'],
                                v.get('okno') is True, max(1, _number(v, 'min', 1))))
    t.takes = _exts(d.get('prijima')) or list(dict.fromkeys(e for v in t.verbs for e in v.exts))
    if t.exe and not any(v.window for v in t.verbs):
        t.verbs.append(Verb('otevrit', 'Otevřít', list(t.takes)))
    if not t.exe and not t.cli:
        t.problem = 've složce chybí program uvedený v popisu nastroj.json'
    return t


def identify(folder):
    """Je ve složce program řady? Nejdřív podle popisu, pak podle jména spustitelného souboru."""
    t = read_manifest(folder)
    if t is not None:
        return t
    for tid, (name, exe, cli, title, takes) in KNOWN.items():
        found = _file_in(folder, exe + '.exe'), _file_in(folder, cli + '.exe') if cli else ''
        if any(found):
            return Tool(tid, name, folder, *found, takes=list(takes), verbs=[Verb('otevrit', title, list(takes))] if found[0] else [])
    return None


# ---------- hledání ----------
def roots():
    """Kde se hledá. Proměnná PICSVIEWER_SADA (testy, vlastní umístění) určí jedinou složku."""
    env = os.environ.get('PICSVIEWER_SADA')
    if env is not None:
        return [env] if os.path.isdir(env) else []
    up = os.path.dirname(program_dir())
    return [p for p in dict.fromkeys((up, os.path.dirname(up))) if os.path.isdir(p)]


def _dirs(folder):
    try:
        with os.scandir(folder) as it:
            return sorted(e.path for e in it if not e.name.startswith('.') and e.is_dir())
    except OSError:
        return []


def _hinted(path):
    return any(h in os.path.basename(path).lower() for h in HINTS)


def scan(folders=None):
    """Sourozenci, každý jednou: bližší složka a vlastní popis mají přednost."""
    own, found, seen = os.path.normcase(program_dir()), {}, 0
    for root in roots() if folders is None else folders:
        for sub in sorted(_dirs(root), key=lambda p: (not _hinted(p), p)):
            seen += 1
            if seen > MAX_DIRS:
                break
            if os.path.normcase(sub) == own:
                continue
            t = identify(sub)
            if t is None and _hinted(sub):                       # Boy\OCRboy-win64\OCRboy\…
                deep = (identify(p) for p in _dirs(sub)[:MAX_DEEP] if os.path.normcase(p) != own)
                t = next((x for x in deep if x is not None), None)
            if t is None or t.id == OWN_ID:
                continue
            old = found.get(t.id)
            if old is None or (not t.problem and (old.problem or (t.described and not old.described))):
                found[t.id] = t
    order = list(KNOWN)
    return sorted(found.values(), key=lambda t: (order.index(t.id) if t.id in order else 99, t.name.lower()))


def tools(refresh=False):
    """Sourozenci s krátkou pamětí: nabídka se otevírá často a disk se neprohledává pokaždé."""
    global _cache
    key, now = tuple(roots()), time.monotonic()
    if refresh or _cache is None or _cache[0] != key or now - _cache[1] > CACHE_S:
        _cache = key, now, scan()
    return list(_cache[2])


def find(tid):
    return next((t for t in tools() if t.id == tid and not t.problem), None)


def offers(name, count=1):
    """Co jde se souborem udělat v oknech sourozenců: [(program, sloveso, předat jako PNG)].

    Formát, který program nečte, ale obrázek PNG ano, se předá jako kopie v PNG."""
    ext, out = os.path.splitext(name)[1].lower(), []
    for t in tools():
        for v in t.verbs if t.exe and not t.problem else []:
            exts = v.exts or t.takes
            if v.window and count >= v.least and (not exts or ext in exts or '.png' in exts):
                out.append((t, v, bool(exts) and ext not in exts))
    return out


# ---------- spuštění ----------
def command(tool, verb, files):
    """Příkaz pro sloveso: {soubor} = první soubor, {soubory} = všechny; {vystup} dává smysl jen u příkazové řádky."""
    argv = [tool.exe if verb.window else tool.cli]
    for a in verb.args:
        argv += files if a == '{soubory}' else files[:1] if a == '{soubor}' else [] if a == '{vystup}' else [a]
    return argv


def launch(tool, verb, files):
    """Spustí sourozence samostatně: zavření PicsVieweru ho neukončí. Vrátí použitý příkaz."""
    argv = command(tool, verb, [os.path.abspath(f) for f in files])
    kw = {'cwd': tool.folder, 'close_fds': True, 'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    if os.name == 'nt':
        kw['creationflags'] = 0x00000008 | 0x00000200            # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw['start_new_session'] = True
    subprocess.Popen(argv, **kw)                                 # noqa: S603 – program ze složky řady, vybral ho uživatel
    return argv


def report():
    """Kde se sourozenci hledají a co se našlo, lidsky."""
    places = roots()
    out = ['Programy řady Boy (PDF-boy, OCR-boy, Paint-Boy) se neinstalují: stačí je rozbalit do společné složky vedle PicsVieweru.', '',
           'Společná složka: ' + (places[0] if places else os.path.dirname(program_dir()))]
    if len(places) > 1:
        out.append('Hledá se i v: ' + places[1])
    found = tools(refresh=True)
    out += ['', 'Nalezeno:' if found else 'Nalezeno: nic']
    out += [f'• {t.name} {t.version}'.rstrip() + (f': {t.problem}' if t.problem else '') + f'\n   {t.folder}' for t in found]
    return '\n'.join(out)
