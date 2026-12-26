"""Změří délky tutoriálů a zapíše je do `src/picsviewer/ui/lessons/times.py`: `python tools/tutorial_times.py`.

Každý díl se přehraje bez okna ve vlastním procesu, třicetkrát zrychleně. Délka se počítá z ideálního času scénáře, na rychlosti
počítače proto nezávisí. Tutéž funkci `play` používá zkouška `tests/test_tutorial_lessons.py`.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
OUT = os.path.join(SRC, 'picsviewer', 'ui', 'lessons', 'times.py')
HEAD = '"""Délky dílů a začátky kapitol v sekundách. Soubor vyrábí `python tools/tutorial_times.py`, zkouška hlídá, že sedí."""\n'
SPEED, LIMIT, SIZE = 30, 240, (1360, 800)
LESSONS = 20


def play(number, size=SIZE, skip=()):
    """Přehraje díl v novém procesu. `skip`: po kterých kapitolách se stiskne „další kapitola“.
    Vrací {key, ok, error, seconds, chapters: [[jméno, začátek]]}."""
    env = dict(os.environ, PYTHONPATH=SRC, QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    args = [sys.executable, os.path.abspath(__file__), '--one', str(number), json.dumps({'size': size, 'skip': list(skip)})]
    p = subprocess.run(args, env=env, capture_output=True, encoding='utf-8', timeout=LIMIT)
    lines = [line for line in p.stdout.splitlines() if line.startswith('{')]
    if p.returncode or not lines:
        raise RuntimeError(f'díl {number} skončil kódem {p.returncode}:\n{(p.stdout + p.stderr)[-3000:]}')
    return json.loads(lines[-1])


def _one(number, size, skip):
    """Tělo procesu: okno tutoriálů nad dočasnou složkou, jeden díl a výsledek jako JSON."""
    import tempfile
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from picsviewer.app import _czech_qt
    from picsviewer.paths import Paths
    from picsviewer.settings import Settings
    from picsviewer.ui.lessons.window import build

    app = QApplication([])
    _czech_qt(app)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        real = Paths(home)
        win, theatre = build(real, Settings(real.ini), real.temp_dir('tutorial'))
        win.resize(*size)
        win.show()
        player, result = theatre.player, {}
        player.speed, player.strict = SPEED, True

        def captioned(_text):
            if len(player.chapters) in skip:
                skip.remove(len(player.chapters))
                QTimer.singleShot(0, lambda: player.command('next'))

        def over(_number, ok):
            result.update(key=player.lesson.key, ok=ok, error=repr(player.error) if player.error else '', seconds=round(player.clock, 1),
                          chapters=[[title, round(at, 1)] for title, at in player.chapters])
            QTimer.singleShot(50, lambda: (win.close(), app.quit()))

        player.captioned.connect(captioned)
        theatre.over.connect(over)
        QTimer.singleShot(100, lambda: theatre.play(number - 1))
        app.exec()
        print(json.dumps(result, ensure_ascii=False), flush=True)


def main():
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
        results = list(pool.map(play, range(1, LESSONS + 1)))
    bad = [r for r in results if not r['ok']]
    for r in results:
        print(f"{r['key']:14} {r['seconds']:6.1f} s  {len(r['chapters'])} kapitol  {r['error']}")
    if bad:
        return 1
    rows = [f"    '{r['key']}': ({r['seconds']}, ({', '.join(str(at) for _title, at in r['chapters'])},)),\n" for r in results]
    with open(OUT, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(HEAD + 'TIMES = {\n' + ''.join(rows) + '}\n')
    return 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['--one']:
        options = json.loads(sys.argv[3])
        _one(int(sys.argv[2]), options['size'], options['skip'])
    else:
        sys.exit(main())
