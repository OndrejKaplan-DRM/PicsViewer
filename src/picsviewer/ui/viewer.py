"""Prohlížeč: listování souborů, strany a snímky, animace, prezentace, úpravy se Zpět/Znovu a uložení.

Úpravy pracují nad obrázkem v plném rozlišení a původním režimu barev (16 b zůstane 16 b).
Otočení JPEG se při uložení zapíše bezztrátově jako příznak EXIF, pokud nebyla jiná úprava.
"""
import os

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..core import activity, imageio, jpegexif, meta, multiframe, photoinfo, safeio, saveimg, versions, vfs
from .busy import busy
from .decoder import DecodeService, decode, stamp_of
from .imageview import ImageView
from .thumbloader import pil_to_qimage

class EditState:
    """Jeden krok historie úprav: popis, obrázek a co se s ním stalo (kvůli bezztrátovému JPEG)."""
    __slots__ = ('label', 'img', 'geom', 'pixel')

    def __init__(self, label, img, geom=(), pixel=False):
        self.label, self.img, self.geom, self.pixel = label, img, list(geom), pixel

    def mb(self):
        im = self.img
        return im.width * im.height * max(1, len(im.getbands())) * (2 if im.mode in ('I;16', 'I', 'F', 'RGB;16') else 1) / 2**20


class ViewerPane(QWidget):
    status = Signal(dict)
    current_changed = Signal(object)      # Entry
    action = Signal(str)
    loaded = Signal(object)               # Result
    history_changed = Signal()
    abandoned = Signal()                  # úpravy se zahazují; ještě jsou v paměti

    def __init__(self, keymap, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.view = ImageView(keymap, self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.view)
        self.sortbar = QLabel()      # rychlé třídění: cíle kláves 1–9
        self.sortbar.setWordWrap(True)
        self.sortbar.setStyleSheet('QLabel{background:#fff8d6;color:#202020;border-top:1px solid #c8b060;padding:3px 6px}')
        self.sortbar.hide()
        lay.addWidget(self.sortbar)
        self.decoder = DecodeService(settings.get('perf.cache_mb'))
        self.decoder.done.connect(self._on_done)
        self.files = []
        self.guest = None              # upravovaný soubor, který v seznamu složky není (jiná složka, filtr, smazaný)
        self.index = -1
        self.page = 0
        self.result = None
        self.hist, self.hpos = [], 0   # historie úprav aktuálního obrázku; hist[0] = jak je na disku
        self.anim_doc, self.anim_frame = None, 0
        self.anim_timer = QTimer(self, singleShot=True, timeout=self._anim_tick)
        self.slide_timer = QTimer(self, timeout=self._slide_tick)
        self.fullscreen = False
        self.journal = None        # FileJournal, nastaví hlavní okno
        self.exported = None       # kam zapsalo poslední „Uložit jako“ (None = zrušeno)
        self.view.action.connect(self.action)
        self.view.zoom_changed.connect(lambda z: self._emit_status())
        self.apply_settings()

    def apply_settings(self):
        s = self.settings
        v = self.view
        v.fit_mode = s.get('view.fit')
        v.checker = s.get('view.checker')
        v.smooth_up = s.get('view.smooth_up')
        v.wheel_mode = s.get('view.wheel')
        v.loupe_zoom = s.get('view.loupe')
        from PySide6.QtGui import QColor
        v.bg = QColor(s.get('view.fs_bg') if self.fullscreen else s.get('view.bg'))
        self.decoder.opts.update(exif_rotate=s.get('view.exif_rotate'), color_manage=s.get('view.color_manage'),
                                 raw_full=s.get('view.raw_full'))
        self.decoder.set_cache_mb(s.get('perf.cache_mb'))
        v.update()

    # ---------- seznam souborů ----------
    def set_files(self, entries):
        cur = self.current_entry()
        self.files = [e for e in entries if e.kind in ('file', 'archive')]
        self.guest = None
        if cur is not None:
            at, self.index = self.index, self._position(cur)
            if self.index < 0 and self.modified:       # neuložené úpravy nesmí přijít o soubor, ke kterému patří
                self.guest, self.index = cur, min(at, len(self.files))
                self.files.insert(self.index, cur)

    def _position(self, entry):
        return next((i for i, e in enumerate(self.files) if e.vpath == entry.vpath), -1)

    def renamed(self, old, entry):
        """Otevřený soubor dostal jiné jméno: obrázek, úpravy i místo v seznamu zůstávají."""
        if self.current_entry() is not None and self.current_entry().vpath == old.vpath:
            self.files[self.index] = entry
            if self.result is not None:
                self.result.entry = entry

    def current_entry(self):
        return self.files[self.index] if 0 <= self.index < len(self.files) else None

    def show_entry(self, entry):
        idx = self._position(entry)
        if idx < 0:
            self.files.append(entry)
            idx = len(self.files) - 1
        return self.open_index(idx, self.page if idx == self.index else 0)

    def open_index(self, i, page=0, force=False):
        if not self.files:
            return False
        i = max(0, min(i, len(self.files) - 1))
        if i == self.index and page == self.page and self.result is not None and not force:
            return True
        e = self.files[i]
        if not self.confirm_leave():
            return False
        if self.guest is not None and self.guest.vpath != e.vpath:
            self.files.remove(self.guest)
            self.guest = None
        i = self._position(e)                          # uložení seznam změnilo (přibyla nová verze)
        if i < 0:
            self.files.append(e)
            i = len(self.files) - 1
        self.stop_animation()
        self.index, self.page = i, page
        self.result = None
        self.view.ba_off()
        self._set_history([])
        self.current_changed.emit(e)
        r = self.decoder.cached(e, page)
        if r is not None:
            self._show(r)
        else:
            self.view.set_message('Načítám…' if self.view.img is None else '')
            self.decoder.request(e, page, self.view.view_size_px(), current=True)
        self._prefetch()
        self._emit_status()
        return True

    def _prefetch(self):
        n = self.settings.get('perf.prefetch')
        vs = self.view.view_size_px()
        for d in [k for j in range(1, n + 1) for k in (j, -j)]:
            k = self.index + d
            if 0 <= k < len(self.files):
                e = self.files[k]
                if e.fmt and e.fmt.cat in ('image', 'raw', 'vector', 'medical'):
                    self.decoder.request(e, 0, vs, current=False)

    def _on_done(self, r):
        e = self.current_entry()
        if e is None or r.entry.vpath != e.vpath or r.page != self.page:
            return
        if r.draft and self.result is not None and not self.result.draft:
            return
        self._show(r)

    def _show(self, r):
        keep = self.settings.get('view.keep_zoom') or (self.result is not None and self.result.draft
                                                         and r.entry.vpath == self.result.entry.vpath)
        self.result = r
        if r.error:
            self.view.set_image(None)
            self.view.set_message(f'{r.entry.name}\n\n{r.error}')
        else:
            self._set_history([EditState('Původní obrázek', r.pil)])
            self.view.set_image(r.qimg, r.fit, keep_view=keep)
            portrait_doc = (r.doc is not None and r.doc.kind in ('office', 'text', 'epub', 'pdf')
                            and r.qimg.height() > r.qimg.width() * 1.2)
            if portrait_doc and not keep and self.view.fit_mode in ('fit', 'fit_big'):
                self.view.fit_width_top()
            if not r.draft:
                self._maybe_animate(r)
        self._update_overlay()
        self._emit_status()
        if not r.draft:
            self.loaded.emit(r)

    # ---------- navigace ----------
    def step(self, d):
        if not self.files:
            return
        n = len(self.files)
        i = self.index + d
        if self.settings.get('view.wrap'):
            i %= n
        elif i < 0 or i >= n:
            self.action.emit('status:' + ('Začátek seznamu' if i < 0 else 'Konec seznamu'))
            i = max(0, min(i, n - 1))
        self.open_index(i)

    def jump(self, d):
        self.open_index(max(0, min(len(self.files) - 1, self.index + d)))

    def page_step(self, d):
        r = self.result
        pages = r.doc.pages if r is not None and r.doc is not None else 1
        if self.anim_doc is not None:
            self.stop_animation()
            self._anim_show(max(0, min(self.anim_doc.pages - 1, self.anim_frame + d)))
            return
        p = self.page + d
        if 0 <= p < pages:
            self.open_index(self.index, p, force=True)
        else:
            self.action.emit('status:Strana %d z %d' % (self.page + 1, pages))

    # ---------- animace ----------
    def _maybe_animate(self, r):
        if not (r.doc is not None and r.doc.animated and self.settings.get('view.animate')):
            return
        try:
            self.anim_doc = imageio.open_doc(r.entry, in_memory=True)
        except imageio.LoadError:
            return
        self.anim_frame = 0
        self.anim_timer.start(self._duration())

    def _duration(self):
        try:
            return max(20, int(self.anim_doc._pil.info.get('duration', 100) or 100))
        except (AttributeError, ValueError):
            return 100

    def _anim_show(self, i):
        try:
            im = self.anim_doc._pil
            im.seek(i)
            frame = im.convert('RGBA')
        except (EOFError, ValueError, OSError, AttributeError):
            self.stop_animation()
            return
        self.anim_frame = i
        self.hist, self.hpos = [EditState('Původní obrázek', frame)], 0   # snímek animace = výchozí stav
        self.view.set_image(pil_to_qimage(frame), None, keep_view=True)
        self._emit_status()

    def _anim_tick(self):
        if self.anim_doc is None:
            return
        nxt = (self.anim_frame + 1) % self.anim_doc.pages
        self._anim_show(nxt)
        if self.anim_doc is not None:
            self.anim_timer.start(self._duration())

    def toggle_animation(self):
        if self.anim_timer.isActive():
            self.anim_timer.stop()
            self.action.emit('status:Animace pozastavena (K)')
        elif self.anim_doc is not None:
            self.anim_timer.start(self._duration())

    def stop_animation(self):
        self.anim_timer.stop()
        if self.anim_doc is not None:
            self.anim_doc.close()
        self.anim_doc = None

    # ---------- prezentace ----------
    def toggle_slideshow(self):
        if self.slide_timer.isActive():
            self.slide_timer.stop()
            self.action.emit('status:Prezentace zastavena')
            return False
        self.slide_timer.start(int(self.settings.get('view.slideshow_s') * 1000))
        self.action.emit('status:Prezentace běží (Esc nebo F12 zastaví)')
        return True

    def _slide_tick(self):
        if self.index >= len(self.files) - 1 and not self.settings.get('view.wrap'):
            self.open_index(0)
        else:
            self.step(1)

    # ---------- úpravy a jejich historie ----------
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

    # ---------- stav ----------
    def _emit_status(self):
        e = self.current_entry()
        st = {'pos': f'{self.index + 1} / {len(self.files)}' if e else ''}
        if e:
            st['name'] = e.name + (' *' if self.modified else '')
            st['size'] = meta.short_size(e.size)
        r = self.result
        if r is not None and not r.error and self.cur is not None:
            mode_desc = meta.MODE_DESC.get(self.cur.mode, (self.cur.mode, 0, 0))
            st['dims'] = f'{self.cur.width} × {self.cur.height} · {mode_desc[1] or "?"} b' + (' · náhled' if r.draft else '')
            st['zoom'] = f'{self.view.zoom * 100:.0f} %'
            st['ms'] = f'{r.ms:.0f} ms'
            pages = r.doc.pages if r.doc is not None else 1
            if self.anim_doc is not None:
                st['page'] = f'snímek {self.anim_frame + 1}/{self.anim_doc.pages}'
            elif pages > 1:
                st['page'] = f'strana {self.page + 1}/{pages}'
        self.status.emit(st)

    def _update_overlay(self):
        if not (self.fullscreen and self.settings.get('view.fs_overlay')):
            self.view.overlay = []
            return
        e = self.current_entry()
        if e is None:
            return
        lines = [f'{e.name}   ({self.index + 1} / {len(self.files)})']
        if self.cur is not None:
            lines.append(f'{self.cur.width} × {self.cur.height} px   {meta.short_size(e.size)}')
        self.view.overlay = lines
        self.view.update()

    def set_fullscreen(self, on):
        self.fullscreen = on
        self.view.hide_cursor = on
        if on:
            self.view._cursor_timer.start()
        else:
            self.view.unsetCursor()
        self.apply_settings()
        self._update_overlay()

    def shutdown(self):
        self.stop_animation()
        self.slide_timer.stop()
        self.decoder.shutdown()
