"""Dokovatelné panely: složky, oblíbené, náhled, informace; lišta funkčních kláves a stavový řádek."""
import os

from PySide6.QtCore import QDir, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QFileSystemModel, QHBoxLayout, QHeaderView, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QToolButton, QTreeView, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ..core import meta
from . import icons
from .imageview import ImageView


class FolderTree(QTreeView):
    path_activated = Signal(str)

    def __init__(self, show_hidden=False, parent=None):
        super().__init__(parent)
        self.fs = QFileSystemModel(self)
        self.fs.setRootPath('')
        self.set_hidden(show_hidden)
        self.fs.setReadOnly(True)
        self.setModel(self.fs)
        for c in (1, 2, 3):
            self.hideColumn(c)
        self.setHeaderHidden(True)
        self.setAnimated(False)
        self.setIndentation(14)
        self.setUniformRowHeights(True)
        self._syncing = False
        self.selectionModel().currentChanged.connect(self._changed)

    def set_hidden(self, on):
        f = QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives
        if on:
            f |= QDir.Filter.Hidden | QDir.Filter.System
        self.fs.setFilter(f)

    def _changed(self, cur, _prev):
        if self._syncing or not cur.isValid():
            return
        path = self.fs.filePath(cur)
        if path:
            self.path_activated.emit(os.path.normpath(path))

    def set_path(self, path):
        if not path or not os.path.isdir(path):
            return
        ix = self.fs.index(path)
        if not ix.isValid():
            return
        self._syncing = True
        try:
            self.setCurrentIndex(ix)
            self.scrollTo(ix)
            self.expand(ix)
        finally:
            self._syncing = False


class FavoritesPanel(QWidget):
    navigate = Signal(str)
    changed = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self.list = QListWidget()
        self.list.itemActivated.connect(lambda it: self.navigate.emit(it.data(Qt.ItemDataRole.UserRole)))
        lay.addWidget(self.list)
        row = QHBoxLayout()
        row.setSpacing(1)
        self.btns = {}
        for key, text, tip in (('add', '+', 'Přidat aktuální složku'), ('del', '−', 'Odebrat'),
                               ('up', '▲', 'Posunout nahoru'), ('down', '▼', 'Posunout dolů')):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            row.addWidget(b)
            self.btns[key] = b
        row.addStretch()
        lay.addLayout(row)
        self.btns['del'].clicked.connect(self._remove)
        self.btns['up'].clicked.connect(lambda: self._move(-1))
        self.btns['down'].clicked.connect(lambda: self._move(1))

    def set_items(self, favs):
        self.list.clear()
        for i, (name, path) in enumerate(favs):
            it = QListWidgetItem(icons.icon('star'), f'{name}' + (f'   (Ctrl+{i + 1})' if i < 9 else ''))
            it.setData(Qt.ItemDataRole.UserRole, path)
            it.setData(Qt.ItemDataRole.UserRole + 1, name)
            it.setToolTip(path)
            self.list.addItem(it)

    def items(self):
        return [(self.list.item(i).data(Qt.ItemDataRole.UserRole + 1), self.list.item(i).data(Qt.ItemDataRole.UserRole))
                for i in range(self.list.count())]

    def _remove(self):
        r = self.list.currentRow()
        if r >= 0:
            favs = self.items()
            favs.pop(r)
            self.set_items(favs)
            self.changed.emit(favs)

    def _move(self, d):
        r = self.list.currentRow()
        favs = self.items()
        if 0 <= r < len(favs) and 0 <= r + d < len(favs):
            favs[r], favs[r + d] = favs[r + d], favs[r]
            self.set_items(favs)
            self.list.setCurrentRow(r + d)
            self.changed.emit(favs)


class PreviewPanel(QWidget):
    def __init__(self, keymap, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = ImageView(keymap, self)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.view.wheel_mode = 'zoom'
        self.view.bg = QColor('#808080')
        lay.addWidget(self.view)
        self.vpath = None

    def sizeHint(self):
        return QSize(260, 220)

    def show_result(self, r):
        self.vpath = r.entry.vpath
        if r.error:
            self.view.set_image(None)
            self.view.set_message(r.error[:120])
        else:
            self.view.set_image(r.qimg, r.fit)

    def clear(self, text=''):
        self.vpath = None
        self.view.set_image(None)
        self.view.set_message(text)


class InfoPanel(QTreeWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(2)
        self.setHeaderLabels(['Vlastnost', 'Hodnota'])
        self.setRootIsDecorated(True)
        self.setUniformRowHeights(True)
        self.setAlternatingRowColors(True)
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setStretchLastSection(True)
        self.setWordWrap(False)
        self.collapsed_sections = {'Všechny značky EXIF', 'Formát', 'Další metadata'}
        self.itemCollapsed.connect(lambda it: self.collapsed_sections.add(it.text(0)))
        self.itemExpanded.connect(lambda it: self.collapsed_sections.discard(it.text(0)))
        self.sections = []

    def show_sections(self, sections):
        self.sections = sections
        self.clear()
        f = self.font()
        f.setBold(True)
        for name, rows in sections:
            top = QTreeWidgetItem([name, ''])
            top.setFont(0, f)
            top.setFirstColumnSpanned(True)
            for k, v in rows:
                it = QTreeWidgetItem([k, str(v)])
                it.setToolTip(1, str(v))
                if k == 'Verdikt' and ('Vytvořeno' in str(v) or 'Upraveno' in str(v)):
                    it.setFont(1, f)
                    it.setForeground(1, QColor('#7b1fa2'))
                top.addChild(it)
            self.addTopLevelItem(top)
            top.setExpanded(name not in self.collapsed_sections)

    def text(self):
        return meta.as_text(self.sections)

    def contextMenuEvent(self, ev):
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        it = self.currentItem()
        if it is not None and it.parent() is not None:
            m.addAction('Kopírovat hodnotu', lambda: QApplication.clipboard().setText(it.text(1)))
            if it.text(1).startswith('http'):
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                m.addAction('Otevřít odkaz', lambda: QDesktopServices.openUrl(QUrl(it.text(1))))
        m.addAction('Kopírovat vše', lambda: QApplication.clipboard().setText(self.text()))
        m.exec(ev.globalPos())


class FKeyBar(QWidget):
    triggered = Signal(str)

    def __init__(self, fkeys, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(1)
        for key, aid, label in fkeys:
            b = QPushButton(f'{key} {label}')
            b.setObjectName('fkey')
            b.setProperty('aid', aid)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, a=aid: self.triggered.emit(a))
            lay.addWidget(b, 1)


class StatusBarLabels:
    KEYS = ['pos', 'name', 'dims', 'size', 'zoom', 'page', 'kind', 'pixel', 'sel', 'ms']

    def __init__(self, statusbar):
        self.labels = {}
        for k in self.KEYS:
            lab = QLabel()
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse if k == 'kind' else
                                        Qt.TextInteractionFlag.TextSelectableByMouse)
            statusbar.addPermanentWidget(lab, 2 if k in ('name', 'sel') else 0)
            self.labels[k] = lab

    def set(self, **kw):
        for k, v in kw.items():
            lab = self.labels.get(k)
            if lab is not None:
                lab.setText(v or '')
                lab.setVisible(bool(v))

    def clear(self, *keys):
        for k in keys or self.KEYS:
            self.set(**{k: ''})
