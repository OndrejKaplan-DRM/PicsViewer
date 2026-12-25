"""Rozdělané úpravy obrázku se zálohují na pozadí; po pádu programu nebo vypnutí Windows je nabídne další start (core/draft.py)."""
import os
import time
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMessageBox

from ..core import activity, draft, vfs
from .viewedit import EditState

WAIT = 4000                                                      # ms od první nezálohované úpravy; další úpravy odklad neprodlužují


class DraftKeeper(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win, self.v = win, win.viewer
        self.store = draft.Store(win.paths.backup / 'rozdelane')
        self.pool = self._job = self._kept = self._want = None   # _kept = krok úprav, který už zálohu má nebo se právě zapisuje
        self.timer = QTimer(self, singleShot=True, interval=WAIT, timeout=self.save)
        self.v.history_changed.connect(self._changed)
        self.v.abandoned.connect(self._abandoned)
        self.v.loaded.connect(self._resume)
        QGuiApplication.instance().commitDataRequest.connect(self.session_end)

    # ---------- průběžná záloha ----------
    def _run(self, fn, *args):
        if self.pool is None:
            self.pool = ThreadPoolExecutor(1, 'zaloha-uprav')
        self._job = self.pool.submit(self._safe, fn, *args)

    def _safe(self, fn, *args):
        try:
            fn(*args)
        except Exception as ex:   # noqa: BLE001 – plný disk ani cizí zámek nesmí zastavit práci; další krok to zkusí znovu
            self._kept = None
            activity.get().log('varovani', f'Záloha rozdělaných úprav se nezdařila: {ex}')

    def _changed(self):
        if self.v.modified:
            if not self.timer.isActive() and self.win.s.get('edit.autosave'):
                self.timer.start()
            return
        self.timer.stop()
        self._kept = None
        if self.pool is not None:                                # bez zálohy není co mazat ani proč spouštět vlákno
            self._run(self.store.drop)

    def save(self):
        """Zapíše poslední krok úprav, pokud ještě zálohu nemá."""
        v, e = self.v, self.v.current_entry()
        if e is None or not v.modified or v.hist[v.hpos] is self._kept:
            return
        st = self._kept = v.hist[v.hpos]
        self._run(self.store.write, st.img, e.vpath, v.page, [h.label for h in v.hist[1:v.hpos + 1]], st.geom, st.pixel)

    def _abandoned(self):
        """Uživatel úpravy zahodil: obrázek se odloží, aby šel zachránit i omyl."""
        if self.win.s.get('edit.autosave'):
            self.save()
            self._run(self.store.aside)
            self.win.status_msg('Úpravy zahozené; měsíc zůstanou v nabídce Úpravy › Zahozené úpravy', 8000)

    def wait(self):
        if self._job is not None:
            self._job.result()

    def close(self):
        self.timer.stop()
        if self.pool is not None:
            if not self._job.done():
                self.win.hide()                                  # velký obrázek se zapisuje i vteřinu, okno na to nečeká
            self.pool.shutdown(wait=True)
            self.pool = None
        self.store.close()

    def session_end(self, _manager=None):
        """Windows se vypínají nebo odhlašují a program ukončí bez dotazu: rozdělaná práce jde do zálohy."""
        for w in self.win.drawings:
            w._autosave(now=True)
        if self.win.s.get('edit.autosave'):
            self.save()
            self.wait()
        self.win.save_layout()
        try:
            self.win.s.save()
        except OSError:
            pass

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
        box.setText(f'Program minule skončil s neuloženými úpravami obrázku „{a["jmeno"]}“.')
        box.setInformativeText(f'{", ".join(a["kroky"])[:200]}\n{when}, {os.path.dirname(a["soubor"])}{note}')
        yes = box.addButton('Obnovit', QMessageBox.ButtonRole.AcceptRole)
        later = box.addButton('Nechat na příště', QMessageBox.ButtonRole.RejectRole)
        no = box.addButton('Zahodit', QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(yes)
        box.setEscapeButton(later)
        box.exec()
        return {yes: 'obnovit', no: 'zahodit'}.get(box.clickedButton(), '')

    def restore(self, d):
        a, v = d.about, self.v
        try:
            state = EditState('Obnoveno: ' + ', '.join(a['kroky'])[:80], d.load(), a['geom'], a['pixel'])
        except (OSError, ValueError) as ex:
            QMessageBox.warning(self.win, 'Neuložené úpravy', f'Zálohu nejde přečíst: {ex}\n\n{d.image}')
            return
        if not self._there(a['soubor']):
            self._open_backup(d, 'Původní soubor tu není')
            return
        self._want = a['soubor'], a['strana'], state, d
        self.win.open_path(a['soubor'])
        e = v.current_entry()
        if e is None or not self._same(e, a['soubor']):          # jiný rozdělaný obrázek uživatel opustit nechtěl
            self._want = None
            return
        if a['strana']:
            v.open_index(v.index, a['strana'])
        if v.result is not None and not v.result.draft:          # soubor už byl otevřený
            self._resume(v.result)

    @staticmethod
    def _same(e, path):
        return os.path.normcase(e.vpath) == os.path.normcase(path)

    @staticmethod
    def _there(path):
        try:
            e = vfs.entry_for(path)
        except Exception:   # noqa: BLE001 – poškozený nebo chybějící archiv je totéž jako chybějící soubor
            return False
        return e is not None and e.kind != 'dir'

    def _resume(self, r):
        if self._want is None:
            return
        path, page, state, d = self._want
        if not self._same(r.entry, path) or r.page != page:
            return
        self._want = None
        if r.error:
            self._open_backup(d, 'Původní soubor nejde otevřít')
            return
        state.img.info = dict(self.v.cur.info)                   # údaje fotky a barevný profil jsou z originálu
        if d.about.get('dpi'):
            state.img.info['dpi'] = tuple(d.about['dpi'])
        self.v.push(state)
        self.save()
        self._run(d.drop)                                        # stará záloha se maže, až když je na disku nová
        activity.get().log('obnoveno', state.label, path)
        self.win.status_msg('Úpravy obnovené, zatím nejsou uložené (Ctrl+S)', 15000)

    def _open_backup(self, d, why):
        self.win.open_path(self.store.aside(d))
        self.win.status_msg(f'{why}. Otevřený je obrázek ze zálohy, uložte ho, kam patří (Uložit jako).', 20000)

    def show_dropped(self):
        """Nabídka Úpravy › Zahozené úpravy: složka s obrázky, které uživatel upravil a neuložil."""
        folder = self.store.dropped
        if folder.is_dir() and any(folder.iterdir()):
            if self.win.mode == 'viewer':
                self.win.back_to_list()
            if self.win.mode != 'viewer':
                self.win.navigate(str(folder))
        else:
            self.win.status_msg('Žádné zahozené úpravy tu nejsou.')
