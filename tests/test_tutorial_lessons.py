"""Všech dvacet tutoriálů se přehraje od začátku do konce ve skutečném programu (zrychleně, každý ve vlastním procesu).

Díl skončí chybou, jakmile v programu nenajde tlačítko, klávesu, soubor nebo výsledek, se kterým počítá. Zkouška tak zároveň
hlídá dvacet celých úkolů. Když se změnila jen délka: `python tools/tutorial_times.py`.
"""
import importlib.util
import os

import pytest

from picsviewer.ui.lessons import LESSONS
from picsviewer.ui.lessons.times import TIMES

ROOT = os.path.join(os.path.dirname(__file__), '..')
spec = importlib.util.spec_from_file_location('tutorial_times', os.path.join(ROOT, 'tools', 'tutorial_times.py'))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
SLACK = 4.0         # písmo a velikost tlačítek mění dráhu ukazatele, a tím o něco i délku


def test_course_has_twenty_measured_lessons():
    assert len(LESSONS) == tool.LESSONS == 20
    assert [one.key for one in LESSONS] == list(TIMES)
    for seconds, ticks in TIMES.values():
        assert 85 <= seconds <= 135                     # zadání: asi dvě minuty
        assert len(ticks) >= 2 and list(ticks) == sorted(ticks) and ticks[-1] < seconds


@pytest.mark.parametrize('number', range(1, 21))
def test_lesson_plays_to_the_end(number):
    got = tool.play(number)
    seconds, ticks = TIMES[LESSONS[number - 1].key]
    assert got['ok'], got['error']
    assert len(got['chapters']) == len(ticks)
    assert abs(got['seconds'] - seconds) < SLACK


@pytest.mark.parametrize('number', [1, 10, 17])
def test_next_chapter_does_not_end_the_lesson(number):
    """Bez změřených kapitol by „další kapitola“ hned v té první ukončila celý díl."""
    got = tool.play(number, skip=[1])
    assert got['ok'], got['error']
    assert len(got['chapters']) == len(TIMES[LESSONS[number - 1].key][1])


@pytest.mark.parametrize('number', range(1, 21))
def test_lesson_fits_the_smallest_window(number):
    """Okno 1264 × 632 bodů: notebook 1366 × 768 a displej 1920 × 1080 se zvětšením 150 %."""
    got = tool.play(number, size=(1264, 632))
    assert got['ok'], got['error']
