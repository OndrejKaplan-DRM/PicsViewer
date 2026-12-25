"""Úpravy rámečků v okně Staré fotky: kroky Zpět, nástroje, schvalování žlutých, nabídka pravého tlačítka a náhled PŘED a PO."""
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

from ...core import oldphoto
from .. import keys
from ..icons import icon


class FrameEdits:
    """Část okna `OldPhotoDialog`. Každá úprava je nový seznam neměnných rámečků u otevřeného skenu (`Sheet.set`)."""

    def _stepped(self, what, frames, merge):
        s = self.sheet
        s.set(what, frames, merge)
        self.view.set_frames(s.frames)
        early = what == 'Nový rámeček' and self.view.scene is None
        self._sums = 'Okraje fotek se ještě hledají, rámeček zatím zůstal, jak je nakreslený. Klávesa H ho potom přitáhne.' if early else None
        self.hint()
        self._changed()

    def _changed(self):
        self._mark(self.sheet)
        self._refresh()
        self._later.start()

    def travel(self, by):
        what = self.sheet.go(by)
        if what:
            self.view.cancel()
            self.view.set_frames(self.sheet.frames)
            self._sums = ('Vráceno: ' if by < 0 else 'Znovu: ') + what[0].lower() + what[1:]
            self.hint()
            self._changed()

    def _picked(self, fid):
        self._refresh()

    def _row(self, r):
        it = self.list.item(r)
        if it is not None:
            self.view.select(it.data(Qt.ItemDataRole.UserRole))

    def _ticked(self, it):
        fid = it.data(Qt.ItemDataRole.UserRole)
        self.sheet.tick(fid, it.checkState() == Qt.CheckState.Checked)
        self.view.set_frames(self.sheet.frames, fid)
        self._changed()

    def new_frame(self):
        self.view.cancel()
        self.view.draw_new = True
        self.view.setFocus()
        self.say('Natáhněte rámeček kolem fotky. Esc ho zruší.')

    def snap(self):
        v = self.view
        f = v.frame()
        if f is None or v.scene is None:
            return
        shot = v.scene.snap(f.quad)
        if not any(s > .3 for s in shot.sides):
            self.say('Poblíž rámečku není žádná zřetelná hrana. Rohy a strany jde posunout ručně.')
            return
        if not v.put(replace(f, quad=shot.quad, sides=shot.sides, hand=True, whole=False), 'Přitažení k hranám'):
            self.say('Rámeček už na hranách leží.')

    def step_edge(self, out):
        """Vybraný rámeček o jednu hranu dál ven, nebo dovnitř."""
        v, f = self.view, self.view.frame()
        if f is None or v.scene is None:
            return
        shot = v.scene.step(f.quad, out)
        if shot is None:
            self.say(f'{"Vně" if out else "Uvnitř"} už program další souvislou hranu nevidí. Rohy a strany jde posunout ručně.')
        else:
            v.put(replace(f, quad=shot.quad, sides=shot.sides, hand=True, whole=False), 'O hranu ven' if out else 'O hranu dovnitř')

    def delete(self):
        v, f = self.view, self.view.frame()
        if f is None:
            return
        at = v.frames.index(f)
        rest = v.frames[:at] + v.frames[at + 1:]
        v.sel = rest[min(at, len(rest) - 1)].id if rest else 0
        self._stepped('Smazání rámečku', rest, False)

    def turn(self, by):
        """Otočí výsledek vybrané fotky; když není vybraná žádná, všech na skenu."""
        v, f = self.view, self.view.frame()
        if f is not None:
            v.put(f.turned(by), 'Otočení výsledku')
        elif v.frames:
            self._stepped('Otočení všech fotek na skenu', tuple(g.turned(by) for g in v.frames), False)

    def again(self):
        s = self.sheet
        self.view.sel = 0
        self._stepped('Nové hledání', s.auto, False)
        self._first()

    def _asked(self, x, y):
        """Klepnutí mimo rámečky: program zkusí najít fotku, kterou předtím vynechal."""
        v = self.view
        if v.scene is None:                                      # hledání ještě běží: vyřídí se hned po něm
            if self.sheet.state != 'chyba':
                self.wish = x, y
                self.say('Okraje fotek se ještě hledají, fotka v tomhle místě se přidá hned potom.')
            return
        shot = v.scene.at(x, y, [f.quad for f in v.frames if not f.whole])
        if shot is None:
            self.say('Tady program okraj fotky nevidí. Rámeček jde natáhnout tažením myši.')
            return
        f = oldphoto.of_shot(v.scene, shot)
        rest = [g for g in v.frames if not g.whole]
        v.sel = f.id
        self._stepped('Přidaná fotka', oldphoto.in_order([*rest, f], self.sheet.size), False)

    # ---------- kontrola nejistých ----------
    def accept_frame(self):
        """Uživatel žlutý rámeček schválil."""
        f = self.view.frame()
        if f is not None and f.doubt and self.view.put(replace(f, sides=(1.0,) * 4, whole=False), 'Rámeček schválený'):
            self.next_doubt()

    def next_doubt(self):
        """Další žlutý rámeček: nejdřív na tomhle skenu, potom na dalších."""
        s, v = self.sheet, self.view
        ids = [f.id for f in s.frames]
        after = ids.index(v.sel) + 1 if v.sel in ids else 0
        order = [f for f in s.frames[after:] if f in s.doubts] or [f for f in s.frames[:after] if f in s.doubts and f.id != v.sel]
        if order:
            v.select(order[0].id)
            return
        n = len(self.sheets)
        for k in range(1, n):
            q = self.sheets[(self.i + k) % n]
            if q.doubts:
                self.go(self.sheets.index(q))
                return
        if not s.doubts:
            self.say('Ke kontrole už nic nezbývá.')

    # ---------- nabídka pravého tlačítka ----------
    def _menu(self, where):
        v, m = self.view, QMenu(self)
        f, (x, y) = v.frame(), v.at
        over = f is not None and f.inside(x, y)
        if over:
            if f.on and f.doubt:
                m.addAction('Rámeček je v pořádku', self.accept_frame)
            m.addAction(icon('crop'), keys.labelled('Přitáhnout k hranám', 'old_photos', 'snap'), self.snap)
            m.addAction(keys.labelled('O hranu dál ven', 'old_photos', 'out'), lambda: self.step_edge(True))
            m.addAction(keys.labelled('O hranu dál dovnitř', 'old_photos', 'in'), lambda: self.step_edge(False))
            m.addSeparator()
            m.addAction(icon('rotl'), keys.labelled('Výsledek otočit doleva', 'old_photos', 'left'), lambda: self.turn(3))
            m.addAction(icon('rotr'), keys.labelled('Výsledek otočit doprava', 'old_photos', 'right'), lambda: self.turn(1))
            m.addAction('Výsledek otočit vzhůru nohama', lambda: self.turn(2))
            m.addSeparator()
            m.addAction('Přiblížit fotku', lambda: v.show_frame(f))
            m.addAction(icon('delete'), keys.labelled('Smazat rámeček', 'old_photos', 'delete'), self.delete)
        else:
            m.addAction('Najít fotku v tomto místě', lambda: self._asked(x, y))
        m.addSeparator()
        m.addAction(icon('v_obdelnik'), keys.labelled('Nový rámeček', 'old_photos', 'new'), self.new_frame)
        every = m.addMenu('Všechny fotky na skenu')
        for text, by in (('Otočit doleva', 3), ('Otočit doprava', 1), ('Otočit vzhůru nohama', 2)):
            every.addAction(text, lambda by=by: self._stepped('Otočení všech fotek na skenu', tuple(g.turned(by) for g in v.frames), False))
        every.addSeparator()
        for text, on in (('Zaškrtnout k uložení', True), ('Odškrtnout', False)):
            every.addAction(text, lambda on=on: self.tick_all(on))
        m.addAction(keys.labelled('Celý sken', 'old_photos', 'fit'), v.fit)
        m.exec(where)

    def tick_all(self, on):
        """Zaškrtne, nebo odškrtne všechny fotky na skenu."""
        for f in self.sheet.frames:
            self.sheet.tick(f.id, on)
        self.view.set_frames(self.sheet.frames)
        self._changed()

    # ---------- náhled ----------
    def _look(self):
        f = self.view.frame()
        if f is None or self.pil is None:
            self.pair.show_pair(None, note='Vyberte rámeček: tady bude fotka PŘED a PO.' if self.pil is not None else '')
            return
        self.preview.ask((self.sheet, f, self.options()), self.pil, f, self.options())

    def _dragged(self, ghost):
        if ghost is None:
            self._look()
        elif min(ghost.size) > oldphoto.SMALL:
            self.preview.ask((self.sheet, ghost, None), self.pil, ghost, self.options(), quick=True)

    def _previewed(self, key, a, b, rim):
        s, f, opt = key
        if a is None:
            self.pair.show_pair(None, note=rim)
        elif s is self.sheet and (opt is None and self.view.ghost is not None or f == self.view.frame() and opt == self.options()):
            self.pair.show_pair(a, b, rim)
