"""Přepis popisků výkresu 2/2: z několika čtení téhož popisku jeden text a co na něm nesedí.

`gather` přiřadí slova z modelu OCR-boy popiskům (`vekcteni.compose` řekl, kde který leží). Každý popisek je přečtený třikrát
dvěma motory, tedy šestkrát. Vyhraje text, na kterém se shodne nejvíc čtení a jehož počet písmen odpovídá obrysu. Jistý je, jen když
ho viděly oba motory a výrazná většina čtení; jinak ho okno předloží ke schválení i s ostatními možnostmi.
"""
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

from .vekcteni import GAP

ZNAKY = 'ΩωµμØø⌀∅°²³±≈×÷−≤≥√αβγδ∑'            # znaky, které první motor nezná a čte místo nich něco podobného
NAPODOBENINY = {'Ω': '0oOQ©G2', 'µ': 'uwpyi', '²': '2?*zZž"’', '³': '3?*8', '≈': '=~*x-', '×': 'xX*%', '°': 'o0*"’', 'Ø': '0O8@G',
                '⌀': '0O8@GØ', '±': '+t*'}
CISLICE = {'0': 'oOQD', '1': 'lI|i!', '2': 'zZ', '5': 'sS', '6': 'b', '8': 'B', '9': 'g'}
SMITKA = '|¦_~`•·'                           # linka nebo zrno papíru přečtené jako znak
BEZNE = 'Ωµ²³°×≈±Ø⌀'                         # značky, které na výkresu čekáme: když je motor vidí, nejspíš tam jsou
PISMO = re.compile(r'[^\w\s.,:;()\[\]/%+*="„“”\'&#<>-]|[^\W\d_a-zA-ZáčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ]')     # mimo češtinu
ZNACKA = re.compile(r'[A-ZČŠŽ]{1,3}\d{1,3}[a-z]?$')                     # R1, C12, TR3a
CISLO = re.compile(r'[(±+-]?\d+([.,:/]\d+)*[).,;]?$')
SLOVO = re.compile(r'[(„"]?([A-ZÁ-Ž]?[a-zá-ž]{3,}|[A-ZÁ-Ž]{2,}|mm|cm|dm|km|kg|do|na|od|po|ze|ve|se|pr|tl|st|bm)[).,:;“"]*$')


@dataclass
class Reading:
    cut: int
    text: str
    sure: bool = False
    why: str = ''
    others: list = field(default_factory=list)     # jiná možná čtení, nejpravděpodobnější první


def plain(text):
    """Text k porovnání: bez mezer a s jedním druhem pomlčky."""
    return re.sub(r'\s+', '', re.sub('[‐‑‒–—−]+-?', '-', text)).replace('μ', 'µ')


def parts(text):
    """(nejméně, nejvíc) souvislých kusů, ze kterých se text skládá: tečka nad i, háčky a dvojtečka jsou zvlášť."""
    lo = hi = 0
    for ch in text:
        if not ch.isspace():
            marks = len(unicodedata.normalize('NFD', ch)) - 1
            lo += 1
            hi += 3 if ch == '%' else 1 + max(marks, int(ch in 'ij:;=!?"„“”÷≈≤≥'))
    return lo, hi


def _boxes(polys):
    """Rámečky kusů písma zleva doprava, bez děr uvnitř písmen."""
    boxes = [(min(x for x, _ in p), min(y for _, y in p), max(x for x, _ in p), max(y for _, y in p)) for p in polys]
    out = []
    for b in sorted(boxes, key=lambda b: (b[0] - b[2]) * (b[3] - b[1])):
        if not any(a[0] <= b[0] and a[1] <= b[1] and b[2] <= a[2] and b[3] <= a[3] for a in out):
            out.append(b)
    return sorted(out)


def _dashes(text, boxes):
    """Krátká, nebo dlouhá pomlčka podle předlohy: motory je pletou, na obrysu je délka vidět."""
    tall = sorted(b[3] - b[1] for b in boxes)
    size = tall[int(.75 * (len(tall) - 1))] if tall else 0
    seen = [b for b in boxes if b[2] - b[0] > 1.7 * (b[3] - b[1]) and b[3] - b[1] < .35 * size]
    text = re.sub('[‐‑‒–—−]+-?', '-', text)
    if text.count('-') != len(seen) or not seen:
        return text
    size_of = iter('–' if b[2] - b[0] > .58 * size else '-' for b in seen)
    return ''.join(next(size_of) if ch == '-' else ch for ch in text)


def _slip(text, at, b):
    """Je `b` běžný přehmat motoru místo znaku `text[at]`? Buď znak, který motor nezná, nebo písmeno místo číslice v čísle."""
    a = text[at]
    if a in ZNAKY:
        return 0 < len(b) <= 2 and all(c in NAPODOBENINY.get(a, b) for c in b)
    near = text[max(0, at - 1):at], text[at + 1:at + 2]
    return len(b) == 1 and b in CISLICE.get(a, '') and (near[1].isdigit() or near[0].isdigit() or near[0].isupper())


@lru_cache(maxsize=20000)
def _differ(best, seen):
    """(chyby, drobné přehmaty) čtení proti textu: nejlevnější převod po znacích, přehmat stojí desetinu chyby."""
    a = 0
    while a < min(len(best), len(seen)) and best[a] == seen[a]:
        a += 1
    n, m = len(best), len(seen)
    while n > a and m > a and best[n - 1] == seen[m - 1]:
        n, m = n - 1, m - 1
    rows = [[0.0] * (m - a + 1) for _ in range(n - a + 1)]
    for q in range(1, m - a + 1):
        rows[0][q] = rows[0][q - 1] + (.1 if seen[a + q - 1] in SMITKA else 1)
    for p in range(1, n - a + 1):
        at, row, above = a + p - 1, rows[p], rows[p - 1]
        row[0] = above[0] + 1
        for q in range(1, m - a + 1):
            ch = seen[a + q - 1]
            row[q] = min(above[q] + 1, row[q - 1] + (.1 if ch in SMITKA else 1),
                         above[q - 1] + (0 if ch == best[at] else .1 if _slip(best, at, ch) else 1))
            if q > 1 and best[at] in ZNAKY and _slip(best, at, seen[a + q - 2] + ch):
                row[q] = min(row[q], above[q - 2] + .1)
    cost = rows[-1][-1]
    return int(cost + .05), round((cost - int(cost + .05)) * 10)


def _like(best, seen):
    """Jak moc čtení `seen` podporuje text `best`: 1 = stejné, 0,9 = liší se jen přehmatem, který motor dělá běžně."""
    wrong, slips = _differ(best, seen)
    return max(0.0, .6 - 2 * wrong / len(best)) if wrong else .9 if slips else 1.0


def _usual(text):
    """Podíl slov, která vypadají jako popisek výkresu (značka součástky, číslo, slovo)."""
    words = text.split()
    return sum(bool(ZNACKA.match(w) or CISLO.match(w) or SLOVO.match(w)) for w in words) / max(1, len(words))


def settle(cut, polys, reads):
    """`reads` = [(zdroj, výsledek, první motor, druhý motor), …] → Reading."""
    reads = [r for r in reads if r[1].strip()]
    if not reads:
        return Reading(cut, '', why='OCR-boy tu nic nepřečetl')
    boxes = _boxes(polys)
    seen = [plain(t) for r in reads for t in r[2:]]
    raw = {}
    for r in reads:
        for t in r[1:]:
            raw.setdefault(plain(t), Counter())[t] += 1

    def off(text):                                               # kolik kusů písma proti textu přebývá nebo chybí
        lo, hi = parts(text)
        return max(0, len(boxes) - hi, lo - len(boxes) - max(1, .25 * lo))         # sousední písmena se dotknou snadno

    def score(text):
        good = sum(_like(text, t) for t in seen) / len(seen) + .08 * sum(plain(r[1]) == text for r in reads) / len(reads)
        shown = raw[text].most_common(1)[0][0]
        good -= min(.4, .15 * off(text) / max(1, .06 * len(boxes))) + .15 * any(c in SMITKA for c in text)
        odd = [c for c in PISMO.findall(text) if c not in ZNAKY]
        return good + .12 * _usual(shown) + .1 * any(c in BEZNE for c in text) - min(.2, .05 * len(odd))
    order = sorted((t for t in raw if t), key=score, reverse=True)
    if not order:
        return Reading(cut, '', why='OCR-boy tu nic nepřečetl')
    best = order[0]
    first, second = ([_like(best, plain(r[k])) >= .9 for r in reads] for k in (2, 3))
    same = (sum(first) + sum(second)) / len(seen)
    need = .66 if len(best) > 2 or ZNACKA.match(best) else 1.0
    show = [_dashes(raw[t].most_common(1)[0][0], boxes) for t in order]
    holes = _holes(polys, boxes)
    better = [h for t in show[:4] for h in hints(t, holes) if h != show[0]]
    round_ = [h for h in better if h[0] == 'Ø']
    if round_ and holes > 1:                                     # přeškrtnuté kolečko má na obrysu dvě díry, nula jednu
        return Reading(cut, round_[0], False, 'podle obrysu značka průměru', [t for t in dict.fromkeys(show) if t != round_[0]][:6])
    if not (any(first) and any(second)):
        why = 'motory OCR-boye se na textu neshodly'
    elif same < need:
        why = 'jednotlivá čtení se liší'
    elif off(best) > max(0, .06 * len(boxes)):
        why = 'počet písmen neodpovídá předloze'
    elif hints(show[0], holes):
        why = 'na výkresu by dávalo smysl i jiné čtení'
    else:
        why = ''
    return Reading(cut, show[0], not why, why, [t for t in dict.fromkeys(better + show[1:]) if t != show[0]][:6])


def _holes(polys, boxes):
    """Kolik děr má první písmeno: přeškrtnuté Ø dvě, nula a O jednu."""
    a = boxes[0]
    inner = sum(a[0] < min(x for x, _ in p) and max(x for x, _ in p) < a[2] and a[1] < min(y for _, y in p) and max(y for _, y in p) < a[3]
                for p in polys)
    return inner


def hints(text, holes=1):
    """Co by na výkresu dávalo smysl: hodnota odporu končí Ω, kondenzátoru F, průměr začíná Ø. Jen návrh, sám se nikdy nepoužije."""
    out = []
    if m := re.match(r'(R\d+\s+.*?\d\s?[kKM]?)\s?[0OoQDG]$', text):
        out.append(re.sub(r'(\d)\s?([kKM]?)$', lambda q: f'{q[1]} {q[2].replace("K", "k")}Ω', m[1]))
    if m := re.match(r'(C\d+\s+.*?\d)\s?([pnuyw])[FEP]\b(.*)$', text):
        out.append(f'{m[1]} {"µ" if m[2] in "uyw" else m[2]}F{m[3]}')
    if (m := re.match(r'(?:[0Oo©D@]|DD|D9) ?([1-9]\d{1,3})$', text)) and (holes > 1 or ' ' in text):
        out.append(f'Ø {m[1]}')
    if m := re.match(r'[1Il|][0Oo](\d{1,2})( \D.*|$)', text):
        out.append(f'IO{m[1]}{m[2]}')
    return [t for t in out if t != text]


def gather(d, places, pages, sizes):
    """Model z OCR-boy (`ocrmodel.load`) → {obrys: Reading}. `sizes` = velikosti stran listu v bodech."""
    found = {}
    for n, page in enumerate(pages):
        mine = [p for p in places if p.page == n]
        k = page.scale(*sizes[n]) if n < len(sizes) else 1.0
        for w in page.words():
            y = (w.box[1] + w.box[3]) / 2 * k
            p = min(mine, key=lambda p: abs((p.y0 + p.y1) / 2 - y), default=None)
            if p is not None and p.y0 - GAP / 2 <= y <= p.y1 + GAP / 2 and w.box[0] * k < p.x1 + GAP:
                found.setdefault((p.cut, p.page, p.source), []).append((w.box[0], w.text, *page.motors(w), bool(w.was)))
    out = {}
    for cut in dict.fromkeys(p.cut for p in places):
        reads, fixed = [], []
        for (c, _page, source), words in sorted(found.items(), key=lambda q: q[0][1]):
            if c == cut:
                words = [w[1:] for w in sorted(words)]
                reads.append((source, *(' '.join(t for t in col if t) for col in list(zip(*words))[:3])))
                fixed += [reads[-1][1]] if any(w[3] for w in words) else []
        r = out[cut] = settle(cut, d.cuts[cut][1], reads)
        if r.sure and 2 * sum(plain(t) != plain(r.text) for t in fixed) >= len(reads):      # motory se shodly, OCR-boy to podle češtiny přepsal
            r.sure, r.why = False, 'OCR-boy tu podle češtiny čeká jiné slovo'
            r.others = list(dict.fromkeys([t for t in fixed if plain(t) != plain(r.text)] + r.others))[:6]
    return out


def spots(text, others):
    """Slova, na kterých jiná čtení vidí něco jiného: [(začátek, konec, (náhrady, …))] v pořadí textu."""
    words, out = [m.span() for m in re.finditer(r'\S+', text)], {}
    mine = [text[a:b] for a, b in words]
    for his in (t.split() for t in others):
        for what, i, j, k, n in SequenceMatcher(None, mine, his, autojunk=False).get_opcodes():
            if what in ('insert', 'delete'):                     # slovo navíc nebo míň: ukázat ho i se sousedem
                i, k, j, n = (i - 1, k - 1, j, n) if i else (i, k, j + 1, n + 1)
            if what != 'equal' and i < j <= len(mine):
                out.setdefault((i, j), {})[' '.join(his[k:n])] = None
    return [(words[i][0], words[j - 1][1], tuple(new)) for (i, j), new in sorted(out.items())]


def offers(text, others, short=24):
    """Co nabídnout místo `text`: [(popisek tlačítka, celý nový text)]. U dlouhého popisku jen slova, ve kterých se čtení liší."""
    if len(text) <= short:
        return [(t, t) for t in dict.fromkeys(others) if t != text]
    out = {}
    for a, b, new in spots(text, others):
        for t in new:
            out.setdefault(f'{text[a:b]} → {t}', text[:a] + t + text[b:])
    return list(out.items())
