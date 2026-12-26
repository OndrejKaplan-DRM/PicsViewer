"""Načítání miniatur na pozadí: více vláken, viditelné položky mají přednost (LIFO), cache na disku.

Výsledky jdou do hlavního vlákna signálem; s novou složkou se zvedne „generace“ a staré úlohy
se zahodí. Složky dostanou náhled až čtyř obrázků (jako XnView).
"""
import os
import threading
from collections import deque

from PIL import Image, ImageDraw
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from ..core import aidetect, imageio, safeio, vfs, xmpmeta


def pil_to_qimage(im) -> QImage:
    """Obrázek Pillow jako QImage. Pixely se píšou rovnou do paměti QImage, bez druhé kopie celého obrázku."""
    if im.mode == 'L':
        fmt = QImage.Format.Format_Grayscale8
    elif im.mode == 'RGBA':
        fmt = QImage.Format.Format_RGBA8888
    else:
        im = im.convert('RGB')
        fmt = QImage.Format.Format_RGB888
    q = QImage(im.width, im.height, fmt)
    if q.isNull():
        raise MemoryError(f'Na obrázek {im.width} × {im.height} nestačí paměť.')
    q.bits()[:] = im.tobytes('raw', im.mode, q.bytesPerLine())
    return q


class ThumbLoader(QObject):
    ready = Signal(str, object, object, int)     # vpath, QImage|None, meta, generation

    def __init__(self, cache, threads=0, shell=True, folder_previews=True):
        super().__init__()
        self.cache = cache
        self.shell = shell
        self.folder_previews = folder_previews
        self.ai_badges = True
        self.gen = 0
        self.px = 140
        self._q = deque()
        self._queued = set()
        self._done = set()
        self._marks = {}                          # vpath → kolikrát se u něj zapsaly štítky (viz tags_written)
        self._cv = threading.Condition()
        self._stop = False
        n = threads or max(2, min(8, (os.cpu_count() or 4) - 1))
        self._threads = [threading.Thread(target=self._work, name=f'thumb{i}', daemon=True) for i in range(n)]
        for t in self._threads:
            t.start()

    def reset(self, px=None):
        with self._cv:
            self.gen += 1
            if px:
                self.px = px
            self._q.clear()
            self._queued.clear()
            self._done.clear()
        return self.gen

    def request(self, entries, front=True):
        with self._cv:
            new = [e for e in entries if e.kind != 'parent' and e.vpath not in self._queued
                   and e.vpath not in self._done and (e.kind != 'dir' or self.folder_previews)]
            if not new:
                return
            for e in new:
                self._queued.add(e.vpath)
            if front:
                self._q.extendleft(reversed(new))
            else:
                self._q.extend(new)
            self._cv.notify_all()

    def tags_written(self, vpath):
        """Volá okno po zápisu hodnocení, štítků nebo data: miniatura, která se právě čte, nese údaje z doby před zápisem."""
        with self._cv:
            self._marks[vpath] = self._marks.get(vpath, 0) + 1

    def tags_mark(self, vpath):
        with self._cv:
            return self._marks.get(vpath, 0)

    def pending(self):
        with self._cv:
            return len(self._q)

    def stop(self):
        with self._cv:
            self._stop = True
            self._cv.notify_all()

    def _work(self):
        while True:
            with self._cv:
                while not self._q and not self._stop:
                    self._cv.wait()
                if self._stop:
                    return
                e = self._q.popleft()
                gen, px, mark = self.gen, self.px, self._marks.get(e.vpath, 0)
            img, meta = None, {}
            try:
                with safeio.reading(e.real):
                    img, meta = self._make(e, px)
                    while mark != self.tags_mark(e.vpath):        # mezitím se štítky přepsaly: do cache patří nové
                        mark = self.tags_mark(e.vpath)
                        meta = {**meta, **said_inside(e)}
                        if self.cache:
                            self.cache.set_xmp(e, px, meta['xmp'], meta['taken'])
                        meta = with_tags(e, meta)
            except Exception:   # noqa: BLE001 – vadný soubor = ikona typu místo miniatury
                img = None
            with self._cv:
                if gen != self.gen:
                    continue
                self._done.add(e.vpath)
                self._queued.discard(e.vpath)
            try:
                self.ready.emit(e.vpath, pil_to_qimage(img) if img is not None else None, {**meta, 'mark': mark}, gen)
            except RuntimeError:     # okno se zavřelo, než miniatura doběhla
                return

    def _make(self, e, px):
        hit = self.cache.get(e, px) if self.cache else None
        is_img = e.kind == 'file' and e.fmt is not None and e.fmt.cat in ('image', 'raw')
        if hit is not None:
            if is_img and self.ai_badges and 'ai' not in hit[1] and e.fmt.cat == 'image':
                hit[1]['ai'] = aidetect.level_for(e)
                self.cache.set_ai(e, px, hit[1]['ai'])
            if is_img and e.fmt.cat == 'raw' and not hit[1].get('taken'):      # miniatura z verze 1.11: datum RAW tehdy nečetla
                hit[1].update(imageio.probe(e))
            if is_img and 'xmp' not in hit[1]:
                hit[1]['xmp'] = embedded_tags(e)
                self.cache.set_xmp(e, px, hit[1]['xmp'])
            return hit[0], with_tags(e, hit[1]) if is_img else hit[1]
        if e.kind == 'dir':
            img, meta = folder_preview(e, px), {}
        else:
            img, meta = imageio.thumbnail(e, px, shell=self.shell)
            if is_img and self.ai_badges and e.fmt.cat == 'image':
                meta['ai'] = aidetect.level_for(e)
            if is_img:
                meta['xmp'] = embedded_tags(e)
        if self.cache:
            self.cache.put(e, px, img, meta)
        return img, with_tags(e, meta) if is_img else meta


def embedded_tags(e):
    """Hodnocení a štítky z XMP uvnitř souboru (do cache); soubory v archivu nemají."""
    if e.inner:
        return (0, '', ())
    try:
        return xmpmeta.to_meta(xmpmeta.read_embedded(e.real))
    except Exception:   # noqa: BLE001
        return (0, '', ())


def said_inside(e):
    """Údaje ze souboru, které se mění zápisem hodnocení, štítků nebo data (miniatura zůstává)."""
    return {'xmp': embedded_tags(e), 'taken': imageio.probe(e).get('taken', '')}


def with_tags(e, meta):
    """meta['tags'] a datum pořízení: vedlejší .xmp (čte se vždy čerstvě, mění ho i jiné programy), jinak údaje ze souboru."""
    m = dict(meta)
    side = '' if e.inner else xmpmeta.find_sidecar(e.real)
    if side:
        from ..core import popis
        m['tags'] = xmpmeta.to_meta(xmpmeta.read_sidecar(side))
        m['taken'] = popis.taken_beside(e.real) or m.get('taken')
    else:
        m['tags'] = m.get('xmp') or (0, '', ())
    return m


def folder_preview(e, px, max_scan=60):
    """Složka s náhledy až 4 obrázků uvnitř; None = žádné obrázky (zůstane ikona složky)."""
    if e.inner is not None:
        return None
    imgs = []
    try:
        with os.scandir(e.real) as it:
            for i, de in enumerate(it):
                if i > max_scan or len(imgs) >= 4:
                    break
                if de.is_file() and os.path.splitext(de.name)[1].lower() in imageio.IMAGE_EXTS:
                    imgs.append(de.path)
    except OSError:
        return None
    if not imgs:
        return None
    s = px
    out = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    top = int(s * 0.12)
    d.rectangle([2, top, int(s * 0.42), top + int(s * 0.1)], fill=(232, 190, 70, 255), outline=(170, 130, 30, 255))
    d.rectangle([2, top + int(s * 0.08), s - 3, s - 3], fill=(240, 200, 80, 255), outline=(170, 130, 30, 255))
    cell = max(8, min((s - 16) // 2, (s - top - int(s * 0.14) - 6) // 2))
    for i, path in enumerate(sorted(imgs, key=lambda p: vfs.natural_key(os.path.basename(p)))[:4]):
        try:
            th, _ = imageio.thumbnail(vfs.entry_for(path), cell, shell=False)
        except Exception:   # noqa: BLE001
            continue
        if th is None:
            continue
        th = th.convert('RGBA')
        x = 7 + (i % 2) * (cell + 2) + (cell - th.width) // 2
        y = top + int(s * 0.14) + (i // 2) * (cell + 2) + (cell - th.height) // 2
        out.alpha_composite(th, (max(0, x), max(0, min(y, s - th.height))))
    return out
