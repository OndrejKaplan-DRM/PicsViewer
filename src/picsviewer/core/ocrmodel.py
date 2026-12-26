"""Model přečteného dokumentu z OCR-boy: strany, slova se stavem jistoty, rozvržení (odstavce, tabulky), varianty čtení.

Zdroj je smlouva 1 (klíč „pdf“, rámečky v bodech stránky). Z plného modelu (klíč „pages“) se bere jen to, co ve smlouvě
není: rozlišení obrázku, složení bloků po řádcích a sporné znaky pro návrhy. Když chybí, všechno funguje dál,
jen bez odstavců a návrhů. Klíč slova je text „strana:řádek:slovo“ (pořadí ve smlouvě); na něj se vážou opravy uživatele
`fixes = {klíč: {"text", "puvodni", "kdy"}}`, takže model zůstává tak, jak ho OCR-boy vydal.
"""
import json
import re
from dataclasses import dataclass, field

from .ocrboy import SMLOUVA, OcrError

STAVY = {'ok': 'jisté', 'nejiste': 'nejisté', 'rukou': 'rukopis', 'opraveno': 'opravené'}
SPORNE = ('nejiste', 'rukou')
MAX_SIDE = 12000                 # větší obrázek si OCR-boy zmenší; body pak platí pro zmenšený
KRAJE = '|¦_„"\'`~*•'            # co se u okraje slova nejčastěji přečte z linky tabulky
ZAMENY = {'O': '0', 'o': '0', 'Q': '0', 'l': '1', 'I': '1', 'i': '1', '|': '1', 'S': '5', 's': '5', 'B': '8', 'Z': '2',
          'z': '2', 'g': '9', 'A': '4', 'T': '7'}


@dataclass
class Word:
    key: str
    page: int
    line: int
    text: str
    box: tuple                   # body stránky
    state: str
    conf: float = 1.0
    why: list = field(default_factory=list)
    bold: bool = False
    size: float = 0.0
    hints: list = field(default_factory=list)     # co na papíře nejspíš stálo podle češtiny a dokumentu (OCR-boy od 0.12)
    was: str = ''                # co přečetly motory, když slovo OCR-boy podle češtiny a předlohy sám opravil (od 0.16); `text` je opravený

    @property
    def disputed(self):
        return self.state in SPORNE

    def reasons(self, limit=4):
        """Proč je slovo sporné, lidskou řečí. OCR-boy od 0.13 posílá i slova, u kterých je důvodem jen nízká jistota."""
        if self.was:
            return ([f'OCR-boy tu přečetl „{self.was}“ a podle češtiny a předlohy to sám opravil']
                    + [explain(x) for x in self.why if not x.startswith('motory četly')])[:limit]
        out = [explain(x) for x in self.why[:limit]]
        if not out and self.state == 'nejiste':
            out = ['OCR-boy si tímhle čtením není jistý' + (f' (jistota {self.conf * 100:.0f} %)' if 0 < self.conf < .995 else '')]
        return out


@dataclass
class Item:
    """Kus rozvržení v pořadí čtení: odstavec nebo nadpis (`lines` = řádky slov), nebo tabulka (`cells`)."""
    kind: str                    # para, heading, table
    lines: list = field(default_factory=list)
    align: str = 'left'
    breaks: bool = False         # zachovat konce řádků (adresa)
    rows: int = 0
    cols: int = 0
    ruled: bool = False
    cells: list = field(default_factory=list)     # (r, c, rs, cs, [řádky slov])


class Page:
    def __init__(self, contract, full=None, index=0):
        self.no = int(contract.get('strana', index + 1))
        self.size = contract.get('rozmer') or [0, 0]
        self.light = contract.get('semafor', '')
        self.steps = contract.get('kroky') or []
        self.checks = contract.get('kontroly') or []
        self.from_layer = contract.get('zdroj') == 'vrstva'
        self.lines = []
        self.by_key = {}
        for li, ln in enumerate(contract.get('radky') or []):
            row = []
            for wi, w in enumerate(ln.get('slova') or []):
                word = Word(f'{self.no}:{li}:{wi}', self.no, li, w.get('text', ''), tuple((w.get('box') or [0] * 4)[:4]),
                            w.get('stav', 'ok'), float(w.get('jistota', 1.0) or 0), list(w.get('proc') or []),
                            bool(w.get('tucne')), float(ln.get('velikost') or 0), list(w.get('navrhy') or []),
                            w.get('precteno') or '')
                row.append(word)
                self.by_key[word.key] = word
            self.lines.append(row)
        self._full = full or {}
        prep = self._full.get('prep') or {}
        body = prep.get('body') or {}
        # O kolik proti směru hodin se strana ležící na boku otočila ke čtení. `otoceni` je jen první odhad OCR-boye: když čtení
        # vyjde líp vzhůru nohama, otočí ji o dalších 180° a pravda je v krocích úprav.
        steps = prep.get('geom') or []
        self.turn = int(next((s.get('deg') for s in steps if s.get('k') == 'rot90'), 0 if steps else contract.get('otoceni')) or 0) % 360
        # U obrázku jsou body spočítané z jeho rozlišení; `rozmer` je jen odhad z rohů narovnané strany.
        self.dpi = float(body['dpi']) if body.get('dpi') and 'w' not in body else 0.0
        self._chars = {}
        self._map = {}
        self._link()

    def words(self):
        return [w for ln in self.lines for w in ln]

    def scale(self, img_w, img_h=0):
        """Body stránky → obrazové body obrázku (plné velikosti) o rozměru img_w × img_h."""
        if self.dpi:
            big = max(img_w, img_h)
            return self.dpi / 72 * (big / MAX_SIDE if big > MAX_SIDE else 1.0)
        return img_w / self.size[0] if self.size[0] else 1.0

    def upright(self, box, w, h):
        """Rámeček z předlohy (w × h bodů) na straně otočené tak, jak se čte."""
        x0, y0, x1, y1 = box
        return {90: (y0, w - x1, y1, w - x0), 180: (w - x1, h - y1, w - x0, h - y0), 270: (h - y1, x0, h - y0, x1)}.get(self.turn, box)

    def _link(self):
        """Spáruje slova smlouvy se slovy plného modelu (stejné pořadí řádků i slov)."""
        full = self._full.get('lines') or []
        if len(full) != len(self.lines):
            return
        for mine, theirs in zip(self.lines, full):
            ws = theirs.get('words') or []
            if len(ws) != len(mine):
                continue
            for a, b in zip(mine, ws):
                if a.text == b.get('text'):
                    self._chars[a.key] = b.get('chars') or []
                    self._map.setdefault((tuple(b.get('box') or ()), a.text), []).append(a)

    def _take(self, lines, used):
        out = []
        for ln in lines or []:
            row = []
            for w in ln.get('words') or []:
                for cand in self._map.get((tuple(w.get('box') or ()), w.get('text')), ()):
                    if cand.key not in used:
                        used.add(cand.key)
                        row.append(cand)
                        break
            if row:
                out.append(row)
        return out

    def layout(self):
        """Rozvržení v pořadí čtení. Žádné slovo se neztratí: co není v žádném bloku, přijde na konec."""
        used, out = set(), []
        for b in self._full.get('blocks') or []:
            if b.get('kind') == 'table':
                cells = [(c['r'], c['c'], max(1, c.get('rs', 1)), max(1, c.get('cs', 1)), self._take(c.get('lines'), used))
                         for c in b.get('cells') or []]
                out.append(Item('table', rows=b.get('rows', 0), cols=b.get('cols', 0), ruled=bool(b.get('ruled')),
                                cells=cells))
            elif b.get('kind') in ('para', 'heading'):
                rows = self._take(b.get('lines'), used)
                if rows:
                    out.append(Item(b['kind'], rows, b.get('align', 'left'), bool(b.get('breaks'))))
        rest = [[w for w in ln if w.key not in used] for ln in self.lines]
        rest = [ln for ln in rest if ln]
        if rest:
            out.append(Item('para', rest, breaks=True))
        return out

    def motors(self, word):
        """Co ve slově viděl první a co druhý motor; bez podrobností (starší model) dvakrát výsledek. U slova, které OCR-boy sám opravil,
        jsou v podrobnostech už opravená písmena, takže platí to, co z nich složil před opravou."""
        if word.was:
            return word.was, word.was
        a = b = ''
        chars = self._chars.get(word.key)
        if not chars:
            return word.text, word.text
        for ch in chars:
            ca = cb = ch.get('c', '')
            if ch.get('ab'):                                     # „první|druhý“, nic se píše ∅; „||J“ = první četl svislou čárku
                ca, cb = ('|', ch['ab'][2:]) if ch['ab'].startswith('||') else ch['ab'].partition('|')[::2]
                ca, cb = ca.replace('∅', ''), cb.replace('∅', '')
            a += ca
            b += (ch.get('drop') or '') + cb
        return a, b

    def variants(self, word, limit=4):
        """Jiná možná čtení slova: co přečetly motory před opravou, návrhy OCR-boye podle češtiny, co viděl první a druhý motor, bez linky
        na kraji, písmena místo číslic. Prázdný text = návrh slovo vynechat (linka tabulky přečtená jako „|“)."""
        a, b = self.motors(word)
        t = word.text
        digits = sum(c.isdigit() for c in t)
        bare = t.strip(KRAJE)
        if not bare:
            return ['', *(h for h in word.hints if h != t)][:limit]      # jen linka nebo smítko: návrh slovo vynechat
        cands = [word.was, *word.hints[:2], a, b, bare]          # místo zbyde i na to, co motory opravdu viděly
        if digits and any(c in ZAMENY for c in t):
            cands.append(''.join(ZAMENY.get(c, c) for c in t))
            cands.append(''.join(ZAMENY.get(c, c) for c in bare))
        out = []
        for c in cands:
            if c and c != t and c not in out:
                out.append(c)
        return (out + [h for h in word.hints[2:] if h != t and h not in out])[:limit]


KONTROLY = {'IČO': 'kontrolní číslice IČO', 'DIČ': 'kontrolní číslice DIČ', 'účet': 'kontrolní číslice účtu',
            'RČ': 'kontrolní číslice rodného čísla', 'IBAN': 'kontrolní číslice IBAN', 'součet': 'součet', 'datum': 'datum'}


def explain(why):
    """Důvod nejistoty z OCR-boy lidskou řečí: „l“: motory t / l → první motor četl „t“, druhý „l“."""
    m = re.match(r'(?:„.*?“: )?motory (.*?) / (.*?)(?: – (.*))?$', why)
    if m:
        a, b = (f'„{x}“' if x else 'nic' for x in (g.replace('∅', '').strip() for g in m.group(1, 2)))
        return f'první motor četl {a}, druhý {b}' + (' (rozhodl kontext)' if m.group(3) else '')
    m = re.match(r'(.+?) ([✓✗])$', why)
    if m:
        return KONTROLY.get(m.group(1), 'kontrola ' + m.group(1)) + (' sedí' if m.group(2) == '✓' else ' nesedí')
    m = re.match(r'před („.*?“) vynecháno („.*?“)', why)
    if m:
        return f'druhý motor viděl před {m.group(1)} ještě {m.group(2)}'
    return why.replace('rukopis?', 'vypadá jako rukopis, razítko nebo kresba')


def load(path):
    """Soubor modelu → seznam stran. Neznámá hlavní verze smlouvy = česká chyba, ne pád."""
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError) as e:
        raise OcrError(f'Výsledek čtení se nepodařilo otevřít: {e}') from e
    ver = d.get('smlouva', (d.get('pdf') or {}).get('smlouva', SMLOUVA))
    if int(ver or 0) != SMLOUVA:
        raise OcrError(f'OCR-boy vrátil výsledek ve verzi {ver}, PicsViewer zná verzi {SMLOUVA}. Aktualizujte PicsViewer.')
    full = {p.get('index', i): p for i, p in enumerate(d.get('pages') or [])}
    return [Page(p, full.get(int(p.get('strana', i + 1)) - 1), i)
            for i, p in enumerate((d.get('pdf') or {}).get('strany') or [])]


def disputed(pages):
    """Slova ke kontrole (nejistá a rukopis) přes všechny strany v pořadí čtení."""
    return [w for p in pages for w in p.words() if w.disputed]


def final(word, fixes):
    """(text slova po opravách, je ještě sporné?)"""
    fx = (fixes or {}).get(word.key)
    if fx is not None:
        return fx['text'], False
    return word.text, word.disputed
