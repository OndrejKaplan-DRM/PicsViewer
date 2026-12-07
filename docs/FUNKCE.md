# Seznam funkcí PicsViewer

Stav k verzi 1.0.0 (2026-12-07). **Ú1** = na očích (panel nástrojů, F-klávesy, běžná klávesa), **Ú2** = hlavní menu,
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
| Rychlý náhled mezerníkem v seznamu (šipky listují, Enter otevře) | Ú1 | ✓ |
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
| F2 přejmenovat, F5 kopírovat, F6 přesunout (oblíbené a poslední cíle), F7 nová složka | Ú1 | ✓ test_fileops |
| Del do Koše, Shift+Del trvale, potvrzení; konflikty jmen (přepsat/přeskočit/přejmenovat, pro všechny) | Ú1 | ✓ |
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
| Zpět / Znovu (12 kroků), vrátit k uloženému, dotaz na uložení při odchodu | Ú2 | ✓ |
| 16bitové obrázky zůstávají 16bitové (úpravy nad původními daty) | — | ✓ |

## 6. Ukládání, převody, tisk

| Funkce | Úroveň | Stav |
|---|---|---|
| Uložit (Ctrl+S) do stejného formátu se zachovanou kvalitou a podvzorkováním originálu | Ú1 | ✓ test_same_format_opts_keeps_quality |
| Uložit jako / převést (F9, S): formát, volby, živý odhad velikosti a bitů na pixel, zachovat / odstranit metadata | Ú1 | ✓ |
| Dávkový převod a přejmenování (Ctrl+B): formát, kvalita, zmenšení, šablona {jmeno} {n} {porizeno} {datum}, ukázka jmen | Ú2 | ✓ test_batch_convert_and_rename |
| Tisk s náhledem: přizpůsobit stránce / skutečná velikost podle DPI / měřítko, okraje, orientace podle obrázku, jméno pod obrázkem, víc souborů = víc stran | Ú1 | ✓ test_print_to_pdf |

## 7. Konfigurace a přenositelnost

| Funkce | Úroveň | Stav |
|---|---|---|
| Přenosná složka: exe + `_internal`, `config\PicsViewer.ini`, `cache\thumbs.db`; bez instalace a bez registru | — | ✓ |
| Nastavení ze schématu (6 záložek), výchozí hodnoty, odolnost proti poškozenému INI | Ú1 | ✓ test_settings_roundtrip_and_bad_values |
| Vlastní klávesy s kontrolou kolizí; české číslice na horní řadě fungují s Ctrl | Ú3 | ✓ test_keymap |
| Panely jako doky (přesunout, oddělit, skrýt), zvlášť rozložení pro seznam a prohlížeč, uložení oken | Ú2 | ✓ |
| Vzhled: klasický Windows 2000 / Total Commander, Windows XP (béžový), systémový; písmo Tahoma 8 | Ú1 | ◐ |
| Lišta F-kláves jako v TC, panel nástrojů s popisky (volba) | Ú3 | ◐ |
| České dialogy Qt (Ano/Ne, Uložit…) | — | ◐ |
| Samotest exe (`--selftest`), záznam chyb do `cache\PicsViewer.log` | — | ✓ CI |

## 8. Návrhy do dalších verzí (☐)

- ☐ Porovnání 2 obrázků vedle sebe se synchronním zvětšením (FastStone, XnView).
- ☐ Hledání duplicit (otisk obrázku).
- ☐ Hodnocení / štítky do XMP a filtr podle nich.
- ☐ Kontaktní arch (více miniatur na stránku tisku).
- ☐ Věrný náhled DOCX/XLSX přes nainstalovaný Office nebo LibreOffice (volitelné, pomalé).
- ☐ RAR/CBR přes 7z.exe, pokud je nainstalovaný 7-Zip.
- ☐ Rychlé třídění fotek klávesami do připravených složek.
- ☐ Asociace přípon z programu (zápis do HKCU) – zatím ručně přes „Otevřít v programu“.
