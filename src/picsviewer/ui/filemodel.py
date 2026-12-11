"""Model seznamu souborů (sloupce jako v Podrobnostech) a vykreslení miniatur v klasickém stylu."""
import os

from PySide6.QtCore import QAbstractTableModel, QMimeData, QModelIndex, QRect, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QFont, QIcon, QPalette, QPen
from PySide6.QtWidgets import QApplication, QFileIconProvider, QStyle, QStyledItemDelegate

from ..core import meta, vfs, xmpmeta

ENTRY_ROLE = Qt.ItemDataRole.UserRole + 1
COLS = [('name', 'Název'), ('rating', 'Hodnocení'), ('size', 'Velikost'), ('type', 'Typ'), ('dims', 'Rozměry'),
        ('mtime', 'Změněno'), ('taken', 'Pořízeno'), ('attrs', 'Atributy'), ('tags', 'Štítky')]
SORT_OF_COL = {'name': 'name', 'size': 'size', 'type': 'type', 'dims': 'dims', 'mtime': 'date', 'taken': 'taken',
               'attrs': 'name', 'rating': 'rating', 'tags': 'name'}
LABEL_COLORS = {k: c for k, (_, c) in xmpmeta.LABELS.items()}


def tags_of(m):
    """(hodnocení, značka, štítky) z meta položky; prázdné, když ještě nejsou načtené."""
    return m.get('tags') or (0, '', ())


class FileModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.entries = []
        self.thumbs = {}       # vpath -> QPixmap
        self._thumb_icons = {} # vpath -> QIcon (malá ikona v Podrobnostech a Seznamu)
        self.meta = {}         # vpath -> {w, h, taken, pages}
        self.thumb_px = 140
        self._row = {}
        self._icons = {}
        self._provider = QFileIconProvider()
        self.sort_key, self.sort_desc, self.folders_first = 'name', False, True

    # ---------- data ----------
    def set_entries(self, entries):
        self.beginResetModel()
        self.entries = list(entries)
        self._sort_in_place()
        self.endResetModel()

    def _sort_in_place(self):
        k, desc = self.sort_key, self.sort_desc

        def key(e):
            m = self.meta.get(e.vpath, {})
            if k == 'size':
                v = e.size
            elif k == 'date':
                v = e.mtime
            elif k == 'type':
                v = (e.ext, vfs.natural_key(e.name))
            elif k == 'dims':
                v = (m.get('w') or 0) * (m.get('h') or 0)
            elif k == 'taken':
                v = m.get('taken') or ''
            elif k == 'rating':
                v = (tags_of(m)[0], vfs.natural_key(e.name))
            else:
                v = vfs.natural_key(e.name)
            return v
        parent = [e for e in self.entries if e.kind == 'parent']
        rest = [e for e in self.entries if e.kind != 'parent']
        dirs = [e for e in rest if e.kind == 'dir'] if self.folders_first else []
        files = [e for e in rest if e.kind != 'dir'] if self.folders_first else rest
        dirs.sort(key=lambda e: vfs.natural_key(e.name), reverse=desc and k == 'name')
        files.sort(key=key, reverse=desc)
        self.entries = parent + dirs + files
        self._row = {e.vpath: i for i, e in enumerate(self.entries)}

    def resort(self, key=None, desc=None):
        if key:
            self.sort_key = key
        if desc is not None:
            self.sort_desc = desc
        self.layoutAboutToBeChanged.emit()
        persistent = self.persistentIndexList()
        vps = [self.entries[ix.row()].vpath if 0 <= ix.row() < len(self.entries) else None for ix in persistent]
        self._sort_in_place()
        new = [self.index(self._row[v], ix.column()) if v in self._row else QModelIndex()
               for ix, v in zip(persistent, vps)]
        self.changePersistentIndexList(persistent, new)
        self.layoutChanged.emit()

    def row_of(self, vpath):
        return self._row.get(vpath, -1)

    def entry(self, row):
        return self.entries[row] if 0 <= row < len(self.entries) else None

    def file_rows(self):
        return [i for i, e in enumerate(self.entries) if e.kind in ('file', 'archive')]

    # ---------- Qt rozhraní ----------
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.entries)

    def columnCount(self, parent=QModelIndex()):
        return len(COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return COLS[section][1]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        e = self.entries[index.row()]
        col = COLS[index.column()][0]
        if role == Qt.ItemDataRole.DisplayRole:
            return self._text(e, col)
        if role == Qt.ItemDataRole.DecorationRole and col == 'name':
            return self.icon_for(e)
        if role == ENTRY_ROLE:
            return e
        if role == Qt.ItemDataRole.ToolTipRole:
            return self.tooltip(e)
        if role == Qt.ItemDataRole.TextAlignmentRole and col in ('size', 'dims'):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ForegroundRole and col == 'rating':
            lab = tags_of(self.meta.get(e.vpath, {}))[1]
            return QColor(LABEL_COLORS.get(lab, '#b8860b'))
        return None

    def _text(self, e, col):
        m = self.meta.get(e.vpath, {})
        if col == 'name':
            return e.name
        if col == 'size':
            return '<SLOŽKA>' if e.kind in ('dir', 'parent') else meta.short_size(e.size)
        if col == 'type':
            f = e.fmt
            return 'Složka' if e.kind in ('dir', 'parent') else (f.name if f else e.ext.lstrip('.').upper())
        if col == 'dims':
            if m.get('w'):
                return f"{m['w']} × {m['h']}"
            return f"{m['pages']} s." if m.get('pages') else ''
        if col == 'mtime':
            return meta.fmt_time(e.mtime)[:16] if e.kind != 'parent' else ''
        if col == 'taken':
            t = m.get('taken') or ''
            return f'{t[8:10]}.{t[5:7]}.{t[0:4]} {t[11:16]}' if len(t) >= 16 else t
        if col == 'attrs':
            return ''.join(ch for bit, ch in ((1, 'r'), (2, 'h'), (4, 's'), (0x20, 'a')) if e.attrs & bit)
        if col == 'rating':
            r, lab, _ = tags_of(m)
            return ('★' * r) + ('  ' + xmpmeta.LABELS[lab][0] if lab in xmpmeta.LABELS else '')
        if col == 'tags':
            return ', '.join(tags_of(m)[2])
        return ''

    def tooltip(self, e):
        if e.kind == 'parent':
            return 'Nadřazená složka'
        lines = [e.name]
        f = e.fmt
        if f:
            lines.append(f.name)
        m = self.meta.get(e.vpath, {})
        if m.get('w'):
            lines.append(f"{m['w']} × {m['h']} px")
        if e.kind not in ('dir',):
            lines.append(meta.short_size(e.size))
        lines.append(meta.fmt_time(e.mtime))
        r, lab, kw = tags_of(m)
        if r or lab:
            lines.append(('★' * r + ' ' if r else '') + (xmpmeta.LABELS[lab][0] if lab in xmpmeta.LABELS else lab))
        if kw:
            lines.append('Štítky: ' + ', '.join(kw))
        return '\n'.join(lines)

    def icon_for(self, e):
        ic = self._thumb_icons.get(e.vpath)
        if ic is None and e.vpath in self.thumbs:
            ic = self._thumb_icons[e.vpath] = QIcon(self.thumbs[e.vpath])
        return ic if ic is not None else self.type_icon(e)

    def type_icon(self, e):
        key = e.kind if e.kind in ('dir', 'parent') else e.ext
        ic = self._icons.get(key)
        if ic is None:
            if e.kind in ('dir', 'parent'):
                ic = self._provider.icon(QFileIconProvider.IconType.Folder)
            elif not e.inner and os.path.exists(e.real):
                from PySide6.QtCore import QFileInfo
                ic = self._provider.icon(QFileInfo(e.real))
            else:
                ic = self._provider.icon(QFileIconProvider.IconType.File)
            self._icons[key] = ic
        return ic

    def set_thumb(self, vpath, pm, m):
        if m:
            self.meta[vpath] = {**self.meta.get(vpath, {}), **m}
        if pm is not None:
            self.thumbs[vpath] = pm
            self._thumb_icons.pop(vpath, None)
        r = self._row.get(vpath)
        if r is not None:
            self.dataChanged.emit(self.index(r, 0), self.index(r, len(COLS) - 1))

    def clear_thumbs(self):
        self.thumbs.clear()
        self._thumb_icons.clear()

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        self.resort(SORT_OF_COL[COLS[column][0]], order == Qt.SortOrder.DescendingOrder)

    def set_tags(self, vpath, tags):
        self.set_thumb(vpath, None, {'tags': tags})

    def flags(self, index):
        f = super().flags(index)
        if index.isValid() and self.entries[index.row()].kind != 'parent':
            f |= Qt.ItemFlag.ItemIsDragEnabled
        return f

    def mimeTypes(self):
        return ['text/uri-list']

    def mimeData(self, indexes):
        md = QMimeData()
        rows = sorted({i.row() for i in indexes})
        urls = [QUrl.fromLocalFile(self.entries[r].real) for r in rows
                if self.entries[r].inner is None or self.entries[r].kind == 'archive']
        md.setUrls(urls)
        return md


class ThumbDelegate(QStyledItemDelegate):
    """Miniatura v rámečku, jméno pod ní, výběr modrým pozadím jako v klasických Windows."""

    def __init__(self, model: FileModel, parent=None):
        super().__init__(parent)
        self.model = model
        self.show_names = True

    def sizeHint(self, option, index):
        px = self.model.thumb_px
        fm = option.fontMetrics
        return QSize(px + 14, px + 12 + (fm.height() + 2 if self.show_names else 0))

    def paint(self, p, option, index):
        e = index.data(ENTRY_ROLE)
        px = self.model.thumb_px
        r = option.rect
        pal = option.palette
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        box = QRect(r.x() + (r.width() - px - 6) // 2, r.y() + 3, px + 6, px + 6)
        p.save()
        if selected:
            p.fillRect(box.adjusted(-2, -2, 2, 2), pal.color(QPalette.ColorRole.Highlight))
        p.fillRect(box, pal.color(QPalette.ColorRole.Base))
        p.setPen(QPen(pal.color(QPalette.ColorRole.Mid)))
        p.drawRect(box.adjusted(0, 0, -1, -1))
        thumb = self.model.thumbs.get(e.vpath)
        inner = box.adjusted(3, 3, -3, -3)
        if thumb is not None and not thumb.isNull():
            s = thumb.size().scaled(inner.size(), Qt.AspectRatioMode.KeepAspectRatio)
            if thumb.width() <= inner.width() and thumb.height() <= inner.height():
                s = thumb.size()
            tr = QRect(inner.x() + (inner.width() - s.width()) // 2, inner.y() + (inner.height() - s.height()) // 2,
                       s.width(), s.height())
            p.drawPixmap(tr, thumb)
        else:
            ic = self.model.type_icon(e)
            isz = min(48, inner.width() // 2) if e.kind not in ('dir', 'parent') else min(64, inner.width() * 2 // 3)
            ic.paint(p, QRect(inner.center().x() - isz // 2, inner.center().y() - isz // 2, isz, isz))
        self._badge(p, e, box)
        if option.state & QStyle.StateFlag.State_HasFocus:
            p.setPen(QPen(QColor('#000000'), 1, Qt.PenStyle.DotLine))
            p.drawRect(box.adjusted(-2, -2, 1, 1))
        if self.show_names:
            tr = QRect(r.x() + 1, box.bottom() + 3, r.width() - 2, option.fontMetrics.height() + 1)
            name = option.fontMetrics.elidedText(e.name, Qt.TextElideMode.ElideMiddle, tr.width() - 4)
            if selected:
                w = option.fontMetrics.horizontalAdvance(name) + 6
                hr = QRect(tr.center().x() - w // 2, tr.y(), w, tr.height())
                p.fillRect(hr, pal.color(QPalette.ColorRole.Highlight))
                p.setPen(pal.color(QPalette.ColorRole.HighlightedText))
            else:
                p.setPen(pal.color(QPalette.ColorRole.Text))
            p.drawText(tr, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, name)
        p.restore()

    def _ai_badge(self, p, e, box):
        lv = self.model.meta.get(e.vpath, {}).get('ai', 0)
        if lv < 3 or not getattr(self, 'ai_badges', True):
            return
        p.save()
        f = QFont(p.font())
        f.setPointSizeF(max(6.5, f.pointSizeF() - 1))
        f.setBold(True)
        p.setFont(f)
        label = 'AI' if lv >= 4 else 'AI ✎'
        w = p.fontMetrics().horizontalAdvance(label) + 8
        h = p.fontMetrics().height()
        rr = QRect(box.left() + 2, box.top() + 2, w, h)
        p.setRenderHint(p.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(123, 31, 162, 215) if lv >= 4 else QColor(142, 68, 173, 190))
        p.drawRoundedRect(rr, 3, 3)
        p.setPen(QColor('white'))
        p.drawText(rr, Qt.AlignmentFlag.AlignCenter, label)
        p.restore()

    def _rating_badge(self, p, e, box):
        r, lab, _ = tags_of(self.model.meta.get(e.vpath, {}))
        if lab:
            p.fillRect(QRect(box.left() + 1, box.bottom() - 4, box.width() - 2, 4), QColor(LABEL_COLORS.get(lab, '#777')))
        if not r:
            return
        p.save()
        f = QFont(p.font())
        f.setPointSizeF(max(7.0, f.pointSizeF()))
        p.setFont(f)
        text = '★' * r
        fm = p.fontMetrics()
        rr = QRect(box.left() + 3, box.bottom() - fm.height() - 6, fm.horizontalAdvance(text) + 6, fm.height())
        p.setRenderHint(p.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        p.drawRoundedRect(rr, 3, 3)
        p.setPen(QColor('#ffc83d'))
        p.drawText(rr, Qt.AlignmentFlag.AlignCenter, text)
        p.restore()

    def _badge(self, p, e, box):
        self._ai_badge(p, e, box)
        self._rating_badge(p, e, box)
        m = self.model.meta.get(e.vpath, {})
        label = ''
        if e.kind == 'archive':
            label = e.ext.lstrip('.').upper()
        elif m.get('pages', 0) > 1:
            label = f"{m['pages']} s."
        elif e.fmt and e.fmt.cat in ('raw', 'medical', 'pdf', 'office'):
            label = e.ext.lstrip('.').upper()
        if not label:
            return
        f = QFont(p.font())
        f.setPointSizeF(max(6.5, f.pointSizeF() - 1))
        p.setFont(f)
        w = p.fontMetrics().horizontalAdvance(label) + 6
        h = p.fontMetrics().height()
        rr = QRect(box.right() - w - 2, box.bottom() - h - 6, w, h)
        p.fillRect(rr, QColor(0, 0, 0, 150))
        p.setPen(QColor('white'))
        p.drawText(rr, Qt.AlignmentFlag.AlignCenter, label)


def entry_icon_size():
    return QApplication.style().pixelMetric(QStyle.PixelMetric.PM_SmallIconSize)
