"""Akce nad obrázkem: otočení, ořez, změna velikosti a barev, uložení, převod, tisk, informace, nápověda."""
import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from ..core import batch, imageio, jpegexif, multiframe, ops, outside, saveimg, vfs
from . import dialogs
from .busy import busy

GEOM = ops.GEOM
GEOM_LABEL = {'rotate_left': 'Otočeno doleva', 'rotate_right': 'Otočeno doprava', 'rotate_180': 'Otočeno o 180°',
              'flip_h': 'Překlopeno vodorovně', 'flip_v': 'Překlopeno svisle'}


class ImageActions:
    def _image_handlers(self):
        v = self.viewer
        h = {aid: (lambda a=aid: self.act_geom(a)) for aid in GEOM}
        h.update({
            'save': self.act_save, 'save_as': self.act_save_as, 'batch': self.act_batch, 'print': self.act_print,
            'undo': self.act_undo, 'redo': self.act_redo, 'revert': v.revert, 'journal_clear': self.act_journal_clear,
            'dropped_edits': lambda: self.drafts.show_dropped(),
            'crop': self.act_crop, 'resize': self.act_resize, 'canvas': self.act_canvas, 'rotate_any': self.act_rotate_any,
            'grayscale': lambda: self.edit(ops.grayscale, 'Stupně šedi'),
            'negative': lambda: self.edit(ops.invert, 'Negativ'),
            'auto_adjust': lambda: self.edit(ops.auto_adjust, 'Úrovně vyrovnány'),
            'sharpen': lambda: self.edit(ops.sharpen, 'Doostřeno'),
            'blur': lambda: self.edit(ops.blur, 'Rozmazáno'),
            'sepia': lambda: self.edit(ops.sepia, 'Sépie'),
            'flatten': lambda: self.edit(ops.flatten, 'Průhlednost odstraněna'),
            'color_depth': self.act_depth, 'enhance': self.act_enhance, 'strip_meta': lambda: None,
            'zoom_in': lambda: self._zoom(lambda w: w.zoom_step(1)),
            'zoom_out': lambda: self._zoom(lambda w: w.zoom_step(-1)),
            'zoom_toggle': lambda: self._zoom(lambda w: w.toggle_zoom()),
            'zoom_fit': lambda: self._zoom(lambda w: w.apply_fit('fit')),
            'zoom_100': lambda: self._zoom(lambda w: (setattr(w, '_user_zoomed', True), w.set_zoom(1.0))),
            'zoom_width': lambda: self._zoom(lambda w: w.apply_fit('width')),
            'keep_zoom': lambda: self.s.set('view.keep_zoom', self.qa['keep_zoom'].isChecked()),
            'loupe': lambda: self.status_msg('Lupa: v prohlížeči podržte klávesu Z'),
            'info': self.act_info, 'format_info': self.act_format_info, 'settings': self.act_settings,
            'keys_help': lambda: dialogs.KeysHelp(self, self.keymap).exec(),
            'palette': self.act_palette, 'tour': self.act_tour, 'tutorials': self.act_tutorials,
            'formats_help': lambda: dialogs.FormatsDialog(self).exec(),
            'about': lambda: dialogs.about(self, self.paths),
        })
        return h

    def _zoom(self, fn):
        if self.mode != 'viewer' and not self.enter_viewer():
            return
        fn(self.viewer.view)

    def _ensure_viewer(self):
        """Je v prohlížeči obrázek, který jde upravit? Na načítaný se počká."""
        if self.mode != 'viewer' and not self.enter_viewer():
            self.status_msg('Vyberte obrázek.')
            return False
        if self.viewer.ready():
            return True
        self.status_msg('Úprava se neprovedla: obrázek se nestihl načíst.' if self.viewer.loading()
                        else 'Tento soubor nejde upravit.')
        return False

    def edit(self, fn, label, geom=None):
        if self._ensure_viewer():
            self.viewer.apply(fn, label, geom)

    # ---------- geometrie ----------
    def act_geom(self, aid):
        if self.mode == 'viewer':
            self.edit(GEOM[aid], GEOM_LABEL[aid], geom=aid)
            if self.viewer.lossless_jpeg_possible():
                self.status_msg(GEOM_LABEL[aid] + ' – Ctrl+S uloží bezztrátově')
            return
        ents = [e for e in self._real_targets('otočení') if e.kind == 'file' and e.fmt
                and (e.fmt.cat == 'image' or multiframe.is_pdf(e) and aid in multiframe.TURN)]
        if not ents:
            return
        jpegs = [e for e in ents if e.fmt.id == 'jpeg']
        pdfs = [e for e in ents if multiframe.is_pdf(e)]
        others = [e for e in ents if e.fmt.id != 'jpeg' and e.fmt.writable and e not in pdfs]
        if (others or pdfs) and QMessageBox.question(
                self, 'Otočit soubory', f'{len(others) + len(pdfs)} souborů není JPEG. PNG, TIFF a BMP se otočí bez ztráty '
                'kvality, WebP a AVIF se překódují. PDF, vícestránkové TIFF a animace se otočí celé. Pokračovat?') \
                != QMessageBox.StandardButton.Yes:
            others, pdfs = [], []
        errors = []
        rec = self.rec(GEOM_LABEL[aid])
        for e in jpegs:
            try:
                rec.will_write(e.real)
                jpegexif.apply_op_to_file(e.real, aid)
            except (OSError, ValueError) as ex:
                errors.append(f'{e.name}: {ex}')
        for e in others + pdfs:
            try:
                rec.will_write(e.real)
                self._turn_file(e, aid)
            except Exception as ex:   # noqa: BLE001 – vadný soubor nezastaví ostatní
                errors.append(f'{e.name}: {ex}')
        rec.commit()
        others += pdfs
        for e in jpegs + others:
            self.viewer.decoder.invalidate(e.vpath)
        self.status_msg(f'{GEOM_LABEL[aid]}: {len(jpegs) + len(others) - len(errors)} souborů'
                        + (' (JPEG bezztrátově)' if jpegs else '') + ' – Ctrl+Z vrátí')
        if errors:
            QMessageBox.warning(self, 'Otočit', '\n'.join(errors[:20]))
        self.refresh(quiet=True)

    def _turn_file(self, e, aid):
        """Otočí soubor na disku celý: všechny strany PDF a TIFF, všechny snímky animace, všechny velikosti ikony."""
        keep = self.s.get('files.keep_meta')
        if multiframe.is_pdf(e):
            multiframe.rotate_pdf(e.real, multiframe.TURN[aid])
            return
        if multiframe.count(e.real)[0] > 1:
            multiframe.transform(e.real, GEOM[aid], keep_meta=keep)
            return
        doc = imageio.open_doc(e)
        try:
            im = GEOM[aid](imageio.render(doc, 0, exif_rotate=True))
            opts = saveimg.same_format_opts(doc._pil, e.fmt.write)
        finally:
            doc.close()
        saveimg.save(im, e.real, e.fmt.write, opts, keep, same_file=True)

    def act_crop(self):
        if not self._ensure_viewer():
            return
        sel = self.viewer.view.sel
        if sel is None:
            self.status_msg('Nejdřív vyberte oblast: táhněte pravým tlačítkem (nebo Shift + levým).')
            return
        box = (sel.x(), sel.y(), sel.x() + sel.width(), sel.y() + sel.height())
        self.viewer.apply(lambda im: ops.crop(im, box), f'Oříznuto na {sel.width()} × {sel.height()}')

    def act_resize(self):
        if not self._ensure_viewer():
            return
        from .dlg_image import ResizeDialog
        d = ResizeDialog(self, self.viewer.cur)
        if d.exec():
            w, h, method, dpi = d.values()
            self.viewer.apply(lambda im: ops.resize(im, w, h, method, dpi), f'Nová velikost {w} × {h}')

    def act_canvas(self):
        if not self._ensure_viewer():
            return
        from .dlg_image import CanvasDialog
        d = CanvasDialog(self, self.viewer.cur)
        if d.exec():
            w, h, anchor, color = d.values()
            self.viewer.apply(lambda im: ops.canvas(im, w, h, anchor, color), f'Plátno {w} × {h}')

    def act_rotate_any(self):
        if not self._ensure_viewer():
            return
        from PySide6.QtWidgets import QInputDialog
        ang, ok = QInputDialog.getDouble(self, 'Otočit', 'Úhel ve stupních (kladný = po směru hodinek):', 1.0,
                                         -360, 360, 2)
        if ok and ang:
            self.viewer.apply(lambda im: ops.rotate_any(im, ang), f'Otočeno o {ang}°')

    def act_depth(self):
        if not self._ensure_viewer():
            return
        from .dlg_image import DepthDialog
        d = DepthDialog(self, self.viewer.cur)
        if d.exec():
            target, dither = d.values()
            self.viewer.apply(lambda im: ops.color_depth(im, target, dither), f'Barevná hloubka: {d.label()}')

    def act_enhance(self):
        if not self._ensure_viewer():
            return
        from .dlg_image import EnhanceDialog
        d = EnhanceDialog(self, self.viewer.cur)
        if d.exec():
            b, c, g, s = d.values()
            self.viewer.apply(lambda im: ops.enhance(im, b, c, g, s), 'Barvy upraveny')

    # ---------- uložení a převod ----------
    def act_save(self):
        if self.mode != 'viewer':
            self.status_msg('Uložit lze upravený obrázek v prohlížeči; převod souborů: F9 nebo Ctrl+B.')
            return
        self.viewer.save()

    def _source_image(self):
        """(entry, PIL obrázek) pro uložení jako / tisk – upravený v prohlížeči, jinak načtený ze souboru."""
        if self.mode == 'viewer' and self.viewer.ready():
            return self.viewer.current_entry(), self.viewer.cur
        ents = [e for e in self.targets() if e.kind == 'file']
        if not ents:
            return None, None
        try:
            doc = imageio.open_doc(ents[0])
            im = imageio.render(doc, 0, exif_rotate=self.s.get('view.exif_rotate'))
            doc.close()
            return ents[0], im
        except imageio.LoadError as ex:
            QMessageBox.warning(self, 'Načtení', str(ex))
            return None, None

    def act_save_as(self):
        if self.mode == 'browser' and len(self.targets()) > 1:
            self.act_batch()
            return
        e, im = self._source_image()
        if im is None:
            return
        from .dlg_save import SaveAsDialog
        folder = self.cwd if self.cwd and vfs.split_vpath(self.cwd)[1] is None else os.path.expanduser('~')
        if e is not None and e.inner is None:
            folder = os.path.dirname(e.real)
        pages, animated = self._page_count(e)
        d = SaveAsDialog(self, im, e, folder, self.s, self.qa['strip_meta'].isChecked(), pages, animated)
        if not d.exec():
            return
        path, writer, opts, keep = d.values()
        if d.whole():
            self._save_all_pages(e, path, writer, opts, keep)
            return
        try:
            with self.rec('Uložit jako') as rec, busy():
                rec.will_write(path)
                n = saveimg.save(im, path, writer, opts, keep, pixels_oriented=self.s.get('view.exif_rotate'))
        except Exception as ex:   # noqa: BLE001 – chyba kodéru se ukáže uživateli
            QMessageBox.warning(self, 'Uložit jako', f'Uložení se nezdařilo:\n{ex}')
            return
        from ..core.meta import short_size
        self.status_msg(f'Uloženo: {os.path.basename(path)} ({short_size(n)})')
        self.viewer.exported = path
        if self.mode == 'viewer' and e is not None and os.path.normcase(path) == os.path.normcase(e.real):
            self.viewer.forget_edits()
            self._after_save(path)
        elif os.path.normcase(os.path.dirname(path)) == os.path.normcase(self.cwd or ''):
            self.refresh(quiet=True)

    def _page_count(self, e):
        """(počet stran, je to animace) souboru; otevřený v prohlížeči se znovu nečte."""
        r = self.viewer.result
        if self.mode == 'viewer' and r is not None and r.doc is not None:
            return r.doc.pages, r.doc.animated
        try:
            doc = imageio.open_doc(e)
            doc.close()
            return doc.pages, doc.animated
        except imageio.LoadError:
            return 1, False

    def _save_all_pages(self, e, path, writer, opts, keep):
        """Uložit jako se všemi stranami: strana upravená v prohlížeči jde s úpravou, ostatní ze souboru."""
        edited = {self.viewer.page: self.viewer.cur} if self.mode == 'viewer' and self.viewer.modified else {}
        job = batch.BatchJob([e], os.path.dirname(path), writer, opts, os.path.splitext(os.path.basename(path))[0], None,
                             keep, self.s.get('view.exif_rotate'),
                             'overwrite' if writer in saveimg.MULTIPAGE else 'rename', edited=edited)
        with self.rec('Uložit jako') as rec, busy():
            out, errors = batch.run(job, None, rec)
        if errors:
            QMessageBox.warning(self, 'Uložit jako', '\n'.join(errors))
        elif out:
            self.viewer.exported = out[0]
            self.status_msg(f'Uloženo: {os.path.basename(out[0])}' + (f' až {os.path.basename(out[-1])}' if len(out) > 1 else ''))
        self.refresh(quiet=True)

    def _after_save(self, path):
        self.viewer.decoder.invalidate()
        self.refresh(quiet=True)
        if self.mode == 'viewer':
            self.viewer.set_files(self.browser.model.entries)
            idx = next((i for i, x in enumerate(self.viewer.files) if os.path.normcase(x.real) == os.path.normcase(path)), -1)
            if idx >= 0:
                self.viewer.reload(idx)

    def act_batch(self):
        ents = [e for e in (self.browser.selected_entries() if self.mode == 'browser' else self.targets())
                if e.kind == 'file' and e.fmt and e.fmt.read not in ('archive', 'shell')]
        if len(ents) <= 1 and self.mode == 'browser':
            all_files = [e for e in self.browser.model.entries if e.kind == 'file' and e.fmt
                         and e.fmt.read not in ('archive', 'shell')]
            ents = all_files if len(ents) <= 1 else ents
        if not ents:
            self.status_msg('Ve složce nejsou obrázky k převodu.')
            return
        from .dlg_save import BatchDialog
        BatchDialog(self, ents, self.s).exec()
        self.refresh(quiet=True)

    def act_print(self):
        from .printing import print_entries, print_image
        if self.mode == 'viewer' and self.viewer.ready():
            e = self.viewer.current_entry()
            print_image(self, self.viewer.cur, e.name if e else '', self.s)
            return
        ents = [e for e in self.targets() if e.kind == 'file']
        if ents:
            print_entries(self, ents, self.s)

    # ---------- informace a nastavení ----------
    def act_info(self):
        from .infowin import InfoDialog
        if self.mode == 'viewer':
            e, r = self.viewer.current_entry(), self.viewer.result
        else:
            e = self.browser.current_entry()
            r = self.viewer.decoder.cached(e, 0) if e else None
        if e is None or e.kind == 'parent':
            return
        InfoDialog(self, e, r, self.viewer.cur if self.mode == 'viewer' else None).exec()

    def act_format_info(self):
        e = self.viewer.current_entry() if self.mode == 'viewer' else self.browser.current_entry()
        dialogs.FormatsDialog(self, e.fmt if e and e.fmt else None).exec()

    def act_tutorials(self, number=0):
        """Tutoriály mají vlastní proces a cvičnou složku, takže vedle nich jde dál pracovat a nic skutečného se jim neplete."""
        if self.tutorial is not None and self.tutorial.poll() is None:
            self.status_msg('Tutoriály už běží ve vlastním okně.')
            return
        packed = getattr(sys, 'frozen', False)
        argv = [sys.executable] + ([] if packed else ['-m', 'picsviewer'])
        try:
            self.tutorial = outside.start([*argv, '--tutorial', str(number), '--home', str(self.paths.home)],
                                          cwd=None if packed else Path(__file__).parents[2])
            self.status_msg('Tutoriály se otevírají ve vlastním okně…')
        except OSError as e:
            self.status_msg(f'Tutoriály se nepodařilo spustit: {e}')

    def act_tour(self, topic=None):
        from .ukazky import tour
        return tour.show(self, topic)

    def act_palette(self, run=True):
        from .palette import Palette
        d = Palette(self)
        if run:
            d.exec()
        return d

    def act_settings(self, focus_key=None):
        from .dlg_settings import SettingsDialog
        d = SettingsDialog(self, self.s, self.keymap)
        if focus_key:
            d.focus(focus_key)
        if d.exec():
            from ..actions import Keymap
            self.keymap = Keymap(self.s.section('Keys'))
            if d.keys_changed:
                QMessageBox.information(self, 'Nastavení', 'Změny klávesových zkratek se projeví po restartu programu.')
            self.apply_settings()
            try:
                self.s.save()
            except OSError:
                pass
