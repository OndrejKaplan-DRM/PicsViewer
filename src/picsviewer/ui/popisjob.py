"""Práce okna Popis a datum mimo hlavní vlákno: přečíst, co už je u fotek napsané, a zapsat nové. Do okna nesahá, posílá výsledky."""
import time
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

from ..core import popisfotky
from .thumbloader import said_inside

EVERY = 0.2                                                      # po kolika sekundách se přečtené posílá oknu


@dataclass(frozen=True)
class Done:
    """Jedna fotka po zápisu. `files` = kam se psalo (prázdné: nebylo co), `inside` = údaje pro seznam a miniatury."""
    entry: object
    said: object = None
    files: tuple = ()
    inside: dict | None = None
    error: str = ''


class Reader(QThread):
    """Přečte popisy fotek, u kterých je okno ještě nezná."""
    found = Signal(object, object)                               # (toto vlákno, {cesta: Said})

    def __init__(self, parent, entries):
        super().__init__(parent)
        self.entries, self.stopped = entries, False

    def run(self):
        out, sent = {}, time.monotonic()
        for e in self.entries:
            if self.stopped:
                return
            out[e.vpath] = popisfotky.read(e)
            if time.monotonic() - sent > EVERY:
                self.found.emit(self, out)
                out, sent = {}, time.monotonic()
        self.found.emit(self, out)


class Writer(QThread):
    """Zapíše texty do fotek. `todo` = [(položka seznamu, {'who': …, 'when': …})], chybějící políčko se nemění.
    `spare`: doplnit jen to, co ve fotce chybí. Zapisovač deníku `rec` otevírá a uzavírá okno."""
    step = Signal(int)
    one = Signal(object)

    def __init__(self, parent, todo, spare, mode, keep, rec):
        super().__init__(parent)
        self.todo, self.spare, self.mode, self.keep, self.rec, self.stopped = todo, spare, mode, keep, rec, False

    def run(self):
        for i, (e, give) in enumerate(self.todo):
            if self.stopped:
                return
            self.step.emit(i)
            try:
                self.one.emit(self._write(e, give))
            except OSError as ex:
                self.one.emit(Done(e, error=ex.strerror or str(ex)))
            except Exception as ex:                              # noqa: BLE001 – chyba patří do okna, další fotky se zapíšou
                self.one.emit(Done(e, error=f'{type(ex).__name__}: {ex}'))

    def _write(self, e, give):
        was = popisfotky.read(e)                                 # znovu: mezitím mohl fotku změnit jiný program
        if self.spare:
            give = {k: v for k, v in give.items() if popisfotky.lacks(e, was, k)}
        who, when = give.get('who', was.who), give.get('when', was.when)
        files = popisfotky.write(e.real, was, who, when, self.mode, self.keep, self.rec)
        return Done(e, popisfotky.read(e), tuple(files), said_inside(e)) if files else Done(e, was)
