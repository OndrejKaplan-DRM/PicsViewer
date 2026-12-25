"""Skutečná myš v ukázkách: klik a tažení nad plátnem (`ZoomView`), ukazatel jeviště jede s ní. A psaní do políčka."""
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

LEFT, NONE = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton


def need(ok, what):
    """Ukázka má předvést skutečný výsledek; když se nepovedl, přehrávač tip přeskočí a zapíše proč."""
    if not ok:
        raise RuntimeError(what)


def spot(s, c, x, y, half=1):
    """Místo na plátně jako obdélník v okně ukázky."""
    p = c.mapTo(s.win, c.to_view(x, y).toPoint())
    return QRect(p - QPoint(half, half), p + QPoint(half, half))


def mouse(c, kind, x, y):
    p, b = c.to_view(x, y), NONE if kind == QEvent.Type.MouseMove else LEFT
    down = LEFT if kind != QEvent.Type.MouseButtonRelease else NONE
    QApplication.sendEvent(c, QMouseEvent(kind, p, QPointF(c.mapToGlobal(p)), b, down, Qt.KeyboardModifier.NoModifier))


def press(s, c, x, y):
    """Klik na plátno."""
    yield s.point(spot(s, c, x, y, 6))
    mouse(c, QEvent.Type.MouseButtonPress, x, y)
    mouse(c, QEvent.Type.MouseButtonRelease, x, y)
    yield s.click()


def drag(s, c, a, b):
    """Tažení na plátně z bodu do bodu; ukazatel jeviště jede s myší."""
    yield s.point(spot(s, c, *a, 6))
    mouse(c, QEvent.Type.MouseButtonPress, *a)
    yield s.click()
    s.mark = None
    at = lambda k: (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)      # noqa: E731
    yield s._go(QPointF(spot(s, c, *b).center()), 1.4, lambda k: mouse(c, QEvent.Type.MouseMove, *at(k)))
    s.during = None
    mouse(c, QEvent.Type.MouseMove, *b)
    mouse(c, QEvent.Type.MouseButtonRelease, *b)
    yield .5


def write(line, text):
    """Psaní do políčka po písmenech. Ne stisky kláves: ty během ukázky patří přehrávači (mezerník je pauza)."""
    line.clear()
    for ch in text:
        line.insert(ch)
        yield .07
    yield .5
