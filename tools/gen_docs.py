"""Vygeneruje docs/OPERACE.md (akce a klávesy) a docs/FORMATY.md z registrů v kódu.

python tools/gen_docs.py   – spouštět po změně actions.py, shortcuts.py nebo formatdb.py (test hlídá, že je to aktuální).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))

from picsviewer import shortcuts  # noqa: E402
from picsviewer.actions import ACTIONS, FKEYS, MENU_ORDER, TOOLBAR, Keymap  # noqa: E402
from picsviewer.core import formatdb  # noqa: E402

LEVEL = {1: 'Ú1 na očích', 2: 'Ú2 menu', 3: 'Ú3 zanořené'}


def operations_md():
    km = Keymap()
    out = ['# Operace a klávesy', '',
           '> Vygenerováno z `src/picsviewer/actions.py` a `shortcuts.py` (`python tools/gen_docs.py`). Neupravovat ručně.', '',
           'Úroveň zanoření: **Ú1** = panel nástrojů / F-klávesy / běžná klávesa, **Ú2** = hlavní menu, '
           '**Ú3** = podmenu Pokročilé nebo jen klávesa.',
           'Klávesa s předponou `v:` platí jen v prohlížeči obrázku, `b:` jen v seznamu souborů.', '']
    acts = [a for a in ACTIONS if a.id != '-']
    for top in MENU_ORDER:
        out += [f'## {top}', '', '| Operace | Klávesy | Úroveň | Id |', '|---|---|---|---|']
        for a in acts:
            if a.menu.split('/')[0] == top:
                sub = a.menu.partition('/')[2]
                label = f'{sub} › {a.label}' if sub else a.label
                keys = '; '.join(f'`{k}`' for k in km.keys[a.id]) or '–'
                out.append(f'| {label} | {keys} | {LEVEL[a.level]} | `{a.id}` |')
        out.append('')
    out += ['## Klávesy samostatných oken', '', 'Tabulka je v `src/picsviewer/shortcuts.py`; F1 v okně ukáže jen jeho klávesy.']
    title = ''
    for _wid, name, text, keys in shortcuts.rows():
        if name != title:
            title = name
            out += ['', f'### {name}', '', '| Co udělá | Klávesy |', '|---|---|']
        out.append(f'| {text} | {keys} |')
    out += ['', '## Panel nástrojů', '', ' · '.join(a for a in TOOLBAR if a != '|'), '',
            '## Lišta funkčních kláves', '', ' · '.join(f'{k} {lab}' for k, _, lab in FKEYS), '',
            f'Celkem {len(acts)} operací.', '']
    return '\n'.join(out)


def formats_md():
    out = ['# Podporované formáty', '', '> Vygenerováno z `src/picsviewer/core/formatdb.py`. Neupravovat ručně.', '',
           '| Formát | Přípony | Kategorie | Čtení | Zápis | Komprese | Alfa | Anim./strany |',
           '|---|---|---|---|---|---|---|---|']
    for f in formatdb.FORMATS:
        out.append(f'| {f.name} | {" ".join(f.exts)} | {formatdb.CATEGORY_NAMES[f.cat]} | {f.read} | '
                   f'{f.write or "–"} | {f.lossy or "–"} | {"ano" if f.alpha else "–"} | '
                   f'{"/".join(x for x, on in (("anim", f.anim), ("strany", f.multi)) if on) or "–"} |')
    n_ext = sum(len(f.exts) for f in formatdb.FORMATS)
    out += ['', f'{len(formatdb.FORMATS)} formátů, {n_ext} přípon, zápis do {len(formatdb.writable_formats())} formátů.',
            '', 'Čtečky: `pil` Pillow (+ pillow-heif, pillow-jxl), `pilwin` Pillow jen ve Windows, `pilgs` Pillow + '
            'Ghostscript, `svg` QtSvg, `pdf` PDFium, `raw` LibRaw, `dicom` pydicom, `office`/`epub`/`text` vlastní sazba '
            '(docrender), `archive` vfs, `shell` miniatura Windows.', '']
    return '\n'.join(out)


def write_all():
    paths = {'docs/OPERACE.md': operations_md(), 'docs/FORMATY.md': formats_md()}
    for rel, text in paths.items():
        with open(os.path.join(ROOT, rel), 'w', encoding='utf-8') as fh:
            fh.write(text)
    return paths


if __name__ == '__main__':
    for p in write_all():
        print(p)
