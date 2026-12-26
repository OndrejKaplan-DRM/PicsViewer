"""Přepínač --tutorial: vlastní proces nad cvičnou složkou, po zavření nic nezbude a skutečné nastavení se nezmění."""
import os
import subprocess
import sys

import pytest

from picsviewer.core import outside

SRC = os.path.join(os.path.dirname(__file__), '..', 'src')
CODE = """
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from picsviewer import app

def look():
    w = next(w for w in QApplication.topLevelWidgets() if w.isVisible() and hasattr(w, 'practice'))
    print('SLOŽKA', w.practice.root)
    w.close()

real = QApplication.exec
QApplication.exec = lambda *a: (QTimer.singleShot(1500, look), real())[1]
sys.exit(app.main(sys.argv[1:]))
"""


@pytest.mark.parametrize('number', [[], ['1']])
def test_tutorial_runs_in_its_own_folder(tmp_path, number):
    env = dict(os.environ, PYTHONPATH=SRC, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    ini = tmp_path / 'config' / 'PicsViewer.ini'
    ini.parent.mkdir()
    ini.write_text('[View]\nslideshow_s = 7\n', encoding='utf-8')
    p = subprocess.run([sys.executable, '-c', CODE, '--home', str(tmp_path), '--tutorial', *number],
                       env=env, capture_output=True, encoding='utf-8', timeout=90)
    assert p.returncode == 0, p.stderr
    folder = next(line for line in p.stdout.splitlines() if line.startswith('SLOŽKA')).split(' ', 1)[1]
    assert folder.startswith(str(tmp_path)) and not os.path.exists(folder)
    assert ini.read_text(encoding='utf-8') == '[View]\nslideshow_s = 7\n'


def test_help_menu_starts_one_tutorial_window(win, monkeypatch):
    started = []

    class Running:
        over = None

        def poll(self):
            return self.over

    def start(argv, **kw):
        started.append((argv, kw))
        return Running()

    monkeypatch.setattr(outside, 'start', start)
    win.do('tutorials')
    win.do('tutorials')                                  # druhé kliknutí jen řekne, že už běží
    assert len(started) == 1 and 'už běží' in win.statusBar().currentMessage()
    argv, kw = started[0]
    assert argv[-4:] == ['--tutorial', '0', '--home', str(win.paths.home)]
    assert os.path.isfile(os.path.join(kw['cwd'], 'picsviewer', '__main__.py'))
    win.tutorial.over = 0
    win.do('tutorials')
    assert len(started) == 2
