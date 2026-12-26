"""Záznam skutečného čtení cvičné faktury OCR-boyem (`tools/record_reading.py`), aby tutoriál o čtení textu šel i bez něj.

Okno Přečíst text dostává po dobu dílu události ze záznamu místo z procesu OCR-boye: co je v něm vidět, OCR-boy opravdu
udělal, jen to scénář rozloží do delšího času, ať se to dá sledovat. Mimo díl (volné zkoušení) čte skutečný OCR-boy.
"""
import json
import os
import time
from collections import deque
from contextlib import contextmanager

from PySide6.QtCore import QObject, QTimer, Signal

from ...core import ocrboy
from ..cteni import ocrjob
from ..tutorial.acts import Anim
from .practice import SOURCE, photo


class Replay(QObject):
    """Stejné rozhraní jako `ocrrun.OcrRun`, jen události neposílá proces, ale scénář dílu (`feed`)."""
    event = Signal(dict)
    finished = Signal(bool, str)
    now = None                              # čtení, které právě běží

    def __init__(self, parent, _cmd, src, workdir, profile='plny', pages=''):
        super().__init__(parent)
        self.src, self.workdir, self.profile, self.pages = src, workdir, profile, pages
        self.model, self.last_error = os.path.join(workdir, 'model.json'), ''
        with open(os.path.join(SOURCE, 'cteni.json'), encoding='utf-8') as fh:
            kept = json.load(fh)
        with open(self.model, 'w', encoding='utf-8') as fh:
            json.dump(kept['model'], fh)
        self.pictures = {'foto': src}
        for name in ('list', 'mapa'):
            self.pictures[name] = os.path.join(workdir, name + '.png')
            photo('cteni_' + name).save(self.pictures[name], compress_level=1)
        self.left, self.when = deque(kept['udalosti']), 0.0
        self.hold = QTimer(self, interval=60, timeout=self._hold)       # hodiny čtení ukazují čas ze záznamu, ne čas dílu
        self.hold.start()
        Replay.now = self

    def _hold(self):
        self.parent()._t0 = time.monotonic() - self.when

    def running(self):
        return bool(self.left)

    def cancel(self):
        self.left.clear()
        self.hold.stop()

    def take(self, last):
        """Další kus záznamu až po poslední událost druhu `last` (včetně)."""
        n = max(i for i, (_t, ev) in enumerate(self.left) if ev['krok'] == last) + 1
        return deque(self.left.popleft() for _ in range(n))

    def pass_on(self, when, ev):
        self.when = when
        self._hold()
        self.event.emit({**ev, 'obraz': self.pictures[ev['obraz']]} if 'obraz' in ev else dict(ev))


@contextmanager
def recorded():
    """Po dobu bloku čte místo OCR-boye záznam."""
    real = ocrjob.OcrRun, ocrboy.find
    ocrjob.OcrRun, ocrboy.find = Replay, lambda *_a: (['záznam'], 'záznam čtení')
    try:
        yield
    finally:
        ocrjob.OcrRun, ocrboy.find = real
        Replay.now = None


def feed(s, dialog, last, seconds):
    """Pošle programu další kus čtení až po událost `last`, rovnoměrně rozložený do `seconds`."""
    run = Replay.now
    part = run.take(last)
    n = len(part)

    def step(k):
        while part and (n - len(part)) < k * n:
            run.pass_on(*part.popleft())
    yield Anim(seconds, step)
    yield s.until(lambda: not dialog.job._q, estimate=.2, what='program nezpracoval průběh čtení')
    dialog._refresh_live()                  # jinak až s dalším tikem okna


def finish(s, dialog):
    """Konec čtení: program si načte model a přepne okno na kontrolu."""
    run = Replay.now
    while run.left:
        run.pass_on(*run.left.popleft())
    run.hold.stop()
    run.finished.emit(True, '')
    yield s.until(lambda: dialog.job.state == 'hotovo', what='čtení se nedokončilo')
