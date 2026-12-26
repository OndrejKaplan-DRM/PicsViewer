"""Nástroje: porovnání, duplicity, původ (AI), rychlé třídění klávesami, přiřazení přípon, kontaktní arch."""
import os
from html import escape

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
            'problem': self.act_problem, 'versions': self.act_versions, 'before_after': self.act_before_after,
            'save_over': self.act_save_over, 'old_photos': self.act_old_photos, 'ocr': self.act_ocr,
            'kind': self.act_kind, 'vector': self.act_vector,
        }

    def act_old_photos(self, run=True):
        """Digitalizace starých fotek: vybrané skeny (nebo otevřený obrázek)."""
        ents = [e for e in self._real_targets('digitalizaci') if e.kind == 'file' and e.fmt and e.fmt.cat in ('image', 'raw', 'pdf')]
        if not ents:
            self.status_msg('Digitalizace: vyberte sken nebo PDF se starými fotkami, klidně víc najednou.')
            return None
        from .fotky.dlg_oldphoto import OldPhotoDialog
        fresh = self.mode == 'viewer' and self.viewer.modified
        dlg = OldPhotoDialog(self, ents, ' Neuložené úpravy z prohlížeče tu nejsou, sken je z disku.' if fresh else '')
        if run:
            dlg.exec()
        return dlg

    def act_ocr(self, run=True):
        """Přečíst text (OCR-boy): vybrané soubory, nebo otevřený obrázek tak, jak je vidět (s úpravami nebo jen výřez)."""
        ents = [e for e in self.targets() if e.kind == 'file' and e.fmt and e.fmt.cat in ('image', 'raw', 'pdf')]
        if not ents:
            self.status_msg('Přečíst text: vyberte obrázek, sken nebo PDF.')
            return None
        if self._ocr is not None and not self._ocr.close():      # rozdělaná kontrola: dotaz, jestli uložit
            return None
        image, label, v = None, '', self.viewer
        if self.mode == 'viewer' and v.ready():
            sel = v.view.sel
            if sel is not None and sel.width() > 20 and sel.height() > 10:
                image = v.cur.crop((sel.x(), sel.y(), sel.x() + sel.width(), sel.y() + sel.height()))
                label = f'{ents[0].name} (výřez {sel.width()} × {sel.height()})'
            elif v.modified:
                image, label = v.cur, f'{ents[0].name} (s úpravami)'
        from .cteni.dlg_ocr import OcrDialog
        dlg = self._ocr = OcrDialog(self, ents, image, label)
        if run:
            dlg.show()
            dlg.open_or_start()
        return dlg

    def act_vector(self, run=True):
        """Výkres na čáry: otevřený obrázek tak, jak je vidět (s úpravami nebo jen výřez), nebo vybraný soubor. SVG rovnou k úpravám."""
        e = next((e for e in self.targets() if e.kind == 'file' and e.fmt and e.fmt.cat in ('image', 'raw', 'pdf', 'vector')), None)
        if e is None:
            self.status_msg('Výkres na čáry: vyberte sken nebo fotku schématu, plánu či mapy, nebo soubor SVG.')
            return None
        from .vykres.dlg_vektor import VectorDialog
        from .vykres.vekjob import reader
        v, svg, page, name, load = self.viewer, None, None, e.name, None
        seen = self.mode == 'viewer' and v.ready()
        if e.fmt.id == 'svg':
            svg = vfs.read_bytes(e)
        else:
            if seen and v.result.doc is not None and v.result.doc.pages > 1:
                page, name = v.page, f'{e.name} (strana {v.page + 1})'
            load = reader(e, page or 0)
            sel = v.view.sel if seen else None
            if sel is not None and sel.width() > 20 and sel.height() > 20:
                part = v.cur.crop((sel.x(), sel.y(), sel.x() + sel.width(), sel.y() + sel.height()))
                load, name = (lambda: part), f'{e.name} (výřez {sel.width()} × {sel.height()})'
            elif seen and v.modified:
                whole = v.cur
                load, name = (lambda: whole), f'{e.name} (s úpravami)'
        same = next((w for w in self.drawings if w.name == name and w.source == ('' if e.inner else e.real)), None)
        if same is not None:                                     # už je otevřený: neotvírat podruhé, ukázat
            same.raise_()
            same.activateWindow()
            return same
        dlg = VectorDialog(self, name, '' if e.inner else e.real, load, svg, page)
        self.drawings.append(dlg)
        if run:
            dlg.open_or_trace()
        return dlg

    def act_kind(self, run=True):
        """Co je na obrázku: druh obsahu (celý obrázek, stránka nebo výřez) a úpravy, které k němu patří."""
        from ..core import imageio, kind
        from .kindhint import KindDialog
        v, name = self.viewer, ''
        if self.mode == 'viewer':
            v.settle()
            im, name = v.cur, getattr(v.current_entry(), 'name', '')
            sel = v.view.sel
            if im is not None and sel is not None and sel.width() > 63 and sel.height() > 63:
                im = im.crop((sel.x(), sel.y(), sel.x() + sel.width(), sel.y() + sel.height()))
                name += ' (výřez)'
        else:
            e = next((e for e in self.targets() if e.kind == 'file' and e.fmt), None)
            im = None
            if e is not None:
                name = e.name
                try:
                    doc = imageio.open_doc(e)
                    im = imageio.render(doc, 0)
                    doc.detach()
                except imageio.LoadError as err:
                    self.status_msg(f'{name}: {err}')
                    return None
        if im is None:
            self.status_msg('Co je na obrázku: vyberte nebo otevřete obrázek.')
            return None
        dlg = KindDialog(self, kind.classify(im), name)
        if run:
            dlg.exec()
            if dlg.chosen:
                if self.mode != 'viewer' and dlg.chosen in ('auto_adjust', 'enhance', 'grayscale', 'rotate_any', 'crop'):
                    self.enter_viewer()
                self.do(dlg.chosen)
        return dlg

    # ---------- bezpečí (1.3) ----------
    def act_problem(self):
        from .problem import ProblemDialog
        ProblemDialog(self).exec()

    def act_before_after(self):
        if self.mode != 'viewer' and not self.enter_viewer():
            self.status_msg('Před / po: otevřete obrázek (F3).')
            return
        self.viewer.before_after()

    def act_save_over(self):
        if self.mode != 'viewer' or not self.viewer.modified:
            self.status_msg('Uložit přes originál: nejdřív upravte obrázek v prohlížeči.')
            return
        e = self.viewer.current_entry()
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        back = ('Původní podoba se uloží do zálohy (BackUp) a Ctrl+Z ji vrátí.' if self.journal else
                'POZOR: záloha změn je vypnutá (Nastavení → Soubory), původní podoba se ztratí.')
        if QMessageBox.question(self, 'Uložit přes originál', f'Přepsat soubor „{e.name}“ upravenou verzí?\n\n{back}',
                                yes | no, yes if self.journal else no) != yes:
            return
        self.viewer.save(overwrite=True)

    def act_versions(self):
        """Originál a jeho verze Foto_vNN: porovnat originál s nejnovějšími (nejvýš 4 obrázky)."""
        from ..core import versions
        cur = self.viewer.current_entry() if self.mode == 'viewer' else next(iter(self.targets()), None)
        if cur is None or cur.kind != 'file' or cur.inner:
            self.status_msg('Verze: vyberte soubor na disku.')
            return
        sib = versions.siblings(cur.real)
        if len(sib) < 2:
            self.status_msg(f'{cur.name}: zatím žádné verze. Ctrl+S po úpravě uloží {os.path.basename(versions.next_path(cur.real))}.')
            return
        pick = [sib[0]] + sib[1:][-3:]
        ents = [vfs.entry_for(p) for _n, p in pick]
        self.status_msg('Verze: ' + ', '.join(f'{versions.label(p)} {os.path.basename(p)}' for _n, p in sib))
        from .compare import CompareDialog
        CompareDialog(self, [e for e in ents if e is not None]).exec()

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
        parts = [f'<b>{k}</b> {escape(sort_label(p))}' for k, p in t.items()]
        parts += ['<b>0</b> přeskočit', '<b>T</b> konec', '<b>Ctrl+Z</b> vrátit']
        bar.setText(f'Třídění ({mode}): &nbsp; ' + ' &nbsp; &nbsp; '.join(parts))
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

