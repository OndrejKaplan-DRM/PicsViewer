"""Dekódování obrázků na pozadí s cache a předčítáním sousedů (okamžité listování jako FastStone).

U velkých JPEG se nejdřív pošle rychlý náhled v rozlišení okna (dekódování DCT ve zmenšeném
měřítku), plné rozlišení dorazí hned za ním. Výsledky jdou do hlavního vlákna signálem.
"""
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QSize, Qt, Signal

from ..core import imageio, safeio
from .thumbloader import pil_to_qimage

DRAFT_MIN_BYTES = 2_500_000


@dataclass
class Result:
    entry: object
    page: int
    doc: object = None
    pil: object = None
    qimg: object = None
    fit: object = None
    error: str = ''
    draft: bool = False
    ms: float = 0.0
    nbytes: int = 0
    stamp: tuple | None = None       # čas a velikost souboru, ze kterého obrázek je
    extra: dict = field(default_factory=dict)

    @property
    def key(self):
        return key_of(self.entry, self.page)


def key_of(entry, page):
    return (entry.vpath, entry.mtime, entry.size, page)


def stamp_of(entry):
    """Čas a velikost souboru teď na disku; None = není tam."""
    try:
        st = os.stat(entry.real)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


class DecodeService(QObject):
    done = Signal(object)

    def __init__(self, cache_mb=800, threads=3):
        super().__init__()
        self.pool = ThreadPoolExecutor(max_workers=threads, thread_name_prefix='decode')
        self.cache = OrderedDict()
        self.cache_bytes = 0
        self.max_bytes = cache_mb * 1024 * 1024
        self.pending = set()
        self.lock = threading.Lock()
        self.opts = {'exif_rotate': True, 'color_manage': True, 'raw_full': False}

    def set_cache_mb(self, mb):
        self.max_bytes = mb * 1024 * 1024
        self._evict()

    def cached(self, entry, page=0):
        with self.lock:
            r = self.cache.get(key_of(entry, page))
            if r is not None:
                self.cache.move_to_end(r.key)
            return r

    def request(self, entry, page=0, view: QSize | None = None, current=True):
        k = key_of(entry, page)
        with self.lock:
            if k in self.cache or k in self.pending:
                return
            self.pending.add(k)
        draft = current and entry.ext in ('.jpg', '.jpeg', '.jpe', '.jfif') and entry.size > DRAFT_MIN_BYTES
        self.pool.submit(self._job, entry, page, view, draft)

    def invalidate(self, vpath=None):
        with self.lock:
            for k in [k for k in self.cache if vpath is None or k[0] == vpath]:
                r = self.cache.pop(k)
                self.cache_bytes -= r.nbytes
                _close(r)

    def _job(self, entry, page, view, draft):
        try:
            with safeio.reading(entry.real):
                if draft and view is not None:
                    r = decode(entry, page, view, self.opts, max_side=max(view.width(), view.height()))
                    r.draft = True
                    self.done.emit(r)
                r = decode(entry, page, view, self.opts)
        except Exception as e:   # noqa: BLE001 – poslední záchrana, decode chyby už balí
            r = Result(entry, page, error=str(e))
        with self.lock:
            self.pending.discard(key_of(entry, page))
            if not r.error:
                self.cache[r.key] = r
                self.cache_bytes += r.nbytes
        self._evict()
        self.done.emit(r)

    def _evict(self):
        with self.lock:
            while self.cache_bytes > self.max_bytes and len(self.cache) > 1:
                _, r = self.cache.popitem(last=False)
                self.cache_bytes -= r.nbytes
                _close(r)

    def shutdown(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


def _close(r):
    if r.doc is not None and (r.doc.animated or r.doc.pages > 1):
        r.doc.close()


def decode(entry, page, view, opts, max_side=None) -> Result:
    t0 = time.perf_counter()
    r = Result(entry, page, stamp=stamp_of(entry))
    try:
        doc = imageio.open_doc(entry, raw_full=opts.get('raw_full'))
        r.doc = doc
        pil = imageio.render(doc, page, max_side=max_side, exif_rotate=opts.get('exif_rotate', True))
        disp = imageio.to_display(pil, opts.get('color_manage', True))
        q = pil_to_qimage(disp)
        r.pil, r.qimg = pil, q
        if view is not None and view.width() > 0 and (q.width() > view.width() or q.height() > view.height()):
            r.fit = q.scaled(view, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        r.nbytes = q.sizeInBytes() + _pil_bytes(pil) + (r.fit.sizeInBytes() if r.fit is not None else 0)
        doc.detach()
    except imageio.LoadError as e:
        r.error = str(e)
    except Exception as e:   # noqa: BLE001
        r.error = imageio.friendly_error(e)
    r.ms = (time.perf_counter() - t0) * 1000
    return r


def _pil_bytes(im):
    bands = len(im.getbands())
    return im.width * im.height * max(1, bands)
