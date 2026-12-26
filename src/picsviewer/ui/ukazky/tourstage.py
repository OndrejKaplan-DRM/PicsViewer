"""Jeviště ukázek: průhledná vrstva nad oknem s ukazatelem, který jede ke skutečným tlačítkům, a bublinou s textem.

Tip je generátor `def tip(s)`; každé `yield` vrací dobu v sekundách, po kterou má jeviště počkat. Pomocníci jeviště
(`say`, `point`, `click`, `keys`, `drag`, `open`, `embed`…) tu dobu sami vracejí. Po tipu vždy proběhne `reset()`.
"""
import math

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget)

from ...actions import BY_ID
from ...core import activity

ARROW = [(0, 0), (0, 20), (5, 15.5), (8.5, 23), (12, 21.5), (8.6, 14.2), (15, 14)]
FRAME_MS = 16
KEYCAP = {'Right': '→', 'Left': '←', 'Return': 'Enter', 'Space': 'Mezerník', 'Del': 'Delete', '*': '* (na číslicích)'}


def reading_time(text):
    """Jak dlouho nechat text na obrazovce (s): krátký 2,4 s, dvě věty kolem 6 s."""
    return max(2.4, 1.0 + len(text) * 0.05)


class Bubble(QFrame):
    """Bublina s textem a ovládáním. Barvy jako bublinová nápověda Windows, ať nepůsobí cize."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName('tourbubble')
        self.setStyleSheet('QFrame#tourbubble { background: #ffffe1; border: 2px solid #0a246a; border-radius: 6px; }'
                           'QLabel { color: #000; background: transparent; }'
                           'QLabel#kb { background: #ffffff; border: 1px solid #808080; border-bottom-width: 3px; border-radius: 4px;'
                           ' padding: 2px 8px; font-weight: bold; }')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        head = QHBoxLayout()
        self.title, self.count = QLabel(), QLabel()
        f = QFont(self.font())
        f.setPointSizeF(f.pointSizeF() + 3)
        f.setBold(True)
        self.title.setFont(f)
        self.kb = QLabel()
        self.kb.setObjectName('kb')
        head.addWidget(self.title)
        head.addWidget(self.kb)
        head.addStretch(1)
        head.addWidget(self.count)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setMinimumHeight(38)
        self.text.setAlignment(Qt.AlignmentFlag.AlignTop)
        f2 = QFont(self.font())
        f2.setPointSizeF(f2.pointSizeF() + 1.6)
        self.text.setFont(f2)
        self.path = QLabel()
        self.path.setStyleSheet('color: #555')
        foot = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.setStyleSheet('QProgressBar { background: #ddd8b8; border: none; } QProgressBar::chunk { background: #0a246a; }')
        self.b_prev, self.b_pause, self.b_next, self.b_end = (QPushButton(t) for t in
                                                             ('◀ Zpět', 'Pauza', 'Další ▶', 'Konec'))
        foot.addWidget(self.path, 1)
        foot.addWidget(self.bar, 1)
        for b in (self.b_prev, self.b_pause, self.b_next, self.b_end):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            foot.addWidget(b)
        lay.addLayout(head)
        lay.addWidget(self.text)
        lay.addLayout(foot)
        self.keys('')

    def keys(self, text):
        self.kb.setText(text)
        self.kb.setVisible(bool(text))


class Box(QFrame):
    """Rám vloženého okna: díl okna ukázky, ale nikdy menší než jeho obsah, jinak by se prvky kreslily přes sebe."""

    def __init__(self, win, w, h):
        super().__init__(win)
        self.win, self.part, self.dialog = win, (w, h), None
        self.setFrameShape(QFrame.Shape.WinPanel)
        self.setFrameShadow(QFrame.Shadow.Raised)
        self.setAutoFillBackground(True)

    def fit(self):
        least, ww, wh = self.minimumSizeHint(), self.win.width(), self.win.height()
        w, h = min(ww - 4, max(int(ww * self.part[0]), least.width())), min(wh - 4, max(int(wh * self.part[1]), least.height()))
        self.setGeometry((ww - w) // 2, min(62, wh - h - 2), w, h)

    def event(self, ev):
        if ev.type() == QEvent.Type.LayoutRequest:               # obsah přibyl, třeba když program našel fotky
            self.fit()
        return super().event(ev)


class Stage(QWidget):
    def __init__(self, win, practice):
        super().__init__(win)
        self.win, self.practice = win, practice
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.pos_ = QPointF(win.width() / 2, win.height() / 2)
        self.a, self.b, self.t, self.dur, self.during = self.pos_, self.pos_, 1.0, 1.0, None
        self.ring = 0.0                 # klepnutí: 1 → 0
        self.mark = None                # rámeček cíle
        self.frames = []                # [(QRect v okně, barva)] – barevné značky (čtení textu)
        self.box = None                 # vložené okno (dialog)
        self.bubble = Bubble(self)
        self.anim = QTimer(self, interval=FRAME_MS, timeout=self._frame)
        self.speed = 1.0
        win.installEventFilter(self)
        self._fit()
        self.show()
        self.raise_()

    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QEvent.Type.Resize:
            self._fit()
        return False

    def _fit(self):
        self.setGeometry(self.win.rect())
        self._place_bubble()

    def _place_bubble(self, avoid=None):
        w = min(720, self.width() - 60)
        self.bubble.setFixedWidth(w)
        h = self.bubble.heightForWidth(w) if self.bubble.hasHeightForWidth() else self.bubble.sizeHint().height()
        self.bubble.resize(w, max(h, self.bubble.sizeHint().height()))
        x = (self.width() - w) // 2
        low = self.height() - self.bubble.height() - 64
        r = QRect(x, low, w, self.bubble.height())
        if avoid is not None and r.adjusted(-10, -20, 10, 20).intersects(avoid):
            low = 110
        self.bubble.move(x, low)

    # ---------- co smí tip ----------
    def say(self, text, keys=None):
        self.bubble.text.setText(text)
        if keys is not None:
            self.bubble.keys(keys)
        self._place_bubble(self.mark)
        self.raise_()
        return reading_time(text)

    def rect(self, target):
        """Obdélník cíle v souřadnicích okna: akce (panel, F-klávesy, jinak její menu), soubor, prvek, bod obrázku."""
        w = self.win
        if isinstance(target, QRect):
            return target
        if isinstance(target, QWidget):
            return QRect(target.mapTo(w, QPoint(0, 0)) if w.isAncestorOf(target) else QPoint(0, 0), target.size())
        kind, _, rest = target.partition(':')
        if kind == 'file':
            view = w.browser.view()
            row = w.browser.model.row_of(self.practice.path(rest))
            r = view.visualRect(w.browser.model.index(max(0, row), 0))
            return QRect(view.viewport().mapTo(w, r.topLeft()), r.size())
        if kind == 'img':
            x, y = (float(v) for v in rest.split(','))
            r = w.viewer.view.image_rect()
            p = w.viewer.view.mapTo(w, QPoint(int(r.x() + r.width() * x), int(r.y() + r.height() * y)))
            return QRect(p.x() - 16, p.y() - 16, 32, 32)
        if kind == 'menu':
            return self._menu_rect(rest)
        button = w.tb_main.widgetForAction(w.qa[target])
        if button is not None and button.isVisible():
            return self.rect(button)
        key = next((b for b in w.fkeybar.findChildren(QPushButton) if b.isVisible() and b.property('aid') == target), None)
        return self.rect(key) if key is not None else self._menu_rect(BY_ID[target].menu.split('/')[0])

    def _menu_rect(self, name):
        mb = self.win.menuBar()
        act = self.win.menus[name].menuAction()
        r = mb.actionGeometry(act)
        return QRect(mb.mapTo(self.win, r.topLeft()), r.size())

    def point(self, target):
        """Ukazatel dojede na cíl a orámuje ho; u funkce z menu se ukáže i cesta k ní."""
        r = self.rect(target)
        self.mark = r.adjusted(-3, -3, 3, 3)
        self.bubble.path.setText('')
        if isinstance(target, str) and target in BY_ID:
            a = BY_ID[target]
            self.bubble.path.setText(f'{a.menu.replace("/", " › ")} › {a.label.rstrip("…")}')
            key = min(self.win.keymap.display(target).split(', '), key=len)
            self.bubble.keys(KEYCAP.get(key, key))
        self._place_bubble(self.mark)
        return self._go(QPointF(r.center()))

    def _go(self, to, dur=0.75, during=None):
        self.a, self.b, self.t, self.dur, self.during = QPointF(self.pos_), QPointF(to), 0.0, dur / self.speed, during
        self.anim.start()
        self.raise_()               # otevřený panel se umí vysunout nad jeviště
        self.update()
        return dur + 0.1

    def click(self):
        self.ring = 1.0
        self.anim.start()
        return 0.35

    def drag(self, start, end, fn):
        """Tažení po obrázku: `fn(x, y)` dostává průběžný bod v poměrných souřadnicích obrázku."""
        self.mark = None
        a, b = (QPointF(self.rect(f'img:{x},{y}').center()) for x, y in (start, end))
        self.pos_ = a
        return self._go(b, 1.2, lambda t: fn(start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t))

    def do(self, aid):
        self.win.do(aid)
        self.raise_()
        return 0.7

    def open(self, name):
        """Otevře cvičný obrázek v prohlížeči."""
        w = self.win
        w.browser.select_vpath(self.practice.path(name))
        w.enter_viewer(w.browser.current_entry())
        w.viewer.ready(4)
        self.mark = None
        self.raise_()
        return 0.6

    def select(self, *names):
        for i, n in enumerate(names):
            self.win.browser.select_vpath(self.practice.path(n), clear=i == 0)
        return 0.4

    def embed(self, dialog, w=.8, h=.74):
        """Vloží skutečné okno programu do jeviště (bez cizího okna navrch) a vrátí dobu na rozkoukání."""
        self.unembed()
        self.box = Box(self.win, w, h)
        lay = QVBoxLayout(self.box)
        lay.setContentsMargins(3, 3, 3, 3)
        title = QLabel(dialog.windowTitle())
        title.setObjectName('paneltitle')
        dialog.setParent(self.box, Qt.WindowType.Widget)
        lay.addWidget(title)
        lay.addWidget(dialog, 1)
        self.box.dialog = dialog
        self.box.fit()
        dialog.show()
        self.box.show()
        self.raise_()
        self.mark = None
        self._place_bubble()
        return 0.8

    def unembed(self):
        if self.box is not None:
            self.box.dialog.reject()
            self.box.hide()
            self.box.deleteLater()
            self.box = None

    def lines(self, rects, color):
        """Barevné rámečky na obrázku (poměrné souřadnice x, y, š, v)."""
        r = self.win.viewer.view.image_rect()
        o = self.win.viewer.view.mapTo(self.win, QPoint(0, 0))
        for x, y, w, h in rects:
            self.frames.append((QRect(int(o.x() + r.x() + x * r.width()), int(o.y() + r.y() + y * r.height()),
                                      int(w * r.width()), int(h * r.height())), QColor(color)))
        self.update()
        return 0.35

    def reset(self):
        """Uklidí po tipu: zavře vložené okno, zahodí úpravy, vrátí seznam, nastavení i cvičné soubory."""
        w = self.win
        self.unembed()
        self.mark, self.frames, self.ring = None, [], 0.0
        self.bubble.keys('')
        self.bubble.path.setText('')
        self.bubble.text.setText('')            # nový nadpis se nesmí ukázat nad větou z minulého tipu
        w.viewer.view._loupe = False
        w.viewer.discard_edits()
        if w.mode == 'viewer':
            w.back_to_list()
        w.restore_demo()
        self.raise_()
        self.update()

    # ---------- kreslení ----------
    def _frame(self):
        old = QRectF(self.pos_.x() - 40, self.pos_.y() - 40, 90, 90)
        if self.t < 1:
            self.t = min(1.0, self.t + FRAME_MS / 1000 / max(self.dur, .001))
            k = self.t * self.t * (3 - 2 * self.t)
            self.pos_ = self.a + (self.b - self.a) * k
            if self.during:
                self.during(k)
        if self.ring > 0:
            self.ring = max(0.0, self.ring - FRAME_MS / 420 * self.speed)
        if self.t >= 1 and self.ring <= 0:
            self.anim.stop()
        self.update(old.united(QRectF(self.pos_.x() - 40, self.pos_.y() - 40, 90, 90)).toAlignedRect())
        if self.mark:
            self.update(self.mark.adjusted(-6, -6, 6, 6))

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for r, c in self.frames:
            p.setPen(QPen(c, 2))
            p.setBrush(QColor(c.red(), c.green(), c.blue(), 45))
            p.drawRect(r)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.mark:
            p.setPen(QPen(QColor('#d01818'), 3))
            p.drawRoundedRect(self.mark, 4, 4)
        if self.ring > 0:
            r = 6 + 24 * math.sqrt(1 - self.ring)
            p.setPen(QPen(QColor(208, 24, 24, int(255 * self.ring)), 4))
            p.drawEllipse(self.pos_, r, r)
        p.translate(self.pos_)
        p.scale(1.35, 1.35)
        p.setPen(QPen(QColor('#000000'), 1.4))
        p.setBrush(QColor('#ffffff'))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ARROW]))
        p.end()


class Player(QObject):
    """Přehrává tipy za sebou. Klepnutí nebo mezerník = pauza, šipky = další a předchozí tip, Esc = konec."""
    finished = Signal()

    def __init__(self, stage, tips, speed=1.0):
        super().__init__(stage)
        self.stage, self.tips, self.speed = stage, list(tips), speed
        stage.speed = speed
        self.i, self.gen, self.paused, self.left = -1, None, False, 0
        self.strict = False             # testy: chybu tipu nezamlčet
        self.timer = QTimer(self, singleShot=True, timeout=self._step)
        b = stage.bubble
        b.b_prev.clicked.connect(lambda: self.go(max(0, self.i - 1)))
        b.b_next.clicked.connect(lambda: self.go(self.i + 1))
        b.b_pause.clicked.connect(self.toggle_pause)
        b.b_end.clicked.connect(self.stop)
        b.bar.setRange(0, len(self.tips))
        stage.mousePressEvent = lambda _ev: self.toggle_pause()
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, ev):
        """Klávesy během ukázky patří ukázce, jinak by spouštěly funkce okna."""
        if ev.type() not in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) or not isinstance(obj, QObject):
            return False
        if not (isinstance(obj, QWidget) and obj.window() is self.stage.win) or self.i < 0:
            return False
        if ev.type() == QEvent.Type.ShortcutOverride:
            ev.accept()
            return True
        k = ev.key()
        if k == Qt.Key.Key_Escape:
            self.stop()
        elif k == Qt.Key.Key_Space:
            self.toggle_pause()
        elif k in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.go(self.i + 1)
        elif k == Qt.Key.Key_Left:
            self.go(max(0, self.i - 1))
        return True

    def start(self):
        self.go(0)

    def go(self, i):
        self.timer.stop()
        self._close()
        if self.paused:
            self.toggle_pause()
        if i >= len(self.tips):
            self.stop()
            return
        self.i = i
        title, fn = self.tips[i]
        b = self.stage.bubble
        b.title.setText(title)
        b.count.setText(f'{i + 1} / {len(self.tips)}')
        b.bar.setValue(i + 1)
        self.gen = fn(self.stage)
        self._step()

    def _step(self):
        if self.gen is None:            # tip dohrál a chvíle na rozkoukání uplynula
            self.go(self.i + 1)
            return
        try:
            wait = next(self.gen)
        except StopIteration:
            self.gen, wait = None, 0.5
        except Exception as ex:   # noqa: BLE001 – ukázka se kvůli jednomu tipu nesmí zastavit
            if self.strict:
                raise
            activity.get().log('chyba', f'Ukázka „{self.tips[self.i][0]}“: {ex}')
            self.go(self.i + 1)
            return
        self.timer.start(max(1, int(wait * 1000 / self.speed)))

    def _close(self):
        if self.gen is not None:
            self.gen.close()
            self.gen = None
        self.stage.reset()

    def toggle_pause(self):
        self.paused = not self.paused
        self.stage.bubble.b_pause.setText('Pokračovat' if self.paused else 'Pauza')
        if self.paused:
            self.left = self.timer.remainingTime()
            self.timer.stop()
        else:
            self.timer.start(max(1, self.left))

    def stop(self):
        if self.i < 0:
            return
        self.i = -1
        self.timer.stop()
        QApplication.instance().removeEventFilter(self)
        self._close()
        self.finished.emit()
