"""Cizí program se z hotového exe spouští v čistém prostředí: bez proměnných Qt a složky knihoven, které si nastavil PyInstaller."""
import json
import os
import re
import sys

import pytest

from picsviewer.core import outside

SHOW = ('import ctypes, json, os\nb = ctypes.create_unicode_buffer(9999)\n'
        'n = ctypes.windll.kernel32.GetDllDirectoryW(9999, b) if os.name == "nt" else 0\n'
        'print(json.dumps({"env": dict(os.environ), "dll": b.value}))')


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    """Prostředí hotového exe: tak ho nastaví PyInstaller (zavaděč a pyi_rth_pyside6)."""
    inner = tmp_path / 'PicsViewer' / '_internal'
    (inner / 'PySide6' / 'plugins').mkdir(parents=True)
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, '_MEIPASS', str(inner), raising=False)
    monkeypatch.setenv('QT_PLUGIN_PATH', str(inner / 'PySide6' / 'plugins'))
    monkeypatch.setenv('QML2_IMPORT_PATH', str(inner / 'PySide6' / 'qml'))
    monkeypatch.setenv('_PYI_ARCHIVE_FILE', str(tmp_path / 'PicsViewer' / 'PicsViewer.exe'))
    monkeypatch.setenv('PATH', str(inner) + os.pathsep + os.environ['PATH'])
    monkeypatch.setenv('VLASTNI', 'zůstane č. 1')
    return str(inner)


def child(**kw):
    r = outside.run([sys.executable, '-X', 'utf8', '-c', SHOW], timeout=60, **kw)
    assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    return json.loads(r.stdout)


def test_cizi_program_dostane_cista_nastaveni(frozen):
    before = dict(os.environ)
    got = child()['env']
    assert not {'QT_PLUGIN_PATH', 'QML2_IMPORT_PATH', '_PYI_ARCHIVE_FILE'} & set(got)
    assert got['VLASTNI'] == 'zůstane č. 1'
    assert got['PATH'] and frozen.lower() not in got['PATH'].lower() and before['PATH'].endswith(got['PATH'])
    assert dict(os.environ) == before, 'vlastní prostředí se nesmí změnit'


def test_vlastni_nastaveni_qt_uzivatele_zustane(frozen, monkeypatch):
    mine = os.path.join(os.path.dirname(frozen), '_internal-moje')           # stejný začátek jména není naše složka
    monkeypatch.setenv('QT_PLUGIN_PATH', os.environ['QT_PLUGIN_PATH'] + os.pathsep + mine)
    assert outside.environment()['QT_PLUGIN_PATH'] == mine


def test_ze_zdrojaku_se_nic_nemeni(monkeypatch):
    monkeypatch.setenv('QT_PLUGIN_PATH', '/neco')
    assert outside.environment() == dict(os.environ)


def test_vychozi_program_dostane_ciste_prostredi_a_vlastni_se_vrati(frozen, monkeypatch):
    seen, before = [], dict(os.environ)
    monkeypatch.setattr(os, 'startfile', lambda p: seen.append((p, dict(os.environ))), raising=False)
    outside.open_file('C:\\fotky\\jaro.jpg')
    assert seen[0][0] == 'C:\\fotky\\jaro.jpg' and seen[0][1] == outside.environment() and 'QT_PLUGIN_PATH' not in seen[0][1]
    assert dict(os.environ) == before

    def no_program(p):
        raise OSError(1155, 'není přiřazený program')
    monkeypatch.setattr(os, 'startfile', no_program, raising=False)
    with pytest.raises(OSError):
        outside.open_file('x.neznamy')
    assert dict(os.environ) == before, 'prostředí se vrátí i po chybě'


@pytest.mark.skipif(os.name != 'nt', reason='složka knihoven je jen ve Windows')
def test_slozka_knihoven_se_nededi(frozen):
    import ctypes
    import subprocess
    api, own = ctypes.windll.kernel32, ctypes.create_unicode_buffer(9999)
    api.SetDllDirectoryW(frozen)
    try:
        r = subprocess.run([sys.executable, '-X', 'utf8', '-c', SHOW], capture_output=True, timeout=60)
        print('potomek bez čištění:', json.loads(r.stdout)['dll'])
        assert child()['dll'] == ''
        api.GetDllDirectoryW(9999, own)
        assert own.value == frozen, 'vlastní složka knihoven se musí vrátit'
    finally:
        api.SetDllDirectoryW(None)


def test_vypadek_programu_nenecha_nic_bezet():
    import subprocess
    with pytest.raises(subprocess.TimeoutExpired):
        outside.run([sys.executable, '-c', 'import time; time.sleep(30)'], timeout=.5)
    with pytest.raises(OSError):
        outside.run(['tenhle-program-neexistuje'])


def test_cizi_programy_se_spousteji_jen_odsud():
    """Nové přímé volání by obešlo čištění prostředí a projevilo by se až v hotovém exe."""
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src', 'picsviewer')
    bad = []
    for folder, _dirs, names in os.walk(src):
        for n in names:
            if n.endswith('.py') and n != 'outside.py' and not n.startswith('selftest'):
                with open(os.path.join(folder, n), encoding='utf-8') as fh:
                    bad += [f'{n}: {line.strip()}' for line in fh
                            if re.search(r'subprocess\.(Popen|run|call|check_\w+)\(|os\.(startfile|system|popen)\(|startDetached', line)]
    assert not bad, bad
