"""Registr akcí a kláves: jediný zdroj pravdy pro menu, panel nástrojů, zkratky, nápovědu F1 i dokumentaci.

Klávesa bez předpony platí v celém okně (QAction). Předpona `v:` platí jen v prohlížeči obrázku,
`b:` jen v seznamu souborů – tam je obsluhuje widget, takže písmena v seznamu dál slouží
k rychlému hledání (jako v Total Commanderu) a v prohlížeči jako zkratky (jako v IrfanView).
Úroveň: 1 = na očích (panel nástrojů, F-klávesy), 2 = hlavní menu, 3 = zanořené (Pokročilé).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Act:
    id: str
    label: str
    keys: tuple
    menu: str
    level: int = 2
    icon: str = ''
    tip: str = ''
    check: bool = False


def A(id, label='', keys='', menu='', level=2, icon='', tip='', check=False):
    return Act(id, label, tuple(k.strip() for k in keys.split(';') if k.strip()), menu, level, icon, tip, check)


ACTIONS = [
    # --- Soubor ---
    A('open_file', 'Otevřít soubor…', 'Ctrl+O', 'Soubor', 2, 'open'),
    A('open_folder', 'Otevřít složku…', 'Ctrl+Shift+O', 'Soubor', 2, 'folder'),
    A('save', 'Uložit', 'Ctrl+S', 'Soubor', 1, 'save',
      'Uloží úpravy jako novou verzi Foto_v02.0.jpg vedle originálu (originál zůstane); volba v Nastavení → Soubory'),
    A('save_over', 'Uložit přes originál', '', 'Soubor/Pokročilé', 3, '',
      'Přepíše otevřený soubor; Ctrl+Z ho vrátí ze zálohy'),
    A('versions', 'Verze souboru…', 'v:Shift+V; b:Shift+V', 'Soubor', 2, 'history',
      'Originál a všechny jeho verze Foto_vRR.I vedle sebe; otevřít, porovnat s originálem'),
    A('save_as', 'Uložit jako / převést formát…', 'Ctrl+Shift+S; F9; v:S', 'Soubor', 1, 'convert',
      'Převod do jiného formátu s volbou kvality a odhadem velikosti'),
    A('batch', 'Dávkový převod a přejmenování…', 'Ctrl+B; v:B', 'Soubor', 2, 'batch'),
    A('print', 'Tisk…', 'Ctrl+P', 'Soubor', 1, 'print', 'Tisk s náhledem; přizpůsobení stránce nebo skutečná velikost'),
    A('contact_sheet', 'Kontaktní arch…', 'Ctrl+Shift+K', 'Soubor', 2, 'sheet',
      'Mřížka miniatur na stránky: tisk, PDF nebo obrázky; z výběru (2+) nebo celé složky'),
    A('-'),
    A('rename', 'Přejmenovat', 'F2', 'Soubor', 1, 'rename'),
    A('copy_to', 'Kopírovat do…', 'F5', 'Soubor', 1, 'copy'),
    A('move_to', 'Přesunout do…', 'F6', 'Soubor', 1, 'move'),
    A('new_folder', 'Nová složka', 'F7', 'Soubor', 2, 'newfolder'),
    A('delete', 'Smazat (do Koše)', 'Del', 'Soubor', 1, 'delete'),
    A('delete_perm', 'Smazat trvale', 'Shift+Del', 'Soubor/Pokročilé', 3),
    A('-'),
    A('edit_ext', 'Upravit v externím editoru', 'F4', 'Soubor', 1, 'edit'),
    A('edit_ext2', 'Upravit ve druhém editoru', 'Shift+F4', 'Soubor/Pokročilé', 3),
    A('open_in', 'Otevřít v jiném programu řady Boy', 'Ctrl+J', 'Soubor', 1, '',
      'Předá soubor PDF-boyi, OCR-boyi nebo Paint-Boyi, když leží ve společné složce s PicsViewerem'),
    A('open_default', 'Otevřít ve výchozím programu Windows', 'Shift+Return', 'Soubor', 2),
    A('show_in_explorer', 'Ukázat v Průzkumníku', 'Ctrl+E', 'Soubor/Pokročilé', 3),
    A('set_wallpaper', 'Nastavit jako tapetu plochy', '', 'Soubor/Pokročilé', 3),
    A('-'),
    A('exit', 'Konec', 'Alt+X', 'Soubor', 2),
    # --- Úpravy ---
    A('undo', 'Zpět', 'Ctrl+Z', 'Úpravy', 1, 'undo',
      'Vrátí poslední úpravu obrázku, a když žádná není, poslední změnu souboru (uložení, otočení, přejmenování…)'),
    A('redo', 'Znovu', 'Ctrl+Y; Ctrl+Shift+Z', 'Úpravy', 1, 'redo'),
    A('revert', 'Vrátit všechny úpravy obrázku', '', 'Úpravy', 2),
    A('dropped_edits', 'Zahozené úpravy…', '', 'Úpravy', 2, '',
      'Upravené obrázky, které se neuložily: program je drží ještě měsíc'),
    A('before_after', 'Před / po (čára, vedle sebe)', 'v:O', 'Úpravy', 1, 'beforeafter',
      'Porovná úpravy s originálem: příčná čára (táhne se myší), dva snímky vedle sebe, vypnuto'),
    A('journal_clear', 'Vymazat historii změn souborů…', '', 'Úpravy/Historie', 3),
    A('-'),
    A('copy', 'Kopírovat (soubory / obrázek)', 'Ctrl+C', 'Úpravy', 2),
    A('cut', 'Vyjmout soubory', 'Ctrl+X', 'Úpravy', 2),
    A('paste', 'Vložit (soubory / obrázek ze schránky)', 'Ctrl+V', 'Úpravy', 2),
    A('copy_path', 'Kopírovat cestu', 'Ctrl+Shift+C', 'Úpravy', 2),
    A('-'),
    A('select_all', 'Vybrat vše', 'Ctrl+A', 'Úpravy', 2),
    A('invert_sel', 'Obrátit výběr', 'Ctrl+Shift+A', 'Úpravy', 3),
    A('filter', 'Filtr jmen…', 'Ctrl+F', 'Úpravy', 2, 'filter'),
    # --- Obrázek ---
    A('rotate_left', 'Otočit doleva', 'v:L', 'Obrázek', 1, 'rotl'),
    A('rotate_right', 'Otočit doprava', 'v:R', 'Obrázek', 1, 'rotr'),
    A('rotate_180', 'Otočit o 180°', '', 'Obrázek', 2),
    A('flip_h', 'Překlopit vodorovně', 'v:H', 'Obrázek', 2, 'fliph'),
    A('flip_v', 'Překlopit svisle', 'v:V', 'Obrázek', 2, 'flipv'),
    A('rotate_any', 'Otočit o libovolný úhel…', '', 'Obrázek/Pokročilé', 3),
    A('-'),
    A('crop', 'Oříznout na výběr', 'v:Ctrl+Shift+X; v:C', 'Obrázek', 1, 'crop',
      'Výběr tažením pravým tlačítkem (nebo Shift + levým)'),
    A('resize', 'Změnit rozlišení / velikost…', 'v:Ctrl+R', 'Obrázek', 1, 'resize'),
    A('canvas', 'Velikost plátna a okraje…', 'v:Ctrl+Shift+R', 'Obrázek/Pokročilé', 3),
    A('-'),
    A('grayscale', 'Stupně šedi', 'v:Ctrl+G', 'Obrázek', 2, 'gray'),
    A('color_depth', 'Barevná hloubka…', 'v:Ctrl+Shift+B', 'Obrázek', 2, 'depth'),
    A('enhance', 'Jas, kontrast, gama, sytost…', 'v:Shift+G', 'Obrázek', 2, 'enhance'),
    A('auto_adjust', 'Automaticky vyrovnat úrovně', 'v:Shift+U', 'Obrázek', 2),
    A('negative', 'Negativ', 'v:Ctrl+Shift+N', 'Obrázek', 2),
    A('sharpen', 'Doostřit', 'v:Shift+S', 'Obrázek/Pokročilé', 3),
    A('blur', 'Rozmazat', '', 'Obrázek/Pokročilé', 3),
    A('sepia', 'Sépie', '', 'Obrázek/Pokročilé', 3),
    A('flatten', 'Odstranit průhlednost (na bílé)', '', 'Obrázek/Pokročilé', 3),
    A('strip_meta', 'Odstranit metadata (EXIF, GPS) při uložení', '', 'Obrázek/Pokročilé', 3, check=True),
    A('-'),
    A('rate_1', '★ 1 hvězdička', 'v:Alt+1; b:Alt+1', 'Obrázek/Hodnocení', 2, 'star',
      'Hodnocení do XMP (Lightroom, Bridge, Průzkumník); stejná klávesa znovu hodnocení zruší'),
    A('rate_2', '★★ 2 hvězdičky', 'v:Alt+2; b:Alt+2', 'Obrázek/Hodnocení', 2),
    A('rate_3', '★★★ 3 hvězdičky', 'v:Alt+3; b:Alt+3', 'Obrázek/Hodnocení', 2),
    A('rate_4', '★★★★ 4 hvězdičky', 'v:Alt+4; b:Alt+4', 'Obrázek/Hodnocení', 2),
    A('rate_5', '★★★★★ 5 hvězdiček', 'v:Alt+5; b:Alt+5', 'Obrázek/Hodnocení', 2),
    A('rate_0', 'Bez hodnocení', 'v:Alt+0; b:Alt+0', 'Obrázek/Hodnocení', 2),
    A('label_red', 'Barva: červená', 'v:Alt+6; b:Alt+6', 'Obrázek/Hodnocení', 2),
    A('label_yellow', 'Barva: žlutá', 'v:Alt+7; b:Alt+7', 'Obrázek/Hodnocení', 2),
    A('label_green', 'Barva: zelená', 'v:Alt+8; b:Alt+8', 'Obrázek/Hodnocení', 2),
    A('label_blue', 'Barva: modrá', 'v:Alt+9; b:Alt+9', 'Obrázek/Hodnocení', 2),
    A('label_purple', 'Barva: fialová', '', 'Obrázek/Hodnocení', 2),
    A('label_none', 'Bez barvy', '', 'Obrázek/Hodnocení', 2),
    A('tags_edit', 'Štítky (klíčová slova)…', 'Ctrl+T', 'Obrázek/Hodnocení', 2, 'tag',
      'Štítky do XMP (dc:subject); filtr #štítek v řádku Filtr'),
    A('note', 'Poznámka k fotce…', 'Ctrl+N; v:N', 'Obrázek/Hodnocení', 2, 'note',
      'Textová poznámka k fotce nebo k více vybraným; uloží se do _PicsViewer\\PracovniPoznamky a pozná fotku i po přejmenování'),
    # --- Zobrazení ---
    A('view_image', 'Zobrazit obrázek', 'F3', 'Zobrazení', 1, 'view'),
    A('back_to_list', 'Zpět na seznam souborů', 'v:Esc', 'Zobrazení', 2, 'list'),
    A('fullscreen', 'Celá obrazovka', 'F11; v:Return; v:Enter', 'Zobrazení', 1, 'fullscreen'),
    A('slideshow', 'Prezentace', 'F12', 'Zobrazení', 2, 'slideshow'),
    A('quicklook', 'Rychlý náhled (mezerník)', 'b:Space', 'Zobrazení', 2),
    A('-'),
    A('zoom_in', 'Zvětšit', 'v:+; v:=; v:Ctrl++; v:Ctrl+=', 'Zobrazení/Lupa', 1, 'zoomin'),
    A('zoom_out', 'Zmenšit', 'v:-; v:Ctrl+-', 'Zobrazení/Lupa', 1, 'zoomout'),
    A('zoom_toggle', 'Přepnout přizpůsobit ↔ 100 %', 'v:Space', 'Zobrazení/Lupa', 1),
    A('zoom_fit', 'Přizpůsobit oknu', 'v:/; v:Ctrl+0', 'Zobrazení/Lupa', 1, 'fit'),
    A('zoom_100', 'Skutečná velikost 100 %', 'v:*', 'Zobrazení/Lupa', 1, 'actual'),
    A('zoom_width', 'Přizpůsobit šířce', 'v:Shift+W', 'Zobrazení/Lupa', 3),
    A('keep_zoom', 'Zamknout zvětšení mezi obrázky', 'v:Shift+K', 'Zobrazení/Lupa', 3, check=True),
    A('loupe', 'Lupa (držet Z)', 'v:Z', 'Zobrazení/Lupa', 3),
    A('-'),
    A('view_thumbs', 'Miniatury', 'Ctrl+Shift+F1', 'Zobrazení', 1, 'thumbs', check=True),
    A('view_details', 'Podrobnosti', 'Ctrl+F2', 'Zobrazení', 1, 'details', check=True),
    A('view_list', 'Seznam', 'Ctrl+F1', 'Zobrazení', 2, 'listview', check=True),
    A('thumb_bigger', 'Větší miniatury', 'b:Ctrl++; b:Ctrl+=', 'Zobrazení', 2),
    A('thumb_smaller', 'Menší miniatury', 'b:Ctrl+-', 'Zobrazení', 2),
    A('-'),
    A('sort_name', 'Řadit podle jména', 'Ctrl+F3', 'Zobrazení/Řazení', 2, check=True),
    A('sort_type', 'Řadit podle typu', 'Ctrl+F4', 'Zobrazení/Řazení', 2, check=True),
    A('sort_date', 'Řadit podle data', 'Ctrl+F5', 'Zobrazení/Řazení', 2, check=True),
    A('sort_size', 'Řadit podle velikosti', 'Ctrl+F6', 'Zobrazení/Řazení', 2, check=True),
    A('sort_dims', 'Řadit podle rozměrů', '', 'Zobrazení/Řazení', 3, check=True),
    A('sort_taken', 'Řadit podle data pořízení (EXIF)', '', 'Zobrazení/Řazení', 3, check=True),
    A('sort_rating', 'Řadit podle hodnocení ★', '', 'Zobrazení/Řazení', 2, check=True),
    A('sort_desc', 'Sestupně', 'Ctrl+F8', 'Zobrazení/Řazení', 2, check=True),
    A('-'),
    A('refresh', 'Obnovit', 'b:Ctrl+R', 'Zobrazení', 2, 'refresh'),
    A('panel_tree', 'Panel složek', '', 'Zobrazení/Panely', 2, check=True),
    A('panel_favs', 'Panel oblíbených', '', 'Zobrazení/Panely', 2, check=True),
    A('panel_preview', 'Panel náhledu', '', 'Zobrazení/Panely', 2, check=True),
    A('panel_info', 'Panel informací', 'Ctrl+I', 'Zobrazení/Panely', 2, check=True),
    A('panel_history', 'Panel historie (Zpět / Znovu)', 'Ctrl+H', 'Zobrazení/Panely', 2, 'history', check=True),
    A('panel_toolbar', 'Panel nástrojů', '', 'Zobrazení/Panely', 3, check=True),
    A('panel_fkeys', 'Lišta funkčních kláves', '', 'Zobrazení/Panely', 3, check=True),
    A('panel_status', 'Stavový řádek', '', 'Zobrazení/Panely', 3, check=True),
    A('reset_layout', 'Výchozí rozložení oken', '', 'Zobrazení/Panely', 3),
    # --- Přejít ---
    A('next', 'Další soubor', 'v:Right', 'Přejít', 2, 'next'),
    A('prev', 'Předchozí soubor', 'v:Left', 'Přejít', 2, 'prev'),
    A('first', 'První soubor', 'v:Home', 'Přejít', 2, 'first'),
    A('last', 'Poslední soubor', 'v:End', 'Přejít', 2, 'last'),
    A('jump_fwd', 'Skok vpřed (PgDn)', 'v:PgDown', 'Přejít', 2),
    A('jump_back', 'Skok zpět (PgUp)', 'v:PgUp', 'Přejít', 2),
    A('page_next', 'Další strana / snímek', 'v:Ctrl+PgDown; v:.', 'Přejít', 2),
    A('page_prev', 'Předchozí strana / snímek', 'v:Ctrl+PgUp; v:,', 'Přejít', 2),
    A('anim_pause', 'Pozastavit / přehrát animaci', 'v:K', 'Přejít', 3),
    A('-'),
    A('go_up', 'Nadřazená složka', 'b:Backspace; Alt+Up', 'Přejít', 2, 'up'),
    A('go_back', 'Zpět (historie)', 'Alt+Left', 'Přejít', 2, 'back'),
    A('go_forward', 'Vpřed (historie)', 'Alt+Right', 'Přejít', 2, 'forward'),
    A('next_folder', 'Další složka (sourozenec)', 'Ctrl+Shift+PgDown', 'Přejít', 3),
    A('prev_folder', 'Předchozí složka (sourozenec)', 'Ctrl+Shift+PgUp', 'Přejít', 3),
    A('focus_address', 'Adresní řádek', 'Alt+D; Ctrl+L', 'Přejít', 3),
    # --- Oblíbené ---
    A('fav_menu', 'Oblíbené složky…', 'Ctrl+D', 'Oblíbené', 1, 'star'),
    A('fav_add', 'Přidat aktuální složku', 'Ctrl+Shift+D', 'Oblíbené', 2),
    A('fav_edit', 'Upravit oblíbené…', '', 'Oblíbené', 2),
    # --- Nástroje ---
    A('info', 'Informace o souboru…', 'Alt+Return; v:I', 'Nástroje', 1, 'info'),
    A('format_info', 'Technické info o formátu…', 'v:Shift+I', 'Nástroje', 2),
    A('ai_check', 'Původ obrázku – stopy AI…', 'Ctrl+Shift+I', 'Nástroje', 1, 'ai',
      'Značky AI v metadatech: IPTC Digital Source Type, C2PA, parametry generátorů (Stable Diffusion, Midjourney…)'),
    A('ai_scan', 'Najít obrázky se stopami AI ve složce…', '', 'Nástroje', 2),
    A('ocr', 'Přečíst text (OCR)…', 'Ctrl+Shift+T', 'Nástroje', 2, 'ocr',
      'Text z fotky nebo skenu přes OCR-boy: živý průběh, sporná slova barevně, schválení po jednom, uložení textu'),
    A('kind', 'Co je na obrázku…', '', 'Nástroje', 2, '',
      'Pozná fotku, text, tabulku nebo výkres (schéma, plán, mapu) a nabídne úpravy, které k němu patří'),
    A('vector', 'Převést výkres na čáry a upravit (SVG, DXF)…', 'Ctrl+Shift+V', 'Nástroje', 2, 'vektor',
      'Ze skenu schématu, plánu nebo mapy udělá čáry, kružnice a texty, které jdou upravovat, kótovat a uložit'),
    A('old_photos', 'Digitalizace starých fotek…', 'Ctrl+Shift+G', 'Nástroje', 2, 'oldphoto',
      'Najde fotky na skenech i na stránkách alba, rámečky nechá opravit a uloží je narovnané, i ze všech skenů naráz; sken zůstane'),
    A('compare', 'Porovnat vedle sebe…', 'Ctrl+K', 'Nástroje', 1, 'compare',
      'V seznamu vyberte 2–4 obrázky (Ctrl+klik); v prohlížeči se porovná s dalším'),
    A('dupes', 'Najít duplicity a podobné fotky…', '', 'Nástroje', 2, 'dupes'),
    A('quick_sort', 'Rychlé třídění do složek (1–9)', 'v:T', 'Nástroje', 2, 'sort',
      'Číslice pošle obrázek do připravené složky a ukáže další; 0 přeskočí', check=True),
    A('sort_targets', 'Cíle rychlého třídění…', '', 'Nástroje', 2),
    A('-'),
    A('settings', 'Nastavení…', 'Ctrl+Shift+P; v:P', 'Nástroje', 1, 'settings'),
    A('assoc', 'Přiřadit přípony (dvojklik v Průzkumníku)…', '', 'Nástroje/Pokročilé', 3, 'assoc'),
    A('clear_cache', 'Vymazat cache miniatur', '', 'Nástroje/Pokročilé', 3),
    A('rebuild_thumbs', 'Znovu vytvořit miniatury složky', '', 'Nástroje/Pokročilé', 3),
    # --- Nápověda ---
    A('palette', 'Najít funkci…', 'Ctrl+Shift+F', 'Nápověda', 1, 'search',
      'Každá funkce i volba nastavení podle slova, i ty zanořené v Pokročilém'),
    A('tutorials', 'Tutoriály (20 × asi 2 minuty)…', '', 'Nápověda', 1, 'tips',
      'Program sám předvede práci od začátku do konce: třídění, úpravy, staré fotky, výkresy. Běží nad cvičnými fotkami.'),
    A('tour', 'Ukázky (animované tipy)…', '', 'Nápověda', 2, 'tips',
      'Deset minutových ukázek nad cvičnými obrázky; funkce si jde po nich hned vyzkoušet'),
    A('keys_help', 'Klávesové zkratky', 'F1', 'Nápověda', 2, 'help'),
    A('problem', 'Mám problém…', 'Shift+F1', 'Nápověda', 1, 'problem',
      'Co se dělo, kam zmizel soubor, jak vrátit změnu; balíček s popisem problému'),
    A('formats_help', 'Podporované formáty…', '', 'Nápověda', 2),
    A('about', 'O programu PicsViewer', '', 'Nápověda', 2),
]

MENU_ORDER = ['Soubor', 'Úpravy', 'Obrázek', 'Zobrazení', 'Přejít', 'Oblíbené', 'Nástroje', 'Nápověda']
TOOLBAR = ['go_back', 'go_forward', 'go_up', 'refresh', '|', 'fav_menu', '|', 'view_thumbs', 'view_details',
           '|', 'view_image', 'fullscreen', 'slideshow', '|', 'zoom_in', 'zoom_out', 'zoom_fit', 'zoom_100',
           '|', 'undo', 'redo', '|', 'rotate_left', 'rotate_right', 'crop', 'resize', '|', 'save', 'save_as', 'print', '|',
           'before_after', '|', 'info', 'ai_check', 'compare', 'delete', 'settings', 'problem']
FKEYS = [('F1', 'keys_help', 'Nápověda'), ('F2', 'rename', 'Přejmen.'), ('F3', 'view_image', 'Zobrazit'),
         ('F4', 'edit_ext', 'Upravit'), ('F5', 'copy_to', 'Kopírovat'), ('F6', 'move_to', 'Přesunout'),
         ('F7', 'new_folder', 'Nová složka'), ('F8', 'delete', 'Smazat'), ('F9', 'save_as', 'Převést'),
         ('F11', 'fullscreen', 'Celá obr.'), ('F12', 'slideshow', 'Prezentace')]

BY_ID = {a.id: a for a in ACTIONS if a.id != '-'}
FAV_KEYS = [f'Ctrl+{i}' for i in range(1, 10)]     # skok do oblíbené složky 1–9 (mainwin, mimo registr akcí)


def split_key(k):
    """'v:Ctrl+R' -> ('v', 'Ctrl+R'); 'F5' -> ('g', 'F5')."""
    if len(k) > 2 and k[1] == ':' and k[0] in 'vb':
        return k[0], k[2:]
    return 'g', k


class Keymap:
    """Výchozí klávesy + uživatelské přepsání ([Keys] v INI: id = klávesy oddělené středníkem)."""

    def __init__(self, overrides: dict | None = None):
        self.keys = {a.id: list(a.keys) for a in BY_ID.values()}
        for aid, val in (overrides or {}).items():
            if aid in self.keys:
                self.keys[aid] = [k.strip() for k in val.split(';') if k.strip()]
        self._index = {}
        for aid, ks in self.keys.items():
            for k in ks:
                ctx, seq = split_key(k)
                self._index.setdefault((ctx, norm(seq)), []).append(aid)

    def global_keys(self, aid):
        return [s for c, s in map(split_key, self.keys.get(aid, [])) if c == 'g']

    def display(self, aid):
        ks = self.keys.get(aid, [])
        return ', '.join(s for _, s in map(split_key, ks))

    def lookup(self, ctx, seq):
        hit = self._index.get((ctx, norm(seq)))
        return hit[0] if hit else None

    def collisions(self):
        """Vrátí seznam kolizí: stejná klávesa pro dvě akce ve stejném kontextu,
        nebo globální klávesa, kterou zároveň chce widget (globální by ji sebrala)."""
        out = []
        for (ctx, seq), ids in self._index.items():
            if len(ids) > 1:
                out.append(f'{seq} [{ctx}]: ' + ', '.join(ids))
            if ctx in 'vb' and ('g', seq) in self._index:
                out.append(f'{seq}: globální {self._index[("g", seq)]} zastíní {ctx}:{ids}')
            if seq in _FAV:
                out.append(f'{seq} [{ctx}]: {ids} koliduje se skokem do oblíbené složky')
        return out


def norm(seq: str) -> str:
    """Sjednotí zápis klávesy: pořadí modifikátorů a synonyma (kanonicky jako Qt PortableText)."""
    syn = {'Delete': 'Del', 'Escape': 'Esc', 'Page Down': 'PgDown', 'Page Up': 'PgUp', 'PageDown': 'PgDown',
           'PageUp': 'PgUp', 'Insert': 'Ins', 'Plus': '+', 'Minus': '-', 'Spacebar': 'Space'}
    s = seq.strip()
    if s == '+':
        mods, key = [], '+'
    elif s.endswith('++'):
        mods, key = s[:-2].split('+'), '+'
    else:
        *mods, key = s.split('+')
    order = ['Ctrl', 'Alt', 'Shift', 'Meta']
    canon_mod = {'ctrl': 'Ctrl', 'control': 'Ctrl', 'alt': 'Alt', 'shift': 'Shift', 'meta': 'Meta', 'win': 'Meta'}
    mods = {canon_mod.get(m.strip().lower(), m.strip()) for m in mods if m.strip()}
    mods = sorted(mods, key=lambda m: order.index(m) if m in order else 9)
    key = key.strip()
    key = syn.get(key, _NAMED.get(key.lower(), key))
    if len(key) == 1:
        key = key.upper()
    return '+'.join(mods + [key])


_NAMED = {n.lower(): n for n in ('Space', 'Esc', 'Del', 'PgUp', 'PgDown', 'Home', 'End', 'Left', 'Right', 'Up', 'Down',
                                 'Return', 'Enter', 'Backspace', 'Tab', 'Ins', *(f'F{i}' for i in range(1, 25)))}
_NAMED.update({'escape': 'Esc', 'delete': 'Del', 'pagedown': 'PgDown', 'pageup': 'PgUp', 'insert': 'Ins'})
_FAV = {norm(k) for k in FAV_KEYS}
