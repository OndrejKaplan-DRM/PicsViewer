"""Hlavní okno: seznam souborů ↔ prohlížeč, panely, menu z registru akcí, historie a oblíbené složky."""
import fnmatch
import os

from PySide6.QtCore import QByteArray, QFileSystemWatcher, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (QComboBox, QDockWidget, QLineEdit, QMainWindow, QMenu, QMessageBox, QStackedWidget,
                               QToolBar)

from .. import __version__
from ..actions import ACTIONS, BY_ID, FKEYS, MENU_ORDER, TOOLBAR, Keymap
from ..core import meta, vfs
from ..core.thumbcache import ThumbCache
from . import icons, theme
from .act_files import FileActions
from .act_image import ImageActions
from .browser import BrowserPane
from .panels import FavoritesPanel, FKeyBar, FolderTree, InfoPanel, PreviewPanel, StatusBarLabels
from .thumbloader import ThumbLoader
from .viewer import ViewerPane

SORTS = {'sort_name': 'name', 'sort_type': 'type', 'sort_date': 'date', 'sort_size': 'size', 'sort_dims': 'dims',
         'sort_taken': 'taken'}


class MainWindow(FileActions, ImageActions, QMainWindow):
    def __init__(self, paths, settings, start=None):
        super().__init__()
        self.paths, self.s = paths, settings
        self.keymap = Keymap(settings.section('Keys'))
        self.setWindowIcon(icons.icon('app'))
        self.setAcceptDrops(True)
        self.cache = ThumbCache(paths.thumbs_db, settings.get('perf.thumb_cache_mb'), settings.get('perf.thumb_cache'))
        self.loader = ThumbLoader(self.cache, settings.get('perf.threads'), settings.get('perf.shell_thumbs'),
                                  settings.get('browse.folder_previews'))
        self.loader.ready.connect(self._thumb_ready)
        self.browser = BrowserPane(self.keymap)
        self.viewer = ViewerPane(self.keymap, settings)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.browser)
        self.stack.addWidget(self.viewer)
        self.setCentralWidget(self.stack)
        self.mode = 'browser'
        self.cwd = None
        self.back_hist, self.fwd_hist = [], []
        self._fs_from_browser = False
        self._states = {}
        self.qa = {}
        self._build_docks()
        self._build_actions()
        self._build_menus()
        self._build_toolbars()
        self.status = StatusBarLabels(self.statusBar())
        self._wire()
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(lambda *_: self._refresh_timer.start())
        self._refresh_timer = QTimer(self, singleShot=True, interval=700, timeout=lambda: self.refresh(quiet=True))
        self._info_timer = QTimer(self, singleShot=True, interval=90, timeout=self._update_side_panels)
        self.apply_settings(initial=True)
        self._restore_layout()
        QTimer.singleShot(0, lambda: self.open_path(start) if start else self.navigate(self._start_folder()))

    # ---------- stavba ----------
    def _dock(self, name, title, widget, area):
        d = QDockWidget(title, self)
        d.setObjectName(name)
        d.setWidget(widget)
        d.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable
                      | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.addDockWidget(area, d)
        return d

    def _build_docks(self):
        self.tree = FolderTree(self.s.get('browse.show_hidden'))
        self.favs = FavoritesPanel()
        self.preview = PreviewPanel(self.keymap)
        self.info = InfoPanel()
        L, R = Qt.DockWidgetArea.LeftDockWidgetArea, Qt.DockWidgetArea.RightDockWidgetArea
        self.d_tree = self._dock('dock_tree', 'Složky', self.tree, L)
        self.d_favs = self._dock('dock_favs', 'Oblíbené', self.favs, L)
        self.d_preview = self._dock('dock_preview', 'Náhled', self.preview, R)
        self.d_info = self._dock('dock_info', 'Informace', self.info, R)
        self.splitDockWidget(self.d_tree, self.d_favs, Qt.Orientation.Vertical)
        self.splitDockWidget(self.d_preview, self.d_info, Qt.Orientation.Vertical)
        self.resizeDocks([self.d_tree, self.d_favs], [420, 160], Qt.Orientation.Vertical)
        self.resizeDocks([self.d_tree, self.d_preview], [230, 300], Qt.Orientation.Horizontal)
        self.docks = {'panel_tree': self.d_tree, 'panel_favs': self.d_favs, 'panel_preview': self.d_preview,
                      'panel_info': self.d_info}

    def _build_actions(self):
        for a in BY_ID.values():
            qa = QAction(a.label, self)
            if a.icon:
                qa.setIcon(icons.icon(a.icon))
            gk = self.keymap.global_keys(a.id)
            if gk:
                qa.setShortcuts([QKeySequence(k) for k in gk])
                qa.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            disp = self.keymap.display(a.id)
            tip = a.label + (f' ({disp})' if disp else '') + (f'\n{a.tip}' if a.tip else '')
            qa.setToolTip(tip)
            qa.setStatusTip(a.tip or a.label)
            if a.check:
                qa.setCheckable(True)
            if not gk and disp:   # klávesa jen v prohlížeči / seznamu: ukázat v menu, ale neaktivovat globálně
                qa.setText(f'{a.label}\t{disp}')
            qa.triggered.connect(lambda _=False, aid=a.id: self.do(aid))
            self.addAction(qa)
            self.qa[a.id] = qa
        grp = QActionGroup(self)
        for aid in ('view_thumbs', 'view_details', 'view_list'):
            grp.addAction(self.qa[aid])
        grp2 = QActionGroup(self)
        for aid in SORTS:
            grp2.addAction(self.qa[aid])
        for i in range(1, 10):
            qa = QAction(self)
            qa.setShortcut(QKeySequence(f'Ctrl+{i}'))
            qa.triggered.connect(lambda _=False, n=i: self.go_favorite(n))
            self.addAction(qa)

    def _build_menus(self):
        mb = self.menuBar()
        menus = {}
        for top in MENU_ORDER:
            menus[top] = mb.addMenu('&' + top)
        last = {}
        for a in ACTIONS:
            if a.id == '-':
                prev = last.get('menu')
                if prev:
                    menus[prev].addSeparator()
                continue
            top, _, sub = a.menu.partition('/')
            m = menus[top]
            if sub:
                key = f'{top}/{sub}'
                if key not in menus:
                    menus[key] = m.addMenu(sub)
                m = menus[key]
            m.addAction(self.qa[a.id])
            last['menu'] = top
        self.recent_menu = menus['Soubor'].addMenu('Nedávné složky')
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        self.fav_menu_dyn = menus['Oblíbené']
        self.fav_menu_dyn.aboutToShow.connect(self._fill_fav_menu)
        self.menus = menus

    def _build_toolbars(self):
        tb = QToolBar('Panel nástrojů', self)
        tb.setObjectName('tb_main')
        tb.setIconSize(QSize(16, 16))
        for aid in TOOLBAR:
            if aid == '|':
                tb.addSeparator()
            else:
                tb.addAction(self.qa[aid])
        self.addToolBar(tb)
        self.tb_main = tb
        self.addToolBarBreak()
        ab = QToolBar('Adresa', self)
        ab.setObjectName('tb_address')
        self.address = QComboBox()
        self.address.setEditable(True)
        self.address.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.address.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.address.setMinimumContentsLength(40)
        self.address.lineEdit().returnPressed.connect(lambda: self.open_path(self.address.currentText().strip()))
        self.address.activated.connect(lambda i: self.open_path(self.address.itemText(i)))
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText('Filtr: část jména nebo *.jpg;*.png')
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setMaximumWidth(260)
        self._filter_timer = QTimer(self, singleShot=True, interval=250, timeout=lambda: self.refresh(quiet=True))
        self.filter_edit.textChanged.connect(lambda *_: self._filter_timer.start())
        ab.addWidget(self.address)
        ab.addSeparator()
        ab.addWidget(self.filter_edit)
        self.addToolBar(ab)
        self.tb_address = ab
        fb = QToolBar('Funkční klávesy', self)
        fb.setObjectName('tb_fkeys')
        fb.setMovable(False)
        self.fkeybar = FKeyBar(FKEYS)
        self.fkeybar.triggered.connect(self.do)
        fb.addWidget(self.fkeybar)
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, fb)
        self.tb_fkeys = fb

    def _wire(self):
        b, v = self.browser, self.viewer
        b.activated.connect(self.activate)
        b.current_changed.connect(lambda e: (self._info_timer.start(), self._status_browser()))
        b.selection_changed.connect(self._status_browser)
        b.action.connect(self.do)
        b.context_menu.connect(self._browser_menu)
        b.visible_changed.connect(self._request_thumbs)
        v.action.connect(self.do)
        v.status.connect(lambda st: self.status.set(**{k: st.get(k, '') for k in ('pos', 'name', 'dims', 'size',
                                                                                     'zoom', 'page', 'ms')}))
        v.current_changed.connect(self._viewer_current)
        v.loaded.connect(self._viewer_loaded)
        v.view.pixel_info.connect(self._pixel_status)
        v.view.selection_changed.connect(self._sel_status)
        v.decoder.done.connect(self._preview_done)
        self.tree.path_activated.connect(lambda p: self.navigate(p))
        self.favs.navigate.connect(self.open_path)
        self.favs.changed.connect(lambda favs: (self.s.set_favorites(favs), self.favs.set_items(favs)))
        self.favs.btns['add'].clicked.connect(lambda: self.do('fav_add'))
        for aid, d in self.docks.items():
            d.visibilityChanged.connect(lambda vis, a=aid: self.qa[a].setChecked(vis))
        self.qa['panel_toolbar'].toggled.connect(self.tb_main.setVisible)
        self.qa['panel_fkeys'].toggled.connect(self.tb_fkeys.setVisible)
        self.qa['panel_status'].toggled.connect(self.statusBar().setVisible)

    # ---------- nastavení ----------
    def apply_settings(self, initial=False):
        s = self.s
        from PySide6.QtWidgets import QApplication
        theme.apply_theme(QApplication.instance(), s.get('ui.theme'), s.get('ui.font'), s.get('ui.font_size'))
        self.browser.delegate.show_names = s.get('browse.show_names')
        self.browser.model.folders_first = s.get('browse.folders_first')
        self.browser.model.sort_key = s.get('browse.sort_key')
        self.browser.model.sort_desc = s.get('browse.sort_desc')
        self.qa['sort_desc'].setChecked(s.get('browse.sort_desc'))
        for aid, key in SORTS.items():
            self.qa[aid].setChecked(key == s.get('browse.sort_key'))
        self.set_view_mode(s.get('browse.view_mode'), save=False)
        self.browser.set_thumb_size(s.get('browse.thumb_size'))
        self.tb_main.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon if s.get('ui.toolbar_text')
                                        else Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.tb_fkeys.setVisible(s.get('ui.fkey_bar'))
        self.qa['panel_fkeys'].setChecked(s.get('ui.fkey_bar'))
        self.qa['panel_toolbar'].setChecked(True)
        self.qa['panel_status'].setChecked(True)
        self.qa['keep_zoom'].setChecked(s.get('view.keep_zoom'))
        self.tree.set_hidden(s.get('browse.show_hidden'))
        self.loader.folder_previews = s.get('browse.folder_previews')
        self.loader.shell = s.get('perf.shell_thumbs')
        self.cache.enabled = s.get('perf.thumb_cache') and self.cache.enabled or (s.get('perf.thumb_cache') and initial)
        self.viewer.apply_settings()
        self.favs.set_items(s.favorites())
        if not initial and self.cwd:
            self.refresh(quiet=True)

    def _start_folder(self):
        last = self.s.get_raw('State', 'last_folder')
        if self.s.get('browse.restore_last') and last and vfs.is_dir(last):
            return last
        sf = self.s.get('browse.start_folder')
        if sf and os.path.isdir(sf):
            return sf
        pics = os.path.join(os.path.expanduser('~'), 'Pictures')
        return pics if os.path.isdir(pics) else os.path.expanduser('~')

    def _restore_layout(self):
        g = self.s.get_raw('Layout', 'geometry')
        if g:
            self.restoreGeometry(QByteArray.fromBase64(g.encode('ascii')))
        else:
            self.resize(1280, 820)
        for mode in ('browser', 'viewer'):
            st = self.s.get_raw('Layout', f'state_{mode}')
            if st:
                self._states[mode] = QByteArray.fromBase64(st.encode('ascii'))
        if 'browser' in self._states:
            self.restoreState(self._states['browser'])

    def save_layout(self):
        self._states[self.mode if not self.isFullScreen() else 'viewer'] = self.saveState()
        self.s.set_raw('Layout', 'geometry', bytes(self.saveGeometry().toBase64()).decode('ascii'))
        for mode, st in self._states.items():
            self.s.set_raw('Layout', f'state_{mode}', bytes(st.toBase64()).decode('ascii'))

    # ---------- navigace ----------
    def open_path(self, path):
        """Otevře složku, archiv nebo soubor (z příkazové řádky, adresního řádku, přetažení)."""
        if not path:
            return
        path = os.path.expandvars(os.path.expanduser(path.strip().strip('"')))
        if vfs.is_dir(path):
            self.navigate(path)
            return
        e = vfs.entry_for(path)
        if e is None:
            self.status_msg(f'Cesta neexistuje: {path}')
            return
        parent = vfs.parent_of(path)
        if parent:
            self.navigate(parent, select=e.vpath)
        row = self.browser.model.row_of(e.vpath)
        if row >= 0:
            self.activate(self.browser.model.entries[row])

    def navigate(self, vpath, select=None, history=True, keep_scroll=False):
        try:
            entries = vfs.list_dir(vpath, self.s.get('browse.show_hidden'), self.s.get('browse.show_all'),
                                   self.s.get('browse.show_parent'))
        except (OSError, ValueError, RuntimeError) as e:
            self.status_msg(f'Složku nelze otevřít: {vpath} ({getattr(e, "strerror", None) or e})')
            if self.cwd is None:
                self.navigate(os.path.expanduser('~'), history=False)
            return False
        entries = self._apply_filter(entries)
        prev_cwd = self.cwd
        if history and prev_cwd and os.path.normcase(prev_cwd) != os.path.normcase(vpath):
            self.back_hist.append(prev_cwd)
            self.fwd_hist.clear()
        changed = prev_cwd is None or os.path.normcase(prev_cwd) != os.path.normcase(vpath)
        self.cwd = vpath
        sb = self.browser.view().verticalScrollBar().value() if keep_scroll else None
        if changed:
            self.browser.model.clear_thumbs()
            self.loader.reset(self.browser.model.thumb_px)
            self.browser.model.meta.clear()
        self.browser.model.set_entries(entries)
        self.viewer.set_files(self.browser.model.entries)
        if select is None and prev_cwd and changed:
            select = prev_cwd if os.path.normcase(vfs.parent_of(prev_cwd) or '') == os.path.normcase(vpath) else None
        if not (select and self.browser.select_vpath(select)):
            self.browser.select_row(1 if entries and entries[0].kind == 'parent' and len(entries) > 1 else 0)
        if sb is not None:
            self.browser.view().verticalScrollBar().setValue(sb)
        self._after_navigate(vpath, changed)
        return True

    def _after_navigate(self, vpath, changed):
        if changed:
            self.address.blockSignals(True)
            self.address.setEditText(vpath)
            self.address.blockSignals(False)
            real, inner = vfs.split_vpath(vpath)
            self.tree.set_path(real if inner is None else os.path.dirname(real))
            for d in self.watcher.directories():
                self.watcher.removePath(d)
            if inner is None and self.s.get('browse.watch') and os.path.isdir(vpath):
                self.watcher.addPath(vpath)
            self.s.push_recent('folders', vpath)
            self.s.set_raw('State', 'last_folder', vpath)
            items = [self.address.itemText(i) for i in range(self.address.count())]
            if vpath not in items:
                self.address.insertItem(0, vpath)
                if self.address.count() > 25:
                    self.address.removeItem(25)
        self.setWindowTitle(f'{vpath} – PicsViewer {__version__}')
        self._status_browser()

    def _apply_filter(self, entries):
        pat = self.filter_edit.text().strip() if hasattr(self, 'filter_edit') else ''
        if not pat:
            return entries
        pats = [p.strip().lower() for p in pat.split(';') if p.strip()]
        wild = any(ch in pat for ch in '*?[')
        out = []
        for e in entries:
            if e.kind in ('parent', 'dir'):
                out.append(e)
                continue
            n = e.name.lower()
            if (wild and any(fnmatch.fnmatch(n, p) for p in pats)) or (not wild and any(p in n for p in pats)):
                out.append(e)
        return out

    def refresh(self, quiet=False):
        if not self.cwd:
            return
        cur = self.browser.current_entry()
        if not vfs.is_dir(self.cwd):
            self.navigate(vfs.parent_of(self.cwd) or os.path.expanduser('~'), history=False)
            return
        self.navigate(self.cwd, select=cur.vpath if cur else None, history=False, keep_scroll=True)
        if not quiet:
            self.status_msg('Obnoveno')

    def go_up(self):
        if self.cwd:
            up = vfs.parent_of(self.cwd)
            if up:
                self.navigate(up, select=self.cwd)

    def go_back(self):
        if self.back_hist:
            self.fwd_hist.append(self.cwd)
            self.navigate(self.back_hist.pop(), history=False)

    def go_forward(self):
        if self.fwd_hist:
            self.back_hist.append(self.cwd)
            self.navigate(self.fwd_hist.pop(), history=False)

    def sibling_folder(self, d):
        if not self.cwd or vfs.split_vpath(self.cwd)[1] is not None:
            return
        parent = os.path.dirname(self.cwd.rstrip('\\/'))
        try:
            sibs = sorted((x for x in vfs.list_dir(parent, parent_entry=False) if x.kind == 'dir'),
                          key=lambda x: vfs.natural_key(x.name))
        except OSError:
            return
        idx = next((i for i, x in enumerate(sibs) if os.path.normcase(x.vpath) == os.path.normcase(self.cwd)), -1)
        if 0 <= idx + d < len(sibs):
            was_viewer = self.mode == 'viewer'
            self.navigate(sibs[idx + d].vpath)
            if was_viewer and self.viewer.files:
                self.viewer.open_index(0, force=True)
        else:
            self.status_msg('Žádná další složka')

    def activate(self, e):
        if e is None:
            return
        if e.kind == 'parent':
            self.go_up()
        elif e.kind in ('dir', 'archive'):
            self.navigate(e.vpath)
        else:
            self.enter_viewer(e)

    # ---------- režimy ----------
    def enter_viewer(self, e=None):
        e = e or self.browser.current_entry()
        if e is None or e.kind in ('parent', 'dir'):
            return False
        if self.mode != 'viewer':
            self._states['browser'] = self.saveState()
            self.mode = 'viewer'
            self.stack.setCurrentWidget(self.viewer)
            if 'viewer' in self._states:
                self.restoreState(self._states['viewer'])
            else:
                for d in self.docks.values():
                    d.hide()
            self.tb_address.hide()
        self.viewer.set_files(self.browser.model.entries)
        self.viewer.show_entry(e)
        self.viewer.view.setFocus()
        return True

    def back_to_list(self):
        if self.isFullScreen():
            self.toggle_fullscreen()
            if not self._fs_from_browser:
                return
        if self.viewer.slide_timer.isActive():
            self.viewer.toggle_slideshow()
        if self.mode == 'viewer':
            if not self.viewer.confirm_leave():
                return
            self.viewer.stop_animation()
            self._states['viewer'] = self.saveState()
            self.mode = 'browser'
            self.stack.setCurrentWidget(self.browser)
            if 'browser' in self._states:
                self.restoreState(self._states['browser'])
            self.tb_address.show()
            e = self.viewer.current_entry()
            if e:
                self.browser.select_vpath(e.vpath)
        self.browser.setFocus()
        self._status_browser()

    def toggle_fullscreen(self):
        if not self.isFullScreen():
            self._fs_from_browser = self.mode == 'browser'
            if self.mode == 'browser' and not self.enter_viewer():
                return
            self._states['viewer'] = self.saveState()
            self._was_max = self.isMaximized()
            for w in (self.menuBar(), self.statusBar(), self.tb_main, self.tb_fkeys, self.tb_address,
                      *self.docks.values()):
                w.hide()
            self.showFullScreen()
            self.viewer.set_fullscreen(True)
            self.viewer.view.setFocus()
        else:
            self.viewer.set_fullscreen(False)
            self.showMaximized() if getattr(self, '_was_max', False) else self.showNormal()
            self.menuBar().show()
            self.statusBar().setVisible(self.qa['panel_status'].isChecked())
            self.tb_main.setVisible(self.qa['panel_toolbar'].isChecked())
            self.tb_fkeys.setVisible(self.qa['panel_fkeys'].isChecked())
            if 'viewer' in self._states:
                self.restoreState(self._states['viewer'])
            self.viewer.view.unsetCursor()
            if self._fs_from_browser and self.mode == 'viewer':
                self._fs_from_browser = False
                self.back_to_list()

    def set_view_mode(self, mode, save=True):
        self.browser.set_mode(mode)
        self.qa[{'thumbs': 'view_thumbs', 'details': 'view_details', 'list': 'view_list'}[mode]].setChecked(True)
        if save:
            self.s.set('browse.view_mode', mode)

    def sort_by(self, key=None, desc=None):
        if key:
            self.s.set('browse.sort_key', key)
            for aid, k in SORTS.items():
                self.qa[aid].setChecked(k == key)
        if desc is not None:
            self.s.set('browse.sort_desc', desc)
            self.qa['sort_desc'].setChecked(desc)
        self.browser.model.resort(key, desc)
        self.viewer.set_files(self.browser.model.entries)

    # ---------- miniatury a panely ----------
    def _request_thumbs(self, visible):
        self.loader.request(visible, front=True)
        m = self.browser.model
        if len(m.entries) <= 20000:
            self.loader.request(m.entries, front=False)

    def _thumb_ready(self, vpath, qimg, m, gen):
        if gen == self.loader.gen:
            self.browser.set_thumb(vpath, qimg, m)

    def _update_side_panels(self):
        e = self.browser.current_entry()
        if self.mode != 'browser' or e is None:
            return
        show_prev = self.d_preview.isVisible()
        show_info = self.d_info.isVisible()
        if e.kind in ('parent', 'dir'):
            if show_prev:
                self.preview.clear('Složka' if e.kind == 'dir' else '')
            if show_info:
                self.info.show_sections([('Složka', [('Název', e.name), ('Cesta', e.vpath),
                                                     ('Změněna', meta.fmt_time(e.mtime))])])
            return
        r = self.viewer.decoder.cached(e, 0)
        if r is not None:
            self._preview_done(r)
        elif show_prev or show_info:
            if show_prev:
                self.preview.clear('Načítám…')
            if show_info:
                self.info.show_sections(meta.gather(e))
            self.viewer.decoder.request(e, 0, self.preview.view.view_size_px(), current=False)

    def _preview_done(self, r):
        if self.mode != 'browser' or r.draft:
            return
        e = self.browser.current_entry()
        if e is None or e.vpath != r.entry.vpath:
            return
        if self.d_preview.isVisible():
            self.preview.show_result(r)
        if self.d_info.isVisible():
            pil_src = r.doc._pil if r.doc is not None and r.doc.kind == 'image' else None
            self.info.show_sections(meta.gather(e, r.doc, pil_src, r.pil))

    def _viewer_current(self, e):
        self.setWindowTitle(f'{e.name} – PicsViewer {__version__}')
        if self.browser.current_entry() is None or self.browser.current_entry().vpath != e.vpath:
            self.browser.select_vpath(e.vpath)

    def _viewer_loaded(self, r):
        if self.d_info.isVisible():
            pil_src = r.doc._pil if r.doc is not None and r.doc.kind == 'image' else None
            self.info.show_sections(meta.gather(r.entry, r.doc, pil_src, r.pil))

    # ---------- stavový řádek ----------
    def status_msg(self, text, ms=4000):
        self.statusBar().showMessage(text, ms)

    def _status_browser(self):
        if self.mode != 'browser':
            return
        m = self.browser.model
        files = [e for e in m.entries if e.kind in ('file', 'archive')]
        sel = self.browser.selected_entries()
        e = self.browser.current_entry()
        mm = m.meta.get(e.vpath, {}) if e else {}
        self.status.clear()
        self.status.set(pos=f'{len(files)} souborů, {sum(1 for x in m.entries if x.kind == "dir")} složek',
                        name=e.name if e else '',
                        dims=f"{mm['w']} × {mm['h']}" if mm.get('w') else '',
                        size=meta.short_size(e.size) if e and e.kind not in ('dir', 'parent') else '',
                        sel=f'vybráno {len(sel)} ({meta.short_size(sum(x.size for x in sel))})' if len(sel) > 1 else '')

    def _pixel_status(self, info):
        if info is None:
            self.status.set(pixel='')
            return
        x, y, c = info
        self.status.set(pixel=f'{x}, {y}  RGB {c.red()},{c.green()},{c.blue()}  {c.name().upper()}')

    def _sel_status(self, r):
        self.status.set(sel=f'výběr {r.width()} × {r.height()} od {r.x()}, {r.y()}' if r else '')

    # ---------- menu historie / oblíbených ----------
    def _fill_recent(self):
        self.recent_menu.clear()
        for p in self.s.get_list('Recent', 'folders')[:20]:
            self.recent_menu.addAction(p, lambda p=p: self.open_path(p))

    def _fill_fav_menu(self):
        m = self.fav_menu_dyn
        for a in list(m.actions()):
            if a.property('dyn'):
                m.removeAction(a)
        sep = m.addSeparator()
        sep.setProperty('dyn', True)
        for i, (name, path) in enumerate(self.s.favorites()):
            a = m.addAction(icons.icon('star'), f'{name}\t' + (f'Ctrl+{i + 1}' if i < 9 else ''))
            a.setToolTip(path)
            a.setProperty('dyn', True)
            a.triggered.connect(lambda _=False, p=path: self.open_path(p))

    def popup_favorites(self):
        m = QMenu(self)
        for i, (name, path) in enumerate(self.s.favorites()):
            a = m.addAction(icons.icon('star'), f'&{i + 1}  {name}' if i < 9 else name)
            a.triggered.connect(lambda _=False, p=path: self.open_path(p))
        if m.actions():
            m.addSeparator()
        m.addAction(self.qa['fav_add'])
        m.addAction(self.qa['fav_edit'])
        w = self.browser.view() if self.mode == 'browser' else self.viewer.view
        m.exec(w.mapToGlobal(w.rect().center()) - m.sizeHint().center())

    def go_favorite(self, n):
        favs = self.s.favorites()
        if 0 < n <= len(favs):
            self.open_path(favs[n - 1][1])
        else:
            self.status_msg(f'Oblíbená složka č. {n} není nastavená (Ctrl+Shift+D přidá aktuální)')

    # ---------- okno ----------
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        urls = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.open_path(urls[0])

    def closeEvent(self, ev):
        if self.mode == 'viewer' and not self.viewer.confirm_leave():
            ev.ignore()
            return
        if self.isFullScreen():
            self.toggle_fullscreen()
        self.save_layout()
        self.s.set('browse.thumb_size', self.browser.model.thumb_px)
        try:
            self.s.save()
        except OSError as e:
            QMessageBox.warning(self, 'Nastavení', f'Nastavení se nepodařilo uložit:\n{e}')
        self.loader.stop()
        self.viewer.shutdown()
        vfs.close_archives()
        super().closeEvent(ev)
