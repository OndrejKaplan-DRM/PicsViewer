"""Seznam souborů: miniatury, seznam a podrobnosti nad jedním modelem a jedním výběrem.

Písmena slouží k rychlému hledání jména (jako Total Commander), klávesy s předponou `b:`
z registru se předají hlavnímu oknu.
"""
from PySide6.QtCore import QItemSelection, QItemSelectionModel, QSize, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QListView, QStackedWidget, QStyledItemDelegate, QTreeView

from .filemodel import COLS, ENTRY_ROLE, SORT_OF_COL, FileModel, ThumbDelegate
from .keys import event_to_seq


class _KeyMixin:
    _pane = None                                                 # BrowserPane, který seznam vlastní

    def keyPressEvent(self, ev):
        seq = event_to_seq(ev)
        pane = self._pane
        aid = pane.keymap.lookup('b', seq) if seq else None
        if aid:
            pane.action.emit(aid)
            ev.accept()
            return
        if seq in ('Return', 'Enter'):
            ix = self.currentIndex()
            if ix.isValid():
                pane.activated.emit(ix.data(ENTRY_ROLE))
            ev.accept()
            return
        super().keyPressEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        ix = self.indexAt(ev.position().toPoint())
        if ix.isValid():
            self._pane.activated.emit(ix.data(ENTRY_ROLE))
            ev.accept()
            return
        super().mouseDoubleClickEvent(ev)

    def contextMenuEvent(self, ev):
        self._pane.context_menu.emit(ev.globalPos())


class FileList(_KeyMixin, QListView):
    pass


class FileTable(_KeyMixin, QTreeView):
    pass


class BrowserPane(QStackedWidget):
    activated = Signal(object)          # Entry (Enter / dvojklik)
    current_changed = Signal(object)    # Entry nebo None
    selection_changed = Signal()
    action = Signal(str)                # id akce z registru (kontext b:)
    context_menu = Signal(object)       # globální pozice
    visible_changed = Signal(list)      # viditelné položky (pro miniatury)

    def __init__(self, keymap, parent=None):
        super().__init__(parent)
        self.keymap = keymap
        self.model = FileModel(self)
        self.delegate = ThumbDelegate(self.model, self)
        self.plain_delegate = QStyledItemDelegate(self)
        self.list = FileList()
        self.table = FileTable()
        for v in (self.list, self.table):
            v._pane = self
            v.setModel(self.model)
            v.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            v.setDragEnabled(True)
            v.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
            v.verticalScrollBar().valueChanged.connect(self._schedule_visible)
            v.horizontalScrollBar().valueChanged.connect(self._schedule_visible)
        self.sel = self.list.selectionModel()
        self.table.setSelectionModel(self.sel)
        self.sel.currentChanged.connect(self._on_current)
        self.sel.selectionChanged.connect(lambda *_: self.selection_changed.emit())
        t = self.table
        t.setRootIsDecorated(False)
        t.setUniformRowHeights(True)
        t.setAlternatingRowColors(True)
        t.setSortingEnabled(False)
        t.setAllColumnsShowFocus(True)
        t.header().setSectionsClickable(True)
        t.header().sectionClicked.connect(self._header_clicked)
        t.header().setStretchLastSection(False)
        t.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        for i, w in enumerate((300, 78, 80, 110, 90, 115, 115, 60, 200)):
            t.setColumnWidth(i, w)
        self.addWidget(self.list)
        self.addWidget(self.table)
        self.mode = 'thumbs'
        self._vis_timer = QTimer(self, singleShot=True, interval=40, timeout=self._emit_visible)
        self.model.modelReset.connect(self._schedule_visible)
        self.set_mode('thumbs')

    # ---------- režimy ----------
    def set_mode(self, mode):
        self.mode = mode
        lv = self.list
        if mode == 'details':
            self.setCurrentWidget(self.table)
        else:
            self.setCurrentWidget(lv)
            if mode == 'thumbs':
                lv.setViewMode(QListView.ViewMode.IconMode)
                lv.setFlow(QListView.Flow.LeftToRight)
                lv.setItemDelegate(self.delegate)
                lv.setSpacing(2)
                lv.setGridSize(QSize())
            else:
                lv.setViewMode(QListView.ViewMode.ListMode)
                lv.setFlow(QListView.Flow.TopToBottom)
                lv.setItemDelegate(self.plain_delegate)
                lv.setSpacing(0)
                lv.setIconSize(QSize(18, 18))
                lv.setGridSize(QSize())
            lv.setWrapping(True)
            lv.setResizeMode(QListView.ResizeMode.Adjust)
            lv.setMovement(QListView.Movement.Static)
            lv.setUniformItemSizes(True)
            lv.setLayoutMode(QListView.LayoutMode.Batched)
            lv.setBatchSize(400)
        self.table.setIconSize(QSize(18, 18))
        self._schedule_visible()

    def set_thumb_size(self, px):
        self.model.thumb_px = px
        self.list.setIconSize(QSize(px, px))
        if self.mode == 'thumbs':
            self.list.doItemsLayout()
        self._schedule_visible()

    def view(self):
        return self.table if self.mode == 'details' else self.list

    def setFocus(self):
        self.view().setFocus()

    # ---------- výběr ----------
    def current_entry(self):
        ix = self.sel.currentIndex()
        return ix.data(ENTRY_ROLE) if ix.isValid() else None

    def selected_entries(self):
        rows = sorted({ix.row() for ix in self.sel.selectedIndexes()})
        out = [self.model.entries[r] for r in rows if self.model.entries[r].kind != 'parent']
        if not out:
            e = self.current_entry()
            if e and e.kind != 'parent':
                out = [e]
        return out

    def select_vpath(self, vpath, clear=True):
        r = self.model.row_of(vpath)
        if r < 0:
            return False
        ix = self.model.index(r, 0)
        flags = QItemSelectionModel.SelectionFlag.Rows | (
            QItemSelectionModel.SelectionFlag.ClearAndSelect if clear else QItemSelectionModel.SelectionFlag.Select)
        self.sel.setCurrentIndex(ix, flags)
        self.view().scrollTo(ix, QAbstractItemView.ScrollHint.EnsureVisible)
        return True

    def reselect(self, vpaths):
        """Po novém načtení seznamu vybere znovu tytéž soubory; aktuální soubor se nemění a chybějící se přeskočí."""
        pick, rows = QItemSelection(), sorted({self.model.row_of(v) for v in vpaths} - {-1})
        for i, r in enumerate(rows):
            if i == 0 or rows[i - 1] != r - 1:
                first = r
            if i + 1 == len(rows) or rows[i + 1] != r + 1:
                pick.select(self.model.index(first, 0), self.model.index(r, 0))
        if rows:
            self.sel.select(pick, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)

    def select_row(self, r):
        if 0 <= r < self.model.rowCount():
            ix = self.model.index(r, 0)
            self.sel.setCurrentIndex(ix, QItemSelectionModel.SelectionFlag.ClearAndSelect
                                     | QItemSelectionModel.SelectionFlag.Rows)
            self.view().scrollTo(ix)

    def select_all(self):
        self.view().selectAll()

    def invert_selection(self):
        m = self.model
        for r in range(m.rowCount()):
            ix = m.index(r, 0)
            self.sel.select(ix, QItemSelectionModel.SelectionFlag.Toggle | QItemSelectionModel.SelectionFlag.Rows)

    def _on_current(self, cur, _prev):
        self.current_changed.emit(cur.data(ENTRY_ROLE) if cur.isValid() else None)

    def _header_clicked(self, col):
        key = SORT_OF_COL[COLS[col][0]]
        desc = not self.model.sort_desc if self.model.sort_key == key else False
        self.action.emit(f'sortkey:{key}:{int(desc)}')

    # ---------- viditelné položky ----------
    def _schedule_visible(self, *_):
        self._vis_timer.start()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._schedule_visible()

    def visible_rows(self):
        v = self.view()
        m = self.model
        n = m.rowCount()
        if n == 0:
            return range(0)
        vr = v.viewport().rect()
        horiz = self.mode == 'list'

        def before(r):   # řádek je celý před viditelnou oblastí
            rr = v.visualRect(m.index(r, 0))
            return (rr.right() < vr.left()) if horiz else (rr.bottom() < vr.top())
        lo, hi = 0, n
        while lo < hi:
            mid = (lo + hi) // 2
            if before(mid):
                lo = mid + 1
            else:
                hi = mid
        first = lo
        last = first
        while last < n:
            rr = v.visualRect(m.index(last, 0))
            if (rr.left() > vr.right()) if horiz else (rr.top() > vr.bottom()):
                break
            last += 1
        return range(first, last)

    def _emit_visible(self):
        rows = self.visible_rows()
        self.visible_changed.emit([self.model.entries[r] for r in rows])

    def set_thumb(self, vpath, qimg, meta):
        pm = QPixmap.fromImage(qimg) if qimg is not None else None
        self.model.set_thumb(vpath, pm, meta)
