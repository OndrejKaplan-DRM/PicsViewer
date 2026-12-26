"""Nastavení se schématem: jeden zdroj pravdy pro výchozí hodnoty, typy, popisky i dialog Nastavení.

Ukládá se do čitelného INI (config/PicsViewer.ini) atomicky (dočasný soubor + přejmenování).
Poškozený nebo ručně rozbitý INI nevadí: neplatná hodnota se tiše vrátí na výchozí.
"""
import configparser
import json
import os
from dataclasses import dataclass, field

from .core import safeio


@dataclass
class Opt:
    type: str            # bool, int, float, str, choice, color
    default: object
    label: str
    group: str
    choices: list = field(default_factory=list)   # [(hodnota, popisek)]
    min: float = 0
    max: float = 0
    level: int = 2       # 1 běžné, 2 rozšířené, 3 pokročilé
    tip: str = ''


def C(*pairs):
    return [tuple(p.split('=', 1)) for p in pairs]


SCHEMA = {
    # --- Vzhled ---
    'ui.theme': Opt('choice', 'classic', 'Vzhled', 'Vzhled',
                    C('classic=Klasický (Windows 2000 / Total Commander)', 'xp=Windows XP (béžový)',
                      'system=Systémový'), level=1),
    'ui.font': Opt('str', 'Tahoma', 'Písmo rozhraní (prázdné = systémové)', 'Vzhled'),
    'ui.font_size': Opt('float', 8.8, 'Velikost písma (pt)', 'Vzhled', min=7, max=16),
    'ui.fkey_bar': Opt('bool', True, 'Lišta funkčních kláves dole (F2–F12)', 'Vzhled', level=1),
    'ui.toolbar': Opt('choice', 'simple', 'Panel nástrojů', 'Vzhled',
                      C('simple=Jen základní ikony podle toho, co se děje', 'full=Všechny ikony'), level=1,
                      tip='Další funkce jde na panel připnout z okna Najít funkci (Ctrl+Shift+F).'),
    'ui.toolbar_pins': Opt('str', '', 'Připnuté funkce na panelu nástrojů (oddělené středníkem)', 'Vzhled', level=3),
    'ui.toolbar_text': Opt('bool', False, 'Popisky pod ikonami panelu nástrojů', 'Vzhled'),
    'ui.single_instance': Opt('bool', True, 'Soubor otevřený z Průzkumníku poslat do už otevřeného okna', 'Vzhled',
                              tip='Platí pro dvojklik na soubor; obyčejné spuštění vždy otevře nové okno.'),
    # --- Procházení ---
    'browse.restore_last': Opt('bool', True, 'Po startu otevřít naposledy použitou složku', 'Procházení', level=1),
    'browse.start_folder': Opt('str', '', 'Výchozí složka (když se neobnovuje poslední)', 'Procházení'),
    'browse.view_mode': Opt('choice', 'thumbs', 'Zobrazení souborů', 'Procházení',
                            C('thumbs=Miniatury', 'details=Podrobnosti', 'list=Seznam'), level=1),
    'browse.thumb_size': Opt('int', 140, 'Velikost miniatur (px)', 'Procházení', min=48, max=512, level=1),
    'browse.show_names': Opt('bool', True, 'Jména souborů pod miniaturami', 'Procházení'),
    'browse.show_parent': Opt('bool', True, 'Položka „..“ pro nadřazenou složku (jako v TC)', 'Procházení'),
    'browse.folders_first': Opt('bool', True, 'Složky před soubory', 'Procházení'),
    'browse.sort_key': Opt('choice', 'name', 'Řadit podle', 'Procházení',
                           C('name=Jména (přirozeně: 2 < 10)', 'date=Data změny', 'size=Velikosti',
                             'type=Typu', 'dims=Rozměrů', 'taken=Data pořízení (EXIF)', 'rating=Hodnocení ★')),
    'browse.sort_desc': Opt('bool', False, 'Řadit sestupně', 'Procházení'),
    'browse.show_all': Opt('bool', False, 'Zobrazit i nepodporované soubory', 'Procházení'),
    'browse.show_hidden': Opt('bool', False, 'Zobrazit skryté a systémové soubory', 'Procházení'),
    'browse.ai_badges': Opt('bool', True, 'Odznak „AI“ na miniaturách obrázků se značkou AI v metadatech',
                            'Procházení'),
    'browse.folder_previews': Opt('bool', True, 'Náhledy obsahu na ikonách složek', 'Procházení'),
    'browse.watch': Opt('bool', True, 'Sledovat změny ve složce a obnovit seznam', 'Procházení'),
    'browse.quicklook_pct': Opt('int', 85, 'Mezerník – rychlý náhled: velikost (% okna)', 'Procházení',
                                min=40, max=100),
    # --- Prohlížení ---
    'view.fit': Opt('choice', 'fit_big', 'Přizpůsobení obrázku oknu', 'Prohlížení',
                    C('fit_big=Zmenšit jen velké (malé 1:1)', 'fit=Přizpůsobit vždy',
                      'width=Na šířku', 'actual=Skutečná velikost 1:1'), level=1),
    'view.wheel': Opt('choice', 'navigate', 'Kolečko myši v prohlížeči', 'Prohlížení',
                      C('navigate=Další / předchozí soubor (Ctrl = lupa)', 'zoom=Lupa (Ctrl = další soubor)'), level=1),
    'view.keep_zoom': Opt('bool', False, 'Zachovat zvětšení a posun při přechodu na další obrázek', 'Prohlížení'),
    'view.jump': Opt('int', 50, 'PgUp / PgDn přeskočí o (souborů)', 'Prohlížení', min=2, max=1000, level=1),
    'view.wrap': Opt('bool', False, 'Za posledním souborem pokračovat od prvního', 'Prohlížení'),
    'view.bg': Opt('color', '#3a3a3a', 'Pozadí prohlížeče', 'Prohlížení'),
    'view.fs_bg': Opt('color', '#000000', 'Pozadí celé obrazovky', 'Prohlížení'),
    'view.checker': Opt('bool', True, 'Šachovnice pod průhlednými místy', 'Prohlížení'),
    'view.smooth_up': Opt('bool', False, 'Vyhlazovat při zvětšení nad 100 % (vypnuto = ostré pixely)',
                          'Prohlížení'),
    'view.exif_rotate': Opt('bool', True, 'Otáčet podle EXIF (orientace fotoaparátu)', 'Prohlížení'),
    'view.color_manage': Opt('bool', True, 'Správa barev: převést vložený profil ICC do sRGB', 'Prohlížení'),
    'view.animate': Opt('bool', True, 'Přehrávat animace (GIF, WebP, APNG)', 'Prohlížení'),
    'view.fs_overlay': Opt('bool', True, 'Na celé obrazovce ukázat jméno a pořadí', 'Prohlížení'),
    'view.kind_hint': Opt('bool', True, 'Ve stavovém řádku napovědět, co je na obrázku (text, tabulka, výkres)', 'Prohlížení'),
    'view.loupe': Opt('int', 3, 'Lupa (klávesa Z): zvětšení', 'Prohlížení', min=2, max=8, level=3),
    'view.slideshow_s': Opt('float', 3.0, 'Prezentace: interval (s)', 'Prohlížení', min=0.5, max=60),
    'view.confirm_unsaved': Opt('bool', True, 'Ptát se na uložení upraveného obrázku', 'Prohlížení'),
    'view.raw_full': Opt('bool', False, 'RAW: plné vyvolání místo vloženého náhledu (pomalé)', 'Prohlížení',
                         level=3),
    # --- Soubory ---
    'files.recycle': Opt('bool', True, 'Mazat do Koše (Shift+Del maže trvale)', 'Soubory', level=1),
    'files.confirm_delete': Opt('bool', True, 'Potvrzovat mazání', 'Soubory'),
    'files.jpeg_lossless_rotate': Opt('bool', True, 'Otočení JPEG ukládat bezztrátově (příznak EXIF)',
                                      'Soubory', level=1),
    'files.save_mode': Opt('choice', 'version', 'Uložit (Ctrl+S) upravený obrázek', 'Soubory',
                           C('version=jako novou verzi vedle originálu (Foto_v02.0.jpg), originál nechat',
                             'overwrite=přes otevřený soubor (Ctrl+Z ho vrátí)'), level=1,
                           tip='Verze se neřetězí: další úprava verze Foto_v02.0 dá Foto_v02.1, nová úprava originálu Foto_v03.0. '
                           'Přes originál vždy uloží Soubor → Pokročilé → Uložit přes originál.'),
    'diary.keep_days': Opt('int', 30, 'Pracovní deník: dny ve složce, starší sbalit do Archivu', 'Soubory',
                           min=3, max=3650, level=3),
    'files.keep_meta': Opt('bool', True, 'Při ukládání zachovat EXIF a profil ICC', 'Soubory'),
    'files.editor': Opt('str', 'mspaint.exe', 'Externí editor (F4)', 'Soubory', level=1,
                        tip='Příkaz nebo cesta k programu; soubor se předá jako parametr.'),
    'files.editor2': Opt('str', '', 'Druhý editor (Shift+F4)', 'Soubory'),
    'files.clip_name': Opt('str', 'Schranka_{datum}.png', 'Jméno souboru při vložení obrázku ze schránky',
                           'Soubory'),
    'files.sevenzip': Opt('str', '', 'Program 7-Zip pro RAR a CBR (prázdné = najít sám)', 'Soubory', level=3,
                          tip='Cesta k 7z.exe. Bez nastavení se hledá vedle programu, v registru a v Program Files.'),
    'files.ocrboy': Opt('str', '', 'Program OCR-boy pro čtení textu (prázdné = najít sám)', 'Soubory', level=3,
                        tip='Cesta k OCRboy-cli.exe nebo ke složce s nastroj.json. Bez nastavení se hledá ve společné '
                            'složce Boy\\ vedle PicsVieweru.'),
    'ocr.profile': Opt('choice', 'plny', 'Čtení textu (OCR)', 'Soubory',
                       C('plny=Pečlivé – oba motory na každém řádku (doporučeno)', 'rychly=Rychlé – asi 2× rychlejší'),
                       tip='Pečlivé čtení je pomalejší, ale méně se mýlí v číslech a diakritice.'),
    'ocr.nazorne': Opt('bool', True, 'Průběh čtení textu ukazovat názorně (rámečky, čtené řádky, hlasování motorů)', 'Soubory',
                       tip='Vypnuto = výsledek se ukáže hned po dočtení. Samotné čtení je stejně rychlé.'),
    'oldphoto.sila': Opt('choice', 'jemne', 'Staré fotky: úprava', 'Soubory',
                         C('nic=Jen narovnat a oříznout', 'jemne=Jemně – vybledlé barvy a tmavé fotky',
                           'stredne=Středně – i zrnění', 'vyrazne=Výrazně'),
                         tip='Nic se nedokresluje ani nedoostřuje. Sken zůstane vždycky beze změny.'),
    'oldphoto.format': Opt('choice', 'png', 'Staré fotky: formát', 'Soubory',
                           C('png=PNG (bez ztráty kvality)', 'jpeg=JPEG (kvalita 95 %, menší soubory)', 'tiff=TIFF (bez ztráty kvality)')),
    'oldphoto.sub': Opt('bool', False, 'Staré fotky: ukládat do podsložky _PicsViewer\\_output', 'Soubory',
                        tip='Vypnuto = vedle skenu jako Sken_foto01, Sken_foto02…'),
    'oldphoto.rim': Opt('bool', False, 'Staré fotky: oříznout bílý okraj papíru', 'Soubory',
                        tip='Staré fotky mívají kolem obrazu bílý rámeček. Zapnuto = uloží se jen obraz.'),
    'vektor.embed': Opt('bool', True, 'Výkres: do SVG uložit i předlohu (sken)', 'Soubory',
                        tip='Rozdělaný výkres jde pak otevřít i bez původního skenu. Soubor je o velikost skenu v JPEG větší.'),
    'tags.mode': Opt('choice', 'embed', 'Hodnocení, štítky a popis ukládat', 'Soubory',
                     C('embed=do souboru, a kde to nejde, vedle do .xmp', 'sidecar=vždy vedle do jméno.xmp'),
                     level=1, tip='Do souboru se zapíšou jen údaje, obraz se nepřekóduje. Vedlejší .xmp čte '
                     'Lightroom, Bridge a darktable; hvězdičky v souboru ukáže i Průzkumník Windows.'),
    'tags.keep_mtime': Opt('bool', True, 'Hodnocení, štítky ani popis nemění datum změny souboru', 'Soubory',
                           tip='Řazení podle data zůstane. Pozor: zálohovací program, který porovnává jen datum '
                           'a velikost (robocopy, FreeFileSync), pak změnu nemusí poznat.'),
    # --- Zpět a znovu ---
    'edit.undo_steps': Opt('int', 30, 'Počet kroků Zpět u úprav obrázku', 'Soubory', min=1, max=200),
    'edit.autosave': Opt('bool', True, 'Zálohovat rozdělané úpravy obrázku (po pádu programu je nabídne)', 'Soubory', level=1),
    'edit.undo_mb': Opt('int', 1500, 'Paměť pro kroky Zpět (MB)', 'Soubory', min=100, max=16000, level=3),
    'files.journal': Opt('bool', True, 'Pamatovat si změny souborů, aby šly vrátit (Ctrl+Z)', 'Soubory', level=1,
                         tip='Uložení, otočení, přejmenování, přesun, kopie i mazání do Koše; zálohy ve složce BackUp.'),
    'files.journal_mb': Opt('int', 2048, 'Místo na disku pro zálohy vrácení (MB)', 'Soubory', min=50, max=100000,
                            level=3),
    # --- Výkon ---
    'perf.prefetch': Opt('int', 2, 'Předčítat sousední obrázky (na každou stranu)', 'Výkon', min=0, max=6),
    'perf.cache_mb': Opt('int', 800, 'Paměť pro načtené obrázky (MB)', 'Výkon', min=100, max=8000),
    'perf.thumb_cache': Opt('bool', True, 'Ukládat miniatury do cache na disk', 'Výkon'),
    'perf.thumb_cache_mb': Opt('int', 512, 'Max. velikost cache miniatur (MB)', 'Výkon', min=16, max=8000),
    'perf.threads': Opt('int', 0, 'Vlákna pro miniatury (0 = podle procesoru)', 'Výkon', min=0, max=32,
                        level=3),
    'perf.shell_thumbs': Opt('bool', True, 'Miniatury neznámých souborů (video…) od Windows', 'Výkon'),
    # --- Tisk ---
    'print.mode': Opt('choice', 'fit', 'Velikost na stránce', 'Tisk',
                      C('fit=Přizpůsobit stránce', 'actual=Skutečná velikost (podle DPI)', 'scale=Měřítko %')),
    'print.scale': Opt('int', 100, 'Měřítko (%)', 'Tisk', min=5, max=1000),
    'print.center': Opt('bool', True, 'Vycentrovat', 'Tisk'),
    'print.caption': Opt('bool', False, 'Vytisknout jméno souboru pod obrázek', 'Tisk'),
    'print.margin_mm': Opt('int', 10, 'Okraje (mm)', 'Tisk', min=0, max=50),
    'sheet.cols': Opt('int', 5, 'Kontaktní arch: sloupců', 'Tisk', min=1, max=20),
    'sheet.rows': Opt('int', 6, 'Kontaktní arch: řádků', 'Tisk', min=1, max=30),
    'sheet.gap_mm': Opt('int', 3, 'Kontaktní arch: mezera mezi obrázky (mm)', 'Tisk', min=0, max=30),
    'sheet.caption': Opt('choice', 'name', 'Kontaktní arch: popisek', 'Tisk',
                         C('none=Bez popisku', 'name=Jméno', 'name_date=Jméno a datum',
                           'full=Jméno, rozměry, velikost a datum')),
    'sheet.stars': Opt('bool', True, 'Kontaktní arch: hvězdičky hodnocení u jména', 'Tisk'),
    'sheet.header': Opt('bool', True, 'Kontaktní arch: záhlaví (složka, datum, strana)', 'Tisk'),
    'sheet.fill': Opt('bool', False, 'Kontaktní arch: vyplnit buňku (oříznout okraje obrázku)', 'Tisk'),
    'sheet.paper': Opt('choice', 'A4', 'Kontaktní arch: papír', 'Tisk', C('A4=A4', 'A3=A3', 'A5=A5', 'Letter=Letter')),
    'sheet.orient': Opt('choice', 'auto', 'Kontaktní arch: orientace', 'Tisk',
                        C('auto=Podle mřížky', 'portrait=Na výšku', 'landscape=Na šířku')),
    'sheet.img_dpi': Opt('int', 150, 'Kontaktní arch: rozlišení při uložení do obrázků (DPI)', 'Tisk', min=50, max=600),
}

GROUPS = ['Vzhled', 'Procházení', 'Prohlížení', 'Soubory', 'Výkon', 'Tisk']


class Settings:
    """Hodnoty podle SCHEMA + volné sekce (oblíbené, nedávné, klávesy, rozložení)."""

    def __init__(self, path):
        self.path = str(path)
        self.load_error = ''
        try:
            self.cp = self._read()
        except OSError:                       # ještě není, nebo ho drží jiný program: výchozí hodnoty, zápis ho nesmaže
            self.cp = self._parser()
        except (configparser.Error, UnicodeDecodeError) as e:
            self.load_error = str(e)
            self.cp = self._parser()
            safeio.keep_broken(self.path)
        self._base = self._flat(self.cp)      # co bylo v souboru při posledním čtení nebo zápisu

    @staticmethod
    def _parser():
        cp = configparser.ConfigParser(interpolation=None)
        cp.optionxform = str
        return cp

    def _read(self):
        cp = self._parser()
        cp.read_string(safeio.read_text(self.path, 'utf-8-sig'))      # Poznámkový blok umí na začátek přidat BOM
        return cp

    @staticmethod
    def _flat(cp):
        return {(sec, k): v for sec in cp.sections() for k, v in cp.items(sec)}

    # --- hodnoty podle schématu ---
    @staticmethod
    def _split(key):
        sec, name = key.split('.', 1)
        return sec, name

    def get(self, key):
        opt = SCHEMA[key]
        sec, name = self._split(key)
        raw = self.cp.get(sec, name, fallback=None)
        if raw is None:
            return opt.default
        try:
            return self._parse(opt, raw)
        except (ValueError, TypeError):
            return opt.default

    @staticmethod
    def _parse(opt, raw):
        t = opt.type
        if t == 'bool':
            low = raw.strip().lower()
            if low in ('1', 'true', 'yes', 'ano', 'on'):
                return True
            if low in ('0', 'false', 'no', 'ne', 'off'):
                return False
            raise ValueError(raw)
        if t in ('int', 'float'):
            v = int(raw) if t == 'int' else float(raw)
            if opt.max > opt.min and not (opt.min <= v <= opt.max):
                raise ValueError(raw)
            return v
        if t == 'choice':
            if raw not in [c[0] for c in opt.choices]:
                raise ValueError(raw)
            return raw
        if t == 'color':
            if not (raw.startswith('#') and len(raw) in (4, 7)):
                raise ValueError(raw)
        return raw

    def set(self, key, value):
        opt = SCHEMA[key]
        sec, name = self._split(key)
        if not self.cp.has_section(sec):
            self.cp.add_section(sec)
        if opt.type == 'bool':
            value = '1' if value else '0'
        self.cp.set(sec, name, str(value))

    def reset(self, key):
        sec, name = self._split(key)
        if self.cp.has_section(sec):
            self.cp.remove_option(sec, name)

    # --- volné sekce ---
    def section(self, sec):
        return dict(self.cp.items(sec)) if self.cp.has_section(sec) else {}

    def set_section(self, sec, data: dict):
        if self.cp.has_section(sec):
            self.cp.remove_section(sec)
        self.cp.add_section(sec)
        for k, v in data.items():
            self.cp.set(sec, str(k), str(v))

    def get_raw(self, sec, name, default=''):
        return self.cp.get(sec, name, fallback=default)

    def set_raw(self, sec, name, value):
        if not self.cp.has_section(sec):
            self.cp.add_section(sec)
        self.cp.set(sec, name, str(value))

    def get_list(self, sec, name):
        try:
            v = json.loads(self.get_raw(sec, name, '[]'))
            return v if isinstance(v, list) else []
        except ValueError:
            return []

    def set_list(self, sec, name, items):
        self.set_raw(sec, name, json.dumps(list(items), ensure_ascii=False))

    # --- oblíbené: [Favorites] 1 = Jméno|Cesta ---
    def favorites(self):
        out = []
        items = sorted(self.section('Favorites').items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999)
        for _, v in items:
            name, _, path = v.partition('|')
            if path:
                out.append((name, path))
        return out

    def set_favorites(self, favs):
        self.set_section('Favorites', {str(i + 1): f'{n}|{p}' for i, (n, p) in enumerate(favs)})

    def push_recent(self, name, value, limit=20):
        items = [x for x in self.get_list('Recent', name) if x != value]
        items.insert(0, value)
        self.set_list('Recent', name, items[:limit])

    # --- uložení ---
    def _merge(self):
        """Změny tohoto okna přenese na to, co je teď v souboru: druhé okno programu ani ruční úprava se neztratí."""
        try:
            disk = self._read()
        except (FileNotFoundError, configparser.Error, UnicodeDecodeError):
            return                            # není s čím slučovat: zapíše se celé nastavení tohoto okna
        mine = self._flat(self.cp)
        for key in {k for k in mine.keys() | self._base.keys() if mine.get(k) != self._base.get(k)}:
            sec, name = key
            if key in mine:
                if not disk.has_section(sec):
                    disk.add_section(sec)
                disk.set(sec, name, mine[key])
            elif disk.has_section(sec):
                disk.remove_option(sec, name)
        self.cp = disk

    def save(self):
        os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
        with safeio.exclusive(self.path):
            self._merge()
            with safeio.writing(self.path) as tmp, open(tmp, 'w', encoding='utf-8') as fh:
                fh.write('; PicsViewer – nastavení. Lze upravovat ručně; neplatná hodnota = výchozí.\n')
                self.cp.write(fh)
        self._base = self._flat(self.cp)
