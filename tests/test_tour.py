"""Ukázky: každý tip se dohraje nad cvičnou složkou, nic nezůstane změněné a soubory uživatele zůstanou, jak jsou."""
import os
import random
import time

import pytest

from picsviewer.actions import BY_ID
from picsviewer.core import activity
from picsviewer.ui import demo, tour, tourtips


def play(win, qapp, topic, limit=60):
    """Přehraje téma zrychleně; vrátí okno ukázky po dohrání."""
    d = tour.show(win, topic)
    done = []
    d.end_card = lambda: done.append(1)
    d.player.strict = True
    d.player.speed = d.stage.speed = 60
    end = time.time() + limit
    while not done and time.time() < end:
        qapp.processEvents()
        time.sleep(.002)
    assert done, f'ukázka {topic} se nedohrála'
    return d


@pytest.mark.parametrize('topic', [t[0] for t in tourtips.TOPICS])
def test_topic_plays_to_the_end(win, qapp, topic, monkeypatch):
    errors = []
    monkeypatch.setattr('sys.excepthook', lambda *a: errors.append(a))
    log, before = activity.get(), sorted(os.listdir(win.cwd))
    d = play(win, qapp, topic)
    assert not errors, errors
    assert sorted(os.listdir(d.practice.folder)) == sorted(d.practice.names)      # po ukázce je vše vrácené
    assert d.mode == 'browser' and d.s.get('ui.toolbar_pins') == '' and not d.s.get('view.keep_zoom')
    root = d.root
    d.close()
    assert not os.path.exists(root) or os.name == 'nt'
    assert activity.get() is log and sorted(os.listdir(win.cwd)) == before


def test_topics_are_about_a_minute_and_random():
    assert len(tourtips.TOPICS) == 10
    for key, _name, _what, _icon, tips in tourtips.TOPICS:
        assert 5 <= len(tips) <= 14, key
    a, b = (tourtips.pick('mix', random.Random(i)) for i in (1, 2))
    assert 5 <= len(a) <= 14 and 5 <= len(b) <= 14 and a != b
    assert len({fn for _t, fn in a}) == len(a)            # v namíchané ukázce se nic neopakuje


def test_stop_and_keys(win, qapp):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    d = tour.show(win, 'uklid')
    done = []
    d.end_card = lambda: done.append(1)

    def key(k):
        qapp.sendEvent(d.browser.view(), QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))
    key(Qt.Key.Key_Space)
    assert d.player.paused
    key(Qt.Key.Key_Right)
    assert d.player.i == 1 and not d.player.paused
    key(Qt.Key.Key_Delete)                                 # klávesy okna během ukázky nic nespustí
    assert sorted(n for n in os.listdir(d.practice.folder) if n in d.practice.names) == sorted(d.practice.names)
    key(Qt.Key.Key_Escape)
    assert done and d.player is None and d.stage is None
    d.close()


def test_practice_restores_everything(tmp_path):
    p = demo.Practice(str(tmp_path))
    os.remove(p.path('More_01.jpg'))
    with open(p.path('Hory_01.jpg'), 'wb') as fh:
        fh.write(b'zniceno')
    os.mkdir(p.path('Navic'))
    assert p.restore() and not p.restore()
    assert sorted(os.listdir(p.folder)) == sorted(p.names)
    assert os.path.getsize(p.path('Hory_01.jpg')) > 1000


def test_chooser_and_action(win, monkeypatch):
    c = tour.Chooser(win)
    assert c.list.count() == 10 and 'tour' in BY_ID
    c._go('mix')
    assert c.topic == 'mix'
