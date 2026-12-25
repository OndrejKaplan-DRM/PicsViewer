"""Rozpoznání výkresu na pozadí: srovnání vyfoceného listu, čáry, písmo, vyrovnání do vodorovna. Průběh jde rovnou na plátno."""
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QPen, QPolygonF

from ..core import imageio, ops, vekcteni
from ..core.vektor import Drawing

KROKY = ('Hledá se okraj listu', 'Srovnává se podklad', 'Odděluje se písmo', 'Hledají se plné tvary', 'Hledají se osy čar',
         'Zpřesňují se čáry', 'Spojují se úseky', 'Skládají se kružnice', 'Výkres se vyrovnává')
VOLBY = {'sheet': True, 'level': True, 'texts': True, 'wave': None}
PAGE_SIDE = 4200                             # strana PDF se pro rozpoznání vykreslí podrobněji než pro prohlížení


def reader(entry, page=0):
    """Funkce, která obrázek načte v plném rozlišení (volá se ve vlákně) a soubor hned zase pustí."""
    def load():
        doc = imageio.open_doc(entry)
        try:
            return imageio.render(doc, page, PAGE_SIDE if doc.kind in ('pdf', 'svg') else None)
        finally:
            doc.detach()
    return load


class TraceJob(QThread):
    step = Signal(float, str)                # podíl, co se dělá
    found = Signal(str, object)              # průběžné nálezy: list, obraz, linky, pismo, osy; okoli = podíl mimo list
    done = Signal(object, object)            # výkres, obrázek předlohy (PIL)
    failed = Signal(str)

    def __init__(self, parent, load, name='', options=None):
        """`load` = funkce, která vrátí obrázek; volá se až ve vlákně, aby okno naskočilo hned."""
        super().__init__(parent)
        self.load, self.name, self.opt, self.stopped = load, name, {**VOLBY, **(options or {})}, False

    def stop(self):
        self.stopped = True

    def _say(self, part, what):
        self.step.emit(part, what)
        return not self.stopped

    def run(self):
        try:
            self._run()
        except imageio.LoadError as e:
            self.failed.emit(str(e))
        except MemoryError:
            self.failed.emit('Na tak velký obrázek nestačí paměť. Pomůže výřez.')
        except Exception as e:                                    # vlákno nesmí shodit program; okno chybu ukáže
            self.failed.emit(f'Rozpoznání se nepovedlo ({type(e).__name__}: {e}).')

    def _run(self):
        from ..core import sheet, vektor, vektorizace
        pil = self.load()
        img = pil if pil.mode in ('RGB', 'L') else _flat(pil)
        self.found.emit('obraz', img)
        if self.opt['sheet']:
            self._say(.02, KROKY[0])
            quad = sheet.corners(img)
            if quad is not None:
                self.found.emit('list', [tuple(map(float, p)) for p in quad])
                img = sheet.flatten(img, quad)
                self.found.emit('obraz', img)
        t = vektorizace.trace(img, self._say, self.opt['wave'], self.found.emit, whole=not self.opt['sheet'])
        if t is None or self.stopped:
            return
        self.found.emit('okoli', t.beyond)
        if self.opt['level']:
            self._say(.95, KROKY[-1])
            t, img = vektorizace.level(t, img)
        dpi = img.info.get('dpi') or pil.info.get('dpi') or (0, 0)
        d = vektor.from_trace(t, self.name, float(dpi[0]) if float(dpi[0]) >= 50 else 0.0)
        if not self.opt['texts']:
            for i in [i for i, s in d.shapes.items() if s.kind == 'text']:
                del d.shapes[i]
            d.origin = dict(d.shapes)
        if not self.stopped:
            self.done.emit(d, img)


def _flat(pil):
    """Průhledný obrázek na bílý papír."""
    if pil.mode in ('RGBA', 'LA', 'PA') or 'transparency' in pil.info:
        from PIL import Image
        rgba = pil.convert('RGBA')
        out = Image.new('RGB', pil.size, 'white')
        out.paste(rgba, mask=rgba.getchannel('A'))
        out.info.update({k: v for k, v in pil.info.items() if k == 'dpi'})
        return out
    return ops.eight(pil).convert('RGB')


class LivePaint:
    """Co rozpoznávání zatím našlo, na plátně: okraj listu červeně, linky papíru zeleně, písmo žlutě, osy čar modře."""

    def __init__(self):
        self.quad, self.paper, self.boxes, self.axes, self.beyond = [], [], [], [], 0.0

    def add(self, kind, data):
        if kind == 'list':
            self.quad = data
        elif kind == 'obraz':
            self.quad = []
        elif kind == 'linky':
            self.paper = data
        elif kind == 'okoli':
            self.beyond = data
        elif kind == 'pismo':
            self.boxes = data
        elif kind == 'osy':
            self.axes = data

    def __call__(self, p, px):
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.quad:
            p.setPen(QPen(QColor(215, 25, 25), 4 * px))
            p.drawPolygon(QPolygonF([QPointF(*q) for q in self.quad]))
        p.setPen(QPen(QColor(60, 160, 90), 1.6 * px))
        for q in self.paper:
            p.drawPolyline(QPolygonF([QPointF(*e) for e in q]))
        p.setPen(QPen(QColor(240, 180, 0), 2 * px))
        for x, y, w, h in self.boxes:
            p.drawRect(QRectF(x, y, w, h))
        p.setPen(QPen(QColor(40, 110, 220), 2.4 * px))
        for x1, y1, x2, y2 in self.axes:
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


class Work(QThread):
    """Jedna funkce na pozadí. Dostane hlášení průběhu, které vrátí False, když má skončit."""
    part = Signal(float)
    done = Signal(object)

    def __init__(self, parent, fn):
        super().__init__(parent)
        self.fn, self.stopped = fn, False

    def _say(self, part):
        self.part.emit(part)
        return not self.stopped

    def run(self):
        try:
            out = self.fn(self._say)
        except Exception as e:   # noqa: BLE001 – chyba patří do okna, ne do konzole
            out = e
        if not self.stopped:
            self.done.emit(out)


def copy_of(d):
    """Výkres pro vlákno; původní se smí mezitím měnit."""
    q = Drawing(*d.size)
    q.layers, q.shapes, q.origin, q.cuts = [replace(v) for v in d.layers], dict(d.shapes), dict(d.origin), dict(d.cuts)
    return q


def text_sheets(d, cuts, image, path, say):
    """Popisky na listy a do souboru TIFF, který přečte OCR-boy. Vrací (strany, místa)."""
    pages, places = vekcteni.compose(d, cuts, image, say)
    if pages:
        pages[0].save(path, save_all=True, append_images=pages[1:], dpi=(vekcteni.DPI,) * 2, compression='tiff_lzw')
    return pages, places
