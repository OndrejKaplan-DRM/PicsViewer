"""Prohlížeč: listování souborů, strany a snímky, animace, prezentace. Úpravy a uložení jsou v ui/viewedit.py."""
from PySide6.QtCore import QEventLoop, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from ..core import imageio, meta
from .decoder import DecodeService
from .imageview import ImageView
from .thumbloader import pil_to_qimage
from .viewedit import EditMixin, EditState


class ViewerPane(EditMixin, QWidget):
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
        lay.addWidget(self.view, 1)     # bez váhy si proužek třídění vezme polovinu okna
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
        self.waiting = False           # příkaz čeká na načtení obrázku (ready)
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

    def reload(self, i):
        """Znovu načte soubor, který se změnil na disku; z otevřeného vícestránkového neodskočí na první stranu."""
        cur = self.current_entry()
        same = cur is not None and 0 <= i < len(self.files) and self.files[i].vpath == cur.vpath
        self.result = None
        return self.open_index(i, self.page if same else 0, force=True)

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
        if r is self.result or self.modified:        # opožděné čtení téže strany nesmí smazat rozdělanou úpravu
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

    # ---------- příkaz stisknutý dřív, než se obrázek načetl ----------
    def loading(self):
        """Obrázek se teprve načítá, nebo je z něj vidět jen rychlý náhled."""
        return self.current_entry() is not None and (self.result is None or self.result.draft)

    def ready(self, seconds=15):
        """Jde obrázek upravit? Na načítaný počká, takže se stisknutá úprava, uložení ani tisk nezahodí."""
        return self.settle(seconds) and self.can_edit()

    def settle(self, seconds=15):
        """Počká, až je vidět obrázek, kterého se příkaz týká (do té doby je na obrazovce ještě ten předchozí).

        Klávesy a kliknutí mezitím zůstanou ve frontě a přijdou na řadu potom. False = obrázek zatím vystřídal jiný
        (prezentace, soubor otevřený z Průzkumníka) a příkaz se nesmí provést na něm."""
        if self.waiting:
            return False
        e = self.current_entry()
        if self.loading():
            self.waiting = True
            self.action.emit('status:Obrázek se načítá, příkaz se provede hned potom…')
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            loop = QEventLoop()
            limit = QTimer(singleShot=True, interval=int(seconds * 1000), timeout=loop.quit)
            limit.start()
            self.loaded.connect(loop.quit)
            try:
                loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
            finally:
                self.loaded.disconnect(loop.quit)
                limit.stop()
                QApplication.restoreOverrideCursor()
                self.waiting = False
        now = self.current_entry()
        return now is e or now is not None and e is not None and now.vpath == e.vpath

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
