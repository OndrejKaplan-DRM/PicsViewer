"""Velikost oken podle obrazovky: okno se vejde i na notebook 1366 × 768 nebo na Full HD se zvětšením 150 %.

Dřív měla velká okna pevnou výchozí velikost. Na malé obrazovce zůstala tlačítka dole za hlavním panelem Windows a okno
nešlo ani zmenšit, protože nebyl vidět jeho okraj. Co se na výšku nevejde ani tak, patří do Scrolled.
"""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy

FRAME = (16, 40)        # rám a titulek, které k velikosti okna přidá Windows
WORK = (1280, 820)      # okno na celou práci: hlavní, Výkres, Staré fotky, Čtení textu, Porovnání


def room(win):
    """(šířka, výška) největšího okna, které se vejde na obrazovku vedle hlavního panelu Windows."""
    at = (win.parentWidget() or win).window()
    a = (at.screen() or QGuiApplication.primaryScreen()).availableGeometry()
    return a.width() - FRAME[0], a.height() - FRAME[1]


def fit(win, w, h):
    """Výchozí velikost okna; když je obrazovka menší, zmenší se podle ní."""
    most = room(win)
    win.resize(min(w, most[0]), min(h, most[1]))


class Scrolled(QScrollArea):
    """Obsah vysokého okna: na velké obrazovce je vidět celý, na malé se posouvá. Tlačítka okna patří mimo něj."""

    def __init__(self, widget):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setWidget(widget)

    def sizeHint(self):
        return self.widget().sizeHint()

    def minimumSizeHint(self):
        """Do šířky se neposouvá, do výšky stačí kousek."""
        w = self.widget().minimumSizeHint().width() + self.verticalScrollBar().sizeHint().width()
        return QSize(w, min(200, self.widget().minimumSizeHint().height()))


class PathLabel(QLabel):
    """Cesta v okně: dlouhá se zkrátí uprostřed a okno neroztáhne, celá je v bublině."""

    def __init__(self, lead, path):
        super().__init__()
        self.lead, self.path = lead, path
        self.setToolTip(path)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def say(self, lead, path):
        """Jiná cesta ve stejném okně."""
        self.lead, self.path = lead, path
        self.setToolTip(path)
        self._fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def _fit(self):
        fm = self.fontMetrics()
        left = self.width() - fm.horizontalAdvance(self.lead) - 4
        self.setText(self.lead + fm.elidedText(self.path, Qt.TextElideMode.ElideMiddle, max(0, left)))
