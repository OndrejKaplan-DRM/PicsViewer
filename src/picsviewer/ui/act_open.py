"""Otevřít v…: předání souboru sourozencům řady Boy (PDF-boy, OCR-boy, Paint-Boy). Hledají se, až když se nabídka otevře."""
import os

from PySide6.QtWidgets import QMenu, QMessageBox

from ..core import activity, fileops, ops
from .busy import busy


class OpenActions:
    def _open_handlers(self):
        return {'open_in': self.act_open_in}

    def _build_open_menu(self):
        """Akce „Otevřít v…“ nese podnabídku: stejná je v menu Soubor, v místní nabídce i z klávesnice."""
        self.open_menu = QMenu(self)
        self.open_menu.aboutToShow.connect(self._fill_open_menu)
        self.qa['open_in'].setMenu(self.open_menu)

    def act_open_in(self):
        from PySide6.QtGui import QCursor
        self.open_menu.popup(QCursor.pos())

    def _open_targets(self):
        return [e for e in self.targets() if e.kind == 'file' and e.inner is None]

    def _fill_open_menu(self):
        from ..core import suite
        m, ents = self.open_menu, self._open_targets()
        m.clear()
        for tool, verb, png in suite.offers(ents[0].name, len(ents)) if ents else []:
            a = m.addAction(tool.label(verb) + (' (kopie v PNG)' if png else ''))
            a.triggered.connect(lambda _=False, t=tool, v=verb, p=png: self.open_in(t, v, p))
        if not m.actions():
            what = 'Nejdřív vyberte soubor' if not ents else 'Žádný program řady Boy tu není'
            m.addAction(what).setEnabled(False)
        m.addSeparator()
        m.addAction('Kde se programy hledají…').triggered.connect(self.act_suite_info)

    def act_suite_info(self):
        from ..core import suite
        QMessageBox.information(self, 'Programy řady Boy', suite.report())

    def open_in(self, tool, verb, png=False):
        """Předá vybrané soubory sourozenci. Neuložené úpravy se nepředají potichu ve staré podobě. Vrátí předané cesty."""
        from ..core import suite
        ents = self._open_targets()
        if not ents:
            return []
        files = [e.real for e in ents]
        if self.mode == 'viewer' and self.viewer.modified:
            how = self._ask_edited(tool.name, ents[0].name)
            if how is None:
                return []
            if how:
                saved = self.viewer.save(overwrite=False)
                if not saved:
                    return []
                files, png = [saved], png and os.path.splitext(saved)[1].lower() != '.png'
        try:
            if png:
                files = [self._png_copy(ents[0], files[0])]
            suite.launch(tool, verb, files)
        except (OSError, ValueError) as ex:                      # LoadError je OSError
            QMessageBox.warning(self, f'Otevřít v {tool.name}', str(ex))
            return []
        used = files if '{soubory}' in verb.args else files[:1]
        activity.get().log('predano', f'{tool.label(verb)}: {", ".join(map(os.path.basename, used))}', used[0])
        rest = f' (první z {len(files)} vybraných)' if len(used) < len(files) else ''
        self.status_msg(f'{tool.name} dostal {os.path.basename(used[0]) if len(used) == 1 else f"{len(used)} souborů"}{rest}')
        return used

    def _ask_edited(self, tool, name):
        """True = uložit úpravy jako novou verzi a předat ji, False = předat původní soubor, None = nic."""
        box = QMessageBox(QMessageBox.Icon.Question, f'Otevřít v {tool}', f'{name} má neuložené úpravy.', parent=self)
        box.setInformativeText('Upravený obrázek se uloží jako nová verze vedle originálu, originál zůstane beze změny.')
        new = box.addButton('Předat upravený', QMessageBox.ButtonRole.AcceptRole)
        old = box.addButton('Předat původní', QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(new)
        box.exec()
        return {new: True, old: False}.get(box.clickedButton())

    def _png_copy(self, entry, path):
        """Kopie v PNG pro program, který formát nečte: <složka>/_PicsViewer/_output/<jméno>.png, nic existujícího se nepřepíše."""
        from ..core import vfs
        from .vykres.vekjob import reader
        e = entry if path == entry.real else vfs.entry_for(path)
        page = self.viewer.page if self.mode == 'viewer' and e is entry else 0
        many = self.mode == 'viewer' and e is entry and self.viewer.result is not None and self.viewer.result.doc is not None \
            and self.viewer.result.doc.pages > 1
        folder = os.path.join(os.path.dirname(e.real), '_PicsViewer', '_output')
        stem = os.path.splitext(e.name)[0] + (f'_strana_{page + 1:03d}' if many else '')
        with busy():
            img = reader(e, page)()
            os.makedirs(folder, exist_ok=True)
            out = os.path.join(folder, fileops.unique_name(folder, stem + '.png'))
            with self.rec(f'Kopie v PNG {os.path.basename(out)}') as rec:
                rec.will_write(out)
                (img if img.mode in ('RGB', 'RGBA', 'L', 'LA', '1', 'P') else ops.eight(img).convert('RGB')).save(out, compress_level=1)
        return out
