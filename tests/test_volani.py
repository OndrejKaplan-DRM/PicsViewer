"""Žádná část programu nevolá metodu nebo údaj, které neexistují.

Zkoušky poznají smazanou nebo přejmenovanou metodu, jen když tím místem opravdu projdou. Tady ji hledá mypy v celém programu
naráz. Hlášky u přimíchaných tříd (jejich metody dodá až hotové okno) se ověří proti všem třídám, které z nich vznikají.
"""
import ast
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

ROOT = Path(__file__).resolve().parents[1] / 'src'
MISSING = re.compile(r'^(\S+?:\d+): error: "(?:type\[)?(\w+)\]?" has no attribute "(\w+)"')


def classes():
    """{třída: (předci, jména, která sama zavádí)} ze všech modulů programu."""
    out = {}
    for p in sorted(ROOT.rglob('*.py')):
        for c in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
            if isinstance(c, ast.ClassDef):
                names = {n.name for n in ast.walk(c) if isinstance(n, ast.FunctionDef)}
                names |= {n.id for n in ast.walk(c) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
                names |= {n.attr for n in ast.walk(c) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)
                          and isinstance(n.value, ast.Name) and n.value.id == 'self'}
                bases, known = out.get(c.name, ([], set()))              # dvě třídy téhož jména (Stage): hláška mypy je nerozliší
                out[c.name] = (bases + [ast.unparse(b).split('.')[-1] for b in c.bases], known | names)
    return out


def names_of(cls, table):
    """Jména třídy i všech jejích předků, u tříd Qt podle skutečné knihovny."""
    if cls not in table:
        return next((set(dir(getattr(m, cls))) for m in (QtWidgets, QtGui, QtCore) if hasattr(m, cls)), set())
    bases, own = table[cls]
    return own.union(*(names_of(b, table) for b in bases if b != cls))


def missing(report, table):
    """Hlášky mypy, na které nemá odpověď třída sama ani žádná, která z ní vychází."""
    heirs = defaultdict(set)
    for cls in table:
        todo = list(table[cls][0])
        while todo:
            b = todo.pop()
            if b in table and cls not in heirs[b]:
                heirs[b].add(cls)
                todo += table[b][0]
    found = [m.groups() for m in map(MISSING.match, report.splitlines()) if m and m[2] in table]
    return len(found), [f'{where} {cls}.{name}' for where, cls, name in found
                        if not any(name in names_of(c, table) for c in (cls, *heirs[cls]))]


def test_nic_nevola_co_neexistuje(tmp_path):
    cmd = [sys.executable, '-m', 'mypy', '--platform', 'win32', '--python-version', '3.12', '--check-untyped-defs', '--ignore-missing-imports',
           '--no-error-summary', '--cache-dir', str(tmp_path), '-p', 'picsviewer']
    out = subprocess.run(cmd, cwd=ROOT.parent, env={**os.environ, 'MYPYPATH': str(ROOT)}, capture_output=True, text=True, encoding='utf-8')
    seen, bad = missing(out.stdout, classes())
    assert seen > 300, (out.stdout + out.stderr)[-1500:]             # bez hlášek u přimíchaných tříd mypy program neprošel
    assert bad == []


def test_smazana_metoda_se_pozna():
    table = {'Okno': (['Ukladani', 'QDialog'], {'view'}), 'Ukladani': ([], {'save'}), 'Pamet': ([], {'read'})}
    lines = ['a.py:1: error: "Ukladani" has no attribute "view"  [attr-defined]', 'a.py:2: error: "Ukladani" has no attribute "accept"  [attr-defined]',
             'a.py:3: error: "Pamet" has no attribute "forget"  [attr-defined]', 'a.py:4: error: "Ukladani" has no attribute "smazano"  [attr-defined]']
    assert missing('\n'.join(lines), table) == (4, ['a.py:3 Pamet.forget', 'a.py:4 Ukladani.smazano'])
