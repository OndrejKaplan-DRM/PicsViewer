"""Hodnocení ★, barevné značky a štítky (XMP): akce, dialog štítků, filtr podle hodnocení a zápis s deníkem Zpět."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QVBoxLayout)

from ..core import xmpmeta
from .thumbloader import said_inside, with_tags

FILTERS = [('', 'Hodnocení: vše'), ('r1', '★ a víc'), ('r2', '★★ a víc'), ('r3', '★★★ a víc'), ('r4', '★★★★ a víc'),
           ('r5', '★★★★★'), ('r0', 'Bez hodnocení'), ('l*', 'S barvou'), ('l-', 'Bez barvy')] + \
          [('l' + k, cz) for k, (cz, _) in xmpmeta.LABELS.items()]
RECENT_MAX = 40


def tag_match(tags, flt, words):
    """Projde položka filtrem hodnocení (flt z FILTERS) a štítky (#slovo, všechna musí sedět)?"""
    r, lab, kw = tags
    if flt.startswith('r') and ((flt == 'r0' and r) or (flt != 'r0' and r < int(flt[1]))):
        return False
    if flt == 'l*' and not lab or flt == 'l-' and lab or flt[:1] == 'l' and flt[1:] not in ('*', '-') and lab != flt[1:]:
        return False
    low = [k.lower() for k in kw]
    return all(any(w in k for k in low) for w in words)


class TagsDialog(QDialog):
    """Štítky pro jeden nebo víc souborů: pole s čárkami + nedávné štítky k odkliknutí."""

    def __init__(self, parent, common, partial, recent):
        super().__init__(parent)
        self.setWindowTitle('Štítky (klíčová slova)')
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel('Štítky oddělené čárkou (uloží se do XMP jako dc:subject):'))
        self.edit = QLineEdit(', '.join(common))
        self.edit.setMinimumWidth(420)
        lay.addWidget(self.edit)
        self.keep = None
        if partial:
            self.keep = QCheckBox('Ponechat štítky, které mají jen některé soubory: ' + ', '.join(partial[:12]))
            self.keep.setChecked(True)
            lay.addWidget(self.keep)
        if recent:
            lay.addWidget(QLabel('Nedávné štítky (klik přidá / odebere):'))
            self.list = QListWidget()
            self.list.setMaximumHeight(160)
            for t in recent:
                QListWidgetItem(t, self.list)
            self.list.itemClicked.connect(self._toggle)
            lay.addWidget(self.list)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def words(self):
        return list(dict.fromkeys(w.strip() for w in self.edit.text().split(',') if w.strip()))

    def _toggle(self, it):
        ws = self.words()
        t = it.text()
        ws = [w for w in ws if w.lower() != t.lower()] if any(w.lower() == t.lower() for w in ws) else ws + [t]
        self.edit.setText(', '.join(ws))


class TagActions:
    def _tag_handlers(self):
        h = {f'rate_{n}': (lambda n=n: self.act_rate(n)) for n in range(6)}
        for lab in xmpmeta.LABELS:
            h['label_' + lab.lower()] = lambda lab=lab: self.act_label(lab)
        h['label_none'] = lambda: self.act_label('')
        h['tags_edit'] = self.act_tags_edit
        h['describe'] = self.act_describe
        return h

    def _build_tag_filter(self, toolbar):
        self.tag_filter = QComboBox()
        for key, text in FILTERS:
            self.tag_filter.addItem(text, key)
        self.tag_filter.setToolTip('Filtr podle hodnocení a barvy. Štítky: do pole Filtr napište #štítek')
        self.tag_filter.currentIndexChanged.connect(lambda *_: self.refresh(quiet=True))
        toolbar.addWidget(self.tag_filter)

    # ---------- čtení ----------
    def _tag_targets(self, what='hodnocení'):
        ents = [e for e in self.targets() if e.kind == 'file' and e.fmt is not None and e.fmt.cat in ('image', 'raw')]
        inner = [e for e in ents if e.inner]
        ents = [e for e in ents if not e.inner]
        if not ents:
            self.status_msg('Soubory uvnitř archivu nejde označit – nejdřív je rozbalte (F5).' if inner
                            else f'Vyberte obrázky, kterým chcete dát {what}.')
        return ents

    def tags_of(self, e):
        m = self.browser.model.meta.get(e.vpath, {})
        if 'tags' in m:
            return m['tags']
        t = xmpmeta.to_meta(xmpmeta.read(e.real)) if not e.inner else (0, '', ())
        self.browser.model.meta.setdefault(e.vpath, {})['tags'] = t
        return t

    def _tag_filter(self, entries):
        flt = self.tag_filter.currentData() if hasattr(self, 'tag_filter') else ''
        pat = self.filter_edit.text() if hasattr(self, 'filter_edit') else ''
        words = [w[1:].lower() for w in pat.split(';') for w in w.split() if w.startswith('#') and len(w) > 1]
        if not flt and not words:
            return entries
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            return [e for e in entries if e.kind in ('parent', 'dir')
                    or tag_match(self.tags_of(e) if e.fmt and e.fmt.cat in ('image', 'raw') else (0, '', ()), flt, words)]
        finally:
            QGuiApplication.restoreOverrideCursor()

    # ---------- akce ----------
    def act_rate(self, n):
        ents = self._tag_targets()
        if not ents:
            return
        if n and all(self.tags_of(e)[0] == n for e in ents):
            n = 0                                   # stejná klávesa znovu = zrušit hodnocení
        self._apply_tags(ents, f'Hodnocení {"★" * n}' if n else 'Bez hodnocení', rating=n)

    def act_label(self, lab):
        ents = self._tag_targets('barvu')
        if not ents:
            return
        if lab and all(self.tags_of(e)[1] == lab for e in ents):
            lab = ''
        name = xmpmeta.LABELS[lab][0].lower() if lab else ''
        self._apply_tags(ents, f'Barva {name}' if lab else 'Bez barvy', color=lab)

    def act_tags_edit(self):
        ents = self._tag_targets('štítky')
        if not ents:
            return
        sets = [list(self.tags_of(e)[2]) for e in ents]
        common = [k for k in sets[0] if all(k in s for s in sets[1:])]
        partial = list(dict.fromkeys(k for s in sets for k in s if k not in common))
        recent = self.s.get_list('Tags', 'recent')
        dlg = TagsDialog(self, common, partial, recent)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        words = dlg.words()
        keep = dlg.keep is None or dlg.keep.isChecked()
        removed = {k.lower() for k in common} - {w.lower() for w in words}

        def new_kw(old):
            base = [k for k in old if k.lower() not in removed] if keep else []
            return list(dict.fromkeys(base + words))
        self._apply_tags(ents, 'Štítky', keywords_fn=new_kw)
        self.s.set_list('Tags', 'recent', list(dict.fromkeys(words + recent))[:RECENT_MAX])

    def act_describe(self, run=True):
        """Popis a datum: od vybrané fotky dál po celém seznamu; když je vybráno víc fotek, jen ty."""
        picked = self.targets()
        around = self.viewer.files if self.mode == 'viewer' else self.browser.model.entries
        scope = picked if len(picked) > 1 else around
        ents = [e for e in scope if e.kind == 'file' and not e.inner and e.fmt is not None and e.fmt.cat in ('image', 'raw')]
        if not ents:
            self.status_msg('Fotky uvnitř archivu nejde popsat – nejdřív je rozbalte (F5).' if any(e.inner for e in scope)
                            else 'Popis a datum: tady žádná fotka není.')
            return None
        from .dlg_popis import DescribeDialog
        at = next((i for i, e in enumerate(ents) if picked and e.vpath == picked[0].vpath), 0)
        dlg = DescribeDialog(self, ents, at)
        if run:
            self.watcher.blockSignals(True)                      # každý zápis by jinak znovu načítal celou složku
            dlg.exec()
            self.watcher.blockSignals(False)
            self._refresh_timer.start()
            if self.mode == 'viewer':
                if not self.viewer.modified:                     # rozdělaná úprava zůstane otevřená
                    self.viewer.show_entry(dlg.entry)
                self._viewer_tags_status()
            else:
                if len(picked) < 2:
                    self.browser.select_vpath(dlg.entry.vpath)
                self._update_side_panels()
            dlg.deleteLater()
        return dlg

    def _apply_tags(self, ents, label, rating=None, color=None, keywords_fn=None):
        """Zapíše do všech souborů jednou akcí deníku (Ctrl+Z vrátí celou dávku). None = pole nechat."""
        mode, keep = self.s.get('tags.mode'), self.s.get('tags.keep_mtime')
        errors, side_n = [], 0
        with self.rec(label + (f' ({len(ents)} souborů)' if len(ents) > 1 else f': {ents[0].name}')) as rec:
            for e in ents:
                try:
                    dest = xmpmeta.write(e.real, rating=rating, label=color, keywords=keywords_fn, mode=mode,
                                         keep_mtime=keep, rec=rec)
                    side_n += dest != e.real
                except (OSError, ValueError) as ex:
                    errors.append(f'{e.name}: {ex}')
        self._tags_reload([e.real for e in ents])
        done = len(ents) - len(errors)
        where = ' (vedle do .xmp)' if side_n == done and done else ''
        self.status_msg(f'{label}: {done} souborů{where} – Ctrl+Z vrátí' if len(ents) > 1 or errors
                        else f'{label}{where} – Ctrl+Z vrátí')
        if errors:
            QMessageBox.warning(self, 'Hodnocení a štítky', '\n'.join(errors[:20]))
        if self.mode == 'viewer':
            self._viewer_tags_status()
        else:
            self._update_side_panels()

    def _tags_reload(self, paths):
        """Po zápisu nebo vrácení: nové hodnocení, štítky a datum do seznamu, cache miniatur a stavového řádku."""
        m = self.browser.model
        by_real = {os.path.normcase(e.real): e for e in m.entries if e.kind == 'file' and not e.inner}
        for p in paths:
            e = by_real.get(os.path.normcase(p))
            if e is not None:
                self.tags_show(e, said_inside(e))

    def tags_show(self, e, now):
        """Údaje právě přečtené ze souboru (`said_inside`) do seznamu a cache miniatur."""
        try:
            st = os.stat(e.real)
        except OSError:
            return
        self.cache.file_rewritten(e.vpath, st.st_mtime, st.st_size, now['xmp'], now['taken'])
        self.loader.tags_written(e.vpath)
        self.browser.model.set_thumb(e.vpath, None, with_tags(e, now))

    def _viewer_tags_status(self):
        e = self.viewer.current_entry()
        if e is None or e.inner or not e.fmt or e.fmt.cat not in ('image', 'raw'):
            self.status.set(sel=self.note_mark(e))
            return
        t = '  ·  '.join(x for x in (self._tags_text(self.tags_of(e)), self.note_mark(e)) if x)
        self.status.set(sel=t)
