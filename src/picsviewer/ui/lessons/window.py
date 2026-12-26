"""Cvičné okno tutoriálů: skutečné hlavní okno programu nad cvičnými složkami, ve vlastním procesu (`--tutorial [N]`).

Nastavení, zálohy, deník i miniatury má v dočasné složce, takže se nemění nic z uživatelových souborů ani nastavení.
Jediné, co po tutoriálu zůstane, je soubor `config/tutorialy.txt` se seznamem dílů, které už divák viděl.
"""
import os
import shutil
import time
import traceback

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtWidgets import QPushButton

from ...core import activity
from ...core.fotopamet import FOLDER as FRAMES
from ...paths import Paths
from ...settings import Settings
from .. import toolbars
from ..mainwin import MainWindow
from ..tutorial.host import Host
from ..tutorial.theatre import Theatre
from . import LESSONS
from .practice import Bin, Practice

KEEP = ('ui.theme', 'ui.font', 'ui.font_size', 'ui.fkey_bar', 'files.sevenzip', 'files.ocrboy')      # co okno převezme od uživatele
SIZE, LEAST = (1360, 800), (1000, 600)
KEYCAP = {'Right': '→', 'Left': '←', 'Return': 'Enter', 'Space': 'Mezerník', 'Del': 'Delete', '*': '* (na číslicích)', 'PgDown': 'Page Down'}


class LessonWindow(MainWindow):
    """Hlavní okno nad cvičnými složkami."""

    def __init__(self, paths, settings, practice):
        self.practice, self.bin = practice, Bin(os.path.join(os.path.dirname(practice.root), 'kos'))
        self.usual = self._values(settings)
        super().__init__(paths, settings, start=practice.folder)
        self.setAcceptDrops(False)
        self.tree.fs.setRootPath(practice.root)
        self.tree.setRootIndex(self.tree.fs.index(practice.root))

    @staticmethod
    def _values(settings):
        """Nastavení bez rozložení oken a naposledy otevřené složky."""
        return {sec: dict(settings.cp.items(sec)) for sec in settings.cp.sections() if sec not in ('Layout', 'State')}

    def _after_navigate(self, vpath, changed):
        super()._after_navigate(vpath, changed)
        self.setWindowTitle('PicsViewer – tutoriály (cvičné soubory)')
        if vpath.startswith(self.practice.root):        # dlouhá cesta k dočasné složce by jen překážela
            self.address.setEditText(os.path.relpath(vpath, os.path.dirname(self.practice.root)))

    def open_path(self, path):
        near = os.path.join(os.path.dirname(self.practice.root), path or '')
        super().open_path(near if path and not os.path.isabs(path) and os.path.exists(near) else path)

    def restore_demo(self, lesson=None):
        """Vrátí okno i cvičné soubory do výchozího stavu a připraví, co potřebuje díl."""
        if self.isFullScreen():
            self.toggle_fullscreen()
        if self.viewer.view.digit_handler is not None:
            self.act_quick_sort()
        self.viewer.discard_edits()
        if self.mode == 'viewer':
            self.back_to_list()
        if self._values(self.s) != self.usual:
            for sec in [*self._values(self.s), *self.usual]:
                self.s.cp.remove_section(sec)
            self.s.cp.read_dict(self.usual)
            self.apply_settings()
        self.qa['strip_meta'].setChecked(False)
        self.filter_edit.clear()
        self._filter_timer.stop()
        self.tag_filter.setCurrentIndex(0)
        self.set_view_mode('thumbs')
        for d, on in ((self.d_tree, True), (self.d_favs, False), (self.d_preview, True), (self.d_info, True), (self.d_hist, True)):
            d.setVisible(on)
        self.d_info.raise_()
        self._viewer_panes = {'on': []}
        self.resizeDocks([self.d_tree, self.d_preview], [170, 300], Qt.Orientation.Horizontal)
        shutil.rmtree(self.paths.backup / FRAMES, ignore_errors=True)       # staré fotky začnou hledáním, ne rámečky z minula
        self.forget_changes()
        self.practice.restore()
        if lesson is not None and lesson.setup:
            lesson.setup(self)
        self.browser.model.meta.clear()
        self.sort_by('name', False)
        self.navigate(self.practice.folder, history=False)
        self.back_hist, self.fwd_hist = [], []
        self.browser.select_row(1 if self.browser.model.entries[0].kind == 'parent' else 0)
        toolbars.fill(self)
        self.status_msg('')

    def forget_changes(self):
        """Historie souborových změn patří k jednomu dílu."""
        if self.journal is not None:
            self.journal.clear()
            self._undo_ui()

    def closeEvent(self, ev):
        self.viewer.discard_edits()
        super().closeEvent(ev)
        self.bin.close()


class PicsHost(Host):
    name = 'PicsViewer'

    def __init__(self, win, real):
        super().__init__(win)
        self.real = real                # skutečné cesty programu: tam patří záznam chyb a seznam přehraných dílů
        self.seen_file = real.config / 'tutorialy.txt'
        self.home = win.practice.root

    def find(self, target):
        """Id akce, `@panel`, `file:Jméno.jpg` nebo `img:x,y` (bod obrázku v poměru k jeho velikosti)."""
        w = self.win
        if target in w.qa:
            return w.qa[target]
        kind, _, rest = target.partition(':')
        if kind == 'file':
            view, row = w.browser.view(), w.browser.model.row_of(self.path(rest))
            if row < 0:
                return None
            ix = w.browser.model.index(row, 0)
            view.scrollTo(ix)
            return view.viewport(), view.visualRect(ix)
        if kind == 'img':
            x, y = map(float, rest.split(','))
            r = QRectF(w.viewer.view.image_rect())
            r = r.intersected(QRectF(w.viewer.view.rect()))
            return w.viewer.view, QRectF(r.x() + r.width() * x - 4, r.y() + r.height() * y - 4, 8, 8)
        return {'@tree': w.d_tree, '@favs': w.d_favs, '@preview': w.d_preview, '@info': w.d_info, '@history': w.d_hist,
                '@filter': w.filter_edit, '@stars': w.tag_filter, '@address': w.address, '@status': w.statusBar(),
                '@list': w.browser.view(), '@image': w.viewer.view, '@tools': w.tb_main, '@fkeys': w.tb_fkeys}.get(target)

    def path(self, name):
        return name if os.path.isabs(name) else os.path.join(self.win.cwd, name)

    def keys(self, target):
        aid = target if isinstance(target, str) else next((k for k, a in self.win.qa.items() if a is target), '')
        first = self.win.keymap.display(aid).split(', ')[0] if aid else ''
        *mods, key = first.split('+') if not first.endswith('+') else (*first[:-1].rstrip('+').split('+'), '+')
        return '+'.join([m for m in mods if m] + [KEYCAP.get(key, key)])

    def button_of(self, action):
        w = self.win
        aid = next((k for k, a in w.qa.items() if a is action), None)
        if w.tb_fkeys.isVisible():
            for b in w.fkeybar.findChildren(QPushButton):
                if b.property('aid') == aid and b.isVisible():
                    return QRect(self.stage.at(b), b.size())
        return None

    def prepare(self, lesson):
        self.win.restore_demo(lesson)

    def ready(self):
        """Strom složek čte disk ve vlákně, takže složka, kterou díl právě založil, v něm chvíli chybí."""
        fs, root = self.win.tree.fs, self.win.practice.root
        top = fs.index(root)
        shown = {fs.fileName(fs.index(i, 0, top)) for i in range(fs.rowCount(top))}
        return shown >= {e.name for e in os.scandir(root) if e.is_dir()}

    def tidy(self):
        if self.win.isFullScreen():
            self.win.toggle_fullscreen()

    def busy(self):
        w = self.win
        return bool(w.loader.pending() or w.viewer.decoder.pending or w._info_timer.isActive() or w._filter_timer.isActive()
                    or w.browser._vis_timer.isActive())

    def trouble(self, lesson, error):
        text = ''.join(traceback.format_exception(error))
        try:
            with open(self.real.log, 'a', encoding='utf-8') as fh:
                fh.write(f'{time.strftime("%Y-%m-%d %H:%M:%S")} tutoriál {lesson.number} „{lesson.title}“\n{text}\n')
        except OSError:
            pass

    def seen(self):
        try:
            return set(self.seen_file.read_text(encoding='utf-8').split())
        except (OSError, UnicodeDecodeError):
            return set()

    def mark_seen(self, key):
        try:
            self.seen_file.write_text('\n'.join(sorted(self.seen() | {key})) + '\n', encoding='utf-8')
        except OSError:
            pass


def build(real, settings, root):
    """Okno, hostitel a divadlo nad složkou `root` (dočasná). `real` a `settings` patří uživateli a jen se čtou."""
    paths = Paths(os.path.join(root, 'program'))
    mine = Settings(paths.ini)
    for key in KEEP:
        mine.set(key, settings.get(key))
    mine.set('files.confirm_delete', False)
    mine.set('ui.single_instance', False)
    activity.install(activity.Activity(paths.denik, paths.archive))
    win = LessonWindow(paths, mine, Practice(root))
    host = PicsHost(win, real)
    return win, Theatre(win, host, LESSONS)


def run(app, real, settings, number=0):
    """Celý život procesu `--tutorial`: okno uprostřed obrazovky, výběr dílu nebo rovnou díl `number`, nakonec úklid."""
    root = real.temp_dir('tutorial')
    try:
        win, theatre = build(real, settings, root)
        area = app.primaryScreen().availableGeometry()
        size = [max(least, min(want, have - edge)) for want, least, have, edge in
                zip(SIZE, LEAST, (area.width(), area.height()), (40, 60))]
        win.setGeometry(area.x() + (area.width() - size[0]) // 2, area.y() + (area.height() - size[1]) // 2 + 12, *size)
        win.show()
        theatre.play(number - 1) if 0 < number <= len(LESSONS) else theatre.choose()
        return app.exec()
    finally:
        real.free_temp(root)

