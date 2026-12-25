"""Spolupráce s OCR-boy (smlouva 1): najít program, sestavit příkaz, číst průběh. Model čte `core/ocrmodel.py`.

PicsViewer sám nečte: text rozpozná sourozenec OCR-boy (`OCRboy-cli prevod SOUBOR --proces MODEL.json --profil …`).
Průběh chodí jako řádky JSON na stdout, výsledek je model s rámečky slov v bodech stránky (1/72 palce, vlevo nahoře).
Hledá se: cesta z Nastavení → proměnná PICSVIEWER_OCRBOY → sourozenec ve společné složce Boy\\ (`core/suite.py`)
→ OCRboy-cli na PATH → ve vývoji `python -m ocrboy.cli`. Nic se nehledá při startu, až při prvním OCR.
"""
import json
import os
import shutil
import sys
import time

from . import suite

SMLOUVA = 1
PROFILY = [('plny', 'Pečlivé čtení (oba motory na každém řádku)'), ('rychly', 'Rychlé čtení (asi 2× rychlejší)')]
_cache = {}


class OcrError(OSError):
    pass


def _from_tool(t):
    """Program řady → příkaz (seznam), nebo None, když to není OCR-boy se smlouvou, kterou známe."""
    if t is None or t.id != 'ocr-boy' or t.contract != SMLOUVA or not t.cli:
        return None
    return _wrap(t.cli) + ['__verze__=' + t.version]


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
    if os.path.isdir(p) or p.lower().endswith('nastroj.json'):
        return _from_tool(suite.read_manifest(p if os.path.isdir(p) else os.path.dirname(p)))
    return _wrap(p) if os.path.isfile(p) else None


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
    t = suite.find('ocr-boy')
    cmd = _from_tool(t)
    if cmd:
        return cmd, t.folder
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
