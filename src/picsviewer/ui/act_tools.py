"""Nástroje: porovnání, duplicity, původ (AI), rychlé třídění klávesami, přiřazení přípon, kontaktní arch."""
import os

from PySide6.QtWidgets import QMessageBox

from ..core import fileops, vfs
from . import dialogs
from .dlg_tools import AssocDialog, SortTargetsDialog, sort_label, sort_targets


class ToolActions:
    def _tool_handlers(self):
        return {
            'compare': self.act_compare, 'dupes': self.act_dupes, 'ai_check': self.act_ai_check,
            'ai_scan': self.act_ai_scan, 'quick_sort': self.act_quick_sort, 'sort_targets': self.act_sort_targets,
            'assoc': lambda: AssocDialog(self).exec(), 'contact_sheet': self.act_contact_sheet,
        }

    def act_contact_sheet(self):
        """Arch z vybraných souborů (2+), jinak ze všech souborů složky."""
        from .contactsheet import ContactSheetDialog
        ents = [e for e in self.targets() if e.kind == 'file' and e.fmt is not None]
        if len(ents) < 2:
            ents = [e for e in self.browser.model.entries if e.kind == 'file' and e.fmt is not None]
        if not ents:
            self.status_msg('Ve složce nejsou obrázky pro kontaktní arch.')
            return
        cwd = (self.cwd or '').rstrip('/\\')
        real = vfs.split_vpath(self.cwd)[0] if self.cwd else ''
        folder = os.path.dirname(real) if real and not os.path.isdir(real) else real
        ContactSheetDialog(self, self.s, ents, os.path.basename(cwd) or cwd, rec=self.rec, tags=self.tags_of,
                           folder=folder).exec()

    def _scan_folder(self):
        if not self.cwd or vfs.split_vpath(self.cwd)[1] is not None:
            self.status_msg('Prohledat lze jen složku na disku.')
            return None
        return self.cwd

    # ---------- porovnání ----------
    def act_compare(self):
        if self.mode == 'viewer':
            v = self.viewer
            ents = [x for x in (v.current_entry(), v.files[v.index + 1] if v.index + 1 < len(v.files) else None) if x]
        else:
            ents = [e for e in self.browser.selected_entries() if e.kind == 'file']
        ents = [e for e in ents if e.fmt and e.fmt.cat in ('image', 'raw', 'vector', 'medical', 'pdf')]
        if len(ents) < 2:
            self.status_msg('Porovnání: v seznamu vyberte 2–4 obrázky (Ctrl+klik), v prohlížeči se porovná s dalším.')
            return
        if len(ents) > 4:
            self.status_msg('Porovnávám první 4 vybrané obrázky.')
        from .compare import CompareDialog
        CompareDialog(self, ents[:4]).exec()

    # ---------- duplicity a AI ----------
    def act_dupes(self):
        folder = self._scan_folder()
        if folder:
            from .dlg_scan import DupesDialog
            DupesDialog(self, folder, self.cache if self.cache.enabled else None).exec()

    def act_ai_scan(self):
        folder = self._scan_folder()
        if folder:
            from .dlg_scan import AiScanDialog
            AiScanDialog(self, folder).exec()

    def act_ai_check(self):
        from .infowin import InfoDialog
        if self.mode == 'viewer':
            e, r = self.viewer.current_entry(), self.viewer.result
        else:
            e = self.browser.current_entry()
            r = self.viewer.decoder.cached(e, 0) if e else None
        if e is None or e.kind != 'file' or not e.fmt or e.fmt.cat != 'image':
            self.status_msg('Původ (AI) lze zjistit u rastrových obrázků (JPEG, PNG, WebP, HEIC…).')
            return
        InfoDialog(self, e, r, self.viewer.cur if self.mode == 'viewer' else None, tab='ai').exec()

    # ---------- rychlé třídění ----------
    def act_sort_targets(self, focus=''):
        SortTargetsDialog(self, self.s, focus).exec()
        self._sort_bar()

    def act_quick_sort(self):
        v = self.viewer
        on = v.view.digit_handler is None
        if on and self.mode != 'viewer' and not self.enter_viewer():
            self.status_msg('Vyberte obrázek, od kterého se bude třídit.')
            return
        if on and not sort_targets(self.s):
            self.act_sort_targets('1')
            if not sort_targets(self.s):
                return
        v.view.digit_handler = self._sort_digit if on else None
        self.qa['quick_sort'].setChecked(on)
        self._sort_bar()
        self.status_msg('Třídění zapnuto: 1–9 = do složky, 0 = přeskočit, T = konec' if on else 'Třídění vypnuto')

    def _sort_bar(self):
        bar = self.viewer.sortbar
        if self.viewer.view.digit_handler is None:
            bar.hide()
            return
        t = sort_targets(self.s)
        mode = 'kopírovat' if self.s.get_raw('Sort', 'mode') == 'copy' else 'přesunout'
        parts = [f'<b>{k}</b> {sort_label(p)}' for k, p in t.items()]
        bar.setText(f'Třídění ({mode}): ' + '   '.join(parts) + '   <b>0</b> přeskočit   <b>T</b> konec   '
                    '<b>Ctrl+Z</b> vrátit')
        bar.show()

    def _sort_digit(self, d):
        v = self.viewer
        if d == 0:
            v.step(1)
            return
        target = sort_targets(self.s).get(str(d))
        if not target:
            self.act_sort_targets(str(d))
            target = sort_targets(self.s).get(str(d))
            if not target:
                return
        e = v.current_entry()
        if e is None or e.kind != 'file':
            return
        if not v.confirm_leave():
            return
        move = self.s.get_raw('Sort', 'mode') != 'copy' and e.inner is None
        v.stop_animation()
        v.decoder.invalidate(e.vpath)
        with self.rec(f'Třídění → {sort_label(target)}') as rec:
            try:
                done, skipped, errors = fileops.transfer([e], target, move, dialogs.ConflictAsker(self).ask, None, rec)
            except fileops.Cancelled:
                return
        if errors:
            QMessageBox.warning(self, 'Třídění', '\n'.join(errors))
            return
        self.status_msg(f'{e.name} → {sort_label(target)}' + (' (přeskočeno)' if skipped else '')
                        + '   Ctrl+Z vrátí')
        if move and done:
            self._after_files_changed(True)
        else:
            v.step(1)

