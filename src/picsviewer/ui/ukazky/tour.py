"""Ukázky: krátké animované předvedení funkcí ve vlastním okně nad cvičnými obrázky.

Okno ukázky má dočasnou domovskou složku (nastavení, zálohy, deník), takže se nemění nic z uživatelových souborů
ani nastavení. Po poslední ukázce si jde funkce v tomtéž okně hned vyzkoušet.
"""
import os
import random
import shutil

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from ...core import activity
from ...core.fotopamet import FOLDER as MEMORY
from ...paths import Paths
from ...settings import SCHEMA, Settings
from .. import icons
from ..mainwin import MainWindow
from ..winsize import WORK, fit
from . import tourtips
from .demo import Practice
from .tourstage import Player, Stage

KEEP = ('ui.theme', 'ui.font', 'ui.font_size', 'ui.fkey_bar', 'files.sevenzip', 'files.ocrboy')


class Chooser(QDialog):
    """Výběr tématu. `topic` = klíč tématu nebo 'mix'."""

    def __init__(self, parent):
        super().__init__(parent)
        self.topic = None
        self.setWindowTitle('Ukázky – co program umí')
        fit(self, 560, 520)
        lay = QVBoxLayout(self)
        intro = QLabel('Každá ukázka trvá asi minutu. Běží ve vlastním okně nad cvičnými obrázky, '
                       'takže se vašich souborů ani nastavení nedotkne.')
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.list = QListWidget()
        self.list.setIconSize(QSize(28, 28))
        self.list.setSpacing(2)
        for key, name, what, icon, tips in tourtips.TOPICS:
            it = QListWidgetItem(icons.icon(icon), f'{name}\n{what}  ({len(tips)} tipů)')
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.list.addItem(it)
        self.list.setCurrentRow(0)
        self.list.itemActivated.connect(lambda it: self._go(it.data(Qt.ItemDataRole.UserRole)))
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        play, mix, close = QPushButton('Přehrát'), QPushButton('Namíchat náhodně z celého programu'), QPushButton('Zavřít')
        play.setDefault(True)
        play.clicked.connect(lambda: self._go(self.list.currentItem().data(Qt.ItemDataRole.UserRole)))
        mix.clicked.connect(lambda: self._go('mix'))
        close.clicked.connect(self.reject)
        row.addWidget(play)
        row.addWidget(mix)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)

    def _go(self, topic):
        self.topic = topic
        self.accept()


class DemoWindow(MainWindow):
    """Hlavní okno nad cvičnou složkou; po zavření po sobě smaže vše."""

    def __init__(self, owner, root):
        self.practice = Practice(root)
        paths = Paths(os.path.join(root, 'program'))
        settings = Settings(paths.ini)
        for key in SCHEMA:
            if key in KEEP:
                settings.set(key, owner.s.get(key))
        settings.set('files.confirm_delete', False)
        self.root, self.real_log, self.owner_paths = root, activity.get(), owner.paths
        self.stage = self.player = None
        activity.install(activity.Activity(paths.denik, paths.archive))
        super().__init__(paths, settings, start=self.practice.folder)
        self.setWindowTitle('PicsViewer – ukázka na cvičných obrázcích')
        self.setAcceptDrops(False)

    def restore_demo(self):
        """Vrátí okno i cvičné soubory do výchozího stavu (po každém tipu)."""
        self.s.set('ui.toolbar_pins', '')
        self.s.set('view.keep_zoom', False)
        self.qa['keep_zoom'].setChecked(False)
        self.filter_edit.clear()
        self._filter_timer.stop()
        self.tag_filter.setCurrentIndex(0)
        self.set_view_mode('thumbs')
        for d in (self.d_tree, self.d_favs):
            d.hide()
        for d in (self.d_preview, self.d_info):
            d.show()
        self.d_info.raise_()
        shutil.rmtree(self.paths.backup / MEMORY, ignore_errors=True)         # staré fotky začnou hledáním, ne rámečky z minulého tipu
        if self.practice.restore() or self.cwd != self.practice.folder:
            self.browser.model.meta.clear()
        self.sort_by('name', False)
        self.navigate(self.practice.folder, history=False)
        from .. import toolbars
        toolbars.fill(self)

    def play(self, topic, rng=random):
        self.stage = Stage(self, self.practice)
        self.player = Player(self.stage, tourtips.pick(topic, rng))
        self.player.finished.connect(self._after)
        self.restore_demo()
        self.player.start()

    def _after(self):
        self.stage.hide()
        self.stage.deleteLater()
        self.stage = self.player = None
        if self.isVisible():
            self.end_card()

    def end_card(self):
        """Co dál: další ukázka, vyzkoušet si to na cvičných obrázcích, nebo zavřít."""
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(QMessageBox.Icon.NoIcon, 'Ukázka skončila',
                          'Funkce si jde v tomto okně hned vyzkoušet. Obrázky jsou cvičné, nic se nemůže pokazit.', parent=self)
        more = box.addButton('Další ukázka…', QMessageBox.ButtonRole.ActionRole)
        box.addButton('Vyzkoušet', QMessageBox.ButtonRole.AcceptRole)
        end = box.addButton('Zavřít', QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is more:
            c = Chooser(self)
            if c.exec():
                self.play(c.topic)
        elif box.clickedButton() is end:
            self.close()

    def closeEvent(self, ev):
        if self.player is not None:
            self.player.finished.disconnect(self._after)
            self.player.stop()
        self.viewer.discard_edits()
        super().closeEvent(ev)
        if ev.isAccepted():
            activity.install(self.real_log)
            self.owner_paths.free_temp(self.root)


def show(win, topic=None):
    """Otevře výběr (nebo rovnou téma) a přehraje ukázku v novém okně. Vrátí okno ukázky, nebo None."""
    if topic is None:
        c = Chooser(win)
        if not c.exec():
            return None
        topic = c.topic
    root = win.paths.temp_dir('ukazka')
    demo = DemoWindow(win, root)
    demo.setWindowModality(Qt.WindowModality.ApplicationModal)     # hlavní okno zatím čeká, nic se neplete
    demo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    demo.resize(min(WORK[0], win.width()), min(WORK[1], win.height()))
    demo.move(win.pos())
    demo.show()
    demo.play(topic)
    win.demo = demo
    return demo
