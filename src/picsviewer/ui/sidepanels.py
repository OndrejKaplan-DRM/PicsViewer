"""Část hlavního okna: miniatury, panely Náhled a Informace, stavový řádek, nabídky historie a oblíbených."""
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu

from .. import __version__
from ..core import imageio, meta, safeio
from . import icons
from .decoder import stamp_of


def sections(e, r, shown):
    """Údaje do panelu a karty Informace. Popis, datum nebo hodnocení zapsané až po načtení obrázku se přečtou ze souboru znovu."""
    pil = r.doc._pil if r.doc is not None and r.doc.kind == 'image' else None
    if pil is not None and not e.inner and r.stamp not in (None, stamp_of(e)):
        try:
            with safeio.reading(e.real), imageio.header(e) as now:
                return meta.gather(e, r.doc, now, shown)
        except (OSError, ValueError, SyntaxError):
            pass
    return meta.gather(e, r.doc, pil, shown)


class SidePanels:
    # ---------- miniatury a panely ----------
    def _request_thumbs(self, visible):
        self.loader.request(visible, front=True)
        m = self.browser.model
        if len(m.entries) <= 20000:
            self.loader.request(m.entries, front=False)

    def _thumb_ready(self, vpath, qimg, m, gen):
        if gen == self.loader.gen:
            if m.get('mark', 0) != self.loader.tags_mark(vpath):      # čteno před zápisem štítků nebo data: v seznamu jsou novější
                m = {k: v for k, v in m.items() if k not in ('tags', 'xmp', 'taken')}
            self.browser.set_thumb(vpath, qimg, {k: v for k, v in m.items() if k != 'mark'})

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

    def _side_panel_shown(self, visible):
        """Zavřený panel se neobnovuje, takže po otevření by ukazoval údaje souboru, u kterého ho někdo zavřel."""
        r = self.viewer.result
        if visible and self.mode == 'browser':
            self._info_timer.start()
        elif visible and r is not None and not r.draft:
            self._viewer_loaded(r)

    def _preview_done(self, r):
        if self.mode != 'browser' or r.draft:
            return
        e = self.browser.current_entry()
        if e is None or e.vpath != r.entry.vpath:
            return
        if self.d_preview.isVisible():
            self.preview.show_result(r)
        if self.d_info.isVisible():
            self.info.show_sections(sections(e, r, r.pil))

    def _viewer_current(self, e):
        self.setWindowTitle(f'{e.name} – PicsViewer {__version__}')
        self._viewer_tags_status()
        if self.browser.current_entry() is None or self.browser.current_entry().vpath != e.vpath:
            self.browser.select_vpath(e.vpath)

    def _viewer_loaded(self, r):
        if self.d_info.isVisible():
            self.info.show_sections(sections(r.entry, r, r.pil))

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
                        sel=f'vybráno {len(sel)} ({meta.short_size(sum(x.size for x in sel))})' if len(sel) > 1
                        else self._tags_text(mm.get('tags')))

    @staticmethod
    def _tags_text(t):
        if not t:
            return ''
        r, lab, kw = t
        from ..core.xmpmeta import LABELS
        return '  ·  '.join((['★' * r] if r else []) + ([LABELS[lab][0]] if lab in LABELS else [])
                            + ([', '.join(kw)] if kw else []))

    def _pixel_status(self, info):
        if info is None:
            self.status.set(pixel='')
            return
        x, y, c = info
        self.status.set(pixel=f'{x}, {y}  RGB {c.red()},{c.green()},{c.blue()}  {c.name().upper()}')

    def _sel_status(self, r):
        if r:
            self.status.set(sel=f'výběr {r.width()} × {r.height()} od {r.x()}, {r.y()}')
        else:
            self._viewer_tags_status()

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
        size = m.sizeHint()
        m.exec(w.mapToGlobal(w.rect().center()) - QPoint(size.width() // 2, size.height() // 2))

    def go_favorite(self, n):
        favs = self.s.favorites()
        if 0 < n <= len(favs):
            self.open_path(favs[n - 1][1])
        else:
            self.status_msg(f'Oblíbená složka č. {n} není nastavená (Ctrl+Shift+D přidá aktuální)')
