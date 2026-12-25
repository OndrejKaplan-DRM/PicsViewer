"""Jedno čtení textu (jeden soubor): příprava vstupu, běh OCR-boy, živý stav pro kreslení, model, opravy a uložení.

Okno (`ui/dlg_ocr.py`) je jen pohled na tuhle úlohu, takže čtení běží dál, i když se zrovna kontroluje jiný soubor.
Události z OCR-boy jdou přes frontu: hlasování o řádcích chodí najednou na konci a bez zpomalení by nebylo vidět
(volba `ocr.nazorne`). Čtení samo se tím nebrzdí – běží v jiném procesu.
"""
import collections
import json
import os
import shutil
import time

from PIL.Image import Transpose
from PySide6.QtCore import QObject, QTimer, Signal

from ..core import activity, imageio, ocrboy, ocrexport, ocrmodel, ops, vfs
from .ocrrun import OcrRun

OCR_EXT = {'.bmp', '.gif', '.jfif', '.jpeg', '.jpg', '.pdf', '.png', '.tif', '.tiff', '.webp'}
CEKA, CTE, CTENO, ZNOVU, HOTOVO = range(5)        # stav řádku při čtení
KROK_MS = 16                                       # rozestup hlasování o řádcích v názorném režimu
TURNS = {90: Transpose.ROTATE_90, 180: Transpose.ROTATE_180, 270: Transpose.ROTATE_270}


class OcrJob(QObject):
    changed = Signal()              # živý stav se posunul
    ended = Signal()                # hotovo, chyba nebo zrušeno

    def __init__(self, parent, entry, workdir, image=None, label='', quiet=False):
        """`quiet` = do pracovního deníku píše volající (popisky výkresu)."""
        super().__init__(parent)
        self.quiet = quiet
        self.entry, self.workdir, self.image = entry, workdir, image
        self.src = entry.real if not entry.inner else entry.vpath
        self.label = label or entry.name
        self.state = 'ceka'          # ceka, cte, hotovo, chyba, zruseno
        self.error = ''
        self.note = ''               # hláška místo stavu, dokud se nečte
        self.run = None
        self.profile = 'plny'
        self.seconds = 0.0
        self.pages, self.fixes = [], {}
        self.model_path = ''
        self.saved_to = ''
        self.dirty = False
        self.animate = True
        self._t0 = 0.0
        self._q = collections.deque()
        self._fin = None
        self._full, self._size = {}, {}
        self._timer = QTimer(self, interval=KROK_MS, timeout=self._drain)
        self._reset_live()

    def _reset_live(self):
        self.page_no, self.page_n = 1, 1
        self.log = []                # (čas, text, druh)
        self._reset_page()

    def _reset_page(self):
        self.img_path, self.img_k = '', 1.0          # obraz strany a převod rámečků na jeho body
        self.img_w = 0                               # šířka strany, ve které jsou rámečky řádků
        self.sheet = None                            # rohy listu nalezené na fotce
        self.lines, self.lstate, self.ltext = [], [], []
        self.lwords = {}                             # řádek → [(box, sporné?)] po hlasování
        self.marks, self.rules, self.cells = [], [], []
        self.heat = ''
        self.now = -1                                # řádek, který se právě čte
        self.reads = ('', '')                        # co na něm přečetl první a druhý motor

    # ---------- běh ----------
    def elapsed(self):
        return self.seconds if self.state != 'cte' else time.monotonic() - self._t0

    def say(self, text, kind='info'):
        self.log.append((self.elapsed() if self._t0 else 0.0, text, kind))

    def prepare(self):
        """Soubor, který OCR-boy umí přečíst. Upravený obrázek, výřez a jiné formáty (HEIC, RAW…) jdou jako PNG."""
        name = os.path.splitext(os.path.basename(self.entry.name))
        if self.image is None and name[1].lower() in OCR_EXT:
            if not self.entry.inner:
                return self.entry.real
            out = os.path.join(self.workdir, 'vstup' + name[1].lower())
            with open(out, 'wb') as fh:
                fh.write(vfs.read_bytes(self.entry))
            return out
        im = self.image
        if im is None:
            doc = imageio.open_doc(self.entry, raw_full=True)
            try:
                im = self.image = imageio.render(doc, 0)
            finally:
                doc.close()
        out = os.path.join(self.workdir, 'vstup.png')
        dpi = im.info.get('dpi')
        ops.eight(im).convert('RGB').save(out, compress_level=1, **({'dpi': dpi} if dpi else {}))
        return out

    def start(self, cmd, profile='plny', animate=True):
        shutil.rmtree(self.workdir, ignore_errors=True)
        os.makedirs(self.workdir, exist_ok=True)
        self._reset_live()
        self.pages, self.fixes, self.model_path, self._full, self._size = [], {}, '', {}, {}
        self.saved_to, self.dirty, self.error, self.note, self._fin = '', False, '', '', None
        self.profile, self.animate = profile, animate
        self._t0 = time.monotonic()
        self.state = 'cte'
        try:
            src = self.prepare()
        except (OSError, imageio.LoadError) as e:
            self._end('chyba', f'Soubor se nepodařilo připravit: {e}')
            return
        self.say('Spouští se OCR-boy')
        self.run = OcrRun(self, cmd, src, self.workdir, profile)
        self.run.event.connect(self._push)
        self.run.finished.connect(self._run_done)
        if not self.quiet:
            activity.get().log('ocr', f'Čtení textu: {self.label}', self.src, profil=profile)

    def cancel(self):
        if self.state != 'cte':
            return
        if self.run is not None:
            self.run.cancel()
        self._q.clear()
        self._timer.stop()
        self.say('Zrušeno', 'chyba')
        self._end('zruseno', '')

    def cleanup(self):
        if self.run is not None:
            self.run.cancel()
        self._timer.stop()
        shutil.rmtree(self.workdir, ignore_errors=True)

    def _push(self, ev):
        self._q.append(ev)
        if not self._timer.isActive():
            self._timer.start()

    def _run_done(self, ok, msg):
        self._fin = (ok, msg)
        if not self._timer.isActive():
            self._timer.start()

    def _drain(self):
        """Zpracuje frontu: běžné události hned, hlasování o řádcích po jednom (dlouhá fronta se dohání)."""
        slow = 1 + len(self._q) // 150 if self.animate else 10 ** 9
        while self._q and slow > 0:
            ev = self._q.popleft()
            self.handle(ev)
            slow -= ev.get('krok') == 'hlas'
        self.changed.emit()
        if not self._q:
            self._timer.stop()
            if self._fin is not None:
                (ok, msg), self._fin = self._fin, None
                self._finish(ok, msg)

    def _finish(self, ok, msg):
        if not ok:
            self.say(msg, 'chyba')
            self._end('chyba', msg)
            return
        try:
            self.pages = ocrmodel.load(self.run.model)
        except ocrboy.OcrError as e:
            self._end('chyba', str(e))
            return
        self.model_path = self.run.model
        self._end('hotovo', '')

    def _end(self, state, msg):
        self.seconds = time.monotonic() - self._t0
        self.state, self.error = state, msg
        self.now = -1
        if state == 'hotovo':
            self.dirty = True
            n, d = sum(len(p.words()) for p in self.pages), len(ocrmodel.disputed(self.pages))
            self.say(f'Hotovo: slov {n}, ke kontrole {d}', 'ok')
            if not self.quiet:
                activity.get().log('ocr', f'Text přečten: slov {n}, sporných {d}', self.src, s=round(self.seconds, 1))
        elif state == 'chyba':
            activity.get().log('chyba', f'Čtení textu selhalo: {msg}', self.src)
        self.changed.emit()
        self.ended.emit()

    # ---------- události čtení ----------
    def handle(self, ev):
        fn = getattr(self, '_ev_' + str(ev.get('krok')), None)
        if fn:
            fn(ev)

    def _ev_motory(self, _ev):
        self.say('Připravují se motory (Tesseract a PP-OCR)')

    def _ev_nacteno(self, ev):
        self.page_n = int(ev.get('stran', 1) or 1)
        self.say(f'Soubor načten, stran: {self.page_n}')

    def _ev_strana(self, ev):
        self._reset_page()
        self.page_no = int(ev.get('strana', 1) or 1)
        if self.page_n > 1:
            self.say(f'Strana {self.page_no} z {self.page_n}', 'nadpis')

    def _ev_puvodni(self, ev):
        again = bool(self.lines)
        self._reset_page()
        self.img_path, self.img_k = ev.get('obraz', ''), float(ev.get('meritko', 1.0) or 1.0)
        self.sheet = ev.get('rohy')
        if again:
            self.say('Motory se málo shodly: strana se čte znovu a zkouší se otočit', 'znovu')
        else:
            self.say(f'Prohlídka strany ({ev.get("w", 0)} × {ev.get("h", 0)} bodů)'
                     + ('; na fotce nalezen okraj listu' if self.sheet else ''))

    def _ev_upraveno(self, ev):
        self.img_w = int(ev.get('w', 0) or 0)
        if ev.get('obraz'):
            self.img_path, self.img_k, self.sheet = ev['obraz'], 1.0, None
        steps = ev.get('kroky') or []
        self.say('Úprava pro čtení: ' + (', '.join(steps) if steps else 'není potřeba'))

    def _ev_znacky(self, ev):
        self.marks = [m[:4] for m in ev.get('znacky') or []]
        self.rules = [r[:4] for r in ev.get('linky') or []]
        self.cells = [b[:4] for b in ev.get('policka') or []]
        self.say(f'Razítka a podpisy: {len(self.marks)}, linky tabulek: {len(self.rules)}, políčka: {len(self.cells)}')

    def _ev_mapa(self, ev):
        self.heat = ev.get('obraz', '')

    def _ev_radky(self, ev):
        self.lines = [b[:4] for b in ev.get('boxy') or []]
        self.lstate = [CEKA] * len(self.lines)
        self.ltext = [['', ''] for _ in self.lines]
        self.heat = ''
        self.say(f'Nalezeno řádků: {len(self.lines)}, začíná čtení')

    def _ev_cte_a(self, ev):
        i = int(ev.get('i', -1))
        if not 0 <= i < len(self.lines):
            return
        self.ltext[i][0] = ev.get('text', '')
        self.lstate[i] = CTENO
        self.now = i + 1 if i + 1 < len(self.lines) and self.lstate[i + 1] == CEKA else i
        self.reads = tuple(self.ltext[i])
        if self.lstate[self.now] == CEKA:
            self.lstate[self.now] = CTE

    def _ev_cte_b(self, ev):
        idx = [i for i in ev.get('radky') or [] if 0 <= i < len(self.lines)]
        texts = ev.get('texty') or []
        again = self.profile == 'rychly' and any(self.ltext[i][0] for i in idx)
        for j, i in enumerate(idx):
            self.ltext[i][1] = texts[j] if j < len(texts) else ''
            if again:
                self.lstate[i] = ZNOVU
        if again:
            self.now = idx[0]
            self.reads = tuple(self.ltext[idx[0]])
            self.say(f'Sporné řádky ({len(idx)}) čte znovu druhý motor', 'znovu')

    def _ev_hlas(self, ev):
        i = int(ev.get('i', -1))
        if not 0 <= i < len(self.lines):
            return
        words = ev.get('slova') or []
        self.lwords[i] = [(w[1][:4], bool(w[2])) for w in words]
        self.lstate[i] = HOTOVO
        self.now = i
        self.reads = tuple(self.ltext[i])
        bad = [w[0] for w in words if w[2]]
        if bad:
            self.say(f'Řádek {i + 1}: motory se neshodly na „{"“, „".join(bad[:3])}“' + (' …' if len(bad) > 3 else ''), 'sporne')

    def _ev_kontroly(self, ev):
        for c in ev.get('kontroly') or []:
            self.say(f'Kontrola {c.get("druh", "")}: {c.get("text", "")} – {"sedí" if c.get("ok") else "NESEDÍ"}',
                     'ok' if c.get('ok') else 'sporne')

    def _ev_rozvrzeni(self, ev):
        self.cells = [b[:4] for b in ev.get('bunky') or []]
        blocks = [b[0] for b in ev.get('bloky') or []]
        self.say(f'Rozvržení: tabulek {blocks.count("table")}, odstavců a nadpisů '
                 f'{blocks.count("para") + blocks.count("heading")}')

    def _ev_strana_hotova(self, ev):
        self.now = -1
        self.say(f'Strana {ev.get("strana", self.page_no)} hotová, slov ke kontrole: {ev.get("ke_kontrole", 0)}', 'ok')

    # ---------- kontrola ----------
    def page_image(self, no):
        """(obraz strany v plné velikosti, obrazové body na bod modelu) pro kontrolu; pamatuje si poslední dvě strany."""
        if no in self._full:
            return self._full[no]
        page = next((p for p in self.pages if p.no == no), None)
        im = self.image
        if im is None:
            doc = imageio.open_doc(self.entry, raw_full=True)
            try:
                side = 3000 if doc.kind == 'pdf' else None
                im = imageio.render(doc, max(0, min(no - 1, doc.pages - 1)), max_side=side)
            finally:
                doc.close()
        while len(self._full) > 1:
            self._full.pop(next(iter(self._full)))
        k = page.scale(im.width, im.height) if page else 1.0
        self._size[no] = im.width / k, im.height / k
        if page and page.turn in TURNS:                          # dokument položený na bok se kontroluje narovnaný
            im = im.transpose(TURNS[page.turn])
        self._full[no] = im, k
        return self._full[no]

    def seen(self, word):
        """Rámeček slova na obrazu strany z `page_image` (v bodech modelu)."""
        page = next((p for p in self.pages if p.no == word.page), None)
        return page.upright(word.box, *self._size[word.page]) if page and word.page in self._size else word.box

    def left(self):
        """Kolik sporných slov ještě uživatel neviděl."""
        return sum(1 for w in ocrmodel.disputed(self.pages) if w.key not in self.fixes)

    def fix(self, word, text):
        text = ' '.join(text.split())
        if not word.disputed and text == word.text:
            self.fixes.pop(word.key, None)
        else:
            self.fixes[word.key] = {'text': text, 'puvodni': word.text, 'kdy': time.strftime('%Y-%m-%d %H:%M:%S')}
        self.dirty = True

    def unfix(self, word):
        if self.fixes.pop(word.key, None) is not None:
            self.dirty = True

    # ---------- uložení ----------
    def out_base(self):
        """<složka>/_PicsViewer/_output/<jméno>_text; originál ani nic existujícího se nemění."""
        d = os.path.dirname(os.path.abspath(self.entry.real))
        return os.path.join(d, '_PicsViewer', '_output', os.path.splitext(self.entry.name)[0] + '_text')

    def save(self, win):
        """Word, Excel (když jsou tabulky), TXT, zpráva a data pro pokračování. První uložení založí novou složku,
        další uložení téhož čtení přepíše jen vlastní soubory (předchozí podoba je v záloze, vrátí ji Ctrl+Z)."""
        stem = os.path.splitext(self.entry.name)[0]
        d = self.saved_to
        with win.rec(f'Uložit přečtený text: {self.label}') as rec:
            rec.quiet = True
            if not d:
                base, n = self.out_base(), 2
                d = base
                while os.path.exists(d):
                    d, n = f'{base}_{n}', n + 1
                os.makedirs(os.path.dirname(d), exist_ok=True)
                os.mkdir(d)
                rec.created(d)
            os.makedirs(os.path.join(d, 'data'), exist_ok=True)
            tmp = os.path.join(d, 'data', '~zapis.tmp')
            meta = {'verze': 1, 'soubor': self.entry.name, 'profil': self.profile, 'sekund': round(self.seconds, 1),
                    'opravy': self.fixes}
            jobs = [(stem + '.docx', lambda p: ocrexport.docx(p, self.pages, self.fixes)),
                    (stem + '.txt', lambda p: _text(p, ocrexport.txt(self.pages, self.fixes))),
                    (stem + '_zprava.txt', lambda p: _text(p, ocrexport.report(self.entry.name, self.pages, self.fixes,
                                                                               self.profile, self.seconds))),
                    (os.path.join('data', 'opravy.json'), lambda p: _text(p, json.dumps(meta, ensure_ascii=False, indent=1), False))]
            if ocrexport.tables(self.pages):
                jobs.insert(1, (stem + '.xlsx', lambda p: ocrexport.xlsx(p, self.pages, self.fixes)))
            if self.model_path and not os.path.exists(os.path.join(d, 'data', 'model.json')):
                jobs.append((os.path.join('data', 'model.json'), lambda p: shutil.copyfile(self.model_path, p)))
            try:
                for name, write in jobs:
                    write(tmp)
                    target = os.path.join(d, name)
                    rec.will_write(target)
                    os.replace(tmp, target)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
        self.saved_to, self.dirty = d, False
        activity.get().log('ulozeno', f'Přečtený text uložen, sporných slov zbývá {self.left()}', d, z=self.src)
        return d

    def saved_reading(self):
        """Poslední uložené čtení tohoto souboru (složka), nebo ''."""
        base, best = self.out_base(), ''
        try:
            names = os.listdir(os.path.dirname(base))
        except OSError:
            return ''
        for n in names:
            tail = n[len(os.path.basename(base)):]
            p = os.path.join(os.path.dirname(base), n)
            if n.startswith(os.path.basename(base)) and (not tail or (tail[0] == '_' and tail[1:].isdigit())) \
                    and os.path.isfile(os.path.join(p, 'data', 'model.json')) \
                    and (not best or os.path.getmtime(p) > os.path.getmtime(best)):
                best = p
        return best

    def resume(self, folder):
        """Pokračovat v kontrole uloženého čtení: model a opravy z jeho složky."""
        self.model_path = os.path.join(folder, 'data', 'model.json')
        self.pages = ocrmodel.load(self.model_path)
        try:
            with open(os.path.join(folder, 'data', 'opravy.json'), encoding='utf-8') as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            meta = {}
        self.fixes = {k: v for k, v in (meta.get('opravy') or {}).items() if isinstance(v, dict) and 'text' in v}
        self.profile, self.seconds = meta.get('profil', 'plny'), float(meta.get('sekund', 0) or 0)
        self.saved_to, self.dirty, self.state, self._full = folder, False, 'hotovo', {}


def _text(path, text, windows=True):
    """Text pro Windows (UTF-8 s BOM a CRLF, ať ho Poznámkový blok i Excel otevřou s háčky), data jako čisté UTF-8."""
    with open(path, 'w', encoding='utf-8-sig' if windows else 'utf-8', newline='\r\n' if windows else '\n') as fh:
        fh.write(text)
