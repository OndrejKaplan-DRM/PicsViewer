"""Úpravy otevřeného obrázku: historie kroků, Zpět a Znovu, dotaz na neuložené změny, uložení a porovnání před / po.

Je to část prohlížeče (ui/viewer.py). Úpravy pracují nad obrázkem v plném rozlišení a původním režimu barev (16 b zůstane
16 b). Otočení JPEG se při uložení zapíše bezztrátově jako příznak EXIF, pokud nebyla jiná úprava.
"""
import os

from ..core import activity, imageio, jpegexif, multiframe, photoinfo, safeio, saveimg, versions, vfs
from .busy import busy
from .decoder import decode, stamp_of
from .thumbloader import pil_to_qimage


class EditState:
    """Jeden krok historie úprav: popis, obrázek a co se s ním stalo (kvůli bezztrátovému JPEG)."""
    __slots__ = ('label', 'img', 'geom', 'pixel')

    def __init__(self, label, img, geom=(), pixel=False):
        self.label, self.img, self.geom, self.pixel = label, img, list(geom), pixel

    def mb(self):
        im = self.img
        return im.width * im.height * max(1, len(im.getbands())) * (2 if im.mode in ('I;16', 'I', 'F', 'RGB;16') else 1) / 2**20


class EditMixin:
    """Metody ViewerPane; stav (`hist`, `hpos`, `result`, `view`) zakládá prohlížeč."""

    @property
    def cur(self):
        return self.hist[self.hpos].img if self.hist else None

    @property
    def geom_ops(self):
        return self.hist[self.hpos].geom if self.hist else []

    @property
    def pixel_edit(self):
        return self.hist[self.hpos].pixel if self.hist else False

    @property
    def modified(self):
        return self.hpos > 0

    def _set_history(self, hist, pos=0):
        self.hist, self.hpos = hist, pos
        self.history_changed.emit()

    def can_edit(self):
        r = self.result
        return self.cur is not None and r is not None and not r.error and not r.draft

    def apply(self, fn, label, geom=None, refit=True):
        if not self.can_edit():
            return False
        self.stop_animation()
        st = self.hist[self.hpos]
        self.push(EditState(label, fn(st.img), st.geom + [geom] if geom else st.geom, st.pixel or not geom), refit)
        self.action.emit(f'status:{label} – Ctrl+Z vrátí')
        e = self.current_entry()
        activity.get().log('uprava', label, e.real if e else '')
        return True

    def push(self, state, refit=True):
        """Další krok úprav; vrácené kroky za ním zmizí."""
        del self.hist[self.hpos + 1:]
        self.hist.append(state)
        self.hpos += 1
        self._trim()
        self._refresh(refit)
        self.history_changed.emit()

    def _trim(self):
        """Původní stav zůstává vždy; nejstarší mezikroky ustoupí limitu počtu a paměti."""
        steps = self.settings.get('edit.undo_steps')
        cap = self.settings.get('edit.undo_mb')
        while len(self.hist) > 2 and (len(self.hist) - 1 > steps or sum(h.mb() for h in self.hist[1:]) > cap):
            del self.hist[1]
            self.hpos -= 1

    def _refresh(self, refit=True):
        disp = imageio.to_display(self.cur, self.settings.get('view.color_manage'))
        self.view.set_image(pil_to_qimage(disp), None, keep_view=not refit)
        self._update_overlay()
        self._emit_status()

    def goto_state(self, i):
        """Skok na libovolný krok historie (panel Historie, rozbalovací nabídka Zpět/Znovu)."""
        if not self.hist or not 0 <= i < len(self.hist) or i == self.hpos:
            return False
        geom_changed = self.hist[i].img.size != self.cur.size
        self.hpos = i
        self._refresh(refit=geom_changed)
        self.history_changed.emit()
        return True

    def undo_step(self):
        """Vrátí krok úprav. False = v paměti není co vracet (volající zkusí deník souborů)."""
        if self.hpos == 0:
            return False
        label = self.hist[self.hpos].label
        self.goto_state(self.hpos - 1)
        self.action.emit(f'status:Vráceno: {label}  (Ctrl+Y znovu)')
        return True

    def redo_step(self):
        if self.hpos >= len(self.hist) - 1:
            return False
        self.goto_state(self.hpos + 1)
        self.action.emit(f'status:Znovu: {self.hist[self.hpos].label}  (Ctrl+Z vrátí)')
        return True

    def revert(self):
        if self.modified:
            self.goto_state(0)
            self.action.emit('status:Obrázek vrácen do stavu na disku (Ctrl+Y vrátí úpravy)')

    def history_labels(self):
        return [h.label for h in self.hist]

    def confirm_leave(self):
        if not self.modified:
            return True
        if not self.settings.get('view.confirm_unsaved'):
            return self.abandon()
        from PySide6.QtWidgets import QMessageBox
        e = self.current_entry()
        how = ('přes otevřený soubor' if self.settings.get('files.save_mode') == 'overwrite' or not e
               else f'jako {os.path.basename(versions.next_path(e.real))} (originál zůstane)')
        b = QMessageBox.question(self, 'Neuložené změny',
                                 f'Obrázek „{e.name if e else ""}“ byl upraven.\nUložit změny {how}?',
                                 QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                 | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if b == QMessageBox.StandardButton.Cancel:
            return False
        if b == QMessageBox.StandardButton.Save:
            return bool(self.save())               # zrušené okno Uložit jako znamená zůstat u rozdělané práce
        return self.abandon()

    def abandon(self):
        """Uživatel úpravy nechce. Hlavní okno z nich ještě odloží zálohu (ui/draftkeeper.py)."""
        if self.modified:
            self.abandoned.emit()
        self.discard_edits()
        return True

    def forget_edits(self):
        """Úpravy jsou uložené: historie začíná znovu, obrazovka zůstává."""
        if self.hist:
            self._set_history(self.hist[:1])

    def discard_edits(self):
        """Úpravy zmizí i z obrazovky, jinak by se při návratu k obrázku tvářily jako uložené."""
        shown, r = self.modified, self.result
        self.forget_edits()
        if shown and r is not None and not r.error:
            self.view.set_image(r.qimg, r.fit)

    def _save_elsewhere(self):
        self.exported = None
        self.action.emit('save_as')
        return self.exported

    def lossless_jpeg_possible(self):
        e = self.current_entry()
        return (e is not None and not e.inner and e.fmt and e.fmt.id == 'jpeg' and self.geom_ops
                and not self.pixel_edit and self.settings.get('files.jpeg_lossless_rotate')
                and self.settings.get('view.exif_rotate') and os.path.isfile(e.real))

    def save(self, overwrite=None):
        """Uloží úpravy. Výchozí (files.save_mode = version) jako novou verzi vedle originálu (Foto_v02.0.jpg),
        originál zůstane nedotčený; overwrite=True přepíše otevřený soubor (Zpět ho vrátí).
        Vrátí cestu, None (není co / nejde) nebo False (chyba)."""
        e = self.current_entry()
        if e is None or not self.modified:
            self.action.emit('status:Není co uložit')
            return None
        if e.inner or not e.fmt or not e.fmt.writable:
            return self._save_elsewhere()
        if multiframe.is_pdf(e) and not multiframe.only_rotated(self.geom_ops, self.pixel_edit):
            self.action.emit('status:Do PDF jde zapsat jen otočení strany; upravenou stranu uložte jako obrázek')
            return self._save_elsewhere()
        if overwrite is None:
            overwrite = self.settings.get('files.save_mode') == 'overwrite'
        if overwrite and self._changed_outside(e):
            from .dialogs import ask_changed_outside
            how = ask_changed_outside(self, e.real, os.path.basename(versions.next_path(e.real)), bool(self.journal))
            if not how:
                return False
            overwrite = how == 'over'
        asked, frames = overwrite, 1
        if self.pixel_edit:                        # snímek animace nesmí přepsat celou animaci
            frames, fmt = multiframe.count(e.real)
            overwrite = overwrite and (frames < 2 or fmt in ('TIFF', 'ICO'))
        target = e.real if overwrite else versions.next_path(e.real)
        steps = ', '.join(h.label for h in self.hist[1:self.hpos + 1])[:80]
        rec = self.journal.record('Uložení úprav' if overwrite else 'Nová verze') if self.journal else None
        try:
            if rec:
                rec.quiet = True
                rec.will_write(target)
            with busy():
                how = self._write(e, target, overwrite)
        except Exception as ex:   # noqa: BLE001 – chyba kodéru i disku se ukáže uživateli
            if rec:
                rec.commit()
            activity.get().log('chyba', f'Uložení se nezdařilo: {ex}', target)
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, 'Uložení se nezdařilo', f'{target}\n\n{ex}')
            return False
        if rec:
            rec.e.label = (f'Uložení ({steps})' if overwrite else f'Nová verze {os.path.basename(target)} ({steps})')
            rec.commit()
        activity.get().log('ulozeno' if overwrite else 'verze', f'{steps} → {os.path.basename(target)} ({how})', target,
                           z=e.real, kroky=steps)
        self.forget_edits()
        self.action.emit(f'saved:{target}')
        if overwrite:
            self.action.emit(f'status:Uloženo {how}: {e.name}'
                             + (' – Ctrl+Z vrátí soubor do stavu před uložením' if self.journal else ''))
        elif asked:
            self.action.emit(f'status:{e.name} má {frames} snímků a přepsáním by se ztratily: upravený snímek je uložený '
                             f'zvlášť jako {os.path.basename(target)}')
        else:
            self.action.emit(f'status:Uloženo jako {os.path.basename(target)} ({how}); originál {e.name} beze změny')
        return target

    def _changed_outside(self, e):
        """True = na disku je jiný obraz než ten, který se otevřel (mezitím ho uložil jiný program).

        Stejný obraz znamená, že se změnily jen údaje (hodnocení, autor): ty se převezmou z disku a neptá se."""
        if stamp_of(e) in (None, self.result.stamp):
            return False
        now, first = decode(e, self.page, None, self.decoder.opts).pil, self.hist[0].img
        if now is None or (now.mode, now.size) != (first.mode, first.size) or now.tobytes() != first.tobytes():
            return True
        photoinfo.take_over(self.cur, now)
        return False

    def _write(self, e, target, overwrite):
        """Zapíše úpravy do `target` a vrátí popis, jak se ukládalo."""
        keep, oriented = self.settings.get('files.keep_meta'), self.settings.get('view.exif_rotate')
        if self.lossless_jpeg_possible():
            with open(e.real, 'rb') as fh:
                data = fh.read()
            cur = imageio.exif_orientation(self.result.doc._pil) if self.result.doc and self.result.doc._pil else 1
            safeio.write_bytes(target, jpegexif.set_orientation_bytes(data, jpegexif.compose_ops(cur, self.geom_ops)))
            return 'bezztrátově (EXIF)'
        try:
            how = multiframe.save_edit(e, target, self.cur, self.page, self.geom_ops, self.pixel_edit, keep, oriented)
            if how:
                return f'{e.fmt.name}, {how}'
        except multiframe.NotPossible:
            if overwrite:
                raise
        src = self.result.doc._pil if self.result.doc is not None else None
        opts = saveimg.same_format_opts(src, e.fmt.write) if src is not None else saveimg.default_opts(e.fmt.write)
        if not overwrite and keep:
            self._fresh_xmp(e.real)
        saveimg.save(self.cur, target, e.fmt.write, opts, keep, pixels_oriented=oriented, same_file=overwrite)
        return f'{e.fmt.name}' + (f', kvalita {opts["quality"]}' if 'quality' in opts else '')

    def before_after(self):
        """Klávesa O: porovnat PŘED / PO. PŘED = stav před úpravami, jinak originál otevřené verze Foto_vRR.I."""
        e = self.current_entry()
        if e is None or self.view.img is None:
            return None
        if self.view.ba_img is None:
            img, title = None, 'PŘED'
            if self.modified:
                img = pil_to_qimage(imageio.to_display(self.hist[0].img, self.settings.get('view.color_manage')))
                title = 'PŘED (na disku)'
            elif not e.inner and versions.is_version(e.real) and versions.original_of(e.real):
                orig = versions.original_of(e.real)
                try:
                    doc = imageio.open_doc(vfs.entry_for(orig))
                    im = imageio.render(doc, 0, exif_rotate=self.settings.get('view.exif_rotate'))
                    doc.close()
                    img = pil_to_qimage(imageio.to_display(im, self.settings.get('view.color_manage')))
                    title = f'ORIGINÁL {os.path.basename(orig)}'
                except imageio.LoadError:
                    img = None
            if img is None:
                self.action.emit('status:Před / po: zatím není s čím porovnat – udělejte úpravu, nebo otevřete verzi Foto_v02.0…')
                return None
            self.view.set_before(img, title)
        mode = self.view.ba_cycle()
        if mode is None:
            self.view.ba_off()
        from .beforeafter import LABELS
        self.action.emit(f'status:{LABELS[mode]}  (O přepne dál)')
        return mode

    def _fresh_xmp(self, path):
        """Nová verze nese hodnocení a štítky originálu v podobě, jakou mají na disku teď (ne při otevření)."""
        try:
            from ..core.aidetect import read_blocks
            fresh = read_blocks(path).xmp
            if fresh:
                self.cur.info['xmp'] = fresh[0]
        except (OSError, ValueError):
            pass
