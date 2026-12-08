"""Vyrobí podmnožinu písma Material Design Icons 6 jen s ikonami z ui/icons.py (MDI) a tabulku kódů.

Výstup: src/picsviewer/resources/mdi6-subset.ttf a src/picsviewer/ui/mdi_codes.py.
Potřebuje jen pro vývoj: pip install fonttools qtawesome (z balíku qtawesome se bere písmo a charmap).
Spustit po přidání ikony do MDI v ui/icons.py.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))


def main():
    import qtawesome
    from fontTools import subset
    from picsviewer.ui.icons import MDI
    fonts = os.path.join(os.path.dirname(qtawesome.__file__), 'fonts')
    ttf = os.path.join(fonts, 'materialdesignicons6-webfont-6.9.96.ttf')
    with open(os.path.join(fonts, 'materialdesignicons6-webfont-charmap-6.9.96.json'), encoding='utf-8') as fh:
        charmap = json.load(fh)
    codes = {}
    for _name, (glyph, _color) in MDI.items():
        codes[glyph] = int(charmap[glyph], 16)
    out = os.path.join(ROOT, 'src', 'picsviewer', 'resources', 'mdi6-subset.ttf')
    opts = subset.Options()
    opts.layout_features = []
    opts.name_IDs = ['*']
    opts.notdef_outline = True
    font = subset.load_font(ttf, opts)
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=sorted(codes.values()))
    sub.subset(font)
    subset.save_font(font, out, opts)
    lines = ['"""Kódy znaků Material Design Icons 6 pro ui/icons.py (vygenerováno tools/make_icon_font.py)."""',
             'CODES = {']
    lines += [f'    {k!r}: 0x{v:X},' for k, v in sorted(codes.items())]
    lines.append('}')
    with open(os.path.join(ROOT, 'src', 'picsviewer', 'ui', 'mdi_codes.py'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    print(out, os.path.getsize(out), 'B,', len(codes), 'ikon')


if __name__ == '__main__':
    main()
