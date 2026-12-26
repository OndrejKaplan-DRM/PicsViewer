"""Rozcestník akcí (do) a akce se soubory: kopírování, přesun, mazání, přejmenování, schránka, oblíbené."""
import datetime
import os

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMenu, QMessageBox

from ..core import fileops, formatdb, vfs, winshell
from . import deleting, dialogs


class FileActions:
    # ---------- rozcestník ----------
    def do(self, aid):
        if aid.startswith('status:'):
            self.status_msg(aid[7:])
            return
        if aid.startswith('saved:'):
            self._after_save(aid[6:])
            return
        if aid == 'ctxmenu':
            self._viewer_menu()
            return
        if aid.startswith('sortkey:'):
            _, key, desc = aid.split(':')
            self.sort_by(key, bool(int(desc)))
            return
        if not hasattr(self, '_handlers_cache'):
            self._handlers_cache = self._handlers()
        fn = self._handlers_cache.get(aid)
        if fn is None:
            self.status_msg(f'Akce „{aid}“ není dostupná')
            return
        before = self._dialogs()
        try:
            fn()
        finally:
            for d in self._dialogs() - before:
                if not d.isVisible():
                    d.deleteLater()

    def _dialogs(self):
        """Okna otevřená nad hlavním. Zavřené okno by jinak žilo až do konce programu i s obrázkem: sken A4 v 600 dpi 250 MB."""
        own = {self._ocr, *self.drawings}                            # tahle dvě nejsou modální a uklízejí se sama
        return set(self.findChildren(QDialog, options=Qt.FindChildOption.FindDirectChildrenOnly)) - own

    def _handlers(self):
        v = self.viewer
        h = {
            'open_file': self.act_open_file, 'open_folder': self.act_open_folder, 'exit': self.close,
            'rename': self.act_rename, 'copy_to': lambda: self.act_transfer(False), 'move_to': lambda: self.act_transfer(True),
            'new_folder': self.act_new_folder, 'delete': lambda: self.act_delete(self.s.get('files.recycle')),
            'delete_perm': lambda: self.act_delete(False), 'edit_ext': lambda: self.act_edit('files.editor'),
            'edit_ext2': lambda: self.act_edit('files.editor2'), 'open_default': self.act_open_default,
            'show_in_explorer': self.act_show_in_explorer, 'set_wallpaper': self.act_wallpaper,
            'copy': self.act_copy, 'cut': lambda: self.act_copy(cut=True), 'paste': self.act_paste,
            'copy_path': self.act_copy_path, 'select_all': self.act_select_all,
            'invert_sel': self.browser.invert_selection, 'filter': self.act_filter,
            'view_image': lambda: self.enter_viewer(), 'back_to_list': self.back_to_list,
            'fullscreen': self.toggle_fullscreen, 'slideshow': self.act_slideshow, 'quicklook': self.act_quicklook,
            'view_thumbs': lambda: self.set_view_mode('thumbs'), 'view_details': lambda: self.set_view_mode('details'),
            'view_list': lambda: self.set_view_mode('list'), 'thumb_bigger': lambda: self.act_thumb_size(1),
            'thumb_smaller': lambda: self.act_thumb_size(-1), 'refresh': self.refresh,
            'sort_desc': lambda: self.sort_by(desc=not self.s.get('browse.sort_desc')),
            'go_up': self.go_up, 'go_back': self.go_back, 'go_forward': self.go_forward,
            'next_folder': lambda: self.sibling_folder(1), 'prev_folder': lambda: self.sibling_folder(-1),
            'focus_address': lambda: (self.tb_address.show(), self.address.setFocus(), self.address.lineEdit().selectAll()),
            'fav_menu': self.popup_favorites, 'fav_add': self.act_fav_add, 'fav_edit': self.act_fav_edit,
            'next': lambda: v.step(1), 'prev': lambda: v.step(-1), 'first': lambda: v.open_index(0),
            'last': lambda: v.open_index(len(v.files) - 1), 'jump_fwd': lambda: v.jump(self.s.get('view.jump')),
            'jump_back': lambda: v.jump(-self.s.get('view.jump')), 'page_next': lambda: v.page_step(1),
            'page_prev': lambda: v.page_step(-1), 'anim_pause': v.toggle_animation,
            'reset_layout': self.act_reset_layout, 'clear_cache': self.act_clear_cache,
            'rebuild_thumbs': self.act_rebuild_thumbs,
        }
        for aid, key in (('sort_name', 'name'), ('sort_type', 'type'), ('sort_date', 'date'), ('sort_size', 'size'),
                         ('sort_dims', 'dims'), ('sort_taken', 'taken'), ('sort_rating', 'rating')):
            h[aid] = lambda k=key: self.sort_by(k)
        for aid, dock in self.docks.items():
            h[aid] = lambda d=dock: self.toggle_pane(d)
        for aid in ('panel_toolbar', 'panel_fkeys', 'panel_status'):
            h[aid] = lambda: None   # přepíná QAction toggled
        h.update(self._image_handlers())
        h.update(self._tool_handlers())
        h.update(self._tag_handlers())
        h.update(self._note_handlers())
        h.update(self._open_handlers())
        return h

    # ---------- výběr cílů ----------
    def targets(self):
        """Soubory, na které se akce vztahuje: v prohlížeči aktuální obrázek, jinak výběr v seznamu."""
        if self.mode == 'viewer':
            e = self.viewer.current_entry()
            return [e] if e else []
        return self.browser.selected_entries()

    def _real_targets(self, what='operaci'):
        ents = self.targets()
        bad = [e for e in ents if e.inner is not None and e.kind != 'archive']
        if bad:
            self.status_msg(f'Soubory uvnitř archivu nejde použít pro {what} – nejdřív je rozbalte (F5).')
            return []
        return ents

    # ---------- soubory ----------
    def act_open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Otevřít soubor', self.cwd or '', formatdb.file_filter())
        if path:
            self.open_path(path)

    def act_open_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Otevřít složku', self.cwd or '')
        if path:
            self.navigate(os.path.normpath(path))

    def act_rename(self):
        ents = self._real_targets('přejmenování')
        if len(ents) > 1:
            self.do('batch')
            return
        if not ents:
            return
        e = ents[0]
        name, ok = dialogs.ask_name(self, 'Přejmenovat', f'Nové jméno pro „{e.name}“:', e.name,
                                    select_stem=e.kind != 'dir')
        if not ok or name == e.name:
            return
        try:
            if self.mode == 'viewer':
                self.viewer.decoder.invalidate(e.vpath)
            with self.rec('Přejmenování') as rec:
                dst = fileops.rename(e, name, rec)
        except (OSError, ValueError) as ex:
            QMessageBox.warning(self, 'Přejmenovat', str(ex))
            return
        new = vfs.entry_for(dst)
        self.viewer.renamed(e, new)
        self.navigate(self.cwd, select=dst, history=False, keep_scroll=True)
        if self.mode == 'viewer':
            self.viewer.set_files(self.browser.model.entries)
            self.viewer.show_entry(new)

    def act_transfer(self, move):
        ents = self.targets()
        if not ents:
            return
        if move and any(e.inner is not None and e.kind != 'archive' for e in ents):
            self.status_msg('Z archivu lze jen kopírovat (rozbalit).')
            return
        dst = dialogs.ask_target(self, move, ents, self.s)
        if not dst or move and self.mode == 'viewer' and not self.viewer.confirm_leave():
            return
        self.s.push_recent('targets', dst)
        conflict = dialogs.ConflictAsker(self)
        prog = dialogs.Progress(self, 'Přesouvám' if move else 'Kopíruji', len(ents))
        with self.rec('Přesun' if move else 'Kopie') as rec:
            try:
                done, skipped, errors = fileops.transfer(ents, dst, move, conflict.ask, prog.step, rec)
            except fileops.Cancelled as c:
                done, skipped, errors = c.done, c.skipped, c.errors
                errors.append(f'Zrušeno. Hotovo {len(done)} z {len(ents)}'
                              + (', Ctrl+Z to vrátí.' if done and self.journal else '.'))
        prog.close()
        if move and self.mode == 'viewer':
            for e in ents:
                self.viewer.decoder.invalidate(e.vpath)
        verb = 'Přesunuto' if move else 'Zkopírováno'
        self.status_msg(f'{verb}: {len(done)}, přeskočeno: {len(skipped)}, chyb: {len(errors)} → {dst}')
        if errors:
            QMessageBox.warning(self, verb, '\n'.join(errors[:30]))
        self._after_files_changed(move)

    def _after_files_changed(self, removed):
        if self.mode == 'viewer' and removed:
            idx = self.viewer.index
            self.refresh(quiet=True)
            self.viewer.set_files(self.browser.model.entries)
            if self.viewer.files:
                self.viewer.result = None
                self.viewer.index = -1
                self.viewer.open_index(min(idx, len(self.viewer.files) - 1))
            else:
                self.back_to_list()
        else:
            self.refresh(quiet=True)

    def act_new_folder(self):
        if not self.cwd or vfs.split_vpath(self.cwd)[1] is not None:
            self.status_msg('Novou složku lze vytvořit jen na disku.')
            return
        name, ok = dialogs.ask_name(self, 'Nová složka', 'Jméno nové složky:', 'Nová složka')
        if ok and name:
            try:
                with self.rec('Nová složka') as rec:
                    path = fileops.new_folder(self.cwd, name, rec)
            except (OSError, ValueError) as ex:
                QMessageBox.warning(self, 'Nová složka', str(ex))
                return
            self.navigate(self.cwd, select=path, history=False, keep_scroll=True)

    def act_delete(self, recycle):
        if self.mode == 'viewer' and not self.viewer.settle():       # smazat jde až obrázek, který je opravdu vidět
            return
        ents = self._real_targets('mazání')
        if not ents:
            return
        def leave():
            if self.mode == 'viewer':
                self.viewer.abandon()
                self.viewer.stop_animation()
        res = deleting.run(self, ents, recycle, before=leave)
        if res is None:
            return
        _done, errors, text = res
        self.status_msg(text)
        if errors:
            QMessageBox.warning(self, 'Smazat', '\n'.join(errors[:30]))
        self._after_files_changed(True)

    def act_edit(self, key):
        ents = self._real_targets('úpravu')
        if not ents:
            return
        try:
            winshell.launch(self.s.get(key), ents[0].real)
            self.status_msg(f'Otevřeno v editoru: {ents[0].name}')
        except (OSError, ValueError) as ex:
            QMessageBox.warning(self, 'Externí editor', f'{ex}\n\nNastavení: Nástroje → Nastavení → Soubory.')

    def act_open_default(self):
        ents = self._real_targets('otevření')
        if ents:
            try:
                winshell.open_default(ents[0].real)
            except OSError as ex:
                QMessageBox.warning(self, 'Otevřít', str(ex))

    def act_show_in_explorer(self):
        ents = self.targets()
        if ents:
            winshell.show_in_explorer(ents[0].real)
        elif self.cwd:
            winshell.open_default(self.cwd)

    def act_wallpaper(self):
        ents = self._real_targets('tapetu')
        if ents and ents[0].fmt and ents[0].fmt.cat == 'image':
            ok = winshell.set_wallpaper(ents[0].real)
            self.status_msg('Tapeta nastavena' if ok else 'Tapetu lze nastavit jen ve Windows')

    # ---------- schránka ----------
    def act_copy(self, cut=False):
        if self.mode == 'viewer' and not cut:
            img = self.viewer.view.img if self.viewer.settle() else None
            if img is not None:
                sel = self.viewer.view.sel
                QApplication.clipboard().setImage(img.copy(sel) if sel else img)
                self.status_msg('Obrázek zkopírován do schránky' + (' (výběr)' if sel else ''))
            return
        ents = self._real_targets('kopírování do schránky')
        if not ents:
            return
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(e.real) for e in ents])
        if cut:
            md.setData('Preferred DropEffect', b'\x02\x00\x00\x00')
        QApplication.clipboard().setMimeData(md)
        self.status_msg(f'{"Vyjmuto" if cut else "Zkopírováno"} do schránky: {len(ents)} položek')

    def act_copy_path(self):
        ents = self.targets()
        text = '\n'.join(e.vpath for e in ents) if ents else (self.cwd or '')
        QApplication.clipboard().setText(text)
        self.status_msg('Cesta zkopírována')

    def act_paste(self):
        md = QApplication.clipboard().mimeData()
        if not self.cwd or vfs.split_vpath(self.cwd)[1] is not None:
            self.status_msg('Vložit lze jen do složky na disku.')
            return
        if md.hasUrls():
            ents = [vfs.entry_for(u.toLocalFile()) for u in md.urls() if u.isLocalFile()]
            ents = [e for e in ents if e]
            move = bytes(md.data('Preferred DropEffect'))[:1] == b'\x02'
            prog = dialogs.Progress(self, 'Přesouvám' if move else 'Kopíruji', len(ents))
            with self.rec('Vložení') as rec:
                try:
                    done, _, errors = fileops.transfer(ents, self.cwd, move, dialogs.ConflictAsker(self).ask, prog.step, rec)
                except fileops.Cancelled as c:
                    done, errors = c.done, [*c.errors, 'Zrušeno.']
            prog.close()
            if move and not errors and len(done) == len(ents):
                QApplication.clipboard().clear()             # vyjmuté soubory už na původním místě nejsou
            self.status_msg(f'Vloženo: {len(done)} z {len(ents)}' + (f' ({"; ".join(errors[:2])})' if errors else ''))
            self.refresh(quiet=True)
        elif md.hasImage():
            img = QApplication.clipboard().image()
            name = self.s.get('files.clip_name').replace('{datum}', datetime.datetime.now().strftime('%Y-%m-%d_%H%M%S'))
            path = os.path.join(self.cwd, fileops.unique_name(self.cwd, name))
            with self.rec('Vložení obrázku') as rec:
                rec.will_write(path)
                ok = img.save(path)
            if not ok:
                QMessageBox.warning(self, 'Vložit', f'Obrázek ze schránky nejde uložit:\n{path}\n\nPlný disk, složka '
                                    'jen pro čtení, nebo přípona, do které se nedá zapisovat (Nastavení → Soubory).')
            else:
                self.navigate(self.cwd, select=path, history=False, keep_scroll=True)
                self.status_msg(f'Obrázek ze schránky uložen: {os.path.basename(path)}')
        else:
            self.status_msg('Ve schránce není obrázek ani soubory.')

    def act_select_all(self):
        if self.mode == 'viewer':
            self.viewer.view.select_all()
        else:
            self.browser.select_all()

    def act_filter(self):
        if self.mode == 'viewer':
            self.back_to_list()
        self.tb_address.show()
        self.filter_edit.setFocus()
        self.filter_edit.selectAll()

    # ---------- zobrazení ----------
    def act_thumb_size(self, d):
        steps = [48, 64, 80, 96, 112, 128, 140, 160, 192, 224, 256, 320, 384, 512]
        px = self.browser.model.thumb_px
        nxt = next((s for s in steps if s > px), steps[-1]) if d > 0 else next((s for s in reversed(steps) if s < px), steps[0])
        self.browser.set_thumb_size(nxt)
        self.loader.reset(nxt)
        self.browser.model.clear_thumbs()
        self.browser.view().viewport().update()
        self.s.set('browse.thumb_size', nxt)
        self.browser._schedule_visible()
        self.status_msg(f'Miniatury {nxt} px')

    def act_slideshow(self):
        listed = self.mode != 'viewer'
        if listed and not self.enter_viewer():
            return
        if not self.isFullScreen():
            self.toggle_fullscreen()
            self._fs_from_browser = listed      # Esc vrátí tam, odkud prezentace vyšla
        self.viewer.toggle_slideshow()

    def act_quicklook(self):
        e = self.browser.current_entry()
        if e is None or e.kind in ('parent', 'dir', 'archive'):
            return
        from .quicklook import QuickLook
        QuickLook(self).run()

    def act_reset_layout(self):
        self.s.set_section('Layout', {})
        self.reset_panes()
        self.status_msg('Rozložení oken je výchozí; pořadí a šířky panelů se srovnají po restartu programu.')

    def act_clear_cache(self):
        self.cache.clear()
        self.status_msg('Cache miniatur vymazána')

    def act_rebuild_thumbs(self):
        if self.cwd:
            self.cache.forget_prefix(self.cwd)
            self.browser.model.clear_thumbs()
            self.loader.reset()
            self.refresh(quiet=True)

    # ---------- oblíbené ----------
    def act_fav_add(self):
        if not self.cwd:
            return
        favs = self.s.favorites()
        if any(os.path.normcase(p) == os.path.normcase(self.cwd) for _, p in favs):
            self.status_msg('Složka už v oblíbených je.')
            return
        default = os.path.basename(self.cwd.rstrip('\\/')) or self.cwd
        name, ok = QInputDialog.getText(self, 'Přidat do oblíbených', 'Název:', text=default)
        if ok and name:
            favs.append((name, self.cwd))
            self.s.set_favorites(favs)
            self.favs.set_items(favs)
            self.status_msg(f'Přidáno do oblíbených (Ctrl+{len(favs)})' if len(favs) <= 9 else 'Přidáno do oblíbených')

    def act_fav_edit(self):
        favs = dialogs.edit_favorites(self, self.s.favorites())
        if favs is not None:
            self.s.set_favorites(favs)
            self.favs.set_items(favs)

    # ---------- kontextové menu ----------
    def _viewer_menu(self):
        from PySide6.QtGui import QCursor
        m = QMenu(self)
        ids = ['back_to_list', 'fullscreen', '-', 'zoom_toggle', 'zoom_fit', 'zoom_100', '-', 'rotate_left',
               'rotate_right', 'flip_h', 'crop', 'resize', 'color_depth', 'grayscale', 'enhance', '-', 'rate',
               'undo', 'save',
               'save_as', 'print', 'copy', '-', 'info', 'edit_ext', 'open_in', 'open_default', 'delete']
        for aid in ids:
            self._menu_item(m, aid)
        self.qa['crop'].setEnabled(self.viewer.view.sel is not None)
        m.exec(QCursor.pos())
        self.qa['crop'].setEnabled(True)

    def _browser_menu(self, pos):
        m = QMenu(self)
        e = self.browser.current_entry()
        ids = ['view_image', 'open_in', 'open_default', 'edit_ext', '-', 'copy_to', 'move_to', 'rename', 'delete', '-', 'copy', 'cut',
               'paste', 'copy_path', '-', 'rate', 'save_as', 'batch', 'print', 'contact_sheet', '-', 'info',
               'show_in_explorer', 'set_wallpaper', '-', 'new_folder', 'fav_add', 'refresh']
        if e is None or e.kind in ('parent', 'dir'):
            ids = ['paste', 'new_folder', 'fav_add', 'refresh', '-', 'show_in_explorer']
        for aid in ids:
            self._menu_item(m, aid)
        m.exec(pos)

    def _menu_item(self, m, aid):
        if aid == '-':
            m.addSeparator()
        elif aid == 'rate':
            sub = m.addMenu('Hodnocení a štítky')
            for a in ('rate_1', 'rate_2', 'rate_3', 'rate_4', 'rate_5', 'rate_0', '-', 'label_red', 'label_yellow',
                      'label_green', 'label_blue', 'label_purple', 'label_none', '-', 'tags_edit', 'describe', 'note'):
                sub.addSeparator() if a == '-' else sub.addAction(self.qa[a])
        elif aid in self.qa:
            m.addAction(self.qa[aid])
