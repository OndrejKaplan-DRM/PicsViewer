# Případy užití

Každý případ: kdo a proč, kroky, co musí platit (kritérium), čím je ověřený.

| # | Případ | Kroky | Kritérium | Ověření |
|---|---|---|---|---|
| U1 | Rychle projít složku fotek z mobilu | Otevřít složku → Enter na první → šipky / držet → | Další obrázek < 250 ms (medián), bez zamrznutí okna | test_performance_folder (medián ~1 ms s předčítáním) |
| U2 | Najít konkrétní fotku ve 2 000 souborech | Miniatury → psaní jména nebo filtr `*2024*` → PgDn po stránkách | Miniatury viditelné části do 1 s, filtr bez restartu | test_browse_thumbs_modes_sort, ruční |
| U3 | Otevřít fotky z iPhonu (HEIC) a poslat je e-mailem | Výběr → Ctrl+B → JPEG, delší strana 1920, šablona `{porizeno}` | Výstup JPEG ≤ 1920 px, jména podle data pořízení | test_batch_convert_and_rename |
| U4 | Otočit fotky na výšku bez ztráty kvality | V prohlížeči R / L → Ctrl+S, nebo v seznamu vybrat a R z menu | JPEG se nepřekóduje (změna 1 bajtu) | test_lossless_rotate_in_viewer, samotest |
| U5 | Zjistit, odkud a čím je fotka pořízená | I nebo panel Informace → GPS → Ukázat na mapě | EXIF fotoaparát, expozice, GPS odkaz Mapy.cz | test_meta_sections |
| U6 | Prohlédnout přílohy z práce bez otevírání Office | Složka s DOCX/XLSX/PDF → miniatury → Enter → Ctrl+PgDn | Čitelná první strana, listy/strany jako stránky | test_every_sample_renders… |
| U7 | Prohlédnout obsah ZIPu s fotkami a vybrat jen některé | Enter na ZIP → výběr → F5 do složky | Rozbalí jen vybrané, české názvy správně | test_archives, test_extract_from_archive |
| U8 | Zmenšit obrázek pro web a zvolit nejmenší formát | F9 → přepínat JPEG / WebP / AVIF → číst odhad velikosti | Odhad velikosti do 1 s pro 12 MP | test_dialogs_construct (odhad) |
| U9 | Vytisknout fotku přesně ve velikosti podle DPI | Ctrl+P → Skutečná velikost → Náhled → Tisk | Rozměr na papíře = px / DPI | test_print_to_pdf |
| U10 | Převést obrázek do 1bitového nebo 16barevného (fax, e-ink, retro) | Ctrl+Shift+B → 1 bit / 4 bity → rozptylování | Výsledný režim 1 / P(16) | test_ops_all_modes |
| U11 | Ořezat snímek obrazovky a zkopírovat do zprávy | Pravým tlačítkem táhnout výběr → Ctrl+C (výběr) nebo C (ořez) | Ve schránce jen výběr | ruční |
| U12 | Mít po ruce 5 pracovních složek | Ctrl+Shift+D přidat → Ctrl+1…5 skok | Skok jedním stiskem, přežije restart | test_favorites_and_settings_persist |
| U13 | Nosit program na flashce mezi počítači | Rozbalit zip na flashku → spustit | Nastavení a cache zůstanou na flashce, nic do registru | samotest (config vedle exe) |
| U14 | Zkontrolovat DICOM snímek z nemocnice | Otevřít .dcm → I | Obraz s oknem/úrovní, údaje studie (pozor na osobní údaje) | test_every_sample_renders… |
| U15 | Smazat nepovedené fotky při prohlížení | Del → potvrdit → pokračuje další | Do Koše, prohlížeč zůstane na dalším souboru | ruční (Windows Koš) |
| U16 | Přizpůsobit si klávesy | Nastavení → Klávesy → „Ctrl+R; v:R“ | Kolize se ohlásí před uložením | test_keymap, SettingsDialog._accept |
| U17 | Vrátit nechtěnou úpravu (otočení, černobílá) | Ctrl+Z, nebo šipka u tlačítka Zpět → vybrat krok, nebo panel Historie (Ctrl+H) | Popis kroku v menu („Zpět: Stupně šedi“), návrat na libovolný krok | test_undo_redo_history_in_viewer |
| U18 | Vrátit už uloženou změnu souboru | Po Ctrl+S nebo otočení v seznamu Ctrl+Z | Soubor má zase původní bajty; Ctrl+Y změnu zopakuje | test_undo_after_save_restores_file, test_browser_rotate_rename_delete_undo |
| U19 | Vrátit omylem smazanou fotku | Del → Ctrl+Z | Soubor zpět na původním místě z Koše | test_journal (Linux), samotest file_journal (Windows Koš) |
| U20 | Zjistit, jestli obrázek vytvořila AI | Ctrl+Shift+I nebo panel Informace → Původ (AI); ve složce Nástroje → Najít obrázky se stopami AI | Verdikt s ★, generátor, prompt, upozornění na meze | test_aidetect.py, test_ai_scan_dialog |
| U21 | Vybrat lepší ze dvou podobných fotek | Vybrat 2–4 → Ctrl+K → zvětšit na detail (synchronně) → Do Koše u horší | Stejný výřez ve všech panelech i při různém rozlišení | test_compare_dialog_sync_diff |
| U22 | Uklidit duplicity po zálohách z mobilu | Nástroje → Najít duplicity → Podobné obrázky → Hledat → Označené do Koše | Nejlepší kus zůstane, ostatní v Koši, vše jde vrátit | test_dupes_dialog_trash_and_undo |
| U23 | Roztřídit fotky z dovolené do alb | Nástroje → Cíle třídění → v prohlížeči T → 1–9 (0 přeskočit) | Fotka v cílové složce, prohlížeč ukáže další; Ctrl+Z vrátí | test_quick_sort_digits_and_undo |
| U24 | Otevírat obrázky dvojklikem v Průzkumníku | Nástroje → Pokročilé → Přiřadit přípony → Zapsat → v Nastavení Windows potvrdit | Soubor se otevře v PicsVieweru (v už běžícím okně) | samotest windows_assoc, test_single_instance_channel |
| U25 | Vybrat nejlepší fotky z dovolené | V prohlížeči listovat šipkami, Alt+1…5 hvězdičky, Alt+6 červená = „do alba“ → v seznamu Hodnocení: ★★★★ a víc | Jen vybrané fotky; hvězdičky vidí Lightroom i Průzkumník | test_ui_rate_label_tags_filter_undo |
| U26 | Označit fotky štítkem a později je najít | Vybrat fotky → Ctrl+T → „Praha, rodina“ → později do Filtru `#praha` | Ve složce jen fotky se štítkem | test_ui_rate_label_tags_filter_undo |
| U27 | Vytisknout přehled fotek pro babičku / do šanonu | Ctrl+Shift+K → 4 × 5, popisek Jméno a datum → Tisk nebo Uložit jako PDF | Strany s mřížkou miniatur, jmény a datem | test_pdf_and_page_images |
| U28 | Číst komiks v RAR (CBR) | Dvojklik na .cbr (nainstalovaný 7-Zip) → Enter na první stranu → šipky | Strany jako obrázky ve složce | test_rar_cbr_via_7zip |
| U29 | Udělat ze skenu starého schématu čistý výkres | Otevřít sken → Ctrl+Shift+V → Přepsat texty → Ctrl+S | Nový soubor SVG vedle skenu, sken beze změny | test_prevod_uprava_a_ulozeni |
| U30 | Zjistit skutečné rozměry z plánu bytu | Ctrl+Shift+V → Měřítko → dva body, jejichž vzdálenost je známá, a napsat ji → Kóta nebo Měření | Všechny kóty ve skutečných jednotkách, v DXF taky | test_meritko_podle_zname_delky |
| U31 | Najít ve schématu všechny stejné součástky | Ctrl+Shift+V → Najít podobné → rámeček kolem jedné | Ostatní výskyty označené, i otočené; jde je vybrat, okomentovat, nahradit | test_najit_podobne_a_nahradit |
| U32 | Předat výkres do CADu | Výkres → Export → DXF | Čáry ve vrstvách a skutečných jednotkách | test_dxf_precte_ezdxf |
