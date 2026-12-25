"""Nápověda podle druhu obsahu: nenápadný odkaz ve stavovém řádku a okno „Co je na obrázku“ s nabídkou, co s ním.

Druh se počítá až chvíli po zobrazení (uživatel u obrázku zůstal), v jednom vlákně na pozadí. Fotka se nehlásí, ve složce
fotek by hláška jen překážela. Okno jde otevřít kdykoli a druh v něm přepnout ručně.
"""
import threading

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..core import kind

DELAY_MS = 900

# druh → (akce z registru, popis tlačítka, co udělá)
OFFER = {
    'foto': [
        ('auto_adjust', 'Vyrovnat světla a stíny', 'Automatické úrovně; výsledek jde vrátit a porovnat (klávesa O).'),
        ('enhance', 'Jas, kontrast, barvy…', 'Posuvníky s náhledem.'),
        ('old_photos', 'Digitalizace starých fotek…', 'Pro sken s jednou nebo více fotkami: najde je, narovná a uloží zvlášť.'),
        ('ai_check', 'Původ obrázku…', 'Značky fotoaparátu a stopy AI v souboru.')],
    'text': [
        ('ocr', 'Přečíst text…', 'Průběh čtení je vidět, sporná slova se schvalují po jednom, uložení do Wordu nebo TXT.'),
        ('rotate_any', 'Narovnat…', 'Otočení o pár stupňů, když je sken nakřivo.'),
        ('auto_adjust', 'Zvýraznit písmo', 'Vyrovná šedý nebo vybledlý podklad.')],
    'tabulka': [
        ('ocr', 'Přečíst tabulku…', 'Buňky a čísla jdou po kontrole uložit do Excelu.'),
        ('rotate_any', 'Narovnat…', 'Rovné linky pomohou při čtení.'),
        ('crop', 'Oříznout na výběr', 'Nejdřív označte tabulku tažením pravým tlačítkem.')],
    'vykres': [
        ('auto_adjust', 'Zvýraznit čáry', 'Vyrovná šedý nebo vybledlý podklad.'),
        ('grayscale', 'Stupně šedi', 'Odstraní barevný nádech papíru.'),
        ('rotate_any', 'Narovnat…', 'Otočení o pár stupňů.'),
        ('ocr', 'Přečíst popisky…', 'Kóty, čísla parcel a popisy součástek jako text.')],
}
NOTE = {'vykres': 'Převod čar na vektory, které by šly dál upravovat, program zatím neumí.',
        'nejasne': 'Druh se nepodařilo určit. Níže ho lze vybrat ručně.'}


def stars(sure):
    n = max(1, min(5, round(sure * 5)))
    return '★' * n + '☆' * (5 - n)


class KindHint(QObject):
    """Po zobrazení obrázku spočítá druh a ukáže ho ve stavovém řádku; `last` = poslední výsledek."""
    done = Signal(object, object)

    def __init__(self, win):
        super().__init__(win)
        self.win, self.key, self.last, self._thread = win, None, None, None
        self.timer = QTimer(self, singleShot=True, interval=DELAY_MS)
        self.timer.timeout.connect(self._start)
        self.done.connect(self._finish)
        win.viewer.loaded.connect(self.restart)
        win.status.labels['kind'].linkActivated.connect(lambda _l: win.do('kind'))

    def restart(self, *_):
        self.clear()
        if self.win.s.get('view.kind_hint') and kind.available():
            self.timer.start()

    def clear(self):
        self.timer.stop()
        self.key, self.last = object(), None
        self.win.status.clear('kind')

    def _start(self):
        v = self.win.viewer
        if self.win.mode != 'viewer' or v.cur is None or v.anim_doc is not None:
            return
        if self._thread is not None and self._thread.is_alive():      # předchozí obrázek se ještě počítá
            self.timer.start()
            return
        self._thread = threading.Thread(target=self._work, args=(self.key, v.cur), daemon=True)
        self._thread.start()

    def _work(self, key, pil):
        try:
            k = kind.classify(pil)
        except Exception as e:      # nápověda nesmí shodit prohlížeč
            k = kind.Kind('nejasne', 0.0, f'{type(e).__name__}: {e}')
        try:
            self.done.emit(key, k)
        except RuntimeError:        # okno se mezitím zavřelo
            pass

    def _finish(self, key, k):
        if key is not self.key:
            return
        self.last = k
        if k.sure >= kind.MIN_SHOW and k.id not in ('foto', 'nejasne'):
            self.win.status.set(kind=f'<a href="kind">Vypadá jako {kind.NAMES[k.id]}: co s tím?</a>')

    def stop(self):
        self.timer.stop()
        self.key = object()
        if self._thread is not None:
            self._thread.join(3)


class KindDialog(QDialog):
    """Co je na obrázku: druh, jistota, důvod a tlačítka úprav, které k němu patří. Vybraná akce je v `chosen`."""

    def __init__(self, parent, k, name=''):
        super().__init__(parent)
        self.setWindowTitle('Co je na obrázku' + (f' – {name}' if name else ''))
        self.setMinimumWidth(520)
        self.chosen = None
        lay = QVBoxLayout(self)
        head = QLabel(f'<h3 style="margin:0">Vypadá to na: {kind.NAMES[k.id]}</h3>'
                      f'<p style="margin:4px 0">Jistota {stars(k.sure)} · {k.why}</p>')
        lay.addWidget(head)
        row = QHBoxLayout()
        row.addWidget(QLabel('Nabídka pro:'))
        self.pick = QComboBox()
        for i in OFFER:
            self.pick.addItem(kind.NAMES[i], i)
        self.pick.setCurrentIndex(max(0, self.pick.findData(k.id)))
        row.addWidget(self.pick)
        row.addStretch()
        lay.addLayout(row)
        self.note = QLabel(NOTE.get(k.id, ''))
        self.note.setWordWrap(True)
        self.rows = QVBoxLayout()
        lay.addLayout(self.rows)
        lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.button(QDialogButtonBox.StandardButton.Close).setText('Zavřít')
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.buttons = {}
        self._fill(self.pick.currentData())
        self.pick.currentIndexChanged.connect(lambda _i: self._switch(self.pick.currentData()))

    def _switch(self, i):
        self.note.setText(NOTE.get(i, ''))
        self._fill(i)

    def _fill(self, i):
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.buttons = {}
        for aid, text, tip in OFFER[i]:
            b = QPushButton(text)
            b.setStyleSheet('text-align: left; padding: 5px 10px')
            b.clicked.connect(lambda _c=False, a=aid: self._choose(a))
            lab = QLabel(tip)
            lab.setWordWrap(True)
            lab.setStyleSheet('color: #555; margin-left: 12px')
            self.rows.addWidget(b)
            self.rows.addWidget(lab)
            self.buttons[aid] = b

    def _choose(self, aid):
        self.chosen = aid
        self.accept()
