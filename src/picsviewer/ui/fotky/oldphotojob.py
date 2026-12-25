"""Práce okna Staré fotky mimo hlavní vlákno: načtení skenu, hledání fotek, náhled PŘED a PO, ukládání.

Každý výsledek nese list (`Sheet`), kterému patří. Okno ho přijme, jen když ten list ještě ukazuje: uživatel mohl mezitím přejít
na jiný sken nebo rámečky opravit. Do rámečků vlákna nikdy nezapisují, mění je jen okno.
"""
import os
import threading
import time
from collections import namedtuple
from dataclasses import replace

from PIL import Image
from PySide6.QtCore import QThread, Signal

from ...core import imageio, oldphoto, ops, popis, safeio
from ...core.fotopamet import Saved, target
from ..thumbloader import pil_to_qimage

VIEW_SIDE, FIND_SIDE, THUMB, LOOK = 2800, 2000, 132, 900     # obraz na plátně, ke hledání, v pásu skenů a v náhledu PŘED a PO
Options = namedtuple('Options', 'fmt sila sub rim')              # formát, úprava, do podsložky, oříznout bílý okraj papíru


class Sheet:
    """Jedna strana skenu v okně: rámečky, kroky Zpět a co z ní už je uložené."""

    def __init__(self, entry, page=0):
        self.entry, self.page, self.pages = entry, page, 1
        self.state, self.error = 'ceka', ''                      # ceka | hotovo | chyba
        self.size, self.dpi, self.thumb = (0, 0), 0.0, None
        self.steps, self.pos, self.auto = [('', ())], 0, ()      # auto = co našel program
        self.touched, self.saved, self._when, self._typing, self._kept = False, {}, 0.0, None, None

    @property
    def name(self):
        return self.entry.name + (f', strana {self.page + 1}' if self.pages > 1 else '')

    @property
    def frames(self):
        return self.steps[self.pos][1]

    @property
    def doubts(self):
        return [f for f in self.frames if f.on and f.doubt]

    @property
    def chosen(self):
        return [f for f in self.frames if f.on]

    @property
    def moved(self):
        """Rámečky leží jinak, než jak je našel program."""
        return bool(self.auto) and [f.place for f in self.auto] != [f.place for f in self.frames]

    # ---------- změny rámečků ----------
    def found(self, frames):
        """Výsledek hledání. Co už uživatel upravil nebo co si program pamatuje, zůstane."""
        if self.auto:                                            # sken už mezitím prohlédlo druhé vlákno a našlo totéž
            return False
        self.auto = tuple(frames)
        if self.state == 'hotovo' or self.touched:
            self.state = 'hotovo'
            return False
        self.state, self.steps, self.pos = 'hotovo', [('', self.auto)], 0
        return True

    def set(self, what, frames, merge=False):
        """Nový krok. `merge` ho spojí s předchozím: True, když přišel hned po něm (šipky), jiná hodnota, dokud se píše do téhož políčka.
        Uložená fotka, u které se něco změnilo, se sama znovu zaškrtne."""
        now = []
        for f in frames:
            s = self.saved.get(f.id)
            old = next((g for g in self.frames if g.id == f.id), None)
            if s is not None and old is not None and not f.on and f.result != old.result:
                f = replace(f, on=f.result != s.frame.result)
            now.append(f)
        now = tuple(now)
        if now == self.frames:
            return
        same = self.pos and (time.monotonic() - self._when < 1.5 and self.steps[self.pos][0] == what if merge is True else merge and merge == self._typing)
        if same and now == self.steps[self.pos - 1][1]:          # dopsané a zase smazané: není co vracet
            del self.steps[self.pos:]
            self.pos -= 1
        elif same:
            self.steps[self.pos:] = [(what, now)]
        else:
            self.steps[self.pos + 1:] = [(what, now)]
            self.pos += 1
        self.touched, self._when, self._typing = True, time.monotonic(), merge

    def tick(self, fid, on):
        """Zaškrtnutí není krok Zpět: platí ve všech krocích."""
        self.steps = [(t, tuple(replace(f, on=on) if f.id == fid else f for f in fs)) for t, fs in self.steps]
        self.touched = True

    def go(self, by):
        """Zpět (-1) nebo Znovu (+1). Vrací popis kroku, nebo ''."""
        if not 0 <= self.pos + by < len(self.steps):
            return ''
        what = self.steps[max(self.pos, self.pos + by)][0]
        self.pos += by
        self.settle()
        return what

    def settle(self):
        """Další úprava už bude samostatný krok."""
        self._when, self._typing = 0.0, None

    # ---------- paměť na disku ----------
    def recall(self, memory):
        """Rámečky z minula, když se sken od té doby nezměnil."""
        old = memory.read(self.entry.real, self.page)
        if old is None:
            return
        frames, self.saved = old
        self.state, self.steps, self.pos, self.touched = 'hotovo', [('', frames)], 0, True
        self._kept = frames, dict(self.saved)

    def keep(self, memory):
        """Rámečky na disk, jen když se od posledního zápisu změnily."""
        now = self.frames, dict(self.saved)
        if self.touched and now != self._kept:
            memory.write(self.entry.real, self.page, *now)
            self._kept = now

    def done(self, frame, path):
        """Fotka uložená: odškrtnout a zapamatovat si, kam šla."""
        self.saved[frame.id] = Saved(path, safeio.stamp(path), frame)
        now = next((f for f in self.frames if f.id == frame.id), None)
        if now is not None and now.result == frame.result:
            self.tick(frame.id, False)
        self.touched = True


# ---------- načtení ----------
def load(entry, page=0, side=0):
    """(obraz, velikost plného skenu, počet stran). `side` = stačí zmenšený (rychlejší u JPEG)."""
    doc = imageio.open_doc(entry, raw_full=not side)
    try:
        full = doc._pil.size if doc.kind == 'image' else None
        fast = side and doc.kind == 'image' and doc._pil.format in ('JPEG', 'MPO')
        pil = imageio.render(doc, page, imageio.FINE_SIDE if doc.kind in ('pdf', 'svg') else side if fast else None)
        size = pil.size if not fast else full if (full[0] > full[1]) == (pil.width > pil.height) else full[::-1]
        return pil, size, 1 if doc.animated else doc.pages
    finally:
        doc.detach()


def small(pil, side):
    """Kopie s delší stranou nejvýš `side`, v barvách pro obrazovku se nemění, jen se sníží na 8 bitů."""
    k = side / max(pil.size)
    im = ops.eight(pil)
    im = im if im.mode in ('RGB', 'L') else ops.flatten(im).convert('RGB')
    if k < 1:
        im = im.resize((max(1, round(pil.width * k)), max(1, round(pil.height * k))), Image.Resampling.BOX, reducing_gap=2.0)
    if pil.info.get('icc_profile'):
        im.info['icc_profile'] = pil.info['icc_profile']
    return im


def screen(pil):
    return pil_to_qimage(imageio.to_display(pil))


def dpi_of(pil):
    """Hustota bodů, když ji sken říká a stránka vychází rozumně velká; jinak 0. U snímku z foťáku je v ní vymyšlené číslo."""
    try:
        d = float((pil.info.get('dpi') or (0,))[0])
        shot = bool({33434, 33437, 37386} & set(pil.getexif().get_ifd(0x8769)))          # doba expozice, clona, ohnisko
    except (TypeError, ValueError, IndexError, KeyError, SyntaxError, OSError):
        return 0.0
    return d if d > 0 and not shot and 7 <= max(pil.size) / d * 2.54 <= 130 else 0.0


def scanned(pil, path):
    """Kdy sken vznikl: podle EXIF, jinak podle souboru."""
    day, _, rough = imageio.exif_taken(pil).partition('|')
    return day if day and not rough else time.strftime('%Y:%m:%d %H:%M:%S', time.localtime(os.path.getmtime(path)))


class Job(QThread):
    failed = Signal(object, str)                                 # list, co se nepovedlo

    def __init__(self, parent):
        super().__init__(parent)
        self.stopped = False

    def stop(self):
        self.stopped = True

    def guard(self, sheet, fn):
        """Chyba jednoho skenu nesmí shodit program ani zastavit ostatní."""
        try:
            return fn()
        except imageio.LoadError as e:
            self.failed.emit(sheet, str(e))
        except MemoryError:
            self.failed.emit(sheet, 'Na tak velký sken nestačí paměť.')
        except Exception as e:   # noqa: BLE001
            self.failed.emit(sheet, f'{type(e).__name__}: {e}')
        return None


class OpenJob(Job):
    """Otevřený sken: nejdřív obraz na plátno, potom hledání fotek s živým průběhem."""
    opened = Signal(object, object, object, object, int)         # list, plný obraz, obraz na plátno (PIL i QImage), počet stran
    look = Signal(object, object)                                # list, rohy návrhů
    found = Signal(object, object, object, float)                # list, rámečky, nálezy (`Scene`), sekundy

    def __init__(self, parent, sheet):
        super().__init__(parent)
        self.sheet = sheet

    def run(self):
        self.guard(self.sheet, self._run)

    def _run(self):
        s = self.sheet
        pil, size, pages = load(s.entry, s.page)
        if self.stopped:
            return
        view = small(pil, VIEW_SIDE)
        self.opened.emit(s, pil, view, screen(view), pages)
        t = time.monotonic()
        out = search(view, size, self._tell)
        if out is not None and not self.stopped:
            self.found.emit(s, *out, time.monotonic() - t)

    def _tell(self, quads):
        self.look.emit(self.sheet, quads)
        return not self.stopped


def search(pil, size, tell=None):
    """(rámečky, nálezy) nebo None, když `tell` hledání zastavil."""
    from ...core import fotonalez
    scene = fotonalez.Scene(pil, size)
    shots = scene.find(tell)
    return None if shots is None else (tuple(oldphoto.frames(scene, shots)), scene)


class AheadJob(Job):
    """Prohlédne ostatní skeny, zatímco uživatel pracuje s otevřeným. Když se otevírá další sken, počká."""
    found = Signal(object, object, object, float, object, int)   # list, rámečky (None = neměnit), velikost, hustota, miniatura, stran

    def __init__(self, parent, sheets):
        super().__init__(parent)
        self.queue, self.wait_for = list(sheets), lambda: False

    def run(self):
        while self.queue and not self.stopped:
            if self.wait_for():
                self.msleep(40)
                continue
            s = self.queue.pop(0)
            self.guard(s, lambda s=s: self._one(s))

    def _one(self, s):
        pil, size, pages = load(s.entry, s.page, FIND_SIDE)
        frames = None
        if s.state == 'ceka' and not self.stopped:
            out = search(small(pil, FIND_SIDE), size, lambda _q: not self.stopped)
            if out is None:
                return
            frames = out[0]
        if not self.stopped:
            self.found.emit(s, frames, size, dpi_of(pil), screen(small(pil, THUMB)), pages)


class SaveJob(Job):
    """Uloží vybrané fotky jednu po druhé. Zápis do deníku Zpět otevírá a uzavírá okno, tady se do něj jen píše."""
    step = Signal(int, float, str)                               # kolik fotek je hotových, díl rozdělané, co se dělá
    saved = Signal(object, object, str, bool)                    # list, rámeček, soubor, nahradil dřívější podobu téže fotky

    def __init__(self, parent, plan, opt, rec, ready=None):
        """`plan` = [(list, [(číslo, rámeček)])], `ready` = (list, obraz), který už je v paměti."""
        super().__init__(parent)
        self.plan, self.opt, self.rec, self.ready, self.n = plan, opt, rec, ready, 0
        self.at = None, 0                                        # (list, rámeček), na kterém se zrovna pracuje
        self.total = sum(len(todo) for _, todo in plan)

    def run(self):
        for s, todo in self.plan:
            if self.stopped:
                return
            self.step.emit(self.n, 0.0, f'{s.name}: načítá se')
            pil = self.ready[1] if self.ready and self.ready[0] is s else self.guard(s, lambda s=s: load(s.entry, s.page)[0])
            for i, f in todo:
                if self.stopped:
                    return
                if pil is not None:
                    self.guard(s, lambda s=s, i=i, f=f, pil=pil: self._one(s, i, f, pil))
                self.n += 1
            self.ready = pil = None                              # další sken potřebuje paměť

    def _one(self, s, i, f, pil):
        say, self.at = f'{s.name}: fotka {i}', (s, f.id)
        self.step.emit(self.n, 0.0, say)
        out = finish(pil, f, self.opt, lambda part: self._tell(part, say))
        if self.stopped:
            return
        folder = os.path.join(os.path.dirname(s.entry.real), '_PicsViewer', '_output') if self.opt.sub else None
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        path, again = target(s.entry.real, i, self.opt.fmt, folder, s.page + 1 if s.pages > 1 else 0, s.saved.get(f.id))
        about = popis.facts(f.who, f.when, scanned(pil, s.entry.real), self.opt.fmt)
        self.rec.will_write(path)
        oldphoto.save(out, path, self.opt.fmt, pil, about)
        self.saved.emit(s, f, path, again)

    def _tell(self, part, say):
        self.step.emit(self.n, part, say + ', odstraňuje se šum')
        return not self.stopped


def finish(pil, frame, opt, tell=None, longest=0):
    """Hotová fotka: výřez, bez bílého okraje, upravená."""
    out = oldphoto.extract(pil, frame, longest)
    return oldphoto.restore(oldphoto.without_rim(out) if opt.rim else out, opt.sila, tell)


class Preview(QThread):
    """Náhled PŘED a PO. Počítá se vždycky jen poslední rámeček, o který si okno řeklo; starší práce se zahodí."""
    ready = Signal(object, object, object, object)               # klíč, PŘED, PO (QImage), bílý okraj (vlevo, nahoře, vpravo, dole)

    def __init__(self, parent):
        super().__init__(parent)
        self._cond, self._want, self.stopped = threading.Condition(), None, False

    def ask(self, key, pil, frame, opt, quick=False):
        """`quick` = během tažení: jen PŘED, bez úprav."""
        with self._cond:
            self._want = key, pil, frame, opt, quick
            self._cond.notify()

    def stop(self):
        with self._cond:
            self.stopped = True
            self._cond.notify()

    def _stale(self, _part=0):
        return self._want is None and not self.stopped           # False přeruší odšumění: čeká novější přání

    def run(self):
        while True:
            with self._cond:
                while self._want is None and not self.stopped:
                    self._cond.wait()
                if self.stopped:
                    return
                (key, pil, frame, opt, quick), self._want = self._want, None
            try:
                before = oldphoto.extract(pil, frame, LOOK)
                if pil.info.get('icc_profile'):
                    before.info['icc_profile'] = pil.info['icc_profile']
                first = screen(before)
                if quick:
                    self.ready.emit(key, first, None, (0, 0, 0, 0))
                    continue
                rim = oldphoto.white_rim(before) if opt.rim else (0, 0, 0, 0)
                a, b, c, d = rim
                after = oldphoto.restore(before.crop((a, b, before.width - c, before.height - d)), opt.sila, self._stale)
                if self._stale():
                    if 'icc_profile' in before.info:
                        after.info['icc_profile'] = before.info['icc_profile']
                    self.ready.emit(key, first, screen(after), rim)
            except Exception as e:   # noqa: BLE001 – náhled nesmí shodit okno
                self.ready.emit(key, None, None, f'Náhled se nepovedl ({type(e).__name__}: {e}).')
