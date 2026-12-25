"""Rozdělané úpravy obrázku se zálohují na pozadí; po pádu programu je hlavní okno při dalším startu nabídne (core/draft.py)."""
import os
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from ..core import activity, draft, vfs
from .viewer import EditState

WAIT = 4000                                                      # ms od první nezálohované úpravy; další úpravy odklad neprodlužují


class DraftKeeper(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.v = win, win.viewer
        self.store = draft.Store(win.paths.backup / 'rozdelane')
        self.pool, self._kept, self._want = None, False, None
        self.timer = QTimer(self, singleShot=True, interval=WAIT, timeout=self.save)
        self.v.history_changed.connect(self._changed)
        self.v.abandoned.connect(self._abandoned)
        self.v.loaded.connect(self._resume)

    # ---------- průběžná záloha ----------
    def _now(self):
        v, e = self.v, self.v.current_entry()
        if e is None or not v.modified:
            return None
        st = v.hist[v.hpos]
        return st.img, e.vpath, v.page, [h.label for h in v.hist[1:v.hpos + 1]], st.geom, st.pixel

    def _run(self, fn, *args):
        if self.pool is None:
            self.pool = ThreadPoolExecutor(1, 'zaloha-uprav')
        self.pool.submit(self._safe, fn, *args)

    @staticmethod
    def _safe(fn, *args):
        try:
            fn(*args)
        except Exception as ex:   # noqa: BLE001 – plný disk ani cizí zámek nesmí zastavit práci, jen se to zapíše
            activity.get().log('varovani', f'Záloha rozdělaných úprav se nezdařila: {ex}')

    def _changed(self):
        if self.v.modified:
            if not self.timer.isActive() and self.win.s.get('edit.autosave'):
                self.timer.start()
            return
        self.timer.stop()
        if self._kept:
            self._kept = False
            self._run(self.store.drop)

    def save(self):
        now = self._now()
        if now is not None:
            self._kept = True
            self._run(self.store.write, *now)

    def _abandoned(self):
        """Uživatel úpravy zahodil: obrázek se odloží, aby šel zachránit i omyl."""
        now = self._now()
        if now is not None and self.win.s.get('edit.autosave'):
            self._run(self.store.write, *now)
            self._run(self.store.aside)

    def close(self):
        self.timer.stop()
        if self.pool is not None:
            self.pool.shutdown(wait=True)
        self.store.close()

    # ---------- po pádu ----------
    def offer(self):
        """Nabídne zálohy, které zbyly po spadlém programu; obnoví nejvýš jednu, ostatní počkají na příště."""
        for d in self.store.left():
            how = self.ask(d)
            if how == 'zahodit':
                self.store.aside(d)
                continue
            if how == 'obnovit':
                self.restore(d)
            return

    def ask(self, d):
        a = d.about
        box = QMessageBox(self.win)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle('Neuložené úpravy')
        when = time.strftime('%d.%m.%Y %H:%M', time.localtime(a.get('kdy', 0)))
        note = '\n\nPozor: soubor od té doby uložil jiný program, úpravy vycházejí z jeho starší podoby.' if d.changed_since() else ''
        box.setText(f'Program minule skončil s neuloženými úpravami obrázku „{a["jmeno"]}“.\n\n'
                    f'{", ".join(a["kroky"])[:200]}\n{when}, {os.path.dirname(a["soubor"])}{note}')
        yes = box.addButton('Obnovit', QMessageBox.ButtonRole.AcceptRole)
        later = box.addButton('Nechat na příště', QMessageBox.ButtonRole.RejectRole)
        no = box.addButton('Zahodit', QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(yes)
        box.setEscapeButton(later)
        box.exec()
        return {yes: 'obnovit', no: 'zahodit'}.get(box.clickedButton(), '')

    def restore(self, d):
        a = d.about
        if vfs.entry_for(a['soubor']) is None:
            self._open_backup(d, 'Původní soubor tu není')
            return
        try:
            state = EditState('Obnoveno: ' + ', '.join(a['kroky'])[:80], d.load(), a['geom'], a['pixel'])
        except (OSError, ValueError) as ex:
            QMessageBox.warning(self.win, 'Neuložené úpravy', f'Zálohu nejde přečíst: {ex}\n\n{d.image}')
            return
        self._want = a['soubor'], a['strana'], state, d
        self.win.open_path(a['soubor'])
        if a['strana'] and self.v.current_entry() is not None:
            self.v.open_index(self.v.index, a['strana'])
        if self.v.result is not None and not self.v.result.draft:    # soubor už byl otevřený
            self._resume(self.v.result)

    def _resume(self, r):
        if self._want is None:
            return
        path, page, state, d = self._want
        if os.path.normcase(r.entry.vpath) != os.path.normcase(path) or r.page != page:
            return
        self._want = None
        if r.error:
            self._open_backup(d, 'Původní soubor nejde otevřít')
            return
        state.img.info = dict(self.v.cur.info)                   # údaje fotky a barevný profil jsou z originálu
        self.v.push(state)
        self.save()
        self._run(d.drop)                                        # stará záloha se maže, až když je na disku nová
        activity.get().log('obnoveno', state.label, path)
        self.win.status_msg('Úpravy obnovené, zatím nejsou uložené (Ctrl+S)', 15000)

    def _open_backup(self, d, why):
        path = self.store.aside(d)
        self.win.open_path(path)
        self.win.status_msg(f'{why}. Otevřený je obrázek ze zálohy, uložte ho, kam patří (Uložit jako).', 20000)
