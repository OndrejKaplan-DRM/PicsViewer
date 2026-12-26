"""Dvacet dvouminutových tutoriálů PicsVieweru. Spouští je `--tutorial [N]` ve vlastním okně nad cvičnými soubory.

Scénáře jsou v modulech `photos`, `edits`, `tidy` a `special`, cvičné okno v `window.py`, cvičné soubory v `practice.py`
a `papers.py`. Jeviště, titulky a přehrávač jsou společné pro celou řadu Boy (`ui/tutorial/`).
"""
from ..tutorial.host import Lesson, course
from . import photos
from .times import TIMES

LESSONS = course([
    Lesson('listovani', 'Otevřít složku a listovat', 'Najít složku s fotkami a pohodlně ji celou projít.', 'folder', photos.browse,
           'Dvojklikněte na fotku a listujte kolečkem myši. Esc vrátí na seznam.'),
], TIMES)
