"""Zaznamená skutečné čtení cvičné faktury OCR-boyem pro tutoriál „Přečíst text z fotky“ (jen vývoj).

    python tools/record_reading.py /cesta/k/repu/OCR [python, který umí OCR-boye spustit]

Tutoriál pak čte ze záznamu: běží stejně i tam, kde OCR-boy není, a na každém počítači stejně dlouho. Do
`src/picsviewer/resources/cvicne/` zapíše `cteni.json` (události s časem a výsledný model) a dva obrázky, které OCR-boy při
čtení vyrobil: narovnaný list a mapu míst s textem. Přehrává to `ui/lessons/reading.py`.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'src', 'picsviewer', 'resources', 'cvicne')
USED = ('motory', 'nacteno', 'strana', 'puvodni', 'upraveno', 'znacky', 'mapa', 'radky', 'cte_a', 'cte_b', 'hlas', 'kontroly',
        'rozvrzeni', 'strana_hotova', 'hotovo')         # co z průběhu ukazuje okno Přečíst text
PICTURES = {'puvodni': 'foto', 'upraveno': 'list', 'mapa': 'mapa'}


def record(repo, python, folder):
    """[[čas, událost], …] a složka s obrázky a modelem."""
    src = os.path.join(folder, 'Faktura.jpg')
    with Image.open(os.path.join(OUT, 'faktura.webp')) as im:
        im.convert('RGB').save(src, quality=90)
    env = dict(os.environ, PYTHONPATH=os.path.join(repo, 'src'), PYTHONIOENCODING='utf-8')
    model, start, rows = os.path.join(folder, 'model.json'), time.monotonic(), []
    with subprocess.Popen([python, '-m', 'ocrboy.cli', 'prevod', src, '--proces', model, '--profil', 'plny'], env=env,
                          stdout=subprocess.PIPE, text=True, encoding='utf-8') as p:
        for line in p.stdout:
            if line.startswith('{'):
                rows.append([round(time.monotonic() - start, 2), json.loads(line)])
    if p.returncode or not os.path.isfile(model):
        sys.exit(f'OCR-boy skončil s kódem {p.returncode}')
    return rows


def main():
    repo = sys.argv[1]
    python = sys.argv[2] if len(sys.argv) > 2 else sys.executable
    version = subprocess.run([python, '-c', 'import ocrboy; print(ocrboy.__version__)'], check=True, text=True, capture_output=True,
                             env=dict(os.environ, PYTHONPATH=os.path.join(repo, 'src'))).stdout.strip()
    with tempfile.TemporaryDirectory() as folder:
        rows, events = record(repo, python, folder), []
        for when, ev in rows:
            if ev['krok'] not in USED:
                continue
            picture = ev.pop('obraz', None)
            ev.pop('model', None)
            if ev['krok'] in PICTURES:
                name = ev['obraz'] = PICTURES[ev['krok']]
                if name != 'foto':
                    with Image.open(picture) as im:
                        im.convert('L' if name == 'list' else im.mode).save(
                            os.path.join(OUT, f'cteni_{name}.webp'), quality=50 if name == 'list' else 70, method=6)
            events.append([when, ev])
        with open(os.path.join(folder, 'model.json'), encoding='utf-8') as fh:
            model = json.load(fh)
        model['source'] = 'Faktura.jpg'
    with open(os.path.join(OUT, 'cteni.json'), 'w', encoding='utf-8') as fh:
        json.dump({'ocrboy': version, 'udalosti': events, 'model': model}, fh, ensure_ascii=False, separators=(',', ':'))
    done = events[-2][1]
    print(f'OCR-boy {version}: {len(events)} událostí, {events[-1][0]} s, ke kontrole {done.get("ke_kontrole")}')
    for name in ('cteni.json', 'cteni_list.webp', 'cteni_mapa.webp'):
        print(f'{name}: {os.path.getsize(os.path.join(OUT, name)) / 1024:.0f} kB')


if __name__ == '__main__':
    main()
