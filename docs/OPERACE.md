# Operace a klávesy

> Vygenerováno z `src/picsviewer/actions.py` a `shortcuts.py` (`python tools/gen_docs.py`). Neupravovat ručně.

Úroveň zanoření: **Ú1** = panel nástrojů / F-klávesy / běžná klávesa, **Ú2** = hlavní menu, **Ú3** = podmenu Pokročilé nebo jen klávesa.
Klávesa s předponou `v:` platí jen v prohlížeči obrázku, `b:` jen v seznamu souborů.

## Soubor

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Otevřít soubor… | `Ctrl+O` | Ú2 menu | `open_file` |
| Otevřít složku… | `Ctrl+Shift+O` | Ú2 menu | `open_folder` |
| Uložit | `Ctrl+S` | Ú1 na očích | `save` |
| Pokročilé › Uložit přes originál | – | Ú3 zanořené | `save_over` |
| Verze souboru… | `v:Shift+V`; `b:Shift+V` | Ú2 menu | `versions` |
| Uložit jako / převést formát… | `Ctrl+Shift+S`; `F9`; `v:S` | Ú1 na očích | `save_as` |
| Dávkový převod a přejmenování… | `Ctrl+B`; `v:B` | Ú2 menu | `batch` |
| Tisk… | `Ctrl+P` | Ú1 na očích | `print` |
| Kontaktní arch… | `Ctrl+Shift+K` | Ú2 menu | `contact_sheet` |
| Přejmenovat | `F2` | Ú1 na očích | `rename` |
| Kopírovat do… | `F5` | Ú1 na očích | `copy_to` |
| Přesunout do… | `F6` | Ú1 na očích | `move_to` |
| Nová složka | `F7` | Ú2 menu | `new_folder` |
| Smazat (do Koše) | `Del` | Ú1 na očích | `delete` |
| Pokročilé › Smazat trvale | `Shift+Del` | Ú3 zanořené | `delete_perm` |
| Upravit v externím editoru | `F4` | Ú1 na očích | `edit_ext` |
| Pokročilé › Upravit ve druhém editoru | `Shift+F4` | Ú3 zanořené | `edit_ext2` |
| Otevřít v jiném programu řady Boy | `Ctrl+J` | Ú1 na očích | `open_in` |
| Otevřít ve výchozím programu Windows | `Shift+Return` | Ú2 menu | `open_default` |
| Pokročilé › Ukázat v Průzkumníku | `Ctrl+E` | Ú3 zanořené | `show_in_explorer` |
| Pokročilé › Nastavit jako tapetu plochy | – | Ú3 zanořené | `set_wallpaper` |
| Konec | `Alt+X` | Ú2 menu | `exit` |

## Úpravy

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Zpět | `Ctrl+Z` | Ú1 na očích | `undo` |
| Znovu | `Ctrl+Y`; `Ctrl+Shift+Z` | Ú1 na očích | `redo` |
| Vrátit všechny úpravy obrázku | – | Ú2 menu | `revert` |
| Zahozené úpravy… | – | Ú2 menu | `dropped_edits` |
| Před / po (čára, vedle sebe) | `v:O` | Ú1 na očích | `before_after` |
| Historie › Vymazat historii změn souborů… | – | Ú3 zanořené | `journal_clear` |
| Kopírovat (soubory / obrázek) | `Ctrl+C` | Ú2 menu | `copy` |
| Vyjmout soubory | `Ctrl+X` | Ú2 menu | `cut` |
| Vložit (soubory / obrázek ze schránky) | `Ctrl+V` | Ú2 menu | `paste` |
| Kopírovat cestu | `Ctrl+Shift+C` | Ú2 menu | `copy_path` |
| Vybrat vše | `Ctrl+A` | Ú2 menu | `select_all` |
| Obrátit výběr | `Ctrl+Shift+A` | Ú3 zanořené | `invert_sel` |
| Filtr jmen… | `Ctrl+F` | Ú2 menu | `filter` |

## Obrázek

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Otočit doleva | `v:L` | Ú1 na očích | `rotate_left` |
| Otočit doprava | `v:R` | Ú1 na očích | `rotate_right` |
| Otočit o 180° | – | Ú2 menu | `rotate_180` |
| Překlopit vodorovně | `v:H` | Ú2 menu | `flip_h` |
| Překlopit svisle | `v:V` | Ú2 menu | `flip_v` |
| Pokročilé › Otočit o libovolný úhel… | – | Ú3 zanořené | `rotate_any` |
| Oříznout na výběr | `v:Ctrl+Shift+X`; `v:C` | Ú1 na očích | `crop` |
| Změnit rozlišení / velikost… | `v:Ctrl+R` | Ú1 na očích | `resize` |
| Pokročilé › Velikost plátna a okraje… | `v:Ctrl+Shift+R` | Ú3 zanořené | `canvas` |
| Stupně šedi | `v:Ctrl+G` | Ú2 menu | `grayscale` |
| Barevná hloubka… | `v:Ctrl+Shift+B` | Ú2 menu | `color_depth` |
| Jas, kontrast, gama, sytost… | `v:Shift+G` | Ú2 menu | `enhance` |
| Automaticky vyrovnat úrovně | `v:Shift+U` | Ú2 menu | `auto_adjust` |
| Negativ | `v:Ctrl+Shift+N` | Ú2 menu | `negative` |
| Pokročilé › Doostřit | `v:Shift+S` | Ú3 zanořené | `sharpen` |
| Pokročilé › Rozmazat | – | Ú3 zanořené | `blur` |
| Pokročilé › Sépie | – | Ú3 zanořené | `sepia` |
| Pokročilé › Odstranit průhlednost (na bílé) | – | Ú3 zanořené | `flatten` |
| Pokročilé › Odstranit metadata (EXIF, GPS) při uložení | – | Ú3 zanořené | `strip_meta` |
| Hodnocení › ★ 1 hvězdička | `v:Alt+1`; `b:Alt+1` | Ú2 menu | `rate_1` |
| Hodnocení › ★★ 2 hvězdičky | `v:Alt+2`; `b:Alt+2` | Ú2 menu | `rate_2` |
| Hodnocení › ★★★ 3 hvězdičky | `v:Alt+3`; `b:Alt+3` | Ú2 menu | `rate_3` |
| Hodnocení › ★★★★ 4 hvězdičky | `v:Alt+4`; `b:Alt+4` | Ú2 menu | `rate_4` |
| Hodnocení › ★★★★★ 5 hvězdiček | `v:Alt+5`; `b:Alt+5` | Ú2 menu | `rate_5` |
| Hodnocení › Bez hodnocení | `v:Alt+0`; `b:Alt+0` | Ú2 menu | `rate_0` |
| Hodnocení › Barva: červená | `v:Alt+6`; `b:Alt+6` | Ú2 menu | `label_red` |
| Hodnocení › Barva: žlutá | `v:Alt+7`; `b:Alt+7` | Ú2 menu | `label_yellow` |
| Hodnocení › Barva: zelená | `v:Alt+8`; `b:Alt+8` | Ú2 menu | `label_green` |
| Hodnocení › Barva: modrá | `v:Alt+9`; `b:Alt+9` | Ú2 menu | `label_blue` |
| Hodnocení › Barva: fialová | – | Ú2 menu | `label_purple` |
| Hodnocení › Bez barvy | – | Ú2 menu | `label_none` |
| Hodnocení › Štítky (klíčová slova)… | `Ctrl+T` | Ú2 menu | `tags_edit` |
| Hodnocení › Popis a datum… | `Shift+F2` | Ú2 menu | `describe` |
| Hodnocení › Poznámka k fotce… | `Ctrl+N`; `v:N` | Ú2 menu | `note` |

## Zobrazení

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Zobrazit obrázek | `F3` | Ú1 na očích | `view_image` |
| Zpět na seznam souborů | `v:Esc` | Ú2 menu | `back_to_list` |
| Celá obrazovka | `F11`; `v:Return`; `v:Enter` | Ú1 na očích | `fullscreen` |
| Prezentace | `F12` | Ú2 menu | `slideshow` |
| Rychlý náhled (mezerník) | `b:Space` | Ú2 menu | `quicklook` |
| Lupa › Zvětšit | `v:+`; `v:=`; `v:Ctrl++`; `v:Ctrl+=` | Ú1 na očích | `zoom_in` |
| Lupa › Zmenšit | `v:-`; `v:Ctrl+-` | Ú1 na očích | `zoom_out` |
| Lupa › Přepnout přizpůsobit ↔ 100 % | `v:Space` | Ú1 na očích | `zoom_toggle` |
| Lupa › Přizpůsobit oknu | `v:/`; `v:Ctrl+0` | Ú1 na očích | `zoom_fit` |
| Lupa › Skutečná velikost 100 % | `v:*` | Ú1 na očích | `zoom_100` |
| Lupa › Přizpůsobit šířce | `v:Shift+W` | Ú3 zanořené | `zoom_width` |
| Lupa › Zamknout zvětšení mezi obrázky | `v:Shift+K` | Ú3 zanořené | `keep_zoom` |
| Lupa › Lupa (držet Z) | `v:Z` | Ú3 zanořené | `loupe` |
| Miniatury | `Ctrl+Shift+F1` | Ú1 na očích | `view_thumbs` |
| Podrobnosti | `Ctrl+F2` | Ú1 na očích | `view_details` |
| Seznam | `Ctrl+F1` | Ú2 menu | `view_list` |
| Větší miniatury | `b:Ctrl++`; `b:Ctrl+=` | Ú2 menu | `thumb_bigger` |
| Menší miniatury | `b:Ctrl+-` | Ú2 menu | `thumb_smaller` |
| Řazení › Řadit podle jména | `Ctrl+F3` | Ú2 menu | `sort_name` |
| Řazení › Řadit podle typu | `Ctrl+F4` | Ú2 menu | `sort_type` |
| Řazení › Řadit podle data | `Ctrl+F5` | Ú2 menu | `sort_date` |
| Řazení › Řadit podle velikosti | `Ctrl+F6` | Ú2 menu | `sort_size` |
| Řazení › Řadit podle rozměrů | – | Ú3 zanořené | `sort_dims` |
| Řazení › Řadit podle data pořízení (EXIF) | – | Ú3 zanořené | `sort_taken` |
| Řazení › Řadit podle hodnocení ★ | – | Ú2 menu | `sort_rating` |
| Řazení › Sestupně | `Ctrl+F8` | Ú2 menu | `sort_desc` |
| Obnovit | `b:Ctrl+R` | Ú2 menu | `refresh` |
| Panely › Panel složek | – | Ú2 menu | `panel_tree` |
| Panely › Panel oblíbených | – | Ú2 menu | `panel_favs` |
| Panely › Panel náhledu | – | Ú2 menu | `panel_preview` |
| Panely › Panel informací | `Ctrl+I` | Ú2 menu | `panel_info` |
| Panely › Panel historie (Zpět / Znovu) | `Ctrl+H` | Ú2 menu | `panel_history` |
| Panely › Panel nástrojů | – | Ú3 zanořené | `panel_toolbar` |
| Panely › Lišta funkčních kláves | – | Ú3 zanořené | `panel_fkeys` |
| Panely › Stavový řádek | – | Ú3 zanořené | `panel_status` |
| Panely › Výchozí rozložení oken | – | Ú3 zanořené | `reset_layout` |

## Přejít

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Další soubor | `v:Right` | Ú2 menu | `next` |
| Předchozí soubor | `v:Left` | Ú2 menu | `prev` |
| První soubor | `v:Home` | Ú2 menu | `first` |
| Poslední soubor | `v:End` | Ú2 menu | `last` |
| Skok vpřed (PgDn) | `v:PgDown` | Ú2 menu | `jump_fwd` |
| Skok zpět (PgUp) | `v:PgUp` | Ú2 menu | `jump_back` |
| Další strana / snímek | `v:Ctrl+PgDown`; `v:.` | Ú2 menu | `page_next` |
| Předchozí strana / snímek | `v:Ctrl+PgUp`; `v:,` | Ú2 menu | `page_prev` |
| Pozastavit / přehrát animaci | `v:K` | Ú3 zanořené | `anim_pause` |
| Nadřazená složka | `b:Backspace`; `Alt+Up` | Ú2 menu | `go_up` |
| Zpět (historie) | `Alt+Left` | Ú2 menu | `go_back` |
| Vpřed (historie) | `Alt+Right` | Ú2 menu | `go_forward` |
| Další složka (sourozenec) | `Ctrl+Shift+PgDown` | Ú3 zanořené | `next_folder` |
| Předchozí složka (sourozenec) | `Ctrl+Shift+PgUp` | Ú3 zanořené | `prev_folder` |
| Adresní řádek | `Alt+D`; `Ctrl+L` | Ú3 zanořené | `focus_address` |

## Oblíbené

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Oblíbené složky… | `Ctrl+D` | Ú1 na očích | `fav_menu` |
| Přidat aktuální složku | `Ctrl+Shift+D` | Ú2 menu | `fav_add` |
| Upravit oblíbené… | – | Ú2 menu | `fav_edit` |

## Nástroje

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Informace o souboru… | `Alt+Return`; `v:I` | Ú1 na očích | `info` |
| Technické info o formátu… | `v:Shift+I` | Ú2 menu | `format_info` |
| Původ obrázku – stopy AI… | `Ctrl+Shift+I` | Ú1 na očích | `ai_check` |
| Najít obrázky se stopami AI ve složce… | – | Ú2 menu | `ai_scan` |
| Přečíst text (OCR)… | `Ctrl+Shift+T` | Ú2 menu | `ocr` |
| Co je na obrázku… | – | Ú2 menu | `kind` |
| Převést výkres na čáry a upravit (SVG, DXF)… | `Ctrl+Shift+V` | Ú2 menu | `vector` |
| Digitalizace starých fotek… | `Ctrl+Shift+G` | Ú2 menu | `old_photos` |
| Porovnat vedle sebe… | `Ctrl+K` | Ú1 na očích | `compare` |
| Najít duplicity a podobné fotky… | – | Ú2 menu | `dupes` |
| Rychlé třídění do složek (1–9) | `v:T` | Ú2 menu | `quick_sort` |
| Cíle rychlého třídění… | – | Ú2 menu | `sort_targets` |
| Nastavení… | `Ctrl+Shift+P`; `v:P` | Ú1 na očích | `settings` |
| Pokročilé › Přiřadit přípony (dvojklik v Průzkumníku)… | – | Ú3 zanořené | `assoc` |
| Pokročilé › Vymazat cache miniatur | – | Ú3 zanořené | `clear_cache` |
| Pokročilé › Znovu vytvořit miniatury složky | – | Ú3 zanořené | `rebuild_thumbs` |

## Nápověda

| Operace | Klávesy | Úroveň | Id |
|---|---|---|---|
| Najít funkci… | `Ctrl+Shift+F` | Ú1 na očích | `palette` |
| Ukázky (animované tipy)… | – | Ú2 menu | `tour` |
| Klávesové zkratky | `F1` | Ú2 menu | `keys_help` |
| Mám problém… | `Shift+F1` | Ú1 na očích | `problem` |
| Podporované formáty… | – | Ú2 menu | `formats_help` |
| O programu PicsViewer | – | Ú2 menu | `about` |

## Klávesy samostatných oken

Tabulka je v `src/picsviewer/shortcuts.py`; F1 v okně ukáže jen jeho klávesy.

### Výkres

| Co udělá | Klávesy |
|---|---|
| Uložit výkres vedle originálu | Ctrl+S |
| Zpět | Ctrl+Z |
| Znovu | Ctrl+Y, Ctrl+Shift+Z |
| Celý výkres do okna | Ctrl+0 |
| Najít podobné tvary podle vzoru | Ctrl+F, F |
| Další popisek ke kontrole | F3 |
| Předchozí popisek ke kontrole | Shift+F3 |
| Upravit vybraný text, kótu nebo komentář | F2 |
| Vybrat všechno | Ctrl+A |
| Kopírovat tvary | Ctrl+C |
| Vyjmout tvary | Ctrl+X |
| Vložit tvary | Ctrl+V |
| Zdvojit tvary | Ctrl+D |
| Seskupit tvary | Ctrl+G |
| Zrušit skupinu | Ctrl+Shift+G |
| Smazat tvary | Del, Backspace |
| Výběr | V |
| Čára | L |
| Lomená čára | P |
| Obdélník | R |
| Kružnice | C |
| Oblouk | A |
| Text | T |
| Kóta | K |
| Komentář | N |
| Měření | M |
| Oříznout | X |
| Protáhnout | E |
| Rozdělit | B |
| Klávesy tohoto okna | F1 |
| Posunout vybrané tvary; se Shiftem desetkrát dál, s Altem bez připojených čar | Šipky |
| Přesná délka právě kreslené čáry | Číslice |
| Dokončit kreslený tvar, nebo upravit vybraný | Enter |
| Zrušit kreslený tvar, potom nástroj, potom výběr | Esc |
| Posunout pohled | Mezerník + tažení |

### Staré fotky

| Co udělá | Klávesy |
|---|---|
| Vrátit poslední úpravu rámečků | Ctrl+Z |
| Zopakovat vrácenou úpravu | Ctrl+Y |
| Nakreslit nový rámeček | N |
| Přitáhnout rámeček k hranám fotky | H |
| Rámeček o hranu dál ven | V |
| Rámeček o hranu dál dovnitř | D |
| Smazat vybraný rámeček | Del |
| Výsledek otočit doleva | L |
| Výsledek otočit doprava | R |
| Celý sken do okna | Ctrl+0 |
| Další rámeček ke kontrole | F3 |
| Napsat popis a datum vybrané fotky | F2 |
| Předchozí sken | PgUp |
| Další sken | PgDown |
| Uložit zaškrtnuté fotky | Ctrl+S |
| Klávesy tohoto okna | F1 |
| Posunout rámeček o bod, se Shiftem o deset | Šipky |
| Natočit rámeček o desetinu stupně, se Shiftem o stupeň | Ctrl+šipky do stran |
| Zrušit rozdělané tažení nebo kreslení rámečku | Esc |
| Další políčko, za datem další fotka; Esc zpátky k rámečkům | Enter v popisu a datu |
| Posunout pohled | Mezerník + tažení |

### Popis a datum

| Co udělá | Klávesy |
|---|---|
| Předchozí fotka | PgUp |
| Další fotka | PgDown |
| Do prázdných políček totéž co u minulé popsané fotky | F4 |
| Vrátit poslední zápis | Ctrl+Z |
| Zopakovat vrácený zápis | Ctrl+Y |
| Klávesy tohoto okna | F1 |
| Z popisu do data, z data zapsat a další fotka | Enter |
| Co už se do políčka psalo dřív | Šipka dolů |
| Vrátit napsané na to, co má fotka; podruhé zavřít okno | Esc |
| Zvětšit fotku a posunout ji, dvojklik ji ukáže zase celou | Kolečko a tažení |

### Čtení textu

| Co udělá | Klávesy |
|---|---|
| Uložit do Wordu, Excelu a TXT | Ctrl+S |
| Schválit všechna stejně sporná slova | Ctrl+Enter |
| Další sporné slovo | F3 |
| Předchozí sporné slovo | Shift+F3 |
| Klávesy tohoto okna | F1 |
| Schválit slovo a jít na další | Enter |
| Předchozí a další slovo, i jisté | Šipky nahoru a dolů |
| Zvětšit nebo zmenšit stranu | Ctrl + kolečko |
| Zavřít okno; na neuloženou kontrolu se zeptá | Esc |

### Porovnání

| Co udělá | Klávesy |
|---|---|
| Celé obrázky do okna | 0 |
| Skutečná velikost (100 %) | 1 |
| Zvýraznit rozdíly | D |
| Zvětšit | + |
| Zmenšit | - |
| Klávesy tohoto okna | F1 |
| Zvětšit nebo zmenšit | Kolečko |
| Posunout pohled | Tažení |
| Zavřít okno | Esc |

## Panel nástrojů

go_back · go_forward · go_up · refresh · fav_menu · view_thumbs · view_details · view_image · fullscreen · slideshow · zoom_in · zoom_out · zoom_fit · zoom_100 · undo · redo · rotate_left · rotate_right · crop · resize · save · save_as · print · before_after · info · ai_check · compare · delete · settings · problem

## Lišta funkčních kláves

F1 Nápověda · F2 Přejmen. · F3 Zobrazit · F4 Upravit · F5 Kopírovat · F6 Přesunout · F7 Nová složka · F8 Smazat · F9 Převést · F11 Celá obr. · F12 Prezentace

Celkem 145 operací.
