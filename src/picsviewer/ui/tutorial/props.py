"""Kulisy: co se s výsledkem děje mimo program. Mail, složka v Průzkumníku, webový formulář, chat, vytištěný list, sešit, dokument.

Jen se kreslí, nic neposílají ani neukládají. Jména a texty dodává díl a jsou vymyšlené. Společné jádro tutoriálů (viz pict.py).
"""
from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap, QTextDocument
from PySide6.QtWidgets import QWidget

from . import pict

INK, SOFT, EDGE, PALE = QColor('#1f2937'), QColor('#6b7280'), QColor('#d3d8e0'), QColor('#f3f5f9')
SEND, GOOD, BAD = QColor('#1f6fd0'), QColor('#1e8e4a'), QColor('#c0392b')
WRAP = Qt.TextFlag.TextWordWrap


class Prop(QWidget):
    title, size_ = '', (560, 380)

    def __init__(self):
        super().__init__(None)
        self.setWindowTitle(self.title)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.resize(*self.size_)

    def sizeHint(self):
        return QSize(*self.size_)

    def minimumSizeHint(self):
        return QSize(260, 180)

    def font_(self, px, bold=False):
        f = QFont(self.font())
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor('#ffffff'))
        self.draw(p)
        p.end()

    def draw(self, p):
        raise NotImplementedError

    def text(self, p, r, text, px=14, color=INK, bold=False, flags=Qt.AlignmentFlag.AlignVCenter):
        """Napíše text do obdélníku a vrátí výšku, kterou opravdu zabral."""
        f = self.font_(px, bold)
        p.setFont(f)
        p.setPen(color)
        r = QRectF(r)
        p.drawText(r, int(flags), text)
        return QFontMetrics(f).boundingRect(r.toRect(), int(flags), text).height()

    def chip(self, p, r, name, icon, note='', bad=False):
        """Soubor jako štítek: ikona nebo náhled, jméno a velikost."""
        p.setPen(QPen(BAD if bad else EDGE, 1.4))
        p.setBrush(PALE)
        p.drawRoundedRect(QRectF(r).adjusted(.5, .5, -.5, -.5), 6, 6)
        size = r.height() - 12
        if isinstance(icon, QPixmap):
            fit(p, icon, QRectF(r.x() + 6, r.y() + 6, size * 1.35, size))
            x = r.x() + 14 + size * 1.35
        else:
            pict.draw(p, icon, r.x() + 8, r.y() + 6, size, INK, SEND)
            x = r.x() + 16 + size
        half = r.height() / 2
        fm = QFontMetrics(self.font_(14, True))
        room = r.right() - x - 6
        name = fm.elidedText(name, Qt.TextElideMode.ElideMiddle, int(room))
        if note:
            self.text(p, QRectF(x, r.y() + 3, room, half - 2), name, 14, INK, True)
            self.text(p, QRectF(x, r.y() + half, room, half - 4), note, 12, BAD if bad else SOFT)
        else:
            self.text(p, QRectF(x, r.y(), room, r.height()), name, 14, INK, True)


def fit(p, px, r):
    """Obrázek celý do obdélníku, na střed."""
    s = px.deviceIndependentSize()
    k = min(r.width() / s.width(), r.height() / s.height())
    w, h = s.width() * k, s.height() * k
    p.drawPixmap(QRectF(r.x() + (r.width() - w) / 2, r.y() + (r.height() - h) / 2, w, h), px, QRectF(px.rect()))


class Mail(Prop):
    """Rozepsaná zpráva. Přílohy přidává `attach`, odeslání `send`."""
    title, size_ = 'Nová zpráva', (540, 420)

    def __init__(self, to, subject, body, limit=''):
        super().__init__()
        self.to, self.subject, self.body, self.limit = to, subject, body, limit
        self.files, self.sent = [], False

    def attach(self, name, icon='photo', note='', bad=False):
        self.files.append((name, icon, note, bad))
        self.update()

    def clear(self):
        self.files = []
        self.update()

    def send(self):
        self.sent = True
        self.update()

    def zone(self):
        """Kam se přílohy pouštějí."""
        return self, QRect(18, 92, self.width() - 36, 60)

    def button(self):
        return self, QRect(18, self.height() - 48, 104, 34)

    def draw(self, p):
        w, h = self.width(), self.height()
        for i, (name, value) in enumerate((('komu', self.to), ('předmět', self.subject))):
            y = 8 + i * 36
            self.text(p, QRectF(18, y, 70, 32), name.capitalize(), 13, SOFT)
            self.text(p, QRectF(88, y, w - 106, 32), value, 15, INK, i == 1)
            p.setPen(QPen(EDGE, 1))
            p.drawLine(18, y + 34, w - 18, y + 34)
        y, columns = 90, 1 if len(self.files) < 2 else 2
        cell = (w - 36 - (columns - 1) * 8) / columns
        for i, (name, icon, note, bad) in enumerate(self.files):
            self.chip(p, QRectF(18 + (i % columns) * (cell + 8), y + (i // columns) * 50, cell, 44), name, icon, note, bad)
        if not self.files:
            p.setPen(QPen(EDGE, 1.4, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(18, y, w - 36, 44), 6, 6)
            self.text(p, QRectF(30, y, w - 60, 44), 'sem přijde příloha' + (f' ({self.limit})' if self.limit else ''), 13, SOFT)
        y += 58 + 50 * ((max(1, len(self.files)) - 1) // columns)
        self.text(p, QRectF(18, y, w - 36, h - y - 60), self.body, 15, INK, False, Qt.AlignmentFlag.AlignTop | WRAP)
        r = QRectF(self.button()[1])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(GOOD if self.sent else SEND)
        p.drawRoundedRect(r, 5, 5)
        self.text(p, r, 'Odesláno' if self.sent else 'Odeslat', 14, QColor('#ffffff'), True, Qt.AlignmentFlag.AlignCenter)


class Folder(Prop):
    """Složka v Průzkumníku. Položky: (jméno, ikona nebo náhled, poznámka)."""
    size_ = (560, 360)

    def __init__(self, name, items=(), tile=(118, 116)):
        self.title = name
        super().__init__()
        self.name, self.items, self.tile, self.marked = name, list(items), tile, set()

    def add(self, name, icon='file', note='', mark=True):
        self.items.append((name, icon, note))
        if mark:
            self.marked = {name}
        self.update()

    def rect_of(self, name):
        i = next(k for k, it in enumerate(self.items) if it[0] == name)
        cols = max(1, (self.width() - 24) // self.tile[0])
        return self, QRect(12 + (i % cols) * self.tile[0], 46 + (i // cols) * self.tile[1], self.tile[0], self.tile[1])

    def body(self):
        return self, QRect(12, 46, self.width() - 24, self.height() - 58)

    def draw(self, p):
        p.fillRect(QRect(0, 0, self.width(), 36), PALE)
        pict.draw(p, 'folder', 12, 7, 22, INK, QColor('#d9a521'))
        self.text(p, QRectF(42, 0, self.width() - 50, 36), self.name, 14, INK)
        for name, icon, note in self.items:
            r = QRectF(self.rect_of(name)[1])
            if name in self.marked:
                p.setPen(QPen(QColor('#99c5f2'), 1))
                p.setBrush(QColor('#dcecfb'))
                p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 5, 5)
            box = QRectF(r.x() + 12, r.y() + 8, r.width() - 24, r.height() - 52)
            if isinstance(icon, QPixmap):
                fit(p, icon, box)
            else:
                size = min(box.width(), box.height())
                pict.draw(p, icon, box.center().x() - size / 2, box.y(), size, INK, QColor('#d9a521') if icon == 'folder' else SEND)
            fm = QFontMetrics(self.font_(13))
            line = fm.elidedText(name, Qt.TextElideMode.ElideMiddle, int(r.width() - 10))
            self.text(p, QRectF(r.x() + 4, r.bottom() - 42, r.width() - 8, 18), line, 13, INK, False, Qt.AlignmentFlag.AlignCenter)
            if note:
                self.text(p, QRectF(r.x() + 4, r.bottom() - 25, r.width() - 8, 16), note, 12, SOFT, False, Qt.AlignmentFlag.AlignCenter)


class Page(Prop):
    """Webový formulář s nahráním souboru a limitem velikosti."""
    size_ = (560, 400)

    def __init__(self, address, heading, fields=(), limit='', button='Odeslat žádost'):
        self.title = 'Prohlížeč'
        super().__init__()
        self.address, self.heading, self.fields, self.limit, self.label = address, heading, list(fields), limit, button
        self.file, self.message, self.done = None, '', False

    def upload(self, name, icon='pdf', note='', error=''):
        self.file, self.message = (name, icon, note, bool(error)), error
        self.update()

    def finish(self, text='Přijato'):
        self.done, self.message = True, text
        self.update()

    def zone(self):
        return self, QRect(24, 96 + len(self.fields) * 40, self.width() - 48, 58)

    def button(self):
        return self, QRect(24, self.zone()[1].bottom() + 40, 170, 36)

    def draw(self, p):
        w = self.width()
        p.fillRect(QRect(0, 0, w, 34), PALE)
        p.setPen(QPen(EDGE, 1))
        p.setBrush(QColor('#ffffff'))
        p.drawRoundedRect(QRectF(12, 5, w - 24, 24), 12, 12)
        pict.draw(p, 'lock', 20, 9, 16, SOFT, SOFT)
        self.text(p, QRectF(42, 5, w - 60, 24), self.address, 13, SOFT)
        self.text(p, QRectF(24, 46, w - 48, 34), self.heading, 21, INK, True)
        for i, (name, value) in enumerate(self.fields):
            y = 92 + i * 40
            self.text(p, QRectF(24, y, 130, 32), name, 14, SOFT)
            p.setPen(QPen(EDGE, 1))
            p.setBrush(QColor('#ffffff'))
            p.drawRoundedRect(QRectF(156, y, w - 180, 32), 4, 4)
            self.text(p, QRectF(166, y, w - 200, 32), value, 14)
        r = QRectF(self.zone()[1])
        if self.file:
            self.chip(p, r, *self.file)
        else:
            p.setPen(QPen(SEND, 1.4, Qt.PenStyle.DashLine))
            p.setBrush(QColor('#f4f9ff'))
            p.drawRoundedRect(r, 6, 6)
            self.text(p, r, 'Sem přetáhněte soubor' + (f' ({self.limit})' if self.limit else ''), 14, SEND, False, Qt.AlignmentFlag.AlignCenter)
        if self.message:
            self.text(p, QRectF(24, r.bottom() + 8, w - 48, 22), self.message, 14, GOOD if self.done else BAD, True)
        b = QRectF(self.button()[1])
        bad = self.file is None or self.file[3]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#aab4c3') if bad else GOOD if self.done else SEND)
        p.drawRoundedRect(b, 5, 5)
        self.text(p, b, 'Odesláno' if self.done else self.label, 14, QColor('#ffffff'), True, Qt.AlignmentFlag.AlignCenter)


class Chat(Prop):
    """Rozhovor: zprávy (kdo píše, text nebo obrázek); `me` = vpravo."""
    size_ = (470, 420)

    def __init__(self, name, messages=()):
        self.title = 'Chat'
        super().__init__()
        self.name, self.messages = name, list(messages)

    def send(self, what, me=True):
        self.messages.append((me, what))
        self.update()

    def field(self):
        return self, QRect(12, self.height() - 44, self.width() - 24, 34)

    def draw(self, p):
        w, h = self.width(), self.height()
        p.fillRect(QRect(0, 0, w, 40), PALE)
        pict.draw(p, 'person', 12, 8, 24, INK, SEND)
        self.text(p, QRectF(46, 0, w - 60, 40), self.name, 15, INK, True)
        y = h - 56.0
        for me, what in reversed(self.messages):        # odspodu, starší zprávy odjedou nahoru
            if isinstance(what, QPixmap):
                s = what.deviceIndependentSize()
                bw = min(w * .66, s.width())
                bh = min(200.0, bw * s.height() / s.width())
                bw = bh * s.width() / s.height()
            else:
                f = self.font_(14)
                box = QFontMetrics(f).boundingRect(QRect(0, 0, int(w * .68), 400), int(WRAP), what)
                bw, bh = box.width() + 24, box.height() + 14
            y -= bh + 8
            if y < 40:
                break
            r = QRectF(w - 14 - bw if me else 14, y, bw, bh)
            if isinstance(what, QPixmap):
                fit(p, what, r)
                p.setPen(QPen(EDGE, 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(r)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor('#d9ebff') if me else PALE)
                p.drawRoundedRect(r, 9, 9)
                self.text(p, r.adjusted(12, 7, -8, -5), what, 14, INK, False, Qt.AlignmentFlag.AlignTop | WRAP)
        p.setPen(QPen(EDGE, 1.4))
        p.setBrush(QColor('#ffffff'))
        p.drawRoundedRect(QRectF(self.field()[1]), 16, 16)
        self.text(p, QRectF(self.field()[1]).adjusted(16, 0, 0, 0), 'Napsat zprávu', 14, SOFT)


class Paper(Prop):
    """Vytištěné listy: obrázky stran vedle sebe na stole."""
    size_ = (620, 430)

    def __init__(self, title, pages, note=''):
        self.title = title
        super().__init__()
        self.pages, self.note = list(pages), note

    def draw(self, p):
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor('#e4dccd'))
        low = 34 if self.note else 10
        cell = (w - 24) / len(self.pages)
        for i, px in enumerate(self.pages):
            s = px.deviceIndependentSize()
            k = min((cell - 20) / s.width(), (h - low - 24) / s.height())
            pw, ph = s.width() * k, s.height() * k
            r = QRectF(12 + i * cell + (cell - pw) / 2, 12 + (h - low - 24 - ph) / 2, pw, ph)
            p.fillRect(r.translated(4, 5), QColor(0, 0, 0, 45))
            p.fillRect(r, QColor('#ffffff'))
            p.drawPixmap(r, px, QRectF(px.rect()))
        if self.note:
            self.text(p, QRectF(0, h - 32, w, 26), self.note, 14, INK, True, Qt.AlignmentFlag.AlignCenter)


class Sheet(Prop):
    """Sešit jako v Excelu: řádky buněk (text; čísla patří doprava), `bold` = tučné řádky, `mark` obarví buňku."""
    size_ = (620, 330)
    ROW, HEAD, SIDE = 30, 26, 34

    def __init__(self, title, rows, bold=(0,), wide=()):
        self.title = title
        super().__init__()
        self.rows, self.bold, self.wide, self.marks = [list(r) for r in rows], set(bold), dict(wide), {}

    def mark(self, row, col, color='#ffe97a'):
        self.marks[row, col] = QColor(color)
        self.update()

    def put_(self, row, col, text):
        """Dopíše nebo změní buňku."""
        self.rows[row][col] = text
        self.update()

    def widths(self):
        fm, n = QFontMetrics(self.font_(15, True)), max(map(len, self.rows))
        return [max([self.wide.get(c, 64)] + [fm.horizontalAdvance(r[c]) + 20 for r in self.rows if c < len(r)]) for c in range(n)]

    def cell(self, row, col, cols=1):
        w = self.widths()
        return self, QRect(self.SIDE + sum(w[:col]), self.HEAD + row * self.ROW, sum(w[col:col + cols]), self.ROW)

    def draw(self, p):
        w, widths, rows = self.width(), self.widths(), max(len(self.rows) + 1, (self.height() - self.HEAD) // self.ROW + 1)
        while sum(widths) < w:                          # prázdné sloupce až do kraje okna
            widths.append(84)
        p.fillRect(QRect(0, 0, w, self.HEAD), PALE)
        p.fillRect(QRect(0, 0, self.SIDE, self.height()), PALE)
        x = self.SIDE
        for c, cw in enumerate(widths):
            self.text(p, QRectF(x, 0, cw, self.HEAD), chr(65 + c), 13, SOFT, False, Qt.AlignmentFlag.AlignCenter)
            for r, row in enumerate(self.rows):
                box = QRectF(x, self.HEAD + r * self.ROW, cw, self.ROW)
                if (r, c) in self.marks:
                    p.fillRect(box, self.marks[r, c])
                text = row[c] if c < len(row) else ''
                right = text[:1].isdigit() or text[:1] in '-−'
                self.text(p, box.adjusted(8, 0, -8, 0), text, 15, INK, r in self.bold,
                          Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft))
            x += cw
            p.setPen(QPen(EDGE, 1))
            p.drawLine(x, 0, x, self.height())
        for r in range(rows):
            y = self.HEAD + r * self.ROW
            self.text(p, QRectF(0, y, self.SIDE, self.ROW), str(r + 1), 13, SOFT, False, Qt.AlignmentFlag.AlignCenter)
            p.setPen(QPen(EDGE, 1))
            p.drawLine(0, y, w, y)


class Doc(Prop):
    """Dokument jako ve Wordu: bílá stránka s formátovaným textem (HTML), nahoře jméno souboru."""
    size_ = (620, 430)

    def __init__(self, name, html, icon='word', zoom=15):
        self.title = name
        super().__init__()
        self.icon, self.scroll = icon, 0
        self.page = QTextDocument(self)
        self.page.setDefaultFont(self.font_(zoom))
        self.page.setDocumentMargin(0)
        self.set_html(html)

    def set_html(self, html):
        self.html = html
        self.page.setHtml(html)
        self.update()

    def draw(self, p):
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor('#dfe3ea'))
        p.fillRect(QRect(0, 0, w, 34), PALE)
        pict.draw(p, self.icon, 10, 6, 22, INK, SEND)
        self.text(p, QRectF(40, 0, w - 50, 34), self.title, 14, INK, True)
        side = 26
        sheet = QRectF(side, 46, w - 2 * side, h)
        p.fillRect(sheet.translated(3, 4), QColor(0, 0, 0, 40))
        p.fillRect(sheet, QColor('#ffffff'))
        room = QRectF(sheet.x() + 34, sheet.y() + 24, sheet.width() - 68, h - sheet.y() - 24)
        self.page.setTextWidth(room.width())
        p.save()
        p.setClipRect(room)
        p.translate(room.x(), room.y() - self.scroll)
        self.page.drawContents(p)
        p.restore()
