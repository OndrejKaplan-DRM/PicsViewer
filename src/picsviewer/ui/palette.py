"""Hledání funkcí (Ctrl+Shift+F): každá akce, i zanořená v Pokročilém, a každá volba Nastavení podle slova.

Najde i to, co je uvnitř samostatných oken (Kóta v okně Výkres), a otevře to okno.
Bez ikon navíc: nabídka se otevře jen na požádání. Hledá se bez diakritiky a podle začátků slov v názvu,
cestě v menu, tipu a v synonymech (co lidé hledají jinými slovy: „černobílá“, „zmenšit“, „prodleva“…).
"""
import unicodedata

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QVBoxLayout)

from .. import shortcuts
from ..actions import ACTIONS
from ..settings import SCHEMA
from . import toolbars
from .winsize import fit

# Slova, kterými lidé funkci hledají, když neznají její název v programu.
SYNONYMA = {
    'resize': 'zmenšit zvětšit velikost rozlišení pixely změnit velikost mail email komprese menší soubor',
    'crop': 'oříznout výřez ořez uříznout okraje pasová fotka poměr stran čtverec',
    'rotate_left': 'otočit doleva natočit',
    'rotate_right': 'otočit doprava natočit',
    'rotate_any': 'narovnat křivá fotka horizont naklonit vyrovnat',
    'flip_h': 'zrcadlit zrcadlo převrátit',
    'flip_v': 'zrcadlit převrátit vzhůru nohama',
    'grayscale': 'černobílá černobíle šedá odbarvit',
    'negative': 'invertovat inverzní kinofilm',
    'enhance': 'zesvětlit ztmavit světlejší tmavší tmavá světlá vybledlá barvy',
    'auto_adjust': 'vylepšit zesvětlit tmavá vybledlá fotka automaticky barvy',
    'sharpen': 'zaostřit ostrost rozmazaná neostrá',
    'blur': 'rozostřit',
    'save_as': 'převést konvertovat formát jpg png webp heic pdf export exportovat kvalita komprese',
    'batch': 'hromadně dávka přejmenovat číslovat očíslovat mnoho souborů najednou',
    'delete': 'odstranit vymazat koš',
    'copy': 'schránka mail email poslat sdílet',
    'paste': 'schránka',
    'copy_to': 'flashka usb disk záloha',
    'filter': 'hledat najít vyhledat fotku soubor podle jména',
    'undo': 'vrátit krok zpět omyl obnovit',
    'dropped_edits': 'neuložené ztracené smazané úpravy obnovit zachránit záloha pád',
    'compare': 'rozdíl porovnat dva dvě obrázky fotky',
    'dupes': 'duplicity stejné fotky podobné dvojče dvojčata',
    'quick_sort': 'třídit roztřídit rozdělit fotky',
    'sort_name': 'seřadit pořadí',
    'sort_date': 'seřadit pořadí',
    'sort_taken': 'seřadit pořadí kdy foceno',
    'settings': 'možnosti předvolby konfigurace',
    'print': 'vytisknout tiskárna',
    'contact_sheet': 'náhledy tisk mřížka pdf arch koláž víc fotek na jeden papír',
    'note': 'komentář poznámka popisek',
    'tags_edit': 'osoba osoby lidé jméno kdo popisek',
    'rate_5': 'hvězdy ohodnotit nejlepší',
    'old_photos': 'sken skener skenování staré fotky album narovnat oříznout',
    'ocr': 'ocr text rozpoznat přečíst vytáhnout opsat text sken skener dokument',
    'kind': 'druh obsahu rozpoznat typ schéma plán mapa výkres tabulka text fotka co to je',
    'vector': 'vektor vektory vektorizace křivky trasovat překreslit schéma plán mapa nákres kóty měřítko cad dxf svg autocad corel',
    'info': 'exif metadata vlastnosti informace údaje poloha kde kdy foceno fotoaparát',
    'strip_meta': 'soukromí anonymizovat poloha místo osobní údaje smazat',
    'ai_check': 'ai umělá inteligence vygenerováno původ ',
    'problem': 'chyba nefunguje pomoc podpora hlášení log deník',
    'keys_help': 'klávesy zkratky nápověda',
    'tutorials': 'tutoriál návod ukázka naučit průvodce video jak na to',
    'tour': 'návod ukázka tipy naučit',
    'versions': 'historie verze originál',
    'open_in': 'pdf-boy ocr-boy paint-boy pdfboy ocrboy paintboy předat poslat sourozenec jiný program sada boy kreslit šipka začernit',
    'set_wallpaper': 'tapeta plocha pozadí',
    'fullscreen': 'celá obrazovka',
    'slideshow': 'promítat promítnout přehrávat smyčka televize',
    'view.slideshow_s': 'prodleva rychlost střídání čas sekundy',
    'zoom_in': 'přiblížit',
    'zoom_out': 'oddálit',
    'loupe': 'přiblížit detail',
    'assoc': 'přidružit výchozí prohlížeč otevírat dvojklikem',
    'clear_cache': 'uvolnit místo na disku',
}


def fold(s):
    """Malá písmena bez diakritiky – „Oříznout“ najde i „oriznout“."""
    s = unicodedata.normalize('NFKD', s or '').lower()
    return ''.join(c for c in s if not unicodedata.combining(c))


def _words(s):
    return [w for w in ''.join(c if c.isalnum() else ' ' for c in fold(s)).split() if w]


def entries():
    """Všechny položky k hledání: (druh, id, název, cesta, klávesy, tip)."""
    out = []
    for a in ACTIONS:
        if a.id == '-' or not a.label:
            continue
        keys = ', '.join(k for k in a.keys if ':' not in k[:2]) or ', '.join(k[2:] for k in a.keys)
        out.append(('akce', a.id, a.label.rstrip('…'), a.menu.replace('/', ' › '), keys, a.tip))
    for key, opt in SCHEMA.items():
        out.append(('volba', key, opt.label, 'Nastavení › ' + opt.group, '', opt.tip))
    for wid, title, text, keys in shortcuts.rows(every=False):
        out.append(('okno', wid, text, f'v okně {title}', keys, f'Otevře okno {title}, funkce je v něm.'))
    return out


def score(query, entry):
    """0 = nenalezeno. Každé slovo dotazu musí začínat některé slovo položky (nebo v něm být)."""
    q = _words(query)
    if not q:
        return 1
    kind, eid, label, path, _keys, tip = entry
    lw = _words(label)
    other = _words(path) + _words(tip) + _words(SYNONYMA.get(eid, '')) + _words(eid.replace('_', ' ')) if kind != 'okno' else []
    total = 0
    for w in q:
        if any(x.startswith(w) for x in lw):
            total += 10
        elif any(x.startswith(w) for x in other):
            total += 4
        elif any(w in x for x in lw + other):
            total += 1
        else:
            return 0
    return total / 4 if kind == 'okno' else total + (2 if kind == 'akce' else 0)       # části oken až za tím, co je v nabídce


def search(query, items=None, limit=60):
    items = entries() if items is None else items
    hits = [(score(query, e), i, e) for i, e in enumerate(items)]
    hits = [h for h in hits if h[0] > 0]
    hits.sort(key=lambda h: (-h[0], h[1]))
    return [h[2] for h in hits[:limit]]


class Palette(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle('Najít funkci')
        fit(self, 620, 440)
        lay = QVBoxLayout(self)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText('Napište, co chcete udělat: otočit, oříznout, převést do PDF, OCR, tapeta…')
        self.list = QListWidget()
        self.hint = QLabel('Enter spustí, šipky vybírají, Esc zavře. Šedá položka teď nejde použít.')
        self.hint.setStyleSheet('color: #555')
        self.pin = QCheckBox('Mít na panelu nástrojů')
        self.pin.setToolTip('Vybraná funkce bude mít svou ikonu nahoře na panelu; stejně se odtud zase odebere.')
        self.pin.clicked.connect(self._toggle_pin)
        lay.addWidget(self.edit)
        lay.addWidget(self.list, 1)
        foot = QHBoxLayout()
        foot.addWidget(self.hint, 1)
        foot.addWidget(self.pin)
        lay.addLayout(foot)
        self.items = entries()
        self.edit.textChanged.connect(self.refresh)
        self.edit.returnPressed.connect(self.run_current)
        self.list.itemActivated.connect(lambda _it: self.run_current())
        self.list.currentItemChanged.connect(lambda *_: self._show_pin())
        self.edit.installEventFilter(self)
        self.refresh('')

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() == ev.Type.KeyPress and ev.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up,
                                                                             Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
            self.list.keyPressEvent(ev)
            return True
        return super().eventFilter(obj, ev)

    def refresh(self, text=None):
        text = self.edit.text() if text is None else text
        self.list.clear()
        qa = getattr(self.win, 'qa', {})
        for e in search(text, self.items):
            kind, eid, label, path, keys, tip = e
            right = f'   [{keys}]' if keys else ''
            it = QListWidgetItem(f'{label}   — {path}{right}')
            it.setData(Qt.ItemDataRole.UserRole, (kind, eid))
            if tip:
                it.setToolTip(tip)
            if kind != 'volba' and eid in qa and not qa[eid].isEnabled():
                it.setForeground(QColor('#999'))
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _show_pin(self):
        cur = self.current()
        ok = bool(cur) and cur[0] == 'akce' and toolbars.pinnable(self.win, cur[1])
        self.pin.setEnabled(ok)
        self.pin.setChecked(ok and cur[1] in toolbars.pins(self.win.s))

    def _toggle_pin(self, on):
        cur = self.current()
        if cur:
            toolbars.set_pin(self.win, cur[1], on)
        self.edit.setFocus()

    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def run_current(self):
        cur = self.current()
        if not cur:
            return
        kind, eid = cur
        self.accept()
        if kind == 'volba':
            self.win.act_settings(focus_key=eid)
            return
        qa = getattr(self.win, 'qa', {})
        if eid in qa:
            if not qa[eid].isEnabled():
                self.win.status_msg('Tuto funkci teď nejde použít (např. chybí otevřený obrázek nebo výběr).')
                return
            qa[eid].trigger()
        else:
            self.win.do(eid)
