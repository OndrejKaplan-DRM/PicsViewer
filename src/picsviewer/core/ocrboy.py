"""Spolupráce s OCR-boy (smlouva 1): najít program, sestavit příkaz, číst průběh. Model čte `core/ocrmodel.py`.

PicsViewer sám nečte: text rozpozná sourozenec OCR-boy (`OCRboy-cli prevod SOUBOR --proces MODEL.json --profil …`).
Průběh chodí jako řádky JSON na stdout, výsledek je model s rámečky slov v bodech stránky (1/72 palce, vlevo nahoře).
Hledá se: cesta z Nastavení → proměnná PICSVIEWER_OCRBOY → `nastroj.json` (id „ocr-boy“) vedle programu a ve společné
složce Boy\\ → OCRboy-cli na PATH → ve vývoji `python -m ocrboy.cli`. Nic se nehledá při startu, až při prvním OCR.
"""
import json
import os
import shutil
import sys
import time

SMLOUVA = 1
PROFILY = [('plny', 'Pečlivé čtení (oba motory na každém řádku)'), ('rychly', 'Rychlé čtení (asi 2× rychlejší)')]
_cache = {}


class OcrError(OSError):
    pass


def _program_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def _from_manifest(path):
    """nastroj.json → příkaz CLI (seznam), nebo None, když to není OCR-boy se smlouvou, kterou známe."""
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    if d.get('id') != 'ocr-boy' or int(d.get('smlouva', 0) or 0) != SMLOUVA or not d.get('cli'):
        return None
    cli = os.path.join(os.path.dirname(path), d['cli'])
    if not os.path.isfile(cli):
        return None
    return _wrap(cli) + ['__verze__=' + str(d.get('verze', ''))]


def _wrap(cli):
    """Spustitelný soubor, nebo skript (.py ve vývoji, .cmd napodobenina v testech ve Windows)."""
    low = cli.lower()
    if low.endswith('.py'):
        return [sys.executable, cli]
    if low.endswith(('.cmd', '.bat')):
        return [os.environ.get('COMSPEC', 'cmd.exe'), '/c', cli]
    return [cli]


def _from_path(p):
    if not p:
        return None
    if os.path.isdir(p):
        m = os.path.join(p, 'nastroj.json')
        return _from_manifest(m) if os.path.isfile(m) else None
    if p.lower().endswith('nastroj.json'):
        return _from_manifest(p)
    return _wrap(p) if os.path.isfile(p) else None


def _sibling_manifests():
    pd = _program_dir()
    out = []
    for base in (pd, os.path.dirname(pd)):
        try:
            names = sorted(os.listdir(base))[:60]          # společná složka Boy\: jen pár podsložek, bez hloubky
        except OSError:
            continue
        for n in names:
            m = os.path.join(base, n, 'nastroj.json')
            if os.path.isfile(m):
                out.append(m)
    return out


def find(configured=''):
    """(příkaz jako seznam, odkud) nebo (None, důvod). Výsledek se pamatuje na 60 s."""
    key = configured or ''
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < 60:
        return hit[1]
    res = _find(configured)
    _cache[key] = (time.monotonic(), res)
    return res


def _find(configured):
    for src, p in (('Nastavení', configured), ('proměnná PICSVIEWER_OCRBOY', os.environ.get('PICSVIEWER_OCRBOY', ''))):
        cmd = _from_path(p)
        if cmd:
            return cmd, src
    for m in _sibling_manifests():
        cmd = _from_manifest(m)
        if cmd:
            return cmd, m
    for n in ('OCRboy-cli', 'OCRboy-cli.exe'):
        w = shutil.which(n)
        if w:
            return [w], 'PATH'
    if not getattr(sys, 'frozen', False):
        import importlib.util
        if importlib.util.find_spec('ocrboy') is not None:
            return [sys.executable, '-m', 'ocrboy.cli'], 'vývojová instalace (python -m ocrboy.cli)'
    return None, ('OCR-boy nebyl nalezen. Dejte složku OCRboy vedle složky PicsViewer (společná složka Boy\\), '
                  'nebo cestu k OCRboy-cli.exe zadejte v Nastavení → Soubory.')


def reset():
    _cache.clear()


def command(cmd, src, model_json, profile='rychly', pages=''):
    """Příkaz pro QProcess: (program, argumenty)."""
    cmd = [c for c in cmd if not c.startswith('__verze__=')]
    args = cmd[1:] + ['prevod', src, '--proces', model_json, '--profil', profile]
    if pages:
        args += ['--strany', pages]
    return cmd[0], args


def parse_line(line):
    """Řádek stdout → událost (dict s klíčem „krok“), nebo None pro cokoli jiného (ladicí výpis, prázdný řádek)."""
    line = (line or '').strip()
    if not line.startswith('{'):
        return None
    try:
        ev = json.loads(line)
    except ValueError:
        return None
    return ev if isinstance(ev, dict) and 'krok' in ev else None
