"""1.3 bezpečí a pořádek: verze bez řetězení, pracovní deník, Mám problém, před/po, pracovní složky."""
import datetime as dt
import json
import os
import shutil
import zipfile

import pytest
from PySide6.QtCore import QPoint

from conftest import pump
from picsviewer.core import activity, versions


# ---------- verze ----------
def test_versions_series_and_iterations(tmp_path):
    p = tmp_path / 'Foto.jpg'
    p.write_bytes(b'x')
    nm = lambda q: os.path.basename(q)                                     # noqa: E731
    assert versions.split(str(p))[1:3] == ('Foto', (1, 0))
    v20 = versions.next_path(str(p))
    assert nm(v20) == 'Foto_v02.0.jpg'
    open(v20, 'wb').write(b'x')
    v21 = versions.next_path(v20)
    assert nm(v21) == 'Foto_v02.1.jpg'                                    # iterace téže řady, ne Foto_v02.0_v02.0
    open(v21, 'wb').write(b'x')
    assert nm(versions.next_path(v20)) == 'Foto_v02.2.jpg'                # z kterékoli iterace další volná
    assert nm(versions.next_path(str(p))) == 'Foto_v03.0.jpg'             # z originálu nová řada
    (tmp_path / 'Foto_v07.png').write_bytes(b'x')                         # stará značka 1.3.0 = v07.0, jiná přípona
    assert nm(versions.next_path(str(p), '.tif')) == 'Foto_v08.0.tif'
    assert nm(versions.next_path(str(tmp_path / 'Foto_v07.png'))) == 'Foto_v07.1.png'
    assert versions.original_of(str(tmp_path / 'Foto_v07.png')) == str(p)
    assert versions.label(v21) == 'verze 2.1' and versions.label(str(p)) == 'originál'
    (tmp_path / 'Foto - kopie.jpg').write_bytes(b'x')                     # cizí jména se nepočítají
    assert [n for n, _ in versions.siblings(str(p))] == [(1, 0), (2, 0), (2, 1), (7, 0)]
    (tmp_path / 'Foto_v99.0.jpg').write_bytes(b'x')
    assert nm(versions.next_path(str(p))) == 'Foto_v100.0.jpg'
    assert versions.split(str(tmp_path / '_v02.jpg'))[2] == (1, 0)          # samotná značka bez jména není verze
    assert not versions.is_version(str(p)) and versions.is_version(v21)


# ---------- pracovní deník ----------
def test_activity_log_read_and_archive(tmp_path):
    a = activity.Activity(tmp_path / 'PracovniDenik', tmp_path / 'Archiv', keep_days=30)
    a.log('ulozeno', 'Text\ts tabulátorem\na řádkem', str(tmp_path / 'a.jpg'), z='b.jpg')
    a.log('chyba', 'Něco se nepovedlo', '')
    evs = a.read(1)
    assert [e['kind'] for e in evs] == ['chyba', 'ulozeno']                  # nejnovější nahoře
    assert evs[1]['data'] == {'z': 'b.jpg'} and '\t' not in evs[1]['text'] and '⏎' in evs[1]['text']
    assert [e['kind'] for e in a.read(1, 'B.JPG')] == ['ulozeno']             # hledá i v podrobnostech
    old = tmp_path / 'PracovniDenik' / '2026-10-01.txt'
    old.write_text('10:00:00\tstart\tstart\t\t\n', encoding='utf-8')
    assert a.housekeeping(today=dt.date(2026, 12, 13)) == 1
    assert not old.exists()
    with zipfile.ZipFile(tmp_path / 'Archiv' / 'PracovniDenik_2026-10.zip') as z:
        assert z.namelist() == ['2026-10-01.txt']
    assert a.housekeeping(today=dt.date(2026, 12, 13)) == 0


def test_journal_writes_to_diary(tmp_path):
    from picsviewer.core import filejournal
    act = activity.install(activity.Activity(tmp_path / 'd', tmp_path / 'a'))
    try:
        j = filejournal.FileJournal(tmp_path / 'BackUp')
        src, dst = tmp_path / 'a.txt', tmp_path / 'b.txt'
        src.write_text('x')
        with j.record('Přejmenovat') as rec:
            os.rename(src, dst)
            rec.moved(str(src), str(dst))
        j.undo()
        kinds = [e['kind'] for e in act.read(1)]
        assert kinds == ['vraceno', 'zmena']
        assert act.read(1)[1]['data']['z'] == str(src)
    finally:
        activity.install(None)


def test_paths_folders_and_undo_migration(tmp_path):
    from picsviewer.paths import Paths
    home = tmp_path / 'home'
    old = home / 'cache' / 'undo'
    (old / 'abc').mkdir(parents=True)
    (old / 'abc' / '0_x.jpg').write_bytes(b'1')
    (old / 'journal.json').write_text(json.dumps([{'id': 'abc', 'label': 'x', 'items': [
        {'op': 'swap', 'path': 'C:/x.jpg', 'backup': str(old / 'abc' / '0_x.jpg')}]}]), encoding='utf-8')
    p = Paths(str(home))
    assert not old.exists() and (p.backup / 'abc' / '0_x.jpg').exists()
    raw = json.loads((p.backup / 'journal.json').read_text(encoding='utf-8'))
    assert raw[0]['items'][0]['backup'] == str(p.backup / 'abc' / '0_x.jpg')
    for d in (p.config, p.cache, p.logs, p.denik):
        assert d.is_dir()
    (p.temp / 'k').mkdir(parents=True)
    (p.temp / 'volny.txt').write_text('x', encoding='ascii')
    p.clean_temp()
    assert p.temp.is_dir() and not os.listdir(p.temp)
    assert p.log.parent == p.logs


def test_druhe_okno_nesmaze_rozdelanou_praci(tmp_path):
    """Čtení textu běží a dvojklik spustí program podruhé: jeho úklid nesmí sáhnout na dočasné soubory prvního."""
    import subprocess
    import sys
    from picsviewer.paths import Paths
    home = str(tmp_path / 'home')
    prvni = Paths(home)
    d = prvni.temp_dir('ocr')
    open(os.path.join(d, 'strana1.png'), 'wb').close()
    druhy = 'import sys; from picsviewer.paths import Paths; p = Paths(sys.argv[1]); p.temp_dir("zbytek"); p.clean_temp()'
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    subprocess.run([sys.executable, '-c', druhy, home], check=True, env=env, timeout=60)
    prvni.clean_temp()       # tlačítko Vyprázdnit Dočasné ve stejném okně
    left = [n for n in os.listdir(prvni.temp) if not n.endswith('.lock')]
    assert os.path.exists(os.path.join(d, 'strana1.png')) and left == [os.path.basename(d)], 'zbytek po skončeném má zmizet'
    prvni.free_temp(d)
    prvni.clean_temp()
    assert not os.listdir(prvni.temp)


# ---------- okno ----------
@pytest.fixture()
def win(qapp, samples_dir, tmp_path):
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.mainwin import MainWindow
    paths = Paths(str(tmp_path / 'home'))
    activity.install(activity.Activity(paths.denik, paths.archive))
    w = MainWindow(paths, Settings(paths.ini), start=samples_dir)
    w.resize(1200, 800)
    w.show()
    pump(qapp, 0.4)
    yield w
    w.viewer.discard_edits()
    w.close()
    pump(qapp, 0.1)
    activity.install(None)


def _photo(samples_dir, tmp_path, name='Foto.png'):
    d = tmp_path / 'fotky'
    d.mkdir(exist_ok=True)
    p = d / name
    shutil.copy(os.path.join(samples_dir, 'alfa.png'), p)
    return str(p)


def test_version_iterations_and_undo(qapp, win, samples_dir, tmp_path):
    p = _photo(samples_dir, tmp_path)
    orig = open(p, 'rb').read()
    win.open_path(p)
    pump(qapp, 0.8)
    win.do('negative')
    win.do('save')
    pump(qapp, 0.6)
    v2 = p.replace('Foto.png', 'Foto_v02.0.png')
    assert os.path.exists(v2) and open(p, 'rb').read() == orig
    assert win.viewer.current_entry().real == v2           # pokračuje se na nové verzi
    win.do('grayscale')
    win.do('save')
    pump(qapp, 0.6)
    v3 = p.replace('Foto.png', 'Foto_v02.1.png')
    assert os.path.exists(v3) and not os.path.exists(p.replace('Foto.png', 'Foto_v02.0_v02.0.png'))
    kinds = [e['kind'] for e in activity.get().read(1)]
    assert kinds.count('verze') == 2 and 'uprava' in kinds
    win.do('undo')                                         # v paměti nic → vrátí vznik v03 (soubor zmizí)
    pump(qapp, 0.6)
    assert not os.path.exists(v3) and os.path.exists(v2)


def test_before_after_split_and_side(qapp, win, samples_dir, tmp_path):
    p = _photo(samples_dir, tmp_path)
    win.open_path(p)
    pump(qapp, 0.8)
    v = win.viewer
    assert v.before_after() is None                        # bez úpravy není s čím porovnat
    win.do('negative')
    assert v.before_after() == 'split'
    iv = v.view
    iv.ba_x = 0.5
    iv.grab()
    y = int(iv.image_rect().center().y())
    assert iv.ba_press(QPoint(int(iv.ba_line_x()), y).toPointF())
    iv.ba_move(QPoint(int(iv.width() * 0.2), y).toPointF())
    assert iv.ba_release() and abs(iv.ba_x - 0.2) < 0.02
    assert v.before_after() == 'side'
    iv.grab()
    assert v.before_after() is None and iv.ba_img is None
    v.view.sel = __import__('PySide6.QtCore', fromlist=['QRect']).QRect(5, 5, 40, 30)
    win.do('crop')
    assert v.before_after() == 'side'                      # jiný rozměr → rovnou vedle sebe
    v.before_after()
    v.before_after()


def test_before_after_on_version_compares_original(qapp, win, samples_dir, tmp_path):
    p = _photo(samples_dir, tmp_path)
    win.open_path(p)
    pump(qapp, 0.8)
    win.do('negative')
    win.do('save')
    pump(qapp, 0.8)
    assert win.viewer.current_entry().name == 'Foto_v02.0.png' and not win.viewer.modified
    assert win.viewer.before_after() == 'split'
    assert win.viewer.view.ba_title.startswith('ORIGINÁL Foto.png')


def test_problem_dialog_trail_and_report(qapp, win, samples_dir, tmp_path):
    from picsviewer.ui import problem
    p = _photo(samples_dir, tmp_path, 'dovolena_015.png')
    q = p.replace('dovolena_015', 'more_015')
    with win.rec('Přejmenovat') as rec:
        os.rename(p, q)
        rec.moved(p, q)
    d = problem.ProblemDialog(win)
    assert d.hist.topLevelItemCount() >= 1
    d.lost_q.setText('dovolena_015')
    d.find_lost()
    assert d.lost.topLevelItemCount() == 1 and d.lost.topLevelItem(0).text(5) == 'ano'
    assert 'more_015' in d.lost_info.text()
    assert d.undo_list.topLevelItemCount() >= 1
    d.undo_list.setCurrentItem(d.undo_list.topLevelItem(0))
    d._undo_until()
    assert os.path.exists(p) and not os.path.exists(q)
    d.report.setPlainText('Nemůžu najít fotku z dovolené.')
    out = problem.make_report(win.paths, d.report.toPlainText(), win.journal)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        assert 'popis.txt' in names and any(n.startswith('PracovniDenik/') for n in names)
        assert 'Nemůžu najít' in z.read('popis.txt').decode('utf-8')
    d.refresh_state()
    assert 'BackUp' in d.state.text()
    d.close()
