"""Okna programu uvnitř okna tutoriálu: po dobu dílu se dialogy, hlášky, nabídky i výběr souboru otevírají v jevišti.

Program se nemění: volá dál `dialog.exec()` nebo `QMessageBox.question()`. `Takeover` tyto metody po dobu dílu nahradí
vložením do rámečku (`Box`) s vnořenou smyčkou, takže okno nikdy nevyskočí jinam a ukazatel jeviště je pořád navrchu.
Místo výběru souboru z Windows se ukáže cvičný (`PickFile`), který nabízí jen cvičné soubory. Po dílu `restore()` vrátí
vše zpátky. Společné jádro tutoriálů (viz pict.py).
"""
import fnmatch
import os
import re
import weakref

from PySide6.QtCore import QEvent, QEventLoop, QObject, QRect, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QColorDialog, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QMessageBox, QPushButton, QStyle, QVBoxLayout, QWidget)
from shiboken6 import isValid

TITLE = 26


class Box(QFrame):
    """Rám vloženého okna s titulkem. Nikdy není menší než obsah, jinak by se prvky kreslily přes sebe."""
    closed = Signal()

    def __init__(self, stage, widget, title='', part=None, at='center'):
        super().__init__(stage.win)
        self.stage, self.widget, self.part, self.at, self.done = stage, widget, part, at, False
        self.title = title or widget.windowTitle()
        self.old = QObject.parent(widget), widget.windowFlags(), widget.testAttribute(Qt.WidgetAttribute.WA_Moved)
        self.setObjectName('tutorialbox')
        self.setAutoFillBackground(True)
        widget.ensurePolished()
        self.want = widget.size() if widget.testAttribute(Qt.WidgetAttribute.WA_Resized) else widget.sizeHint()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(3, TITLE + 2, 3, 3)
        widget.setParent(self, Qt.WindowType.Widget)
        widget.setAttribute(Qt.WidgetAttribute.WA_Moved, True)      # dialog se při zobrazení sám nestředí
        lay.addWidget(widget)
        self.fit()
        QWidget.show(widget)
        self.show()
        lay.activate()
        widget.installEventFilter(self)
        self.hushed = []
        if isinstance(widget, QDialog):
            widget.finished.connect(self._close)
            self._hush()

    def cross(self):
        """Křížek v titulku (obdélník v souřadnicích hlavního okna)."""
        return QRect(self.x() + self.width() - 29, self.y() + 4, 24, TITLE - 5)

    def fit(self):
        area, least = self.stage.area(), self.minimumSizeHint()
        extra = QSize(6, TITLE + 5)
        want = self.want + extra
        if self.part:
            want = QSize(round(area.width() * self.part[0]), round(area.height() * self.part[1]))
        limit = QSize(area.width() - 8, area.height() - 8)
        w, h = max(want.width(), least.width()), max(want.height(), least.height())
        w, h = min(w, max(limit.width(), 200)), min(h, max(limit.height(), 100))
        x = {'left': 12, 'right': area.width() - w - 12}.get(self.at, (area.width() - w) // 2)
        self.setGeometry(max(0, x), max(4, (area.height() - h) * 2 // 5), w, h)

    def event(self, ev):
        if ev.type() == QEvent.Type.LayoutRequest:              # obsahu přibylo, třeba když program něco našel
            self.fit()
        return super().event(ev)

    def eventFilter(self, obj, ev):
        if obj is self.widget and ev.type() == QEvent.Type.Hide and obj.isHidden():
            self._close()
        elif obj is self.widget and ev.type() == QEvent.Type.WindowTitleChange:
            self.title = obj.windowTitle()
            self.update()
        return False

    def _close(self, *_):
        if not self.done:
            self.done = True
            self.closed.emit()

    def _hush(self):
        """Klávesové zkratky pod vloženým oknem zmlknou. Skutečné okno by je mělo pro sebe, vložené je ale částí hlavního
        okna, a stejnou klávesu na dvou místech Qt nedá nikomu („Ambiguous shortcut“)."""
        mine = self.widget
        for kind, context, put in ((QAction, QAction.shortcutContext, QAction.setShortcutContext), (QShortcut, QShortcut.context, QShortcut.setContext)):
            for it in self.stage.win.findChildren(kind):
                if context(it) == Qt.ShortcutContext.WidgetShortcut or kind is QAction and not it.shortcuts():
                    continue
                up = it
                while up is not None and up is not mine:
                    up = QObject.parent(up)
                if up is None:
                    self.hushed.append((put, it, context(it)))
                    put(it, Qt.ShortcutContext.WidgetShortcut)

    def release(self):
        """Vrátí okno programu jeho původnímu rodiči a rámeček zahodí."""
        self._close()
        for put, it, context in self.hushed:
            if isValid(it):
                put(it, context)
        self.hushed = []
        w, (parent, flags, moved) = self.widget, self.old
        if isValid(w):
            w.removeEventFilter(self)
            QWidget.hide(w)
            if parent is not None and not isValid(parent):
                parent = None
            w.setParent(parent, flags)
            w.setAttribute(Qt.WidgetAttribute.WA_Moved, moved)
        self.hide()
        self.deleteLater()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.fillRect(QRect(0, 0, self.width(), TITLE), QColor(30, 47, 86))
        f = p.font()
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor('#ffffff'))
        p.drawText(QRect(10, 0, self.width() - 48, TITLE), Qt.AlignmentFlag.AlignVCenter, self.title)
        p.setPen(QPen(QColor('#ffffff'), 1.6))
        x, y = self.width() - 17, TITLE // 2
        p.drawLine(x - 4, y - 4, x + 4, y + 4)
        p.drawLine(x + 4, y - 4, x - 4, y + 4)
        p.setPen(QPen(QColor(30, 47, 86), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()


class Popup:
    """Místní nabídka, kterou program otevřel přes `menu.exec()` nebo `menu.popup()`."""

    def __init__(self, menu, pos, loop):
        self.menu, self.pos, self.loop, self.action = menu, pos, loop, None

    def choose(self, action):
        self.action = action
        if self.loop is not None:
            self.loop.quit()
        elif action is not None:
            action.trigger()


class PickFile(QDialog):
    """Cvičný výběr souboru nebo složky. Ukazuje jen složku, kterou mu program nabídl."""

    def __init__(self, title, start, filters, mode):
        super().__init__(None)
        self.mode, self.paths = mode, []
        start = start or ''
        folder, name = (start, '') if os.path.isdir(start) else os.path.split(start)
        self.folder = folder
        self.setWindowTitle(title or {'save': 'Uložit jako', 'dir': 'Vybrat složku'}.get(mode, 'Otevřít'))
        self.resize(620, 390)
        lay = QVBoxLayout(self)
        self.where = QLabel()
        self.where.setStyleSheet('font-weight: bold')
        lay.addWidget(self.where)
        self.list = QListWidget()
        self.list.setIconSize(QSize(22, 22))
        self.list.setSpacing(1)
        if mode == 'files':
            self.list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel('Složka:' if mode == 'dir' else 'Název souboru:'))
        self.name = QLineEdit(name)
        row.addWidget(self.name, 1)
        lay.addLayout(row)
        foot = QHBoxLayout()
        kind = (filters or 'Všechny soubory (*)').split(';;')[0]
        foot.addWidget(QLabel('' if mode == 'dir' else kind[:70]), 1)
        self.ok = QPushButton({'save': 'Uložit', 'dir': 'Vybrat složku'}.get(mode, 'Otevřít'))
        self.ok.setDefault(True)
        cancel = QPushButton('Storno')
        self.ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        foot.addWidget(self.ok)
        foot.addWidget(cancel)
        lay.addLayout(foot)
        self.masks = re.findall(r'\*[^\s;)]*', filters or '') or ['*']
        self.fill()
        self.list.itemSelectionChanged.connect(self._chosen)
        self.list.itemDoubleClicked.connect(lambda _it: self.accept())

    def fill(self):
        self.where.setText('›  '.join(p for p in self.folder.replace('\\', '/').split('/')[-2:] if p))
        self.list.clear()
        try:
            names = sorted(os.listdir(self.folder), key=str.lower)
        except OSError:
            names = []
        folders = [n for n in names if os.path.isdir(os.path.join(self.folder, n)) and not n.startswith(('_', '.'))]
        files = [] if self.mode == 'dir' else [n for n in names if os.path.isfile(os.path.join(self.folder, n)) and any(
            fnmatch.fnmatch(n.lower(), m.lower()) for m in self.masks)]
        st = self.style()
        for kind, group in ((QStyle.StandardPixmap.SP_DirIcon, folders), (QStyle.StandardPixmap.SP_FileIcon, files)):
            for n in group:
                self.list.addItem(QListWidgetItem(st.standardIcon(kind), n))

    def _chosen(self):
        names = [it.text() for it in self.list.selectedItems()]
        self.name.setText(names[0] if len(names) == 1 else ' '.join(f'"{n}"' for n in names))

    def accept(self):
        names = [it.text() for it in self.list.selectedItems()] if self.mode != 'save' else []
        if not names and self.name.text().strip():
            names = [self.name.text().strip()]
        if self.mode == 'dir' and not names:
            names = ['']
        self.paths = [os.path.normpath(os.path.join(self.folder, n)) for n in names]
        super().accept()


class Takeover(QObject):
    """Přesměruje okna programu do jeviště. `quiet` = závěr dílu: na cokoli se odpoví bez okna a bez uložení."""

    def __init__(self, stage):
        super().__init__(stage)
        self.stage, self.saved, self.quiet = stage, [], False

    # ---------- zapnout a vypnout ----------
    def install(self):
        if self.saved:
            return
        swap = self._swap
        swap(QDialog, 'exec', lambda dlg: self._modal(dlg))
        swap(QDialog, 'open', lambda dlg, *_a: self._show(dlg))
        swap(QDialog, 'show', lambda dlg: self._show(dlg))
        swap(QDialog, 'parent', lambda dlg: self._parent(dlg))
        swap(QDialog, 'parentWidget', lambda dlg: self._parent(dlg))
        swap(QMenu, 'popup', lambda menu, *_a: self._menu(menu, False))
        made = QMenu.__init__

        def menu_made(menu, *args, **kw):
            made(menu, *args, **kw)
            self._guard(menu)
        swap(QMenu, '__init__', menu_made)
        for menu in self.stage.win.findChildren(QMenu):
            self._guard(menu)
        B, icon = QMessageBox.StandardButton, QMessageBox.Icon
        for name, ic, usual in (('question', icon.Question, B.Yes | B.No), ('warning', icon.Warning, B.Ok),
                                ('information', icon.Information, B.Ok), ('critical', icon.Critical, B.Ok)):
            swap(QMessageBox, name, staticmethod(self._asker(ic, usual)))
        swap(QMessageBox, 'about', staticmethod(lambda parent, title, text: self._asker(icon.NoIcon, B.Ok)(parent, title, text) and None))
        for name, fn in (('getText', self._text), ('getMultiLineText', self._long), ('getInt', self._int), ('getDouble', self._double),
                         ('getItem', self._item)):
            swap(QInputDialog, name, staticmethod(fn))
        for name, mode in (('getOpenFileName', 'open'), ('getOpenFileNames', 'files'), ('getSaveFileName', 'save'),
                           ('getExistingDirectory', 'dir')):
            swap(QFileDialog, name, staticmethod(self._files(mode)))
        swap(QColorDialog, 'getColor', staticmethod(lambda start=QColor('#ffffff'), *_a, **_k: QColor(start)))

    def _swap(self, cls, name, fn):
        self.saved.append((cls, name, cls.__dict__.get(name)))
        setattr(cls, name, fn)

    def restore(self):
        for cls, name, old in reversed(self.saved):
            if old is None:
                delattr(cls, name)
            else:
                setattr(cls, name, old)
        self.saved = []

    def _guard(self, menu):
        """`QMenu.exec` se na třídě nahradit nedá (PySide ho každé nabídce podstrkuje znovu), jen u nabídky samotné."""
        ref = weakref.ref(menu)

        def run(*args):
            menu = ref()
            if self.saved:
                return self._menu(menu, True)
            del menu.__dict__['exec']                   # nabídka přežila konec dílu
            return menu.exec(*args)
        menu.exec = run

    # ---------- dialogy ----------
    def _parent(self, dlg):
        """Program zná jako rodiče dialogu svoje okno, ne rámeček jeviště."""
        return next((b.old[0] for b in self.stage.boxes if b.widget is dlg), QObject.parent(dlg))

    def _modal(self, dlg):
        if self.quiet:
            return self._answer(dlg)
        st = self.stage
        loop, box = QEventLoop(), st.put(dlg)

        def over():
            st.closing += 1             # než se smyčka opravdu vrátí programu, scénář nesmí pokračovat
            loop.quit()
        box.closed.connect(over)
        st.blocked += 1
        outer, st.closing = st.closing, 0   # okno otevřené ze zavíraného okna (Najít funkci → Nastavení) čeká na scénář
        try:
            loop.exec()
        finally:
            st.blocked -= 1
            st.closing += outer - 1
        result = dlg.result()
        st.take(box)
        return result

    def _show(self, dlg):
        if self.quiet or not isinstance(dlg, QDialog) or QObject.parent(dlg) in self.stage.boxes:
            return
        box = self.stage.put(dlg)
        box.closed.connect(lambda: self.stage.take(box))

    def _answer(self, dlg):
        """Závěr dílu: neuložené zahodit, na nic se neptat."""
        if isinstance(dlg, QMessageBox):
            for role in (QMessageBox.ButtonRole.DestructiveRole, QMessageBox.ButtonRole.NoRole, QMessageBox.ButtonRole.RejectRole,
                         QMessageBox.ButtonRole.AcceptRole):
                for b in dlg.buttons():
                    if dlg.buttonRole(b) == role:
                        b.click()
                        return dlg.result()
        dlg.reject()
        return dlg.result()

    def _asker(self, icon, usual):
        B = QMessageBox.StandardButton

        def ask(parent, title, text, buttons=usual, defaultButton=B.NoButton):       # noqa: N803 – jména bere program z Qt
            box = QMessageBox(icon, title, text, buttons, parent)
            if defaultButton != B.NoButton:
                box.setDefaultButton(defaultButton)
            return B(self._modal(box) or B.Cancel.value)
        return ask

    # ---------- otázky na hodnotu ----------
    def _input(self, parent, title, label, prepare, value):
        d = QInputDialog(parent)
        d.setWindowTitle(title)
        d.setLabelText(label)
        prepare(d)
        ok = bool(self._modal(d))
        return value(d), ok

    def _text(self, parent, title, label, echo=QLineEdit.EchoMode.Normal, text='', *_a, **_k):
        def prepare(d):
            d.setTextEchoMode(echo)
            d.setTextValue(text)
            d.resize(max(360, d.sizeHint().width()), d.sizeHint().height())
        value, ok = self._input(parent, title, label, prepare, lambda d: d.textValue())
        return (value, True) if ok else ('', False)

    def _long(self, parent, title, label, text='', *_a, **_k):
        def prepare(d):
            d.setOption(QInputDialog.InputDialogOption.UsePlainTextEditForTextInput, True)
            d.setTextValue(text)
            d.resize(460, 240)
        value, ok = self._input(parent, title, label, prepare, lambda d: d.textValue())
        return (value, True) if ok else ('', False)

    def _int(self, parent, title, label, value=0, minValue=-2147483647, maxValue=2147483647, step=1, *_a, **_k):   # noqa: N803
        def prepare(d):
            d.setInputMode(QInputDialog.InputMode.IntInput)
            d.setIntRange(minValue, maxValue)
            d.setIntStep(step)
            d.setIntValue(value)
        got, ok = self._input(parent, title, label, prepare, lambda d: d.intValue())
        return (got, True) if ok else (value, False)

    def _double(self, parent, title, label, value=0.0, minValue=-1e9, maxValue=1e9, decimals=1, *_a, **_k):        # noqa: N803
        def prepare(d):
            d.setInputMode(QInputDialog.InputMode.DoubleInput)
            d.setDoubleDecimals(decimals)
            d.setDoubleRange(minValue, maxValue)
            d.setDoubleValue(value)
        got, ok = self._input(parent, title, label, prepare, lambda d: d.doubleValue())
        return (got, True) if ok else (value, False)

    def _item(self, parent, title, label, items, current=0, editable=True, *_a, **_k):
        def prepare(d):
            d.setComboBoxItems(list(items))
            d.setComboBoxEditable(editable)
            d.setTextValue(list(items)[current] if items else '')
        value, ok = self._input(parent, title, label, prepare, lambda d: d.textValue())
        return (value, True) if ok else ('', False)

    def _files(self, mode):
        def pick(parent=None, caption='', dir='', filter='', *_a, **_k):       # noqa: A002 – jména bere program z Qt
            d = PickFile(caption, self.stage.host.start(dir), filter, mode)
            ok = bool(self._modal(d))
            paths = d.paths if ok else []
            d.deleteLater()
            if mode == 'dir':
                return paths[0] if paths else ''
            first = (filter or '').split(';;')[0]
            return (paths, first) if mode == 'files' else (paths[0] if paths else '', first)
        return pick

    # ---------- nabídky ----------
    def _menu(self, menu, wait):
        """Nabídka se otevře u ukazatele jeviště; program jí dává polohu skutečné myši, a ta patří divákovi."""
        if self.quiet:
            return None
        st = self.stage
        st.menus += 1
        loop = QEventLoop() if wait else None
        st.popup = Popup(menu, st.pos_.toPoint(), loop)
        if not wait:
            return None
        mine = st.popup
        st.blocked += 1
        try:
            loop.exec()
        finally:
            st.blocked -= 1
            st.popup = None
        if mine.action is not None:
            mine.action.trigger()
        return mine.action
