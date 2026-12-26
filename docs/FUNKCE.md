# Seznam funkcí PicsViewer

Stav k verzi 1.8.0 (2026-12-25). **Ú1** = na očích (panel nástrojů, F-klávesy, běžná klávesa), **Ú2** = hlavní menu,
**Ú3** = zanořené (podmenu Pokročilé, Nastavení). ✓ hotovo a otestováno · ◐ hotovo, bez automatického testu ·
☐ návrh do dalších verzí. Konkrétní klávesy: [OPERACE.md](OPERACE.md), formáty: [FORMATY.md](FORMATY.md).

Zdroj inspirace (co uživatelé chválí): IrfanView – rychlost, dávkový převod, klávesy L/R/I/S; FastStone – okamžité
listování, bezztrátové otočení, lupa, celá obrazovka; XnView MP – formáty, náhledy složek, informace; Total Commander –
F-klávesy, Ctrl+D oblíbené, „..“, výběr složky, ze které jsem přišel; ImageGlass/qView – minimalismus, vlastní klávesy;
qimgv – skok do další složky; macOS Quick Look – mezerník.

## 1. Prohlížení

| Funkce | Úroveň | Stav |
|---|---|---|
| Prohlížeč přes celé okno (Enter, dvojklik, F3), Esc zpět na seznam | Ú1 | ✓ test_viewer_navigation_keys |
| Šipky, Home/End, PgUp/PgDn skok o N souborů (výchozí 50, nastavitelné) | Ú1 | ✓ |
| Mezerník: přizpůsobit ↔ 100 % (pod kurzorem) | Ú1 | ✓ |
| Kolečko: další/předchozí (Ctrl = lupa), přepínatelné na lupu | Ú1/Ú3 | ◐ |
| Zvětšení +/−, přizpůsobit, 100 %, na šířku, „zmenšit jen velké“ (výchozí) | Ú1/Ú2 | ✓ |
| Posun tažením, Shift+šipky, nahoru/dolů posouvá velký obrázek | Ú1 | ◐ |
| Okamžité listování: předčítání sousedů, rychlý náhled velkých JPEG, cache v paměti | — | ✓ test_performance_folder |
| Kvalitní zmenšení (předvyhlazená kopie), ostré pixely nad 100 % (volba) | Ú3 | ◐ |
| Otáčení podle EXIF, správa barev (ICC → sRGB) | Ú3 | ✓ test_exif_orientation_applied |
| Šachovnice pod průhledností, nastavitelné pozadí | Ú3 | ◐ |
| Celá obrazovka (F11, Enter, dvojklik) s popiskem jména a pořadí | Ú1 | ✓ test_quicklook_and_fullscreen |
| Prezentace (F12), interval v nastavení | Ú2 | ◐ |
| Animace GIF/APNG/WebP (K pauza, čárka/tečka po snímcích) | Ú3 | ✓ test_multipage_pdf_and_animation |
| Vícestránkové TIFF, PDF, DICOM, ICO, dokumenty: Ctrl+PgUp/PgDn | Ú2 | ✓ |
| Lupa (držet Z), barva pod kurzorem ve stavovém řádku, Alt+klik zkopíruje barvu | Ú3 | ◐ |
| Rychlý náhled mezerníkem v seznamu: ztmavené pozadí, karta se stínem, jméno, rozměry, velikost, typ, datum, značka AI; šipky listují, Enter otevře, klik mimo zavře | Ú1 | ✓ |
| Zamknout zvětšení mezi obrázky | Ú3 | ◐ |
| Pravé tlačítko bez tažení = kontextové menu prohlížeče (tažení = výběr) | Ú1 | ◐ |
| Na celé obrazovce se kurzor po 2 s klidu schová | — | ◐ |
| Dokumenty na výšku (PDF, DOCX, TXT) se otevírají na šířku okna od horního okraje | — | ◐ |

## 2. Procházení a soubory

| Funkce | Úroveň | Stav |
|---|---|---|
| Miniatury / podrobnosti / seznam (Ctrl+Shift+F1, Ctrl+F2, Ctrl+F1 jako TC) | Ú1 | ✓ |
| Miniatury na pozadí (více vláken, viditelné první), cache na disku (SQLite, WebP) | — | ✓ test_thumbcache |
| Náhledy obsahu na ikonách složek (až 4 obrázky) | Ú3 | ◐ |
| Štítky na miniaturách: počet stran, typ archivu, RAW, PDF, DICOM | — | ◐ |
| Velikost miniatur Ctrl+ +/− (48–512 px) | Ú2 | ✓ |
| Strom složek, adresní řádek s historií, filtr jmen (*.jpg;*.png nebo část jména) | Ú1 | ✓ |
| Psaní písmen = rychlé hledání jména (TC) | Ú1 | ◐ |
| „..“ a návrat na složku, ze které jsem přišel; Zpět/Vpřed (Alt+šipky); Backspace nahoru | Ú1 | ✓ test_enter_archive_and_back |
| Řazení přirozeně (2 < 10), podle data, velikosti, typu, rozměrů, data pořízení | Ú2 | ✓ |
| Oblíbené složky: panel, Ctrl+D nabídka, Ctrl+1…9, úpravy | Ú1 | ✓ test_favorites_and_settings_persist |
| Nedávné složky | Ú2 | ◐ |
| Další / předchozí složka (Ctrl+Shift+PgDn/PgUp) | Ú3 | ◐ |
| Archivy ZIP, CBZ, 7z, TAR(.gz/.bz2/.xz) jako složky, české názvy z Windows (CP852) | Ú1 | ✓ test_archives |
| RAR a CBR (i RAR5) jako složky přes nainstalovaný 7-Zip (nebo 7z.exe + 7z.dll vedle programu / v `Boy\7-Zip`); bez 7-Zipu srozumitelná hláška; cesta v Nastavení → Soubory | Ú1 | ✓ test_rar_cbr_via_7zip, CI rar_7zip |
| F2 přejmenovat, F5 kopírovat, F6 přesunout (oblíbené a poslední cíle), F7 nová složka | Ú1 | ✓ test_fileops |
| Del do Koše (na disku bez Koše do zálohy programu), Shift+Del trvale, potvrzení; konflikty jmen (přepsat/přeskočit/přejmenovat, pro všechny) | Ú1 | ✓ |
| Rozbalení z archivu (F5 z archivu) | Ú2 | ✓ test_extract_from_archive |
| Schránka: soubory Ctrl+C/X/V (Průzkumník), obrázek Ctrl+C, vložit obrázek jako PNG | Ú2 | ◐ |
| Kopírovat cestu, ukázat v Průzkumníku, otevřít výchozím programem, tapeta | Ú2/Ú3 | ◐ (Windows) |
| F4 externí editor (výchozí Malování), druhý editor Shift+F4 | Ú1 | ◐ |
| Přetažení souborů z/do okna, otevření z příkazové řádky („Otevřít v programu“) | — | ◐ |
| Sledování změn ve složce a automatické obnovení | Ú3 | ◐ |
| Otočení vybraných souborů v seznamu (JPEG bezztrátově) | Ú2 | ◐ |

## 3. Formáty (53 formátů, 170 přípon)

| Funkce | Stav |
|---|---|
| Rastry: JPEG, PNG/APNG, GIF, BMP, TIFF, WebP, AVIF, HEIC/HEIF, JPEG XL, JPEG 2000, ICO, CUR, ICNS, TGA, PCX, DCX, PPM/PGM/PBM/PFM, QOI, DDS, PSD, SGI, XBM, XPM, FITS, FLI, PCD, MPO, Sun, BLP, GBR, WAL… | ✓ 43 vzorků |
| RAW fotoaparátů (DNG, CR2, CR3, NEF, ARW, ORF, RW2, RAF, PEF…) – vložený náhled, plné vyvolání volbou | ◐ bez vzorku |
| Vektory: SVG/SVGZ; WMF/EMF (jen Windows); EPS/PS s Ghostscriptem | ✓ / ◐ |
| PDF (PDFium) se stranami, DICOM (CT, MR…) s oknem/úrovní | ✓ |
| Kancelář bez Office: DOCX (text, nadpisy, tabulky, obrázky), XLSX (mřížka, data, listy = strany), PPTX (snímky podle souřadnic), ODT/ODS/ODP, EPUB (obálka + text), RTF, CSV/TSV, Markdown, TXT (UTF-8/CP1250) | ✓ |
| Video a staré Office: miniatura od Windows (jako Průzkumník) | ◐ Windows |
| Zápis do 21 formátů s volbami (kvalita, podvzorkování, progresivní, komprese TIFF, bezztrátové WebP/JXL, velikosti ICO, DPI PDF) | ✓ 110 převodů |
| Okno „Technické info o formátu“ a tabulka všech formátů | ✓ |

## 4. Informace

| Funkce | Úroveň | Stav |
|---|---|---|
| Panel Informace (dok) a okno Informace (I, Alt+Enter) | Ú1 | ✓ |
| Soubor: cesta, velikost v KB/MB/B, vytvořen/změněn/otevřen, atributy Windows (R H S A C E O) | — | ✓ |
| Obrázek: rozměry, MP, poměr stran, režim a bitová hloubka, DPI a tisková velikost, profil ICC, průhlednost, strany/animace, komprese | — | ✓ |
| JPEG: odhad kvality z kvantovacích tabulek (±3), podvzorkování, progresivní | — | ✓ test_jpeg_quality_estimate |
| EXIF (fotoaparát, objektiv, expozice…), GPS s odkazem na Mapy.cz a Google, všechny značky | — | ✓ test_meta_sections |
| Textové bloky PNG (parametry AI generování), XMP, komentáře, vlastnosti PDF a Office, DICOM | — | ✓ |
| Histogram RGB/jas s průměrem, odchylkou a podílem přepalů | Ú2 | ◐ |
| MD5 / SHA-1 / SHA-256 na vyžádání, kopírovat vše do schránky | Ú2 | ◐ |
| Stavový řádek: pořadí, jméno, rozměry, velikost, zvětšení, strana, pixel pod kurzorem, výběr, doba načtení | — | ◐ |

## 5. Úpravy

| Funkce | Úroveň | Stav |
|---|---|---|
| Otočit L/R/180°, překlopit H/V; JPEG se uloží bezztrátově (mění 1 bajt EXIF) | Ú1 | ✓ test_lossless_rotate_in_viewer |
| Ořez na výběr (pravé tlačítko nebo Shift + levé, rozměr výběru u kurzoru) | Ú1 | ✓ |
| Změna velikosti / rozlišení: px, %, předvolby (4K, Full HD…), megapixely, filtr Lanczos…, DPI, tisková velikost | Ú1 | ✓ |
| Plátno a okraje (umístění 3 × 3, barva, průhlednost) | Ú3 | ◐ |
| Stupně šedi, negativ, automatické úrovně, jas/kontrast/gama/sytost s živým náhledem | Ú2 | ✓ |
| Barevná hloubka 1 / 4 / 8 bitů (paleta, rozptylování), 8 a 16 bitů šedi, 24 a 32 bitů | Ú2 | ✓ test_ops_all_modes |
| Doostřit, rozmazat, sépie, odstranit průhlednost, libovolný úhel | Ú3 | ✓ |
| Zpět / Znovu s pojmenovanými kroky (30 kroků, limit paměti): tlačítka s rozbalovacím seznamem, text „Zpět: Otočeno doprava“ v menu i tipu, skok na libovolný krok, vrátit vše | Ú1 | ✓ test_undo_redo_history_in_viewer |
| Průběžná záloha rozdělaných úprav (4 s po změně, na pozadí), nabídka po pádu programu a po vypnutí Windows; Úpravy → Zahozené úpravy (měsíc zpátky) | Ú1 | ✓ test_draft.py |
| Panel Historie (Ctrl+H): kroky úprav obrázku a změny souborů, dvojklik vrátí / zopakuje až po zvolený záznam | Ú2 | ✓ |
| Vracení změn souborů (Ctrl+Z, když v obrázku není co vracet): uložení, otočení v seznamu, Uložit jako přes soubor, přejmenování, přesun, kopie, vložení, nová složka, dávka, třídění, mazání do Koše (obnova z Koše); přežije restart i přesun programu do jiné složky; dvě okna programu sdílejí jednu historii; hlídá, jestli soubor mezitím nezměnil někdo jiný | Ú1 | ✓ test_journal.py, test_undo_after_save_restores_file, CI Koš |
| 16bitové obrázky zůstávají 16bitové (úpravy nad původními daty) | — | ✓ |

## 5a. Původ obrázku (stopy AI)

| Funkce | Úroveň | Stav |
|---|---|---|
| Původ / AI (Ctrl+Shift+I, karta v Informacích, řádek v panelu): verdikt s ★ spolehlivostí, generátor, zadání (prompt), seznam nálezů, meze metody | Ú1 | ✓ test_aidetect.py |
| Zdroje: IPTC Digital Source Type (XMP i v C2PA), C2PA / Content Credentials (JPEG, PNG, WebP), parametry Stable Diffusion / ComfyUI / InvokeAI / NovelAI / Fooocus / SwarmUI / Midjourney, „Made/Edited with Google AI“, AIGC, Software/CreatorTool | — | ✓ |
| Protidůkaz: údaje fotoaparátu (značka, model, expozice); slabé náznaky: jméno souboru a rozměr typický pro generátor | — | ✓ |
| Odznak AI na miniaturách (AI = vytvořeno, AI ✎ = upraveno), volba v Nastavení | Ú1 | ✓ |
| Najít obrázky se stopami AI ve složce (i podsložky), tabulka s řazením, dvojklik otevře | Ú2 | ✓ test_ai_scan_dialog |
| Odkaz na ověření podpisu C2PA (contentcredentials.org/verify) | Ú2 | ◐ |

## 5b. Porovnání, duplicity, třídění

| Funkce | Úroveň | Stav |
|---|---|---|
| Porovnat 2–4 obrázky vedle sebe (Ctrl+K): společné zvětšení a posun i při různém rozlišení, ▲ u většího rozlišení a souboru, rozdílový snímek (D), do Koše / otevřít z panelu | Ú1 | ✓ test_compare_dialog_sync_diff |
| Duplicity: stejné soubory (velikost → otisk → SHA-1) i podobné fotky (dHash, přísnost 0–7, otisky v cache), skupiny se zvýrazněným nejlepším kusem, označit vše kromě nejlepšího, náhled, porovnat skupinu, do Koše / přesunout (jde vrátit) | Ú2 | ✓ test_dupes_core, test_dupes_dialog_trash_and_undo |
| Rychlé třídění (T v prohlížeči): 1–9 = přesunout / kopírovat do připravené složky a ukázat další, 0 = přeskočit; funguje s českou horní řadou i numerickou klávesnicí; lišta s cíli; každý krok vrátí Ctrl+Z | Ú2 | ✓ test_quick_sort_digits_and_undo |

## 5c. Hodnocení, barvy a štítky (XMP)

| Funkce | Úroveň | Stav |
|---|---|---|
| Hodnocení 1–5 ★ (Alt+1…5, Alt+0 zruší, stejná klávesa znovu zruší), barevné značky (Alt+6…9 červená, žlutá, zelená, modrá; fialová a „bez barvy“ v menu), štítky Ctrl+T s nedávnými štítky; i pro víc vybraných souborů najednou | Ú1 | ✓ test_ui_rate_label_tags_filter_undo |
| Zápis jako Lightroom / Bridge: xmp:Rating, xmp:Label, dc:subject; navíc MicrosoftPhoto:Rating a EXIF Rating, ať hvězdičky ukáže i Průzkumník; cizí pole XMP zůstanou | — | ✓ test_foreign_xmp_and_exif_rating_kept |
| JPEG, PNG, WebP: jen výměna bloku XMP, obraz se nepřekóduje, datum změny zůstane (volba); ostatní formáty a RAW do vedlejšího `jméno.xmp`; volba „vždy vedle“ | Ú2 | ✓ test_embed_roundtrip_lossless, test_sidecar_formats_and_mode |
| Vedlejší .xmp jde se souborem při přejmenování, kopii, přesunu, dávce a mazání; RAW + JPEG se stejným jménem sdílený .xmp nechá na místě | — | ✓ test_sidecar_follows_rename_move_delete |
| Zpět / Znovu: deník si u změn v souboru pamatuje jen pole před a po (žádná kopie fotky) | Ú1 | ✓ test_journal_meta_undo_redo_without_copy |
| Zobrazení: hvězdičky a barevný pruh na miniaturách, sloupce Hodnocení a Štítky v Podrobnostech, sekce v Informacích, stavový řádek, rychlý náhled; řazení podle hodnocení | Ú1 | ✓ CI shot_rating, shot_rating_details |
| Filtr: rozbalovací „Hodnocení: vše / ★★★ a víc / bez hodnocení / barva…“ vedle řádku Filtr; `#štítek` v řádku Filtr | Ú1 | ✓ test_filter_logic |
| Uložení upraveného obrázku přes původní soubor vezme hodnocení čerstvě z disku (neztratí se) | — | ✓ test_embed… (saveimg same_file) |

## 5d. Bezpečí a pořádek (1.3)

- ☑ Ctrl+S = nová verze `Foto_v02.0.jpg` vedle originálu, z verze iterace `_v02.1`, bez řetězení názvů; Uložit přes originál jen vědomě.
- ☑ Verze souboru (Shift+V): originál a nejnovější verze v porovnání.
- ☑ Před / po (O): příčná čára tažená myší, dva snímky vedle sebe; u verze proti originálu.
- ☑ Mám problém (Shift+F1): co se dělo, kam zmizel soubor, vrátit změnu, stav a úklid, balíček s popisem problému.
- ☑ Pracovní složky BackUp, PracovniDenik, Logy, Archiv, Docasne; měsíční archivace deníku; měření startu.

## 5e. Staré fotky a poznámky (1.4)

- ☑ Chytrá poznámka (Ctrl+N): text v `_PicsViewer\PracovniPoznamky`, vazba jméno → obsah → obraz, jde se souborem.
- ☑ Digitalizace starých fotek (Ctrl+Shift+G): více fotek na skenu, narovnání, ořez, šetrná úprava, PNG/JPEG/TIFF.
- ☐ Zadní strana fotky (spárovat druhý sken, nápis jako poznámka), 16bitový TIFF ze 16bitového skenu.

## 5f. Čtení textu (1.5)

- ☑ Přečíst text (Ctrl+Shift+T) přes OCR-boy: průběh řádek po řádku, dvě rychlosti, i jen výběr nebo víc souborů za sebou.
- ☑ Kontrola sporných slov jako Najít a nahradit, na výběr návrh podle češtiny a jiná čtení, u každého důvod; výstup Word, Excel, TXT a zpráva o čtení do `_PicsViewer\_output`.

## 5g. Orientace v programu (1.5, 1.6)

- ☑ Najít funkci (Ctrl+Shift+F): funkce i volby nastavení vlastními slovy a bez háčků, připnutí na panel nástrojů.
- ☑ Panel nástrojů se základní sadou (seznam 11, prohlížeč 14 ikon), úplný panel jako volba.
- ☑ Ukázky (Nápověda): 11 témat, 67 tipů, náhodná směs 5 až 14 tipů, ve cvičné složce.

## 5h. Druh obsahu (1.7)

- ☑ Co je na obrázku (Nástroje, odkaz ve stavovém řádku): fotka, text, tabulka nebo formulář, výkres (schéma, plán, mapa);
  nabídka úprav podle druhu, ruční přepnutí, posouzení jen výřezu, vypnutí v Nastavení → Prohlížení.
- Měření jádra `core/kind.py` (2026-12-25). Na čem se meze ladily: 51 obrázků a stran z paklu Boy-UseCases, 50 správně, jedna
  „nejasné“. Mimo ladění: 25 z 25 fotek z testovacích dat OpenCV; 60 náhodných stran veřejných listin posouzených okem: 54
  určených, z toho 1 zřejmá chyba (malá tabulka jako výkres, pak opravená) a 4 tabulky bez linek jako text, 6 stran (razítka,
  podpisy, obálka) „nejasné“. Výkresy a mapy jen 6 souborů paklu a 4 cizí půdorysy, to je na jistotu málo.
- ☐ Rozlišit schéma, plán a mapu mezi sebou; poznat tabulku bez linek.

## 5i. Výkres: převod na čáry a úpravy (1.8, 1.9)

- ☑ Převést výkres na čáry a upravit (Ctrl+Shift+V): sken, fotka, strana PDF, výřez, obrázek s úpravami, nebo soubor SVG.
- ☑ Rozpozná čáry, kružnice, oblouky, čárkované čáry, šipky a plné tvary, písmo (zatím jako obrysy z předlohy, `core/vektorizace.py`).
- ☑ Srovná vyfocený list, vyrovná sken nakřivo, vynechá stůl kolem listu, linky a čtverečky papíru dá do skryté vrstvy (`core/vekpapir.py`).
- ☑ Editor: přichytávání, délky a úhly číslem, navazující čáry jdou s taženou, kóty, vrstvy, skupiny, zarovnání, měřítko
  z jedné známé délky, komentáře, seznam změn proti rozpoznanému stavu (i po novém otevření).
- ☑ Najít podobné (F): vzor označený rámečkem, vybraný nebo nakreslený; i otočené, zrcadlové a jinak velké; vybrat, okomentovat,
  nahradit vzorem.
- ☑ Kolmé přívody: při posunu, šipkách i změně velikosti součástky se vodorovné a svislé přívody zalomí, nezešikmí (1.9).
- ☑ Karta Texty (1.9): popisky přečte OCR-boy, je vidět, který se čte; shodná čtení se zapíšou jedním krokem, sporná se
  schvalují Enterem s nabídkou jiných čtení; nechat obrys, schválit všechny, ruční přepis bez OCR-boye.
- ☑ Uložení do SVG vedle originálu (i s předlohou, volba v Nastavení → Soubory), export DXF, PDF, PNG, čisté SVG.
- ☑ Průběžná záloha rozdělané práce, obnova po pádu; zahozená práce zůstává měsíc v `BackUp\vykresy`.
- Měření rozpoznání proti přesné pravdě (6 souborů paklu Boy-UseCases, 2026-12-25): nalezeno 96,6 až 99,9 % délky čar, správně je
  97 až 99,9 % nakreslených, střední odchylka polohy 0,1 až 0,3 bodu (u fotky mapy zkroucené mobilem 1,8). Ruční schémata: 7 skutečných
  fotek (CGHD, CC BY 4.0) posouzených jen okem.
- Měření přepisu popisků (skutečný OCR-boy v Linuxu, 6 výkresů paklu, 78 popisků): verze 0.13 73 správně (2026-12-26), verze 0.8 71
  (2026-12-25); u obou se samo zapsalo 65 a z nich žádný špatně. 0.13 čte výkres 11 až 18 s, asi o pětinu déle.
  Verze 0.16 (2026-12-26): stejných 73, 65 a 0; výkres 14 až 22 s, část měření ale běžela zároveň s jinou prací.
- ☐ Otevření DXF, čisté kružnice z ruční kresby.

## 6. Ukládání, převody, tisk

| Funkce | Úroveň | Stav |
|---|---|---|
| Uložit (Ctrl+S) do stejného formátu se zachovanou kvalitou a podvzorkováním originálu | Ú1 | ✓ test_same_format_opts_keeps_quality |
| Uložit jako / převést (F9, S): formát, volby, živý odhad velikosti a bitů na pixel, zachovat / odstranit metadata | Ú1 | ✓ |
| Dávkový převod a přejmenování (Ctrl+B): formát, kvalita, zmenšení, šablona {jmeno} {n} {porizeno} {datum}, ukázka jmen | Ú2 | ✓ test_batch_convert_and_rename |
| Tisk s náhledem: přizpůsobit stránce / skutečná velikost podle DPI / měřítko, okraje, orientace podle obrázku, jméno pod obrázkem, víc souborů = víc stran | Ú1 | ✓ test_print_to_pdf |
| Kontaktní arch (Ctrl+Shift+K): mřížka sloupců × řádků, mezery, papír A3–A5/Letter, orientace, popisky (jméno, datum, rozměry, velikost) s hvězdičkami, záhlaví se stranou, vyplnit buňku; živý náhled; tisk, náhled tisku, PDF, obrázky stran JPEG/PNG; z výběru (2+) nebo celé složky | Ú2 | ✓ test_sheet.py, CI contact_sheet + shot_sheet |

## 7. Konfigurace a přenositelnost

| Funkce | Úroveň | Stav |
|---|---|---|
| Přenosná složka: exe + `_internal`, `config\PicsViewer.ini`, `cache\thumbs.db`, `cache\undo`; bez instalace | — | ✓ |
| Přiřazení přípon (Nástroje → Pokročilé): zápis jen pro uživatele (HKCU) do „Otevřít v programu“ a Výchozích aplikací, otevře Nastavení Windows; po přesunu složky se cesta opraví sama; odebrání jedním tlačítkem | Ú3 | ✓ CI windows_assoc |
| Jedna instance pro dvojklik v Průzkumníku: soubor se otevře v už běžícím okně (volba) | — | ✓ test_single_instance_channel |
| Nastavení ze schématu (6 záložek), výchozí hodnoty, odolnost proti poškozenému INI | Ú1 | ✓ test_settings_roundtrip_and_bad_values |
| Vlastní klávesy s kontrolou kolizí; české číslice na horní řadě fungují s Ctrl | Ú3 | ✓ test_keymap |
| Panely jako doky (přesunout, oddělit, skrýt), zvlášť rozložení pro seznam a prohlížeč, uložení oken | Ú2 | ✓ |
| Vzhled: klasický Windows 2000 / Total Commander, Windows XP (béžový), systémový; písmo Tahoma 8,8 b; barevné ikony Material Design 18 px | Ú1 | ◐ |
| Lišta F-kláves jako v TC, panel nástrojů s popisky (volba) | Ú3 | ◐ |
| České dialogy Qt (Ano/Ne, Uložit…) | — | ◐ |
| Samotest exe (`--selftest`), záznam chyb do `cache\PicsViewer.log` | — | ✓ CI |

## 7b. Řada Boy (1.9)

- ☑ Otevřít v jiném programu řady (Ctrl+J, menu Soubor, místní nabídka): PDF-boy, OCR-boy a Paint-Boy ze společné složky, podle
  `nastroj.json` nebo podle jména programu. Neuložené úpravy: dotaz, co předat; formát, který druhý program nečte, jako kopie v PNG.
- ☑ Popis `nastroj.json` vedle programu a přepínače `--vykres` a `--stare-fotky`: sourozenec předá sken rovnou k převodu na čáry
  nebo k digitalizaci, i do už běžícího okna.

## 8. Návrhy do dalších verzí (☐)

- ☐ Výkres: otevření DXF.
- ☐ Pořadí souborů stejné jako v okně Průzkumníku, dvojice RAW + JPEG jako jeden snímek, formát EXR.

- ☐ Věrný náhled DOCX/XLSX přes nainstalovaný Office nebo LibreOffice (volitelné, pomalé).
- ☐ Štítky jako strom (lr:hierarchicalSubject), hromadné přejmenování štítku ve složce.
- ☐ Detekce AI z pixelů (model klasifikátoru) – zatím jen metadata; ověření podpisu C2PA offline (knihovna c2pa).
- ☐ Mazání z Koše a trvalé smazání vratně (dnes vrací jen mazání do Koše).
