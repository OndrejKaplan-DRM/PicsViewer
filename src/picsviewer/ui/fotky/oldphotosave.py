"""Ukládání v okně Staré fotky: zaškrtnuté fotky z jednoho nebo ze všech skenů, na pozadí a jako jediný krok Zpět."""
import os

from PySide6.QtWidgets import QMessageBox

from ...core import activity, oldphoto
from ...core.vektor import many
from .oldphotojob import SaveJob

FOTKA = ('fotka', 'fotky', 'fotek')


class Saving:
    """Část okna `OldPhotoDialog`. Zápis do deníku Zpět otevírá a uzavírá okno, vlákno do něj jen píše."""

    def save(self, every=False):
        if self.saving is not None:
            return
        sheets = [s for s in self.sheets if s.chosen] if every else [self.sheet] if self.sheet.chosen else []
        if not sheets or (every and not self._agree(sheets)):
            return
        opt, plan = self.options(), []
        for s in sheets:
            plan.append((s, [(i, f, self._earlier(s, f, opt)) for i, f in enumerate(s.frames, 1) if f.on]))
        n = sum(len(todo) for _, todo in plan)
        self.rec = self.win.rec(f'Digitalizace: {many(n, *FOTKA)} z ' + (sheets[0].name if len(sheets) == 1 else f'{len(sheets)} skenů'))
        self.rec.quiet = True
        self.out, self.wrong = [], []
        job = self.saving = SaveJob(self, plan, opt, self.rec, (self.sheet, self.pil) if self.pil is not None else None)
        job.step.connect(self._saving)
        job.saved.connect(self._one_saved)
        job.failed.connect(lambda s, text: self.wrong.append(f'{s.name}: {text}'))
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.btn_stop.setVisible(True)
        self.btn_show.setVisible(False)
        self._run(job, self._saved)
        self._refresh()

    def _agree(self, sheets):
        """Před uložením všeho se zeptá na rámečky, které si ještě nikdo neprohlédl."""
        n = sum(len(s.doubts) for s in sheets)
        if not n:
            return True
        box = QMessageBox(QMessageBox.Icon.Question, 'Uložit ze všech skenů',
                          f'Mezi rámečky je {many(n, "žlutý", "žluté", "žlutých")}: program si u nich není jistý okrajem fotky.', parent=self)
        box.setInformativeText('Sken se nemění, takže výřez jde i po uložení opravit a uložit znovu.')
        look = box.addButton('Prohlédnout žluté', QMessageBox.ButtonRole.RejectRole)
        go = box.addButton('Uložit všechny', QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(look)
        box.exec()
        if box.clickedButton() is look:
            self.next_doubt()
        return box.clickedButton() is go

    @staticmethod
    def _earlier(s, f, opt):
        """Soubor, ve kterém je dřívější podoba téže fotky a nikdo ho od té doby nezměnil: opravený výřez ho nahradí."""
        q = s.saved.get(f.id)
        if q is None or not q.path.lower().endswith('.' + oldphoto.FORMATY[opt.fmt][1]) or not q.mine():
            return ''
        return q.path if (os.path.basename(os.path.dirname(q.path)) == '_output') == opt.sub else ''

    def _saving(self, n, part, what):
        self.bar.setValue(round(1000 * (n + part) / max(1, self.saving.total)))
        self.say(f'Ukládá se {n + 1} z {self.saving.total} – {what}…')
        s, fid = self.saving.at
        self.view.work = (fid, part) if s is self.sheet else None
        self.view.update()

    def _one_saved(self, s, f, path, again):
        self.out.append((s, path, again))
        s.done(f, path)
        self._mark(s)
        if s is self.sheet:
            self.view.set_frames(s.frames)
            self._refresh()

    def _saved(self):
        """Konec ukládání, i zastaveného: jeden krok Zpět pro všechno, co se uložilo."""
        job, self.saving, self.view.work = self.saving, None, None
        self.rec.commit()
        for s in dict.fromkeys(s for s, _, _ in self.out):
            names = [os.path.basename(p) for q, p, _ in self.out if q is s]
            activity.get().log('ulozeno', f'Digitalizace: {many(len(names), *FOTKA)} ze skenu {s.name}', s.entry.real, soubory=names,
                               uprava=job.opt.sila, format=job.opt.fmt)
        self.bar.setVisible(self.opening is not None)
        self.btn_stop.setVisible(False)
        self.btn_show.setVisible(bool(self.out))
        n, again = len(self.out), sum(a for _, _, a in self.out)
        text = f'Uloženo: {many(n, *FOTKA)}' + (f' ({again} místo dřívější podoby)' if again else '')
        if n:
            text += f' do {os.path.dirname(self.out[-1][1])}. Vrátí je Ctrl+Z v hlavním okně.'
        self._sums = ('Zastaveno. ' if job.stopped else '') + text
        self.hint()
        self.remember()
        self._refresh()
        self.win.status_msg(f'Uloženo {many(n, *FOTKA)} – Ctrl+Z vrátí')
        if self.wrong:
            QMessageBox.warning(self, 'Digitalizace', 'Některé fotky se nepodařilo uložit:\n\n' + '\n'.join(self.wrong[:12]))

    def stop(self):
        if self.saving is not None:
            self.saving.stop()
            self.say('Zastavuje se po rozdělané fotce…')

    def show_saved(self):
        """Zavře okno a v seznamu ukáže uložené fotky."""
        path = self.out[-1][1]
        self.close()
        self.win.navigate(os.path.dirname(path), select=path)
