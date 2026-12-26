"""Klávesy samostatných oken (Výkres, Staré fotky, Popis a datum, Čtení textu, Porovnání). Hlavní okno má svoje v `actions.py`.

Jediný zdroj pravdy: okno si klávesy připojí přes `ui.keys` a ze stejné tabulky je přehled kláves (F1), hledání funkcí
i docs/OPERACE.md. Klíč okna je id akce, která okno otevírá.

Zápis kláves je jako v registru akcí: víc možností odděluje středník, bez předpony platí v celém okně, `p:` jen když má
zaměření plátno (jinde se písmena píšou do políček a Ctrl+Z vrací psaní).
"""
from collections import namedtuple

from .actions import norm

Window = namedtuple('Window', 'title keys own')     # keys: id → (co udělá, klávesy); own: co obsluhuje samo plátno nebo políčko
HELP = 'help'

WINDOWS = {
    'vector': Window('Výkres', {
        'save': ('Uložit výkres vedle originálu', 'Ctrl+S'),
        'undo': ('Zpět', 'p:Ctrl+Z'),
        'redo': ('Znovu', 'p:Ctrl+Y; p:Ctrl+Shift+Z'),
        'fit': ('Celý výkres do okna', 'Ctrl+0'),
        'look': ('Najít podobné tvary podle vzoru', 'Ctrl+F; p:F'),
        'text_next': ('Další popisek ke kontrole', 'F3'),
        'text_prev': ('Předchozí popisek ke kontrole', 'Shift+F3'),
        'edit': ('Upravit vybraný text, kótu nebo komentář', 'p:F2'),
        'all': ('Vybrat všechno', 'p:Ctrl+A'),
        'copy': ('Kopírovat tvary', 'p:Ctrl+C'),
        'cut': ('Vyjmout tvary', 'p:Ctrl+X'),
        'paste': ('Vložit tvary', 'p:Ctrl+V'),
        'duplicate': ('Zdvojit tvary', 'p:Ctrl+D'),
        'group': ('Seskupit tvary', 'p:Ctrl+G'),
        'ungroup': ('Zrušit skupinu', 'p:Ctrl+Shift+G'),
        'delete': ('Smazat tvary', 'p:Del; p:Backspace'),
        'vyber': ('Výběr', 'p:V'),
        'cara': ('Čára', 'p:L'),
        'lomena': ('Lomená čára', 'p:P'),
        'obdelnik': ('Obdélník', 'p:R'),
        'kruznice': ('Kružnice', 'p:C'),
        'oblouk': ('Oblouk', 'p:A'),
        'text': ('Text', 'p:T'),
        'kota': ('Kóta', 'p:K'),
        'poznamka': ('Komentář', 'p:N'),
        'mereni': ('Měření', 'p:M'),
        'orez': ('Oříznout', 'p:X'),
        'protahnout': ('Protáhnout', 'p:E'),
        'rozdelit': ('Rozdělit', 'p:B'),
    }, (('Šipky', 'Posunout vybrané tvary; se Shiftem desetkrát dál, s Altem bez připojených čar'),
        ('Číslice', 'Přesná délka právě kreslené čáry'),
        ('Enter', 'Dokončit kreslený tvar, nebo upravit vybraný'),
        ('Esc', 'Zrušit kreslený tvar, potom nástroj, potom výběr'),
        ('Mezerník + tažení', 'Posunout pohled'))),
    'old_photos': Window('Staré fotky', {
        'undo': ('Vrátit poslední úpravu rámečků', 'Ctrl+Z'),
        'redo': ('Zopakovat vrácenou úpravu', 'Ctrl+Y'),
        'new': ('Nakreslit nový rámeček', 'N'),
        'snap': ('Přitáhnout rámeček k hranám fotky', 'H'),
        'out': ('Rámeček o hranu dál ven', 'V'),
        'in': ('Rámeček o hranu dál dovnitř', 'D'),
        'delete': ('Smazat vybraný rámeček', 'Del'),
        'left': ('Výsledek otočit doleva', 'L'),
        'right': ('Výsledek otočit doprava', 'R'),
        'fit': ('Celý sken do okna', 'Ctrl+0'),
        'doubt': ('Další rámeček ke kontrole', 'F3'),
        'describe': ('Napsat popis a datum vybrané fotky', 'F2'),
        'prev': ('Předchozí sken', 'PgUp'),
        'next': ('Další sken', 'PgDown'),
        'save': ('Uložit zaškrtnuté fotky', 'Ctrl+S'),
    }, (('Šipky', 'Posunout rámeček o bod, se Shiftem o deset'),
        ('Ctrl+šipky do stran', 'Natočit rámeček o desetinu stupně, se Shiftem o stupeň'),
        ('Esc', 'Zrušit rozdělané tažení nebo kreslení rámečku'),
        ('Enter v popisu a datu', 'Další políčko, za datem další fotka; Esc zpátky k rámečkům'),
        ('Mezerník + tažení', 'Posunout pohled'))),
    'describe': Window('Popis a datum', {
        'prev': ('Předchozí fotka', 'PgUp'),
        'next': ('Další fotka', 'PgDown'),
        'again': ('Do prázdných políček totéž co u minulé popsané fotky', 'F4'),
        'undo': ('Vrátit poslední zápis', 'Ctrl+Z'),
        'redo': ('Zopakovat vrácený zápis', 'Ctrl+Y'),
    }, (('Enter', 'Z popisu do data, z data zapsat a další fotka'),
        ('Šipka dolů', 'Co už se do políčka psalo dřív'),
        ('Esc', 'Vrátit napsané na to, co má fotka; podruhé zavřít okno'),
        ('Kolečko a tažení', 'Zvětšit fotku a posunout ji, dvojklik ji ukáže zase celou'))),
    'ocr': Window('Čtení textu', {
        'save': ('Uložit do Wordu, Excelu a TXT', 'Ctrl+S'),
        'same': ('Schválit všechna stejně sporná slova', 'Ctrl+Return'),
        'next': ('Další sporné slovo', 'F3'),
        'prev': ('Předchozí sporné slovo', 'Shift+F3'),
    }, (('Enter', 'Schválit slovo a jít na další'),
        ('Šipky nahoru a dolů', 'Předchozí a další slovo, i jisté'),
        ('Ctrl + kolečko', 'Zvětšit nebo zmenšit stranu'),
        ('Esc', 'Zavřít okno; na neuloženou kontrolu se zeptá'))),
    'compare': Window('Porovnání', {
        'fit': ('Celé obrázky do okna', '0'),
        'full': ('Skutečná velikost (100 %)', '1'),
        'diff': ('Zvýraznit rozdíly', 'D'),
        'in': ('Zvětšit', '+'),
        'out': ('Zmenšit', '-'),
    }, (('Kolečko', 'Zvětšit nebo zmenšit'),
        ('Tažení', 'Posunout pohled'),
        ('Esc', 'Zavřít okno'))),
}
for _w in WINDOWS.values():
    _w.keys[HELP] = ('Klávesy tohoto okna', 'F1')


def sequences(window, key):
    """[(jen na plátně?, klávesa)] pro položku okna."""
    out = [k.strip() for k in WINDOWS[window].keys[key][1].split(';')]
    return [(k.startswith('p:'), k[2:] if k.startswith('p:') else k) for k in out]


def shown(window, key):
    """Klávesy položky tak, jak je člověk čte na klávesnici."""
    return ', '.join(s.replace('Return', 'Enter') for _p, s in sequences(window, key))


def rows(every=True):
    """Přehled pro lidi: [(id okna, název okna, funkce, klávesy)]; nejdřív klávesy z tabulky, potom ovládání plátna.
    S `every=False` jen funkce okna (pro hledání): bez ovládání plátna a bez nápovědy."""
    return [(wid, w.title, text, keys) for wid, w in WINDOWS.items()
            for text, keys in [(t, shown(wid, k)) for k, (t, _s) in w.keys.items() if every or k != HELP] + [(t, s) for s, t in w.own if every]]


def collisions():
    """Stejná klávesa dvakrát v jednom okně (klávesa celého okna by tu na plátně sebrala), a klávesy, které píšou znak (AltGr)."""
    out = []
    for wid, w in WINDOWS.items():
        seen = {}
        for key in w.keys:
            for _only, seq in sequences(wid, key):
                seen.setdefault(norm(seq), set()).add(key)
        out += [f'{w.title}: {seq} je {" i ".join(sorted(ids))}' for seq, ids in seen.items() if len(ids) > 1 or 'Ctrl+Alt' in seq]
    return out
