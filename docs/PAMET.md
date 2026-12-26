# Paměť projektu PicsViewer

Pro navázání v další sešně (AI i člověk). Nejdřív tento soubor, pak `CLAUDE.md`, pak `.std/digest.md`.

## Zadání (Ondřej, 2026-12-07)

Užitečný prohlížeč obrázků jako ACDSee / IrfanView: rychlé listování i dávkově, co nejvíc formátů, náhledy první
strany PDF / DOCX / XLSX, technické informace (typ, rozlišení, velikost v KB, formát, metadata, cesta, atributy),
oblíbené cesty, převody formátů, info o formátu, pohled do ZIP, vzhled Total Commander / WinXP, konfigurace oken
a její uložení, ořez, rozlišení, velikost, barvy, bitová hloubka, tisk, zkratky (šipky, PgUp/PgDn skok o 50 nebo
o stránku, Home/End, mezerník → zoom), méně obvyklé funkce zanořit, přenosná složka bez instalace, pro osobní
použití. Seznam funkcí, operací a use casů; převzít osvědčené nápady; pořádně otestovat; paměť sešny do repa.

Výklad sporných míst (rozhodla Kristína, lze změnit):
- „mezerník → vlastnosti ‚zoom‘“ = v prohlížeči přepnout přizpůsobit ↔ 100 %, v seznamu rychlý náhled (Quick Look).
  Vlastnosti jsou na I a Alt+Enter.
- PgUp/PgDn: v prohlížeči skok o 50 souborů (Nastavení → Prohlížení), v seznamu o stránku položek.
- Kolečko myši v prohlížeči = další/předchozí (IrfanView, FastStone), Ctrl = lupa; přepínatelné.

## Stav k 2026-12-07 (verze 1.0.0)

- Hotovo vše z `docs/FUNKCE.md` kromě sekce 8 (návrhy). Ověřeno: 45 testů pytest v Linuxu i ve Windows (ze zdrojáků),
  samotest hotového exe ve Windows (formáty, převody, bezztrátové otočení, okno, prohlížeč, úpravy, uložení nastavení,
  miniatury Windows, Koš).
- Balík pro Windows: ~176 MB rozbalený, zip ~69 MB. Největší: x265 (22 MB, zápis HEIC), OpenBLAS z numpy (20 MB),
  Qt (~35 MB), PDFium (8 MB), AVIF (8 MB). Python 3.12, PySide6 6.12.1, Pillow 13.0.
- Výkon (Linux, 2 jádra): 200 miniatur JPEG 2000×1500 za 0,97 s (Windows CI 0,75 s); další obrázek s předčítáním ~1 ms.
- Standardy: etapa S2 splněna (92/96/96 %), výjimky D3, E3 (heuristiky pro JS), I2 (GPL jen x265 v binárce).

## Stav k 2026-12-08 (verze 1.1.0)

Zadání Ondřeje (2026-12-08): jasnější Zpět/Znovu i pro změny souborů (otočení, černobílá…), modernější a o 10 % větší
ikony a písmo panelů, detekce AI, hezčí rychlý náhled (mezerník) oddělený od pozadí; balík ponechat; přidat porovnání
vedle sebe, duplicity, rychlé třídění klávesami, přiřazení přípon.
- Hotovo vše výše; 74 testů pytest (Linux), samotest rozšířen o ai_detect, icons_mdi, file_journal (Windows: obnova
  z Koše), dupes_similar, single_instance, windows_assoc a ui_tools se snímky shot_quicklook/compare/ai/history.
- Ikony: Material Design Icons jako podmnožina písma 7 kB (`tools/make_icon_font.py`), hotové obrázky 16–48 px, 18 px
  v panelu; procedurální ikony zůstaly jako záloha. QtAwesome zamítnuto: ve Windows kopíruje písma do profilu
  uživatele a zapisuje je do registru (nepřenosné) a kreslí přes Python engine.
- Písmo rozhraní 8,8 b (bylo 8). Panel nástrojů má Zpět/Znovu s rozbalovacím seznamem kroků.
- Ověřeno ve Windows Server 2025 (CI): 74 testů, samotest exe včetně obnovy z Koše, zápisu/odebrání přípon v HKCU,
  předání souboru druhým spuštěním exe (0,3 s), snímky shot_quicklook/compare/ai/history. Zip 69 MB.
- Pád ve Windows při vývoji (vyřešeno): access violation v `QLocale::uiLanguages` (WinRT) při práci QFileSystemModel.
  cdb ukázal adresu v uvolněné `Windows.Globalization.dll`: vlákno Koše (SHFileOperation) jako poslední ukončilo COM
  procesu a Windows DLL uvolnil. Oprava: `winshell.keep_com_alive()` (CoIncrementMTAUsage) při startu programu,
  samotestu i testů; Koš ve Windows vlastním SHFileOperationW ve vlákně (send2trash při importu volá WMI).

## Stav k 2026-12-11 (verze 1.2.0)

Zadání Ondřeje (2026-12-11): AI na miniaturách nechat (2a), detekce AI dál jen z metadat (bez odpovědi = beze změny);
další krok a) hodnocení hvězdičkami a štítky do XMP + b) kontaktní arch pro tisk + c) RAR/CBR přes 7-Zip; zarovnat
se standardy, předávka, aktualizace skillů.
- Hotovo a), b), c); testy: `tests/test_xmp.py` (7), `tests/test_sheet.py` (3), `test_rar_cbr_via_7zip`; samotest
  `selftest_v12.py` (xmp_embed, xmp_undo_sidecar, contact_sheet, rar_7zip) a v `_ui` krok ui_rating se snímky
  shot_rating, shot_rating_details, shot_sheet.
- Klávesy hodnocení **Alt+číslice** (ne Ctrl): Ctrl+1…9 už patří oblíbeným složkám (bylo mimo registr akcí, kolizi
  odhalil až test; teď `actions.FAV_KEYS` v `Keymap.collisions()`). Alt+číslice čte `ui/keys.py` podle VK, takže
  funguje i česká horní řada; při rychlém třídění jdou holé číslice na třídění a Alt+číslice na hodnocení.
- Ověřeno ve Windows Server 2025 (CI běh 48696331691, commit d689c13): 85 testů, samotest exe 46 formátů OK včetně
  `komiks.cbr` přes `C:\Program Files\7-Zip\7z.exe`; xmp_embed, xmp_undo_sidecar, contact_sheet (42 souborů → 2 strany
  PDF, 1531 kB), ui_rating se snímky. Release v1.2.0: zip 70 477 128 B (1.1.0: 70 411 362 B).
- 7-Zip se nebalí (LGPL + omezení unRAR); hledá se v Nastavení, vedle programu, v `7-Zip` / `7zip` podsložce
  programu i jeho rodiče (sada Boy), v registru, Program Files a PATH. Vzorek `komiks.cbr` je ručně složený RAR 4
  „stored“ (`samples.rar4_stored`), ověřený 7-Zipem i knihovnou rarfile.

## Stav k 2026-12-13 (verze 1.3.0)

Zadání Ondřeje (2026-12-13 21:58): velké (tutoriály, pakl 50 souborů, chytré poznámky, staré fotky, názorné OCR se
schvalováním, před/po, verzování, logy a „Mám problém“, vektorizace schémat a map). Rozpad do etap E1–E7 a meze
vektorizace: `docs/ROZVAHA_1.3.md`. Otevřené volby a/b/c (bez odpovědi platí doporučené a): OCR čte OCR-boy, pakl do
nového soukromého repa `Boy-UseCases` (založit až po jeho ano), verze vedle originálu, podsložka `_PicsViewer`,
OpenCV ano, pořadí E1→E7.
- Ondřej 2026-12-13 23:10 odpověděl: 1a, 2a (založit repo, natahat co nejhorší soubory z internetu, OCR megasety
  s pravdou, 80 % česky / 20 % anglicky, účetní, daňové, platové, schémata, mapy, katastr, staré noviny; pravda nejdřív
  oficiální přepis, pak OCR-boy), 3a s iteracemi `_v02.0/.1/.2`, 4a (`_PicsViewer` s podsložkami `_backup`, `_input`,
  `_output`, `_logs`, `_temp` podle potřeby), 5a OpenCV, 6a.
- Hotovo E1: verze `Foto_vNN` (`core/versions.py`), Ctrl+S = nová verze, Uložit přes originál s potvrzením, Verze
  souboru (Shift+V), Před / po (O; `ui/beforeafter.py`), pracovní deník (`core/activity.py`, zapisuje i deník souborů),
  Mám problém (Shift+F1; `ui/problem.py`), složky BackUp / PracovniDenik / Logy / Archiv / Docasne (`paths.py`,
  migrace `cache/undo` → `BackUp`), čas startu do `Logy/start.log`.
- Testy: `tests/test_safety.py` (8); samotest `selftest_v13.py` krok ui_safety_13 se snímky shot_beforeafter,
  shot_beforeafter_side, shot_problem, shot_problem_lost.

## Stav k 2026-12-14 (verze 1.4.0)

- Pakl E3 v repu `Boy-UseCases` (mělo být soukromé, 2026-12-24 zjištěno, že je veřejné; stav ověřit přes `gh api … --jq .private`): 55 souborů s pravdou, generátor, deník use casů U1–U8.
- Hotovo E2: chytrá poznámka (`core/notes.py`, `ui/act_notes.py`; formát `PicsViewer poznámka 1`, vazba jméno →
  SHA-256 → dHash ≤ 6 + datum pořízení; přenos `fileops.carry_note`), digitalizace starých fotek (`core/oldphoto.py`,
  `ui/dlg_oldphoto.py`; OpenCV `find` → `extract` → `restore` → `save`).
- Testy: `tests/test_notes.py` (6), `tests/test_oldphoto.py` (4); samotest `selftest_v14.py` krok ui_notes_photos_14
  (snímek shot_oldphoto, import cv2 v exe). Celkem 103 testů.
- Balík: OpenCV přidal ~47 MB zipu (70,5 → 118 MB; cv2.pyd 90 MB, FFmpeg 41 MB se od 1.4.0 vyhazuje).
- Zbývá z E2: zadní strana fotky, 16bitový TIFF ze 16bitového skenu, ověření na skutečných skenech Ondřejova táty.

## Stav k 2026-12-25 (verze 1.5.0 až 1.7.1)

Noční zadání Ondřeje 2026-12-24 22:32: „sakum prdum vymazlená rodina software“ blízko úrovni Acrobatu, start do 1 s, rychlé
načítání a ukládání, nic omylem nepřepsat ani nesmazat, vše dohledatelné, ale úvodní obrazovka bez záplavy ikon.
- 1.5.0: čtení textu přes OCR-boy (`core/ocrboy.py`, `core/ocrmodel.py`, `core/ocrexport.py`, okno `ui/dlg_ocr.py`,
  `ocrjob.py`, `ocrrun.py`, `ocrcanvas.py`, `ocrreview.py`), Najít funkci (`ui/palette.py`).
- 1.5.1 nevyšla: ve Windows CI neprošel test úpravy jedné strany TIFF. Příčina: prohlížeč držel soubor otevřený.
- 1.6.0: opravy ztráty dat (15 nálezů prověrky, `core/safeio.py`, `core/multiframe.py`, `ui/deleting.py`), soubory bez zámku
  (`Doc.detach`, archivy se otevírají jen na čtení), panel nástrojů se základní sadou a připínáním (`ui/toolbars.py`),
  stálé rozložení panelů (`ui/panes.py`), ukázky (`ui/tour.py`, `tourstage.py`, `tourtips.py`, `demo.py`).
- 1.6.0 sama nevyšla (ve Windows CI padal chybně napsaný test animace), její obsah je v 1.7.0.
- 1.7.0: druh obsahu (`core/kind.py` měří čáry, průsečíky, text a barvy; `ui/kindhint.py` odkaz ve stavovém řádku a okno
  s nabídkou). Přesnost: ladicí sada 50/51 souborů paklu a 21/21 fotek, nové 25/25 fotek; z 60 náhodných stran zásoby
  listin 54 rozhodnutých s 1 jasnou chybou (opravená), 4 tabulky bez linek čte jako text, 6 „nejasné“. Mapy: jen jedna
  umělá, schéma, plán a mapu od sebe nerozliší. Dočasné složky mají zámek (`paths.temp_dir`).
- 1.7.1: dvě okna programu nad jednou složkou (deník Zpět a INI se slučují, `safeio.exclusive`), zálohy po přesunu programu,
  poznámka a Koš na disku bez Koše. Pozdní miniatura nepřebije čerstvé
  štítky (`loader.tags_written`, značka `mark` ve výsledku); odhalil to jeden pád testu ve Windows CI, který vypadal náhodně.
- 1.8.0 (etapa E7): převod výkresu na čáry a editor, hledání podle vzoru, SVG/DXF/PDF/PNG (mapa modulů v `CLAUDE.md`). Přesnost
  proti pravdě na 6 souborech paklu: nalezeno 96,6 až 99,9 % délky, správně 97 až 99,9 % nakreslených, odchylka 0,1 až 0,3 bodu
  (fotka zkroucené mapy 1,8). Skutečná ruční schémata: 7 fotek z datasetu CGHD (Zenodo 17469897, CC BY 4.0) jen okem.
- 1.8.1 nevyšla, 1.8.2: průběžná záloha rozdělaných úprav obrázku (`core/draft.py`, `ui/draftkeeper.py`), Zpět a velikost písmen ve
  jméně, stopa štítků přes přejmenování (`filejournal._retouched`), `viewer.py` rozdělený na `viewer.py` a `viewedit.py`.
  Zápis zálohy 24 Mpx trvá 1,9 s na pozadí, okno se přitom nezdrží o víc než 6 ms.
- Pakl Boy-UseCases: všech 95 souborů se zobrazí. Průchod našel prázdný XLSX z openpyxl a zaokrouhlené částky v náhledu.

## Rozhodnutí (proč)

| Rozhodnutí | Proč | Alternativy |
|---|---|---|
| Python + PySide6 + Pillow, PyInstaller onedir | nejvíc formátů s nejmenší vlastní prací, testovatelné bez Windows | C#/WinForms (netestovatelné v sandboxu), Electron (těžký), C++ (pomalý vývoj) |
| Sestavení a ověření exe v GitHub Actions (windows-latest) | sandbox je Linux; výsledky (JSON, snímky) do větve `ci-results` čitelné přes git | ruční build u Ondřeje |
| PDF přes pypdfium2 | 4 MB a Apache/BSD; PyMuPDF 2.2 má 63 MB (ONNX) a AGPL | PyMuPDF (uměl by EPUB/XPS) |
| Office bez Office: OOXML/ODF → HTML → QTextDocument | přenosné, rychlé, čeština; věrnost jen základní | COM Office (pomalé, jen s Office), LibreOffice (není přenosné) |
| Bezztrátové otočení JPEG = přepis hodnoty Orientation na místě | 1 bajt, zachová MakerNote a vše ostatní | jpegtran (další binárka), překódování (ztráta) |
| Nastavení v INI vedle exe (`config\`), fallback `%APPDATA%\PicsViewer` když složka není zapisovatelná | přenositelnost jako TC | registr |
| Akce, klávesy, nastavení a formáty jako tabulky (`actions.py`, `settings.SCHEMA`, `formatdb.py`) | menu, F1, dialog Nastavení i dokumentace z jednoho místa | ruční menu |
| Kontexty kláves `v:` / `b:` | písmena v seznamu hledají jméno (TC), v prohlížeči jsou zkratky (IrfanView) | jen globální zkratky |
| Klasický styl Qt „Windows“ + paleta Win2000/XP + Tahoma 8 | vzhled TC/WinXP bez vlastních stylů | Fusion |
| Etapa S2 | repo, veřejný release, vývoj přes více sešn | S1 |
| Zpět ve dvou vrstvách: kroky úprav v paměti, pak deník změn souborů (`core/filejournal.py`) | Ctrl+Z vrací i uložené a souborové změny; jeden zvyk pro vše | jen paměť (uložené nejde vrátit), jen zálohy (pomalé) |
| Deník: položka „swap“ = dvě verze cesty (na disku a v záloze), „move“, „trash“; kontrola stavu před vrácením | jednotný model pro uložení, kopii, přepsání i vytvoření; vrácení i znovu jsou symetrické; cizí změna se nepřepíše bez dotazu a odloží se do zálohy | zvláštní druh pro každou operaci |
| Obnova z Koše čtením `$Recycle.Bin\<SID>\$I…` (Windows) a `Trash/info` (Linux) | čistý Python bez COM; ověřitelné v CI | IFileOperation přes COM |
| Detekce AI jen z metadat (IPTC DST, C2PA, parametry generátorů), ne z pixelů | offline, rychlé, vysvětlitelné, bez modelu stovek MB; poctivě s mezemi | klasifikátor (falešné poplachy, velikost, rychle zastará) |
| Podobné obrázky dHash 64 b + 8 pásem po 8 bitech (LSH) | práh ≤ 7 zaručeně najde kandidáty; tisíce fotek za sekundy; otisky v `thumbs.db` | pHash (pomalejší), porovnání každý s každým |
| Přípony jen HKCU + otevřít Nastavení Windows | Windows 10/11 nedovolí programu nastavit výchozí (hash UserChoice); bez práv správce | zápis UserChoice (nefunkční), HKLM (správce) |
| Hodnocení a štítky v XMP uvnitř JPEG/PNG/WebP (výměna bloku bez překódování), jinak vedlejší `jméno.xmp` | kompatibilní s Lightroomem, Bridge, darktable i Průzkumníkem (MicrosoftPhoto:Rating, EXIF Rating); hodnocení putuje se souborem | vlastní databáze (nepřenosná, jiné programy ji nevidí), vždy .xmp (Lightroom u JPEG vedlejší .xmp nečte) |
| Datum změny se při zápisu hodnocení zachová (volba `tags.keep_mtime`) | řazení podle data se při hodnocení nerozhází, soubor „neposkočí“ na konec | změnit datum (zálohy podle data+velikosti by změnu poznaly; riziko popsané v tipu volby) |
| Deník: položka `meta` = jen pole před a po | hodnocení 300 fotek nezkopíruje 300 × 8 MB do `cache\undo` (flashka) | `swap` s kopií celého souboru |
| Kontaktní arch kreslí jedna funkce `paint_page` pro tisk, PDF, obrázky i náhled | stejný výsledek všude, testovatelné bez tiskárny | QPrintPreview jen pro tisk |
| RAR přes externí 7-Zip | čtení RAR5 bez vlastní implementace; licence unRAR nedovoluje balit dekodér bez omezení | rarfile + unrar.dll (další binárka), py7zr (RAR neumí) |
| Ctrl+S = nová verze `Foto_v02.0.jpg` vedle originálu (volba `files.save_mode`); z verze další iterace `_v02.1`, z originálu nová řada `_v03.0` (Ondřej 2026-12-13, 3a: „_v02.0, .1, .2“) | Ondřej chce ochranu proti nechtěnému přeuložení a jasný systém iterací bez řetězení názvů; originál je vždy po ruce pro před/po | přepis s Zpět (zůstal jako volba), verze v podsložce (čeká na jeho volbu 3b) |
| Číslo verze = nejvyšší existující + 1 (napříč příponami) | smazaná verze se nikdy nepřepíše novou se stejným jménem; převod do TIFF nezačne znovu od v02 | první volné číslo |
| Pracovní deník jako text po dnech (tabulátory + JSON podrobnosti) | čitelné v Poznámkovém bloku i strojově; den = jeden soubor, archivace po měsících do zipu | SQLite (nečitelné bez programu), jeden rostoucí soubor |
| Balíček „Popsat problém“ jen jako zip ve složce Logy | nic se neposílá ven; obsahuje cesty souborů – uživatel rozhodne, komu ho dá | odeslání e-mailem/na server |
| Testy v Linuxu napodobují zámky Windows (`tests/conftest.py`: otevřený soubor nejde nahradit, přejmenovat, smazat) | v Linuxu to projde vždy a chyba se ukázala až po 19 minutách ve Windows CI; napodobenina našla i ZIP, který nikdo nehlásil | jen běh ve Windows |
| Zobrazený soubor se hned zavírá a v paměti zůstanou jen údaje | ve Windows otevřený soubor blokuje uložení, přejmenování i smazání | uvolňovat před každou operací (na některé místo se zapomene) |
| Ukázky běží v samostatném okně nad složkou, kterou si program nakreslí v `Docasne` | nic se nestahuje, vlastních souborů a nastavení se nedotkne, ukazuje se skutečný program | video (velké, zastará), ukázka v otevřené složce (nebezpečná) |
| Panel nástrojů ukazuje základní sadu, zbytek přes Najít funkci s připnutím | Ondřej 2026-12-24: UI ho nemá zahltit, ale k funkci se má doklikat sám | úplný panel (zůstal jako volba) |
| Druh obsahu se měří pravidly nad čarami a textem (OpenCV), ne naučeným modelem | 0 MB navíc, důvod jde uživateli ukázat, omyl jde opravit pravidlem; nejisté řekne „nejasné“ | CLIP a podobné (stovky MB, start), dotaz na server (nic se neposílá ven) |
| Dvě okna sdílejí jednu složku a svoje změny slučují (deník podle id, INI podle klíče) | program jde spustit vícekrát a nic z druhého okna se nesmí ztratit | zakázat druhé okno (Ondřej ho může chtít), každé okno vlastní soubor (po restartu dvě historie) |
| `trash.send` sám odmítne disk bez Koše | Windows tam mažou natrvalo a hlásí úspěch; kontrola jen u volajícího se u poznámek zapomněla | kontrola na každém místě zvlášť |
| Jedna instance jen pro start s cestou (QLocalServer, odpověď „ok“; bez potvrzení se otevře vlastní okno) | dvojklik v Průzkumníku otevře soubor ve stejném okně; obyčejné spuštění dál otevře nové okno | vždy jedna instance |
| Výkres: vlastní hledání os čar (OpenCV a numpy) | na úpravy jsou potřeba osy, kružnice a tloušťky, ne obrysy; nic navíc v balíku | potrace a autotrace (obrysy, GPL), naučený model (velikost, bez českých dat) |
| Výkres se ukládá jako SVG se stavem v `<metadata>` | otevře ho prohlížeč i Inkscape, po cizí úpravě platí tvary ze souboru | vlastní formát (nikdo jiný ho nepřečte), DXF (neunese předlohu a změny) |
| DXF ve verzi R12 | čte ho každý CAD, píše se bez knihovny | novější DXF přes ezdxf (další závislost, tloušťky čar navíc) |
| Popis staré fotky v EXIF i XMP, v PNG jen v XMP | Průzkumník Windows v PNG část EXIF vůbec nečte a při změně názvu přepíše jen XMP; druhý výtisk popisu by se rozešel (změřeno ve Windows) | v PNG obojí (po změně v Průzkumníku by se ukazoval starý text) |
| Přibližné datum: do EXIF celý den ve 12:00, do XMP `photoshop:DateCreated` jen to, co je známé („1974“) | EXIF neúplné datum neumí a bez něj by se fotka nezařadila; poledne neposune den ani při převodu času | nepsat datum (nejde řadit), psát 1. 1. (vypadá jako skutečné) |

## Jak ověřit změnu ve Windows

0. Jen vyzkoušet bez vydání: `.github/zkouska.txt` (argumenty pytestu), push do větve `zkouska`, výpis ve větvi `zkouska-results`.
   Celá sada tam trvá 5 minut, pár testů 1,5 minuty.
1. Push do `main` (změna v `src/`, `tests/`, `tools/`, `requirements*`, workflow).
2. Za ~5 min (testy) / ~12 min (sestavení a samotest): `git clone --depth 1 -b ci-results https://github.com/OndrejKaplan-DRM/PicsViewer /tmp/cires`.
3. Číst `status.txt` (pytest_rc, selftest_rc), `pytest.log`, `selftest.json` (`summary`, `checks`, `formats`), `shot_*.png`,
   `build.log`, `size.txt`. Kroky běhu: `curl -s https://api.github.com/repos/OndrejKaplan-DRM/PicsViewer/actions/runs/<id>/jobs`.
4. Při úspěchu se zip a `.sha256` nahrají do Release `v<verze>` (stejná verze = přepíše asset).

## Známé meze a otevřené body

Seznam pro Ondřeje (co chybí proti zadání): `docs/CO_CHYBI.md`. Tady jsou technické meze.

- RAW bez reálného vzorku (generátor RAW neexistuje) – ověřit na fotce z fotoaparátu (i vedlejší .xmp k RAW).
- Ctrl+1…9 na české klávesnici: řešeno čtením VK kódu ve `ui/keys.py` jen pro widgety; globální QAction spoléhá na Qt.
  Ověřit u Ondřeje. Totéž Alt+0…9 (hodnocení) – čte se ve widgetu podle VK, mělo by fungovat; ověřit naživo.
- Hodnocení: Průzkumník Windows ukazuje hvězdičky jen u formátů, kterým rozumí jeho obslužná rutina metadat (JPEG,
  TIFF, HEIC…; u PNG a WebP ne, i když XMP v souboru je). Rozšířené XMP v JPEG (> 64 kB) se nečte ani nepíše
  (pak se zapíše do vedlejšího .xmp).
- Zálohovací program porovnávající jen datum + velikost (robocopy, FreeFileSync) nemusí poznat změnu hodnocení, když
  se nezměnila velikost (3 → 4 hvězdičky). Volba „Hodnocení a štítky nemění datum změny“ to vypne.
- Kontaktní arch nečte miniatury z cache (`thumbs.db` má 140 px, na tisk málo) – 300 fotek ≈ 10 s načítání.
- RAR s heslem neotevře (hláška); RAR potřebuje 7-Zip u Ondřeje (nebo 7z.exe + 7z.dll vedle programu).
- EPS/PS jen s nainstalovaným Ghostscriptem (hlásí to česky). WMF/EMF jen ve Windows.
- Věrnost DOCX/PPTX je základní (text, nadpisy, tabulky, obrázky, pozice tvarů); složité rozvržení ne.
- Windows SmartScreen u nepodepsaného exe (Další informace → Přesto spustit).
- Velikost balíku 69 MB zip; zmenšit lze vynecháním zápisu HEIC (x265) nebo RAW/DICOM (numpy).

- Detekce AI: SynthID a jiné neviditelné vodoznaky offline nejdou; podpis C2PA se neověřuje (jen čte); metadata
  mizí po sociálních sítích a snímku obrazovky. Uživatel to vidí v kartě Původ / AI.
- Vrácení trvalého smazání (Shift+Del) není možné; dialog to říká. Sloučení do existující složky se nevrací (poznámka v Historii).
- Přiřazení přípon: poslední krok (výchozí program) udělá Ondřej v Nastavení Windows jedním kliknutím.

## Kde začít příště (2026-12-26)

Etapy E1 až E7 mají hotový základ, stav vydání je v `CHANGELOG.md` a na stránce Releases, mezery v `docs/CO_CHYBI.md`.

**Stav 2026-12-26 v 5 ráno:** vydaná je **1.11.1** (`89a759f`: 1.11.0 a devět oprav, osm z nich našly tutoriály). Ve Windows prošlo 1 015
zkoušek a samotest 36 z 36, start 0,8 s a potom 0,5 s. Ondřej ráno zkouší programy sám, co zkoušet, má v
`/mnt/project-files/k-testu-2026-12-26/picsviewer.md`. **Nejdřív jeho nálezy, teprve potom 1.12.**

**Rozdělaná 1.12 je na větvi `sada`:** okno „Popis a datum“ (Shift+F2) pro kteroukoli fotku ve složce. Zápis je bez překódování obrázku,
do JPEG, PNG, WebP a TIFF, RAW dostane vedlejší .xmp. Mapa: `ui/dlg_popis.py` (okno), `ui/popisjob.py` (vlákno), `ui/popisline.py`
(políčka), `core/popisfotky.py` (co se má v které fotce změnit), `core/inplace.py` (změna značek na místě: TIFF, EXIF, bloky PNG a WebP),
`core/iim.py` (IPTC). Zkoušky `tests/test_popis_fotky.py`, `tests/test_okno_popis_fotky.py`, ve Windows `tests/test_pruzkumnik.py`.
Do vydání zbývá, v tomhle pořadí:

1. Hotovo 26. 12.: datum v PNG podle změřeného pořadí, samotest `ui_popis_12`, průchod všemi příkazy i s vypnutou historií změn,
   CHANGELOG, mapa v `CLAUDE.md`, `docs/CO_CHYBI.md`.
   Celá sada v Linuxu: 1 169 prošlo.
2. Hotovo 26. 12.: `f654df8` prošla ve Windows (1 364 zkoušek, 11 přeskočeno; hotové exe s PDF-boyem 0.21.2 a Paint-Boyem 1.3.0 45 kontrol
   ze 45, i `ui_popis_12`). Snímek `shot_popis.png` zkušební běh neukládá, prohlédnout ho při vydání.
   Po ní přibyla oprava paměti: `do()` v `ui/act_files.py` uvolní okna, která příkaz otevřel a zavřel (`_dialogs`), zkouška
   `tests/test_zavrena_okna.py`. Ve Windows (`65ab0b4`) prošla, hotové exe 45 ze 45. Z 1 383 zkoušek neprošla
   jedna starší (`test_vysledek_jineho_skenu_se_neprimicha`): chyba zkoušky, ne programu, nečekala, až okno převezme obraz. Opraveno.
   Návrhy slov od OCR-boye (`37e3d8e`) i ta opravená zkouška prošly ve Windows 26. 12. ve 14:44: 1 374 zkoušek, 11 přeskočeno, hotové
   exe 45 ze 45. Zkoušky okna čtení tam běží s napodobeninou OCR-boye; skutečný 0.13.0 je vyzkoušený jen v Linuxu.
3. Zvednout verzi na 1.12.0 (`__init__.py`, `project.json`), datum do CHANGELOG, stav do `docs/CO_CHYBI.md`, sloučit s `main`, vydat.

OCR-boy 0.13.0 (26. 12. odpoledne): `jistota` je nově pravděpodobnost, že je slovo správně. PicsViewer podle ní nic nerozhoduje, sporná slova
určuje `stav`; číslo se jen ukáže, když OCR-boy nepošle jiný důvod (`Word.reasons`). Nové pole `navrhy` je první v „Jiná čtení“
(`Page.variants`). Přepis popisků ve výkresech přeměřený, 73 ze 78, meze ve `vekshoda` zůstaly. Zatím se neukazují místa, která OCR-boy
vůbec nepřečetl (`neprectene`).

OCR-boy 0.16.0 (`2a07877`, 26. 12. večer): zkomolené slovo, na kterém se shodne čeština s obrazem, rovnou přepíše. `text` je opravený, v poli
`precteno` je, co četly motory (`Word.was`), stav zůstává `nejiste`. Pozor: písmena v podrobnostech (`chars`) už jsou opravená, takže
`Page.motors` musí u takového slova vracet `was`, jinak by popisky výkresu vypadaly jako shoda obou motorů a zapsaly by se samy.
Zkoušeno se skutečným 0.16.0 v Linuxu: popisky 73 ze 78, samo 65, špatně 0; čtyři těžké dokumenty, 24 vlastních oprav a u každého
sporného slova důvod. Ve Windows tahle změna ještě neběžela, ověřit celou sadou před vydáním 1.12.

Co Průzkumník čte z PNG (změřeno 26. 12. ve Windows na 40 vzorcích, platí): blok eXIf vůbec; název jen z XMP `dc:title` a
`dc:description`; datum pořízení nejdřív z textu tEXt „Creation Time“, a to jen ve tvaru `RRRR:MM:DD HH:MM:SS`, pak
`exif:DateTimeOriginal`, pak `xmp:CreateDate`. Když datum změní on, zapíše všechna tři místa. Starší měření s opačným výsledkem mělo
vadný vstup (XMP bez deklarace jmenného prostoru).

Co je v 1.11.0:

- `core/popis.py`: datum z běžného zápisu (`when`), údaje do souboru (`facts`), čtení popisu od jakéhokoli programu (`read`, `taken`).
  Políčka v okně jsou v `ui/fotky/oldphototext.py`, text je součást rámečku (Zpět i paměť na disku).
- Co dělá Průzkumník, je změřené ve Windows přes jeho vlastní rozhraní (`tests/test_pruzkumnik.py`): JPEG a TIFF čte z EXIF i XMP, PNG jen
  z XMP (datum z `exif:DateTimeOriginal`, ne z `photoshop:DateCreated`), WebP na serveru neukáže nic.
- Údaje od jiných programů: XMP z TIFF a JPEG XL se dosud úpravou ztratilo. Zásuvný modul pro JPEG XL ho vůbec nečte, proto je
  v `imageio._register_jxl` vlastní třída; údaje sbalené přes brotli rozbalí `photoinfo.jxl` (brotli přichází s py7zr).
- Pillow odhaduje paměť pro optimalizovaný JPEG podle počtu bodů. Zrnitá fotka se nevešla (kvalita 94 a víc, 4:4:4), `saveimg._save_to` to
  zkusí podruhé s dostatkem místa.
- Tutoriály přebírá samostatné vlákno (větev `claude/project-thread-1nbtq6`): balíček `ui/ukazky/` nahradí `ui/tutorial/`.

Co je v 1.10.0:

- Hledání fotek (`core/fotonalez.py`), rámečky a výřez (`core/oldphoto.py`), paměť rámečků (`core/fotopamet.py`), okno s ručně
  opravitelnými rámečky (`ui/fotky/`), ukázka „Staré fotky“. Změřeno na 33 dvoustranách skutečného alba: 112 ze 112 fotek, nic navíc;
  na skládaných skenech 192 ze 192. Měřidla a pravda: `/mnt/project-files/picsviewer/stare-fotky/`.
- Kam se smí uložit opravená fotka, rozhoduje `fotopamet.target` až těsně před zápisem. Rámečky se najdou i po přejmenování nebo
  přesunu skenu (podle velikosti a času souboru); kopie vedle originálu začíná znovu.
- Klávesy samostatných oken jsou v jedné tabulce (`shortcuts.py`, připojuje je jen `ui/keys.attach`), F1 v každém okně je ukáže.
- Česká klávesnice: Ctrl+číslice bez Shiftu Qt samo nenajde. Potvrdily to skutečné stisky ve Windows (`selftest_klavesy.py`: bez
  filtru `keys.Digits` Ctrl+2 nic neudělá, s ním otevře složku). Okno na pozadí si popředí samo nevezme, dostane ho až po vlastní
  registrované zkratce (F22) nebo po kliknutí na titulek.
- 16bitové skeny (`ops.eight`), složky `ui/vykres`, `ui/fotky`, `ui/cteni`, `ui/ukazky`.
- Zkoušky: `tests/test_nahodna_prace.py` umí i staré fotky včetně cizích zásahů do souborů; `tests/test_volani.py` hledá volání metod,
  které už neexistují (smazaná `Memory.forget` shodila ukázku a testy okna o tom nevěděly).
- Past Pillow platí jen pro `save_all=True, append_images=[…]` s obrázkem, který se předtím uložil do JPEG; `Image.save` si nastavení
  sám vynuluje, takže Uložit jako je v pořádku (vyzkoušené dvojice formátů, bez cílů AVIF, HEIF a JXL).

Co je v 1.9.1:

- Cizí programy v čistém prostředí (`core/outside.py`). Ve Windows vyzkoušeno s hotovým PDF-boyem 0.18.0 a Paint-Boyem 1.3.0
  (`selftest_rada.py`, spouští ho `RADA=1` ve větvi `zkouska`): obě předání, obě naše volání (`--vykres`, `--stare-fotky`) i to, že
  PDF-boy vidí náš popis. Bez čištění by dítě zdědilo `PATH`, `QT_PLUGIN_PATH` a `QML2_IMPORT_PATH` do naší složky `_internal`.
- Příkaz počká na načítaný obrázek (`viewer.ready`, `viewer.settle`), mazání se ptá až nad obrázkem, který je vidět.
- Okna podle obrazovky (`ui/winsize.py`), našlo se na snímcích z Windows s obrazovkou 1024 × 768.
- `tests/test_vsechny_prikazy.py` spustí každý příkaz; hned našel nefunkční hvězdičku s oblíbenými složkami.

Co umí výkres, popisky a předávání v řadě Boy, je popsané v CHANGELOG 1.9.0 a v mapě v `CLAUDE.md`. Měření popisků: na šesti
výkresech paklu 71 ze 78 správně, 65 zapsaných samo a žádný z nich špatně, 7 až 10 s na výkres.

**Jak vydat:** celá sada ve větvi `zkouska` (asi 10 minut, s `RADA=1` 14), pak `git push origin HEAD:main`, po asi 12 minutách zkontrolovat
`ci-results` (`status.txt`, `selftest.json`, snímky) a vydání, krátká zpráva Ondřejovi, zápis do STANDARDS.

1. Výkres: čisté kružnice z ruční kresby, otevření DXF. Z E6 chybí rozlišení schéma × plán × mapa; tabulky bez linek se čtou jako
   text. Chybí skutečné katastrální mapy a výkresy na zkoušku (čeká se na ně od Ondřeje).
2. Staré fotky: zadní strana fotky (`_rub`), vyzkoušet na skenu od Ondřeje. Popis a datum pro kteroukoli fotku ve složce bez překódování
   (`xmpmeta.write` už umí hodnocení a štítky), jméno souboru podle popisu.
3. Z rešerše stížností na prohlížeče chybí: pořadí souborů stejné jako v okně Průzkumníku, dvojice RAW + JPEG, EXR.
4. Neověřeno člověkem na T460: start a rychlost, tažení příčky Před / po, RAW, čtení textu se skutečným OCR-boyem ve Windows
   (v CI hraje jeho roli napodobenina, v Linuxu běžel skutečný).

## Další kroky (návrhy)

Viz `docs/FUNKCE.md` §8: věrný náhled přes Office/LibreOffice,
štítky jako strom, detekce AI z pixelů, ověření podpisu C2PA.

## Deník sešn

- **2026-12-26 k ránu (sešna 6):** 1.11.1 pro Ondřejovu zkoušku. Vlákno s tutoriály přehrává celé úkoly skutečnou myší a našlo tak ve
  vydané verzi osm chyb, které 995 zkoušek funkcí nevidělo. Rozbor deníku a z něj plynoucí pravidla jsou v `.std/lessons.md`.
- **2026-12-26 v noci (sešna 6):** 1.11.0. Co dělá cizí program, neodhadovat: teprve zkouška ve Windows ukázala, že Průzkumník v PNG EXIF
  nečte. Ztrátu cizích údajů u TIFF našla až zkouška „zapiš jako jiný program, uprav, přečti“, vlastní údaje vždycky prošly.

- **2026-12-25 v noci (sešna 6):** 1.10.0. Zkouška, která skutečnou cestou neprojde, nic neříká: klávesy se od začátku zkoušely hotovými
  událostmi Qt, a přitom na české klávesnici ve Windows nefungovaly. Po smazání „nepoužité“ metody nestačí testy okolo ní.

- **2026-12-25 v 18:45 (sešna 6):** 1.9.1. Past PyInstalleru: hotové exe nastaví `SetDllDirectoryW` a `QT_PLUGIN_PATH`/`PATH` na své
  knihovny a obojí se dědí na spuštěné programy. Past PySide: `QMenu.exec` jde v testu podstrčit jen v podtřídě, ne na třídě
  (`exec` má statickou i obyčejnou podobu); test proto nabídku nechá otevřít a zavře ji časovačem. Snímky z Windows si prohlížet:
  useknutá okna na nich byla vidět od začátku, žádný test je nehlásil.

- **2026-12-25 v 15:45 (sešna 6):** vzácný pád testu (1 z asi 60 běhů) byl skutečná chyba: Zpět narazilo na soubor, který program
  sám četl na pozadí. Čtení kódu nic nenašlo, kopie testů s výpisem stavu ve smyčkách na pozadí ho chytila za dvě minuty. Past:
  parametr testu dlouhý 100 000 znaků jde do jména testu a Windows nesnese proměnnou prostředí nad 32 767 znaků (`ids=`).

- **2026-12-25 pozdní odpoledne (sešna 6):** připravená 1.9.0. Past: šířka textu odhadnutá podle počtu písmen dělala u dlouhých popisků
  rámeček asi o třetinu širší než text; teď je v `vekgeo.WIDTHS` tabulka šířek Arialu a hlídá ji test proti Qt. Past: obrázek řádku se
  zalamoval uprostřed rozmazaného lomítka, práh pro „tady nic není“ musí být blíž bílé (210), ne u černé (140).

- **2026-12-25 odpoledne (sešna 6):** 1.8.2. Past: Qt bez okna (`offscreen`) nemá ve Windows žádné písmo a místo textu kreslí
  obdélníčky, ukázka výkresu proto v CI nenašla popisky; `tests/conftest.py` nastavuje `QT_QPA_FONTDIR`. Past: nedohraná ukázka
  z jednoho testu běžela dál a shodila čtyři další. Past: ve Windows je Foto.gif a foto.gif tentýž soubor, Zpět musí vrátit
  i jméno. Testy ve Windows běží ve třech procesech (`pytest-xdist`, `--dist loadfile`): 5 minut místo 22.

- **2026-12-25 (pokračování sešny 6):** 1.8.0 výkresy. Past: zubatou značku odporu srovnala tolerance pro zvlněný papír na rovnou čáru;
  dlouhá čára smí být prohnutá, ale každý její krátký úsek musí být rovný sám (`vekgraf._straight`). Past: hledání linek papíru
  nejdřív sledovalo vodorovné dráty a řádky starého tisku; linka musí dojít k okraji listu a mít sousedy ve stejné rozteči.
  Past: sklon listu z jediného řádku písma otočil schéma o 13°; stačí až dva souhlasné řádky. Past: `QTest.mouseMove` bez displeje
  pohyb nedoručí, testy plátna posílají `QMouseEvent`. Vědomě vynecháno: rozpoznání významu značek (bez naučeného modelu nejde).

- **2026-12-24/25 (sešna 6, Kristína / Claude Opus 5.6):** 1.5.0 až 1.7.1 (viz Stav). Past: `configparser.read()` mlčky přeskočí
  soubor, který nejde otevřít, a zápis by pak nastavení smazal; proto `safeio.read_text`. Past: `import cv2` i numpy
  při otevření okna stály 50 ms a víc, hlídá to test. Past: Pillow drží soubor s více stranami
  otevřený a nekomprimovaný obrázek mapuje do paměti, ve Windows je pak soubor zamčený; stejně `zipfile` a `tarfile`.
  Past: Qt `restoreState` při každém přepnutí režimu vyráběl nové lišty záložek, stará zůstala viset přes obrázek.
  Past: XLSX z openpyxl má v odkazech absolutní cesty (`/xl/worksheets/…`).

- **2026-12-13/14 (sešna 5, Kristína / Claude Opus 5.5):** 1.3.1 iterace verzí, pakl Boy-UseCases (AHISTO přes HTTP
  Range z 50 GB zipu, FS ČR tiskopisy s oficiální EN verzí), 1.4.0 poznámky a staré fotky. Past: OpenCV 5
  `minAreaRect` vrací úhel −90…0 (4.x 0…90) – normalizovat na ±45 s prohozením stran. Past: Wikimedia Commons vrací
  ze sandboxu 429 i na soubory (sdílená adresa).

- **2026-12-07 (sešna 1, Kristína / Claude Opus 5.5):** návrh, jádro, UI, 45 testů, samotest exe, CI Windows,
  verze 1.0.0. Chyby nalezené ve Windows: vyloučený `pydicom.examples` tiše vypnul DICOM v exe; PyInstaller `optimize=1`
  vyhazoval `assert` v samotestu i s voláním tisku uvnitř (vypadalo to jako nefunkční tisk – build je teď bez -O
  a samotest používá `need()`); `set -e` v CI ukončil krok testů bez výsledků; print `→` v cp1252.
- **2026-12-08 (sešna 2, Kristína / Claude Opus 5.5):** verze 1.1.0 – Zpět/Znovu s historií a deníkem změn souborů
  (včetně Koše), ikony MDI 18 px a písmo 8,8 b, detekce AI z metadat s odznaky a hledáním ve složce, nový rychlý
  náhled, porovnání 2–4 obrázků, duplicity (SHA-1 + dHash), rychlé třídění 1–9, přiřazení přípon a jedna instance.
  Past: `QLocalSocket.flush()` odešle data hned, pak `waitForBytesWritten()` vrátí False – nevolat flush.
  Past: Pillow `Exif.tobytes()` už obsahuje předponu `Exif\0\0`.
  Past: PySide `waitFor…` drží GIL – test jedné instance musí posílat z druhého procesu. Past: QtAwesome ve Windows
  instaluje písma do profilu uživatele (zamítnuto, vlastní podmnožina písma). Past: pád Qt po ukončení COM procesu
  (viz výše); diagnostika: krok CI „Diagnostika pádu (cdb)“ spustí pytest pod cdb a vypíše nativní zásobník.
- **2026-12-11 (sešna 3, Kristína / Claude Opus 5.5):** verze 1.2.0 – hodnocení, barvy a štítky do XMP (soubor
  i vedlejší .xmp, Zpět bez kopie, filtr, sloupce, miniatury), kontaktní arch (tisk/PDF/obrázky), RAR/CBR přes 7-Zip.
  Past: Ctrl+1…9 bylo obsazené oblíbenými mimo registr akcí – hodnocení na Ctrl+číslicích by v seznamu tiše skákalo
  do oblíbených (odhalil UI test). Past: aidetect vrací u TIFF EXIF jako `PIL.Image.Exif`, u JPEG jako bajty.
  Past: Pillow neukládá XMP do PNG parametrem `xmp=` (jen JPEG/WebP/AVIF) – PNG přes `PngInfo.add_itxt`.

