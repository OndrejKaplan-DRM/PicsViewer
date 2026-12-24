"""Napodobenina OCRboy-cli pro testy (smlouva 1): průběh na stdout a model s nadpisem, tabulkou a třemi spornými slovy.

Prostředí FAKE_OCR: „chyba“ = skončí chybou, „pomalu“ = zůstane viset po prvním řádku, „znovu“ = stranu čte dvakrát.
Vícestránkový TIFF dá víc stran. `rozmer` je schválně o 4 % vedle (jako u skutečného OCR-boy), správné měřítko je v `prep.body.dpi`.
"""
import json
import os
import sys
import time

from PIL import Image

DPI = 96
RADKY = [[('Faktura', 10, 'ok'), ('číslo', 90, 'ok'), ('l2', 150, 'nejiste')],
         [('Položka', 10, 'ok'), ('Cena', 150, 'ok')],
         [('Papír', 10, 'ok'), ('1250,00', 150, 'ok')],
         [('|', 10, 'nejiste'), ('Kč', 150, 'rukou')]]


def say(k, page=1, **kw):
    print(json.dumps({'krok': k, 't': 0.1, 'strana': page, **kw}, ensure_ascii=False), flush=True)


def page_model(im, no):
    w, h = im.size
    k = 72 / DPI
    lines, full = [], []
    for i, words in enumerate(RADKY):
        y = 10 + 28 * i
        ws, fs = [], []
        for t, x, st in words:
            box = [x * k, y * k, (x + 10 * len(t)) * k, (y + 20) * k]
            ws.append({'text': t, 'box': box, 'stav': st, 'jistota': 1.0 if st == 'ok' else 0.4,
                       **({'proc': ['„1“: motory 1 / l']} if st == 'nejiste' else {})})
            chars = [{'c': c, **({'ab': 'l|1'} if t == 'l2' and c == 'l' else {})} for c in t]
            fs.append({'text': t, 'box': box, 'chars': chars})
        lines.append({'box': [5 * k, y * k, (w - 5) * k, (y + 25) * k], 'velikost': 10, 'slova': ws})
        full.append({'words': fs})
    cells = [{'r': r, 'c': c, 'lines': [{'words': [full[r + 1]['words'][c]]}]} for r in range(3) for c in range(2)]
    blocks = [{'kind': 'heading', 'lines': [full[0]], 'align': 'center'},
              {'kind': 'table', 'rows': 3, 'cols': 2, 'ruled': True, 'cells': cells}]
    page = {'strana': no, 'rozmer': [w * k * 1.04, h * k * 1.04], 'semafor': 'zluta', 'kroky': ['narovnáno'],
            'kontroly': [{'druh': 'součet', 'text': 'řádky dávají celkem', 'ok': True}], 'radky': lines}
    return page, {'index': no - 1, 'lines': full, 'blocks': blocks, 'prep': {'body': {'dpi': DPI}}}


def main(argv):
    mode = os.environ.get('FAKE_OCR', '')
    if mode == 'chyba':
        say('chyba', zprava='Soubor je poškozený')
        return 1
    src = argv[argv.index('prevod') + 1]
    out = argv[argv.index('--proces') + 1]
    folder = os.path.dirname(os.path.abspath(out))
    im = Image.open(src)
    n = getattr(im, 'n_frames', 1)
    say('motory')
    say('nacteno', stran=n, soubor=os.path.basename(src))
    pages, full = [], []
    for no in range(1, n + 1):
        im.seek(no - 1)
        w, h = im.size
        say('strana', no, stran=n)
        for _turn in range(2 if mode == 'znovu' else 1):
            nah = os.path.join(folder, f'nahled_{no}.jpg')
            im.convert('RGB').save(nah)
            say('puvodni', no, obraz=nah, w=w, h=h, meritko=1.0, rohy=[[2, 2], [w - 2, 2], [w - 2, h - 2], [2, h - 2]])
            say('upraveno', no, obraz=nah, w=w, h=h, kroky=['narovnáno'], sklon=0.3)
            say('znacky', no, znacky=[], linky=[[5, 34, w - 5, 36]], policka=[])
            say('radky', no, boxy=[[5, 10 + 28 * i, w - 5, 35 + 28 * i] for i in range(len(RADKY))])
        if mode == 'pomalu':
            say('cte_a', no, i=0, text='Faktura číslo l2')
            time.sleep(30)
        for i, words in enumerate(RADKY):
            say('cte_a', no, i=i, text=' '.join(t for t, _x, _s in words), ms=5)
        say('cte_b', no, radky=[0, 3], texty=['Faktura číslo 12', 'Kč'])
        for i, words in enumerate(RADKY):
            say('hlas', no, i=i, n=len(words), flag=any(s != 'ok' for _t, _x, s in words),
                slova=[[t, [x, 10 + 28 * i, x + 10 * len(t), 30 + 28 * i], s != 'ok'] for t, x, s in words])
        say('kontroly', no, kontroly=[{'druh': 'součet', 'text': 'řádky dávají celkem', 'ok': True}])
        say('rozvrzeni', no, bloky=[['heading', 0, 0, w, 30], ['table', 0, 30, w, h]], bunky=[[5, 36, 140, 64]])
        say('strana_hotova', no, ke_kontrole=3)
        p, f = page_model(im, no)
        pages.append(p)
        full.append(f)
    with open(out + '.part', 'w', encoding='utf-8') as fh:
        json.dump({'smlouva': 1, 'pdf': {'smlouva': 1, 'strany': pages}, 'pages': full}, fh, ensure_ascii=False)
    os.replace(out + '.part', out)
    say('hotovo', stran=n)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
