# PicsViewer – pravidla pro sešny s AI

Přenosný prohlížeč obrázků a dokumentů pro Windows (Python 3.12 + PySide6 + Pillow, PyInstaller onedir).
Uživatel: Ondřej (česky, tyká, konzervativní vzhled TC/WinXP, chce rychlost, přesnost a „na klíč“).

## Na začátku sešny

1. Přečti `docs/PAMET.md` (stav, rozhodnutí, otevřené body) a sekce Varování v `.std/digest.md`.
2. `python3 ../STANDARDS/scripts/std.py session start "co dnes" --repo .` (repo STANDARDS připoj přes add_repo).
3. `pip install -r requirements.txt -r requirements-dev.txt`, pak `QT_QPA_PLATFORM=offscreen python -m pytest -q tests`.

## Mapa

| Co | Kde |
|---|---|
| Start, přepínače (`--selftest`, `--home`) | `src/picsviewer/app.py` |
| Přenosné cesty config/cache | `src/picsviewer/paths.py` |
| **Jediný zdroj pravdy** – nastavení (schéma → INI i dialog) | `src/picsviewer/settings.py` (`SCHEMA`) |
| **Jediný zdroj pravdy** – akce, klávesy, menu, panel nástrojů, F-klávesy | `src/picsviewer/actions.py` |
| **Jediný zdroj pravdy** – klávesy ve vlastních oknech (Výkres, Staré fotky, Čtení textu, Porovnání) | `src/picsviewer/shortcuts.py` (`WINDOWS`), zapojení a nápověda F1 `ui/keys.py` (`attach`, `help_button`) |
| **Jediný zdroj pravdy** – formáty (čtení, zápis, volby, popisy) | `src/picsviewer/core/formatdb.py` |
| Načítání, vykreslení stran, miniatury, převod pro obrazovku | `core/imageio.py` |
| Dokumenty bez Office (HTML → QTextDocument) | `core/docrender.py`, `core/office.py` |
| Archivy jako složky (ZIP/7z/TAR, CP852) | `core/vfs.py` |
| Metadata a info | `core/meta.py`; údaje, které by uložení ztratilo (háčky v EXIF, TIFF, texty PNG, IPTC, bloky JPEG XL), `core/photoinfo.py` |
| Popis a datum fotky: zápis, čtení od jiných programů, „léto 1974“ | `core/popis.py` (`when`, `facts`, `read`, `taken`); slovník XMP `xmpmeta.SAID`, `about()` |
| Popis a datum do hotové fotky bez překódování (Shift+F2) | okno `ui/dlg_popis.py`, vlákno `ui/popisjob.py`, políčka `ui/popisline.py`; co se v které fotce změní `core/popisfotky.py`, změna značek na místě `core/inplace.py` (TIFF, EXIF, bloky PNG a WebP), IPTC `core/iim.py` |
| Úpravy (čisté funkce PIL) | `core/ops.py`; bezztrátové otočení JPEG `core/jpegexif.py` |
| Uložení a převod režimů | `core/saveimg.py`; dávka `core/batch.py`; soubory `core/fileops.py` |
| Windows (miniatury Průzkumníka, tapeta) | `core/winshell.py` |
| Hlavní okno, navigace, režimy | `ui/mainwin.py`; akce `ui/act_files.py` (rozcestník `do()`), `ui/act_image.py`, `ui/act_tools.py` |
| Zpět/Znovu: kroky úprav (`ui/viewedit.py` EditState), deník změn souborů | `core/filejournal.py` (+ `core/trash.py` obnova z Koše), UI `ui/act_undo.py` (tlačítka, panel Historie) |
| Původ obrázku / stopy AI | `core/aidetect.py`; karta `ui/infowin.py`; hledání ve složce `ui/dlg_scan.py` |
| Porovnání, duplicity, třídění, přípony | `ui/compare.py`, `core/dupes.py` + `ui/dlg_scan.py`, `ui/act_tools.py`, `core/assoc.py` + `ui/dlg_tools.py` |
| Hodnocení ★, barvy, štítky (XMP v souboru / vedlejší .xmp) | jádro `core/xmpmeta.py`; akce, filtr, dialog `ui/act_tags.py`; deník položka `meta` v `core/filejournal.py`; .xmp jde se souborem `fileops.carry_sidecars` |
| Kontaktní arch (tisk, PDF, obrázky stran) | `ui/contactsheet.py` (grid → paint_page → výstupy) |
| RAR / CBR přes externí 7-Zip | `core/sevenzip.py`, napojení `core/vfs.py` (`_open_rar`) |
| Pracovní deník (PracovniDenik/RRRR-MM-DD.txt), okno Mám problém | `core/activity.py` (`activity.get().log(druh, text, cesta, **data)`), `ui/problem.py` |
| Verze `Foto_vNN` bez řetězení, Ctrl+S = nová verze | `core/versions.py`, `ui/viewedit.py` `save(overwrite=None)` |
| Záloha rozdělaných úprav, obnova po pádu, Zahozené úpravy | `core/draft.py` (úložiště `BackUp/rozdelane`), `ui/draftkeeper.py` (`win.drafts`) |
| Před / po (čára, vedle sebe) | `ui/beforeafter.py` (mixin ImageView), `viewer.before_after()` |
| Chytrá poznámka (`_PicsViewer/PracovniPoznamky`, vazba jméno → SHA-256 → dHash) | `core/notes.py`, `ui/act_notes.py`, přenos `fileops.carry_note` |
| Staré fotky: jádro (OpenCV) | `core/fotonalez.py` (najít fotky na skenu i na stránce alba), `core/oldphoto.py` (rámeček `Frame`, přitažení k okraji, výřez, oživení, uložení), `core/fotopamet.py` (rámečky z minula, `target()` = kam smí uložit opravenou fotku) |
| Staré fotky: okno | `ui/fotky/`: `dlg_oldphoto.py`, `oldphotoview.py` (plátno s rámečky a lupou), `oldphotoedit.py` (úpravy rámečků), `oldphotolist.py` (seznam fotek), `oldphototext.py` (popis a datum), `oldphotojob.py` (vlákna), `oldphotosave.py`, `curtain.py` (před a po s čárou) |
| Plátno s přiblížením a posunem pro nová okna | `ui/zoomview.py` (`ZoomView`, krok `STEP`) |
| Čtení textu přes OCR-boy | `core/ocrboy.py` (hledání a spuštění), `core/ocrmodel.py` (model, sporná slova), `core/ocrexport.py` (Word, Excel, TXT), okno `ui/cteni/`: `dlg_ocr.py`, `ocrjob.py`, `ocrrun.py`, `ocrcanvas.py`, `ocrreview.py` |
| Řada Boy: popis `nastroj.json`, hledání sourozenců, „Otevřít v…“ (Ctrl+J), přepínače `--vykres`, `--stare-fotky` | `core/suite.py`, `ui/act_open.py`, `ui/instance.py` (`then_do`); dohoda v PDF-boy `docs/SADA_BOY.md` |
| Spouštění cizích programů (editor, 7-Zip, OCR-boy, sourozenci) v čistém prostředí | `core/outside.py` (`start`, `run`, `open_file`) |
| Velikost oken podle obrazovky, posuvný obsah, dlouhá cesta v okně | `ui/winsize.py` (`fit`, `Scrolled`, `PathLabel`) |
| Najít funkci, panel nástrojů a připínání | `ui/palette.py`, `ui/toolbars.py` (`BASE` = základní sada ikon) |
| Druh obsahu (fotka, text, tabulka, výkres) a nabídka úprav | `core/kind.py` (měření a pravidla), `ui/kindhint.py` (`OFFER`, odkaz ve stavovém řádku, okno) |
| Výkres: převod na čáry (`trace`), pomocníci | `core/vektorizace.py`; `vekgraf.py` (osy na úsečky a oblouky), `vekpismo.py` (oddělení písma), `vekpapir.py` (okolí listu, linky papíru), `sheet.py` (srovnání fotky) |
| Výkres: model a soubory | `core/vektor.py` (`Drawing.step`), `vekgeo.py`, `vekedit.py`, `veksvg.py`, `vekimport.py` (cizí SVG), `vekdxf.py`, `vekhledani.py` (podle vzoru) |
| Výkres: popisky přes OCR-boy | `core/vekcteni.py` (listy pro čtení, obrázek popisku), `core/vekshoda.py` (ze šesti čtení jeden text), karta `ui/vykres/vektexty.py` |
| Výkres: okno | `core/vekkolmo.py` (kolmé přívody), `ui/vykres/`: `dlg_vektor.py`, `vekjob.py` (vlákno), `vekcanvas.py` + `vektools.py` + `vekselect.py`, `vekactions.py`, `vekpanels.py`, `vekfind.py`, `vekfiles.py`, `vekpaint.py` |
| Rozložení panelů (doky) v seznamu a prohlížeči | `ui/panes.py` (panely se jen schovají, `restoreState` jen při startu) |
| Ukázky (tutoriály) | `ui/ukazky/`: `tour.py` (okno, výběr), `tourstage.py` (ukazatel, bublina, přehrávač), `tourmouse.py` (skutečná myš a klávesy ve vloženém okně), `tourtips.py`, `tourtips_vykres.py`, `tourtips_fotky.py` (tipy), `demo.py` (cvičné obrázky) |
| Bezpečný zápis, soubory s více stranami, mazání | `core/safeio.py`, `core/multiframe.py`, `ui/deleting.py` |
| Rozvaha a etapy zadání 2026-12-13 | `docs/ROZVAHA_1.3.md` |
| Jedna instance (dvojklik v Průzkumníku) | `ui/instance.py`, zapojení v `app.py` |
| Seznam, model, miniatury | `ui/browser.py`, `ui/filemodel.py`, `ui/thumbloader.py` |
| Prohlížeč, úpravy a ukládání, plátno, dekódování s cache | `ui/viewer.py`, `ui/viewedit.py` (EditMixin), `ui/imageview.py`, `ui/decoder.py` |
| Dialogy | `ui/dialogs.py`, `ui/dlg_image.py`, `ui/dlg_save.py`, `ui/dlg_settings.py`, `ui/infowin.py`, `ui/printing.py`, `ui/quicklook.py` |
| Vzorky formátů a samotest exe | `src/picsviewer/samples.py`, `src/picsviewer/selftest.py` (+ `selftest_v12.py` až `selftest_v19.py`, `selftest_klavesy.py` skutečné stisky, `selftest_rada.py` se sourozenci); jen něco: `PICSVIEWER_SAMOTEST=ui_…` |
| Sestavení, generované dokumenty | `tools/build.py`, `tools/gen_docs.py` |
| CI Windows | `.github/workflows/build.yml` → větev `ci-results` (status.txt, selftest.json, pytest.log, snímky) |
| Rychlá zkouška ve Windows bez vydání | push do větve `zkouska`; co se pustí, je v `.github/zkouska.txt` (+ `zkouska.env`), výpis ve větvi `zkouska-results` |

## Pravidla

- Texty UI česky, tykání nepoužívat v UI (neutrálně), jména souborů v repu bez diakritiky.
- Moduly do 600 řádků (standard B1). Nová akce = řádek v `actions.py` + obsluha v `_handlers()`; nic nekopírovat.
- Klávesy: bez předpony = globální QAction; `v:` jen prohlížeč, `b:` jen seznam. `Keymap.collisions()` musí být prázdné
  (test_keymap). Ctrl+Alt nepoužívat (AltGr na české klávesnici).
- Klávesa ve vlastním okně = řádek v `shortcuts.WINDOWS` + `keys.attach(okno, 'id', {…})`, nikdy `tlačítko.setShortcut`: Qt ji při
  `setText` smaže. Ctrl+číslici samotné Qt na české klávesnici bez Shiftu nenajde, řeší to filtr `keys.Digits`; skutečné stisky
  zkouší `selftest_klavesy.py` ve Windows.
- 16bitový obrázek (`I;16`, `I`, `F`) převádět do 8 bitů jen přes `ops.eight(im)`: `convert('L')` ořízne vše nad 255 na bílou.
- Staré fotky: hledání po zásahu změřit na skládaných skenech (`tests/alba.py`) i na skutečných stránkách alba (měřidla a pravda
  v `/mnt/project-files/picsviewer/stare-fotky/`). Opravená fotka smí nahradit jen vlastní nedotčený soubor (`fotopamet.target`).
- Po změně `actions.py` nebo `formatdb.py`: `python tools/gen_docs.py` (test hlídá aktuálnost docs).
- Těžké knihovny (pillow_heif, pypdfium2, rawpy, pydicom, py7zr, cv2) importovat líně uvnitř funkcí (rychlý start).
- PDFium jen pod `imageio.PDF_LOCK`, QTextDocument pod `office.DOC_LOCK`.
- Zobrazený soubor nesmí zůstat otevřený (ve Windows by nešel uložit ani smazat): po `imageio.render` volat `doc.close()`
  nebo `doc.detach()` (nechá údaje), archivy číst přes `vfs`. Hlídá `tests/test_zamky.py` a zámky v `tests/conftest.py`.
- Chyby dekodérů balit do `imageio.LoadError` s českou zprávou (`friendly_error`), nikdy nepadat.
- Složky programu: `config`, `cache` (miniatury), `BackUp` (deník Zpět), `PracovniDenik`, `Logy`, `Archiv`, `Docasne`
  (`paths.Paths`). Uživatelská akce, která něco mění, zapíše řádek do pracovního deníku (deník souborů to dělá sám;
  `rec.quiet = True`, když volající píše vlastní podrobnější řádek).
- Dočasná složka jen přes `paths.temp_dir(předpona)` a `paths.free_temp(d)`: má zámek, takže ji nesmaže druhé spuštění.
- Program může běžet dvakrát nad jednou složkou: společný soubor číst přes `safeio.read_text`, měnit pod `safeio.exclusive`
  a sloučit s tím, co je na disku (vzor `Settings._merge`, `FileJournal._merge`). Nikdy ho nepřepsat jen svou pamětí.
- Výkres: tvar (`Shape`) je neměnný, mění se jen krokem `with d.step('Popis') as k:` (Zpět, seznam změn a „změněno proti
  originálu“ z toho vyplývají). Nový druh tvaru = `vekgeo`, `vekpaint`, `veksvg`, `vekdxf`. Rozpoznání po zásahu změřit na paklu
  proti `pravda/*.svg` i na skutečných fotkách, ne jen testy.
- Přesun, přejmenování a smazání souboru jen přes `safeio.patiently` (nebo `move_file`, `replace`): počká na vlastní čtení na
  pozadí i na antivirus. Kdo čte soubor na pozadí ve vlákně, obalí to `with safeio.reading(cesta)`.
- Cizí program spouštět jen přes `core/outside.py`: hotové exe (PyInstaller) předává dětem svoje `PATH`, `QT_PLUGIN_PATH` a složku
  knihoven a jiný program na Qt pak načte ty naše. Hlídá `tests/test_outside.py`.
- Příkaz nad otevřeným obrázkem začíná `viewer.ready()` (jde upravit?) nebo `viewer.settle()`: počkají na načtení, takže se příkaz
  nezahodí ani neprovede na jiném obrázku. `can_edit()` je jen dotaz na stav.
- Velikost okna jen `winsize.fit(self, š, v)`; co je vysoké, patří do `Scrolled`, cesta do `PathLabel`. Okno se musí vejít do
  1264 × 632 bodů. Nový příkaz se zkouší sám: `tests/test_vsechny_prikazy.py` spustí celý registr ze seznamu, z prohlížeče,
  nad neuloženou úpravou a během načítání (musí dopadnout stejně jako po načtení).
- Lekce z chyb a co z nich plyne pro zkoušky: `.std/lessons.md`. Nová zkouška se pouští i na verzi, kde ta chyba je; chybějící
  vstup ji musí shodit.
- Mazat jen přes `ui/deleting.py`, v jádru `trash.available` → `trash.send`, jinak `rec.remove` (záloha programu).
- Ctrl+S nikdy tiše nepřepíše originál (výchozí `files.save_mode = version`); testy, které ověřují přepis, nastaví
  `overwrite` výslovně.
- Popis v PNG patří jen do XMP: Průzkumník Windows EXIF v PNG nečte ani nemění, starý text by tam zůstal navždy (`tests/test_pruzkumnik.py`,
  běží jen ve Windows). U PNG má i datum z XMP přednost před EXIF, u ostatních formátů je to naopak.
- Hodnocení a štítky jen přes `xmpmeta.write(..., rec=rec)`: v souboru = položka `meta` (bez kopie), vedlejší .xmp = `swap`.
  Zkratky Ctrl+1…9 patří oblíbeným složkám (`actions.FAV_KEYS`, hlídá `Keymap.collisions()`).
- Výsledek z vlákna na pozadí smí být starší než poslední zápis: po zápisu štítků volat `loader.tags_written(vpath)`, novou
  hodnotu počítat z dat v souboru (`keywords=funkce(dosavadní)`), nikdy z údajů v seznamu.
- Každá operace, která mění soubory, zapisuje do deníku: `with self.rec('Popis') as rec:` a `rec.will_write(cesta)` PŘED
  zápisem, `rec.moved(src, dst)` / `rec.trashed(cesta)` / `rec.created(cesta)` PO operaci (fileops/batch berou `rec`).
- Ikony: `ui/icons.py` (MDI z podmnožiny písma, záložně kreslené); nová ikona = řádek v `MDI`, pak
  `python tools/make_icon_font.py` (jen vývoj: fonttools + qtawesome jako zdroj písma).
- Testy naráz: `python -m pytest -q -n 3 --dist loadfile tests` (asi 7 min). Po smazání nebo přejmenování metody nestačí testy okolo:
  `tests/test_volani.py` (mypy, 14 s) najde volání, která zůstala jinde.
- Změnu, která závisí na Windows, ověřit nejdřív přes větev `zkouska`. V `zkouska.env`: `OKNO=ui_klavesy` pustí vybrané kontroly
  samotestu ve skutečném okně (3 min), `RADA=1` hotové exe vedle skutečného PDF-boye a Paint-Boye (14 min).
- Ověření ve Windows: push do `main` → po ~12 min `git fetch origin ci-results` a číst `status.txt`, `selftest.json`,
  `pytest.log`, `shot_*.png`. Stav běhu: `curl -s https://api.github.com/repos/OndrejKaplan-DRM/PicsViewer/actions/runs`.
- Commity jako `Kristína (Claude) <noreply@anthropic.com>` s atribučními řádky ze systémové připomínky.

## Standardy

Projekt dodržuje skill sw-standardy: https://github.com/OndrejKaplan-DRM/STANDARDS (etapa v `project.json`).
`std session start` / `std session end "shrnutí"`; deník `.std/journal.jsonl` se na konci každé sešny kopíruje
spojením do `STANDARDS/denik/journal/picsviewer.jsonl` (viz SKILL.md §5).

## Na konci sešny

Aktualizuj `docs/PAMET.md` (stav, rozhodnutí, otevřené body), `CHANGELOG.md`, `std session end`, commit, push,
zkontroluj CI (`ci-results`), přenes deník do STANDARDS.
